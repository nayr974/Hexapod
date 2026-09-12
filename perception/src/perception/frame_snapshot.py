"""`frame.jpg`: the camera's last frame, small, for the console. Task 33 C.3.

THE PROBLEM THIS SOLVES, STATED PLAINLY. Task 33 Part C asks the console for
"the camera's last frame as a thumbnail no larger than the faces feed's frame
size, bearer gated like everything else". **The brain cannot get a frame.** It
has no camera client, `perception/` is a separate package on a separate venv
(CLAUDE.md: never `uv sync --all-extras` on a box serving the brain), and the
only socket between the two processes runs the *other* way -- perception writes
into the brain's store server, the brain calls nothing in perception. The
decoded frame lives in `ingest_head.HeadIngest._last_frame`, in perception's
address space, and it is never written anywhere.

So one of the two ends has to put it on disk, and it is this one. The shape is
`faces_feed.py`'s, for `faces_feed.py`'s reasons, and nothing here is new
design:

  * **a file, written atomically, read by the route** -- not a store row (a
    JPEG in SQLite, rewritten on a cadence, through a 25 ms socket round trip),
    not perception's own HTTP port (rules 14 drops that server);
  * **on tmpfs**, `$XDG_RUNTIME_DIR/hexapod/frame.jpg`, beside `faces.json` and
    the store socket, so a rewrite costs no disk;
  * **one env name both sides read** (`PERCEPTION_FRAME_PATH`), so there is one
    path and not two.

IT SHIPS OFF, AND THAT IS DELIBERATE. `build_stages` attaches this stage only
when `PERCEPTION_FRAME_SNAPSHOT` is on, and the default is **off**, unlike
`PERCEPTION_OBJECTS` and `PERCEPTION_GIST` which default on. Two reasons, and
the first is the load-bearing one:

  1. Task 33 Part A gate (a) is "the deployed tick's `tick_started` row names
     its **seven** stages and the runtime". A stage attached by default would
     make the next deployed start record eight, and the gate that is about to
     be recorded is not this slice's to move. With the switch off the deployed
     stage list is byte-identical to the one task 31 measured; turning it on is
     a one-line env change with a number beside it (`describe()['encode_ms']`).
  2. It is the only stage that spends CPU on something no decision depends on.
     A console thumbnail is for a human looking at a screen, and the tick's
     budget is 97 ms p50 for the whole of Phase 4's gate.

THE SIZE BOUND IS ENFORCED TWICE, ON PURPOSE. The brief says "no larger than
the faces feed's frame size". Here the longest edge is fitted to `MAX_PX`
(640, `gist.MAX_PX`'s value and `camera.downscale`'s before it), which is
smaller than either dimension of the 1920x1080 decoded frame by construction.
The console route then *re-reads the JPEG's own SOF header* and refuses to
serve an image whose pixels exceed the `frame{w,h}` the faces document reports
(`brain/console/api.py:read_frame_snapshot`). A bound only the producer checks
is a bound nobody checks: the reader would serve whatever it was handed.

CADENCE, NOT EVERY TICK. `SNAPSHOT_EVERY_S` (1.0) is a human's refresh rate,
not the camera's: a console page that polls this is looking at a room, and
re-encoding at 8 Hz would spend eight times the CPU for a picture nobody looked
at seven eighths of. A tick that is not due does nothing at all -- no encode,
no write, no copy.

CAVEAT 8 AT THIS SEAM. Every stage is called on every tick including the stale
ones (`tick.py`). This one writes **only on a fresh frame**: a frozen camera
must not keep rewriting the same picture with a new mtime, because mtime is the
freshness the route serves it by, and a frame whose file keeps getting younger
while the camera is dead is the exact lie caveat 8 names. A dark or frozen
camera leaves the file where it is, it ages, and the route refuses it past
`brain.console.api.FRAME_STALE_S`.
"""

from __future__ import annotations

import contextlib
import logging
import os
import pathlib
import tempfile
import time
from dataclasses import dataclass
from typing import Any

from .ingest_head import CAMERA_OK, FrameSlot

log = logging.getLogger(__name__)

#: The environment name both sides read. Perception writes the file, the
#: brain's console route reads it; `deploy/perception.env.example` and
#: `deploy/brain.env.example` carry the same absolute path, exactly as
#: `PERCEPTION_FACES_PATH` does.
PATH_ENV = "PERCEPTION_FRAME_PATH"
FILENAME = "frame.jpg"

#: Whether the stage is attached at all. Read by `tick.build_stages`, default
#: **off** -- see the header, reason 1.
ENABLE_ENV = "PERCEPTION_FRAME_SNAPSHOT"

#: The longest edge of the written image, and the JPEG quality. `gist.MAX_PX`
#: and `gist.JPEG_QUALITY`'s values, which are `camera.downscale`'s from
#: RRRobot. Imported lazily inside `encode` rather than at module import,
#: because `gist` pulls the Tier B client in with it.
MAX_PX = 640
JPEG_QUALITY = 85

#: How often the file is rewritten, at most. See the header.
SNAPSHOT_EVERY_S = 1.0

#: A hard cap on what is written, so a pathological encode cannot fill tmpfs.
#: 640x360 at quality 85 measures well under 100 kB; this is four times that.
MAX_BYTES = 400_000


def default_frame_path() -> str:
    """`$XDG_RUNTIME_DIR/hexapod/frame.jpg`, else under the state directory.

    `faces_feed.default_faces_path`'s two branches, for its reasons.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(pathlib.Path(runtime) / "hexapod" / FILENAME)
    return str(pathlib.Path("~/.local/state/hexapod/" + FILENAME).expanduser())


def frame_path_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return env.get(PATH_ENV) or default_frame_path()


def encode(bgr, *, max_px: int = MAX_PX, quality: int = JPEG_QUALITY) -> bytes:
    """A host BGR array -> a JPEG whose longest edge is at most `max_px`.

    `gist.downscale_jpeg` is the encoder, imported here rather than at module
    scope: `gist` imports the Tier B client, and a box with no Tier B URL still
    wants a thumbnail.
    """
    from .gist import downscale_jpeg

    return downscale_jpeg(bgr, max_px=max_px, quality=quality)


def write_jpeg(path: str | os.PathLike[str], blob: bytes) -> int:
    """Atomic tmp-then-rename, rules 13's shape. Returns the bytes written."""
    target = pathlib.Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(blob)
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return len(blob)


@dataclass
class SnapshotCounters:
    ticks: int = 0
    writes: int = 0
    skipped_cadence: int = 0
    skipped_stale: int = 0
    skipped_empty: int = 0
    oversize: int = 0
    write_failures: int = 0
    encode_ms: float = 0.0
    bytes_last: int = 0
    wh_last: tuple[int, int] | None = None


class FrameSnapshot:
    """The last fresh frame, downscaled, on disk, as one `tick.Stage`.

    Named `snapshot` so the ring's stage table reads
    `... room, faces_feed, snapshot, publish` and the encode's cost is its own
    column rather than hiding inside `publish`.
    """

    name = "snapshot"

    def __init__(self, faces: Any = None, *,
                 path: str | os.PathLike[str] | None = None,
                 every_s: float = SNAPSHOT_EVERY_S,
                 max_px: int = MAX_PX,
                 quality: int = JPEG_QUALITY,
                 clock: Any = time.monotonic,
                 write: bool = True) -> None:
        self.faces = faces
        self.path = str(path) if path is not None else frame_path_from_env()
        self.every_s = float(every_s)
        self.max_px = int(max_px)
        self.quality = int(quality)
        self._clock = clock
        self.write = write
        self.counters = SnapshotCounters()
        self._last_written = float("-inf")

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        self.counters.ticks += 1
        # Caveat 8: only a FRESH frame is written. See the header.
        if not slot.fresh or slot.camera != CAMERA_OK or slot.frame is None:
            self.counters.skipped_stale += 1
            return
        now = self._clock()
        if (now - self._last_written) < self.every_s:
            self.counters.skipped_cadence += 1
            return

        bgr = self._bgr(slot)
        if bgr is None:
            self.counters.skipped_empty += 1
            return
        t0 = time.perf_counter()
        try:
            blob = encode(bgr, max_px=self.max_px, quality=self.quality)
        except Exception:  # noqa: BLE001 -- a thumbnail never costs the tick
            self.counters.write_failures += 1
            log.warning("perception.snapshot: encode failed", exc_info=True)
            return
        self.counters.encode_ms = (time.perf_counter() - t0) * 1000.0
        if len(blob) > MAX_BYTES:
            self.counters.oversize += 1
            log.warning("perception.snapshot: %d B is over the %d B cap; not written",
                        len(blob), MAX_BYTES)
            return
        try:
            h, w = bgr.shape[:2]
            scale = min(1.0, self.max_px / float(max(h, w)))
            self.counters.wh_last = (max(1, round(w * scale)), max(1, round(h * scale)))
        except Exception:  # noqa: BLE001
            self.counters.wh_last = None
        self._last_written = now
        if self.write:
            self._write(blob)

    def _bgr(self, slot: FrameSlot):
        """The decoded frame as a host BGR array.

        `FaceStage._frame` is preferred when it is there: `detect_stage` sets
        it to `as_bgr(slot.frame.image)` on every fresh tick, and that call has
        already paid the device-to-host copy (`faces_stage.as_bgr`, "on the two
        GPU paths that is a device-to-host copy"). Re-normalising the same
        frame here would pay it a second time for the same pixels. It is only
        ever read on a fresh tick, which is the only tick this stage acts on,
        so it cannot hand back a previous frame's array.
        """
        cached = getattr(self.faces, "_frame", None)
        if cached is not None and getattr(getattr(self.faces, "last", None),
                                          "fresh", False):
            return cached
        from .faces_stage import as_bgr

        try:
            return as_bgr(slot.frame.image if slot.frame is not None else None)
        except Exception:  # noqa: BLE001
            log.warning("perception.snapshot: the frame could not be normalised",
                        exc_info=True)
            return None

    def _write(self, blob: bytes) -> None:
        try:
            self.counters.bytes_last = write_jpeg(self.path, blob)
            self.counters.writes += 1
        except Exception:  # noqa: BLE001 -- a snapshot costs a frame, never the tick
            self.counters.write_failures += 1
            log.warning("perception.snapshot: write to %s failed", self.path,
                        exc_info=True)

    # ---- what a run records ------------------------------------------

    def describe(self) -> dict[str, Any]:
        c = self.counters
        return {
            "path": self.path,
            "writing": self.write,
            "every_s": self.every_s,
            "max_px": self.max_px,
            "quality": self.quality,
            "max_bytes": MAX_BYTES,
            "ticks": c.ticks,
            "writes": c.writes,
            "bytes_last": c.bytes_last,
            "wh_last": list(c.wh_last) if c.wh_last else None,
            "encode_ms": round(c.encode_ms, 3),
            "skipped": {"cadence": c.skipped_cadence, "stale": c.skipped_stale,
                        "empty": c.skipped_empty},
            "oversize": c.oversize,
            "write_failures": c.write_failures,
        }


__all__ = [
    "ENABLE_ENV",
    "FILENAME",
    "JPEG_QUALITY",
    "MAX_BYTES",
    "MAX_PX",
    "PATH_ENV",
    "SNAPSHOT_EVERY_S",
    "FrameSnapshot",
    "SnapshotCounters",
    "default_frame_path",
    "encode",
    "frame_path_from_env",
    "write_jpeg",
]
