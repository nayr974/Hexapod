"""Task 38 window 5: the LED eyes, lifted, wired, and fail-soft on this box.

WHAT THIS FILE HAS TO PROVE, AND WHY EACH ONE IS HERE

  1. THE EYES ARE NOT BLACK. Window 4's judgement was of a robot whose eyes
     were black, and window 5 asks how NATURAL the head looks. The old
     module's `start()` deliberately leaves the eyes dark and waits for a
     `wake()` that this shell -- which has no audio and no greeting -- has no
     caller for. A lift that kept that shape would have reproduced the exact
     state window 5 exists to remove, by the exact route (a behaviour whose
     caller does not exist here) that CLAUDE.md names twice. So the first
     test drives a started controller with NOBODY calling anything and
     asserts it ends lit.
  2. FAIL-SOFT, ALL FOUR CASES, SEEN. No pyserial, no board, a board that
     vanishes mid-run, a write that raises. The shell must survive each with
     its link, its local surface and its motion tick untouched, and on gx10-1
     every test in this repo runs with no device at all.
  3. THE WIRING EXISTS. An eyes object nobody registered is the same fault as
     a writer with no reader: the emotion hook, the `rest` fan-out and the
     `/status` block are asserted against the assembled `BodyShell`.

NO SERIAL DEVICE IS OPENED ANYWHERE IN THIS FILE, and none could be: there is
no pyserial on gx10-1. Every test drives `EyesController` through its injected
`open_port`/`find_port`/`sleep` seam with a fake port that records the exact
bytes. What that CANNOT test is whether the firmware likes those bytes -- that
is the old app's evidence and is recorded as untested in `shell/eyes.py`.

SEEN TO FAIL. Each assertion below that could pass vacuously is run once
against input that must fail it, in the test named `..._is_seen_to_fail...`
beside it, rather than trusted because it is green.
"""

from __future__ import annotations

import logging
import threading
import time

import pytest
from body.motion.consumer import MotionFrames
from body.motion.emotion_specs import EMOTION_SPECS
from body.shell import config as configmod
from body.shell import eyes as eyesmod
from body.shell.app import BodyShell

TIMEOUT_S = 5.0


# ==========================================================================
# The fake port: the only thing in this file that pretends to be a device
# ==========================================================================


class FakePort:
    """A `serial.Serial` stand-in that records lines and can be broken.

    `write` is the whole surface the controller uses, plus
    `reset_input_buffer`/`readline` for the handshake and `close` for the
    stop. `fail_from` is how "the device vanished mid-run" is staged: every
    write after that many successes raises, exactly as an unplugged CDC-ACM
    port does.
    """

    def __init__(self, *, status_reply: bytes = b"TX>REACHY_MINI_EYES,1.2,abc,0001\n",
                 fail_from: int | None = None, error: Exception | None = None) -> None:
        self.lines: list[str] = []
        self.closed = False
        self.status_reply = status_reply
        self.fail_from = fail_from
        self.error = error or OSError("[Errno 5] Input/output error")
        self._writes = 0
        self._lock = threading.Lock()

    def write(self, payload: bytes) -> int:
        with self._lock:
            self._writes += 1
            if self.fail_from is not None and self._writes > self.fail_from:
                raise self.error
            self.lines.append(payload.decode("utf-8").rstrip("\n"))
            return len(payload)

    def reset_input_buffer(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.status_reply

    def close(self) -> None:
        self.closed = True

    def break_now(self) -> None:
        """The board is unplugged: every write from here raises."""
        with self._lock:
            self.fail_from = 0
            self._writes = 0

    def mend(self) -> None:
        with self._lock:
            self.fail_from = None

    # -- what the assertions read ------------------------------------------

    def snapshot(self) -> list[str]:
        with self._lock:
            return list(self.lines)

    def clear(self) -> None:
        with self._lock:
            self.lines.clear()

    def rgb_commands(self) -> list[str]:
        return [ln for ln in self.snapshot() if ln.startswith("RGB ")]

    def last_rgb(self) -> tuple[int, int, int] | None:
        rgbs = self.rgb_commands()
        if not rgbs:
            return None
        r, g, b = rgbs[-1].split()[1:]
        return (int(r), int(g), int(b))


def controller(fake: FakePort | None, *, found: str | None = "/dev/ttyACM0",
               open_error: Exception | None = None, **kwargs) -> eyesmod.EyesController:
    """An `EyesController` over a fake port and a no-op sleep.

    The no-op sleep is what makes the firmware pacing (a 3 s wake animation,
    0.3 s of settle, 0.25 s of blink) instantaneous here. It is injected and
    not patched, so the robot's controller is built with the real
    `time.sleep` and nothing in this file can change that.
    """

    def open_port(device: str, baud: int, timeout: float):
        if open_error is not None:
            raise open_error
        return fake

    return eyesmod.EyesController(
        open_port=open_port,
        find_port=lambda: found,
        sleep=kwargs.pop("sleep", lambda _s: None),
        **kwargs,
    )


def started(fake: FakePort | None, **kwargs) -> eyesmod.EyesController:
    """Start one and wait for the worker's verdict."""
    eyes = controller(fake, **kwargs)
    eyes.start()
    eyes.wait_ready(TIMEOUT_S)
    return eyes


def settle(eyes: eyesmod.EyesController, timeout_s: float = TIMEOUT_S) -> None:
    """Block until the worker has HANDLED everything queued before now.

    `EyesController.flush` and not a poll of the queue depth: an empty queue
    means the worker has taken the last item, not that it has finished
    writing it, and an assertion read across that difference passes or fails
    on timing rather than on behaviour.
    """
    assert eyes.flush(timeout_s), "the eyes worker never came back from the barrier"


# ==========================================================================
# 1. The eyes are not black, and nobody had to remember to say so
# ==========================================================================


def test_a_started_controller_ends_lit_with_no_caller_involved() -> None:
    """THE POINT OF WINDOW 5, asserted against the thing that failed.

    Nothing in this test calls `wake()`, `express()` or `set_idle()`. The old
    module's `start()` blanks the eyes and waits for a caller
    (`RRRobot eyes.py:160-166`); that caller is the greeting path in the old
    app's `main.py:1036`, and this shell has no audio and no greeting. So the
    controller queues its own wake, and what a person in front of the robot
    sees is the idle blue, not black.
    """
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    assert eyes.opened is True
    assert eyes.state() == "ok"
    assert port.last_rgb() == eyesmod.IDLE_RGB, port.snapshot()
    assert eyes.last_rgb == eyesmod.IDLE_RGB
    assert eyes.counts["wake"] == 1
    eyes.stop()


def test_the_lit_assertion_is_seen_to_fail_on_the_old_dark_until_told_shape() -> None:
    """SEEN TO FAIL: the same assertion, against the behaviour being replaced.

    `wake_on_start=False` IS the old module's shape -- start, blank, wait for
    a caller. Under it the last colour on the wire is `RGB 0 0 0` and the
    assertion above fails, which is what makes the assertion above mean
    something. That shape is kept (someone with a greeting to sync to wants
    it) and it is no longer the default.
    """
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    settle(eyes)
    assert port.last_rgb() == (0, 0, 0), "the old shape leaves the eyes black"
    assert eyes.counts["wake"] == 0
    with pytest.raises(AssertionError):
        assert port.last_rgb() == eyesmod.IDLE_RGB
    # ... and the caller who does exist still works.
    eyes.wake()
    settle(eyes)
    assert port.last_rgb() == eyesmod.IDLE_RGB
    eyes.stop()


def test_wake_is_one_shot_however_it_was_fired() -> None:
    """The controller woke itself, so an external `wake()` is a no-op."""
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    eyes.wake()
    eyes.wake()
    settle(eyes)
    assert eyes.counts["wake"] == 1
    eyes.stop()


# ==========================================================================
# 2. Fail-soft: all four cases, each seen
# ==========================================================================


def test_no_pyserial_disables_the_eyes_and_nothing_else(caplog) -> None:
    """Case 1, and THE gx10-1 CASE: `import serial` raises.

    This is what every box that is not the robot does, including the one this
    test runs on. The controller records the reason, logs once at WARNING,
    and every public method afterwards is a counter increment.
    """
    caplog.set_level(logging.WARNING)

    def no_pyserial() -> str:
        raise eyesmod.EyesUnavailable(
            "pyserial is not importable: No module named 'serial'"
        )

    eyes = eyesmod.EyesController(find_port=no_pyserial, sleep=lambda _s: None)
    eyes.start()
    eyes.wait_ready(TIMEOUT_S)
    assert eyes.opened is False
    assert eyes.state() == "disabled"
    assert "pyserial is not importable" in (eyes.error or "")
    assert any("eyes are disabled" in r.getMessage() for r in caplog.records)
    # Every public call still returns, and is counted rather than dropped.
    eyes.express("happy", 0.8)
    eyes.set_rest(0.5, False, None)
    eyes.set_idle()
    assert eyes.counts["ignored_not_running"] == 3
    assert eyes.counts["emotion"] == 0
    eyes.stop()          # must not raise with no thread and no port
    assert eyes.state() == "stopped"


def test_the_real_seam_functions_raise_on_this_box_and_are_caught() -> None:
    """The gx10-1 path through the ACTUAL module functions, not a stand-in.

    `open_serial` and `find_eyes_port` are the two functions that say
    `serial`. On this box both raise `EyesUnavailable`, which is the claim
    `SEAMS` makes about them and the reason the shell can import this module
    unconditionally.
    """
    try:
        import serial  # noqa: F401, PLC0415
    except ImportError:
        pass
    else:  # pragma: no cover -- would mean pyserial arrived on gx10-1
        pytest.skip("pyserial is installed here; this asserts the absent case")
    with pytest.raises(eyesmod.EyesUnavailable, match="pyserial is not importable"):
        eyesmod.open_serial("/dev/ttyACM0", 115200, 0.3)
    with pytest.raises(eyesmod.EyesUnavailable, match="list_ports is not importable"):
        eyesmod.find_eyes_port()


def test_no_board_on_any_port_is_a_different_reason_from_no_pyserial() -> None:
    """Case 2: pyserial is fine, there is simply no eyes board.

    Two facts, two messages. The old `_resolve_port` returned None for both
    (`RRRobot eyes.py:259-261`) so the log said "no device found" when the
    truth was "pyserial is broken" -- the same collapse `unknown` vs `ok`
    exists to prevent.
    """
    eyes = started(None, found=None)
    assert eyes.state() == "disabled"
    assert "no eyes board on any serial port" in (eyes.error or "")
    assert "2e8a:10fc" in (eyes.error or "").lower()
    assert "pyserial" not in (eyes.error or "")
    eyes.stop()


def test_a_port_that_will_not_open_names_the_device_and_the_reason() -> None:
    """Case 2b: the board is there and the app's user is not in `dialout`.

    A third message. Raised as `EyesUnavailable` by `open_serial` on the
    robot; raised here by an injected opener, which also exercises the
    worker's last line of defence -- an opener that raises something other
    than `EyesUnavailable` must still disable the eyes rather than kill a
    daemon thread with an unhandled exception.
    """
    eyes = started(None, open_error=PermissionError(13, "Permission denied"))
    assert eyes.state() == "disabled"
    assert eyes.opened is False
    assert "PermissionError" in (eyes.error or "")
    assert "Permission denied" in (eyes.error or "")
    eyes.stop()

    wrapped = eyesmod.EyesUnavailable(
        "could not open /dev/ttyACM0 at 115200 baud: "
        "PermissionError: [Errno 13] Permission denied"
    )
    eyes = started(None, open_error=wrapped)
    assert eyes.state() == "disabled"
    assert "/dev/ttyACM0" in (eyes.error or "")
    eyes.stop()


def test_a_device_that_vanishes_mid_run_becomes_a_fault_and_stays_running(caplog) -> None:
    """Case 3: the port opened, the board was unplugged, writes now raise.

    Nothing takes the process down; the controller keeps accepting work, the
    writes are counted, the FIRST failure is logged once and the rest are
    not, and `/status` says `fault` -- which is the fact a window needs, and
    is why this is a state and not just a log line.
    """
    caplog.set_level(logging.WARNING)
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    assert eyes.state() == "ok"
    before = eyes.writes

    # The board goes away. Every write from here raises.
    port.break_now()
    eyes.express("angry")
    settle(eyes)
    assert eyes.state() == "fault"
    assert eyes.write_errors > 0
    assert eyes.writes == before, "a raising write must not count as a write"
    assert "Input/output error" in (eyes.last_write_error or "")
    warnings = [r for r in caplog.records if "serial write failed" in r.getMessage()]
    assert len(warnings) == 1, "logged once, then only counted"

    # More emotions: still no exception anywhere, still one log line.
    for tag in ("happy", "sad", "curious"):
        eyes.express(tag)
    settle(eyes)
    assert eyes.state() == "fault"
    warnings = [r for r in caplog.records if "serial write failed" in r.getMessage()]
    assert len(warnings) == 1

    # And the recovery is not sticky: a device that comes back reads as `ok`.
    port.mend()
    eyes.express("focused")
    settle(eyes)
    assert eyes.state() == "ok", "a flag that can never return to ok is a fact about the past"
    eyes.stop()


def test_the_fault_state_is_seen_to_fail_on_a_port_that_works() -> None:
    """SEEN TO FAIL: the same read, against a device that never broke.

    Without this, `state() == "fault"` above could be true for a controller
    that had simply never written anything.
    """
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    eyes.express("angry")
    settle(eyes)
    with pytest.raises(AssertionError):
        assert eyes.state() == "fault"
    assert eyes.write_errors == 0
    assert eyes.last_write_error is None
    eyes.stop()


def test_a_write_that_raises_at_the_very_first_command_is_still_fail_soft() -> None:
    """Case 4, at its worst: the port opens and then every write raises.

    The handshake, the configure, the blank and the whole wake animation all
    fail. The worker must still reach its loop, the controller must still
    answer `snapshot()`, and `stop()` must still return.
    """
    port = FakePort(fail_from=0)
    eyes = started(port)
    settle(eyes)
    assert eyes.opened is True
    assert eyes.state() == "fault"
    assert eyes.writes == 0
    assert eyes.write_errors >= 1
    snap = eyes.snapshot()
    assert snap["state"] == "fault" and snap["device"] == "/dev/ttyACM0"
    eyes.stop()
    assert port.closed is True


def test_the_queue_is_bounded_and_the_overflow_is_counted() -> None:
    """A trap made impossible: a device that stopped draining is not a leak.

    The old module's queue was unbounded. Here the depth is `QUEUE_MAX`, the
    put never blocks, and what did not fit is a number on `/status` -- not a
    silent drop, which is the fault family the `sfx` counter exists for.
    """
    eyes = eyesmod.EyesController(sleep=lambda _s: None)
    eyes._accepting = True  # noqa: SLF001 -- no worker: nothing drains the queue
    for _ in range(eyesmod.QUEUE_MAX + 25):
        eyes.express("happy")
    assert eyes._q.qsize() == eyesmod.QUEUE_MAX  # noqa: SLF001
    assert eyes.counts["queue_full"] == 25
    assert eyes.counts["ignored_not_running"] == 0


def test_stop_returns_even_when_the_queue_is_too_full_to_take_the_sentinel() -> None:
    """The `_STOP` sentinel is the fast path, not the only one.

    Staged rather than argued: the worker is parked inside a firmware sleep,
    the queue is filled past `QUEUE_MAX` behind it, and `stop()`'s
    `put_nowait(_STOP)` therefore raises `Full`. The worker still leaves,
    because the loop re-reads `_accepting` every time round and its wait is
    capped at `POLL_S`. Without that cap this test would hang on a queue with
    64 items and no sentinel at the end of it.
    """
    parked = threading.Event()
    release = threading.Event()

    def parking_sleep(_s: float) -> None:
        if not parked.is_set():
            parked.set()
            release.wait(TIMEOUT_S)

    port = FakePort()
    eyes = controller(port, sleep=parking_sleep)
    eyes.start()
    assert parked.wait(TIMEOUT_S), "the worker never reached a firmware sleep"

    for _ in range(eyesmod.QUEUE_MAX * 2):
        eyes.express("happy")
    assert eyes.counts["queue_full"] > 0, "the queue was not actually full"

    stopped = threading.Event()
    threading.Thread(target=lambda: (eyes.stop(), stopped.set()), daemon=True).start()
    time.sleep(0.05)               # let stop() try the sentinel and fail
    release.set()
    assert stopped.wait(TIMEOUT_S), "stop() did not return"
    assert eyes._thread is None  # noqa: SLF001
    assert port.closed is True


def test_the_loops_wait_is_capped_so_a_stop_needs_no_sentinel() -> None:
    """The other half of the test above, exercised in the loop itself.

    `_accepting = False` is the first thing `stop()` does. With an uncapped
    `queue.get(timeout=None)` an idle worker would sit there until something
    was put on the queue; with the cap it notices within `POLL_S`.
    """
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    thread = eyes._thread  # noqa: SLF001
    assert thread is not None and thread.is_alive()
    eyes._accepting = False  # noqa: SLF001 -- exactly what `stop()` does first
    thread.join(timeout=eyesmod.POLL_S * 4)
    assert not thread.is_alive(), "the loop is waiting for a sentinel that may never come"
    eyes.stop()


def test_stop_blanks_the_eyes_and_closes_the_port() -> None:
    """"The robot's stopped state should be dark" (`RRRobot eyes.py:178-182`)."""
    port = FakePort()
    eyes = started(port)
    settle(eyes)
    eyes.stop()
    assert port.last_rgb() == (0, 0, 0)
    assert port.closed is True
    assert eyes.state() == "stopped"
    eyes.stop()  # idempotent, like `BodyShell.stop`


# ==========================================================================
# The behaviour: what the firmware is actually told
# ==========================================================================


def test_an_emotion_sets_its_colour_with_the_fade_in_tau() -> None:
    """Small tau then the colour -- the fade is the firmware's, not a stream.

    There is no tick to add and no frames to send: the board eases toward the
    last commanded colour with `COLOR_TAU` (`RRRobot eyes.py:21-26`). So the
    whole of an emotion on the wire is two lines.
    """
    port = FakePort(status_reply=b"")
    eyes = started(port, wake_on_start=False, fade_in_s=0.6)
    settle(eyes)
    port.clear()
    eyes.express("angry", 0.8)
    settle(eyes)
    assert port.snapshot() == ["CFG COLOR_TAU 0.2", "RGB 255 0 0"]
    assert eyes.last_emotion == "angry"
    assert eyes.counts["emotion"] == 1
    eyes.stop()


def test_an_unknown_emotion_leaves_the_eyes_alone_and_is_counted() -> None:
    """Should be unreachable -- and "should be unreachable" is how the last
    three silent drops were described, so it is counted."""
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    settle(eyes)
    port.clear()
    eyes.express("smug")
    settle(eyes)
    assert port.snapshot() == []
    assert eyes.counts["unknown_emotion"] == 1
    assert eyes.counts["emotion"] == 0
    eyes.stop()


def test_every_tag_the_wire_allows_has_a_colour() -> None:
    """The reason the test above should never fire.

    `EMOTION_RGB`'s keys are asserted against `EMOTION_SPECS`' keys, which is
    what `motion/consumer.py:EMOTION_TAGS` is built from and therefore what
    contract 4.12's `emotion.tag` enum is. A tag the brain may send and the
    eyes have no colour for would be a silent no-op on the robot's face.
    """
    assert set(eyesmod.EMOTION_RGB) == set(EMOTION_SPECS), {
        "no colour": sorted(set(EMOTION_SPECS) - set(eyesmod.EMOTION_RGB)),
        "no spec": sorted(set(eyesmod.EMOTION_RGB) - set(EMOTION_SPECS)),
    }


def test_rest_dims_the_eyes_and_resting_puts_them_out() -> None:
    """The doze, carried whole from `RRRobot eyes.py:337-349`."""
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    settle(eyes)

    port.clear()
    eyes.set_rest(0.5, False, None)
    settle(eyes)
    assert port.last_rgb() == (0, 39, 102), "idle scaled by 1 - 0.8*depth"

    port.clear()
    eyes.set_rest(1.0, True, None)
    settle(eyes)
    assert port.last_rgb() == (0, 0, 0), "resting is off, not dim"

    port.clear()
    eyes.set_rest(1.0, True, "stir")
    settle(eyes)
    assert port.last_rgb() == (0, 22, 59), "an ember through the dark"

    port.clear()
    eyes.set_rest(1.0, True, "surface")
    settle(eyes)
    assert port.last_rgb() == (0, 19, 51), "a low glow while the IV deliberates"

    port.clear()
    eyes.set_rest(0.0, False, "wake")
    settle(eyes)
    assert port.last_rgb() == eyesmod.IDLE_RGB
    eyes.stop()


def test_a_rest_depth_that_is_not_a_number_fails_awake() -> None:
    """Matching `frames.apply` and `consumer._on_rest`: awake, never dark."""
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    eyes.set_rest("deep", False, None)
    settle(eyes)
    assert eyes.snapshot()["rest"]["depth"] == 0.0
    assert port.last_rgb() == eyesmod.IDLE_RGB
    eyes.stop()


def test_a_malformed_idle_colour_falls_back_rather_than_raising() -> None:
    """A bad value in the robot's `.env` must not be why the robot has no eyes."""
    assert eyesmod.parse_rgb("12,34,56") == (12, 34, 56)
    assert eyesmod.parse_rgb(" 12 , 34 , 56 ") == (12, 34, 56)
    assert eyesmod.parse_rgb((1, 2, 3)) == (1, 2, 3)
    for bad in ("blue", "1,2", "1,2,3,4", "", None, 7, ("a", "b", "c")):
        assert eyesmod.parse_rgb(bad) == eyesmod.IDLE_RGB, bad


# ==========================================================================
# 3. The wiring: an observer nobody registered is a writer with no reader
# ==========================================================================


def shell(*, eyes=True, motion=True, sink=None, **cfg_kwargs) -> BodyShell:
    cfg = configmod.Config(
        brain_url="", motion_enabled=motion, eyes_enabled=eyes, tick_s=0.01,
        **cfg_kwargs
    )
    return BodyShell(cfg, robot_sink=sink, install_logging=False)


class Sink:
    def set_target(self, *, head, antennas, body_yaw) -> None:
        pass


def test_the_eyes_are_on_by_default_and_the_switch_reads_through_pick() -> None:
    """The one switch in this shell that defaults ON, and its kill switch.

    `BODY_EYES=0` must be settable from the ROBOT's `.env`, which is window
    1's lost hour: a `BODY_*` key read only from `os.environ` cannot be set
    on the robot at all, because the daemon starts the app with its own
    environment (results 38 C.3).
    """
    assert configmod.Config().eyes_enabled is True
    assert configmod.load({}, env_file="/nonexistent").eyes_enabled is True
    assert configmod.load({"BODY_EYES": "0"}, env_file="/nonexistent").eyes_enabled is False
    assert configmod.load({"BODY_EYES": "1"}, env_file="/nonexistent").eyes_enabled is True


def test_the_kill_switch_is_seen_to_work_through_the_env_file(tmp_path) -> None:
    """SEEN TO FAIL the other way: from the FILE, not the process environment.

    If `eyes_enabled` were read with `environ.get` this would still be True,
    which is exactly the bug that cost window 1 an hour.
    """
    env = tmp_path / "robot.env"
    env.write_text("BODY_EYES=0\n", encoding="utf-8")
    assert configmod.load({}, env_file=str(env)).eyes_enabled is False
    # and the process environment still wins over the file
    assert configmod.load({"BODY_EYES": "1"}, env_file=str(env)).eyes_enabled is True


def test_the_shell_builds_the_eyes_and_registers_them_on_the_emotion_hook() -> None:
    """The hook had NO WRITER in this package until this slice.

    `MovementManager.set_on_emotion`'s docstring says it is "used to mirror
    emotion bumps onto the LED eyes" and nothing called it -- a docstring
    naming a caller that did not exist, which is the family that cost the
    motion seam a window. This is that caller.
    """
    app = shell(sink=Sink())
    assert app.eyes is not None
    assert app.motion._on_emotion == app.eyes.express  # noqa: SLF001
    assert app.motion_frames.eyes is app.eyes


def test_an_emotion_frame_reaches_the_eyes_through_the_manager() -> None:
    """End to end from a wire frame, against the assembled shell.

    The frame goes through `MotionFrames._on_emotion` -> `queue_emotion` ->
    the manager's observer -> `express`. Nothing here starts a tick or a
    robot; what is asserted is that the bump arrives.
    """
    app = shell(sink=Sink())
    app.eyes._accepting = True  # noqa: SLF001 -- the controller is not started
    app.motion_frames.handle(
        {"type": "emotion", "tag": "curious", "intensity": 1.0,
         "ts": "2026-09-15T12:00:00.000Z"}
    )
    assert app.eyes._q.qsize() == 1  # noqa: SLF001
    assert app.eyes._q.get_nowait() == ("emotion", "curious")  # noqa: SLF001


def test_a_rest_frame_reaches_the_eyes_through_the_router() -> None:
    """`rest` has four consumers now and the eyes are the fourth."""
    calls: list[tuple] = []

    class FakeEyes:
        def set_rest(self, depth, resting, event=None):
            calls.append((depth, resting, event))

    router = MotionFrames(eyes=FakeEyes())
    assert router.handle({"type": "rest", "depth": 0.75, "resting": False,
                          "event": "stir"}) is True
    assert calls == [(0.75, False, "stir")]


def test_a_null_emotion_tag_returns_the_face_to_ambient_too() -> None:
    """Contract 4.12: a null tag "returns the body to the ambient mood pose".

    The emotion hook fires on `queue_emotion` and NOT on
    `queue_emotion_clear` (`manager.py:407-411`), so the clear reaches the
    eyes from the router or not at all. Without it the posture would return
    to ambient and the face would hold the old emotion's colour until the
    decay lapsed.
    """
    calls: list[str] = []

    class FakeEyes:
        def set_idle(self):
            calls.append("idle")

    class FakeManager:
        def queue_emotion_clear(self):
            calls.append("clear")

    router = MotionFrames(manager=FakeManager(), eyes=FakeEyes())
    assert router.handle({"type": "emotion", "tag": None}) is True
    assert calls == ["clear", "idle"]


def test_a_null_tag_is_seen_to_fail_when_the_eyes_are_not_wired() -> None:
    """SEEN TO FAIL: the same clear, with no eyes. Only the pose returns."""
    calls: list[str] = []

    class FakeManager:
        def queue_emotion_clear(self):
            calls.append("clear")

    router = MotionFrames(manager=FakeManager())
    assert router.handle({"type": "emotion", "tag": None}) is True
    with pytest.raises(AssertionError):
        assert calls == ["clear", "idle"]
    assert calls == ["clear"]


def test_an_explicit_port_says_out_loud_what_it_is_giving_up(caplog) -> None:
    """`auto` cannot open the wrong device; a named one can.

    This process also commands the servos through the SDK, so opening a
    CDC-ACM node that is not the eyes board is a fault with no symptom here.
    The default is `auto`; the override warns.
    """
    caplog.set_level(logging.WARNING)
    port = FakePort()
    eyes = started(port, port="/dev/ttyACM0", found=None)
    settle(eyes)
    assert eyes.opened is True, "an explicit port does not need auto-detection"
    assert eyes.device == "/dev/ttyACM0"
    assert any("opened without checking its USB id" in r.getMessage()
               for r in caplog.records)
    eyes.stop()

    caplog.clear()
    eyes = started(FakePort())        # `auto`, the default
    settle(eyes)
    assert not any("without checking its USB id" in r.getMessage()
                   for r in caplog.records), "auto has nothing to warn about"
    eyes.stop()


def test_the_router_still_answers_false_when_it_has_no_collaborators() -> None:
    """SEEN TO FAIL the return value: an empty router handles no `rest`.

    `_on_rest` gained an `or self.eyes is not None`; without this, that
    clause could be making the return value True unconditionally.
    """
    assert MotionFrames().handle({"type": "rest", "depth": 0.5}) is False


def test_the_status_block_says_which_of_the_three_reasons_it_is() -> None:
    """What a window reads on the local `/status` under `eyes`.

    Brief 655: a SELECTION is now on the wire (`status.eyes_detail`, the
    console's Expression card being a lasting reader); the full block, port
    and device included, stays local.
    """
    app = shell(sink=Sink())
    detail = app.snapshot()["eyes"]
    assert detail["enabled"] is True
    assert detail["state"] == "unknown", "not started yet: never `ok`"
    assert detail["counts"]["emotion"] == 0
    assert set(detail) >= {
        "state", "started", "opened", "port", "device", "error", "writes",
        "write_errors", "last_write_error", "last_rgb", "last_emotion", "counts",
    }
    # the wire carries the state and the last colour, never the port
    assert "eyes" not in app.health()
    wire = app.health()["eyes_detail"]
    assert wire["state"] == "unknown" and "last_rgb" in wire and "port" not in wire


def test_the_status_block_is_honest_when_the_switch_is_off() -> None:
    app = shell(eyes=False, sink=Sink())
    assert app.eyes is None
    detail = app.snapshot()["eyes"]
    assert detail == {
        "enabled": False,
        "state": "unknown",
        "error": "BODY_EYES is off; no controller was built",
    }
    assert app.motion_frames.eyes is None
    assert app.motion._on_emotion is None  # noqa: SLF001


def test_the_shell_starts_and_stops_with_no_eyes_device_on_this_box() -> None:
    """THE gx10-1 CASE, against the assembled shell.

    The eyes controller is real -- the module functions, not a fake -- so its
    worker calls `find_eyes_port`, gets `EyesUnavailable` because there is no
    pyserial here, and disables itself. The shell must be unaffected: `start`
    returns, `/status` serves, `stop` returns.
    """
    app = shell(sink=Sink(), motion=False, http_port=0)
    app.start()
    try:
        assert app.eyes is not None
        app.eyes.wait_ready(TIMEOUT_S)
        detail = app.snapshot()["eyes"]
        assert detail["state"] == "disabled"
        assert detail["opened"] is False
        assert "serial" in (detail["error"] or "").lower()
        assert app.snapshot()["health"]["brain_reachable"] is False
    finally:
        app.stop()


def test_start_does_not_block_on_the_device() -> None:
    """A serial open must never be able to delay `/status` or the brain link.

    The old app opened the port inline in its start path
    (`RRRobot main.py:899-903`). Here `start()` spawns a thread: an opener
    that takes a second costs the start path nothing.
    """
    gate = threading.Event()

    def slow_open(device: str, baud: int, timeout: float):
        gate.wait(TIMEOUT_S)
        return FakePort()

    eyes = eyesmod.EyesController(
        open_port=slow_open, find_port=lambda: "/dev/ttyACM0", sleep=lambda _s: None
    )
    began = time.monotonic()
    eyes.start()
    elapsed = time.monotonic() - began
    assert elapsed < 0.2, f"start() waited {elapsed:.3f}s on the port"
    assert eyes.state() == "unknown", "still opening is `unknown`, never `ok`"
    gate.set()
    assert eyes.wait_ready(TIMEOUT_S) is True
    eyes.stop()
