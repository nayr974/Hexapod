"""BRIEF 539: a reminder he asked for wakes a drowsy robot.

538 left it waiting while the robot was drowsy (the planning session: "he sits
silent at his desk, the robot dozes, and his 2:00 reminder waits for hours").
A task HE asked for (`asked_by == "ryan"`) that comes due while he is in the
room wakes the robot by the timer's route -- the `trigger="timer"` turn whose
early wake (`GateStack._early_wake`, `timer` in `WAKE_TRIGGERS`) brings it up
from drowsiness, a doze or a nap -- and is raised. The robot's own task
(`asked_by == "self"`) still waits for it to be awake, as under "be quiet".

FOUND ALREADY SO. 538's only rest door is `RoomTaskRaiser._choose`'s
`if not his and (quiet or self._door(self.asleep))`: it holds the robot's own
task and never his, and his task's `timer` turn takes 535's early wake. These
tests pass on 554ad1a0; each was seen to fail against the hold it pins: his
three arms with the door widened to `(not his and quiet) or asleep`, the
robot's own two with the asleep door removed.

Doubles only: a temp-file store, the real `RunEngine` over the real
`GateStack` and its `RestScalar`, a scripted gateway, a list clock. The rest
door is the one `app._build_mind` binds (`gates.rest.quiet`). Every instant is
derived from a robot-day computed from the running clock; no date literal.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.turn.states import Admission

from tests.conftest import rest_sink_to
from tests.rules.test_538_a_task_due_while_he_is_in_the_room import (
    REPLY,
    Clock,
    Gateway,
    at,
    engine_for,
    enters,
    gates,
    leaves,
    raiser,
    row,
    scene,
    spin,
    spoken,
    task,
)

pytestmark = pytest.mark.asyncio

#: Drowsy: past the first heavy blink (`quiet`), not yet asleep. A nap: asleep.
DROWSY = 0.35
NAP = 1.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "room-tasks-539.db") as handle:
        yield handle


def setup(store, depth: float, *, asked_by: str = "ryan", wall: float | None = None):
    out = task(store, asked_by=asked_by)
    enters(store, at("13:30"))
    two = at("14:00") + 3
    scene(store, two - 1)
    stack = gates(store, wall or two)
    rest_sink_to(stack.rest, depth)
    assert stack.rest.quiet
    gateway = Gateway([REPLY])
    engine, sink = engine_for(store, gateway, gate=stack)
    clock = Clock(two)
    r = raiser(store, engine, clock, asleep=lambda: stack.rest.quiet)
    return out, two, stack, gateway, engine, sink, clock, r


@pytest.mark.parametrize("depth", [DROWSY, NAP], ids=["drowsy", "nap"])
async def test_HIS_task_due_while_DROWSY_or_NAPPING_WAKES_the_robot_and_is_SPOKEN(
        store, depth):
    out, two, stack, gateway, engine, sink, clock, r = setup(store, depth)
    got = await spin(store, r, engine, clock, two)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    #: The timer's route woke it, before the first word.
    assert not stack.rest.quiet and not stack.rest.asleep, "his task woke it"
    kinds = [f["type"] for f in sink.frames]
    assert "rest" in kinds and kinds.index("rest") < kinds.index("assistant_delta")
    [wake] = [f for f in sink.frames if f["type"] == "rest"][:1]
    assert "timer" in str(wake), wake
    assert spoken(store) == [REPLY]
    assert row(store, out["id"])["done_by"] == "raised"


@pytest.mark.parametrize("depth", [DROWSY, NAP], ids=["drowsy", "nap"])
async def test_the_ROBOTS_OWN_task_does_not_wake_it_and_WAITS(store, depth):
    out, two, stack, gateway, engine, _sink, clock, r = setup(store, depth, asked_by="self")
    for step in (0, 10, 600):
        assert (await spin(store, r, engine, clock, two + step))["submitted"] == []
    assert not gateway.requests and stack.rest.quiet
    assert row(store, out["id"]).get("due") and row(store, out["id"])["status"] == "open"


async def test_HIS_task_while_DROWSY_and_SOMEONE_SPEAKS_waits_for_the_PAUSE(store):
    from brain.social import rows as social_rows

    out, two, stack, gateway, engine, _sink, clock, r = setup(store, DROWSY)
    scene(store, two, onset=True)
    assert (await spin(store, r, engine, clock, two + 1))["submitted"] == []
    scene(store, two + 10, since=1.0)
    assert (await spin(store, r, engine, clock, two + 11))["submitted"] == []
    assert not gateway.requests and stack.rest.quiet, "nothing woke it before the pause"
    got = await spin(store, r, engine, clock, two + 10 + social_rows.PAUSE_AFTER_SPEECH_S)
    assert [s["admission"] for s in got["submitted"]] == [Admission.RUN_NOW.value]
    assert not stack.rest.quiet
    assert spoken(store) == [REPLY]
    assert row(store, out["id"])["done_by"] == "raised"


async def test_ROOM_EMPTY_while_DROWSY_513_STANDS_nothing_wakes_it(store):
    out = task(store)
    enters(store, at("13:00"))
    leaves(store, at("13:30"))
    two = at("14:00") + 3
    scene(store, two - 1)
    stack = gates(store, two)
    rest_sink_to(stack.rest, DROWSY)
    gateway = Gateway([REPLY])
    engine, _ = engine_for(store, gateway, gate=stack)
    clock = Clock(two)
    r = raiser(store, engine, clock, asleep=lambda: stack.rest.quiet)
    for step in (0, 10, 600):
        assert (await spin(store, r, engine, clock, two + step))["submitted"] == []
    assert not gateway.requests and stack.rest.quiet
    assert row(store, out["id"]).get("due") and row(store, out["id"])["status"] == "open"
