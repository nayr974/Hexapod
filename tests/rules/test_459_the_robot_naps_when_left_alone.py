"""Brief 459: the robot naps when left alone, and is quiet once it blinks.

Ryan, decision 176: "I've noticed the robot rarely naps during the day
anymore, and I think that it makes bids while napping when it does. I'd like
it to more consistantly nap when I'm not interacting with it, and also once
the eyes start blinking off, it should stop making bids."

THE CAUSE (gx10-1's read-only census, 7 days): `GateStack.on_terminal` called
`rest.wake("spoke")` on EVERY FINAL run, never checking the trigger -- 84 of
198 wakes came from `reachy-iv` FINAL runs, about 29 a day re-topping W, so
the robot kept itself awake by thinking. And `asleep` was full sleep only, so
through the blinking band every door was open: 18 `social.act` rows at depth
above 0 (10 rung 0, 8 rung 2).

THE PREDICATE: `RestScalar.quiet` (`brain/turn/gates.py`), true from
`QUIET_DEPTH` (0.3, the eyes' heavy-blink stage) and LATCHED until a wake lifts
W above the drowsy line. Every door below reads it, one test per door, each
refusing at depth 0.3 and admitting at 0.29.
"""

from __future__ import annotations

import ast
import dataclasses
import pathlib
import random
import types

import pytest
from brain.body import gaze_policy as gaze_mod
from brain.body import rest_watch as rest_watch_mod
from brain.body.rest_watch import RestWatcher
from brain.mind_loop import inner_life as inner_life_mod
from brain.mind_loop.activities import AVAILABLE, WATCH, Readings
from brain.mind_loop.say import NOT_ASLEEP, SayTask
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn import gates as gates_mod
from brain.turn.gates import (
    MODE_ENFORCE,
    MODE_OFF,
    GateConfig,
    GateStack,
)
from brain.turn.states import ROBOT_TRIGGERS, WAKE_TRIGGERS, RunState
from brain.turn.turns import Run

from tests.conftest import rest_scalar_at, rest_sink_to

#: The first heavy blink: every door shut. Read with a fallback ONLY so the
#: pre-459 tree collects and each arm fails on its own assertion; the
#: constant itself is pinned by its own arm below.
QUIET = getattr(gates_mod, "QUIET_DEPTH", 0.3)
AWAKE_ENOUGH = 0.29          # one step above it: every door open


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def make_stack(store, **knobs) -> GateStack:
    knobs.setdefault("addressing_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    return GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store, clock=ManualClock(), wall_clock=lambda: 1_760_000_000.0,
    )


def run_of(trigger: str) -> Run:
    return Run(run_id="r459", session_id="reachy-iv" if trigger == "inner_life"
               else "reachy", turn=Turn(text="", trigger=trigger),
               generation=0, started_at=0.0)


# ==========================================================================
# 1. ONLY HE WAKES IT
# ==========================================================================


def test_a_FINAL_inner_life_run_leaves_W_where_it_was(store):
    """THE CAUSE: an unspoken pass on `reachy-iv` reset W to full."""
    stack = make_stack(store)
    rest_sink_to(stack.rest, 0.5)
    before = stack.rest.w
    stack.on_terminal(run_of("inner_life"), RunState.FINAL)
    assert stack.rest.w == before, "the robot's own thought woke it"
    assert stack.rest.quiet is True


@pytest.mark.parametrize("trigger", list(ROBOT_TRIGGERS))
def test_no_run_the_robot_started_itself_wakes_it(store, trigger):
    stack = make_stack(store)
    rest_sink_to(stack.rest, 0.5)
    before = stack.rest.w
    stack.on_terminal(run_of(trigger), RunState.FINAL)
    assert stack.rest.w == before, trigger


@pytest.mark.parametrize("trigger", list(WAKE_TRIGGERS))
def test_a_FINAL_voice_run_sets_W_to_full(store, trigger):
    stack = make_stack(store)
    rest_sink_to(stack.rest, 0.5)
    stack.on_terminal(run_of(trigger), RunState.FINAL)
    assert stack.rest.w == 1.0
    assert stack.rest.quiet is False
    assert stack.rest.last_wake_reason == "spoke"


# ==========================================================================
# 2. QUIET ONCE IT BLINKS: the predicate, its latch, its constant
# ==========================================================================


def test_the_eyes_blink_depth_and_the_quiet_depth_are_ONE_constant():
    from body.shell import eyes as eyes_mod

    assert gates_mod.QUIET_DEPTH == eyes_mod.HEAVY_BLINK_DEPTH == 0.3


def test_quiet_starts_at_the_first_heavy_blink():
    assert rest_scalar_at(AWAKE_ENOUGH).quiet is False
    assert rest_scalar_at(QUIET).quiet is True
    assert rest_scalar_at(1.0).quiet is True
    assert rest_scalar_at(1.0, mode=MODE_OFF).quiet is False


def test_a_STIR_at_W_0_149_leaves_quiet_true_and_a_WAKE_clears_it():
    scalar = rest_scalar_at(0.0)
    scalar.w = 0.149
    scalar.tick(scalar.clock.now())          # the decay's own recompute
    assert scalar.resting is True and scalar.quiet is True
    scalar.stir("overheard")
    #: 0.299: depth 0.255, under the quiet line and over the resting exit.
    assert scalar.w == pytest.approx(0.299)
    assert scalar.depth < QUIET and scalar.resting is False
    assert scalar.quiet is True, "a stir reopened the doors"
    scalar.wake("voice")
    assert scalar.quiet is False
    assert scalar.last_wake_reason == "voice"


def test_the_latch_survives_a_restart(store):
    stack = make_stack(store)
    rest_sink_to(stack.rest, 1.0)
    stack.rest.stir("overheard")
    stack.rest.save(store)
    again = make_stack(store)
    again.rest.load(store)
    assert again.rest.quiet is True


# ==========================================================================
# 2b. EVERY DOOR, one test each: refuses at 0.3, admits at 0.29
# ==========================================================================


def _social(store, depth):
    from tests.rules.test_rest_asleep import social_at

    return social_at(store, depth)


def test_door_the_OPENING_ANSWER(store):
    moment, answerer, _hub, _relay, opening, scalar = _social(store, QUIET)
    assert answerer.answer(opening) is None
    rest_sink_to(scalar, AWAKE_ENOUGH)
    scalar._quiet_latched = False  # a fresh scalar at 0.29, not a stir
    assert answerer.answer(opening) is not None


def test_door_the_ACT_FUNNEL_every_rung(store):
    moment, answerer, _hub, _relay, _opening, scalar = _social(store, QUIET)
    for rung in sorted(social_rows.BUILT_RUNGS):
        if rung in (social_rows.RUNG_WORDS, social_rows.RUNG_OPEN):
            continue
        assert answerer.initiate(rung=rung, who="id:Ryan", why="t") is None, rung
    moment2, answerer2, *_ = _social(store, AWAKE_ENOUGH)
    assert answerer2.initiate(rung=social_rows.RUNG_GLANCE, who="id:Ryan",
                              why="t") is not None


def test_door_the_OCCASION_DRAIN(store):
    from tests.rules import test_social_initiate as si

    now = [1000.0]
    _m, _g, task = si.build(store, now=now, answerer=si._Answerer(), rest=QUIET)
    si.scene_row(store)
    si.an_agenda_intention(store)
    task.tick()
    #: 453: quiet short of full sleep is declined under its own name.
    assert task.declined[social_rows.DECLINE_QUIET] == 1

    now2 = [1000.0]
    _m, _g, task2 = si.build(store, now=now2, answerer=si._Answerer(),
                             rest=AWAKE_ENOUGH)
    task2.tick()
    assert task2.declined.get(social_rows.DECLINE_ASLEEP, 0) == 0
    assert task2.declined.get(social_rows.DECLINE_QUIET, 0) == 0


@pytest.mark.asyncio
async def test_door_SOCIAL_SUBMIT_takes_quiet_from_the_moment(store):
    from brain.social import submit as submit_mod

    class Engine:
        async def submit(self, turn):
            raise AssertionError("submitted while quiet")

    quiet = moment_mod.Moment(store, rest=rest_scalar_at(QUIET)).quiet()
    row = await submit_mod.submit(Engine(), store, enabled=True, rest_factor=0.7,
                                  asleep=quiet, session_id="reachy")
    assert row["reason"] == "resting"
    assert moment_mod.Moment(store, rest=rest_scalar_at(AWAKE_ENOUGH)).quiet() is False
    #: and the one site that threads it to perform -> l4 -> submit passes quiet.
    src = pathlib.Path(moment_mod.__file__).read_text()
    assert "asleep=self._moment.quiet(), hold=self._hold" in src


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger", list(ROBOT_TRIGGERS))
async def test_door_the_GATE_BACKSTOP(store, trigger):
    stack = make_stack(store)
    rest_sink_to(stack.rest, QUIET)
    refused = await stack.decide(Turn(text="", trigger=trigger))
    assert refused.admit is False and refused.which == f"rest:asleep:{trigger}"
    awake = make_stack(store)
    rest_sink_to(awake.rest, AWAKE_ENOUGH)
    assert (await awake.decide(Turn(text="", trigger=trigger))).admit is True


def test_the_APP_binds_the_mind_loops_door_to_QUIET():
    """The proposer, deliverer, scene pass, `mind_say` and the activities all
    read `MindLoop.asleep`; the app binds it to the latched predicate."""
    src = pathlib.Path(moment_mod.__file__).parents[1] / "app.py"
    found = []
    for node in ast.walk(ast.parse(src.read_text())):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "MindLoop"):
            found += [ast.unparse(k.value) for k in node.keywords if k.arg == "asleep"]
    assert found == ["lambda: self.gates.rest.quiet if self.gates else False"]


def _mind_loop(store, scalar):
    from tests.rules.test_mind_loop_deliver import ScriptedGateway, make_engine, make_loop

    engine = make_engine(store, ScriptedGateway())
    return make_loop(store, engine, asleep=lambda: scalar.quiet)


@pytest.mark.asyncio
async def test_door_the_PROPOSER(store):
    loop = _mind_loop(store, rest_scalar_at(QUIET))
    assert await loop.run_propose() == {"skipped": "asleep"}
    loop = _mind_loop(store, rest_scalar_at(AWAKE_ENOUGH))
    assert await loop.run_propose() != {"skipped": "asleep"}


@pytest.mark.asyncio
async def test_door_the_DELIVERER(store):
    loop = _mind_loop(store, rest_scalar_at(QUIET))
    assert await loop.run_deliver() == {"skipped": "asleep"}
    loop = _mind_loop(store, rest_scalar_at(AWAKE_ENOUGH))
    assert await loop.run_deliver() != {"skipped": "asleep"}


def test_door_the_SCENE_PASS(monkeypatch):
    trigger = inner_life_mod.Trigger(kind=inner_life_mod.TRIGGER_SCENE, why="w",
                                     observation="o")
    monkeypatch.setattr(inner_life_mod, "choose_trigger", lambda *a, **k: trigger)
    monkeypatch.setattr(inner_life_mod, "since_his_turn_s", lambda *a, **k: None)

    def due(depth):
        scalar = rest_scalar_at(depth)
        fake = types.SimpleNamespace(
            mind=types.SimpleNamespace(engine=object(), asleep=lambda: scalar.quiet),
            store=None)
        return inner_life_mod.InnerLife._scene_due(fake, None, {}, now=0.0)

    assert due(QUIET) is None
    assert due(AWAKE_ENOUGH) is trigger


@pytest.mark.asyncio
async def test_door_MIND_SAY(store):
    def ask(depth):
        scalar = rest_scalar_at(depth)
        mind = types.SimpleNamespace(store=store, now=lambda: 1000.0, config=None,
                                     asleep=lambda: scalar.quiet)
        return SayTask(mind)

    assert (await ask(QUIET).tick())["why"] == NOT_ASLEEP
    assert (await ask(AWAKE_ENOUGH).tick()).get("why") != NOT_ASLEEP


def test_door_the_ACTIVITIES_explore():
    def watch(depth):
        scalar = rest_scalar_at(depth)
        return AVAILABLE[WATCH](Readings(asleep=scalar.quiet))

    assert watch(QUIET) is False
    assert watch(AWAKE_ENOUGH) is True


def _gaze(policy, depth):
    scalar = rest_scalar_at(depth)
    return gaze_mod.GazePolicyDriver(
        policy, rng=random.Random(459), at=0.0,
        rest=lambda: (scalar.depth, scalar.resting, scalar.quiet))


def test_door_the_ARRIVAL_GLANCE():
    frame = {"target": {"yaw_deg": 12.0, "pitch_deg": 1.0}, "label": "Ryan"}
    quiet = _gaze(gaze_mod.Explore(), QUIET)
    assert quiet.on_frame(dict(frame), 1.0) is None
    assert quiet.glances == 0 and quiet.glances_refused == 1
    awake = _gaze(gaze_mod.Explore(), AWAKE_ENOUGH)
    assert awake.on_frame(dict(frame), 1.0) is not None
    assert awake.glances == 1


def test_door_EXPLORE():
    quiet = _gaze(gaze_mod.Explore(), QUIET)
    assert [quiet.tick(float(t)) for t in range(1, 60)] == [None] * 59
    assert quiet.counts.quiet == 59
    awake = _gaze(gaze_mod.Explore(), AWAKE_ENOUGH)
    assert any(awake.tick(float(t)) is not None for t in range(1, 60))
    assert awake.counts.quiet == 0


def test_door_FACE_FOLLOW_scales_by_one_minus_depth_and_stops_at_quiet():
    def frame(yaw):
        return {"target": {"yaw_deg": yaw, "pitch_deg": 0.0}, "label": "Ryan"}

    quiet = _gaze(gaze_mod.Follow(who="id:Ryan"), QUIET)
    assert quiet.on_frame(frame(10.0), 1.0) is None
    #: BRIEF 469: a named Follow moves, then looks -- the next look waits for
    #: the head to settle (no pose stream here: the move's own end) and steps
    #: `FOLLOW_STEP_FRACTION` of the error; 459's `1 - depth` scales that step.
    settled = 1.0 + gaze_mod.FOLLOW_SETTLE_FALLBACK_S + 0.1
    half = gaze_mod.FOLLOW_STEP_FRACTION
    drowsy = _gaze(gaze_mod.Follow(who="id:Ryan"), AWAKE_ENOUGH)
    assert drowsy.on_frame(frame(0.0), 1.0)["target"]["yaw_deg"] == 0.0
    got = drowsy.on_frame(frame(10.0), settled)["target"]["yaw_deg"]
    assert got == pytest.approx(10.0 * half * (1.0 - AWAKE_ENOUGH))
    awake = _gaze(gaze_mod.Follow(who="id:Ryan"), 0.0)
    awake.on_frame(frame(0.0), 1.0)
    assert awake.on_frame(frame(10.0), settled)["target"]["yaw_deg"] == 10.0 * half


# ==========================================================================
# 4. ARRIVALS: an anonymous pid beside a named person does not wake it
# ==========================================================================


async def _arrival(store, monkeypatch, *, named_present, subject="tr:f566d1", **row):
    from tests.rules import test_mind_presence_wakes as pw

    loop = pw.make_loop(store, engine=pw.StubEngine())
    spy = pw.RestSpy()
    loop.arrival_wake = spy
    monkeypatch.setattr(loop.say_task, "known_present",
                        lambda now: ["id:Ryan"] if named_present else [])
    await pw.prime(store, loop)
    pw.arrival_row(store, subject, **row)
    await loop.tick_presence()
    return loop, spy


@pytest.mark.asyncio
async def test_an_ANONYMOUS_arrival_beside_a_named_person_does_not_wake(store, monkeypatch):
    loop, spy = await _arrival(store, monkeypatch, named_present=True)
    assert spy.reasons == []
    assert loop.counters.presence_rest_wake_held_named == 1


@pytest.mark.asyncio
async def test_an_anonymous_arrival_into_an_EMPTY_room_wakes(store, monkeypatch):
    loop, spy = await _arrival(store, monkeypatch, named_present=False)
    assert spy.reasons == ["presence"]
    assert loop.counters.presence_rest_wake_held_named == 0


@pytest.mark.asyncio
async def test_a_NAMED_return_wakes_whoever_is_present(store, monkeypatch):
    loop, spy = await _arrival(store, monkeypatch, named_present=True,
                               subject="Ryan", identity="Ryan", key="id:Ryan",
                               named=True)
    assert spy.reasons == ["presence"]


# ==========================================================================
# 6. /health's rest block and the rest rows
# ==========================================================================


def test_the_rest_block_carries_quiet_and_the_last_wakes_cause():
    scalar = rest_scalar_at(QUIET)
    rows: list[dict] = []
    watcher = RestWatcher(scalar, push=lambda *a, **k: 0, ledger=rows.append)
    snap = watcher.snapshot(now=scalar.clock.now())
    assert snap["quiet"] is True and snap["last_wake"] is None
    scalar.wake("voice")
    snap = watcher.snapshot(now=scalar.clock.now())
    assert snap["quiet"] is False
    assert snap["last_wake"] == {"reason": "voice", "age_s": 0.0}


def test_the_quiet_instant_is_a_rest_ROW_of_its_own():
    """THE DONE reads the nap's dimming, quiet and asleep times off these rows."""
    scalar = rest_scalar_at(0.25)
    rows: list[dict] = []
    watcher = RestWatcher(scalar, push=lambda *a, **k: 0, ledger=rows.append,
                          w_row_period_s=1e9)
    watcher.tick(0.0)                         # the first (cadence) row
    rest_sink_to(scalar, QUIET)
    watcher.tick(0.0)
    assert [r["reason"] for r in rows][-1] == rest_watch_mod.ROW_QUIET
    assert rows[-1]["quiet"] is True and rows[0]["quiet"] is False
