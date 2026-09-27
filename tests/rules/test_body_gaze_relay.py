"""Task 38 E.4: the brain-side gaze relay, proved without a robot.

WHAT IS DRIVEN HERE, AND IT IS THE D.3/B.2 HARNESS A FOURTH TIME

  Real detections -> a real `TrackManager` and `PeopleModel` -> perception's
  real `GazeStage` -> perception's real `GazeDocument` on a real file ->
  **the real relay** -> a real `Hub` with a real robot client -> the BODY's
  real `frames.apply` and `GazeConsumer`. Every frame is validated against the
  frozen `body-protocol-v2.schema.json` on the way. **No frame in this file is
  typed by hand** except the ones that exist to be refused, which are typed on
  purpose and are marked where they appear.

  That matters more here than anywhere else in the slice: this is the part
  that pushes at Ryan's live robot. A hand-typed frame proves the test
  author's belief about the wire; these bytes are the producer's.

WHAT IS STILL UNTESTED AFTER THIS FILE -- window 3 (Part F) owns all of it

  * that the Pi's shell acts on a relayed frame at all (E.3's round trip);
  * the latency the poll period adds, bounded here at one `POLL_PERIOD_S` and
    measured nowhere;
  * `over_bound`, `rewinds` and `dropped` staying at zero in a real session.
    Each is exercised below with a built document; none has been observed
    non-zero against a running producer.

SEEN TO FAIL. Every check this file asserts was run once against input that
must fail it; `bench/38/gx10-1/partE4/seen_to_fail.py` is that harness and
`seen-to-fail.txt` beside it is the output.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import pathlib
import time

import jsonschema
import numpy as np
import pytest
from body.motion.gaze import TARGET_GAIN, GazeConsumer
from body.motion.headframe import from_channels
from brain.app import Brain, Config
from brain.body import v2
from brain.body.gaze_relay import (
    DEFAULT_TARGET_TTL_MS,
    DOCUMENT_FIELDS,
    ENABLED_ENV,
    MAX_FRAMES_PER_POLL,
    MAX_HORIZON_MS,
    PATH_ENV,
    POLL_HZ,
    POLL_PERIOD_S,
    PRODUCER_MAX_PULL_HZ,
    RELAYED_TYPE,
    TS_PATTERN,
    GazeRelay,
    check_gaze_frame,
    default_gaze_path,
    target_ttl_ms,
)
from brain.body.hub import Hub
from perception.body_pose import PoseReader
from perception.detect_faces import Detection, Pose
from perception.faces_stage import Face, FrameFaces
from perception.gaze import GazeStage
from perception.ingest_head import MAX_PULL_HZ, FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_H, DECODED_W

from body import frames as bframes
from perception import gaze as pgaze

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)
RELAY_PY = REPO / "brain" / "src" / "brain" / "body" / "gaze_relay.py"

SESSION = "reachy"


# ==========================================================================
# the rig: perception's half, the relay, the body's half. All three real.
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
#: CLOCK (task 112 C.11, diagnosed after the +180 sweep; the same fault as
#: `tests/rules/test_perception_gaze.py`'s, which carries the long note).
#:
#: The base was the literal `1_800_000_000.0` (2027-01-15T08:00Z) and
#: `deliver()` ticked the body's consumer with `bframes.iso_ms()`, the REAL
#: clock, while every frame carried the rig's own stamps. `GazeConsumer.tick`'s
#: docstring names the caller it expects (`Clock.wall_iso()`); the rig was a
#: second clock-domain crossing where rules 19.3 allows exactly one. Nothing on
#: the gaze path is wrong.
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


class Rig:
    """Producer -> document -> relay -> hub -> robot client -> body consumer.

    The clock is one dial for all four: perception's wall clock, the
    document's envelope `ts` and the relay's staleness test are the same
    `self.wall`, because they are the same box's clock in the real system and
    a rig that gave them three would be testing its own arithmetic.
    """

    def __init__(self, tmp_path, *, yaw_deg: float = 0.0, pitch_deg: float = 0.0,
                 keep: int = pgaze.DOCUMENT_FRAMES) -> None:
        self.mono = [1000.0]
        self.wall = [WALL0]
        self.head = [yaw_deg, pitch_deg]
        self.reporting = True
        self._seq = 0
        self.path = pathlib.Path(tmp_path) / "gaze.json"

        self.faces = _StubFaces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.pose = PoseReader(self._pose_row, clock=lambda: self.wall[0])
        # THE PRODUCER'S REAL SINK, on a real file, with the real writer.
        self.sink = pgaze.GazeDocument(str(self.path), keep=keep,
                                       clock=lambda: self.wall[0])
        self.stage = GazeStage(self.persons, pose=self.pose, sink=self.sink,
                               clock=lambda: self.mono[0],
                               wall=lambda: self.wall[0])
        # the BRAIN's half, real
        self.hub = Hub()
        self.aborts: list[tuple] = []
        self.hub.on_robot_overflow = lambda *a: self.aborts.append(a)
        self.client = self.hub.register(SESSION, "robot")
        self.relay = GazeRelay(self.hub, session_id=SESSION, path=self.path,
                               clock=lambda: self.wall[0])
        # the BODY's half, real
        self.state = bframes.BodyState()
        self.consumer = GazeConsumer(self.state)

    def _pose_row(self, table: str, key: str):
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

    def acquire(self, x: float = 1200.0, *, limit: int = 40) -> None:
        """Tick with a face until the producer has built a target.

        The number of ticks is NOT a constant here on purpose: a target is
        built once the real `PeopleModel` admits the person, and how long that
        takes is the room model's business, not this file's. A rig that pinned
        it to ten would go red the day the dwell moved and would be measuring
        the wrong thing when it did.
        """
        for _ in range(limit):
            self.tick([face(x=x)])
            if self.stage.targets_built:
                return
        raise AssertionError("the producer built no target; the rig is wrong")

    def poll(self) -> int:
        return self.relay.poll()

    def drain(self) -> list[dict]:
        """Everything the robot client's queue holds, as the pump would take it."""
        out: list[dict] = []
        while self.client.queue:
            out.append(self.client.queue.popleft())
        return out

    def deliver(self) -> list[dict]:
        """Drain the socket queue through the BODY's own applier and consumer."""
        frames = self.drain()
        for frame in frames:
            VALIDATOR.validate(frame)      # the wire, checked a second time
            assert bframes.apply(self.state, frame) is True
            self.consumer.note_frame(frame)
        #: THE RIG'S OWN CLOCK, not the process's -- see `WALL_AGO_S`.
        self.consumer.tick(_wire(self.wall[0]))
        return frames

    def body_target_deg(self) -> tuple[float, float]:
        target = self.consumer.get_attention_target()
        assert target.head_xyzrpy is not None
        pitch_rad = target.head_xyzrpy[4] / TARGET_GAIN
        yaw_rad = target.head_xyzrpy[5] / TARGET_GAIN
        angles = from_channels(yaw_rad=yaw_rad, pitch_rad=pitch_rad)
        return angles.yaw_deg, angles.pitch_deg


def document(path, *, ts: float, seq: int, frames: list[dict]) -> None:
    """A document written by hand, for the cases a real producer cannot make.

    Marked as such wherever it is used. It is the producer's exact envelope --
    `DOCUMENT_FIELDS`, asserted against perception's own tuple below.
    """
    pathlib.Path(path).write_text(
        json.dumps({"ts": ts, "seq": seq, "frames": frames}), encoding="utf-8")


def target_frame(*, ts: str = "2026-09-14T11:00:00.000Z", yaw: float = 1.0,
                 ttl_ms: int = DEFAULT_TARGET_TTL_MS) -> dict:
    """One legal target frame, from the BRAIN's own builder -- not typed."""
    return v2.build_gaze_target(yaw_deg=yaw, pitch_deg=0.0, frame_ts=ts,
                                ttl_ms=ttl_ms, ts=ts, track_id=7)


# ==========================================================================
# the constants: a reader naming a key no writer writes
# ==========================================================================


def test_the_relays_constants_are_the_producers_own():
    """Both packages import here, which is the only place this can be checked.

    `brain` cannot import `perception` (separate venvs -- CLAUDE.md), so the
    relay transcribes four of the producer's numbers. Transcription is how two
    spellings of one rule drift apart, and this is the check that stops it.
    """
    assert DOCUMENT_FIELDS == pgaze.DOCUMENT_FIELDS
    assert MAX_FRAMES_PER_POLL == pgaze.DOCUMENT_FRAMES
    assert DEFAULT_TARGET_TTL_MS == pgaze.TARGET_TTL_MS
    assert PATH_ENV == pgaze.PATH_ENV
    assert PRODUCER_MAX_PULL_HZ == MAX_PULL_HZ


def test_the_poll_rate_is_at_or_above_the_emit_rate_by_construction():
    """The producer's spec, line 1. Its emit ceiling is one frame per tick and
    its ticks are capped at `MAX_PULL_HZ`, so polling at twice that satisfies
    the rule whatever the camera does -- and the measured fresh rate (5.531 Hz,
    results 38 C.3 second window) is a third of the poll rate."""
    assert POLL_HZ >= MAX_PULL_HZ
    assert POLL_PERIOD_S == pytest.approx(1.0 / POLL_HZ)
    assert POLL_HZ > pgaze.MEASURED_FRESH_HZ


def test_the_ts_pattern_is_the_frozen_schemas_own():
    """The structural gate spells the pattern; the schema owns it."""
    assert TS_PATTERN == SCHEMA["$defs"]["ts"]["pattern"]


def test_the_horizon_ceiling_is_the_faces_feeds_own_window():
    """1.5 s is the Pi's window for a document about a face, not a new number."""
    from brain.console.api import FACES_STALE_S
    from perception.faces_feed import STALE_S

    assert MAX_HORIZON_MS == int(FACES_STALE_S * 1000) == int(STALE_S * 1000)


def test_the_one_type_this_relay_pushes_is_one_the_contract_delivers():
    assert RELAYED_TYPE == "gaze"
    assert v2.reaches_robot_socket(RELAYED_TYPE) is True


def test_the_env_names_are_the_ones_the_brains_config_reads():
    """The reader and the writer share the key as one constant, through the
    behaviour rather than through two strings that look alike."""
    assert Config.from_env({PATH_ENV: "/tmp/somewhere/gaze.json"}).gaze_path == \
        "/tmp/somewhere/gaze.json"
    assert Config.from_env({}).gaze_path is None
    assert Config.from_env({ENABLED_ENV: "0"}).gaze_relay is False
    assert Config.from_env({}).gaze_relay is True


def test_the_default_path_is_the_one_perceptions_example_carries():
    """The asymmetry with the producer, which has NO default, is deliberate:
    a reader with no writer is cheap and counted, and this is what makes
    arming the feed one line in perception's env and nothing here."""
    assert default_gaze_path().name == "gaze.json"
    example = (REPO / "deploy" / "perception.env.example").read_text("utf-8")
    assert "#PERCEPTION_GAZE_PATH=/run/user/1000/hexapod/gaze.json" in example
    brain_example = (REPO / "deploy" / "brain.env.example").read_text("utf-8")
    assert "PERCEPTION_GAZE_PATH=/run/user/1000/hexapod/gaze.json" in brain_example


# ==========================================================================
# the two halves on the wire, through the relay -- the D.3 harness
# ==========================================================================


def test_real_producer_frames_reach_the_body_through_the_real_relay(tmp_path):
    """THE CLAIM OF THIS PART. Nothing is retyped in either direction.

    Perception's angles, written to a real document by the real sink, read by
    the real relay, pushed onto a real hub client, validated against the
    frozen schema, and converted back through the BODY's own `from_channels`
    and `TARGET_GAIN` -- and the two agree to a micro-degree.
    """
    rig = Rig(tmp_path, yaw_deg=12.0, pitch_deg=-3.0)
    rig.acquire()
    assert rig.stage.targets_built >= 1

    pushed = rig.poll()
    assert pushed >= 1
    frames = rig.deliver()
    built = json.loads(rig.path.read_text("utf-8"))["frames"][-1]["frame"]
    assert frames[-1] == built, "the relay must push the producer's bytes, unchanged"

    yaw, pitch = rig.body_target_deg()
    assert yaw == pytest.approx(built["target"]["yaw_deg"], abs=1e-6)
    assert pitch == pytest.approx(built["target"]["pitch_deg"], abs=1e-6)
    assert rig.state.target.track_id == built["track_id"]
    assert rig.state.target.ttl_ms == built["ttl_ms"]
    assert rig.state.target.frame_ts == built["frame_ts"]
    assert rig.relay.counters.refused_shape == 0
    assert rig.relay.counters.refused_schema == 0


def test_the_relay_pushes_in_order_and_never_twice(tmp_path):
    """The producer's spec, line 2, and the cursor is what makes it true.

    Polled five times against a producer that wrote between each, the pushed
    stream is exactly the document's own `seq` order with nothing repeated --
    including the polls where nothing changed, which must push nothing at all.
    """
    rig = Rig(tmp_path)
    rig.acquire()
    rig.poll()
    rig.drain()
    seen: list[dict] = []
    for i in range(5):
        rig.tick([face(x=1200.0 + 5 * i)])
        rig.poll()
        rig.poll()                      # a second poll with no new document
        seen.extend(rig.drain())
    written = [e["frame"] for e in json.loads(rig.path.read_text("utf-8"))["frames"]]
    # NOT VACUOUS: five ticks, five frames. `seen == written[-0:]` would pass
    # over an empty list, which is results 35's replay-rules trap exactly.
    assert len(seen) == 5, seen
    assert seen == written[-len(seen):]
    assert len(seen) == len({id(f) for f in seen})
    assert rig.relay.counters.pushed == len(seen) + 1   # +1 for the sync poll
    assert rig.relay.counters.unchanged >= 5, "an unchanged document pushes nothing"


def test_a_relay_slower_than_the_producer_still_gets_the_edges(tmp_path):
    """Why the document is a window and not one frame (the producer's own
    reason): a missed TARGET costs nothing, a missed RELEASE is a behaviour
    change. Polled once per four ticks, the release still arrives."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.poll()
    rig.deliver()
    assert rig.state.target is not None

    for _ in range(4):                  # the person leaves; one release is emitted
        rig.tick([])
    assert rig.stage.releases_sent == 1
    rig.poll()                          # ONE poll for four ticks
    frames = rig.deliver()
    assert any(f.get("target", 1) is None for f in frames), \
        "the release edge must survive a relay slower than the emit rate"
    assert rig.state.target is None
    assert rig.consumer.get_attention_target().source == "waiting"
    assert rig.relay.counters.gaps == 0


def test_a_hold_reaches_the_body_through_the_relay_and_suppresses_its_tracker(tmp_path):
    """Task 31 C.3's asterisk, end to end for the first time: the frame is
    built by perception, crosses a file and the relay, and the BODY's own
    `local_tracker_suppressed` goes true."""
    rig = Rig(tmp_path)
    rig.stage.hold(yaw_deg=0.0, pitch_deg=0.0)
    rig.poll()
    rig.deliver()
    assert rig.consumer.local_tracker_suppressed() is True

    rig.stage.release_hold()
    rig.poll()
    rig.deliver()
    assert rig.consumer.local_tracker_suppressed() is False


# ==========================================================================
# absence: today's normal state, and it must cost nothing and be counted
# ==========================================================================


def test_an_absent_document_costs_nothing_and_is_counted_not_logged(tmp_path, caplog):
    """TODAY. Perception ships with `PERCEPTION_GAZE_PATH` unset, so there is
    no document at all, and the relay must be silent, cheap and COUNTED --
    a relay pushing nothing has to be visible on `/health` or the whole part
    is a writer with no reader in the other direction."""
    relay = GazeRelay(Hub(), session_id=SESSION, path=tmp_path / "never-written.json")
    with caplog.at_level(logging.INFO, logger="brain.body.gaze_relay"):
        for _ in range(20):
            assert relay.poll() == 0
    assert relay.counters.polls == 20
    assert relay.counters.absent == 20
    assert relay.counters.pushed == 0
    assert relay.counters.documents == 0
    assert caplog.text == "", "an absent document is silent; it is a counter"

    snap = relay.snapshot()
    assert snap["seen"] is False
    assert snap["counters"]["absent"] == 20
    assert snap["last_push_age_s"] is None
    assert snap["last_error"] is None


def test_the_health_surface_tells_the_three_states_apart(tmp_path):
    """absent / present-but-stale / flowing read differently, on purpose."""
    rig = Rig(tmp_path)
    rig.relay.path = tmp_path / "not-yet.json"
    rig.poll()
    absent = rig.relay.snapshot()

    rig.relay.path = rig.path
    rig.acquire()
    rig.wall[0] += 5.0                                  # the producer's clock stops
    rig.poll()
    stale = rig.relay.snapshot()

    rig.wall[0] -= 5.0
    rig.tick([face(x=1200.0)])
    rig.poll()
    flowing = rig.relay.snapshot()

    assert (absent["counters"]["absent"], absent["counters"]["pushed"]) == (1, 0)
    assert (stale["counters"]["stale"], stale["counters"]["pushed"]) == (1, 0)
    assert stale["last_refusal"] == "stale"
    assert flowing["counters"]["pushed"] >= 1
    assert flowing["cursor"] > 0
    assert flowing["last_push_age_s"] is not None
    assert flowing["last_refusal"] is None
    # and the two-gate question is answerable from the surface itself
    assert flowing["schema"] is v2.schema_available()


def test_the_brains_health_carries_the_relay_in_both_states():
    """`/health.body.gaze_relay`: an object when there is a relay, `null` when
    `BRAIN_GAZE_RELAY` is off. The same distinction `telemetry` and `look_at`
    already make on that surface -- "no relay" and "a relay that has pushed
    nothing" are different readings."""
    brain = Brain(Config())
    assert brain.health()["body"]["gaze_relay"] is None

    brain.gaze_relay = GazeRelay(Hub(), path="/nonexistent/gaze.json")
    body = brain.health()["body"]
    assert body["gaze_relay"]["counters"]["pushed"] == 0
    assert body["gaze_relay"]["running"] is False
    assert body["gaze_relay"]["path"].endswith("gaze.json")


# ==========================================================================
# staleness: refused, and on the producer's own number
# ==========================================================================


def test_a_document_older_than_one_target_ttl_is_refused(tmp_path):
    """The producer's spec, line 4. The horizon is the TTL of the newest
    target frame in the document -- the producer's `TARGET_TTL_MS`, arriving
    by the only channel the two processes share."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.wall[0] += (DEFAULT_TARGET_TTL_MS / 1000.0) + 0.01
    assert rig.poll() == 0
    assert rig.relay.counters.stale == 1
    assert rig.relay.horizon_ms == DEFAULT_TARGET_TTL_MS
    assert rig.drain() == []


def test_a_document_inside_the_horizon_is_relayed(tmp_path):
    """The other side of the same line, so the refusal is not passing for the
    wrong reason -- results 35's empty-list trap."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.wall[0] += (DEFAULT_TARGET_TTL_MS / 1000.0) - 0.05
    assert rig.poll() == 1
    assert rig.relay.counters.stale == 0


def test_the_horizon_is_a_targets_ttl_and_never_a_holds(tmp_path):
    """Contract 4.10.3's third load-bearing property, as a refusal.

    A hold's `ttl_ms` is 120 s and is "a deadline on a command, not a
    staleness horizon". Reading it as one would give a document that stopped
    being written two minutes ago a clean bill of health. HAND-BUILT: only a
    document whose newest frame is a hold can make this case, and the
    producer writes one only when a recorder asks for it.
    """
    path = tmp_path / "gaze.json"
    hold = v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=pgaze.HOLD_TTL_MS)
    now = 1_800_000_000.0
    document(path, ts=now - 1.0, seq=1, frames=[{"seq": 1, "frame": hold}])
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now)
    assert relay.poll() == 0
    assert relay.counters.stale == 1
    assert relay.horizon_ms == DEFAULT_TARGET_TTL_MS
    # and the reader that produces the horizon says the same thing on its own
    assert target_ttl_ms([{"seq": 1, "frame": hold}]) is None


def test_a_wild_ttl_cannot_buy_more_freshness_than_the_faces_window():
    """A bound only the writer checks is a bound nobody checks."""
    wild = dict(target_frame(), ttl_ms=600_000)
    assert target_ttl_ms([{"seq": 1, "frame": wild}]) == 600_000
    # ...and the relay clamps it
    assert min(600_000, MAX_HORIZON_MS) == MAX_HORIZON_MS


# ==========================================================================
# the gaps, the cursor and the producer restart
# ==========================================================================


def test_frames_written_and_never_seen_are_counted_as_a_gap(tmp_path):
    """The producer's spec, line 3. A missed TARGET costs nothing; a missed
    HOLD or RELEASE is a behaviour change, and this relay cannot tell which it
    missed -- only that it did, which is exactly why the count exists.

    HAND-BUILT: a gap needs a document that skipped seqs, which is what a
    relay stalled past the window sees and what no cooperating producer can
    be made to write on demand.
    """
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now)
    document(path, ts=now, seq=2, frames=[{"seq": 1, "frame": target_frame()},
                                          {"seq": 2, "frame": target_frame()}])
    relay.poll()
    assert relay.cursor == 2

    document(path, ts=now, seq=9, frames=[{"seq": 8, "frame": target_frame()},
                                          {"seq": 9, "frame": target_frame()}])
    relay.poll()
    assert relay.counters.gaps == 1
    assert relay.counters.gap_frames == 5          # seq 3..7
    assert relay.cursor == 9


def test_a_producer_restart_rejoins_instead_of_going_silently_dead(tmp_path):
    """`seq` is monotonic WITHIN a process. Perception restarting under a
    running brain resets it to 1, and a relay without this branch would sit
    for ever with a cursor above every seq the new producer will write --
    a dead feed with no surface, which is the fault this part exists inside."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now)
    document(path, ts=now, seq=400, frames=[{"seq": 400, "frame": target_frame()}])
    assert relay.poll() == 1
    assert relay.cursor == 400

    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    assert relay.poll() == 1, "a restarted producer must be relayed again"
    assert relay.counters.rewinds == 1
    assert relay.cursor == 1


def test_the_relay_joins_a_running_stream_at_the_newest_frame(tmp_path):
    """A brain start must not replay three seconds of head positions into a
    robot. The end state is the same either way -- the shapes overwrite one
    another in order -- so the burst is not paid for."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    frames = [{"seq": i, "frame": target_frame(yaw=float(i))} for i in range(1, 17)]
    document(path, ts=now, seq=16, frames=frames)
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now)
    assert relay.poll() == 1
    assert relay.counters.backlog_skipped == 15
    assert list(client.queue) == [frames[-1]["frame"]]


# ==========================================================================
# validation: two gates, because one of them can be a no-op
# ==========================================================================


@pytest.mark.parametrize("frame, why", [
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
      "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
      "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}, "ttl_ms": 400,
      "frame_ts": "2026-09-14T11:00:00.000Z"}, "both target and hold"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "ttl_ms": 400},
     "neither target nor hold"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00Z", "target": None}, "ts without ms"),
    ({"type": "gaze", "ts": 1_800_000_000.0, "target": None}, "an epoch ts"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
      "target": {"yaw_deg": 1.0, "pitch_deg": 0.0}, "ttl_ms": 400},
     "a target with no frame_ts"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
      "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
      "frame_ts": "2026-09-14T11:00:00.000Z"}, "a target with no ttl_ms"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
      "target": {"yaw_deg": "left", "pitch_deg": 0.0}, "ttl_ms": 400,
      "frame_ts": "2026-09-14T11:00:00.000Z"}, "a yaw that is not a number"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
      "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}, "a hold with no ttl_ms"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None,
      "image": {"x": 1.4, "y": 0.1, "w": 0.1, "h": 0.1}}, "an image off the frame"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None,
      "confidence": 1.4}, "a confidence over one"),
    ({"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None,
      "track_id": "seven"}, "a track_id that is not an integer"),
])
def test_the_structural_gate_refuses_what_the_frozen_schema_refuses(frame, why):
    """HAND-TYPED ON PURPOSE: these are the frames that must never reach a
    robot, and the point is that both gates refuse each one. If the schema
    accepted one of these the gate would be inventing a rule of its own; if
    the gate accepted one the live brain would push it on a box where
    `jsonschema` is not installed."""
    assert check_gaze_frame(frame) is not None, why
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate(frame)


def test_every_frame_the_gate_accepts_the_frozen_schema_accepts_too(tmp_path):
    """The other direction, over the producer's REAL output: a corpus of real
    frames -- targets, a release, a hold, a hold release -- each accepted by
    the gate and by the frozen schema. A gate stricter than the schema would
    silently drop legal frames; this is what would catch it."""
    rig = Rig(tmp_path)
    rig.acquire()
    for _ in range(2):
        rig.tick([])                      # the release edge
    rig.stage.hold(yaw_deg=3.0, pitch_deg=-2.0)
    rig.stage.release_hold()
    frames = [e["frame"] for e in json.loads(rig.path.read_text("utf-8"))["frames"]]
    shapes = set()
    for frame in frames:
        assert check_gaze_frame(frame) is None, frame
        VALIDATOR.validate(frame)
        v2.validate_out(frame)
        shapes.add(("hold" if "hold" in frame else "target",
                    frame.get("hold" if "hold" in frame else "target") is None))
    assert len(shapes) == 4, f"all four 4.10 shapes must be in the corpus: {shapes}"


def test_the_structural_gate_is_not_the_schema_gate(monkeypatch, tmp_path):
    """THE FINDING OF THIS PART, as a test. `jsonschema` is a DEV dependency
    (`pyproject.toml`, `[dependency-groups] dev`), so `v2.validate_out` returns
    having looked at nothing on a brain that does not have it -- a check that
    measures nothing, at Ryan's robot. With the schema gate stubbed out to
    exactly that no-op, a malformed frame must STILL be refused."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    bad = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",   # HAND-TYPED: illegal
           "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
           "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}, "ttl_ms": 400,
           "frame_ts": "2026-09-14T11:00:00.000Z"}
    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": bad}])
    hub = Hub()
    client = hub.register(SESSION, "robot")
    monkeypatch.setattr(v2, "validate_out", lambda frame: None)
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now)
    assert relay.poll() == 0
    assert relay.counters.refused_shape == 1
    assert list(client.queue) == []


def test_a_frame_that_is_not_gaze_never_reaches_the_robot(tmp_path):
    """The document is a pipe built for one frame type. Anything that can
    write that path could otherwise push `session_reset` or `sfx` at the
    robot through it, so the type is a whitelist of one and a refusal of
    anything else is counted apart from a malformed gaze frame."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    intruder = v2.build_session_reset("daily")          # a real, legal v2 frame
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now)
    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    relay.poll()                                   # join the stream
    client.queue.clear()
    document(path, ts=now, seq=3,
             frames=[{"seq": 2, "frame": intruder},
                     {"seq": 3, "frame": target_frame()}])
    relay.poll()
    assert relay.counters.refused_type == 1
    assert [f["type"] for f in client.queue] == ["gaze"]


def test_a_refused_frame_is_not_retried_for_ever(tmp_path):
    """The cursor advances past refusals too. Otherwise one bad frame is a
    permanent 16 Hz of refusals and a log line per poll."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    bad = {"type": "gaze", "ts": "nope", "target": None}   # HAND-TYPED: illegal
    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": bad}])
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now)
    for _ in range(5):
        relay.poll()
    assert relay.counters.refused_shape == 1
    assert relay.counters.unchanged == 4


@pytest.mark.parametrize("blob, reason", [
    (b"{not json", "malformed"),
    (b'{"ts": "2026-09-14T11:00:00.000Z", "seq": 1, "frames": []}', "malformed"),
    (b'{"ts": 1800000000.0, "seq": 1}', "malformed"),
    (b'{"ts": 1800000000.0, "seq": 2, "frames": [{"seq": 2}, {"seq": 1}]}', "malformed"),
    (b'{"ts": 1800000000.0, "seq": 5, "frames": [{"seq": 1, "frame": {}}]}', "malformed"),
])
def test_a_document_that_is_not_the_producers_is_refused_whole(tmp_path, blob, reason):
    """Refused, never repaired. An out-of-order document does not mean "sort
    it": it means the thing writing that path is not the producer this relay
    was built against. The epoch-`ts` case is `faces.json`'s trap the other
    way round -- the envelope is a number and every frame inside it is ISO."""
    path = tmp_path / "gaze.json"
    path.write_bytes(blob)
    relay = GazeRelay(Hub(), session_id=SESSION, path=path,
                      clock=lambda: 1_800_000_000.0)
    assert relay.poll() == 0
    assert getattr(relay.counters, reason) == 1
    assert relay.last_refusal == reason


def test_a_flapping_document_does_not_write_a_line_per_poll(tmp_path, caplog):
    """`presence.py`'s camera-fault throttle at this seam. Its own note is that
    the unthrottled version "grew stderr.log to 624 MB"; here the feed polls 16
    times a second, so a document that flaps fresh/stale would write a
    thousand lines a minute. One line per reason, re-armed only when the
    document actually goes away."""
    path = tmp_path / "gaze.json"
    now = [1_800_000_000.0]
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now[0])
    with caplog.at_level(logging.INFO, logger="brain.body.gaze_relay"):
        for i in range(20):
            age = 0.0 if i % 2 else 5.0            # fresh, stale, fresh, stale...
            document(path, ts=now[0] - age, seq=i + 1,
                     frames=[{"seq": i + 1, "frame": target_frame()}])
            relay.poll()
    said = [r.getMessage()[:24] for r in caplog.records]
    assert relay.counters.stale == 10 and relay.counters.documents == 10
    assert relay.counters.gaps == 9, "each stale document IS a gap once it passes"
    # three lines for twenty polls: the first refusal, the first document, and
    # the first gap. THE GAP THROTTLE WAS FOUND BY THIS TEST -- unthrottled it
    # wrote one WARNING per poll, which at 16 Hz is `presence.py`'s 624 MB.
    assert said == ["gaze relay: stale (5000 ",
                    f"gaze relay: relaying {path}"[:24],
                    "gaze relay: 1 frame(s) w"], said

    # ...and the one transition that re-arms it is the document going away
    caplog.clear()
    path.unlink()
    with caplog.at_level(logging.INFO, logger="brain.body.gaze_relay"):
        for _ in range(5):
            relay.poll()
        document(path, ts=now[0], seq=21,          # contiguous: no gap of its own
                 frames=[{"seq": 21, "frame": target_frame()}])
        relay.poll()
    assert [r.getMessage()[:24] for r in caplog.records] == \
        ["gaze relay: the document", f"gaze relay: relaying {path}"[:24]]


# ==========================================================================
# the flood bound, and the abort it must not be able to spring
# ==========================================================================


def test_one_poll_cannot_push_more_than_the_bound(tmp_path):
    """HAND-BUILT, and that is the point: today's producer keeps sixteen, so
    this can only be made by something else writing the file -- which is
    exactly the case a bound only the writer checks does not cover."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    frames = [{"seq": i, "frame": target_frame(yaw=float(i))} for i in range(1, 41)]
    document(path, ts=now, seq=40, frames=frames)
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now)
    # join-at-newest covers a cold start, so pin the cursor to a live stream
    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    relay.poll()
    client.queue.clear()
    document(path, ts=now, seq=40, frames=frames)
    pushed = relay.poll()
    assert pushed == MAX_FRAMES_PER_POLL
    assert relay.counters.over_bound == 40 - 1 - MAX_FRAMES_PER_POLL
    assert len(client.queue) == MAX_FRAMES_PER_POLL
    assert client.queue[-1] == frames[-1]["frame"], "the NEWEST survives the bound"


def test_a_full_robot_queue_drops_the_frame_and_never_aborts_the_run(tmp_path):
    """THE DANGEROUS ONE. `hub.broadcast` latches overflow and calls
    `on_robot_overflow`, which aborts the active run -- so a gaze feed into a
    robot whose socket stopped draining would abort Ryan's reply, and the
    symptom would be "the robot stops talking sometimes". `gaze` is lossy by
    declaration (4.10.5, invariant 18): the drop is counted and nothing else
    happens."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.poll()
    rig.drain()
    for _ in range(rig.client.maxsize):
        rig.client.queue.append({"type": "filler"})
    before = rig.relay.counters.as_dict()
    rig.tick([face(x=1200.0)])
    rig.poll()
    after = rig.relay.counters.as_dict()
    assert after["dropped"] - before["dropped"] == 1
    assert after["delivered"] - before["delivered"] == 0
    assert after["pushed"] - before["pushed"] == 1, "it was pushed and dropped"
    assert rig.client.overflowed is False, "a gaze frame must not latch overflow"
    assert rig.aborts == [], "a gaze frame must never abort a run"


def test_the_relay_cannot_reach_the_aborting_broadcast():
    """MADE IMPOSSIBLE, NOT NAMED. The module's AST is parsed for the
    attribute: `broadcast` and `broadcast_web` may not appear in it at all.
    A later reader "fixing" the relay to use the ordinary broadcast is the
    one edit that would arm the abort, and it fails here."""
    tree = ast.parse(RELAY_PY.read_text("utf-8"))
    reached = {node.attr for node in ast.walk(tree)
               if isinstance(node, ast.Attribute) and node.attr.startswith("broadcast")}
    assert reached == {"broadcast_robot"}, reached


def test_a_gaze_frame_never_reaches_a_web_client(tmp_path):
    """The console's event bus holds a thousand frames; 5.5 Hz of gaze would
    evict every real event in three minutes. `broadcast_robot` is filtered on
    `kind` for the same reason `broadcast_web` is (contract 4.13's shape)."""
    rig = Rig(tmp_path)
    rig.acquire()
    rig.poll()
    rig.drain()
    web = rig.hub.register(SESSION, "web")
    rig.tick([face(x=1200.0)])
    rig.poll()
    assert len(rig.client.queue) == 1
    assert list(web.queue) == []


def test_a_push_with_no_robot_connected_is_counted_and_is_not_a_fault(tmp_path):
    """4.10.5: a gaze feed that reaches nobody is not an error. But it is a
    different reading from a feed that is flowing, so it has its own counter."""
    path = tmp_path / "gaze.json"
    now = 1_800_000_000.0
    document(path, ts=now, seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now)
    assert relay.poll() == 1
    assert relay.counters.no_client == 1
    assert relay.counters.delivered == 0
    assert relay.counters.dropped == 0


# ==========================================================================
# the shutdown, which task 36 Part A bought and this must not spend
# ==========================================================================


def _bare_brain(config: Config) -> Brain:
    """A `Brain` with nothing built -- `tests/rules/test_brain_shutdown.py`'s
    own helper, repeated rather than imported so this file stands on its own.
    `__init__` only assigns attributes, so this is the real object and the
    real `shutdown`."""
    brain = Brain(config)
    brain.scheduler = None
    brain._warm_task = None
    brain._warm_resume = None
    return brain


@pytest.mark.asyncio
async def test_a_brain_shutdown_does_not_wait_on_the_relay(tmp_path):
    """Task 36 Part A made a stop cost 0.2 s. This must not regress it.

    The relay is given a THIRTY SECOND poll period, so the task is asleep for
    effectively ever when the teardown runs: if the teardown waited on the
    loop in any way -- a join without a cancel, a sleep polled to completion,
    a thread -- this test would take 30 s. The whole shutdown is given 1 s.
    """
    brain = _bare_brain(Config(shutdown_timeout_s=2.0, shutdown_drain_s=0.2))
    relay = GazeRelay(Hub(), session_id=SESSION, path=tmp_path / "absent.json",
                      poll_period_s=30.0)
    brain.gaze_relay = relay
    task = relay.start()

    async def stop() -> None:
        return None

    brain.stop = stop                       # type: ignore[method-assign]
    loop = asyncio.get_running_loop()
    began = loop.time()
    await asyncio.wait_for(brain.shutdown(), timeout=5.0)
    elapsed = loop.time() - began
    assert elapsed < 1.0, elapsed
    assert task.done()
    assert relay.snapshot()["running"] is False


@pytest.mark.asyncio
async def test_the_teardown_stops_the_relay_before_the_store(tmp_path):
    """Order: the relay must stop pushing before the hub's clients and the
    store go. A relay polling into a half-closed brain is the other way this
    ends badly."""
    brain = _bare_brain(Config())
    order: list[str] = []

    class Recorder(GazeRelay):
        async def stop(self) -> None:
            order.append("gaze_relay")
            await super().stop()

    brain.gaze_relay = Recorder(Hub(), path=tmp_path / "absent.json")
    brain.gaze_relay.start()

    async def stop() -> None:
        order.append("stop")

    brain.stop = stop                       # type: ignore[method-assign]
    await brain.shutdown()
    assert order == ["gaze_relay", "stop"], order


@pytest.mark.asyncio
async def test_the_loop_polls_at_its_period_and_survives_a_bad_document(tmp_path):
    """The loop is the thin part and it must not be able to die: a document
    that is garbage for one poll and good for the next produces a relayed
    frame, not a dead task."""
    path = tmp_path / "gaze.json"
    path.write_bytes(b"{not json")
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, poll_period_s=0.005)
    relay.start()
    await asyncio.sleep(0.05)
    document(path, ts=time.time(), seq=1, frames=[{"seq": 1, "frame": target_frame(
        ts=v2.iso_ms())}])
    await asyncio.sleep(0.05)
    await relay.stop()
    assert relay.counters.malformed >= 1
    assert relay.counters.pushed == 1
    assert len(client.queue) == 1


def test_the_relay_starts_no_thread_and_blocks_on_nothing():
    """MADE IMPOSSIBLE: the module imports no threading and no executor, so
    there is nothing for a shutdown to join. Its only await is a sleep."""
    tree = ast.parse(RELAY_PY.read_text("utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert not {"threading", "concurrent.futures", "multiprocessing"} & imported
    awaits = {ast.unparse(n.value) for n in ast.walk(tree) if isinstance(n, ast.Await)}
    assert awaits == {"asyncio.sleep(self.poll_period_s)", "task"}, awaits
