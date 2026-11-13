"""Brief 475's ruling (decision 185): nothing the body holds tilts the head.

Ryan, 2026-11-13 17:54Z, with the mood pushes "off" and the body app
restarted: "It is still tilted. The per reply tilt is fine as it decays. Any
peristing pose needs to be subtle, otherwise it looks more like the robot is
broken". The live read at 17:54:57Z: commanded roll 17.75 deg, still for 473 s,
after a rung-2 composed act (glance + `curious` + sfx) at 17:46:48Z.

THE HOLDER. The brain's converge push sends the `mood` frame on EVERY body
connect, and `REACHYD_MOODPUSH=0` is read by nothing in the brain
(`ConvergeState(self.store)` takes `mood_push_enabled=True`), so the body app's
restart at 17:41:47Z was handed the held `thinking` mood (0.31 rad at
equilibrium, exactly the step-0 read) and 0.8.18's `MoodVoice` held its static
0.40 rad roll for good. The curious act crossfaded it out for one decay and it
came back. These tests replay that sequence through the manager's own command
queue and ticks, with a camera holding the look on a face.

THE RULE. With no reply emotion live, everything the body holds, summed across
all voices (the channel's position is that sum, through the spring), keeps the
head within `BAND_RAD` of the look's own target on roll and on pitch; a reactive
emotion may tilt as its spec says and is back inside the band when its decay
ends; an emotion re-sent before it has decayed plays but does not extend the
hold past one decay. The per-reply tilt is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from body.motion.attention import AttentionTarget
from body.motion.channels import CH_HEAD_PITCH, CH_HEAD_ROLL
from body.motion.emotion import MAX_INTENSITY, PRUNE_THRESHOLD
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.manager import MovementManager

#: The ruling's subtle band: about 3 degrees.
BAND_RAD = 0.05
TICK_S = 0.02
#: The look: a face a little above and to the side.
LOOK_PITCH = 0.10
LOOK_YAW = 0.20
#: After a decay ends, the spring's settle before the band is read.
SETTLE_S = 3.0


@dataclass
class FakeRobot:
    calls: list = field(default_factory=list)

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        self.calls.append(1)


class Camera:
    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget(
            head_xyzrpy=(0.0, 0.0, 0.0, 0.0, LOOK_PITCH, LOOK_YAW),
            body_yaw=None, weight=1.0, source="face",
        )


def _manager() -> MovementManager:
    mgr = MovementManager(current_robot=FakeRobot())
    mgr.camera_worker = Camera()
    return mgr


def _run(mgr: MovementManager, t0: float, t1: float) -> float:
    t = t0
    while t < t1:
        mgr._tick(t, TICK_S)
        t += TICK_S
    return t


def _roll(mgr) -> float:
    return mgr.channels[CH_HEAD_ROLL].p


def _pitch(mgr) -> float:
    return mgr.channels[CH_HEAD_PITCH].p


def _assert_in_band(mgr, why: str) -> None:
    assert abs(_roll(mgr)) < BAND_RAD, (why, "roll", _roll(mgr))
    assert abs(_pitch(mgr) - LOOK_PITCH) < BAND_RAD, (why, "pitch", _pitch(mgr))


def _connect_with_the_thinking_mood(mgr, t: float) -> float:
    """The converge push at connect: the held mood the live robot carried."""
    mgr.set_mood("thinking", 0.787)
    return _run(mgr, t, t + 1.0)


def _decay_end_s(intensity: float, tag: str) -> float:
    hl = EMOTION_SPECS[tag].half_life_s
    return hl * float(np.log2(intensity / PRUNE_THRESHOLD))


def test_no_reply_emotion_live_the_head_is_level_on_its_look_after_the_live_sequence():
    """17:41:47Z connect (mood pushed), 17:46:48Z composed act with curious
    (facing withheld), 17:54:57Z the read: 473 s still, at 17.75 deg."""
    mgr = _manager()
    t = _connect_with_the_thinking_mood(mgr, 0.0)
    t = _run(mgr, t, 301.0)
    _assert_in_band(mgr, "at rest before the act")
    mgr.queue_emotion("curious", 1.0 * MAX_INTENSITY, facing=False)
    t = _run(mgr, t, t + 16.0 + 473.0)
    assert not mgr.emotion_state.intensities
    _assert_in_band(mgr, "after the act's decay")


def test_a_reactive_emotion_tilts_as_its_spec_says_and_is_back_in_band_when_its_decay_ends():
    mgr = _manager()
    t = _connect_with_the_thinking_mood(mgr, 0.0)
    t = _run(mgr, t, 120.0)
    mgr.queue_emotion("thinking", 1.0 * MAX_INTENSITY)
    t0 = t
    t = _run(mgr, t, t + 2.0)
    assert _roll(mgr) > 0.15                     # the per-reply tilt plays
    while mgr.emotion_state.intensities:
        t = _run(mgr, t, t + TICK_S)
        assert t - t0 < 120.0
    t = _run(mgr, t, t + SETTLE_S)
    _assert_in_band(mgr, "after the reply emotion's decay")


def test_an_emotion_re_sent_before_it_decays_plays_but_does_not_extend_the_hold():
    tag = "thinking"
    raw = 1.0 * MAX_INTENSITY
    one_decay = _decay_end_s(raw, tag)
    mgr = _manager()
    t = _run(mgr, 0.0, 10.0)
    mgr.queue_emotion(tag, raw)
    t0 = t
    t = _run(mgr, t, t0 + 0.5 * one_decay)
    before = mgr.emotion_state.intensities[tag]
    mgr.queue_emotion(tag, raw)                  # re-sent, mid-decay
    t = _run(mgr, t, t + 0.1)
    assert mgr.emotion_state.intensities[tag] > before   # it plays
    t = _run(mgr, t, t0 + one_decay + 2 * TICK_S)
    assert not mgr.emotion_state.intensities, mgr.emotion_state.intensities
    t = _run(mgr, t, t + SETTLE_S)
    _assert_in_band(mgr, "one decay after the first send")


def test_the_per_reply_tilt_is_unchanged():
    """One reply emotion, never re-sent: the reactive half-life decay and the
    spec's full tilt, exactly as before."""
    mgr = _manager()
    t = _run(mgr, 0.0, 10.0)
    mgr.queue_emotion("thinking", 1.0 * MAX_INTENSITY)
    t = _run(mgr, t, t + TICK_S)
    t_bump = mgr.emotion_state.bump_times["thinking"]
    hl = EMOTION_SPECS["thinking"].half_life_s
    peak = 0.0
    for _ in range(int(round(8.0 / TICK_S))):
        t = _run(mgr, t, t + TICK_S)
        got = mgr.emotion_state.intensities["thinking"]
        want = MAX_INTENSITY * 0.5 ** ((mgr.emotion_state.last_update - t_bump) / hl)
        assert abs(got - want) < 1e-9
        peak = max(peak, _roll(mgr))
    assert peak > 0.25


def test_status_names_what_holds_the_roll_voice_by_voice():
    """`/status` `pose_out.head_pulls`: each voice's weight and target on head
    roll and pitch, bounded JSON, so the next held tilt is read live."""
    import json

    from body.motion.pose_out import PoseReporter

    mgr = _manager()
    t = _run(mgr, 0.0, 2.0)
    mgr.queue_emotion("thinking", 1.0 * MAX_INTENSITY)
    _run(mgr, t, t + 1.0)
    snap = PoseReporter(mgr, send=lambda f: True, build=dict, clock=None).snapshot()
    pulls = snap["head_pulls"]
    json.dumps(pulls)
    assert pulls["EmotionVoice"]["roll"]["w"] > 0.0
    assert pulls["EmotionVoice"]["roll"]["target"] > 0.15
    assert abs(pulls["AttentionVoice"]["pitch"]["target"] - LOOK_PITCH) < 0.05
    assert "roll" not in pulls["AttentionVoice"]          # gaze discards roll
    assert len(pulls) <= 24
