"""The USB LED eyes, lifted into the shell (task 38 window 5).

WHY THIS IS HERE AT ALL, AND WHY NOW

  Window 4's judgement: *"the movement is more responsive but also less
  natural than the previous tracking ... the eyes are black and disabled."*
  The eyes were in no part of slice 2 and results 38 F.15 recorded that as
  **an omission of the brief, not a fault** -- black is the honest state for a
  shell with no code to drive them. But window 5 asks Ryan to judge how
  NATURAL the head feels, and a blind-eyed robot is a confound in exactly
  that judgement. So the eyes come across before the judgement is asked for.

  Lifted from the old app's `robot/src/rrrobot/eyes.py` (455 lines, read
  2026-09-15). The firmware protocol, the colour table, the emotion cycle and
  the doze behaviour are that file's; what changed on the way over is
  recorded under "WHAT IS NOT THE OLD APP'S" below, with a reason each.

THE DEVICE

  An RP2350 board (USB VID:PID ``2e8a:10fc``, brainwavecollective/reachy-eyes)
  with one WS2812 RGB LED per eye. It enumerates as a CDC-ACM serial device
  (``/dev/ttyACM*``) speaking newline-terminated UTF-8 text at 115200 baud.

  Wire protocol, from the old module's own docstring (`eyes.py:8-19`):

      ``RGB <r> <g> <b>``      set both eyes to an RGB colour, 0-255 ints
      ``CFG COLOR_TAU <s>``    colour-transition smoothing time-constant (s)
      ``CFG BRIGHTNESS <f>``   global brightness cap 0-1 (0.42 = vendor default)
      ``INTENSITY <f>``        base brightness 0-1
      ``ENERGY``/``ASYMMETRY``/``SHIMMER <f>``  expressive modulation 0-1
      ``STATUS``               -> ``TX>REACHY_MINI_EYES,<ver>,<git>,<serial>``
      ``L:``/``R:`` prefix     target one eye
      named colours WHITE/RED/GREEN/BLUE/AMBER/CYAN/MAGENTA/OFF also work

  THERE IS NO FRAME STREAM AND NOTHING TO ADD TO THE TICK. Smoothing is in
  the firmware: it eases the shown colour toward the last commanded target
  with an exponential time constant ``COLOR_TAU`` (`eyes.py:21-26`). A fade
  is therefore "small tau, then the colour"; a slow decay is "large tau, then
  the idle colour"; the board interpolates. This module writes a handful of
  short lines per emotion and is otherwise silent, which is why it can sit on
  its own thread and never touch the 47 Hz motion tick.

WHAT DRIVES IT, AND FROM WHERE

    emotion   `MovementManager.set_on_emotion(eyes.express)`, wired by
              `shell/app.py`. That hook is the old app's own wiring
              (`RRRobot main.py:253`) and it carries a recorded reason:
              it fires on `queue_emotion` and deliberately NOT on
              `queue_emotion_set`, so "the eyes react once per bump, not on
              every sustain tick" (`motion/manager.py:407-411`, this repo).
              Until now that hook had no writer in this package at all.
    rest      `motion/consumer.py:_on_rest`, the one place a brain `rest`
              frame lands. The old app fanned `rest` out at ITS assembly
              point too (`RRRobot main.py:668-669`), not through the manager,
              and this package's manager has no rest observer to add to.
    wake      this module, on its own, the moment the port is open. See
              "the eyes are never left black" below.

  Nothing else. There is no audio in this slice, so the old app's
  greeting-synced wake and its speech-driven auto-wake have no counterpart
  here, and nothing pretends to one.

FAIL-SOFT IS THE WHOLE CONTRACT, AND IT IS STRUCTURAL

  gx10-1 has no eyes board, no `/dev/ttyACM*` and no pyserial, and every test
  in this repo runs there. The robot has all three (pyserial 3.5 in
  `/venvs/apps_venv`, `/dev/ttyACM0`, the app's user in `dialout` -- measured
  2026-09-15). So this module must be a no-op on one box and a device driver
  on the other, and the no-op must be free.

    * THE `serial` IMPORT IS INSIDE A FUNCTION, BEHIND `try/except
      ImportError`, exactly as `shell/camera.py` says `gi` and
      `motion/sdk.py` says `reachy_mini`. `body/pyproject.toml` still
      declares no dependency and pyserial is NEVER declared: the wheel goes
      in with `pip install --no-deps`, so a declared dependency would not be
      installed anyway, and "already present in apps_venv" is a reason a
      guarded import WORKS, never a reason to declare one. The rule is the
      list in `tests/body/test_shell_packaging.py`, and this is its third
      and only new entry.
    * THE PORT IS OPENED ON THE WORKER THREAD, NOT IN `start()`. The old app
      opened it inline (`RRRobot main.py:899-903`) and paid ~1.05 s of
      deliberate settle/handshake sleeps in a start path that was already
      seconds long with audio and vision. This shell's start path is the
      thing a measurement window watches come up, and `BodyShell.start()`
      must reach `link.start()` and the local surface whatever a serial
      device does. So `start()` spawns the thread and returns; the verdict
      lands on `/status` under `eyes.state` a second later.
    * EVERY PUBLIC METHOD IS A BOUNDED ENQUEUE AND NOTHING ELSE. No caller
      ever blocks on the port, and a caller on the motion tick's thread
      (`queue_emotion` is called from the link's frame path, but the hook is
      best-effort by contract) cannot be delayed by a wedged device.
    * THE QUEUE IS BOUNDED (`QUEUE_MAX`) AND OVERFLOW IS COUNTED. The old
      module's queue was unbounded: a device that stopped draining while the
      brain kept sending emotions was an unbounded list of tuples. Nothing
      here ever blocks on `put`, and what could not be queued is a number on
      `/status` rather than a silent drop -- the fault family CLAUDE.md names
      twice, and the reason the `sfx` counter exists one module over.
    * A FAILED WRITE IS COUNTED AND THE LAST ONE IS NAMED. It is logged ONCE
      at WARNING and then only counted, because a vanished device fails every
      write and a line per write would be the whole journal. `write_errors`
      and `last_write_error` on `/status` are what a window reads instead.
      Recovery is NOT sticky: a write that succeeds again puts the state back
      to `ok`, for `camera.py`'s recorded reason -- "a health flag that could
      never return to `ok` would stop being a statement about the camera and
      become a statement about its past" (`shell/camera.py`, `CameraHealth`).

THE EYES ARE NEVER LEFT BLACK, AND THAT IS MADE IMPOSSIBLE RATHER THAN ASKED

  The old module's `start()` deliberately leaves the eyes DARK and relies on
  someone calling `wake()` later: *"The eyes come online with an animation on
  the first wake() call (synced to the startup greeting sound); blanking now
  means the long boot delay shows dark eyes rather than a premature idle
  glow"* (`eyes.py:160-166`). In the old app that caller is
  `RRRobot main.py:1036`, immediately after the greeting is dispatched.

  THIS SHELL HAS NO GREETING AND NO AUDIO. Lifted verbatim and wired only to
  emotion, the eyes would have stayed black until the first `emotion` frame
  arrived -- which is precisely the state window 5 exists to remove, arriving
  by exactly the route that produced it the first time: a behaviour whose
  caller does not exist here.

  So `wake_on_start` defaults True and the CONTROLLER queues its own wake the
  moment the port is open. A caller cannot forget it, because no caller is
  involved. `wake_on_start=False` restores the old app's dark-until-told
  behaviour for anyone who has a greeting to sync to.

WHAT IS NOT THE OLD APP'S, AND WHY

    * the worker opens the port (above);
    * `wake_on_start` (above);
    * the queue is bounded and overflow is counted (above);
    * "no pyserial" and "no board on any port" are raised as two different
      `EyesUnavailable` messages. The old `_resolve_port` swallowed an import
      failure with `logger.debug` and returned None, so it reported "no
      device found" for both (`eyes.py:259-261`) -- the same collapse
      `unknown` vs `ok` exists to prevent, and the same one the `sfx`
      counter keeps apart between "the brain told me not to" and "I cannot";
    * `snapshot()`, because a window has to be able to read this without ssh.

WHERE THE STATE IS READ, AND WHY IT IS NOW ON THE WIRE

  `snapshot()` rides on the LOCAL `/status` under `eyes`, beside
  `camera_pipeline`, `motion_seam` and `pose_out`. It was deliberately NOT a
  field on the frozen v2 `status` frame, for the `sfx` counter's reasoning
  (`motion/consumer.py`): a frozen-contract field costs schema, prose,
  conformance in both directions and a CHANGE-LOG line, which is the right
  price for a health surface that outlives the slice and the wrong price for
  one that exists so a window can see whether the eyes lit.

  BRIEF 655: THAT REASON NO LONGER HOLDS. The reader is no longer a window
  but the console's Expression card, which outlives every slice, so the
  price is paid: `status.eyes_detail` carries the state and the last colour
  (`shell/app.py:EYES_KEYS`, a selection: no port or device path).

UNTESTED UNTIL THE ROBOT

  NO BOARD HAS EVER RECEIVED A BYTE FROM THIS PACKAGE. There is no eyes
  device and no pyserial on gx10-1, so the following have never run and are
  recorded here rather than implied:

    * `open_serial`'s `serial.Serial(...)` line, and every keyword on it;
    * `find_eyes_port`'s walk over `list_ports.comports()`, and the claim
      that the board answers to VID:PID `2e8a:10fc`;
    * `_handshake`'s `STATUS` round trip and its reply parse;
    * EVERY COMMAND STRING IN THIS MODULE as a thing the firmware accepts.
      The strings are checked against the old module's, byte for byte, by
      `tests/body/test_shell_eyes.py`; that the firmware likes them is the
      old app's evidence, not this package's.
    * the settle/handshake/animation sleeps as *enough* time for the
      hardware. They are the old app's numbers, carried unchanged.

  What IS exercised off-robot, through an injected fake port: the whole
  lifecycle, the command sequence for every public call, and all four
  fail-soft cases (no pyserial, no device, a device that vanishes mid-run,
  a write that raises).
"""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger("body.shell.eyes")

#: USB identifiers of the eyes board (RP2350), used to auto-detect the port.
#: `eyes.py:48-50`. UNTESTED HERE: nothing on this box enumerates.
EYES_VID = 0x2E8A
EYES_PID = 0x10FC

#: Idle/operating steady-state colour -- "a dim calm blue, only a little
#: brighter than the wake animation's dim-blue energize so it reads as a low
#: resting glow" (`eyes.py:52-54`).
IDLE_RGB: tuple[int, int, int] = (0, 65, 170)

#: TASK 356: the firmware's base `INTENSITY`, which `_configure` writes once
#: at start. Named so the overheard cue's dimming and its restoration are both
#: arithmetic over ONE number rather than two literals that can drift.
BASE_INTENSITY = 0.87
#: The rest depth at which the heavy blinks start (`_blink_delay`). BRIEF 459:
#: the brain's `turn/gates.py:QUIET_DEPTH` is this same number -- from the
#: first heavy blink the robot bids for nothing (decision 176) -- held equal by
#: `tests/rules/test_459_the_robot_naps_when_left_alone.py`.
HEAVY_BLINK_DEPTH = 0.3

#: TASK 356, Ryan 2026-10-31: "when the robot is not in active conversation and
#: speech comes in as overheard, I'd like the robots eyes to be slightly paler
#: - a half shade between the current blue and white - and VERY SLIGHTLY
#: dimmer". The dimming is a scale on `BASE_INTENSITY`; the hue is DERIVED from
#: the idle colour (`overheard_rgb_default`) so a retuned idle blue moves the
#: pale shade with it. Both are the body's env (`BODY_EYES_OVERHEARD_RGB`,
#: `BODY_EYES_OVERHEARD_INTENSITY_SCALE`), read once at start.
OVERHEARD_INTENSITY_SCALE = 0.9

#: TASK 361, Ryan (decision 140): "I want the eyes to remain pale while it is
#: in the mode that overhears speech versus reacting to it. When it switches
#: back to a active listening state, the eyes become the default blue. When it
#: stops actively listening, back to pale". The overheard shade is the RESTING
#: colour of the conversation's mode, not a listening cue. Three values, set by
#: the shell on the conversation flag's EDGE (`EyesController.set_resting`):
#: `overheard` (CLOSED) rests at the overheard shade and scaled INTENSITY;
#: `idle` (OPEN/OPENING) and `unknown` (before the first stamp after a brain
#: restart, or a null/refused stamp: the fail-open) rest at the idle colour
#: and the base INTENSITY.
RESTING_IDLE = "idle"
RESTING_OVERHEARD = "overheard"
RESTING_UNKNOWN = "unknown"
RESTING_MODES = (RESTING_IDLE, RESTING_OVERHEARD, RESTING_UNKNOWN)


def overheard_rgb_default(idle: tuple[int, int, int]) -> tuple[int, int, int]:
    """The midpoint of `idle` and white, rounded half up: (128, 160, 213) at
    the default idle (0, 65, 170)."""
    return tuple((int(c) + 255 + 1) // 2 for c in idle)  # type: ignore[return-value]


def parse_overheard(
    rgb_raw: Any,
    scale_raw: Any,
    idle: tuple[int, int, int],
) -> tuple[tuple[int, int, int], float, list[str]]:
    """`(rgb, intensity_scale, faults)` from the two raw env values.

    Unset (None or blank) is the default and is not a fault. A value that is
    set and will not read -- not three integers 0-255, or not a finite number
    in (0, 1] -- falls back to the default and is named in `faults`, and the
    caller logs ONE line per fault. A bad tuning value must never be why the
    robot's eyes stop answering.
    """
    faults: list[str] = []
    rgb = overheard_rgb_default(idle)
    if rgb_raw is not None and str(rgb_raw).strip():
        # (-1, -1, -1) is the "did not read" sentinel: it fails the range
        # check below, so an unreadable value and an out-of-range one are
        # the same fault.
        parsed = parse_rgb(rgb_raw, fallback=(-1, -1, -1))
        if not all(0 <= c <= 255 for c in parsed):
            faults.append(f"BODY_EYES_OVERHEARD_RGB={rgb_raw!r} is not r,g,b in 0-255")
        else:
            rgb = parsed
    scale = OVERHEARD_INTENSITY_SCALE
    if scale_raw is not None and str(scale_raw).strip():
        try:
            value = float(scale_raw)
        except (TypeError, ValueError):
            value = math.nan
        if not math.isfinite(value) or not 0.0 < value <= 1.0:
            faults.append(
                f"BODY_EYES_OVERHEARD_INTENSITY_SCALE={scale_raw!r} is not a "
                "number in (0, 1]"
            )
        else:
            scale = value
    return rgb, scale, faults


#: Emotion -> RGB, carried unchanged from `eyes.py:60-72`. The eleven keys are
#: asserted identical to this package's `EMOTION_SPECS` keys (and therefore to
#: contract 4.12's `emotion.tag` enum) by `test_shell_eyes.py`, so a tag the
#: brain may send is never a colour this module does not have.
EMOTION_RGB: dict[str, tuple[int, int, int]] = {
    "angry":        (255,   0,   0),   # red -- aggression
    "excited":      (255, 110,   0),   # orange -- warm high-energy
    "confused":     (255, 190,   0),   # amber/gold -- disoriented
    "happy":        ( 40, 230,  40),   # green -- bright positive
    "focused":      (  0, 220, 140),   # teal -- cool concentration
    "curious":      (  0, 210, 230),   # cyan -- inquisitive
    "thinking":     (175,  55, 255),   # bright violet -- cognitive
    "sad":          ( 64,  64,  64),   # dim neutral grey -- melancholy
    "sleepy":       (140,  40, 110),   # dim warm plum -- drowsy
    "affectionate": (255,  50, 150),   # pink/rose -- tenderness
    "surprised":    (255, 255, 255),   # white -- startle flash
}

#: Enqueued by `stop()` to unblock the worker promptly (`eyes.py:74-75`).
_STOP = object()

#: The queue depth. Deep enough that a burst of emotion frames behind a 3 s
#: wake animation is never dropped; shallow enough that a device which stopped
#: draining costs a bounded number of small tuples instead of growing without
#: limit. Overflow is counted, never silent.
QUEUE_MAX = 64

#: The worker never waits longer than this for an item, so `stop()` is bounded
#: even when the queue is full and `_STOP` could not be put on it.
POLL_S = 0.5

#: How long `stop()` waits for the worker. One POLL_S plus the longest single
#: firmware sleep the worker can be inside (the wake animation's 1.0 s).
JOIN_TIMEOUT_S = 2.0


class EyesUnavailable(RuntimeError):
    """No pyserial, no board, or the port would not open.

    Three different facts, three different messages, one type. Caught by the
    worker, which records the message on `/status` under `eyes.error`, logs it
    once at WARNING and exits -- leaving every public method a no-op for the
    life of the process. It is never raised at anyone.
    """


def open_serial(device: str, baud: int, timeout: float) -> Any:
    """Open the CDC-ACM port. THE ONLY `serial.Serial` IN THIS PACKAGE.

    Inside a function and behind `try/except ImportError` for `gi`'s reasons
    exactly (`shell/camera.py:load_gst`): importing `body.shell.eyes` -- which
    `body.shell.app` does unconditionally -- must cost nothing and fail
    nowhere on a box without pyserial. See the module docstring for why the
    wheel still declares no dependency.

    UNTESTED UNTIL THE ROBOT: every line below the first `except`. There is no
    pyserial on gx10-1, so this function has only ever raised here.
    """
    try:
        import serial  # noqa: PLC0415 -- deliberate: see the module docstring
    except ImportError as exc:  # pragma: no cover -- this IS the gx10-1 path
        raise EyesUnavailable(f"pyserial is not importable: {exc}") from exc
    try:  # pragma: no cover -- never reached on a box without pyserial
        return serial.Serial(device, baud, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 -- whatever it is, name it
        raise EyesUnavailable(
            f"could not open {device} at {baud} baud: {type(exc).__name__}: {exc}"
        ) from exc


def find_eyes_port() -> str | None:
    """The board's `/dev/ttyACM*`, found by USB VID:PID, or None.

    None means "pyserial looked and there is no such board". Not importable
    means `EyesUnavailable`. The old `_resolve_port` returned None for both
    (`eyes.py:259-261`), so the log said "no device found" when the truth was
    "pyserial is broken" -- the same collapse `unknown` vs `ok` exists to
    prevent. Two outcomes, two shapes.

    UNTESTED UNTIL THE ROBOT: every line below the first `except`.
    """
    try:
        from serial.tools import list_ports  # noqa: PLC0415 -- deliberate
    except ImportError as exc:  # pragma: no cover -- the gx10-1 path
        raise EyesUnavailable(
            f"serial.tools.list_ports is not importable: {exc}"
        ) from exc
    try:  # pragma: no cover -- no pyserial on this box
        ports = list(list_ports.comports())
    except Exception as exc:  # noqa: BLE001
        raise EyesUnavailable(
            f"serial.tools.list_ports.comports() raised: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    for port in ports:  # pragma: no cover
        if getattr(port, "vid", None) == EYES_VID and getattr(port, "pid", None) == EYES_PID:
            return port.device
    return None  # pragma: no cover


def parse_rgb(value: Any, fallback: tuple[int, int, int] = IDLE_RGB) -> tuple[int, int, int]:
    """Parse an ``"r,g,b"`` string (or pass a 3-tuple through). `eyes.py:78-89`.

    Anything it cannot read becomes `fallback`, for `config.parse_env_file`'s
    reason: a malformed value in the robot's `.env` must not be why the robot
    has no eyes.
    """
    if isinstance(value, (tuple, list)) and len(value) == 3:
        try:
            return (int(value[0]), int(value[1]), int(value[2]))
        except (TypeError, ValueError):
            return fallback
    if isinstance(value, str):
        try:
            parts = [int(p) for p in value.replace(" ", "").split(",")]
        except ValueError:
            return fallback
        if len(parts) == 3:
            return (parts[0], parts[1], parts[2])
    return fallback


class EyesController:
    """Mirror emotion bumps and the doze onto the USB RGB LED eyes.

    Thread-safe and fail-soft: every public method is a bounded enqueue that
    returns at once, and on a box with no device every one of them is a
    counter increment and nothing else.
    """

    def __init__(
        self,
        port: str = "auto",
        *,
        idle_rgb: Any = IDLE_RGB,
        fade_in_s: float = 0.5,
        hold_s: float = 3.0,
        decay_s: float = 5.0,
        baud: int = 115200,
        colors: dict[str, tuple[int, int, int]] | None = None,
        wake_on_start: bool = True,
        open_port: Callable[[str, int, float], Any] | None = None,
        find_port: Callable[[], str | None] | None = None,
        sleep: Callable[[float], None] | None = None,
        overheard_rgb: Any = None,
        overheard_intensity_scale: Any = None,
    ) -> None:
        """`open_port`, `find_port` and `sleep` are the test seam.

        They default to the module functions and to `time.sleep`, which is
        what the robot gets. A test passes a fake port and a no-op sleep and
        drives the whole state machine on a box with no device -- which is the
        only way the four fail-soft cases can be SEEN to work rather than
        asserted from the shape of the code.
        """
        self._port = port
        self._idle_rgb = parse_rgb(idle_rgb)
        # TASK 356: the overheard shade, read ONCE here. A bad value falls
        # back to the default with one log line each, never a raise.
        self._overheard_rgb, self._overheard_scale, faults = parse_overheard(
            overheard_rgb, overheard_intensity_scale, self._idle_rgb
        )
        for fault in faults:
            log.warning("eyes: %s; using the default overheard shade", fault)
        self.overheard_faults = list(faults)
        self._base_intensity = BASE_INTENSITY
        self._overheard_intensity = round(self._base_intensity * self._overheard_scale, 3)
        #: The INTENSITY last written, or None before `_configure`. TASK 361:
        #: the overheard REST is the only writer of anything but the base; a
        #: cue plays at the base and every return to rest writes
        #: `_rest_intensity()`. `_set_intensity` writes only on a change.
        self._cur_intensity: float | None = None
        #: TASK 361: the conversation's mode, which picks the resting colour.
        #: Written by `set_resting` on the caller thread (a plain str, so a
        #: torn read is impossible), read by the worker whenever it returns to
        #: rest -- so a mode set before the port opens is still the colour the
        #: wake animation settles on.
        self._resting_mode = RESTING_UNKNOWN
        self._fade_in_s = float(fade_in_s)
        self._hold_s = float(hold_s)
        self._decay_s = float(decay_s)
        self._baud = int(baud)
        self._colors = dict(EMOTION_RGB if colors is None else colors)
        self._wake_on_start = bool(wake_on_start)
        self._open_port = open_port or open_serial
        self._find_port = find_port or find_eyes_port
        self._sleep = sleep or time.sleep
        # Exponential-smoothing time constants. "~95% of the transition is
        # complete at 3*tau, so tau = time/3 lands the fade at the target in
        # roughly the requested duration" (`eyes.py:113-117`).
        self._tau_in = max(0.05, self._fade_in_s / 3.0)
        self._tau_out = max(0.05, self._decay_s / 3.0)

        self._serial: Any = None
        self._q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        #: Set by `start()`, cleared by `stop()` and by a failed open. The one
        #: gate every public method reads: False means "enqueue nothing".
        self._accepting = False
        self._awake = False
        self._cur_tau: float | None = None
        self._write_warned = False
        # Rest/wakefulness (the doze), `eyes.py:125-131`. Written from the
        # caller thread, read on the worker -- plain floats/bools, torn reads
        # are harmless.
        self._rest_depth = 0.0
        self._resting = False
        self._surfaced = False

        # -- what `/status` reads. Written on the worker (and by `stop()`
        # after it has been joined), read on the HTTP thread. Plain ints and
        # strings: a torn read shows a stale count, never a wrong shape.
        self.started = False
        self.stopped = False
        self.opened = False
        self.device: str | None = None
        self.error: str | None = None
        self.writes = 0
        self.write_errors = 0
        self.last_write_error: str | None = None
        self.last_rgb: tuple[int, int, int] | None = None
        self.last_emotion: str | None = None
        self.counts: dict[str, int] = {
            "emotion": 0,
            "unknown_emotion": 0,
            "rest": 0,
            "wake": 0,
            "idle": 0,
            "blink": 0,
            #: TASK 361: edges INTO the overhearing mode (CLOSED), not
            #: utterances -- renamed from 356's `overheard` so the old meaning
            #: (one per closed-conversation utterance) cannot be misread.
            "overhearing_entered": 0,
            "queue_full": 0,
            "ignored_not_running": 0,
        }
        self._write_ok = False

    # --- lifecycle --------------------------------------------------------

    def start(self) -> None:
        """Spawn the worker and return. NOTHING HERE TOUCHES THE DEVICE.

        The port is resolved, opened, handshaken and configured on the worker
        thread, so `BodyShell.start()` reaches the local surface and the brain
        link in the same microseconds whether the robot has an eyes board, has
        none, or has one that takes a second to settle. The verdict appears on
        `/status` under `eyes.state` when the worker has one.
        """
        if self._thread is not None:
            return
        self.started = True
        self.stopped = False
        self._accepting = True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="body-eyes", daemon=True)
        self._thread.start()

    def wait_ready(self, timeout_s: float = 5.0) -> bool:
        """Block until the worker has opened the port or decided it cannot.

        FOR TESTS AND DIAGNOSTICS ONLY -- `BodyShell` never calls it. The
        entire point of opening on the worker thread is that nothing in the
        shell's start path waits on a serial device.
        """
        return self._ready.wait(timeout_s) and self.opened

    def flush(self, timeout_s: float = 5.0) -> bool:
        """Block until the worker has handled everything queued before now.

        FOR TESTS AND DIAGNOSTICS ONLY -- `BodyShell` never calls it. A
        barrier rather than a poll of `qsize()`, because an empty queue only
        means the worker has TAKEN the last item, not that it has finished
        writing it, and a test that reads the port on that difference passes
        or fails on timing.

        False means the barrier did not come back: the queue was full, or the
        worker stopped, or the timeout lapsed.
        """
        if self._thread is None or not self._accepting:
            return True
        done = threading.Event()
        if not self._enqueue(("barrier", done)):
            return False
        return done.wait(timeout_s)

    def stop(self) -> None:
        """Stop the worker, blank the eyes, close the port. Idempotent.

        "The robot's stopped state should be dark, so fade the LEDs to off
        (quick tau) rather than resting on idle blue. The board holds its last
        commanded state after the port closes, so the eyes stay off until the
        app runs again" (`eyes.py:178-182`).
        """
        self._accepting = False
        self.stopped = True
        thread = self._thread
        if thread is not None:
            try:
                self._q.put_nowait(_STOP)
            except queue.Full:
                # Nothing is lost: the worker's wait is capped at POLL_S and
                # it re-reads `_accepting` every time round. The sentinel is
                # the fast path, not the only one.
                pass
            thread.join(timeout=JOIN_TIMEOUT_S)
            self._thread = None
        ser = self._serial
        if ser is not None:
            try:
                self._set_tau(0.2)              # quick smooth fade-out
                self._set_rgb((0, 0, 0))        # blank both eyes
                self._sleep(0.3)                # let the fade land
                ser.close()
            except Exception:  # noqa: BLE001 -- a closing port is not an app exit
                pass
            self._serial = None
        self.opened = False

    # --- public API (thread-safe, non-blocking, never raises) -------------

    def express(self, emotion_name: str, delta: float = 0.0) -> None:
        """Flash the eyes for an emotion bump.

        `delta` is accepted and unused, to match `MovementManager`'s
        `set_on_emotion` callback shape `(name, delta)` -- the manager calls
        it positionally (`motion/manager.py:412-417`).
        """
        self._enqueue(("emotion", str(emotion_name)))

    def set_idle(self) -> None:
        """Ease back to the (rest-adjusted) idle colour."""
        self._enqueue(("idle", None))

    def set_resting(self, mode: str) -> bool:
        """TASK 361: the conversation's mode changed; rest at its colour.

        EDGE, NOT LEVEL. The brain stamps the flag on every gaze frame (many a
        second), so a repeat of the current mode is dropped HERE, before the
        queue: no item, no serial line. A change eases to the mode's colour
        and INTENSITY with the same decay `neutral`'s return to rest uses
        (`COLOR_TAU` = the decay tau, then the colour), unless a cue is in its
        hold -- then the cue's own revert lands on the new mode. Asleep or
        surfaced the mode is recorded and shown on waking. An unknown value
        reads `unknown`. Returns whether this was an edge.
        """
        mode = mode if mode in RESTING_MODES else RESTING_UNKNOWN
        if mode == self._resting_mode:
            return False
        self._resting_mode = mode
        if mode == RESTING_OVERHEARD:
            self.counts["overhearing_entered"] += 1
        self._enqueue(("resting", mode))
        return True

    @property
    def resting(self) -> str:
        """TASK 361: `idle` | `overheard` | `unknown`."""
        return self._resting_mode

    def wake(self) -> None:
        """Play the 'coming online' animation. One-shot and non-blocking.

        `wake_on_start` means the controller has normally already done this
        for itself by the time anyone calls; `_awake` makes the second call a
        no-op either way.
        """
        if self._awake:
            return
        self._awake = True
        self._enqueue(("wake", None))

    def set_rest(self, depth: float, resting: bool, event: str | None = None) -> None:
        """Update the doze state, from the brain's `rest` frame.

        Carried from `eyes.py:222-248`: brightness fades continuously with
        depth (heavy slow blinks on the way down), goes OFF while `resting`; a
        `stir` shows a brief ember through the dark; a `surface` (the Inner
        Voice deliberating) brings a low steady glow up through the dark --
        held until `settle` (back off) or `wake` (a quick fade-up to idle,
        deliberately NOT the boot animation).

        The depth clamp is `fail-awake` to match `frames.apply` and
        `consumer._on_rest`: a value that will not read as a number leaves the
        eyes awake rather than dark.
        """
        try:
            self._rest_depth = max(0.0, min(1.0, float(depth)))
        except (TypeError, ValueError):
            self._rest_depth = 0.0
        self._resting = bool(resting)
        if event == "wake":
            self._surfaced = False
            self._enqueue(("rouse", None))
        elif event == "surface":
            self._surfaced = True
            self._enqueue(("surface", None))
        elif event == "settle":
            self._surfaced = False
            self._enqueue(("rest", None))
        elif event == "stir":
            self._enqueue(("ember", None))
        else:
            self._enqueue(("rest", None))

    # --- the surface ------------------------------------------------------

    def state(self) -> str:
        """`unknown` | `disabled` | `ok` | `fault` | `stopped`.

        Contract 3.10's vocabulary, used LOCALLY and deliberately not put on
        the wire (see the module docstring). `unknown` is the value a checker
        that could not run reports: never started, or started and still
        opening. `disabled` is "looked, and there is nothing to drive".
        `fault` is the one that matters mid-window -- the port opened and
        writes are now failing, which is a device that went away.
        """
        if self.stopped:
            return "stopped"
        if not self.started:
            return "unknown"
        if self.error is not None:
            return "disabled"
        if not self.opened:
            return "unknown"
        return "ok" if self._write_ok else "fault"

    def snapshot(self) -> dict[str, Any]:
        """What a window reads on the local `/status` under `eyes`.

        Enough to answer, without ssh and without a camera pointed at the
        robot: are the eyes lit, which device, what colour last, and if they
        are not lit, which of the three reasons it is.

        `last_rgb` is the last colour COMMANDED, not the last one shown. The
        two differ in exactly one case and it is the one that matters --
        `state` is `fault`, the write did not land, and the board is holding
        whatever it had. Read them together; that is why they are one object.
        """
        return {
            "state": self.state(),
            "started": self.started,
            "opened": self.opened,
            "port": self._port,
            "device": self.device,
            "error": self.error,
            "awake": self._awake,
            "idle_rgb": list(self._idle_rgb),
            #: TASK 361: the mode's resting colour -- `overheard` rests at the
            #: shade below, `idle` and `unknown` at `idle_rgb`.
            "resting": self._resting_mode,
            #: TASK 356: the overheard shade, as read from the env at start.
            "overheard": {
                "rgb": list(self._overheard_rgb),
                "intensity_scale": self._overheard_scale,
                "intensity": self._overheard_intensity,
                "base_intensity": self._base_intensity,
                "faults": list(self.overheard_faults),
            },
            "last_rgb": None if self.last_rgb is None else list(self.last_rgb),
            "last_emotion": self.last_emotion,
            "writes": self.writes,
            "write_errors": self.write_errors,
            "last_write_error": self.last_write_error,
            "queued": self._q.qsize(),
            "counts": dict(self.counts),
            "rest": {
                "depth": self._rest_depth,
                "resting": self._resting,
                "surfaced": self._surfaced,
            },
        }

    # --- internals --------------------------------------------------------

    def _enqueue(self, item: tuple[str, Any]) -> bool:
        """The one path from a caller into the worker. Never blocks, never raises.

        Two ways an item does not land, counted apart on purpose: the
        controller is not accepting (never started, or already disabled --
        which is the gx10-1 case and every case where there is no board), and
        the queue is full (a device that stopped draining). "I was never
        running" and "I could not keep up" are different faults.
        """
        if not self._accepting:
            self.counts["ignored_not_running"] += 1
            return False
        try:
            self._q.put_nowait(item)
        except queue.Full:
            self.counts["queue_full"] += 1
            return False
        return True

    def _run(self) -> None:
        """The worker: open, then drive, then leave the port to `stop()`."""
        try:
            self._open()
        except EyesUnavailable as exc:
            self.error = str(exc)
            self._accepting = False
            self._drain()
            log.warning(
                "eyes: %s -- the eyes are disabled for this run. Nothing else "
                "in the shell is affected; /status carries the reason under "
                "`eyes.error`.",
                exc,
            )
            # LAST, and that ordering is load-bearing: `wait_ready` returns on
            # this event, so anything set after it is a race a caller can lose.
            # The log line is part of the verdict.
            self._ready.set()
            return
        except Exception as exc:  # noqa: BLE001 -- a bug here is not an app exit
            self.error = f"{type(exc).__name__}: {exc}"
            self._accepting = False
            self._drain()
            log.exception("eyes: unexpected failure while opening; eyes disabled")
            self._ready.set()   # last, for the reason above
            return
        self._ready.set()
        try:
            self._loop()
        except Exception:  # noqa: BLE001 -- the last line of defence
            # The worker is a daemon thread. If it dies the eyes freeze on
            # their last colour, which is exactly what the firmware does
            # anyway; what must not happen is an unhandled exception on a
            # thread nobody is watching, unexplained.
            log.exception("eyes: writer thread died; the eyes hold their last colour")

    def _open(self) -> None:
        """Resolve, open, handshake, configure, blank, and queue the wake.

        UNTESTED UNTIL THE ROBOT except through an injected fake port: the
        real `open_serial`/`find_eyes_port` have never returned on this box.
        """
        if self._port and self._port != "auto":
            # AN EXPLICIT PORT IS OPENED WITHOUT ASKING WHAT IT IS. `auto`
            # matches USB VID:PID and therefore cannot open anything but the
            # eyes board; a named device can be any CDC-ACM node on the Pi,
            # and this process is also the one commanding the servos through
            # the SDK. Writing `RGB 0 65 170` at something else is a fault
            # with no symptom here and an unknown one there. `auto` is the
            # default for exactly this reason; the override stays because a
            # board that enumerates oddly would otherwise be unreachable, and
            # it says out loud what it is giving up.
            device = self._port
            log.warning(
                "eyes: BODY_EYES_PORT=%r is an EXPLICIT device and is opened "
                "without checking its USB id. Only `auto` (VID:PID "
                "%04x:%04x) can be sure it is the eyes board and not another "
                "CDC-ACM device on this Pi.",
                self._port, EYES_VID, EYES_PID,
            )
        else:
            device = self._find_port()
        if device is None:
            raise EyesUnavailable(
                f"no eyes board on any serial port (looked for USB "
                f"{EYES_VID:04x}:{EYES_PID:04x}; port={self._port!r})"
            )
        self._serial = self._open_port(device, self._baud, 0.3)
        self.device = device
        self.opened = True
        self._write_ok = True
        self._sleep(0.3)         # let the CDC-ACM endpoint settle after open
        self._handshake()        # best-effort; logs the firmware version
        self._configure()        # brightness/intensity/COLOR_TAU init
        # Start dark, then come up. `eyes.py:160-166` blanks here and waits
        # for a `wake()` that this shell has no greeting to trigger; see the
        # module docstring for why the wake is queued right here instead.
        self._set_tau(0.05)
        self._set_rgb((0, 0, 0))
        if self._wake_on_start:
            self._awake = True
            self._enqueue(("wake", None))
        log.info(
            "eyes: %s on %s (wake_on_start=%s, idle=%s, fade_in=%.2fs/tau=%.2f, "
            "decay=%.1fs/tau=%.2f)",
            "started" if self._wake_on_start else "started dark",
            device, self._wake_on_start, self._idle_rgb, self._fade_in_s,
            self._tau_in, self._decay_s, self._tau_out,
        )

    def _drain(self) -> None:
        """Empty the queue after a failed open, so nothing is held.

        A barrier in there is released rather than abandoned: `flush()` is a
        round trip, and a round trip that never returns because the device
        was missing would make every diagnostic that uses it hang for its
        whole timeout on the one box where the device is always missing.
        """
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                return
            if isinstance(item, tuple) and item and item[0] == "barrier":
                item[1].set()

    def _handshake(self) -> None:
        """`STATUS` and its reply. Best-effort: a silent board is still driven.

        UNTESTED UNTIL THE ROBOT: no board has ever answered this.
        """
        ser = self._serial
        if ser is None:
            return
        try:
            ser.reset_input_buffer()
            self._sleep(0.2)
            ser.write(b"STATUS\n")
            self._sleep(0.2)
            line = ser.readline().decode("utf-8", "ignore").strip()
        except Exception as exc:  # noqa: BLE001
            log.debug("eyes: handshake skipped (%s)", exc)
            return
        if "REACHY_MINI_EYES" in line:
            log.info("eyes: handshake OK (%s)", line)
        else:
            log.warning("eyes: unexpected STATUS reply %r (driving anyway)", line)

    def _configure(self) -> None:
        """Mirror the vendor client's init so colour transitions are smooth.

        "COLOR_TAU is the key: without it the firmware steps colors coarsely
        (~1 s). BRIGHTNESS 0.42 is the vendor's safety cap. ENERGY/SHIMMER 0
        keep the eyes steady (no breathing/scintillation)" (`eyes.py:277-281`).
        """
        for cmd in (
            "CFG BRIGHTNESS 0.42",
            f"INTENSITY {self._base_intensity:g}",
            "ENERGY 0.0",
            "ASYMMETRY 0.1",
            "SHIMMER 0.0",
        ):
            self._write(cmd)
        self._cur_intensity = self._base_intensity
        self._sleep(0.25)
        self._set_tau(self._tau_out)   # so the startup fade-up is gentle

    def _set_tau(self, tau: float) -> None:
        if tau != self._cur_tau:
            self._write(f"CFG COLOR_TAU {tau:g}")
            self._cur_tau = tau

    def _set_intensity(self, value: float) -> None:
        if value != self._cur_intensity:
            self._write(f"INTENSITY {value:g}")
            self._cur_intensity = value

    def _cue_intensity(self) -> None:
        """A cue (an emotion, the ember, the surfaced glow) plays at the base
        INTENSITY. A no-op unless the overheard rest left it scaled."""
        if self._cur_intensity is not None:
            self._set_intensity(self._base_intensity)

    def _rest_rgb(self) -> tuple[int, int, int]:
        """TASK 361: the awake resting colour of the current mode."""
        if self._resting_mode == RESTING_OVERHEARD:
            return self._overheard_rgb
        return self._idle_rgb

    def _rest_intensity(self) -> float:
        """TASK 361: the resting INTENSITY of the current mode. Asleep or
        surfaced the rest rules own the eyes, and they run at the base."""
        if (self._resting_mode == RESTING_OVERHEARD
                and not self._resting and not self._surfaced):
            return self._overheard_intensity
        return self._base_intensity

    def _ease_to_rest(self, tau: float) -> None:
        """The return to rest -- the decay `neutral` and every cue's revert
        use: the tau, the (rest-adjusted) mode colour, the mode's INTENSITY."""
        self._set_tau(tau)
        self._set_rgb(self._base_rgb())
        if self._cur_intensity is not None:
            self._set_intensity(self._rest_intensity())

    def _set_rgb(self, rgb: tuple[int, int, int]) -> None:
        r, g, b = rgb
        self._write(f"RGB {int(r)} {int(g)} {int(b)}")
        self.last_rgb = (int(r), int(g), int(b))

    def _set_rgb_eye(self, eye: str, rgb: tuple[int, int, int]) -> None:
        """Set one eye. `eye` is 'L' or 'R' (firmware per-eye prefix)."""
        r, g, b = rgb
        self._write(f"{eye}:RGB {int(r)} {int(g)} {int(b)}")

    def _write(self, cmd: str) -> None:
        """One line to the board. THE ONLY PLACE THIS MODULE TOUCHES THE PORT.

        Swallows everything, counts everything, logs the first failure and
        then only counts -- a device that has gone away fails every write, and
        a line per write is the whole journal. `write_errors` and
        `last_write_error` on `/status` are what a window reads instead.
        """
        ser = self._serial
        if ser is None:
            return
        try:
            ser.write((cmd + "\n").encode("utf-8"))
        except Exception as exc:  # noqa: BLE001 -- a dead LED is not an app exit
            self.write_errors += 1
            self.last_write_error = f"{type(exc).__name__}: {exc}"
            self._write_ok = False
            if not self._write_warned:
                self._write_warned = True
                log.warning(
                    "eyes: serial write failed (%s) -- the eyes will hold "
                    "their last colour. Further failures are COUNTED, not "
                    "logged: /status `eyes.write_errors` and `eyes.state` "
                    "(`fault`) carry them.",
                    exc,
                )
            return
        self.writes += 1
        # NOT sticky: a write that lands again means the device is back, and
        # the state says so. `camera.py`'s recorded reason for a non-sticky
        # stall -- a flag that can never return to `ok` stops being a
        # statement about the device and becomes one about its past.
        self._write_ok = True

    # --- the animations ---------------------------------------------------

    def _animate_wake(self) -> None:
        """'Powering on': one eye, then the other, a white pop, settle to idle.

        Carried from `eyes.py:307-335`. Runs inline on the worker, so an
        emotion arriving during it is queued and expressed after -- which is
        the old app's behaviour too.
        """
        dim_blue = (0, 30, 80)
        self._set_tau(0.2)
        self._set_rgb_eye("L", dim_blue)
        self._sleep(1.0)                 # a full second before the other eye
        self._set_rgb_eye("R", dim_blue)
        self._sleep(0.5)                 # both dim blue, brief hold
        self._write("CFG BRIGHTNESS 1.0")
        self._set_tau(0.25)
        self._set_rgb((255, 255, 255))
        self._sleep(0.25)
        self._set_tau(0.33)
        # TASK 361: settle on the MODE's colour, not a hard-coded blue.
        self._set_rgb(self._rest_rgb())
        if self._cur_intensity is not None:
            self._set_intensity(self._rest_intensity())
        steps = 10
        for i in range(1, steps + 1):
            b = 1.0 + (0.42 - 1.0) * (i / steps)
            self._write(f"CFG BRIGHTNESS {b:.3f}")
            self._sleep(1.0 / steps)

    def _base_rgb(self) -> tuple[int, int, int]:
        """The steady-state colour under the current rest state. `eyes.py:337-349`.

        Idle scaled down continuously with depth (heavy-lidded), OFF while
        resting -- but a low ~30% glow while SURFACED (the Inner Voice
        deliberating in the dark).
        """
        if self._surfaced:
            r, g, b = self._idle_rgb
            return (int(r * 0.3), int(g * 0.3), int(b * 0.3))
        if self._resting:
            return (0, 0, 0)
        # TASK 361: awake (or drowsy), the base is the MODE's colour.
        rest = self._rest_rgb()
        d = self._rest_depth
        if d <= 0.0:
            return rest
        f = max(0.0, 1.0 - 0.8 * d)
        r, g, b = rest
        return (int(r * f), int(g * f), int(b * f))

    def _blink_delay(self) -> float | None:
        """Seconds to the next heavy blink, or None (awake/surfaced/dark)."""
        d = self._rest_depth
        if self._resting or self._surfaced or d < HEAVY_BLINK_DEPTH:
            return None
        return 10.0 - 6.0 * d          # ~8 s dips early, ~4.4 s when nearly under

    def _blink(self) -> None:
        """One heavy-lidded blink. `eyes.py:358-369`."""
        base = self._base_rgb()
        if base == (0, 0, 0):
            return
        d = self._rest_depth
        self.counts["blink"] += 1
        self._set_tau(0.3)
        self._set_rgb((int(base[0] * 0.2), int(base[1] * 0.2), int(base[2] * 0.2)))
        self._sleep(0.25 + 0.85 * d)    # the eyelid gets harder to lift
        self._set_tau(0.25)
        self._set_rgb(base)

    def _loop(self) -> None:
        """Writer loop, from `eyes.py:371-445`, with a capped wait.

        Holds the base colour (idle, or its rest-dimmed/off variant) until an
        emotion arrives; on an emotion it fades in (small tau) over
        `fade_in_s`, holds for `hold_s`, then -- if no further emotion --
        decays back to base (large tau) over `decay_s`. A new emotion during
        any phase interrupts and restarts the cycle. While drowsy the loop
        also self-schedules heavy blinks between queue items.

        THE WAIT IS CAPPED AT `POLL_S` (the one change): the loop re-reads
        `_accepting` every time round, so `stop()` is bounded even when the
        queue is too full to take the `_STOP` sentinel.
        """
        revert_at: float | None = None
        blink_at: float | None = None
        while self._accepting:
            now = time.monotonic()
            deadlines = [x for x in (revert_at, blink_at) if x is not None]
            timeout = POLL_S if not deadlines else max(
                0.0, min(min(deadlines) - now, POLL_S)
            )
            try:
                item = self._q.get(timeout=timeout)
            except queue.Empty:
                now = time.monotonic()
                if revert_at is not None and now >= revert_at:
                    # fade-in window elapsed -- slow-decay back to base, the
                    # MODE's colour and INTENSITY (TASK 361).
                    self._ease_to_rest(self._tau_out)
                    revert_at = None
                if blink_at is not None and now >= blink_at:
                    if revert_at is None:           # never blink through a hold
                        self._blink()
                    delay = self._blink_delay()
                    blink_at = None if delay is None else time.monotonic() + delay
                continue
            if item is _STOP:
                return
            kind, arg = item
            if kind in ("ember", "surface") or (
                kind == "emotion" and arg in self._colors
            ):
                # TASK 356/361: a cue runs at the base INTENSITY, and its
                # revert returns to the mode's. A no-op write-wise unless the
                # overheard rest left it scaled. An unknown emotion --
                # `neutral` among them -- changes nothing on the device.
                self._cue_intensity()
            if kind == "barrier":
                # `flush()`'s round trip. Does nothing to the device; it is
                # here so a caller can know the queue ahead of it is done.
                arg.set()
            elif kind == "wake":
                self.counts["wake"] += 1
                self._animate_wake()
                revert_at = None
            elif kind == "idle":
                self.counts["idle"] += 1
                self._ease_to_rest(self._tau_out)
                revert_at = None
            elif kind == "rest":
                self.counts["rest"] += 1
                # New depth/resting state -- ease onto the (dimmer) base and
                # (re)schedule the heavy blinks for this drowsiness.
                if revert_at is None:
                    self._ease_to_rest(self._tau_out)
                delay = self._blink_delay()
                blink_at = None if delay is None else time.monotonic() + delay
            elif kind == "ember":
                # A stir while resting: a brief faint glow through the dark --
                # "it heard that" -- then back to the base (off).
                self.counts["rest"] += 1
                self._set_tau(0.1)
                r, g, b = self._idle_rgb
                self._set_rgb((int(r * 0.35), int(g * 0.35), int(b * 0.35)))
                revert_at = time.monotonic() + 1.0
            elif kind == "surface":
                # The Inner Voice deliberating: a low steady glow up through
                # the dark, HELD (no blinks) until settle/wake moves the base.
                self.counts["rest"] += 1
                self._set_tau(0.4)
                self._set_rgb(self._base_rgb())
                revert_at = None
                blink_at = None
            elif kind == "rouse":
                # Wake from a doze: quick fade-up to the (now-awake) base.
                # TASK 361: to the MODE's colour and INTENSITY.
                self.counts["rest"] += 1
                self._ease_to_rest(0.15)
                revert_at = None
                blink_at = None
            elif kind == "resting":
                # TASK 361: the mode changed (an edge; `set_resting` drops
                # repeats). Asleep or surfaced the rest rules own the eyes and
                # the mode shows on waking; in a cue's hold the cue's revert
                # lands on the new mode. Otherwise ease there now.
                if self._resting or self._surfaced or revert_at is not None:
                    continue
                self._ease_to_rest(self._tau_out)
            elif kind == "emotion":
                rgb = self._colors.get(arg)
                if rgb is None:
                    # Unknown emotion -- leave the eyes as they are. Should be
                    # unreachable: `EMOTION_RGB`'s keys are asserted equal to
                    # the specs' keys, which are the wire's enum. Counted for
                    # the reason every "should be unreachable" here is.
                    self.counts["unknown_emotion"] += 1
                    continue
                self.counts["emotion"] += 1
                self.last_emotion = arg
                self._set_tau(self._tau_in)
                self._set_rgb(rgb)
                # Fade in, then hold at the colour before the decay kicks in.
                # A new emotion during the hold or the decay interrupts and
                # restarts the cycle.
                revert_at = time.monotonic() + self._fade_in_s + self._hold_s


__all__ = [
    "BASE_INTENSITY",
    "OVERHEARD_INTENSITY_SCALE",
    "RESTING_IDLE",
    "RESTING_MODES",
    "RESTING_OVERHEARD",
    "RESTING_UNKNOWN",
    "EYES_PID",
    "EYES_VID",
    "EMOTION_RGB",
    "IDLE_RGB",
    "JOIN_TIMEOUT_S",
    "POLL_S",
    "QUEUE_MAX",
    "EyesController",
    "EyesUnavailable",
    "find_eyes_port",
    "open_serial",
    "overheard_rgb_default",
    "parse_overheard",
    "parse_rgb",
]
