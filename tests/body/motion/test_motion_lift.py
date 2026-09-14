"""The lift's own tests: the three traps, the seam, and the health surface.

The 163 tests beside this file came with the code and test the physics. This
file tests the LIFT -- the edges that were rewritten, and the three failures
`docs/rules/body-motion.md` section 19 names as the ones most likely to
produce "a healthy-looking system doing nothing, with no error anywhere".

EVERY CHECK HERE IS SEEN TO FAIL. Each trap has a helper holding the
assertion, called twice: once on the shipped code, which must pass, and once
on the mistake it exists to catch, inside `pytest.raises(AssertionError)`.
That is CLAUDE.md's rule -- "a new assertion is run once against input that
must fail it, and the failure is in the results beside the pass" -- and here
the failing input is not a fixture but the WRONG IMPLEMENTATION, written out,
so the test file also records what the mistake looks like.
"""

from __future__ import annotations

import math

import pytest
from body.motion import attention
from body.motion import head as headmod
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_BODY_YAW,
    CH_HEAD_TZ,
    build_default_channels,
)
from body.motion.config import PREFIX, MotionConfig
from body.motion.emotion_specs import EMOTION_SPECS
from body.motion.health import MotionHealth, StallWatch
from body.motion.manager import (
    _SLOW_SEND_MS,
    _TICK_THREAD_RT_PRIORITY,
    AUDIO_RT_PRIORITY,
    MovementManager,
)

DT = 1.0 / 47.0


# =========================================================================
# Test doubles
# =========================================================================


class FakeClock:
    """A clock a test can move. `mono()` and nothing else, like the shell's."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def mono(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class RecordingSink:
    """A `RobotSink` that records, and can fail the way the SDK does."""

    def __init__(self, raises: BaseException | None = None) -> None:
        self.calls: list[dict] = []
        self.raises = raises

    def set_target(self, *, head=None, antennas=None, body_yaw=None) -> None:
        self.calls.append({"head": head, "antennas": antennas, "body_yaw": body_yaw})
        if self.raises is not None:
            raise self.raises


class RecordingFactory:
    """A pose factory that records HOW it was called, not just with what.

    Positional arguments are captured separately from keywords, because the
    difference between the two call shapes is the trap.
    """

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, *args, **kwargs):
        self.calls.append({"args": args, "kwargs": dict(kwargs)})
        return headmod.create_head_pose(
            x=kwargs.get("x", 0.0), y=kwargs.get("y", 0.0), z=kwargs.get("z", 0.0),
            roll=kwargs.get("roll", 0.0), pitch=kwargs.get("pitch", 0.0),
            yaw=kwargs.get("yaw", 0.0), degrees=False, mm=False,
        )


def make_manager(**kwargs):
    sink = RecordingSink()
    mgr = MovementManager(current_robot=sink, **kwargs)
    return mgr, sink


def drive(mgr, n, dt=DT, t_start=0.0):
    """`n` ticks, flushing the sender inline as the lifted harness does."""
    t = t_start
    for _ in range(n):
        mgr._tick(t, dt)
        pose = mgr._pending_pose
        mgr._pending_pose = None
        if pose is not None:
            mgr._send_pose(*pose)
        t += dt
    return t


# =========================================================================
# TRAP 1: the WAITING attention weight
# =========================================================================


def _assert_waiting_decay(weight_fn) -> None:
    """The rule: a LINEAR decay 1.0 -> 0.0 across `face_lost_delay`.

    Held in a helper so it can be run against the docstring's fixed 0.8,
    which must fail it. `docs/rules/body-motion.md` section 17: that 0.8
    step-down WAS the head ping-pong bug, and the comment advertising it sits
    three hundred lines above the comment describing its removal.
    """
    delay = attention.FACE_LOST_DELAY_S
    # Full weight the instant the face is lost: no step down at all.
    assert weight_fn(0.0, face_lost_delay_s=delay) == pytest.approx(1.0)
    # A single dropped frame at the attention loop's 25 Hz costs ~0.008 --
    # not 0.2, which is what the step-down cost and what was visible.
    one_frame = 1.0 / attention.ATTENTION_TICK_HZ
    assert weight_fn(one_frame, face_lost_delay_s=delay) == pytest.approx(0.992, abs=1e-3)
    # Linear, checked at three points rather than at one.
    for fraction in (0.25, 0.5, 0.75):
        assert weight_fn(fraction * delay, face_lost_delay_s=delay) == pytest.approx(
            1.0 - fraction
        )
    # Released at the end of the window, and never negative after it.
    assert weight_fn(delay, face_lost_delay_s=delay) == pytest.approx(0.0)
    assert weight_fn(delay * 3, face_lost_delay_s=delay) == pytest.approx(0.0)


def test_the_waiting_weight_decays_linearly_and_is_never_a_fixed_step() -> None:
    _assert_waiting_decay(attention.waiting_weight)


def test_the_waiting_weight_check_is_seen_to_fail_against_the_docstrings_0_8() -> None:
    """The failing input is the mistake itself, written out.

    `camera_worker.py:89`'s docstring says the WAITING weight is a fixed
    `0.8`. A port that implements the docstring reintroduces the head
    ping-pong bug, in the one place -- the head following a face -- where it
    is judged by eye. This is that port, and the rule refuses it.
    """

    def the_docstrings_version(elapsed_s, *, face_lost_delay_s=5.0):
        return 0.8 if elapsed_s < face_lost_delay_s else 0.0

    with pytest.raises(AssertionError):
        _assert_waiting_decay(the_docstrings_version)


def test_one_dropped_frame_costs_about_eight_thousandths_of_weight() -> None:
    """The number in the rules file, computed rather than quoted."""
    assert attention.cost_of_one_dropped_frame() == pytest.approx(0.008, abs=1e-4)
    # A one-second gap costs the whole of the old step-down, which is the
    # point: sustained absence SHOULD release the head.
    assert 1.0 - attention.waiting_weight(1.0) == pytest.approx(0.2)


def test_the_fixed_0_8_appears_nowhere_in_the_motion_package() -> None:
    """A grep, as a test, because the trap is a value someone re-types.

    Only `attention.py`'s explanation of why 0.8 is wrong may name it.
    """
    import pathlib

    pkg = pathlib.Path(headmod.__file__).parent
    offenders = []
    for path in sorted(pkg.rglob("*.py")):
        if path.name == "attention.py":
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "waiting" in line.lower() and "0.8" in line:
                offenders.append((path.name, lineno, line.strip()))
    assert offenders == [], offenders


# =========================================================================
# TRAP 2: `create_head_pose`'s two call shapes and their units
# =========================================================================


def _assert_tick_call_shape(call: dict) -> None:
    """The tick's form: all six keywords, both unit flags, nothing positional.

    Run against a call recorded the NEUTRAL site's way -- six positional
    zeros and `degrees=True` -- it must fail, which is the whole reason this
    is a helper. `docs/rules/body-motion.md` 19.6 item 3: copying that form
    into the tick is 57.3x on every rotation and 1000x on every translation,
    silent, and it reads as a tuning problem.
    """
    assert call["args"] == (), f"the pose factory was called positionally: {call['args']}"
    assert set(call["kwargs"]) == {
        "x", "y", "z", "roll", "pitch", "yaw", "degrees", "mm",
    }, call["kwargs"]
    assert call["kwargs"]["degrees"] is False, "rotations are RADIANS in this package"
    assert call["kwargs"]["mm"] is False, "translations are METRES in this package"


def test_the_pose_factory_is_called_with_both_unit_flags_every_tick() -> None:
    factory = RecordingFactory()
    mgr, _ = make_manager(head_pose_factory=factory)
    drive(mgr, n=30)
    assert len(factory.calls) >= 2  # the neutral pose, plus at least one tick
    for call in factory.calls:
        _assert_tick_call_shape(call)


def test_the_call_shape_check_is_seen_to_fail_against_the_neutral_sites_form() -> None:
    """`create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)`, recorded."""
    the_other_call_site = {"args": (0, 0, 0, 0, 0, 0), "kwargs": {"degrees": True}}
    with pytest.raises(AssertionError):
        _assert_tick_call_shape(the_other_call_site)


def test_the_neutral_pose_is_built_the_ticks_way_not_the_neutral_sites_way() -> None:
    """`manager.py:276` is where the wrong form lives in the source."""
    factory = RecordingFactory()
    MovementManager(current_robot=RecordingSink(), head_pose_factory=factory)
    assert len(factory.calls) == 1
    _assert_tick_call_shape(factory.calls[0])


def test_the_pose_factory_refuses_the_form_that_would_be_silently_wrong() -> None:
    """Mechanical, not a comment: the trap's call is a TypeError here.

    Keyword-only after the bare `*`, and no defaults on `degrees` or `mm`.
    A unit flag with a default is a unit flag someone forgets, and the
    forgetting is what is silent.
    """
    with pytest.raises(TypeError):
        headmod.create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)  # the other site
    with pytest.raises(TypeError):
        headmod.create_head_pose(x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0)
    with pytest.raises(TypeError):
        headmod.create_head_pose(
            x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False
        )


def test_the_unit_flags_are_not_cosmetic() -> None:
    """57.3x and 1000x, demonstrated rather than asserted in a comment."""
    radians = headmod.create_head_pose(
        x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=1.0, degrees=False, mm=False
    )
    degrees = headmod.create_head_pose(
        x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=1.0, degrees=True, mm=False
    )
    # yaw=1 rad turns the head 57.3x further than yaw=1 degree.
    assert radians[0][0] == pytest.approx(math.cos(1.0))
    assert degrees[0][0] == pytest.approx(math.cos(math.radians(1.0)))
    metres = headmod.create_head_pose(
        x=1.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=False
    )
    millimetres = headmod.create_head_pose(
        x=1.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=True
    )
    assert metres[0][3] == 1.0
    assert millimetres[0][3] == pytest.approx(0.001)


# =========================================================================
# TRAP 3: the quiet-tick short circuit, and why it is not hoisted
# =========================================================================


def _assert_phases_keep_advancing(mgr, ticks: int) -> None:
    """The rule: `step` runs on EVERY tick; only the pose build is gated.

    `BreathingVoice` integrates its phase inside `contribute`, so its phase
    is a direct readout of how many times `step` actually ran. Run against a
    manager that hoists the quiet check above `step`, this must fail -- and
    it fails by LATCHING, which is the thing worth seeing: the phase stops,
    so nothing moves, so the check stays true for ever.
    """
    before = mgr._breathing._z_phase
    drive(mgr, n=ticks)
    after = mgr._breathing._z_phase
    expected = 2.0 * math.pi * mgr._breathing.Z_FREQUENCY * DT * ticks
    assert after - before == pytest.approx(expected, rel=1e-9), (
        f"the integrator ran {(after - before) / (expected / ticks):.1f} times, "
        f"not {ticks}: `step` is being skipped on quiet ticks"
    )


def test_the_integrator_steps_on_every_tick_even_when_nothing_sends() -> None:
    mgr, sink = make_manager()
    # Settle first, so the window under test is genuinely a quiet one.
    drive(mgr, n=5)
    sends_before = len(sink.calls)
    _assert_phases_keep_advancing(mgr, ticks=40)
    # And the point of the optimisation still holds: most of those ticks
    # sent nothing at all.
    assert len(sink.calls) - sends_before < 40


def test_a_hoisted_quiet_check_latches_and_the_check_is_seen_to_fail() -> None:
    """The obvious optimisation, written out, and what it does.

    `docs/rules/body-motion.md` 19.6 item 1: moving the check above `step`
    saves more, and the name `_channels_quiet_since_last_send` invites it.
    It also latches: no step, no phase, no movement, so the check stays
    true. A 47 Hz tick, a diagnostic line still printing, and a frozen
    robot -- window 1's shape inside the motion system, with no fault
    counter that would find it, because the loop is genuinely healthy.
    """

    class HoistedManager(MovementManager):
        def _tick(self, current_time, dt):
            if self._channels_quiet_since_last_send():
                return  # the mistake
            super()._tick(current_time, dt)

    mgr = HoistedManager(current_robot=RecordingSink())
    sink = mgr.current_robot
    drive(mgr, n=5)
    with pytest.raises(AssertionError):
        _assert_phases_keep_advancing(mgr, ticks=40)

    # And the latch itself, named: after it engages, nothing ever moves
    # again and nothing is ever sent again, for any number of ticks.
    frozen = [ch.p for ch in mgr.channels]
    sends = len(sink.calls)
    drive(mgr, n=500)
    assert [ch.p for ch in mgr.channels] == frozen
    assert len(sink.calls) == sends
    # The tick loop is entirely healthy while this is true, which is why the
    # health surface cannot catch it and the structure has to.
    assert mgr.health.state() in ("unknown", "ok")


def test_the_quiet_check_still_skips_the_matrix_build() -> None:
    """The optimisation is carried, not just the guard against hoisting it."""
    factory = RecordingFactory()
    mgr, _ = make_manager(head_pose_factory=factory)
    drive(mgr, n=5)
    built_before = len(factory.calls)
    # Park everything and let it settle: a genuinely still robot.
    for ch in mgr.channels:
        ch.p = ch.v = 0.0
    mgr._breathing.set_rest_depth(1.0)  # antenna sway fades out at depth 1
    drive(mgr, n=40)
    assert len(factory.calls) - built_before < 40


# =========================================================================
# The health surface: the one addition beyond the lift
# =========================================================================


def test_a_failing_sink_is_counted_named_and_surfaced_not_swallowed() -> None:
    """The motion side of window 1: a healthy loop and nothing moving."""
    boom = ConnectionResetError(104, "Connection reset by peer")
    mgr = MovementManager(current_robot=RecordingSink(raises=boom))
    drive(mgr, n=60)

    detail = mgr.health.detail()
    # The rate is healthy. That is the trap, and it is visible here.
    assert detail["poses_committed"] > 0
    assert detail["sends_attempted"] == detail["poses_committed"]
    # And nothing landed.
    assert detail["sends_acknowledged"] == 0
    # Counted, with the exception's own words kept.
    assert detail["faults"] == detail["sends_attempted"]
    assert detail["last_fault"].startswith("set_target: ConnectionResetError: ")
    assert "Connection reset by peer" in detail["last_fault"]


def test_the_send_counts_are_the_pair_that_makes_the_failure_visible() -> None:
    """Attempted and acknowledged move together when the robot is well."""
    mgr, sink = make_manager()
    drive(mgr, n=60)
    detail = mgr.health.detail()
    assert detail["sends_attempted"] == detail["sends_acknowledged"] == len(sink.calls)
    assert detail["faults"] == 0
    assert detail["last_fault"] is None
    assert detail["ticks"] == 60


def test_the_swallowed_exception_does_not_break_the_tick() -> None:
    """Carried unchanged: no retry, and the loop survives.

    The reasoning is the source's own (`manager.py:863-867`) -- the
    integrator's next tick produces a fresh pose anyway. Only the silence
    was not carried.
    """
    mgr = MovementManager(current_robot=RecordingSink(raises=RuntimeError("no daemon")))
    drive(mgr, n=20)  # must not raise
    assert mgr.health.ticks == 20
    # No retry: one attempt per committed pose, never two.
    assert mgr.health.sends_attempted == mgr.health.poses_committed


def test_motion_state_is_unknown_before_anything_has_looked() -> None:
    """`ok` from a checker that could not run is the mistake the enum exists
    to prevent. A manager that has never been started has not looked."""
    mgr, _ = make_manager()
    assert mgr.health.state() == "unknown"


def test_a_tick_stall_is_reported_well_inside_ten_seconds() -> None:
    """Part D's requirement, with the bound asserted rather than reasoned.

    Driven against a fake clock so the test costs microseconds instead of
    two real seconds -- and so the BOUND is what is checked, not whatever
    the machine happened to do.
    """
    clock = FakeClock()
    health = MotionHealth(clock)
    watch = StallWatch(health, clock)
    health.note_start(clock.now)
    health.note_tick(clock.now)
    assert watch.check() == []
    assert health.state() == "ok"

    # Nothing ticks. Step the clock in the watch's own period and record the
    # first pass that reports it.
    reported_at = None
    for _ in range(40):
        clock.advance(watch.period_s)
        if watch.check():
            reported_at = clock.now
            break
    assert reported_at is not None, "a dead tick was never reported"
    delay = reported_at - health.last_tick_mono_s
    assert delay < 10.0, f"reported after {delay:.1f}s, which is too late"
    assert delay <= watch.stall_s + watch.period_s + 1e-9

    assert health.state() == "fault"
    assert health.fault_count == 1  # one fault per stall, not one per pass
    assert health.last_fault.line().startswith("tick: stalled: no tick for ")
    assert health.detail()["stalled"]["tick"] is True

    # One fault per stall: twenty more passes add nothing.
    for _ in range(20):
        clock.advance(watch.period_s)
        watch.check()
    assert health.fault_count == 1

    # And it recovers: the flag clears, the count does not.
    health.note_tick(clock.now)
    watch.check()
    assert health.state() == "ok"
    assert health.fault_count == 1


def test_a_send_path_stall_is_reported_well_inside_ten_seconds() -> None:
    """A pose committed and never acknowledged -- a sender parked in the SDK.

    This is the failure the fault counter alone cannot see: nothing raises,
    so nothing is counted, and `sends_attempted` stops climbing too. Only
    the outstanding commit says anything.
    """
    clock = FakeClock()
    health = MotionHealth(clock)
    watch = StallWatch(health, clock)
    health.note_start(clock.now)
    health.note_tick(clock.now)
    health.note_commit(clock.now)
    health.note_send_attempt(clock.now)  # entered the SDK and never came back
    assert watch.check() == []

    reported_at = None
    for _ in range(40):
        clock.advance(watch.period_s)
        health.note_tick(clock.now)  # the TICK is fine; that is the point
        if "send" in watch.check():
            reported_at = clock.now
            break
    assert reported_at is not None, "a parked send was never reported"
    delay = reported_at - health.last_commit_mono_s
    assert delay < 10.0, f"reported after {delay:.1f}s, which is too late"

    assert health.state() == "fault"
    assert health.detail()["stalled"] == {"tick": False, "send": True}
    assert "acknowledged 0" in health.last_fault.words

    # It recovers when a send lands.
    health.note_send_ack(clock.now, send_ms=1.0, slow_ms=_SLOW_SEND_MS)
    watch.check()
    assert health.state() == "ok"


def test_a_quiet_robot_nobody_asked_to_move_is_not_a_stalled_send() -> None:
    """The difference between "nothing to do" and "nothing got through"."""
    clock = FakeClock()
    health = MotionHealth(clock)
    watch = StallWatch(health, clock)
    health.note_start(clock.now)
    for _ in range(40):
        clock.advance(watch.period_s)
        health.note_tick(clock.now)
        assert watch.check() == []
    assert health.state() == "ok"


def test_the_throughput_window_is_closed_by_the_watch_not_by_the_tick() -> None:
    """0.0 Hz is printable, which is the whole lesson of results 34.

    The old app's counter sits after the blocking pull, so the one line that
    would say `0.0 Hz` can never print. A window closed by the thread being
    measured has exactly that defect. Closed from the watch, a tick thread
    that died still reports its rate as zero.
    """
    clock = FakeClock()
    health = MotionHealth(clock)
    watch = StallWatch(health, clock)
    health.note_start(clock.now)
    # Six seconds of ticks with the watch looking on its own period, which
    # is how it runs: the window closes on the first pass past 5 s.
    for i in range(47 * 6):
        clock.advance(1.0 / 47.0)
        health.note_tick(clock.now)
        if i % 24 == 0:
            watch.check()
    assert health.detail()["tick_hz"] == pytest.approx(47.0, abs=1.0)

    # Now the tick thread dies. Nothing calls note_tick again.
    for _ in range(20):
        clock.advance(watch.period_s)
        watch.check()
    assert health.detail()["tick_hz"] == 0.0


def test_the_stall_watch_touches_nothing_that_can_block() -> None:
    """The instrument must survive the fault it watches for.

    `StallWatch.check` reads floats off `MotionHealth` and calls nothing
    else. Asserted by giving it a health object whose every OTHER method
    raises: if the watch reached for the manager, the sink, the condition
    variable or the clock of the thing it watches, this would raise.
    """
    clock = FakeClock()
    health = MotionHealth(clock)
    health.note_start(clock.now)
    health.note_tick(clock.now)

    class Exploding:
        def __getattr__(self, name):
            raise AssertionError(f"the stall watch called {name}()")

    # Everything the watch is allowed to touch, and nothing else.
    allowed = {
        "started_mono_s": health.started_mono_s,
        "last_tick_mono_s": health.last_tick_mono_s,
        "last_commit_mono_s": None,
        "last_ack_mono_s": None,
        "grace_s": health.grace_s,
        "sends_attempted": 0,
        "sends_acknowledged": 0,
        "close_windows": health.close_windows,
        "note_stalled": health.note_stalled,
        "note_fault": health.note_fault,
    }
    stub = Exploding()
    for key, value in allowed.items():
        object.__setattr__(stub, key, value)
    clock.advance(60.0)
    watch = StallWatch(health, clock)
    watch.health = stub
    assert watch.check() == ["tick"]


# =========================================================================
# The real-time priority split (rules section 14)
# =========================================================================


def test_audio_outranks_motion() -> None:
    """The ORDERING is the rule; the numbers matter only as a relation.

    "A dropped motion tick is absorbed by the DT_MAX clamp and shows as a
    hair of jitter; a dropped audio callback is speech that no longer
    exists." Spelled as an assertion so slice 3 cannot invert it by picking
    a number.
    """
    assert _TICK_THREAD_RT_PRIORITY < AUDIO_RT_PRIORITY
    assert (_TICK_THREAD_RT_PRIORITY, AUDIO_RT_PRIORITY) == (40, 50)


def test_the_realtime_outcome_is_on_the_health_surface_not_only_in_a_log() -> None:
    """Section 14's port note: "a body running without RT scheduling looks
    identical to one that got it" -- so it goes on the status frame.

    Not asserted: that the request SUCCEEDS. gx10-1 has no CAP_SYS_NICE and
    the robot may or may not; what is asserted is that whichever happened is
    named in words a reader can act on.
    """
    mgr, _ = make_manager()
    assert mgr.health.detail().get("rt") is None  # nothing has tried yet
    mgr._note_rt("unavailable: PermissionError (run as root or grant CAP_SYS_NICE)")
    assert "CAP_SYS_NICE" in mgr.health.detail()["rt"]


def test_the_realtime_request_names_the_tick_threads_native_id_not_zero(monkeypatch) -> None:
    """Rules 19.4, checked by watching the call rather than by reading it.

    On Linux `sched_setscheduler(0, ...)` means the CALLING thread -- here,
    whoever called `start()`, not the tick thread -- so the obvious form
    silently promotes the wrong thread and leaves the integrator at default
    priority. The recorded `tid` must be the tick thread's own `native_id`.

    The sender thread is deliberately excluded ("it may wait on the daemon
    without competing with the integrator for a core", `manager.py:549-550`),
    so exactly one request is made.
    """
    import os

    calls: list[tuple] = []

    def fake_setscheduler(tid, policy, param):
        calls.append((tid, policy, param.sched_priority))

    monkeypatch.setattr(os, "sched_setscheduler", fake_setscheduler, raising=False)
    mgr, _ = make_manager()
    mgr.start()
    try:
        tick_tid = mgr._thread.native_id
        sender_tid = mgr._sender_thread.native_id
    finally:
        mgr.stop()

    assert len(calls) == 1, calls
    tid, _policy, priority = calls[0]
    assert tid == tick_tid
    assert tid != 0, "0 means the calling thread, which is not the tick thread"
    assert tid != sender_tid, "the sender thread is deliberately NOT real-time"
    assert priority == _TICK_THREAD_RT_PRIORITY
    assert mgr.health.detail()["rt"] == f"SCHED_RR {_TICK_THREAD_RT_PRIORITY}"


# =========================================================================
# The seam, the config, and the crib
# =========================================================================


def test_the_head_matrix_is_immutable_and_the_snapshot_is_separate() -> None:
    """Rules 19.4: the array handed to the sink is never reused, and the
    retained snapshot is a `.copy()`. Immutability makes it structural."""
    pose = headmod.create_head_pose(
        x=0.1, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=False
    )
    assert pose.shape == (4, 4)
    with pytest.raises(TypeError):
        pose[0][3] = 9.9  # a tuple row: nothing can write it
    assert headmod.snapshot_head(pose) is pose


def test_max_abs_diff_is_the_dedup_quantity_without_numpy() -> None:
    a = headmod.create_head_pose(
        x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=False
    )
    b = headmod.create_head_pose(
        x=0.002, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=False
    )
    assert headmod.max_abs_diff(a, a) == 0.0
    assert headmod.max_abs_diff(a, b) == pytest.approx(0.002)
    # And it works on plain nested sequences, which is what makes the seam
    # usable with whatever the SDK hands back.
    assert headmod.max_abs_diff([[0.0] * 4] * 4, [[0.0] * 4] * 4) == 0.0


def test_the_manager_works_with_a_numpy_matrix_from_an_sdk_shaped_factory() -> None:
    """The seam's other side: on the robot the factory is the SDK's.

    `numpy` is a TEST-only import here -- it is in gx10-1's `.venv` and in
    the robot's `apps_venv` (measured 2026-09-14: numpy 2.5.2) and it is in
    neither this package nor the wheel's dependencies. The point of the test
    is that the dedup, the snapshot and the tolerance arithmetic all work
    against an `ndarray` without the package importing one.
    """
    np = pytest.importorskip("numpy")

    def sdk_shaped_factory(*, x, y, z, roll, pitch, yaw, degrees, mm):
        assert degrees is False and mm is False
        pose = headmod.create_head_pose(
            x=x, y=y, z=z, roll=roll, pitch=pitch, yaw=yaw, degrees=degrees, mm=mm
        )
        return np.array(pose.tolist(), dtype=float)

    mgr, sink = make_manager(head_pose_factory=sdk_shaped_factory)
    mgr.queue_look("left")
    drive(mgr, n=30)
    assert len(sink.calls) > 1
    assert sink.calls[0]["head"].shape == (4, 4)
    # The retained snapshot is a real copy of an ndarray, not the same array.
    assert mgr._last_sent_head is not None
    head, _speed = mgr.get_touch_snapshot()
    assert head is not None
    assert all(sink.calls[-1]["head"] is not c["head"] for c in sink.calls[:-1])


def test_the_motion_config_reads_a_prefixed_key_through_pick() -> None:
    """The prefix, and the reader, both of which are the lift's decisions.

    Unprefixed would inherit the OLD app's `REST_*` out of the robot's own
    `.env`, which both apps share. Read through `pick` rather than
    `os.environ` because the daemon starts the app with its own environment
    -- window 1 of this slice lost a window to exactly that.
    """
    values = {PREFIX + "REST_PITCH_TARGET": "-0.20", PREFIX + "REST_ENABLED": "false"}
    cfg = MotionConfig.from_pick(values.get)
    assert cfg.rest_pitch_target == -0.20
    assert cfg.rest_enabled is False
    # The old app's unprefixed keys in the same file are NOT read.
    old_app = {"REST_PITCH_TARGET": "-0.99", "REST_ENABLED": "false"}
    assert MotionConfig.from_pick(old_app.get) == MotionConfig()


def test_the_live_rest_pitch_is_the_config_value_not_the_class_default() -> None:
    """Rules section 17: `RestingVoice.__init__`'s `-0.20` is not what runs.

    The manager has always passed the config, whose default is -0.55, and
    "the reason for -0.55 (keeping the door in frame) does not hold at
    -0.20". The class default is the number a porter would find by reading
    the signature.
    """
    mgr, _ = make_manager()
    assert mgr.motion_config.rest_pitch_target == -0.55
    assert mgr._resting_voice._pitch == -0.55


def test_a_malformed_config_value_falls_back_rather_than_raising() -> None:
    """A bad line in the robot's `.env` must not be why the robot has no app."""
    cfg = MotionConfig.from_pick({PREFIX + "REST_TZ_TARGET": "not-a-number"}.get)
    assert cfg.rest_tz_target == MotionConfig().rest_tz_target


def test_the_soft_limit_crib_matches_the_channels() -> None:
    """Rules section 17's worst row, closed.

    `emotion_specs.py`'s header lists the soft limits for whoever writes a
    new emotion, and it listed the PRE-RAISE body yaw (+-1.05 rad) and
    antennas (+-2.7). The live channels are +-1.6 and +-3.0. The crib is
    never executed, so only a test can keep it true.
    """
    import body.motion.emotion_specs as specs

    # Only the crib's own limit lines: the paragraph BELOW them explains
    # why the old numbers were wrong and necessarily names them.
    crib = specs.__doc__.split("CORRECTED ON THE LIFT")[0]
    channels = build_default_channels()
    for name, text in (
        ("body_yaw", "body_yaw:    ±1.6 rad  (~92°)"),
        ("ant", "ant_left/right: ±3.0 rad (~172°)"),
        ("head.tz", "head.tz:     ±0.03 m"),
    ):
        assert text in crib, f"the {name} crib line has drifted: {text!r}"
    # And the numbers in those lines are the channels' own.
    assert channels[CH_BODY_YAW].soft_hi == 1.6
    assert channels[CH_ANT_LEFT].soft_hi == 3.0
    assert channels[CH_HEAD_TZ].soft_hi == 0.03
    # The pre-raise values must not reappear anywhere in the crib.
    assert "1.05" not in crib and "±2.7" not in crib


def test_a_spec_target_past_a_soft_limit_is_clamped_and_not_refused() -> None:
    """Why the crib has to be right, found by writing the wrong test first.

    The first version of this test asserted that every emotion spec's target
    lies inside its channel's soft limit. It went red on `happy`, whose
    z-bob amplitude is 0.05 against a head.tz soft limit of 0.03 -- and that
    is legal and deliberate: a spec target is a spring PULL, not a commanded
    position, and the integrator bounces the channel elastically off the
    soft limit ("the elastic bounce gives a small 'thud' feel that reads as
    natural rather than digital", `integrator.py`).

    So containment is NOT the rule, which makes the crib matter more rather
    than less: nothing refuses an over-limit target, so the only thing
    standing between an author and a silently clamped emotion is the
    accuracy of the number in the header. An author reading the pre-raise
    +-2.7 would have believed a droop was near the edge when the hardware
    takes it to 3.0, and nothing anywhere would have said otherwise.
    """
    channels = build_default_channels()
    bob = [r for r in EMOTION_SPECS["happy"].oscillating_pulls
           if r.channel == CH_HEAD_TZ]
    assert bob and abs(bob[0].amplitude) > channels[CH_HEAD_TZ].soft_hi
    # Driven to steady state, the channel sits AT the limit, not past it.
    mgr, _ = make_manager()
    mgr.queue_emotion("happy", delta=1.0)
    drive(mgr, n=200)
    assert abs(mgr.channels[CH_HEAD_TZ].p) <= channels[CH_HEAD_TZ].soft_hi + 1e-9



# =========================================================================
# The surface it rides on: `status`, contract 3.10
# =========================================================================


def test_motion_detail_is_absent_from_status_until_there_is_a_motion_system() -> None:
    """The shipped case, and the one every test on this box exercises.

    `BodyApp.motion` is `None` until D.2 / D.3 start a manager, so `motion`
    reports `unknown` and the key is not on the frame at all -- because
    `faults: 0` from a body with no motion system would read as "looked,
    found nothing wrong".
    """
    from body.shell import config as configmod
    from body.shell.link import StatusReporter

    health = {
        "app_version": "0.2.1", "uptime_s": 12.5, "brain_reachable": False,
        "camera": "unknown", "audio": "unknown", "motion": "unknown",
        "reconnects": 0,
    }
    reporter = StatusReporter(
        configmod.Config(status_period_s=5.0, tick_s=0.01), lambda: dict(health),
        lambda frame: False,
    )
    frame = reporter.emit()
    assert frame["motion"] == "unknown"
    assert "motion_detail" not in frame


def test_a_frozen_robot_is_visible_on_the_status_frame_from_gx10_1() -> None:
    """End to end: a failing sink, through the manager, onto the frame.

    This is the whole point of the addition. Nothing here reads a log.
    """
    from body.shell import config as configmod
    from body.shell.link import StatusReporter

    clock = FakeClock()
    mgr = MovementManager(
        current_robot=RecordingSink(raises=ConnectionResetError(104, "reset by peer")),
        health=MotionHealth(clock),
    )
    mgr.health.note_start(clock.now)
    mgr.health.note_tick(clock.now)
    drive(mgr, n=40)

    health = {
        "app_version": "0.2.1", "uptime_s": 12.5, "brain_reachable": False,
        "camera": "unknown", "audio": "unknown",
        "motion": mgr.health.state(), "motion_detail": mgr.health.detail(),
        "reconnects": 0,
    }
    reporter = StatusReporter(
        configmod.Config(status_period_s=5.0, tick_s=0.01), lambda: dict(health),
        lambda frame: False,
    )
    frame = reporter.emit()
    detail = frame["motion_detail"]
    assert detail["sends_attempted"] > 0
    assert detail["sends_acknowledged"] == 0
    assert detail["faults"] == detail["sends_attempted"]
    assert "reset by peer" in detail["last_fault"]


def test_a_fault_storm_does_not_become_a_status_frame_storm() -> None:
    """The throttle: "has motion ever faulted" is a BOOLEAN on the change key.

    A dead robot daemon fails `set_target` on every commit -- up to 47 a
    second. With the COUNT on the key that would be 47 status frames a
    second, which is `presence.py`'s 624 MB stderr, on the wire.
    """
    from body.shell.link import StatusReporter

    base = {
        "app_version": "0.2.1", "uptime_s": 1.0, "brain_reachable": True,
        "camera": "ok", "audio": "unknown", "motion": "fault", "reconnects": 0,
    }
    first = StatusReporter._key(
        {**base, "motion_detail": {"faults": 1, "last_fault": "x",
                                   "sends_attempted": 1, "sends_acknowledged": 0}}
    )
    later = StatusReporter._key(
        {**base, "motion_detail": {"faults": 4212, "last_fault": "x",
                                   "sends_attempted": 4212, "sends_acknowledged": 0}}
    )
    assert first == later, "the count must not be on the change key"
    # But the FIRST fault is a change, so it arrives at once.
    clean = StatusReporter._key(
        {**base, "motion": "ok",
         "motion_detail": {"faults": 0, "last_fault": None,
                           "sends_attempted": 90, "sends_acknowledged": 90}}
    )
    assert clean != first


def test_the_real_health_object_validates_against_the_frozen_schema() -> None:
    """The producer's own output, not a hand-written example.

    The contract test validates a literal in that file. This one validates
    what `MotionHealth.detail()` actually emits, in both of its states, so a
    field added to the object without being added to the schema is caught
    here rather than by the brain refusing a frame on the robot.
    """
    import json
    import pathlib

    import jsonschema

    repo = pathlib.Path(__file__).resolve().parents[3]
    schema = json.loads(
        (repo / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text()
    )
    validator = jsonschema.Draft202012Validator(
        {**schema["$defs"]["motion_detail"], "$defs": schema["$defs"]}
    )

    clock = FakeClock()
    health = MotionHealth(clock)
    health.note_start(clock.now)
    # (a) a body that has started and never faulted.
    health.note_tick(clock.now)
    validator.validate(health.detail())
    assert health.detail()["last_fault"] is None

    # (b) a body in the failure this object exists for.
    health.note_commit(clock.now)
    health.note_send_attempt(clock.now)
    health.note_fault("set_target", "ConnectionResetError: reset by peer")
    health.note_rt("SCHED_RR 40")
    StallWatch(health, clock).check(clock.advance(30.0))
    detail = health.detail()
    validator.validate(detail)
    assert detail["stalled"]["send"] is True

    # Seen to fail: a key the schema does not allow the values it allows.
    with pytest.raises(jsonschema.ValidationError):
        validator.validate({**detail, "sends_attempted": -1})
    with pytest.raises(jsonschema.ValidationError):
        validator.validate({k: v for k, v in detail.items() if k != "sends_acknowledged"})
