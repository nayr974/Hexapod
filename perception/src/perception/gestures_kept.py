"""Brief 802 Part A: the guided gesture session's capture. An instrument, not a sense.

Ryan, 2026-12-04, on gestures: "the gestures make more sense against a pose
model I would think? are we recording them for that use as well?" -- and "yes,
let's set it up". The console's Yardstick page runs a guided session (one
prompt at a time; `brain/console/gestures.py`), so the labels come from the
script; this module keeps the frames those labels are scored on. Decision 348
stands: NO live pose or gesture event is built. This is capture for a later
bench (802 Part B), nothing the robot acts on.

WHAT IS KEPT. For the whole session, EVERY frame perception receives, at the
size and rate it receives them: the shell's JPEG exactly as it arrived
(`Frame.payload`, before any decode or downscale), with no pacing, one file a
frame, and one `frames.jsonl` line a frame with its receive time on this box
(`received_at`, `Frame.arrived_at`), its capture time (`captured_at`: the
arrival less the shell's `X-Frame-Age-Ms`, a subtraction inside one host,
null when the shell served no age), its ETag and seq. Under
`<root>/<UTC day of the start>/<session>/`, every directory mode 700 and every
file 600; the root (`~/bench-archive/perception/gestures`) is beside 781's
`scenes/`, never under the repo or a `bench/` dir, and outside 781's two-day
ring (that ring empties `scenes/<day>/` only). Nothing here evicts, views,
copies or sends a frame anywhere.

WHICH FRAMES. The session is the console's one control row,
`state.yardstick.gestures` (`{session, day, started_at, bound_s, stopped_at,
ended_by}`), read by this module's own reader thread on its own store-socket
client every `POLL_S` (the pose reader's shape, BRIEF 393 (2)); the tick never
reads the store for it. A frame is the session's when it was RECEIVED in
`[started_at, end)`, `end` being the stop, else `started_at + bound_s`; both
times are this box's wall clock (the console and perception share gx10-1).
The reader sees the row up to `POLL_S` late, so the tick keeps a short ring of
the frames it received (references to bytes it already holds, `RING_S`
seconds, at most `RING_MAX`), and opening a session takes the ring's frames
received since the start; a frame received after the end is never kept, and
the session is closed only `CLOSE_GRACE_S` past its end, so a frame received
just before the stop and offered just after is still taken. The stop is seen
up to a poll late too, so at the close the writer takes back the frames it
wrote that were received at or after the stop (its own files and lines only,
counted as `trimmed_after_stop`): the kept set is `[started_at, end)` exactly.

THE BOUND exists so a forgotten session cannot fill the disk, and it is
enforced HERE as well as by the console: `MAX_BOUND_S` caps whatever the row
says. At the measured ~190 KB a frame and 6-9 fresh frames a second
(gx10-1, 2026-12-05) a 300 s session is roughly 0.35-0.5 GB.

OFF THE TICK. `offer` is the tick's only call: one ring append under a lock
and, while a session is open, one `put_nowait` to a bounded queue
(`QUEUE_MAX`) a writer thread drains. A full queue DROPS the frame and counts
it (per session and in total); it never blocks the tick, and the count is on
the session's `capture.json` and in the log. An offer that raises is counted
and swallowed. The session's `capture.json` is written at its open and again
at its close (frames, bytes, dropped, how late the reader opened it).

ONE SETTING ENDS IT: `PERCEPTION_GESTURES_KEPT=0` (default on).
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import os
import pathlib
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_DIR = "~/bench-archive/perception/gestures"
DIR_ENV = "PERCEPTION_GESTURES_DIR"
ENABLE_ENV = "PERCEPTION_GESTURES_KEPT"
#: The console's control row (`brain/console/gestures.py`, `CONTROL_KEY`).
CONTROL_KEY = "yardstick.gestures"
#: The console's session id shape; anything else is refused before a path is made.
SESSION_RE = re.compile(r"^g-\d{8}T\d{6}Z$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
#: The bound's ceiling here, whatever the row says (the console's own maximum).
MAX_BOUND_S = 900.0
BOUND_WHY = ("a session ends by itself at its bound so a forgotten session cannot "
             "fill the disk")
#: The reader's period: the start is seen at most this late, and the ring
#: covers it several times over.
POLL_S = 0.5
RING_S = 5.0
RING_MAX = 128
#: About 14 s of frames at 9 Hz; at ~190 KB a frame, at most ~25 MB held.
QUEUE_MAX = 128
CLOSE_GRACE_S = 0.5
FRAMES = "frames.jsonl"
RECORD = "capture.json"
CLOSE_TIMEOUT_S = 5.0


def gestures_dir_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return str(pathlib.Path(env.get(DIR_ENV) or DEFAULT_DIR).expanduser())


def enabled_from_env(env: Any = None) -> bool:
    env = os.environ if env is None else env
    value = str(env.get(ENABLE_ENV, "1")).strip().lower()
    return value not in ("0", "off", "false", "no", "")


@dataclass
class _Entry:
    received_at: float
    captured_at: float | None
    frame_age_ms: float | None
    recv_ts: str
    etag: str | None
    seq: int | None
    payload: bytes


@dataclass
class _Session:
    session: str
    day: str
    started_at: float
    end_at: float
    ended_by: str | None
    bound_s: float
    opened_at: float
    frames: int = 0
    bytes: int = 0
    dropped: int = 0
    failures: int = 0
    queued: int = 0
    ring_short: bool = False
    first_received_at: float | None = None
    last_received_at: float | None = None
    closed: bool = False
    seq: int = 0
    trimmed: int = 0
    #: (received_at, file, bytes) of every frame written, for the trim at the end.
    written: list[tuple[float, str, int]] = field(default_factory=list)
    #: receive times of the frames a full queue dropped, so a drop after a
    #: stop the reader had not yet seen is not counted against the session.
    dropped_at: list[float] = field(default_factory=list)

    def holds(self, at: float) -> bool:
        return self.started_at <= at < self.end_at


@dataclass
class CaptureCounters:
    offered: int = 0
    queued: int = 0
    dropped: int = 0
    written: int = 0
    bytes_written: int = 0
    failures: int = 0
    offer_failures: int = 0
    reads: int = 0
    read_errors: int = 0
    refused_rows: int = 0
    sessions: int = 0
    offer_ms_max: float = 0.0


class GestureCapture:
    """Built by `tick.gesture_capture_for` for the deployed path only (never a
    record or a replay), handed to `PerceptionTick(capture=)`."""

    def __init__(self, root: str | os.PathLike[str] | None = None, *,
                 get: Callable[[str, str], Any],
                 close_get: Callable[[], Any] | None = None,
                 wall: Callable[[], float] = time.time,
                 enabled: bool = True, poll_s: float = POLL_S,
                 ring_s: float = RING_S, queue_max: int = QUEUE_MAX,
                 start_threads: bool = True) -> None:
        self.root = (str(pathlib.Path(root).expanduser()) if root is not None
                     else gestures_dir_from_env())
        self._get = get
        self._close_get = close_get
        self._wall = wall
        self.enabled = bool(enabled)
        self.poll_s = max(0.05, float(poll_s))
        self.ring_s = float(ring_s)
        self.start_threads = bool(start_threads)
        self._ring: deque[_Entry] = deque(maxlen=RING_MAX)
        self._lock = threading.Lock()
        self._open: _Session | None = None
        #: The newest session seen (open or ended), so an ended one is not reopened.
        self._last: _Session | None = None
        self._queue: queue.Queue[tuple[str, _Session, _Entry | None] | None] = (
            queue.Queue(maxsize=int(queue_max)))
        self._writer: threading.Thread | None = None
        self._reader: threading.Thread | None = None
        self._stop = threading.Event()
        self._closed = False
        #: With no writer thread (tests), the open and close records wait here
        #: and `drain` writes them after the frames.
        self._pending: deque[tuple[str, _Session, _Entry | None]] = deque()
        self._refused: tuple[Any, Any] | None = None
        self.counters = CaptureCounters()

    # ---- the tick's side -------------------------------------------------

    def offer(self, frame: Any) -> None:
        """One fresh frame, as received. Never raises, never waits."""
        t0 = time.perf_counter()
        try:
            self._offer(frame)
        except Exception:  # noqa: BLE001 -- never into the tick
            self.counters.offer_failures += 1
            log.warning("perception.gestures_kept: an offer failed", exc_info=True)
        ms = (time.perf_counter() - t0) * 1000.0
        if ms > self.counters.offer_ms_max:
            self.counters.offer_ms_max = ms

    def _offer(self, frame: Any) -> None:
        if not self.enabled or self._closed:
            return
        payload = getattr(frame, "payload", None)
        if not payload:
            return
        at = float(getattr(frame, "arrived_at", 0.0) or self._wall())
        age = getattr(frame, "frame_age_ms", None)
        entry = _Entry(received_at=at,
                       captured_at=None if age is None else at - float(age) / 1000.0,
                       frame_age_ms=None if age is None else float(age),
                       recv_ts=str(getattr(frame, "recv_ts", "") or ""),
                       etag=getattr(frame, "etag", None), seq=getattr(frame, "seq", None),
                       payload=payload)
        self.counters.offered += 1
        with self._lock:
            ring = self._ring
            ring.append(entry)
            while ring and ring[0].received_at < at - self.ring_s:
                ring.popleft()
            session = self._open
            if session is not None and session.holds(at):
                self._put(session, entry)

    def _put(self, session: _Session, entry: _Entry) -> None:
        """Under the lock. A full queue drops and counts; nothing waits."""
        try:
            self._queue.put_nowait(("frame", session, entry))
        except queue.Full:
            session.dropped += 1
            session.dropped_at.append(entry.received_at)
            self.counters.dropped += 1
            return
        session.queued += 1
        self.counters.queued += 1

    # ---- the reader's side -----------------------------------------------

    def poll(self) -> None:
        """Read the control row once and open or close a session. The reader
        thread calls this every `poll_s`; tests call it directly."""
        if not self.enabled or self._closed:
            return
        now = float(self._wall())
        self.counters.reads += 1
        try:
            row = self._get("state", CONTROL_KEY)
        except Exception as exc:  # noqa: BLE001 -- a failed read costs a poll
            self.counters.read_errors += 1
            log.debug("perception.gestures_kept: the control read failed: %s", exc)
            row = None
            self._close_if_due(now, None)
            return
        body = (row or {}).get("json") if isinstance(row, dict) else None
        want = self._parse(body) if isinstance(body, dict) else None
        self._close_if_due(now, want)
        if want is None:
            return
        last = self._last
        if last is not None and last.session == want["session"]:
            if not last.closed and (want["end_at"] < last.end_at):
                with self._lock:
                    last.end_at = want["end_at"]
                    last.ended_by = want["ended_by"]
            self._close_if_due(now, want)
            return
        if now >= want["end_at"] + CLOSE_GRACE_S:
            return              # an ended session this process never opened
        self._begin(want, now)

    def _parse(self, body: dict[str, Any]) -> dict[str, Any] | None:
        sid, day = body.get("session"), body.get("day")
        start, bound = body.get("started_at"), body.get("bound_s")
        stopped = body.get("stopped_at")
        ok = (isinstance(sid, str) and SESSION_RE.match(sid) is not None
              and isinstance(day, str) and DAY_RE.match(day) is not None
              and _num(start) and _num(bound) and float(bound) > 0
              and (stopped is None or _num(stopped)))
        if not ok:
            key = (sid, start)
            if self._refused != key:
                self._refused = key
                self.counters.refused_rows += 1
                log.warning("perception.gestures_kept: the control row is not the "
                            "console's shape; nothing is kept (session %r)", str(sid)[:40])
            return None
        start = float(start)
        end = start + min(float(bound), MAX_BOUND_S)
        ended_by = None
        if stopped is not None and float(stopped) < end:
            end, ended_by = max(start, float(stopped)), str(body.get("ended_by") or "stop")
        return {"session": sid, "day": day, "started_at": start, "end_at": end,
                "ended_by": ended_by, "bound_s": min(float(bound), MAX_BOUND_S)}

    def _begin(self, want: dict[str, Any], now: float) -> None:
        session = _Session(session=want["session"], day=want["day"],
                           started_at=want["started_at"], end_at=want["end_at"],
                           ended_by=want["ended_by"], bound_s=want["bound_s"],
                           opened_at=now)
        self.counters.sessions += 1
        self._submit(("open", session, None))
        with self._lock:
            prior = self._open
            if prior is not None and not prior.closed:
                prior.end_at = min(prior.end_at, session.started_at)
            ring = list(self._ring)
            session.ring_short = bool(ring) and ring[0].received_at > session.started_at \
                and now - session.started_at > self.ring_s
            for entry in ring:
                if session.holds(entry.received_at):
                    self._put(session, entry)
            self._open = session
            self._last = session
        if prior is not None and not prior.closed:
            self._finish(prior)
        log.info("perception.gestures_kept: session %s open, %.0f s bound, opened %.2f s "
                 "after its start", session.session, session.bound_s,
                 now - session.started_at)

    def _close_if_due(self, now: float, want: dict[str, Any] | None) -> None:
        session = self._open
        if session is None:
            return
        if want is not None and want["session"] == session.session \
                and want["end_at"] < session.end_at:
            with self._lock:
                session.end_at = want["end_at"]
                session.ended_by = want["ended_by"]
        if now < session.end_at + CLOSE_GRACE_S:
            return
        with self._lock:
            if self._open is session:
                self._open = None
        self._finish(session)

    def _finish(self, session: _Session) -> None:
        if session.closed:
            return
        session.closed = True
        if session.ended_by is None:
            session.ended_by = "bound"
        self._submit(("finish", session, None))

    def _submit(self, item: tuple[str, _Session, _Entry | None]) -> None:
        """The reader's own records: these may wait (off the tick)."""
        if not self.start_threads:
            self._pending.append(item)
            return
        self._ensure_threads()
        try:
            self._queue.put(item, timeout=CLOSE_TIMEOUT_S)
        except queue.Full:
            self.counters.failures += 1
            log.warning("perception.gestures_kept: the writer did not take the %s record "
                        "of %s in %.0f s", item[0], item[1].session, CLOSE_TIMEOUT_S)

    def _ensure_threads(self) -> None:
        if self._writer is None or not self._writer.is_alive():
            self._writer = threading.Thread(target=self._write_loop,
                                            name="gestures-kept", daemon=True)
            self._writer.start()

    def start(self) -> None:
        """The deployed build: the reader thread (and the writer with it)."""
        if not self.enabled or not self.start_threads or self._reader is not None:
            return
        self._ensure_threads()
        self._reader = threading.Thread(target=self._read_loop, name="gestures-read",
                                        daemon=True)
        self._reader.start()

    def _read_loop(self) -> None:
        while not self._stop.wait(self.poll_s):
            try:
                self.poll()
            except Exception:  # noqa: BLE001 -- the reader outlives a poll
                log.warning("perception.gestures_kept: a poll failed", exc_info=True)

    # ---- the writer's side -----------------------------------------------

    def _write_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                self._handle(item)
            finally:
                self._queue.task_done()

    def drain(self) -> int:
        """Tests: run what is queued on THIS thread (no writer started), then
        the open and close records."""
        n = 0
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                if item is not None:
                    self._handle(item)
                    n += 1
            finally:
                self._queue.task_done()
        while self._pending:
            self._handle(self._pending.popleft())
        return n

    def _handle(self, item: tuple[str, _Session, _Entry | None]) -> None:
        kind, session, entry = item
        try:
            if kind == "frame" and entry is not None:
                self._write_frame(session, entry)
            elif kind == "open":
                self._write_record(session, open_=True)
            elif kind == "finish":
                self._trim(session)
                self._write_record(session, open_=False)
                level = logging.WARNING if session.dropped else logging.INFO
                log.log(level, "perception.gestures_kept: session %s ended by %s: %d frames, "
                        "%d bytes, %d dropped", session.session, session.ended_by,
                        session.frames, session.bytes, session.dropped)
        except Exception:  # noqa: BLE001 -- the writer outlives its items
            session.failures += 1
            self.counters.failures += 1
            log.warning("perception.gestures_kept: a write failed", exc_info=True)

    def _dir(self, session: _Session) -> pathlib.Path:
        root = _private_dir(pathlib.Path(self.root))
        day = _private_dir(root / session.day)
        return _private_dir(day / session.session)

    def _write_frame(self, session: _Session, entry: _Entry) -> None:
        from .frame_snapshot import write_jpeg

        where = self._dir(session)
        session.seq += 1
        name = f"{int(round(entry.received_at * 1000)):013d}-{session.seq:05d}.jpg"
        write_jpeg(where / name, bytes(entry.payload))
        os.chmod(where / name, 0o600)
        line = {"file": name, "bytes": len(entry.payload),
                "received_at": round(entry.received_at, 6),
                "captured_at": (None if entry.captured_at is None
                                else round(entry.captured_at, 6)),
                "frame_age_ms": entry.frame_age_ms, "recv_ts": entry.recv_ts,
                "etag": entry.etag, "seq": entry.seq}
        path = where / FRAMES
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
        os.chmod(path, 0o600)
        session.written.append((entry.received_at, name, len(entry.payload)))
        session.frames += 1
        session.bytes += len(entry.payload)
        if session.first_received_at is None:
            session.first_received_at = entry.received_at
        session.last_received_at = entry.received_at
        self.counters.written += 1
        self.counters.bytes_written += len(entry.payload)

    def _trim(self, session: _Session) -> None:
        """At the end, take back the frames received after a STOP that the
        reader had not yet seen (at most a poll's worth): the session is
        `[started_at, end)` exactly. Only this session's own files, written by
        this writer, and their lines; the count is on the record."""
        session.dropped = sum(1 for at in session.dropped_at if at < session.end_at)
        late = [w for w in session.written if w[0] >= session.end_at]
        if not late:
            return
        where = self._dir(session)
        drop = {name for _, name, _ in late}
        path = where / FRAMES
        lines = path.read_text("utf-8").splitlines()
        keep = [ln for ln in lines if ln.strip() and json.loads(ln).get("file") not in drop]
        tmp = where / f".{FRAMES}.tmp"
        tmp.write_text("".join(ln + "\n" for ln in keep), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        for _, name, size in late:
            with contextlib.suppress(FileNotFoundError):
                (where / name).unlink()
            session.frames -= 1
            session.bytes -= size
            session.trimmed += 1
        session.written = [w for w in session.written if w[0] < session.end_at]
        session.last_received_at = (session.written[-1][0] if session.written else None)

    def _write_record(self, session: _Session, *, open_: bool) -> None:
        where = self._dir(session)
        record = {
            "session": session.session, "day": session.day, "open": open_,
            "started_at": session.started_at, "end_at": session.end_at,
            "ended_by": None if open_ else session.ended_by, "bound_s": session.bound_s,
            "bound_why": BOUND_WHY,
            "opened_late_s": round(session.opened_at - session.started_at, 3),
            "ring_short": session.ring_short,
            "frames": session.frames, "bytes": session.bytes,
            "dropped": session.dropped, "failures": session.failures,
            "trimmed_after_stop": session.trimmed,
            "first_received_at": session.first_received_at,
            "last_received_at": session.last_received_at,
            "queue_max": self._queue.maxsize,
        }
        tmp = where / f".{RECORD}.tmp"
        tmp.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, where / RECORD)

    # ---- lifecycle ---------------------------------------------------------

    def close(self, timeout: float = CLOSE_TIMEOUT_S) -> None:
        if self._closed:
            return
        self._stop.set()
        session = self._open
        if session is not None:
            with self._lock:
                self._open = None
                session.end_at = min(session.end_at, float(self._wall()))
                session.ended_by = session.ended_by or "perception stopped"
            self._finish(session)
        self._closed = True
        writer = self._writer
        if writer is not None and writer.is_alive():
            with contextlib.suppress(queue.Full):
                self._queue.put(None, timeout=timeout)
            writer.join(timeout=timeout)
        if self._close_get is not None:
            with contextlib.suppress(Exception):
                self._close_get()

    def describe(self) -> dict[str, Any]:
        session = self._open
        return {
            "root": self.root, "enabled": self.enabled, "setting": ENABLE_ENV,
            "poll_s": self.poll_s, "ring_s": self.ring_s, "queue_max": self._queue.maxsize,
            "max_bound_s": MAX_BOUND_S, "bound": BOUND_WHY,
            "ring": len(self._ring),
            "open": None if session is None else {
                "session": session.session, "started_at": session.started_at,
                "end_at": session.end_at, "dropped": session.dropped},
            "counters": vars(self.counters),
        }


def _num(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _private_dir(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


__all__ = ["BOUND_WHY", "CONTROL_KEY", "DEFAULT_DIR", "ENABLE_ENV", "MAX_BOUND_S",
           "GestureCapture", "enabled_from_env", "gestures_dir_from_env"]
