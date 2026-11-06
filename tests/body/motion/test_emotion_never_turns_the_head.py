"""Brief 377, decision 146: no emotion turns the head off what it looks at.

Ryan, 2026-11-06 15:19Z: "the animations shouldn't turn the head in my
opinion, routations or up and down drops are font, but the face should always
face the object being looked at".

So no emotion spec contributes to `head.yaw` (the rule types refuse it at
construction), the looks of `curious` and `thinking` are carried by head roll,
and the one-shot "no" shake, a gesture and not an emotion, is centred on the
gaze target and returns to it.

THE TRACKER'S OWN TOLERANCE. There is no named facing tolerance in this body;
the tracker's tolerance is what the tracker itself holds. It is measured here,
not chosen: the same run with an emotion at full intensity that carries NO
rules (`_NO_RULES`, a name absent from `EMOTION_SPECS`, so `AttentionVoice`
still stands down by `EMOTION_SUPPRESSION` and `EmotionVoice` adds nothing).
That residual is the rest spring against the stood-down gaze, 3.04 deg at a
60 deg bearing; an emotion's yaw contribution is anything above it.
"""

from __future__ import annotations

import importlib.util
import math
import pathlib
import re
import sys
import textwrap

import pytest
from body.motion.attention import AttentionTarget
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_YAW,
    build_default_channels,
)
from body.motion.emotion import (
    MAX_INTENSITY,
    EmotionState,
    Gravity,
    Modulation,
    OscillatingPull,
    StaticPull,
)
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import AttentionVoice, ConfusedShakeVoice, EmotionVoice

DT = 1.0 / TARGET_HZ
DEG = 180.0 / math.pi
WINDOW_S = 20.0
TICKS = int(WINDOW_S * TARGET_HZ)
BEARINGS = ((0.0, 0.0), (40.0, 10.0), (60.0, 15.0))
_NO_RULES = "__no_rules__"
#: What an emotion's global or per-channel MODULATION may add to the floor.
#: A modulation reshapes the dynamics the tracker runs through (excited is
#: underdamped, so the head rings slightly settling from the seed onto the
#: equilibrium); it is not a pull and the brief keeps it.
MODULATION_MARGIN_DEG = 0.25

REPO = pathlib.Path(__file__).resolve().parents[3]


class _Cam:
    """A `camera_worker` duck type holding one face bearing at full weight."""

    def __init__(self, yaw_rad: float, pitch_rad: float = 0.0) -> None:
        self.yaw, self.pitch = yaw_rad, pitch_rad

    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, self.pitch, self.yaw),
            body_yaw=None, weight=1.0, source="face",
        )


def _worst_yaw_error_deg(emotion: str, face_yaw_deg: float,
                         face_pitch_deg: float) -> float:
    cam = _Cam(math.radians(face_yaw_deg), math.radians(face_pitch_deg))
    ch = build_default_channels()
    ch[CH_HEAD_YAW].p = cam.yaw
    ch[CH_HEAD_PITCH].p = cam.pitch
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0)
    voices = [
        AttentionVoice(camera_worker=cam, emotion_state=state, channels=ch),
        EmotionVoice(state),
    ]
    worst = 0.0
    t = 0.0
    for _ in range(TICKS):
        # Held at full intensity for the whole window, so a spec's yaw would
        # have all 20 s to show and not only its first half-life.
        state.intensities[emotion] = MAX_INTENSITY
        state.bump_times[emotion] = 0.0
        step(ch, voices, t, DT)
        worst = max(worst, abs(ch[CH_HEAD_YAW].p - cam.yaw) * DEG)
        t += DT
    return worst


def test_every_emotion_at_full_intensity_keeps_the_head_on_a_fixed_target(
) -> None:
    """11 specs x 3 bearings x 20 s: head.yaw within the tracker's own floor."""
    rows = 0
    for face_yaw, face_pitch in BEARINGS:
        floor = _worst_yaw_error_deg(_NO_RULES, face_yaw, face_pitch)
        for name in sorted(EMOTION_SPECS):
            worst = _worst_yaw_error_deg(name, face_yaw, face_pitch)
            rows += 1
            assert worst <= floor + MODULATION_MARGIN_DEG, (
                f"{name} at {face_yaw}/{face_pitch} deg took the head "
                f"{worst:.2f} deg off the target against the tracker's own "
                f"{floor:.2f}: an emotion is turning the head")
    assert rows == len(EMOTION_SPECS) * len(BEARINGS) == 33, rows


def test_no_spec_names_head_yaw_in_a_pull() -> None:
    """The closed class, counted: every pull of every spec, none on yaw."""
    pulls = 0
    for spec in EMOTION_SPECS.values():
        for rule in (*spec.static_pulls, *spec.oscillating_pulls,
                     *spec.gravity_pulls):
            pulls += 1
            assert rule.channel != CH_HEAD_YAW, (spec.name, rule)
    assert pulls > 0


@pytest.mark.parametrize("make", [
    lambda: StaticPull(CH_HEAD_YAW, 0.30, 0.3),
    lambda: OscillatingPull(CH_HEAD_YAW, amplitude=0.85, freq_hz=0.2,
                            weight=0.8),
    lambda: Gravity(CH_HEAD_YAW, 0.5),
], ids=["StaticPull", "OscillatingPull", "Gravity"])
def test_a_head_yaw_pull_is_refused_at_construction(make) -> None:
    with pytest.raises(ValueError, match="head.yaw"):
        make()


def test_a_yaw_modulation_is_not_a_pull_and_stays() -> None:
    """`thinking` damps yaw; reshaping its dynamics is allowed."""
    Modulation(CH_HEAD_YAW, damping=0.3)
    assert any(m.channel == CH_HEAD_YAW
               for m in EMOTION_SPECS["thinking"].modulations)


def test_a_spec_with_a_head_yaw_pull_raises_at_import(tmp_path) -> None:
    """A spec module written the way `emotion_specs.py` is cannot be imported."""
    src = tmp_path / "rogue_specs.py"
    src.write_text(textwrap.dedent("""
        from body.motion.channels import CH_HEAD_YAW
        from body.motion.emotion import EmotionSpec, OscillatingPull

        EMOTION_SPECS = {
            "rogue": EmotionSpec(
                name="rogue",
                oscillating_pulls=[
                    OscillatingPull(CH_HEAD_YAW, amplitude=0.85,
                                    freq_hz=0.2, weight=0.8),
                ],
            ),
        }
    """))
    spec = importlib.util.spec_from_file_location("rogue_specs", src)
    module = importlib.util.module_from_spec(spec)
    sys.modules.pop("rogue_specs", None)
    with pytest.raises(ValueError, match="head.yaw"):
        spec.loader.exec_module(module)


def _ranges(emotion: str, settle_s: float, seconds: float) -> dict[int, float]:
    """Peak-to-peak of each channel over `seconds` of the emotion alone,
    after `settle_s` of arrival onto the held pose."""
    ch = build_default_channels()
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0)
    voices = [EmotionVoice(state)]
    lo = {i: math.inf for i in range(len(ch))}
    hi = {i: -math.inf for i in range(len(ch))}
    t = 0.0
    # Skip the arrival onto the held pose, so what is left is the animation
    # and not the step (thinking's damped head takes ~4 s to arrive).
    start = int(settle_s * TARGET_HZ)
    for k in range(start + int(seconds * TARGET_HZ)):
        state.intensities[emotion] = MAX_INTENSITY
        step(ch, voices, t, DT)
        if k >= start:
            for i, c in enumerate(ch):
                lo[i] = min(lo[i], c.p)
                hi[i] = max(hi[i], c.p)
        t += DT
    return {i: hi[i] - lo[i] for i in lo}


@pytest.mark.parametrize("emotion,settle_s,seconds,min_roll_ptp", [
    # curious: the yaw sweep's 0.2 Hz look-around is now a head-roll sway in
    # phase with the body lean, the dog-head-tilt from side to side.
    ("curious", 2.0, 5.0, 0.25),
    # thinking: the 0.1 Hz off-axis yaw drift is now a 0.1 Hz roll drift on
    # the held tilt, so the pondering pose is still not frozen.
    ("thinking", 6.0, 10.0, 0.08),
])
def test_curious_and_thinking_still_move_and_the_head_roll_carries_it(
        emotion: str, settle_s: float, seconds: float,
        min_roll_ptp: float) -> None:
    ptp = _ranges(emotion, settle_s, seconds)
    roll_ok = ptp[CH_HEAD_ROLL] >= min_roll_ptp
    assert roll_ok, (
        f"{emotion}'s head roll moved {ptp[CH_HEAD_ROLL]:.3f} rad peak to "
        f"peak; the substitute for its yaw is not there")
    assert ptp[CH_HEAD_YAW] < 1e-6, (
        f"{emotion} moved head.yaw {ptp[CH_HEAD_YAW]:.4f} rad")
    moving = [i for i in (CH_HEAD_ROLL, CH_HEAD_PITCH, CH_ANT_LEFT,
                          CH_ANT_RIGHT, CH_BODY_YAW) if ptp[i] > 0.01]
    assert moving, f"{emotion} is a no-op: {ptp}"


# ---------------------------------------------------------------------
# The "no" shake
# ---------------------------------------------------------------------


SETTLE_S = 1.0


def _shake_run(face_yaw_rad: float):
    """The real manager, a fixed gaze target, a full-strength `confused`."""
    sys.path.insert(0, str(REPO / "tests" / "body" / "motion"))
    try:
        from test_manager import make_manager
    finally:
        sys.path.pop(0)
    mgr, _ = make_manager(_Cam(face_yaw_rad))
    t = 0.0
    for _ in range(int(4.0 * TARGET_HZ)):     # settle on the target first
        mgr._tick(t, DT)
        t += DT
    settled = mgr.channels[CH_HEAD_YAW].p
    mgr.queue_emotion("confused", delta=MAX_INTENSITY)
    # THE SHAKE'S LIFE is the voice's TOTAL_S plus the head's own return,
    # SETTLE_S. The head lags the commanded sine (a spring-mass channel at
    # 1.8 Hz), so over TOTAL_S alone the motion it has not yet finished is
    # cut off and the window reads a lean that is the lag, not the aim.
    # With the return included the head's yaw integrates to the commanded
    # yaw's, which is the gesture's real centre.
    life: list[float] = []
    t0 = t
    while t - t0 < ConfusedShakeVoice.TOTAL_S + SETTLE_S:
        mgr._tick(t, DT)
        t += DT
        life.append(mgr.channels[CH_HEAD_YAW].p)
    return settled, life, mgr.channels[CH_HEAD_YAW].p


@pytest.mark.parametrize("face_deg", [0.0, 28.6, -40.0])
def test_the_no_shake_is_centred_on_the_gaze_target_and_returns_to_it(
        face_deg: float) -> None:
    face = math.radians(face_deg)
    settled, life, after = _shake_run(face)
    floor = abs(settled - face) * DEG          # the tracker's own residual
    mean = sum(life) / len(life)
    assert abs(mean - face) * DEG <= floor + 1.0, (
        f"the shake's mean yaw over its life is {mean * DEG:.2f} deg against "
        f"a target at {face_deg} (tracker residual {floor:.2f}): it is not "
        f"centred on what the robot looks at")
    swing = (max(life) - min(life)) * DEG
    assert swing > 20.0, f"the shake swung only {swing:.1f} deg"
    assert abs(after - settled) * DEG <= 1.0, (
        f"{SETTLE_S} s after the shake the head sits {after * DEG:.2f} deg "
        f"against the {settled * DEG:.2f} it held on the target before it")


def test_the_no_shakes_commanded_yaw_averages_to_the_target() -> None:
    """The voice alone: the target it pulls yaw to, averaged over TOTAL_S,
    is the gaze target's yaw (it was +4.58 deg off it at 0.0, and centred on
    the body's straight ahead rather than the target at all)."""
    from body.motion.bus import ForceBus
    from body.motion.channels import N_CHANNELS

    face = math.radians(28.6)
    voice = ConfusedShakeVoice(MAX_INTENSITY, 0.0, gaze=_Cam(face))
    n = 2000
    total = 0.0
    for k in range(n):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=(k + 0.5) / n * voice.TOTAL_S, dt=DT, bus=bus,
                         my_factor=1.0)
        target, _ = bus.weighted_target(CH_HEAD_YAW)
        total += target
    assert total / n == pytest.approx(face, abs=1e-3)


# ---------------------------------------------------------------------
# The version, in its four places
# ---------------------------------------------------------------------

#: HISTORY (brief 379, body 0.8.16): 377 shipped as 0.8.15 and this test
#: pinned that version in the four places. The four places now move with
#: `test_emotion_never_turns_the_body.py`; this test keeps them agreeing with
#: each other and keeps 0.8.15's entry in the version history.
BODY_VERSION = "0.8.15"


def test_the_body_version_agrees_in_its_four_places() -> None:
    import body

    pyproject = (REPO / "body" / "pyproject.toml").read_text()
    lock = (REPO / "uv.lock").read_text()
    smoke = (REPO / "tests" / "test_import_smoke.py").read_text()
    found = {
        "body/pyproject.toml": re.search(
            r'^name = "body"\nversion = "([^"]+)"', pyproject, re.M).group(1),
        "uv.lock": re.search(
            r'^name = "body"\nversion = "([^"]+)"', lock, re.M).group(1),
        "body.__version__": body.__version__,
        "tests/test_import_smoke.py": re.search(
            r'"body": "([^"]+)"', smoke).group(1),
    }
    assert len(set(found.values())) == 1, found
    assert body.__doc__ and f"{BODY_VERSION} (task 377" in body.__doc__
