"""Brief 830: a thing seen again in its place is the row it was.

Live (gx10-1, `mode=ro`): 376,881 object rows, ~4.6k minted a day and 10-14k a
day since 12-02, 1,923 ever seen after their first day; for the five largest
labels a few hundred rows a day each, in 9 to 29 ten-degree place bins. The
`object.re_mint` rows joined to the rows they became (12-04 13:56Z to 12-05
23:13Z) say why: 2,021 of the five labels' 3,048 new rows were minted while a
thing of the name was HELD, last seen under 10 s before, refused as `far` by
the 1.236 deg tracking clause (1,416 within 5 deg); most of the rest came back
after the thing was let go, which nothing re-finds. A restart (the newest
1,000 rows read back) was the smallest arm.

On a real `ObjectModel` / `ObjectsStage` at the live tolerances:
  * the same name in the same place bin seen on two days is one row, after
    the thing was let go and across a model reload from the store;
  * a held thing a few degrees off after a gap is that thing;
and what still says otherwise:
  * a second thing of the name in another place is a second row;
  * two of the name in one frame in one place are two rows;
  * a moved thing is 702's rule: a new key at the new place, and the old
    place's thing is still its own row when it is back.

Clocks are the model's and the stage's injected ones; the second day is a
day of seconds after the first, never a date.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from brain.store import Store
from perception.detect_objects import ObjectDetection

from perception import objects as obj
from tests.rules.test_perception_part_d import _Detector, _Faces, _slot

WH = (1920, 1080)
F = (WH[0] / 2) / math.tan(math.radians(49.0))   # 834.52 px, `pixel_scale`
DAY = 86_400.0
WALL = 1_800_000_000.0
#: Three degrees: past the 1.236 deg tracking clause, inside the place bin.
OFF = 3.0
#: A 60 px box (~4 deg): its IoU with itself 3 deg over is under 0.25, so the
#: box clause cannot carry it either.
HALF = 30.0


def _cx(bearing_deg: float) -> float:
    return WH[0] / 2 + F * math.tan(math.radians(bearing_deg))


def _box(label: str, bearing_deg: float, cy: float = 400.0) -> ObjectDetection:
    cx = _cx(bearing_deg)
    return ObjectDetection(bbox=(cx - HALF, cy - HALF, cx + HALF, cy + HALF),
                           score=0.9, label=label, raw_label=label)


def _model() -> obj.ObjectModel:
    m = obj.ObjectModel()
    m.wall = lambda: WALL
    return m


def _admit(m: obj.ObjectModel, label: str, bearing_deg: float, t0: float,
           head: float = 0.0) -> obj.ObjectEntity:
    for i in range(2):
        m.sight([_box(label, bearing_deg)], t0 + i, WH, head_yaw_deg=head)
    (e,) = [e for e in m.entities.values() if e.last_seen == t0 + 1]
    assert e.admitted
    return e


def _let_go(m: obj.ObjectModel, key: str, t: float) -> float:
    """Unseen for minutes and the head moved twice: rules 1's forget."""
    m.tick(t)
    m.sight([], t, WH, head_yaw_deg=0.0)
    m.tick(t + 300.0)
    m.bump_viewpoint()
    m.bump_viewpoint()
    m.tick(t + 301.0)
    assert key not in m.entities, "the rig: the thing was let go"
    return t + 301.0


def test_the_offset_is_past_the_tracking_clause_and_inside_the_place():
    assert obj.OBJECT_MATCH_BEARING_DEG < OFF <= obj.PLACE_DEG
    a, b = _box("glasses", 0.0).bbox, _box("glasses", OFF).bbox
    assert obj.iou(a, b) < obj.OBJECT_MATCH_IOU


def test_a_thing_let_go_and_seen_in_its_place_the_next_day_is_the_row_it_was():
    m = _model()
    e = _admit(m, "glasses", 0.0, 0.0)
    _let_go(m, e.key, 2.0)
    # The next day the head is turned 20 deg left; the thing is 3 deg from
    # where it was, in the body frame.
    day2 = DAY
    m.tick(day2)
    m.sight([_box("glasses", 20.0 - OFF)], day2, WH, head_yaw_deg=20.0)
    assert list(m.entities) == [e.key], sorted(m.entities)
    assert m.re_mints == 0, m.re_mint_events
    assert e.names["glasses"] == 3 and e.last_seen == day2
    assert not e.thing_new, "a thing back in its place is not a new thing"
    m.sight([_box("glasses", 20.0 - OFF)], day2 + 1, WH, head_yaw_deg=20.0)
    assert e.admitted and m.enters[-1]["key"] == e.key


def test_a_held_thing_a_few_degrees_off_after_a_gap_is_that_thing():
    """The live arm: held, last seen seconds ago, refused as `far`."""
    m = _model()
    e = _admit(m, "bottle", 0.0, 0.0)
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("bottle", OFF)], 3.0, WH, head_yaw_deg=0.0)
    assert list(m.entities) == [e.key], sorted(m.entities)
    assert m.re_mints == 0, m.re_mint_events
    assert e.last_seen == 3.0


class _AsPerception:
    """A real `Store` held the way perception holds it (284's wrapper, with
    the read the rehydration makes)."""

    def __init__(self, store: Store) -> None:
        self._store = store

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self._store.set(table, key, value, writer=writer)

    def append(self, value: dict, *, writer: str) -> None:
        pass

    def query(self, table, where=None, order=None, limit=None):
        return self._store.query(table, where, order, limit)

    def get(self, table, key):
        return self._store.get(table, key)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "objects-830.db") as made:
        yield made


def _process(store: Store, wall: float, bearing_deg: float) -> obj.ObjectsStage:
    """One perception process: a fresh model read back from the store, the
    thing seen on two runs (an object is admitted on its second)."""
    faces = _Faces(np.zeros((1080, 1920, 3), dtype=np.uint8))
    now = [0.0]
    stage = obj.ObjectsStage(
        faces, detector=_Detector([_box("glasses", bearing_deg)]),
        store=_AsPerception(store), clock=lambda: now[0], wall=lambda: wall + now[0],
        build=False, rehydrate=True)
    stage(_slot())
    now[0] += 1.0
    faces.last.etag = "second"
    stage(_slot())
    return stage


def _object_rows(store: Store) -> list[dict]:
    return store.query("entities", {"kind": "object"}, None, None)


def test_the_same_place_on_two_days_across_a_reload_is_one_row(store):
    first = _process(store, WALL, 0.0)
    (row,) = _object_rows(store)
    second = _process(store, WALL + DAY, OFF)
    assert second.counters.rehydrated == 1, "the rig: the reload read the row"
    rows = _object_rows(store)
    assert [r["key"] for r in rows] == [row["key"]], rows
    assert second.model.re_mints == 0, second.model.re_mint_events
    # The one row says it was seen on the second day.
    assert obj._epoch(rows[0]["last_seen"]) >= WALL + DAY - 0.01
    assert first.model.entities[row["key"]].sightings == 2
    assert second.model.entities[row["key"]].sightings == 2


def test_a_second_thing_of_the_name_in_another_place_is_a_second_row():
    m = _model()
    e = _admit(m, "glasses", 0.0, 0.0)
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("glasses", 20.0)], 3.0, WH, head_yaw_deg=0.0)
    assert len(m.entities) == 2 and e.last_seen == 1.0
    assert m.re_mint_events[0]["refusal"] == "far"


def test_two_of_the_name_in_one_frame_in_one_place_are_two_rows():
    m = _model()
    _admit(m, "bottle", 0.0, 0.0)
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("bottle", OFF), _box("bottle", -OFF)], 3.0, WH, head_yaw_deg=0.0)
    assert len(m.entities) == 2, sorted(m.entities)


def test_a_moved_thing_is_a_new_key_and_its_old_place_keeps_its_row():
    m = _model()
    a = _admit(m, "keyboard", 0.0, 0.0)
    t = _let_go(m, a.key, 2.0)
    # Moved 25 deg: 702's rule, a new key at a place where none was known.
    m.sight([_box("keyboard", 25.0)], t + 1, WH, head_yaw_deg=0.0)
    (moved,) = [e for e in m.entities.values() if e.key != a.key]
    assert moved.thing_new and m.re_mints == 1
    # Back where it was, the next day: the old row, not a third.
    m.sight([], t + 2, WH, head_yaw_deg=0.0)
    m.sight([_box("keyboard", OFF)], t + DAY, WH, head_yaw_deg=0.0)
    assert set(m.entities) == {a.key, moved.key}, sorted(m.entities)
    assert m.re_mints == 1


# ------------------------------------------- 830b: the place has a height


def _cy(elevation_deg: float) -> float:
    """The row of a box centre `elevation_deg` below the optical axis."""
    return WH[1] / 2 + F * math.tan(math.radians(elevation_deg))


#: Two degrees of azimuth: past the 1.236 deg tracking clause (so the place
#: question is the one asked) and inside `PLACE_DEG`.
AZ = 2.0


def test_one_bearing_twenty_degrees_apart_in_height_is_two_rows():
    """A thing on the shelf and a thing on the floor at one bearing, both
    sightings carrying the head pitch (830c: height is compared only then)."""
    m = _model()
    for i in range(2):
        m.sight([_box("bottle", 0.0, _cy(0.0))], float(i), WH, head_yaw_deg=0.0,
                head_pitch_deg=0.0)
    (e,) = list(m.entities.values())
    m.sight([], 2.0, WH, head_yaw_deg=0.0, head_pitch_deg=0.0)
    m.sight([_box("bottle", AZ, _cy(20.0))], 3.0, WH, head_yaw_deg=0.0,
            head_pitch_deg=0.0)
    assert len(m.entities) == 2, sorted(m.entities)
    assert e.last_seen == 1.0


def test_one_bearing_three_degrees_apart_in_height_after_a_gap_is_one_row():
    m = _model()
    for i in range(2):
        m.sight([_box("bottle", 0.0, _cy(0.0))], float(i), WH, head_yaw_deg=0.0)
    (e,) = list(m.entities.values())
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("bottle", AZ, _cy(3.0))], 3.0, WH, head_yaw_deg=0.0)
    assert list(m.entities) == [e.key], sorted(m.entities)
    assert e.last_seen == 3.0


def test_a_nod_with_no_pitch_in_the_pose_is_still_one_row():
    """830c: the head pitches 15 deg between two sightings and the pose says
    no pitch, so the box's camera elevation moves 15 deg with the thing still
    where it was. Height is not compared: one row."""
    m = _model()
    for i in range(2):
        m.sight([_box("bottle", 0.0, _cy(0.0))], float(i), WH, head_yaw_deg=0.0)
    (e,) = list(m.entities.values())
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("bottle", AZ, _cy(-15.0))], 3.0, WH, head_yaw_deg=0.0)
    assert list(m.entities) == [e.key], sorted(m.entities)
    assert m.re_mints == 0, m.re_mint_events


def test_a_nod_the_pose_reports_is_removed_from_the_height():
    """With the pitch on both sightings, a 15 deg nod that moves the box up
    15 deg in the camera leaves the thing where it was in the body frame."""
    m = _model()
    for i in range(2):
        m.sight([_box("bottle", 0.0, _cy(0.0))], float(i), WH, head_yaw_deg=0.0,
                head_pitch_deg=0.0)
    (e,) = list(m.entities.values())
    m.sight([], 2.0, WH, head_yaw_deg=0.0, head_pitch_deg=0.0)
    m.sight([_box("bottle", AZ, _cy(-15.0))], 3.0, WH, head_yaw_deg=0.0,
            head_pitch_deg=15.0)
    assert list(m.entities) == [e.key], sorted(m.entities)
