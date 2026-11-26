"""BRIEF 652 (decision 254, amends 243): looking away is not an empty room.

HIS WORDS: "If the robot glances away for a few seconds, it does not reply.
There should be a longer buffer, and maybe a check for a last known person's
direction to see if they're still there before the stop listening behavior is
triggered."

THE LIVE CASE (gx10-1, read-only; ledger `source='gateway'`,
`event='turn_null_run'`, session `reachy`, trigger voice/web, since the 643
restart): 21 of his lines refused `addressing:nobody-visible`. Sixteen of them
at 19:49:19-19:50:46Z, four minutes after a brain restart: the head had been
following him (`follow`, `id:Ryan`, yaw about 43-55 deg), an `aside` took it
to -50 deg at 19:49:09, and ten seconds later his line was refused -- he was
still on perception's roster (`person.leave` only at 19:49:36Z), but the
grace's only stamp was a turn of his read present, and since the restart
there had been none.

THE PRINCIPLE: nobody in the picture while the head is turned away from where
he was is CANNOT SEE, not EMPTY. The room is empty only when nobody has been
seen for two minutes AND the camera has since looked at his last direction and
found nobody; a turn meanwhile is answered at once and the head goes back to
his last bearing to check.

`body.doa` is left out (planning's ruling: its agreement with his face
bearing is 652b's figure to give; `doa_confidence` is null on every row).

Every clock derives from a row this file seeds; no date literal, no sleep.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.social import rows as social_rows
from brain.turn import Admission
from brain.turn import gates as gates_mod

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
#: Read with a fallback so the pre-652 tree fails on behaviour, not a name.
BUFFER_S = 120.0
CANNOT_SEE = "cannot-see"
GRACE = "recent-presence-grace"
#: Where he sat at 19:49Z (the `aside`'s own `return_deg` was 43.3), and the
#: aside's 60 degrees away from him.
HIM = 43.0
AWAY = HIM - 60.0
QUIET_S = 300.0
LINE = "yes, mostly"
NAMED = "Reachy, are you still there?"


class Head(Room):
    """643's rig with the room perception writes for him: the roster entry
    (body-frame bearing, last seen), `last_present_ts`, and the head's yaw
    under the test's hand. Every advance is a fresh frame."""

    def __init__(self, store) -> None:  # noqa: F811 -- the fixture's name
        self.head = HIM
        self.him = HIM
        self.last_present: float | None = None
        self.him_seen: float | None = None
        self.looks: list[tuple[str | None, float]] = []
        super().__init__(store)
        self.stack.head_yaw = lambda: self.head
        self.stack.look = self._look

    def _look(self, who: str | None, yaw: float) -> bool:
        self.looks.append((who, yaw))
        return True

    def _room(self) -> None:
        now = self.at + self.elapsed
        here = int(self.room.get("n_present") or 0) > 0
        if here:
            self.last_present = now
            self.him_seen = now
        if self.him_seen is not None:
            self.room["roster"] = [{
                "key": "id:Ryan", "identity": "Ryan", "in_view": here,
                "last_seen": self.him_seen, "yaw_deg": self.him, "yaw_frame": "body",
                "head_yaw_deg": self.head}]
        if self.last_present is not None:
            self.room["last_present_ts"] = self.last_present
        super()._room()

    def turn_away(self, yaw: float = AWAY) -> None:
        """The head goes elsewhere: fresh frames, camera working, nobody."""
        self.head = yaw
        self.empty()


def in_view_quiet(rig: Head) -> None:
    question_waiting(rig.store)
    rig.present()
    for _ in range(int(QUIET_S // 30)):
        rig.advance(30.0)


async def admitted(rig: Head, text: str = LINE) -> bool:
    return await rig.say(text) is not Admission.DROPPED


# ------------------------------------------------ 1. the 19:49Z case


@pytest.mark.asyncio
async def test_THE_19_49_CASE_sixty_degrees_away_for_ten_seconds_his_line_is_admitted(store):  # noqa: F811
    """RED on e83cc298: refused `addressing:nobody-visible`, as the 16 at
    19:49-19:50Z were. MUTATION: `look_back.word` returning nobody-visible
    whenever nobody is in the picture."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away()
    rig.advance(10.0)
    assert await admitted(rig)
    assert his_last(rig) == "voice"
    assert addressing(store)["room"] == GRACE


@pytest.mark.asyncio
async def test_ninety_seconds_away_and_unlooked_it_is_answered_and_the_head_goes_back(store):  # noqa: F811
    """Past 643's 60 s, inside the two minutes: admitted at once, and the
    head is sent back to his last bearing through the gaze route. RED on
    e83cc298 (dropped, no look). MUTATION: drop the turn's look."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away()
    rig.advance(90.0)
    assert await admitted(rig)
    assert addressing(store)["room"] == GRACE
    assert rig.looks == [("id:Ryan", HIM)]


# ------------------------------- 2. empty only on evidence: buffer AND look


@pytest.mark.asyncio
async def test_past_two_minutes_with_his_direction_unlooked_it_cannot_see_and_looks_once(store):  # noqa: F811
    """The buffer alone empties nothing: past two minutes, his direction not
    looked at, the room is `cannot-see` and his line is answered; the buffer's
    own look is sent once. RED on e83cc298. MUTATION: `word` without (b)."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away()
    rig.advance(BUFFER_S + 1.0)
    assert rig.stack.observe_room() == CANNOT_SEE
    assert rig.looks == [("id:Ryan", HIM)]
    rig.advance(5.0)
    rig.stack.observe_room()
    assert rig.looks == [("id:Ryan", HIM)], "the buffer's look is sent once"
    assert await admitted(rig)
    assert addressing(store)["room"] == CANNOT_SEE


@pytest.mark.asyncio
async def test_the_look_finds_nobody_and_after_two_minutes_only_the_name_is_answered(store):  # noqa: F811
    """The look finds nobody (his bearing in the cone, a fresh empty frame)
    and two minutes have passed: an unnamed line is refused
    `nobody-visible`, the name admitted. RED on e83cc298 at the first
    assertion (the unlooked room refused him). MUTATION: count a frame as a
    look with his bearing outside the cone."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away()
    rig.advance(BUFFER_S + 1.0)
    assert await admitted(rig), "unlooked, it cannot see"
    #: the look: the head back on his bearing, the frame fresh and empty
    rig.head = HIM + 10.0
    rig.empty()
    rig.advance(1.0)
    assert rig.stack.observe_room() == NOBODY
    assert await rig.say("never mind") is Admission.DROPPED
    assert his_last(rig) == "overheard"
    assert gate_rows(store)[-1]["gate"] == f"addressing:{NOBODY}"
    assert await admitted(rig, NAMED)


@pytest.mark.asyncio
async def test_a_look_inside_the_two_minutes_does_not_empty_the_room_early(store):  # noqa: F811
    """(a) and (b) must both hold: looked at and found empty 30 s in, he
    speaks at 90 s and is answered. RED on e83cc298 (60 s from a turn stamp
    it never had)."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away(HIM)
    rig.advance(30.0)
    rig.stack.observe_room()
    rig.advance(60.0)
    assert await admitted(rig)
    assert addressing(store)["room"] == GRACE
    assert rig.looks == [], "his direction was looked at already"


@pytest.mark.asyncio
async def test_a_person_seen_on_the_look_back_resets_it(store):  # noqa: F811
    """Looked at and empty, then he is seen again: the old look is spent, and
    once he is out of the picture again the room needs a new look. RED on
    e83cc298."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away(HIM)
    rig.advance(BUFFER_S + 1.0)
    assert rig.stack.observe_room() == NOBODY
    rig.present()
    rig.advance(1.0)
    rig.turn_away()
    rig.advance(BUFFER_S + 1.0)
    assert rig.stack.observe_room() == CANNOT_SEE
    assert await admitted(rig)


# --------------------------------------------- 3. unchanged from 643


@pytest.mark.asyncio
async def test_the_camera_dark_changes_nothing(store):  # noqa: F811
    """Control: blind is not empty, looked-at or not."""
    rig = Head(store)
    in_view_quiet(rig)
    rig.turn_away(HIM)
    rig.advance(BUFFER_S + 1.0)
    rig.stack.observe_room()
    rig.empty(camera_ok=False)
    assert await admitted(rig)
    assert addressing(store)["room"] == "camera-dark"


@pytest.mark.asyncio
async def test_643s_empty_room_with_nobody_ever_placed_still_refuses_an_unnamed_line(store):  # noqa: F811
    """Control, the 03:17:51Z shape: nobody seen in this process and no
    bearing on the roster, past the buffer -- there is no direction to look
    at, so the buffer alone decides, and only the name is answered."""
    rig = Room(store)
    question_waiting(store)
    rig.empty()
    rig.advance(BUFFER_S + 1.0)
    assert await rig.say(LINE) is Admission.DROPPED
    assert addressing(store)["room"] == NOBODY
    assert await rig.say(NAMED) is not Admission.DROPPED


def test_the_buffer_is_two_minutes_and_the_words_are_one_spelling():
    """The planning session's figure, replacing 643's 60 s; and the look-back's
    `nobody-visible` is 643's word."""
    from brain.turn import look_back

    assert gates_mod.VOICE_PRESENCE_GRACE_S == BUFFER_S
    assert gates_mod.GateConfig().presence_grace_s == BUFFER_S
    assert look_back.WORD_NOBODY == gates_mod.ROOM_NOBODY == NOBODY
    assert look_back.WORD_CANNOT_SEE == CANNOT_SEE


# --------------------------------------------------------- 4. the wiring


class _Telemetry:
    head_yaw_deg = AWAY


class _Relay:
    def __init__(self) -> None:
        self.claims: list[tuple[str, str, float, float | None]] = []

    def claimed(self) -> str | None:
        return None

    def looking(self) -> Any:
        return None

    def claim_head(self, who: str, *, reason: str, half_life_s: float,
                   yaw_deg: float | None = None) -> bool:
        self.claims.append((who, reason, half_life_s, yaw_deg))
        return True


async def loop_turn() -> None:
    """One turn of the loop, no clock: callbacks queued before it run first."""
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    loop.call_soon(done.set_result, None)
    await done


@pytest.mark.asyncio
async def test_the_brain_wires_the_yaw_the_look_and_the_room_hook(store):  # noqa: F811
    """RED on e83cc298 (no `_attach_look_back`). The look goes through the
    relay's addressing claim at his bearing; the hook observes the room off
    the loop, at most once a second."""
    from brain.app import Brain
    from brain.body.gaze_relay import CLAIM_ADDRESSING
    from brain.body.orient import ORIENT_TTL_S

    rig = Head(store)
    in_view_quiet(rig)
    brain = Brain.__new__(Brain)
    brain.gates = rig.stack
    brain.store = store
    brain.body_telemetry = _Telemetry()
    brain.gaze_relay = _Relay()
    assert brain._attach_look_back(asyncio.get_running_loop())
    assert "look-back" in store.view_hooks
    assert rig.stack.head_yaw() == AWAY

    #: perception's writes fire the hook: each advance below is one
    rig.turn_away()
    await settle(rig)
    rig.advance(BUFFER_S + 1.0)
    assert await settle(rig) == CANNOT_SEE
    assert brain.gaze_relay.claims == [("id:Ryan", CLAIM_ADDRESSING, ORIENT_TTL_S, HIM)]
    job = rig.stack._observe_job
    rig.empty()  # a second write inside the second: not observed again
    await loop_turn()
    assert rig.stack._observe_job is job, "at most once a second"


async def settle(rig: Head) -> Any:
    """The observation the last write scheduled, and the look it sent."""
    await loop_turn()
    job = rig.stack._observe_job
    word = None if job is None else await job
    await loop_turn()
    return word
