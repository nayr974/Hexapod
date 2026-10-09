"""Tests for EmotionState, EmotionVoice, SurprisedImpulseVoice, and
ConfusedShakeVoice."""

from __future__ import annotations

import math

import pytest

from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    N_CHANNELS,
    Channel,
    build_default_channels,
)
from body.motion.emotion import (
    DEFAULT_HALF_LIFE_S,
    MAX_INTENSITY,
    EmotionState,
)
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import (
    ConfusedShakeVoice,
    EmotionVoice,
    SurprisedImpulseVoice,
)


DT = 1.0 / TARGET_HZ


# ---------------------------------------------------------------------
# EmotionState
# ---------------------------------------------------------------------


def test_emotion_state_starts_empty():
    state = EmotionState()
    assert state.snapshot() == {}
    assert not state.is_active()
    assert state.dominant() == (None, 0.0)


def test_bump_adds_intensity():
    state = EmotionState()
    state.bump("sad", 0.8, t=0.0)
    assert state.intensities["sad"] == pytest.approx(0.8)
    assert state.is_active()


def test_bump_caps_at_max_intensity():
    state = EmotionState()
    state.bump("sad", 1.0, t=0.0)
    state.bump("sad", 1.0, t=1.0)  # Would exceed cap if uncapped
    assert state.intensities["sad"] == pytest.approx(MAX_INTENSITY)


def test_bump_accumulates_within_tick():
    """Two bumps at the same `t` stack without intervening decay —
    decay(t) is a no-op when elapsed=0, so simultaneous bumps land on
    the un-decayed value."""
    state = EmotionState()
    state.bump("happy", 0.5, t=0.0)
    state.bump("happy", 0.3, t=0.0)
    assert state.intensities["happy"] == pytest.approx(0.8)


def test_bump_decays_before_adding_when_time_advances():
    """A bump at t > last_update applies pending decay first, then adds
    the delta. Otherwise a long-delayed bump would land on a stale
    (un-decayed) intensity and inflate the result."""
    state = EmotionState()
    state.bump("happy", 0.5, t=0.0)
    # Bump 1 second later — at the default 12s half-life, the prior
    # 0.5 decays to 0.5 * 0.5^(1/12) ≈ 0.472 first, then +0.3.
    state.bump("happy", 0.3, t=1.0)
    expected = 0.5 * (0.5 ** (1.0 / DEFAULT_HALF_LIFE_S)) + 0.3
    assert state.intensities["happy"] == pytest.approx(expected, abs=1e-6)


def test_decay_halves_at_half_life():
    state = EmotionState()
    state.bump("sad", 1.0, t=0.0)
    # Decay by exactly one half-life.
    state.decay(t=DEFAULT_HALF_LIFE_S)
    assert state.intensities["sad"] == pytest.approx(0.5, abs=1e-6)


def test_decay_uses_per_emotion_half_life():
    """`surprised` has half-life=4s (overridden in EMOTION_SPECS),
    not the 12s default that sad uses."""
    surprised_hl = EMOTION_SPECS["surprised"].half_life_s
    sad_hl = EMOTION_SPECS["sad"].half_life_s
    assert surprised_hl == 4.0
    assert sad_hl == 12.0

    state = EmotionState()
    state.bump("surprised", 1.0, t=0.0)
    state.decay(t=surprised_hl)  # one surprised half-life
    assert state.intensities["surprised"] == pytest.approx(0.5, abs=1e-6)
    # Sad decays at its own half-life — after `surprised_hl` seconds
    # it's still ~0.79, not 0.5. Confirms the per-spec override works.
    state2 = EmotionState()
    state2.bump("sad", 1.0, t=0.0)
    state2.decay(t=surprised_hl)
    expected = 0.5 ** (surprised_hl / sad_hl)
    assert state2.intensities["sad"] == pytest.approx(expected, abs=1e-6)


def test_decay_prunes_tiny_intensities():
    """Intensities below PRUNE_THRESHOLD are removed entirely."""
    state = EmotionState()
    state.bump("happy", 0.02, t=0.0)
    state.decay(t=DEFAULT_HALF_LIFE_S * 3)  # Decays well below threshold
    assert "happy" not in state.intensities


def test_decay_negative_elapsed_is_noop():
    """If t is earlier than last_update, decay should not run."""
    state = EmotionState()
    state.bump("sad", 1.0, t=10.0)
    state.decay(t=5.0)  # earlier than bump
    assert state.intensities["sad"] == pytest.approx(1.0)


def test_dominant_returns_strongest():
    state = EmotionState()
    state.bump("happy", 0.3, t=0.0)
    state.bump("sad", 0.9, t=0.0)
    state.bump("curious", 0.5, t=0.0)
    name, intensity = state.dominant()
    assert name == "sad"
    assert intensity == pytest.approx(0.9)


def test_alpha_normalises_to_zero_one():
    state = EmotionState()
    state.bump("sad", 0.75, t=0.0)  # half of MAX_INTENSITY (1.5)
    assert state.alpha("sad") == pytest.approx(0.5)
    state.bump("sad", 5.0, t=1.0)  # would exceed cap
    assert state.alpha("sad") == pytest.approx(1.0)  # clipped
    assert state.alpha("notpresent") == 0.0


def test_snapshot_is_independent_copy():
    state = EmotionState()
    state.bump("sad", 1.0, t=0.0)
    snap = state.snapshot()
    snap["sad"] = 0.0  # mutate the copy
    assert state.intensities["sad"] == pytest.approx(1.0)  # original unchanged


# ---------------------------------------------------------------------
# EmotionVoice — basic dispatch + no-op cases
# ---------------------------------------------------------------------


def test_emotion_voice_no_op_when_state_empty():
    """No active emotions → no contributions."""
    state = EmotionState()
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        assert bus.gravity_sum[i] == 0.0
        assert bus.weight_sum[i] == 0.0
        assert bus.mass_mul[i] == 1.0


def test_emotion_voice_no_op_when_my_factor_zero():
    """Suppressed to zero — no contributions even with active state."""
    state = EmotionState()
    state.bump("sad", 1.0, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.0)
    # Sad would normally contribute gravity to antennas; with my_factor=0
    # there should be nothing.
    assert bus.gravity_sum[CH_ANT_LEFT] == 0.0
    assert bus.gravity_sum[CH_ANT_RIGHT] == 0.0


def test_emotion_voice_skips_unknown_emotion():
    """An emotion name that isn't in the handler table is ignored cleanly."""
    state = EmotionState()
    state.bump("nostalgia", 1.0, t=0.0)  # not a known emotion
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    # Should not raise.
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)


# ---------------------------------------------------------------------
# Sad — the canonical example
# ---------------------------------------------------------------------


def test_sad_gravity_droops_antennas():
    """Sad's gravity on antennas should produce a negative left position
    and positive right position at equilibrium (splayed outward).

    Head channels have a 3 s lifetime_s envelope — they slump for the
    first ~3 s, then fade back so face tracking regains the head. We
    sample pitch mid-fade and at end to verify both ends of that
    contract."""
    state = EmotionState()
    state.bump("sad", MAX_INTENSITY, t=0.0)  # full intensity
    voice = EmotionVoice(state)
    channels = build_default_channels()
    DT_LOCAL = DT
    t = 0.0
    pitch_at_2s = None
    # 10 s simulation total; capture pitch at ~2 s (still inside the
    # 3 s head-pose window) so we can see the slump before it fades.
    for i in range(500):
        step(channels, [voice], t, DT_LOCAL)
        if pitch_at_2s is None and t >= 2.0:
            pitch_at_2s = channels[CH_HEAD_PITCH].p
        t += DT_LOCAL
    # Antennas should be well into the droop region — no lifetime_s.
    assert channels[CH_ANT_LEFT].p < -1.0, (
        f"Left antenna should be drooping, got p={channels[CH_ANT_LEFT].p}"
    )
    assert channels[CH_ANT_RIGHT].p > 1.0, (
        f"Right antenna should be drooping, got p={channels[CH_ANT_RIGHT].p}"
    )
    # Pitch should have slumped DOWN while the head-pose was active
    # (+pitch = head down on this hardware).
    assert pitch_at_2s is not None and pitch_at_2s > 0.02, (
        f"Head pitch should have slumped down at ~2s, got {pitch_at_2s}"
    )
    # And returned near neutral by the end of the simulation as the
    # head-pose lifetime expired.
    assert abs(channels[CH_HEAD_PITCH].p) < 0.05, (
        f"Head pitch should have faded back, got {channels[CH_HEAD_PITCH].p}"
    )


def test_sad_partial_lift_under_listening_pull():
    """The §5.8 acceptance criterion: a listening voice trying to lift
    antennas should only partially overcome sad's gravity. With sad's
    reduced stiffness, the equilibrium sits somewhere between droop
    and the listening target."""

    # Listening pulls antenna toward +0.35 with weight=0.5.
    class FakeListening:
        name = "FakeListening"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_ANT_LEFT, target=0.35, weight=0.5)
            bus.pull(CH_ANT_RIGHT, target=-0.35, weight=0.5)

    state = EmotionState()
    state.bump("sad", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    listening = FakeListening()
    channels = build_default_channels()

    t = 0.0
    for _ in range(700):
        step(channels, [voice, listening], t, DT)
        t += DT

    # Left antenna: listening tries to pull to +0.35; sad's gravity
    # pulls negative. Expected equilibrium is between -2.5 and +0.35.
    # The exact value depends on the relative spring strengths; the key
    # property is "neither extreme reached".
    left = channels[CH_ANT_LEFT].p
    right = channels[CH_ANT_RIGHT].p
    # v5: dialed back from v4. Sad alone settles at ~-2.82 (161°);
    # with this mock listening pull (weight 0.5, target +0.35 = OLD
    # listening direction, fighting sad), antennas land at ~-2.28
    # (131°) — past horizontal but visibly lifted off the deep droop.
    # The bounds verify "deep droop + listening visibly counteracts".
    assert -2.5 < left < -1.5, (
        f"Sad + listening should sit between deep droop and horizontal, got {left}"
    )
    assert 1.5 < right < 2.5, (
        f"Sad + listening should sit between deep droop and horizontal, got {right}"
    )


def test_sad_makes_antennas_resist_opposing_lift():
    """A pull voice that pulls antennas OPPOSITE to sad's natural droop
    direction should fight sad. Under sad, the antenna should end up
    well short of the opposing pull's target.

    v1 tested "sluggish response" — v2 changed sad to use strong target
    pulls (not just gravity), so "sluggish" is no longer the right
    framing. The v2 property is "sad pulls antennas to droop, and any
    voice that tries to lift them only partially wins" — i.e. the
    §12 acceptance criterion expressed as a unit test.
    """
    channels_normal = build_default_channels()
    channels_sad = build_default_channels()
    state_normal = EmotionState()
    state_sad = EmotionState()
    state_sad.bump("sad", MAX_INTENSITY, t=0.0)
    voice_normal = EmotionVoice(state_normal)
    voice_sad = EmotionVoice(state_sad)

    # Pull voice that opposes sad's droop direction. Sad pulls
    # ant_left to NEGATIVE (-2.4); we pull POSITIVE (+1.0) — the
    # opposing direction.
    class OpposingPull:
        name = "opposing"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_ANT_LEFT, target=+1.0, weight=1.0)

    pull_normal = OpposingPull()
    pull_sad = OpposingPull()

    # Run long enough to reach steady state — both eventually settle.
    t = 0.0
    for _ in range(600):
        step(channels_normal, [voice_normal, pull_normal], t, DT)
        step(channels_sad, [voice_sad, pull_sad], t, DT)
        t += DT

    normal_pos = channels_normal[CH_ANT_LEFT].p
    sad_pos = channels_sad[CH_ANT_LEFT].p
    # Normal antenna lands close to target +1.0 (rest weight pulls it
    # slightly toward 0). Sad antenna lands somewhere lower because
    # sad's pull + gravity drag it negative.
    assert normal_pos > sad_pos + 0.5, (
        f"Sad should drag antenna lower than opposing pull alone: "
        f"normal={normal_pos:.3f}, sad={sad_pos:.3f}"
    )
    # And sad antenna should still be drooping (negative) even with
    # opposing pull at weight 1.0.
    assert sad_pos < 0.0, (
        f"Sad should still droop the antenna under opposing pull, "
        f"got {sad_pos:.3f}"
    )


# ---------------------------------------------------------------------
# Other emotions — smoke tests that each handler produces something
# ---------------------------------------------------------------------


def test_excited_modulates_globally_and_pulls_antennas():
    state = EmotionState()
    state.bump("excited", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    # v2 modulation: mass_mul = 1 - 0.5*α, stiffness_mul = 1 + 0.7*α.
    for i in range(N_CHANNELS):
        assert bus.mass_mul[i] == pytest.approx(0.5)
        assert bus.stiffness_mul[i] == pytest.approx(1.7)
    # Antennas have pull contributions.
    # At t=0 with sin(0)=0, target is 0 but weight is set:
    assert bus.weight_sum[CH_ANT_LEFT] > 0


def test_excited_z_bob_positive_only():
    """The z-bob uses |sin| so it's positive — perky ups, no downs."""
    state = EmotionState()
    state.bump("excited", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    # Sample at several phases.
    for phase in [0.1, 0.2, 0.5, 0.7, 1.0]:
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=phase, dt=DT, bus=bus, my_factor=1.0)
        target, weight = bus.weighted_target(CH_HEAD_TZ)
        if weight > 0:
            assert target >= 0.0, f"z-bob should be ≥0 at t={phase}, got {target}"


def test_surprised_modulates_stiffness_only():
    """Persistent surprised just bumps stiffness; the impulse is delivered
    by SurprisedImpulseVoice."""
    state = EmotionState()
    state.bump("surprised", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    # v2: stiffness_mul = 1 + 1.5*α (was 1 + 1.0*α).
    for i in range(N_CHANNELS):
        assert bus.stiffness_mul[i] == pytest.approx(2.5)
    # No impulses — those come from SurprisedImpulseVoice.
    for i in range(N_CHANNELS):
        assert bus.impulse_sum[i] == 0.0


def test_thinking_increases_head_damping():
    state = EmotionState()
    state.bump("thinking", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    # v2: damping_mul = 1 + 0.3*α on head channels (was 1 + 0.4*α).
    assert bus.damping_mul[CH_HEAD_YAW] == pytest.approx(1.3)
    assert bus.damping_mul[CH_ANT_LEFT] == pytest.approx(1.0)


def test_curious_pulls_yaw_with_oscillation():
    """At a non-zero phase, head.yaw should have a nonzero pull target."""
    state = EmotionState()
    state.bump("curious", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    # Pick a t where sin(0.4πt) is nonzero, e.g. t=0.5 → sin(0.2π) ≈ 0.59
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    target, weight = bus.weighted_target(CH_HEAD_YAW)
    assert weight > 0
    assert abs(target) > 0.1


def test_happy_chin_up_target_proportional_to_intensity():
    state = EmotionState()
    state.bump("happy", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    target, weight = bus.weighted_target(CH_HEAD_PITCH)
    # Cartoon-tuned v5: chin-up target = -0.55 rad (~31° UP). Sign
    # flipped after live test confirmed +pitch is chin-DOWN on this
    # hardware (LookVoice "up"/"down" constants were mislabeled).
    # Magnitude unchanged; near the 0.6 soft limit.
    assert target == pytest.approx(-0.55)
    # THE WEIGHT IS NO LONGER 2.0 ON THE BUS (task gazeweights, 2026-10-09).
    # This assertion pinned the fault Ryan reported: `head.pitch` is a FACING
    # channel, the spec's 2.0 out-weighed the tracker's 1.5 (0.75 once the
    # tracker suppressed itself for the emotion), and the head left his face
    # by 31.60 deg, measured. The spec's 2.0 is kept as the AUTHORING intent
    # and `gazefirst` bounds what reaches the bus to `FACING_TOL_RAD` of
    # facing error, which for this one pull is 2.0 * 0.03673 = 0.0735.
    #
    # The TARGET is unchanged on purpose: the bound moves authority, never
    # shape. `tests/body/motion/test_gaze_first.py` carries the derivation,
    # the enumeration over every spec, and the must-fail.
    from body.motion.gazefirst import FACING_REACH_RAD, facing_scale

    expected = 2.0 * facing_scale(
        [(-0.55, 2.0, 0.55)], reach_rad=FACING_REACH_RAD[CH_HEAD_PITCH])
    assert weight == pytest.approx(expected)
    assert weight == pytest.approx(0.0735, abs=0.0005)
    assert weight < 1.5, "an emotion must not out-weigh the tracker on pitch"


# ---------------------------------------------------------------------
# Mixed emotions — concurrent intensities
# ---------------------------------------------------------------------


def test_concurrent_emotions_both_contribute():
    """Sad and curious simultaneously: sad's antenna gravity AND
    curious's antenna pull should both end up in the bus."""
    state = EmotionState()
    state.bump("sad", MAX_INTENSITY, t=0.0)
    state.bump("curious", MAX_INTENSITY, t=0.0)
    voice = EmotionVoice(state)
    bus = ForceBus(N_CHANNELS)
    # Use a t where curious's sin is nonzero.
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    # Sad's left-antenna Gravity rule (force = -3.0 at α=1) — looked
    # up via the spec rather than a separate constant.
    expected_g = next(
        g.force for g in EMOTION_SPECS["sad"].gravity_pulls
        if g.channel == CH_ANT_LEFT
    )
    assert bus.gravity_sum[CH_ANT_LEFT] == pytest.approx(expected_g, abs=0.01)
    # Curious also pulls left antenna to 0.15 with weight 0.3.
    # And it pulls head.yaw with weight 0.5.
    target, weight = bus.weighted_target(CH_HEAD_YAW)
    assert weight > 0


# ---------------------------------------------------------------------
# SurprisedImpulseVoice
# ---------------------------------------------------------------------


def test_surprised_impulse_fires_once_then_dies():
    """First contribute() emits impulses; second contribute() is skipped
    by is_alive()."""
    voice = SurprisedImpulseVoice(intensity=MAX_INTENSITY, t_start=0.0)
    assert voice.is_alive(t=0.0)

    bus_first = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus_first, my_factor=1.0)
    # v3: halved from v2's ±10 — the fast snap drove the motors near their
    # rate limit, loud enough to trigger barge-in (motor noise in the mic).
    # Half the kick velocity = ~half the motor speed (~twice as long to
    # throw); the held surprised pose still makes it read. α=1, eff=1.
    assert bus_first.impulse_sum[CH_ANT_LEFT] == pytest.approx(+5.0)
    assert bus_first.impulse_sum[CH_ANT_RIGHT] == pytest.approx(-5.0)
    assert bus_first.impulse_sum[CH_HEAD_TZ] == pytest.approx(+0.3)
    # Head-back pitch jerk (-pitch = head up = "OH!" reaction).
    assert bus_first.impulse_sum[CH_HEAD_PITCH] == pytest.approx(-1.5)

    # Now voice should be dead — manager would prune it next tick.
    assert not voice.is_alive(t=DT)


def test_surprised_impulse_scales_with_intensity():
    """A smaller bump produces a smaller impulse."""
    voice = SurprisedImpulseVoice(intensity=MAX_INTENSITY * 0.5, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    # α = 0.5, eff = 0.5; v3 base is ±5 so half is ±2.5.
    assert bus.impulse_sum[CH_ANT_LEFT] == pytest.approx(+2.5)


def test_surprised_impulse_suppressed_dies_without_firing():
    """If my_factor=0 (e.g. ParkVoice suppressing), no impulse — but the
    voice still dies so it doesn't linger."""
    voice = SurprisedImpulseVoice(intensity=MAX_INTENSITY, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.0)
    assert bus.impulse_sum[CH_ANT_LEFT] == 0.0
    assert not voice.is_alive(t=DT)


def test_surprised_impulse_kicks_antennas_visibly():
    """End-to-end: register a SurprisedImpulseVoice, run a few ticks,
    confirm the antennas moved away from rest before settling back."""
    channels = build_default_channels()
    voice = SurprisedImpulseVoice(intensity=MAX_INTENSITY, t_start=0.0)
    history = []
    t = 0.0
    for _ in range(100):
        step(channels, [voice], t, DT)
        history.append((channels[CH_ANT_LEFT].p, channels[CH_ANT_RIGHT].p))
        t += DT
    max_left = max(row[0] for row in history)
    min_right = min(row[1] for row in history)
    # Initial kick was +5 rad/s on left, -5 rad/s on right.
    assert max_left > 0.5, f"Left antenna should have visibly lifted: max={max_left}"
    assert min_right < -0.5, f"Right antenna should have visibly dropped: min={min_right}"


# ---------------------------------------------------------------------
# ConfusedShakeVoice
# ---------------------------------------------------------------------


def test_confused_shake_oscillates_yaw_then_dies():
    """The shake drives head.yaw back and forth, then the voice dies
    after its fixed duration — a finite burst, no half-life tail."""
    voice = ConfusedShakeVoice(intensity=MAX_INTENSITY, t_start=0.0)

    def yaw_target_at(t: float) -> float:
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
        return bus.weighted_target(CH_HEAD_YAW)[0]

    # A quarter-period in, the yaw target is at +peak; a half-period
    # later it is at -peak. Opposite signs = a real left-right shake.
    quarter = 0.25 / voice.YAW_FREQ_HZ
    assert yaw_target_at(quarter) > 0.5
    assert yaw_target_at(quarter + 0.5 / voice.YAW_FREQ_HZ) < -0.5

    # Finite: alive mid-burst, dead once TOTAL_S has elapsed.
    assert voice.is_alive(t=voice.TOTAL_S * 0.5)
    assert not voice.is_alive(t=voice.TOTAL_S + DT)


def test_confused_shake_starts_centered_and_ends_silent():
    """Phased off t_start: the yaw target is 0 at the very start (the
    head is grabbed at center, never mid-swing), and once TOTAL_S has
    elapsed the voice contributes nothing at all."""
    voice = ConfusedShakeVoice(intensity=MAX_INTENSITY, t_start=0.0)

    bus_start = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus_start, my_factor=1.0)
    yaw_target, yaw_weight = bus_start.weighted_target(CH_HEAD_YAW)
    assert yaw_target == pytest.approx(0.0)   # centered — no lurch
    assert yaw_weight > 0.0                   # but already under authority

    bus_end = ForceBus(N_CHANNELS)
    voice.contribute(t=voice.TOTAL_S + DT, dt=DT, bus=bus_end, my_factor=1.0)
    assert bus_end.weighted_target(CH_HEAD_YAW)[1] == 0.0


def test_confused_shake_wags_antennas_and_rolls_head():
    """The bewildered character is kept: antennas wag in opposition and
    the head rolls alongside the yaw shake."""
    voice = ConfusedShakeVoice(intensity=MAX_INTENSITY, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    # Antenna quarter-period → antenna sin at peak; well inside the
    # envelope's full-amplitude middle.
    voice.contribute(
        t=0.25 / voice.ANT_FREQ_HZ, dt=DT, bus=bus, my_factor=1.0,
    )
    left, lw = bus.weighted_target(CH_ANT_LEFT)
    right, rw = bus.weighted_target(CH_ANT_RIGHT)
    assert lw > 0 and rw > 0
    assert left * right < 0          # 180° out of phase
    assert bus.weighted_target(CH_HEAD_ROLL)[1] > 0


def test_confused_shake_scales_with_intensity():
    """A smaller bump produces a weaker shake — lower pull weight."""
    t = 0.25 / ConfusedShakeVoice.YAW_FREQ_HZ

    def yaw_weight(voice: ConfusedShakeVoice) -> float:
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
        return bus.weighted_target(CH_HEAD_YAW)[1]

    strong = yaw_weight(ConfusedShakeVoice(MAX_INTENSITY, t_start=0.0))
    weak = yaw_weight(ConfusedShakeVoice(MAX_INTENSITY * 0.5, t_start=0.0))
    assert weak == pytest.approx(strong * 0.5)
