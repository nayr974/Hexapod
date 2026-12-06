"""Task 31 Part D: objects into `entities` with bearings, and the scene gist on
Tier B from the decoded frame in memory.

OFFLINE AND MODEL-FREE, like B.1's, B.2's and B.3's. No ONNX, no GPU, no
camera, no Tier B: the detector's decode is exercised on a synthetic head
output of exactly the shape the exported graph produces, and the gist's worker
is driven with a fake client. What the live cell proves is latency; what these
prove is that every constant in the two rules rows is the one in the code and
that what reaches `entities` is what the ACL admits.

THE SEVEN THINGS THESE PIN:

  1. The two rules rows, **verbatim**: section 11's score 0.35, class-aware NMS
     0.45, `person` ignored on ingest and the alias table; section 10's 1.0 fps
     and section 9's 60 s cadence and 180 s staleness.
  2. **Class-aware means class-aware**: two heavily overlapping boxes of
     DIFFERENT classes both survive; two of the same class do not.
  3. The object half of rules 1 -- +0.25 per sighting, admit at 0.35, one boost
     per frame per class, cell-then-IoU matching, linear decay over
     `OBJECT_TTL_S`, and the silent drop of a never-admitted flicker.
  4. **The brain's own ACL accepts the row we write** -- `PERCEPTION.check`,
     the same call `StoreServer` makes, not a copy of the rule.
  5. The bearing is `pixel_scale`'s and is worked through by hand.
  6. The gist runs **once per 60 s**, off the frame the tick already has, and
     the worker gets the array it was handed.
  7. The fold is withheld past 180 s -- rules 9 -- and a failed call never
     replaces the last good one.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import inspect
import json
import math
import pathlib
import threading
import time

import numpy as np
import pytest
from brain.store.acl import PERCEPTION, WriteRefused
from perception.ingest_head import FrameSlot
from perception.persistence import (
    OBJECT_ADMIT_TH,
    OBJECT_FORGET_TH,
    OBJECT_MATCH_BEARING_DEG,
    OBJECT_MATCH_BEARING_RAD,
    OBJECT_MATCH_SIZE_RATIO,
    OBJECT_SIGHTING_BOOST,
    OBJECT_TTL_S,
)
from perception.pixel_scale import DECODED_W, focal_px
from perception.room import IDENTITY_TF

from perception import detect_objects as do
from perception import gist as gist_mod
from perception import objects as obj

# ======================================================================
# 1. the rules rows, verbatim
# ======================================================================


def test_section_11s_object_detector_row_is_carried_number_for_number():
    assert do.SCORE_THRESHOLD == 0.35
    assert do.NMS_IOU == 0.45
    assert do.DEFAULT_IMGSZ == 640
    assert do.IGNORED_CLASSES == {"person"}
    assert do.ALIASES == {"laptop": "screen", "monitor": "screen",
                          "water_bottle": "bottle"}


def test_section_10s_worker_cadence_and_section_9s_gist_cadence():
    assert obj.OBJECT_FPS == 1.0
    assert obj.PERSON_GATE_S == 300.0
    assert gist_mod.GIST_EVERY_S == 60.0
    assert gist_mod.GIST_MAX_AGE_S == 180.0


def test_the_alias_table_is_applied_to_one_normalised_spelling():
    assert do.normalise("water bottle") == "bottle"
    assert do.normalise("water_bottle") == "bottle"
    assert do.normalise("Monitor") == "screen"
    assert do.normalise("laptop") == "screen"
    assert do.normalise("wine glass") == "wine_glass"


# ======================================================================
# 2. class-aware NMS, and `person` dropped on ingest
# ======================================================================


def _head(boxes_scores, n_cls: int = 40):
    """A synthetic `[1, 4+C, A]` exactly as the exported graph emits it."""
    anchors = max(1, len(boxes_scores))
    arr = np.zeros((1, 4 + n_cls, anchors), dtype=np.float32)
    for i, (cx, cy, w, h, cls, score) in enumerate(boxes_scores):
        arr[0, 0, i], arr[0, 1, i], arr[0, 2, i], arr[0, 3, i] = cx, cy, w, h
        arr[0, 4 + cls, i] = score
    return arr


CLASSES = ["person", "lamp", "desk", "bottle", "monitor"] + [f"c{i}" for i in range(35)]


def test_two_overlapping_boxes_of_different_classes_both_survive():
    raw = _head([(320, 320, 100, 100, 1, 0.9), (322, 321, 100, 100, 2, 0.8)])
    found = do.decode(raw, CLASSES, ratio=1.0, pad_w=0.0, pad_h=0.0,
                      frame_wh=(640, 640))
    assert sorted(d.label for d in found) == ["desk", "lamp"]


def test_two_overlapping_boxes_of_the_same_class_collapse_to_one():
    raw = _head([(320, 320, 100, 100, 1, 0.9), (322, 321, 100, 100, 1, 0.8)])
    found = do.decode(raw, CLASSES, ratio=1.0, pad_w=0.0, pad_h=0.0,
                      frame_wh=(640, 640))
    assert [d.label for d in found] == ["lamp"]
    assert found[0].score == pytest.approx(0.9)


def test_person_is_ignored_on_ingest_and_the_rest_is_not():
    raw = _head([(100, 100, 50, 50, 0, 0.99), (400, 400, 50, 50, 1, 0.6)])
    found = do.decode(raw, CLASSES, ratio=1.0, pad_w=0.0, pad_h=0.0,
                      frame_wh=(640, 640))
    assert [d.label for d in found] == ["lamp"]


def test_the_score_threshold_is_the_rules_rows_and_not_a_looser_one():
    raw = _head([(100, 100, 50, 50, 1, 0.34), (400, 400, 50, 50, 2, 0.36)])
    found = do.decode(raw, CLASSES, ratio=1.0, pad_w=0.0, pad_h=0.0,
                      frame_wh=(640, 640))
    assert [d.label for d in found] == ["desk"]


def test_the_letterbox_is_inverted_back_to_decoded_frame_pixels():
    # 1920x1080 letterboxed into 640: ratio 1/3, 140 rows of pad top and bottom.
    ratio, pad_h = 640 / 1920, (640 - 1080 * (640 / 1920)) / 2
    raw = _head([(320.0, 320.0, 64.0, 64.0, 1, 0.9)])
    found = do.decode(raw, CLASSES, ratio=ratio, pad_w=0.0, pad_h=pad_h,
                      frame_wh=(1920, 1080))
    x1, y1, x2, y2 = found[0].bbox
    assert (x1 + x2) / 2 == pytest.approx(960.0, abs=0.5)     # frame centre
    assert (y1 + y2) / 2 == pytest.approx(540.0, abs=0.5)
    assert x2 - x1 == pytest.approx(192.0, abs=0.5)           # 64 / ratio


# ======================================================================
# 3. the object half of rules 1
# ======================================================================


def _det(label: str, cx: float, cy: float, size: float = 80.0, score: float = 0.9):
    return do.ObjectDetection(bbox=(cx - size, cy - size, cx + size, cy + size),
                              score=score, label=label, raw_label=label)


def test_a_new_object_starts_at_one_boost_and_two_sightings_admit_it():
    model = obj.ObjectModel()
    model.sight([_det("lamp", 960, 300)], 0.0, (1920, 1080))
    entity = next(iter(model.entities.values()))
    assert entity.persistence == pytest.approx(OBJECT_SIGHTING_BOOST)
    assert not entity.admitted
    model.sight([_det("lamp", 960, 300)], 0.1, (1920, 1080))
    assert entity.persistence == pytest.approx(2 * OBJECT_SIGHTING_BOOST)
    assert entity.persistence >= OBJECT_ADMIT_TH
    assert entity.admitted
    assert [e["event"] for e in model.enters] == ["object.enter"]


def test_n_detections_of_one_class_boost_that_class_once_per_frame():
    model = obj.ObjectModel()
    # Three bottles, three different grid cells, one frame.
    model.sight([_det("bottle", 200, 200), _det("bottle", 960, 540),
                 _det("bottle", 1700, 900)], 0.0, (1920, 1080))
    assert len(model.entities) == 3
    boosted = [e.persistence for e in model.entities.values()]
    assert boosted.count(pytest.approx(OBJECT_SIGHTING_BOOST)) == 1
    assert boosted.count(0.0) == 2


# ======================================================================
# 3b. TASK 36 PART C.1: one row per object
#
# The 4x4 grid cell is gone and a MEASURED bearing-and-size tolerance is in its
# place. Every number asserted here is read out of the derivation artefact
# `bench/36/gx10-1/tolerance.json`, which `object_jitter.py` and
# `derive_tolerance.py` produced from both recorded sequences -- so a constant
# edited in the code without re-deriving it fails here, and a re-derivation
# that lands a new number lands it in one place.
# ======================================================================

TOLERANCE_JSON = (pathlib.Path(__file__).resolve().parents[2]
                  / "bench" / "36" / "gx10-1" / "tolerance.json")


def _at_bearing(label: str, bearing_deg: float, width_deg: float = 4.0,
                score: float = 0.9, frame_w: int = 1920,
                y: tuple[float, float] = (400.0, 600.0)):
    """A detection whose box centre sits at `bearing_deg` and whose box is
    `width_deg` wide, both in the bearing formula's own terms. `y` is only
    ever moved to take the boxes out of each other's way, so that the IoU
    clause is not answering a question meant for the bearing clause."""
    f = focal_px(frame_w)
    cx = frame_w / 2.0 + f * math.tan(math.radians(bearing_deg))
    half = f * math.tan(math.radians(width_deg / 2.0))
    return do.ObjectDetection(bbox=(cx - half, y[0], cx + half, y[1]),
                              score=score, label=label, raw_label=label)


def test_the_association_tolerance_is_the_one_that_was_measured():
    """The code and the derivation artefact carry ONE number, not two."""
    derived = json.loads(TOLERANCE_JSON.read_text(encoding="utf-8"))
    assert derived["BEARING_TOL_DEG"] == OBJECT_MATCH_BEARING_DEG == 1.236
    assert derived["BEARING_TOL_RAD"] == OBJECT_MATCH_BEARING_RAD
    assert derived["SIZE_RATIO_TOL"] == OBJECT_MATCH_SIZE_RATIO == 1.774
    # and the tolerance is a whole number of the detector's own resolution
    # steps, which is the derivation's shape and not only its value
    steps = OBJECT_MATCH_BEARING_DEG / derived["grid_step_deg"]
    assert steps == pytest.approx(round(steps), abs=1e-3)


def test_a_static_object_across_minutes_is_one_row_updated():
    """The brief's sentence, at the detector's own 1 fps for four minutes."""
    model = obj.ObjectModel()
    now = 0.0
    for i in range(240):
        now = float(i)
        # a box that jitters by the measured median, well inside the tolerance
        model.sight([_at_bearing("shelf", 19.9 + 0.05 * ((i % 3) - 1), 38.0)],
                    now, (1920, 1080))
        model.tick(now)
    assert len(model.entities) == 1
    entity = next(iter(model.entities.values()))
    assert entity.sightings == 240
    # clipped at 1.0 by the ramp, then one second of decay from the last tick
    assert entity.admitted
    assert entity.persistence == pytest.approx(1.0 - 1.0 / OBJECT_TTL_S, abs=1e-9)


def test_a_new_bearing_beyond_the_tolerance_is_a_new_row_and_inside_it_is_not():
    """The boundary, from both sides. The failing side is the point: without
    it a tolerance of 180 deg would pass the test above just as well."""
    inside = obj.ObjectModel()
    inside.sight([_at_bearing("shelf", 0.0, 38.0)], 0.0, (1920, 1080))
    inside.sight([_at_bearing("shelf", OBJECT_MATCH_BEARING_DEG * 0.9, 38.0)],
                 1.0, (1920, 1080))
    assert len(inside.entities) == 1, "inside the tolerance must not fork"

    outside = obj.ObjectModel()
    outside.sight([_at_bearing("shelf", 0.0, 2.0)], 0.0, (1920, 1080))
    # beyond the tolerance AND with no box overlap, which is what the IoU
    # clause is there to allow -- a 2 deg box moved 2 deg shares no pixels
    outside.sight([_at_bearing("shelf", OBJECT_MATCH_BEARING_DEG + 1.0, 2.0)],
                  1.0, (1920, 1080))
    # BRIEF 830: the clause refuses it, and the PLACE (`_in_place`, 5 deg)
    # is what keeps it the same row; beyond the place it forks.
    assert outside.in_place == 1 and len(outside.entities) == 1, (
        "beyond the tolerance the clause must refuse")
    away = obj.ObjectModel()
    away.sight([_at_bearing("shelf", 0.0, 2.0)], 0.0, (1920, 1080))
    away.sight([_at_bearing("shelf", obj.PLACE_DEG + 1.0, 2.0)], 1.0, (1920, 1080))
    assert len(away.entities) == 2, "beyond the place must fork"


def test_the_grid_cell_no_longer_decides_anything():
    """The rule this replaces, run against its own example.

    Two lamps in ONE 4x4 cell and 20 deg apart were one entity under the cell
    rule (`obj:lamp:1` twice); they are two now. `OBJECT_MATCH_GRID` is still
    defined -- it is a rules row -- and `grid_cell` still computes, so this
    asserts the cell agrees and the answer does not."""
    model = obj.ObjectModel()
    a = _at_bearing("lamp", 5.0, 2.0)
    b = _at_bearing("lamp", 25.0, 2.0)
    assert obj.grid_cell(a.bbox, (1920, 1080)) == obj.grid_cell(b.bbox, (1920, 1080))
    model.sight([a], 0.0, (1920, 1080))
    model.sight([b], 1.0, (1920, 1080))
    assert len(model.entities) == 2
    # BRIEF 702b (a): a different name on the SAME box in the same place is
    # the same thing (a vote for its names), where before 702b it was a
    # third entity; at another place it is still another thing.
    model.sight([_at_bearing("desk", 5.0, 2.0)], 2.0, (1920, 1080))
    assert len(model.entities) == 2
    model.sight([_at_bearing("desk", 45.0, 2.0)], 3.0, (1920, 1080))
    assert len(model.entities) == 3


def test_the_box_overlap_clause_still_carries_a_slow_pan():
    """rules 1's IoU clause, kept: a wide object stays one row through a pan
    that is far beyond the bearing tolerance, because the boxes still overlap.
    That is the scale-aware half of the rule."""
    model = obj.ObjectModel()
    model.sight([_at_bearing("shelf", 0.0, 38.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("shelf", 6.0, 38.0)], 1.0, (1920, 1080))
    assert len(model.entities) == 1
    entity = next(iter(model.entities.values()))
    assert math.degrees(entity.bearing_rad) == pytest.approx(6.0, abs=0.1)


def test_two_instances_at_one_bearing_and_different_sizes_stay_apart():
    """A bottle on the shelf and a bottle on the floor: one bearing, two
    sizes, no box overlap (the IoU clause is rules 1's and takes precedence
    where it applies, so the size clause is asked only where it does not)."""
    model = obj.ObjectModel()
    model.sight([_at_bearing("bottle", 10.0, 1.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("bottle", 10.0, 1.0 * OBJECT_MATCH_SIZE_RATIO * 1.2,
                             y=(700.0, 900.0))], 1.0, (1920, 1080))
    assert len(model.entities) == 2
    # and inside the ratio it is one object whose box breathed
    same = obj.ObjectModel()
    same.sight([_at_bearing("bottle", 10.0, 1.0)], 0.0, (1920, 1080))
    same.sight([_at_bearing("bottle", 10.0, 1.0 * OBJECT_MATCH_SIZE_RATIO * 0.9,
                            y=(700.0, 900.0))], 1.0, (1920, 1080))
    assert len(same.entities) == 1


def test_one_detection_per_entity_per_frame():
    """rules 4 Phase 1's greedy one-to-one. Two bottles a hand apart in ONE
    frame are two rows; without the claim both land on the nearer row and the
    room model forgets it can see two things."""
    model = obj.ObjectModel()
    model.sight([_at_bearing("bottle", 10.0, 2.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("bottle", 10.0, 2.0),
                 _at_bearing("bottle", 10.4, 2.0)], 1.0, (1920, 1080))
    assert len(model.entities) == 2


def test_located_is_the_forget_threshold_read_from_the_other_side():
    model = obj.ObjectModel()
    model.sight([_at_bearing("lamp", 0.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("lamp", 0.0)], 0.1, (1920, 1080))     # admitted
    model.tick(0.1)
    assert len(model.located()) == 1
    model.tick(0.1 + OBJECT_TTL_S * (0.5 - OBJECT_FORGET_TH + 0.01))
    assert len(model.admitted()) == 1                 # never declared gone
    assert model.located() == []                      # and not a direction


def test_decay_is_linear_over_the_re_derived_object_ttl():
    model = obj.ObjectModel()
    model.sight([_det("lamp", 960, 300)], 0.0, (1920, 1080))
    model.sight([_det("lamp", 960, 300)], 0.1, (1920, 1080))
    entity = next(iter(model.entities.values()))
    model.tick(0.1)
    model.tick(0.1 + OBJECT_TTL_S / 4.0)
    assert entity.persistence == pytest.approx(0.5 - 0.25, abs=1e-6)


def test_a_never_admitted_flicker_drops_silently_below_the_forget_threshold():
    model = obj.ObjectModel()
    model.sight([_det("bottle", 300, 300)], 0.0, (1920, 1080))   # 0.25, not admitted
    model.tick(0.0)
    dropped = model.tick(OBJECT_TTL_S * (0.25 - OBJECT_FORGET_TH + 0.01))
    assert dropped and not model.entities
    assert model.leaves == []          # silent: no `object.leave`


def test_an_admitted_object_is_never_declared_gone_on_this_slice():
    """rules 1's forget row needs two viewpoints and `Viewpoints` is frozen."""
    model = obj.ObjectModel()
    model.sight([_det("lamp", 960, 300)], 0.0, (1920, 1080))
    model.sight([_det("lamp", 960, 300)], 0.1, (1920, 1080))
    model.tick(0.1)
    model.tick(0.1 + 10 * OBJECT_TTL_S)
    entity = next(iter(model.entities.values()))
    assert entity.persistence == 0.0
    assert entity.admitted and model.leaves == []


# ======================================================================
# 4. the rows, and the brain's own ACL
# ======================================================================


class _Faces:
    def __init__(self, frame, fresh=True, etag="x"):
        self._frame = frame
        self.last = type("L", (), {"fresh": fresh, "etag": etag,
                                   "frame_wh": (1920, 1080)})()


class _Store:
    def __init__(self):
        self.sets: list[tuple] = []
        self.blind_sets: list[tuple] = []
        self.appends: list[dict] = []

    def set(self, table, key, value, *, writer):
        #: BRIEF 414 (4): the blind tracker's own `state` heartbeat is kept
        #: apart, so `sets` stays the ENTITY rows these tests count.
        if (table, key) == ("state", obj.BLIND_STATE_KEY):
            self.blind_sets.append((table, key, value, writer))
            return
        self.sets.append((table, key, value, writer))

    def append(self, value, *, writer="x"):
        self.appends.append(value)


class _Detector:
    """Stands in for the TensorRT runner: no model, a scripted answer."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def detect(self, _bgr):
        self.calls += 1
        return list(self.answer)

    def describe(self):
        return {"model": "fake"}

    def close(self):
        pass


def _slot(fresh=True):
    return FrameSlot(frame=None, fresh=fresh, camera="ok", age_s=0.0,
                     dark_s=0.0, frozen_s=0.0, camera_ok=True)


def _stage(store, clock, detector, **kw):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    faces = _Faces(frame)
    stage = obj.ObjectsStage(faces, detector=detector, store=store, clock=clock,
                             wall=lambda: 1_800_000_000.0, build=False, **kw)
    return stage, faces


def test_the_object_row_carries_only_columns_the_acl_admits_and_the_acl_agrees():
    store = _Store()
    now = [0.0]
    stage, faces = _stage(store, lambda: now[0], _Detector([_det("lamp", 1400, 300)]))
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    stage(_slot())                                    # second sighting -> admitted
    rows = stage.entity_rows()
    assert len(rows) == 1
    row = next(iter(rows.values()))
    assert row["kind"] == "object"
    assert row["label"] == "lamp"
    assert row["frame"] == IDENTITY_TF
    assert row["source"] == "head"
    # Task 111 D.1 / migration 0017 added four. `yaw` and `frame` are unchanged
    # in meaning and in value; the compensated angle rides beside them under its
    # own names. `test_the_acl_admits_every_column_the_stage_writes` holds this
    # set against the ACL itself rather than against a list typed twice.
    assert set(row) == {"kind", "label", "confidence", "last_seen", "source",
                        "frame", "yaw",
                        "body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"}
    assert "x" not in row and "y" not in row and "z" not in row
    # The brain's own gate, the same call `StoreServer` makes.
    PERCEPTION.check("set", {"table": "entities",
                             "key": next(iter(rows)), "value": row})


def test_the_acl_refuses_the_columns_this_stage_deliberately_does_not_write():
    with pytest.raises(WriteRefused):
        PERCEPTION.check("set", {"table": "entities", "key": "obj:lamp:1",
                                 "value": {"kind": "object", "score": 0.91}})


def test_a_decaying_confidence_is_never_by_itself_a_reason_to_write():
    """The fault the first Part D cell reproduced, pinned.

    `confidence` IS the persistence and it decays on every tick. Before
    `ENTITY_HEARTBEAT_S` the row's mark included it, so one remembered object
    wrote `entities` eight times a second forever -- the same fault
    `RoomStage._signature_of` exists to prevent, one table over.
    """
    store = _Store()
    now = [0.0]
    detector = _Detector([_det("lamp", 960, 300)])
    stage, faces = _stage(store, lambda: now[0], detector)
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    stage(_slot())                                    # admitted; first row
    first = len(store.sets)
    assert first == 1
    for i in range(2, 34):                            # 4 s of an 8 Hz tick
        now[0] = 1.0 + (i - 1) * 0.125
        stage(_slot())
    assert len(store.sets) == first                   # not one write per tick
    now[0] = 1.0 + obj.ENTITY_HEARTBEAT_S + 0.001     # the heartbeat, and only it
    stage(_slot())
    assert len(store.sets) == first + 1
    confidences = [s[2]["confidence"] for s in store.sets]
    assert confidences[1] < confidences[0]            # the decay rode the heartbeat


# ---------------------------------------------------------------- task 36 C.1
# The model is durable, or association is worth nothing.


class _StoreWithRows(_Store):
    """A `_Store` that can also be read, the way `StoreSocketLedger` can."""

    def __init__(self, rows):
        super().__init__()
        self.rows = list(rows)
        self.queries: list[tuple] = []

    def query(self, table, where=None, order=None, limit=None):
        self.queries.append((table, where, order, limit))
        return [dict(r) for r in self.rows]


def _row(key, label, yaw_deg, confidence, last_seen="2026-09-13T21:00:00.000Z", **kw):
    row = {"key": key, "kind": "object", "label": label,
           "yaw": math.radians(yaw_deg), "confidence": confidence,
           "last_seen": last_seen, "frame": IDENTITY_TF, "source": "head"}
    row.update(kw)
    return row


def test_the_remembered_objects_come_back_from_entities_at_startup():
    """THE FAULT THIS CLOSES. `_mint` counts from 1 in every process, so a
    restart minted the room again and `obj:shelf:1` meant a different shelf
    every day -- 662 object rows for a room with one shelf."""
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 10.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    store = _StoreWithRows([
        _row("obj:shelf:25", "shelf", 19.9, 1.0, seen),
        _row("obj:bottle:9", "bottle", -30.0, 0.5, seen),
        _row("obj:shelf:4", "shelf", 40.0, 1.0, seen, merged_into="obj:shelf:25"),
        _row("obj:lamp:2", "lamp", 0.0, 1.0, seen, retired_reason="x"),
        dict(_row("obj:desk:1", "desk", 0.0, 1.0, seen), yaw=None),
    ])
    now = [0.0]
    stage = obj.ObjectsStage(_Faces(np.zeros((1080, 1920, 3), dtype=np.uint8)),
                             detector=None, store=store, clock=lambda: now[0],
                             wall=lambda: wall, build=False)
    stage(_slot())

    assert store.queries == [("entities", {"kind": "object"}, "last_seen desc",
                              obj.OBJECT_REHYDRATE_LIMIT)]
    assert stage.counters.rehydrated == 2          # the merged, the retired and
    assert stage.counters.rehydrate_skipped == 3   # the yaw-less are refused
    assert set(stage.model.entities) == {"obj:shelf:25", "obj:bottle:9"}
    # and the restart can be read afterwards: `tick_started` carries
    # `describe()` from BEFORE the first tick, so the ledger carries this
    assert [a for a in store.appends if a["event"] == "objects.rehydrated"] == [
        {"event": "objects.rehydrated", "rows": 2, "skipped": 3,
         "limit": obj.OBJECT_REHYDRATE_LIMIT, "error": None,
         "at": store.appends[0]["at"]}]
    shelf = stage.model.entities["obj:shelf:25"]
    assert shelf.admitted and shelf.rehydrated
    # decayed by the row's own age, not restarted at what the column said
    assert shelf.persistence == pytest.approx(1.0 - 10.0 / OBJECT_TTL_S)
    # and NOTHING was written: none of this is news to the store
    assert store.sets == []


def test_a_rehydrated_object_seen_again_updates_its_row_and_never_mints():
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 1.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    store = _StoreWithRows([_row("obj:shelf:25", "shelf", 19.9, 1.0, seen)])
    now = [0.0]
    detector = _Detector([_at_bearing("shelf", 19.9 + 0.3, 38.0)])
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    faces = _Faces(frame)
    stage = obj.ObjectsStage(faces, detector=detector, store=store,
                             clock=lambda: now[0], wall=lambda: wall, build=False)
    stage(_slot())
    assert list(stage.model.entities) == ["obj:shelf:25"]
    assert stage.model.entities["obj:shelf:25"].sightings == 1
    # 0.3 deg is inside `BEARING_EPS_RAD`, so nothing a consumer decides on
    # changed and nothing is written -- the row is updated in the model, which
    # is the whole point: it is not a SECOND row.
    assert store.sets == []
    now[0] = obj.ENTITY_HEARTBEAT_S + 0.001
    faces.last.etag = "hb"
    stage(_slot())
    assert [s[1] for s in store.sets] == ["obj:shelf:25"]

    # the counter continues past what came back, so a genuinely new shelf gets
    # a key that has never been used
    detector.answer = [_at_bearing("shelf", -40.0, 4.0)]
    now[0] += 1.0
    faces.last.etag = "y"
    stage(_slot())
    assert set(stage.model.entities) == {"obj:shelf:25", "obj:shelf:26"}


def test_a_store_that_cannot_be_read_costs_the_stage_nothing_and_says_so():
    """The replay and any box with no store socket run on `tick.LogLedger`,
    which has `append` and `set` and no `query`. Rehydration must be a no-op
    there, not an exception in the first tick of every replay."""
    store = _Store()                       # no `query` at all
    now = [0.0]
    stage, _ = _stage(store, lambda: now[0], _Detector([_det("lamp", 960, 300)]))
    stage(_slot())
    assert stage.counters.rehydrated == 0
    assert "no query" in (stage.rehydrate_error or "")
    row = next(a for a in store.appends if a["event"] == "objects.rehydrated")
    assert row["rows"] == 0 and "no query" in row["error"]


def test_the_heartbeat_stops_at_the_forget_threshold_and_writes_once_on_the_way_down():
    """Before task 36 C.1 every admitted object was rewritten every 5 s for
    the life of the process, whatever its confidence. With rehydration reading
    hundreds of remembered rows back in, that is a write storm about nothing --
    and the one write that matters is the one that records the row falling
    below the threshold the route's forget rule reads."""
    store = _Store()
    now = [0.0]
    stage, faces = _stage(store, lambda: now[0], _Detector([_det("lamp", 960, 300)]))
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    stage(_slot())                                     # admitted at 0.5
    stage.detector.answer = []                         # never seen again
    writes_while_located = len(store.sets)
    t = 1.0
    while t < 1.0 + OBJECT_TTL_S:
        t += 1.0
        now[0] = t
        faces.last.etag = f"e{t}"
        stage(_slot())
    confidences = [s[2]["confidence"] for s in store.sets]
    assert confidences[-1] < OBJECT_FORGET_TH, confidences
    # 0.5 decaying at 1/60 per second crosses 0.10 at 24 s; the heartbeat is
    # 5 s, so five heartbeat writes and one forget write, and then nothing --
    # not the 60 a 5 s heartbeat would have made over this minute.
    assert len(store.sets) - writes_while_located <= 7
    tail = len(store.sets)
    for i in range(40):
        now[0] = t + i
        faces.last.etag = f"z{i}"
        stage(_slot())
    assert len(store.sets) == tail


def test_the_two_writers_of_rules_1_are_two_names_on_the_row():
    assert obj.OBJECT_WRITER == "perception.objects"
    store = _Store()
    now = [0.0]
    stage, faces = _stage(store, lambda: now[0], _Detector([_det("lamp", 960, 300)]))
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    stage(_slot())
    assert {s[3] for s in store.sets} == {"perception.objects"}


def test_the_stage_holds_the_one_fps_cadence_of_section_10():
    store = _Store()
    now = [0.0]
    detector = _Detector([_det("lamp", 960, 300)])
    stage, faces = _stage(store, lambda: now[0], detector)
    for i in range(16):                              # 2 s of an 8 Hz tick
        now[0] = i * 0.125
        faces.last.etag = f"e{i}"
        stage(_slot())
    assert detector.calls == 2                       # 1.0 fps, not 8
    assert stage.counters.skipped_cadence == 14


def test_a_stale_tick_ages_the_model_and_never_re_asserts_the_same_frame():
    store = _Store()
    now = [0.0]
    detector = _Detector([_det("lamp", 960, 300)])
    stage, faces = _stage(store, lambda: now[0], detector)
    stage(_slot())
    assert detector.calls == 1
    now[0] = 5.0
    faces.last.fresh = False                          # caveat 8: frozen camera
    stage(_slot())
    assert detector.calls == 1                        # not re-run
    assert stage.model.last_tick == 5.0                # but the model aged


def test_the_person_gate_is_carried_and_is_off_unless_asked():
    class _People:
        last_person_seen = None

    class _Persons:
        people = _People()

    store = _Store()
    now = [1000.0]
    detector = _Detector([_det("lamp", 960, 300)])
    stage, _ = _stage(store, lambda: now[0], detector,
                      person_gate_s=obj.PERSON_GATE_S, persons=_Persons())
    stage(_slot())
    assert detector.calls == 0 and stage.counters.skipped_gate == 1


# ======================================================================
# 5. the bearing, worked through
# ======================================================================


def test_the_bearing_is_pixel_scales_and_the_worked_example_holds():
    assert focal_px(DECODED_W) == pytest.approx(834.52, abs=0.01)
    entity = obj.ObjectEntity(
        key="obj:lamp:1", label="lamp", first_seen=0.0, last_seen=0.0,
        persistence=0.5, bbox=(1300.0, 100.0, 1500.0, 500.0), score=0.9,
        cell=(0, 2), frame_w=float(DECODED_W))
    # centre x = 1400 -> 440 px right of the optical axis at 960.
    expected = math.atan(440.0 / focal_px(DECODED_W))
    assert entity.bearing_rad == pytest.approx(expected, abs=1e-12)
    assert math.degrees(entity.bearing_rad) == pytest.approx(27.80, abs=0.01)
    # and the rounded 834.52 the results file quotes reproduces it to 1e-5 rad.
    assert entity.bearing_rad == pytest.approx(math.atan(440.0 / 834.52), abs=1e-5)


def test_the_optical_axis_is_zero_and_the_sign_is_plus_right():
    left = obj.ObjectEntity(key="k", label="l", first_seen=0.0, last_seen=0.0,
                            persistence=0.5, bbox=(0.0, 0.0, 200.0, 200.0),
                            score=0.9, cell=(0, 0))
    centre = obj.ObjectEntity(key="k", label="l", first_seen=0.0, last_seen=0.0,
                              persistence=0.5, bbox=(860.0, 0.0, 1060.0, 200.0),
                              score=0.9, cell=(0, 1))
    assert left.bearing_rad < 0.0
    assert centre.bearing_rad == pytest.approx(0.0, abs=1e-12)


# ======================================================================
# 6 and 7. the gist
# ======================================================================


class _Client:
    def __init__(self, text="a lamp and a desk.", fail=False, finish_reason="stop"):
        self.text, self.fail = text, fail
        self.finish_reason = finish_reason
        self.calls: list[list] = []
        self.seen_frames: list = []
        self.done = threading.Event()

    def complete(self, messages):
        self.calls.append(messages)
        self.done.set()
        if self.fail:
            raise RuntimeError("tier b returned HTTP 503")
        # TASK 88 PART A: the triple, not the pair -- `finish_reason` is the
        # third value. The double follows the client rather than tolerating
        # both arities, because "either shape is fine here" is how a caller
        # that stopped reading the reason goes unnoticed.
        return (self.text, {"prompt_tokens": 300, "completion_tokens": 40},
                self.finish_reason)

    def describe(self):
        return {"url": "http://example:8004", "model": "tier-b"}


def _gist(clock, client, **kw):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :, 1] = 200                       # not all-black, so the JPEG differs
    faces = _Faces(frame)
    stage = gist_mod.GistStage(faces, client=client, clock=clock, **kw)
    return stage, faces, frame


def test_the_gist_is_handed_off_once_per_sixty_seconds_and_the_tick_pays_nothing():
    """`start=False`: no worker, so the cadence is asserted and not a race.

    The drain below is what the worker does in one line, and doing it by hand
    is the point -- with a real worker this loop runs 70 simulated seconds in
    about a millisecond of wall clock and the second hand-off legitimately
    lands on `skipped_inflight` instead, which is a property of the test's
    clock and not of the stage.
    """
    client = _Client()
    now = [0.0]
    stage, faces, _ = _gist(lambda: now[0], client, start=False)
    for i in range(8 * 70):                    # 70 s of an 8 Hz tick
        now[0] = i * 0.125
        faces.last.etag = f"e{i}"
        stage(_slot())
        with stage._lock:                      # the worker's own take
            stage._pending = None
    assert stage.counters.handoffs == 2        # t=0 and t=60, not 560
    assert stage.counters.skipped_cadence == 8 * 70 - 2
    assert stage.counters.skipped_inflight == 0


def test_a_second_frame_while_a_call_is_in_flight_is_skipped_not_queued():
    client = _Client()
    now = [0.0]
    stage, faces, _ = _gist(lambda: now[0], client, start=False)
    stage(_slot())                             # hands off, nothing drains it
    now[0] = 61.0
    faces.last.etag = "later"
    stage(_slot())
    assert stage.counters.handoffs == 1
    assert stage.counters.skipped_inflight == 1


def test_the_worker_sees_the_frame_the_tick_was_holding():
    client = _Client()
    stage, _, frame = _gist(time.monotonic, client)
    try:
        stage(_slot())
        assert client.done.wait(5.0)
        # The JPEG the worker encoded is of THAT array: same size, and the
        # encode succeeded, which it cannot do on a frame that is not there.
        assert stage.last is not None
        assert stage.last.frame_wh == (frame.shape[1], frame.shape[0])
        assert stage.last.jpeg_bytes > 0
        assert stage.last.ok and stage.last.text == "a lamp and a desk."
    finally:
        stage.close()


def test_the_call_is_the_camera_tools_frame_at_the_ambient_priority():
    """The FRAME is still the camera tool's frame. The PROMPT no longer is.

    Task 31 Part D pinned four values here -- 640 px, q85, 220 tokens and the
    tool's own `DESCRIBE_SYSTEM` -- so that Part D's number was "the same call
    with a different frame source". Task 88 Part A (2026-09-24) split the two
    calls on Ryan's word, so this test keeps the three that still hold and
    `test_the_gist_prompt_and_the_camera_tools_prompt_have_diverged` holds the
    one that no longer does.
    """
    assert gist_mod.MAX_PX == 640
    assert gist_mod.JPEG_QUALITY == 85
    assert gist_mod.DEADLINE_S == 25.0
    # ... at the AMBIENT priority, which is the one thing that differed first.
    assert gist_mod.PRIORITY == 1
    messages = gist_mod.describe_messages(b"\xff\xd8\xff\xd9")
    assert messages[0]["role"] == "system"
    assert messages[0]["content"] == gist_mod.GIST_SYSTEM
    parts = messages[1]["content"]
    assert parts[0]["type"] == "text"
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_the_gist_prompt_and_the_camera_tools_prompt_have_diverged():
    """**THE REGRESSION GUARD FOR TASK 88.** The coupling IS the problem.

    Until 2026-09-24 `gist.DESCRIBE_SYSTEM` was `camera.DESCRIBE_SYSTEM`
    spelled out again word for word, and `gist.MAX_TOKENS` was
    `DEFAULT_CAMERA_MAX_TOKENS`, because task 31 Part D wanted the same call
    with a different frame source. That is why the gist spent 220 tokens a
    minute on prose whose only model-facing reader -- the Room block's Scene
    line -- takes at most 140 characters of it, and why the camera tool could
    not be made more detailed without making the gist more expensive.

    Ryan ruled both ends of the split on 2026-09-24, verbatim: "I think the
    camera tool should return a much more detailed description" and "otherwise
    the persistant scene gist is fine if shorter is useful".

    So the two constants are asserted DIFFERENT, as one assertion each, and a
    later tidy-up that re-unifies them fails here. The prompts are compared by
    identity of text, not by a substring: a future edit that makes them equal
    again by any route is caught.
    """
    from brain.tools import camera as camera_tool
    from brain.tools.config import DEFAULT_CAMERA_MAX_TOKENS

    assert gist_mod.GIST_SYSTEM != camera_tool.DESCRIBE_SYSTEM, (
        "the gist and the camera tool must not share a prompt again")
    assert gist_mod.GIST_MAX_TOKENS != DEFAULT_CAMERA_MAX_TOKENS, (
        "the gist and the camera tool must not share a token ceiling again")

    # And they diverged in the two directions Ryan asked for, not just apart:
    # the gist got shorter, the tool got longer.
    # 81 since task 132 (B2), raised from 60 by the MEASURED cost of the two
    # structured lines: p50 +10 tokens, p95 +11, max +21 over 40 interleaved
    # pairs on Tier B. The assertion that matters here is not the number but
    # that the gist's ceiling stays well BELOW the camera tool's, which is the
    # divergence Ryan asked for and this test guards.
    assert gist_mod.GIST_MAX_TOKENS == 81
    assert DEFAULT_CAMERA_MAX_TOKENS == 600
    assert gist_mod.GIST_MAX_TOKENS < DEFAULT_CAMERA_MAX_TOKENS
    #: **THE PROMPT'S OWN LENGTH WAS THE WRONG QUANTITY, and it was removed here
    #: on 2026-10-05 rather than edited to a bigger number.** This line used to
    #: read `len(GIST_SYSTEM) < len(DESCRIBE_SYSTEM)`. Ryan's ruling is about the
    #: ANSWER -- "the camera tool should return a much more detailed description",
    #: "the persistant scene gist is fine if shorter is useful" -- and what governs
    #: an answer's length is the token ceiling asserted directly above, not the
    #: number of characters in the instruction. A prompt that asks for CLOSED
    #: fields is necessarily longer as text while making the reply shorter and
    #: cheaper, so the proxy moves opposite to the thing it stood for: task 132's
    #: two structured lines take the gist's prompt from 411 to 660 characters
    #: against the tool's 603 while leaving the ceiling at 81 against 600.
    #:
    #: THAT IS WHY 132'S HELD PATCH COULD NEVER HAVE PASSED THIS GATE. It sat in
    #: `bench/132/gist-system-two-lines.patch` from 2026-10-02 to 2026-10-05
    #: carrying a failure nobody met, because a patch held for later is not green
    #: until it is applied -- 660 alone fails, before task 133 Part B's count line
    #: adds its 29. A held prompt is run against the suite in the tree that holds
    #: it, or its greenness is a guess.
    #:
    #: The divergence Ryan asked for stays pinned four ways and in both
    #: directions: the ceilings above, and the prompts' own words below (the gist
    #: asks for ONE sentence, kept short, the tool for a thorough paragraph;
    #: brief 617 took the gist's "twenty words" out, as nothing keeps twenty).
    #: Removing this line changes nothing a test can see about the ruling,
    #: which is the redundancy-versus-depth discriminator saying redundancy.
    assert "one plain sentence, kept short" in gist_mod.GIST_SYSTEM.lower(), (
        "the gist's OUTPUT bound is what diverged from the tool, and it is "
        "stated in the prompt's own words rather than inferred from its length")

    # The gist asks for ONE sentence and says so in a way a reader can check.
    lowered = gist_mod.GIST_SYSTEM.lower()
    assert "one plain sentence" in lowered
    assert "one sentence only" in lowered
    assert "how many people" in lowered, (
        "the person count must be unambiguous: the Scene line renders beside "
        "the roster in the same block")
    # The tool asks for the opposite, with the question answered first.
    assert "thoroughly" in camera_tool.DESCRIBE_SYSTEM.lower()
    assert "answer it first" in camera_tool.DESCRIBE_SYSTEM.lower()


def test_a_gist_that_hits_the_ceiling_is_visible_on_the_row_and_in_the_log(caplog):
    """`finish_reason` rides the `gist_call` row, so a truncated gist is a
    query rather than a guess.

    `GIST_MAX_TOKENS` is 81 (60 until task 132 raised it by the measured cost of
    the two structured lines) against a twenty-word ask. Whether that ever bites
    is not assumed either way -- it is read back off the row. A gist cut off by
    the ceiling and a gist the model finished are the same shape on the wire
    (prose, no guaranteed terminator), so without the engine's own word for it
    the cut would be silent.
    """
    import logging

    for reason, expect_warning in (("stop", False), ("length", True)):
        client = _Client(finish_reason=reason)
        stage, _, _ = _gist(time.monotonic, client)
        try:
            with caplog.at_level(logging.WARNING, logger="perception.gist"):
                caplog.clear()
                stage(_slot())
                #: TASK 112 B.6 fixed a ~2.5 percent INTERMITTENT here (1 in 40
                #: standalone runs, and one whole-tree order in three). The wait
                #: was `client.done.wait(5.0)` and the assertion below reads
                #: `stage.last` -- two quantities, and `_Client.complete` sets
                #: `done` at its FIRST line, before it returns the reply. So the
                #: wait returned once the worker had ENTERED the call and the
                #: single drain that followed often found nothing published yet.
                #:
                #: A bounded wait waits on the CONJUNCTION of everything the
                #: assertions after it read (task 97 C.2's rule), so it polls
                #: `stage.last` and drains on each turn. `client.done` stays as a
                #: precondition, because "the call was made at all" is still worth
                #: asserting separately from "its result arrived".
                assert client.done.wait(5.0), "the worker never called the client"
                deadline = time.monotonic() + 5.0
                while stage.last is None and time.monotonic() < deadline:
                    stage(_slot())                   # each tick drains it
                    time.sleep(0.01)
            assert stage.last is not None
            assert stage.last.finish_reason == reason
            assert stage.last.as_dict()["finish_reason"] == reason
            row = stage._call_row(stage.last)
            assert row["finish_reason"] == reason
            # ... and the row still carries no text, only its length.
            assert "text" not in row and row["chars"] == len(stage.last.text)
            warned = [r for r in caplog.records if "ceiling" in r.getMessage()]
            assert bool(warned) is expect_warning, caplog.text
            if warned:
                assert "GIST_MAX_TOKENS is too low" in warned[0].getMessage()
                assert stage.last.text not in warned[0].getMessage(), (
                    "the log line carries the length, never the description")
        finally:
            stage.close()


def test_the_fold_is_withheld_past_the_hundred_and_eighty_second_window():
    client = _Client()
    now = [0.0]
    stage, _, _ = _gist(lambda: now[0], client)
    try:
        stage(_slot())
        assert client.done.wait(5.0)
        for _ in range(200):
            if stage.last_good is not None:
                break
            time.sleep(0.01)
        now[0] = 100.0
        assert stage.fold()["text"] == "a lamp and a desk."
        now[0] = 181.0
        assert stage.fold() is None
    finally:
        stage.close()


def test_a_failed_call_is_recorded_and_never_replaces_the_last_good_one():
    client = _Client()
    now = [0.0]
    stage, faces, _ = _gist(lambda: now[0], client)
    try:
        stage(_slot())
        assert client.done.wait(5.0)
        for _ in range(200):
            if stage.last_good is not None:
                break
            time.sleep(0.01)
        client.fail = True
        client.done.clear()
        now[0] = 61.0
        faces.last.etag = "later"
        stage(_slot())
        assert client.done.wait(5.0)
        for _ in range(200):
            if stage.counters.failed:
                break
            time.sleep(0.01)
        assert stage.counters.failed == 1
        assert stage.last is not None and not stage.last.ok
        assert stage.last_good is not None and stage.last_good.ok
        assert stage.fold()["text"] == "a lamp and a desk."
    finally:
        stage.close()


# --------------------------------------------- task 111 D.1: the body bearing


def _pose(head_yaw_deg, *, reporting=True, wall=1_800_000_000.0):
    """A real `PoseReader` over a real `state.body_pose` row.

    Built by calling the BRAIN's own writer (`body_pose_row`) rather than by
    hand: a hand-written pose dict would agree with a reader that had the
    field names wrong.
    """
    from brain.body.telemetry import body_pose_row
    from perception.body_pose import PoseReader

    seq = [0]

    def get(table, key):
        if not reporting:
            return None
        seq[0] += 1
        return {"json": body_pose_row(
            yaw_deg=head_yaw_deg, pitch_deg=0.0, moving=False,
            ts="2026-09-26T11:00:00.000Z", received_at=wall, seq=seq[0])}

    return PoseReader(get, clock=lambda: wall)


def _pose_moving(head, *, wall=1_800_000_000.0):
    """A `PoseReader` whose yaw is read out of `head[0]` at every tick, so a
    test can swing the head between ticks."""
    from brain.body.telemetry import body_pose_row
    from perception.body_pose import PoseReader

    seq = [0]

    def get(table, key):
        seq[0] += 1
        # BRIEF 639d: the head is where it was swung -- measured with the
        # sent pose -- since `HeadPoseMotion` reads the measured head.
        return {"json": body_pose_row(
            yaw_deg=head[0], pitch_deg=0.0, moving=True,
            ts="2026-09-26T11:00:00.000Z", received_at=wall, seq=seq[0],
            measured_yaw_deg=head[0], measured_pitch_deg=0.0,
            measured_ts="2026-09-26T11:00:00.000Z", measured_age_ms=0.0)}

    return PoseReader(get, clock=lambda: wall)


def _admitted_row(pose, *, bearing_px=1400):
    """One admitted object's entity row, written through the real stage.

    The `PoseReader` is TICKED, because it is a stage: `latest()` returns what
    the reader last read, and `tick.py` has it in the stage list ahead of
    everything that asks it. A test that built a reader and never ran it would
    see `None` and would be exercising the NO-pose path while believing it was
    exercising the other one.
    """
    store = _Store()
    now = [0.0]
    stage, faces = _stage(store, lambda: now[0],
                          _Detector([_det("lamp", bearing_px, 300)]), pose=pose)
    pose(_slot())
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())                                    # second sighting -> admitted
    rows = stage.entity_rows()
    assert len(rows) == 1
    return stage, next(iter(rows.values()))


@pytest.mark.parametrize("head_yaw", [0.0, 30.0, -30.0])
def test_the_object_row_carries_the_bearing_through_the_head_pose(head_yaw):
    """TASK 111 D.1. `body_yaw_deg = head_yaw - degrees(bearing)`.

    At head yaw 0 the two frames coincide, which is exactly why 0 is not a
    sufficient test on its own: it is the one angle at which a missing
    compensation and a correct one agree. +30 and -30 are the discriminating
    cases, and the sign is asserted in both directions because a mirrored axis
    passes every test that only ever looks one way.
    """
    _, row = _admitted_row(_pose(head_yaw))
    camera_bearing_deg = math.degrees(row["yaw"])
    assert row["yaw_frame"] == "body"
    assert row["head_yaw_deg"] == pytest.approx(head_yaw)
    assert row["pose_age_s"] is not None and row["pose_age_s"] >= 0.0
    assert row["body_yaw_deg"] == pytest.approx(head_yaw - camera_bearing_deg, abs=0.01)


def test_the_camera_frame_columns_are_untouched_by_the_compensation():
    """`yaw` and `frame` keep their meaning for ever, so no existing reader
    changes on the day a pose first arrives. Asserted by reading the SAME
    object with and without a pose and comparing those two columns."""
    _, with_pose = _admitted_row(_pose(30.0))
    _, without = _admitted_row(_pose(0.0, reporting=False))
    assert with_pose["yaw"] == without["yaw"]
    assert with_pose["frame"] == without["frame"] == "head_camera"
    # and the compensation did happen, or this test would pass on a no-op
    assert with_pose["body_yaw_deg"] != without["body_yaw_deg"]


def test_with_no_pose_the_four_are_null_and_the_frame_says_the_camera():
    """A run against a body that is not reporting -- which is most of them.

    `yaw_frame` is what tells a consumer "nobody told me where the head was"
    apart from "the head was at zero": two states that one number cannot
    carry, and the reason a consumer reads the frame and not the presence of a
    value.
    """
    _, row = _admitted_row(_pose(0.0, reporting=False))
    assert row["body_yaw_deg"] is None
    assert row["head_yaw_deg"] is None
    assert row["pose_age_s"] is None
    assert row["yaw_frame"] == "head_camera"
    assert row["yaw"] is not None            # the camera bearing is still there


def test_a_pan_does_not_rewrite_a_stationary_object():
    """`_mark_of` stays on the CAMERA frame, deliberately.

    The compensated angle moves whenever the head moves, so bucketing the
    change test on it would rewrite every admitted object on every pan -- a
    stationary shelf written tens of times a minute because the robot looked
    around it. What a consumer acts on is still "this class, at about this
    angle in front of the camera".
    """
    # Driven, not inspected: the head SWINGS 40 degrees over a stationary
    # object and the write count must not move. A `_mark_of` keyed on the
    # compensated angle would write on every one of these ticks.
    head = [0.0]
    pose = _pose_moving(head)
    store = _Store()
    now = [0.0]
    # `heartbeat_s` is put out of reach: the 5 s heartbeat is a CORRECT rewrite
    # and it fired twice over this sweep on the first run of this test, which
    # would have made the assertion below read as a pan-driven rewrite. What is
    # under test is whether the HEAD MOVING writes a row, and nothing else may
    # be able to write one while it is asked.
    stage, faces = _stage(store, lambda: now[0],
                          _Detector([_det("lamp", 1400, 300)]), pose=pose,
                          heartbeat_s=1e9)
    for step in range(6):
        now[0] = float(step)
        faces.last.etag = f"e{step}" if faces.last is not None else None
        pose(_slot())
        stage(_slot())
    settled = len([r for r in store.sets if r[0] == "entities"])
    for step in range(6, 14):                 # the head sweeps; the lamp does not
        now[0] = float(step)
        head[0] = (step - 6) * 5.0            # 0 -> 40 degrees
        faces.last.etag = f"e{step}"
        pose(_slot())
        stage(_slot())
    after = len([r for r in store.sets if r[0] == "entities"])
    assert after == settled, (
        f"{after - settled} rewrite(s) across a 40-degree pan of a stationary "
        "object: the change test is keyed on an angle that moves with the head")
    # and the mark takes the camera bearing: a head yaw is not an argument.
    assert set(inspect.signature(obj.ObjectsStage._mark_of).parameters) == {"label", "yaw"}


def test_the_acl_admits_every_column_the_stage_writes():
    """The ceiling and the write, checked against each other rather than each
    against a list somebody typed twice."""
    from brain.store.acl import PERCEPTION

    _, row = _admitted_row(_pose(15.0))
    allowed = PERCEPTION.set_rules["entities"].columns
    for column in row:
        assert column in allowed, f"{column} is written and not in the ACL"


def test_the_object_bearing_and_the_gaze_target_are_one_angle():
    """One geometry, now THREE publishers, compared rather than each trusted.

    `objects.entity_rows`, `room._objects` and `gaze.head_frame_target` all
    turn a bearing and a head yaw into a body-frame angle. Two spellings of one
    geometry is how an axis ends up mirrored in one place and not the other --
    `room._person` and `gaze` are already asserted equal
    (`test_perception_gaze.py::test_the_roster_bearing_and_the_gaze_target_are
    _one_angle`), and D.1 adds a third that has to join them.
    """
    from perception.gaze import head_frame_target

    head_yaw, centre_x = 30.0, 1400.0
    _, row = _admitted_row(_pose(head_yaw), bearing_px=centre_x)
    yaw_from_gaze, _ = head_frame_target(
        centre_x=centre_x, centre_y=300.0,
        head_yaw_deg=head_yaw, head_pitch_deg=0.0)
    assert row["body_yaw_deg"] == pytest.approx(yaw_from_gaze, abs=0.01)


def test_the_entity_row_and_the_room_fold_carry_the_same_compensated_angle():
    """D.1's own condition: `room._objects` moves with the row, "or
    `_bearing_of` mixes two frames".

    The same admitted object, read two ways on one tick, must give one angle
    under one frame name.
    """
    from perception.room import RoomStage

    pose = _pose(-18.0)
    store = _Store()
    now = [0.0]
    stage, faces = _stage(store, lambda: now[0],
                          _Detector([_det("lamp", 1400, 300)]), pose=pose)
    pose(_slot())
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())

    room = RoomStage(None, faces=faces, store=store, wall=lambda: 1_800_000_000.0,
                     pose=pose, objects=stage, entities=False)
    fold = room._objects()
    row = next(iter(stage.entity_rows().values()))
    assert len(fold) == 1
    assert fold[0]["yaw_frame"] == row["yaw_frame"] == "body"
    assert fold[0]["yaw_deg"] == pytest.approx(row["body_yaw_deg"], abs=0.01)
    assert fold[0]["head_yaw_deg"] == pytest.approx(row["head_yaw_deg"])
    # and the camera-frame reading is the same one angle too
    assert fold[0]["bearing_rad"] == pytest.approx(row["yaw"], abs=1e-4)


# ------------------------------------------- task 151: the frame-true matcher
#
# WHAT WAS MEASURED, AND WHAT THESE PIN AGAINST IT. Results 151 section M:
# with the head following a face the STORED CAMERA-FRAME bearing exceeded
# `_match`'s own 1.236 deg tolerance in a median 2.54 s, so the matcher minted
# a new row for a shelf that had not moved -- 12.34 new keys per 1,000
# detections with the head tracking against 1.63 with the head still, same
# code and same room, 7.6x. The body-frame angle of the same stores moved a
# median 4.78 deg over 300 s.
#
# EVERY TEST BELOW IS DRIVEN AND IS DISCRIMINATING IN THE DIRECTION THAT
# MATTERS. A suite that only showed matches succeeding would pass against a
# tolerance of 180 deg, so each head turn has its refusal beside it, and the
# two no-pose arms are built so that reading a missing pose as 0.0 reddens
# them rather than passing them.


def _turned(head_deg: float, bearing_deg: float, width_deg: float = 2.0,
            y: tuple[float, float] = (400.0, 600.0)):
    """One detection and the head yaw it was taken at.

    `width_deg` is 2.0 and not the helper's 4.0 default so that a box carried
    a few degrees shares NO pixels with where it was: rules 1's IoU clause is
    the scale-aware half and it would answer a question meant for the bearing
    clause (`test_the_box_overlap_clause_still_carries_a_slow_pan` is where
    that half belongs).
    """
    return _at_bearing("shelf", bearing_deg, width_deg, y=y), head_deg


def test_a_static_object_survives_a_head_turn_that_carries_its_camera_bearing_20_deg():
    """THE INVERSE OF THE MEASURED FAULT, driven through the real stage.

    The head turns 20 deg LEFT between two detector frames. The shelf does not
    move, so its camera bearing moves 20 deg with the head (+10 -> +30) and its
    BODY-frame angle does not move at all (0 - 10 = -10; 20 - 30 = -10). 20 deg
    is 16x the 1.236 deg tolerance and the two 2-deg boxes share no pixels, so
    the IoU clause cannot rescue it: the camera-frame comparison forks the
    shelf into a second row and the body-frame comparison does not.

    This is the whole task in one assertion, and it is asserted on the STAGE
    rather than the model so that the pose actually reaching `sight` is part of
    what is tested -- a model-level test would pass against a stage that read
    the pose and threw it away.
    """
    head = [0.0]
    pose = _pose_moving(head)
    store = _Store()
    now = [0.0]
    det_a, head_a = _turned(0.0, 10.0)
    detector = _Detector([det_a])
    stage, faces = _stage(store, lambda: now[0], detector, pose=pose)
    head[0] = head_a
    pose(_slot())
    stage(_slot())
    assert len(stage.model.entities) == 1
    key = next(iter(stage.model.entities))
    # and the pose travelled with the bearing, which is what the second frame
    # will be compared against
    assert stage.model.entities[key].head_yaw_deg == pytest.approx(0.0)

    det_b, head_b = _turned(20.0, 30.0)
    detector.answer = [det_b]
    head[0] = head_b
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())

    assert list(stage.model.entities) == [key], (
        "a 20 deg head turn forked a stationary shelf: the bearing clause is "
        "comparing an angle that moves when the head moves")
    entity = stage.model.entities[key]
    assert entity.sightings == 2
    assert entity.head_yaw_deg == pytest.approx(20.0)
    # the bearing clause is what carried it, not the boxes
    assert obj.iou(det_a.bbox, det_b.bbox) == 0.0
    # and the camera-frame reading really did move past the tolerance, or this
    # test would be passing on a turn too small to matter
    assert abs(math.degrees(entity.bearing_rad) - 10.0) > OBJECT_MATCH_BEARING_DEG


def test_the_same_head_turn_on_the_model_alone_and_the_camera_frame_delta_is_the_fault():
    """The same geometry at the matcher's own surface, with the arithmetic of
    both frames written out, so the figure that broke is visible."""
    model = obj.ObjectModel()
    det_a, head_a = _turned(0.0, 10.0)
    det_b, head_b = _turned(20.0, 30.0)
    model.sight([det_a], 0.0, (1920, 1080), head_yaw_deg=head_a)
    model.sight([det_b], 1.0, (1920, 1080), head_yaw_deg=head_b)
    assert len(model.entities) == 1

    # the two frames, by hand: the camera-frame delta is 20 deg and past the
    # tolerance; the body-frame delta is 0 and the same object.
    b_a, _ = obj.bearing_and_width(det_a.bbox, 1920.0)
    b_b, _ = obj.bearing_and_width(det_b.bbox, 1920.0)
    assert abs(math.degrees(b_b) - math.degrees(b_a)) > OBJECT_MATCH_BEARING_DEG
    assert (obj.body_frame_yaw_deg(head_a, b_a)
            == pytest.approx(obj.body_frame_yaw_deg(head_b, b_b), abs=0.01))


def test_a_second_object_20_deg_away_in_the_room_is_refused_at_one_camera_bearing():
    """THE REFUSAL THE TOLERANCE MUST STILL MAKE, and the one that fails in
    the direction that matters.

    The head turns 20 deg and a DIFFERENT shelf is at the same camera bearing
    the first one was at -- so the camera-frame delta is ZERO and the
    body-frame delta is the full 20 deg. The old matcher merged these two into
    one row (two real shelves, one key); the new one must not, and must not
    merge them just because the frames now agree. The boxes are put in
    different y bands so the IoU clause is not the thing answering, and the
    two widths are equal so `_same_size` is not either: the bearing clause
    decides alone, which is what is under test.
    """
    model = obj.ObjectModel()
    low, _ = _turned(0.0, 10.0, y=(300.0, 400.0))
    high, _ = _turned(0.0, 10.0, y=(800.0, 900.0))
    assert obj.iou(low.bbox, high.bbox) == 0.0
    model.sight([low], 0.0, (1920, 1080), head_yaw_deg=0.0)
    model.sight([high], 1.0, (1920, 1080), head_yaw_deg=20.0)
    assert len(model.entities) == 2, (
        "two objects 20 deg apart in the ROOM were merged into one row because "
        "they happened to share a camera bearing")


def test_the_tolerance_boundary_still_refuses_in_the_body_frame_from_both_sides():
    """`test_a_new_bearing_beyond_the_tolerance_is_a_new_row_and_inside_it_is_not`
    re-run with the head turning, so the boundary is the BODY-frame one.

    Both sides, because a tolerance only tested from the inside would pass at
    180 deg. The head turn is the same on both and is far larger than the
    tolerance, so neither side is the camera-frame answer in disguise.
    """
    inside = obj.ObjectModel()
    inside.sight([_at_bearing("shelf", 10.0, 2.0)], 0.0, (1920, 1080),
                 head_yaw_deg=0.0)
    # head +20, and the object a tenth of the tolerance off where it should be
    inside.sight([_at_bearing("shelf", 30.0 - OBJECT_MATCH_BEARING_DEG * 0.9, 2.0)],
                 1.0, (1920, 1080), head_yaw_deg=20.0)
    assert len(inside.entities) == 1, "inside the tolerance must not fork"

    outside = obj.ObjectModel()
    outside.sight([_at_bearing("shelf", 10.0, 2.0)], 0.0, (1920, 1080),
                  head_yaw_deg=0.0)
    outside.sight([_at_bearing("shelf", 30.0 - OBJECT_MATCH_BEARING_DEG - 1.0, 2.0)],
                  1.0, (1920, 1080), head_yaw_deg=20.0)
    # BRIEF 830: the clause refuses; the place keeps it, and past it forks.
    assert outside.in_place == 1 and len(outside.entities) == 1, (
        "beyond the tolerance the clause must refuse")
    away = obj.ObjectModel()
    away.sight([_at_bearing("shelf", 10.0, 2.0)], 0.0, (1920, 1080),
               head_yaw_deg=0.0)
    away.sight([_at_bearing("shelf", 30.0 - obj.PLACE_DEG - 1.0, 2.0)],
               1.0, (1920, 1080), head_yaw_deg=20.0)
    assert len(away.entities) == 2, "beyond the place must fork"


def test_with_no_pose_on_either_side_the_comparison_is_the_camera_frame_it_always_was():
    """The arm every run before a body reports a pose takes, and it is not a
    regression: with no pose the head turn IS indistinguishable from the object
    moving, and the matcher says so by forking rather than by guessing.

    `sight` is called the way the rest of this file calls it -- three
    positional arguments, no pose -- so this also pins that the default is the
    no-pose arm and not a zero.
    """
    model = obj.ObjectModel()
    det_a, _ = _turned(0.0, 10.0)
    det_b, _ = _turned(20.0, 30.0)
    model.sight([det_a], 0.0, (1920, 1080))
    model.sight([det_b], 1.0, (1920, 1080))
    assert len(model.entities) == 2
    assert all(e.head_yaw_deg is None for e in model.entities.values())


@pytest.mark.parametrize("entity_pose,det_pose", [(20.0, None), (None, 20.0)])
def test_a_missing_pose_on_one_side_falls_back_and_is_never_read_as_zero(
        entity_pose, det_pose):
    """`brain/row_keys.py:998-1000`'s discipline, inside the matcher: a
    consumer "must be able to tell 'the head was at zero' from 'nobody told me
    where the head was'".

    One side has a pose of +20 and the other has none, at ONE camera bearing on
    two boxes that do not overlap. The camera frame is the only frame both
    angles are in, so the fallback must match them. **A missing pose read as
    0.0 would make the body-frame delta 20 deg and refuse** -- which is why
    this test is parametrised in both polarities and why the assertion is a
    match rather than a refusal.
    """
    model = obj.ObjectModel()
    low, _ = _turned(0.0, 10.0, y=(300.0, 400.0))
    high, _ = _turned(0.0, 10.0, y=(800.0, 900.0))
    assert obj.iou(low.bbox, high.bbox) == 0.0
    model.sight([low], 0.0, (1920, 1080), head_yaw_deg=entity_pose)
    model.sight([high], 1.0, (1920, 1080), head_yaw_deg=det_pose)
    assert len(model.entities) == 1, (
        "a missing pose was read as a head yaw of zero: the body-frame angle "
        "does not exist on one of these sides and the camera frame is the only "
        "one they share")
    assert next(iter(model.entities.values())).head_yaw_deg == det_pose


def test_the_helper_returns_none_for_a_missing_pose_rather_than_the_bearing():
    """The one place the no-pose rule is written, asserted directly: `None` in
    is `None` out, and a pose of 0.0 is a real pose."""
    assert obj.body_frame_yaw_deg(None, math.radians(10.0)) is None
    assert obj.body_frame_yaw_deg(0.0, math.radians(10.0)) == pytest.approx(-10.0)
    assert obj.body_frame_yaw_deg(20.0, math.radians(10.0)) == pytest.approx(10.0)


def test_the_matcher_and_the_row_are_one_spelling_of_the_body_frame_angle():
    """`entity_rows` and `_match` are two consumers of one geometry. Two
    spellings is how an axis ends up mirrored in one place only, so the row's
    `body_yaw_deg` is asserted equal to the helper the matcher calls."""
    _, row = _admitted_row(_pose(30.0))
    assert row["body_yaw_deg"] == pytest.approx(
        obj.body_frame_yaw_deg(row["head_yaw_deg"], row["yaw"]), abs=0.02)
    assert row["yaw_frame"] == "body"


def test_the_two_spellings_of_the_tolerance_are_one_measured_number():
    """`_match` reads the DEGREE spelling because its delta is in degrees on
    both arms. That is a unit, not a retune: the two constants are one number.
    """
    assert math.degrees(OBJECT_MATCH_BEARING_RAD) == pytest.approx(
        OBJECT_MATCH_BEARING_DEG, abs=1e-4)


def test_the_describe_row_names_the_frame_the_bearing_clause_compared_in():
    """`tick_started` carries `describe()`, so a restart can be read afterwards
    for whether the matcher was frame-true on it. Driven from the thing that
    decides it -- whether there is a pose reader -- and not from a sentence."""
    store = _Store()
    with_pose, _ = _stage(store, lambda: 0.0, _Detector([]), pose=_pose(0.0))
    without, _ = _stage(store, lambda: 0.0, _Detector([]))
    assert with_pose.describe()["association"]["bearing_frame"] == "body"
    assert without.describe()["association"]["bearing_frame"] == IDENTITY_TF
    assert (with_pose.describe()["association"]["bearing_frame_fallback"]
            == IDENTITY_TF)
    assert (with_pose.describe()["association"]["bearing_tol_deg"]
            == OBJECT_MATCH_BEARING_DEG)


def _rehydrating_stage(rows, pose, detector_answer):
    store = _StoreWithRows(rows)
    now = [0.0]
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    faces = _Faces(frame)
    stage = obj.ObjectsStage(faces, detector=_Detector(detector_answer),
                             store=store, clock=lambda: now[0],
                             wall=lambda: 1_800_000_000.0, build=False, pose=pose)
    pose(_slot())
    stage(_slot())
    return stage


def test_a_rehydrated_object_is_compared_in_the_same_frame_as_a_live_one():
    """**THE FIX HAS TO SURVIVE A RESTART.** `_rehydrate_once` reads the
    bearing back from the camera-frame `yaw` column; without the row's own
    `head_yaw_deg` beside it, a rehydrated shelf would be the only entity in
    the model still compared in the camera frame -- and the restart that lands
    this change would undo it for every row that came back.

    The row says: camera bearing +10 taken at head yaw 0, `yaw_frame` `body`.
    The head is now at +20 and the shelf is detected at camera bearing +30 --
    the same 20 deg turn as the live test above, across a process boundary.
    One row, no mint.

    **The stored head yaw is 0.0 deliberately.** A gate written `if head_yaw:`
    instead of `is not None` would drop a pose of exactly zero and this test is
    where that reads.
    """
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 1.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    stage = _rehydrating_stage(
        [_row("obj:shelf:25", "shelf", 10.0, 1.0, seen,
              head_yaw_deg=0.0, yaw_frame="body", body_yaw_deg=-10.0)],
        _pose(20.0), [_at_bearing("shelf", 30.0, 2.0)])
    assert stage.counters.rehydrated == 1
    assert list(stage.model.entities) == ["obj:shelf:25"], (
        "the rehydrated shelf was re-minted across a 20 deg head turn: the row "
        "came back without the pose its bearing was taken at")
    entity = stage.model.entities["obj:shelf:25"]
    assert entity.sightings == 1
    # and it is now carrying THIS tick's pose, not the row's
    assert entity.head_yaw_deg == pytest.approx(20.0)


def test_a_rehydrated_row_whose_frame_names_the_camera_is_read_as_having_no_pose():
    """`yaw_frame` is what says which angle a row carries, and a consumer reads
    THAT and never the presence of a number (`brain/row_keys.py:998-1001`,
    `look.py:235-239`). The row below is deliberately inconsistent -- a
    `head_yaw_deg` beside a `yaw_frame` that names the camera, which is what a
    pre-0017 row with a column not cleared looks like -- and the rehydration
    must believe the frame: no pose, camera-frame comparison, and the 20 deg
    turn forks exactly as it did before this change.
    """
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 1.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    stage = _rehydrating_stage(
        [_row("obj:shelf:25", "shelf", 10.0, 1.0, seen,
              head_yaw_deg=0.0, yaw_frame=IDENTITY_TF)],
        _pose(20.0), [_at_bearing("shelf", 30.0, 2.0)])
    assert stage.counters.rehydrated == 1
    assert stage.model.entities["obj:shelf:25"].head_yaw_deg is None
    assert set(stage.model.entities) == {"obj:shelf:25", "obj:shelf:26"}


# ======================================================================
# TASK 151 STEP 3 -- the object row's two angles come from ONE moment
# ======================================================================


def _pose_aged(head_yaw_deg, age_s, *, wall=1_800_000_000.0):
    """A `PoseReader` whose yaw AND whose AGE are read out of mutable cells.

    `_pose_moving` can swing the head; this can also make the pose older,
    which is what the third pose column needs: `pose_age_s` is "how old that
    pose was" (`row_keys.ROSTER_POSE_AGE_S`), so a test that never changed it
    would assert the right column from a fixture in which the right and the
    wrong answer are the same number.

    Built by calling the BRAIN's own writer (`body_pose_row`), like `_pose`.
    """
    from brain.body.telemetry import body_pose_row
    from perception.body_pose import PoseReader

    seq = [0]

    def get(table, key):
        seq[0] += 1
        return {"json": body_pose_row(
            yaw_deg=head_yaw_deg[0], pitch_deg=0.0, moving=False,
            ts="2026-09-26T11:00:00.000Z", received_at=wall - age_s[0],
            seq=seq[0])}

    return PoseReader(get, clock=lambda: wall)


def test_a_heartbeat_row_written_after_a_head_turn_carries_the_sightings_pose():
    """**TASK 151 STEP 3, AND IT IS ONE ROW WITH TWO MOMENTS ON IT.**

    `entity_rows` used to pair the CURRENT head pose with the entity's
    LAST-SEEN bearing, so every heartbeat write after a head turn put today's
    yaw beside a bearing taken at another one and called the difference
    `body_yaw_deg`. `_rehydrate_once` then reads that row back as "the pose
    that applied when this bearing was taken", so a restart inherited it.

    The drive: the shelf is seen twice at camera bearing +10 with the head at
    0 and a pose 0.05 s old. The head then turns to +20, the pose becomes
    0.2 s old, NOTHING is detected, and the heartbeat writes the row again.

    The three pose columns must all describe the SIGHTING -- head yaw 0.0,
    pose age 0.05, `body_yaw_deg` 0 - 10 = -10 -- and the live pose is
    asserted to really be +20 at 0.2 s first, or this test would pass against
    a head that never moved.
    """
    wall = 1_800_000_000.0
    head, age = [0.0], [0.05]
    pose = _pose_aged(head, age, wall=wall)
    store = _Store()
    now = [0.0]
    detector = _Detector([_at_bearing("shelf", 10.0, 2.0)])
    stage, faces = _stage(store, lambda: now[0], detector, pose=pose)

    pose(_slot())
    stage(_slot())                                   # one sighting: not admitted
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())                                   # two sightings: admitted
    first = [s for s in store.sets if s[0] == "entities"]
    assert len(first) == 1, "the admitted shelf must have been written once"
    key = first[0][1]
    assert stage.model.entities[key].head_yaw_deg == pytest.approx(0.0)
    assert stage.model.entities[key].head_pose_age_s == pytest.approx(0.05)

    # the head turns away and the pose gets older; nothing is detected
    head[0] = 20.0
    age[0] = 0.2
    detector.answer = []
    now[0] = 1.0 + obj.ENTITY_HEARTBEAT_S + 1.0
    faces.last.etag = "z"
    pose(_slot())
    stage(_slot())

    # the live pose really is somewhere else, or there is nothing to get wrong
    live = pose.latest(now=wall)
    assert live is not None
    assert live.yaw_deg == pytest.approx(20.0)
    assert live.age_s(now=wall) == pytest.approx(0.2)

    rows = [s for s in store.sets if s[0] == "entities" and s[1] == key]
    assert len(rows) == 2, "the heartbeat must have written the row again"
    row = rows[-1][2]
    assert row["head_yaw_deg"] == pytest.approx(0.0), (
        "the heartbeat row carries the pose of the WRITE, not of the sighting "
        "its bearing came from: two angles from two moments on one row")
    assert row["pose_age_s"] == pytest.approx(0.05)
    assert row["yaw"] == pytest.approx(math.radians(10.0), abs=1e-4)
    assert row["yaw_frame"] == "body"
    assert row["body_yaw_deg"] == pytest.approx(-10.0, abs=0.01)
    # the pair's moment equal, read off the row itself: the compensated angle
    # IS this row's own two numbers subtracted, with nothing from outside it
    assert (row["head_yaw_deg"] - math.degrees(row["yaw"])
            == pytest.approx(row["body_yaw_deg"], abs=0.01))


def test_an_object_last_seen_with_no_pose_is_not_given_the_current_one():
    """The other direction, and the one a `getattr` default would swallow.

    The shelf is seen while the body is not reporting, so there is no pose
    that belongs to its bearing. The body then starts reporting at +20. The
    row must still say `head_camera` and leave all four columns NULL -- the
    pose that arrived afterwards is not the pose that bearing was taken at,
    and `yaw_frame` is what a consumer reads to know which angle it has
    (`brain/row_keys.py` on the four keys).
    """
    wall = 1_800_000_000.0
    reporting = [False]
    head = [20.0]

    from brain.body.telemetry import body_pose_row
    from perception.body_pose import PoseReader

    seq = [0]

    def get(table, key):
        if not reporting[0]:
            return None
        seq[0] += 1
        return {"json": body_pose_row(
            yaw_deg=head[0], pitch_deg=0.0, moving=False,
            ts="2026-09-26T11:00:00.000Z", received_at=wall, seq=seq[0])}

    pose = PoseReader(get, clock=lambda: wall)
    store = _Store()
    now = [0.0]
    detector = _Detector([_at_bearing("shelf", 10.0, 2.0)])
    stage, faces = _stage(store, lambda: now[0], detector, pose=pose)

    pose(_slot())
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())                                   # admitted, with no pose

    reporting[0] = True
    detector.answer = []
    now[0] = 1.0 + obj.ENTITY_HEARTBEAT_S + 1.0
    faces.last.etag = "z"
    pose(_slot())
    stage(_slot())

    assert pose.latest(now=wall) is not None, "the body must be reporting now"
    rows = [s for s in store.sets if s[0] == "entities"]
    assert len(rows) == 2
    row = rows[-1][2]
    assert row["yaw_frame"] == IDENTITY_TF
    assert row["head_yaw_deg"] is None
    assert row["body_yaw_deg"] is None
    assert row["pose_age_s"] is None
    assert row["yaw"] is not None


# ======================================================================
# TASK 151 STEP 4 -- the re-mint counter and row
# ======================================================================


def _re_mint_rows(store):
    from perception.row_keys import OBJECT_RE_MINT
    return [a for a in store.appends if a.get("event") == OBJECT_RE_MINT]


def test_a_forgotten_object_re_detected_after_a_head_turn_is_one_re_mint():
    """**THE RULED DRIVE, AND THE DOMINANT CAUSE (results 151 section 1.3).**

    The tracker forgets an object after ~22.8 s of non-sighting while the same
    object is next detected after a median 57.59 s, so a FRESH key is minted on
    more than half of all re-detections -- 78,967 durable `obj:` rows for 30
    labels on gx10-1. This drives exactly that, through the real stage and the
    real viewpoint bump:

      * the shelf is seen twice at camera bearing +10 and admitted;
      * the head turns twice, 20 s apart, with nothing detected -- which is
        what both lets the admitted row be forgotten (`object_should_leave`
        needs `>= 2` head positions, bumped here by the real
        `body_pose.HeadPoseMotion` off a real pose delta) and decays its
        persistence past `OBJECT_FORGET_TH`;
      * the head comes back to 0 and a shelf is detected 10 deg from where
        the first was, and a new key is minted for it. (BRIEF 830: at the
        SAME bearing it is the first shelf's row again, `_in_place`; that
        is `test_830_...`'s subject. Here it is another place, which is
        still a re-mint for this instrument: a key for a label already held.)

    **THE COUNTER MUST NOT MOVE ON EITHER OF THE FIRST TWO.** A first sighting
    is a mint and not a fault, and forgetting is not a mint at all; the
    assertions are placed at both so a counter that fired on every mint, or on
    the drop, reddens here rather than on the live box. `since_last_seen_s` is
    59.0 because the shelf was last seen at 1.0 and re-minted at 60.0 -- the
    gap the TTL argument is about, on the row, in the clock the model reads.
    """
    from perception.body_pose import HeadPoseMotion
    from perception.row_keys import OBJECT_RE_MINT

    head = [0.0]
    pose = _pose_moving(head)
    store = _Store()
    now = [0.0]
    shelf = _at_bearing("shelf", 10.0, 2.0)
    detector = _Detector([shelf])
    stage, faces = _stage(store, lambda: now[0], detector, pose=pose)
    motion = HeadPoseMotion(pose, objects=stage.model)

    pose(_slot())
    motion.shift(now[0])                 # the reference pose: no bump
    stage(_slot())
    assert len(stage.model.entities) == 1
    first_key = next(iter(stage.model.entities))
    assert stage.model.re_mints == 0, "a first sighting is not a re-mint"
    assert stage.counters.re_mints == 0

    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    motion.shift(now[0])
    stage(_slot())
    assert stage.model.entities[first_key].admitted
    assert stage.counters.re_mints == 0, "a second SIGHTING is not a re-mint"

    detector.answer = []
    for i, yaw in enumerate((20.0, 40.0), start=1):
        head[0] = yaw
        now[0] = 1.0 + i * 20.0
        faces.last.etag = f"turn{i}"
        pose(_slot())
        motion.shift(now[0])
        stage(_slot())
    assert stage.model.viewpoint == 2, (
        "the head turn did not bump the viewpoint, so the admitted row could "
        "never be forgotten and this test is not driving the fault")
    assert first_key not in stage.model.entities
    assert stage.counters.re_mints == 0, "forgetting is not a re-mint"

    head[0] = 0.0
    now[0] = 60.0
    faces.last.etag = "back"
    detector.answer = [_at_bearing("shelf", 20.0, 2.0)]
    pose(_slot())
    motion.shift(now[0])
    stage(_slot())

    assert len(stage.model.entities) == 1
    new_key = next(iter(stage.model.entities))
    assert new_key != first_key, (
        "the re-detection landed on the old key, so there is no re-mint here "
        "to count and this fixture no longer drives the fault")
    assert stage.model.re_mints == 1
    assert stage.counters.re_mints == 1
    assert stage.describe()["counters"]["re_mints"] == 1

    rows = _re_mint_rows(store)
    assert len(rows) == 1
    row = rows[0]
    assert row["event"] == OBJECT_RE_MINT
    assert row["key"] == new_key
    assert row["label"] == "shelf"
    assert row["prior_keys"] == 1
    assert row["held"] is False, (
        "the label had been forgotten before the re-mint: section 1.3's arm, "
        "not section M's")
    assert row["prior_sighted"] is True, (
        "this process watched the first shelf itself, so this is not a "
        "rehydration-driven re-mint")
    assert stage.model.re_mints_rehydrated == 0
    assert stage.counters.re_mints_rehydrated == 0
    assert row["since_last_seen_s"] == pytest.approx(59.0)


def test_the_counter_reaches_the_tick_summary_row_at_an_undotted_path():
    """`tick.stage_counters` collects every dict called `counters`, so the
    counter is on the row a reader already has without a line in `tick.py`.

    AND THE PATH HAS NO DOT IN IT, which is not decoration: a stage path with
    a literal dot (`persons.tracker`) is NOT reachable by
    `json_extract('$.stage_counters.persons.tracker.x')` -- the dot parses as
    nested objects and the extract returns NULL for ever.
    """
    from perception.row_keys import OBJECT_RE_MINTS, TICK_STAGE_OBJECTS
    from perception.tick import LogLedger, PerceptionTick

    model = obj.ObjectModel()
    model.sight([_at_bearing("shelf", 0.0, 2.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("shelf", 20.0, 2.0)], 1.0, (1920, 1080))
    store = _Store()
    stage, _ = _stage(store, lambda: 2.0, _Detector([]))
    stage.model = model
    stage(_slot())                                   # drains, mirrors the count

    row = PerceptionTick(stages=[stage],
                         ledger=LogLedger("test")).summary_row()
    assert "." not in TICK_STAGE_OBJECTS
    assert row["stage_counters"][TICK_STAGE_OBJECTS][OBJECT_RE_MINTS] == 1


def test_a_first_sighting_of_each_label_never_moves_the_counter():
    """THE ARM THAT KEEPS THE COUNTER FROM MEASURING THE DETECTOR.

    Three labels, each seen for the first time and then seen again and again.
    Three keys are minted; none of them is a re-mint, and the repeated
    sightings land on the rows that exist. A counter incremented on every
    `_mint` would read 3 here, which is the number of CLASSES the detector saw
    -- exactly the quantity the ruling says must not be counted.
    """
    model = obj.ObjectModel()
    dets = [_at_bearing("shelf", 0.0, 38.0),
            _at_bearing("lamp", 20.0, 2.0, y=(300.0, 400.0)),
            _at_bearing("desk", -20.0, 2.0, y=(800.0, 900.0))]
    for t in range(6):
        model.sight(dets, float(t), (1920, 1080))
        model.tick(float(t))
    assert len(model.entities) == 3
    assert {e.label for e in model.entities.values()} == {"shelf", "lamp", "desk"}
    assert all(e.sightings == 6 for e in model.entities.values())
    assert model.re_mints == 0
    assert model.re_mint_events == []


def test_a_matcher_refusal_of_a_row_still_held_is_a_re_mint_marked_held():
    """SECTION M's ARM, which step 2 repaired and this counts.

    No pose, so the camera frame is the only frame both angles are in and a
    20 deg head turn is indistinguishable from the shelf moving -- the state
    every run before a body reports is in, and the state the whole room was in
    before step 2. The first row is STILL in the model when the second key is
    minted, so `held` is true and the two arms are told apart on the row.
    """
    model = obj.ObjectModel()
    near, _ = _turned(0.0, 10.0)
    far, _ = _turned(0.0, 30.0)
    assert obj.iou(near.bbox, far.bbox) == 0.0
    model.sight([near], 0.0, (1920, 1080))
    model.sight([far], 1.0, (1920, 1080))
    assert len(model.entities) == 2, "this fixture must fork, or it counts nothing"
    assert model.re_mints == 1
    (row,) = model.re_mint_events
    assert row["label"] == "shelf"
    assert row["prior_keys"] == 1
    assert row["held"] is True
    assert row["prior_sighted"] is True
    assert model.re_mints_rehydrated == 0
    assert row["since_last_seen_s"] == pytest.approx(1.0)


def test_a_re_mint_over_a_rehydrated_row_is_counted_as_one():
    """**THE 78,967-ROW ARM, AND THE REASON `adopt` REGISTERS THE LABEL.**

    A row comes back from `entities` and the model then mints a SECOND key for
    its label. Nothing in this process ever saw the first shelf, so a counter
    that only knew about labels it had minted itself would read 0 -- and the
    durable table would go on growing with nothing counting it. The row below
    is the camera-frame-labelled one from
    `test_a_rehydrated_row_whose_frame_names_the_camera_is_read_as_having_no_
    pose`: the rehydration must believe the frame, so the 20 deg turn forks,
    and the fork is what this counts.
    """
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 1.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    stage = _rehydrating_stage(
        [_row("obj:shelf:25", "shelf", 10.0, 1.0, seen,
              head_yaw_deg=0.0, yaw_frame=IDENTITY_TF)],
        _pose(20.0), [_at_bearing("shelf", 30.0, 2.0)])
    assert stage.counters.rehydrated == 1
    assert set(stage.model.entities) == {"obj:shelf:25", "obj:shelf:26"}
    assert stage.counters.re_mints == 1
    rows = _re_mint_rows(stage.store)
    assert len(rows) == 1
    assert rows[0]["key"] == "obj:shelf:26"
    assert rows[0]["prior_keys"] == 1
    assert rows[0]["held"] is True
    assert rows[0]["prior_sighted"] is False, (
        "nothing in this process ever SIGHTED a shelf, so every prior key for "
        "the label came out of the store")
    assert stage.counters.re_mints_rehydrated == 1
    assert stage.model.re_mints == 1, "the total carries it as well as the subset"


def test_the_counter_surfaces_on_the_health_endpoints_perception_block(tmp_path):
    """`GET /api/health`'s `perception` block, off the row perception writes.

    The brain does not import perception and has no probe for it, so the
    counter is lifted out of the newest `tick_summary` ledger row. Both halves
    are REAL here -- a real `PerceptionTick.summary_row()` over a real
    `ObjectsStage`, appended to a real `Store`, and read back by the real
    `HealthMonitor` -- because what can break is the `LIKE` that finds the row
    in the store's own serialisation, and a hand-built row would agree with a
    reader that had it wrong.
    """
    from brain.console.health import HealthMonitor
    from brain.store import Store
    from perception.row_keys import OBJECT_RE_MINTS, OBJECT_RE_MINTS_REHYDRATED
    from perception.tick import LogLedger, PerceptionTick

    model = obj.ObjectModel()
    model.sight([_at_bearing("shelf", 0.0, 2.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("shelf", 20.0, 2.0)], 1.0, (1920, 1080))
    stage, _ = _stage(_Store(), lambda: 2.0, _Detector([]))
    stage.model = model
    stage(_slot())
    row = PerceptionTick(stages=[stage],
                         ledger=LogLedger("test")).summary_row()
    assert row["stage_counters"]["objects"][OBJECT_RE_MINTS] == 1

    with Store.open(tmp_path / "health.db") as store:
        monitor = HealthMonitor(store=store, units=(), engines=())
        absent = monitor._perception_health()["objects"]
        assert absent[OBJECT_RE_MINTS] is None, (
            "with no tick_summary row the counter must read ABSENT and never 0")
        assert "no 'tick_summary' row" in absent["reason"]

        store.append("ledger", {"source": "perception", "json": row},
                     writer="perception")
        fresh = HealthMonitor(store=store, units=(), engines=())
        block = fresh._perception_health()
        assert block["objects"][OBJECT_RE_MINTS] == 1
        assert block["objects"][OBJECT_RE_MINTS_REHYDRATED] == 0, (
            "none of these re-mints was over a rehydrated row, and 0 here is "
            "a measurement: the key was present on the row")
        assert block["objects"]["reason"] is None
        assert block["objects"]["ts"] is not None


def test_a_perception_process_without_the_counter_reads_absent_and_says_why(tmp_path):
    """FIVE WAYS TO HAVE NO NUMBER AND NONE OF THEM IS ZERO.

    The row below is a real `tick_summary` with the counter deleted, which is
    what the running perception process's rows look like until it is restarted
    onto this change. A 0 there would be read as "the fault does not happen on
    this box" by the first person to look.
    """
    from brain.console.health import HealthMonitor
    from brain.store import Store
    from perception.row_keys import OBJECT_RE_MINTS
    from perception.tick import LogLedger, PerceptionTick

    stage, _ = _stage(_Store(), lambda: 0.0, _Detector([]))
    stage(_slot())
    row = PerceptionTick(stages=[stage],
                         ledger=LogLedger("test")).summary_row()
    assert OBJECT_RE_MINTS in row["stage_counters"]["objects"]
    del row["stage_counters"]["objects"][OBJECT_RE_MINTS]

    with Store.open(tmp_path / "old.db") as store:
        store.append("ledger", {"source": "perception", "json": row},
                     writer="perception")
        block = HealthMonitor(store=store, units=(), engines=())._perception_health()
        assert block["objects"][OBJECT_RE_MINTS] is None
        assert "predates task 151" in block["objects"]["reason"]


def test_the_room_fold_and_the_entity_row_are_one_reading_of_one_object():
    """TASK 151 STEP 3, THE INVARIANT `room.py:_objects` ALREADY DECLARED.

    Its own comment says "the pose half moves with the entity row, or this fold
    and that row would be two readings of one object in two frames, and
    `_bearing_of` would be picking between them" -- `room_now.objects[]` and the
    `entities` row ARE read by one function in the console. So when the row
    stopped taking the current pose the fold had to stop as well, and this is
    the assertion that says so: the shelf is seen at head 0, the head turns to
    +20, and both surfaces must still carry the sighting's pose and the SAME
    three numbers.

    `RoomStage` is built with no persons stage on purpose: `_objects` reads
    `self.objects.model.admitted()` and nothing else, so the fold is driven
    here by its real writer with nothing else standing in for it.
    """
    from perception.room import RoomStage

    wall = 1_800_000_000.0
    head, age = [0.0], [0.05]
    pose = _pose_aged(head, age, wall=wall)
    store = _Store()
    now = [0.0]
    detector = _Detector([_at_bearing("shelf", 10.0, 2.0)])
    stage, faces = _stage(store, lambda: now[0], detector, pose=pose)

    pose(_slot())
    stage(_slot())
    now[0] = 1.0
    faces.last.etag = "y"
    pose(_slot())
    stage(_slot())                                   # admitted at head 0

    head[0] = 20.0
    age[0] = 0.2
    detector.answer = []
    now[0] = 2.0
    faces.last.etag = "z"
    pose(_slot())
    stage(_slot())

    live = pose.latest(now=wall)
    assert live is not None and live.yaw_deg == pytest.approx(20.0)

    room = RoomStage(None, objects=stage, pose=pose, wall=lambda: wall,
                     entities=False)
    (fold,) = room._objects()
    row = next(iter(stage.entity_rows().values()))

    assert fold["head_yaw_deg"] == pytest.approx(0.0), (
        "the room fold carries the CURRENT pose while the entity row carries "
        "the sighting's: two readings of one object in two frames")
    assert fold["pose_age_s"] == pytest.approx(0.05)
    assert fold["yaw_deg"] == pytest.approx(-10.0, abs=0.01)
    assert fold["yaw_frame"] == "body"
    # and the two surfaces are ONE reading, number for number
    assert fold["yaw_deg"] == pytest.approx(row["body_yaw_deg"])
    assert fold["head_yaw_deg"] == pytest.approx(row["head_yaw_deg"])
    assert fold["pose_age_s"] == pytest.approx(row["pose_age_s"])
    assert fold["bearing_rad"] == pytest.approx(row["yaw"])


def test_the_health_read_of_the_counter_uses_the_ledgers_expression_index(tmp_path):
    """**THE ANSWER WAS RIGHT THE WHOLE TIME, SO ONLY THE PLAN CAN SAY THIS.**

    `_object_counters` first asked for the newest `tick_summary` with a `LIKE`
    over the `json` TEXT. It returned the correct row every time. What it also
    did was defeat migration 0016's `ledger_source_event_id ON ledger (source,
    json_extract(json, '$.event'), id DESC)` -- a `LIKE` over the text cannot
    use an EXPRESSION index -- so the predicate filtered on `source` alone and
    then sorted a temp B-tree over every perception row in the store. Measured
    on the live store by the orchestrator (relayed, 1,621,678 ledger rows,
    gx10-1): **3838.61 ms against 0.24 ms for the same returned id, 16,000x**,
    on a table that never prunes. No value-asserting test could ever have
    caught it, which is the same shape as a census whose denominator is
    structurally zero: correct output, useless instrument.

    So this asserts the PLAN, of the statement the reader REALLY issues -- the
    SQL is recorded off the store's own connection for the duration of the real
    `_object_counters()` call rather than retyped here, because a retyped copy
    is a second spelling that drifts away from the subject silently. Two
    guards keep the assertion honest: the index is asserted PRESENT first (so
    the plan is not being read on a store that has nothing to use), and the
    rejected `LIKE` form is EXPLAINed on the same connection as a control, so
    the two assertions below are seen to discriminate rather than being
    something every statement passes.

    **NO WALL-CLOCK ARM, DELIBERATELY.** On this one-row temporary store both
    forms answer in microseconds, so a timing assertion here would measure
    nothing it claims to and would red on a busy box. The plan is the whole of
    what is observable in a test.

    A DECOY ROW is appended AFTER the `tick_summary` one, with a higher id, so
    the event half of the predicate is doing work: drop it and `id desc limit
    1` returns the decoy and the value assertion reddens.
    """
    from brain.console.health import HealthMonitor
    from brain.store import Store
    from perception.row_keys import OBJECT_RE_MINTS, OBJECTS_REHYDRATED
    from perception.tick import LogLedger, PerceptionTick

    model = obj.ObjectModel()
    model.sight([_at_bearing("shelf", 0.0, 2.0)], 0.0, (1920, 1080))
    model.sight([_at_bearing("shelf", 20.0, 2.0)], 1.0, (1920, 1080))
    stage, _ = _stage(_Store(), lambda: 2.0, _Detector([]))
    stage.model = model
    stage(_slot())
    summary = PerceptionTick(stages=[stage],
                             ledger=LogLedger("test")).summary_row()
    assert summary["stage_counters"]["objects"][OBJECT_RE_MINTS] == 1

    class _Recorder:
        """The store's connection, with every statement kept."""

        def __init__(self, conn):
            self._conn = conn
            self.calls: list[tuple] = []

        def execute(self, sql, params=()):
            self.calls.append((sql, list(params)))
            return self._conn.execute(sql, params)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    with Store.open(tmp_path / "plan.db") as store:
        index = store._conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
            ("ledger_source_event_id",)).fetchall()
        assert len(index) == 1, (
            "the expression index is absent, so this store cannot tell a plan "
            "that uses it from one that cannot")
        assert "json_extract(json, '$.event')" in index[0]["sql"]

        store.append("ledger", {"source": "perception", "json": summary},
                     writer="perception")
        store.append("ledger",
                     {"source": "perception",
                      "json": {"event": OBJECTS_REHYDRATED, "rows": 0}},
                     writer="perception")          # the decoy, newer id

        #: BRIEF 491: reads run on the store's read connections, so the
        #: recorder wraps the one `reading()` hands out, not the writer.
        recorder = _Recorder(None)
        real_reading = store.reading

        @contextlib.contextmanager
        def recording():
            with real_reading() as conn:
                recorder._conn = conn
                yield recorder

        store.reading = recording
        try:
            block = HealthMonitor(store=store, units=(), engines=())._object_counters()
        finally:
            del store.reading

        # the answer, which was never the problem and is asserted anyway
        assert block[OBJECT_RE_MINTS] == 1, (
            "the event half of the predicate selected the decoy, so the read "
            "is not finding the newest tick_summary at all")
        assert block["reason"] is None

        reads = [c for c in recorder.calls if c[0].lstrip().upper().startswith("SELECT")]
        assert len(reads) == 1, "one statement, or the plan below names the wrong one"
        sql, params = reads[0]
        assert "json_extract(json, '$.event') = ?" in sql, (
            "the reader is not asking for the indexed expression; a LIKE over "
            "the json text cannot use `ledger_source_event_id`")
        plan = [r["detail"] for r in
                store._conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()]
        assert any("ledger_source_event_id" in d and "<expr>=?" in d for d in plan), plan
        assert not any("USE TEMP B-TREE" in d for d in plan), plan

        # THE CONTROL, SEEN TO FIRE. The rejected form, on this connection:
        # an index is used for `source` alone and the event is filtered row
        # by row over the perception rows -- before 797 under a temp B-tree,
        # since 0030 by walking `ledger_source_id` (source, id) backwards.
        like_sql = sql.replace("json_extract(json, '$.event') = ?",
                               '"json" LIKE ?')
        like_params = list(params)
        like_params[1] = '%"event": "tick_summary"%'
        like_plan = [r["detail"] for r in
                     store._conn.execute("EXPLAIN QUERY PLAN " + like_sql,
                                         like_params).fetchall()]
        assert not any("ledger_source_event_id" in d for d in like_plan), (
            "the control did not fire, so the two assertions above are not "
            "telling an indexed plan from an unindexed one")
        assert not any("<expr>=?" in d for d in like_plan), like_plan


def test_held_does_not_separate_a_rehydration_re_mint_and_prior_sighted_does():
    """**TWO AXES, AND READING ONE FOR THE OTHER IS THE MISTAKE TO CLOSE.**

    `held` says whether a live entity for the label was in the model when the
    key was minted. A row adopted by `_rehydrate_once` IS live, so `held` is
    TRUE for a re-mint over a rehydrated row and TRUE for a matcher refusal of
    a row this process watched itself -- it cannot tell them apart, and the
    first `tick_summary` after a restart is written minutes after the whole
    table was adopted on the first tick, so that is exactly the reading where
    it matters.

    This drives both arms and asserts the collapse directly: `held` equal on
    the two, `prior_sighted` different. Without the second assertion the first
    would look like a bug in the instrument rather than the reason there are
    two keys.
    """
    wall = 1_800_000_000.0
    seen = _dt.datetime.fromtimestamp(wall - 1.0, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    rehydrated = _rehydrating_stage(
        [_row("obj:shelf:25", "shelf", 10.0, 1.0, seen,
              head_yaw_deg=0.0, yaw_frame=IDENTITY_TF)],
        _pose(20.0), [_at_bearing("shelf", 30.0, 2.0)])
    (over_store,) = _re_mint_rows(rehydrated.store)

    watched = obj.ObjectModel()
    near, _ = _turned(0.0, 10.0)
    far, _ = _turned(0.0, 30.0)
    watched.sight([near], 0.0, (1920, 1080))
    watched.sight([far], 1.0, (1920, 1080))
    (over_watched,) = watched.re_mint_events

    assert over_store["held"] == over_watched["held"] is True, (
        "`held` is the live-vs-forgotten axis and reads the same on both, "
        "which is why it is not the rehydration axis")
    assert over_store["prior_sighted"] is False
    assert over_watched["prior_sighted"] is True
    # and the counters split the same way
    assert (rehydrated.model.re_mints,
            rehydrated.model.re_mints_rehydrated) == (1, 1)
    assert (watched.re_mints, watched.re_mints_rehydrated) == (1, 0)
