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
    assert second["entity_key"] == "anon:abc123"

    row = entity(store, "anon:abc123")
    assert row["kind"] == "person"
    assert row["label"] == "Ryan"
    assert row["enrolled_by"] == "conversation"
    assert enrolment_tool.read_provisional(store, now=time.time()) == {}, "no longer pending"


async def test_a_name_heard_once_on_one_turn_can_never_enrol_by_itself(feed, store):
    """"Rich" for "Reachy", 2026-09-11. One utterance is one run, and the
    confirmation has to be a second turn or it is not a confirmation."""
    write_feed(feed, [face("abc123")])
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

    entity_writes = [w for w in writes if w[0] == "entities"]
    assert len(entity_writes) == 1
    _, key, value, writer = entity_writes[0]
    ENROLMENT.check("set", {"table": "entities", "key": key, "value": value})
    assert set(value) == {"kind", "label", "enrolled_by"}
    assert writer == enrolment_tool.WRITER

    # And the ceiling is real: the pid is perception's column, not this one's.
    with pytest.raises(WriteRefused):
        ENROLMENT.check("set", {"table": "entities", "key": key,
                                "value": {"kind": "person", "face_person_id": "abc123"}})


async def test_enrolled_by_is_the_columns_check_constrained_value(feed, store):
    assert enrolment_tool.ENROLLED_BY == "conversation"
    write_feed(feed, [face("abc123")])
    await call(feed, store, name="Ryan", run_id="run-1")
    await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    # Migration 0011's CHECK would have rejected anything else at the insert.
    assert entity(store, "anon:abc123")["enrolled_by"] == "conversation"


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

    The label goes on the `anon:<pid>` row because that row OWNS THE BANK --
    `load_gallery` joins `face_prototypes.person_key` to the entity key, so a
    label written on any other key is a named person with no vectors, which
    matches no face ever.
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
    gallery = load_gallery(store.query)
    assert not gallery.is_empty
    match = gallery.match(base)
    assert match is not None and match.label == "Ryan" and match.key == key


async def test_the_banked_count_is_reported_and_never_gated(feed, store):
    """Part A.2 saves the bank on the 60 s consolidate pass, so a person named
    in their first minute legitimately has zero rows yet and must still be
    named -- the pass that banks them is the pass that reloads the gallery."""
    write_feed(feed, [face("abc123")])
    first = await call(feed, store, name="Ryan", run_id="run-1")
    assert first["banked_prototypes"] == 0
    done = await call(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    assert done["ok"] is True and done["banked_prototypes"] == 0
    assert entity(store, "anon:abc123")["label"] == "Ryan"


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
    row = dict(entity(store, "anon:abc123"))
    rendered = render_room(room, [row], now=now)
    assert "Ryan" in rendered and "probably" not in rendered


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
        _frame_w=1920.0)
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
    assert entity(store, "anon:def456")["label"] == "Ryan"
    assert entity(store, "anon:abc123") is None, "the earlier guess is still a guess"
