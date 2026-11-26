"""Brief 639c: an object's bearing is composed with where the head is.

639 moved gaze and 639b the roster to `PoseReader.frame_pose`; `objects.py`
kept its own `_head_pose` over `PoseReader.latest`, the pose the body was
SENT. With the head frozen, an object's `body_yaw_deg` (the `entities` row)
and `yaw_deg` (`room_now.objects[]`) moved with the command, not the head.
639c takes the head from `frame_pose` -- measured, else the sent pose -- and
marks which (`ObjectEntity.head_pose_source`, the objects row's
`pose_source`, `poses_measured` / `poses_sent`).

Each test was run red on 3b5255bc (639b, before 639c).
"""

from __future__ import annotations

import math

import pytest
from perception.body_pose import PoseReader
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_W, focal_px
from perception.room import RoomStage
from perception.tick import LogLedger

from perception import body_pose as pbp
from perception import objects as obj
from tests.rules.test_639_gaze_works_from_where_the_head_is import (
    WALL0,
    Faces,
    Rows,
    StoreDouble,
    _row,
    _wire,
)
from tests.rules.test_perception_part_d import _det, _Detector, _slot, _Store
from tests.rules.test_perception_part_d import _Faces as _ObjFaces

#: The lamp's pixel: right of centre, so the camera bearing is positive.
LAMP_X = 1400.0


def _bearing_deg() -> float:
    return math.degrees(math.atan((LAMP_X - DECODED_W / 2.0) / focal_px(DECODED_W)))


class Rig:
    def __init__(self) -> None:
        import numpy as np

        self.rows = Rows()
        self.wall = [WALL0]
        self.mono = [0.0]
        self.seq = 0
        self.pose = PoseReader(self.rows.get, clock=lambda: self.wall[0])
        self.faces = _ObjFaces(np.zeros((1080, 1920, 3), dtype=np.uint8))
        self.store = _Store()
        self.stage = obj.ObjectsStage(self.faces, detector=_Detector([_det("lamp", LAMP_X, 300)]),
                                      store=self.store, clock=lambda: self.mono[0],
                                      wall=lambda: self.wall[0], pose=self.pose,
                                      build=False)
        self.room = RoomStage(PersonsStage(Faces(), clock=lambda: self.mono[0]),
                              faces=Faces(), store=LogLedger("test"),
                              wall=lambda: self.wall[0], pose=self.pose,
                              objects=self.stage, entities=False)

    def run(self, n: int, *, sent: float, measured: float | None) -> None:
        for i in range(n):
            self.wall[0] += 1.0
            self.mono[0] += 1.0
            self.seq += 1
            self.rows.row = _row(self.seq, self.wall[0], sent=(sent, 0.0),
                                 measured=None if measured is None else (measured, 0.0),
                                 age_ms=0.0)
            self.pose.poll()
            self.faces.last.etag = f"e{self.seq}-{i}"
            self.stage(_slot())

    def row(self) -> dict:
        rows = [r for r in self.stage.entity_rows().values() if r.get("label") == "lamp"]
        assert rows, "the lamp was never admitted"
        return rows[0]

    def room_object(self) -> dict:
        out = [o for o in self.room._objects() if o["label"] == "lamp"]
        assert out, "no lamp in room_now.objects"
        return out[0]


def test_with_the_head_frozen_the_object_bearing_is_from_where_the_head_is() -> None:
    """The head is frozen at -3 deg while the sent pose sits at +9: the lamp's
    body-frame angle is the MEASURED head less its bearing, on the entities
    row and on room_now.objects. RED on 639b: it was the sent pose."""
    rig = Rig()
    rig.run(3, sent=9.0, measured=-3.0)
    row = rig.row()
    assert row["head_yaw_deg"] == pytest.approx(-3.0, abs=0.01)
    assert row["body_yaw_deg"] == pytest.approx(-3.0 - _bearing_deg(), abs=0.02)
    room = rig.room_object()
    assert room["yaw_deg"] == pytest.approx(row["body_yaw_deg"], abs=1e-9)
    assert room["pose_source"] == pbp.SOURCE_MEASURED
    assert rig.stage.counters.poses_measured > 0 and rig.stage.counters.poses_sent == 0


def test_no_fresh_measurement_gives_the_sent_pose_and_the_row_says_so() -> None:
    """No measurement on the rows: the sent pose, as before 639c, marked
    `sent` on room_now.objects and counted. RED on 639b: no marking."""
    rig = Rig()
    rig.run(3, sent=7.0, measured=None)
    assert rig.row()["head_yaw_deg"] == pytest.approx(7.0, abs=0.01)
    assert rig.room_object()["pose_source"] == pbp.SOURCE_SENT
    assert rig.stage.counters.poses_sent > 0 and rig.stage.counters.poses_measured == 0


def test_the_mark_follows_each_sighting() -> None:
    """The lamp is seen with the head measured, then the measurement stops:
    the next sighting is composed with the sent pose and the row says `sent`
    (the mark is the sighting's, not the first one's). RED on 639b."""
    rig = Rig()
    rig.run(3, sent=-3.0, measured=-3.0)
    assert rig.room_object()["pose_source"] == pbp.SOURCE_MEASURED
    rig.run(2, sent=5.0, measured=None)
    assert rig.room_object()["pose_source"] == pbp.SOURCE_SENT
    assert rig.row()["head_yaw_deg"] == pytest.approx(5.0, abs=0.01)


# ---------------------------------------------------------------------------
# The brain's two bearings from the pose frame: the DoA and the console look
# ---------------------------------------------------------------------------


def _frozen_pose_frame() -> dict:
    """A pose frame from a frozen head: sent +9, measured -3."""
    from body import frames as bframes

    return bframes.pose(9.0, 0.0, False, ts=_wire(WALL0),
                        measured=bframes.measured_pose(-3.0, 0.0, ts=_wire(WALL0),
                                                       age_ms=10.0))


def test_a_doa_is_placed_through_where_the_head_is() -> None:
    """A DoA is in the head frame; the orient reflex adds the head's yaw to
    make it a bearing. With the head frozen it is the MEASURED yaw the row
    records and the reflex is handed, marked `measured`; a frame with no
    measurement falls back to the sent yaw, marked `sent`. RED on 639b."""
    import asyncio

    from brain.body import BodyTelemetry

    from body import frames as bframes
    from tests.rules.telemetry_harness import dispatch

    store = StoreDouble()
    telemetry = BodyTelemetry(store, clock=lambda: WALL0)
    handed: list[float | None] = []
    telemetry.on_doa = lambda doa, conf, head, at: handed.append(head)
    for frame in (_frozen_pose_frame(), bframes.sensors(doa_deg=40.0, doa_confidence=0.9)):
        asyncio.run(dispatch(None, "reachy", frame, telemetry=telemetry))
    doa = [r["json"] for r in store.ledger if r["json"].get("doa_deg") is not None]
    assert doa[-1]["head_yaw_deg"] == -3.0 and doa[-1]["head_yaw_source"] == "measured"
    assert handed == [-3.0]
    for frame in (bframes.pose(7.0, 0.0, False, ts=_wire(WALL0)),
                  bframes.sensors(doa_deg=40.0, doa_confidence=0.9)):
        asyncio.run(dispatch(None, "reachy", frame, telemetry=telemetry))
    doa = [r["json"] for r in store.ledger if r["json"].get("doa_deg") is not None]
    assert doa[-1]["head_yaw_deg"] == 7.0 and doa[-1]["head_yaw_source"] == "sent"


def test_the_consoles_head_is_where_the_head_is() -> None:
    """The console's radar cone and its look (`head_yaw_now`, brief 378) read
    `state.body_pose`: the measured head, else the sent one, marked. RED on
    639b."""
    import asyncio

    from brain.body import BodyTelemetry
    from brain.console import perception_views as pv

    from tests.rules.telemetry_harness import dispatch

    store = StoreDouble()
    telemetry = BodyTelemetry(store, clock=lambda: WALL0)
    asyncio.run(dispatch(None, "reachy", _frozen_pose_frame(), telemetry=telemetry))
    assert pv.head_yaw_now(store, WALL0 + 0.1) == -3.0
    head = pv._head(store, WALL0 + 0.1)
    assert head["source"] == "measured" and head["yaw_deg"] == -3.0
