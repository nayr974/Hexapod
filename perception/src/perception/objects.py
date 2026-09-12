"""Objects as a tick stage: the detector, the object half of the room model,
and the `entities` rows with bearings. Task 31 Part D.

WHAT THE BRIEF ASKS. `docs/tasks/31-head-perception-slice-1.md`, Part D:
"objects from the head camera (YOLO-World or the model the rules file names)
into `entities` with bearings".

THE MODEL AND THE CADENCE ARE BOTH THE RULES FILE'S, QUOTED AT THEIR
CONSTANTS -- the detector's row is `detect_objects`' docstring (section 11),
and the rate is section 10, "Worker cadences":

    object detector `1.0` fps, gated on a person seen within `300 s`; pose
    `4` fps ceiling ...; depth demand-driven, `>= 2.0 s` apart
    (`presence.py:126-136`; `config.py:108-110`, `170`)

1.0 fps is CARRIED. The person gate is implemented and **off by default**, with
its constant kept; see `PERSON_GATE_S`.

THE PERSISTENCE RULES ARE ALREADY DERIVED AND ARE NOT RE-DECIDED HERE.
`persistence.py` carried every object number in Part B.2 and said, at the top of
its object half: "Nothing detects an object this slice (that is Part D); these
are here so the numbers have a home." This is that home being used --
`OBJECT_SIGHTING_BOOST` 0.25, `OBJECT_ADMIT_TH` 0.35, `OBJECT_FORGET_TH` 0.10,
`OBJECT_TTL_S` 60 s (re-derived from 300 in B.2.3: the raise's recorded reason
is "the robot is stationary", which the hexapod is not),
`OBJECT_BOOST_ONCE_PER_FRAME`, `OBJECT_MATCH_IOU` 0.25 and `OBJECT_MATCH_GRID`
4. Not one of them is chosen again in this file.

`object.leave` CANNOT FIRE ON THIS SLICE, AND THAT IS INHERITED, NOT NEW.
`persistence.object_should_leave` needs `head_positions_since_seen >= 2` and
`Viewpoints` is frozen at one viewpoint (no head-pose frame in body protocol
v1, no optical flow) -- so a decayed object is never *declared* gone. What
bounds the model instead is the other half of the same rules row, which has no
viewpoint clause: "never-admitted entities below 0.10 drop silently"
(`room_model.py:59-60`, `1323-1337`). An admitted object therefore decays to
confidence 0.0 and stays as a row; a flicker that never reached 0.35 is
dropped. The consequence is stated in the results file and is a real cost of
having one viewpoint, not an oversight of this file.

THE BEARING IS RE-USED, NOT RE-DERIVED. `room.bearing_rad` and
`pixel_scale.focal_px`: `f_x = (W/2) / tan(HFOV/2) = 960 / tan(49 deg) =
834.52 px` on the decoded 1920x1080 frame at the documented 98 deg HFOV, and
`theta = atan((cx - W/2) / f_x)`, +right, 0 on the optical axis. It is a bearing
in the camera's own optical frame (`room.IDENTITY_TF` = `head_camera`) because
nothing on this slice knows where the head was pointing -- the same statement,
for the same hardware reason, that Part B.3 made about people.

NO SECOND FRAME COPY. The stage reads the host BGR array `FaceStage` already
built for `detect` (`faces_stage.as_bgr`, the device-to-host copy Part B.1
measured and recorded). If the face stage did not produce one -- a stale tick, a
detector that did not build -- this stage does nothing, because there is nothing
new to look at.

WHAT REACHES THE STORE, AND WHAT THE ACL LETS THROUGH.
`brain/src/brain/store/acl.py`, `PERCEPTION`: `entities` takes any key with
`kind` in `{person, object}` and the columns `{kind, label, x, y, z, yaw,
frame, last_seen, confidence, source}`. So an object row carries its class in
`label`, its persistence in `confidence` (rules 13: "`entities` kind `object`,
`confidence` = persistence"), its bearing in `yaw`, `head_camera` in `frame`,
and nothing else. The score, the bbox, the sighting count and the grid cell are
NOT columns the ACL admits and are not written -- they stay in memory and on the
`object.enter` ledger row. `x`/`y`/`z` are never written, for `IDENTITY_TF`'s
reason: `blocks.py:282-305` reads them as metres in the map frame.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .detect_objects import DEFAULT_IMGSZ, ObjectDetection, ObjectDetector
from .ingest_head import FrameSlot
from .persistence import (
    OBJECT_ADMIT_TH,
    OBJECT_BOOST_ONCE_PER_FRAME,
    OBJECT_FORGET_TH,
    OBJECT_MATCH_GRID,
    OBJECT_MATCH_IOU,
    OBJECT_TTL_S,
    decay,
    object_should_leave,
    sight_object,
)
from .pixel_scale import DECODED_W
from .room import ENTITY_SOURCE, HEARTBEAT_S, IDENTITY_TF, _iso, bearing_rad

log = logging.getLogger(__name__)

#: rules 10, "Worker cadences": "object detector `1.0` fps". CARRY.
OBJECT_FPS = 1.0

#: rules 10, same row: "gated on a person seen within `300 s`". The constant is
#: carried; the gate is **off by default on this slice** and the reason is a
#: measurement, not a preference. RRRobot's gate exists because its object
#: detector is ONNX Runtime on a Mac CPU beside a 4 Hz face loop, and an empty
#: room is the case it cannot afford. Here the detector is TensorRT on the
#: GB10 and its measured cost is on the cell in the results file; gating it on
#: a person would also mean the room model knows nothing about a room until
#: somebody walks into it, which is the opposite of what "the shoe by the door"
#: is for (REWRITE-PLAN 6.4). Set `ObjectsStage(person_gate_s=300.0)` to carry
#: it verbatim.
PERSON_GATE_S = 300.0

#: rules 11, "Object detector", by way of the sidecar: the detector's own
#: input size, used only for the describe row.
DEFAULT_INPUT = DEFAULT_IMGSZ

#: `entities.kind` for these rows (`store.md`; ACL `kinds={person, object}`).
ENTITY_KIND = "object"

#: The key prefix. `room.py` keys people `id:<name>` / `anon:<pid>` /
#: `tr:<track_id>` (rules 5); objects get their own prefix so one table's keys
#: say which writer minted them and a class name can never collide with a
#: person's name.
KEY_PREFIX = "obj"

#: `store.md`: "`writer` is the process or module name". rules 1 opens with
#: "Two writers: the tick loop for people, the object worker for objects", so
#: the two are two names on the row and not one.
OBJECT_WRITER = "perception.objects"

#: THE WRITE CADENCE, AND IT IS B.3'S DECISION RE-USED RATHER THAN A NEW ONE.
#: An object's `confidence` IS its persistence, which decays on every tick, so a
#: row keyed on "has anything changed" would write at the full pull rate for as
#: long as the object is remembered -- 8 writes a second per object into a live
#: brain, each firing the markdown view hook. That is precisely the fault
#: `RoomStage._signature_of` is written against ("a bearing and an age move on
#: EVERY tick"), and the first Part D cell reproduced it: `obj:shelf:1` was
#: written at 0.4748, 0.4728, 0.4712 on three consecutive ticks. So the same
#: rule applies here: a row is written when something a CONSUMER DECIDES ON
#: changes -- the label, the bearing bucket, admission -- and otherwise at
#: `RoomStage`'s own 5 s heartbeat, which is what carries the decayed
#: confidence.
ENTITY_HEARTBEAT_S = HEARTBEAT_S

#: The bearing bucket the signature uses. `room_renderer`'s off-camera recall
#: speaks in 15/50/105/165-degree buckets (rules 9), so a bearing change below a
#: degree cannot change any sentence a consumer produces. One degree in radians.
BEARING_EPS_RAD = 0.0175


def grid_cell(bbox: tuple[float, float, float, float], frame_wh: tuple[int, int],
              n: int = OBJECT_MATCH_GRID) -> tuple[int, int]:
    """Which cell of the `n x n` grid the box's centre falls in. rules 1."""
    w, h = frame_wh
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    col = min(n - 1, max(0, int(cx / max(1.0, w / n))))
    row = min(n - 1, max(0, int(cy / max(1.0, h / n))))
    return (row, col)


def iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(1e-9, area_a + area_b - inter)


@dataclass
class ObjectEntity:
    """One remembered object. rules 13, "Object entity (in memory)", minus the
    fields whose producers do not exist on this slice (the instance gallery,
    the DINOv2 encoder, depth/foregroundness, the characterization)."""

    key: str
    label: str
    first_seen: float                    # monotonic
    last_seen: float                     # monotonic
    persistence: float
    bbox: tuple[float, float, float, float]
    score: float
    cell: tuple[int, int]
    sightings: int = 1
    admitted: bool = False
    head_positions_since_seen: int = 0
    frame_w: float = float(DECODED_W)

    @property
    def bearing_rad(self) -> float:
        return bearing_rad((self.bbox[0] + self.bbox[2]) / 2.0, self.frame_w)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "persistence": round(self.persistence, 4),
            "sightings": self.sightings,
            "admitted": self.admitted,
            "cell": list(self.cell),
            "score": round(self.score, 4),
            "bearing_rad": round(self.bearing_rad, 4),
            "bearing_deg": round(self.bearing_rad * 180.0 / 3.141592653589793, 2),
        }


@dataclass
class ObjectCounters:
    runs: int = 0                # frames the detector actually ran on
    skipped_cadence: int = 0     # ticks inside the 1 fps period
    skipped_stale: int = 0       # ticks with no fresh host frame (caveat 8)
    skipped_gate: int = 0        # ticks the person gate held (off by default)
    detections: int = 0
    admitted: int = 0
    dropped: int = 0
    entity_writes: int = 0
    write_failures: int = 0
    errors: int = 0


class ObjectModel:
    """The object half of rules 1: match, ramp, admit, decay, drop."""

    def __init__(self) -> None:
        self.entities: dict[str, ObjectEntity] = {}
        self._next_id = 1
        self.last_tick: float | None = None
        self.enters: list[dict[str, Any]] = []
        self.leaves: list[dict[str, Any]] = []

    def _mint(self, label: str) -> str:
        key = f"{KEY_PREFIX}:{label}:{self._next_id}"
        self._next_id += 1
        return key

    def _match(self, det: ObjectDetection, cell: tuple[int, int]) -> ObjectEntity | None:
        """rules 1, "Object match across frames": same class AND (same cell OR
        IoU >= 0.25); **cell wins**."""
        same_class = [e for e in self.entities.values() if e.label == det.label]
        for entity in same_class:
            if entity.cell == cell:
                return entity
        best, best_iou = None, OBJECT_MATCH_IOU
        for entity in same_class:
            score = iou(entity.bbox, det.bbox)
            if score >= best_iou:
                best, best_iou = entity, score
        return best

    def sight(self, detections: list[ObjectDetection], now: float,
              frame_wh: tuple[int, int]) -> None:
        """One detector frame. rules 1, "Per-frame boost once"."""
        boosted: set[str] = set()
        for det in detections:
            cell = grid_cell(det.bbox, frame_wh)
            entity = self._match(det, cell)
            boost = not (OBJECT_BOOST_ONCE_PER_FRAME and det.label in boosted)
            boosted.add(det.label)
            if entity is None:
                # rules 1: "a new entity starts at 0.25" -- `sight_object(0.0)`.
                entity = ObjectEntity(
                    key=self._mint(det.label), label=det.label,
                    first_seen=now, last_seen=now,
                    persistence=sight_object(0.0) if boost else 0.0,
                    bbox=det.bbox, score=det.score, cell=cell,
                    frame_w=float(frame_wh[0]),
                )
                self.entities[entity.key] = entity
            else:
                entity.last_seen = now
                entity.sightings += 1
                entity.bbox = det.bbox
                entity.cell = cell
                entity.score = max(entity.score, det.score)
                entity.frame_w = float(frame_wh[0])
                entity.head_positions_since_seen = 0
                if boost:
                    entity.persistence = sight_object(entity.persistence)
            if not entity.admitted and entity.persistence >= OBJECT_ADMIT_TH:
                entity.admitted = True
                self.enters.append({"event": "object.enter", "key": entity.key,
                                    "label": entity.label,
                                    "sightings": entity.sightings,
                                    "persistence": round(entity.persistence, 4),
                                    "bearing_rad": round(entity.bearing_rad, 4)})

    def tick(self, now: float) -> list[str]:
        """Linear decay, then the two forget clauses. Returns dropped keys."""
        if self.last_tick is None:
            self.last_tick = now
            return []
        dt = max(0.0, now - self.last_tick)
        self.last_tick = now
        dropped: list[str] = []
        for key, entity in list(self.entities.items()):
            entity.persistence = decay(entity.persistence, dt, OBJECT_TTL_S)
            if entity.persistence >= OBJECT_FORGET_TH:
                continue
            if not entity.admitted:
                # rules 1, forget row: "never-admitted entities below 0.10 drop
                # silently" -- no viewpoint clause on this half.
                del self.entities[key]
                dropped.append(key)
            elif object_should_leave(entity.persistence,
                                     entity.head_positions_since_seen):
                # Unreachable on this slice; `Viewpoints` is frozen at one.
                del self.entities[key]
                dropped.append(key)
                self.leaves.append({"event": "object.leave", "key": key,
                                    "label": entity.label})
        return dropped

    def admitted(self) -> list[ObjectEntity]:
        return [e for e in self.entities.values() if e.admitted]


class ObjectsStage:
    """One `Stage`, named `objects`. Detect at 1 fps, remember, write rows."""

    name = "objects"

    def __init__(self, faces: Any, *, detector: ObjectDetector | None = None,
                 store: Any = None, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 fps: float = OBJECT_FPS, person_gate_s: float | None = None,
                 persons: Any = None, writer: str = OBJECT_WRITER,
                 heartbeat_s: float = ENTITY_HEARTBEAT_S,
                 entities: bool = True, build: bool = True) -> None:
        self.faces = faces
        self.persons = persons
        self.store = store
        self._clock = clock
        self._wall = wall
        self.period_s = 1.0 / float(fps) if fps > 0 else 0.0
        self.person_gate_s = person_gate_s
        self.writer = writer
        self.write_entities = entities
        self.heartbeat_s = float(heartbeat_s)
        self.model = ObjectModel()
        self.counters = ObjectCounters()
        self.last: list[ObjectDetection] = []
        self.last_run_at: float | None = None
        self.detect_ms: float = 0.0
        self.detector: ObjectDetector | None = detector
        self.build_error: str | None = None
        self.runtime_attempts: list[str] = ["supplied"] if detector is not None else []
        self._written: dict[str, tuple] = {}
        self._written_at: dict[str, float] = {}
        self._last_etag: str | None = None
        if self.detector is None and build:
            try:
                self.detector = ObjectDetector()
                self.runtime_attempts = list(self.detector.runtime_attempts)
            except Exception as exc:  # noqa: BLE001 -- a detector that will not build IS the record
                self.build_error = f"{type(exc).__name__}: {exc}"
                log.exception("perception.objects: detector did not build; "
                              "the stage is a no-op and says so on tick_started")

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        now = self._clock()
        # The model ages on EVERY tick, detector or not -- caveat 8's rule, the
        # same one `FaceStage` and the tracker keep: a frozen camera must decay
        # the room, not hold it.
        self.model.tick(now)
        self._drain_events()
        if self.write_entities:
            self._write_entities()
        if self.detector is None:
            return
        if not self._due(now):
            return
        frame = getattr(self.faces, "_frame", None)
        last = getattr(self.faces, "last", None)
        fresh = bool(getattr(last, "fresh", False))
        etag = getattr(last, "etag", None)
        if frame is None or not fresh or etag == self._last_etag:
            # Nothing new was copied to the host this tick. Re-running the
            # detector on a frame it already saw would re-assert the same
            # objects as freshly seen, which is the shape of caveat 8's fault.
            self.counters.skipped_stale += 1
            return
        if self._gated(now):
            self.counters.skipped_gate += 1
            return
        t0 = time.perf_counter()
        try:
            found = self.detector.detect(frame)
        except Exception as exc:  # noqa: BLE001 -- a bad frame costs its own tick
            self.counters.errors += 1
            log.exception("perception.objects: detect failed: %s", exc)
            return
        self.detect_ms = (time.perf_counter() - t0) * 1000.0
        self.last = found
        self.last_run_at = now
        self._last_etag = etag
        self.counters.runs += 1
        self.counters.detections += len(found)
        h, w = frame.shape[:2]
        self.model.sight(found, now, (int(w), int(h)))
        self._drain_events()
        if self.write_entities:
            self._write_entities()

    def _due(self, now: float) -> bool:
        if self.period_s <= 0.0:
            return True
        if self.last_run_at is not None and (now - self.last_run_at) < self.period_s:
            self.counters.skipped_cadence += 1
            return False
        return True

    def _gated(self, now: float) -> bool:
        """rules 10: "gated on a person seen within 300 s". Off unless asked."""
        if self.person_gate_s is None or self.persons is None:
            return False
        last = getattr(self.persons.people, "last_person_seen", None)
        if last is None:
            return True
        return (now - float(last)) > self.person_gate_s

    # ---- the rows ----------------------------------------------------

    def entity_rows(self) -> dict[str, dict[str, Any]]:
        """One row per ADMITTED object. Columns: exactly what the ACL allows."""
        wall = self._wall()
        now = self._clock()
        rows: dict[str, dict[str, Any]] = {}
        for entity in self.model.admitted():
            rows[entity.key] = {
                "kind": ENTITY_KIND,
                "label": entity.label,
                "confidence": round(max(0.0, min(1.0, entity.persistence)), 4),
                "last_seen": _iso(wall - (now - entity.last_seen)),
                "source": ENTITY_SOURCE,
                "frame": IDENTITY_TF,
                "yaw": round(entity.bearing_rad, 4),
            }
        return rows

    def _write_entities(self) -> None:
        """On change, and at least every `heartbeat_s`. See `ENTITY_HEARTBEAT_S`."""
        if self.store is None:
            return
        now = self._clock()
        for key, row in self.entity_rows().items():
            # NOT `confidence`: it decays every tick and is never a reason to
            # write. It rides whatever write happens, as the bearing does on a
            # person's row (`RoomStage._signature_of`).
            mark = (row["label"], round(float(row["yaw"]) / BEARING_EPS_RAD))
            due = (now - self._written_at.get(key, float("-inf"))) >= self.heartbeat_s
            if self._written.get(key) == mark and not due:
                continue
            self._written[key] = mark
            self._written_at[key] = now
            try:
                self.store.set("entities", key, row, writer=self.writer)
                self.counters.entity_writes += 1
            except Exception:  # noqa: BLE001
                self.counters.write_failures += 1
                log.warning("perception.objects: entities[%s] write failed", key,
                            exc_info=True)

    def _drain_events(self) -> None:
        if self.store is None:
            self.model.enters.clear()
            self.model.leaves.clear()
            return
        for event in (*self.model.enters, *self.model.leaves):
            if event["event"] == "object.enter":
                self.counters.admitted += 1
            try:
                self.store.append({**event, "at": _iso(self._wall())},
                                  writer=self.writer)
            except Exception:  # noqa: BLE001
                log.warning("perception.objects: ledger append failed", exc_info=True)
        self.model.enters.clear()
        self.model.leaves.clear()

    # ---- the record --------------------------------------------------

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "fps": round(1.0 / self.period_s, 3) if self.period_s else None,
            "fps_rules_row": ('docs/rules/perception.md section 10, "Worker '
                              'cadences": object detector 1.0 fps'),
            "person_gate_s": self.person_gate_s,
            "bearing": {
                "frame": IDENTITY_TF,
                "focal_px_at_1920": 834.52,
                "hfov_deg": 98.0,
                "formula": "theta = atan((cx - W/2) / f_x), f_x = (W/2)/tan(HFOV/2)",
                "source": ("docs/results/31-head-perception-slice-1.md, Part B.1 "
                           "pixel_scale; reused, not re-derived"),
            },
            "entities": {"kind": ENTITY_KIND, "key_prefix": KEY_PREFIX,
                         "writer": self.writer},
            "counters": vars(self.counters),
        }
        if self.detector is not None:
            out["detector"] = self.detector.describe()
        else:
            out["detector"] = {"error": self.build_error,
                               "runtime_attempts": list(self.runtime_attempts)}
        return out

    def close(self) -> None:
        if self.detector is not None:
            self.detector.close()


__all__ = [
    "ENTITY_KIND", "KEY_PREFIX", "OBJECT_FPS", "PERSON_GATE_S", "ObjectCounters",
    "ObjectEntity", "ObjectModel", "ObjectsStage", "grid_cell", "iou",
]
