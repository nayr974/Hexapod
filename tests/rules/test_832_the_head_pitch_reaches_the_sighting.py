"""Brief 832: the head pitch reaches each sighting, so 830's place test
compares a thing's height in the body frame.

830c gave `ObjectModel.sight` a `head_pitch_deg` (degrees, positive DOWN, the
sense of `elevation_deg`) and compared a place's height only when both
sightings carry it; `ObjectsStage` passed none, so every place was azimuth
alone. The pitch was already in the pose the stage reads:
`PoseReader.frame_pose` returns a `FramePose` whose `pitch_deg` (contract 3.5,
positive UP) is the measured head's forward kinematics interpolated to the
same instant as its `yaw_deg` (or the sent pose's, marked, as the yaw is).
832 hands that pitch to the sighting, sign turned, from the same reading.

Through a real `ObjectsStage` over a real `PoseReader` over the brain's own
`state.body_pose` writer, at the live tolerances:
  * with the pitch in the pose, two same-name boxes 20 deg apart in body
    elevation at one azimuth are two rows;
  * one thing seen across a 15 deg nod is one row, its sighting carrying the
    nod;
  * a pose with no pitch falls back to azimuth alone.

Clocks are the stage's injected ones and advance by whole seconds; no test
orders anything by sleep or a wall deadline.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from perception import objects as obj
from tests.rules.test_830_a_thing_seen_again_in_its_place_is_the_row_it_was import (
    AZ,
    _box,
    _cy,
)
from tests.rules.test_perception_part_d import _Detector, _Faces, _slot

WALL = 1_800_000_000.0
TS = "2026-12-05T12:00:00.000Z"


class _Rig:
    """One perception process: a stage, a pose reader ticked ahead of it as
    `tick.py` orders them, and a head the test points.

    `head` is `[yaw_deg, pitch_deg]` in contract 3.5's sense (pitch positive
    UP), written by the brain's own `body_pose_row` as the MEASURED head (and
    as the sent pose beside it), so the reader takes the path the live box
    takes. Each `run` is one second later on both clocks."""

    def __init__(self, *, pose=None) -> None:
        from brain.body.telemetry import body_pose_row
        from perception.body_pose import PoseReader

        self.now = [0.0]
        self.head = [0.0, 0.0]
        seq = [0]

        def get(table, key):
            seq[0] += 1
            yaw, pitch = self.head
            return {"json": body_pose_row(
                yaw_deg=yaw, pitch_deg=pitch, moving=False, ts=TS,
                received_at=WALL + self.now[0], seq=seq[0],
                measured_yaw_deg=yaw, measured_pitch_deg=pitch,
                measured_ts=TS, measured_age_ms=0.0)}

        self.pose = (PoseReader(get, clock=lambda: WALL + self.now[0])
                     if pose is None else pose)
        self.faces = _Faces(np.zeros((1080, 1920, 3), dtype=np.uint8))
        self.detector = _Detector([])
        self.stage = obj.ObjectsStage(
            self.faces, detector=self.detector, store=None,
            clock=lambda: self.now[0], wall=lambda: WALL + self.now[0],
            pose=self.pose, build=False, rehydrate=False, entities=False)

    def run(self, boxes, *, pitch_up_deg: float | None = None) -> None:
        if pitch_up_deg is not None:
            self.head[1] = pitch_up_deg
        self.now[0] += 1.0
        self.detector.answer = list(boxes)
        self.faces.last.etag = f"frame-{self.now[0]}"
        if callable(getattr(self.pose, "poll", None)) or callable(self.pose):
            self.pose(_slot())
        self.stage(_slot())

    @property
    def things(self) -> list[obj.ObjectEntity]:
        return list(self.stage.model.entities.values())


def _admitted_at_level(rig: _Rig, *, pitch_up_deg: float) -> obj.ObjectEntity:
    """A bottle on the optical axis, seen twice (admitted), then a run that
    sees nothing so the next box is a new sighting after a gap."""
    rig.run([_box("bottle", 0.0, _cy(0.0))], pitch_up_deg=pitch_up_deg)
    rig.run([_box("bottle", 0.0, _cy(0.0))])
    (e,) = rig.things
    assert e.admitted, "the rig: the thing was admitted"
    rig.run([])
    return e


def test_the_rig_reads_a_measured_pose_through_the_stage():
    rig = _Rig()
    _admitted_at_level(rig, pitch_up_deg=-10.0)
    assert rig.stage.counters.poses_measured >= 3
    assert rig.stage.counters.poses_sent == 0


def test_with_pitch_in_the_pose_twenty_degrees_apart_in_height_is_two_rows():
    """The head pitched 10 deg down throughout; a second bottle at the same
    azimuth (2 deg over, past the tracking clause, inside the place) and 20
    deg lower in the body frame is a second thing, not the first one again."""
    rig = _Rig()
    e = _admitted_at_level(rig, pitch_up_deg=-10.0)
    rig.run([_box("bottle", AZ, _cy(20.0))])
    assert len(rig.things) == 2, sorted(t.key for t in rig.things)
    assert e.head_pitch_deg == 10.0, "the sighting carries the pose's pitch, +DOWN"
    assert e.last_seen == 2.0, "the first bottle was not seen again"
    (shelf,) = [t for t in rig.things if t.key != e.key]
    assert shelf.head_pitch_deg == 10.0


def test_one_thing_across_a_fifteen_degree_nod_is_one_row():
    """The head nods 15 deg down between sightings: the bottle, where it was,
    rises 15 deg in the picture. In the body frame it has not moved."""
    rig = _Rig()
    e = _admitted_at_level(rig, pitch_up_deg=0.0)
    assert e.head_pitch_deg == 0.0
    rig.run([_box("bottle", AZ, _cy(-15.0))], pitch_up_deg=-15.0)
    assert [t.key for t in rig.things] == [e.key], sorted(t.key for t in rig.things)
    assert rig.stage.model.re_mints == 0, rig.stage.model.re_mint_events
    assert e.last_seen == rig.now[0]
    assert e.head_pitch_deg == 15.0, "the sighting carries the nod, +DOWN"


class _NoPitchPose:
    """A pose reader whose pose has a yaw and NO pitch: `pitch_deg` None."""

    def frame_pose(self, when):
        return SimpleNamespace(yaw_deg=0.0, pitch_deg=None,
                               source="measured", age_s=0.0, seq=1)


def test_a_pose_with_no_pitch_falls_back_to_azimuth_alone():
    """No pitch: the camera elevation moves with every nod, so it is not
    compared, and a box 20 deg lower at one azimuth is the same thing."""
    rig = _Rig(pose=_NoPitchPose())
    e = _admitted_at_level(rig, pitch_up_deg=None)
    assert e.head_yaw_deg == 0.0, "the rig: the yaw arrived"
    assert e.head_pitch_deg is None
    rig.run([_box("bottle", AZ, _cy(20.0))])
    assert [t.key for t in rig.things] == [e.key], sorted(t.key for t in rig.things)
    assert e.head_pitch_deg is None
