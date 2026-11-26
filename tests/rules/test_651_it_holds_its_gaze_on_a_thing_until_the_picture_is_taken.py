"""Brief 651: it holds its gaze on a thing until the picture is taken.

THE FAULT (decision 252, Ryan): "The robot tries to look at objects, and then
use its camera, but by the time the camera activates the head usually turns
back to the person it's tracking." A `[LOOK:shelf]` turned the head for the
body's 2.5 s hold and gave it back; the `camera` call took its frame whenever
the model got to it -- on gx10-1's log of 2026-11-19..26, the median frame
came 7.9 s after its look -- so the picture was of the person.

THE FIX. `camera(target=...)` turns the head through the relay as a
`gaze.hold`, waits for 639's MEASURED pose to settle on it, takes the frame,
and releases; nothing else moves the head meanwhile; a look tag followed by a
bare `camera` in one reply is held the same way; the hold ends on the frame,
a failure or his voice, never on a timer of its own.

THE RIG (`Rig`) is 639's loop with the brain's real gaze path put back in the
middle: the body's real `MovementManager` (send limiter, 629c's workspace),
`PoseReporter`, `GazeConsumer` and `MotionFrames`; the brain's real
`BodyTelemetry` writing `state.body_pose` into a real `Store`, the real
`GazeRelay` over a real `Hub` reading perception's real `GazeDocument` file,
and the real `LookAtTap`; perception's real `PoseReader`, `PersonsStage` and
`GazeStage` seeing a face where the MEASURED head would see it. 639's
`Daemon` stands in for the Pi. The tool is the real executor, called through
the real `ToolRegistry`. The clocks are the rig's dials (the tool's sleep,
monotonic and wall seams); nothing sleeps.

Each test was run red on origin 696a7926 (body 0.8.28).
"""

from __future__ import annotations

import asyncio
import dataclasses
import io
import math
import time

import httpx
import pytest
from body.motion import limiter as body_limiter
from body.motion.consumer import MotionFrames
from body.motion.gaze import GazeConsumer
from body.motion.headframe import from_channels
from body.motion.manager import MovementManager
from body.motion.pose_out import PoseReporter
from body.motion.voices import _LOOK_DELTAS
from brain.body import BodyTelemetry
from brain.body.gaze_policy import Orient
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.body.look import LookAtTap
from brain.console import perception_views as pv
from brain.gateway import Completion, Usage
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import camera as camera_tool
from brain.tools.config import ToolsConfig
from perception.body_pose import PoseReader
from perception.gaze import GazeStage
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage

from body import frames as bframes
from brain import row_keys as rk
from brain import speech_onset
from perception import gaze as pgaze
from tests.rules.telemetry_harness import dispatch
from tests.rules.test_639_gaze_works_from_where_the_head_is import (
    PERCEPTION_EVERY,
    TICK_S,
    Daemon,
    Faces,
    _wire,
    face_box,
)

try:  # absent on the pre-fix tree, where every test below goes red
    from brain.body import close_look as cl
except ImportError:  # pragma: no cover - origin 696a7926
    cl = None

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
SHELF_YAW = -30.0
#: Further round than the head may turn off the body (the limiter's 65 deg).
FAR_YAW = 100.0
#: Where the face he is sitting with is, contract degrees.
HIM = (0.0, 0.0)
AGREE = math.degrees(body_limiter.FOLLOW_CLEAR_RAD)
#: The measured gap from a `[LOOK:]` to the camera's frame, median of 141 on
#: gx10-1's brain log 2026-11-19..26 (`look_at: [LOOK:` to `camera tool
#: fetched frame`, within 60 s).
LOOK_TO_FRAME_S = 7.9


def jpeg() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (1920, 1080), color=(40, 90, 140)).save(buffer, format="JPEG")
    return buffer.getvalue()


class Gateway:
    async def complete(self, req):  # noqa: ARG002
        return Completion(text="A shelf with three books.",
                          usage=Usage(prompt_tokens=10, cached_tokens=0,
                                      completion_tokens=5),
                          finish_reason="stop")


class Rig:
    """Body -> brain -> perception -> relay -> body, all real; see the docstring."""

    def __init__(self, tmp_path) -> None:
        self.t = 0.0
        #: The rig's wall starts at the box's clock, read here (no date is
        #: typed): the look tap ages a bearing against the real clock.
        self.wall = time.time()
        self.mono = 1000.0
        self.k = 0
        self.daemon = Daemon()
        # the body
        self.state = bframes.BodyState()
        self.consumer = GazeConsumer(self.state)
        self.mgr = MovementManager(self.daemon, camera_worker=self.consumer)
        self.consumer.bind_head_yaw(self.mgr.get_commanded_head_yaw)
        self.motion = MotionFrames(manager=self.mgr, gaze=self.consumer)
        self._pose_out_frames: list[dict] = []
        self.reporter = PoseReporter(self.mgr, self._pose_out, bframes.pose, None,
                                     now_iso=lambda: _wire(self.wall))
        # the brain
        self.store = Store.open(tmp_path / "hexapod.db")
        self.telemetry = BodyTelemetry(self.store, clock=lambda: self.wall)
        self.hub = Hub()
        self.client = self.hub.register(SESSION, "robot")
        self.path = tmp_path / "gaze.json"

        def ledger(row: dict) -> None:
            self.store.append("ledger", {"source": "gateway", "json": dict(row)},
                              writer="brain.body.gaze_relay")

        self.relay = GazeRelay(self.hub, session_id=SESSION, path=self.path,
                               clock=lambda: self.wall, ledger=ledger)
        self.tap = LookAtTap(self.store, lambda sid, f: self.hub.broadcast_robot(sid, f),
                             persons=True)
        # perception
        self.faces = Faces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono)
        self.pose = PoseReader(self.store.get, clock=lambda: self.wall)
        self.sink = pgaze.GazeDocument(str(self.path), clock=lambda: self.wall)
        self.stage = GazeStage(self.persons, pose=self.pose, sink=self.sink,
                               clock=lambda: self.mono, wall=lambda: self.wall)
        self.face: tuple[float, float] | None = HIM
        #: Every tick: (t, measured head yaw deg, a close look standing).
        self.trace: list[tuple[float, float, bool]] = []
        #: What the camera saw when the frame was requested.
        self.fetches: list[dict] = []
        self.sleeps = 0
        self.on_sleep = None
        self.seed_objects()

    # -- the room -------------------------------------------------------------

    def seed_objects(self) -> None:
        now = pv._iso(self.wall)
        for key, label, yaw in (("obj:shelf:1", "shelf", SHELF_YAW),
                                ("obj:cupboard:1", "cupboard", FAR_YAW)):
            self.store.set("entities", key, {
                "kind": "object", "label": label, "yaw": 0.0, "frame": "body",
                "yaw_frame": "body", "body_yaw_deg": yaw, "last_seen": now,
                "confidence": 0.95, "source": "head",
            }, writer="perception.objects")

    # -- the loop -------------------------------------------------------------

    def _pose_out(self, frame: dict) -> bool:
        self._pose_out_frames.append(frame)
        return True

    def _camera(self):
        if self.face is None:
            return []
        from perception.pixel_scale import DECODED_H, DECODED_W, focal_px

        f = focal_px(DECODED_W)
        head_yaw, head_pitch = self.daemon.head_deg()
        cx = DECODED_W / 2.0 + f * math.tan(math.radians(head_yaw - self.face[0]))
        cy = DECODED_H / 2.0 + f * math.tan(math.radians(head_pitch - self.face[1]))
        if not (100.0 < cx < DECODED_W - 100.0 and 100.0 < cy < DECODED_H - 100.0):
            return []
        return [face_box(cx, cy)]

    def _deliver(self) -> None:
        while self.client.queue:
            frame = self.client.queue.popleft()
            if frame.get("type") == "gaze":
                assert bframes.apply(self.state, frame) is True
            self.motion.handle(frame)

    def _step(self) -> None:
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
            self.relay.poll()
        self._deliver()
        self.consumer.tick(_wire(self.wall))
        self.trace.append((self.t, self.daemon.head_deg()[0],
                           self.relay.look is not None if hasattr(self.relay, "look")
                           else False))
        self.k += 1
        self.t += TICK_S
        self.wall += TICK_S
        self.mono += TICK_S

    async def run(self, seconds: float) -> None:
        end = self.t + seconds
        while self.t < end - 1e-9:
            # Off the loop, as the live relay reads its document
            # (`read_ahead.off_the_loop`); the loop waits, so nothing
            # interleaves with the tool.
            await asyncio.to_thread(self._step)
            frames, self._pose_out_frames = self._pose_out_frames, []
            for frame in frames:
                await dispatch(None, SESSION, frame, telemetry=self.telemetry)

    async def sleep(self, seconds: float) -> None:
        """The tool's sleep seam: the rig's dial turns instead of the clock."""
        self.sleeps += 1
        if self.on_sleep is not None:
            self.on_sleep(self)
        await self.run(max(TICK_S, float(seconds)))

    # -- the camera -----------------------------------------------------------

    def handler(self, status: int = 200):
        def handle(request: httpx.Request) -> httpx.Response:  # noqa: ARG001
            row = (self.store.get("state", "body_pose") or {}).get("json") or {}
            self.fetches.append({
                "t": self.t, "head_yaw": self.daemon.head_deg()[0],
                "held": getattr(self.relay, "look", None) is not None,
                "moving": row.get(rk.POSE_MOVING),
                "measured_yaw": row.get(rk.POSE_MEASURED_YAW_DEG),
                "sent_yaw": row.get(rk.POSE_YAW_DEG),
                "body_hold": self.state.hold is not None,
            })
            return httpx.Response(status, content=jpeg() if status == 200 else b"")
        return handle

    def registry(self, *, status: int = 200) -> ToolRegistry:
        cfg = dataclasses.replace(ToolsConfig.from_env({}))
        kwargs = {}
        if cl is not None:
            kwargs["close_look"] = cl.CloseLook(
                self.store, relay=lambda: self.relay, tap=lambda: self.tap,
                sleep=self.sleep, monotonic=lambda: self.mono,
                wall=lambda: self.wall)
        tool = camera_tool.build(cfg, transport=httpx.MockTransport(self.handler(status)),
                                 **kwargs)[0]
        registry = ToolRegistry()
        registry.register_family("camera", [tool])
        return registry

    async def call(self, arguments: str, *, status: int = 200, run_id: str = "r1"):
        result = await self.registry(status=status).execute(
            "camera", arguments, ToolContext(gateway=Gateway(), run_id=run_id,
                                             session_id=SESSION))
        await self.run(TICK_S * 4)  # the release reaches the body
        return result

    def hold_rows(self) -> list[dict]:
        rows = self.store.query("ledger", where={"source": "gateway"},
                                order="id asc", limit=200)
        return [r["json"] for r in rows
                if (r.get("json") or {}).get(rk.EVENT) == rk.BODY_GAZE_HOLD_EVENT]


async def _tracking(tmp_path) -> Rig:
    """He is in view and the head is on him."""
    rig = Rig(tmp_path)
    await rig.run(3.0)
    assert abs(rig.daemon.head_deg()[0] - HIM[0]) < 2.0, "the rig never tracked him"
    return rig


def _act(rig: Rig) -> list[tuple[float, float, bool]]:
    return [x for x in rig.trace if x[2]]


# ---------------------------------------------------------------------------
# 1. A target: turn, wait for the MEASURED head, frame, release
# ---------------------------------------------------------------------------


async def test_a_target_is_photographed_only_after_the_measured_head_settles_on_it(tmp_path):
    """RED on 696a7926: `target` is an undeclared field and is refused, and
    nothing turns. GREEN: the head turns to the shelf, the frame is requested
    only once the measured pose has stopped and agrees with the pose sent and
    with the shelf, and the result says it got there."""
    rig = await _tracking(tmp_path)
    result = await rig.call('{"target": "shelf"}')
    assert result.result.get("ok") is True, result.result
    assert len(rig.fetches) == 1
    shot = rig.fetches[0]
    assert shot["held"] is True and shot["body_hold"] is True
    assert shot["moving"] is False
    assert abs(shot["measured_yaw"] - shot["sent_yaw"]) <= AGREE
    assert abs(shot["head_yaw"] - SHELF_YAW) <= AGREE, shot
    assert abs(shot["measured_yaw"] - SHELF_YAW) <= AGREE, shot
    pointed = result.result["pointed"]
    assert pointed["target"] == "shelf" and pointed["reached"] is True
    assert pointed["from"] == "target" and pointed["kind"] == "object"
    assert rig.sleeps > 0, "the frame waited for the head"


async def test_a_direction_is_a_target_too(tmp_path):
    rig = await _tracking(tmp_path)
    result = await rig.call('{"target": "left"}')
    assert result.result.get("ok") is True, result.result
    assert abs(rig.fetches[0]["head_yaw"] - 40.0) <= AGREE
    assert result.result["pointed"]["kind"] == "direction"


# ---------------------------------------------------------------------------
# 2. Nothing else moves the head between the turn and the frame
# ---------------------------------------------------------------------------


async def test_tracking_policy_and_idle_cannot_move_the_head_during_the_act(tmp_path):
    """His face stays in view the whole time, perception goes on sending
    targets for it, and a sound reflex (`Orient`, the policy writer that
    outranks everything but a claim) is offered at every poll: the head does
    not leave the shelf between arriving and the frame. RED on 696a7926."""
    rig = await _tracking(tmp_path)
    offers: list[bool] = []
    rig.on_sleep = lambda r: offers.append(
        r.relay.set_policy(Orient(yaw_deg=50.0, ttl_s=3.0)))
    result = await rig.call('{"target": "shelf"}')
    assert result.result.get("ok") is True, result.result
    arrived = next(t for t, yaw, held in rig.trace
                   if held and abs(yaw - SHELF_YAW) <= AGREE)
    shot = rig.fetches[0]["t"]
    during = [yaw for t, yaw, held in rig.trace if arrived <= t <= shot]
    assert during and all(abs(y - SHELF_YAW) <= AGREE for y in during), (
        f"the head left the shelf mid-act: {min(during):.1f}..{max(during):.1f}")
    assert offers and not any(offers), "a policy took the head during the act"
    assert rig.relay.counters.look_withheld > 0, "perception's targets were withheld"
    assert rig.relay.counters.look_refused == len(offers)
    # and after the release the head is his again
    await rig.run(4.0)
    assert abs(rig.daemon.head_deg()[0] - HIM[0]) < 3.0


# ---------------------------------------------------------------------------
# 3. The old order: a look tag, then a bare camera, in one reply
# ---------------------------------------------------------------------------


async def test_a_look_tag_then_a_bare_camera_in_one_reply_holds_on_the_tags_target(tmp_path):
    """The reply tags `[LOOK:shelf]`, the head turns and the body's 2.5 s hold
    ends; the model calls `camera` 7.9 s after the look (the live median).
    RED on 696a7926: the frame is taken where the head is, back on him.
    GREEN: the call re-holds on the tag's target and photographs the shelf."""
    rig = await _tracking(tmp_path)
    rig.tap(SESSION, {"type": "assistant_delta", "run_id": "r1", "seq": 0,
                      "text": "[LOOK:shelf] Let me have a look at that."})
    await rig.run(LOOK_TO_FRAME_S)
    assert abs(rig.daemon.head_deg()[0] - HIM[0]) < 3.0, "the tag's hold had ended"
    result = await rig.call("{}", run_id="r1")
    assert result.result.get("ok") is True, result.result
    assert abs(rig.fetches[0]["head_yaw"] - SHELF_YAW) <= AGREE, rig.fetches[0]
    assert rig.fetches[0]["held"] is True
    assert result.result["pointed"]["from"] == "look"
    assert result.result["pointed"]["target"] == "shelf"


async def test_a_bare_camera_with_no_look_behaves_as_today(tmp_path):
    """No target, no tag: no hold, no wait, no `pointed`, the frame at once."""
    rig = await _tracking(tmp_path)
    result = await rig.call("{}", run_id="r-other")
    assert result.result.get("ok") is True
    assert "pointed" not in result.result
    assert rig.sleeps == 0 and rig.fetches[0]["held"] is False
    assert rig.hold_rows() == []


# ---------------------------------------------------------------------------
# 4. The hold ends on an event: the frame, a failure, his voice. No timer.
# ---------------------------------------------------------------------------


async def test_the_hold_is_released_once_after_the_frame(tmp_path):
    rig = await _tracking(tmp_path)
    await rig.call('{"target": "shelf"}')
    rows = rig.hold_rows()
    assert [(r[rk.GAZE_HOLD_EDGE], r[rk.GAZE_HOLD_REASON], r[rk.GAZE_HOLD_ENDED])
            for r in rows] == [(rk.GAZE_HOLD_ARM, rk.GAZE_HOLD_REASON_LOOK, None),
                               (rk.GAZE_HOLD_RELEASE, rk.GAZE_HOLD_REASON_LOOK, "frame")]
    assert all(set(r) == rk.GAZE_HOLD_WRITES for r in rows)
    assert rig.relay.counters.look_releases == 1
    assert rig.relay.look is None and rig.state.hold is None
    assert rig.relay.snapshot()["look_hold"] is None


async def test_a_camera_failure_releases_the_hold_once(tmp_path):
    rig = await _tracking(tmp_path)
    result = await rig.call('{"target": "shelf"}', status=500)
    assert result.result["ok"] is False and "HTTP 500" in result.result["error"]
    assert result.result["pointed"]["target"] == "shelf"
    ended = [r[rk.GAZE_HOLD_ENDED] for r in rig.hold_rows()
             if r[rk.GAZE_HOLD_EDGE] == rk.GAZE_HOLD_RELEASE]
    assert ended == ["failed"]
    assert rig.relay.counters.look_releases == 1
    assert rig.state.hold is None


@pytest.fixture()
def onset(tmp_path):
    writer = speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json"))
    writer.start()
    previous = speech_onset.set_writer(writer)
    try:
        yield writer
    finally:
        speech_onset.set_writer(previous)


async def test_his_onset_mid_hold_releases_it(tmp_path, onset):
    """He starts to speak while the head is still turning: the hold is let go
    at once, no frame is taken, and the turn gets the look-cancelled line."""
    rig = await _tracking(tmp_path)

    def speak(r: Rig) -> None:
        if r.sleeps == 3:
            now = time.time()
            onset.note_onset(first_voiced_wall=now - 0.096, open_wall=now,
                             session_id=SESSION)

    rig.on_sleep = speak
    result = await rig.call('{"target": "shelf"}')
    assert result.result["ok"] is False
    assert result.result.get(camera_tool.REASON_ABORTED_VOICE) is True
    assert rig.fetches == []
    ended = [r[rk.GAZE_HOLD_ENDED] for r in rig.hold_rows()
             if r[rk.GAZE_HOLD_EDGE] == rk.GAZE_HOLD_RELEASE]
    assert ended == ["voice"]
    assert rig.state.hold is None


async def test_the_hold_has_no_timer_of_its_own(tmp_path):
    """Held through twenty seconds of his face in view -- eight times the
    tag's 2.5 s hold -- the head stays on the shelf, and only the release
    ends it. RED on 696a7926: there is no hold to take."""
    rig = await _tracking(tmp_path)
    assert rig.relay.hold_look(label="shelf", kind="object", yaw_deg=SHELF_YAW,
                               pitch_deg=0.0, ttl_ms=120_000) is True
    await rig.run(20.0)
    assert rig.relay.look is not None
    tail = [yaw for t, yaw, _ in rig.trace if t >= rig.t - 15.0]
    assert all(abs(y - SHELF_YAW) <= AGREE for y in tail)
    assert [r[rk.GAZE_HOLD_EDGE] for r in rig.hold_rows()] == [rk.GAZE_HOLD_ARM]
    assert rig.relay.release_look(ended="frame") is True
    assert rig.relay.release_look(ended="frame") is False, "idempotent"
    await rig.run(4.0)
    assert abs(rig.daemon.head_deg()[0] - HIM[0]) < 3.0


# ---------------------------------------------------------------------------
# 5. An unreachable target, and a bad one
# ---------------------------------------------------------------------------


async def test_an_unreachable_target_is_looked_at_as_near_as_the_limiter_allows(tmp_path):
    """The cupboard is 100 deg round, past the 65 deg the head may stand off
    the body: the head turns as far as the limiter lets it, settles there, the
    frame is taken, and the result says it is as near as it got."""
    rig = await _tracking(tmp_path)
    result = await rig.call('{"target": "cupboard"}')
    assert result.result.get("ok") is True, result.result
    pointed = result.result["pointed"]
    assert pointed["reached"] is False and pointed["settled"] is True
    assert "as near as it got" in pointed["note"]
    head = rig.fetches[0]["head_yaw"]
    assert 40.0 < head < FAR_YAW - AGREE, head
    assert rig.fetches[0]["moving"] is False


@pytest.mark.parametrize("arguments", [
    '{"target": "unicorn"}', '{"target": ""}', '{"target": 42}',
    '{"target": ["shelf"]}', '{"target": "' + "x" * 65 + '"}',
])
async def test_a_bad_target_is_refused_and_nothing_moves(tmp_path, arguments):
    rig = await _tracking(tmp_path)
    result = await rig.call(arguments)
    assert result.result["ok"] is False and result.result.get("refused") is True
    assert "target" in result.result["error"]
    assert rig.fetches == [] and rig.hold_rows() == []
    assert rig.relay.counters.look_holds == 0


async def test_a_person_present_resolves_as_a_target(tmp_path):
    """A person in the live roster is the third form (the tag's own branch)."""
    rig = Rig(tmp_path)
    now = pv._iso(rig.wall)
    rig.store.set("state", "room_now", {"json": {
        "ts": now, "camera_ok": True, "camera": "ok", "people": 1,
        "roster_frame": "head_camera", "roster": [{
            "key": "id:Ryan", "identity": "Ryan", "pid": "p1", "status": "known",
            "last_seen": now, "last_seen_age_s": 0.2, "in_view": True,
            "bearing_rad": 0.2, "bearing_deg": 11.46, "frame": "head_camera",
            "attentive": True, "entered": True, "present_s": 60.0,
            "confidence": 0.9, "persistence": 1.0}],
        "objects": [], "writer": "perception.room"}}, writer="perception.room")
    assert cl is not None, "no close look on this tree"
    look = cl.CloseLook(rig.store, relay=lambda: rig.relay, tap=lambda: rig.tap,
                        wall=lambda: rig.wall)
    aim, why = look.resolve("Ryan")
    assert why is None and aim is not None and aim.kind == "person"


# ---------------------------------------------------------------------------
# 6. The constants are their owners'
# ---------------------------------------------------------------------------


async def test_the_directions_bounds_and_period_are_their_owners():
    assert cl is not None, "no close look on this tree"
    for name, deltas in _LOOK_DELTAS.items():
        angles = from_channels(yaw_rad=deltas[5], pitch_rad=deltas[4])
        assert cl.DIRECTIONS[name] == pytest.approx((angles.yaw_deg, angles.pitch_deg))
    assert set(cl.DIRECTIONS) == set(_LOOK_DELTAS)
    assert cl.AGREE_DEG == pytest.approx(math.degrees(body_limiter.FOLLOW_CLEAR_RAD))
    assert cl.POLL_S == camera_tool.ONSET_WATCH_S
    assert "target" in camera_tool.PARAMETERS["properties"]
