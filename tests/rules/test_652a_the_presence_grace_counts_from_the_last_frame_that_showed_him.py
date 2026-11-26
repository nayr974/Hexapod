"""BRIEF 652a (decision 254, amends 643): the presence grace counts from the
last frame that showed him.

The live case (gx10-1, read-only, `ledger` `source='gateway'`,
`event='turn_null_run'`, session `reachy`, trigger voice/web, since the 643
restart): 21 of his lines were refused `addressing:nobody-visible` with the
room fresh, the camera working and nobody in the picture. 643's 60 s grace
was meant to hold him present for a moment after he was last seen, but
`GateStack._room_word` stamped "last seen" only when a TURN read the room
present, so a man in view and quiet for minutes had no stamp at all: the
first glance away refused his next line.

The grace now counts from the room row's own `last_present_ts`, perception's
wall-clock stamp of the last fresh frame with anyone in it
(`perception/room.py`), read off the row the gate already reads: no store
read, nothing a reply waits on.

Every clock derives from a row this file seeds; no date literal, no sleep.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import rows as social_rows
from brain.turn import Admission
from brain.turn.gates import VOICE_PRESENCE_GRACE_S

from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import (
    gate_rows,
    his_last,
)
from tests.rules.test_643_with_nobody_in_view_it_answers_only_to_its_name import (
    Room,
    addressing,
    question_waiting,
    store,  # noqa: F401 -- the fixture
)

NOBODY = social_rows.ADDRESSING_WHY_NOBODY_VISIBLE
#: In view and quiet this long before the head turns away: far past the
#: grace, so no turn of his could have stamped it.
QUIET_S = 300.0
#: How long the head has been turned away when he speaks: inside the grace.
AWAY_S = 10.0


class Frames(Room):
    """643's rig, with the row carrying `last_present_ts` as perception
    writes it: the wall time of the last fresh frame that counted anyone."""

    def __init__(self, store) -> None:  # noqa: F811 -- the fixture's name
        self.last_present: float | None = None
        super().__init__(store)

    def _room(self) -> None:
        now = self.at + self.elapsed
        if int(self.room.get("n_present") or 0) > 0:
            self.last_present = now
        if self.last_present is not None:
            self.room["last_present_ts"] = self.last_present
        super()._room()


def quiet_in_view_then_away(rig: Frames, away_s: float) -> None:
    #: the robot's question waits for him, so a nameless line of his is his
    #: turn in a room that holds him (520) -- the floor the drops lost
    question_waiting(rig.store)
    rig.present()
    for _ in range(int(QUIET_S // 30)):
        rig.advance(30.0)
    #: the head turns away: fresh frames, camera working, nobody in them
    rig.empty()
    rig.advance(away_s)


@pytest.mark.asyncio
async def test_in_view_and_quiet_for_five_minutes_a_glance_away_does_not_deafen_it(store):  # noqa: F811
    """RED on e83cc298: refused `addressing:nobody-visible` -- the grace's
    stamp was his last turn while visible, and there was none. MUTATION:
    read the grace from the turn stamp alone."""
    rig = Frames(store)
    quiet_in_view_then_away(rig, AWAY_S)
    assert rig.wall - rig.last_present == pytest.approx(AWAY_S)
    assert await rig.say("what do you think of this one") is not Admission.DROPPED
    assert his_last(rig) == "voice"
    assert gate_rows(store)[-1]["admit"] is True
    assert addressing(store)["room"] == "recent-presence-grace"


@pytest.mark.asyncio
async def test_past_the_grace_from_the_last_frame_643s_refusal_still_holds(store):  # noqa: F811
    """Control: the last frame that showed him is older than the grace, so
    the room is empty by 643's rule and a nameless line is refused; the name
    is still admitted."""
    rig = Frames(store)
    quiet_in_view_then_away(rig, VOICE_PRESENCE_GRACE_S + 1.0)
    assert await rig.say("what do you think of this one") is Admission.DROPPED
    assert his_last(rig) == "overheard"
    assert gate_rows(store)[-1]["gate"] == f"addressing:{NOBODY}"
    assert addressing(store)["room"] == NOBODY
    assert await rig.say("Reachy, what do you think") is not Admission.DROPPED


@pytest.mark.asyncio
async def test_a_row_with_no_present_frame_since_perception_started_is_empty(store):  # noqa: F811
    """Control: `last_present_ts` null (perception has counted nobody since
    it started) is no presence."""
    rig = Room(store)
    rig.empty(last_present_ts=None)
    rig.advance(VOICE_PRESENCE_GRACE_S + 1.0)
    room: dict[str, Any] = dict(rig.room)
    assert room["last_present_ts"] is None
    assert await rig.say("anyone") is Admission.DROPPED
