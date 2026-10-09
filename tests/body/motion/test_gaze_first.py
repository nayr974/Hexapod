"""Gaze is the base pull and an emotion is an offset on top of it.

TASK gazeweights, out of Ryan's 2026-10-09 15:3xZ complaint:

    "Let's focus on the head movements, I'm still seeing strange jerky
    motion and the robot is not tracking my face or looking at anything.
    In the original pi app, there as a vector based motion system with
    weight. Movements were only addative force to th motions and they all
    blended. Did we not port that over?"

The blend was ported -- it is `bus.ForceBus` -- and the WEIGHTS were wrong.
`gazefirst.py`'s docstring carries the whole derivation. This file drives it.

EVERY NUMBER HERE IS MEASURED AT THE REAL INTEGRATOR AT 47 Hz, not asserted
from a constant, and every bound is driven at a value that must be REFUSED as
well as one that must pass. The PRE-CHANGE readings, for the reverse-apply
(same rig, `EMOTION_SUPPRESSION = 0.5` and no facing bound):

    worst facing error over 11 specs x 3 bearings   55.04 deg
    eleven of twelve rows over 3 deg; `confused`, which carries NO motion
    rules at all, read 3.04 deg against gaze-alone's 1.56 deg

AFTER: worst 3.78 deg, and the three rows above 3.00 deg are above it by the
gaze loop's OWN rest-spring undershoot, which is not the emotion's to pay.
"""

from __future__ import annotations

import math

import pytest
from body.motion import gazefirst as gf
from body.motion import voices as V
from body.motion.attention import AttentionTarget
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_YAW,
    build_default_channels,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.integrator import TARGET_HZ, step

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi
TOL_DEG = gf.FACING_TOL_RAD * DEG

#: The bearings the rig drives. (0, 0) is where a capped emotion and an
#: uncapped one agree MOST on yaw, so it is the fixture that proves least; the
#: off-axis pairs are where the question lives. Both are driven for that
#: reason (CLAUDE.md: the discriminating row is the untidy one).
BEARINGS = ((0.0, 0.0), (40.0, 10.0), (60.0, 15.0))

#: 6.0 s. Longer than every `lifetime_s` in `EMOTION_SPECS` (the longest is
#: 3.0 s) so a faded pull is inside the window, and the window reports the
#: WORST tick rather than the last: an 8.5 s steady state reads ~0 for
#: `happy`, whose chin-up has faded by then, which is how a 31.60 deg error
#: hid behind a settled measurement.
WINDOW_S = 6.0
TICKS = int(WINDOW_S * TARGET_HZ)


class _Cam:
    """A `camera_worker` duck type holding one face bearing at full weight."""

    def __init__(self, yaw_rad: float, pitch_rad: float = 0.0,
                 weight: float = 1.0) -> None:
        self.yaw, self.pitch, self.w = yaw_rad, pitch_rad, weight

    def get_attention_target(self):
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, self.pitch, self.yaw),
            body_yaw=None, weight=self.w, source="face")


def _track(emotion: str | None, face_yaw_deg: float, face_pitch_deg: float,
           *, intensity: float = MAX_INTENSITY, mood: str | None = None,
           gaze_weight: float = 1.0, ticks: int = TICKS):
    """Head ALREADY ON the face, the emotion then fires. Returns the worst
    |head - face| on each facing channel, in degrees, and the channels.

    Seeding the head on the face is what isolates the emotion's contribution
    from the gaze STEP transient: a run that starts at zero measures the step
    and the emotion added together and cannot tell which paid.
    """
    cam = _Cam(math.radians(face_yaw_deg), math.radians(face_pitch_deg),
               gaze_weight)
    ch = build_default_channels()
    ch[CH_HEAD_YAW].p = cam.yaw
    ch[CH_HEAD_PITCH].p = cam.pitch
    state = EmotionState()
    if emotion is not None:
        state.bump(emotion, intensity, 0.0)
    voices: list = [V.AttentionVoice(camera_worker=cam, emotion_state=state,
                                     channels=ch)]
    if emotion is not None:
        voices.append(V.EmotionVoice(state))
    if mood is not None:
        mv = V.MoodVoice(state)
        mv.set_mood(mood, 1.0, 0.0)
        voices.append(mv)
    worst_y = worst_p = 0.0
    t = 0.0
    for _ in range(ticks):
        step(ch, voices, t, DT)
        worst_y = max(worst_y, abs(ch[CH_HEAD_YAW].p - cam.yaw) * DEG)
        worst_p = max(worst_p, abs(ch[CH_HEAD_PITCH].p - cam.pitch) * DEG)
        t += DT
    return worst_y, worst_p, ch


def _free(emotion: str, *, ticks: int = TICKS):
    """The same emotion with NO gaze voice at all: what it does when nothing
    is being tracked. The excursion here is the emotion's visible character
    and the bound must not touch it."""
    ch = build_default_channels()
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0)
    voices = [V.EmotionVoice(state)]
    worst = {CH_HEAD_YAW: 0.0, CH_HEAD_PITCH: 0.0, CH_HEAD_ROLL: 0.0,
             CH_ANT_LEFT: 0.0, CH_ANT_RIGHT: 0.0}
    t = 0.0
    for _ in range(ticks):
        step(ch, voices, t, DT)
        for i in worst:
            worst[i] = max(worst[i], abs(ch[i].p) * DEG)
        t += DT
    return worst


def _gaze_only_error(face_yaw_deg: float, face_pitch_deg: float):
    """Gaze's OWN residual at this bearing: the rest spring's undershoot.

    Measured rather than computed so the baseline the emotion is judged
    against comes out of the same rig, and so a change to `rest_weight`
    moves the baseline and the bound together.
    """
    return _track(None, face_yaw_deg, face_pitch_deg)[:2]


# ---------------------------------------------------------------------------
# THE ONE THE BRIEF ASKS FOR
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("emotion", ["curious", "happy"])
@pytest.mark.parametrize("face_yaw,face_pitch", BEARINGS)
def test_the_head_stays_on_the_face_while_an_emotion_runs(
    emotion: str, face_yaw: float, face_pitch: float,
) -> None:
    """A face target and `curious` or `happy` at FULL intensity: the head
    stays within a few degrees of the face.

    THE TOLERANCE IS NOT TASTE. It is the pointing error the gaze loop
    already spends by design -- `gaze.TARGET_GAIN = 0.95`, a deliberate 5 %
    undershoot against this lens's +-5-10 % HFOV tolerance -- taken at the
    design's own +-60 deg reach: 0.05 * 60 = 3.00 deg. An emotion that adds
    less than that adds less than the margin the tracker already gives away,
    so it cannot be the thing Ryan sees.

    The BUDGET is the emotion's term plus gaze's own rest-spring undershoot
    at this bearing, measured in the same rig: the `r*theta` term is the
    tracker's, not the emotion's, and charging it to the emotion would make
    the bound depend on a channel constant nobody changed.

    PRE-CHANGE, same rig: `happy` read 31.60 deg at 60/15 and `curious`
    55.04 deg. Both would fail this by an order of magnitude.
    """
    base_y, base_p = _gaze_only_error(face_yaw, face_pitch)
    worst_y, worst_p, _ = _track(emotion, face_yaw, face_pitch)
    assert worst_y <= base_y + TOL_DEG + 1e-9, (
        f"{emotion} at yaw {face_yaw}: {worst_y:.2f} deg off the face, "
        f"budget {base_y:.2f} (gaze's own) + {TOL_DEG:.2f} (the emotion's)")
    assert worst_p <= base_p + TOL_DEG + 1e-9, (
        f"{emotion} at pitch {face_pitch}: {worst_p:.2f} deg off the face, "
        f"budget {base_p:.2f} + {TOL_DEG:.2f}")


def test_every_shipped_emotion_stays_on_the_face_with_a_denominator() -> None:
    """THE CLASS, CLOSED BY ENUMERATION. Not "curious and happy are fixed" --
    every spec in `EMOTION_SPECS` at every bearing, counted.

    CLAUDE.md: to close a class, enumerate it with a denominator. The
    population is `EMOTION_SPECS` itself, so an emotion added tomorrow enters
    this test without anybody remembering to add it.
    """
    names = sorted(EMOTION_SPECS)
    assert len(names) >= 11, f"only {len(names)} specs -- did the file shrink?"
    rows = 0
    over: list[str] = []
    for name in names:
        for fy, fp in BEARINGS:
            rows += 1
            base_y, base_p = _gaze_only_error(fy, fp)
            wy, wp, _ = _track(name, fy, fp)
            if wy > base_y + TOL_DEG + 1e-9 or wp > base_p + TOL_DEG + 1e-9:
                over.append(f"{name}@{fy:.0f}/{fp:.0f} "
                            f"yaw {wy:.2f}/{base_y + TOL_DEG:.2f} "
                            f"pitch {wp:.2f}/{base_p + TOL_DEG:.2f}")
    assert rows == len(names) * len(BEARINGS) == 33, rows
    assert not over, f"{len(over)} of {rows} rows over budget: {over}"


def test_the_emotion_still_visibly_moves_something() -> None:
    """"FIXED" MUST NOT MEAN "SILENCED". Two independent halves.

    (a) On a TRACKED face, the channels gaze does not contest still carry the
        emotion at full strength: `curious`'s head-cock (roll, which
        `AttentionVoice` discards on purpose) and its asymmetric antenna lean
        are untouched by this change, and so is `happy`'s antenna wag.

    (b) With NOTHING being tracked, the facing channels themselves still move
        a long way -- the bound is conditional on a face, not a mute. The
        ratio is the discriminator: a change that silenced emotions would
        collapse (b) as well as (a), and a change that only looked like it
        worked would leave (b) equal to the tracked case.
    """
    # (a) -- the uncontested channels, on a tracked face.
    _, _, ch = _track("curious", 40.0, 10.0)
    roll_deg = abs(ch[CH_HEAD_ROLL].p) * DEG
    # curious's roll pull is target 0.15 rad at weight 0.4 against the
    # channel's rest_weight 0.04, so the designed steady state is
    # 0.4/0.44 * 0.15 = 0.136 rad = 7.8 deg. Half of that is the floor: the
    # assertion is that the tilt is THERE, not that it is exact.
    assert roll_deg >= 3.9, f"curious's head-cock is gone: {roll_deg:.2f} deg"
    ant = abs(ch[CH_ANT_LEFT].p - ch[CH_ANT_RIGHT].p) * DEG
    assert ant >= 30.0, f"curious's antenna lean is gone: {ant:.2f} deg"

    # (b) -- the facing channels with no face to track.
    free_curious = _free("curious")
    free_happy = _free("happy")
    tracked_curious_y, _, _ = _track("curious", 0.0, 0.0)
    _, tracked_happy_p, _ = _track("happy", 0.0, 0.0)
    assert free_curious[CH_HEAD_YAW] >= 8.0, (
        f"curious's sway is gone when nothing is tracked: "
        f"{free_curious[CH_HEAD_YAW]:.2f} deg")
    assert free_happy[CH_HEAD_PITCH] >= 8.0, (
        f"happy's chin-up is gone when nothing is tracked: "
        f"{free_happy[CH_HEAD_PITCH]:.2f} deg")
    # And the RATIO: free must be several times the tracked excursion, or the
    # bound is not doing anything and the pass above means nothing.
    assert free_curious[CH_HEAD_YAW] >= 4.0 * max(tracked_curious_y, 1e-6)
    assert free_happy[CH_HEAD_PITCH] >= 4.0 * max(tracked_happy_p, 1e-6)


# ---------------------------------------------------------------------------
# THE DERIVATION, pinned from both sides
# ---------------------------------------------------------------------------


def test_the_tolerance_is_the_margin_the_gaze_loop_already_spends() -> None:
    """`FACING_TOL_RAD` follows its two terms; the product is never typed.

    `gaze.TARGET_GAIN` is imported and compared, so the day somebody spends
    the stability margin this tolerance moves with it instead of going stale.
    """
    from body.motion import gaze

    assert gf.GAZE_GAIN_MARGIN == pytest.approx(1.0 - gaze.TARGET_GAIN)
    assert gf.FACING_TOL_RAD == pytest.approx(
        gf.GAZE_GAIN_MARGIN * math.radians(gf.DESIGN_REACH_DEG))
    assert gf.FACING_TOL_RAD * DEG == pytest.approx(3.0)
    # The refusing side: a tolerance of zero is a silenced emotion and a
    # tolerance of a radian is no bound at all. Both are outside.
    assert 0.0 < gf.FACING_TOL_RAD < math.radians(10.0)


def test_the_gaze_weight_is_spelled_once() -> None:
    """`budget.py`'s discipline for the brain's two slews, applied here.

    `AttentionVoice.BASE_WEIGHT` IS `gazefirst.GAZE_BASE_WEIGHT` -- sourced,
    not copied -- because the bound is derived FROM that weight and two
    spellings that must agree is how a declared 35.0 came to be exceeded 2.6x
    with nothing red.
    """
    assert V.AttentionVoice.BASE_WEIGHT == gf.GAZE_BASE_WEIGHT
    # And the bound's default really is that weight, not a third spelling.
    import inspect

    sig = inspect.signature(gf.facing_scale)
    assert sig.parameters["gaze_weight"].default == gf.GAZE_BASE_WEIGHT


def test_the_reaches_and_the_rest_weight_are_read_out_of_the_builder() -> None:
    """Never copied. `emotion_specs.py`'s soft-limit crib went stale exactly
    once by being copied, and its repair was to read the builder."""
    chans = build_default_channels()
    for i in gf.FACING_CHANNELS:
        want = max(abs(chans[i].soft_lo), abs(chans[i].soft_hi))
        assert gf.FACING_REACH_RAD[i] == pytest.approx(want)
    assert gf.HEAD_ROT_REST_WEIGHT == pytest.approx(
        min(chans[i].rest_weight for i in gf.FACING_CHANNELS))
    # The two facing channels and no others.
    assert set(gf.FACING_CHANNELS) == {CH_HEAD_PITCH, CH_HEAD_YAW}


def test_gaze_does_not_stand_down_for_an_emotion() -> None:
    """THE CONSTANT THAT WAS THE FAULT.

    `AttentionVoice.EMOTION_SUPPRESSION` halved the tracker's weight whenever
    any emotion was active. Driven here as a MEASUREMENT and not as a value
    test: `confused` carries no motion rules at all, so with the suppression
    gone its facing error must be gaze's own and nothing more. Pre-change the
    same row read 3.04 deg against gaze-alone's 1.56 deg -- the suppression's
    cost with every other variable removed.
    """
    assert V.AttentionVoice.EMOTION_SUPPRESSION == 0.0
    base_y, base_p = _gaze_only_error(60.0, 15.0)
    wy, wp, _ = _track("confused", 60.0, 15.0)
    assert wy == pytest.approx(base_y, abs=0.01)
    assert wp == pytest.approx(base_p, abs=0.01)
    assert base_y == pytest.approx(1.56, abs=0.05)


def test_the_bound_is_seen_to_refuse() -> None:
    """A check is driven once against input that MUST fail it.

    `facing_scale` is handed the real `happy` pitch pull and must refuse it,
    and handed a pull small enough to be inside the tolerance and must pass
    it untouched. A bound that cannot fail passes loudly while measuring
    nothing.
    """
    reach = gf.FACING_REACH_RAD[CH_HEAD_PITCH]
    # happy's real pull: target -0.55 rad at weight 2.0. MUST be scaled.
    s_bad = gf.facing_scale([(-0.55, 2.0, 0.55)], reach_rad=reach)
    assert 0.0 < s_bad < 0.1, s_bad
    assert 2.0 * s_bad == pytest.approx(0.0735, abs=0.0005)
    # A pull already inside the tolerance: untouched.
    s_ok = gf.facing_scale([(0.001, 0.01, 0.001)], reach_rad=reach)
    assert s_ok == 1.0
    # Two pulls on one channel cannot sum past the bound: the factor for the
    # pair is strictly below the factor either would get alone.
    s_pair = gf.facing_scale([(-0.55, 2.0, 0.55), (0.20, 1.0, 0.20)],
                             reach_rad=reach)
    s_solo = gf.facing_scale([(-0.55, 2.0, 0.55)], reach_rad=reach)
    assert s_pair < s_solo
    # An empty channel is a no-op, not a divide by zero.
    assert gf.facing_scale([], reach_rad=reach) == 1.0
    assert gf.facing_scale([(0.5, 0.0, 0.5)], reach_rad=reach) == 1.0


def test_the_bound_is_proportional_to_intensity_and_not_a_cliff() -> None:
    """THE FADE MUST STAY A FADE.

    A bound on the RESULT is intensity-independent above a threshold: every
    alpha over 0.0367 would land `happy` on the same weight, so the chin-up
    would hold a constant 3.00 deg for 96 % of the emotion's life and then
    collapse -- a new jerk in the one place this task exists to remove one.
    The tolerance is scaled by alpha so the factor comes out constant and the
    weight is exactly proportional. Driven at four intensities.
    """
    errs = []
    for frac in (0.25, 0.5, 0.75, 1.0):
        _, wp, _ = _track("happy", 0.0, 0.0,
                          intensity=MAX_INTENSITY * frac, ticks=24)
        errs.append((frac, wp))
    # Monotone and roughly proportional -- never flat. Indexed rather than
    # `zip(errs, errs[1:])`: a lint fix added `strict=True` to that zip, whose
    # arguments differ in length BY CONSTRUCTION, and it raised ValueError --
    # the lint edit changed behaviour and only the whole-tree run saw it.
    for i in range(len(errs) - 1):
        f0, e0 = errs[i]
        f1, e1 = errs[i + 1]
        assert e1 > e0 * 1.3, f"flat between alpha {f0} and {f1}: {errs}"
    assert errs[-1][1] / errs[0][1] == pytest.approx(4.0, rel=0.35), errs


def test_the_emotions_shape_survives_the_bound() -> None:
    """The pulls on a channel are scaled TOGETHER, so the RATIO between an
    emotion's static pose and its oscillation is unchanged.

    `sleepy` is the fixture because it is the one spec with both a static
    pull and an oscillating pull on `head.pitch` (0.55 at weight 0.7 and
    amplitude 0.06 at weight 0.3). Clamping each pull separately would change
    that 0.7:0.3 and distort the pose; one factor cannot.
    """
    from body.motion.bus import ForceBus
    from body.motion.channels import N_CHANNELS

    spec = EMOTION_SPECS["sleepy"]
    statics = [p for p in spec.static_pulls if p.channel == CH_HEAD_PITCH]
    oscs = [o for o in spec.oscillating_pulls if o.channel == CH_HEAD_PITCH]
    assert len(statics) == 1 and len(oscs) == 1, "fixture no longer discriminates"
    designed_ratio = statics[0].weight / oscs[0].weight

    state = EmotionState()
    state.bump("sleepy", MAX_INTENSITY, 0.0)
    voice = V.EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    # t chosen so the oscillation is at its peak: sin(2*pi*0.15*t) = 1.
    t = 1.0 / (4.0 * 0.15)
    voice.contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
    got_weight = bus.weight_sum[CH_HEAD_PITCH]
    # The TOTAL is bounded...
    assert got_weight < statics[0].weight + oscs[0].weight
    # ...and the split still carries the designed ratio, which we recover by
    # reading the collector the voice filled.
    pulls = voice._facing[CH_HEAD_PITCH]
    assert len(pulls) == 2, pulls
    by_bound = {round(abs(b), 3): w for _tgt, w, b in pulls}
    got_ratio = by_bound[0.55] / by_bound[0.06]
    assert got_ratio == pytest.approx(designed_ratio, rel=1e-9)


def test_the_two_spec_evaluating_voices_compose_inside_the_bound() -> None:
    """`EmotionVoice` and `MoodVoice` both evaluate `EMOTION_SPECS` and
    contribute independently, so their facing terms CAN sum.

    A single shared accumulator would make the bus order-dependent, which
    `bus.py` guarantees it is not, so the composition is bounded by
    `MoodVoice`'s own reactive crossfade instead and that is MEASURED here
    rather than argued: driven across the reactive alpha, with the mood held
    at full, the worst total never reaches the one-voice budget.
    """
    base_y, base_p = _gaze_only_error(60.0, 15.0)
    budget = max(base_y, base_p) + TOL_DEG
    worst = 0.0
    pairs = (("curious", "curious"), ("happy", "focused"),
             ("focused", "happy"), ("thinking", "curious"))
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        for emo, mood in pairs:
            wy, wp, _ = _track(emo if frac > 0 else None, 60.0, 15.0,
                               intensity=MAX_INTENSITY * frac, mood=mood)
            worst = max(worst, wy, wp)
    assert worst <= budget, f"{worst:.2f} deg against a {budget:.2f} deg budget"


def test_no_shipped_spec_uses_the_custom_hatch() -> None:
    """`spec.custom` gets the raw bus and is NOT routed through the collector,
    so a spec that used it could pull a facing channel past the bound.

    `gazefirst`'s docstring names this as residual 3 and this test is what
    makes the claim checkable. Counted, with the denominator.
    """
    using = [n for n, s in EMOTION_SPECS.items() if s.custom is not None]
    assert using == [], (
        f"{len(using)} of {len(EMOTION_SPECS)} specs use the custom hatch "
        f"({using}); route it through `_emit_facing` or bound it there")


def test_the_shake_is_exempt_and_finite() -> None:
    """`ConfusedShakeVoice` is the ONE place "dominate gaze" is still right.

    It is exempt from the facing bound because it is a finite,
    self-terminating gesture whose amplitude the wire cannot name -- the same
    checkable property that earns it `speed_cap_lease`. The comment in
    `voices.py` promises this test; here it is. If the shake ever stops being
    finite, the exemption stops being earned.
    """
    v = V.ConfusedShakeVoice(intensity=MAX_INTENSITY, t_start=0.0)
    assert v.speed_cap_lease == (CH_HEAD_YAW,)
    assert v.is_alive(0.0)
    assert v.TOTAL_S == pytest.approx(v.N_CYCLES / v.YAW_FREQ_HZ)
    assert v.TOTAL_S < 2.0, "no longer a brief gesture"
    assert not v.is_alive(v.TOTAL_S + 1e-9), "no longer self-terminating"
    # And it really does out-weigh gaze on yaw, which is the point.
    assert v.YAW_WEIGHT > V.AttentionVoice.BASE_WEIGHT
