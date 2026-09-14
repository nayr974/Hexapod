"""Tests for DirectedTurnVoice (Phase G) — ReSpeaker DoA turn gesture."""

from __future__ import annotations

import math

import pytest

from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_YAW,
    N_CHANNELS,
    build_default_channels,
)
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import DirectedTurnVoice


DT = 1.0 / TARGET_HZ


# ---------------------------------------------------------------------
# Envelope and lifecycle
# ---------------------------------------------------------------------


def test_envelope_phases():
    """Envelope: 0 → 1 over turn_duration → hold at 1 → smooth decay → 0."""
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    # Before start.
    assert voice._envelope(-0.01) == 0.0
    # Mid ramp-up.
    e_quarter = voice._envelope(0.1)
    assert 0.0 < e_quarter < 1.0
    # End of ramp.
    assert voice._envelope(0.4) == pytest.approx(1.0, abs=1e-6)
    # During hold.
    assert voice._envelope(0.8) == pytest.approx(1.0, abs=1e-6)
    # End of hold.
    end_of_hold = 0.4 + 1.0
    assert voice._envelope(end_of_hold) == pytest.approx(1.0, abs=1e-6)
    # Mid release.
    decay_t = end_of_hold + DirectedTurnVoice.RELEASE_DURATION_S * 0.5
    e_decay = voice._envelope(decay_t)
    assert 0.0 < e_decay < 1.0
    # After end.
    end = 0.4 + 1.0 + DirectedTurnVoice.RELEASE_DURATION_S
    assert voice._envelope(end + 0.01) == 0.0


def test_voice_dies_after_total_window():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    total = 0.4 + 1.0 + DirectedTurnVoice.RELEASE_DURATION_S
    assert voice.is_alive(total - 0.01)
    assert not voice.is_alive(total + 0.01)


# ---------------------------------------------------------------------
# Pull targets + body fraction
# ---------------------------------------------------------------------


def test_pulls_head_yaw_and_body_yaw():
    """At peak envelope, voice pulls head.yaw to target and body_yaw
    to target * BODY_FRACTION."""
    yaw = 0.7  # ~40°
    voice = DirectedTurnVoice(yaw=yaw, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    # During hold (envelope=1).
    voice.contribute(t=0.8, dt=DT, bus=bus, my_factor=1.0)

    head_target, head_weight = bus.weighted_target(CH_HEAD_YAW)
    body_target, body_weight = bus.weighted_target(CH_BODY_YAW)

    assert head_target == pytest.approx(yaw)
    assert head_weight == pytest.approx(DirectedTurnVoice.PEAK_WEIGHT)
    assert body_target == pytest.approx(yaw * DirectedTurnVoice.BODY_FRACTION)
    assert body_weight == pytest.approx(DirectedTurnVoice.PEAK_WEIGHT)


def test_pitch_pulls_head_pitch_when_set():
    """With a non-zero pitch (glance up when nobody's on-camera), the voice pulls head.pitch to the target
    at peak envelope, alongside yaw. -pitch = head UP on this hardware."""
    pitch = math.radians(-15.0)
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0, pitch=pitch)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.8, dt=DT, bus=bus, my_factor=1.0)   # during hold (envelope=1)

    pitch_target, pitch_weight = bus.weighted_target(CH_HEAD_PITCH)
    assert pitch_target == pytest.approx(pitch)
    assert pitch_weight == pytest.approx(DirectedTurnVoice.PEAK_WEIGHT)


def test_no_pitch_pull_by_default():
    """Default pitch=0 leaves head.pitch entirely to gaze/breathing — a plain level yaw turn (the path when
    someone IS present)."""
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.8, dt=DT, bus=bus, my_factor=1.0)

    _, pitch_weight = bus.weighted_target(CH_HEAD_PITCH)
    assert pitch_weight == 0.0                                # pitch untouched
    _, yaw_weight = bus.weighted_target(CH_HEAD_YAW)
    assert yaw_weight == pytest.approx(DirectedTurnVoice.PEAK_WEIGHT)   # yaw turn unaffected


def test_weight_scales_with_envelope():
    """Weight at half-envelope is half the peak weight."""
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    # Find a time where envelope is ~0.5 (use smoothstep math).
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.2, dt=DT, bus=bus, my_factor=1.0)
    _, weight = bus.weighted_target(CH_HEAD_YAW)
    # At t=0.2, elapsed/turn_duration = 0.5, smoothstep(0.5) = 0.5.
    assert weight == pytest.approx(0.5 * DirectedTurnVoice.PEAK_WEIGHT)


def test_no_contribution_before_start():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=1.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.5, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


def test_my_factor_zero_silences():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.8, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        _, w = bus.weighted_target(i)
        assert w == 0.0


# ---------------------------------------------------------------------
# Gaze suppression
# ---------------------------------------------------------------------


def test_suppresses_attention_voice_during_envelope():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    sup: dict[str, float] = {}
    voice.suppress(t=0.5, sup=sup)
    assert sup.get("AttentionVoice") == pytest.approx(DirectedTurnVoice.GAZE_SUPPRESSION)


def test_no_suppression_after_end():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=0.0)
    sup: dict[str, float] = {}
    voice.suppress(t=10.0, sup=sup)  # past end
    assert "AttentionVoice" not in sup


def test_no_suppression_before_start():
    voice = DirectedTurnVoice(yaw=0.5, turn_duration=0.4, hold_duration=1.0, t_start=1.0)
    sup: dict[str, float] = {}
    voice.suppress(t=0.5, sup=sup)
    assert "AttentionVoice" not in sup


# ---------------------------------------------------------------------
# End-to-end through the integrator
# ---------------------------------------------------------------------


def test_end_to_end_head_yaw_reaches_target():
    """Run the integrator with DirectedTurnVoice and a fake gaze. The
    high-weight pull + gaze suppression should drive head.yaw to the
    DoA target during the hold phase."""
    channels = build_default_channels()
    yaw_target = math.radians(30.0)  # 30° turn
    turn_voice = DirectedTurnVoice(
        yaw=yaw_target, turn_duration=0.4, hold_duration=1.0, t_start=0.0,
    )

    class FakeGaze:
        name = "AttentionVoice"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            # Pull head.yaw toward face (off in the opposite direction
            # from DoA) at typical AttentionVoice weight.
            bus.pull(CH_HEAD_YAW, target=-0.3, weight=1.5 * my_factor)
            bus.pull(CH_BODY_YAW, target=0.0, weight=1.5 * my_factor)

    voices = [turn_voice, FakeGaze()]
    t = 0.0
    for _ in range(50):  # ~1.06 s — through ramp + most of hold
        step(channels, voices, t, DT)
        t += DT

    # Head should be near the DoA target (gaze suppressed → wobble owns yaw).
    assert channels[CH_HEAD_YAW].p == pytest.approx(yaw_target, abs=0.05)
    # Body partway toward fractional target.
    expected_body = yaw_target * DirectedTurnVoice.BODY_FRACTION
    # Body channel is heavy (mass=2) so it lags more — wider tolerance.
    assert abs(channels[CH_BODY_YAW].p - expected_body) < 0.05


def test_after_release_gaze_takes_back_over():
    """After the voice's release phase, gaze should pull the head back
    toward the face target."""
    channels = build_default_channels()
    yaw_target = math.radians(30.0)
    gaze_target = -0.3
    turn_voice = DirectedTurnVoice(
        yaw=yaw_target, turn_duration=0.3, hold_duration=0.4, t_start=0.0,
    )

    class FakeGaze:
        name = "AttentionVoice"
        def is_alive(self, t): return True
        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_HEAD_YAW, target=gaze_target, weight=1.5 * my_factor)

    voices = [turn_voice, FakeGaze()]
    t = 0.0
    # Run well past the total turn duration (0.3 + 0.4 + 0.5 = 1.2s).
    for _ in range(150):
        step(channels, voices, t, DT)
        t += DT
    # Voice should be dead by now.
    assert not turn_voice.is_alive(t)
    # Head should be near the gaze target (gaze unsuppressed).
    assert channels[CH_HEAD_YAW].p == pytest.approx(gaze_target, abs=0.05)
