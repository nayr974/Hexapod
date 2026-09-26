"""`enrol_face`: the name has to stick, and a mis-heard one must not. Task 32 B.

Ryan, 2026-09-12 02:37: the robot saw him, described him, asked his name, he
said "I'm Ryan" -- and it asked again on the next turn, and the next. And on
2026-09-11 the same robot heard "Reachy" as "Rich". Both facts are tests here:
the name reaches perception's gallery (`test_the_name_reaches_perceptions_gallery`),
and one utterance can never enrol anybody
(`test_a_name_heard_once_on_one_turn_can_never_enrol_by_itself`).

Every test drives a real `brain.store.Store` and a real `faces.json` on disk,
because those are the only two transports the tool has: there is no perception
socket to mock (`docs/rules/perception.md` section 14 dropped the FRS service
and nothing in `perception/` listens).
"""

from __future__ import annotations

import dataclasses
import json
import time

import pytest
from brain.store import Store
from brain.store.acl import ENROLMENT, WriteRefused
from brain.tools import ToolContext
from brain.tools import enrolment as enrolment_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio

DIM = 512


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def feed(tmp_path):
    """The `faces.json` path the tool reads, and a writer for it."""
    return tmp_path / "faces.json"


def face(pid: str | None, *, attentive: bool = True, label: str | None = None,
         track_id: int = 1, status: str = "identifying") -> dict:
    """One `faces[]` entry in `faces_feed.FACE_FIELDS` order."""
    return {"track_id": track_id, "status": status, "label": label, "pid": pid,
            "attentive": attentive, "bbox": [10.0, 20.0, 100.0, 120.0],
            "landmarks": None}


def write_feed(path, faces, *, ts: float | None = None, camera: str = "new") -> float:
    at = time.time() if ts is None else ts
    path.write_text(json.dumps({
        "ts": round(at, 3), "camera": camera,
        "frame": {"w": 1920, "h": 1080}, "faces": list(faces),
    }))
    return at


def tool(feed_path, **overrides):
    cfg = dataclasses.replace(
        ToolsConfig.from_env({}),
        enrolment_faces_path=str(feed_path),
        **overrides,
    )
    built = enrolment_tool.build(cfg)
    assert len(built) == 1
    return built[0]


def ctx(store, *, run_id: str = "run-1", session_id: str = "reachy") -> ToolContext:
    return ToolContext(store=store, session_id=session_id, run_id=run_id)


async def call(feed_path, store, *, run_id="run-1", session_id="reachy", **arguments):
    return await tool(feed_path).executor(
        arguments, ctx(store, run_id=run_id, session_id=session_id)
    )


def entity(store, key):
    return store.get("entities", key)


# --------------------------------------------------------------------------
# 1. the family
# --------------------------------------------------------------------------


async def test_the_family_is_one_tool_that_writes_and_is_not_read_only(feed):
    built = tool(feed)
    assert built.name == "enrol_face"
    assert built.family == "enrolment"
    assert built.read_only is False, "it writes a label; nothing that writes is read-only"
    assert built.parameters["required"] == ["name"]
    assert built.parameters["additionalProperties"] is False
    # Below SLOW_TOOL_S: a file read and one insert, mid-conversation with the
    # person being named. "One moment" there would be absurd.
    assert built.announced is False and built.spoken_placeholder == ""


async def test_the_name_shape_is_the_one_the_wake_consumer_will_accept():
    """`brain/mind_loop/presence.py:NAME_RE`.

    `people.py` builds the wake as `f"arrival:{entity.identity}"` straight from
    the label and `presence.vocabulary` returns None -- consumed, never spoken --
    for a name that does not fullmatch. A name enrolled here that failed it
    would greet nobody, silently, forever.
    """
    from brain.mind_loop import presence

    assert enrolment_tool.NAME_RE.pattern == presence.NAME_RE.pattern


async def test_the_provisional_wording_is_the_one_the_room_block_renders():
    from brain.context import blocks

    assert enrolment_tool.PROVISIONAL_PREFIX == blocks.PROVISIONAL_PREFIX
    assert enrolment_tool.provisional_label("Ryan") == "probably Ryan"


async def test_the_state_key_is_the_one_the_live_blocks_read():
    from brain.context import assembly

    assert assembly.ENROLMENT_PROVISIONAL_KEY == enrolment_tool.PROVISIONAL_STATE_KEY


# --------------------------------------------------------------------------
# 2. zero, one and two unknowns (brief B.1, Part D.1)
# --------------------------------------------------------------------------


async def test_exactly_one_attentive_unknown_is_recorded_provisionally(feed, store):
    write_feed(feed, [face("abc123")])
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is True
    assert result["status"] == "provisional"
    assert result["pid"] == "abc123"
    assert result["renders_as"] == "probably Ryan"
    # NOTHING IS NAMED YET. This is the whole of B.2.
    assert entity(store, "anon:abc123") is None
    pending = enrolment_tool.read_provisional(store, now=time.time())
    assert pending["abc123"]["name"] == "Ryan"


async def test_nobody_attentive_and_unknown_is_a_fact_the_model_is_told(feed, store):
    """"if there are none ... the tool returns that and the model says so
    rather than guessing" (brief B.1)."""
    write_feed(feed, [])
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False
    assert result["attentive_unknowns"] == 0
    assert "cannot tell who you mean" in result["error"]
    assert enrolment_tool.read_provisional(store, now=time.time()) == {}


async def test_two_attentive_unknowns_refuse_rather_than_pick_one(feed, store):
    write_feed(feed, [face("abc123", track_id=1), face("def456", track_id=2)])
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False
    assert result["attentive_unknowns"] == 2
    assert "which of them" in result["error"]
    assert enrolment_tool.read_provisional(store, now=time.time()) == {}


async def test_a_person_looking_away_is_not_a_candidate(feed, store):
    """rules 3's yaw ratio, read off the flag rather than recomputed: a face
    whose median yaw ratio is over 0.35 (0.47 with hysteresis) is not attentive
    and was not the one talking to us."""
    write_feed(feed, [face("abc123", attentive=False)])
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False and result["attentive_unknowns"] == 0


async def test_a_person_already_known_is_not_an_unknown(feed, store):
    """One labelled face and one stranger is still exactly one candidate."""
    write_feed(feed, [face("known1", label="Ryan", status="known", track_id=1),
                      face("abc123", track_id=2)])
    result = await call(feed, store, name="Sam")
    assert result["ok"] is True and result["pid"] == "abc123"


async def test_a_track_with_no_pid_yet_has_no_bank_to_name(feed, store):
    write_feed(feed, [face(None)])
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False and result["attentive_unknowns"] == 0


# --------------------------------------------------------------------------
# 3. the 1.5 s freshness rule (rules 12)
# --------------------------------------------------------------------------


async def test_a_stale_face_list_names_nobody(feed, store):
    """rules 12: the face snapshot is trusted for 1.5 s.
    `perception/faces_feed.py:STALE_S` and `console/api.py:FACES_STALE_S` are
    the same number, and a tool that named a face from a document the Pi would
    itself have thrown away would be naming the room as it was."""
    write_feed(feed, [face("abc123")], ts=time.time() - 4.0)
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False
    assert result["attentive_unknowns"] is None, "not 'nobody there' -- 'I cannot see'"
    assert "old" in result["error"]


async def test_a_feed_that_was_never_written_is_not_an_empty_room(feed, store):
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False
    assert "has not written a face list" in result["error"]


async def test_a_malformed_feed_costs_the_call_and_not_the_turn(feed, store):
    feed.write_text("{not json")
    result = await call(feed, store, name="Ryan")
    assert result["ok"] is False and "malformed" in result["error"]


# --------------------------------------------------------------------------
# 4. provisional -> confirmed (brief B.2, Part D.1)
# --------------------------------------------------------------------------


async def test_provisional_becomes_enrolled_when_the_person_assents_next_turn(feed, store):
    write_feed(feed, [face("abc123")])
    first = await call(feed, store, name="Ryan", run_id="run-1")
    assert first["status"] == "provisional"

    second = await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    assert second["ok"] is True
    assert second["status"] == "enrolled"
    # TASK 34 PART C: ONE ENTITY PER PERSON. The surviving key is `id:<name>`
    # and the `anon:<pid>` row is retired with a pointer to it -- not deleted,
    # because nothing here can delete an `entities` row and perception goes on
    # writing that key every time he is in frame before his face locks.
    assert second["entity_key"] == "id:Ryan"
    assert second["merged_from"] == "anon:abc123"

    row = entity(store, "id:Ryan")
    assert row["kind"] == "person"
    assert row["label"] == "Ryan"
    assert row["enrolled_by"] == "conversation"
    assert row["face_person_id"] == "abc123", "the pid, which is where the bank is"
    retired = entity(store, "anon:abc123")
    assert retired["label"] is None and retired["merged_into"] == "id:Ryan"
    assert enrolment_tool.read_provisional(store, now=time.time()) == {}, "no longer pending"


async def test_a_name_heard_once_on_one_turn_can_never_enrol_by_itself(feed, store):
    """"Rich" for "Reachy", 2026-09-11. One utterance is one run, and the
    confirmation has to be a second turn or it is not a confirmation.

    Since task 33 E.1.3 "Rich" also costs an extra statement before it becomes
    a provisional at all (`reserved_names.ROBOT_NAMES`), so the first call here
    is the refusal and the second is the insistence. The rule under test is
    unchanged and is the one after that: even an insisted-on name cannot be
    confirmed on the run that proposed it.
    """
    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name="Rich", run_id="run-0"))["ok"] is False
    await call(feed, store, name="Rich", run_id="run-1")
    same_turn = await call(feed, store, name="Rich", confirmed=True, run_id="run-1")
    assert same_turn["ok"] is False
    assert "on your next turn" in same_turn["error"]
    assert entity(store, "anon:abc123") is None


async def test_confirming_a_name_nobody_proposed_enrols_nobody(feed, store):
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    wrong = await call(feed, store, name="Rich", confirmed=True, run_id="run-2")
    assert wrong["ok"] is False and "no unconfirmed name" in wrong["error"]
    assert entity(store, "anon:abc123") is None


async def test_confirmation_does_not_need_the_person_to_still_be_looking(feed, store):
    """The pid comes from the pending row, not from a second look at the feed.

    Requiring attention during the assent turn would fail at exactly the moment
    the person is speaking to us, and the question "who did I just name" was
    already answered, under the 1.5 s rule, on the turn that asked it.
    """
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    write_feed(feed, [])                       # they looked away, or walked off
    second = await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    assert second["ok"] is True and second["pid"] == "abc123"


# --------------------------------------------------------------------------
# 5. provisional DROPPED (brief B.2, Part D.1)
# --------------------------------------------------------------------------


async def test_an_unconfirmed_name_is_dropped_and_was_never_a_label(feed, store):
    """"dropped if not confirmed within the session". There is nothing to
    delete from `entities`, which is the point: a provisional name was never
    written there, so the gallery never saw it and the robot never said it as a
    fact."""
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Rich", run_id="run-1", **{})
    # Past the TTL the pending row is not readable, and nothing else exists.
    later = time.time() + ToolsConfig.from_env({}).enrolment_provisional_ttl_s + 1.0
    assert enrolment_tool.read_provisional(store, now=later) == {}
    assert entity(store, "anon:abc123") is None
    from perception.gallery import load_gallery

    assert load_gallery(store.query).is_empty


async def test_an_expired_provisional_cannot_be_confirmed(feed, store):
    write_feed(feed, [face("abc123")])
    short = tool(feed, enrolment_provisional_ttl_s=1.0)
    # Refused once and insisted on, since task 33 E.1.3; the provisional it
    # leaves is an ordinary one and expires like any other.
    await short.executor({"name": "Rich"}, ctx(store, run_id="run-0"))
    await short.executor({"name": "Rich"}, ctx(store, run_id="run-1"))
    # Rewrite the row's expiry into the past rather than sleeping.
    row = store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY)["json"]
    row["pending"]["abc123"]["expires_at"] = time.time() - 5.0
    store.set("state", enrolment_tool.PROVISIONAL_STATE_KEY, {"json": row},
              writer="test")
    result = await short.executor({"name": "Rich", "confirmed": True},
                                  ctx(store, run_id="run-2"))
    assert result["ok"] is False and "no unconfirmed name" in result["error"]
    assert entity(store, "anon:abc123") is None


async def test_a_provisional_name_does_not_survive_into_another_session(feed, store):
    """"within the session": a name half-heard in one conversation is not
    evidence in the next one."""
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1", session_id="reachy")
    other = await call(feed, store, name="Ryan", confirmed=True,
                       run_id="run-2", session_id="bench")
    assert other["ok"] is False and "no unconfirmed name" in other["error"]
    assert entity(store, "anon:abc123") is None


# --------------------------------------------------------------------------
# 6. the ACL, held to from inside (Part A.1's instruction)
# --------------------------------------------------------------------------


async def test_the_write_is_one_the_enrolment_acl_would_have_permitted(feed, store):
    """The ACL is enforced at the socket and nowhere else, so the tool makes the
    server's own call itself. This asserts the write it actually made passes it,
    and that the ACL still refuses the columns next door."""
    writes: list[tuple] = []
    real_set = store.set

    def recording_set(table, key, value, *, writer):
        writes.append((table, key, dict(value), writer))
        return real_set(table, key, value, writer=writer)

    store.set = recording_set  # type: ignore[method-assign]
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    store.set = real_set  # type: ignore[method-assign]

    # Task 34 Part C: the confirm is TWO writes now, the survivor and the
    # retirement, and both are held to the ceiling the same way.
    entity_writes = [w for w in writes if w[0] == "entities"]
    assert len(entity_writes) == 2
    for _, key, value, writer in entity_writes:
        ENROLMENT.check("set", {"table": "entities", "key": key, "value": value})
        assert writer == enrolment_tool.WRITER
    assert set(entity_writes[0][2]) == {"kind", "label", "enrolled_by",
                                        "face_person_id"}
    assert entity_writes[0][1] == "id:Ryan"
    assert set(entity_writes[1][2]) == {"kind", "label", "merged_into"}
    assert entity_writes[1][1] == "anon:abc123"

    # And the ceiling is still real: `enrolled_by` and `merged_into` are this
    # kind's and NOT perception's -- a camera may not claim a person decided
    # something, and a process that re-writes the retired row every tick may
    # not clear the pointer on it.
    from brain.store.acl import PERCEPTION

    with pytest.raises(WriteRefused):
        PERCEPTION.check("set", {"table": "entities", "key": "anon:abc123",
                                 "value": {"kind": "person",
                                           "merged_into": "id:Ryan"}})
    with pytest.raises(WriteRefused):
        ENROLMENT.check("set", {"table": "entities", "key": "obj:chair:1",
                                "value": {"kind": "object", "label": "chair"}})


async def test_enrolled_by_is_the_columns_check_constrained_value(feed, store):
    assert enrolment_tool.ENROLLED_BY == "conversation"
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    # Migration 0011's CHECK would have rejected anything else at the insert.
    # On the surviving row since task 34 Part C.
    assert entity(store, "id:Ryan")["enrolled_by"] == "conversation"


# --------------------------------------------------------------------------
# 7. a name the robot could not greet is refused (B.3's silent failure)
# --------------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["", "   ", "7of9", "Ryan Michael James Rondeau",
                                 "Ryan!", "a" * 40])
async def test_a_name_the_wake_consumer_would_drop_is_refused_here(feed, store, bad):
    write_feed(feed, [face("abc123")])
    result = await call(feed, store, name=bad)
    assert result["ok"] is False
    assert entity(store, "anon:abc123") is None


@pytest.mark.parametrize("good", ["Ryan", "ryan", "Mary-Jane", "O'Neill", "Jean Luc"])
async def test_a_name_a_person_actually_has_is_accepted(feed, store, good):
    from brain.mind_loop.presence import vocabulary

    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name=good))["ok"] is True
    # And the wake it will produce is one the consumer will actually speak.
    assert vocabulary(f"arrival:{good}", {}) is not None


async def test_an_unknown_argument_is_named_rather_than_ignored(feed, store):
    write_feed(feed, [face("abc123")])
    result = await call(feed, store, name="Ryan", confidence=0.9)
    assert result["ok"] is False and "confidence" in result["error"]


async def test_no_store_is_a_result_and_never_an_exception(feed):
    result = await tool(feed).executor({"name": "Ryan"}, ToolContext(store=None))
    assert result["ok"] is False and "no store" in result["error"]


# --------------------------------------------------------------------------
# 8. the name reaches perception's gallery (Part D.1, and B.3)
# --------------------------------------------------------------------------


def _bank(store, key: str, n: int = 3, seed: int = 13):
    """`n` prototype rows for one person, the way `persons_store.save` writes
    them -- the vectors perception banked before anyone knew the name."""
    import numpy as np
    from perception.persons_store import iso, slot_key, vector_bytes

    rng = np.random.default_rng(seed)
    base = rng.standard_normal(DIM).astype(np.float32)
    base = (base / np.linalg.norm(base)).astype(np.float32)
    vectors = []
    for i in range(n):
        v = base + 0.05 * np.random.default_rng(seed + i + 1).standard_normal(DIM).astype(
            np.float32)
        v = (v / np.linalg.norm(v)).astype(np.float32)
        vectors.append(v)
        store.set("face_prototypes", slot_key(key, i), {
            "person_key": key, "prototype_index": i,
            "embedding": vector_bytes(v), "bucket": "0/0/0", "quality": 202.0,
            "first_seen": iso(time.time()), "last_seen": iso(time.time()),
        }, writer="perception.persons")
    return base, vectors


async def test_the_name_reaches_perceptions_gallery(feed, store):
    """The end of the line: `load_gallery` is what `FaceStage` matches against,
    and after the confirmation it answers "Ryan" for the face perception banked
    under `anon:<pid>` while nobody knew who he was.

    **TASK 34 PART C MOVED THE LABEL AND NOT THE BANK.** The label used to go
    on the `anon:<pid>` row because that row owns the bank. It now goes on
    `id:<name>`, with the pid beside it, and `load_gallery` resolves the bank
    through `entities.face_person_id` instead -- because the bank CANNOT
    follow: `persons_store.save` writes every slot under
    `person_entity_key(pid)` on its 60 s pass and never learns the name, so a
    rekeyed bank would be written straight back under the old key. Either way
    the property this test exists for is the same one: a named person must
    have vectors, or they match no face ever.
    """
    from perception.gallery import load_gallery

    key = "anon:abc123"
    base, _ = _bank(store, key)
    store.set("entities", key, {"kind": "person", "face_person_id": "abc123"},
              writer="perception.persons")

    assert load_gallery(store.query).is_empty, "an unnamed bank is not a gallery entry"

    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    assert load_gallery(store.query).is_empty, "and neither is a provisional one"

    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    assert store.query("face_prototypes", where={"person_key": key}), (
        "the bank did not move")
    gallery = load_gallery(store.query)
    assert not gallery.is_empty
    assert gallery.keys() == ["id:Ryan"], "one entry, under the surviving key"
    match = gallery.match(base)
    assert match is not None and match.label == "Ryan" and match.key == "id:Ryan"


async def test_the_banked_count_is_reported_and_never_gated(feed, store):
    """Part A.2 saves the bank on the 60 s consolidate pass, so a person named
    in their first minute legitimately has zero rows yet and must still be
    named -- the pass that banks them is the pass that reloads the gallery."""
    write_feed(feed, [face("abc123")])
    first = await call(feed, store, name="Ryan", run_id="run-1")
    assert first["banked_prototypes"] == 0
    done = await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    assert done["ok"] is True and done["banked_prototypes"] == 0
    assert entity(store, "id:Ryan")["label"] == "Ryan"


# --------------------------------------------------------------------------
# 9. what the model and the room block see
# --------------------------------------------------------------------------


async def test_a_provisional_name_renders_as_probably_ryan(feed, store):
    from brain.context.blocks import render_room

    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    now = time.time()
    room = {"ts": now, "camera_ok": True, "people": 0, "unknowns": 1}
    rows = [{"key": "anon:abc123", "kind": "person", "label": None,
             "last_seen": now, "confidence": 0.9}]
    pending = {e["entity_key"]: e["name"]
               for e in enrolment_tool.read_provisional(store, now=now).values()}
    assert "probably Ryan" in render_room(room, rows, now=now, provisional=pending)
    # Without the pending map it is the bare key, as it was before enrolment.
    assert "probably" not in render_room(room, rows, now=now)


async def test_once_confirmed_the_room_block_simply_says_the_name(feed, store):
    from brain.context.blocks import render_room

    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    now = time.time()
    room = {"ts": now, "camera_ok": True, "people": 1, "unknowns": 0}
    # Both rows, which is what the store holds. One line comes out.
    rows = [dict(entity(store, "id:Ryan"), last_seen=now),
            dict(entity(store, "anon:abc123"), last_seen=now)]
    rendered = render_room(room, rows, now=now)
    assert "Ryan" in rendered and "probably" not in rendered
    assert rendered.count("- Ryan (person)") == 1
    assert "anon:abc123" not in rendered


async def test_every_call_leaves_one_ledger_row_saying_what_it_did(feed, store):
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    events = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
              for r in store.query("ledger", order="id asc")]
    kinds = [e["event"] for e in events]
    assert kinds == ["enrol_face.provisional", "enrol_face.confirmed"]
    assert all(e["family"] == "enrolment" for e in events)
    assert events[-1]["enrolled_by"] == "conversation"


# --------------------------------------------------------------------------
# 10. what happens to the name on perception's side (B.3)
# --------------------------------------------------------------------------


async def test_the_wake_for_a_returning_known_person_is_arrival_then_the_label():
    """The brief says `arrival:ryan`. The code says `f"arrival:{entity.identity}"`
    (`perception/people.py:_maybe_arrival_wake`) and `entity.identity` is the
    gallery label VERBATIM -- so the real string is `arrival:Ryan` when the label
    is `Ryan`. The case is the enrolled name's, not lowered anywhere.
    """
    from brain.mind_loop.presence import vocabulary
    from perception.people import PeopleModel, PersonEntity
    from perception.persons import Wake

    model = PeopleModel()
    person = PersonEntity(key="id:Ryan", track_id="t1", first_seen=0.0, last_seen=10.0,
                          identity="Ryan", pid="abc123", status="known")
    model.entities[person.key] = person
    model._maybe_arrival_wake(person, 10.0)
    assert [w["kind"] for w in model.wakes] == ["arrival:Ryan"]

    text, directive = vocabulary("arrival:Ryan", {})
    assert "Ryan just arrived" in text and "Greet Ryan" in directive

    # And what it replaces, which is what Ryan got on 2026-09-11.
    assert Wake(pid="abc123", dwell_s=20.0, at=0.0).kind == "unknown:abc123:dwell"
    before, _ = vocabulary("unknown:abc123:dwell", {"dwell_s": 20.0})
    # Task 32 D.2: this used to read "Someone you do not recognise". That made
    # the wake about a STRANGER, and the wake stopped applying the moment the
    # model decided it knew who it was talking to. It is about the FACE now.
    assert "face you have not registered" in before and "[LOOK:abc123]" in before
    assert "do not recognise" not in before


async def test_the_room_writer_no_longer_erases_a_name_it_did_not_write(store):
    """The defect that made the whole design impossible until it was fixed.

    `room.entity_rows` wrote `label: entity.identity` unconditionally, and
    `Store.set` writes every column it is given -- so the room heartbeat wrote
    NULL over `anon:<pid>.label` every 5 s, which is the exact row `enrol_face`
    names. The name survived about five seconds.
    """
    import types

    from perception.people import PersonEntity
    from perception.room import ENTITY_KIND, IDENTITY_TF, RoomStage

    stranger = PersonEntity(key="anon:abc123", track_id="t1", first_seen=0.0,
                            last_seen=10.0, identity=None, pid="abc123")
    named = PersonEntity(key="id:Ryan", track_id="t2", first_seen=0.0,
                         last_seen=10.0, identity="Ryan", pid="def456",
                         status="known")
    fake = types.SimpleNamespace(
        persons=types.SimpleNamespace(people=types.SimpleNamespace(
            entities={stranger.key: stranger, named.key: named},
            identity_last_seen={})),
        _frame_w=1920.0,
        #: Task 113 B.2 gave `entity_rows` the pose half, so a stand-in for
        #: `RoomStage` has to answer for it. `(None, None)` is the no-pose path
        #: -- a body that is not reporting, which is most runs -- and it is the
        #: right one here because this test is about the LABEL column and must
        #: not start depending on a head pose to say what it says.
        _head_pose=lambda wall: (None, None))
    rows = RoomStage.entity_rows(fake, {}, mono=10.0, wall=1_700_000_000.0)

    assert "label" not in rows["anon:abc123"], "a stranger's row must not touch the column"
    assert rows["id:Ryan"]["label"] == "Ryan", "a named row still carries its name"
    assert rows["anon:abc123"]["kind"] == ENTITY_KIND
    assert rows["anon:abc123"]["frame"] == IDENTITY_TF

    # The regression, against real SQL: the enrolled label survives the write.
    store.set("entities", "anon:abc123",
              {"kind": "person", "label": "Ryan", "enrolled_by": "conversation"},
              writer="brain.tools.enrolment")
    store.set("entities", "anon:abc123", rows["anon:abc123"], writer="perception.room")
    assert store.get("entities", "anon:abc123")["label"] == "Ryan"
    # And the old shape is what it would have done.
    store.set("entities", "anon:abc123", {**rows["anon:abc123"], "label": None},
              writer="perception.room")
    assert store.get("entities", "anon:abc123")["label"] is None


async def test_perception_re_reads_the_gallery_while_it_is_still_running(feed, store):
    """"within the session", not "at the next restart".

    `FaceStage` loaded the gallery once in `__init__` and never again, so before
    this a name written by `enrol_face` reached perception's eyes only when the
    process was restarted -- which would have made the live check meaningless.
    """
    from perception.faces_stage import FaceStage

    key = "anon:abc123"
    base, _ = _bank(store, key)
    store.set("entities", key, {"kind": "person", "face_person_id": "abc123"},
              writer="perception.persons")

    stage = FaceStage(detector=object(), embedder=None, embed=False, query=store.query)
    assert stage.gallery.is_empty, "nobody is named yet"

    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")

    assert stage.gallery.is_empty, "and the running process has not looked yet"
    assert stage.reload_gallery() is True
    assert stage.counters()["gallery_reloads"] == 1
    match = stage.gallery.match(base)
    assert match is not None and match.label == "Ryan"


async def test_a_reload_that_comes_back_empty_does_not_un_know_everyone(store):
    """`load_gallery` returns an EMPTY gallery when the store cannot be read, so
    a swallowed failure would silently forget every enrolled person mid-run."""
    from perception.faces_stage import FaceStage

    key = "anon:abc123"
    base, _ = _bank(store, key)
    store.set("entities", key,
              {"kind": "person", "label": "Ryan", "enrolled_by": "conversation"},
              writer="brain.tools.enrolment")
    stage = FaceStage(detector=object(), embedder=None, embed=False, query=store.query)
    assert not stage.gallery.is_empty

    def broken(*args, **kwargs):
        raise RuntimeError("socket went away")

    stage._query = broken
    assert stage.reload_gallery() is False
    assert stage.gallery.match(base) is not None, "the gallery it had is kept"


async def test_the_sixty_second_pass_saves_the_bank_then_re_reads_the_names():
    """The order is the point: the pass that banks a person is the pass that can
    name them. `perception/tick.py:consolidate_hook`."""
    from perception.tick import consolidate_hook

    calls: list[str] = []

    class Saver:
        def save(self, ledger, now):
            calls.append(f"save:{now}")

    class Faces:
        def reload_gallery(self):
            calls.append("reload")
            return True

    consolidate_hook(Saver(), object(), Faces(), persist=True)(60.0)
    assert calls == ["save:60.0", "reload"]

    calls.clear()
    consolidate_hook(Saver(), object(), Faces(), persist=False)(60.0)
    assert calls == ["reload"], "no persistence still re-reads the names"


async def test_the_hook_is_what_the_anonymous_ledger_calls_on_its_sixty_second_pass():
    """The seam itself: `AnonLedger` fires `on_consolidate` once per
    `CONSOLIDATE_EVERY_S`, and a hook that raises costs a save, never a tick."""
    from perception.persons import CONSOLIDATE_EVERY_S, AnonLedger

    fired: list[float] = []
    ledger = AnonLedger(now=0.0, on_consolidate=fired.append)
    ledger.assign_tick([], 1.0)
    assert fired == [], "not yet due"
    ledger.assign_tick([], CONSOLIDATE_EVERY_S + 1.0)
    assert len(fired) == 1

    ledger.on_consolidate = lambda now: (_ for _ in ()).throw(RuntimeError("store down"))
    ledger.assign_tick([], 2 * CONSOLIDATE_EVERY_S + 2.0)   # must not raise


async def test_two_strangers_proposed_under_one_name_confirm_the_later_one(feed, store):
    """Two single-person moments, both answering "Ryan". The confirmation
    belongs to the one just said back -- the LAST proposed -- not to whichever
    landed in the row first."""
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    write_feed(feed, [face("def456", track_id=2)])
    await call(feed, store, name="Ryan", run_id="run-2")

    done = await call(feed, store, name="Ryan", confirmed=True, run_id="run-3")
    assert done["ok"] is True and done["pid"] == "def456"
    assert entity(store, "id:Ryan")["label"] == "Ryan"
    assert entity(store, "id:Ryan")["face_person_id"] == "def456"
    assert entity(store, "anon:def456")["merged_into"] == "id:Ryan"
    assert entity(store, "anon:abc123") is None, "the earlier guess is still a guess"


# --------------------------------------------------------------------------
# 11. the names the tool will not take from one hearing (task 33 E.1.3)
#
# `bb7cf7c` pinned the hole: at 20:23:52Z on 2026-09-12 the model called
# `enrol_face({"name": "anon"})` and NOTHING refused it. `brain/tools/
# reserved_names.py` is the filter that now does, in two halves that behave
# differently -- the placeholder words are refused always, the robot's own
# names are refused once and taken when the same person says them again.
# --------------------------------------------------------------------------


def ledger(store):
    """Every accounting row this tool wrote, oldest first."""
    return [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]


def untouched(store) -> bool:
    """No provisional row, no refusal row, no entity. Nothing was written."""
    return (store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY) is None
            and store.get("state", enrolment_tool.REFUSED_STATE_KEY) is None
            and entity(store, "anon:abc123") is None)


async def test_the_20_23_52z_call_is_refused_before_any_row_is_touched(feed, store):
    """**THE CALL THE FINDING WAS ABOUT**, verbatim, against a real store.

    `enrol_face({"name": "anon"})`, 2026-09-12 20:23:52Z, model straight to the
    tool. Refused, with a reason it can say, and with the store in exactly the
    state it was in before the call -- no provisional, no `anon:<pid>` row, no
    label. The one thing it leaves is the ledger row saying it was asked.
    """
    write_feed(feed, [face("abc123")])        # a real person, really attentive
    result = await call(feed, store, name="anon")

    assert result["ok"] is False
    assert result["status"] == "refused" and result["insistable"] is False
    assert "anon" in result["error"]
    assert untouched(store), "a refusal must not write anything"

    rows = ledger(store)
    assert [r["event"] for r in rows] == ["enrol_face.refused"]
    assert rows[0]["name"] == "anon" and rows[0]["rule"] == "placeholder"
    assert rows[0]["insistable"] is False


async def test_anon_is_refused_twice_and_is_never_accepted(feed, store):
    """Insisting is not evidence when the word is a placeholder. Saying `anon`
    again is the same mistake twice, and the reason string does not invite it."""
    write_feed(feed, [face("abc123")])
    first = await call(feed, store, name="anon", run_id="run-1")
    second = await call(feed, store, name="Anonymous", run_id="run-2")
    third = await call(feed, store, name="anon", confirmed=True, run_id="run-3")

    assert not (first["ok"] or second["ok"] or third["ok"])
    assert untouched(store)
    assert [r["event"] for r in ledger(store)] == ["enrol_face.refused"] * 3
    # And it never told the model to try again -- it told it the opposite.
    assert "Do not call this again" in first["error"]


@pytest.mark.parametrize("bad", [
    "anon", "anonymous", "unknown", "Stranger", "person", "someone", "somebody",
    "nobody", "user", "guest", "human", "visitor", "friend",
    "anon450ed9", "Anon-2",                 # the prefix rule
    "Q", "x",                               # the single-letter rule
])
async def test_a_placeholder_is_not_a_name_however_it_is_spelled(feed, store, bad):
    write_feed(feed, [face("abc123")])
    result = await call(feed, store, name=bad)
    assert result["ok"] is False, bad
    assert result["insistable"] is False
    assert untouched(store), bad


async def test_the_robots_own_name_is_refused_once_then_taken_on_insistence(feed, store):
    """**THE `Rich` PROBLEM, AND THE SHAPE THAT SOLVES IT.**

    `Rich` is how the speech-to-text wrote "Reachy" on 2026-09-11, and it is
    also a name a man has. Refused the first time, with a reason that asks him
    to say it again; taken the second time. It costs a real Rich one sentence
    and costs a mishearing everything, because nobody insists on a mishearing.
    """
    write_feed(feed, [face("abc123")])

    refused = await call(feed, store, name="Rich", run_id="run-1")
    assert refused["ok"] is False
    assert refused["insistable"] is True and refused["rule"] == "robot-name"
    assert "my own name" in refused["error"]
    assert "again" in refused["error"], "the refusal must ask him to insist"
    assert entity(store, "anon:abc123") is None
    assert store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY) is None, \
        "a refused name is not a provisional"

    insisted = await call(feed, store, name="Rich", run_id="run-2")
    assert insisted["ok"] is True and insisted["status"] == "provisional"
    assert insisted["insisted"] is True
    assert insisted["renders_as"] == "probably Rich"

    kept = await call(feed, store, name="Rich", confirmed=True, run_id="run-3")
    assert kept["ok"] is True and kept["status"] == "enrolled"
    assert entity(store, "id:Rich")["label"] == "Rich"


async def test_the_model_cannot_insist_on_the_persons_behalf_in_one_turn(feed, store):
    """**A SECOND STATEMENT IS A SECOND TURN.** Task 35.

    The rule is that a PERSON says the name again. If a second CALL satisfied
    it, a model that ignores what it was told could make both calls on one turn
    and write a provisional from ONE human sentence -- the exact state the list
    exists to prevent, reachable by a model that simply does not do as it is
    told. That is not theoretical: the `anon` enrolment of 2026-09-12 at
    20:23:52Z was two calls on one run, and the only thing that stopped a
    permanent label was `_confirm`'s same-run rule catching the second.

    This is that same rule on the other half of the tool, by the same
    comparison: an insistence must be a later run than the refusal, exactly as
    a confirmation must be a later run than the proposal.
    """
    write_feed(feed, [face("abc123")])

    first = await call(feed, store, name="Rich", run_id="run-1")
    again = await call(feed, store, name="Rich", run_id="run-1")

    assert first["ok"] is False and again["ok"] is False
    assert again["same_run"] is True, "the row says why this one was refused"
    assert "already asked once on this turn" in again["error"]
    assert "the PERSON saying it again" in again["error"]
    assert store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY) is None, \
        "one human sentence never becomes a provisional"
    assert entity(store, "anon:abc123") is None

    # The refusal row is the FIRST one still: a repeat does not refresh the
    # 600 s, so a model calling in a loop cannot keep its own refusal alive.
    remembered = enrolment_tool.read_refusals(store, now=time.time())["abc123"]
    assert remembered["rich"]["run_id"] == "run-1"
    assert [r["event"] for r in ledger(store)] == ["enrol_face.refused"] * 2
    assert ledger(store)[1]["same_run"] is True
    assert ledger(store)[0].get("same_run") is None

    # And the person's own second sentence, a turn later, still takes it.
    taken = await call(feed, store, name="Rich", run_id="run-2")
    assert taken["ok"] is True and taken["insisted"] is True


async def test_the_refusal_row_and_the_insistence_row_are_told_apart(feed, store):
    """Two rows, and a reader can say which is which without inferring from
    timing: `enrol_face.refused` is the first statement, and the provisional
    row that follows carries `insisted: true` and the rule it overrode."""
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Rich", run_id="run-1")
    await call(feed, store, name="Rich", run_id="run-2")

    rows = ledger(store)
    assert [r["event"] for r in rows] == ["enrol_face.refused",
                                          "enrol_face.provisional"]
    assert rows[0]["insistable"] is True and rows[0]["rule"] == "robot-name"
    assert rows[1]["insisted"] is True
    assert rows[1]["rule"] == "robot-name" and rows[1]["accepted_on"] == "insistence"


async def test_an_ordinary_name_says_it_was_not_insisted_on(feed, store):
    """The flag is on every provisional row, not only the interesting ones, so
    `insisted: false` means "nobody had to argue" and not "old row"."""
    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name="Ryan"))["insisted"] is False
    assert ledger(store)[0]["insisted"] is False


async def test_insistence_is_the_same_name_and_not_merely_another_one(feed, store):
    """"Rich" then "Reggie" is a speech-to-text trying twice, not a person
    insisting. Both are refused; neither counts as the other's second hearing."""
    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name="Rich", run_id="run-1"))["ok"] is False
    assert (await call(feed, store, name="Reggie", run_id="run-2"))["ok"] is False
    assert store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY) is None
    assert entity(store, "anon:abc123") is None


@pytest.mark.parametrize("second", ["RICH", "rich", "  Rich  ", "Ri-ch"])
async def test_case_and_punctuation_do_not_break_insistence(feed, store, second):
    """The memory is keyed on `reserved_names.squeeze`, the same normalisation
    the set is matched with, so "Rich" and "RICH" are one name said twice and
    the man does not have to be consistent about his own capitals."""
    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name="Rich", run_id="run-1"))["ok"] is False
    again = await call(feed, store, name=second, run_id="run-2")
    assert again["ok"] is True and again["insisted"] is True


async def test_a_name_the_robot_could_not_greet_never_reaches_the_list(feed, store):
    """**`"rich."` is refused, but by `NAME_RE` and not by this list.**

    The normalisation the list matches on strips punctuation, so on paper
    `"Rich"` then `"rich."` is one name said twice. It never gets that far: a
    trailing full stop fails `NAME_RE`, which is `presence.NAME_RE`, which is
    what decides whether `arrival:<name>` can be spoken at all -- and that is
    true of `"Ryan."` exactly as much as of `"rich."`. So the shape gate
    answers first, with its own message and no ledger row, and the model is
    told how to spell a name rather than told about a list. Recorded because
    the two normalisations genuinely differ and somebody will one day read the
    list and expect `"rich."` to count as insistence.
    """
    write_feed(feed, [face("abc123")])
    shaped = await call(feed, store, name="rich.")
    assert shaped["ok"] is False
    assert "status" not in shaped, "not a list refusal"
    assert "at most three words" in shaped["error"]
    assert ledger(store) == [], "a malformed argument is not a conversation event"


async def test_one_persons_refusal_is_not_another_persons_insistence(feed, store):
    """**"The same person" means the same pid, not merely the same session.**
    Two people in a room must not be able to insist on each other's behalf."""
    write_feed(feed, [face("abc123")])
    assert (await call(feed, store, name="Rich", run_id="run-1"))["ok"] is False

    write_feed(feed, [face("def456", track_id=2)])          # a different person
    second = await call(feed, store, name="Rich", run_id="run-2")
    assert second["ok"] is False, "the other person's refusal is not his to spend"
    assert second["insistable"] is True
    assert entity(store, "anon:def456") is None

    # And his own second statement is still his: it is taken.
    assert (await call(feed, store, name="Rich", run_id="run-3"))["insisted"] is True


async def test_another_conversations_refusal_is_not_this_ones_to_spend(feed, store):
    """Session-scoped for the reason `_propose`'s cross-session rule exists: a
    refusal heard in another conversation is not evidence about this one."""
    write_feed(feed, [face("abc123")])
    first = await call(feed, store, name="Rich", run_id="run-1", session_id="reachy")
    assert first["ok"] is False
    second = await call(feed, store, name="Rich", run_id="run-2",
                        session_id="reachy-iv")
    assert second["ok"] is False, "the inner voice does not inherit his insistence"
    assert entity(store, "anon:abc123") is None


async def test_a_refusal_does_not_outlive_the_conversation(feed, store):
    """Insisting is something a person does a sentence later, not something a
    stale row does for them an hour after they left. The refusal expires on the
    provisional TTL, and then the next statement is a first statement again."""
    built = tool(feed, enrolment_provisional_ttl_s=0.0)
    write_feed(feed, [face("abc123")])
    assert (await built.executor({"name": "Rich"}, ctx(store, run_id="run-1")))["ok"] is False
    later = await built.executor({"name": "Rich"}, ctx(store, run_id="run-2"))
    assert later["ok"] is False, "an expired refusal is not a remembered one"
    assert entity(store, "anon:abc123") is None


async def test_the_two_reasons_are_two_strings_and_must_stay_so(feed, store):
    """The placeholder refusal must not invite a restatement -- no restatement
    of `anon` is ever taken, and a model told to try again would spend the
    conversation trying. The robot-name refusal must invite exactly that."""
    from brain.tools import reserved_names

    final = reserved_names.refusal_for("anon").message("anon")
    insistable = reserved_names.refusal_for("Rich").message("Rich")
    assert final != insistable
    assert "it will not be taken" in final
    assert "tell you again" in insistable and "call this again" in insistable
    # Both name the word, so a person hears which word was refused and can say
    # "no, that is actually my name".
    assert '"anon"' in final and '"Rich"' in insistable


async def test_the_robot_names_cover_the_wake_consumers_own_set():
    """`reserved_names.ROBOT_NAMES` is duplicated from
    `enrolment_wake.ROBOT_NAMES` rather than imported (the tools package does
    not pull in the turn machinery). Pinned here: a name the extraction drops
    is a name this tool will not take from one hearing either."""
    from brain.tools import reserved_names
    from brain.turn import enrolment_wake

    mine = {reserved_names.squeeze(e.word) for e in reserved_names.ROBOT_NAMES}
    assert enrolment_wake.ROBOT_NAMES <= mine
    assert "rich" in mine and "rich" not in enrolment_wake.ROBOT_NAMES


async def test_what_the_list_costs_a_real_person_is_written_down():
    """**`Rich` and `Reggie` are real given names.** The cost is recorded beside
    the word, not only in a commit message, and `costs()` makes it queryable so
    that removing the word removes the record of what it cost, deliberately."""
    from brain.tools import reserved_names

    listed = dict(reserved_names.costs())
    assert "Rich" in listed and "Reggie" in listed
    assert "real given name" in listed["Rich"]
