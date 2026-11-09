"""Brief 414 (4): a re-leave writes nothing, and the stage's blind intervals are rows.

WHAT THE FOUR MOMENTS WERE (read-only, gx10-1's store, 2026-11-08). Every bulk
`object.leave` burst is a PERCEPTION RESTART: 00:18, 03:07, 04:00, 04:29, 05:13,
05:32, 06:35, 07:37, 12:00, 12:33 and 13:02Z each follow a `tick_started` by
seconds, ~1,000 rows apiece (`OBJECT_REHYDRATE_LIMIT`), the same keys every
time (`obj:shelf:1022693` at all four the brief names). 16:06Z is the 14:25
restart's, held until the head moved twice. `_rehydrate_once` adopts the newest
1,000 object rows, nearly all decayed to 0 by age, and the first two viewpoint
changes forget them in one tick -- each forget a fresh `object.leave` for a key
the previous process had already let go. Not a sweep and not a camera stall.

The blind gap (15:02 to 16:28Z): the detector RAN (~56 runs a minute,
`skipped_stale` normal) and returned ~1 box per 600 runs in the dark; no
admitted object was seen until ~15:5x and admissions resumed at 16:0x.

Offline: no TensorRT, no camera, no store socket.
"""

from __future__ import annotations

import datetime as _dt
import math

import numpy as np
from perception.ingest_head import FrameSlot
from perception.persistence import OBJECT_FORGET_TH
from perception.row_keys import OBJECT_LEAVE, STAGE_BLIND

from perception import detect_objects as do
from perception import objects as obj

WALL0 = 1_800_000_000.0


def _iso(wall: float) -> str:
    return _dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _det(label="shelf", cx=960.0, cy=400.0, size=120.0):
    return do.ObjectDetection(bbox=(cx - size, cy - size, cx + size, cy + size),
                              score=0.9, label=label, raw_label=label)


# =====================================================================
# 1. A RE-LEAVE WRITES NOTHING
# =====================================================================


def test_a_rehydrated_key_already_forgotten_is_forgotten_again_with_no_row():
    """The restart burst: 1,000 rows back at ~0, two viewpoints, 1,000 leaves.
    After 414: the entities still go, and no row is written for any of them."""
    model = obj.ObjectModel()
    for i in range(1000):
        model.adopt(f"obj:shelf:{i}", "shelf", 0.1 * (i % 30), 0.0,
                    now=0.0, age_s=86_400.0)
    model.tick(0.0)
    model.bump_viewpoint()
    model.bump_viewpoint()
    model.tick(1.0)

    assert model.entities == {}, "the forget itself is unchanged"
    assert [r for r in model.leaves if r["event"] == OBJECT_LEAVE] == [], (
        f"{len(model.leaves)} re-leave rows for keys already left")
    assert model.releaves_suppressed == 1000


def test_a_rehydrated_key_that_was_still_held_leaves_with_its_row():
    """The control: a row that came back ABOVE the forget line (seen a minute
    before the restart) and then decays away unseen is a first leave, and
    writes its row exactly as before."""
    model = obj.ObjectModel()
    model.adopt("obj:mug:7", "mug", 0.0, 0.9, now=0.0, age_s=60.0)
    assert model.entities["obj:mug:7"].persistence > OBJECT_FORGET_TH
    model.tick(0.0)
    model.bump_viewpoint()
    model.bump_viewpoint()
    model.tick(100_000.0)

    assert [r["key"] for r in model.leaves] == ["obj:mug:7"]
    assert model.releaves_suppressed == 0


def test_a_rehydrated_key_seen_again_then_lost_leaves_with_its_row():
    """Seen by THIS process, its next forget is news: one row."""
    model = obj.ObjectModel()
    model.adopt("obj:shelf:1", "shelf", 0.0, 0.0, now=0.0, age_s=86_400.0)
    model.tick(0.0)
    model.sight([_det(cx=960.0)], 0.5, (1920, 1080))
    assert model.entities["obj:shelf:1"].sightings == 1
    model.bump_viewpoint()
    model.bump_viewpoint()
    model.tick(100_000.0)
    assert [r["key"] for r in model.leaves] == ["obj:shelf:1"]


# =====================================================================
# 2. THE STAGE'S BLIND INTERVALS
# =====================================================================


class _Faces:
    def __init__(self):
        self._frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        self.n = 0
        self.last = type("L", (), {"fresh": True, "etag": "e0",
                                   "frame_wh": (1920, 1080)})()

    def next_frame(self):
        self.n += 1
        self.last.etag = f"e{self.n}"


class _Store:
    def __init__(self, state=None):
        self.state = dict(state or {})
        self.appends: list[dict] = []

    def set(self, table, key, value, *, writer):
        if table == "state":
            self.state[key] = value

    def get(self, table, key):
        return self.state.get(key) if table == "state" else None

    def query(self, table, where=None, order=None, limit=None):
        return []

    def append(self, value, *, writer):
        self.appends.append(value)


class _Detector:
    def __init__(self):
        self.answer: list = []

    def detect(self, _bgr):
        return list(self.answer)

    def describe(self):
        return {"model": "fake"}

    def close(self):
        pass


def _slot():
    return FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0,
                     dark_s=0.0, frozen_s=0.0, camera_ok=True)


class _Rig:
    def __init__(self, store, wall0=WALL0):
        self.mono = [0.0]
        self.wall = [wall0]
        self.faces = _Faces()
        self.det = _Detector()
        self.store = store
        self.stage = obj.ObjectsStage(self.faces, detector=self.det, store=store,
                                      clock=lambda: self.mono[0],
                                      wall=lambda: self.wall[0], build=False)

    def run(self, seconds, answer):
        self.det.answer = answer
        end = self.mono[0] + seconds
        while self.mono[0] < end:
            self.faces.next_frame()
            self.stage(_slot())
            self.mono[0] += 1.0
            self.wall[0] += 1.0

    def blind_rows(self):
        return [a for a in self.store.appends if a["event"] == STAGE_BLIND]


def test_a_long_gap_with_nothing_seen_is_one_stage_blind_row():
    rig = _Rig(_Store())
    rig.run(10, [_det()])                      # admitted and seen
    last_saw = rig.wall[0] - 1.0
    rig.run(400, [])                            # the dark: the detector runs, nothing
    back = rig.wall[0]
    rig.run(3, [_det()])

    rows = rig.blind_rows()
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["stage"] == "objects"
    assert row["start"] == _iso(last_saw)
    assert row["end"] == _iso(back)
    assert row["reason"] == "nothing_seen"
    assert math.isclose(row["s"], back - last_saw, abs_tol=0.11)
    assert rig.stage.counters.blind_rows == 1


def test_a_gap_under_the_floor_is_no_row():
    rig = _Rig(_Store())
    rig.run(10, [_det()])
    rig.run(obj.STAGE_BLIND_MIN_S - 100.0, [])
    rig.run(3, [_det()])
    assert rig.blind_rows() == []


def test_a_restart_is_one_interval_from_the_last_sighting_with_reason_restart():
    """The previous process's last sighting crosses the restart in a `state`
    row, so the interval that spans it starts where the stage last SAW
    something, and the downtime is charged to `restart`."""
    store = _Store()
    first = _Rig(store)
    first.run(10, [_det()])
    last_saw = first.wall[0] - 1.0
    first.stage.close()
    assert obj.BLIND_STATE_KEY in store.state

    second = _Rig(store, wall0=first.wall[0] + 900.0)   # fifteen minutes down
    second.run(5, [_det()])

    rows = second.blind_rows()
    assert len(rows) == 1, rows
    assert rows[0]["reason"] == "restart"
    assert rows[0]["start"] == _iso(last_saw)
    assert rows[0]["reasons_s"]["restart"] >= 900.0
