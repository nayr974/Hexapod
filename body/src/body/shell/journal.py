"""A journald datagram writer, by hand, because stdout cannot carry identity.

WHY THIS FILE EXISTS AT ALL (Pi-side list item 8, results 37 B.1.2)

  The daemon does not give the app a pipe to journald. `manager.py:203-208`
  starts it with `stdout=PIPE, stderr=PIPE` and `:239-263` reads it line by
  line and RE-EMITS every line through the daemon's own logger. The outcome
  was measured: all 95,537 unit entries this boot carry
  `SYSLOG_IDENTIFIER=daemon_launcher.sh`, `_COMM=python`, `_PID=925` -- the
  daemon's pid, not the app's. So no child app can ever get its own
  identifier or pid THROUGH STDOUT, however it formats the line. The only
  way to be found by `journalctl -t` and `_PID` is to write to
  `/run/systemd/journal/socket` directly.

  That is allowed without sudo: the socket is `srw-rw-rw-` (B.1.2, verified),
  and the app's cgroup is `0::/system.slice/reachy-mini-daemon.service`, so a
  direct write still answers `journalctl -u reachy-mini-daemon.service`. The
  fields the kernel attaches from the socket credentials -- `_PID`, `_UID`,
  `_GID`, `_COMM`, `_EXE`, `_CMDLINE`, `_SYSTEMD_CGROUP` -- are the APP's,
  because the app is the one holding the socket. That is the whole fix.

  And it has to be hand-rolled: "neither `systemd` nor `cysystemd` is
  importable in apps_venv" (B.1.2, `ModuleNotFoundError` for both, recorded
  in `bench/37/gx10-1/partB/23-cgroup-env.txt`).

THE WIRE FORMAT (systemd's Native Journal Protocol)

  One datagram per entry. Inside it, one field per line:

      KEY=value\\n                     when the value has no newline
      KEY\\n<8-byte LE length>value\\n   when it does

  The binary form is the only way to send a traceback, and getting it wrong
  is silent: journald drops a malformed datagram and says nothing. The test
  parses a real datagram back off a real AF_UNIX socket rather than
  asserting on the bytes this module produced, so a wrong length field is a
  test failure and not a quiet absence in the journal.

IT DEGRADES, IT NEVER RAISES

  gx10-1 has no `/run/systemd/journal/socket` reachable to this process in
  the way the Pi does, and a box where the socket is missing is exactly where
  this code is developed and tested. A logger that raised there would make
  the app untestable; a logger that raised on the ROBOT would take the robot
  down for a log line. So every failure path ends in "write the line to
  stdout instead, latch, say so once" -- and the daemon then picks the line
  up off the pipe under its own identity, which is the behaviour of the old
  app and therefore never worse than it.
"""

from __future__ import annotations

import logging
import os
import socket
import struct
import sys
import threading
import time

#: syslog priorities, RFC 5424, as journald wants them in PRIORITY.
PRIORITY_BY_LEVEL: dict[int, int] = {
    logging.CRITICAL: 2,
    logging.ERROR: 3,
    logging.WARNING: 4,
    logging.INFO: 6,
    logging.DEBUG: 7,
}

DEFAULT_SOCKET = "/run/systemd/journal/socket"

#: One datagram has to fit in the socket buffer. systemd's own client falls
#: back to a sealed memfd passed by SCM_RIGHTS when it does not; this writer
#: truncates the message instead and says so in the entry, because a memfd
#: fallback is a hundred lines to carry a log line that is already too long
#: to read. 48 KiB is ~six times the longest line the deployed app emits
#: (the mic-health line in B.1.2's `22-journal-identity.txt` is 310 bytes).
MAX_MESSAGE_BYTES = 48 * 1024

TRUNCATION_MARK = b"\n[truncated by body.shell.journal]"


def encode_field(key: str, value: str | bytes) -> bytes:
    """One field, in whichever of the two forms the value needs.

    `key` is upper-cased and must be `[A-Z0-9_]` with no leading underscore:
    journald reserves the leading-underscore namespace for the trusted fields
    it attaches itself, and it DROPS a whole entry that tries to set one. A
    bad key is raised on here rather than silently dropped there.
    """
    name = key.upper()
    if not name or name[0] == "_" or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"not a journald field name: {key!r}")
    if not name[0].isalpha():
        raise ValueError(f"journald field names start with a letter: {key!r}")
    raw = value.encode("utf-8", "replace") if isinstance(value, str) else value
    if b"\n" in raw:
        return name.encode("ascii") + b"\n" + struct.pack("<Q", len(raw)) + raw + b"\n"
    return name.encode("ascii") + b"=" + raw + b"\n"


def encode_entry(fields: dict[str, str | bytes]) -> bytes:
    """A whole datagram: the fields in the order given."""
    return b"".join(encode_field(k, v) for k, v in fields.items())


class JournalWriter:
    """Datagrams to journald, with stdout as the fallback that always works.

    Not a `logging.Handler` on purpose: the handler below owns the logging
    integration, and this owns the socket, so the socket can be tested with
    no logging machinery in the picture.
    """

    def __init__(
        self,
        identifier: str,
        *,
        socket_path: str = DEFAULT_SOCKET,
        stream=None,
        max_message_bytes: int = MAX_MESSAGE_BYTES,
    ) -> None:
        self.identifier = identifier
        self.socket_path = socket_path
        self.stream = stream if stream is not None else sys.stdout
        self.max_message_bytes = max_message_bytes
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        #: True once the socket has been given up on. Latched: a robot that
        #: lost journald mid-run does not retry it on every line.
        self.degraded = False
        self.degraded_reason: str | None = None
        self.sent = 0
        self.fell_back = 0
        self._open()

    # -- the socket ---------------------------------------------------------

    def _open(self) -> None:
        if not os.path.exists(self.socket_path):
            self._degrade(f"no socket at {self.socket_path}")
            return
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            sock.setblocking(False)
            # Connect once so every send is a plain send() and a journald
            # that went away surfaces as ECONNREFUSED on the next line
            # instead of being swallowed by an unconnected sendto().
            sock.connect(self.socket_path)
            self._sock = sock
        except OSError as exc:
            self._degrade(f"{type(exc).__name__}: {exc}")

    def _degrade(self, reason: str) -> None:
        if self.degraded:
            return
        self.degraded = True
        self.degraded_reason = reason
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None
        self._write_stream(
            f"[body.shell.journal] journald unavailable ({reason}); "
            f"logging to stdout under the daemon's identity instead"
        )

    def _write_stream(self, line: str) -> None:
        try:
            self.stream.write(line.rstrip("\n") + "\n")
            self.stream.flush()
        except Exception:  # noqa: BLE001 -- a broken stdout must not raise here
            pass

    # -- the entry ----------------------------------------------------------

    def send(self, message: str, priority: int = 6, **fields: str | bytes) -> bool:
        """One entry. True when journald took it, False when stdout did.

        Never raises. That is the contract this class is built around: a log
        line is not worth an app exit, and an app that exits is not restarted
        (results 37 B.1.5 -- `monitor_process` sets DONE/ERROR, releases the
        lock and stops; the unit's `Restart=on-failure` covers the daemon).
        """
        raw = message.encode("utf-8", "replace")
        if len(raw) > self.max_message_bytes:
            raw = raw[: self.max_message_bytes - len(TRUNCATION_MARK)] + TRUNCATION_MARK
        entry: dict[str, str | bytes] = {
            "MESSAGE": raw,
            "PRIORITY": str(int(priority)),
            "SYSLOG_IDENTIFIER": self.identifier,
        }
        for key, value in fields.items():
            if value is None:
                continue
            entry[key] = value
        try:
            payload = encode_entry(entry)
        except ValueError:
            # A caller's structured field was not a legal name. The line is
            # worth more than the field: drop the extras and send the message.
            payload = encode_entry(
                {
                    "MESSAGE": raw,
                    "PRIORITY": str(int(priority)),
                    "SYSLOG_IDENTIFIER": self.identifier,
                }
            )
        with self._lock:
            if not self.degraded and self._sock is not None:
                try:
                    self._sock.send(payload)
                    self.sent += 1
                    return True
                except OSError as exc:
                    self._degrade(f"{type(exc).__name__}: {exc}")
            self.fell_back += 1
        self._write_stream(f"{self.identifier}: {message}")
        return False

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                finally:
                    self._sock = None


class JournalHandler(logging.Handler):
    """`logging` -> `JournalWriter`, with the structured fields journald likes.

    `CODE_FILE`/`CODE_LINE`/`CODE_FUNC` are the names `journalctl -o verbose`
    already shows for anything written by systemd's own client, so a line
    from this app reads the same way as a line from the daemon.
    """

    def __init__(self, writer: JournalWriter) -> None:
        super().__init__()
        self.writer = writer

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            priority = PRIORITY_BY_LEVEL.get(record.levelno, 6)
            fields: dict[str, str | bytes] = {
                "CODE_FILE": record.pathname,
                "CODE_LINE": str(record.lineno),
                "CODE_FUNC": record.funcName,
                "LOGGER": record.name,
                "THREAD_NAME": record.threadName or "",
                "BODY_LEVEL": record.levelname,
            }
            for key, value in getattr(record, "journal_fields", {}).items():
                fields[key] = value
            self.writer.send(message, priority, **fields)
        except Exception:  # noqa: BLE001 -- logging never takes the app down
            self.handleError(record)


def install(
    identifier: str,
    *,
    socket_path: str = DEFAULT_SOCKET,
    level: str = "INFO",
    stream=None,
    logger: logging.Logger | None = None,
) -> JournalWriter:
    """Point the root logger (or `logger`) at journald under `identifier`.

    Returns the writer so the caller can put `degraded` on its own status
    surface: "the journal writer fell back" is a fact about the run and
    belongs where the run is read, not only in the line that said it.
    """
    writer = JournalWriter(identifier, socket_path=socket_path, stream=stream)
    handler = JournalHandler(writer)
    handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
    target = logger if logger is not None else logging.getLogger()
    for old in list(target.handlers):
        target.removeHandler(old)
    target.addHandler(handler)
    target.setLevel(getattr(logging, level.upper(), logging.INFO))
    return writer


def monotonic_us() -> int:
    """`CLOCK_MONOTONIC` in microseconds, journald's own unit for it."""
    return int(time.monotonic() * 1_000_000)
