"""MoodVoice — a change of ambient mood → one low arrival that fades.

The brain pushes its dominant A1 episode + intensity; on a CHANGE of the
dominant tag MoodVoice plays a low-weight version of the matching
EMOTION_SPECS pose under a reactive emotion's decay, then holds nothing
(brief 475). Covered here: the AMBIENT_SCALE cap, the change-vs-refresh clock
(the arrival fires once per mood SHIFT), the reactive-emotion crossfade, and
the manager's set_mood command plumbing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
)
from body.motion.emotion import MAX_INTENSITY, EmotionState
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.manager import MovementManager
from body.motion.voices import EmotionVoice, MoodVoice, ParkVoice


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


def test_arrival_plays_the_spec_at_ambient_scale():
    """At a mood change the spec plays at intensity × AMBIENT_SCALE (sad's
    antenna droop, no lifetime_s), and long after it nothing is held."""
    v = _voice()
    v.set_mood("sad", 0.9, t=0.0)
    bus = FakeBus()
    v.contribute(t=0.0, dt=0.02, bus=bus, my_factor=1.0)
    alpha = 0.9 * MoodVoice.AMBIENT_SCALE
    spec_w = EMOTION_SPECS["sad"].static_pulls[0].weight        # antenna droop
    assert _pull_weights(bus, CH_ANT_LEFT) == [spec_w * alpha]
    assert _pull_weights(bus, CH_HEAD_PITCH)                    # 3 s slump, at onset
    assert bus.mods
    bus = FakeBus()
    v.contribute(t=100.0, dt=0.02, bus=bus, my_factor=1.0)
    assert bus.pulls == [] and bus.mods == []                   # decayed: nothing held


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
    v.contribute(t=0.0, dt=0.02, bus=bus, my_factor=1.0)
    w_solo = _pull_weights(bus, CH_ANT_LEFT)[0]

    state.bump("happy", MAX_INTENSITY, t=0.0)                   # reactive α = 1.0
    bus = FakeBus()
    v.contribute(t=0.0, dt=0.02, bus=bus, my_factor=1.0)
    assert bus.pulls == []

    state.intensities["happy"] = MAX_INTENSITY / 2.0            # reactive α = 0.5
    bus = FakeBus()
    v.contribute(t=0.0, dt=0.02, bus=bus, my_factor=1.0)
    assert _pull_weights(bus, CH_ANT_LEFT)[0] == w_solo * 0.5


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


# ---------------------------------------------------------------------
# Brief 470: a mood is a posture, not a motion
# ---------------------------------------------------------------------
#
# With BRAIN_MOOD_ON_CHANGE=1 the mood was refreshed for good, so a held
# mood whose spec oscillates was a wobble that never ended (decision 179:
# "it looks at it's taret and wobbles on a exact 3hz frequency"; the mood
# held was curious 0.344, a 0.2 Hz roll). Decision 180: "The emotions were to
# decay" -- nothing the body HOLDS may move. The held mood keeps its still
# stance and its decaying arrival gesture and NO oscillation at any
# frequency; every wag and sway is the reactive [EMOTION:x] path's alone.

_HEAD_AND_ANTENNA = (
    CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ, CH_HEAD_ROLL, CH_HEAD_PITCH,
    CH_ANT_LEFT, CH_ANT_RIGHT,
)
_TICK_S = 0.02
_WINDOW_S = 10.0


def _run_ticks(voice, t0: float) -> dict[int, np.ndarray]:
    """Tick `voice` for ten seconds at 50 Hz and return, per channel, the
    series of its pulls' sum(weight * target) -- what the spring is pulled
    toward, scaled by how hard."""
    n = int(round(_WINDOW_S / _TICK_S))
    series = {ch: np.zeros(n) for ch in _HEAD_AND_ANTENNA}
    for k in range(n):
        bus = FakeBus()
        voice.contribute(t=t0 + k * _TICK_S, dt=_TICK_S, bus=bus, my_factor=1.0)
        for ch, target, weight in bus.pulls:
            if ch in series:
                series[ch][k] += weight * target
    return series


def _peak_hz(x: np.ndarray) -> float:
    amp = np.abs(np.fft.rfft(x - x.mean()))
    freqs = np.fft.rfftfreq(len(x), d=_TICK_S)
    return float(freqs[int(np.argmax(amp))])


def _assert_held_still(tag: str) -> None:
    """At intensity 1.0: across the arrival's first ten seconds every pull is
    one of the spec's STATIC pulls (no oscillating target at any frequency),
    and long after it (brief 475) nothing on any head or antenna channel is
    pulled at all."""
    v = _voice()
    v.set_mood(tag, 1.0, t=0.0)
    statics = {(p.channel, p.target) for p in EMOTION_SPECS[tag].static_pulls}
    assert statics, tag
    seen = 0
    for k in range(int(round(_WINDOW_S / _TICK_S))):
        bus = FakeBus()
        v.contribute(t=k * _TICK_S, dt=_TICK_S, bus=bus, my_factor=1.0)
        for ch, target, _w in bus.pulls:
            assert (ch, target) in statics, (tag, ch, target)
            seen += 1
    assert seen, tag
    series = _run_ticks(v, t0=1000.0)
    for ch, x in series.items():
        assert not x.any(), (tag, ch)


def test_held_excited_is_still_and_keeps_its_posture():
    _assert_held_still("excited")
    bus = FakeBus()
    v = _voice()
    v.set_mood("excited", 1.0, t=0.0)
    v.contribute(t=0.0, dt=_TICK_S, bus=bus, my_factor=1.0)
    assert bus.mods                         # its modulation is part of the arrival


def test_held_affectionate_no_longer_sways_and_keeps_its_posture():
    _assert_held_still("affectionate")


def test_held_curious_the_mood_he_reported_is_still():
    _assert_held_still("curious")


def test_reactive_excited_still_wags_at_three_hz():
    state = EmotionState()
    state.bump("excited", MAX_INTENSITY, t=1000.0)
    ants = _run_ticks(EmotionVoice(state), t0=1000.0)
    assert _peak_hz(ants[CH_ANT_LEFT]) == 3.0
    assert _peak_hz(ants[CH_ANT_RIGHT]) == 3.0
    assert np.ptp(ants[CH_ANT_LEFT]) > 0.5


def test_the_same_mood_re_sent_ten_times_yields_one_arrival_gesture():
    """Decision 181: the mood shows "every so often", not as a held motion,
    and one of its two occasions is the arrival gesture when the dominant
    mood CHANGES. With BRAIN_MOOD_ON_CHANGE=1 and the connect push back on,
    the brain re-sends the same mood; each re-send must not re-fire it.
    Through the manager's command queue, as the `mood` frame arrives. happy's
    3 s chin-up (lifetime_s) is the gesture; re-sends are 5 s apart, so a
    re-fired gesture would show as a fresh onset each time."""
    mgr = MovementManager(current_robot=FakeRobot())
    voice = mgr._mood_voice
    gesture = next(p for p in EMOTION_SPECS["happy"].static_pulls
                   if p.lifetime_s is not None)
    sends = [100.0 + 5.0 * k for k in range(10)]
    end = sends[-1] + 5.0
    onsets, was_on, t = 0, False, 100.0
    while t < end:
        if sends and t >= sends[0]:
            sends.pop(0)
            mgr.set_mood("happy", 0.8)
            mgr._poll_commands(t)
        bus = FakeBus()
        voice.contribute(t=t, dt=_TICK_S, bus=bus, my_factor=1.0)
        on = any(c == gesture.channel and tg == gesture.target and w > 0.0
                 for (c, tg, w) in bus.pulls)
        onsets += on and not was_on
        was_on = on
        t += _TICK_S
    assert onsets == 1
    # ... and a CHANGE of dominant mood is a new occasion.
    mgr.set_mood("sad", 0.8)
    mgr._poll_commands(t)
    mgr.set_mood("happy", 0.8)
    mgr._poll_commands(t + 0.1)
    bus = FakeBus()
    voice.contribute(t=t + 0.2, dt=_TICK_S, bus=bus, my_factor=1.0)
    assert any(c == gesture.channel and tg == gesture.target and w > 0.0
               for (c, tg, w) in bus.pulls)


# ---------------------------------------------------------------------
# The version, in its four places
# ---------------------------------------------------------------------

BODY_VERSION = "0.8.29"


def test_the_body_version_agrees_in_its_four_places() -> None:
    import pathlib
    import re

    import body

    repo = pathlib.Path(__file__).resolve().parents[3]
    pyproject = (repo / "body" / "pyproject.toml").read_text()
    lock = (repo / "uv.lock").read_text()
    smoke = (repo / "tests" / "test_import_smoke.py").read_text()
    found = {
        "body/pyproject.toml": re.search(
            r'^name = "body"\nversion = "([^"]+)"', pyproject, re.M).group(1),
        "uv.lock": re.search(
            r'^name = "body"\nversion = "([^"]+)"', lock, re.M).group(1),
        "body.__version__": body.__version__,
        "tests/test_import_smoke.py": re.search(
            r'"body": "([^"]+)"', smoke).group(1),
    }
    assert set(found.values()) == {BODY_VERSION}, found
    assert body.__doc__ and f"{BODY_VERSION} (brief 652c" in body.__doc__


# ---------------------------------------------------------------------
# Brief 475: a mood arrives and fades; the body holds nothing
# ---------------------------------------------------------------------
#
# Decision 184 (Ryan: "the robot's head is now tilted right basically 100% of
# the time"): 470 left a held mood's STATIC pulls held for good, so a mood
# whose spec cocks the head (curious, thinking) was a head tilted for as long
# as the mood lasted. Decisions 180 ("The emotions were to decay") and 181
# ("Maybe it triggers every so often, instead of a persistant movement"): on a
# CHANGE of the dominant mood the spec plays once as a low arrival under a
# reactive emotion's decay, then the voice contributes nothing.

#: Well past any arrival: a reactive emotion at full intensity with the
#: longest half-life in the table is pruned long before this.
_AFTER_DECAY_S = 600.0


def _contrib(voice: MoodVoice, t: float) -> FakeBus:
    bus = FakeBus()
    voice.contribute(t=t, dt=_TICK_S, bus=bus, my_factor=1.0)
    return bus


def _roll(bus: FakeBus) -> float:
    return sum(w * tg for (c, tg, w) in bus.pulls if c == CH_HEAD_ROLL)


def _silent(bus: FakeBus) -> bool:
    return not (bus.pulls or bus.mods or bus.gravs or bus.impulses)


def test_475_held_curious_commands_no_head_roll_once_its_arrival_decays():
    v = _voice()
    v.set_mood("curious", 1.0, t=0.0)
    assert _roll(_contrib(v, 0.5)) != 0.0               # the arrival cocks it
    for k in range(int(round(_WINDOW_S / _TICK_S))):
        bus = _contrib(v, _AFTER_DECAY_S + k * _TICK_S)
        assert _roll(bus) == 0.0 and _silent(bus)


def test_475_the_same_mood_re_sent_ten_times_after_the_decay_commands_nothing():
    v = _voice()
    v.set_mood("curious", 0.8, t=0.0)
    for k in range(10):
        t = _AFTER_DECAY_S + 60.0 * k
        v.set_mood("curious", 0.8, t=t)
        for dt in (0.0, 0.5, 2.0, 10.0):
            assert _silent(_contrib(v, t + dt)), (k, dt)


def test_475_a_change_of_mood_plays_one_arrival_that_ends_at_neutral():
    v = _voice()
    v.set_mood("sad", 0.9, t=0.0)
    t0 = _AFTER_DECAY_S
    v.set_mood("curious", 0.9, t=t0)
    onsets, was_on, last_on = 0, False, None
    n = int(round(_AFTER_DECAY_S / _TICK_S))
    for k in range(n):
        t = t0 + k * _TICK_S
        on = not _silent(_contrib(v, t))
        onsets += on and not was_on
        was_on = on
        if on:
            last_on = t
    assert onsets == 1
    assert last_on is not None and last_on < t0 + _AFTER_DECAY_S / 2.0
    assert _silent(_contrib(v, t0 + _AFTER_DECAY_S))   # ends at neutral


def test_475_thinking_held_leaves_the_roll_at_zero():
    v = _voice()
    v.set_mood("thinking", 1.0, t=0.0)
    for k in range(int(round(_WINDOW_S / _TICK_S))):
        v.set_mood("thinking", 1.0, t=_AFTER_DECAY_S + k * _TICK_S)
        assert _roll(_contrib(v, _AFTER_DECAY_S + k * _TICK_S)) == 0.0
