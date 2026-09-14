"""MoodVoice — ambient mood → sustained idle posture (brain `mood` frame).

The brain pushes its dominant A1 episode + intensity; MoodVoice holds a
low-weight version of the matching EMOTION_SPECS pose. Covered here: the
AMBIENT_SCALE cap, the change-vs-refresh lifetime clock (transient spec rules
fire once per mood SHIFT), the reactive-emotion crossfade, the stale fade,
and the manager's set_mood command plumbing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from body.motion.channels import (
    CH_ANT_LEFT,
    CH_HEAD_PITCH,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.manager import MovementManager
from body.motion.voices import MoodVoice, ParkVoice


class FakeBus:
    """Captures bus calls so asserts stay independent of ForceBus math."""

    def __init__(self) -> None:
        self.pulls: list[tuple[int, float, float]] = []
        self.mods: list[tuple] = []
        self.gravs: list[tuple[int, float]] = []
        self.impulses: list[tuple[int, float]] = []

    def pull(self, ch, target, weight):
        self.pulls.append((ch, target, weight))

    def modulate(self, ch, mass_mul=1.0, stiffness_mul=1.0, damping_mul=1.0):
        self.mods.append((ch, mass_mul, stiffness_mul, damping_mul))

    def gravity(self, ch, force):
        self.gravs.append((ch, force))

    def impulse(self, ch, dv):
        self.impulses.append((ch, dv))


def _pull_weights(bus: FakeBus, ch: int) -> list[float]:
    return [w for (c, _t, w) in bus.pulls if c == ch]


def _voice(state: EmotionState | None = None) -> MoodVoice:
    return MoodVoice(state if state is not None else EmotionState())


def test_holds_sustained_pose_at_ambient_scale():
    """Long after a mood change, the sustained rules (sad's antenna droop —
    no lifetime_s) persist at intensity × AMBIENT_SCALE; transient rules
    (sad's 3 s head slump) have released."""
    v = _voice()
    v.set_mood("sad", 0.9, t=0.0)
    bus = FakeBus()
    v.contribute(t=100.0, dt=0.02, bus=bus, my_factor=1.0)
    alpha = 0.9 * MoodVoice.AMBIENT_SCALE
    spec_w = EMOTION_SPECS["sad"].static_pulls[0].weight        # antenna droop
    assert _pull_weights(bus, CH_ANT_LEFT) == [spec_w * alpha]
    assert _pull_weights(bus, CH_HEAD_PITCH) == []              # lifetime expired
    assert bus.mods                                             # modulation persists


def test_mood_change_fires_transients_refresh_does_not():
    v = _voice()
    v.set_mood("sad", 0.9, t=1000.0)
    bus = FakeBus()
    v.contribute(t=1001.0, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_HEAD_PITCH)                    # within 3 s of the SHIFT
    # Refresh with the same tag — the lifetime clock must NOT reset.
    v.set_mood("sad", 0.9, t=1004.0)
    bus = FakeBus()
    v.contribute(t=1005.0, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_HEAD_PITCH) == []              # still released
    assert _pull_weights(bus, CH_ANT_LEFT)                      # droop lingers
    # A genuine tag change resets it.
    v.set_mood("happy", 0.9, t=2000.0)
    assert v._change_t == 2000.0


def test_none_and_unknown_tags_contribute_nothing():
    v = _voice()
    bus = FakeBus()
    v.contribute(t=1.0, dt=0.02, bus=bus, my_factor=1.0)        # never set
    v.set_mood("sad", 0.9, t=0.0)
    v.set_mood(None, 0.0, t=2.0)                                # cleared
    v.contribute(t=3.0, dt=0.02, bus=bus, my_factor=1.0)
    v.set_mood("macarena", 1.0, t=4.0)                          # unknown tag
    v.contribute(t=5.0, dt=0.02, bus=bus, my_factor=1.0)
    v.set_mood("sad", "junk", t=6.0)                            # garbage intensity
    v.contribute(t=7.0, dt=0.02, bus=bus, my_factor=1.0)
    assert bus.pulls == [] and bus.mods == [] and bus.gravs == []


def test_reactive_emotion_crossfades_mood_out():
    """A live [EMOTION:x] bump owns the stage: full reactive α silences the
    ambient pose entirely; half α halves its weights."""
    state = EmotionState()
    v = _voice(state)
    v.set_mood("sad", 0.9, t=0.0)
    bus = FakeBus()
    v.contribute(t=100.0, dt=0.02, bus=bus, my_factor=1.0)
    w_solo = _pull_weights(bus, CH_ANT_LEFT)[0]

    state.bump("happy", MAX_INTENSITY, t=100.0)                 # reactive α = 1.0
    bus = FakeBus()
    v.contribute(t=100.0, dt=0.02, bus=bus, my_factor=1.0)
    assert bus.pulls == []

    state.intensities["happy"] = MAX_INTENSITY / 2.0            # reactive α = 0.5
    bus = FakeBus()
    v.contribute(t=100.0, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_ANT_LEFT)[0] == w_solo * 0.5


def test_stale_fade_releases_the_pose():
    v = _voice()
    v.set_mood("sad", 0.9, t=0.0)
    bus = FakeBus()
    v.contribute(t=10.0, dt=0.02, bus=bus, my_factor=1.0)
    w_fresh = _pull_weights(bus, CH_ANT_LEFT)[0]
    # Mid-fade: half weight.
    mid = MoodVoice.STALE_AFTER_S + MoodVoice.FADE_S / 2.0
    bus = FakeBus()
    v.contribute(t=mid, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_ANT_LEFT)[0] == w_fresh * 0.5
    # Fully stale: nothing.
    bus = FakeBus()
    v.contribute(t=MoodVoice.STALE_AFTER_S + MoodVoice.FADE_S + 1.0,
                 dt=0.02, bus=bus, my_factor=1.0)
    assert bus.pulls == [] and bus.mods == []
    # A fresh push revives it.
    v.set_mood("sad", 0.9, t=10_000.0)
    bus = FakeBus()
    v.contribute(t=10_010.0, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_ANT_LEFT)[0] == w_fresh


def test_park_suppresses_mood_voice():
    assert "MoodVoice" in ParkVoice.SUPPRESSED


# ---------------------------------------------------------------------
# Manager plumbing — set_mood command → MoodVoice on the tick thread
# ---------------------------------------------------------------------


@dataclass
class FakeRobot:
    calls: list = field(default_factory=list)

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        self.calls.append({"head": head if not isinstance(head, np.ndarray) else head.copy(),
                           "antennas": antennas, "body_yaw": body_yaw})


def test_manager_set_mood_plumbs_to_voice():
    mgr = MovementManager(current_robot=FakeRobot())
    assert mgr._mood_voice in mgr._always_on and mgr._mood_voice in mgr.voices
    mgr.set_mood("happy", 0.5)
    mgr._poll_commands(5.0)
    assert mgr._mood_voice._tag == "happy"
    assert mgr._mood_voice._intensity == 0.5
    mgr.set_mood(None)
    mgr._poll_commands(6.0)
    assert mgr._mood_voice._tag is None
    # Ambient mood must NOT count as activity (is_idle stays governed
    # by real interactions).
    before = mgr._last_activity_time
    mgr.set_mood("sad", 0.4)
    mgr._poll_commands(7.0)
    assert mgr._last_activity_time == before
