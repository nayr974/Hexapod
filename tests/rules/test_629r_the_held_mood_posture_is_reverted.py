"""Brief 629r: the held mood posture is reverted (body 0.8.24).

Ryan, on body 0.8.23: "The robot just jerked quickly to an unexpected pose and
is now stuck looking up and right when a [EMOTION:happy] tag was used". Until
the cause is fixed (brief 629c) `MoodVoice` holds no posture: no equilibrium
offset on any channel, no modulation of any channel's dynamics, and no pace
for breathing, whatever the felt valence and arousal. What a mood still does
to the body is the arrival gesture on a change of its tag, as on 0.8.21 --
which is a function of the tag and intensity alone, so two moods with the
same tag and different felt values hold the same pose.

Kept, and not this test's subject: the frame's valence and arousal still
reach `set_mood` (`test_frame_consumer.py`), the right antenna stays offline
(629b), and the brain's push, the voice's baseline, the self-block line and
the console are untouched.
"""

from __future__ import annotations

import pytest
from body.motion import voices
from body.motion.attention import AttentionTarget
from body.motion.bus import ForceBus
from body.motion.emotion import EmotionState
from body.motion.manager import MovementManager

TICK_S = 1.0 / 47.0
#: Across the felt scale's ends and its rest, with a strong and no tag.
MOODS = [(v, a) for v in (-0.5, 0.0, 0.28, 0.6, 1.0) for a in (0.0, 0.42, 1.0)]


def test_the_switch_is_off() -> None:
    assert voices.HOLD_MOOD_POSTURE is False


@pytest.mark.parametrize("tag", [None, "happy", "sad"])
def test_the_held_offset_is_zero_in_every_mood(tag) -> None:
    """A minute of MoodVoice ticks in each mood: no offset ever; with no tag
    (so no arrival) no pull and no modulation either; the posture read back is
    none and breathing keeps its own pace."""
    for valence, arousal in MOODS:
        voice = voices.MoodVoice(EmotionState())
        voice.set_mood(tag, 0.9, 0.0, valence=valence, arousal=arousal)
        t = 0.0
        while t < 60.0:
            bus = ForceBus(9)
            voice.contribute(t, TICK_S, bus, 1.0)
            assert bus.offset_sum == [0.0] * 9, (tag, valence, arousal, t)
            if tag is None:                  # no arrival: nothing else either
                assert bus.damping_mul == [1.0] * 9, (tag, valence, arousal)
                assert bus.weight_sum == [0.0] * 9, (tag, valence, arousal)
            t += TICK_S
        assert voice.posture() == voices.POSTURE_NONE
        assert voice.breath() == (1.0, 1.0)


class _Sink:
    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        pass


class _Look:
    def get_attention_target(self) -> AttentionTarget:
        return AttentionTarget((0.0, 0.0, 0.0, 0.0, -0.2, 0.1), None, 1.0, "gaze", 1.0)


def _poses(tag, valence, arousal, reply: str | None = None) -> list[list[float]]:
    mgr = MovementManager(current_robot=_Sink())
    mgr.camera_worker = _Look()
    mgr.set_mood(tag, 0.8, valence=valence, arousal=arousal)
    out, t = [], 0.0
    while t < 30.0:
        if reply is not None and abs(t - 10.0) < TICK_S / 2:
            mgr.queue_emotion(reply, 0.8)
        mgr._tick(t, TICK_S)
        mgr._pending_pose = None
        out.append([ch.p for ch in mgr.channels])
        t += TICK_S
    return out


@pytest.mark.parametrize("tag,reply", [(None, None), ("happy", None), ("happy", "happy")])
def test_no_pose_differs_with_the_felt_mood(tag, reply) -> None:
    """Through the real manager: the same tag (so the same arrival) and, for
    the last case, an [EMOTION:happy] reply on top -- every channel on every
    tick is identical for a sour-and-quiet and a bright-and-lively mood, and
    for a frame that carries no felt values at all."""
    base = _poses(tag, None, None, reply)
    for valence, arousal in ((-0.5, 0.0), (1.0, 1.0)):
        other = _poses(tag, valence, arousal, reply)
        assert other == base, (tag, reply, valence, arousal)
