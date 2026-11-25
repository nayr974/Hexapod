"""Tests for the MovementManager (Phase C).

These tests use a fake ReachyMini that records `set_target` calls
instead of touching real hardware. The manager's `_tick` method is
driven directly, which exercises the full command-drain → step →
pose-assemble → set_target path without spinning up the tick thread.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pytest

from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_HEAD_PITCH,
    CH_HEAD_YAW,
)
from body.motion.manager import MovementManager
from body.motion.voices import (
    BreathingVoice,
    ConfusedShakeVoice,
    EmotionVoice,
    AttentionVoice,
    LookVoice,
    NodVoice,
    ParkVoice,
    SurprisedImpulseVoice,
)


# ---------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------


@dataclass
class FakeRobot:
    """Records every set_target call. The real ReachyMini's set_target
    accepts (head: 4x4, antennas: (l, r), body_yaw) — we mirror the
    signature so the manager calls work without any branching."""

    calls: list[dict] = field(default_factory=list)
    raise_on_set: bool = False

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        if self.raise_on_set:
            raise RuntimeError("simulated SDK failure")
        self.calls.append({
            "head": head.copy() if isinstance(head, np.ndarray) else head,
            "antennas": antennas,
            "body_yaw": body_yaw,
        })


def make_manager(camera_worker: Any = None) -> tuple[MovementManager, FakeRobot]:
    """Construct a manager with a fake robot. Does NOT call .start()."""
    robot = FakeRobot()
    mgr = MovementManager(current_robot=robot, camera_worker=camera_worker)
    return mgr, robot


def run_ticks(mgr: MovementManager, n: int, dt: float = 1.0 / 47.0,
              t_start: float = 0.0) -> float:
    """Drive `n` ticks; returns the final `t`.

    `_issue_command` hands the committed pose to a sender thread
    (caveat 1) which the tests don't run — so after each tick we flush
    any committed pose inline, exercising the full pose-assemble →
    set_target path deterministically.
    """
    t = t_start
    for _ in range(n):
        mgr._tick(t, dt)
        pose = mgr._pending_pose
        mgr._pending_pose = None
        if pose is not None:
            mgr._send_pose(*pose)
        t += dt
    return t


# ---------------------------------------------------------------------
# Construction / initial state
# ---------------------------------------------------------------------


def test_manager_constructs_with_default_voices():
    """The always-on registry: every voice, and nothing else.

    RED BEFORE THE LIFT, FIXED ON IT (task 38 D.1, 2026-09-14). The test
    asserted `len(mgr.voices) == 6` and named six types, against a
    `_always_on` tuple that has held NINE since MoodVoice, MotionReaction-
    Voice and RestingVoice were added. Verified by reading `_always_on` in
    the unlifted source at RRRobot@487a4db: nine entries. The count was
    simply left behind, twice.

    Rewritten so it cannot be left behind a third time: the count is tied
    to `_always_on` rather than written out, and every type is named. A
    voice added to the registry and not to this list now fails; a voice
    added to both passes. The reason to name them at all is section 16
    item 6 of the rules -- the suppression lists (`ParkVoice.SUPPRESSED`,
    `RestingVoice.SUPPRESS_TARGETS`) are tuples of STRINGS, so "a new voice
    is exempt from both until someone remembers", and the registry is where
    a reader looks to remember.
    """
    mgr, _ = make_manager()
    from body.motion.voices import (
        ListeningVoice,
        ProcessingVoice,
        SpeechWobbleVoice,
        MoodVoice,
        MotionReactionVoice,
        RestingVoice,
    )
    expected = (
        BreathingVoice,
        EmotionVoice,
        AttentionVoice,
        ListeningVoice,
        ProcessingVoice,
        SpeechWobbleVoice,
        MoodVoice,
        MotionReactionVoice,
        RestingVoice,
    )
    for cls in expected:
        assert any(isinstance(v, cls) for v in mgr.voices), cls.__name__
    # Gated internally, not absent: Listening / Processing / Wobble /
    # MotionReaction / Resting sit in the registry and contribute nothing
    # until set_active, an amplitude, or their config flag says otherwise.
    assert len(mgr.voices) == len(mgr._always_on) == len(expected)


def test_manager_starts_at_neutral():
    mgr, _ = make_manager()
    for ch in mgr.channels:
        assert ch.p == 0.0
        assert ch.v == 0.0


def test_manager_get_commanded_head_yaw_starts_zero():
    mgr, _ = make_manager()
    assert mgr.get_commanded_head_yaw() == 0.0


def test_manager_is_idle_at_start():
    """Fresh manager has no transient voices, no emotion, no listening
    — but `last_activity_time` was just set in __init__, so it's NOT
    idle yet (idle_inactivity_delay = 0.3s)."""
    mgr, _ = make_manager()
    assert not mgr.is_idle()  # Just-activated.
    # Manually backdate activity to simulate 1 s of quiet.
    mgr._shared_last_activity = time.monotonic() - 1.0
    assert mgr.is_idle()


# ---------------------------------------------------------------------
# Command handling
# ---------------------------------------------------------------------


def test_queue_emotion_bumps_state():
    mgr, _ = make_manager()
    mgr.queue_emotion("happy", delta=0.5)
    run_ticks(mgr, n=1)
    assert mgr.emotion_state.intensities.get("happy") == pytest.approx(0.5)


def test_queue_emotion_surprised_also_registers_impulse_voice():
    mgr, _ = make_manager()
    mgr.queue_emotion("surprised", delta=1.0)
    run_ticks(mgr, n=1)
    assert mgr.emotion_state.intensities.get("surprised") == pytest.approx(1.0)
    # SurprisedImpulseVoice should have been registered. It fires on
    # tick 1 and marks itself dead, so after the tick it's still in the
    # list (alive during contribute) but gets pruned on next tick.
    # Run one more tick to confirm pruning.
    run_ticks(mgr, n=1, t_start=1.0 / 47.0)
    assert not any(isinstance(v, SurprisedImpulseVoice) for v in mgr.voices)


def test_queue_emotion_confused_registers_shake_voice():
    mgr, _ = make_manager()
    mgr.queue_emotion("confused", delta=1.0)
    run_ticks(mgr, n=1)
    assert mgr.emotion_state.intensities.get("confused") == pytest.approx(1.0)
    # ConfusedShakeVoice should be registered and still mid-burst.
    assert any(isinstance(v, ConfusedShakeVoice) for v in mgr.voices)
    # Re-bumping confused replaces the in-flight shake instead of
    # stacking a second one.
    mgr.queue_emotion("confused", delta=1.0)
    run_ticks(mgr, n=1, t_start=1.0 / 47.0)
    shakes = [v for v in mgr.voices if isinstance(v, ConfusedShakeVoice)]
    assert len(shakes) == 1


def test_queue_look_registers_look_voice():
    mgr, _ = make_manager()
    mgr.queue_look("left")
    run_ticks(mgr, n=1)
    assert any(isinstance(v, LookVoice) for v in mgr.voices)


def test_nod_acknowledge_registers_nod_voice():
    mgr, _ = make_manager()
    mgr.nod_acknowledge()
    run_ticks(mgr, n=1)
    assert any(isinstance(v, NodVoice) for v in mgr.voices)


def test_queue_park_registers_park_voice():
    """ParkVoice prunes itself when all channels are already at rest.
    Plant an offset so the voice has something to do across multiple ticks."""
    mgr, _ = make_manager()
    mgr.channels[CH_HEAD_YAW].p = 0.5  # off rest
    mgr.queue_park()
    run_ticks(mgr, n=1)
    assert any(isinstance(v, ParkVoice) for v in mgr.voices)


def test_queue_park_self_prunes_when_already_at_rest():
    """If channels are already at rest, ParkVoice should mark itself
    dead on its first is_alive check and get pruned same tick."""
    mgr, _ = make_manager()
    # All channels are at p=0, v=0 by default.
    mgr.queue_park()
    run_ticks(mgr, n=2)
    assert not any(isinstance(v, ParkVoice) for v in mgr.voices)


def test_set_listening_updates_state():
    mgr, _ = make_manager()
    mgr.set_listening(True)
    run_ticks(mgr, n=1)
    assert mgr._is_listening is True
    mgr.set_listening(False)
    run_ticks(mgr, n=1)
    assert mgr._is_listening is False


def test_set_processing_updates_state():
    mgr, _ = make_manager()
    mgr.set_processing(True)
    run_ticks(mgr, n=1)
    assert mgr._processing is True


def test_amplitude_source_feeds_wobble_voice():
    mgr, _ = make_manager()
    mgr.set_amplitude_source(lambda: 0.42)
    assert mgr._sample_amplitude() == pytest.approx(0.42)
    run_ticks(mgr, n=1)
    assert mgr._wobble_voice._amplitude == pytest.approx(0.42)


def test_clear_move_queue_drops_transients():
    mgr, _ = make_manager()
    mgr.queue_look("left")
    mgr.nod_acknowledge()
    run_ticks(mgr, n=1)
    assert any(isinstance(v, LookVoice) for v in mgr.voices)
    assert any(isinstance(v, NodVoice) for v in mgr.voices)
    mgr.clear_move_queue()
    run_ticks(mgr, n=1)
    # Always-alive voices remain.
    assert any(isinstance(v, BreathingVoice) for v in mgr.voices)
    assert any(isinstance(v, EmotionVoice) for v in mgr.voices)
    assert any(isinstance(v, AttentionVoice) for v in mgr.voices)
    # Transients gone.
    assert not any(isinstance(v, LookVoice) for v in mgr.voices)
    assert not any(isinstance(v, NodVoice) for v in mgr.voices)


def test_directed_turn_no_op_logged(caplog):
    """Phase C stub — should debug-log, not crash."""
    mgr, _ = make_manager()
    with caplog.at_level("DEBUG"):
        mgr.look_yaw_with_hold(yaw_deg=30.0)
        run_ticks(mgr, n=1)


# ---------------------------------------------------------------------
# Pose assembly + set_target
# ---------------------------------------------------------------------


def test_tick_calls_set_target():
    mgr, robot = make_manager()
    run_ticks(mgr, n=1)
    # First tick: channels are all at zero, so set_target should be
    # called with neutral pose. Dedup kicks in afterwards.
    assert len(robot.calls) == 1
    call = robot.calls[0]
    assert call["head"].shape == (4, 4)
    # RED BEFORE THE LIFT, FIXED ON IT (task 38 D.1, 2026-09-14). This read
    # `== (0.0, 0.0)` and got 3.1663686055166376e-05 -- verified identical,
    # to the last digit, against the unlifted source's own integrator and
    # BreathingVoice at RRRobot@487a4db, so it is not the lift.
    #
    # BreathingVoice is always alive and contributes from tick 1, so its
    # antenna sway has moved the channel 3.2e-05 rad (0.0018 degrees) by the
    # time the first pose is assembled. Exact zeros stopped being available
    # when the sway got its v2 amplitude, and an exactly-zero assertion on a
    # channel a live voice is pulling was never going to keep holding.
    # "Neutral" here means within a breath of neutral, and 1e-3 rad is
    # 0.06 degrees -- still far tighter than anything visible.
    assert call["antennas"] == pytest.approx((0.0, 0.0), abs=1e-3)
    assert call["body_yaw"] == 0.0


def test_dedup_skips_repeat_calls():
    """Channels held at neutral → only the first tick sends; later
    ticks are deduped."""
    mgr, robot = make_manager()
    run_ticks(mgr, n=10)
    # With BreathingVoice running, head.tz oscillates a tiny bit, so
    # we might see some sends. But far fewer than 10. Body 0.8.25 (brief
    # 629c): the first send ramps from the start pose's level head (sent pitch
    # 0) to the rest's +5 deg under the send limiter, which is one send more.
    assert len(robot.calls) <= 6, (
        f"Dedup should skip most identical sends; got {len(robot.calls)}"
    )


def test_look_left_moves_head_yaw_positive():
    """Drive a look-left and verify head.yaw drifted positive over time."""
    mgr, robot = make_manager()
    mgr.queue_look("left")
    # Run for ~0.5 s — well inside the LookVoice envelope.
    run_ticks(mgr, n=25)
    assert mgr.channels[CH_HEAD_YAW].p > 0.05, (
        f"head.yaw should have moved positive on look-left, "
        f"got {mgr.channels[CH_HEAD_YAW].p}"
    )


def test_nod_dips_pitch_then_recovers():
    """End-to-end nod through the manager — pitch dips and returns."""
    mgr, _ = make_manager()
    # Bump happy a tiny bit to provide background head.pitch weight via
    # EmotionVoice's chin-up pull. Without this, the nod is floppy as
    # the rest spring is too weak (see test_nod_voice_end_to_end_produces_pitch_dip).
    mgr.queue_emotion("happy", delta=0.5)
    mgr.nod_acknowledge()
    pitches = []
    t = 0.0
    dt = 1.0 / 47.0
    for _ in range(150):
        mgr._tick(t, dt)
        pitches.append(mgr.channels[CH_HEAD_PITCH].p)
        t += dt
    # Happy's chin-up sits at -0.55 (negative); the nod kicks pitch
    # positive (+pitch = head down) so the peak should be well above
    # that equilibrium. Use range as the test signal — any nod that
    # produces > 0.1 rad of pitch swing is a visible nod.
    assert max(pitches) - min(pitches) > 0.1, (
        f"Nod should produce a visible pitch swing, got "
        f"min={min(pitches):.3f} max={max(pitches):.3f}"
    )


def test_set_target_failure_doesnt_crash_loop():
    """If the SDK throws, the tick should log and continue."""
    mgr, robot = make_manager()
    robot.raise_on_set = True
    # Should not raise.
    run_ticks(mgr, n=3)


# ---------------------------------------------------------------------
# get_status / get_commanded_head_yaw
# ---------------------------------------------------------------------


def test_get_status_returns_expected_shape():
    mgr, _ = make_manager()
    status = mgr.get_status()
    assert "is_listening" in status
    assert "emotion" in status
    assert "voices" in status
    assert "channels" in status
    # Channel keys cover all 9.
    assert set(status["channels"].keys()) == {
        "head.tx", "head.ty", "head.tz",
        "head.roll", "head.pitch", "head.yaw",
        "body_yaw", "ant_left", "ant_right",
    }


def test_get_commanded_head_yaw_tracks_tick_output():
    """The shared getter should return the latest commanded head.yaw."""
    mgr, _ = make_manager()
    mgr.queue_look("left")
    run_ticks(mgr, n=25)
    yaw_from_getter = mgr.get_commanded_head_yaw()
    yaw_from_state = mgr.channels[CH_HEAD_YAW].p
    assert yaw_from_getter == pytest.approx(yaw_from_state)


# ---------------------------------------------------------------------
# Threading lifecycle (smoke test only — we don't want flaky tests)
# ---------------------------------------------------------------------


def test_start_and_stop_spins_and_terminates_thread():
    """A basic smoke test: start the manager, sleep briefly, stop. The
    tick thread should run and exit cleanly. ParkVoice's max duration
    is 5 s, so total wait is bounded."""
    mgr, robot = make_manager()
    mgr.start()
    try:
        # Let it tick a few times.
        time.sleep(0.2)
        # Confirm the loop actually ran.
        assert len(robot.calls) > 0
    finally:
        mgr.stop()
    # After stop, thread should be gone.
    assert mgr._thread is None
