"""Brief 639: gaze works from where the head is.

THE FAULT (incident 2026-11-25 18:38Z). `perception/gaze.py` built a face's
direction from the head pose the body was COMMANDED to: target = sent pose +
the bearing the camera sees. The camera sees from where the head IS. When the
head does not follow (a pose the daemon's IK refuses, a stalled motor) the
gap between the two is added into the target on every frame, the body drives
the sent pose to the new target, the gap grows, and the target winds to the
limits: yaw walked from -24 to 91.7 deg on 11-25 and the body followed it.

THE FIX. The `pose` frame carries the MEASURED head pose
(`get_current_head_pose()`, the daemon's forward kinematics of the joints)
beside the pose sent, with its time; perception interpolates the measurement
to the camera frame's instant and builds the direction from it; only with no
fresh measurement does it fall back to the sent pose, and it marks that
target so; when sent and measured diverge past 629c's frozen-head bound gaze
holds its last good target and resumes when they agree.

THE RIG (`Loop`). Everything in the loop is the real code: the body's
`MovementManager` with its send limiter, `PoseReporter` building `pose`
frames, the brain's `v2.parse` and `BodyTelemetry` (through the real
`dispatch`) writing `state.body_pose`, perception's `PoseReader`,
`PersonsStage` and `GazeStage`, and the body's `frames.apply` and
`GazeConsumer` taking the target back into the manager. The DAEMON stands in
as the Pi's does: it acknowledges every `set_target`, moves the head to a
pose only when the IK solves it (the real `reachy_mini_rust_kinematics` when
`HEXAPOD_639_KINEMATICS` names the Pi's `kinematics_data.json` and the
library imports; otherwise `motion/workspace.py`, the table 629c measured
with that IK), keeps its last joints when it refuses or is stalled, and
reports the head it holds through `get_current_head_pose()`. The camera draws
the face where it is seen from the MEASURED head.

Each test was run red on origin/main at the brief's base (body 0.8.25).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import math
import os

import numpy as np
import pytest
from body.motion import limiter as body_limiter
from body.motion import workspace as ws
from body.motion.gaze import GazeConsumer
from body.motion.manager import HEAD_PITCH_OFFSET_RAD, MovementManager
from body.motion.pose_out import PoseReporter
from brain.body import BodyTelemetry, v2
from brain.body.telemetry import body_pose_row
from perception.body_pose import PoseReader
from perception.detect_faces import Detection, Pose
from perception.faces_stage import Face, FrameFaces
from perception.gaze import GazeStage
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_H, DECODED_W, focal_px

from body import frames as bframes
from perception import body_pose as pbp
from tests.rules.telemetry_harness import dispatch

TICK_S = 1.0 / 47.0
#: Perception's tick, in body ticks (about 7.8 Hz, the live tick rate).
PERCEPTION_EVERY = 6
#: 629c's head-yaw speed bound (the head-speed budget's cap), rad/s.
YAW_SPEED_BOUND = body_limiter.HeadSpeedBudget().caps[body_limiter.CH_HEAD_YAW]

#: The rig's wall clock: a day before now, so no date is typed and every
#: stamp the consumer reads is in one domain (`test_perception_gaze.py`'s
#: `WALL_AGO_S`, for the same reason).
WALL0 = dt.datetime.now(dt.UTC).timestamp() - 86_400.0


def _wire(at: float) -> str:
    return bframes.iso_ms(dt.datetime.fromtimestamp(at, dt.UTC))


# ---------------------------------------------------------------------------
# The daemon: the real IK (or 629c's table of it), and a head that can stall
# ---------------------------------------------------------------------------


def matrix_angles(m) -> tuple[float, float, float]:
    """(roll, pitch, yaw) of a head 4x4 as `create_head_pose` builds it
    (extrinsic xyz: Rz @ Ry @ Rx). Pitch is the PHYSICAL pitch, the offset
    included."""
    yaw = math.atan2(float(m[1][0]), float(m[0][0]))
    pitch = -math.asin(max(-1.0, min(1.0, float(m[2][0]))))
    roll = math.atan2(float(m[2][1]), float(m[2][2]))
    return roll, pitch, yaw


def _real_ik():
    """The Pi's own IK, when this box has it. None otherwise."""
    path = os.environ.get("HEXAPOD_639_KINEMATICS")
    if not path:
        return None
    try:
        from reachy_mini_rust_kinematics import ReachyMiniRustKinematics
    except ImportError:
        return None
    with open(path, "rb") as fh:
        data = json.loads(fh.read())
    kin = ReachyMiniRustKinematics(data["motor_arm_length"], data["rod_length"])
    for m in data["motors"]:
        kin.add_branch(m["branch_position"],
                       np.linalg.inv(m["T_motor_world"]).tolist(),
                       1 if m["solution"] else -1)
    zoff = float(data["head_z_offset"])

    def solves(head, body_yaw: float) -> bool:
        pose = [[float(v) for v in row] for row in head]
        pose[2][3] += zoff
        joints = kin.inverse_kinematics_safe(
            pose, body_yaw=float(body_yaw), max_relative_yaw=math.radians(65.0),
            max_body_yaw=math.radians(160.0))
        return not np.any(np.isnan(np.array(joints, dtype=float)))

    return solves


def _table_ik(head, body_yaw: float) -> bool:
    """629c's workspace table, generated from the same IK."""
    roll, pitch, yaw = matrix_angles(head)
    tx, ty, tz = (float(head[i][3]) for i in range(3))
    rel = yaw - float(body_yaw)
    return (abs(tx) <= ws.TXY_BOUND_M + 1e-9 and abs(ty) <= ws.TXY_BOUND_M + 1e-9
            and abs(rel) <= ws.MAX_RELATIVE_YAW_RAD + 1e-9
            and ws.reachable(tz, roll, pitch, rel))


IK = _real_ik() or _table_ik
IK_NAME = "reachy_mini_rust_kinematics" if IK is not _table_ik else "workspace table"


class Daemon:
    """Acknowledges every send; moves the head only to a pose the IK solves
    and only while not stalled; reports the head it holds."""

    def __init__(self) -> None:
        self.stalled = False
        self.reading = True
        self.measured = None
        self.refused = 0

    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:  # noqa: ARG002
        if self.stalled or not IK(head, float(body_yaw or 0.0)):
            self.refused += 1
            return
        self.measured = [[float(v) for v in row] for row in head]

    def get_current_head_pose(self):
        if not self.reading:
            raise RuntimeError("the head pose is not readable")
        assert self.measured is not None, "No head pose received yet."
        return [list(row) for row in self.measured]

    def head_deg(self) -> tuple[float, float]:
        """Where the head IS, in contract degrees (yaw left, pitch up)."""
        if self.measured is None:
            return 0.0, -math.degrees(HEAD_PITCH_OFFSET_RAD)
        _roll, pitch, yaw = matrix_angles(self.measured)
        return math.degrees(yaw), -math.degrees(pitch)


# ---------------------------------------------------------------------------
# The loop: body -> brain -> perception -> body, all real
# ---------------------------------------------------------------------------


class StoreDouble:
    """`state` set/get and a `ledger` append, the production signatures."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict] = {}
        self.ledger: list[dict] = []

    def set(self, table: str, key: str, row: dict, *, writer: str) -> None:  # noqa: ARG002
        self.rows[(table, key)] = row

    def get(self, table: str, key: str):
        return self.rows.get((table, key))

    def append(self, table: str, row: dict, *, writer: str) -> None:  # noqa: ARG002
        self.ledger.append(row)


class Faces:
    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(DECODED_W, DECODED_H))


def face_box(cx: float, cy: float, s: float = 180.0) -> Face:
    det = Detection(
        bbox=(cx - s / 2.0, cy - s / 2.0, cx + s / 2.0, cy + s / 2.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=None, match=None)


class GazeSink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def send(self, frame: dict) -> bool:
        self.frames.append(frame)
        return True


class Loop:
    def __init__(self, daemon: Daemon | None = None) -> None:
        self.daemon = daemon or Daemon()
        self.t = 0.0
        self.wall = WALL0
        self.mono = 1000.0
        self.k = 0
        # the body
        self.state = bframes.BodyState()
        self.consumer = GazeConsumer(self.state)
        self.mgr = MovementManager(self.daemon, camera_worker=self.consumer)
        self.consumer.bind_head_yaw(self.mgr.get_commanded_head_yaw)
        self.pose_frames: list[dict] = []
        #: Where the head was when each pose frame was built.
        self.pose_heads: list[tuple[float, float]] = []
        self.reporter = PoseReporter(self.mgr, self._pose_out, bframes.pose, None,
                                     now_iso=lambda: _wire(self.wall))
        # the brain
        self.store = StoreDouble()
        self.telemetry = BodyTelemetry(self.store, clock=lambda: self.wall)
        # perception
        self.faces = Faces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono)
        self.pose = PoseReader(self.store.get, clock=lambda: self.wall)
        self.sink = GazeSink()
        self.stage = GazeStage(self.persons, pose=self.pose, sink=self.sink,
                               clock=lambda: self.mono, wall=lambda: self.wall)
        #: Where the face is, contract degrees (yaw left, pitch up); None: no one.
        self.face: tuple[float, float] | None = None
        #: Every target perception sent: (t, yaw_deg, pitch_deg).
        self.targets: list[tuple[float, float, float]] = []
        #: Every tick: (t, sent head yaw rad, measured head yaw deg).
        self.trace: list[tuple[float, float, float]] = []

    def _pose_out(self, frame: dict) -> bool:
        self.pose_frames.append(frame)
        self.pose_heads.append(self.daemon.head_deg())
        asyncio.run(dispatch(None, "reachy", frame, telemetry=self.telemetry))
        return True

    def _camera(self) -> list[Face]:
        if self.face is None:
            return []
        f = focal_px(DECODED_W)
        head_yaw, head_pitch = self.daemon.head_deg()
        cx = DECODED_W / 2.0 + f * math.tan(math.radians(head_yaw - self.face[0]))
        cy = DECODED_H / 2.0 + f * math.tan(math.radians(head_pitch - self.face[1]))
        if not (100.0 < cx < DECODED_W - 100.0 and 100.0 < cy < DECODED_H - 100.0):
            return []
        return [face_box(cx, cy)]

    def step(self) -> None:
        mgr = self.mgr
        mgr._tick(self.t, TICK_S)
        pending, mgr._pending_pose = mgr._pending_pose, None
        if pending is not None:
            mgr._send_pose(*pending)
        self.reporter.poll(self.mono)
        if self.k % PERCEPTION_EVERY == 0:
            slot = FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                             camera_ok=True, dark_s=0.0, frozen_s=0.0,
                             frame_age_ms=0.0, frame_arrived_at=self.wall)
            self.pose(slot)
            self.faces.see(self._camera())
            self.persons.assign_stage(None)
            self.persons.update_stage(None)
            self.stage(slot)
            for frame in self.sink.frames:
                assert bframes.apply(self.state, frame) is True
                self.consumer.note_frame(frame)
                if frame.get("target"):
                    self.targets.append((self.t, frame["target"]["yaw_deg"],
                                         frame["target"]["pitch_deg"]))
            self.sink.frames.clear()
        self.consumer.tick(_wire(self.wall))
        self.trace.append((self.t, mgr._sent[body_limiter.CH_HEAD_YAW],
                           self.daemon.head_deg()[0]))
        self.k += 1
        self.t += TICK_S
        self.wall += TICK_S
        self.mono += TICK_S

    def run(self, seconds: float) -> None:
        end = self.t + seconds
        while self.t < end - 1e-9:
            self.step()

    def targets_since(self, t0: float) -> list[tuple[float, float, float]]:
        return [x for x in self.targets if x[0] >= t0]


def _frozen_with_a_face_in_view(seconds: float = 8.0) -> tuple[Loop, float]:
    """The 11-25 shape: the head follows a face, the head freezes (the daemon
    keeps its joints and acknowledges every send), the person steps 20 deg to
    the side and stays. Returns the loop and when the person stepped."""
    loop = Loop()
    loop.face = (0.0, 0.0)
    loop.run(3.0)
    assert loop.daemon.measured is not None and loop.targets, "the rig never tracked"
    loop.daemon.stalled = True
    loop.face = (-20.0, 0.0)
    stepped = loop.t
    loop.run(seconds)
    return loop, stepped


# ---------------------------------------------------------------------------
# 1. The 11-25 walk, reproduced: the head frozen, the face fixed in view
# ---------------------------------------------------------------------------


def test_a_frozen_head_with_a_face_fixed_in_view_does_not_walk_the_target() -> None:
    """RED on 0.8.25 (the walk): the target winds from -20 deg toward the
    limits, a few degrees a frame, while the camera sees the face at one
    fixed pixel. GREEN: the target stays where the face is."""
    loop, stepped = _frozen_with_a_face_in_view()
    head = loop.daemon.head_deg()
    assert abs(head[0]) < 1.0, f"the stand-in head moved while stalled: {head}"
    after = loop.targets_since(stepped + 0.5)
    assert len(after) > 20
    yaws = [y for _, y, _ in after]
    assert max(yaws) - min(yaws) < 0.5, (
        f"the target walked {min(yaws):.1f}..{max(yaws):.1f} deg with the head "
        f"frozen at {head[0]:.1f} and the face fixed ({IK_NAME})")
    assert yaws[-1] == pytest.approx(-20.0, abs=0.5)


def test_with_the_head_frozen_gaze_holds_and_says_so() -> None:
    """Sent and measured part past 629c's bound for its hold time: the stage
    is HOLDING its last good target and counts the held frames. RED on
    0.8.25: there is nothing to hold with."""
    loop, _ = _frozen_with_a_face_in_view()
    counters = loop.stage.describe()["counters"]
    assert loop.pose.follow.held is True
    assert counters["targets_held"] > 0
    assert loop.stage.describe()["pose_source"]["held"] is True


# ---------------------------------------------------------------------------
# 2. A head that follows tracks as before
# ---------------------------------------------------------------------------


def test_a_following_head_tracks_the_face_from_the_measured_pose() -> None:
    """The person steps 20 deg to the side and the head follows: the head
    arrives where the body's 0.95 margin puts it, every target is where the
    face is, and every one was built from the MEASURED pose (marked
    `measured`). RED on 0.8.25: no target says what it was built from."""
    loop = Loop()
    loop.face = (0.0, 0.0)
    loop.run(2.0)
    loop.face = (-20.0, 0.0)
    stepped = loop.t
    loop.run(5.0)
    head = loop.daemon.head_deg()
    assert head[0] == pytest.approx(-19.0, abs=1.0)
    # while the head turns the measurement is up to a pose frame old (held,
    # not extrapolated): within the head's own speed over one frame period
    moving = math.degrees(YAW_SPEED_BOUND) * 0.1 + 0.5
    assert all(abs(y + 20.0) < moving for _, y, _ in loop.targets_since(stepped + 0.3))
    settled = loop.targets_since(stepped + 1.5)
    assert settled and all(abs(y + 20.0) < 0.5 for _, y, _ in settled)
    counters = loop.stage.describe()["counters"]
    assert counters["targets_from_measured"] == counters["targets_built"] > 0
    assert counters["targets_from_sent"] == 0
    assert counters["targets_held"] == 0
    assert loop.pose.follow.held is False


# ---------------------------------------------------------------------------
# 3. No fresh measurement: the sent pose, marked
# ---------------------------------------------------------------------------


def test_a_stale_measurement_falls_back_to_the_sent_pose_and_is_marked() -> None:
    """The measured pose stops being readable: within the pose's staleness
    bound the targets are built from the SENT pose and say so (`sent` on the
    stage, counted, the frame's `measured` null). RED on 0.8.25: no marking."""
    loop = Loop()
    loop.face = (-10.0, 0.0)
    loop.run(2.0)
    assert loop.stage.describe()["pose_source"]["source"] == pbp.SOURCE_MEASURED
    loop.daemon.reading = False
    loop.run(2.0)
    assert loop.pose_frames[-1]["measured"] is None
    detail = loop.stage.describe()
    assert detail["pose_source"]["source"] == pbp.SOURCE_SENT
    assert detail["counters"]["targets_from_sent"] > 0
    assert detail["counters"]["targets_from_measured"] > 0
    # and the fallback still tracks (the head is following here)
    assert loop.targets[-1][1] == pytest.approx(-10.0, abs=1.0)


# ---------------------------------------------------------------------------
# 4. After the head unfreezes: where the face is, and no jump
# ---------------------------------------------------------------------------


def test_after_the_head_unfreezes_the_target_is_the_face_with_no_jump() -> None:
    """The stall ends: the target is where the face is, the hold is released,
    and no step of the target or of the head sent exceeds 629c's speed bound.
    RED on 0.8.25: the wound-up target comes back in one frame (tens of
    degrees) and the sent head is far from the face."""
    loop, _ = _frozen_with_a_face_in_view()
    loop.daemon.stalled = False
    unfrozen = loop.t
    loop.run(4.0)
    tail = [x for x in loop.targets if x[0] >= unfrozen - 1.0]
    for (t0, y0, _), (t1, y1, _) in zip(tail, tail[1:], strict=False):
        allowed = math.degrees(YAW_SPEED_BOUND) * (t1 - t0) + 0.5
        assert abs(y1 - y0) <= allowed, (
            f"the target jumped {y1 - y0:.1f} deg in {t1 - t0:.3f} s at t={t1:.2f}")
    assert loop.targets[-1][1] == pytest.approx(-20.0, abs=0.5)
    sent = [(t, y) for t, y, _ in loop.trace if t >= unfrozen - 1.0]
    for (t0, y0), (t1, y1) in zip(sent, sent[1:], strict=False):
        assert abs(y1 - y0) <= YAW_SPEED_BOUND * (t1 - t0) + 1e-6
    assert loop.daemon.head_deg()[0] == pytest.approx(-19.0, abs=1.0)
    assert loop.pose.follow.held is False


# ---------------------------------------------------------------------------
# The parts, each on its own
# ---------------------------------------------------------------------------


def test_the_pose_frame_carries_the_measured_head_beside_the_sent_one() -> None:
    """The body reads `get_current_head_pose()` when it builds the frame and
    carries it in contract degrees with its stamp and age; the frame passes
    the schema with `measured` required of the emitter. RED on 0.8.25."""
    import pathlib

    import jsonschema

    repo = pathlib.Path(__file__).resolve().parents[2]
    schema = json.loads((repo / "docs" / "contracts" / "body-protocol-v2.schema.json")
                        .read_text("utf-8"))
    loop = Loop()
    loop.face = (-10.0, 5.0)
    loop.run(3.0)
    frame = loop.pose_frames[-1]
    jsonschema.Draft202012Validator(schema).validate(frame)
    per = schema["$defs"]["pose"]
    assert "measured" in per["x-emitter-required"]
    measured = frame["measured"]
    head = loop.pose_heads[-1]
    assert measured["yaw_deg"] == pytest.approx(head[0], abs=1e-6)
    assert measured["pitch_deg"] == pytest.approx(head[1], abs=1e-6)
    assert measured["age_ms"] >= 0.0 and isinstance(measured["ts"], str)
    row = loop.store.get("state", "body_pose")["json"]
    assert row["measured_yaw_deg"] == pytest.approx(head[0], abs=1e-6)
    assert row["measured_age_ms"] == measured["age_ms"]


@pytest.mark.parametrize("bad", [
    "not a dict",
    {"yaw_deg": "10", "pitch_deg": 0.0, "ts": None, "age_ms": 10.0},
    {"yaw_deg": True, "pitch_deg": 0.0, "ts": None, "age_ms": 10.0},
    {"yaw_deg": float("nan"), "pitch_deg": 0.0, "ts": None, "age_ms": 10.0},
    {"yaw_deg": 0.0, "pitch_deg": float("inf"), "ts": None, "age_ms": 10.0},
    {"yaw_deg": 400.0, "pitch_deg": 0.0, "ts": None, "age_ms": 10.0},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "ts": None, "age_ms": -1.0},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "ts": None, "age_ms": 1e9},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "ts": 7, "age_ms": 10.0},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "ts": "yesterday", "age_ms": 10.0},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "age_ms": 10.0},
    {"yaw_deg": 0.0, "pitch_deg": 0.0, "ts": None, "age_ms": 10.0, "x": 1},
])
def test_a_malformed_measured_pose_is_refused_at_the_brains_boundary(bad) -> None:
    """The new input is validated where it enters the brain: a malformed
    `measured` is refused (null, counted) and the sent pose on the same
    frame still lands. The schema refuses the same frames (all but the
    non-finite numbers, which JSON Schema cannot express and JSON cannot
    carry). RED on 0.8.25."""
    import pathlib

    import jsonschema

    frame = bframes.pose(-8.0, 2.5, False, ts=_wire(WALL0))
    frame["measured"] = bad
    parsed = v2.parse(frame)
    assert parsed is not None
    assert parsed.data["measured"] is None
    assert parsed.data["measured_refused"] is True
    store = StoreDouble()
    telemetry = BodyTelemetry(store, clock=lambda: WALL0)
    asyncio.run(dispatch(None, "reachy", frame, telemetry=telemetry))
    row = store.get("state", "body_pose")["json"]
    assert row["yaw_deg"] == -8.0 and row["measured_yaw_deg"] is None
    assert telemetry.snapshot()["measured_refused"] == 1
    repo = pathlib.Path(__file__).resolve().parents[2]
    schema = json.loads((repo / "docs" / "contracts" / "body-protocol-v2.schema.json")
                        .read_text("utf-8"))
    pose_def = {**schema["$defs"]["pose"], "$defs": schema["$defs"]}
    finite = not isinstance(bad, dict) or all(
        not isinstance(v, float) or math.isfinite(v) for v in bad.values())
    if finite:
        assert list(jsonschema.Draft202012Validator(pose_def).iter_errors(frame))


def test_a_well_formed_measured_pose_passes_the_boundary() -> None:
    frame = bframes.pose(-8.0, 2.5, False, ts=_wire(WALL0),
                         measured=bframes.measured_pose(-6.0, 1.5, ts=_wire(WALL0),
                                                        age_ms=12.5))
    parsed = v2.parse(frame)
    assert parsed.data["measured_refused"] is False
    assert parsed.data["measured"] == {"yaw_deg": -6.0, "pitch_deg": 1.5,
                                       "ts": _wire(WALL0), "age_ms": 12.5}
    null = bframes.pose(-8.0, 2.5, False, ts=_wire(WALL0))
    parsed = v2.parse(null)
    assert parsed.data["measured"] is None and parsed.data["measured_refused"] is False


def _row(seq: int, at: float, *, sent: tuple[float, float],
         measured: tuple[float, float] | None, age_ms: float = 10.0) -> dict:
    return {"json": body_pose_row(
        yaw_deg=sent[0], pitch_deg=sent[1], moving=False, ts=_wire(at),
        received_at=at, seq=seq,
        measured_yaw_deg=None if measured is None else measured[0],
        measured_pitch_deg=None if measured is None else measured[1],
        measured_ts=None if measured is None else _wire(at - age_ms / 1000.0),
        measured_age_ms=None if measured is None else age_ms)}


class Rows:
    def __init__(self) -> None:
        self.row = None

    def get(self, table: str, key: str):  # noqa: ARG002
        return self.row


def test_the_measurement_is_interpolated_to_the_frames_instant() -> None:
    """Two measurements 100 ms apart (each 10 ms old when its frame left the
    body): a camera frame between them is given the pose between them, by
    its instant on gx10-1's clock. RED on 0.8.25."""
    rows = Rows()
    wall = [WALL0]
    reader = PoseReader(rows.get, clock=lambda: wall[0])
    rows.row = _row(1, WALL0, sent=(0.0, 0.0), measured=(0.0, 0.0))
    reader.poll()
    wall[0] = WALL0 + 0.1
    rows.row = _row(2, WALL0 + 0.1, sent=(12.0, 0.0), measured=(10.0, -4.0))
    reader.poll()
    # the measurements' own instants are received_at less their age
    mid = WALL0 - 0.010 + 0.05
    head = reader.frame_pose(mid)
    assert head.source == pbp.SOURCE_MEASURED
    assert head.yaw_deg == pytest.approx(5.0, abs=1e-6)
    assert head.pitch_deg == pytest.approx(-2.0, abs=1e-6)
    # past the newest measurement it is held, never extrapolated
    late = reader.frame_pose(WALL0 + 0.15)
    assert late.yaw_deg == pytest.approx(10.0, abs=1e-6)
    # the stated rate and lag
    assert pbp.MEASURED_STALE_S == pbp.POSE_STALE_S


def test_no_fresh_measurement_means_the_sent_pose_and_says_so() -> None:
    """A row with no measurement (an older body, or one that could not read
    its head), and a measurement older than the staleness bound, both give
    the SENT pose, marked `sent`. RED on 0.8.25."""
    rows = Rows()
    wall = [WALL0]
    reader = PoseReader(rows.get, clock=lambda: wall[0])
    rows.row = _row(1, WALL0, sent=(7.0, 1.0), measured=None)
    reader.poll()
    head = reader.frame_pose(WALL0)
    assert head.source == pbp.SOURCE_SENT and head.yaw_deg == 7.0
    rows.row = _row(2, WALL0 + 0.05, sent=(7.0, 1.0), measured=(3.0, 0.0),
                    age_ms=500.0)
    wall[0] = WALL0 + 0.05
    reader.poll()
    head = reader.frame_pose(WALL0 + 0.05)
    assert head.source == pbp.SOURCE_SENT and head.yaw_deg == 7.0
    # and with no pose at all, nothing
    wall[0] = WALL0 + 5.0
    assert reader.frame_pose(WALL0 + 5.0) is None


def test_the_target_is_never_built_from_its_own_previous_command() -> None:
    """With a fresh measurement the target depends on the measured head and
    the pixel ONLY: the sent pose may say anything and the target does not
    move with it (the 11-25 loop was exactly that dependence). RED on 0.8.25."""
    rows = Rows()
    wall = [WALL0]
    mono = [1000.0]
    reader = PoseReader(rows.get, clock=lambda: wall[0])
    faces = Faces()
    persons = PersonsStage(faces, clock=lambda: mono[0])
    sink = GazeSink()
    stage = GazeStage(persons, pose=reader, sink=sink, clock=lambda: mono[0],
                      wall=lambda: wall[0])
    seen = []
    for i in range(30):
        wall[0] += 0.125
        mono[0] += 0.125
        # the sent pose wanders 10 deg either side (inside 629c's bound, so
        # nothing is held); the head stays at -3
        rows.row = _row(i + 1, wall[0], sent=(-3.0 + 10.0 * math.sin(i), 0.0),
                        measured=(-3.0, 0.0), age_ms=0.0)
        slot = FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                         camera_ok=True, dark_s=0.0, frozen_s=0.0,
                         frame_age_ms=0.0, frame_arrived_at=wall[0])
        reader(slot)
        faces.see([face_box(1200.0, 540.0)])
        persons.assign_stage(None)
        persons.update_stage(None)
        stage(slot)
        seen.extend(f["target"]["yaw_deg"] for f in sink.frames if f.get("target"))
        sink.frames.clear()
    assert len(seen) >= 15
    assert max(seen) - min(seen) < 1e-6
    assert stage.describe()["counters"]["targets_held"] == 0


def test_the_held_target_is_the_last_one_built_while_they_agreed() -> None:
    """The face moves while sent and measured are already apart (before the
    hold time): those targets are sent, from the measured head, but are not
    "good"; when the hold starts it is the last target built while the two
    agreed that is held, and nothing is accumulated. RED on 0.8.25."""
    rows = Rows()
    wall = [WALL0]
    mono = [1000.0]
    reader = PoseReader(rows.get, clock=lambda: wall[0])
    faces = Faces()
    persons = PersonsStage(faces, clock=lambda: mono[0])
    sink = GazeSink()
    stage = GazeStage(persons, pose=reader, sink=sink, clock=lambda: mono[0],
                      wall=lambda: wall[0])
    seq = 0

    def frames(n: int, *, sent: float, x: float) -> list[float]:
        nonlocal seq
        out = []
        for _ in range(n):
            wall[0] += 0.125
            mono[0] += 0.125
            seq += 1
            rows.row = _row(seq, wall[0], sent=(sent, 0.0), measured=(-3.0, 0.0),
                            age_ms=0.0)
            slot = FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                             camera_ok=True, dark_s=0.0, frozen_s=0.0,
                             frame_age_ms=0.0, frame_arrived_at=wall[0])
            reader(slot)
            faces.see([face_box(x, 540.0)])
            persons.assign_stage(None)
            persons.update_stage(None)
            stage(slot)
            out.extend(f["target"]["yaw_deg"] for f in sink.frames if f.get("target"))
            sink.frames.clear()
        return out

    good = frames(16, sent=-3.0, x=1200.0)[-1]
    apart = frames(4, sent=20.0, x=1140.0)         # 23 deg apart, 0.5 s: not held
    assert reader.follow.over and not reader.follow.held
    assert apart[-1] != pytest.approx(good, abs=1.0)
    held = frames(8, sent=20.0, x=1140.0)          # past the hold time
    assert reader.follow.held
    assert held[-1] == pytest.approx(good, abs=1e-9)
    assert stage.describe()["counters"]["targets_held"] > 0


def test_divergence_holds_after_the_bound_and_resumes_when_they_agree() -> None:
    """629c's frozen-head bound, read on the pose stream: sent and measured
    apart by more than `FOLLOW_GAP_RAD` for `FOLLOW_HOLD_S` is a hold; under
    `FOLLOW_CLEAR_RAD` it ends. RED on 0.8.25."""
    rows = Rows()
    wall = [WALL0]
    reader = PoseReader(rows.get, clock=lambda: wall[0])
    seq = 0

    def feed(seconds: float, sent: float, measured: float) -> None:
        nonlocal seq
        end = wall[0] + seconds
        while wall[0] < end - 1e-9:
            wall[0] += 0.1
            seq += 1
            rows.row = _row(seq, wall[0], sent=(sent, 0.0), measured=(measured, 0.0))
            reader.poll()

    feed(1.0, 10.0, 9.0)
    assert reader.follow.held is False
    feed(0.8, 30.0, 9.0)                    # 21 deg apart, not yet for the hold time
    assert reader.follow.held is False
    feed(0.4, 30.0, 9.0)
    assert reader.follow.held is True
    feed(0.5, 30.0, 22.0)                   # 8 deg: inside the bound, not yet agreed
    assert reader.follow.held is True
    feed(0.2, 30.0, 27.0)                   # 3 deg: they agree
    assert reader.follow.held is False
    assert reader.follow.episodes == 1


def test_the_bounds_are_629cs_own() -> None:
    """Perception may not import the body; its copy of the frozen-head bound
    is held equal to the body's here. RED on 0.8.25."""
    assert pbp.FOLLOW_GAP_RAD == body_limiter.FOLLOW_GAP_RAD
    assert pbp.FOLLOW_HOLD_S == body_limiter.FOLLOW_HOLD_S
    assert pbp.FOLLOW_CLEAR_RAD == body_limiter.FOLLOW_CLEAR_RAD
