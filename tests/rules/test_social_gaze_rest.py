"""Ryan's second rule on the idle head: the gaze policy fades out with sleep.

His words, verbatim, 2026-10-02 07:1xZ: "more feedback on the looking around,
if the robot is falling asleep it should essentially stop moving. The closer to
falling asleep, the less the movement. Once the eyes are blank it should stop
completely."

Two clauses, so two kinds of test here: a GRADIENT (goals per minute and yaw
range fall with `1 - depth`) and a STOP (at `resting` nothing is pushed at all,
and the orient reflex is off with it).

WHAT COULD BE WRONG HERE AND WOULD BE SILENT, WHICH IS WHY EACH TEST EXISTS

  * **The policy reads a depth that is always 0.** The seam is a callable
    (`gaze_policy.RestRead`) and a driver built without one is wide awake by
    design -- which is correct for `Follow(None)` and a catastrophe if `app.py`
    forgot to pass it. `test_the_app_binds_the_policy_to_the_one_live_scalar`
    asserts the wiring at the construction site, not the default.
  * **The gradient asserted off the constants instead of the behaviour.** A
    test that checked `rest_factor(0.5) == 0.5` would pass against a driver
    that never called it. Every number in the table below is measured off the
    pushed frames and the goals actually drawn, over a 600 s window.
  * **"Less" where the rule says "none".** `resting` is the boolean that turns
    the eyes off. A policy that merely slowed to a crawl would pass any
    "did it get quieter" assertion while the robot, eyes blank, kept turning
    its head. `test_at_resting_nothing_is_pushed_at_all` counts pushes and
    requires ZERO.
  * **`depth` set by hand.** No fixture here assigns `depth` or `resting`.
    Every state is reached by driving the scalar's own inputs -- `wake()` and
    `tick()` against a `ManualClock` -- and the scalar derives both itself.
    The one exception is documented at
    `test_depth_one_while_still_awake_does_not_divide_by_zero`, which sets `W`
    (an input, not a reading) because the state it needs is a single point on
    the decay curve that cannot be landed on by decaying onto it.
  * **The source being the ledger instead of the process.** `body.rest` is the
    RECORD of the scalar and can lag it. Nothing in this file reads the store;
    the tests hold a `RestScalar` and read it exactly as `app.py`'s lambda
    does, so a module that went to the store for this could not pass by
    accident.
  * **A rest read that throws taking the head down with it.**
    `test_a_rest_read_that_raises_leaves_the_head_moving` -- going still for a
    reason nobody can see is worse than the fault.
"""

from __future__ import annotations

import math
import random
import time as _time

import pytest
from brain.body.gaze_policy import (
    EXPLORE_PERIOD_S,
    SLEW_DEG_PER_S,
    YAW_MAX_DEG,
    Away,
    Explore,
    GazePolicyDriver,
    Orient,
    rest_factor,
)
from brain.turn import ManualClock
from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar

#: 1 minute, so the decay this file drives is seconds of ManualClock and not
#: hours. `tau_s()` floors at `REST_TAU_FLOOR_S` (60 s), which this is.
TAU_MIN = 1.0
#: The measurement window. Long enough that the awake case draws ~43 goals and
#: the drowsy case ~21, so goals-per-minute is a rate and not a coin toss.
WINDOW_S = 600.0
#: The relay's poll interval in the tests; `SYNTH_PERIOD_S` is 0.18 s, so every
#: push is due by the time it is asked for.
DT = 0.125
SEED = 20261002


def day() -> _time.struct_time:
    """Noon: outside `quiet_start`..`quiet_end`, so `tau_mult()` is 1.0.

    Pinned because `tau_s()` reads the hour from `localtime` and NOT from the
    injected clock: a decay test that let the real hour through would decay at
    half tau when the suite happened to run at night.
    """
    return _time.struct_time((2026, 10, 2, 12, 0, 0, 4, 275, 0))


def awake_scalar() -> tuple[RestScalar, ManualClock]:
    """A real `RestScalar` on a clock a test moves, fully awake."""
    clock = ManualClock()
    scalar = RestScalar(
        GateConfig(rest_mode=MODE_ENFORCE, rest_tau_min=TAU_MIN),
        clock, localtime=day,
    )
    scalar.wake("boot")
    return scalar, clock


def decay_until(scalar: RestScalar, clock: ManualClock, done, *,
                step: float = 0.5, limit: float = 10_000.0) -> float:
    """Advance the scalar's OWN clock and tick it until `done(scalar)`.

    This is the only way any state in this file is reached: `W` relaxes by
    `exp(-dt/tau)` in `RestScalar.tick` and the scalar computes `depth` and
    `resting` from it. Nothing here writes either.
    """
    waited = 0.0
    while not done(scalar) and waited < limit:
        clock.advance(step)
        scalar.tick()
        waited += step
    assert done(scalar), f"the scalar never got there in {limit} s (W={scalar.w})"
    return waited


class Measured:
    """What a 600 s explore window looked like, measured off the wire."""

    def __init__(self, label: str, depth: float, resting: bool, *,
                 goals: int, yaws: list[float], pushed: int, asleep: int,
                 moved: float, end: float = 0.0) -> None:
        self.label, self.depth, self.resting = label, depth, resting
        self.goals, self.pushed, self.asleep, self.moved = goals, pushed, asleep, moved
        self.yaws = yaws
        #: the relay clock this window ended on; the next window's `at0`
        self.end = end

    @property
    def goals_per_min(self) -> float:
        return self.goals / (WINDOW_S / 60.0)

    @property
    def yaw_range(self) -> float:
        return (max(self.yaws) - min(self.yaws)) if self.yaws else 0.0

    def __repr__(self) -> str:
        return (f"<{self.label} depth={self.depth:.4f} resting={self.resting} "
                f"goals/min={self.goals_per_min:.3f} yaw_range={self.yaw_range:.2f} "
                f"pushed={self.pushed} asleep={self.asleep}>")


def run_window(scalar: RestScalar, label: str, *,
               policy=None, driver: GazePolicyDriver | None = None,
               window_s: float = WINDOW_S, at0: float = 0.0) -> Measured:
    """Run `window_s` of explore against `scalar` and measure it.

    The scalar is READ, never ticked, inside the window: the point is to measure
    the policy AT a rest state, so the state is driven first and held while the
    relay's own clock runs. The two clocks are separate in the brain too -- the
    scalar is ticked by `RestWatcher` and the policy by the gaze relay.

    A GOAL is counted as a change in `(goal_yaw, goal_pitch)`, not in
    `_next_goal_at`: the pitch is a fresh `uniform` draw every time a goal is
    selected, so this counts selections exactly, and it does NOT count the
    bookkeeping `_asleep` does to keep the schedule level while the robot sleeps.

    `at0` CARRIES THE RELAY CLOCK FORWARD when a driver is reused across
    windows. The driver's `_next_push_at` and `_next_goal_at` are absolute
    times on that clock, so a second window that restarted at 0.0 would sit
    behind every deadline the first window left and push nothing -- which is a
    harness fault that looks exactly like the bug these tests hunt. `Measured.
    end` hands the next window its start.
    """
    if driver is None:
        # a check-in pushed 1e6 s out: this window is explore and nothing else
        driver = GazePolicyDriver(
            policy or Explore(checkin_s=(1_000_000.0, 2_000_000.0)),
            rng=random.Random(SEED), at=0.0,
            rest=lambda: (scalar.depth, scalar.resting))
    start_yaw = driver.yaw
    at, goals, pushed = float(at0), 0, 0
    stop = at + window_s
    yaws: list[float] = []
    asleep0 = driver.counts.asleep
    seen = (driver.goal_yaw, driver.goal_pitch)
    while at < stop:
        at += DT
        frame = driver.tick(at)
        now = (driver.goal_yaw, driver.goal_pitch)
        if now != seen:
            goals += 1
            seen = now
        if frame is not None:
            pushed += 1
            yaws.append(frame["target"]["yaw_deg"])
    return Measured(label, scalar.depth, scalar.resting, goals=goals, yaws=yaws,
                    pushed=pushed, asleep=driver.counts.asleep - asleep0,
                    moved=abs(driver.yaw - start_yaw), end=at)


# ---- the gradient and the stop, in one table ---------------------------------


def test_the_idle_head_fades_out_with_sleep_and_stops_when_the_eyes_go_blank() -> None:
    """THE RULE, measured: awake -> drowsy -> resting -> wake.

    Ryan, 2026-10-02: "if the robot is falling asleep it should essentially stop
    moving. The closer to falling asleep, the less the movement. Once the eyes
    are blank it should stop completely."

    Goals per minute and yaw range at each of the four states, every number off
    the pushed frames and the goals actually selected. The four states come from
    driving the scalar's own inputs: `wake()`, then `tick()` against a
    `ManualClock` until `depth` crosses 0.5, then until `resting` flips, then
    `wake()` again. Nothing assigns `depth` or `resting`.
    """
    scalar, clock = awake_scalar()

    awake = run_window(scalar, "awake")
    assert awake.depth == 0.0 and not awake.resting

    decay_until(scalar, clock, lambda s: s.depth >= 0.5)
    drowsy = run_window(scalar, "drowsy")
    assert 0.5 <= drowsy.depth < 1.0 and not drowsy.resting, drowsy

    decay_until(scalar, clock, lambda s: s.resting)
    resting = run_window(scalar, "resting")
    assert resting.resting, resting

    scalar.wake("name")
    woke = run_window(scalar, "wake")
    assert woke.depth == 0.0 and not woke.resting, woke

    for row in (awake, drowsy, resting, woke):
        print(row)

    # THE GRADIENT. Both quantities scale by `1 - depth`: the period is divided
    # by it (so the RATE is multiplied by it) and the yaw amplitude multiplied.
    #
    # THE EXPECTATION IS `1 - depth` SPELLED OUT HERE, never `rest_factor(...)`.
    # Routing it through the function under test makes the mutant poison the
    # expectation too: with `rest_factor` pinned at 1.0 the predicted drowsy rate
    # becomes the awake rate, which is exactly what the mutant produces, and the
    # test passes. It was written that way first and the must-fail run below
    # caught it only through a separate identity assertion -- the fixture sharing
    # the reader's own arithmetic, which is the fault this comment exists for.
    factor = 1.0 - drowsy.depth
    assert drowsy.goals_per_min == pytest.approx(awake.goals_per_min * factor, rel=0.12), (
        awake.goals_per_min, drowsy.goals_per_min, factor,
        "the goal period does not scale with 1 - depth")
    assert drowsy.yaw_range == pytest.approx(awake.yaw_range * factor, rel=0.05), (
        awake.yaw_range, drowsy.yaw_range, factor,
        "the yaw amplitude does not scale with 1 - depth")
    # and it is a real fall, not noise: comfortably less, both ways
    assert drowsy.goals_per_min < awake.goals_per_min * 0.75
    assert drowsy.yaw_range < awake.yaw_range * 0.75
    # the constant, checked AFTER the behaviour and never instead of it: a test
    # that fails here first tells a reader nothing about what the robot does.
    assert rest_factor(drowsy.depth) == pytest.approx(factor), (
        "rest_factor does not compute 1 - depth")

    # THE STOP. Not "less": none. Asserted on its own below as well.
    assert resting.pushed == 0, resting
    assert resting.goals == 0, resting
    assert resting.yaw_range == 0.0, resting
    assert resting.moved == 0.0, (resting.moved, "the head moved while asleep")

    # AND THE WAKE PUTS IT BACK. Nothing latches: a woken robot explores exactly
    # as it did before it ever got sleepy. This is also what proves the sleep
    # path did not quietly break explore -- a policy that stopped for good would
    # pass every assertion above.
    assert woke.goals_per_min == pytest.approx(awake.goals_per_min, rel=0.02), woke
    assert woke.yaw_range == pytest.approx(awake.yaw_range, rel=0.02), woke


def test_the_same_driver_stops_and_resumes_as_the_one_scalar_turns() -> None:
    """One driver, one scalar, four states in sequence -- the robot's own case.

    The table above builds a fresh driver per state so the windows are
    comparable. This is the continuity check that no state is latched in the
    driver: the SAME `GazePolicyDriver` is carried across the whole arc, so a
    `_next_goal_at` left parked (an earlier cut of this change set it to
    `math.inf` at factor 0 and froze the head for the life of the process)
    cannot pass.
    """
    scalar, clock = awake_scalar()
    driver = GazePolicyDriver(
        Explore(checkin_s=(1_000_000.0, 2_000_000.0)),
        rng=random.Random(SEED), at=0.0,
        rest=lambda: (scalar.depth, scalar.resting))

    first = run_window(scalar, "awake", driver=driver, window_s=120.0)
    assert first.pushed > 0 and first.goals > 0

    decay_until(scalar, clock, lambda s: s.resting)
    asleep = run_window(scalar, "resting", driver=driver, window_s=120.0,
                        at0=first.end)
    assert asleep.pushed == 0 and asleep.goals == 0, asleep
    assert asleep.asleep == pytest.approx(120.0 / DT, abs=2), asleep.asleep

    scalar.wake("name")
    again = run_window(scalar, "wake", driver=driver, window_s=120.0,
                       at0=asleep.end)
    assert again.pushed > 0, "the head never came back after a wake"
    assert again.goals > 0, "no new goal was ever selected after the wake"
    assert again.yaw_range > 0.5 * YAW_MAX_DEG, (
        again.yaw_range, "the head came back but barely moved")


# ---- the stop, on its own ----------------------------------------------------


def test_at_resting_nothing_is_pushed_at_all() -> None:
    """`Explore`, `Away` and `Orient` are all SILENT while the eyes are off.

    "Once the eyes are blank it should stop completely" -- `resting` is the one
    boolean that also turns the eyes off (`gates.py:715`), so it is the one that
    gates this. Zero frames, from all three policies, and the head does not
    move. `Orient` is included because a sleeping robot does not turn to a
    sound; see `test_the_orient_reflex_*` in `test_social_gaze_policy.py` for
    the other half of that, its speed while awake.
    """
    scalar, clock = awake_scalar()
    decay_until(scalar, clock, lambda s: s.resting)
    assert scalar.resting

    for policy in (Explore(), Explore(checkin_s=(0.1, 0.2)), Away("ryan"),
                   Away(None), Orient(yaw_deg=50.0, ttl_s=3.0)):
        driver = GazePolicyDriver(policy, rng=random.Random(SEED), at=0.0,
                                  rest=lambda: (scalar.depth, scalar.resting))
        before = (driver.yaw, driver.pitch)
        pushed = [f for f in (driver.tick(n * DT) for n in range(1, 400))
                  if f is not None]
        assert pushed == [], (policy.kind, len(pushed))
        assert (driver.yaw, driver.pitch) == before, (policy.kind, "the head moved")
        assert driver.counts.synthetic == 0, policy.kind
        assert driver.counts.asleep > 0, policy.kind


def test_at_resting_a_checkin_cannot_pass_a_face_either() -> None:
    """A check-in is a push too, and it is gated by `on_frame`, not by `tick`.

    `Explore`'s check-in passes a REAL perception face frame, which moves the
    head to the person. `on_frame` is driven by perception's arrival rate and
    not by the tick, so a gate that lived only in `tick` would let a check-in
    armed in the last awake second keep pushing faces while the eyes were off.
    """
    scalar, clock = awake_scalar()
    driver = GazePolicyDriver(Explore(checkin_s=(0.1, 0.2), checkin_dwell_s=60.0),
                              rng=random.Random(SEED), at=0.0,
                              rest=lambda: (scalar.depth, scalar.resting))
    face = {"target": {"yaw_deg": 12.0, "pitch_deg": 1.0}, "label": "ryan"}

    # awake. The first face is DROPPED -- `Explore` passes a face only during a
    # check-in -- but it records the presence the check-in needs; the tick then
    # finds `_next_checkin_at` (0.1-0.2 s out) due with a face present and arms
    # one, and from there the face passes. All pre-existing behaviour.
    assert driver.on_frame(face, 0.1) is None
    driver.tick(0.5)
    assert driver._checkin_until is not None, "the check-in never armed"
    assert driver.on_frame(face, 1.0) is face, "the check-in never passed a face"

    # and now it falls asleep with that check-in live
    decay_until(scalar, clock, lambda s: s.resting)
    assert driver.tick(2.0) is None
    assert driver._checkin_until is None, "a live check-in survived into sleep"
    assert driver.on_frame(face, 2.1) is None, "a face passed while the eyes were off"


# ---- the factor-zero point ---------------------------------------------------


def test_depth_one_while_still_awake_does_not_divide_by_zero() -> None:
    """The one state the factor-zero branch exists for, and it IS reachable.

    `depth` saturates at 1.0 at exactly `W == rest_at` and `resting` turns true
    at exactly `W < rest_at` (`gates.py:742`, `:892-898`), so the single point
    `W == rest_at` is awake with `1 - depth == 0`. The period is DIVIDED by that
    factor, so this point is a division by zero unless it is answered.

    WHY THIS TEST SETS `W` AND THAT IS STILL NOT SETTING `depth`. `W` is the
    scalar's input -- what `wake`, `stir`, `tick` and `_apply_doze` all write --
    and `depth` and `resting` are derived from it HERE by the scalar's own
    `_recompute`, which `tick` calls. The state cannot be reached by decaying
    onto it: `W` arrives at `rest_at` by `exp(-dt/tau)`, so landing exactly on
    it is a measure-zero float coincidence. That is also why the guard is for
    correctness and not for a state the robot sits in.

    What "answered" means: the period is INFINITE in the sense that matters --
    no new goal is ever selected and the head does not move -- while the goal
    SCHEDULE stays a finite number, so a wake from here re-arms it instead of
    finding it parked at `math.inf`.
    """
    scalar, clock = awake_scalar()
    scalar.w = scalar.config.rest_rest_at
    scalar.last_tick = clock.now()
    scalar.tick(clock.now())          # dt == 0: the scalar recomputes, W stands

    assert scalar.depth == 1.0, scalar.depth
    assert not scalar.resting, "the premise of this test is gone; read the docstring"
    assert rest_factor(scalar.depth) == 0.0

    driver = GazePolicyDriver(Explore(checkin_s=(1e6, 2e6)),
                              rng=random.Random(SEED), at=0.0,
                              rest=lambda: (scalar.depth, scalar.resting))
    before = (driver.yaw, driver.pitch)
    rng_before = driver.rng.getstate()
    ticks = 2000
    pushed = [f for f in (driver.tick(n * DT) for n in range(1, ticks + 1))
              if f is not None]                       # no exception: that is the test

    assert math.isfinite(driver._next_goal_at), (
        driver._next_goal_at, "the goal schedule parked at infinity; a wake "
        "from here would never select another goal")
    assert (driver.yaw, driver.pitch) == before, "the head moved at factor zero"
    assert driver.goal_yaw == 0.0 and driver.goal_pitch == 0.0
    assert driver.rng.getstate() == rng_before, (
        "an rng draw was burned at factor zero; the goal sequence would then "
        "depend on how long the robot sat at depth 1")
    # it is awake, so it still HOLDS the slot -- it has stopped moving, not
    # stopped existing. The stop comes with `resting`, asserted elsewhere.
    assert len(pushed) > 0
    assert {round(f["target"]["yaw_deg"], 2) for f in pushed} == {round(before[0], 2)}

    # and it comes back
    scalar.wake("name")
    after = run_window(scalar, "wake", driver=driver, window_s=120.0,
                       at0=ticks * DT)
    assert after.goals > 0 and after.pushed > 0, after


# ---- the must-fail -----------------------------------------------------------


def test_a_policy_that_ignores_depth_fails_the_gradient(monkeypatch) -> None:
    """THE MUTANT. `rest_factor` returning 1.0 regardless must not pass.

    This is the test that makes the test above mean something. With the scale
    pinned at 1.0 the driver still runs, still pushes, still looks entirely
    healthy on `/health` -- and renders a robot that watches the room exactly as
    briskly at depth 0.95 as it does wide awake, which is the fault Ryan
    reported. So the mutant is installed here and the two gradient assertions
    are asserted to BREAK, both of them, by a wide margin.
    """
    monkeypatch.setattr("brain.body.gaze_policy.rest_factor", lambda depth: 1.0)

    scalar, clock = awake_scalar()
    awake = run_window(scalar, "awake")
    decay_until(scalar, clock, lambda s: s.depth >= 0.5)
    drowsy = run_window(scalar, "drowsy")
    # spelled out, for the reason the real test spells it out
    factor = 1.0 - drowsy.depth

    assert 0.5 <= drowsy.depth < 1.0, drowsy
    # the mutant's tell: no gradient at all
    assert drowsy.goals_per_min == pytest.approx(awake.goals_per_min, rel=0.02), (
        awake, drowsy)
    assert drowsy.yaw_range == pytest.approx(awake.yaw_range, rel=0.02), (awake, drowsy)
    # which is exactly what the real test forbids
    with pytest.raises(AssertionError):
        assert drowsy.goals_per_min == pytest.approx(
            awake.goals_per_min * factor, rel=0.12)
    with pytest.raises(AssertionError):
        assert drowsy.yaw_range == pytest.approx(awake.yaw_range * factor, rel=0.05)

    # the STOP is a separate mechanism (`resting`, not the factor) and the
    # mutant does NOT break it -- recorded so nobody reads this test as
    # covering both halves.
    decay_until(scalar, clock, lambda s: s.resting)
    assert run_window(scalar, "resting").pushed == 0


# ---- the seam ----------------------------------------------------------------


def test_the_app_binds_the_policy_to_the_one_live_scalar() -> None:
    """`app.py` passes a callable over `self.gates.rest`, not a second copy.

    The fault this forbids is a second source of truth. `body.rest` is the
    RECORD of the scalar and can lag it by up to the keepalive; a policy reading
    the store would disagree with the process that `wake()` had just reset. So
    the construction site is asserted on the source: it must read
    `self.gates.rest` and it must not read the store.
    """
    import inspect

    from brain.app import Brain

    src = inspect.getsource(Brain.start)
    head = src[src.index("self.gaze_relay = GazeRelay"):]
    head = head[:head.index("Task 43 Part A")] if "Task 43 Part A" in head else head
    assert "rest=lambda: (self.gates.rest.depth, self.gates.rest.resting)" in head, head
    assert "body.rest" not in head and "state.rest" not in head, (
        head, "the policy must read the in-process scalar, never the record")


def test_a_driver_with_no_rest_read_is_wide_awake() -> None:
    """No callable means awake, which is the pre-rule behaviour exactly.

    `Follow(None)` with the knob off must be untouched by this change set, and
    every existing test builds its driver without a `rest=`. So the default has
    to be "awake" -- but that also means a forgotten wire-up is silent, which is
    why the test above asserts the wire-up itself.
    """
    driver = GazePolicyDriver(Explore(), rng=random.Random(SEED), at=0.0)
    assert driver.rest_read is None
    assert driver._rest() == (0.0, False)
    frame = driver.tick(1.0)
    assert frame is not None
    snap = driver.snapshot(at=1.0)
    assert snap["rest"] == {"depth": 0.0, "resting": False, "factor": 1.0}


def test_a_rest_read_that_raises_leaves_the_head_moving() -> None:
    """A throw reads as awake and lands in `last_error`; it never stops the head.

    Same rule as `on_change`: "a row never stops the head". A rest read that
    took the head down would make the robot go still for a reason visible
    nowhere, which is strictly worse than the fault that caused it -- so the
    failure mode is the loud one.
    """
    def boom() -> tuple[float, bool]:
        raise RuntimeError("no scalar")

    driver = GazePolicyDriver(Explore(checkin_s=(1e6, 2e6)),
                              rng=random.Random(SEED), at=0.0, rest=boom)
    pushed = [f for f in (driver.tick(n * DT) for n in range(1, 400))
              if f is not None]
    assert pushed, "a throwing rest read silenced the head"
    assert driver.last_error is not None and "RuntimeError" in driver.last_error
    assert "no scalar" in driver.last_error
    # and at full rate: a throw is not a depth
    yaws = [f["target"]["yaw_deg"] for f in pushed]
    assert max(yaws) - min(yaws) > 0.5 * YAW_MAX_DEG, (max(yaws) - min(yaws))


def test_the_scaling_touches_no_constant_and_no_wake_path() -> None:
    """The halving's constants and the scalar's own state are both untouched.

    `rest_factor` is a SCALE applied at the tick; it does not retune
    `SLEW_DEG_PER_S` or `EXPLORE_PERIOD_S` (Ryan's first rule, which this builds
    on top of), and the driver never calls `wake`, `stir`, `tick` or
    `request_doze` on the scalar -- the wake path is the name-gate's and the
    scalar's business, not the head's.
    """
    assert SLEW_DEG_PER_S == 17.5 and EXPLORE_PERIOD_S == (16.0, 40.0)

    scalar, clock = awake_scalar()
    decay_until(scalar, clock, lambda s: s.depth >= 0.5)
    w_before, tick_before, reason = scalar.w, scalar.last_tick, scalar.last_reset_reason

    run_window(scalar, "drowsy")

    assert scalar.w == w_before, "the gaze policy moved W"
    assert scalar.last_tick == tick_before, "the gaze policy ticked the scalar"
    assert scalar.last_reset_reason == reason
    assert scalar._doze_intent is None
