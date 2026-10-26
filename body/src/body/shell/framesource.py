"""Where `latest.jpg` comes from, and the sequence that never goes backwards.

THE BRIEF SAYS "FROM THE DAEMON'S TEE". ON THIS ROBOT THERE IS NO TEE.

  `/opt/reachy_overrides/daemon_launcher.sh` (sha256 92e9905b..., read in
  results 37 B.1) execs the daemon with `--no-media`, and its own comment
  says what that means:

      "--no-media: the daemon does NOT own the camera/mic/WebRTC. rrrobot
       owns the camera in-process (camera_pipeline.py, RRROBOT_OWN_CAMERA=1)
       ... This removes the daemon's camera pipeline entirely -- no tee/IPC,
       no camera grab at boot, no release_media handoff."

  So the tee the brief names was deleted by a deliberate override, and the
  only process that has held the camera since is the old app -- which cannot
  be running at the same time as this one, because the daemon runs exactly
  one app (results 37 B.1.5). A slice-1 shell therefore has no frames to
  serve unless something else is made to produce them, and making something
  else produce them is slice 4 (the camera path) or a sudo-level revert of
  `--no-media`, which is Ryan's.

  This module is built so that the ROUTE is finished and the SOURCE is a
  one-line configuration change, and so that the empty case is honest rather
  than silent: `none` serves 503, which perception already understands --
  `ingest_head.py` maps 503 to `DARK`, "the app is up, the pipeline is not".

THE SEQUENCE, AND WHY IT IS NOT A TIMESTAMP

  perception reads the ETag, not the body: `parse_etag` splits
  `"<salt>-j<seq>"` into a per-boot salt and the capture counter, uses it for
  `If-None-Match`, and treats an unchanged ETag as an unchanged frame
  (`perception/src/perception/ingest_head.py`'s `parse_etag` and
  `HeadIngest.fetch`). A salt change tells it the
  app restarted underneath it. The shell keeps that shape exactly, so
  perception needs no change to poll the new app.

  The counter is an integer that only ever increments, held in memory, with
  no clock in it at all. That is what makes it survive the +5 h 21 m step:
  there is nothing in it for a clock to move.

  The capture instant IS a clock, and it is `CLOCK_MONOTONIC` -- the instant
  this process first OBSERVED the frame. Not the file's mtime: an mtime is a
  wall-clock stamp, and a wall-clock stamp taken before the Pi's clock steps
  is hours wrong (clock.py). The cost is honest and bounded: the observation
  lags the capture by at most one poll interval, and the camera (camera.py)
  hands over the instant the appsink gave up the bytes.

WHOSE MONOTONIC CLOCK. THE ANSWER MATTERS MORE THAN IT LOOKS

  `Frame.mono_s` is the PI's `CLOCK_MONOTONIC`, which counts from the PI's
  boot. perception runs on gx10-1, whose monotonic clock counts from ITS
  boot. The two share no epoch, so `arrival_on_gx10_1 - frame.mono_s` is not
  a duration -- it is two unrelated numbers subtracted, and it yields a
  confident figure in what look like milliseconds and are not.

  Everything this module publishes is therefore designed to be read as
  DURATIONS measured within one host: the age of a frame at the instant it
  was served, and the interval between one capture and the last. Both
  subtract two readings of the SAME clock, so both are real on their own.
  `httpapi.py`'s docstring carries the full recipe and what perception must
  do with it.

WHERE THE CACHE BEGINS, AND WHY THE AGE ALONE WAS NOT ENOUGH

  MEASURED, AND WRONG: results 38 C.3 (second window), 2026-09-14. The split
  shipped in slice 2 was `transport = fetch - X-Frame-Age-Ms`, and on the
  robot it came back **p50 -65.618 ms**, p95 and max positive -- a
  distribution straddling zero, which is an instrument saying the model is
  wrong rather than a robot misbehaving.

  The model assumed the two intervals nest. They do not. This store holds
  ONE frame and serves whatever is in hand, so `X-Frame-Age-Ms` is the age of
  a CACHED frame: it carries however long that frame sat here waiting to be
  asked for, and that wait is no part of the asking request's latency. The
  age and the fetch OVERLAP; neither contains the other; subtracting them
  means nothing.

  `Frame.intake_ms` is the boundary that was missing. It ends exactly where
  the cache begins -- the assignment in `offer()` that makes the frame the
  one `latest.jpg` would serve -- so the age splits in two, and the two
  halves nest instead of overlapping:

      capture --[intake]--> available --[dwell]--> the request is answered

      intake  = Frame.intake_ms                    (the Pi's clock)
      dwell   = age - intake                       (the Pi's clock)
      age     = intake + dwell, exactly, by construction

  Only `intake` crosses the wire, because the dwell is built from the same
  two instants and a quantity spelled twice can disagree with itself.
  `httpapi.py`'s docstring carries the header names and the full recipe.

TWO SOURCE SHAPES: POLLED, AND PUSHED

  `FileSource` and `DirectorySource` are polled by `FramePoller`.
  `PushSource` is the camera's: the frames arrive on the pipeline's own
  drain thread and are handed to `offer()`, so there is nothing to poll and
  the poller does not run. `poll_driven` is what tells them apart, and it is
  read in exactly one place.
"""

from __future__ import annotations

import glob
import os
import secrets
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Frame:
    """One JPEG, with the three things a consumer cannot recompute.

    The interval (its poll never sees the frames it missed), the age (its
    clock shares no epoch with the Pi's) and the intake (the cache boundary
    is invisible from outside the cache).
    """

    seq: int
    data: bytes
    #: The PI's `CLOCK_MONOTONIC` seconds at first observation. Never a wall
    #: clock, and never comparable with another host's monotonic clock.
    mono_s: float
    #: What produced it, for the log line and the local surface.
    origin: str
    #: Capture-to-capture against the PREVIOUS frame, in milliseconds, or
    #: `None` for the first. Both ends are on the same clock, so this is a
    #: real duration with no cross-host assumption in it at all -- and a
    #: consumer cannot compute it for itself, because a consumer that answers
    #: 304 or drops a poll never sees the frame in between.
    interval_ms: float | None = None
    #: `mono_s` -> the instant this frame became the one `latest.jpg` serves,
    #: in milliseconds. THIS IS WHERE THE CACHE BEGINS, and that is the whole
    #: reason it exists: everything after this instant is the frame WAITING
    #: for a request, not the frame being made. `None` only on a `Frame` that
    #: `offer()` did not build, which on the robot is never.
    #:
    #: Both ends are the Pi's `CLOCK_MONOTONIC`, read in that order on one
    #: thread, so it is a duration and cannot be negative; a negative value
    #: would mean the clock is not monotonic, and it is deliberately NOT
    #: clamped so that it would be seen rather than hidden.
    intake_ms: float | None = None


class FrameSource:
    """Poll for a new frame. `None` means nothing new, not an error."""

    kind = "none"
    #: False for a source whose frames arrive by push (the camera). Read in
    #: exactly one place, `FramePoller.run`.
    poll_driven = True
    #: False for `none`: a source that was never configured has not LOOKED,
    #: and contract 3.10 says a checker that could not run reports `unknown`,
    #: never `ok` and never `fault`.
    configured = False

    def read(self) -> tuple[bytes, str] | None:
        return None

    def describe(self) -> str:
        return self.kind


class NullSource(FrameSource):
    """No frames, and it says so. The default, and today the truthful one."""


class PushSource(FrameSource):
    """The camera's. Frames arrive through `FrameStore.offer`, not by polling.

    `configured` is True because this source HAS looked -- which is what
    separates `unknown` from `fault` in `camera_state`. `read()` returning
    None for ever is correct and is never called: `FramePoller` does not run
    for a source that is not `poll_driven`.
    """

    kind = "push"
    configured = True
    poll_driven = False

    def __init__(self, what: str) -> None:
        self.what = what

    def describe(self) -> str:
        return f"push:{self.what}"


class FileSource(FrameSource):
    """One path, re-read when its (mtime_ns, size) changes."""

    kind = "file"
    configured = True

    def __init__(self, path: str) -> None:
        self.path = path
        self._stamp: tuple[int, int] | None = None

    def read(self) -> tuple[bytes, str] | None:
        try:
            st = os.stat(self.path)
        except OSError:
            return None
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self._stamp:
            return None
        try:
            with open(self.path, "rb") as handle:
                data = handle.read()
        except OSError:
            return None
        if not data:
            return None
        self._stamp = stamp
        return data, self.path

    def describe(self) -> str:
        return f"file:{self.path}"


class DirectorySource(FrameSource):
    """The newest file matching a glob, re-read when it changes.

    This is the shape a tee writes: a directory that gains a file per frame,
    or one file rewritten in place. Both work here.
    """

    kind = "dir"
    configured = True

    def __init__(self, path: str, pattern: str = "*.jpg") -> None:
        self.path = path
        self.pattern = pattern
        self._stamp: tuple[str, int, int] | None = None

    def read(self) -> tuple[bytes, str] | None:
        try:
            candidates = glob.glob(os.path.join(self.path, self.pattern))
        except OSError:
            return None
        newest: tuple[int, str] | None = None
        for name in candidates:
            try:
                mtime = os.stat(name).st_mtime_ns
            except OSError:
                continue
            if newest is None or mtime > newest[0]:
                newest = (mtime, name)
        if newest is None:
            return None
        mtime, name = newest
        try:
            size = os.stat(name).st_size
            with open(name, "rb") as handle:
                data = handle.read()
        except OSError:
            return None
        stamp = (name, mtime, size)
        if stamp == self._stamp or not data:
            return None
        self._stamp = stamp
        return data, name

    def describe(self) -> str:
        return f"dir:{self.path}/{self.pattern}"


def build(spec: str) -> FrameSource:
    """`none` | `file:<path>` | `dir:<path>` | `dir:<path>:<glob>`."""
    spec = (spec or "none").strip()
    if spec in ("", "none"):
        return NullSource()
    kind, _, rest = spec.partition(":")
    if kind == "file" and rest:
        return FileSource(rest)
    if kind == "dir" and rest:
        path, sep, pattern = rest.partition(":")
        return DirectorySource(path, pattern if sep and pattern else "*.jpg")
    # An unparseable spec is not a reason to have no app. It is a reason to
    # serve no frames and say `unknown`, which is what NullSource does.
    return NullSource()


class FrameStore:
    """The latest frame, the sequence, and the salt perception keys on.

    Thread-safe: the poller writes, the HTTP handler threads read.
    """

    def __init__(self, source: FrameSource, clock, *, salt: str | None = None) -> None:
        self.source = source
        self.clock = clock
        #: "salted per boot of the Pi app, so a salt change is the app having
        #: restarted underneath us" -- `perception/src/perception/ingest_head.py`'s `parse_etag`.
        self.salt = salt or secrets.token_hex(4)
        self._lock = threading.Lock()
        self._latest: Frame | None = None
        self._seq = 0
        self.polls = 0
        self.frames_seen = 0

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    def latest(self) -> Frame | None:
        with self._lock:
            return self._latest

    def etag(self, seq: int | None = None) -> str:
        """`"<salt>-j<seq>"`, the shape `parse_etag` already splits."""
        return f'"{self.salt}-j{self.seq if seq is None else seq}"'

    def offer(self, data: bytes, origin: str, mono_s: float) -> Frame:
        """Publish one frame. The sequence is incremented HERE and nowhere else.

        Under the lock, and only ever by one. There is no path in this class
        that assigns a sequence from a clock, a file name, an mtime or a size
        -- which is the whole reason a clock step cannot move it.

        `mono_s` is the CAPTURE instant, passed in rather than read here, so
        that the camera's pipeline thread can hand over the instant the
        appsink gave up the bytes instead of the instant this method ran.
        Both are the Pi's `CLOCK_MONOTONIC`; see the module docstring for
        whose clock that is and what may be subtracted from what.

        That gap between the two is `intake_ms`, and the clock is read HERE,
        one statement before `self._latest = frame`, because THIS assignment
        is the instant the frame becomes servable -- the boundary the age
        alone could not record. What the reading excludes is the dataclass
        construction and the assignment themselves, which are the two
        statements below it: sub-microsecond, named rather than discovered.
        """
        with self._lock:
            previous = self._latest
            self._seq += 1
            interval_ms = (
                None if previous is None else (mono_s - previous.mono_s) * 1000.0
            )
            available_s = self.clock.mono()
            frame = Frame(
                seq=self._seq,
                data=data,
                mono_s=mono_s,
                origin=origin,
                interval_ms=interval_ms,
                intake_ms=(available_s - mono_s) * 1000.0,
            )
            self._latest = frame
            self.frames_seen += 1
        return frame

    def poll(self) -> Frame | None:
        """One look at a POLLED source. Returns the new frame, or None."""
        self.polls += 1
        got = self.source.read()
        if got is None:
            return None
        data, origin = got
        return self.offer(data, origin, self.clock.mono())

    def camera_state(self, stale_s: float) -> str:
        """Contract 3.10's three values, and `unknown` when nothing looked."""
        if not self.source.configured:
            return "unknown"
        frame = self.latest()
        if frame is None:
            return "fault"
        return "ok" if (self.clock.mono() - frame.mono_s) <= stale_s else "fault"

    def snapshot(self, stale_s: float) -> dict[str, object]:
        frame = self.latest()
        return {
            "source": self.source.describe(),
            "salt": self.salt,
            "seq": self.seq,
            "polls": self.polls,
            "frames_seen": self.frames_seen,
            "age_ms": (
                None
                if frame is None
                else round((self.clock.mono() - frame.mono_s) * 1000.0, 3)
            ),
            "bytes": None if frame is None else len(frame.data),
            "interval_ms": (
                None
                if frame is None or frame.interval_ms is None
                else round(frame.interval_ms, 3)
            ),
            "camera": self.camera_state(stale_s),
        }


class FramePoller(threading.Thread):
    """Polls the source so the observation instant is close to the capture.

    20 Hz by default: above perception's 8 Hz pull
    (`perception/src/perception/ingest_head.py`'s `MAX_PULL_HZ`) so the poll is
    never the thing that makes
    a frame look old, and cheap enough to be two syscalls a tick when the
    source is a file. With `NullSource` it does nothing at all.
    """

    def __init__(self, store: FrameStore, *, interval_s: float = 0.05) -> None:
        super().__init__(name="body-frame-poller", daemon=True)
        self.store = store
        self.interval_s = interval_s
        self._stopping = threading.Event()

    def run(self) -> None:
        if not (self.store.source.configured and self.store.source.poll_driven):
            return
        while not self._stopping.is_set():
            try:
                self.store.poll()
            except Exception:  # noqa: BLE001 -- a bad frame is not an app exit
                pass
            self._stopping.wait(self.interval_s)

    def stop(self) -> None:
        self._stopping.set()
