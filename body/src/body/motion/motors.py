"""Each motor's hardware error flags, as the daemon gives them (brief 655).

WHAT THE SDK EXPOSES, READ IN ITS SOURCE (`reachy_mini` 1.14.0, the version
on the Pi per `motion/sdk.py`; the wheel read on gx10-2, never imported):

  * `ReachyMini` (`reachy_mini/reachy_mini.py`) has no motor-error and no
    motor-temperature method. Its one temperature is the IMU's
    (`ReachyMini.imu["temperature"]`, `reachy_mini.py:307`), the board's.
  * The daemon status the client receives (`io/ws_client.py:256`
    `get_status()` -> `DaemonStatus`, `io/protocol.py:165`) carries
    `backend_status: RobotBackendStatus` (`io/protocol.py:68`): `ready`,
    `motor_control_mode`, `last_alive`, `control_loop_stats` (loop rate,
    worst interval, a bus read-error COUNT) and `error`. No per-motor field.
  * The REST API's `/api/motors/status` (`daemon/app/routers/motors.py:30`)
    is the control mode alone; `/api/state/full` (`routers/state.py:88`) is
    poses, joints, DoA and the IMU.
  * The flags ARE read, by the daemon itself: `RobotBackend.
    read_hardware_errors()` (`daemon/backend/robot/backend.py:688`) reads
    each motor's Hardware Error Status register once a second (`:325-335`)
    and decodes bits 0, 2, 4, 5 to "Input Voltage Error", "Overheating
    Error", "Electrical Shock Error", "Overload Error" (`:697`). The result
    goes ONLY to its log, one ERROR line per motor per second:
    `Motor 'right_antenna' hardware errors: ['Overheating Error']` (`:333`).
  * And the daemon's API serves that log: `GET /logs/ws/daemon`
    (`daemon/app/routers/logs.py:15`, mounted on the wireless daemon,
    `daemon/app/main.py:345-349`) streams its own journal, the last 100
    lines of this boot then follow mode, one text message per line.

So THE FLAGS ARE READ FROM THE DAEMON'S LOG STREAM, the one place its API
gives them, and from nowhere else: the body sends no packet of its own on the
motor bus (the daemon's own `async_read_raw_bytes` / `write_raw_packet` are
never called from here). NO TEMPERATURE IS EXPOSED -- the daemon never reads
the servos' Present Temperature register -- so none is reported; the
"Overheating Error" flag is the servo's own verdict that it passed its limit,
and it is the one heat reading there is.

A motor's flags STAND while the daemon keeps logging them: it re-reads every
second, so a flag not seen for `STALE_S` has cleared (or the daemon stopped
checking, which `connected` and the line count tell apart). Never raises.
"""

from __future__ import annotations

import ast
import datetime as _dt
import logging
import re
import threading
import time
from typing import Any
from urllib.parse import urlsplit

log = logging.getLogger("body.motion.motors")

#: `daemon/app/routers/logs.py:15` (prefix `/logs`, route `/ws/daemon`).
DAEMON_LOG_PATH = "/logs/ws/daemon"
#: `daemon/backend/robot/backend.py:333`, the daemon's one spelling.
LINE_RE = re.compile(r"Motor '(?P<motor>[^']+)' hardware errors: (?P<flags>\[[^\]]*\])")
#: The daemon checks once a second (`hardware_error_check_frequency` 1.0,
#: `backend.py:41`); a flag unseen for five checks has cleared.
STALE_S = 5.0
#: Reconnect pacing after the stream drops or refuses.
RETRY_MIN_S = 2.0
RETRY_MAX_S = 30.0
#: Where the record says what the reading is, on the wire and on `/status`.
SOURCE = "daemon_log"


def daemon_log_url(daemon_base: str) -> str:
    """`http://127.0.0.1:8000` -> `ws://127.0.0.1:8000/logs/ws/daemon`."""
    parts = urlsplit(daemon_base or "")
    scheme = "wss" if parts.scheme == "https" else "ws"
    return f"{scheme}://{parts.netloc}{DAEMON_LOG_PATH}"


def parse_line(line: str) -> tuple[float | None, str, list[str]] | None:
    """`(when, motor, flags)` for one daemon line naming a motor's errors.

    `when` is the journal's own stamp (`journalctl --output short-iso`, the
    line's first word) so the 100-line backlog a connect replays is dated as
    it was logged, not as it arrived; None when that word is not a time.
    """
    if not isinstance(line, str):
        return None
    match = LINE_RE.search(line)
    if match is None:
        return None
    try:
        flags = ast.literal_eval(match.group("flags"))
    except (ValueError, SyntaxError):
        return None
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        return None
    when: float | None = None
    head = line.split(None, 1)[0] if line.strip() else ""
    try:
        when = _dt.datetime.fromisoformat(head).timestamp()
    except ValueError:
        when = None
    return when, match.group("motor"), [f for f in flags if f]


class MotorErrors:
    """The table: which motor last reported which flags, and when."""

    def __init__(self, clock: Any = time.time, *, stale_s: float = STALE_S) -> None:
        self.clock = clock
        self.stale_s = float(stale_s)
        self._lock = threading.Lock()
        self._seen: dict[str, tuple[float, list[str]]] = {}
        self.connected = False
        self.reports = 0
        self.lines = 0
        self.connects = 0
        self.stream_errors = 0
        self.last_stream_error: str | None = None

    def note_line(self, line: str, *, now: float | None = None) -> bool:
        """One line off the stream. True when it named a motor's flags."""
        at = self.clock() if now is None else float(now)
        with self._lock:
            self.lines += 1
            got = parse_line(line)
            if got is None:
                return False
            when, motor, flags = got
            stamp = at if when is None else min(when, at)
            previous = self._seen.get(motor)
            if previous is None or stamp >= previous[0]:
                self._seen[motor] = (stamp, flags)
            self.reports += 1
            return True

    def errors(self, *, now: float | None = None) -> dict[str, list[str]]:
        """The flags standing now: each motor seen within `stale_s`."""
        at = self.clock() if now is None else float(now)
        with self._lock:
            return {motor: list(flags) for motor, (seen, flags) in sorted(self._seen.items())
                    if flags and at - seen <= self.stale_s}

    def detail(self, *, now: float | None = None) -> dict[str, Any]:
        """`status.motor_detail` (contract 3.10, brief 655)."""
        at = self.clock() if now is None else float(now)
        standing = self.errors(now=at)
        with self._lock:
            return {
                "source": SOURCE,
                "connected": self.connected,
                "errors": standing,
                "reports": self.reports,
                "lines": self.lines,
                "connects": self.connects,
                "stream_errors": self.stream_errors,
                "last_stream_error": self.last_stream_error,
            }


class MotorErrorWatch(threading.Thread):
    """Reads the daemon's log stream into a `MotorErrors`. Never raises.

    UNTESTED UNTIL THE ROBOT: the connect to the daemon's `/logs/ws/daemon`
    (read in the Pi's SDK source, never made from a GX10). What IS tested is
    the parse, the table and the frame field, against a faked stream.
    """

    def __init__(self, url: str, *, table: MotorErrors | None = None,
                 connect: Any = None) -> None:
        super().__init__(name="body-motor-errors", daemon=True)
        self.url = url
        self.table = table or MotorErrors()
        if connect is None:
            from ..shell import wsclient

            connect = wsclient.connect
        self._connect = connect
        self._stopping = threading.Event()
        self._ws: Any = None

    def run(self) -> None:
        delay = RETRY_MIN_S
        while not self._stopping.is_set():
            try:
                ws = self._connect(self.url, timeout=5.0)
            except Exception as exc:  # noqa: BLE001 -- counted, retried
                self._fault(f"connect: {type(exc).__name__}: {exc}")
            else:
                self._ws = ws
                self.table.connected = True
                self.table.connects += 1
                delay = RETRY_MIN_S
                try:
                    while not self._stopping.is_set():
                        line = ws.recv()
                        if line:
                            self.table.note_line(line)
                except Exception as exc:  # noqa: BLE001 -- the stream ended
                    if not self._stopping.is_set():
                        self._fault(f"stream: {type(exc).__name__}: {exc}")
                finally:
                    self.table.connected = False
                    self._ws = None
                    try:
                        ws.close()
                    except Exception:  # noqa: BLE001
                        pass
            self._stopping.wait(delay)
            delay = min(RETRY_MAX_S, delay * 2.0)

    def _fault(self, words: str) -> None:
        first = self.table.stream_errors == 0
        self.table.stream_errors += 1
        self.table.last_stream_error = words[:200]
        (log.warning if first else log.debug)(
            "motor errors: the daemon's log stream %s (%s); retried, the "
            "flags read as not connected meanwhile", self.url, words)

    def stop(self) -> None:
        """An `Event.set()` and a close; no join."""
        self._stopping.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass


__all__ = [
    "DAEMON_LOG_PATH",
    "LINE_RE",
    "SOURCE",
    "STALE_S",
    "MotorErrorWatch",
    "MotorErrors",
    "daemon_log_url",
    "parse_line",
]
