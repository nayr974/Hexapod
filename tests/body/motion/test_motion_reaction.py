"""Tests for MotionReactionVoice — the aesthetic 'interested watch' toward motion.

The voice reads `camera_worker.get_motion_reaction()` (a transient
`(yaw_offset_rad, pitch_offset_rad, intensity, ts)`). On a NEW event (`ts` changes) it adopts a
SUSTAINED gaze target = current head pose + the offset (closed loop), and an `interest` level that
decays over `release_s`. Each tick it PULLS head.yaw + head.pitch toward that target with weight ∝
interest. So this asserts on `bus.weighted_target(...)` (a position pull), and on the interest
envelope decaying once events stop. +yaw = left, +pitch = down.
"""

from __future__ import annotations

import pytest

from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_HEAD_PITCH,
    CH_HEAD_YAW,
    N_CHANNELS,
    build_default_channels,
)
from body.motion.integrator import TARGET_HZ, step
from body.motion.voices import MotionReactionVoice


DT = 1.0 / TARGET_HZ
WEIGHT = 2.5
RELEASE_S = 1.2


class FakeCamera:
    """Duck-typed camera_worker: get_motion_reaction() → (yaw, pitch, intensity, ts) or None."""

    def __init__(self, reaction):
        self.reaction = reaction

    def get_motion_reaction(self):
        return self.reaction


def _voice(reaction, *, weight=WEIGHT, release_s=RELEASE_S, gaze_duck=0.8, channels=None):
    return MotionReactionVoice(
        FakeCamera(reaction), weight=weight, release_s=release_s, gaze_duck=gaze_duck, channels=channels,
    )


# ---------------------------------------------------------------------
# Sustained pull toward the 2D motion target
# ---------------------------------------------------------------------


def test_pulls_toward_motion_in_2d():
    """A motion event makes the head pull toward (current pose + offset) on both axes, at ~full weight
    on the first tick (interest just refreshed)."""
    chans = build_default_channels()             # at rest (p≈0)
    voice = _voice((0.2, 0.15, 1.0, 1.0), channels=chans)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)

    yaw_t, yaw_w = bus.weighted_target(CH_HEAD_YAW)
    pitch_t, pitch_w = bus.weighted_target(CH_HEAD_PITCH)
    assert yaw_t == pytest.approx(0.2, abs=1e-6)      # cur 0 + offset 0.2 (left)
    assert pitch_t == pytest.approx(0.15, abs=1e-6)   # cur 0 + offset 0.15 (down)
    # interest = min(1, 0.4+1.0)=1.0, then one tick of decay → weight ≈ WEIGHT.
    assert yaw_w == pytest.approx(WEIGHT, rel=0.05)
    assert pitch_w == pytest.approx(WEIGHT, rel=0.05)


def test_target_is_closed_loop_on_current_pose():
    """The target is relative to where the head IS now, so it converges onto the moving thing as the
    head leans in (rather than overshooting from rest)."""
    chans = build_default_channels()
    chans[CH_HEAD_YAW].p = 0.3                    # head already turned part-way
    voice = _voice((0.1, 0.0, 1.0, 1.0), channels=chans)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    yaw_t, _ = bus.weighted_target(CH_HEAD_YAW)
    assert yaw_t == pytest.approx(0.4, abs=1e-6)      # 0.3 (current) + 0.1 (offset)


def test_small_motion_still_earns_a_gentle_look():
    """Interest floors at 0.3 per event — even a tiny motion (intensity≈0) gets a subtle held look,
    not nothing. (Weight ≈ WEIGHT*0.3 on the first tick.)"""
    chans = build_default_channels()
    voice = _voice((0.2, 0.0, 0.0, 1.0), channels=chans)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    _, yaw_w = bus.weighted_target(CH_HEAD_YAW)
    assert yaw_w == pytest.approx(WEIGHT * 0.3, rel=0.08)


# ---------------------------------------------------------------------
# Interest envelope: linger, then lapse
# ---------------------------------------------------------------------


def test_interest_lapses_after_motion_stops():
    """Once events stop arriving (same ts), interest decays over ~release_s and the pull fades to
    nothing — the head is freed for face-gaze to ease it back."""
    chans = build_default_channels()
    cam = FakeCamera((0.2, 0.0, 1.0, 1.0))
    voice = MotionReactionVoice(cam, weight=WEIGHT, release_s=RELEASE_S, channels=chans)

    # First tick fires; weight is high.
    bus0 = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus0, my_factor=1.0)
    assert bus0.weighted_target(CH_HEAD_YAW)[1] > 0.5

    # Keep ticking with the SAME stale event (no new ts) past the release window.
    n = int(RELEASE_S / DT) + 5
    last = ForceBus(N_CHANNELS)
    for _ in range(n):
        last = ForceBus(N_CHANNELS)
        voice.contribute(t=0.0, dt=DT, bus=last, my_factor=1.0)
    assert last.weighted_target(CH_HEAD_YAW)[1] == 0.0   # fully lapsed → no pull


def test_new_event_retargets():
    """A new event (changed ts) re-aims the held target — the 'following' path."""
    chans = build_default_channels()
    cam = FakeCamera((0.2, 0.0, 1.0, 1.0))
    voice = MotionReactionVoice(cam, weight=WEIGHT, release_s=RELEASE_S, channels=chans)
    bus1 = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus1, my_factor=1.0)
    assert bus1.weighted_target(CH_HEAD_YAW)[0] == pytest.approx(0.2, abs=1e-6)

    cam.reaction = (-0.1, 0.0, 1.0, 2.0)         # motion moved (new ts); channels still at rest
    bus2 = ForceBus(N_CHANNELS)
    voice.contribute(t=DT, dt=DT, bus=bus2, my_factor=1.0)
    assert bus2.weighted_target(CH_HEAD_YAW)[0] == pytest.approx(-0.1, abs=1e-6)


# ---------------------------------------------------------------------
# Gaze-duck suppression: so it LOOKS at the motion, not just leans
# ---------------------------------------------------------------------


def test_suppress_ducks_face_gaze_while_interested():
    """While interested, AttentionVoice (face-gaze) is ducked proportional to interest, so the head
    can actually orient to the motion instead of averaging back to the face."""
    chans = build_default_channels()
    voice = _voice((0.3, 0.0, 1.0, 1.0), channels=chans)
    voice.contribute(t=0.0, dt=DT, bus=ForceBus(N_CHANNELS), my_factor=1.0)   # interest → ~1.0
    sup: dict = {}
    voice.suppress(t=DT, sup=sup)
    assert sup["AttentionVoice"] == pytest.approx(1.0 - 0.8 * voice._interest, abs=1e-6)
    assert sup["AttentionVoice"] < 0.25     # gaze well ducked → head leaves the face to look


def test_suppress_is_noop_when_not_interested():
    """No motion / lapsed interest → no gaze duck (the robot just tracks the face normally)."""
    voice = _voice((0.3, 0.0, 1.0, 1.0), channels=build_default_channels())
    sup: dict = {}
    voice.suppress(t=0.0, sup=sup)          # never contributed → interest 0
    assert sup == {}


def test_gaze_duck_zero_means_lean_only():
    """gaze_duck=0 disables the duck (the old 'lean toward' behavior, gaze never yields)."""
    voice = _voice((0.3, 0.0, 1.0, 1.0), gaze_duck=0.0, channels=build_default_channels())
    voice.contribute(t=0.0, dt=DT, bus=ForceBus(N_CHANNELS), my_factor=1.0)
    sup: dict = {}
    voice.suppress(t=DT, sup=sup)
    assert sup == {}


# ---------------------------------------------------------------------
# End-to-end through the integrator: lean in, linger, return
# ---------------------------------------------------------------------


def test_end_to_end_leans_in_then_returns_to_face():
    """A single motion event leans the head toward the motion (winning over face-gaze for the hold);
    once interest lapses, gaze eases it back to the face."""
    channels = build_default_channels()
    face = 0.0

    class FakeGaze:
        name = "AttentionVoice"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_HEAD_YAW, target=face, weight=1.5 * my_factor)

    voice = MotionReactionVoice(
        FakeCamera((0.4, 0.0, 1.0, 1.0)),        # stable ts → re-targets once, then lingers
        weight=WEIGHT, release_s=RELEASE_S, channels=channels,
    )
    voices = [voice, FakeGaze()]

    t = 0.0
    for _ in range(12):                          # ~0.25 s — interest high, head leans toward motion
        step(channels, voices, t, DT)
        t += DT
    assert channels[CH_HEAD_YAW].p > 0.05        # leaned toward the motion (not a one-frame flinch)

    for _ in range(250):                         # long after interest lapses
        step(channels, voices, t, DT)
        t += DT
    assert channels[CH_HEAD_YAW].p == pytest.approx(face, abs=0.03)   # eased back to the face


# ---------------------------------------------------------------------
# Dormancy
# ---------------------------------------------------------------------


def test_none_reaction_no_pull():
    """Feature-off path (get_motion_reaction → None): no target is ever set → no pull."""
    voice = _voice(None, channels=build_default_channels())
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        assert bus.weighted_target(i)[1] == 0.0


def test_my_factor_zero_silences_and_clears_interest():
    chans = build_default_channels()
    voice = _voice((0.2, 0.2, 1.0, 1.0), channels=chans)
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=0.0)
    for i in range(N_CHANNELS):
        assert bus.weighted_target(i)[1] == 0.0
    assert voice._interest == 0.0


def test_none_camera_worker_no_crash():
    voice = MotionReactionVoice(None, weight=WEIGHT, release_s=RELEASE_S, channels=build_default_channels())
    bus = ForceBus(N_CHANNELS)
    voice.contribute(t=0.0, dt=DT, bus=bus, my_factor=1.0)
    for i in range(N_CHANNELS):
        assert bus.weighted_target(i)[1] == 0.0
