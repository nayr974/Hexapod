"""Brief 781: the scene collector, for 780's yardstick. An instrument, not a sense.

780 asks him to judge what the vision readers were shown against what they
answered. Until this module nothing kept it: SEV's clip lives 200 ms on tmpfs
(`sev.build_clip`'s scratch file), one keyframe per EMITTED event lives
`sev.KEYFRAME_KEEP_S` (30 min), and the gist's frame is not kept at all. 765's
crops are of THINGS, which no reading can be scored on. So this module keeps,
on gx10-1 only, what the readers were given and what they answered.

WHAT IS KEPT. Two kinds of ITEM:

  clip -- a scene event whose clip went to the describer: its source frames
          as they arrived from the Pi (`Frame.payload`, the shell's 1920x1080
          q65 JPEG, BEFORE `build_clip`'s downscale to `CLIP_MAX_EDGE`), so a
          sharper-crop arm has something to cut from; with the event id, the
          trigger, the description returned (raw, and its parsed lines and
          class) and whether his speech stopped it (`speech_stopped`: the
          describe aborted on his voice onset, no description).
  gist -- a gist call's one frame (the Pi's JPEG when the tick still holds the
          bytes of the frame the gist was handed, else the decoded frame
          encoded here at q90 full size, never the 640 px one the model read)
          with the reading returned: count (`people_in_frame`), activity,
          interruptible, and the sentence.

THE PACING IS THE INSTRUMENT'S, NOT THE READERS'. A clip is kept unless a clip
was kept in the last `CLIP_EVERY_S`; a gist frame is kept only when NO item of
either kind was kept in the last `QUIET_S` (five minutes) -- the quiet stratum:
him still at the desk fires no motion trigger, so the gist is the only reader
that looked. `CLIP_EVERY_S` is 120 s and not the brief's 60 s, by the brief's
own rule (a day projecting over 2 GB lengthens it): a clip is ~9 frames of
the Pi's ~235 KB JPEG (results 38 window 4, `Content-Length` p50 234,689 B,
max 246,942 B) = ~2.1 MB, and SEV describes ~250 an hour (results 106 A.1.1),
so the pacing is what bounds the day: 1,440 clips at 60 s is ~3.0 GB, 720 at
120 s is ~1.5 GB (~1.8 GB at ten max-size frames), plus at most 288 gist
frames (~68 MB) on a day with no clip at all.

THE SIDECAR. One JSON line per item in `<day>/scenes.jsonl`: id, kind, time,
head pose (per frame for a clip, through `PoseReader.frame_pose`, measured
only), the file names and their bytes, the reading, and `names` -- the names
in view on the room row the tick last published (`RoomStage.last_payload`,
the occupancy `person.enter` is derived from) when the tick holds one, else
null. No pixel is in the sidecar.

OFF THE TICK, AND NEVER INTO THE EMIT PATH. The offers come from SEV's and the
gist's own worker threads, after the reply; the tick's only cost is a
reference to bytes it already holds and, when an item is due, one pose read
per frame. An offer is one `put_nowait`; a full queue skips the item and
counts it, and an offer that raises is counted and swallowed, so nothing here
can stop an event emitting or a gist folding. The write and the ring run on
this module's thread.

THE BOUND IS DAYS. One mode-700 directory per UTC day under the root (mode
700): `~/bench-archive/perception/scenes/<day>/`, beside 765's `things/`. At
each write the collector empties every day directory but the newest
`KEEP_DAYS` (two), EXCEPT a file with a second hard link: 780's freeze links
its sample into `yardstick/`, and a linked file is that sample, so it stays
(its directory stays while it holds one). Nothing else evicts; nothing here
is viewed, copied or sent off the box.

ONE SETTING ENDS IT: `PERCEPTION_SCENES_KEPT=0` (default on).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import logging
import os
import pathlib
import queue
import re
import threading
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_DIR = "~/bench-archive/perception/scenes"
DIR_ENV = "PERCEPTION_SCENES_KEPT_DIR"
ENABLE_ENV = "PERCEPTION_SCENES_KEPT"
KIND_CLIP = "clip"
KIND_GIST = "gist"
#: A clip is kept unless one was kept this recently. The brief's 60 s,
#: lengthened to keep a day under 2 GB (the module docstring's arithmetic).
CLIP_EVERY_S = 120.0
#: A gist frame is kept only when no item of either kind was kept this recently.
QUIET_S = 300.0
#: The ring: day directories kept, newest first.
KEEP_DAYS = 2
#: A gist frame with no Pi bytes is encoded here at full size.
GIST_JPEG_QUALITY = 90
QUEUE_MAX = 4
SIDECAR = "scenes.jsonl"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOSE_TIMEOUT_S = 5.0


def scenes_dir_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return str(pathlib.Path(env.get(DIR_ENV) or DEFAULT_DIR).expanduser())


def enabled_from_env(env: Any = None) -> bool:
    env = os.environ if env is None else env
    value = str(env.get(ENABLE_ENV, "1")).strip().lower()
    return value not in ("0", "off", "false", "no", "")


@dataclass
class ScenesCounters:
    offered_clips: int = 0
    offered_gists: int = 0
    queued: int = 0
    written: int = 0
    skipped_disabled: int = 0
    skipped_paced: int = 0
    skipped_no_frame: int = 0
    queue_full: int = 0
    offer_failures: int = 0
    failures: int = 0
    days_removed: int = 0
    files_removed: int = 0
    linked_kept: int = 0
    bytes_written: int = 0


@dataclass
class _Item:
    day: str
    meta: dict[str, Any]
    #: (file name, JPEG bytes or a BGR array to encode)
    images: list[tuple[str, Any]] = field(default_factory=list)


class ScenesKept:
    """Shared by `sev.SevStage` and `gist.GistStage` (one pacing across both).
    Built by `tick.build_stages` for the deployed path only, never a replay."""

    def __init__(self, root: str | os.PathLike[str] | None = None, *,
                 enabled: bool = True, clip_every_s: float = CLIP_EVERY_S,
                 quiet_s: float = QUIET_S, keep_days: int = KEEP_DAYS,
                 queue_max: int = QUEUE_MAX, pose: Any = None,
                 start_worker: bool = True) -> None:
        self.root = (str(pathlib.Path(root).expanduser()) if root is not None
                     else scenes_dir_from_env())
        self.enabled = bool(enabled)
        self.clip_every_s = float(clip_every_s)
        self.quiet_s = float(quiet_s)
        self.keep_days = int(keep_days)
        self.pose = pose
        #: `() -> list[str] | None`, set by the tick once `room` exists.
        self.names_source: Any = None
        self.start_worker = bool(start_worker)
        self._queue: queue.Queue[_Item | None] = queue.Queue(maxsize=int(queue_max))
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_clip: float | None = None
        self._last_any: float | None = None
        self._seq = 0
        self._closed = False
        self.counters = ScenesCounters()

    # ---- the pacing ------------------------------------------------------

    def clip_due(self, wall: float) -> bool:
        if not self.enabled or self._closed:
            return False
        last = self._last_clip
        return last is None or float(wall) - last >= self.clip_every_s

    def gist_due(self, wall: float) -> bool:
        if not self.enabled or self._closed:
            return False
        last = self._last_any
        return last is None or float(wall) - last >= self.quiet_s

    # ---- what the callers read cheaply -----------------------------------

    def heads(self, walls: list[float]) -> list[dict[str, Any] | None]:
        """The measured head at each instant, or None per instant. Never raises."""
        out: list[dict[str, Any] | None] = []
        for when in walls:
            pose = None
            if self.pose is not None:
                try:
                    pose = self.pose.frame_pose(float(when), sent_fallback=False)
                except Exception:  # noqa: BLE001 -- a pose never costs an item
                    pose = None
            out.append(None if pose is None else {
                "yaw_deg": _num(getattr(pose, "yaw_deg", None)),
                "pitch_deg": _num(getattr(pose, "pitch_deg", None)),
                "source": getattr(pose, "source", None)})
        return out

    def names(self) -> list[str] | None:
        source = self.names_source
        if source is None:
            return None
        try:
            names = source()
        except Exception:  # noqa: BLE001 -- the names never cost an item
            return None
        return None if names is None else sorted(str(n) for n in names)

    # ---- the offers (called from the readers' worker threads) -----------

    def offer_clip(self, frames: list[tuple[float, bytes]], *, wall: float,
                   event_id: str | None, trigger: str | None,
                   description: str | None, speech_stopped: bool,
                   reading: dict[str, Any] | None = None,
                   heads: list[Any] | None = None) -> bool:
        """A scene event's source frames and its answer. Never raises."""
        try:
            self.counters.offered_clips += 1
            return self._offer_clip(frames, wall=wall, event_id=event_id,
                                    trigger=trigger, description=description,
                                    speech_stopped=speech_stopped,
                                    reading=reading, heads=heads)
        except Exception:  # noqa: BLE001 -- never into the emit path
            self.counters.offer_failures += 1
            log.warning("perception.scenes_kept: a clip offer failed", exc_info=True)
            return False

    def offer_gist(self, image: Any, *, wall: float, frame_ts: str | None,
                   reading: dict[str, Any], heads: list[Any] | None = None) -> bool:
        """A gist call's one frame (Pi JPEG bytes, or a BGR array) and its
        reading. Never raises."""
        try:
            self.counters.offered_gists += 1
            return self._offer_gist(image, wall=wall, frame_ts=frame_ts,
                                    reading=reading, heads=heads)
        except Exception:  # noqa: BLE001 -- never into the fold
            self.counters.offer_failures += 1
            log.warning("perception.scenes_kept: a gist offer failed", exc_info=True)
            return False

    def _offer_clip(self, frames: list[tuple[float, bytes]], *, wall: float,
                    event_id: str | None, trigger: str | None,
                    description: str | None, speech_stopped: bool,
                    reading: dict[str, Any] | None,
                    heads: list[Any] | None) -> bool:
        if not self.enabled or self._closed:
            self.counters.skipped_disabled += 1
            return False
        frames = [(t, p) for t, p in (frames or []) if p]
        if not frames:
            self.counters.skipped_no_frame += 1
            return False
        with self._lock:
            if not self.clip_due(wall):
                self.counters.skipped_paced += 1
                return False
            item_id, stamp = self._mint(KIND_CLIP, wall)
            images = [(f"{item_id}-{n:02d}.jpg", payload)
                      for n, (_, payload) in enumerate(frames)]
            if heads is None or len(heads) != len(frames):
                heads = [None] * len(frames)
            meta = self._meta(item_id, KIND_CLIP, stamp, heads)
            meta.update({
                "event_id": event_id, "trigger": trigger,
                "frame_ts": [_iso(t) for t, _ in frames],
                "reading": {"description": description,
                            "speech_stopped": bool(speech_stopped),
                            **(reading or {})},
            })
            if not self._submit(_Item(day=stamp.strftime("%Y-%m-%d"), meta=meta,
                                      images=images)):
                return False
            self._last_clip = float(wall)
            self._last_any = float(wall)
        return True

    def _offer_gist(self, image: Any, *, wall: float, frame_ts: str | None,
                    reading: dict[str, Any], heads: list[Any] | None) -> bool:
        if not self.enabled or self._closed:
            self.counters.skipped_disabled += 1
            return False
        if image is None:
            self.counters.skipped_no_frame += 1
            return False
        with self._lock:
            if not self.gist_due(wall):
                self.counters.skipped_paced += 1
                return False
            item_id, stamp = self._mint(KIND_GIST, wall)
            meta = self._meta(item_id, KIND_GIST, stamp, heads or [None])
            meta.update({"frame_ts": [frame_ts], "reading": dict(reading)})
            item = _Item(day=stamp.strftime("%Y-%m-%d"), meta=meta,
                         images=[(f"{item_id}.jpg", image)])
            if not self._submit(item):
                return False
            self._last_any = float(wall)
        return True

    def _mint(self, kind: str, wall: float) -> tuple[str, dt.datetime]:
        self._seq += 1
        stamp = dt.datetime.fromtimestamp(float(wall), dt.UTC)
        return f"{kind}-{stamp.strftime('%Y%m%dT%H%M%S')}-{self._seq}", stamp

    def _meta(self, item_id: str, kind: str, stamp: dt.datetime,
              heads: list[Any]) -> dict[str, Any]:
        return {"id": item_id, "kind": kind,
                "ts": stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "head": list(heads), "names": self.names()}

    def _submit(self, item: _Item) -> bool:
        if self.start_worker:
            self._ensure_thread()
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            self.counters.queue_full += 1
            return False
        self.counters.queued += 1
        return True

    def _ensure_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="scenes-kept",
                                        daemon=True)
        self._thread.start()

    # ---- the worker's side ---------------------------------------------

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                self.write(item)
            except Exception:  # noqa: BLE001 -- the worker outlives its items
                self.counters.failures += 1
                log.warning("perception.scenes_kept: a write failed", exc_info=True)
            finally:
                self._queue.task_done()

    def drain(self) -> int:
        """Tests: run what is queued on THIS thread (no worker started). A
        write that fails is counted exactly as the worker counts it."""
        n = 0
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                return n
            try:
                if item is not None:
                    self.write(item)
                    n += 1
            except Exception:  # noqa: BLE001 -- the worker's own rule
                self.counters.failures += 1
                log.warning("perception.scenes_kept: a write failed", exc_info=True)
            finally:
                self._queue.task_done()

    def write(self, item: _Item) -> None:
        from .frame_snapshot import write_jpeg

        root = _private_dir(pathlib.Path(self.root))
        day = _private_dir(root / item.day)
        files, sizes = [], []
        for name, image in item.images:
            blob = image if isinstance(image, (bytes, bytearray)) else _encode(image)
            write_jpeg(day / name, bytes(blob))
            os.chmod(day / name, 0o600)
            files.append(name)
            sizes.append(len(blob))
        row = dict(item.meta, files=files, bytes=sizes)
        with open(day / SIDECAR, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, default=str) + "\n")
        os.chmod(day / SIDECAR, 0o600)
        self.counters.written += 1
        self.counters.bytes_written += sum(sizes)
        self.counters.days_removed += self.ring(root)

    def ring(self, root: pathlib.Path) -> int:
        """Empty every day directory but the newest `keep_days`, keeping any
        file with a second hard link (780's frozen sample); a directory goes
        only once it is empty. Returns the directories removed."""
        days = sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name))
        old = days[:-self.keep_days] if self.keep_days > 0 else days
        removed = 0
        linked = 0
        for directory in old:
            kept = 0
            for entry in directory.iterdir():
                try:
                    st = entry.lstat()
                    if entry.is_file() and not entry.is_symlink() and st.st_nlink > 1:
                        kept += 1
                        continue
                    if entry.is_dir() and not entry.is_symlink():
                        kept += 1          # not this collector's; left alone
                        continue
                    entry.unlink()
                    self.counters.files_removed += 1
                except OSError:
                    kept += 1
                    log.warning("perception.scenes_kept: the ring could not remove %s",
                                entry, exc_info=True)
            linked += kept
            if kept == 0:
                with contextlib.suppress(OSError):
                    directory.rmdir()
                    removed += 1
                    log.info("perception.scenes_kept: the ring removed %s",
                             directory.name)
        self.counters.linked_kept = linked
        return removed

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
        return {
            "root": self.root, "enabled": self.enabled, "setting": ENABLE_ENV,
            "clip_every_s": self.clip_every_s, "quiet_s": self.quiet_s,
            "keep_days": self.keep_days,
            "bound": ("days: every UTC day directory but the newest "
                      f"{self.keep_days} is emptied by the collector at each "
                      "write, except a file with a second hard link"),
            "counters": vars(self.counters),
        }


def _encode(bgr: Any) -> bytes:
    """Full size (the longest edge is the fit, so nothing is resized), through
    765's and the mint crops' one encoder (cv2, else Pillow)."""
    from .mint_crops import encode_jpeg

    return encode_jpeg(bgr, max_px=int(max(bgr.shape[:2])), quality=GIST_JPEG_QUALITY)


def _private_dir(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def _num(v: Any) -> float | None:
    return None if v is None else round(float(v), 3)


def _iso(wall: float) -> str:
    return (dt.datetime.fromtimestamp(float(wall), dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


__all__ = ["CLIP_EVERY_S", "DEFAULT_DIR", "ENABLE_ENV", "KEEP_DAYS", "KIND_CLIP",
           "KIND_GIST", "QUIET_S", "ScenesKept", "enabled_from_env"]
