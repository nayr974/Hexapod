"""Brief 639b: the room's roster bearing is composed with where the head is.

639 found `perception/gaze.py` composing a face's bearing with the pose the
body was SENT; `perception/room.py` did the same for every roster entry's
`yaw_deg` (and every person row's `body_yaw_deg`): `head.yaw_deg - bearing`
with `head` from `PoseReader.latest`, the sent pose. With the head frozen the
sent pose and the head part company and the roster's angle for a person
standing still moves with the command. 639b takes the head from
`PoseReader.frame_pose` -- the measured pose, interpolated, the sent pose only
when no measurement is fresh -- and marks which on the row (`pose_source`).

Each test was run red on 4fc71a9b (639, before 639b).
"""

from __future__ import annotations

import math

import pytest
from perception.body_pose import PoseReader
from perception.gaze import GazeStage
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_W, focal_px
from perception.room import RoomStage
from perception.tick import LogLedger

from perception import body_pose as pbp
from tests.rules.test_639_gaze_works_from_where_the_head_is import (
    WALL0,
    Faces,
    GazeSink,
    Rows,
    _row,
    face_box,
)

#: The face's pixel: right of centre, so the camera bearing is positive.
FACE_X = 1200.0


def _bearing_deg() -> float:
    return math.degrees(math.atan((FACE_X - DECODED_W / 2.0) / focal_px(DECODED_W)))


class RoomStore:
    """`perception.room`'s store: `set` by table and key, `append` a ledger
    row (perception's own signature, `writer` keyword-only)."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict] = {}
        self.ledger: list[dict] = []

    def set(self, table: str, key: str, row: dict, *, writer: str) -> None:  # noqa: ARG002
        self.rows[(table, key)] = row

    def get(self, table: str, key: str):
        return self.rows.get((table, key))

    def append(self, row: dict, *, writer: str) -> None:  # noqa: ARG002
        self.ledger.append(row)


class Rig:
    """Perception's room and gaze stages over one `PoseReader`, fed rows."""

    def __init__(self, *, entities: bool = False) -> None:
        self.rows = Rows()
        self.wall = [WALL0]
        self.mono = [1000.0]
        self.seq = 0
        self.pose = PoseReader(self.rows.get, clock=lambda: self.wall[0])
        self.faces = Faces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.store = RoomStore()
        self.room = RoomStage(self.persons, faces=self.faces,
                              store=self.store if entities else LogLedger("test"),
                              wall=lambda: self.wall[0], pose=self.pose,
                              entities=entities)
        self.sink = GazeSink()
        self.gaze = GazeStage(self.persons, pose=self.pose, sink=self.sink,
                              clock=lambda: self.mono[0], wall=lambda: self.wall[0])

    def tick(self, n: int, *, sent: float, measured: float | None) -> None:
        for _ in range(n):
            self.wall[0] += 0.125
            self.mono[0] += 0.125
            self.seq += 1
            self.rows.row = _row(self.seq, self.wall[0], sent=(sent, 0.0),
                                 measured=None if measured is None else (measured, 0.0),
                                 age_ms=0.0)
            slot = FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                             camera_ok=True, dark_s=0.0, frozen_s=0.0,
                             frame_age_ms=0.0, frame_arrived_at=self.wall[0])
            self.pose(slot)
            self.faces.see([face_box(FACE_X, 540.0)])
            self.persons.assign_stage(None)
            self.persons.update_stage(None)
            self.gaze(slot)
            self.room(slot)

    def roster(self) -> dict:
        payload = self.room.last_payload
        assert payload is not None and payload["roster"], "no roster row"
        return payload["roster"][0]


def test_with_the_head_frozen_the_roster_bearing_is_from_where_the_head_is() -> None:
    """The head is frozen at -3 deg while the sent pose sits at +9 (inside
    629c's bound, so nothing is held): the roster angle for the face is the
    MEASURED head less the bearing, and it does not move as the sent pose
    moves. RED on 639: it was the sent pose less the bearing."""
    rig = Rig()
    rig.tick(16, sent=9.0, measured=-3.0)
    row = rig.roster()
    assert row["head_yaw_deg"] == pytest.approx(-3.0, abs=0.01)
    assert row["yaw_deg"] == pytest.approx(-3.0 - _bearing_deg(), abs=0.02)
    assert row["pose_source"] == pbp.SOURCE_MEASURED
    first = row["yaw_deg"]
    rig.tick(4, sent=-12.0, measured=-3.0)
    assert rig.roster()["yaw_deg"] == pytest.approx(first, abs=1e-9)


def test_no_fresh_measurement_gives_the_sent_pose_and_the_row_says_so() -> None:
    """No measurement on the rows (an older body, or a head it cannot read):
    the roster falls back to the sent pose, as before 639b, and marks it
    `sent`; the stage counts it. RED on 639: no marking."""
    rig = Rig()
    rig.tick(16, sent=7.0, measured=None)
    row = rig.roster()
    assert row["head_yaw_deg"] == pytest.approx(7.0, abs=0.01)
    assert row["pose_source"] == pbp.SOURCE_SENT
    counters = rig.room.describe()["counters"]
    assert counters["roster_poses_sent"] > 0 and counters["roster_poses_measured"] == 0


def test_the_roster_and_the_gaze_target_stay_one_angle_from_the_measured_head() -> None:
    """639 moved gaze to the measured head; the roster must move with it, or
    the two publishers of one geometry disagree by the sent-to-actual gap.
    RED on 639: they differ by 12 deg."""
    rig = Rig()
    rig.tick(16, sent=9.0, measured=-3.0)
    targets = [f["target"]["yaw_deg"] for f in rig.sink.frames if f.get("target")]
    assert targets
    assert rig.roster()["yaw_deg"] == pytest.approx(targets[-1], abs=0.01)


def test_the_person_row_is_composed_with_the_measured_head_too() -> None:
    """`entities`' person row carries `body_yaw_deg` and `head_yaw_deg`
    beside `yaw`; they come from the same pose as the roster. RED on 639."""
    rig = Rig(entities=True)
    rig.tick(16, sent=9.0, measured=-3.0)
    # a row is built only for a person with a name or a pid (`tr:` keys are
    # never persisted); this rig has no embedder, so the pid is given here
    for entity in rig.persons.people.entities.values():
        entity.pid = "p639b"
    rows = rig.room.entity_rows({}, mono=rig.mono[0], wall=rig.wall[0])
    with_yaw = [r for r in rows.values() if r.get("body_yaw_deg") is not None]
    assert with_yaw, "no person row was built"
    assert with_yaw[-1]["head_yaw_deg"] == pytest.approx(-3.0, abs=0.01)
    assert with_yaw[-1]["body_yaw_deg"] == pytest.approx(-3.0 - _bearing_deg(), abs=0.02)
