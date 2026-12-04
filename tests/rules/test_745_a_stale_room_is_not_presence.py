"""BRIEF 745 (4): a stale room is not presence.

THE READ (gx10-1, ledger, 2026-12-02): his fragments at 23:53:49Z (turn 50727,
"Um" -> "Yeah, I'm here. What's up?") and 23:54:47Z (50729, "You could actually
get them to give you a" -> "A what? I lost the end of that one.") did NOT pass
because `room_now` still held him: the row written at 23:52:01 held NOBODY
(`person.leave` id:Ryan at 22:58:06, no enter after; `presence_sample` "empty
room" at 23:51:44 and 23:52:46). They passed because the row was STALE: the
gate rows read room `daemon-stale`, roster `stale`, the row 108.6 s and 166.4 s
old (`turn_admitted.room_age_s`), and "Um" went through as
`addressing:cannot_tell:stale` (8351802) and 50729 as `addressing:question`
on the robot's own "What's up?" (8351873). A blind gate fails open.

Now every reader of presence for addressing and for the agenda treats a room
row older than room-sense's bound (`mind.vitals.ROOM_UNKNOWN_AFTER_S`, twelve
of the room writer's 5 s periods) as unknown, and addressing with the room
unknown does what it does with nobody visible: only the robot's name admits.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import residents
from brain.mind_loop.say import SayTask
from brain.store import Store
from brain.turn import Admission
from brain.turn import gates as gates_mod

from mind import vitals
from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import gate_rows
from tests.rules.test_643_with_nobody_in_view_it_answers_only_to_its_name import (
    EPOCH,
    WAITED_S,
    Room,
    his_last,
    question_waiting,
)

#: The live ages: `turn_admitted.room_age_s` of 50727 and 50729.
UM_AGE_S = 108.622
FRAGMENT_AGE_S = 166.351
UNKNOWN = getattr(gates_mod, "ROOM_UNKNOWN", "room-unknown")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-745.db") as handle:
        yield handle


class StaleRoom(Room):
    """643's rig with the row's age under the test's hand, and HIM in it."""

    age_s = 0.0

    def _room(self) -> None:
        payload: dict[str, Any] = {
            "people": 1, "unknowns": 0, "names": ["Ryan"], "camera_ok": True,
            "roster": [{"key": "id:Ryan", "identity": "Ryan"}],
            "identity_states": {"Ryan": "present"}}
        payload["ts"] = self.at + self.elapsed - self.age_s
        self.store.set("state", "room_now", {"json": payload}, writer="perception.room")


def _rig(store, age_s: float) -> StaleRoom:
    rig = StaleRoom(store)
    rig.age_s = age_s
    rig.advance(1.0)
    return rig


@pytest.mark.asyncio
async def test_THE_23_53_49_CASE_a_stale_row_with_him_in_it_does_not_address_a_voice_line(
        store):
    """RED before 745: admitted as `addressing:cannot_tell:stale`."""
    rig = _rig(store, UM_AGE_S)
    assert await rig.say("Um", speaker_epoch=EPOCH) is Admission.DROPPED
    assert his_last(rig) == "overheard"
    gate = gate_rows(store)[-1]
    assert gate["admit"] is False
    assert gate["detail"]["addressing"]["room"] == UNKNOWN


@pytest.mark.asyncio
async def test_THE_23_54_47_CASE_the_robots_own_question_does_not_hold_a_stale_room(store):
    """RED before 745: admitted as `addressing:question`."""
    rig = _rig(store, FRAGMENT_AGE_S)
    question_waiting(store)
    rig.advance(WAITED_S)
    assert await rig.say("You could actually get them to give you a",
                         speaker_epoch=EPOCH) is Admission.DROPPED
    assert his_last(rig) == "overheard"


@pytest.mark.asyncio
async def test_his_call_by_name_still_admits_in_a_stale_room(store):
    rig = _rig(store, UM_AGE_S)
    assert await rig.say("Reachy, are you there?") is not Admission.DROPPED
    assert his_last(rig) == "voice"


@pytest.mark.asyncio
async def test_a_row_inside_the_bound_is_read_as_before(store):
    """Inside the bound the row is the room: him in it, his answer to the
    robot's question is his turn, as before."""
    rig = _rig(store, vitals.ROOM_UNKNOWN_AFTER_S - 5.0)
    question_waiting(store)
    rig.advance(WAITED_S)
    assert await rig.say("You could actually get them to give you a",
                         speaker_epoch=EPOCH) is not Admission.DROPPED


def _roomrow(store, *, ts: float, roster_seen: float | None) -> None:
    entry: dict[str, Any] = {"key": "id:Ryan", "identity": "Ryan"}
    if roster_seen is not None:
        entry["last_seen"] = roster_seen
    store.set("state", "room_now", {"json": {
        "ts": ts, "camera_ok": True, "people": 1, "unknowns": 0,
        "names": ["Ryan"], "roster": [entry]}}, writer="perception.room")


def test_the_agendas_present_reader_reads_a_stale_row_as_nobody_known(store):
    """`SayTask.known_present` (mind_say's target, deliver's look, the
    arrival-wake hold) through `residents.present_now`: RED before 745, the
    row was read as presence up to 360 s."""
    now = 2_000_000_000.0
    _roomrow(store, ts=now - 120.0, roster_seen=None)
    say = SayTask(SimpleNamespace(store=store))
    assert say.known_present(now) == []
    assert residents.present_now(store, now, fresh_s=vitals.ROOM_UNKNOWN_AFTER_S
                                 ).present is False
    _roomrow(store, ts=now - 10.0, roster_seen=None)
    assert say.known_present(now) == ["id:Ryan"]


def test_the_moments_agenda_reads_no_one_present_off_a_stale_room():
    """`MomentTask._agenda_candidates`: the scene's people come from a row the
    scene never bounds. RED before 745: a targeted item was due to him off a
    room row minutes old."""
    from brain.social.moment import agenda_present

    scene = {"people": [{"who": "id:Ryan"}]}
    now = 2_000_000_000.0
    assert agenda_present(scene, {"ts": now - 10.0}, now) == ["id:Ryan"]
    assert agenda_present(scene, {"ts": now - 61.0}, now) == []
    assert agenda_present(scene, None, now) == ["id:Ryan"], "no row: as before"
