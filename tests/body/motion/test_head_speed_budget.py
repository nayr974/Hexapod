"""The head's angular-speed budget: the cap, its three bounds, the lease.

TASK 145, out of the 2026-10-06 head-motion incident. Ryan, 01:3xZ:

    "why would the head movement and speed not be throttled?"

It was. Every limiter in the head path lived in the ASKER, and on 2026-10-06
an asker was lied to about where the head was. This file pins the bound that
replaced it, and the three measured numbers that chose its value.

WHY THREE BOUNDS AND NOT ONE VALUE

CLAUDE.md's `lowest_rung` lesson, read from the other side: a constant no
test can reach is where a wrong number waits through a green receipt. A
single-value pin on the headroom goes green on a number nobody can
re-derive. So the interval is pinned from BOTH sides and the floor that
actually selected 1.75 is pinned too, and each pin is driven at a value that
must be refused as well as one that must pass.

EVERY NUMBER HERE WAS MEASURED, NOT ASSUMED. The peaks below come from the
real integrator at 47 Hz over the real voices, 2026-10-06, worktree
`task-145-motion-budget`:

    gaze step 63 deg (the incident's own shape)   144.37 deg/s
    gaze step 60 deg (the design's reach)         137.49 deg/s
    gaze ramp at 35 deg/s (the orient as designed) 33.95 deg/s
    gaze ramp at 17.5 deg/s (the idle slew)        17.05 deg/s
    EmotionVoice 'curious'                         55.10 deg/s
                         (0.00 since brief 377: no emotion pulls head.yaw)
    LookVoice('left')                             125.75 deg/s
    ConfusedShakeVoice(alpha=1.0)                 335.43 deg/s
                         (329.83 since brief 377's zero-mean yaw phase)
    DirectedTurnVoice(60 deg, 0.5 s ramp)         173.42 deg/s
"""

from __future__ import annotations

import math

import pytest
from body.motion import budget as bud
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    build_default_channels,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import (
    AttentionVoice,
    BreathingVoice,
    ConfusedShakeVoice,
    DirectedTurnVoice,
    EmotionVoice,
    LookVoice,
    SurprisedImpulseVoice,
)

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi

#: results 144: the brain's declared reach and the orient's deadline, which
#: between them set the headroom's FLOOR. Spelled here, not imported, because
#: these are the brain's numbers and this is a body test.
YAW_MAX_DEG = 60.0
ORIENT_TTL_S = 3.0

#: results 144, measured: the incident's move as the LEDGER reports it --
#: amplitude over `held_s` from the `body.pose` completion row. An AVERAGE.
INCIDENT_LEDGER_DEG_PER_S = 91.2
#: The same move's INSTANTANEOUS peak, measured at the integrator here. About
#: 1.58x the average, and the quantity this cap actually binds on.
INCIDENT_PEAK_DEG_PER_S = 144.37
#: The fastest CONTINUOUS-target path measured at the body: the `curious`
#: emotion spec's yaw pull. This is the bound that chose 1.75.
FASTEST_CONTINUOUS_DEG_PER_S = 55.10


class _Cam:
    """A `camera_worker` duck type: one fixed head yaw, full weight."""

    def __init__(self, yaw_rad: float) -> None:
        self.yaw = yaw_rad

    def get_attention_target(self):
        from body.motion.attention import AttentionTarget

        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, 0.0, self.yaw),
            body_yaw=None, weight=1.0, source="test",
        )


def _drive(voices, ticks: int, budget=None, mutate=None) -> tuple[float, list]:
    """Run the real integrator and return (peak |head.yaw v| in deg/s, channels)."""
    channels = build_default_channels()
    if callable(voices):
        voices = voices(channels)
    peak = 0.0
    t = 0.0
    for i in range(ticks):
        if mutate is not None:
            mutate(i, t, voices)
        step(channels, voices, t, DT, budget=budget)
        peak = max(peak, abs(channels[CH_HEAD_YAW].v))
        t += DT
    return peak * DEG, channels


def _spec(tag: str, intensity: float) -> EmotionVoice:
    """One `EmotionVoice` holding `tag` at `intensity`, bumped at t=0.

    A factory and not a fixture: every drive in this file builds its own
    channels, and an `EmotionState` shared between two drives would carry the
    first drive's decay into the second.
    """
    state = EmotionState()
    state.bump(tag, intensity, 0.0)
    return EmotionVoice(state)


def _curious(intensity: float) -> EmotionVoice:
    """The spec brief 319 names, at the intensity asked for.

    `MAX_INTENSITY` is 1.5, so 1.0 is NOT full strength -- the brief says "at
    intensity 1.0 AND at 0.2" and both are literal intensities, not fractions
    of the maximum. Spelled through this helper so neither is silently
    normalised.
    """
    return _spec("curious", intensity)


# ---------------------------------------------------------------------------
# The cap's EXPRESSION. Never the product.
# ---------------------------------------------------------------------------


def test_the_cap_is_derived_from_the_two_declared_slews_and_not_typed() -> None:
    """The cap must follow the two slews if they move -- and both moved
    inside four days (2026-10-02, Ryan's halving of the idle slew, and
    2026-10-05). A product typed out would not have followed them.

    Asserted structurally, by reading the module's own source: a value test
    alone passes on a hard-coded 61.25.
    """
    expected = max(bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S) * bud.HEADROOM
    assert bud.HEAD_YAW_CAP_DEG_PER_S == expected
    assert bud.HEAD_YAW_CAP_RAD_PER_S == math.radians(expected)

    import ast
    import pathlib

    src = pathlib.Path(bud.__file__).read_text()
    assign = [
        line for line in src.splitlines()
        if line.startswith("HEAD_YAW_CAP_DEG_PER_S")
    ]
    assert len(assign) == 1
    assert "max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM" in assign[0]
    # And the product appears nowhere in the module's CODE. Checked over the
    # AST's numeric constants rather than over the text, because the
    # derivation is explained in prose and prose may quote the number -- a
    # text search would fail on the explanation and pass on a typed product
    # spelled `61.250`.
    numbers = {
        node.value for node in ast.walk(ast.parse(src))
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    }
    assert expected not in numbers, f"the cap's product is typed out: {expected}"
    assert bud.SLEW_DEG_PER_S in numbers and bud.ORIENT_SLEW_DEG_PER_S in numbers


def test_the_body_and_the_brain_agree_on_the_declared_slews() -> None:
    """The `MOTION_DETAIL_REQUIRED` discipline, applied to two floats.

    The body does not import the brain and the brain does not import the
    body, so the two slews are spelled twice. That is a contract only while
    something asserts the spellings equal; without this test it is a copy,
    and a copy drifts silently -- which is precisely how a declared 35.0
    came to be exceeded by 2.6x without any test going red.
    """
    from brain.body import gaze_policy as gp

    assert bud.SLEW_DEG_PER_S == gp.SLEW_DEG_PER_S
    assert bud.ORIENT_SLEW_DEG_PER_S == gp.ORIENT_SLEW_DEG_PER_S
    # And the orient's is the larger, which is what makes `max` the right
    # reduction rather than an arbitrary one.
    assert gp.ORIENT_SLEW_DEG_PER_S > gp.SLEW_DEG_PER_S


# ---------------------------------------------------------------------------
# THE THREE BOUNDS. All three reachable; the chosen value inside all three.
# ---------------------------------------------------------------------------


def test_bound_one_the_headroom_is_at_least_one_so_an_orient_still_arrives() -> None:
    """FLOOR 1: below 1.0 the cap refuses the orients the design intends.

    `ORIENT_TTL_S` is 3.0 s over a +-60 deg reach, so a 60 deg orient takes
    60/35 = 1.714 s at the declared slew and arrives with 1.29 s to spare.
    Driven at a REFUSING value as well as a passing one, so the bound is seen
    to fail before it is trusted.
    """
    assert bud.HEADROOM >= 1.0

    travel_s = YAW_MAX_DEG / bud.ORIENT_SLEW_DEG_PER_S
    assert travel_s == pytest.approx(1.714, abs=0.01)
    assert travel_s < ORIENT_TTL_S
    # The cap in force must let that orient through: the head has to be able
    # to keep up with a target moving at the declared slew.
    assert bud.HEAD_YAW_CAP_DEG_PER_S >= bud.ORIENT_SLEW_DEG_PER_S

    # The refusing side of the same bound, driven: a headroom of 0.4 puts the
    # cap at 14 deg/s and a 60 deg orient needs 4.29 s -- past the deadline.
    too_slow = max(bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S) * 0.4
    assert YAW_MAX_DEG / too_slow > ORIENT_TTL_S


def test_bound_two_the_headroom_clears_the_fastest_continuous_path() -> None:
    """FLOOR 2, the bound that CHOSE 1.75 -- kept as history since brief 377.

    The fastest continuous-target path measured at the body was the
    `curious` emotion spec's yaw pull, 55.10 deg/s; 55.10/35.0 = 1.574. Brief
    377 (decision 146) removed every emotion's head.yaw pull, so the path is
    re-run here for EVERY spec and reads zero, and the headroom still sits at
    or above the historical floor it was chosen from (it is not re-chosen by
    377). A yaw pull returning to a spec would show here as a non-zero peak.
    """
    from body.motion.emotion_specs import EMOTION_SPECS

    for name in sorted(EMOTION_SPECS):
        peak, _ = _drive(lambda ch, n=name: [_spec(n, MAX_INTENSITY)], 200)
        assert peak == 0.0, f"{name} drove head.yaw at {peak:.2f} deg/s"

    floor = FASTEST_CONTINUOUS_DEG_PER_S / max(
        bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S)
    assert floor == pytest.approx(1.574, abs=0.03)
    assert bud.HEADROOM >= floor


def test_bound_three_the_headroom_is_under_the_value_that_does_nothing() -> None:
    """CEILING: at or above 2.606 the cap passes the incident and is inert.

    AND THE UNIT TRAP, which brief 145 has wrong. 91.2 deg/s is an AVERAGE --
    results 144 derives it as a move's amplitude over its `held_s` from the
    `body.pose` completion row. This cap binds on the INSTANTANEOUS
    post-integration velocity, which on a critically damped step is ~1.58x
    larger: the same 63 deg move measures 144.37 deg/s here. So there are TWO
    does-nothing ceilings, the ledger's and the integrator's, and both are
    pinned because a reader who re-derives the bound either way must not get
    two intervals and no warning. The ledger's is tighter and binds.
    """
    slew = max(bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S)
    ledger_ceiling = INCIDENT_LEDGER_DEG_PER_S / slew
    assert ledger_ceiling == pytest.approx(2.606, abs=0.005)

    peak, _ = _drive(lambda ch: [
        AttentionVoice(camera_worker=_Cam(math.radians(63.0)),
                       emotion_state=EmotionState(), channels=ch)
    ], 200)
    assert peak == pytest.approx(INCIDENT_PEAK_DEG_PER_S, abs=1.0)
    instant_ceiling = peak / slew
    assert instant_ceiling == pytest.approx(4.125, abs=0.05)

    assert ledger_ceiling < instant_ceiling, "the ledger's ceiling is the tighter one"
    assert bud.HEADROOM < ledger_ceiling
    # Seen to fail: a headroom at the ledger ceiling would pass the incident's
    # average untouched, which is what "does nothing" means.
    assert slew * ledger_ceiling == pytest.approx(INCIDENT_LEDGER_DEG_PER_S, abs=0.01)


# ---------------------------------------------------------------------------
# REFUSED and PASSED, each driven once. CLAUDE.md: a check is seen to fail
# before it is trusted.
# ---------------------------------------------------------------------------


def test_the_incident_is_refused_by_the_budget() -> None:
    """The 63 deg step from a still head -- 2026-10-06's own shape.

    Red without the budget (144.37 deg/s), bounded with it. Both halves in
    one test on purpose: the pass alone is a green receipt over an unbounded
    head, and the measurement of the refusal is what makes the cap readable.
    """
    uncapped, _ = _drive(lambda ch: [
        AttentionVoice(camera_worker=_Cam(math.radians(63.0)),
                       emotion_state=EmotionState(), channels=ch)
    ], 300)
    assert uncapped > INCIDENT_LEDGER_DEG_PER_S, "the pre-cap body is not fast enough to test"

    budget = bud.HeadSpeedBudget()
    capped, channels = _drive(lambda ch: [
        AttentionVoice(camera_worker=_Cam(math.radians(63.0)),
                       emotion_state=EmotionState(), channels=ch)
    ], 300, budget=budget)
    assert capped <= bud.HEAD_YAW_CAP_DEG_PER_S + 1e-9
    # It is bounded, not refused: the head still gets there.
    assert channels[CH_HEAD_YAW].p * DEG == pytest.approx(61.4, abs=1.5)
    assert budget.clamped_moves == 1
    assert budget.clamped_ticks > 0
    # AND THE UNIT OF `peak_refused_deg_per_s`, WHICH IS A TRAP OF ITS OWN.
    # It is the fastest the cap was ASKED for, not what the head would have
    # reached without one: the cap acts on every tick, so the velocity never
    # accumulates to the unbounded trajectory's peak. The same 63 deg step
    # reads 144.4 deg/s unbounded and ~106.7 as a single-tick offer against a
    # cap that is already holding. Both are real; they are different
    # quantities, and a reader who takes this field for the first would
    # under-report the incident by a third.
    assert budget.peak_refused_deg_per_s < uncapped
    assert budget.peak_refused_deg_per_s == pytest.approx(106.7, abs=2.0)
    assert budget.peak_refused_deg_per_s > bud.HEAD_YAW_CAP_DEG_PER_S
    assert budget.last_reason is not None and "head.yaw" in budget.last_reason


def test_the_designed_slews_pass_the_budget_untouched() -> None:
    """A ramp at either declared slew is not touched. This is the legitimate
    case, and the cap must not cost it anything measurable."""
    for rate in (bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S):
        cam = _Cam(0.0)
        state = [0.0]

        def mutate(i, t, voices, cam=cam, rate=rate, state=state):
            state[0] += DT
            cam.yaw = min(math.radians(YAW_MAX_DEG), math.radians(rate) * state[0])

        budget = bud.HeadSpeedBudget()
        peak, _ = _drive(lambda ch, cam=cam: [
            AttentionVoice(camera_worker=cam, emotion_state=EmotionState(), channels=ch)
        ], 300, budget=budget, mutate=mutate)
        assert peak < bud.HEAD_YAW_CAP_DEG_PER_S, f"{rate} deg/s ramp hit the cap"
        assert budget.clamped_ticks == 0
        assert budget.last_reason is None
        assert budget.moving_ticks > 0, "the denominator is zero: nothing was measured"


def test_an_unbudgeted_channel_is_not_capped() -> None:
    """head.pitch has no declared slew anywhere in either package, so it has
    no cap. Asserted rather than left implied: a budget that quietly bound
    every channel would be a retune of the whole spring system under a name
    that says it is about yaw.
    """
    budget = bud.HeadSpeedBudget()
    assert CH_HEAD_PITCH not in budget.caps
    assert budget.apply(CH_HEAD_PITCH, 7.5) == 7.5
    assert budget.clamped_ticks == 0


# ---------------------------------------------------------------------------
# THE LEASE, and the two measurements that force it to exist.
# ---------------------------------------------------------------------------


def test_the_two_finite_gestures_are_faster_than_any_legal_headroom() -> None:
    """The measurement that forces the lease, and the gap brief 145 has.

    Brief 145 derives the headroom's interval from `follow` alone and never
    measured the body's own one-shot gestures. Both are above the TOP of that
    whole interval, so no headroom leaves them as they are and the brief's
    "anywhere strictly inside leaves the legitimate case alone" is false for
    these two.
    """
    slew = max(bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S)
    ceiling = INCIDENT_LEDGER_DEG_PER_S / slew

    look, _ = _drive(lambda ch: [LookVoice("left", 0.0)], 120)
    shake, _ = _drive(lambda ch: [ConfusedShakeVoice(MAX_INTENSITY, 0.0)], 120)
    assert look == pytest.approx(125.75, abs=2.0)
    # 335.43 before brief 377 phased the yaw so the shake's mean is its
    # centre (the gaze target); re-measured, not quoted.
    assert shake == pytest.approx(329.83, abs=5.0)
    assert look / slew > ceiling
    assert shake / slew > ceiling


def test_a_leased_gesture_runs_exactly_as_it_did_before_the_budget() -> None:
    """The lease lifts the budget entirely, so a leased gesture is bit-for-bit
    what it was. That is a stronger statement than "it is not slowed much",
    and it is the one worth asserting: the lease must not become a second,
    quieter cap on a gesture nobody re-measured.
    """
    for make in (lambda ch: [LookVoice("left", 0.0)],
                 lambda ch: [ConfusedShakeVoice(MAX_INTENSITY, 0.0)]):
        free, free_ch = _drive(make, 120)
        budget = bud.HeadSpeedBudget()
        leased, leased_ch = _drive(make, 120, budget=budget)
        assert leased == free
        assert leased_ch[CH_HEAD_YAW].p == free_ch[CH_HEAD_YAW].p
        assert budget.clamped_ticks == 0
        # Not silent. The lifted ticks are counted, which is how a reader
        # tells "the cap never bound" from "the cap was not in force".
        assert budget.leased_ticks > 0


def test_the_lease_dies_with_the_voice_and_the_cap_comes_straight_back() -> None:
    """A lease covers exactly the ticks the gesture is alive for.

    The failure this closes is a lease that outlives its gesture: a glance
    that leaves the head uncapped afterwards is worse than no cap, because
    the surface says a cap is in force.
    """
    look = LookVoice("left", 0.0)
    assert look.is_alive(0.0) and not look.is_alive(look.TOTAL_S + 0.01)
    budget = bud.HeadSpeedBudget()
    channels = build_default_channels()
    cam = _Cam(math.radians(63.0))
    voices = [look, AttentionVoice(camera_worker=cam, emotion_state=EmotionState(),
                                   channels=channels)]
    peaks_after_death = 0.0
    t = 0.0
    for _ in range(300):
        step(channels, voices, t, DT, budget=budget)
        if t > look.TOTAL_S:
            peaks_after_death = max(peaks_after_death, abs(channels[CH_HEAD_YAW].v))
        t += DT
    assert peaks_after_death <= bud.HEAD_YAW_CAP_RAD_PER_S + 1e-9
    assert budget.leased_ticks > 0


def test_the_directed_turn_is_capped_and_holds_no_lease() -> None:
    """`DirectedTurnVoice` is the fastest thing in the system and the one most
    likely to storm: its amplitude is a bearing the WIRE names (`look_at`
    with `kind != "person"`), and the DoA input behind it has an open sign
    question and rose 35-fold before 2026-10-06's disarm. So it is capped,
    and the absence of a lease is asserted, not assumed.
    """
    assert not getattr(DirectedTurnVoice, "speed_cap_lease", ())
    free, _ = _drive(lambda ch: [DirectedTurnVoice(math.radians(60.0), 0.5, 1.0, 0.0)], 250)
    assert free == pytest.approx(173.42, abs=3.0)

    budget = bud.HeadSpeedBudget()
    capped, _ = _drive(
        lambda ch: [DirectedTurnVoice(math.radians(60.0), 0.5, 1.0, 0.0)], 250,
        budget=budget,
    )
    assert capped <= bud.HEAD_YAW_CAP_DEG_PER_S + 1e-9
    assert budget.clamped_moves >= 1


def test_only_the_measured_gestures_hold_a_lease_and_on_which_channels() -> None:
    """The exempt set is enumerated WITH ITS CHANNELS, so adding a third voice
    -- or a third channel to an existing one -- is a test change.

    A lease added quietly to a new voice is a hole in the only bound no
    writer can reach, and it would leave a green suite behind it. TASK 319
    makes the CHANNELS part of the enumeration for the same reason one level
    down: `ConfusedShakeVoice` held a head.yaw lease and gained two antenna
    channels, and a name-only enumeration would not have moved.

    SEEN TO FAIL on the pre-319 code: the mapping there is two voices, and
    `ConfusedShakeVoice`'s lease is `(CH_HEAD_YAW,)` alone.
    """
    from body.motion import voices as vmod

    leased = {
        name: set(getattr(getattr(vmod, name), "speed_cap_lease", ()))
        for name in dir(vmod)
        if name.endswith("Voice")
        and getattr(getattr(vmod, name), "speed_cap_lease", ())
    }
    assert leased == {
        # The 40 deg glance, 125.75 deg/s on head.yaw (2026-10-06).
        "LookVoice": {CH_HEAD_YAW},
        # The "no" shake: 335.43 deg/s on head.yaw and 134.87 on each antenna.
        "ConfusedShakeVoice": {CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT},
        # The "OH!" kick, 286.48 deg/s on each antenna, for ONE tick.
        "SurprisedImpulseVoice": {CH_ANT_LEFT, CH_ANT_RIGHT},
    }


# ---------------------------------------------------------------------------
# The counters themselves.
# ---------------------------------------------------------------------------


def test_the_counters_carry_a_denominator_and_an_episode_count() -> None:
    """`clamped_ticks` at 47 Hz is not comparable with results 144's moves/h.

    `moving_ticks` is the scale and `clamped_moves` is the quantity a reader
    compares -- one per episode, not one per tick. Asserted against a drive
    that clamps twice with a quiet gap between.
    """
    budget = bud.HeadSpeedBudget()
    cap = bud.HEAD_YAW_CAP_RAD_PER_S
    for _ in range(5):
        budget.apply(CH_HEAD_YAW, cap * 3.0)
    assert budget.clamped_ticks == 5
    assert budget.clamped_moves == 1
    for _ in range(3):
        budget.apply(CH_HEAD_YAW, cap * 0.1)
    for _ in range(2):
        budget.apply(CH_HEAD_YAW, cap * 3.0)
    assert budget.clamped_moves == 2
    assert budget.clamped_ticks == 7
    assert budget.moving_ticks == 10
    assert budget.clamped_ticks <= budget.moving_ticks


def test_a_refusal_bounds_in_both_directions_and_keeps_the_sign() -> None:
    """A cap that only bound one direction would leave the head free to lunge
    the other way, which is half a bound and reads as a whole one."""
    budget = bud.HeadSpeedBudget()
    cap = bud.HEAD_YAW_CAP_RAD_PER_S
    assert budget.apply(CH_HEAD_YAW, cap * 4.0) == pytest.approx(cap)
    assert budget.apply(CH_HEAD_YAW, -cap * 4.0) == pytest.approx(-cap)
    assert budget.peak_refused_deg_per_s == pytest.approx(cap * 4.0 * DEG, abs=0.1)


def test_the_health_detail_is_absent_not_zeroed_without_a_budget() -> None:
    """`camera_detail`'s rule, one field down: a zero refusal count from a
    body with no budget would read as "looked, found nothing wrong"."""
    from body.motion.health import MotionHealth

    health = MotionHealth()
    assert "head_speed" not in health.detail()
    health.attach_head_budget(bud.HeadSpeedBudget())
    detail = health.detail()
    assert detail["head_speed"]["cap_deg_per_s"] == pytest.approx(
        bud.HEAD_YAW_CAP_DEG_PER_S, abs=0.01
    )
    assert detail["head_speed"]["last_reason"] is None
    assert detail["head_speed"]["clamped_moves"] == 0


def test_the_manager_always_has_a_budget_and_the_health_surface_sees_it() -> None:
    """A cap the robot can be built without is a cap that will be.

    The manager constructs one unconditionally and attaches it to the health
    surface, so `/status` and the `status` frame both carry it on every real
    body. There is deliberately no env knob.
    """
    from body.motion.manager import MovementManager

    manager = MovementManager(current_robot=None)
    assert manager._head_budget is not None
    assert manager.health.head_budget is manager._head_budget
    assert "head_speed" in manager.health.detail()


# ---------------------------------------------------------------------------
# TASK 319: THE ANTENNAS. Ryan, 2026-10-30, decision 126, his own session:
#
#     "when the robot does it's bid for attention, it's antennas move very
#      fast and don't seem to adhere to the speed limit we put in"
#
# They did not. `caps` named head.yaw alone and the antennas' only velocity
# bound was `channels.py`'s `rate_limit` of 7.5 rad/s = 430 deg/s, which never
# binds because on a step target the speed is the SPRING's. EVERY NUMBER BELOW
# WAS MEASURED, not assumed -- the real integrator at 47 Hz over the real
# voices, 2026-10-30, worktree `b319`, peak |v| over 200 ticks:
#
#     EmotionVoice 'excited'        429.72 deg/s     a 3 Hz +-2.0 rad pull
#     a 3.0 rad antenna step        316.28 deg/s
#     SurprisedImpulseVoice         286.48 deg/s     the +-5.0 rad/s impulse
#     EmotionVoice 'surprised'      231.12 deg/s
#     EmotionVoice 'sad'            220.83 deg/s
#     EmotionVoice 'sad' at 0.4     177.39 deg/s     the bid's rung 3
#     EmotionVoice 'happy'          173.28 deg/s
#     EmotionVoice 'angry'          149.95 deg/s
#     ConfusedShakeVoice (the wag)  134.87 deg/s
#     EmotionVoice 'curious' 1.5    104.72 deg/s     ant_left; 43.66 right
#     EmotionVoice 'curious' 1.0     84.04 deg/s     ant_left; 34.91 right
#     EmotionVoice 'happy' at 0.4    71.35 deg/s     the bid's rung 3
#     EmotionVoice 'curious' 0.4     50.04 deg/s     the bid's rung 2
#     EmotionVoice 'curious' 0.2     32.55 deg/s     the bid's rung 1
#     BreathingVoice (the sway)      16.74 deg/s     the `alive` sway
# ---------------------------------------------------------------------------

#: Measured, 2026-10-30, pre-319. The `curious` spec's ant_left peak at the two
#: intensities brief 319 names, and ant_right's beside each.
CURIOUS_ANT_AT_1_0 = (84.04, 34.91)
CURIOUS_ANT_AT_0_2 = (32.55, 12.99)
#: The bid ladder's own three, measured at the intensities `bid.py` sends:
#: rung 1 `curious` 0.2, rung 2 `curious` `RUNG2_INTENSITY` 0.4, rung 3
#: `valence_tag` at `RUNG3_MAX_INTENSITY` 0.4. THE THIRD IS THE ONE OVER THE
#: CAP and the first two were never over it -- see
#: `test_the_bid_rung_that_was_over_the_cap_is_rung_three_and_not_rung_one`.
BID_RUNG1_CURIOUS_0_2 = 32.55
BID_RUNG2_CURIOUS_0_4 = 50.04
BID_RUNG3_HAPPY_0_4 = 71.35
BID_RUNG3_SAD_0_4 = 177.39
#: The two finite antenna gestures, which hold a lease for exactly their ticks.
JOLT_ANT_DEG_PER_S = 286.48
WAG_ANT_DEG_PER_S = 134.87
#: A 3.0 rad step -- the antenna channel's own `soft_hi`, so the largest
#: commanded target the channel can be asked for.
STEP_3_RAD_DEG_PER_S = 316.28
#: The `alive` sway, which is NOT leased and never needed to be: it is a
#: continuous target and it was already an order of magnitude inside the cap.
BREATHING_ANT_DEG_PER_S = 16.74


class _AntStep:
    """A bare continuous pull: the simplest possible antenna writer.

    Not a shipped voice on purpose. Every shipped antenna writer carries its
    own weight, envelope and modulations, and a test that can only be driven
    through one of them cannot say whether the bound is on the CHANNEL or on
    that writer. This asks the channel for a step of `target` at weight 1.0
    and nothing else.
    """

    name = "_AntStep"

    def __init__(self, target: float) -> None:
        self.target = target

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(self, t: float, dt: float, bus, my_factor: float) -> None:
        bus.pull(CH_ANT_LEFT, target=+self.target, weight=1.0)
        bus.pull(CH_ANT_RIGHT, target=-self.target, weight=1.0)


def _drive_ant(voices, ticks: int, budget=None) -> tuple[float, float, list]:
    """(peak |ant_left v|, peak |ant_right v|) in deg/s, and the channels.

    Both channels, never one: the `curious` spec pulls them asymmetrically
    (+1.2 at weight 0.7 against -0.6 at weight 0.5) and a bound asserted on
    ant_left alone would go green with ant_right uncapped.
    """
    channels = build_default_channels()
    if callable(voices):
        voices = voices(channels)
    left = right = 0.0
    t = 0.0
    for _ in range(ticks):
        step(channels, voices, t, DT, budget=budget)
        left = max(left, abs(channels[CH_ANT_LEFT].v))
        right = max(right, abs(channels[CH_ANT_RIGHT].v))
        t += DT
    return left * DEG, right * DEG, channels


# ---------------------------------------------------------------------------
# The cap's EXPRESSION: ONE speed limit, not two.
# ---------------------------------------------------------------------------


def test_the_antenna_cap_is_the_head_s_by_construction_and_not_a_second_number() -> None:
    """Ryan put in ONE speed limit and this is it (319, decision 126).

    Asserted structurally as well as by value, for
    `test_the_cap_is_derived_from_the_two_declared_slews_and_not_typed`'s
    reason one constant over: a value test alone passes on a typed 61.25, and
    a typed 61.25 would stop following the two declared slews the moment
    either moved -- and both moved inside four days in 2026-10. The antenna
    cap must be the same OBJECT as the head's, so a change to the head's
    derivation reaches the antennas with no second edit.

    SEEN TO FAIL: this arm does not exist pre-319, and on the post-319 code it
    reds on the mutation `ANTENNA_CAP_DEG_PER_S = 61.25` (the value assertion
    survives, the source assertion does not) and on
    `ANTENNA_CAP_DEG_PER_S = HEAD_YAW_CAP_DEG_PER_S * 2.0`.
    """
    assert bud.ANTENNA_CAP_DEG_PER_S == bud.HEAD_YAW_CAP_DEG_PER_S
    assert bud.ANTENNA_CAP_RAD_PER_S == math.radians(bud.ANTENNA_CAP_DEG_PER_S)
    assert bud.ANTENNA_CAP_RAD_PER_S == bud.HEAD_YAW_CAP_RAD_PER_S

    import pathlib

    src = pathlib.Path(bud.__file__).read_text()
    assign = [
        line for line in src.splitlines()
        if line.startswith("ANTENNA_CAP_DEG_PER_S")
    ]
    assert len(assign) == 1
    assert assign[0] == "ANTENNA_CAP_DEG_PER_S = HEAD_YAW_CAP_DEG_PER_S", assign[0]


def test_the_caps_carry_exactly_three_channels() -> None:
    """head.yaw, ant_left, ant_right -- and nothing else.

    Enumerated rather than tested one at a time, for
    `test_only_the_two_measured_gestures_hold_a_lease`'s reason: a channel
    quietly added to this dict is a retune of the whole spring system under a
    module name that says it is about speed, and a channel quietly REMOVED is
    Ryan's complaint coming back with a green suite behind it.

    SEEN TO FAIL on the pre-319 code: `caps` carried one channel, head.yaw.
    """
    budget = bud.HeadSpeedBudget()
    assert set(budget.caps) == {CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT}
    assert len(budget.caps) == 3
    assert budget.caps[CH_HEAD_YAW] == bud.HEAD_YAW_CAP_RAD_PER_S
    assert budget.caps[CH_ANT_LEFT] == bud.ANTENNA_CAP_RAD_PER_S
    assert budget.caps[CH_ANT_RIGHT] == bud.ANTENNA_CAP_RAD_PER_S
    # The unbudgeted six are named, so "exactly three" is a statement about
    # the channel list and not about this dict's length alone.
    for index in (CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ,
                  CH_HEAD_ROLL, CH_HEAD_PITCH, CH_BODY_YAW):
        assert index not in budget.caps


# ---------------------------------------------------------------------------
# THE CONTINUOUS TARGETS, which the cap is for.
# ---------------------------------------------------------------------------


def test_the_curious_spec_is_inside_the_antenna_cap_at_both_intensities() -> None:
    """Brief 319's first arm, driven through the REAL integrator for 200 ticks.

    AND THE HALF OF IT THAT CANNOT RED, SAID OUT LOUD. At intensity 1.0 the
    `curious` spec's ant_left peaks at 84.04 deg/s pre-319, which is 1.37x the
    61.25 deg/s cap: that half reds on the pre-319 code and on the mutation
    that removes either antenna from `caps`. At 0.2 -- the intensity
    `bid.RUNG1_INTENSITY` actually sends -- it peaks at 32.55 / 12.99 deg/s,
    which is INSIDE the cap already, so that half is green on the pre-319 code
    too and proves nothing about the budget on its own. It is kept because the
    brief asks for it and because "the cap did not slow rung 1" is worth
    pinning; what it asserts is UNCHANGED, not bounded, and the uncapped peak
    is measured in the same drive so the claim is falsifiable rather than
    tautological.
    """
    cap = bud.ANTENNA_CAP_DEG_PER_S

    # --- intensity 1.0: over the cap pre-319, bounded by it after ---------
    free_l, free_r, _ = _drive_ant(lambda ch: [_curious(1.0)], 200)
    assert (free_l, free_r) == pytest.approx(CURIOUS_ANT_AT_1_0, abs=1.0)
    assert free_l > cap, (
        f"the pre-cap antenna is not fast enough to test: {free_l:.2f} deg/s "
        f"against a {cap:.2f} deg/s cap"
    )

    budget = bud.HeadSpeedBudget()
    cap_l, cap_r, _ = _drive_ant(lambda ch: [_curious(1.0)], 200, budget=budget)
    assert cap_l <= cap + 1e-9
    assert cap_r <= cap + 1e-9
    assert budget.per_channel[CH_ANT_LEFT].clamped_ticks > 0
    # ant_right was never over the cap at this intensity (34.91), so the cap
    # must NOT have touched it -- a cap that bound both would be a cap that
    # binds on something other than speed.
    assert cap_r == pytest.approx(free_r, abs=0.01)
    assert budget.per_channel[CH_ANT_RIGHT].clamped_ticks == 0

    # --- intensity 0.2, the bid's rung 1: inside the cap before and after --
    free_l2, free_r2, free_ch = _drive_ant(lambda ch: [_curious(0.2)], 200)
    assert (free_l2, free_r2) == pytest.approx(CURIOUS_ANT_AT_0_2, abs=1.0)
    assert free_l2 < cap and free_r2 < cap

    budget2 = bud.HeadSpeedBudget()
    cap_l2, cap_r2, cap_ch = _drive_ant(lambda ch: [_curious(0.2)], 200,
                                        budget=budget2)
    assert cap_l2 <= cap + 1e-9 and cap_r2 <= cap + 1e-9
    assert (cap_l2, cap_r2) == pytest.approx((free_l2, free_r2), abs=1e-9)
    assert cap_ch[CH_ANT_LEFT].p == free_ch[CH_ANT_LEFT].p
    assert cap_ch[CH_ANT_RIGHT].p == free_ch[CH_ANT_RIGHT].p
    assert budget2.clamped_ticks == 0
    # THE DENOMINATOR, in the verdict and not beside it: a zero clamp count
    # over a budget that never saw the channel move would read the same.
    assert budget2.per_channel[CH_ANT_LEFT].moving_ticks > 0
    assert budget2.per_channel[CH_ANT_RIGHT].moving_ticks > 0


def test_the_bid_rung_that_was_over_the_cap_is_rung_three_and_not_rung_one() -> None:
    """RYAN'S REPORT IS RIGHT AND BRIEF 319'S CAUSE IS WRONG, measured.

    The brief names rung 1 (`bid.initiate`, `emotion curious 0.2`) as the
    unbounded writer behind "its antennas move very fast". Rung 1 peaks at
    32.55 deg/s and rung 2 (`curious` at `RUNG2_INTENSITY` 0.4) at 50.04, both
    under the 61.25 deg/s cap and neither ever refused by it. The bid rung that
    WAS over it is rung 3, the valence rung: `bid.valence_tag` returns `happy`
    or `sad` at up to `RUNG3_MAX_INTENSITY` 0.4, and those peak at 71.35 and
    177.39 deg/s -- 1.16x and 2.90x the cap.

    This arm exists because the next reader of this module will otherwise
    re-derive an antenna bound from rung 1's 32.55 deg/s and conclude the cap
    is five times tighter than it needs to be. The four intensities are driven
    here, not quoted: a quoted measurement is a comment.

    SEEN TO FAIL on the pre-319 code: the two capped assertions red (71.35 and
    177.39 both pass an absent cap). On the post-319 code it reds on removing
    either antenna from `caps`.
    """
    cap = bud.ANTENNA_CAP_DEG_PER_S
    rung1, _, _ = _drive_ant(lambda ch: [_curious(0.2)], 200)
    rung2, _, _ = _drive_ant(lambda ch: [_curious(0.4)], 200)
    assert rung1 == pytest.approx(BID_RUNG1_CURIOUS_0_2, abs=1.0)
    assert rung2 == pytest.approx(BID_RUNG2_CURIOUS_0_4, abs=1.0)
    assert rung1 < cap and rung2 < cap, "the brief's named writer was over the cap"

    for tag, measured in (("happy", BID_RUNG3_HAPPY_0_4),
                          ("sad", BID_RUNG3_SAD_0_4)):
        free_l, free_r, _ = _drive_ant(lambda ch, tag=tag: [_spec(tag, 0.4)], 200)
        assert free_l == pytest.approx(measured, abs=2.0)
        assert free_r == pytest.approx(measured, abs=2.0)
        assert free_l > cap, f"rung 3's {tag} was already inside the cap"

        budget = bud.HeadSpeedBudget()
        cap_l, cap_r, _ = _drive_ant(lambda ch, tag=tag: [_spec(tag, 0.4)], 200,
                                     budget=budget)
        assert cap_l <= cap + 1e-9 and cap_r <= cap + 1e-9
        assert budget.per_channel[CH_ANT_LEFT].clamped_moves >= 1
        assert budget.per_channel[CH_ANT_RIGHT].clamped_moves >= 1


def test_a_three_radian_antenna_step_peaks_at_the_cap_and_not_above() -> None:
    """The channel's own `soft_hi`, asked for as a step: the largest target
    the antenna can be given, and the hardest case for a bound.

    AT the cap and not merely under it: a bound that left the step peaking at
    half the cap would be a bound on something else (the rate limit, a weight,
    a modulation) wearing this cap's name, and it would go green on every
    "<= cap" assertion in this file. 316.28 deg/s free, 5.2x the cap.

    SEEN TO FAIL on the pre-319 code at 316.28 deg/s against a 61.25 cap.
    """
    cap = bud.ANTENNA_CAP_DEG_PER_S
    free_l, free_r, _ = _drive_ant(lambda ch: [_AntStep(3.0)], 200)
    assert free_l == pytest.approx(STEP_3_RAD_DEG_PER_S, abs=3.0)
    assert free_r == pytest.approx(STEP_3_RAD_DEG_PER_S, abs=3.0)

    budget = bud.HeadSpeedBudget()
    cap_l, cap_r, channels = _drive_ant(lambda ch: [_AntStep(3.0)], 200,
                                        budget=budget)
    assert cap_l <= cap + 1e-9 and cap_r <= cap + 1e-9
    assert cap_l == pytest.approx(cap, abs=0.01), "the step did not reach the cap"
    assert cap_r == pytest.approx(cap, abs=0.01)
    # Bounded, not refused: the antenna still travels, it just ramps. 200 ticks
    # is 4.26 s and a 61.25 deg/s ramp covers 4.55 rad, so the channel is held
    # by its soft limit by the end and not by the cap.
    assert channels[CH_ANT_LEFT].p == pytest.approx(3.0, abs=0.2)
    assert budget.per_channel[CH_ANT_LEFT].clamped_moves == 1
    assert budget.per_channel[CH_ANT_LEFT].peak_refused_deg_per_s > cap
    assert budget.last_reason is not None
    assert "ant_" in budget.last_reason


def test_the_alive_sway_was_never_near_the_cap_and_is_not_leased() -> None:
    """`BreathingVoice`'s antenna sway: 16.74 deg/s, 0.27x the cap.

    Brief 319 says the `alive` sway is NOT leased because it is a continuous
    target. Asserted here with the measurement that makes the decision cost
    nothing: the sway was never within 3.6x of the cap, so the cap leaves the
    idle robot bit-for-bit as it was. A lease granted to it would have been a
    hole in the bound, opened for a gesture that did not need one.
    """
    free_l, _free_r, free_ch = _drive_ant(lambda ch: [BreathingVoice()], 400)
    assert free_l == pytest.approx(BREATHING_ANT_DEG_PER_S, abs=1.0)
    assert free_l < bud.ANTENNA_CAP_DEG_PER_S

    assert not getattr(BreathingVoice, "speed_cap_lease", ())
    budget = bud.HeadSpeedBudget()
    cap_l, _cap_r, cap_ch = _drive_ant(lambda ch: [BreathingVoice()], 400,
                                       budget=budget)
    assert cap_l == free_l
    assert cap_ch[CH_ANT_LEFT].p == free_ch[CH_ANT_LEFT].p
    assert budget.clamped_ticks == 0 and budget.leased_ticks == 0
    assert budget.per_channel[CH_ANT_LEFT].moving_ticks > 0


# ---------------------------------------------------------------------------
# THE TWO FINITE ANTENNA GESTURES, and their leases.
# ---------------------------------------------------------------------------


def test_the_surprised_jolt_still_reaches_its_amplitude_under_its_lease() -> None:
    """The +-5.0 rad/s impulse IS the gesture, and it goes out whole.

    286.48 deg/s, 4.7x the cap. The lease lives exactly ONE tick, because
    `SurprisedImpulseVoice.is_alive` is `not self._dead` and `contribute` sets
    `_dead` on every path -- so the kick fires leased and the SETTLE is capped
    from the next tick on. Both halves are asserted, because the one-tick
    lease is the whole residual this gesture leaves and a reader who assumed
    the throw was uncapped would be wrong about everything after tick one.

    The firing tick is compared BIT-FOR-BIT against the unbudgeted body rather
    than "within the cap times something": a lease that quietly became a
    second, gentler cap would pass a tolerance and fail this.

    SEEN TO FAIL on the pre-319 code: `leased_ticks` is 0 there (the voice
    held no lease and the antennas had no cap to be leased FROM), and
    `per_channel` does not exist. On the post-319 code it reds on removing
    `CH_ANT_LEFT`/`CH_ANT_RIGHT` from `SurprisedImpulseVoice.speed_cap_lease`
    -- the kick is then clamped to 61.25 deg/s on its own tick.
    """
    cap_rad = bud.ANTENNA_CAP_RAD_PER_S

    free_l, free_r, _ = _drive_ant(lambda ch: [SurprisedImpulseVoice(MAX_INTENSITY, 0.0)], 1)
    assert free_l == pytest.approx(JOLT_ANT_DEG_PER_S, abs=2.0)
    assert free_l > bud.ANTENNA_CAP_DEG_PER_S * 4.0

    # The same single tick, budgeted. The impulse arrives whole.
    budget = bud.HeadSpeedBudget()
    one = build_default_channels()
    voice = SurprisedImpulseVoice(MAX_INTENSITY, 0.0)
    step(one, [voice], 0.0, DT, budget=budget)
    assert abs(one[CH_ANT_LEFT].v) * DEG == pytest.approx(free_l, abs=1e-9)
    assert abs(one[CH_ANT_LEFT].v) > cap_rad * 4.0
    assert budget.per_channel[CH_ANT_LEFT].leased_ticks == 1
    assert budget.per_channel[CH_ANT_RIGHT].leased_ticks == 1
    assert budget.per_channel[CH_ANT_LEFT].clamped_ticks == 0

    # AND THE LEASE DIES WITH THE VOICE. One tick of lease, then the cap.
    assert not voice.is_alive(DT)
    budget2 = bud.HeadSpeedBudget()
    channels = build_default_channels()
    voices = [SurprisedImpulseVoice(MAX_INTENSITY, 0.0)]
    t = 0.0
    after_death = 0.0
    for i in range(60):
        step(channels, voices, t, DT, budget=budget2)
        if i >= 1:
            after_death = max(after_death, abs(channels[CH_ANT_LEFT].v))
        t += DT
    assert budget2.per_channel[CH_ANT_LEFT].leased_ticks == 1, "the lease outlived the voice"
    assert after_death <= cap_rad + 1e-9
    assert budget2.per_channel[CH_ANT_LEFT].clamped_ticks > 0
    # head.pitch and head.tz take no lease because neither is capped at all.
    assert set(SurprisedImpulseVoice.speed_cap_lease) == {CH_ANT_LEFT, CH_ANT_RIGHT}


def test_the_confused_wag_runs_exactly_as_it_did_before_the_budget() -> None:
    """The wag is the other half of the "no" gesture's character: 134.87
    deg/s, 2.2x the cap, on a 1.25 Hz oscillation with a 1.11 s envelope.

    Bit-for-bit, not "not slowed much", for
    `test_a_leased_gesture_runs_exactly_as_it_did_before_the_budget`'s reason
    one channel over. Both antennas AND head.yaw, so the three-channel lease
    is asserted as three channels rather than inferred from one.

    SEEN TO FAIL on the pre-319 code: the antennas were clamped there (the
    lease named head.yaw only), so `leased` and `free` diverge on ant_left.
    """
    def make(ch):
        return [ConfusedShakeVoice(MAX_INTENSITY, 0.0)]
    free_l, free_r, free_ch = _drive_ant(make, 120)
    assert free_l == pytest.approx(WAG_ANT_DEG_PER_S, abs=3.0)
    assert free_r == pytest.approx(WAG_ANT_DEG_PER_S, abs=3.0)
    assert free_l > bud.ANTENNA_CAP_DEG_PER_S * 2.0

    budget = bud.HeadSpeedBudget()
    leased_l, leased_r, leased_ch = _drive_ant(make, 120, budget=budget)
    assert leased_l == free_l
    assert leased_r == free_r
    assert leased_ch[CH_ANT_LEFT].p == free_ch[CH_ANT_LEFT].p
    assert leased_ch[CH_ANT_RIGHT].p == free_ch[CH_ANT_RIGHT].p
    assert leased_ch[CH_HEAD_YAW].p == free_ch[CH_HEAD_YAW].p
    assert budget.clamped_ticks == 0
    for index in (CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT):
        assert budget.per_channel[index].leased_ticks > 0, index
        assert budget.per_channel[index].clamped_ticks == 0, index
    assert set(ConfusedShakeVoice.speed_cap_lease) == {
        CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT}


# ---------------------------------------------------------------------------
# The counters, per channel.
# ---------------------------------------------------------------------------


def test_every_counter_is_kept_per_channel_and_the_flat_ones_are_the_sum() -> None:
    """Three capped channels and one `clamped_ticks` cannot answer "are the
    ANTENNAS inside the limit", which is the question Ryan's report asks.

    The flat counters stay and are the SUM, because they are the wire's
    spelling (`head_speed_counters`, the v2 schema, `health.detail()`) and a
    reader of those sees a budget that now covers three channels. The split is
    new, and the rising edge is per channel: one shared `_clamping` flag would
    have let head.yaw clamping clear the antennas' edge state inside the same
    tick, so `clamped_moves` would count interleavings instead of episodes.

    SEEN TO FAIL on the pre-319 code: `per_channel` does not exist
    (AttributeError), and the interleaving assertion below reds on the
    mutation that restores one shared flag.
    """
    budget = bud.HeadSpeedBudget()
    # Every capped channel has a row before anything has moved, so a reader
    # never has to tell "not capped" from "has not moved".
    assert set(budget.per_channel) == set(budget.caps)
    for row in budget.per_channel.values():
        assert row.moving_ticks == 0 and row.clamped_ticks == 0

    yaw_cap = bud.HEAD_YAW_CAP_RAD_PER_S
    ant_cap = bud.ANTENNA_CAP_RAD_PER_S
    # INTERLEAVED, which is how the integrator actually calls it: one pass per
    # tick over the channels in index order.
    for _ in range(4):
        budget.apply(CH_HEAD_YAW, yaw_cap * 3.0)
        budget.apply(CH_ANT_LEFT, ant_cap * 3.0)
        budget.apply(CH_ANT_RIGHT, ant_cap * 0.5)

    yaw = budget.per_channel[CH_HEAD_YAW]
    left = budget.per_channel[CH_ANT_LEFT]
    right = budget.per_channel[CH_ANT_RIGHT]
    assert (yaw.clamped_ticks, yaw.clamped_moves) == (4, 1)
    assert (left.clamped_ticks, left.clamped_moves) == (4, 1), (
        "the rising edge is shared between channels"
    )
    assert (right.clamped_ticks, right.clamped_moves) == (0, 0)
    assert right.moving_ticks == 4

    assert budget.clamped_ticks == yaw.clamped_ticks + left.clamped_ticks
    assert budget.clamped_moves == yaw.clamped_moves + left.clamped_moves
    assert budget.moving_ticks == (yaw.moving_ticks + left.moving_ticks
                                   + right.moving_ticks)
    assert budget.clamped_ticks <= budget.moving_ticks

    # The leases are split too.
    budget.apply(CH_ANT_LEFT, ant_cap * 9.0, leased=True)
    assert left.leased_ticks == 1 and yaw.leased_ticks == 0
    assert budget.leased_ticks == 1


def test_the_health_detail_splits_the_counters_by_channel_name() -> None:
    """`per_channel` is keyed by the body's channel NAME -- the spelling
    `last_reason` already uses -- so the two surfaces name the same thing the
    same way, and each row carries its own cap.

    MAGNITUDES AND COUNTS ONLY, which is this object's privacy rule
    (`gaze_policy.describe()`: "a second copy in the ledger is a second place
    to wipe", and a person's bearing is their position). The antennas carry no
    bearing at all, but the rule is about the OBJECT and not about the channel,
    so the split rows are held to it too.

    SEEN TO FAIL on the pre-319 code: `detail()` has no `per_channel` key.
    """
    from body.motion.health import MotionHealth

    budget = bud.HeadSpeedBudget()
    budget.apply(CH_ANT_LEFT, bud.ANTENNA_CAP_RAD_PER_S * 3.0)
    health = MotionHealth()
    health.attach_head_budget(budget)
    rows = health.detail()["head_speed"]["per_channel"]

    assert set(rows) == {"head.yaw", "ant_left", "ant_right"}
    assert rows["ant_left"]["cap_deg_per_s"] == pytest.approx(
        bud.ANTENNA_CAP_DEG_PER_S, abs=0.01)
    assert rows["head.yaw"]["cap_deg_per_s"] == pytest.approx(
        bud.HEAD_YAW_CAP_DEG_PER_S, abs=0.01)
    assert rows["ant_left"]["clamped_ticks"] == 1
    assert rows["ant_right"]["clamped_ticks"] == 0
    assert rows["ant_right"]["moving_ticks"] == 0

    forbidden = {"yaw", "yaw_deg", "target", "goal", "origin", "bearing",
                 "position", "p", "doa_deg", "pose", "who", "person"}
    for name, row in rows.items():
        assert not (set(row) & forbidden), (name, set(row) & forbidden)
        for key, value in row.items():
            assert isinstance(value, (int, float)), (name, key)
