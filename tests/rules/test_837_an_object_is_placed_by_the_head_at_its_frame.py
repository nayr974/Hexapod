"""Brief 837: the objects stage reads the head at the FRAME's instant.

Before 837 `ObjectsStage` read the head pose at the tick's wall time, after
the detector had run, while the frame it detected on was captured earlier;
gaze already places its targets at `frame_instant` (the arrival less the Pi's
stated frame age). A head that moved during the detect put every box of that
frame at the wrong body bearing and elevation, and 830's place test then read
the same thing as another place.

837 reads yaw and pitch at the frame's own instant -- the same `frame_instant`
gaze uses, interpolated by `PoseReader.frame_pose` -- and puts the frame's
capture time (`frame_at`, with `frame_at_source`) beside the pose's age,
which is now against the frame, on the object row. With no pose fresh at that
instant the fallback is `frame_pose`'s own, as before.

Through a real `ObjectsStage` over a real `PoseReader` over the brain's own
`state.body_pose` writer. Every instant is an injected one; nothing orders by
sleep or a wall deadline.
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
from perception.ingest_head import FrameSlot
from perception.room import RoomStage, _iso

from perception import objects as obj
from perception import row_keys as pk
from tests.rules.test_830_a_thing_seen_again_in_its_place_is_the_row_it_was import (
    _box,
    _cy,
)
from tests.rules.test_perception_part_d import _Detector, _Faces

WALL = 1_800_000_000.0
TS = "2026-12-05T12:00:00.000Z"
#: The head before the frame (A) and after the detect (B), degrees +LEFT.
YAW_A, YAW_B = 0.0, 20.0
#: Pitch, contract 3.5 (+UP): level at the frame, 10 deg down by the tick.
PITCH_A, PITCH_B = 0.0, -10.0
#: The Pi's `X-Frame-Age-Ms` and the detect: the frame was taken 50 ms before
#: it arrived, and the tick reads the pose 250 ms after it arrived.
FRAME_AGE_MS = 50.0
DETECT_S = 0.25
#: The box: 10 deg right of the optical axis, on the horizon.
BOX_DEG = 10.0


class _Rig:
    """One stage, one pose reader, and a head the test moves between polls.

    `measure(at, yaw, pitch)` is one `state.body_pose` row the brain wrote,
    received at `at` with the head measured then (age 0), so the measured
    instant is `at` on gx10-1's clock -- the path the live box takes."""

    def __init__(self) -> None:
        from brain.body.telemetry import body_pose_row
        from perception.body_pose import PoseReader

        self.wall = [WALL]
        self.now = [0.0]
        self._row: dict = {}
        seq = [0]

        def get(table, key):
            return self._row

        def measure(at: float, yaw: float, pitch: float) -> None:
            seq[0] += 1
            self._row = {"json": body_pose_row(
                yaw_deg=yaw, pitch_deg=pitch, moving=True, ts=TS,
                received_at=at, seq=seq[0],
                measured_yaw_deg=yaw, measured_pitch_deg=pitch,
                measured_ts=TS, measured_age_ms=0.0)}
            self.pose.poll()

        self.measure = measure
        self.pose = PoseReader(get, clock=lambda: self.wall[0])
        self.faces = _Faces(np.zeros((1080, 1920, 3), dtype=np.uint8))
        self.detector = _Detector([])
        self.stage = obj.ObjectsStage(
            self.faces, detector=self.detector, store=None,
            clock=lambda: self.now[0], wall=lambda: self.wall[0],
            pose=self.pose, build=False, rehydrate=False, entities=False)

    def frame(self, captured: float, *, moved: bool = True,
              stamped: bool = True) -> FrameSlot:
        """One frame captured at `captured`: the head at A around it, at B by
        the time the detect is done. Returns the slot the stage is handed."""
        arrived = captured + FRAME_AGE_MS / 1000.0
        done = arrived + DETECT_S
        self.measure(captured - 0.02, YAW_A, PITCH_A)
        self.measure(captured + 0.02, YAW_A, PITCH_A)
        if moved:
            self.measure(done - 0.05, YAW_B, PITCH_B)
            self.measure(done, YAW_B, PITCH_B)
        self.wall[0] = done
        return FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0,
                         dark_s=0.0, frozen_s=0.0, camera_ok=True,
                         frame_age_ms=FRAME_AGE_MS if stamped else None,
                         frame_arrived_at=arrived if stamped else None)

    def run(self, slot: FrameSlot, boxes) -> None:
        self.now[0] += 1.0
        self.detector.answer = list(boxes)
        self.faces.last.etag = f"frame-{self.now[0]}"
        self.stage(slot)

    @property
    def things(self) -> list[obj.ObjectEntity]:
        return list(self.stage.model.entities.values())


def _seen_twice(rig: _Rig, **frame_kw) -> tuple[obj.ObjectEntity, float]:
    """A box seen on two frames, each captured with the head at A and
    detected after it reached B. Returns the thing and the last capture."""
    captured = WALL + 10.0
    rig.run(rig.frame(captured, **frame_kw), [_box("bottle", BOX_DEG, _cy(0.0))])
    captured += 1.0
    rig.run(rig.frame(captured, **frame_kw), [_box("bottle", BOX_DEG, _cy(0.0))])
    (e,) = rig.things
    assert e.admitted, "the rig: the thing was admitted"
    return e, captured


def _room_objects(stage: obj.ObjectsStage) -> list[dict]:
    """`RoomStage._objects`, the `room_now.objects[]` fold, over this stage."""
    room = SimpleNamespace(objects=stage, _thing_new=lambda e: False)
    return RoomStage._objects(room)


def test_a_frame_taken_at_yaw_a_and_detected_at_yaw_b_is_placed_by_a():
    """The head was at A when the frame was taken and at B when the detect
    finished: the box is placed through A, in yaw and in pitch."""
    rig = _Rig()
    e, _ = _seen_twice(rig)
    assert e.head_pose_source == "measured"
    assert e.head_yaw_deg == YAW_A, (
        f"placed through the head at the tick ({e.head_yaw_deg}), not the frame")
    assert e.head_pitch_deg == -PITCH_A, "the pitch is the frame's too, +DOWN"
    bearing_deg = math.degrees(e.bearing_rad)
    assert abs(bearing_deg - BOX_DEG) < 0.5, "the rig: the box is where it was put"
    (row,) = rig.stage.entity_rows().values()
    assert row["head_yaw_deg"] == YAW_A
    assert row["body_yaw_deg"] == round(YAW_A - bearing_deg, 2)
    (fold,) = _room_objects(rig.stage)
    assert fold["head_yaw_deg"] == YAW_A
    assert fold["yaw_deg"] == round(YAW_A - bearing_deg, 2)


def test_the_age_on_the_row_is_against_the_frame():
    """The pose used is 20 ms from the frame's capture (the nearer of the two
    measurements bracketing it), and the row says so beside the capture time;
    against the tick's wall time the newest measurement is 0 ms old."""
    rig = _Rig()
    e, captured = _seen_twice(rig)
    assert e.head_pose_age_s == 0.02, e.head_pose_age_s
    (row,) = rig.stage.entity_rows().values()
    assert row["pose_age_s"] == 0.02
    (fold,) = _room_objects(rig.stage)
    assert fold[pk.ROOM_OBJECT_FRAME_AT] == _iso(captured)
    assert fold[pk.ROOM_OBJECT_FRAME_AT_SOURCE] == "header"
    assert fold["pose_age_s"] == 0.02
    assert e.frame_at == captured


def test_with_no_pose_fresh_at_the_frame_it_falls_back_as_before():
    """Every measurement is far from the frame's instant (the frame is old):
    the measured head is not fresh there, so `frame_pose` falls back to the
    newest SENT pose, marked and counted -- the fallback the stage had."""
    rig = _Rig()
    captured = WALL + 10.0
    slot = rig.frame(captured)
    # The same frame handed to the tick a second later: arrival and the Pi's
    # age put it 1 s before any measurement near the tick.
    old = FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0,
                    dark_s=0.0, frozen_s=0.0, camera_ok=True,
                    frame_age_ms=1000.0 + FRAME_AGE_MS,
                    frame_arrived_at=slot.frame_arrived_at)
    rig._row = {}
    rig.pose._ring.clear()
    rig.measure(rig.wall[0] - 0.05, YAW_B, PITCH_B)
    rig.measure(rig.wall[0], YAW_B, PITCH_B)
    rig.run(old, [_box("bottle", BOX_DEG, _cy(0.0))])
    (e,) = rig.things
    assert e.head_pose_source == "sent", e.head_pose_source
    assert rig.stage.counters.poses_sent == 1
    assert e.head_yaw_deg == YAW_B, "the sent pose, as the fallback always was"


def test_a_frame_with_no_stamps_is_read_at_the_tick_as_before():
    """No arrival and no Pi age on the slot (an old ingest, a test slot): the
    instant is the tick's wall time, gaze's own rule, marked `arrival`."""
    rig = _Rig()
    e, _ = _seen_twice(rig, stamped=False)
    assert e.head_yaw_deg == YAW_B
    (fold,) = _room_objects(rig.stage)
    assert fold[pk.ROOM_OBJECT_FRAME_AT] == _iso(rig.wall[0])
    assert fold[pk.ROOM_OBJECT_FRAME_AT_SOURCE] == "arrival"


def test_the_frame_keys_are_registered_on_both_sides():
    from brain import row_keys as bk

    for name in ("ROOM_OBJECT_FRAME_AT", "ROOM_OBJECT_FRAME_AT_SOURCE"):
        assert getattr(bk, name) == getattr(pk, name)
        assert getattr(pk, name) in pk.ROOM_OBJECTS_WRITES
        assert getattr(bk, name) in bk.ROOM_OBJECTS_WRITES


def test_gaze_and_objects_take_one_frame_instant():
    """One rule for "when was this frame": gaze's method is the module's."""
    from perception import gaze

    slot = SimpleNamespace(frame_arrived_at=WALL, frame_age_ms=80.0)
    assert gaze.frame_instant(slot, wall=lambda: 0.0) == (
        WALL - 0.08, gaze.FRAME_TS_HEADER)
    bare = SimpleNamespace()
    assert gaze.frame_instant(bare, wall=lambda: WALL) == (
        WALL, gaze.FRAME_TS_ARRIVAL)
