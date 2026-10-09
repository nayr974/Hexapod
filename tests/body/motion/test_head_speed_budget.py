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
                                                   (17.80 deg/s from
                                                   2026-10-09, see below)
    LookVoice('left')                             125.75 deg/s
    ConfusedShakeVoice(alpha=1.0)                 335.43 deg/s
    DirectedTurnVoice(60 deg, 0.5 s ramp)         173.42 deg/s
"""

from __future__ import annotations

import math

import pytest
from body.motion import budget as bud
from body.motion.channels import (
    CH_HEAD_PITCH,
    CH_HEAD_YAW,
    build_default_channels,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import (
    AttentionVoice,
    ConfusedShakeVoice,
    DirectedTurnVoice,
    EmotionVoice,
    LookVoice,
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
#: emotion spec's yaw pull.
#:
#: 55.10 -> 17.80, TASK gazeweights, 2026-10-09, AND IT IS NO LONGER THE
#: BOUND THAT CHOSE 1.75. `curious`'s yaw sway out-weighed the face tracker
#: (spec weight 0.8 against the tracker's self-suppressed 0.75) and took the
#: head up to 55.04 deg off a tracked face; `gazefirst` now bounds every
#: emotion's facing pulls, and the same measurement re-run reads 17.80 deg/s
#: -- a floor of 17.80/35.0 = 0.509, BELOW floor one. So floor one (the
#: orient's own 1.0) is the binding floor from this date and 1.75 has far
#: more margin than it needs.
#:
#: THE HEADROOM IS DELIBERATELY NOT RETUNED. Lowering the cap now would be a
#: change to the one bound no writer can reach, decided on a measurement of a
#: path that had just changed, in a task about weights. The interval is
#: re-derived and recorded; moving 1.75 is its own decision with its own
#: outage.
#:
#: Re-derived over a POPULATION rather than one candidate this time: every
#: always-alive voice that touches head.yaw (11 specs through `EmotionVoice`,
#: the same 11 through `MoodVoice`, `SpeechWobbleVoice` at amp 1.0,
#: `BreathingVoice`), 26 candidates, 400 ticks each. The top three are
#: `EmotionVoice('curious')` 17.80, `MoodVoice('curious')` 17.80 and
#: `SpeechWobbleVoice(amp=1.0)` 17.46 deg/s; everything else is under 3.2.
FASTEST_CONTINUOUS_DEG_PER_S = 17.80
#: What the same measurement read before the facing bound landed, kept so the
#: floor that DID choose 1.75 is still readable here.
FASTEST_CONTINUOUS_PRE_20261009_DEG_PER_S = 55.10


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
    """FLOOR 2. IT CHOSE 1.75 AND IT NO LONGER BINDS -- see the constant.

    The fastest continuous-target path measured at the body is the `curious`
    emotion spec's yaw pull. It read 55.10 deg/s (floor 1.574, the bound that
    chose 1.75) until task gazeweights bounded every emotion's pulls on the
    facing channels on 2026-10-09; the same measurement now reads 17.80 deg/s
    and a floor of 0.509, under floor one. The measurement is re-run here
    rather than quoted, because a quoted measurement is a comment -- which is
    exactly why this test went red on the day the path changed instead of
    sitting green on a stale 55.10.
    """
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, 0.0)
    peak, _ = _drive(lambda ch: [EmotionVoice(state)], 200)
    assert peak == pytest.approx(FASTEST_CONTINUOUS_DEG_PER_S, abs=1.0)
    # The pre-change reading is pinned too, as a REFUSAL: if the facing bound
    # is ever reverted this assertion is the one that says so.
    assert peak < FASTEST_CONTINUOUS_PRE_20261009_DEG_PER_S / 2.0

    floor = peak / max(bud.SLEW_DEG_PER_S, bud.ORIENT_SLEW_DEG_PER_S)
    assert floor == pytest.approx(0.509, abs=0.03)
    # Floor one is now the binding floor, and 1.75 clears both.
    assert floor < 1.0 <= bud.HEADROOM
    assert bud.HEADROOM >= floor, (
        f"headroom {bud.HEADROOM} is below the fastest continuous path "
        f"({peak:.2f} deg/s = {floor:.3f}x the declared slew)"
    )
    # And the cap actually lets it through, end to end.
    state2 = EmotionState()
    state2.bump("curious", MAX_INTENSITY, 0.0)
    capped, _ = _drive(lambda ch: [EmotionVoice(state2)], 200,
                       budget=bud.HeadSpeedBudget())
    assert capped == pytest.approx(peak, abs=0.01), "the cap changed `curious`"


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
    assert shake == pytest.approx(335.43, abs=5.0)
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


def test_only_the_two_measured_gestures_hold_a_lease() -> None:
    """The exempt set is enumerated, so adding a third is a test change.

    A lease added quietly to a new voice is a hole in the only bound no
    writer can reach, and it would leave a green suite behind it.
    """
    from body.motion import voices as vmod

    leased = sorted(
        name for name in dir(vmod)
        if name.endswith("Voice") and getattr(getattr(vmod, name), "speed_cap_lease", ())
    )
    assert leased == ["ConfusedShakeVoice", "LookVoice"]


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
