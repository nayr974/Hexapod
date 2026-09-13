"""The binder's composite key, applied at all six sites. Task 34 Part C.

D.2 decided the shape and deliberately did not apply it: `speaker_bindings.key`
is `TEXT NOT NULL UNIQUE` with no CHECK, so `"<speaker_epoch>:<speaker_N>"`
fits with **no migration**, but the key is produced and consumed in six places
and "a half-applied change silently resolves nothing, which on this robot means
it asks your name again".

WHY IT IS URGENT AND NOT TIDY. Diarization went live at 23:00:51Z and 28 of 28
voice turns since carry a speaker and an epoch. The ids are positional and
session-local: Ryan's own turns at 02:43:50, 02:45:29 and 02:52:22 all read
`speaker_1`, with epochs `13046f51`, `d28f4e14` and `f3484d44` -- **one person,
three sockets, three different meanings of `speaker_1`**. Keyed on the bare tag
those three collapse into one row and the robot loses him on every rotation;
keyed on the pair they are three distinct bindings that cannot collide. That is
`test_ryans_three_epochs_are_three_bindings`, and it is the one to read first.

The six sites, each with a test here:

  1. `engine.bind_speaker`            -- the `chat.bind` write
  2. `engine.label_for`               -- the `user_message` frame's label
  3. `engine.bind_speaker_to_face`    -- the face binder's write
  4. `engine._binding_disagrees`      -- route 2's condition 4
  5. `mind.intentions.speaker_is_ryan`
  6. `console/api.py` `POST /api/speakers/{id}/relabel` (in
     `tests/contract/test_console_api.py`, where the route's rig already is)
"""

from __future__ import annotations

import json
import time

import pytest
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import binder as binder_mod

from mind import intentions as mind_intentions

#: Only the engine tests need a loop; the pure ones are marked individually
#: rather than by a module-wide `pytestmark`, which warns on every sync test.
asyncio_test = pytest.mark.asyncio

#: Ryan's real turns of 2026-09-13, from `turns.speaker` and
#: `turns.speaker_epoch`. Three sockets inside nine minutes.
RYANS_TURNS = (
    ("speaker_1", "13046f51"),   # 02:43:50Z
    ("speaker_1", "d28f4e14"),   # 02:45:29Z
    ("speaker_1", "f3484d44"),   # 02:52:22Z
)


# --------------------------------------------------------------------------
# the key itself
# --------------------------------------------------------------------------


def test_the_key_is_the_pair_and_a_bare_tag_is_not_a_key():
    assert binder_mod.binding_key("speaker_1", "f3484d44") == "f3484d44:speaker_1"
    assert binder_mod.binding_key("speaker_1", None) is None, (
        "fail-closed: a bare tag names a different person after every rotation")
    assert binder_mod.binding_key("speaker_1", "  ") is None
    assert binder_mod.binding_key("", "f3484d44") is None
    assert binder_mod.binding_key(None, None) is None
    assert binder_mod.binding_key("f3484d44:speaker_1", None) == "f3484d44:speaker_1", (
        "a whole key survives a round trip: the console hands them back")
    assert binder_mod.speaker_of_key("f3484d44:speaker_1") == "speaker_1"
    assert binder_mod.speaker_of_key("speaker_1") == "speaker_1"


def test_ryans_three_epochs_are_three_bindings():
    """THE ACCEPTANCE ARGUMENT, on the rows that already exist.

    Same tag, three sockets. If the key is right these are three distinct
    bindings and none of them collides; if it is wrong they collapse into one
    and the robot loses him on every rotation.
    """
    keys = [binder_mod.binding_key(tag, epoch) for tag, epoch in RYANS_TURNS]
    assert keys == ["13046f51:speaker_1", "d28f4e14:speaker_1", "f3484d44:speaker_1"]
    assert len(set(keys)) == 3, "three sockets, three keys"
    assert len({tag for tag, _ in RYANS_TURNS}) == 1, (
        "and one bare tag, which is exactly why the bare tag cannot be the key")


def test_the_minds_copy_of_the_key_is_the_brains():
    """The mind package declares no dependencies and cannot import the brain.

    So the function is duplicated and pinned equal here, the same way
    `tools/enrolment.NAME_RE` is pinned equal to `mind_loop/presence`'s. A
    divergence would mean the mint's speaker gate reading a key nothing writes.
    """
    assert mind_intentions.SPEAKER_KEY_SEP == binder_mod.SPEAKER_KEY_SEP
    cases = [("speaker_1", "f3484d44"), ("speaker_1", None), ("", "e"),
             ("f3484d44:speaker_1", None), (None, None), ("speaker_2", " ")]
    for speaker, epoch in cases:
        assert (mind_intentions.binding_key(speaker, epoch)
                == binder_mod.binding_key(speaker, epoch)), (speaker, epoch)


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def faces(tmp_path, *, pid="450ed9", label="", attentive=True, n=1):
    path = tmp_path / "faces.json"
    path.write_text(json.dumps({
        "ts": time.time(),
        "faces": [{"track_id": i, "status": "known" if label else "unknown",
                   "label": label, "pid": f"{pid}{i or ''}", "attentive": attentive,
                   "bbox": [1, 2, 3, 4], "landmarks": None} for i in range(n)],
    }))
    return path


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


def engine_for(store, feed=None, sink=None):
    return RunEngine(
        store=store,
        gateway=None,
        broadcast=sink or Sink(),
        clock=ManualClock(1_000.0),
        face_binder=None if feed is None else binder_mod.FaceSpeakerBinder(feed),
    )


# --------------------------------------------------------------------------
# site 1: bind_speaker
# --------------------------------------------------------------------------


@asyncio_test
async def test_bind_speaker_keys_on_the_pair_and_the_frame_keeps_the_tag(store):
    sink = Sink()
    engine = engine_for(store, sink=sink)
    frame = engine.bind_speaker("reachy", "speaker_1", "Ryan",
                                speaker_epoch="f3484d44")
    assert store.get("speaker_bindings", "f3484d44:speaker_1")["name"] == "Ryan"
    assert store.get("speaker_bindings", "speaker_1") is None
    assert frame["speaker"] == "speaker_1", (
        "contract 4.10: the frame carries the raw tag. The epoch is the "
        "store's key and never the wire's")
    assert sink.of("speaker_relabel")[-1]["speaker"] == "speaker_1"


@asyncio_test
async def test_bind_speaker_with_no_epoch_takes_one_from_the_turn_row(store):
    """`chat.bind` has no `speaker_epoch` field, and this is what we do about it.

    The brain minted the epoch itself and wrote it beside the tag on every
    turn, so "which socket was this tag on" is a question this store can
    answer. The newest turn of the session wins, because a vote is about the
    conversation happening now and the tag recurs across sockets by
    construction.
    """
    for seq, (tag, epoch) in enumerate(RYANS_TURNS, start=1):
        store.append("turns", {"session_id": "reachy", "turn_seq": seq,
                               "role": "user", "text": "hello",
                               "speaker": tag, "speaker_epoch": epoch},
                     writer="t")
    engine = engine_for(store)
    assert engine.bind_speaker("reachy", "speaker_1", "Ryan") is not None
    assert store.get("speaker_bindings", "f3484d44:speaker_1")["name"] == "Ryan", (
        "the newest epoch, which is the socket he is speaking on now")
    assert store.get("speaker_bindings", "13046f51:speaker_1") is None


@asyncio_test
async def test_bind_speaker_with_no_epoch_and_no_turn_writes_nothing(store):
    sink = Sink()
    engine = engine_for(store, sink=sink)
    assert engine.bind_speaker("reachy", "speaker_1", "Ryan") is None
    assert store.query("speaker_bindings") == [], (
        "a binding that cannot be keyed correctly is not written")
    assert sink.of("speaker_relabel") == [], "and nothing is broadcast"


# --------------------------------------------------------------------------
# site 2: label_for
# --------------------------------------------------------------------------


@asyncio_test
async def test_label_for_reads_the_pair_and_never_a_neighbours_row(store):
    engine = engine_for(store)
    engine.bind_speaker("reachy", "speaker_1", "Ryan", speaker_epoch="f3484d44")
    assert engine.label_for("speaker_1", "f3484d44") == "Ryan"
    # The next socket. Same tag, whoever speaks first -- and it is not Ryan.
    assert engine.label_for("speaker_1", "a1b2c3d4") == "speaker_1", (
        "the rotation renumbers everyone: a binding made on one socket must "
        "not name anybody on the next")
    assert engine.label_for("speaker_1") == "speaker_1", (
        "a turn with no epoch has no key, and falls through to the tag -- "
        "which is what contract 4.2 says the column holds when nothing is bound")
    assert engine.label_for(None) is None


# --------------------------------------------------------------------------
# site 3: bind_speaker_to_face -- the acceptance's row shape
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_face_binder_writes_the_first_row_with_the_composite_key(
    store, tmp_path
):
    """Part C's acceptance: the first `speaker_bindings` row, keyed on the pair.

    One face in view, a voice turn carrying `speaker_1` and an epoch. The Pi's
    mouth binder was disabled at 02:50Z on the strength of this binder
    replacing it and this binder has never produced a row, so the shape of the
    first one is the capability, not a refinement.
    """
    engine = engine_for(store, faces(tmp_path))
    turn = Turn(text="I'm Ryan", session_id="reachy", speaker="speaker_1",
                speaker_epoch="f3484d44", via="voice")
    decision = engine.bind_speaker_to_face(turn, now=time.time())
    assert decision is not None and decision.bound

    rows = store.query("speaker_bindings")
    assert [r["key"] for r in rows] == ["f3484d44:speaker_1"]
    assert rows[0]["face_id"] == "450ed9"
    assert rows[0]["name"] is None, "a pid is not a name (task 32 Part C.1)"
    assert rows[0]["bound_by"] == binder_mod.BOUND_BY


@asyncio_test
async def test_the_face_binder_binds_nothing_without_an_epoch(store, tmp_path):
    engine = engine_for(store, faces(tmp_path))
    turn = Turn(text="I'm Ryan", session_id="reachy", speaker="speaker_1",
                via="voice")
    assert engine.bind_speaker_to_face(turn, now=time.time()) is None
    assert store.query("speaker_bindings") == []


@asyncio_test
async def test_three_sockets_make_three_rows_and_not_one(store, tmp_path):
    """Ryan's three turns, through the binder that will actually write them."""
    engine = engine_for(store, faces(tmp_path))
    for tag, epoch in RYANS_TURNS:
        engine._face_bound.clear()  # a new socket is a new decision
        engine.bind_speaker_to_face(
            Turn(text="hello", session_id="reachy", speaker=tag,
                 speaker_epoch=epoch, via="voice"),
            now=time.time())
    keys = sorted(r["key"] for r in store.query("speaker_bindings"))
    assert keys == ["13046f51:speaker_1", "d28f4e14:speaker_1", "f3484d44:speaker_1"]


# --------------------------------------------------------------------------
# site 4: _binding_disagrees
# --------------------------------------------------------------------------


def test_binding_disagrees_reads_the_pair(store):
    from brain.turn.turns import Run

    def run_for(turn):
        return Run(run_id="r000000000001", session_id="reachy", turn=turn,
                   generation=0, started_at=0.0)

    engine = engine_for(store)
    store.set("speaker_bindings", "f3484d44:speaker_1",
              {"face_id": "450ed9", "bound_by": "face"}, writer="t")
    run = run_for(Turn(text="x", session_id="reachy", speaker="speaker_1",
                       speaker_epoch="f3484d44", via="voice"))
    assert engine._binding_disagrees(run, "450ed9") is False
    assert engine._binding_disagrees(run, "other1") is True, (
        "a binding that says this voice is a different face is evidence")

    other_socket = run_for(Turn(text="x", session_id="reachy", speaker="speaker_1",
                                speaker_epoch="a1b2c3d4", via="voice"))
    assert engine._binding_disagrees(other_socket, "other1") is False, (
        "the previous socket's row is about a different meaning of speaker_1 "
        "and must not veto an extraction")

    no_epoch = run_for(Turn(text="x", session_id="reachy", speaker="speaker_1",
                            via="voice"))
    assert engine._binding_disagrees(no_epoch, "other1") is False


# --------------------------------------------------------------------------
# site 5: mind.intentions.speaker_is_ryan
# --------------------------------------------------------------------------


def test_the_mint_gate_reads_the_pair(store):
    # `seq_floor` is migration 0013's, and the gate refuses a row without one;
    # which turns a binding speaks for is
    # `tests/rules/test_speaker_binding_seq_floor.py`, not this file's subject.
    store.set("speaker_bindings", "f3484d44:speaker_1",
              {"name": "ryan", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 1}, writer="t")
    ryan = {"speaker": "speaker_1", "speaker_epoch": "f3484d44", "turn_seq": 9}
    stranger = {"speaker": "speaker_1", "speaker_epoch": "a1b2c3d4", "turn_seq": 9}
    assert mind_intentions.speaker_is_ryan(store, ryan) is True
    assert mind_intentions.speaker_is_ryan(store, stranger) is False, (
        "the mint must not render a stranger's words as Ryan's because the "
        "diarizer happened to number him first on the next socket")


def test_the_mint_gate_still_reads_a_pre_diarization_row(store):
    """A turn with a tag and no epoch keys on the tag, which is the old shape.

    Nothing writes that shape any more, so the fallback can only ever find a
    row written before this change and can never collide with a new one.
    """
    store.set("speaker_bindings", "spk-1",
              {"name": "ryan", "confidence": 0.9, "bound_by": "robot",
               "seq_floor": 1}, writer="t")
    assert mind_intentions.speaker_is_ryan(
        store, {"speaker": "spk-1", "turn_seq": 9}) is True
