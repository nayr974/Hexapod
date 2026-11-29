"""The voice is the face in front of me, and the room stops asking. Task 32 C.

Two failures from 2026-09-12 02:37, and one test each:

  * nothing tied "I'm Ryan" to the person in frame -- the turn carried a
    diarizer tag and the room carried a pid and no row said they were the same
    human (Part C.1, `brain/turn/binder.py`);
  * the room block said `1 person (0 known, 1 unidentified).` on every single
    voice turn, and *that standing count did the work of an instruction* --
    nothing in `prompts/` ever told the robot to ask for a name (Part C.2,
    `brain/context/blocks.py`).

`test_three_turns_from_a_stranger_never_re_ask_after_the_wake` is the one the
brief asks for by name, and it runs the whole path: a real `Store`, a real
`faces.json`, the real `enrol_face` tool, a real `ContextAssembler` over the
repo's own `prompts/`, and the real `RunEngine` -- so what it asserts on is the
text that actually reached the model, not a render called by hand.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib
import time

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import render_room
from brain.gateway import TextDelta
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import enrolment as enrolment_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import binder as binder_mod

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

#: Task 34 Part C.2: `speaker_bindings` is keyed
#: `<speaker_epoch>:<turn_seq>:<speaker_N>`, because the diarizer's id cannot
#: be relied on across an utterance boundary. Every turn below carries an
#: epoch, which is what every live voice turn has carried since diarization
#: went on at 23:00:51Z; the key itself is tested in
#: `test_speaker_binding_key.py` and `test_turn_scoped_binding.py`.
EPOCH = "f3484d44"

#: `tests/rules/test_history.py`'s stub, verbatim: words / 0.75. Section 6
#: seals a region by hand and the arithmetic has to be checkable.
def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))

#: The sentence Part C.2 exists to delete, and the word it turned on.
OLD_HEAD = "(0 known, 1 unidentified)."
TALLY = "unidentified"


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def feed(tmp_path):
    return tmp_path / "faces.json"


def face(pid: str | None, *, attentive: bool = True, label: str | None = None,
         track_id: int = 1, status: str = "identifying") -> dict:
    """One `faces[]` entry in `faces_feed.FACE_FIELDS` order."""
    return {"track_id": track_id, "status": status, "label": label, "pid": pid,
            "attentive": attentive, "bbox": [10.0, 20.0, 100.0, 120.0],
            "landmarks": None}


def write_feed(path, faces, *, ts: float | None = None) -> float:
    at = time.time() if ts is None else ts
    path.write_text(json.dumps({
        "ts": round(at, 3), "camera": "new",
        "frame": {"w": 1920, "h": 1080}, "faces": list(faces),
    }))
    return at


def binder(path, **kw):
    return binder_mod.FaceSpeakerBinder(path, **kw)


class Gateway:
    """A `ModelGateway` stand-in that keeps every request it was handed."""

    def __init__(self, replies=()) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, request):
        self.requests.append(request)
        return self._run()

    async def _run(self):
        yield TextDelta(text=self.replies.pop(0) if self.replies else "mm.")

    async def aclose(self) -> None:
        pass

    def context(self) -> str:
        """Every message of the last request, as one blob of text."""
        return "\n".join(str(m.get("content") or "") for m in self.requests[-1].messages)


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


def engine_for(store, feed, gateway=None, *, assembler=None, **kw):
    return RunEngine(
        store=store,
        gateway=gateway or Gateway(),
        broadcast=kw.pop("sink", Sink()),
        clock=ManualClock(1_000.0),
        assembler=assembler,
        face_binder=binder(feed),
        **kw,
    )


def last_user_seq(store, session="reachy") -> int:
    """The `turn_seq` of the newest user turn -- half of this turn's key."""
    rows = store.query("turns", where={"session_id": session, "role": "user"},
                       order="turn_seq desc", limit=1)
    return int(rows[0]["turn_seq"]) if rows else 0


def bindings(store, speaker="speaker_0", epoch=EPOCH, seq=None):
    """The binding for one turn. Newest when no turn is named.

    Part C.2: there is a row per turn, so "the binding" is only a question
    with a turn attached to it.
    """
    if seq is not None:
        return store.get("speaker_bindings", f"{epoch}:{seq}:{speaker}")
    rows = [r for r in store.query("speaker_bindings")
            if r["key"].startswith(f"{epoch}:") and r["key"].endswith(f":{speaker}")]
    return rows[-1] if rows else None


def ledger(store, event: str) -> list[dict]:
    out = []
    for row in store.query("ledger"):
        payload = row["json"]
        payload = json.loads(payload) if isinstance(payload, str) else payload
        if payload.get("event") == event:
            out.append(payload)
    return out


async def enrol(feed, store, *, name, confirmed=False, run_id="run-1",
                session_id="reachy"):
    cfg = dataclasses.replace(ToolsConfig.from_env({}),
                              enrolment_faces_path=str(feed))
    tool = enrolment_tool.build(cfg)[0]
    return await tool.executor(
        {"name": name, **({"confirmed": True} if confirmed else {})},
        ToolContext(store=store, session_id=session_id, run_id=run_id),
    )


# --------------------------------------------------------------------------
# 1. the rule itself, with one person and with two (Part D.1)
# --------------------------------------------------------------------------


async def test_one_attentive_person_in_frame_is_the_speaker(feed):
    write_feed(feed, [face("p1")])
    decision = binder(feed).look()
    assert decision.outcome == binder_mod.BOUND and decision.bound
    assert (decision.pid, decision.name, decision.faces) == ("p1", "", 1)


async def test_two_in_frame_bind_nothing_and_say_it_is_the_pis(feed):
    """The brief, verbatim: "Two people in frame: no binding from the face
    alone ... Record that case as the Pi-side list's and leave it unbound. Do
    not invent a heuristic." """
    write_feed(feed, [face("p1", track_id=1), face("p2", track_id=2)])
    decision = binder(feed).look()
    assert decision.outcome == binder_mod.CROWD
    assert decision.bound is False
    assert (decision.pid, decision.name) == ("", "")
    assert decision.faces == 2
    assert "direction of arrival" in decision.reason
    assert "Pi-side" in decision.reason


async def test_a_face_looking_away_is_not_in_frame_for_this(feed):
    """Attention is rules 3's yaw ratio and `faces.json` carries the flag; it
    is read, never recomputed (`enrolment.attentive_people`)."""
    write_feed(feed, [face("p1", attentive=False)])
    assert binder(feed).look().outcome == binder_mod.NOBODY
    # and a track with no pid is nobody to bind to: the pid IS the person
    write_feed(feed, [face(None)])
    assert binder(feed).look().outcome == binder_mod.NOBODY


async def test_a_named_face_binds_its_name_as_well_as_its_pid(feed):
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    decision = binder(feed).look()
    assert (decision.pid, decision.name) == ("p1", "Ryan")


async def test_the_snapshot_is_only_good_for_the_1_5_s_rules_12_gives(feed):
    """`enrolment.FACES_STALE_S`, which is rules 12's own number and the one
    `console/api.FACES_STALE_S` already refuses to serve past."""
    assert binder_mod.FACES_STALE_S == 1.5
    now = time.time()
    write_feed(feed, [face("p1")], ts=now - 1.4)
    assert binder(feed).look(now).outcome == binder_mod.BOUND
    write_feed(feed, [face("p1")], ts=now - 1.6)
    assert binder(feed).look(now).outcome == binder_mod.UNREADABLE
    # and a feed that is not there at all is "I cannot see", not "nobody here"
    feed.unlink()
    stale = binder(feed).look(now)
    assert stale.outcome == binder_mod.UNREADABLE and stale.bound is False


async def test_confidence_is_what_is_left_of_the_freshness_window(feed):
    """Rules 12 gives a threshold and no number; this mapping is a convention
    and is recorded as one in `brain/turn/binder.py`."""
    assert binder_mod.confidence_for(0.0) == 1.0
    assert binder_mod.confidence_for(0.75) == 0.5
    assert binder_mod.confidence_for(1.5) == 0.0
    assert binder_mod.confidence_for(99.0) == 0.0


# --------------------------------------------------------------------------
# 2. what the engine writes (the pid's column, which nobody wrote before)
# --------------------------------------------------------------------------


async def test_a_voice_turn_from_one_unknown_writes_the_pid_and_no_name(store, feed):
    write_feed(feed, [face("p1")])
    sink = Sink()
    engine = engine_for(store, feed, sink=sink)
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    row = bindings(store)
    assert row["face_id"] == "p1", "the column the schema has always had, finally written"
    assert row["bound_by"] == "face"
    assert row["name"] is None, "a pid is not a name; label_for must not read one"
    assert engine.label_for("speaker_0", EPOCH, last_user_seq(store)) == "speaker_0"
    assert sink.of("speaker_relabel") == [], "no new label, so nothing to relabel"
    assert sink.of("user_message")[0]["label"] == "speaker_0"


async def test_a_voice_turn_from_a_known_face_puts_the_name_on_this_turn(store, feed):
    """"When the person is enrolled the binding carries the name and the turn's
    `speaker` field reads it" -- via `label_for`, on the `user_message` frame
    of the very turn that was bound, which is why the bind happens before
    `_persist_user_turn`."""
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    sink = Sink()
    engine = engine_for(store, feed, sink=sink)
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    row = bindings(store)
    assert (row["name"], row["face_id"], row["bound_by"]) == ("Ryan", "p1", "face")
    assert 0.0 < row["confidence"] <= 1.0
    assert engine.label_for("speaker_0", EPOCH, last_user_seq(store)) == "Ryan"
    assert sink.of("user_message")[0]["label"] == "Ryan"
    assert sink.of("speaker_relabel")[0]["speaker"] == "speaker_0"


async def test_two_people_leave_the_row_alone_and_are_recorded_once(store, feed):
    write_feed(feed, [face("p1", track_id=1), face("p2", track_id=2)])
    engine = engine_for(store, feed)
    for i in range(3):
        await engine.submit(Turn(text=f"turn {i}", speaker="speaker_0", speaker_epoch=EPOCH))
        await engine.drain()
    assert bindings(store) is None, "no binding from the face alone"
    rows = ledger(store, "speaker_unbound")
    assert len(rows) == 1, "once per session, not once per turn"
    assert rows[0]["faces"] == 2 and rows[0]["pid"] is None
    assert "Pi-side" in rows[0]["reason"]


async def test_an_existing_name_is_not_erased_by_an_unnamed_face(store, feed):
    """Part B's defect 1 in another table: `Store.set` writes every column it
    is given, so the column you have nothing to say about is left out."""
    engine = engine_for(store, feed)
    # Part C.2: the console names the turn it is about, and here that is the
    # one about to arrive -- turn 1 of an empty session.
    engine.bind_speaker("reachy", "speaker_0", "Ryan", bound_by="console",
                        speaker_epoch=EPOCH, turn_seq=1)
    write_feed(feed, [face("p1")])
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    row = bindings(store)
    assert row["name"] == "Ryan", "the console said so; a pid does not unsay it"
    assert row["face_id"] == "p1"


async def test_the_row_is_per_turn_but_the_relabel_is_per_change(store, feed):
    """RRRobot's binder deduped the write (`binder/asd_binder.py:191`); Part
    C.2 dedupes only the FRAME.

    The row is this turn's evidence and nothing else can read it, so it is
    written on every turn -- otherwise turn 2 would render without his name
    even though he is still standing there. The `speaker_relabel` frame says a
    name CHANGED, and it did not, so it goes out once. So does the ledger row.
    """
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    sink = Sink()
    engine = engine_for(store, feed, sink=sink)
    for i in range(3):
        await engine.submit(Turn(text=f"turn {i}", speaker="speaker_0", speaker_epoch=EPOCH))
        await engine.drain()
    rows = store.query("speaker_bindings")
    assert len(rows) == 3, "one row per turn"
    assert len({r["key"] for r in rows}) == 3
    assert all(r["name"] == "Ryan" for r in rows), (
        "and every one of them names him, because the FACE named him every time")
    assert len(sink.of("speaker_relabel")) == 1
    assert len(ledger(store, "speaker_bound")) == 1
    assert [f["label"] for f in sink.of("user_message")] == ["Ryan"] * 3, (
        "which is the point: the name renders on every turn without any row "
        "being inherited")


async def test_nothing_is_bound_for_a_turn_nobody_spoke(store, feed):
    """A presence wake and the mind's deliveries set `via=None` and carry no
    speaker; a console-typed turn carries no speaker either."""
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    engine = engine_for(store, feed)
    await engine.submit(Turn(text="someone arrived", trigger="presence", via=None))
    await engine.drain()
    assert bindings(store) is None
    assert store.query("speaker_bindings") == []


async def test_a_brain_with_no_binder_is_byte_for_byte_the_old_one(store, feed):
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    engine = RunEngine(store=store, gateway=Gateway(), broadcast=Sink(),
                       clock=ManualClock(1_000.0))
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    assert store.query("speaker_bindings") == []
    assert engine.bind_speaker_to_face(
        Turn(text="x", speaker="speaker_0", speaker_epoch=EPOCH), turn_seq=1) is None


async def test_an_unreadable_snapshot_costs_the_binding_and_not_the_turn(store, feed):
    """There is no feed at all -- perception is not running."""
    sink = Sink()
    engine = engine_for(store, feed, sink=sink)
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    assert store.query("speaker_bindings") == []
    assert sink.of("run_state")[-1]["state"] == "final"


# --------------------------------------------------------------------------
# 3. the render, before and after enrolment (Part D.1)
# --------------------------------------------------------------------------


def room_row(*, now: float, people: int = 0, unknowns: int = 0, names=()):
    return {"ts": now, "camera_ok": True, "people": people,
            "unknowns": unknowns, "names": list(names)}


def person_row(key: str, label: str | None = None, *, now: float, age_s: float = 1.0):
    return {"key": key, "kind": "person", "label": label,
            "last_seen": now - age_s, "confidence": 0.9}


def head_of(block: str) -> str:
    return block.splitlines()[1]


async def test_an_unknown_is_a_person_not_yet_introduced_and_not_a_count():
    now = time.time()
    block = render_room(room_row(now=now, unknowns=1),
                        [person_row("anon:p1", now=now)], now=now)
    assert head_of(block) == "Seen 0 s ago. One person not yet introduced is here."
    assert TALLY not in block and OLD_HEAD not in block


async def test_the_render_before_and_after_enrolment(feed, store):
    """Part D.1's "the render before and after enrolment", end to end through
    the real tool and the real state row."""
    now = time.time()
    write_feed(feed, [face("p1")])
    room = room_row(now=now, unknowns=1)
    rows = [person_row("anon:p1", now=now)]

    before = render_room(room, rows, now=now)
    assert "One person not yet introduced is here." in before

    await enrol(feed, store, name="Ryan", run_id="run-1")
    pending = {e["entity_key"]: e["name"]
               for e in enrolment_tool.read_provisional(store, now=now).values()}
    provisional = render_room(room, rows, now=now, provisional=pending)
    assert "Probably Ryan is here." in head_of(provisional)
    assert "not yet introduced" not in provisional

    await enrol(feed, store, name="Ryan", confirmed=True, run_id="run-2")
    # TASK 34 PART C: THE NAME IS ON `id:Ryan` NOW, and `anon:p1` is retired
    # with a pointer to it. Both rows are handed to the render, which is what
    # the live store holds, and the render must make one person of them.
    named = [dict(store.get("entities", "id:Ryan"), last_seen=now - 1.0),
             dict(store.get("entities", "anon:p1"), last_seen=now - 1.0)]
    assert named[1]["merged_into"] == "id:Ryan" and named[1]["label"] is None
    # Perception's own count is still `unknowns: 1` here and will be for up to
    # 60 s -- the gallery reloads on the consolidate pass (Part B). The head
    # must not say "unidentified" for that minute.
    after = render_room(room, named, now=now)
    assert head_of(after) == "Seen 0 s ago. Ryan is here."
    assert "probably" not in after and TALLY not in after
    assert after.count("- Ryan (person)") == 1, "one person, one roster line"
    assert "anon:p1" not in after


async def test_a_name_on_a_row_nobody_has_seen_for_an_hour_names_nobody():
    """`entities` rows are never deleted -- the store has no delete and the ACL
    refuses a fifth method -- so the table holds every `anon:<pid>` the robot
    has ever met. A stranger in the room today must not inherit one."""
    now = time.time()
    block = render_room(room_row(now=now, unknowns=1),
                        [person_row("anon:old", "Ghost", now=now, age_s=3600.0)],
                        now=now)
    assert "Ghost" not in head_of(block)
    assert "One person not yet introduced is here." in block


async def test_the_head_never_tells_the_model_to_do_anything():
    """Part C.2: "never instruct the model to ask". Whatever is in the room."""
    now = time.time()
    cases = [
        (room_row(now=now), []),
        (room_row(now=now, unknowns=1), [person_row("anon:p1", now=now)]),
        (room_row(now=now, unknowns=2), [person_row("anon:p1", now=now),
                                         person_row("anon:p2", now=now)]),
        (room_row(now=now, people=1, names=["Ryan"], unknowns=1),
         [person_row("id:Ryan", "Ryan", now=now), person_row("anon:p2", now=now)]),
    ]
    for room, rows in cases:
        head = head_of(render_room(room, rows, now=now))
        assert TALLY not in head
        for word in ("ask", "introduce yourself", "find out", "should", "?"):
            assert word not in head.casefold(), head


# --------------------------------------------------------------------------
# 4. THE TEST THE BRIEF ASKS FOR BY NAME
# --------------------------------------------------------------------------


async def test_three_turns_from_a_stranger_never_re_ask_after_the_wake(store, feed):
    """Three turns from an unknown who gives a name; the model's context never
    carries the unidentified count as a standing prompt after the wake.

    This is 2026-09-12 02:37 replayed against the fixed render. The wake fires,
    the robot asks, he answers, it confirms, he assents -- and the room block
    is read off the store on every one of those turns by a real
    `ContextAssembler`, so what is asserted is the text that reached the model.
    """
    gateway = Gateway(["Hello -- I don't think we've met.", "Ryan, is that right?",
                       "Good to meet you, Ryan."])
    live = LiveBlockSource(store)
    assembler = ContextAssembler(PROMPTS, live=live)
    engine = engine_for(store, feed, gateway, assembler=assembler)

    def perception_writes(*, unknowns: int, people: int = 0, names=()):
        """One heartbeat of `state.room_now` and one `entities` row, in the
        shape `perception/room.py` writes them."""
        write_feed(feed, [face("p1")])
        store.set("state", "room_now",
                  {"json": room_row(now=time.time(), unknowns=unknowns,
                                    people=people, names=names)},
                  writer="test.perception")
        row = {"kind": "person", "last_seen": time.time(), "confidence": 0.9,
               "source": "fused", "frame": "map"}
        store.set("entities", "anon:p1", row, writer="test.perception")

    heads = []

    def context_after(turn: int) -> str:
        """The turn's context, checked for the tally the moment it is made.

        Asserted here, per turn, and not only at the end: this is the
        assertion Part C.2 exists for, and it must be the FIRST thing that
        fails if the old render ever comes back.
        """
        context = gateway.context()
        assert TALLY not in context, f"turn {turn} carried the unidentified count"
        assert OLD_HEAD not in context, f"turn {turn} carried the old head"
        heads.append(context)
        return context

    # Turn 1 -- the wake. He is a stranger and the robot may say so; this is
    # the one moment the asking belongs to (task 31 Part E's second gate).
    perception_writes(unknowns=1)
    await engine.submit(Turn(text="hi there", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    context_after(1)
    assert "One person not yet introduced" in heads[0]
    assert bindings(store)["face_id"] == "p1", "the answer will be HIS answer"

    # Turn 2 -- "I'm Ryan". The model calls the tool; the name is a guess.
    perception_writes(unknowns=1)
    result = await enrol(feed, store, name="Ryan", run_id="r-turn-2")
    assert result["ok"] and result["status"] == "provisional"
    await engine.submit(Turn(text="I'm Ryan", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    context_after(2)
    assert "Probably Ryan is here." in heads[1]

    # Turn 3 -- he assents, on a different run, so the name is kept.
    perception_writes(unknowns=1)
    done = await enrol(feed, store, name="Ryan", confirmed=True, run_id="r-turn-3")
    assert done["ok"] and done["status"] == "enrolled"
    await engine.submit(Turn(text="yes, that's right", speaker="speaker_0", speaker_epoch=EPOCH))
    await engine.drain()
    context_after(3)
    assert "Ryan is here." in heads[2] and "Probably" not in heads[2]

    # THE ASSERTION THE WHOLE OF PART C.2 IS FOR, stated once more over all
    # three turns together: not once did the context carry the standing tally
    # that made it re-ask. (Checked per turn above, so a regression fails on
    # the turn that caused it.)
    assert len(heads) == 3 and not any(TALLY in c or OLD_HEAD in c for c in heads)
    # And after the wake the stranger is gone from the context entirely: by
    # turn 2 he is somebody, whatever perception's own count still says.
    assert "not yet introduced" not in heads[1]
    assert "not yet introduced" not in heads[2]
    # Task 34 Part C: one entity per person. The name is on the surviving
    # `id:Ryan` row with the pid beside it, and `anon:p1` is retired with a
    # pointer rather than left standing as a second Ryan.
    survivor = store.get("entities", "id:Ryan")
    retired = store.get("entities", "anon:p1")
    assert survivor["label"] == "Ryan"
    assert survivor["face_person_id"] == "p1"
    assert survivor["enrolled_by"] == "conversation"
    assert retired["label"] is None and retired["merged_into"] == "id:Ryan"


# --------------------------------------------------------------------------
# 5. THE NAME REACHES THE MODEL, NOT THE DIARIZER'S TAG (task 40 gx10-1 Part B)
# --------------------------------------------------------------------------
#
# Measured live 2026-09-16: every one of Ryan's turns reached the model as
# `speaker_1: Hi Richie Robot`, while `speaker_bindings` carried one row per
# turn resolving him by face at 0.87-0.99 confidence. The brain resolved the
# identity and then discarded it at the prompt boundary, and the model
# narrated the tag back at him ("Ryan's voice confirmed from lipmotion
# match."). The binding was never the problem; the prompt's `speaker=` was.
#
# `ContextAssembler.build` renders `f"{speaker}: {user_text}"` and that render
# is right. What it is handed is what these tests pin: the BOUND NAME when
# this turn has a binding row, and the RAW TAG when it does not.


async def test_the_model_is_handed_the_bound_name_not_the_diarizer_tag(store, feed):
    """A bound turn reaches the model as `Ryan: ...`, never `speaker_1: ...`.

    The whole path: a real `faces.json` with a named face, the real binder,
    the real `ContextAssembler` over the repo's own `prompts/`, and the real
    `RunEngine` -- so the assertion is on the text the gateway was handed.
    """
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    gateway = Gateway(["mm."])
    assembler = ContextAssembler(PROMPTS, live=LiveBlockSource(store))
    engine = engine_for(store, feed, gateway, assembler=assembler)
    await engine.submit(Turn(text="Hi Richie Robot", speaker="speaker_1",
                             speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE))
    await engine.drain()

    assert bindings(store, "speaker_1")["name"] == "Ryan", "the binding is the premise"
    context = gateway.context()
    assert "Ryan: Hi Richie Robot" in context
    assert "speaker_1: Hi Richie Robot" not in context
    assert "speaker_1" not in context, "the tag reaches the model nowhere"


async def test_an_unbound_voice_keeps_its_label_in_the_prompt(store, feed):
    """Nobody in frame, so nothing is bound -- and `speaker_2:` is CORRECT.

    The fix is not "always show a name". An unknown voice the camera cannot
    attribute renders exactly as it does today, because that is the true
    thing to tell the model about it.
    """
    write_feed(feed, [])  # nobody attentive: the binder binds nothing
    gateway = Gateway(["mm."])
    assembler = ContextAssembler(PROMPTS, live=LiveBlockSource(store))
    engine = engine_for(store, feed, gateway, assembler=assembler)
    await engine.submit(Turn(text="who is that", speaker="speaker_2",
                             speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE))
    await engine.drain()

    assert bindings(store, "speaker_2") is None, "nothing bound, as designed"
    assert "speaker_2: who is that" in gateway.context()


async def test_an_unnamed_face_is_a_pid_and_the_pid_is_never_a_name(store, feed):
    """A bound row whose `name` column is empty still renders the tag.

    `bind_speaker_to_face` writes `face_id` for a face nobody has named and
    leaves `name` unwritten (`binder.py`, "what it binds"). The prompt must
    not fall through to the pid: `p1: hello` would put a tracker id in front
    of the model as a person's name.
    """
    write_feed(feed, [face("p1")])  # attentive, in frame, and unnamed
    gateway = Gateway(["mm."])
    assembler = ContextAssembler(PROMPTS, live=LiveBlockSource(store))
    engine = engine_for(store, feed, gateway, assembler=assembler)
    await engine.submit(Turn(text="hello", speaker="speaker_1",
                             speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE))
    await engine.drain()

    row = bindings(store, "speaker_1")
    assert row["face_id"] == "p1" and not row["name"]
    context = gateway.context()
    assert "speaker_1: hello" in context
    assert "p1: hello" not in context


async def test_the_stored_turn_row_keeps_the_raw_tag_the_key_is_built_from(store, feed):
    """Only the PROMPT changes. `turns.speaker` is the key's third field.

    The binding key is `<epoch>:<turn_seq>:<speaker_N>` and `turns.speaker` is
    where the third field comes from when a caller (`chat.bind`) has to find
    it. Rewriting the column to `Ryan` would break that join and orphan every
    binding row, so the column is asserted here beside the prompt that no
    longer matches it.
    """
    write_feed(feed, [face("p1", label="Ryan", status="known")])
    gateway = Gateway(["mm."])
    assembler = ContextAssembler(PROMPTS, live=LiveBlockSource(store))
    engine = engine_for(store, feed, gateway, assembler=assembler)
    await engine.submit(Turn(text="Hi Richie Robot", speaker="speaker_1",
                             speaker_epoch=EPOCH, via=binder_mod.VIA_VOICE))
    await engine.drain()

    seq = last_user_seq(store)
    row = store.query("turns", where={"session_id": "reachy", "role": "user"},
                      order="turn_seq desc", limit=1)[0]
    assert row["speaker"] == "speaker_1", "the stored column keeps the raw tag"
    assert store.get("speaker_bindings", f"{EPOCH}:{seq}:speaker_1")["name"] == "Ryan"
    # The wire keeps the tag too, with the name beside it in `label`
    # (contract 4.2/4.10) -- the frame was already right and is not touched.
    assert "Ryan: Hi Richie Robot" in gateway.context()


