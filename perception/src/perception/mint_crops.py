"""The picture of what was minted. Task 35 Part D.

WHY THIS EXISTS, AND IT IS ONE NIGHT'S FAULT. Perception keeps no frames. On
2026-09-13, between 07:17Z and 07:37Z, eleven anonymous persons were minted in
an empty room, eight of them living 42.1-42.3 s, all at image bearings between
21 and 46 degrees (results 34). Asked what was there, Ryan said "no, there
isn't" anything face-like in the room and, a minute later, "possibly actually,
there are two small pieces of art that have a face on the wall." **Neither
answer can be checked against anything**, because the only trace the eleven
left is a bearing in a table. The cause -- art, a detector habit, a reflection
-- is a reading, not a fact, and it stays a reading for as long as the mint
writes no pixels.

So on every mint this module writes two images and a small JSON beside them:
the face crop, and the whole frame reduced. The next phantom is then a picture
someone can look at.

WHAT IT IS NOT. It is not a bank (`persons.Person.prototypes`, durable, what
the gallery matches against) and it is not evidence (`persons.Person.evidence`,
in memory, dropped `PROV_TTL_S` after the visit). Nothing here is ever matched
against anything, nothing here is read back into the tick, and no decision of
any kind is made from a file in this tree. It is a photograph of the moment a
pid came into existence, for a human.

THE COST IS PAID OFF THE TICK, AND THAT IS THE WHOLE SHAPE OF THIS MODULE.
The tick's budget is 97 ms p50 for its stages and Part D is the cheapest thing
in it to drop, so the encode and the write happen on a worker thread and the
TICK pays only two array copies: the face crop, and one `cv2.resize` of the
frame to 640 px on its longest edge. MEASURED ON gx10-1 against a real
1920x1080 frame off this box and the box perception's own tracker produced for
it (`bench/35/gx10-1/35d_crop_cost.py`, output in `35d-crop-cost.json`,
2026-09-13, opencv 5.0.0):

    the tick    0.336 ms p50, 0.400 ms p95   (ceiling 1 ms, the brief's)
    the worker  0.489 ms  face encode, 0.454 ms frame encode, p50
    one mint    72 254 B  -- face.jpg 13 890, frame.jpg 58 113, mint.json 251

Two small arrays cross the queue and never the frame itself: a reference to the
decoder's buffer would cost nothing to enqueue and would make this module's
correctness depend on which of `ingest_head`'s four decoders built it and
whether that one reuses its output buffer. The copy is 0.009 ms and needs no
such argument.

THE BOUND IS CHOSEN, NOT DISCOVERED (the brief: "a robot that runs for a month
must not fill the disk, and the failure mode at the bound must be chosen").
Two bounds, whichever binds first:

  * `MAX_MINTS` **256 mint directories**, and
  * `MAX_TOTAL_BYTES` **64 MB** over the whole tree,

At the measured 72 kB a mint the count is what binds -- 256 mints is 18.5 MB --
and the byte bound is the backstop against a frame that encodes pathologically
(noise measures 165 kB) rather than the number that normally bites.

and at either bound the OLDEST mint directory is deleted, oldest first, until
both hold again -- a ring. Every eviction is counted (`evicted`) and logged, so
the bound is visible in `describe()` before anyone goes looking for a picture
that is no longer there.

WHY A RING AND NOT A STOP. The other choice -- refuse to write once the tree is
full -- fails silently in exactly the case this part was built for: a mint
storm, the hundred-phantom night, is when the archive fills AND when there is
most to look at, and an instrument that stops recording at the interesting
moment is the fault of 2026-09-11 in a new place. A ring keeps the property the
part exists for: **the next phantom is always a picture someone can look at**.
What it costs is stated here rather than discovered later -- evidence older
than the last 256 mints is gone, and on a night of eleven phantoms that is
about twenty-three nights of history. The eviction is also the ONLY thing that
reclaims the crops of a pid that was merged away (see `MintCrops.drop`), which
is a second reason the ring is the right failure mode and a stop would be the
wrong one.

Two smaller bounds sit inside it: `MAX_FILE_BYTES` (400 kB, `frame_snapshot`'s
constant for `frame_snapshot`'s reason) refuses one pathological encode rather
than the tree, and `QUEUE_MAX` (8) bounds what a mint storm can hold in memory
-- a full queue drops the crop and counts it, because a tick must never block
on a disk.

WHAT DROPS A CROP, AND WHAT DELIBERATELY DOES NOT. Three events can retire a
pid and only two of them drop its pictures. The reasoning is in
`people.PersonsStage._merge_resolved_pids` and `MintCrops.drop`, and in one
line: a merge is driven by a cosine that can be wrong about a picture on a
wall, so a merge must not be able to delete the evidence that it was wrong.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import pathlib
import queue
import shutil
import threading
import time
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

#: Where the crops go. **Never under `bench/`** (CLAUDE.md: "No file over 5 MB
#: goes under `bench/`" -- and this tree is bounded at 64 MB), and never in the
#: repository at all: these are pictures of whoever walked past the robot.
#: `~/bench-archive/` is the box's own archive, which is where the brief puts
#: it and where task 35 Part C's database copy already lives.
DEFAULT_DIR = "~/bench-archive/perception/mints"

#: The one env name both sides read -- perception writes the tree, the brain's
#: console route reads one file out of it -- exactly as `PERCEPTION_FRAME_PATH`
#: is read by `frame_snapshot` and `brain.console.api`. Unset on gx10-1 and
#: meant to stay unset: both defaults resolve to the same absolute path, so the
#: feature needs no change to the env file the live unit reads.
DIR_ENV = "PERCEPTION_MINT_CROPS_DIR"

#: The kill switch. **Default ON**, unlike `PERCEPTION_FRAME_SNAPSHOT`, and the
#: difference is deliberate: the snapshot adds an eighth STAGE to the ring and
#: task 33's gate counts stages, while this adds none (it runs inside the
#: `update` stage that was already there) and it is the one thing that will
#: make the next phantom legible. Results 35 is to show "the first one caught
#: after the restart", which a feature that ships off cannot do.
ENABLE_ENV = "PERCEPTION_MINT_CROPS"

FACE_NAME = "face.jpg"
FRAME_NAME = "frame.jpg"
META_NAME = "mint.json"

#: The reduced frame's longest edge. `frame_snapshot.MAX_PX` and `gist.MAX_PX`
#: before it, which is `camera.downscale`'s 640 from RRRobot. The brief says
#: "no larger than the faces feed's `frame{w,h}`"; the faces feed publishes the
#: DECODED frame's size (1920x1080 on this box, `faces_feed.py`), so that bound
#: is satisfied by a factor of three on the long edge and the real number is
#: this one. Same constant as the console thumbnail so a reader comparing the
#: two pictures is comparing like with like.
MAX_PX = 640

#: The face crop's longest edge. A 1920x1080 frame holds faces from about
#: 60 px to about 700 px across; a crop bigger than this is downscaled, a
#: smaller one is written at its own size and never upscaled -- the point is
#: to see what the detector saw, and an interpolated 320 px version of a 60 px
#: face shows less than the 60 px one does.
FACE_MAX_PX = 320

#: How much context the crop keeps around the detector's box, as a fraction of
#: the box. A bare face box on a picture frame looks exactly like a bare face
#: box on a person; the 35 % margin is what puts the picture's frame, or the
#: wall, or the shoulders, into the crop. This is the difference between a
#: crop that answers "was that a person" and one that does not.
FACE_PAD = 0.35

JPEG_QUALITY = 85

#: THE BOUND. See the module header for why it is a ring.
MAX_MINTS = 256
MAX_TOTAL_BYTES = 64_000_000

#: One file's ceiling: `frame_snapshot.MAX_BYTES`, for its reason ("a
#: pathological encode cannot fill" the tree). A blob over this is not written
#: and is counted `oversize`.
MAX_FILE_BYTES = 400_000

#: What a mint storm may hold in memory before the tick stops trying. Eight
#: pending mints is about 6 MB of small arrays. A full queue drops the crop and
#: counts it: the tick never blocks on a disk.
QUEUE_MAX = 8

#: How many dropped pids `MintCrops` remembers, so that a drop it has already
#: done is not queued again on the next tick. One entry per named person per
#: process on the deployed path; the cap is here because a 14-day sweep feeding
#: it forever is a leak nobody would notice for a fortnight.
DROPPED_MEMORY = 4096

#: How long `close()` waits for the worker to finish what it has. Long enough
#: for a queue of eight encodes and writes, short enough that a wedged disk
#: costs a stop and not a hang.
CLOSE_TIMEOUT_S = 5.0


def crops_dir_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return str(pathlib.Path(env.get(DIR_ENV) or DEFAULT_DIR).expanduser())


def enabled_from_env(env: Any = None) -> bool:
    env = os.environ if env is None else env
    value = str(env.get(ENABLE_ENV, "1")).strip().lower()
    return value not in ("0", "off", "false", "no", "")


def safe_pid(pid: Any) -> bool:
    """Is this pid usable as one path segment?

    `persons.AnonLedger._new_id` mints `secrets.token_hex(3)`, so a real pid is
    six hex characters and nothing else. This is checked anyway, before any
    path is built from it: the pid is the only caller-supplied part of the
    path, and a module that deletes directories has no business trusting it.
    """
    if not isinstance(pid, str) or not (1 <= len(pid) <= 32):
        return False
    return all(c.isalnum() or c in "-_" for c in pid)


def face_box(bbox: Any, width: int, height: int, *,
             pad: float = FACE_PAD) -> tuple[int, int, int, int] | None:
    """The detector's box, padded by `pad` and clamped to the frame.

    Returns None when the box is degenerate or entirely outside the frame --
    which is not a fault worth a log line, just a mint with no crop.
    """
    try:
        x1, y1, x2, y2 = (float(v) for v in bbox)
    except Exception:  # noqa: BLE001 -- a malformed box is not a crop
        return None
    if not (x2 > x1 and y2 > y1):
        return None
    dx, dy = (x2 - x1) * pad, (y2 - y1) * pad
    left = max(0, int(round(x1 - dx)))
    top = max(0, int(round(y1 - dy)))
    right = min(int(width), int(round(x2 + dx)))
    bottom = min(int(height), int(round(y2 + dy)))
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def reduce_frame(bgr: Any, max_px: int = MAX_PX) -> Any:
    """Fit the longest edge to `max_px`, cheaply, in the tick.

    `cv2.INTER_LINEAR` and not `INTER_AREA`, which is what `gist.downscale_jpeg`
    uses off the tick: measured on this box, AREA costs 1.007 ms p95 on a
    1920x1080 frame and LINEAR costs 0.044 ms
    (`bench/35/gx10-1/35d-crop-cost.json`). AREA is the better downscale and a
    millisecond is the whole budget this part was given, so the picture takes
    the aliasing. Without cv2 -- the brain's venv, and every test -- the
    fallback is integer-stride decimation, which is cruder still and costs
    0.57 ms; it exists so the module imports and runs anywhere, not because it
    is on the tick's path on the robot.
    """
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_px:
        return bgr.copy()
    try:
        import cv2
    except ImportError:
        step = max(1, int(longest // max_px) + (1 if longest % max_px else 0))
        return bgr[::step, ::step].copy()
    scale = max_px / float(longest)
    return cv2.resize(bgr, (max(1, round(w * scale)), max(1, round(h * scale))),
                      interpolation=cv2.INTER_LINEAR)


def encode_jpeg(bgr: Any, *, max_px: int, quality: int = JPEG_QUALITY) -> bytes:
    """One encoder for both images: `gist.downscale_jpeg`, off the tick.

    Imported inside the call for `frame_snapshot.encode`'s reason -- `gist`
    pulls the Tier B client in with it, and a box with no Tier B URL still
    wants its crops.
    """
    from .gist import downscale_jpeg

    return downscale_jpeg(bgr, max_px=max_px, quality=quality)


def dir_bytes(path: pathlib.Path) -> int:
    total = 0
    with contextlib.suppress(OSError):
        for entry in os.scandir(path):
            with contextlib.suppress(OSError):
                if entry.is_file():
                    total += entry.stat().st_size
    return total


def enforce_bound(root: str | os.PathLike[str], *, max_mints: int = MAX_MINTS,
                  max_total_bytes: int = MAX_TOTAL_BYTES) -> list[str]:
    """Delete oldest-first until both bounds hold. Returns what was deleted.

    A free function so the bound can be asserted without a writer, a thread or
    a tick -- the test that holds it builds a tree of directories and calls
    this. "Oldest" is the directory's own mtime, which the last file written
    into it set.
    """
    base = pathlib.Path(root).expanduser()
    entries: list[tuple[float, pathlib.Path, int]] = []
    try:
        for entry in os.scandir(base):
            if not entry.is_dir():
                continue
            path = pathlib.Path(entry.path)
            try:
                mtime = entry.stat().st_mtime
            except OSError:  # pragma: no cover - a directory removed under us
                continue
            entries.append((mtime, path, dir_bytes(path)))
    except FileNotFoundError:
        return []
    entries.sort(key=lambda row: row[0])
    total = sum(row[2] for row in entries)
    evicted: list[str] = []
    index = 0
    while index < len(entries) and (
            len(entries) - index > max_mints or total > max_total_bytes):
        _mtime, path, size = entries[index]
        index += 1
        shutil.rmtree(path, ignore_errors=True)
        total -= size
        evicted.append(path.name)
    return evicted


@dataclass
class _Job:
    """One unit of off-tick work: write a mint's files, or delete them."""

    kind: str                    # "write" | "delete"
    pid: str
    face: Any = None
    frame: Any = None
    meta: dict[str, Any] = field(default_factory=dict)
    why: str = ""


@dataclass
class MintCropCounters:
    captured: int = 0
    written: int = 0
    dropped: int = 0
    dropped_resolved: int = 0
    dropped_expired: int = 0
    kept_merged: int = 0
    skipped_disabled: int = 0
    skipped_no_frame: int = 0
    skipped_bad_box: int = 0
    skipped_bad_pid: int = 0
    queue_full: int = 0
    oversize: int = 0
    failures: int = 0
    evicted: int = 0
    bytes_last: int = 0
    capture_ms_last: float = 0.0
    capture_ms_max: float = 0.0


class MintCrops:
    """Writes `<root>/<pid>/{face.jpg,frame.jpg,mint.json}`; drops them later.

    Owned by `people.PersonsStage`, which is the one object that holds the
    frame, the track's box and the ledger's answer in the same tick. It is not
    a `tick.Stage`: the stage list is task 33 Part A's recorded gate ("the
    deployed tick's `tick_started` row names its **seven** stages") and a
    picture for a human is not worth moving it.
    """

    def __init__(self, root: str | os.PathLike[str] | None = None, *,
                 enabled: bool = True,
                 max_mints: int = MAX_MINTS,
                 max_total_bytes: int = MAX_TOTAL_BYTES,
                 max_px: int = MAX_PX,
                 face_max_px: int = FACE_MAX_PX,
                 quality: int = JPEG_QUALITY,
                 queue_max: int = QUEUE_MAX,
                 wall: Any = time.time) -> None:
        self.root = str(pathlib.Path(root).expanduser()) if root is not None \
            else crops_dir_from_env()
        self.enabled = bool(enabled)
        self.max_mints = int(max_mints)
        self.max_total_bytes = int(max_total_bytes)
        self.max_px = int(max_px)
        self.face_max_px = int(face_max_px)
        self.quality = int(quality)
        self._wall = wall
        self._queue: queue.Queue[_Job | None] = queue.Queue(maxsize=int(queue_max))
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        #: Pids whose crops have already been dropped, newest last. IT IS NOT
        #: BOOKKEEPING FOR ITS OWN SAKE: `people.PersonsStage` asks for the
        #: drop on EVERY TICK that a named person's canonical pid is on a live
        #: track -- there is nothing else it could sensibly do, since the tick
        #: has no memory of what it asked for a second ago -- and without this
        #: a person sitting in frame would queue eight `rmtree` calls a second
        #: against a directory that no longer exists, and could fill
        #: `QUEUE_MAX` and push out a real mint's crop. The drop is idempotent
        #: instead. Bounded for the same reason everything else here is.
        self._dropped: dict[str, None] = {}
        self._closed = False
        self.counters = MintCropCounters()

    # ---- the tick's side: two copies and a put ------------------------

    def capture(self, pid: str, frame: Any, bbox: Any, *,
                meta: dict[str, Any] | None = None) -> bool:
        """A pid was just minted. Copy the pixels; the thread does the rest.

        Returns True when the job was queued. Every refusal is counted and
        none of them is an exception: a missing picture costs a picture, never
        the tick (`faces_stage`'s rule for a bad frame, one seam further in).
        """
        if not self.enabled or self._closed:
            self.counters.skipped_disabled += 1
            return False
        if not safe_pid(pid):
            self.counters.skipped_bad_pid += 1
            log.warning("perception.mint_crops: refusing pid %r as a path", pid)
            return False
        if frame is None:
            # A mint needs an embedded observation and an embedding needs a
            # fresh frame, so this is a stub, a replay with no pixels, or a
            # decoder that produced nothing -- never the deployed path.
            self.counters.skipped_no_frame += 1
            return False
        t0 = time.perf_counter()
        try:
            height, width = frame.shape[:2]
            box = face_box(bbox, width, height)
            if box is None:
                self.counters.skipped_bad_box += 1
                return False
            left, top, right, bottom = box
            face = frame[top:bottom, left:right].copy()
            small = reduce_frame(frame, self.max_px)
        except Exception:  # noqa: BLE001 -- a crop never costs the tick
            self.counters.failures += 1
            log.warning("perception.mint_crops: could not copy the crop for %s",
                        pid, exc_info=True)
            return False
        elapsed = (time.perf_counter() - t0) * 1000.0
        self.counters.capture_ms_last = elapsed
        self.counters.capture_ms_max = max(self.counters.capture_ms_max, elapsed)
        # A pid that is written again is no longer a dropped one. Pids do not
        # repeat (`secrets.token_hex(3)`), but `merge_into`'s rekey moves a
        # bank onto another pid's key and this keeps the two facts consistent.
        self._dropped.pop(pid, None)
        record = {
            "pid": pid,
            "at": self._wall(),
            "frame_wh": [int(width), int(height)],
            "bbox": [round(float(v), 2) for v in bbox],
            "crop_box": [left, top, right, bottom],
            **(meta or {}),
        }
        if not self._submit(_Job(kind="write", pid=pid, face=face, frame=small,
                                 meta=record)):
            return False
        self.counters.captured += 1
        return True

    def drop(self, pid: str, why: str) -> bool:
        """Delete this pid's crops. `why` is one of `resolved` / `expired`.

        WHICH EVENTS REACH HERE IS THE DECISION THIS PART TURNS ON, and the
        third one deliberately does not:

        **resolve -- drops.** The pid is the one a labelled person's row in the
        store is keyed by (`gallery.pid_for(label)`, i.e.
        `entities.face_person_id` on a row that carries a name). Perception
        cannot write that pair: it writes `face_person_id` only on the
        `anon:<pid>` row (`persons_store.py:497`) and a label only on an
        `id:<name>` row (`room.py:833`), and `acl.PERCEPTION` has neither
        `merged_into` nor `retired_reason`. So a labelled row carrying a pid is
        an enrolment -- a person decided this bank is that person -- and the
        crop has no evidential value left: we know who it was. Keeping face
        photographs of a named member of the household in an archive nobody
        reads is the other reason.

        **expire -- drops.** `persons.AnonLedger.consolidate` drops a person
        unseen `TTL_DAYS` 14 (rules 5, "Consolidate and decay"). When the row
        is gone nothing can ever name the crop again: `Person`'s own docstring
        says the row "survives for the 14-day sweep and for Part D's crop", and
        this is the other end of that sentence. **It is NOT the room model's
        42 s presence expiry** (`PERSON_TTL` 30 + `PERSON_LEAVE_HOLD_S` 12,
        which is what the eleven phantoms died of): a crop deleted 42 s after
        it was taken would have been gone hours before anyone was awake to
        look at it, which is the whole of what Part D is for. The brief's
        "when its row expires" is the ledger's row, not the roster's.

        **merge -- does NOT drop, and this is the load-bearing exception.**
        Part C retires a re-minted pid into a labelled person's canonical bank
        every tick, on the gallery's vote: `MATCH_THRESHOLD` 0.4 over a top-3
        mean. That vote can be wrong about a picture on a wall -- Part C found
        `bc079e` and `d7c99f` had each "resolved to Ryan" and cleared nothing
        at the absorb bar (best 0.499 and 0.468), and named them borderline
        ghost-matches. If a merge dropped the crops, a ghost-match would delete
        the only picture of the thing it was wrong about, in precisely the case
        Part D exists to catch. The merge is recorded in
        `AnonLedger.merged[pid]`, which names the pid, which names the
        directory: the crop is what lets someone check that the merge was
        right. A merged pid's crops are left to the ring (see the header).
        """
        if not safe_pid(pid):
            self.counters.skipped_bad_pid += 1
            return False
        if self._closed or pid in self._dropped:
            return False
        if not self._submit(_Job(kind="delete", pid=pid, why=why)):
            return False
        self._dropped[pid] = None
        for stale in list(self._dropped)[:-DROPPED_MEMORY]:
            del self._dropped[stale]
        self.counters.dropped += 1
        if why == "resolved":
            self.counters.dropped_resolved += 1
        elif why == "expired":
            self.counters.dropped_expired += 1
        return True

    @property
    def dropped_pids(self) -> list[str]:
        """The pids this process has dropped, oldest first. For the results and
        for a test that needs to say WHICH pid was dropped rather than how
        many -- the difference between "a merge dropped nothing" and "a merge
        dropped the wrong thing"."""
        return list(self._dropped)

    def note_merge_kept(self) -> None:
        """A merge happened and the crops were deliberately kept. Counted so
        the results can say how often the exception in `drop` applied."""
        self.counters.kept_merged += 1

    # ---- the worker's side -------------------------------------------

    def _submit(self, job: _Job) -> bool:
        self._ensure_thread()
        try:
            self._queue.put_nowait(job)
        except queue.Full:
            self.counters.queue_full += 1
            log.warning("perception.mint_crops: the queue is full; %s for %s dropped",
                        job.kind, job.pid)
            return False
        return True

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="mint-crops",
                                            daemon=True)
            self._thread.start()

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                if job.kind == "write":
                    self._write(job)
                else:
                    self._delete(job)
            except Exception:  # noqa: BLE001 -- the worker outlives its jobs
                self.counters.failures += 1
                log.warning("perception.mint_crops: %s for %s failed",
                            getattr(job, "kind", "?"), getattr(job, "pid", "?"),
                            exc_info=True)
            finally:
                self._queue.task_done()

    def _write(self, job: _Job) -> None:
        from .frame_snapshot import write_jpeg

        target = pathlib.Path(self.root) / job.pid
        target.mkdir(parents=True, exist_ok=True)
        written = 0
        for name, array, max_px in ((FACE_NAME, job.face, self.face_max_px),
                                    (FRAME_NAME, job.frame, self.max_px)):
            if array is None:
                continue
            blob = encode_jpeg(array, max_px=max_px, quality=self.quality)
            if len(blob) > MAX_FILE_BYTES:
                self.counters.oversize += 1
                log.warning("perception.mint_crops: %s/%s is %d B, over the %d B "
                            "cap; not written", job.pid, name, len(blob),
                            MAX_FILE_BYTES)
                continue
            written += write_jpeg(target / name, blob)
        # `mint.json` LAST, so its presence means the mint is complete. Each
        # image is renamed into place on its own (rules 13's shape), so a
        # reader never sees a torn file; this is what makes it never see half
        # a mint either.
        meta = dict(job.meta)
        meta["bytes"] = written
        tmp = target / (META_NAME + ".tmp")
        tmp.write_text(json.dumps(meta, sort_keys=True, indent=2), encoding="utf-8")
        os.replace(tmp, target / META_NAME)
        self.counters.written += 1
        self.counters.bytes_last = written
        self._enforce()

    def _delete(self, job: _Job) -> None:
        target = pathlib.Path(self.root) / job.pid
        if not target.exists():
            return
        shutil.rmtree(target, ignore_errors=True)
        log.info("perception.mint_crops: dropped the crops for %s (%s)",
                 job.pid, job.why or "no reason given")

    def _enforce(self) -> None:
        evicted = enforce_bound(self.root, max_mints=self.max_mints,
                                max_total_bytes=self.max_total_bytes)
        if evicted:
            self.counters.evicted += len(evicted)
            log.info("perception.mint_crops: at the bound (%d mints / %d B); "
                     "evicted the oldest %d: %s", self.max_mints,
                     self.max_total_bytes, len(evicted), ", ".join(evicted))

    # ---- the test's side and the stop --------------------------------

    def flush(self, timeout: float = CLOSE_TIMEOUT_S) -> bool:
        """Wait for the queue to drain. Returns False on the timeout.

        `queue.join()` with no timeout would hang a test on a wedged disk, so
        this polls `unfinished_tasks` instead. Nothing in the tick calls it.
        """
        deadline = time.monotonic() + float(timeout)
        while self._queue.unfinished_tasks:  # type: ignore[attr-defined]
            if time.monotonic() > deadline:
                return False
            time.sleep(0.002)
        return True

    def close(self, timeout: float = CLOSE_TIMEOUT_S) -> None:
        if self._closed:
            return
        self._closed = True
        thread = self._thread
        if thread is not None and thread.is_alive():
            with contextlib.suppress(queue.Full):
                self._queue.put_nowait(None)
            thread.join(timeout=timeout)

    def describe(self) -> dict[str, Any]:
        c = self.counters
        return {
            "root": self.root,
            "enabled": self.enabled,
            "files": [FACE_NAME, FRAME_NAME, META_NAME],
            "max_px": self.max_px,
            "face_max_px": self.face_max_px,
            "quality": self.quality,
            "bound": {
                "mints": self.max_mints,
                "total_bytes": self.max_total_bytes,
                "file_bytes": MAX_FILE_BYTES,
                "queue": self._queue.maxsize,
                "at_the_bound": "the oldest mint directory is deleted, oldest "
                                "first, until both bounds hold (a ring). A full "
                                "queue drops the crop; a file over the file "
                                "bound is not written. Nothing blocks the tick.",
            },
            "drops_on": {
                "resolved": "the pid is the one a NAMED row's face_person_id "
                            "points at -- an enrolment, not a cosine",
                "expired": "the ledger's 14-day sweep dropped the person row "
                           "(persons.TTL_DAYS), not the room's 42 s presence",
                "merged": "NO -- a merge runs on the gallery's vote, which can "
                          "be wrong about a picture on a wall; the crops outlive "
                          "it and the ring reclaims them",
            },
            "dropped_pids": list(self._dropped),
            "captured": c.captured,
            "written": c.written,
            "dropped": {"total": c.dropped, "resolved": c.dropped_resolved,
                        "expired": c.dropped_expired},
            "kept_through_a_merge": c.kept_merged,
            "skipped": {"disabled": c.skipped_disabled, "no_frame": c.skipped_no_frame,
                        "bad_box": c.skipped_bad_box, "bad_pid": c.skipped_bad_pid},
            "queue_full": c.queue_full,
            "oversize": c.oversize,
            "failures": c.failures,
            "evicted": c.evicted,
            "bytes_last": c.bytes_last,
            "capture_ms_last": round(c.capture_ms_last, 4),
            "capture_ms_max": round(c.capture_ms_max, 4),
        }


__all__ = [
    "CLOSE_TIMEOUT_S",
    "DEFAULT_DIR",
    "DROPPED_MEMORY",
    "DIR_ENV",
    "ENABLE_ENV",
    "FACE_MAX_PX",
    "FACE_NAME",
    "FACE_PAD",
    "FRAME_NAME",
    "JPEG_QUALITY",
    "MAX_FILE_BYTES",
    "MAX_MINTS",
    "MAX_PX",
    "MAX_TOTAL_BYTES",
    "META_NAME",
    "QUEUE_MAX",
    "MintCropCounters",
    "MintCrops",
    "crops_dir_from_env",
    "dir_bytes",
    "enabled_from_env",
    "encode_jpeg",
    "enforce_bound",
    "face_box",
    "reduce_frame",
    "safe_pid",
]
