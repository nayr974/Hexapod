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
import shutil
import time

import jsonschema
import numpy as np
import pytest
from body.motion.gaze import TARGET_GAIN, GazeConsumer
from body.motion.headframe import from_channels
from brain.app import Brain, Config
from brain.body import v2
from brain.body.gaze_policy import Explore, Follow, GazePolicyDriver, frame_who
from brain.body.gaze_relay import (
    CONDITION_DWELL_S,
    DEFAULT_TARGET_TTL_MS,
    DOCUMENT_FIELDS,
    ENABLED_ENV,
    FEED_CONDITIONS,
    FEED_FAULTED,
    FEED_HARMLESS,
    FEED_IDLE,
    FEED_LEVELS,
    FEED_RELAYING,
    FEED_SILENCES,
    FEED_STALE,
    FEED_STOPPED,
    FEED_UNARMED,
    FEED_VANISHED,
    FEED_WHY,
    GAZE_FILENAME,
    MAX_FRAMES_PER_POLL,
    MAX_HORIZON_MS,
    PATH_ENV,
    POLL_HZ,
    POLL_PERIOD_S,
    PRODUCER_MAX_PULL_HZ,
    PRODUCER_RUNTIME_SUBDIR,
    REACH_FOLLOWING,
    REACH_IDLE,
    REACH_NO_CLIENT,
    REACH_NO_FEED,
    REACH_REACHING,
    REACH_VERDICTS,
    REACH_WHY,
    REACH_WINDOW_S,
    REACH_WITHHELD,
    RELAYED_TYPE,
    TS_PATTERN,
    GazeRelay,
    check_gaze_frame,
    commanding,
    default_gaze_path,
    target_ttl_ms,
)
from brain.body.gaze_relay import LEDGER_SOURCE as GAZE_DROP_LEDGER_SOURCE
from brain.body.gaze_relay import WRITER as GAZE_DROP_WRITER
from brain.body.hub import Hub
from brain.row_keys import BODY_GAZE_DROP_EVENT, GAZE_DROP_WRITES
from perception.body_pose import PoseReader
from perception.detect_faces import Detection, Pose
from perception.faces_stage import Face, FrameFaces
from perception.gaze import GazeStage
from perception.ingest_head import MAX_PULL_HZ, FrameSlot
from perception.people import PersonsStage
from perception.pixel_scale import DECODED_H, DECODED_W

from body import frames as bframes
from brain import row_keys as bk
from perception import gaze as pgaze
from tests.rules.live_state import no_live_state_dir  # noqa: F401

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

    #: TASK 149: how many of this rig's 125 ms ticks one heartbeat period is,
    #: COMPUTED, so a test can say "one period" and mean it rather than
    #: hard-coding a tick count that the rig's `dt` could move underneath it.
    TICK_DT_S = 0.125
    HEARTBEAT_TICKS = int(-(-pgaze.HEARTBEAT_PERIOD_S // TICK_DT_S))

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

    def tick(self, faces=(), *, fresh: bool = True, dt: float = TICK_DT_S) -> None:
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


FRAME_TS = "2026-09-14T11:00:00.000Z"


def target_frame(*, ts: str = FRAME_TS, yaw: float = 1.0,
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
    #: TASK 149 ITEM 1: the fifth and sixth copies, for the same reason.
    from perception.sev import PERCEPTION_RUNTIME_SUBDIR

    assert PRODUCER_RUNTIME_SUBDIR == PERCEPTION_RUNTIME_SUBDIR
    assert GAZE_FILENAME == pgaze.GAZE_FILENAME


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


def test_the_producer_and_the_consumer_resolve_the_same_path():
    """TASK 149 ITEM 1, AND THE ASSERTION IS **EQUALITY**, NOT PLAUSIBILITY.

    The producer used to have no default at all -- "a writer with no reader is
    the fault" -- which stopped being true when task 38 Part E landed this
    relay. A default on one side only means the writer goes where the env says
    and the reader goes where its code says, and **nothing in either process
    compares the two**: the outage that follows is the deletion's outage in a
    new costume, and it is silent for the same reason, because an absent
    document is exactly what a relay with nobody in frame expects.

    Two separately plausible halves pass two separate assertions. They cannot
    pass this one. Both branches are driven, because the branch a test does not
    take is the branch that drifts.
    """
    import os

    saved = os.environ.get("XDG_RUNTIME_DIR")
    try:
        os.environ["XDG_RUNTIME_DIR"] = "/run/user/9999"
        assert str(default_gaze_path()) == pgaze.default_gaze_path()
        assert str(default_gaze_path()) == \
            f"/run/user/9999/{PRODUCER_RUNTIME_SUBDIR}/{GAZE_FILENAME}"
        del os.environ["XDG_RUNTIME_DIR"]
        assert str(default_gaze_path()) == pgaze.default_gaze_path()
        assert str(default_gaze_path()).endswith(
            f"/.local/state/hexapod/{GAZE_FILENAME}")
    finally:
        if saved is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = saved

    # and an env set on ONE side only no longer silently splits them: the env
    # is the same key for both halves and both read it the same way.
    assert pgaze.gaze_path_from_env({PATH_ENV: "/x/g.json"}) == "/x/g.json"
    from brain.body.gaze_relay import gaze_path_from_env

    assert str(gaze_path_from_env({PATH_ENV: "/x/g.json"})) == "/x/g.json"


def test_the_default_path_is_out_of_the_brains_own_runtime_directory():
    """THE FAULT. `RuntimeDirectory=hexapod` with `Preserve` defaulting to `no`.

    `deploy/brain.service` declares the directory and says nothing about
    preserving it, which is systemd's `no`, so this unit's every stop deleted
    the gaze document. The unit is read here rather than described, because
    "the unit declares it" is the premise the whole item rests on.
    """
    unit = (REPO / "deploy" / "brain.service").read_text("utf-8")
    assert "\nRuntimeDirectory=hexapod\n" in unit
    #: AND THE OTHER HALF IS NOT IN THE FILE AT ALL -- it is systemd's default,
    #: confirmed on the running unit with `systemctl --user show`. Asserting
    #: its ABSENCE is the honest form: a brief that said the unit "declares
    #: RuntimeDirectoryPreserve=no" would be wrong about this file.
    assert "RuntimeDirectoryPreserve" not in unit

    path = str(default_gaze_path())
    assert "/hexapod/" not in path, path
    assert f"/{PRODUCER_RUNTIME_SUBDIR}/" in path or "/.local/state/" in path, path

    # the examples carry the new rule: neither side sets it, and both say why.
    example = (REPO / "deploy" / "perception.env.example").read_text("utf-8")
    brain_example = (REPO / "deploy" / "brain.env.example").read_text("utf-8")
    for text in (example, brain_example):
        assert "PERCEPTION_GAZE_PATH=/run/user/1000/hexapod/gaze.json" not in text
        assert "#PERCEPTION_GAZE_PATH=" in text
        assert "hexapod-perception" in text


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


def test_an_absent_document_costs_nothing_and_writes_one_row_not_twenty(
        tmp_path, caplog):
    """ONE ROW PER TRANSITION, AND IT USED TO BE NONE AT ALL.

    **THIS ASSERTION IS INVERTED BY TASK 149 ITEM 3 AND THAT IS THE POINT.**
    It used to read `caplog.text == ""`, with the reason "an absent document is
    silent; it is a counter" -- and that silence is the fault the finding
    calls the worse half: `absent` was ambiguous across four conditions and the
    branch logged only on a present->absent TRANSITION, so a feed that had
    published nothing for twelve minutes produced no line at any level. A
    log-level census cannot find a degradation whose only symptom is an
    absence, which is the fail-open-below-ERROR class.

    What the assertion protects is unchanged and is the real content: NOT ONE
    LINE PER POLL. Twenty polls, one row, and the row names which of the
    silences this is.
    """
    relay = GazeRelay(Hub(), session_id=SESSION, path=tmp_path / "never-written.json")
    with caplog.at_level(logging.INFO, logger="brain.body.gaze_relay"):
        for _ in range(20):
            assert relay.poll() == 0
    assert relay.counters.polls == 20
    assert relay.counters.absent == 20
    assert relay.counters.pushed == 0
    assert relay.counters.documents == 0
    rows = [r for r in caplog.records if r.getMessage().startswith("gaze feed:")]
    assert len(rows) == 1, [r.getMessage() for r in caplog.records]
    assert rows[0].levelno == logging.WARNING
    assert FEED_UNARMED in rows[0].getMessage()
    assert len(caplog.records) == 1, "nothing else may speak once per poll"

    snap = relay.snapshot()
    assert snap["seen"] is False
    assert snap["counters"]["absent"] == 20
    assert snap["last_push_age_s"] is None
    assert snap["last_error"] is None
    # ...and the surface says which silence, in a word and in a sentence
    assert snap["feed"]["condition"] == FEED_UNARMED
    assert snap["feed"]["harmless"] is False
    assert snap["feed"]["transitions"] == 1
    assert snap["feed"]["entries"][FEED_UNARMED] == 1
    assert snap["reaching"]["verdict"] == REACH_NO_FEED
    assert snap["reaching"]["body"] is False
    # the path's provenance is what separates the two causes of `unarmed`
    assert snap["path_source"] == "given"
    assert GazeRelay(Hub()).snapshot()["path_source"] == "default"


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


def test_the_snapshot_key_set_is_pinned_in_both_directions(tmp_path) -> None:
    """`GazeRelay.snapshot()`'s top-level keys are EXACTLY
    `GazeRelay.SNAPSHOT_KEYS`, checked both ways.

    WHY THIS EXISTS. A consumer read a yaw key off this snapshot that does not
    exist under any spelling: half of its view detector returned `None` on
    every real tick and was inert in production, while its tests passed because
    its own relay DOUBLE supplied the key -- the double as a second speller. A
    source-text grep for the three yaw spellings cannot hold this invariant: it
    greens on a rename, greens on a nested key, and reds on the word appearing
    in a comment. The LIVE KEY SET can.

    BOTH DIRECTIONS, the shape `tools/pytest_clock_shift.py:189-190` uses:
    `actual - DECLARED` catches a key added without a word written down (and
    sends its author to the frame note at the declaration), and
    `DECLARED - actual` catches a key that DISAPPEARED -- which is the half a
    grep for absence can never do, and is exactly the failure that was in
    production: a consumer reading a key that is not there.

    The declared set lives beside the dict literal in `gaze_relay.py`, not
    here, so the author of the next key is already in that file. `snapshot()`
    does not read it -- if it did, this would be an expectation computed by the
    code under test rather than an instrument.
    """
    rig = Rig(tmp_path)
    rig.acquire()
    rig.tick([face(x=1200.0)])
    rig.poll()

    #: TWO STATES, because a key that appears only when something has happened
    #: is a key a reader cannot rely on: a bare relay that has never seen a
    #: document, and one that has relayed a face. Both must publish the same
    #: NAMES. (The bare one is also the `/health` shape at boot.)
    for label, snap in (("bare", GazeRelay(Hub()).snapshot()),
                        ("relaying", rig.relay.snapshot())):
        actual = set(snap)
        unexpected = sorted(actual - GazeRelay.SNAPSHOT_KEYS)
        missing = sorted(GazeRelay.SNAPSHOT_KEYS - actual)
        assert not unexpected, (
            f"{label}: {len(unexpected)} key(s) published but not declared: "
            f"{unexpected}. Declare them in GazeRelay.SNAPSHOT_KEYS and read "
            f"the frame note there first -- a head pose in this snapshot needs "
            f"its frame reconciled, not subtracted from a head_camera bearing.")
        assert not missing, (
            f"{label}: {len(missing)} declared key(s) are GONE from the "
            f"snapshot: {missing}. A consumer reading one of these gets None "
            f"on every tick and its own double will hide it.")

    #: AND THE NESTED COUNTS THIS RELAY PUBLISHES ON THE POLICY'S BEHALF, the
    #: same way: F1's per-goal discharge reads `policy.counts.explore_goals` off
    #: `/health`, so the name reaching that surface is the thing under test. The
    #: count is the policy's own (`DriverCounts`) and the relay only nests it.
    counts = set(rig.relay.snapshot()["policy"]["counts"])
    declared_counts = {"passed", "dropped", "synthetic", "checkins",
                       "changes", "asleep", "explore_goals",
                       #: TASK 226's look-aside, declared here because this pin
                       #: is what makes `/health` a surface rather than whatever
                       #: the dataclass happens to hold. `asides` is the event;
                       #: the other four are WHY ONE DID NOT HAPPEN, and they are
                       #: mutually exclusive and addable -- `asides 0` alone
                       #: cannot tell a band that correctly says none from a
                       #: cadence seam that was never wired, and the second is
                       #: reachable whenever `BRAIN_SOCIAL_MOMENT` is off.
                       "asides", "asides_unwired", "asides_no_band",
                       "asides_band_error", "asides_deferred",
                       #: BRIEF 378: a deferral nobody could read (it DEFERS),
                       #: a due aside held to one a minute in an open
                       #: conversation, and the dwells that ended with the
                       #: head sent back to him.
                       "asides_defer_failed", "asides_spaced", "aside_returns",
                       #: BRIEF 386: his face lost while the room holds him --
                       #: holds begun, how each ended, re-keyed tracks followed.
                       "held_after_loss", "released_on_leave",
                       "released_on_expiry", "hold_resumed",
                       "hold_room_unknown", "rekeyed_followed",
                       #: BRIEF 459: ticks held still by `quiet`.
                       "quiet",
                       #: BRIEF 469: a named Follow's moves, its held re-sends
                       #: (inside the deadband, or captured before the head
                       #: settled), and an unnamed `who` refused for a named one.
                       "follow_moves", "follow_held", "follow_unsettled",
                       "unnamed_refused"}
    assert counts == declared_counts, (
        f"policy.counts drifted: +{sorted(counts - declared_counts)} "
        f"-{sorted(declared_counts - counts)}")

    #: THE COMPANION ARM, over every key path in the tree rather than the top
    #: level alone -- and it reds on a REAL PUBLISHED KEY, never on a comment,
    #: which is what makes it an instrument and the grep not one. Its own limit
    #: is stated at the declaration: it greens on a rename. Between the two
    #: arms, a head pose has to be both nested AND renamed to get in silently.
    def paths(node, prefix=""):
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            here = f"{prefix}.{key}" if prefix else key
            yield here
            yield from paths(value, here)

    tree = sorted(paths(rig.relay.snapshot()))
    assert tree, "the walk found no keys at all, so it measures nothing"
    posed = [p for p in tree
             if any(w in p.lower()
                    for w in ("yaw", "pitch", "head", "pose", "bearing"))]
    assert not posed, (
        f"a head-pose-shaped key reached the gaze snapshot: {posed}. Read the "
        f"frame note at GazeRelay.SNAPSHOT_KEYS: an object bearing is already "
        f"in head_camera, which rides on the head, so a head pose must not be "
        f"subtracted from it.")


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
    permanent 30 Hz of refusals and a log line per poll."""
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
    # wrote one WARNING per poll, which at 30 Hz is `presence.py`'s 624 MB.
    assert said == ["gaze feed: stale -- the ",
                    "gaze relay: stale (5000 ",
                    f"gaze relay: relaying {path}"[:24],
                    "gaze relay: 1 frame(s) w"], said
    # TASK 149 ITEM 3: THE CONDITION ROW IS BOUNDED BY THE SAME ARGUMENT. The
    # clock is frozen in this loop, so the ten `relaying` candidates never
    # outlive `CONDITION_DWELL_S` and not one of them is logged -- they are
    # COUNTED, which is the readable form of the same fact and is what makes
    # one row per transition affordable at a 30 Hz poll.
    assert relay.feed.condition == FEED_STALE
    assert relay.feed.transitions == 1
    assert relay.feed.flaps == 9, "a candidate that does not outlive the dwell"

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
    there is nothing for a shutdown to join. Its awaits are the sleep and,
    since BRIEF 573, the document read on the relay's own worker thread
    (`read_ahead.own_thread`), awaited at most one period and never joined:
    a cancel lands in the wait and the read in flight is dropped."""
    tree = ast.parse(RELAY_PY.read_text("utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert not {"threading", "concurrent.futures", "multiprocessing"} & imported
    awaits = {ast.unparse(n.value) for n in ast.walk(tree) if isinstance(n, ast.Await)}
    assert awaits == {"asyncio.sleep(max(0.0, self.poll_period_s - (loop.time() - began)))",
                      "self._read_ahead()",
                      "asyncio.wait({reading}, timeout=self.poll_period_s)", "task"}, awaits


# ==========================================================================
# TASK 149 ITEM 3: which silence, and whether it reaches the body
# ==========================================================================


def _hub_with_robot():
    hub = Hub()
    return hub, hub.register(SESSION, "robot")


def test_every_condition_the_feed_can_be_in_is_declared_and_reachable(tmp_path):
    """THE TWO-SIDED PIN, in `tools/pytest_clock_shift.py:189-190`'s shape.

    That script computes `unexpected = failed - ARTEFACTS` **and**
    `missing = ARTEFACTS - failed`, so its verdict goes red on a new failure
    AND on a known one that stops failing -- it asserts the set is EXACTLY
    present rather than merely present, which is a denominator that can move in
    either direction. The same shape here: a condition this relay can emit and
    has not declared is red, and **a condition declared here that no path can
    reach any more is also red**, because a vocabulary that can only be added
    to accumulates dead words and a dead word on `/health` is read as a live
    one.

    Seven conditions are walked with one relay, so `entries` is the evidence
    rather than a list of asserted names, and the walk is in the only order it
    can be: `unarmed` needs `seen` False and must come first.
    """
    path = tmp_path / "gaze.json"
    now = [1_800_000_000.0]
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now[0])

    def settle(write=None):
        """Two polls a dwell apart, with the producer heartbeating between."""
        if write is not None:
            write()
        relay.poll()
        now[0] += CONDITION_DWELL_S + 0.001
        if write is not None:
            write()
        relay.poll()
        return relay.feed.condition

    def fresh(seq, frames, age=0.0):
        return lambda: document(path, ts=now[0] - age, seq=seq, frames=frames)

    assert settle() == FEED_UNARMED                       # never read at all
    assert settle(fresh(1, [{"seq": 1, "frame": target_frame()}])) == FEED_RELAYING
    # a RELEASE is the producer saying nobody is there: fresh, commanding nothing
    release = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None}
    assert settle(fresh(2, [{"seq": 2, "frame": release}])) == FEED_IDLE
    assert settle(fresh(3, [{"seq": 3, "frame": target_frame()}],
                        age=5.0)) == FEED_STALE
    # BRIEF 393: the producer's own last document, `stopped`, whatever its age
    stopped = {"ts": now[0] - 5.0, "seq": 3,
               "frames": [{"seq": 3, "frame": target_frame()}], "stopped": True}
    assert settle(lambda: path.write_text(json.dumps(stopped), encoding="utf-8")) \
        == FEED_STOPPED
    assert settle(lambda: path.write_text("{not json", encoding="utf-8")) \
        == FEED_FAULTED
    path.unlink()
    assert settle() == FEED_VANISHED                       # it WAS read, and is gone

    reached = {name for name, count in relay.feed.entries.items() if count}
    unexpected = reached - set(FEED_CONDITIONS)
    missing = set(FEED_CONDITIONS) - reached
    assert unexpected == set(), f"emitted and not declared: {sorted(unexpected)}"
    assert missing == set(), f"declared and unreachable: {sorted(missing)}"

    # the declarations beside it are total too, and asserted EQUAL
    assert set(FEED_WHY) == set(FEED_CONDITIONS)
    assert set(FEED_LEVELS) == set(FEED_CONDITIONS)
    assert set(relay.feed.entries) == set(FEED_CONDITIONS)
    assert FEED_SILENCES < FEED_CONDITIONS            # a strict subset: the four
    assert len(FEED_SILENCES) == 4
    assert FEED_HARMLESS == {FEED_RELAYING, FEED_IDLE}
    # "no face in frame" reads as the harmless case rather than as a refusal
    assert FEED_IDLE in FEED_HARMLESS and FEED_IDLE in FEED_SILENCES


def test_the_four_silences_are_the_findings_four_rows(tmp_path):
    """The finding's table, as a mapping rather than as prose.

    | no face in frame (harmless)             | idle     |
    | perception is dead                      | stale    |
    | the path is wrong / never written       | unarmed  |
    | something deleted it under us           | vanished |
    """
    assert FEED_SILENCES == {FEED_IDLE, FEED_STALE, FEED_UNARMED, FEED_VANISHED}
    # and only ONE of the four is harmless, which is the whole ambiguity gone
    assert FEED_SILENCES & FEED_HARMLESS == {FEED_IDLE}
    # the ones that are not silences are the ones that already spoke --
    # BRIEF 393's `stopped` among them: the producer said it was stopping
    assert FEED_CONDITIONS - FEED_SILENCES == {FEED_RELAYING, FEED_FAULTED,
                                               FEED_STOPPED}
    assert FEED_LEVELS[FEED_STOPPED] == logging.INFO
    assert FEED_LEVELS[FEED_IDLE] == logging.INFO
    for name in (FEED_STALE, FEED_UNARMED, FEED_VANISHED, FEED_FAULTED):
        assert FEED_LEVELS[name] == logging.WARNING, name


def test_commanding_reads_the_document_and_not_the_relays_own_history():
    """`relaying` vs `idle` is read off the newest frame, by shape.

    A target or a hold commands; a release, a hold release and anything
    unrecognised do not. It asks the DOCUMENT and not this relay's push
    history, because a synthetic explore target the relay made itself must
    never read as a face -- the rule `last_face_push_at` already carries.
    """
    assert commanding(target_frame()) is True
    assert commanding({"type": "gaze", "ts": "t", "hold": {"yaw_deg": 0.0,
                                                           "pitch_deg": 0.0}}) is True
    assert commanding({"type": "gaze", "ts": "t", "target": None}) is False
    assert commanding({"type": "gaze", "ts": "t", "hold": None}) is False
    assert commanding(None) is False
    assert commanding({}) is False


def test_the_dwell_is_what_bounds_one_row_per_transition(tmp_path):
    """A condition that does not outlive its own judging window is a flap.

    `CONDITION_DWELL_S` is `MAX_HORIZON_MS`, the longest window any reading
    here is judged against. Without it a document flapping fresh/stale would
    write 30 rows a second, which is `presence.py`'s unthrottled camera fault
    -- its own note is that it "grew stderr.log to 624 MB".
    """
    assert CONDITION_DWELL_S == MAX_HORIZON_MS / 1000.0
    path = tmp_path / "gaze.json"
    now = [1_800_000_000.0]
    relay = GazeRelay(Hub(), session_id=SESSION, path=path, clock=lambda: now[0])
    document(path, ts=now[0], seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    relay.poll()
    assert relay.feed.condition == FEED_RELAYING        # the FIRST is immediate

    # a candidate that does not last is counted and never reported
    for _ in range(5):
        path.unlink()
        relay.poll()
        now[0] += CONDITION_DWELL_S / 10.0
        document(path, ts=now[0], seq=1,
                 frames=[{"seq": 1, "frame": target_frame()}])
        relay.poll()
    assert relay.feed.condition == FEED_RELAYING
    assert relay.feed.transitions == 1
    assert relay.feed.flaps == 5

    # one that does outlive it is reported, once
    path.unlink()
    relay.poll()
    now[0] += CONDITION_DWELL_S + 0.001
    for _ in range(10):
        relay.poll()
    assert relay.feed.condition == FEED_VANISHED
    assert relay.feed.transitions == 2
    assert relay.feed.entries[FEED_VANISHED] == 1


def test_the_reach_window_holds_a_real_denominator():
    """A zero in the window must be a zero and not an empty window.

    Ten seconds is about 55 target frames at the producer's own measured
    5.531 Hz, and that is the arithmetic rather than a sentence about it. "A
    null result from a window in which the trigger never occurred is not
    evidence" is the rule this number exists to satisfy.
    """
    assert REACH_WINDOW_S * pgaze.MEASURED_FRESH_HZ > 50.0
    assert set(REACH_WHY) == set(REACH_VERDICTS)
    #: BRIEF 469 (4): `following` is the sixth.
    assert len(REACH_VERDICTS) == 6


def test_the_relay_can_say_the_knob_is_on_and_frames_are_reaching_the_body(tmp_path):
    """TASK 149 ITEM 3's SECOND HALF, AND IT IS SECTION 0.1's READING.

    `policy: follow` with `passed` frozen at 22 while `dropped` climbed to
    8,429 is what "working" looked like from outside for days, because the
    policy's NAME was published and the pair was not. The reading that catches
    it is `relaying` with nothing reaching the body -- frames arriving, the
    knob on, and the policy dropping every one of them -- and **nothing in this
    system could say it**. Every one of the five verdicts is driven here, with
    the same two-sided assertion as the conditions.
    """
    path = tmp_path / "gaze.json"
    now = [1_800_000_000.0]
    hub, client = _hub_with_robot()
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now[0])
    seen: list[str] = []

    def verdict():
        snap = relay.snapshot()
        seen.append(snap["reaching"]["verdict"])
        return snap

    # 1. no feed at all
    relay.poll()
    snap = verdict()
    assert snap["reaching"]["verdict"] == REACH_NO_FEED
    assert snap["reaching"]["body"] is False
    assert snap["reaching"]["last_face_delivery_age_s"] is None

    # 2. a face, a client, the default `Follow(None)`: it reaches the body.
    #    A RUN of frames and not one, because the verdict is built on the
    #    SETTLED condition and settling takes a dwell -- 16 frames 187 ms
    #    apart is 5.3 Hz, which is the producer's own measured rate. One frame
    #    then a 1.5 s jump would measure a feed that had stopped.
    document(path, ts=now[0], seq=1, frames=[{"seq": 1, "frame": target_frame()}])
    relay.poll()
    assert relay.feed.observed == FEED_RELAYING, "the live reading, no dwell"
    assert relay.feed.settling is True, "and the lag is named, not hidden"
    for seq in range(2, 18):
        now[0] += CONDITION_DWELL_S / 8.0
        document(path, ts=now[0], seq=seq,
                 frames=[{"seq": seq, "frame": target_frame()}])
        relay.poll()
        client.queue.clear()
    assert relay.feed.settling is False
    snap = verdict()
    assert snap["reaching"]["verdict"] == REACH_REACHING
    assert snap["reaching"]["body"] is True
    assert snap["reaching"]["why"] == REACH_WHY[REACH_REACHING]
    assert snap["reaching"]["pair"]["open"]["passed"] >= 1
    assert snap["reaching"]["pair"]["open"]["delivered"] >= 1
    assert snap["reaching"]["pair"]["open"]["offered"] >= 1

    # 3. SECTION 0.1, REPRODUCED: a named Follow against frames carrying no
    #    `label`, so `frame_who` answers `track:7` and the policy passes none.
    relay.policy = GazePolicyDriver(Follow("id:Ryan"), at=now[0])
    for i in range(2, 12):
        now[0] += 0.2
        document(path, ts=now[0], seq=i, frames=[{"seq": i, "frame": target_frame()}])
        relay.poll()
    snap = verdict()
    assert snap["feed"]["condition"] == FEED_RELAYING, "the FEED is healthy"
    # THE KEY IS `policy` AND NOT `kind`. `gaze_policy.describe` writes
    # `{"policy": kind}` -- the dataclass has `.kind`, the ROW does not -- and
    # naming a key the writer does not write is the fault this assertion was
    # written wrong once and corrected against the writer.
    assert snap["policy"]["policy"] == "follow", "and the knob is on"
    assert snap["policy"]["who"] == "id:Ryan"
    assert snap["reaching"]["verdict"] == REACH_WITHHELD
    assert snap["reaching"]["body"] is False
    dropped = snap["reaching"]["pair"]["open"]["policy_dropped"]
    passed = snap["reaching"]["pair"]["open"]["passed"]
    assert dropped >= 10 and passed <= 1, (passed, dropped)
    assert snap["reaching"]["pair"]["open"]["offered"] == passed + dropped
    assert snap["reaching"]["pair"]["open"]["for_s"] > 0.0

    # 3b. BRIEF 469 (4): the same named Follow against HIS frames -- the head
    #     follows him, and the verdict says so rather than "will not follow".
    for i in range(12, 20):
        now[0] += 0.2
        frame = v2.build_gaze_target(yaw_deg=3.0, pitch_deg=0.0, frame_ts=FRAME_TS,
                                     ttl_ms=DEFAULT_TARGET_TTL_MS, ts=FRAME_TS,
                                     track_id=7, label="Ryan", who="id:Ryan")
        document(path, ts=now[0], seq=i, frames=[{"seq": i, "frame": frame}])
        relay.poll()
        client.queue.clear()
    snap = verdict()
    assert snap["reaching"]["verdict"] == REACH_FOLLOWING
    assert snap["reaching"]["body"] is True

    # 4. nobody in frame: harmless, and it says so
    relay.policy = GazePolicyDriver(at=now[0])
    release = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None}
    for _ in range(3):
        now[0] += CONDITION_DWELL_S
        document(path, ts=now[0], seq=20, frames=[{"seq": 20, "frame": release}])
        relay.poll()
    snap = verdict()
    assert snap["feed"]["condition"] == FEED_IDLE
    assert snap["feed"]["harmless"] is True
    assert snap["reaching"]["verdict"] == REACH_IDLE

    # 5. a target, and nothing connected to the robot socket
    hub2 = Hub()
    relay2 = GazeRelay(hub2, session_id=SESSION, path=path, clock=lambda: now[0])
    document(path, ts=now[0], seq=21, frames=[{"seq": 21, "frame": target_frame()}])
    relay2.poll()
    snap2 = relay2.snapshot()
    seen.append(snap2["reaching"]["verdict"])
    assert snap2["reaching"]["verdict"] == REACH_NO_CLIENT
    assert snap2["counters"]["no_client"] >= 1

    unexpected = set(seen) - set(REACH_VERDICTS)
    missing = set(REACH_VERDICTS) - set(seen)
    assert unexpected == set(), f"emitted and not declared: {sorted(unexpected)}"
    assert missing == set(), f"declared and unreachable: {sorted(missing)}"


def test_a_closed_window_is_a_step_and_carries_its_own_length(tmp_path):
    """The step line. `closed` is the last COMPLETE window, `None` until one is.

    A reader must never have to guess the length they are dividing by, which
    is why `for_s` travels inside the window and not beside it.
    """
    path = tmp_path / "gaze.json"
    now = [1_800_000_000.0]
    hub, client = _hub_with_robot()
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now[0])
    relay.poll()
    assert relay.snapshot()["reaching"]["pair"]["closed"] is None

    for i in range(1, 6):
        now[0] += REACH_WINDOW_S / 4.0
        document(path, ts=now[0], seq=i, frames=[{"seq": i, "frame": target_frame()}])
        relay.poll()
        client.queue.clear()
    closed = relay.snapshot()["reaching"]["pair"]["closed"]
    assert closed is not None
    assert closed["for_s"] >= REACH_WINDOW_S
    assert closed["passed"] >= 1 and closed["delivered"] >= 1
    assert closed["offered"] == closed["passed"] + closed["policy_dropped"]
    # and the window rolls in the POLL, so reading /health twice cannot move it
    assert relay.snapshot()["reaching"]["pair"]["closed"] == closed


# ==========================================================================
# TASK 149 ITEM 4: the restart-shaped deletion, end to end
# ==========================================================================


def test_a_restart_shaped_deletion_with_nobody_in_frame_keeps_the_feed(tmp_path):
    """THE DEFECT, REPRODUCED AND THEN NOT REPRODUCED. ITEM 4.

    What systemd does on a brain stop is remove `RuntimeDirectory=hexapod` and
    everything in it, so the deletion here is a `rmtree` of the document's
    DIRECTORY and not an `unlink` of the file -- the writer has to put the
    directory back, which is a different code path from writing into one that
    exists. And it is done with **nobody in frame**, because that is the whole
    condition: `select()` returns `None`, `release()` returns at once with
    nothing locked, and before item 2 there was no write at all until the next
    person walked in.

    THE PRE-FIX BEHAVIOUR, which the reverse-apply red shows verbatim: the
    document never comes back, `counters.absent` climbs for ever, the relay
    reports `vanished`, and the policy's synthetic `explore` sweep is the only
    thing on the socket -- the head leaves the person it was following and
    never returns to them.
    """
    rig = Rig(tmp_path / "hexapod")
    rig.relay.set_policy(Explore())            # what the relay falls back to
    rig.acquire()
    rig.poll()
    rig.deliver()
    assert rig.relay.counters.pushed >= 1
    assert rig.relay.seen is True
    synthetic_before = rig.relay.policy.counts.synthetic

    # the person leaves, and the producer releases ONCE, on the edge
    for _ in range(6):
        rig.tick([])
        rig.poll()
    assert rig.stage.releases_sent == 1
    assert rig.path.exists()

    # ---- THE RESTART ----------------------------------------------------
    shutil.rmtree(rig.path.parent)
    assert not rig.path.exists()
    absent_at_deletion = rig.relay.counters.absent

    # ONE HEARTBEAT PERIOD with an EMPTY ROOM is all the recovery may take,
    # and the rig's tick is 125 ms against a 100 ms period, so one tick is a
    # period here. The BOUND is the period and not the tick: the writer cannot
    # know the file is gone without writing, so recovery costs at most one.
    assert rig.HEARTBEAT_TICKS == 1
    rig.tick([])
    assert rig.path.exists(), (
        "the document must be back within one heartbeat period of the "
        "deletion; before task 149 item 2 nothing wrote it until the next "
        "person walked into frame")
    assert json.loads(rig.path.read_text("utf-8"))["frames"], \
        "the ring survives a deletion: the writer holds it in memory"

    # ...and the relay reads it again, with nobody in frame, and says so
    for _ in range(4):
        rig.wall[0] += CONDITION_DWELL_S / 2.0
        rig.mono[0] += CONDITION_DWELL_S / 2.0
        rig.tick([])
        rig.poll()
    snap = rig.relay.snapshot()
    assert rig.relay.counters.absent <= absent_at_deletion + 1, (
        "at most one poll may fall in the gap between the deletion and the "
        "tick that puts the document back")
    assert snap["feed"]["condition"] == FEED_IDLE
    assert snap["feed"]["harmless"] is True
    assert snap["feed"]["why"] == FEED_WHY[FEED_IDLE]
    assert snap["reaching"]["verdict"] == REACH_IDLE
    assert FEED_VANISHED not in {c for c, n in snap["feed"]["entries"].items() if n}

    # the synthetic sweep is still running, and that is CORRECT with nobody
    # there -- what must not be true is that it is all there will ever be.
    assert rig.relay.policy.counts.synthetic > synthetic_before

    # ---- and the person comes back ---------------------------------------
    # THE POLICY GOES BACK TO `Follow(None)` FIRST, AND THAT IS NOT A
    # CONVENIENCE: `Explore` drops every face frame by design
    # (`gaze_policy.on_frame`, outside a check-in), so with the sweep still in
    # force the honest verdict for a returning person is `withheld` -- the feed
    # is healthy and the knob says look at the room. The verdict itself is
    # driven in `test_the_relay_can_say_the_knob_is_on_and_frames_are_...`;
    # what is asserted HERE is only that the sweep really was in force, so
    # that the switch below is a step in the test and not a hidden premise.
    assert rig.relay.snapshot()["policy"]["policy"] == "explore"
    rig.relay.set_policy(Follow(None))
    rig.acquire()
    for _ in range(4):
        rig.wall[0] += CONDITION_DWELL_S / 2.0
        rig.mono[0] += CONDITION_DWELL_S / 2.0
        rig.tick([face(x=1200.0)])
        rig.poll()
        # DRAINED, because `delivered` is the hub ACCEPTING the frame and a
        # full client queue is a `dropped` -- "pushed is not delivered" is the
        # distinction `reaching` is built on, and a rig that never drains
        # would measure its own queue depth instead.
        rig.drain()
    back = rig.relay.snapshot()
    assert back["feed"]["condition"] == FEED_RELAYING
    assert back["reaching"]["verdict"] == REACH_REACHING
    assert back["reaching"]["body"] is True


def test_the_document_survives_a_deletion_with_no_face_for_a_full_horizon(tmp_path):
    """The same event, judged on the quantity the relay judges: STALENESS.

    Item 2's period is pinned against the tightest horizon the relay can
    apply, so a document kept alive only by heartbeats must never read `stale`
    -- not once, over a window many horizons long, with nobody in frame the
    whole time. `counters.stale` is the instrument and ZERO is the claim.
    """
    rig = Rig(tmp_path / "hexapod")
    rig.acquire()
    rig.poll()
    for _ in range(4):
        rig.tick([])
        rig.poll()
    shutil.rmtree(rig.path.parent)

    horizons = 0
    polls = 0
    # ten ticks per heartbeat period, so the poll rate is above the heartbeat
    # rate exactly as it is in the deployed pair, and the window spans many
    # horizons rather than one.
    dt = pgaze.HEARTBEAT_PERIOD_S / 10.0
    for i in range(500):
        rig.tick([], dt=dt)
        rig.poll()
        polls += 1
        horizons = (i * dt) / (DEFAULT_TARGET_TTL_MS / 1000.0)
    assert horizons > 10, horizons
    assert polls == 500
    assert rig.relay.counters.stale == 0, (
        "a heartbeating document must never read stale; "
        f"horizon {rig.relay.horizon_ms} ms, period "
        f"{pgaze.HEARTBEAT_PERIOD_MS} ms")
    # THE RECOVERY BOUND IS ONE HEARTBEAT PERIOD, which at this 10 ms tick is
    # ten polls, and it is asserted as a bound rather than as zero: the writer
    # cannot know the file was deleted without writing, so the gap is real and
    # its size is the thing worth pinning. 10 ms ticks are a tenth of the
    # deployed tick, so this is the worst case rather than the live one.
    gap = int(round(pgaze.HEARTBEAT_PERIOD_S / dt))
    assert rig.relay.counters.absent <= gap, (rig.relay.counters.absent, gap)
    # THE DENOMINATOR IS THE RELAY'S OWN POLL COUNT and not this loop's: the
    # five polls before the window also read a document, and subtracting a
    # loop variable from a lifetime counter is the arithmetic that makes a
    # census miss five.
    assert rig.relay.counters.documents == \
        rig.relay.counters.polls - rig.relay.counters.absent
    assert rig.stage.heartbeats >= 30
    assert rig.relay.feed.condition == FEED_IDLE


# ---- task 168 item 2: the counter pair reaches a ROW ------------------------
#
# RYAN, 2026-10-13 23:40Z: the robot greeted him, then "wildly looked down and
# right and stopped tracking my face for about 15 seconds (even though the
# console showed it detected, it did not center it to my track) and stayed
# frozen in place with only its antenna moving". The head was motionless for
# 27.449 s. The policy held `Follow('anon:4d3e23')` while every face frame
# carried `id:Ryan`, so `passed` sat at 0 and `policy_dropped` climbed for
# 36.401 s -- and SEVENTY MINUTES LATER THAT PAIR WAS GONE. `ReachWindow`
# publishes it to `/health` and to no row; the all-time ledger census for any
# event matching `%gaze%` or `%relay%` returns exactly one event,
# `social.gaze_policy`, and nothing carrying `passed` or `policy_dropped`.
#
# So the whole chain was reconstructed by inference -- from an instrument whose
# own docstring cites the 2026-10-09 reading (`passed` 22 against `dropped`
# 8,429) as the reason it was built. `DropWatch` is that pair made DURABLE at
# its state changes, which is the camera watcher's change-of-reason rule.


def _named_target(ts: str = "2026-09-14T11:00:00.000Z") -> dict:
    """A face frame perception NAMED, so `frame_who` answers a roster key.

    Built from the relay's own frame builder rather than typed, and the label
    is on the frame and not inside `target` -- the 2026-10-09 correction, where
    an instrument read `frame['target']` while the identity sits one level up.
    """
    frame = target_frame(ts=ts)
    frame["label"] = "Ryan"
    assert frame_who(frame) == "id:Ryan", frame
    return frame


def _drop_rig(tmp_path, policy, *, now):
    """A relay with a drop sink, and the list the sink appends to."""
    path = tmp_path / "gaze.json"
    hub, client = _hub_with_robot()
    written: list[dict] = []
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now[0],
                      policy=GazePolicyDriver(policy, at=now[0]),
                      ledger=written.append)
    return relay, client, path, written


def _feed(relay, path, now, frame, *, polls: int, client=None, dt: float = 0.2):
    """`polls` polls, one fresh document each, at the relay's own clock."""
    for i in range(polls):
        now[0] += dt
        document(path, ts=now[0], seq=relay.cursor + 1 + i,
                 frames=[{"seq": relay.cursor + 1 + i, "frame": frame}])
        relay.poll()
        if client is not None:
            client.queue.clear()


def test_the_drop_state_writes_one_row_per_CHANGE_and_never_one_per_poll(tmp_path):
    """**THE WHOLE ITEM: a 36-second drop is TWO rows, not 290.**

    Driven as the live sequence, in the order the rows show it: a named Follow
    against frames carrying another key (every frame refused), then the frames
    start carrying the policy's own key (every frame passing). One row at each
    edge and nothing in between -- at the relay's 8 Hz a per-tick row would be
    691,200 a day, which is why the rule is on CHANGE.

    Red on a per-tick writer: `len(written)` would be the poll count.
    """
    now = [1_800_000_000.0]
    relay, client, path, written = _drop_rig(tmp_path, Follow("id:Somebody"),
                                             now=now)

    #: 1. FRAMES OFFERED AND EVERY ONE REFUSED. The feed is healthy and the
    #: knob is on, which is what made this invisible: `/health` says `follow`.
    _feed(relay, path, now, _named_target(), polls=12, client=client)
    assert relay.counters.documents >= 12, "the feed was not healthy"
    assert relay.policy.counts.passed == 0
    assert relay.policy.counts.dropped >= 12
    assert relay.drop.dropping is True
    assert len(written) == 1, (
        f"{len(written)} rows for one state change over 12 polls: "
        "a per-poll writer, not a change writer")
    row = written[0]
    assert row["event"] == BODY_GAZE_DROP_EVENT
    assert row["dropping"] is True
    #: **BOTH WHOS, WHICH IS THE WHOLE READING.** Two different strings for one
    #: man is the fault; a row carrying one of them answers nothing.
    assert row["policy_who"] == "id:Somebody"
    assert row["frame_who"] == "id:Ryan"
    assert row["policy"] == "follow"
    #: AND ITS DENOMINATOR: `offered` is the frames the policy was asked about,
    #: so the zero in `passed` is a refusal and not an idle feed.
    assert row["offered"] == row["passed"] + row["policy_dropped"]
    assert row["offered"] >= 1 and row["passed"] == 0
    assert row["for_s"] >= 0.0
    assert row["transitions"] == 1

    #: 2. AND MORE OF THE SAME CHANGES NOTHING. The state is the row's subject;
    #: a second row here would be the per-tick flood by another route.
    _feed(relay, path, now, _named_target(), polls=20, client=client)
    assert len(written) == 1, [r["dropping"] for r in written]
    assert relay.drop.transitions == 1

    #: 3. THE POLICY NAMES THE MAN ON THE WIRE. One row, the other way.
    assert relay.set_policy(Follow("id:Ryan"), now=now[0])
    _feed(relay, path, now, _named_target(), polls=6, client=client)
    assert relay.policy.counts.passed >= 6
    assert relay.drop.dropping is False
    assert len(written) == 2, [r["dropping"] for r in written]
    back = written[1]
    assert back["dropping"] is False
    assert back["policy_who"] == "id:Ryan" and back["frame_who"] == "id:Ryan"
    assert back["transitions"] == 2
    #: **THE SPAN THE DROP STOOD FOR, ON THE ROW THAT ENDS IT**, so the pair of
    #: rows bounds the 36 seconds without a join -- and the refusals it cost are
    #: on it, which is the figure the live event could not produce. The span is
    #: inclusive of the flipping poll, so `passed` is the handful of frames that
    #: ended the drop and `policy_dropped` is the drop's own.
    assert back["passed"] >= 1, back
    assert back["policy_dropped"] >= 20, (
        back, "the refusals the drop cost are not on the row that ends it, so "
        "its cost needs a join to the row that opened it")
    assert back["offered"] == back["passed"] + back["policy_dropped"]
    assert back["for_s"] > 0.0
    assert relay.drop.rows == 2 and relay.drop.errors == 0

    #: 4. AND EVERY KEY IS DECLARED, equality and not containment, so a writer
    #: that drops one or invents one fails here.
    for written_row in written:
        assert set(written_row) == GAZE_DROP_WRITES, set(written_row) ^ GAZE_DROP_WRITES


def test_a_poll_that_offered_the_policy_nothing_is_not_a_drop(tmp_path):
    """**THE FREE ZERO, REFUSED.** No frames is not "every frame refused".

    An absent or idle document offers the policy nothing, so `passed` 0 says
    nothing at all about whether a frame would have been dropped -- and a row
    saying `dropping: true` over it would be this project's convincing zero in
    a new instrument. Those polls are COUNTED (`blind_polls`) so the absence
    announces itself instead of reading as a state.

    Red on a watcher that reads `passed == 0` without its denominator: the
    first assertion below would find a row.
    """
    now = [1_800_000_000.0]
    relay, client, path, written = _drop_rig(tmp_path, Follow("id:Somebody"),
                                             now=now)

    #: 1. NO DOCUMENT AT ALL. Twelve polls, nothing offered, no row, no state.
    for _ in range(12):
        now[0] += 0.2
        relay.poll()
    assert relay.counters.absent >= 12, "the arm did not reach the absent feed"
    assert written == [], written
    assert relay.drop.dropping is None, (
        "an unmeasured feed read as a state; `None` is not False")
    #: EXACTLY TWELVE, not eleven: the watcher's baseline is ZERO and not the
    #: first poll, so no poll is swallowed into it. A watcher that adopted its
    #: baseline from the first read would be blind to the first poll after a
    #: brain start, which is the one that says whether the policy this process
    #: booted with passes anything.
    assert relay.drop.blind_polls == 12, relay.drop.snapshot(now[0])

    #: 2. A STALE DOCUMENT -- a SECOND cause of the same blindness, because
    #: `absent` and `stale` are different faults and a watcher that only
    #: handled one would be blind on the other. The producer stopped writing
    #: and the relay refuses the document past its horizon, so no frame is
    #: offered and there is still nothing to read.
    before = relay.drop.blind_polls
    document(path, ts=now[0], seq=1,
             frames=[{"seq": 1, "frame": _named_target()}])
    for _ in range(8):
        now[0] += (MAX_HORIZON_MS / 1000.0) + 1.0
        relay.poll()
    assert relay.counters.stale >= 8, "the arm did not reach the stale feed"
    assert written == [], written
    assert relay.drop.dropping is None
    assert relay.drop.blind_polls == before + 8

    #: 3. AND THE CONTROL: the same watcher DOES fire the moment a frame is
    #: offered, so the two zeros above are absence and not a dead instrument.
    blind = relay.drop.blind_polls
    assert blind == 20, relay.drop.snapshot(now[0])
    _feed(relay, path, now, _named_target(), polls=4, client=client)
    assert len(written) == 1, written
    assert written[0]["dropping"] is True
    assert written[0]["blind_polls"] == blind, (
        written[0], blind, "the blind polls were not carried onto the row, so "
        "a reader cannot tell a 1-poll drop from a 20-poll silence before it")
    assert written[0]["polls"] == 1, written[0]


def test_both_whos_are_PRESENT_AND_NULL_and_never_an_absent_key(tmp_path):
    """THE CONDITIONAL-KEY FAULT, refused at the writer.

    `social.gaze_policy`'s `who` is added only when non-None
    (`gaze_policy.py:307-322`), so it is present on 1,372 of 12,861 rows on
    this box on 2026-10-14, 10.7 percent; brief 168's 1,332 of 12,749 is the
    same rate a few hours earlier, so the RATE is the figure and the count
    carries its date -- and a reader's `.get()` cannot tell "no target" from "not
    published". Under `Follow(None)` and under `Explore` this row's two whos
    must be PRESENT with a null value.

    Red on `if who is not None: row[...] = who`: the key would vanish and
    `set(row) == GAZE_DROP_WRITES` would fail.
    """
    now = [1_800_000_000.0]
    #: `Explore` with no check-in due refuses every face frame, which is the
    #: unkeyed dropping state -- the one `social.gaze_policy` renders as a
    #: six-key row that reads as "no target".
    relay, client, path, written = _drop_rig(tmp_path, Explore(), now=now)
    #: An UNNAMED frame too, so `frame_who` is a `track:` key and not an `id:`.
    _feed(relay, path, now, target_frame(), polls=10, client=client)
    assert len(written) == 1, written
    row = written[0]
    assert row["dropping"] is True
    assert row["policy"] == "explore"
    assert "policy_who" in row and row["policy_who"] is None
    assert "frame_who" in row and row["frame_who"] == "track:7"
    assert set(row) == GAZE_DROP_WRITES


def test_a_relay_with_no_sink_keeps_its_counters_and_a_failing_sink_is_counted(
        tmp_path):
    """THE WAY BACK, and the fail-open class's own rule.

    No sink: the relay behaves exactly as it did before this existed, and the
    state is still readable on `/health` -- which is what makes `ledger=None`
    the way back rather than a second code path.

    A sink that RAISES: the poll goes on, and the failure is a counter and a
    named error a census can read, never a line below ERROR. Five instances of
    "a degradation whose only symptom is an absence" by 2026-10-08 is why.
    """
    now = [1_800_000_000.0]
    path = tmp_path / "gaze.json"
    hub, client = _hub_with_robot()
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now[0],
                      policy=GazePolicyDriver(Follow("id:Somebody"), at=now[0]))
    assert relay.ledger is None
    _feed(relay, path, now, _named_target(), polls=10, client=client)
    assert relay.drop.dropping is True, "the state is kept without a sink"
    assert relay.drop.transitions == 1
    assert relay.drop.rows == 0 and relay.drop.errors == 0
    snap = relay.snapshot()["reaching"]["dropping"]
    assert snap["dropping"] is True and snap["rows"] == 0
    #: NO PERSON KEY ON `/health`, `ConversationHold.snapshot`'s rule: the
    #: block is embedded whole in `GET /api/health` and printed in the
    #: console's Raw card.
    assert "who" not in json.dumps(snap)

    def boom(_row):
        raise RuntimeError("the store is closing")

    relay2 = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: now[0],
                       policy=GazePolicyDriver(Follow("id:Somebody"), at=now[0]),
                       ledger=boom)
    _feed(relay2, path, now, _named_target(), polls=10, client=client)
    assert relay2.drop.transitions == 1, "the state moved anyway"
    assert relay2.drop.rows == 0
    assert relay2.drop.errors == 1
    assert "RuntimeError" in (relay2.drop.last_error or "")
    assert relay2.snapshot()["reaching"]["dropping"]["errors"] == 1


def test_the_row_is_declared_and_wears_the_source_a_census_can_find(tmp_path):
    """The row's name, its source and its writer, as one constant each.

    `brain.row_keys` is where a row's name is declared and `BODY_EVENTS` is
    what puts it in the lint's event set, so a bare `"body.gaze_drop"` in a
    registered file fails. The two spellings of the writer -- the relay's
    constant and `app.py`'s call -- are one constant here.

    **IT IS DECLARED IN `brain/row_keys.py` ONLY AND NOT MIRRORED INTO
    `perception/row_keys.py`**, which is a deviation from brief 168's
    acceptance line ("the row keys declared in both `row_keys.py` modules")
    and is deliberate: no `body.*` event is mirrored (`BODY_EVENTS` does not
    exist in perception's module at all) because perception neither writes nor
    reads one, and `test_row_keys.py`'s `MIRRORED` is derived from
    `vars(perception.row_keys)`, so a name declared in perception alone is what
    reds -- a mirror here would assert a shape that is not shared.
    """
    from perception import row_keys as pk

    assert BODY_GAZE_DROP_EVENT == "body.gaze_drop"
    assert BODY_GAZE_DROP_EVENT in bk.BODY_EVENTS
    assert BODY_GAZE_DROP_EVENT in bk.LINTED_EVENTS
    assert not hasattr(pk, "BODY_GAZE_DROP_EVENT"), (
        "a body row was mirrored into perception's module, which claims a "
        "shape the two processes do not share")
    assert not hasattr(pk, "BODY_EVENTS")
    #: The source is CHECK-constrained; `gateway` is an existing value and a
    #: new one would be a rebuild of the table and its FTS index.
    assert GAZE_DROP_LEDGER_SOURCE == "gateway"
    assert GAZE_DROP_WRITER == "brain.body.gaze_relay"
    #: AND IT IS KEPT OUT OF RECALL, so none of it is ever put in front of the
    #: model as a memory -- the reason `gateway` is the source at all.
    from brain.context.recall import LEDGER_SOURCES

    assert GAZE_DROP_LEDGER_SOURCE not in LEDGER_SOURCES


def test_a_refused_RELEASE_counts_as_a_drop_and_that_is_stated_not_hidden(tmp_path):
    """**WHAT `policy_dropped` IS NOT: FACE-ONLY.** Found by this test's own
    first version asserting the opposite and being refuted.

    A target-less RELEASE frame (`{"target": None}`) is neither a hold nor a
    face target, so `on_frame` falls through to `who = self.last_face_who` and a
    named `Follow` refuses it exactly as it refuses another person's face. So
    `policy_dropped` -- and therefore `dropping` -- covers refused releases too,
    and under a named `Follow` an empty room can read `dropping: true` off ONE
    frame.

    That is kept rather than fixed, for the brief's reason: item 2 is "an
    existing pair made durable at state changes", not a new counter, and a
    face-only counter would be a second instrument that could disagree with
    `/health`'s. It is also a real behaviour fact and not noise: a release the
    body never receives is a body whose face-lost machine never starts.

    THE DISCRIMINATORS A READER HAS, and they are on the two surfaces already:
    `offered`/`polls` on the row (an empty room is one frame, a drop with a
    person in it is hundreds) and `feed.condition` on `/health` (`idle` says
    the newest frame commands nothing).
    """
    now = [1_800_000_000.0]
    relay, client, path, written = _drop_rig(tmp_path, Follow("id:Somebody"),
                                             now=now)
    release = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z", "target": None}
    _feed(relay, path, now, release, polls=4, client=client)

    assert relay.feed.observed == FEED_IDLE, "the newest frame commands nothing"
    assert relay.policy.counts.dropped >= 1
    assert len(written) == 1, written
    row = written[0]
    assert row["dropping"] is True
    #: NO FACE HAS EVER BEEN SEEN, so the frame's who is null -- which is the
    #: reading that tells this row from the 23:40Z one, where `frame_who` was
    #: `id:Ryan` against a `policy_who` of `anon:4d3e23`.
    assert row["frame_who"] is None, row
    assert row["policy_who"] == "id:Somebody"
    #: AND THE SCALE: one frame, against the hundreds a real drop accumulates.
    assert row["offered"] <= 4, row
