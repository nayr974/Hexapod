"""Tests for the Phase D voices: Listening, Processing, SpeechWobble."""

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
    build_default_channels,
)
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import (
    ListeningVoice,
    ProcessingVoice,
    SpeechWobbleVoice,
)


DT = 1.0 / TARGET_HZ


# ---------------------------------------------------------------------
# ListeningVoice
# ---------------------------------------------------------------------


def test_listening_voice_inactive_contributes_nothing():
    voice = ListeningVoice()
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_listening_voice_active_pulls_antennas():
    voice = ListeningVoice()
    voice.set_active(True, t=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    target_l, weight_l = bus.weighted_target(CH_ANT_LEFT)
    target_r, weight_r = bus.weighted_target(CH_ANT_RIGHT)
    assert target_l == pytest.approx(ListeningVoice.LEFT_TARGET)
    assert target_r == pytest.approx(ListeningVoice.RIGHT_TARGET)
    assert weight_l == pytest.approx(ListeningVoice.WEIGHT)
    assert weight_r == pytest.approx(ListeningVoice.WEIGHT)


def test_listening_voice_toggling_off_stops_contribution():
    voice = ListeningVoice()
    voice.set_active(True, t=0.0)
    voice.set_active(False, t=1.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=1.5, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_listening_voice_end_to_end_lifts_antennas():
    """Run the integrator with ListeningVoice active and watch antennas
    settle near the target pose.

    Steady-state math: voice target T with weight W + rest at 0 with
    weight r_w gives equilibrium at W*T / (W + r_w).
    """
    channels = build_default_channels()
    voice = ListeningVoice()
    voice.set_active(True, t=0.0)
    rest_weight = channels[CH_ANT_LEFT].rest_weight
    t = 0.0
    for _ in range(150):  # ~3.2 s
        step(channels, [voice], t, DT)
        t += DT
    expected_l = (ListeningVoice.WEIGHT * ListeningVoice.LEFT_TARGET) / (
        ListeningVoice.WEIGHT + rest_weight
    )
    expected_r = (ListeningVoice.WEIGHT * ListeningVoice.RIGHT_TARGET) / (
        ListeningVoice.WEIGHT + rest_weight
    )
    assert channels[CH_ANT_LEFT].p == pytest.approx(expected_l, abs=0.01)
    assert channels[CH_ANT_RIGHT].p == pytest.approx(expected_r, abs=0.01)


def test_listening_voice_my_factor_zero_silences():
    """Suppression to 0 means no contribution even when active."""
    voice = ListeningVoice()
    voice.set_active(True, t=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


# ---------------------------------------------------------------------
# ProcessingVoice
# ---------------------------------------------------------------------


def test_processing_voice_inactive_amplitude_zero():
    voice = ProcessingVoice()
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    # Amplitude starts at 0; no contribution.
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_processing_voice_envelope_ramps_up():
    """After set_active(True), amplitude should ramp from 0 to 1 over
    RAMP_UP_S seconds via _update_envelope."""
    voice = ProcessingVoice()
    voice.set_active(True, t=0.0)
    # Half-way through ramp.
    amp_mid = voice._update_envelope(t=ProcessingVoice.RAMP_UP_S * 0.5, dt=DT)
    assert amp_mid == pytest.approx(0.5, abs=0.01)
    # End of ramp.
    amp_full = voice._update_envelope(t=ProcessingVoice.RAMP_UP_S, dt=DT)
    assert amp_full == pytest.approx(1.0)
    # Stays at 1.0.
    amp_after = voice._update_envelope(t=ProcessingVoice.RAMP_UP_S + 1.0, dt=DT)
    assert amp_after == pytest.approx(1.0)


def test_processing_voice_envelope_decays_on_deactivate():
    """After set_active(False), amplitude decays at DECAY_RATE_PER_S."""
    voice = ProcessingVoice()
    voice.set_active(True, t=0.0)
    # Ramp to full.
    voice._update_envelope(t=1.0, dt=DT)
    assert voice._amplitude == pytest.approx(1.0)
    # Disable; tick forward with appropriate dt to decay.
    voice.set_active(False, t=1.0)
    # Half a second of decay at 2.0/s should give amplitude ≈ 0.
    voice._update_envelope(t=1.5, dt=0.5)
    assert voice._amplitude == pytest.approx(0.0)


def test_processing_voice_active_pulls_head_and_antennas():
    voice = ProcessingVoice()
    voice.set_active(True, t=0.0)
    # Tick a few times to ramp envelope to full.
    for sim_t in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]:
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=sim_t, dt=0.1, bus=bus, my_factor=1.0)
    # By t=0.6, envelope is at 1.0; assert pulls produced.
    assert voice._amplitude == pytest.approx(1.0)
    # Head yaw, pitch, tz and both antennas should all have nonzero weight.
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=1.0, dt=0.1, bus=bus, my_factor=1.0)
    for ch in (CH_HEAD_YAW, CH_HEAD_PITCH, CH_HEAD_TZ, CH_ANT_LEFT, CH_ANT_RIGHT):
        _, w = bus.weighted_target(ch)
        assert w > 0, f"channel {ch}: weight = {w}"


def test_processing_voice_yaw_target_oscillates():
    """The slow yaw drift should produce different targets at different times."""
    voice = ProcessingVoice()
    voice.set_active(True, t=0.0)
    # Pre-roll envelope to full.
    voice._update_envelope(t=1.0, dt=1.0)

    def yaw_target_at(t):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
        tgt, _ = bus.weighted_target(CH_HEAD_YAW)
        return tgt

    # Quarter period at YAW_FREQ=0.15 Hz is ~1.67 s.
    a = yaw_target_at(t=0.0)
    b = yaw_target_at(t=1.67)
    assert abs(a - b) > 0.05


def test_processing_voice_my_factor_zero_silences():
    voice = ProcessingVoice()
    voice.set_active(True, t=0.0)
    voice._update_envelope(t=1.0, dt=1.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


# ---------------------------------------------------------------------
# SpeechWobbleVoice
# ---------------------------------------------------------------------


def test_speech_wobble_silent_amplitude_contributes_nothing():
    voice = SpeechWobbleVoice()
    voice.update_amplitude(0.0, t=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_speech_wobble_below_threshold_contributes_nothing():
    voice = SpeechWobbleVoice()
    voice.update_amplitude(1e-5, t=0.0)  # below AMP_THRESHOLD=1e-4
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_speech_wobble_active_pulls_four_head_channels():
    voice = SpeechWobbleVoice()
    voice.update_amplitude(0.5, t=0.0)
    bus = ForceBus(N_CHANNELS)
    # Pick a t where sinusoids are nonzero.
    voice.contribute(t=0.3, dt=DT, bus=bus, my_factor=1.0)
    for ch in (CH_HEAD_TZ, CH_HEAD_ROLL, CH_HEAD_PITCH, CH_HEAD_YAW):
        _, w = bus.weighted_target(ch)
        assert w > 0, f"channel {ch} should have a wobble pull"
    # Antennas / body should be untouched.
    for ch in (CH_ANT_LEFT, CH_ANT_RIGHT):
        _, w = bus.weighted_target(ch)
        assert w == 0.0


def test_speech_wobble_amplitude_scales_weight_and_target():
    """Doubling amplitude doubles both target magnitude and weight."""
    voice_a = SpeechWobbleVoice()
    voice_a.update_amplitude(0.25, t=0.0)
    voice_b = SpeechWobbleVoice()
    voice_b.update_amplitude(0.5, t=0.0)

    # Use the same t. The sinusoid value is the same; only the
    # amplitude-scaled factors should differ.
    bus_a = ForceBus(N_CHANNELS)
    bus_b = ForceBus(N_CHANNELS)
    voice_a.contribute(t=0.1, dt=DT, bus=bus_a, my_factor=1.0)
    voice_b.contribute(t=0.1, dt=DT, bus=bus_b, my_factor=1.0)
    target_a, weight_a = bus_a.weighted_target(CH_HEAD_TZ)
    target_b, weight_b = bus_b.weighted_target(CH_HEAD_TZ)
    # Weight doubles linearly with amplitude.
    assert weight_b == pytest.approx(weight_a * 2.0)
    # Target also doubles (amp * scale * sin); the weighted_target average
    # is target (no other pulls).
    assert target_b == pytest.approx(target_a * 2.0)


def test_speech_wobble_oscillates_over_time():
    """At different t, target on head.tz should differ (it's a sine)."""
    voice = SpeechWobbleVoice()
    voice.update_amplitude(0.5, t=0.0)

    def z_target_at(t):
        bus = ForceBus(N_CHANNELS)
        voice.contribute(t=t, dt=DT, bus=bus, my_factor=1.0)
        target, _ = bus.weighted_target(CH_HEAD_TZ)
        return target

    # Z sinusoid at 8 rad/s ≈ 0.785 s period. Sample 1/4 period apart.
    a = z_target_at(0.0)
    b = z_target_at(0.2)  # ~quarter period
    assert abs(a - b) > 0.001  # observable change


def test_speech_wobble_my_factor_zero_silences():
    voice = SpeechWobbleVoice()
    voice.update_amplitude(1.0, t=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.3, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


# ---------------------------------------------------------------------
# Interaction: emotion + listening (the §5.8 / §6 acceptance criterion)
# ---------------------------------------------------------------------


def test_sad_emotion_and_listening_yield_partial_lift():
    """Reproduces the §12 acceptance criterion: under full sad, the
    listening voice's pull only partially lifts the antennas."""
    from body.motion.emotion import EmotionState, MAX_INTENSITY
    from body.motion.voices import EmotionVoice

    channels = build_default_channels()
    state = EmotionState()
    state.bump("sad", MAX_INTENSITY, t=0.0)
    voices = [EmotionVoice(state), ListeningVoice()]
    voices[1].set_active(True, t=0.0)

    t = 0.0
    for _ in range(600):  # ~12.8 s — past spring settling under sad mass.
        step(channels, voices, t, DT)
        t += DT

    # v5: sad dialed back from v4. With the real ListeningVoice
    # active (target ±0.7 outward, same direction as sad's droop
    # post-inversion), antennas settle around -2.19 (≈125°) — deep
    # droop, but visibly less than sad alone (~-2.82 / 161°).
    left = channels[CH_ANT_LEFT].p
    assert -2.5 < left < -1.8, (
        f"Sad + listening should sit in deep droop (~-2.2), got {left}"
    )
