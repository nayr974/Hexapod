"""Task 230: what `state.room_now` lets the brain say it can see.

**A READER THAT HAS STOPPED IS NOT A CAMERA THAT BROKE.** On 2026-10-19 at
03:18:55.645Z the robot told Ryan its camera was not ok while the Pi was
serving frames at 30 ms age, measured 26 s earlier: perception had been
stopped 00:56:03Z to 03:18:49Z, `room_now` froze on its last tick (which
happened to read `camera_ok` False, `camera_frozen_s` 183.9), and
`render_room` tested the flag BEFORE the age. A frozen row carries a frozen
flag, so a reader that stopped and a camera that broke produced one sentence.
Ryan read it as the robot's camera being dark; it was the robot's eyes being
shut. 218's boot race and 225's read legs are the same family -- the reader
cannot tell "I looked and saw nothing" from "nothing looked".

**THE ORDERING IS THE FIX, AND IT LIVES HERE SO THERE IS ONE OF IT.** Three
consumers speak or decide on this pair -- `context/blocks.render_room` (to the
model), `turn/gates.presence_decision` and `mind_loop/residents.present_now`
(to a verdict's recorded reason) -- and before this they ordered the two tests
three different ways. Two of the three already tested age first; the one that
did not was the one that talks to Ryan.

**WHAT THIS MODULE DOES NOT OWN.** Not the epoch parsing (`blocks.as_epoch`
and `gates._epoch` keep theirs; a third would be the two-spellings fault) and
not the age arithmetic or its derived bound (`gates.room_age` is THE ONE PLACE
the brain computes this row's age, task 219 step 4(b)). This takes an age that
has already been read and answers only "and therefore what may be said". It is
a leaf -- stdlib only -- because `brain.context` cannot import `brain.turn`
without a cycle (`turn/__init__` imports `engine`, which imports `context`),
which is the whole reason the ordering had been copied rather than shared.

`tests/rules/test_room_sight.py` holds `room_sight`'s own freshness verdict
equal to `gates.room_age`'s on the same row and window, which is the bargain
`gates.PERCEPTION_ROOM_HEARTBEAT_S` already takes: a copy is allowed only
while a test goes red the minute the two drift.
"""

from __future__ import annotations

import dataclasses

#: `docs/rules/brain-core.md` section 8, "Room model freshness":
#: ``ROOM_NOW_FRESH_S`` 360 s, port note "verbatim rule; re-derive 360".
#:
#: FOUR COPIES OF THIS NUMBER EXISTED when 230 was written -- `context/blocks.py:56`,
#: `mind_loop/residents.py:108`, `mind_loop/brief.py:127` and this one. The first
#: two now import it from here. `brief.py` still carries its own and is recorded
#: in results 230 rather than changed, because 230 does not otherwise touch that
#: file and a constant moved without a reader's test moving with it is how the
#: next one of these starts.
ROOM_FRESH_S = 360.0

#: The row says nothing because there is no row: perception has never published
#: on this store, or the read failed open.
NO_ROW = "no-row"

#: NOBODY IS LOOKING. The row is older than the caller's window, or carries no
#: readable `ts` at all -- which is the same answer on purpose, per
#: `blocks.as_epoch`'s note: a row with no freshness information is treated as
#: stale, the safe direction. Says nothing whatever about the camera, because a
#: stale row's `camera_ok` is exactly as stale as the row carrying it.
UNWATCHED = "unwatched"

#: A LIVE READER SAW A BROKEN CAMERA. The row is fresh AND its `camera_ok` is
#: false, so the flag is a statement about now by a process that is publishing.
#: This is the only state in which the brain may say the camera is not ok.
CAMERA_FAULT = "camera-fault"

#: A live reader with a working camera. The roster may be rendered.
SEEING = "seeing"

#: The three blind states, in the order the clause tests them.
BLIND_STATES = (NO_ROW, UNWATCHED, CAMERA_FAULT)


@dataclasses.dataclass(frozen=True)
class Sight:
    """What may be said about the room, from ONE reading of the row.

    `state` is one of the four constants above. `age_s` is passed straight
    through from the caller's own age read: None exactly when there was no
    readable `ts` (or no row), so a consumer can still tell "the row does not
    say when" from "the row says, and it is old" -- the distinction
    `gates.RoomAge` exists to keep, carried one step further.

    `blind` is `state != SEEING`. It is a field rather than a property so a
    row written from this carries the verdict that was actually taken.
    """

    state: str
    age_s: float | None
    blind: bool

    @property
    def unwatched(self) -> bool:
        """True when nothing is publishing -- stale or no readable `ts`."""
        return self.state == UNWATCHED


def room_sight(
    *,
    has_row: bool,
    age_s: float | None,
    camera_ok: bool,
    fresh_s: float = ROOM_FRESH_S,
) -> Sight:
    """The three-way blind reading, **age before the flag**.

    Pure: no IO, no clock, no parsing. The caller has already read the row's
    `ts` with its own parser and its own `now`, and passes the result; this
    answers only which of the four things may be said.

    THE ORDER IS THE WHOLE POINT and is asserted directly by
    `test_a_stale_row_with_a_false_flag_is_unwatched_and_not_a_camera_fault`:
    a row that is both stale and flagged dark reads `UNWATCHED`, because the
    flag is not evidence until a live reader wrote it. The inverse fixture --
    a FRESH row with the flag false -- still reads `CAMERA_FAULT`, and is the
    case where the old reader and this one must agree.

    `camera_ok` is read as False-when-absent by `blocks.render_room` and
    True-when-absent by `gates.presence_decision`; that disagreement predates
    230 and is left at each caller, which is why this takes a bool rather than
    the row. Changing either default would move a live verdict.
    """
    if not has_row:
        return Sight(NO_ROW, None, True)
    if age_s is None or age_s > fresh_s:
        return Sight(UNWATCHED, age_s, True)
    if not camera_ok:
        return Sight(CAMERA_FAULT, age_s, True)
    return Sight(SEEING, age_s, False)
