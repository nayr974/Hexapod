"""230: a reader that has stopped is not a camera that broke.

`brain/room_sight.py`'s ordering, `blocks.render_room`'s three blind clauses,
the blind-to-seeing transition in `assembly.LiveBlockSource`, and the same
three-way reading at `mind_loop/residents.present_now`.

THE LIVE DEFECT, 2026-10-19T03:18:55.645Z: perception had been stopped since
00:56:03Z, `state.room_now` froze on its last tick (`camera_ok` False,
`camera_frozen_s` 183.9), Ryan spoke 0.9 s into the restart's 13.9 s warm-up
gap, and the block told him the camera was not ok while the Pi served frames at
30 ms age. `render_room` tested the FLAG before the AGE, so a row left behind by
a reader that stopped was reported as a camera fault.

**EVERY ROOM ROW HERE IS BUILT BY CALLING `RoomStage.payload`**, the writer
perception uses, because a hand dict shaped like a row would let the fixture and
the reader share an invented spelling (`camera_ok` is the field this whole file
is about, and `room.py:670` is the only thing that writes it).
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

import pytest
from brain.context import blocks
from brain.context.assembly import LiveBlockSource
from brain.mind_loop import residents as residents_mod
from brain.room_sight import (
    CAMERA_FAULT,
    NO_ROW,
    SEEING,
    UNWATCHED,
    room_sight,
)
from brain.store import Store
from brain.turn import gates
from perception.ingest_head import FrameSlot
from perception.people import PeopleModel, PersonsStage
from perception.room import RoomStage

from perception import room as room_mod

NOW = time.time()
MONO = 5000.0

#: The live defect's own age: 00:56:03Z to 03:18:55Z.
STALE_AGE_S = 2 * 3600 + 22 * 60 + 52.0

#: Inside `ROOM_FRESH_S` 360 s by a wide margin.
FRESH_AGE_S = 1.0


def _iso(ts: float) -> str:
    return (dt.datetime.fromtimestamp(ts, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def room_payload(*, wall: float, camera_ok: bool = True,
                 camera: str = "ok", frozen_s: float = 0.0) -> dict[str, Any]:
    """`state.room_now` as `RoomStage` writes it, stamped at `wall`.

    `camera_ok` is a parameter here and hard-coded True in
    `test_gates_room_age.room_payload`, which is why this file has its own:
    230's whole subject is the pair (age, flag), so a helper that cannot produce
    a false flag cannot build the fixture that discriminates.
    """
    people = PeopleModel()
    stage = RoomStage(PersonsStage(faces=None, people=people), store=None,
                      entities=False, gist=None, wall=lambda: wall)
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera=camera,
                     camera_ok=camera_ok, dark_s=0.0, frozen_s=frozen_s)
    return stage.payload(slot, people.snapshot(MONO), mono=MONO, wall=wall)


def write_room(store: Any, payload: dict[str, Any]) -> None:
    store.set("state", "room_now", {"json": payload}, writer=room_mod.WRITER)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# --------------------------------------------------- the ordering, in isolation


def test_A_STALE_ROW_WITH_A_FALSE_FLAG_IS_UNWATCHED_AND_NOT_A_CAMERA_FAULT():
    """THE DEFECT, AT THE ORDERING. The age decides first.

    A frozen row carries a frozen flag. `camera_ok` False on a 2 h 22 m old row
    is a statement by a process that stopped publishing two hours ago, and is
    not evidence about the camera now.
    """
    sight = room_sight(has_row=True, age_s=STALE_AGE_S, camera_ok=False,
                       fresh_s=blocks.ROOM_FRESH_S)
    assert sight.state == UNWATCHED
    assert sight.unwatched is True
    assert sight.blind is True


def test_A_FRESH_ROW_WITH_A_FALSE_FLAG_IS_STILL_A_CAMERA_FAULT():
    """WHERE THE OLD READER AND THE NEW ONE MUST AGREE.

    Pinned as its own arm because the overcorrection -- never saying the camera
    is not ok again -- would pass every other test in this file. A live reader
    publishing `camera_ok` False IS the camera being broken.
    """
    sight = room_sight(has_row=True, age_s=FRESH_AGE_S, camera_ok=False,
                       fresh_s=blocks.ROOM_FRESH_S)
    assert sight.state == CAMERA_FAULT
    assert sight.unwatched is False


def test_A_ROW_WITH_NO_READABLE_TS_IS_UNWATCHED_NOT_A_CAMERA_FAULT():
    """`blocks.as_epoch`'s documented safe direction, carried into the clause:
    a row with no freshness information is not evidence about now, and in
    particular its flag is not."""
    sight = room_sight(has_row=True, age_s=None, camera_ok=False,
                       fresh_s=blocks.ROOM_FRESH_S)
    assert sight.state == UNWATCHED
    assert sight.age_s is None


def test_NO_ROW_AND_SEEING_ARE_THE_OTHER_TWO():
    assert room_sight(has_row=False, age_s=None, camera_ok=True).state == NO_ROW
    assert room_sight(has_row=True, age_s=FRESH_AGE_S, camera_ok=True,
                      fresh_s=blocks.ROOM_FRESH_S).state == SEEING
    assert room_sight(has_row=True, age_s=FRESH_AGE_S, camera_ok=True,
                      fresh_s=blocks.ROOM_FRESH_S).blind is False


@pytest.mark.parametrize("age_s", [0.0, 359.0, 360.0, 360.1, 1000.0, STALE_AGE_S])
def test_ROOM_SIGHTS_FRESHNESS_IS_GATES_ROOM_AGES_FRESHNESS(age_s):
    """THE COPY BARGAIN, ASSERTED. `gates.room_age` is THE ONE PLACE the brain
    computes this row's age (219 step 4(b)); `room_sight` cannot import it --
    `brain.context` importing `brain.turn` is a cycle, since `turn/__init__`
    imports `engine`, which imports `context` -- so it takes an age that has
    already been read and applies the SAME `<=` to the SAME window.

    This arm is the only reason that is allowed, exactly as
    `gates.PERCEPTION_ROOM_HEARTBEAT_S` is allowed to copy perception's cadence:
    it goes red the minute the two drift.
    """
    payload = room_payload(wall=NOW - age_s)
    window = blocks.ROOM_FRESH_S
    from_gates = gates.room_age(payload, NOW, max_age_s=window)
    from_sight = room_sight(has_row=True, age_s=from_gates.age_s,
                            camera_ok=True, fresh_s=window)
    assert (from_sight.state == SEEING) is from_gates.fresh


# ------------------------------------------------- the block's three sentences


def test_THE_BLOCK_ON_THE_0318_ROW_SAYS_NOTHING_IS_WATCHING(store):
    """END TO END ON THE LIVE SHAPE, through the writer."""
    payload = room_payload(wall=NOW - STALE_AGE_S, camera_ok=False,
                           camera="error", frozen_s=183.9)
    text = blocks.render_room(payload, [], now=NOW)

    assert "nothing is watching the room right now" in text
    assert "camera is not ok" not in text, (
        "the 03:18:55Z sentence, rendered again")
    assert "says nothing about the camera" in text
    assert "The roster is withheld." in text


def test_THE_BLOCK_STILL_NAMES_A_REAL_CAMERA_FAULT(store):
    """The agreement fixture at the block, not only at the ordering."""
    payload = room_payload(wall=NOW - FRESH_AGE_S, camera_ok=False,
                           camera="error")
    text = blocks.render_room(payload, [], now=NOW)
    assert "the camera is not ok" in text
    assert "nothing is watching" not in text


def test_EVERY_BLIND_BLOCK_IS_STILL_TWO_LINES_AND_WITHHOLDS_THE_ROSTER(store):
    """Rules section 8 is unchanged by 230: blind means the whole body is
    withheld, in all three states. The 06-10 ghost roster stays gone."""
    for payload in (room_payload(wall=NOW - STALE_AGE_S, camera_ok=False),
                    room_payload(wall=NOW - STALE_AGE_S, camera_ok=True),
                    room_payload(wall=NOW - FRESH_AGE_S, camera_ok=False)):
        text = blocks.render_room(payload, [], now=NOW)
        assert text.startswith(blocks.ROOM_HEADER)
        assert len(text.splitlines()) == 2, text


# ------------------------------------------------------- the reverse-apply arm


def test_THE_PRE_FIX_READER_PRODUCES_THE_LIVE_DEFECT_ON_THIS_FIXTURE():
    """REVERSE-APPLY: the ordering before 230, run on 230's own fixture.

    A mutant-against-tests audit shows a regression would be caught; it never
    shows the fault was reproduced. This re-implements the EXACT pre-230 branch
    order (`blocks.py:324` before `:327` at f7fbc3d5) and asserts it produces
    the sentence Ryan read, so the arm above is known to discriminate rather
    than merely to pass.
    """
    payload = room_payload(wall=NOW - STALE_AGE_S, camera_ok=False,
                           camera="error", frozen_s=183.9)
    seen = blocks.as_epoch(payload.get("ts"))
    age = None if seen is None else max(0.0, NOW - seen)

    def pre_230(room, *, now, fresh_s):
        """`render_room`'s blind clauses as they stood before 230."""
        if not bool(room.get("camera_ok", False)):
            return "Blind: the camera is not ok."
        if age is None or age > fresh_s:
            return "Blind: the room model is stale."
        return "seeing"

    assert pre_230(payload, now=NOW, fresh_s=blocks.ROOM_FRESH_S) == (
        "Blind: the camera is not ok."), "the reverse-apply did not reproduce"
    assert "nothing is watching the room right now" in blocks.render_room(
        payload, [], now=NOW), "the fix does not change this fixture's answer"


# ------------------------------------------------------- the transition clause


def test_THE_TRANSITION_CLAUSE_FIRES_ONCE_AND_NOT_ON_THE_NEXT_BLOCK(store):
    """Step 2, driven through `LiveBlockSource`, which owns the one-shot.

    The model is carrying the blind sentence in its history -- on 2026-10-19
    there were 25 assistant turns after 03:18:55Z -- so the block corrects
    itself once, and then stops, which is what makes it a correction rather
    than a new standing line.
    """
    src = LiveBlockSource(store)

    write_room(store, room_payload(wall=NOW - STALE_AGE_S, camera_ok=False))
    first = src.room(NOW)
    assert "nothing is watching" in first
    assert "Seeing again" not in first

    write_room(store, room_payload(wall=NOW + 300 - STALE_AGE_S, camera_ok=False))
    assert "Seeing again" not in src.room(NOW + 300), "blind is not a transition"

    write_room(store, room_payload(wall=NOW + 600 - FRESH_AGE_S))
    back = src.room(NOW + 600)
    assert "Seeing again, after 10 min blind" in back, back

    write_room(store, room_payload(wall=NOW + 630 - FRESH_AGE_S))
    assert "Seeing again" not in src.room(NOW + 630), (
        "the clause repeated on the block after the transition")


def test_A_RUN_THAT_WAS_NEVER_BLIND_NEVER_CARRIES_THE_CLAUSE(store):
    """The common case pays nothing: no clause on a conversation that could
    see throughout."""
    src = LiveBlockSource(store)
    for offset in (0.0, 30.0, 60.0):
        write_room(store, room_payload(wall=NOW + offset - FRESH_AGE_S))
        assert "Seeing again" not in src.room(NOW + offset)


def test_A_DURATION_READS_AS_A_SPAN_AND_NOT_AS_AN_INSTANT():
    """`lasting` against `ago`: the clause says how long, not how long ago.

    Driven because the first cut rendered "after 10 min ago blind", which is
    the kind of thing a reader skims past in a prompt.
    """
    assert blocks.lasting(600.0) == "10 min"
    assert blocks.ago(600.0) == "10 min ago"
    for seconds in (12.0, 300.0, 8520.0, 200_000.0):
        assert blocks.ago(seconds) == f"{blocks.lasting(seconds)} ago"


# ------------------------------------------- the other speaker: present_now


def test_PRESENT_NOW_NAMES_THE_READER_AND_THE_CAMERA_SEPARATELY(store):
    """Step 3. The VERDICTS are unchanged -- this reader was already age-first
    -- and the two blind reasons can no longer be confused when read back out
    of the row they are written to."""
    write_room(store, room_payload(wall=NOW - STALE_AGE_S, camera_ok=False))
    stale = residents_mod.present_now(store, NOW)
    assert stale.present is False
    assert "no perception publishing" in stale.why
    assert "camera" not in stale.why

    write_room(store, room_payload(wall=NOW - FRESH_AGE_S, camera_ok=False))
    dark = residents_mod.present_now(store, NOW)
    assert dark.present is False
    assert dark.why == "camera dark"


def test_PRESENT_NOWS_REASONS_CARRY_NUMBERS_AND_FIXED_PHRASES_ONLY(store):
    """The privacy shape `name_ask_allowed`'s own arm pins, applied to the
    reason 230 rewords: a `why` is written to a row and read back out, so it
    carries no name, no roster key and no part of a model answer."""
    write_room(store, room_payload(wall=NOW - STALE_AGE_S, camera_ok=False))
    why = residents_mod.present_now(store, NOW).why
    assert "Ryan" not in why and "id:" not in why and "anon:" not in why
    assert why == f"no perception publishing (room row {STALE_AGE_S:.0f}s old)"
