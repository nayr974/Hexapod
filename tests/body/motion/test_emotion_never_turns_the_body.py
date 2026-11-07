"""Brief 379, decision 147: no emotion turns the body.

Ryan, 2026-11-06: "emotions should not turn the body". Brief 377 found that
the integrator does not counter-rotate the head for body yaw
(`integrator.py`), while the camera's azimuth is `body_yaw + head_yaw`
(`manager.py`'s `camera_pose`): an emotion that turned the body turned the
face off what it looks at as surely as one that turned the head.

So no emotion spec contributes to `body_yaw` (the rule types refuse it at
construction, beside head yaw), the pulls that only LOCKED the body at
centre (focused, angry) are gone too -- the only other voices on body yaw
are the gaze's and the sound-look's, so a lock at 0 held nothing still but
pulled the body off the tracker -- and body yaw is the gaze's and the
tracker's alone.

THE TRACKER'S OWN VALUE is measured, not chosen, as in 377: the same run with
an emotion at full intensity that carries NO rules (`_NO_RULES`), so the
gaze still stands down by `EMOTION_SUPPRESSION` and `EmotionVoice` adds
nothing. An emotion's yaw contribution, body or head, is anything above it.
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
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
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
#: (face yaw, face pitch, body target) in degrees: the tracker's body target
#: is held fixed and off centre, so an emotion pulling the body anywhere --
#: to a lean, a wiggle, or a lock at 0 -- shows against it.
BEARINGS = ((0.0, 0.0, 0.0), (40.0, 10.0, 20.0), (60.0, 15.0, 35.0))
_NO_RULES = "__no_rules__"
#: What an emotion's MODULATION may add to the floor (377's margin): excited
#: is underdamped and rings slightly; a modulation is not a pull and stays.
MODULATION_MARGIN_DEG = 0.25

REPO = pathlib.Path(__file__).resolve().parents[3]


class _Cam:
    """A `camera_worker` duck type: one face bearing and one body target."""

    def __init__(self, yaw_rad: float, pitch_rad: float,
                 body_rad: float) -> None:
        self.yaw, self.pitch, self.body = yaw_rad, pitch_rad, body_rad

    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, self.pitch, self.yaw),
            body_yaw=self.body, weight=1.0, source="face",
        )


def _worst_errors_deg(emotion: str, bearing) -> tuple[float, float]:
    """Worst |body_yaw - target| and |head_yaw - target| over 20 s."""
    face_yaw, face_pitch, body = (math.radians(v) for v in bearing)
    cam = _Cam(face_yaw, face_pitch, body)
    ch = build_default_channels()
    ch[CH_HEAD_YAW].p = cam.yaw
    ch[CH_HEAD_PITCH].p = cam.pitch
    ch[CH_BODY_YAW].p = cam.body
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0)
    voices = [
        AttentionVoice(camera_worker=cam, emotion_state=state, channels=ch),
        EmotionVoice(state),
    ]
    worst_body = worst_head = 0.0
    t = 0.0
    for _ in range(TICKS):
        # Held at full intensity the whole window, lifetimes included.
        state.intensities[emotion] = MAX_INTENSITY
        state.bump_times[emotion] = 0.0
        step(ch, voices, t, DT)
        worst_body = max(worst_body, abs(ch[CH_BODY_YAW].p - cam.body) * DEG)
        worst_head = max(worst_head, abs(ch[CH_HEAD_YAW].p - cam.yaw) * DEG)
        t += DT
    return worst_body, worst_head


def test_every_emotion_at_full_intensity_keeps_body_and_head_yaw_on_the_tracker(
) -> None:
    """11 specs x 3 bearings x 20 s: body yaw AND head yaw on the floor."""
    rows = 0
    for bearing in BEARINGS:
        floor_body, floor_head = _worst_errors_deg(_NO_RULES, bearing)
        for name in sorted(EMOTION_SPECS):
            body, head = _worst_errors_deg(name, bearing)
            rows += 1
            assert body <= floor_body + MODULATION_MARGIN_DEG, (
                f"{name} at {bearing} took the body {body:.2f} deg off the "
                f"tracker's target against its own {floor_body:.2f}: an "
                f"emotion is turning the body")
            assert head <= floor_head + MODULATION_MARGIN_DEG, (
                f"{name} at {bearing} took the head {head:.2f} deg off the "
                f"target against the tracker's own {floor_head:.2f}")
    assert rows == len(EMOTION_SPECS) * len(BEARINGS) == 33, rows


def test_no_spec_names_body_yaw_in_a_pull() -> None:
    """The closed class, counted: every pull of every spec, none on body yaw
    (the two centre LOCKS included)."""
    pulls = 0
    for spec in EMOTION_SPECS.values():
        for rule in (*spec.static_pulls, *spec.oscillating_pulls,
                     *spec.gravity_pulls):
            pulls += 1
            assert rule.channel not in (CH_BODY_YAW, CH_HEAD_YAW), (
                spec.name, rule)
    assert pulls > 0


@pytest.mark.parametrize("make", [
    lambda: StaticPull(CH_BODY_YAW, 0.0, 1.0),
    lambda: OscillatingPull(CH_BODY_YAW, amplitude=0.30, freq_hz=0.9,
                            weight=0.4),
    lambda: Gravity(CH_BODY_YAW, 0.5),
], ids=["StaticPull", "OscillatingPull", "Gravity"])
def test_a_body_yaw_pull_is_refused_at_construction(make) -> None:
    with pytest.raises(ValueError, match="body_yaw"):
        make()


def test_a_body_yaw_modulation_is_not_a_pull_and_is_allowed() -> None:
    Modulation(CH_BODY_YAW, damping=0.3)


def test_a_spec_with_a_body_yaw_pull_raises_at_import(tmp_path) -> None:
    """A spec module written the way `emotion_specs.py` is cannot be imported."""
    src = tmp_path / "rogue_body_specs.py"
    src.write_text(textwrap.dedent("""
        from body.motion.channels import CH_BODY_YAW
        from body.motion.emotion import EmotionSpec, OscillatingPull

        EMOTION_SPECS = {
            "rogue": EmotionSpec(
                name="rogue",
                oscillating_pulls=[
                    OscillatingPull(CH_BODY_YAW, amplitude=0.30,
                                    freq_hz=0.9, weight=0.4),
                ],
            ),
        }
    """))
    spec = importlib.util.spec_from_file_location("rogue_body_specs", src)
    module = importlib.util.module_from_spec(spec)
    sys.modules.pop("rogue_body_specs", None)
    with pytest.raises(ValueError, match="body_yaw"):
        spec.loader.exec_module(module)


#: The channels an emotion may still move, with what "moves" means on each:
#: 0.05 rad on a rotation, 0.004 m on a translation.
_MOVABLE = {
    CH_HEAD_ROLL: 0.05, CH_HEAD_PITCH: 0.05, CH_ANT_LEFT: 0.05,
    CH_ANT_RIGHT: 0.05, CH_HEAD_TX: 0.004, CH_HEAD_TY: 0.004,
    CH_HEAD_TZ: 0.004,
}


def _ranges(emotion: str, settle_s: float, seconds: float) -> dict[int, float]:
    """Peak-to-peak of each channel over `seconds` of the emotion alone (and
    for `confused`, its shake), after `settle_s` of arrival."""
    ch = build_default_channels()
    state = EmotionState()
    state.bump(emotion, MAX_INTENSITY, 0.0)
    voices = [EmotionVoice(state)]
    if emotion == "confused":
        # confused has no rules on purpose; its motion is this gesture.
        voices.append(ConfusedShakeVoice(MAX_INTENSITY, 0.0))
    lo = {i: math.inf for i in range(len(ch))}
    hi = {i: -math.inf for i in range(len(ch))}
    t = 0.0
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


@pytest.mark.parametrize("emotion", sorted(EMOTION_SPECS))
def test_every_emotion_still_moves_some_channel_and_never_the_body(
        emotion: str) -> None:
    ptp = _ranges(emotion, 0.0, WINDOW_S)
    moving = {i: ptp[i] for i, floor in _MOVABLE.items() if ptp[i] >= floor}
    assert moving, f"{emotion} is a no-op without the body: {ptp}"
    assert ptp[CH_BODY_YAW] < 1e-9, (
        f"{emotion} moved body_yaw {ptp[CH_BODY_YAW]:.4f} rad")


@pytest.mark.parametrize("emotion,min_roll_ptp", [
    # happy: the 0.30 rad / 0.9 Hz body wiggle is now a 0.9 Hz head-roll
    # wiggle -- the playful side-to-side, with the face kept on its target.
    ("happy", 0.15),
    # excited: the 0.15 rad / 2.5 Hz body wiggle is now a 2.5 Hz head-roll
    # jiggle, still off the antennas' 3 Hz so the two do not beat in sync.
    ("excited", 0.06),
    # affectionate: the 0.2 Hz body sway that followed the head roll in
    # phase is folded into the head roll, which now rocks wider.
    ("affectionate", 0.45),
])
def test_the_body_wiggles_are_carried_by_the_head_roll(
        emotion: str, min_roll_ptp: float) -> None:
    ptp = _ranges(emotion, 3.0, 10.0)
    assert ptp[CH_HEAD_ROLL] >= min_roll_ptp, (
        f"{emotion}'s head roll moved {ptp[CH_HEAD_ROLL]:.3f} rad peak to "
        f"peak; the substitute for its body yaw is not there")


# ---------------------------------------------------------------------
# The version, in its four places
# ---------------------------------------------------------------------

#: HISTORY (brief 388, body 0.8.17): 379 shipped as 0.8.16 and this test
#: pinned that version in the four places. The four places now move with
#: `tests/body/test_388_a_second_run_is_spoken.py`; this test keeps them
#: agreeing with each other and keeps 0.8.16's entry in the version history.
BODY_VERSION = "0.8.16"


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
    assert body.__doc__ and f"{BODY_VERSION} (task 379" in body.__doc__
