"""Brief 765: the crop collector 736 needs (`perception/thing_crops.py`).

Five behaviours, each through a real `ObjectsStage` with the part-D doubles
(no model, no camera) and a temporary root:

  one crop per fixture per window, however many frames pass;
  the other things in that frame are saved with it;
  the ring drops the oldest day, and is the collector's own;
  no write happens on the tick (the stage only queues);
  a crop's sidecar carries the fixture key.

Seen red on b5d157f49 (no `thing_crops`, no `crops` on the stage) and against
three mutations of the landed code, listed in the DONE note.
"""

from __future__ import annotations

import json
import os
import stat

import numpy as np
from perception.thing_crops import KEEP_DAYS, WINDOW_S, Thing, ThingCrops, fixture_key

from perception import objects as obj
from tests.rules.test_perception_part_d import _det, _Detector, _Faces, _slot, _Store

#: A wall clock derived from nothing but itself: a whole UTC day boundary is
#: found from it below, never typed as a date.
WALL0 = 1_800_000_000.0


class Rig:
    def __init__(self, root, answer, *, window_s: float = WINDOW_S) -> None:
        self.wall = [WALL0]
        self.mono = [0.0]
        self.seq = 0
        frame = np.full((1080, 1920, 3), 90, dtype=np.uint8)
        self.faces = _Faces(frame)
        self.crops = ThingCrops(root, window_s=window_s, start_worker=False)
        self.stage = obj.ObjectsStage(self.faces, detector=_Detector(answer), store=_Store(),
                                      clock=lambda: self.mono[0], wall=lambda: self.wall[0],
                                      build=False, crops=self.crops)

    def run(self, n: int, step_s: float = 1.0) -> None:
        for _ in range(n):
            self.wall[0] += step_s
            self.mono[0] += step_s
            self.seq += 1
            self.faces.last.etag = f"e{self.seq}"
            self.stage(_slot())


def _rows(root) -> list[dict]:
    out = []
    for day in sorted(os.listdir(root)):
        path = os.path.join(root, day, "crops.jsonl")
        if os.path.exists(path):
            out += [json.loads(line) for line in open(path) if line.strip()]
    return out


def test_one_crop_per_fixture_per_window_however_many_frames_pass(tmp_path):
    rig = Rig(tmp_path / "things", [_det("lamp", 700, 300)])
    rig.run(300)                 # five minutes at 1 fps: one window
    rig.crops.drain()
    lamps = [r for r in _rows(tmp_path / "things") if r["role"] == "fixture"]
    assert len(lamps) == 1, f"{len(lamps)} fixture crops in one window"
    rig.run(int(WINDOW_S))       # the next window opens once
    rig.crops.drain()
    lamps = [r for r in _rows(tmp_path / "things") if r["role"] == "fixture"]
    assert len(lamps) == 2


def test_the_other_things_in_that_frame_are_saved_with_it(tmp_path):
    rig = Rig(tmp_path / "things", [_det("lamp", 700, 300), _det("mug", 1300, 600)])
    rig.run(5)
    rig.crops.drain()
    rows = _rows(tmp_path / "things")
    frames = {r["frame_id"] for r in rows}
    assert len(frames) == 1, "the crops of one frame share its id"
    assert sorted(r["name"] for r in rows) == ["lamp", "mug"]
    for r in rows:
        assert os.path.exists(tmp_path / "things" / r["ts"][:10] / r["file"])


def test_a_crops_sidecar_carries_the_fixture_key(tmp_path):
    rig = Rig(tmp_path / "things", [_det("lamp", 700, 300)])
    rig.run(3)
    rig.crops.drain()
    (row,) = _rows(tmp_path / "things")
    assert row["fixture_key"] == fixture_key("lamp", None, row["camera_bearing_deg"])
    assert row["fixture_key"].startswith("lamp@cam")
    for k in ("thing_key", "name", "ts", "head_yaw_deg", "head_pitch_deg", "crop_w",
              "crop_h", "light"):
        assert k in row
    assert row["crop_w"] == 160 and row["crop_h"] == 160


def test_no_write_happens_on_the_tick(tmp_path):
    rig = Rig(tmp_path / "things", [_det("lamp", 700, 300)])
    rig.run(3)
    assert rig.crops.counters.queued == 1
    assert not (tmp_path / "things").exists(), "the tick wrote to the disk"
    rig.crops.drain()
    assert rig.crops.counters.written == 1


def test_a_tick_already_behind_skips_and_the_window_stays_open(tmp_path):
    crops = ThingCrops(tmp_path / "things", start_worker=False)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    lamp = [Thing("obj:lamp:1", "lamp", (10, 10, 50, 50), 3.0)]
    assert crops.offer(frame, lamp, wall=WALL0, spent_ms=crops.behind_ms + 1) == 0
    assert crops.counters.skipped_behind == 1
    assert crops.offer(frame, lamp, wall=WALL0 + 1, spent_ms=0.0) == 1


def test_the_ring_drops_the_oldest_day_and_the_root_is_private(tmp_path):
    root = tmp_path / "things"
    crops = ThingCrops(root, start_worker=False)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    midnight = (WALL0 // 86400 + 1) * 86400          # the next UTC day boundary
    walls = [midnight + d * 86400 + 60 for d in range(KEEP_DAYS + 1)]
    for n, wall in enumerate(walls):
        crops.offer(frame, [Thing(f"obj:lamp:{n}", "lamp", (10, 10, 50, 50), 3.0)],
                    wall=wall)
        crops.drain()
    days = sorted(os.listdir(root))
    assert len(days) == KEEP_DAYS
    first = _rows(root)[0]
    assert first["thing_key"] == "obj:lamp:1", "the oldest day was the one removed"
    assert crops.counters.days_removed == 1
    assert stat.S_IMODE(os.stat(root).st_mode) == 0o700
    assert all(stat.S_IMODE(os.stat(root / d).st_mode) == 0o700 for d in days)


def test_one_setting_ends_it(tmp_path, monkeypatch):
    from perception import thing_crops

    monkeypatch.setenv(thing_crops.ENABLE_ENV, "0")
    assert thing_crops.enabled_from_env() is False
    monkeypatch.delenv(thing_crops.ENABLE_ENV)
    assert thing_crops.enabled_from_env() is True, "it lands on"


def test_a_thing_whose_window_is_closed_still_comes_with_a_due_fixture(tmp_path):
    """The mug was cropped five minutes ago; the lamp falls due in a frame that
    holds both. The mug is saved with it as `other`, and its own window is not
    used up by that."""
    crops = ThingCrops(tmp_path / "things", start_worker=False)
    frame = np.zeros((300, 300, 3), dtype=np.uint8)
    mug = Thing("obj:mug:1", "mug", (150, 150, 200, 200), 20.0)
    lamp = Thing("obj:lamp:1", "lamp", (10, 10, 50, 50), -20.0)
    assert crops.offer(frame, [mug], wall=WALL0) == 1
    assert crops.offer(frame, [lamp, mug], wall=WALL0 + 300) == 2
    crops.drain()
    rows = _rows(tmp_path / "things")
    last = [r for r in rows if r["frame_id"] == rows[-1]["frame_id"]]
    assert sorted((r["name"], r["role"]) for r in last) == [("lamp", "fixture"),
                                                            ("mug", "other")]
    assert crops.offer(frame, [mug], wall=WALL0 + WINDOW_S) == 1, "the mug's window held"
