"""Brief 765: crops of things, for 736's question. An instrument, not a sense.

736 asks whether the same thing can be recognised by its look across a day of
light and head movement. Perception keeps no picture of a thing: an object row
carries a key, a name, a bearing and a time, never a box, and the only frames
kept are SEV's 30-minute keyframes (736's first read). So this module keeps
them, on gx10-1 only, for the length of the measurement.

WHAT IS KEPT. A FIXTURE is a name at one place: the thing's name plus the
bin of its bearing through the head pose (`fixture_key`; 10 degree bins of
`body_frame_yaw_deg`, so the same lamp is the same fixture whichever way the
head turned to see it -- 736's SAME, across head poses). With no head pose the
camera-frame bearing is binned instead and the key says `cam`. For each
fixture AT MOST ONE CROP A WINDOW (`WINDOW_S`, ten minutes), however many
frames pass; and in the frame where a fixture is due, every other admitted
thing sighted in that frame is cropped with it (`role: "other"`), which is
736's DIFFERENT pair (two things in one frame). An `other` crop does not use up
its own fixture's window.

THE SIDECAR. One JSON line per crop in `<day>/crops.jsonl`: crop id and file,
frame id (shared by the crops of one frame), thing key, fixture key, name,
role, time, head yaw and pitch and the pose's source, the camera bearing and
the body-frame one, the box and the crop's size, the frame's size, and the
crop's mean level. `light` is null: perception classes a frame's brightness
(`room.LIGHT_*`), not lamp against daylight, so the field says it does not
know rather than guess. No pixel is in the sidecar.

OFF THE TICK. The tick pays the array slices' copies and one `put_nowait`; the
encode, the write and the ring run on this module's thread. A full queue drops
the frame's crops and counts it; a tick already over `BEHIND_MS` when the crop
is due skips it and counts it (the window stays open, so the next frame takes
it). A voice turn therefore costs it nothing: it never waits.

THE BOUND IS DAYS. One directory per UTC day under the root (mode 700, as is
the root); at each write the collector removes every day directory but the
newest `KEEP_DAYS` (two). At about 3k crops and 60-90 MB a day that is the
bound that keeps the disk certain, and it is the only one: nothing else
evicts. Nothing here is viewed, copied or sent off the box.

ONE SETTING ENDS IT: `PERCEPTION_THING_CROPS=0` (default on). Removing this
module and its directory is 736's last step.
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
import shutil
import threading
import time
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_DIR = "~/bench-archive/perception/things"
DIR_ENV = "PERCEPTION_THING_CROPS_DIR"
ENABLE_ENV = "PERCEPTION_THING_CROPS"
#: One crop per fixture per window.
WINDOW_S = 600.0
#: The fixture's place: bins of the body-frame (else camera-frame) bearing.
BEARING_BIN_DEG = 10.0
#: The ring: day directories kept, newest first.
KEEP_DAYS = 2
#: A crop's longest side, encoded. Crops smaller than this are kept as they are.
CROP_MAX_PX = 512
JPEG_QUALITY = 90
QUEUE_MAX = 8
#: The tick is behind when the objects stage has already spent this long on
#: this call when a crop falls due (the detector's own run included).
BEHIND_MS = 250.0
SIDECAR = "crops.jsonl"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOSE_TIMEOUT_S = 5.0


def crops_dir_from_env(env: Any = None) -> str:
    env = os.environ if env is None else env
    return str(pathlib.Path(env.get(DIR_ENV) or DEFAULT_DIR).expanduser())


def enabled_from_env(env: Any = None) -> bool:
    env = os.environ if env is None else env
    value = str(env.get(ENABLE_ENV, "1")).strip().lower()
    return value not in ("0", "off", "false", "no", "")


def fixture_key(label: str, body_yaw_deg: float | None, camera_bearing_deg: float) -> str:
    """`name@<bin>` through the head pose, else `name@cam<bin>`."""
    if body_yaw_deg is not None:
        return f"{label}@{int(round(body_yaw_deg / BEARING_BIN_DEG) * BEARING_BIN_DEG)}"
    return f"{label}@cam{int(round(camera_bearing_deg / BEARING_BIN_DEG) * BEARING_BIN_DEG)}"


@dataclass
class Thing:
    """One admitted thing sighted in this frame, as the stage hands it over."""

    key: str
    label: str
    bbox: tuple[float, float, float, float]
    camera_bearing_deg: float
    body_yaw_deg: float | None = None


@dataclass
class ThingCropCounters:
    frames: int = 0
    queued: int = 0
    written: int = 0
    skipped_disabled: int = 0
    skipped_no_frame: int = 0
    skipped_behind: int = 0
    queue_full: int = 0
    failures: int = 0
    days_removed: int = 0
    capture_ms_last: float = 0.0
    capture_ms_max: float = 0.0


@dataclass
class _Job:
    day: str
    crops: list[tuple[Any, dict[str, Any]]] = field(default_factory=list)


class ThingCrops:
    """Owned by `objects.ObjectsStage`: the one object holding the frame, the
    boxes and the pose of a sighting in the same tick. Not a tick stage."""

    def __init__(self, root: str | os.PathLike[str] | None = None, *,
                 enabled: bool = True, window_s: float = WINDOW_S,
                 keep_days: int = KEEP_DAYS, queue_max: int = QUEUE_MAX,
                 behind_ms: float = BEHIND_MS, start_worker: bool = True) -> None:
        self.root = (str(pathlib.Path(root).expanduser()) if root is not None
                     else crops_dir_from_env())
        self.enabled = bool(enabled)
        self.window_s = float(window_s)
        self.keep_days = int(keep_days)
        self.behind_ms = float(behind_ms)
        self.start_worker = bool(start_worker)
        self._queue: queue.Queue[_Job | None] = queue.Queue(maxsize=int(queue_max))
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        #: fixture key -> wall time of its last crop (role `fixture`).
        self._last: dict[str, float] = {}
        self._seq = 0
        self._closed = False
        self.counters = ThingCropCounters()

    # ---- the tick's side: slices, copies and a put ---------------------

    def due(self, things: list[Thing], wall: float) -> list[str]:
        """The fixture keys among `things` whose window is open."""
        out = []
        for t in things:
            k = fixture_key(t.label, t.body_yaw_deg, t.camera_bearing_deg)
            last = self._last.get(k)
            if (last is None or wall - last >= self.window_s) and k not in out:
                out.append(k)
        return out

    def offer(self, frame: Any, things: list[Thing], *, wall: float,
              head: Any = None, spent_ms: float = 0.0) -> int:
        """This frame's admitted things. Returns the crops queued (0 when no
        fixture is due, the tick is behind, or the queue is full)."""
        if not self.enabled or self._closed:
            self.counters.skipped_disabled += 1
            return 0
        if not things:
            return 0
        due = self.due(things, wall)
        if not due:
            return 0
        if frame is None:
            self.counters.skipped_no_frame += 1
            return 0
        if spent_ms > self.behind_ms:
            self.counters.skipped_behind += 1
            return 0
        t0 = time.perf_counter()
        self._seq += 1
        stamp = dt.datetime.fromtimestamp(wall, dt.UTC)
        frame_id = f"{stamp.strftime('%Y%m%dT%H%M%S')}-{self._seq}"
        height, width = frame.shape[:2]
        job = _Job(day=stamp.strftime("%Y-%m-%d"))
        taken: set[str] = set()
        for n, t in enumerate(things):
            box = _clamp(t.bbox, width, height)
            if box is None:
                continue
            k = fixture_key(t.label, t.body_yaw_deg, t.camera_bearing_deg)
            role = "fixture" if (k in due and k not in taken) else "other"
            if role == "fixture":
                taken.add(k)
            left, top, right, bottom = box
            pixels = frame[top:bottom, left:right].copy()
            job.crops.append((pixels, {
                "crop_id": f"{frame_id}-{n}",
                "frame_id": frame_id,
                "thing_key": t.key,
                "fixture_key": k,
                "name": t.label,
                "role": role,
                "ts": stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "head_yaw_deg": _num(getattr(head, "yaw_deg", None)),
                "head_pitch_deg": _num(getattr(head, "pitch_deg", None)),
                "head_pose_source": getattr(head, "source", None),
                "camera_bearing_deg": round(float(t.camera_bearing_deg), 3),
                "body_yaw_deg": _num(t.body_yaw_deg),
                "box": [left, top, right, bottom],
                "crop_w": right - left, "crop_h": bottom - top,
                "frame_w": int(width), "frame_h": int(height),
                "light": None,
            }))
        if not taken:
            return 0
        elapsed = (time.perf_counter() - t0) * 1000.0
        self.counters.capture_ms_last = elapsed
        self.counters.capture_ms_max = max(self.counters.capture_ms_max, elapsed)
        if not self._submit(job):
            return 0
        for k in taken:
            self._last[k] = wall
        self.counters.frames += 1
        self.counters.queued += len(job.crops)
        return len(job.crops)

    def _submit(self, job: _Job) -> bool:
        if self.start_worker:
            self._ensure_thread()
        try:
            self._queue.put_nowait(job)
        except queue.Full:
            self.counters.queue_full += 1
            return False
        return True

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="thing-crops",
                                            daemon=True)
            self._thread.start()

    # ---- the worker's side ---------------------------------------------

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                self.write(job)
            except Exception:  # noqa: BLE001 -- the worker outlives its jobs
                self.counters.failures += 1
                log.warning("perception.thing_crops: a write failed", exc_info=True)
            finally:
                self._queue.task_done()

    def drain(self) -> int:
        """Tests: run what is queued on THIS thread (no worker started)."""
        n = 0
        while True:
            try:
                job = self._queue.get_nowait()
            except queue.Empty:
                return n
            if job is not None:
                self.write(job)
                n += 1
            self._queue.task_done()

    def write(self, job: _Job) -> None:
        from .frame_snapshot import write_jpeg
        from .mint_crops import encode_jpeg

        root = _private_dir(pathlib.Path(self.root))
        day = _private_dir(root / job.day)
        lines = []
        for pixels, meta in job.crops:
            blob = encode_jpeg(pixels, max_px=CROP_MAX_PX, quality=JPEG_QUALITY)
            name = f"{meta['crop_id']}.jpg"
            write_jpeg(day / name, blob)
            os.chmod(day / name, 0o600)
            row = dict(meta, file=name, bytes=len(blob),
                       luma_mean=round(float(pixels.mean()), 2) if pixels.size else None)
            lines.append(json.dumps(row, sort_keys=True))
            self.counters.written += 1
        with open(day / SIDECAR, "a", encoding="utf-8") as handle:
            handle.write("".join(line + "\n" for line in lines))
        os.chmod(day / SIDECAR, 0o600)
        self.counters.days_removed += self.ring(root)

    def ring(self, root: pathlib.Path) -> int:
        """Remove every day directory but the newest `keep_days`. The collector
        is the only thing that removes, and it removes only its own days."""
        days = sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name))
        old = days[:-self.keep_days] if self.keep_days > 0 else days
        for p in old:
            shutil.rmtree(p, ignore_errors=True)
            log.info("perception.thing_crops: the ring removed %s", p.name)
        return len(old)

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
            "window_s": self.window_s, "bearing_bin_deg": BEARING_BIN_DEG,
            "keep_days": self.keep_days, "behind_ms": self.behind_ms,
            "bound": ("days: every UTC day directory but the newest "
                      f"{self.keep_days} is removed by the collector at each write"),
            "fixtures": len(self._last), "counters": vars(self.counters),
        }


def _private_dir(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def _num(v: Any) -> float | None:
    return None if v is None else round(float(v), 3)


def _clamp(bbox: Any, width: int, height: int) -> tuple[int, int, int, int] | None:
    x1, y1, x2, y2 = (float(v) for v in bbox)
    left, top = max(0, int(x1)), max(0, int(y1))
    right, bottom = min(int(width), int(round(x2))), min(int(height), int(round(y2)))
    if right - left < 2 or bottom - top < 2:
        return None
    return left, top, right, bottom


__all__ = ["DEFAULT_DIR", "ENABLE_ENV", "KEEP_DAYS", "WINDOW_S", "Thing", "ThingCrops",
           "enabled_from_env", "fixture_key"]
