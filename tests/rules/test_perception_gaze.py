"""Task 38 E.1: `gaze` emitted, and the two halves proved to agree.

THE CLAIM, AND HOW IT IS MADE WITHOUT A ROBOT -- the D.3 harness, third use.

  The body half (Part D.2, `body/motion/gaze.py`) and this half (Part E.1,
  `perception/gaze.py`) were written against one frozen contract section by
  two different parts of one task. "They agree" is not asserted here, it is
  DRIVEN:

    1. real detections go through a real `TrackManager` and a real
       `PeopleModel`, so the bboxes and the track identities are the ones the
       deployed pipeline produces;
    2. a real `PoseReader` serves a real `state.body_pose` payload built by the
       BRAIN's own `body_pose_row`;
    3. `GazeStage` produces the frames, through this module's builders -- **no
       frame in this file is typed by hand**;
    4. every frame is validated against
       `docs/contracts/body-protocol-v2.schema.json`, so a frame no perception
       could legally send cannot get further;
    5. each one goes through the BODY's real `body.frames.apply` and a real
       `body.motion.gaze.GazeConsumer`, and the target the consumer hands its
       voice is compared with the angles perception computed -- read off the
       body's own objects and constants, never a number retyped here.

WHAT IS STILL UNTESTED AFTER THIS FILE

  Everything about a robot. No frame built here has reached a body: the relay
  from perception's document onto the `/robot` socket does not exist (see
  `perception/gaze.py`, "WHERE THE FRAMES GO"), so the wire this file proves
  agreement on is a wire with nothing on it yet. Window 3 (Part F) is the
  first run in which a gaze frame moves a head, and E.3 is the measurement
  that decides the fallback flag.
"""

from __future__ import annotations

import ast
import json
import math
import pathlib

import jsonschema
import numpy as np
import pytest
from body.motion.gaze import TARGET_GAIN, GazeConsumer
from body.motion.headframe import from_channels
from brain.body import v2
from perception.body_pose import PoseReader
from perception.detect_faces import Detection, Pose
from perception.faces_stage import Face, FrameFaces
from perception.gaze import GazeStage, head_frame_target, iso_ms
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_H, DECODED_W
from perception.room import RoomStage
from perception.tick import LogLedger

from body import frames as bframes
from perception import gaze as pgaze

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)
GAZE_PY = REPO / "perception" / "src" / "perception" / "gaze.py"


# ==========================================================================
# the rig
# ==========================================================================


def face(x: float = 1200.0, y: float = 400.0, s: float = 200.0, *,
         yaw: float = 0.1) -> Face:
    det = Detection(
        bbox=(x, y, x + s, y + s), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=None, match=None)


class _StubFaces:
    """A `FaceStage` through the three attributes the stages read."""

    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(DECODED_W, DECODED_H))


#: THE RIG'S WALL BASE IS NOW MINUS A DAY, AND THE CONSUMER IS TICKED ON THAT
#: CLOCK (task 112 C.11, diagnosed after the +180 sweep).
#:
#: The base was the literal `1_800_000_000.0` -- 2027-01-15T08:00Z -- and
#: `deliver()` ticked the body's consumer with `bframes.iso_ms()`, which takes
#: the REAL clock. `GazeConsumer.tick`'s own docstring says why that matters:
#: "every deadline in 4.10 is measured from a `ts` the BRAIN wrote, and mixing
#: that with a local monotonic clock would be a second clock-domain crossing --
#: rules 19.3 records that the motion system has exactly one, and this is not
#: it. The shell's `Clock.wall_iso()` is the caller." The rig was that second
#: crossing: every frame carried the rig's 2027 stamps and the consumer was
#: asked what time it was by the process.
#:
#: Today the base is ~110 days in the FUTURE, so a frame reads as not-yet-stale
#: and the tests pass; at +180 days the real clock is 64 days PAST it, the
#: targets read stale and six tests fail. NOTHING ON THE GAZE PATH IS WRONG --
#: this is the fixture's own clock domain, which is why C.11 as first ruled
#: (a defect in `ingest_head`) was withdrawn.
WALL_AGO_S = 86_400.0


def _wall_base() -> float:
    import datetime as _dt

    return _dt.datetime.now(_dt.UTC).timestamp() - WALL_AGO_S


def _wire(at: float) -> str:
    """A rig wall stamp in the wire shape the consumer and the brain use."""
    import datetime as _dt

    return bframes.iso_ms(_dt.datetime.fromtimestamp(at, _dt.UTC))


WALL0 = _wall_base()


def slot(*, fresh: bool = True, age_ms: float | None = 7.4,
         arrived_at: float | None = None) -> FrameSlot:
    arrived_at = WALL0 if arrived_at is None else arrived_at
    return FrameSlot(frame=None, fresh=fresh, age_s=0.0 if fresh else 1.0,
                     camera="ok", camera_ok=True, dark_s=0.0, frozen_s=0.0,
                     frame_age_ms=age_ms, frame_arrived_at=arrived_at)


class Sink:
    """Validates every frame against the frozen schema and keeps it."""

    def __init__(self) -> None:
        self.frames: list[dict] = []

    def send(self, frame: dict) -> bool:
        VALIDATOR.validate(frame)
        self.frames.append(frame)
        return True


class Rig:
    """Perception's half and the body's half, driven by hand, both real."""

    def __init__(self, *, yaw_deg: float = 0.0, pitch_deg: float = 0.0) -> None:

        self.mono = [1000.0]
        self.wall = [WALL0]
        #: The head, and whether the brain is reporting it at all. A real body
        #: sends `pose` at 10 Hz with a monotonic `pose_seq`, so the rig mints
        #: one per read -- a rig that repeated a seq would be testing the
        #: reader's dedup, not the gaze stage.
        self.head = [yaw_deg, pitch_deg]
        self.reporting = True
        self._seq = 0
        self.faces = _StubFaces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.pose = PoseReader(self._pose_row, clock=lambda: self.wall[0])
        self.sink = Sink()
        self.stage = GazeStage(self.persons, pose=self.pose, sink=self.sink,
                               clock=lambda: self.mono[0],
                               wall=lambda: self.wall[0])
        self.room = RoomStage(self.persons, faces=self.faces,
                              store=LogLedger("test"), wall=lambda: self.wall[0],
                              pose=self.pose, entities=False)
        # the BODY's half, real
        self.state = bframes.BodyState()
        self.consumer = GazeConsumer(self.state)

    def _pose_row(self, table: str, key: str):
        """`state.body_pose` as the BRAIN's own writer builds it."""
        from brain.body.telemetry import body_pose_row

        if not self.reporting:
            return None
        self._seq += 1
        return {"json": body_pose_row(
            yaw_deg=self.head[0], pitch_deg=self.head[1], moving=False,
            ts=_wire(self.wall[0]), received_at=self.wall[0],
            seq=self._seq)}

    def head_at(self, *, yaw_deg: float, pitch_deg: float) -> None:
        self.head = [yaw_deg, pitch_deg]

    def tick(self, faces=(), *, fresh: bool = True, dt: float = 0.125) -> None:
        self.mono[0] += dt
        self.wall[0] += dt
        self.pose(slot(fresh=fresh))
        if fresh:
            self.faces.see(faces)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.stage(slot(fresh=fresh, arrived_at=self.wall[0]))

    def deliver(self) -> None:
        """Everything the sink took, through the BODY's real consumer."""
        for frame in self.sink.frames:
            assert bframes.apply(self.state, frame) is True
            self.consumer.note_frame(frame)
        self.sink.frames.clear()
        #: THE RIG'S OWN CLOCK, not the process's -- see `WALL_AGO_S`.
        self.consumer.tick(_wire(self.wall[0]))

    def body_target_deg(self) -> tuple[float, float]:
        """The body's own answer, converted back through the body's own code.

        `_head_xyzrpy` multiplies by `TARGET_GAIN` once, so dividing by the
        body's own constant is what makes this a comparison of ANGLES rather
        than of one side's arithmetic. If the body's gain ever moves, this
        follows it; if perception ever applies a second one, this fails.
        """
        target = self.consumer.get_attention_target()
        assert target.head_xyzrpy is not None
        pitch_rad = target.head_xyzrpy[4] / TARGET_GAIN
        yaw_rad = target.head_xyzrpy[5] / TARGET_GAIN
        angles = from_channels(yaw_rad=yaw_rad, pitch_rad=pitch_rad)
        return angles.yaw_deg, angles.pitch_deg


# ==========================================================================
# D.10's cross-slice hazard: the gain is applied once, and it is not here
# ==========================================================================


def test_perception_applies_no_tracking_scale_of_its_own():
    """Results 38 D.10, as a check rather than a paragraph.

    `TARGET_GAIN = 0.95` is the lens-tolerance margin and it lives ONCE, on
    the body side, in `body/motion/gaze.py`. Two ways this file could break
    that and both are closed here:

      * by naming the constant -- an AST walk of the whole module for the name
        `TARGET_GAIN`, and for any multiplication of a returned angle by a
        float literal in `head_frame_target`;
      * by importing the body's. `perception` may take no dependency on
        `body`, so the import would not survive the packaging rule either, but
        the string is checked because a copied literal would.
    """
    tree = ast.parse(GAZE_PY.read_text("utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "TARGET_GAIN" not in names

    # D.8's shape: the constant may be QUOTED in the docstring that explains
    # why it is not here, and only there. So the docstrings come out and the
    # code that is left is what is searched -- `ast.unparse` drops comments
    # too, which is correct: a comment is not a gain.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                node.body = body[1:] or [ast.Pass()]
    code = ast.unparse(ast.fix_missing_locations(tree))
    assert "tracking_scale" not in code
    assert "0.95" not in code

    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "head_frame_target")
    multiplies = [n for n in ast.walk(fn)
                  if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult)]
    assert multiplies == [], (
        "head_frame_target multiplies something: the gain belongs on the body "
        "side, once (results 38 D.10)"
    )


def test_the_compounded_gain_is_seen_to_fail():
    """SEEN TO FAIL: what a second 0.95 would do, run rather than described.

    9.75 % is the safe direction -- a gain under 1 falls short, it does not
    ring -- which is exactly what makes it dangerous: no fault, no
    oscillation, just a head that never quite arrives, three files away from
    the cause.
    """
    yaw, _ = head_frame_target(centre_x=DECODED_W * 0.75,
                               centre_y=DECODED_H / 2.0,
                               head_yaw_deg=0.0, head_pitch_deg=0.0)
    once = yaw * TARGET_GAIN
    twice = yaw * TARGET_GAIN * TARGET_GAIN
    assert twice / once == pytest.approx(TARGET_GAIN)
    # magnitudes: the face is right of centre, so every angle here is negative
    # and a subtraction of signed values would read as the wrong direction.
    assert (abs(once) - abs(twice)) / abs(once) == pytest.approx(0.05, abs=1e-9)
    # and against the true angle, the compounded loss is D.10's number
    assert (abs(yaw) - abs(twice)) / abs(yaw) == pytest.approx(0.0975, abs=1e-9)


# ==========================================================================
# the head frame is absolute, not a correction
# ==========================================================================


def test_the_target_is_an_absolute_head_angle_and_the_bare_bearing_fails():
    """SEEN TO FAIL: the obvious-and-wrong conversion.

    The contract says the target is "computed by perception from the image
    position through the camera intrinsics AND THE HEAD POSE IT LAST
    RECEIVED". Returning the bare bearing would give a body that drives an
    absolute channel with a relative number: correct only while the head is at
    zero, which is where every desk test starts.
    """
    # A face 20 deg to the right of the optical axis, head already 30 deg left.
    f = pgaze.focal_px(DECODED_W)
    cx = DECODED_W / 2.0 + f * math.tan(math.radians(20.0))
    yaw, pitch = head_frame_target(centre_x=cx, centre_y=DECODED_H / 2.0,
                                   head_yaw_deg=30.0, head_pitch_deg=0.0)
    assert yaw == pytest.approx(10.0, abs=1e-6)
    assert pitch == pytest.approx(0.0, abs=1e-9)

    # The wrong form, written out: the bare bearing, sign and all.
    bare = -20.0
    assert bare != pytest.approx(yaw), (
        "the bare bearing would command the head to -20 deg when the face is "
        "at +10 deg in the head frame -- a 30 deg error, exactly the pose"
    )
    # and it converges only from zero, which is what hides it
    at_zero, _ = head_frame_target(centre_x=cx, centre_y=DECODED_H / 2.0,
                                   head_yaw_deg=0.0, head_pitch_deg=0.0)
    assert at_zero == pytest.approx(bare, abs=1e-6)


def test_a_face_below_the_axis_pitches_the_head_down():
    _, pitch = head_frame_target(centre_x=DECODED_W / 2.0,
                                 centre_y=DECODED_H * 0.9,
                                 head_yaw_deg=0.0, head_pitch_deg=0.0)
    assert pitch < 0, "image y grows down; pitch is positive up"


def test_the_conversion_cannot_be_called_with_the_axes_transposed():
    """MADE IMPOSSIBLE: keyword-only, no defaults on the four that transpose."""
    with pytest.raises(TypeError):
        head_frame_target(960.0, 540.0, 0.0, 0.0)  # type: ignore[misc]
    with pytest.raises(TypeError):
        head_frame_target(centre_x=1.0, centre_y=1.0, head_yaw_deg=0.0)  # type: ignore[call-arg]


# ==========================================================================
# the two halves, on the wire
# ==========================================================================


def test_the_two_halves_agree_on_the_wire():
    """Perception's angle, through the schema, into the body's real consumer."""
    rig = Rig(yaw_deg=12.0, pitch_deg=-3.0)
    for _ in range(10):
        rig.tick([face(x=1200.0)])
    assert rig.stage.targets_built >= 1
    built = rig.sink.frames[-1]
    assert built["type"] == "gaze"

    rig.deliver()
    yaw, pitch = rig.body_target_deg()
    assert yaw == pytest.approx(built["target"]["yaw_deg"], abs=1e-6)
    assert pitch == pytest.approx(built["target"]["pitch_deg"], abs=1e-6)
    # the body took the rest of the frame too, through its own applier
    assert rig.state.target is not None
    assert rig.state.target.track_id == built["track_id"]
    assert rig.state.target.ttl_ms == built["ttl_ms"]
    assert rig.state.target.frame_ts == built["frame_ts"]


def test_the_head_pose_reaches_the_body_as_a_moved_target():
    """Move the head, hold the face still: the target must move with it.

    This is the property the whole of E.2 buys, seen from the body's end. With
    the fixed identity TF the two targets below would be identical and the
    head would converge to the wrong angle from anywhere but zero.
    """
    rig = Rig(yaw_deg=0.0)
    for _ in range(10):
        rig.tick([face(x=1200.0)])
    rig.deliver()
    first = rig.body_target_deg()[0]

    rig.head_at(yaw_deg=25.0, pitch_deg=0.0)
    for _ in range(3):
        rig.tick([face(x=1200.0)])
    rig.deliver()
    second = rig.body_target_deg()[0]
    assert second - first == pytest.approx(25.0, abs=1e-6)


def test_the_roster_bearing_and_the_gaze_target_are_one_angle():
    """One geometry, two publishers, asserted equal on a real tick.

    `room._person` and `gaze.head_frame_target` both turn a bbox centre and a
    head yaw into a body-frame angle. Two spellings of one geometry is how an
    axis ends up mirrored in one place and not the other, so they are compared
    on the same tick rather than each against its own arithmetic.
    """
    rig = Rig(yaw_deg=-7.0)
    for _ in range(10):
        rig.tick([face(x=1200.0)])
        rig.room(slot())
    payload = rig.room.last_payload
    assert payload is not None
    row = payload["roster"][0]
    assert row["yaw_frame"] == "body"
    assert row["head_yaw_deg"] == pytest.approx(-7.0)
    assert row["pose_age_s"] is not None
    assert row["yaw_deg"] == pytest.approx(
        rig.sink.frames[-1]["target"]["yaw_deg"], abs=0.01)


def test_with_no_pose_the_roster_keeps_the_camera_frame_and_says_so():
    """The four pose keys are None and `frame` is unchanged.

    A run against a body with no motion must publish exactly the row it
    published before this part, plus four explicit Nones. `yaw_frame` is what
    tells a consumer "nobody told me where the head was" apart from "the head
    was at zero" -- two states one number cannot carry.
    """
    rig = Rig()
    rig.reporting = False                   # no pose row at all
    for _ in range(8):
        rig.tick([face(x=1200.0)])
        rig.room(slot())
    row = rig.room.last_payload["roster"][0]
    assert row["frame"] == "head_camera"
    assert row["yaw_frame"] == "head_camera"
    assert row["yaw_deg"] is None and row["head_yaw_deg"] is None
    assert row["pose_age_s"] is None
    assert row["bearing_rad"] is not None   # the camera-frame one still works


def test_no_pose_means_no_target_at_all():
    """Silence, not a camera-frame angle wearing a head-frame label."""
    rig = Rig()
    rig.reporting = False
    for _ in range(8):
        rig.tick([face(x=1200.0)])
    assert rig.stage.targets_built == 0
    assert rig.stage.targets_no_pose > 0
    assert rig.sink.frames == []


# ==========================================================================
# the three shapes as behaviour
# ==========================================================================


def test_a_release_goes_once_on_the_edge_and_the_body_enters_waiting():
    rig = Rig()
    for _ in range(8):
        rig.tick([face(x=1200.0)])
    rig.deliver()
    assert rig.state.target is not None

    for _ in range(4):
        rig.tick([])                        # nobody in frame any more
    releases = [f for f in rig.sink.frames if f.get("target", 1) is None]
    assert len(releases) == 1, "a release is an edge, not a heartbeat"
    assert rig.stage.releases_sent == 1

    rig.deliver()
    assert rig.state.target is None
    assert rig.consumer.get_attention_target().source == "waiting", (
        "D.9: an explicit release enters the WAITING decay, it does not snap"
    )


def test_a_hold_reaches_the_body_and_suppresses_its_local_tracker():
    """Task 31 C.3's asterisk, end to end through the real consumer.

    The recorder asks for a hold; the body's own `local_tracker_suppressed`
    goes true. That flag is the whole reason the frame exists -- `rest` does
    not do it (contract 4.8) and nothing else in the protocol does.
    """
    rig = Rig()
    rig.stage.hold(yaw_deg=0.0, pitch_deg=0.0)
    rig.deliver()
    assert rig.consumer.local_tracker_suppressed() is True
    assert rig.consumer.get_attention_target().source == "hold"

    rig.stage.release_hold()
    rig.deliver()
    assert rig.consumer.local_tracker_suppressed() is False


def test_a_hold_is_sent_once_and_never_refreshed_on_a_timer():
    """A producer that re-sent would refresh `hold.since` and pin the head.

    Contract 4.10.3's fourth property from the producer's side: the deadline
    runs from the frame's own `ts`, so a hold re-sent every tick never expires.
    """
    rig = Rig()
    rig.stage.hold(yaw_deg=5.0, pitch_deg=1.0)
    for _ in range(10):
        rig.tick([])
    holds = [f for f in rig.sink.frames if f.get("hold")]
    assert len(holds) == 1
    assert rig.stage.holds_sent == 1


def test_the_hold_angles_cannot_be_defaulted():
    """MADE IMPOSSIBLE: a hold at an unintended (0, 0) parks the head."""
    rig = Rig()
    with pytest.raises(TypeError):
        rig.stage.hold()  # type: ignore[call-arg]


def test_a_stale_tick_sends_nothing():
    """Caveat 8 at this seam: a 304 is not a person leaving.

    At 8 Hz pull against a 5.5 Hz fresh rate about a third of ticks are stale.
    A release on each of them would drop the body's lock three times a second.
    """
    rig = Rig()
    for _ in range(6):
        rig.tick([face(x=1200.0)])
    before = len(rig.sink.frames)
    for _ in range(6):
        rig.tick([face(x=1200.0)], fresh=False)
    assert len(rig.sink.frames) == before
    assert rig.stage.ticks_stale == 6


def test_the_sticky_rule_keeps_one_track_id_across_two_people():
    """4.10.1: a `track_id` change drops the body's local lock.

    Two faces of similar size would otherwise swap the largest-bbox answer on
    alternate ticks and the body would drop its lock at the frame rate --
    rules 8's "sticky keeps the robot from swapping people mid-sentence",
    read from the producer's end.
    """
    rig = Rig()
    left, right = face(x=400.0, s=200.0), face(x=1300.0, s=201.0)
    for _ in range(10):
        rig.tick([left, right])
    ids = {f["track_id"] for f in rig.sink.frames if f.get("target")}
    assert len(ids) == 1, ids
    assert rig.stage.lock_changes == 1


# ==========================================================================
# `frame_ts` and the clock domain
# ==========================================================================


def test_frame_ts_is_the_arrival_minus_the_pi_s_duration():
    """One host, one clock. The Pi's wall stamp is never differenced.

    `X-Frame-Age-Ms` is a DURATION with both ends on the Pi; the arrival is
    gx10-1's `time.time()`. Subtracting one from the other is a subtraction
    inside one host. See `body/shell/httpapi.py` and window 2's p50 of
    -65.6 ms for the construction this replaces.
    """
    rig = Rig()
    for _ in range(10):
        rig.tick([face(x=1200.0)])
    frame = [f for f in rig.sink.frames if f.get("target")][-1]
    expected = iso_ms(rig.wall[0] - 7.4 / 1000.0)
    assert frame["frame_ts"] == expected
    assert frame["ts"] > frame["frame_ts"]
    assert rig.stage.targets_frame_ts_arrival == 0


def test_a_frame_with_no_age_header_is_stamped_from_the_arrival_and_counted():
    """The old app serves no such header, and the degradation is not silent.

    Window 2 measured staleness at serve at 80.226 ms p50, so an
    arrival-sourced `frame_ts` understates perception's latency by about that.
    It is a counted, named fall-back; a run in which every frame took it looks
    different on the tick summary from one in which none did.
    """
    rig = Rig()

    def stale_slot(**kw):
        return slot(age_ms=None, arrived_at=rig.wall[0], **kw)

    for _ in range(10):
        rig.mono[0] += 0.125
        rig.wall[0] += 0.125
        rig.pose(stale_slot())
        rig.faces.see([face(x=1200.0)])
        rig.persons.assign_stage(None)
        rig.persons.update_stage(None)
        rig.stage(stale_slot())
    assert rig.stage.targets_frame_ts_arrival == rig.stage.targets_built > 0
    frame = [f for f in rig.sink.frames if f.get("target")][-1]
    assert frame["frame_ts"] == iso_ms(rig.wall[0])


def test_the_wire_timestamp_matches_the_schemas_own_pattern():
    """And `faces.json`'s `ts` is a NUMBER, which is the other half of the trap.

    Two documents, two spellings, one process. The deployed wide-face client
    does `float(payload["ts"])`, so an ISO string there kills the feed rather
    than degrading it (`perception/faces_feed.py`).
    """
    import re

    pattern = SCHEMA["$defs"]["ts"]["pattern"]
    assert re.match(pattern, iso_ms(1_800_000_000.123))
    assert not re.match(pattern, str(1_800_000_000.123))


# ==========================================================================
# the frame itself
# ==========================================================================


def test_the_builders_produce_the_same_frames_the_brains_own_builders_do():
    """Duplication by contract, held equal -- the row_keys bargain, on a wire.

    `perception` may not import `brain`, so contract 4.10 has two builders.
    The only thing that keeps two spellings of one frozen frame from drifting
    is a test that puts them side by side, and the comparison is the KEY SET
    plus the schema, because the values are each caller's.
    """
    mine = pgaze.build_target(yaw_deg=1.0, pitch_deg=2.0, frame_ts="a",
                              ts="b", ttl_ms=400, track_id=3, label="ryan",
                              who="id:ryan", confidence=0.5,
                              image={"x": 0.1, "y": 0.1, "w": 0.1, "h": 0.1})
    theirs = v2.build_gaze_target(yaw_deg=1.0, pitch_deg=2.0, frame_ts="a",
                                  ts="b", ttl_ms=400, track_id=3, label="ryan",
                                  who="id:ryan", confidence=0.5,
                                  image={"x": 0.1, "y": 0.1, "w": 0.1, "h": 0.1})
    assert set(mine) == set(theirs)
    assert mine == theirs
    #: TASK 224. Named, not left to the equality above: both builders could
    #: drop `who` together and the set comparison would still be equal, which
    #: is the way a key set drifts without a test noticing. The VALUE is
    #: asserted too, because a builder that accepted the argument and never
    #: wrote it would pass a presence check.
    assert "who" in mine and "who" in theirs, (sorted(mine), sorted(theirs))
    assert mine["who"] == theirs["who"] == "id:ryan"
    #: And it is written UNCONDITIONALLY, null when the caller has no key: a
    #: key that disappears when it is null collapses "no roster key" and
    #: "this producer does not publish one" into one blank.
    assert pgaze.build_target(yaw_deg=0.0, pitch_deg=0.0, frame_ts="a",
                              ts="b")["who"] is None
    assert v2.build_gaze_target(yaw_deg=0.0, pitch_deg=0.0, frame_ts="a",
                                ts="b", ttl_ms=400)["who"] is None
    assert set(pgaze.build_release(ts="b")) == set(v2.build_gaze_release(ts="b"))
    assert set(pgaze.build_hold(yaw_deg=0.0, pitch_deg=0.0, ts="b")) == set(
        v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=1, ts="b"))
    assert set(pgaze.build_hold_release(ts="b")) == set(
        v2.build_gaze_hold_release(ts="b"))


def test_the_schema_is_seen_to_reject_a_frame_it_must_reject():
    """A check is seen to fail before it is trusted.

    The `oneOf` that keeps `target` and `hold` off one frame is the contract's
    central structural rule for 4.10, and a validator that accepted this would
    pass every test in this file for ever.
    """
    both = pgaze.build_target(yaw_deg=1.0, pitch_deg=2.0, frame_ts="a", ts="b")
    both["hold"] = {"yaw_deg": 0.0, "pitch_deg": 0.0}
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate(both)
    # a target with no frame_ts is the other required-field rule
    bad = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
           "target": {"yaw_deg": 1.0, "pitch_deg": 2.0}, "ttl_ms": 400}
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate(bad)


def test_an_off_frame_bbox_still_produces_a_legal_image_hint():
    """A face on the edge is where the edge gain matters most.

    The schema's `w`/`h` are `exclusiveMinimum: 0`, so an unclamped bbox that
    ran off the frame would fail validation and cost the TARGET -- losing the
    frame precisely when the head most needs to move.
    """
    hint = pgaze.normalised_bbox((-100.0, -50.0, 60.0, 80.0))
    jsonschema.Draft202012Validator(SCHEMA["$defs"]["image_bbox"]).validate(hint)
    assert hint["x"] == 0.0 and hint["w"] > 0.0

    # and the body reads the same hint as rules 7's edge boost, not as a bbox
    from body.motion.gaze import edge_gain_from_image

    assert edge_gain_from_image(hint) > 1.0


# ==========================================================================
# the document, and the relay that does not exist
# ==========================================================================


def test_an_absent_env_arms_the_default_path_and_a_blank_one_is_off():
    """TASK 149 ITEM 1. The sink's default FLIPPED, and the two cases split.

    It used to be "a writer with no reader is the fault; the default is to
    write nothing", which was true until task 38 Part E landed the relay. With
    a default on the reader's side only, the writer went where the env said and
    the reader went where its code said and nothing compared them -- so the
    default is on, and the OFF switch moved to a blank value, because with a
    default "unset" can no longer carry "do not publish".
    """
    armed = pgaze.open_sink(env={})
    assert isinstance(armed, pgaze.GazeDocument)
    assert armed.path == pgaze.default_gaze_path()

    off = pgaze.open_sink(env={pgaze.PATH_ENV: ""})
    assert isinstance(off, pgaze.NullGazeSink)
    assert off.send({"type": "gaze"}) is False
    assert off.heartbeat() is False
    why = off.describe()["why"]
    assert "OFF switch" in why and pgaze.default_gaze_path() in why

    # and whitespace is a blank, because an env file line that looks empty is
    # empty: `PERCEPTION_GAZE_PATH= ` must not resolve to a path named " ".
    assert isinstance(pgaze.open_sink(env={pgaze.PATH_ENV: "   "}),
                      pgaze.NullGazeSink)
    # an explicit value still wins over both
    assert pgaze.gaze_path_from_env({pgaze.PATH_ENV: "/x/y.json"}) == "/x/y.json"


def test_the_default_path_is_out_of_the_brains_runtime_directory():
    """TASK 149 ITEM 1, THE FAULT ITSELF. `hexapod-perception`, not `hexapod`.

    `$XDG_RUNTIME_DIR/hexapod` is the BRAIN's `RuntimeDirectory`
    (`deploy/brain.service:234`) and `RuntimeDirectoryPreserve` defaults to
    `no`, so every brain stop deleted this document. The subdirectory is the
    one task 111 D.7 already moved the SEV keyframes into, and it is IMPORTED
    from `sev` rather than spelled again here -- a second spelling of a
    directory name is how the first one gets left behind.
    """
    from perception.sev import PERCEPTION_RUNTIME_SUBDIR, default_keyframe_dir

    path = pgaze.default_gaze_path()
    assert path.endswith("/" + pgaze.GAZE_FILENAME)
    assert PERCEPTION_RUNTIME_SUBDIR == "hexapod-perception"
    assert f"/{PERCEPTION_RUNTIME_SUBDIR}/" in path, path
    # THE NEGATIVE, SPELLED OUT, because this is the whole item: the brain's
    # own runtime directory must not appear in it at any depth.
    assert "/hexapod/" not in path, path
    # and it is beside the keyframes, which is the precedent being followed
    assert pathlib.Path(path).parent == pathlib.Path(default_keyframe_dir()).parent


def test_the_heartbeat_period_is_derived_from_the_relays_tightest_horizon():
    """TASK 149 ITEM 2's DECISION, as arithmetic rather than as a paragraph.

    The relay's horizon is
    `min(target_ttl_ms(frames) or DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS)`, and
    those two branches are different quantities: `age_ms` is the DOCUMENT's age
    while `target_ttl_ms` is the newest TARGET frame's own `ttl_ms`. The
    decision taken was to pin the period against the FLOOR of both branches, so
    which branch applies cannot change the reading -- and this asserts that the
    floor is what it is claimed to be, in BOTH packages, so the day either
    number moves this goes red instead of the feed going quiet.
    """
    from brain.body.gaze_relay import DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS

    # the floor: both branches are the same 400 today, and the cap is above it
    assert pgaze.TARGET_TTL_MS == DEFAULT_TARGET_TTL_MS == 400
    assert MAX_HORIZON_MS > pgaze.TARGET_TTL_MS

    # derived, not typed
    assert pgaze.HEARTBEAT_PERIOD_MS == pgaze.TARGET_TTL_MS // pgaze.HEARTBEAT_DIVISOR
    assert pgaze.HEARTBEAT_PERIOD_MS * pgaze.HEARTBEAT_DIVISOR == pgaze.TARGET_TTL_MS
    assert pgaze.HEARTBEAT_PERIOD_S == pgaze.HEARTBEAT_PERIOD_MS / 1000.0
    assert pgaze.HEARTBEAT_HZ == pytest.approx(10.0)

    # THE MARGIN, as the property it buys: three consecutive missed heartbeats
    # and the document still reads fresh against the tightest horizon.
    missed = pgaze.HEARTBEAT_DIVISOR - 1
    assert pgaze.HEARTBEAT_PERIOD_MS * (missed + 1) <= min(
        pgaze.TARGET_TTL_MS, DEFAULT_TARGET_TTL_MS)

    # and the tick can afford it: the pull ceiling is faster than the period
    from perception.ingest_head import MAX_PULL_HZ

    assert 1000.0 / MAX_PULL_HZ < pgaze.HEARTBEAT_PERIOD_MS


def test_the_document_heartbeats_with_an_unchanged_seq_and_a_moving_ts(tmp_path):
    """TASK 149 ITEM 2, at the sink. A rewrite, and NOT a new frame."""
    path = tmp_path / "gaze.json"
    wall = [1_800_000_000.0]
    doc = pgaze.GazeDocument(str(path), clock=lambda: wall[0])
    doc.send({"type": "gaze", "ts": "t0", "target": None})
    before = json.loads(path.read_text("utf-8"))

    wall[0] += 0.25
    assert doc.heartbeat() is True
    after = json.loads(path.read_text("utf-8"))

    assert after["seq"] == before["seq"] == 1
    assert after["frames"] == before["frames"]        # byte for byte, no repeat
    assert after["ts"] > before["ts"]
    assert after["ts"] == pytest.approx(wall[0], abs=1e-3)
    # and the two counters do not pretend to be one quantity
    assert (doc.writes, doc.heartbeats) == (2, 1)
    assert doc.describe()["counters"]["frames"] == 1


def test_a_heartbeat_on_a_never_written_document_is_a_legal_envelope(tmp_path):
    """The case the whole item exists for: a process that has seen NOBODY.

    `release()` returns `None` with nothing locked, so before this there was no
    write at all and therefore no file. The envelope a heartbeat writes then
    has `seq` 0 and no frames, and it must still be a document the relay's
    `read_document` accepts -- otherwise the fix trades an absent document for
    a malformed one, which is a worse reading because it is a fault with a name
    that is not the fault.
    """
    path = tmp_path / "gaze.json"
    doc = pgaze.GazeDocument(str(path), clock=lambda: 1_800_000_000.0)
    assert doc.heartbeat() is True
    payload = json.loads(path.read_text("utf-8"))
    assert set(payload) == set(pgaze.DOCUMENT_FIELDS)
    assert (payload["seq"], payload["frames"]) == (0, [])

    from brain.body.gaze_relay import GazeRelay

    relay = GazeRelay(_NoHub(), path=path, clock=lambda: 1_800_000_000.0)
    assert relay.poll() == 0                       # nothing to push
    assert relay.counters.documents == 1           # and it PARSED
    assert relay.counters.absent == 0 and relay.counters.malformed == 0
    assert relay.last_refusal is None


class _NoHub:
    """A hub that has no clients. The relay's whole use of it is one call."""

    def broadcast_robot(self, session_id, frame):  # noqa: ARG002
        return 0, 0


def test_a_stale_tick_and_an_empty_room_both_heartbeat(tmp_path):
    """TASK 149 ITEM 2, AT THE STAGE, ON THE TWO PATHS THAT WROTE NOTHING.

    The stale tick is caveat 8's: `fresh` is False and nothing may be invented.
    The empty-room tick is the fault's own path: `select()` returns `None` and
    `release()` returns at once because nothing was locked. Neither wrote the
    document before this, and the heartbeat is one call at the end of every
    path so that neither can be the branch somebody forgot.
    """
    path = tmp_path / "gaze.json"
    mono, wall = [1000.0], [1_800_000_000.0]
    doc = pgaze.GazeDocument(str(path), clock=lambda: wall[0])
    persons = PersonsStage(_StubFaces(), clock=lambda: mono[0])
    stage = GazeStage(persons, pose=PoseReader(lambda *a: None, clock=lambda: wall[0]),
                      sink=doc, clock=lambda: mono[0], wall=lambda: wall[0])

    assert not path.exists()
    # ONE stale tick, and the document exists
    stage(FrameSlot(frame=None, fresh=False, age_s=1.0, camera="ok", camera_ok=True,
                    dark_s=0.0, frozen_s=0.0, frame_age_ms=None,
                    frame_arrived_at=wall[0]))
    assert path.exists(), "a stale tick must still keep the document alive"
    assert stage.heartbeats == 1 and stage.heartbeats_failed == 0

    # ...and the period is respected: the next tick 1 ms later writes nothing
    mono[0] += 0.001
    stage(FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok", camera_ok=True,
                    dark_s=0.0, frozen_s=0.0, frame_age_ms=7.4,
                    frame_arrived_at=wall[0]))
    assert stage.heartbeats == 1, "the heartbeat has a period, not a tick"

    # ...and one period later, with the room still empty, it writes again
    mono[0] += pgaze.HEARTBEAT_PERIOD_S
    wall[0] += pgaze.HEARTBEAT_PERIOD_S
    stage(FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok", camera_ok=True,
                    dark_s=0.0, frozen_s=0.0, frame_age_ms=7.4,
                    frame_arrived_at=wall[0]))
    assert stage.heartbeats == 2
    assert stage.releases_sent == 0, "nobody was locked; nothing to release"
    assert json.loads(path.read_text("utf-8"))["seq"] == 0
    assert stage.describe()["counters"]["heartbeats"] == 2
    assert stage.describe()["heartbeat_period_ms"] == pgaze.HEARTBEAT_PERIOD_MS
    assert stage.describe()["heartbeat_horizon_ms"] == pgaze.TARGET_TTL_MS


def test_a_sink_that_cannot_write_counts_the_heartbeat_as_failed(tmp_path):
    """The instrument must be able to fail. "I called the sink" is not "the
    file exists", and a heartbeat counter that cannot read zero would be an
    instrument downstream of the thing it judges."""
    doc = pgaze.GazeDocument(str(tmp_path / "gaze.json"))
    doc.path = "/proc/definitely-not-writable/gaze.json"
    mono = [1000.0]
    stage = GazeStage(_StubPersons(), pose=PoseReader(lambda *a: None),
                      sink=doc, clock=lambda: mono[0])
    assert stage.heartbeat() is False
    assert (stage.heartbeats, stage.heartbeats_failed) == (0, 1)
    assert doc.heartbeats == 0 and doc.errors == 1

    # and a sink with no `heartbeat` at all is counted as a failure, not
    # silently tolerated: the document it was to keep alive is not being kept.
    mono[0] += 10.0
    stage.sink = object()
    assert stage.heartbeat() is False
    assert (stage.heartbeats, stage.heartbeats_failed) == (0, 2)


class _StubPersons:
    people = None
    tracker = None


def test_the_journal_forwards_a_heartbeat_and_does_not_record_it(tmp_path):
    """E.3's pairing: a journal line with no frame in it would become a
    population of zero-latency pairs the measurement cannot exclude."""
    from perception.gaze_roundtrip import GazeJournal

    jpath = tmp_path / "gaze.jsonl"
    doc = pgaze.GazeDocument(str(tmp_path / "gaze.json"),
                             clock=lambda: 1_800_000_000.0)
    sink = GazeJournal(doc, str(jpath), clock=lambda: 1_800_000_000.0)
    assert sink.send({"type": "gaze", "ts": "t0", "target": None}) is True
    assert sink.heartbeat() is True
    assert doc.heartbeats == 1
    assert len(jpath.read_text("utf-8").strip().splitlines()) == 1, \
        "one line for the frame and none for the heartbeat"


def test_a_run_with_a_faces_path_keeps_its_gaze_document_beside_it():
    """THE HAZARD ITEM 1 CREATED, AND THE GUARD IS DERIVED NOT DECLARED.

    An armed-by-default sink means a replay would write the LIVE gaze document
    and command the robot's head from a room that is minutes old -- the same
    fault `faces_path` and `frame_path` already exist to prevent, in their own
    words: "writing a recorded frame's faces into the live `faces.json` would
    hand the robot a ROI hint for a room that is minutes old". The rule is one
    derivation and not a parameter at each call site, because `bench/35`'s two
    call sites are exactly the thing that gets forgotten.
    """
    from perception.tick import gaze_sink_path

    # the deployed path: nothing given, so the env and then the default
    assert gaze_sink_path(None, None) is None
    # a replay: beside the faces document it was given, never the live path
    derived = gaze_sink_path(None, "/tmp/perception-replay-x/faces-replay.json")
    assert derived == "/tmp/perception-replay-x/gaze-replay.json"
    assert pgaze.default_gaze_path() not in derived
    # and an explicit path still wins over both
    assert gaze_sink_path("/x/g.json", "/tmp/r/faces-replay.json") == "/x/g.json"


def test_the_document_keeps_the_edges_a_slow_relay_would_otherwise_lose(tmp_path):
    """A poll slower than the emit rate must not drop a hold or a release.

    Targets are lossy by declaration (invariant 18) and the next one is 181 ms
    away. A hold is not: losing one re-opens task 31 C.3's asterisk. So the
    document carries a window of frames and a monotonic `seq`, and a relay
    keeps a cursor.
    """
    path = tmp_path / "gaze.json"
    doc = pgaze.GazeDocument(str(path), keep=4)
    for i in range(6):
        doc.send({"type": "gaze", "ts": f"t{i}", "target": None})
    payload = json.loads(path.read_text("utf-8"))
    assert set(payload) == set(pgaze.DOCUMENT_FIELDS)
    assert payload["seq"] == 6
    assert [f["seq"] for f in payload["frames"]] == [3, 4, 5, 6]
    assert isinstance(payload["ts"], float)


def test_a_write_failure_costs_the_frame_and_not_the_tick(tmp_path):
    doc = pgaze.GazeDocument(str(tmp_path / "nope" / "x" / "gaze.json"))
    doc.path = "/proc/definitely-not-writable/gaze.json"
    assert doc.send({"type": "gaze", "ts": "t", "target": None}) is False
    assert doc.errors == 1 and doc.last_error


# ==========================================================================
# the rate deviation, recorded in code
# ==========================================================================


def test_the_contract_rate_is_not_met_and_the_module_says_so():
    """The deviation is a comparison in code, not only a paragraph.

    Contract 4.10 says 10 to 15 Hz. The measured fresh-frame rate on this box
    is 5.531 Hz (results 38 C.3, second window) and `MAX_PULL_HZ` is held
    where results 15 E.2 put it. A repeat frame would carry a fresh `ts` over
    stale pixels and corrupt exactly the quantity E.3 measures.
    """
    low, high = pgaze.CONTRACT_GAZE_HZ
    assert pgaze.MEASURED_FRESH_HZ < low
    # and the TTL is what makes the gap safe: it covers more than two of them
    gap_ms = 1000.0 / pgaze.MEASURED_FRESH_HZ
    assert pgaze.TARGET_TTL_MS / gap_ms > 2.0
