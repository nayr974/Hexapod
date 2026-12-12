"""BRIEF 393 (2): the pose read leaves the tick, on its own socket.

391's read (gx10-1, 2026-11-07 13:35Z-14:35Z): perception's `pose` stage --
`PoseReader.poll`, a synchronous `get` of `state.body_pose` over the store
socket inside the tick -- had p50 about 0.4 ms and p95 179 to 189 ms in every
minute, max 647 ms. The get itself is 0.05 ms against an idle store
(`body_pose.PoseReader`'s own docstring); the rest is the brain's event loop
answering late (393 (3): a 197 ms view render about twice a second). 391 moved
the document's heartbeat off the tick; targets were still built after the
wait, so about one pass in five with someone in frame was 180 ms late.

AS BUILT: `tick.pose_reader_for` gives the deployed build a `PoseReader` whose
`get` runs on a `pose-read` thread every `POSE_READ_EVERY_S`, through a
`StoreSocketLedger` of its own (the sink's socket has no lock), and the tick
takes the newest completed read without waiting. A replay keeps the
synchronous read. `gaze.sink_detail.counters` carries
`pose_read_age_ms_max_60s`, how old the pose a tick took was.

The store here is a real unix socket speaking the store's wire format, whose
every reply is held back 500 ms -- a stall longer than any 391 measured --
or (the tick's test, BRIEF 947a's rider) held until the test releases it.
"""

from __future__ import annotations

import contextlib
import json
import pathlib
import socket
import tempfile
import threading
import time

import pytest
from perception.ingest_head import FrameSlot
from perception.row_keys import (
    BODY_POSE_STATE_KEY,
    POSE_MOVING,
    POSE_PITCH_DEG,
    POSE_RECEIVED_AT,
    POSE_SEQ,
    POSE_TS,
    POSE_YAW_DEG,
)

from perception import gaze as pgaze
from perception import tick as tick_mod

STALL_S = 0.5
#: The live tick: `PERCEPTION_PULL_HZ=14` on gx10-1 (391's fixture).
TICK_PERIOD_S = 1.0 / 14.0


class StalledStore:
    """A store socket whose every `get` of `state.body_pose` answers late.

    The wire is `brain/store/server.py`'s, one JSON line each way; the row is
    the brain's `body_pose` shape through perception's own mirrored keys. Each
    connection is served on its own thread, so a stalled reply holds only the
    client that asked -- as the brain's loop holds every client.
    """

    def __init__(self, path: pathlib.Path, *, delay_s: float,
                 hold: threading.Event | None = None) -> None:
        self.path = str(path)
        self.delay_s = delay_s
        #: BRIEF 947a (the rider): when given, every reply waits on THIS
        #: event, set by the test, instead of `delay_s` of wall clock.
        self.hold = hold
        self.held = 0
        self.connections = 0
        self.gets = 0
        self._seq = 0
        self._done = threading.Event()
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listener.bind(self.path)
        self._listener.listen(4)
        self._listener.settimeout(0.1)
        self._held: list[socket.socket] = []
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while not self._done.is_set():
            try:
                conn, _ = self._listener.accept()
            except OSError:
                continue
            self.connections += 1
            self._held.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with contextlib.suppress(OSError, ValueError):
            fh = conn.makefile("rwb")
            for line in fh:
                request = json.loads(line)
                if self.hold is not None:
                    self.held += 1
                    self.hold.wait()
                else:
                    time.sleep(self.delay_s)
                self.gets += 1
                self._seq += 1
                row = {"key": BODY_POSE_STATE_KEY, "json": {
                    POSE_YAW_DEG: 10.0, POSE_PITCH_DEG: 0.0, POSE_MOVING: False,
                    POSE_TS: "2026-11-07T18:00:00.000Z",
                    POSE_RECEIVED_AT: time.time(), POSE_SEQ: self._seq}}
                fh.write(json.dumps({"id": request.get("id"), "ok": True,
                                     "result": row}).encode() + b"\n")
                fh.flush()

    def close(self) -> None:
        self._done.set()
        if self.hold is not None:
            self.hold.set()
        self._thread.join(2.0)
        for conn in self._held:
            with contextlib.suppress(OSError):
                conn.close()
        self._listener.close()


@pytest.fixture
def store():
    # A short directory: a unix socket path is limited to 108 bytes.
    d = pathlib.Path(tempfile.mkdtemp(prefix="393p-"))
    server = StalledStore(d / "s.sock", delay_s=STALL_S)
    try:
        yield server
    finally:
        server.close()


class _StubPersons:
    people = None
    tracker = None


def _slot() -> FrameSlot:
    return FrameSlot(frame=None, fresh=False, age_s=0.1, camera="ok", camera_ok=True,
                     dark_s=0.0, frozen_s=0.0, frame_age_ms=None,
                     frame_arrived_at=time.time())


def _deployed_pose_reader(sink):
    """The deployed build's pose reader. Before 393 `build_stages` built
    `PoseReader(sink.get)` inline -- the synchronous read on the sink's own
    socket -- so that is what this arm drives on a tree without the factory,
    and it is the arm seen to fail."""
    make = getattr(tick_mod, "pose_reader_for", None)
    if make is None:
        from perception.body_pose import PoseReader
        return PoseReader(sink.get, clock=time.time)
    return make(sink, faces_path=None, wall=time.time)


@pytest.fixture
def held_store():
    """BRIEF 947a (the rider): a store whose every reply is held until the
    test sets `hold` -- a stall as long as the test wants, on no clock."""
    d = pathlib.Path(tempfile.mkdtemp(prefix="393h-"))
    server = StalledStore(d / "s.sock", delay_s=STALL_S, hold=threading.Event())
    try:
        yield server
    finally:
        server.close()


class _Clock:
    """The stage's and the document's clock, moved by the test one tick
    period a pass: the intervals are the tick's, never the box's."""

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_A_TICK_WITH_THE_POSE_SOCKET_STALLED_500_MS_STILL_WRITES_ON_TIME(held_store, tmp_path):
    """THE TICK. Twelve passes at the live rate, each the pose stage and then
    the gaze stage, while the store HOLDS every reply: every pass returns with
    the reply still held and no store read made on the tick's thread, the
    document is written at the tick's rate inside 391's 300 ms target, and
    once the store answers, the pose is in the reader's ring. Before 393 the
    first pass's read ran on the tick and waited for the reply.

    BRIEF 947a (THE RIDER, the load flake at 967's gate: one pass took 208 ms
    against the 50 ms "on time"): THE CAUSE was the test's yardstick, not the
    tick. It timed each pass, and the document's intervals, on the box's wall
    clock, so a pass that did not wait at all read late whenever the full
    suite's twelve shards kept the process off a CPU; forced (nice 19 beside
    four busy loops on one CPU) it went red the same way. "On time" now means
    what 393 built: the tick never waits on the read (the read is never on the
    tick's thread, and every pass returns while the reply is held), with the
    stage's and document's clock moved by the test."""
    sink = tick_mod.StoreSocketLedger(held_store.path)
    pose = _deployed_pose_reader(sink)
    tick_thread = threading.get_ident()
    on_tick: list[tuple] = []
    get = pose._get

    def recorded(*args, **kwargs):
        if threading.get_ident() == tick_thread:
            on_tick.append(args)
        return get(*args, **kwargs)

    pose._get = recorded
    read_done = threading.Event()
    read_once = pose.read_once

    def once() -> None:
        read_once()
        read_done.set()

    pose.read_once = once
    clock = _Clock()
    doc = pgaze.GazeDocument(str(tmp_path / "gaze.json"), mono=clock)
    stage = pgaze.GazeStage(_StubPersons(), pose=pose, sink=doc, beat=False, clock=clock)
    try:
        for _ in range(12):
            pose(_slot())
            stage(_slot())
            clock.t += TICK_PERIOD_S
        assert on_tick == [], "a store read ran on the tick's thread"
        assert held_store.gets == 0           # every pass returned with the reply held
        assert doc.writes >= 4 and doc.interval_max_ms < pgaze.WRITE_INTERVAL_TARGET_MS, (
            doc.writes, doc.interval_max_ms)
        held_store.hold.set()
        assert read_done.wait(30.0), pose.describe()   # a hang guard, not a deadline
        pose(_slot())
        assert held_store.held >= 1           # the read went through the held reply
        assert pose.poses_seen >= 1, pose.describe()
        assert pose.latest_raw() is not None and pose.latest_raw().yaw_deg == 10.0
    finally:
        stage.close()
        getattr(pose, "close", lambda: None)()
        sink.close()


def test_THE_POSE_READ_HAS_A_SOCKET_OF_ITS_OWN(store):
    """`StoreSocketLedger` is one socket with no lock, so the reader thread
    must not share the sink's: the store sees two connections, not one."""
    sink = tick_mod.StoreSocketLedger(store.path)
    pose = tick_mod.pose_reader_for(sink, faces_path=None, wall=time.time)
    try:
        assert pose.background is True
        pose(_slot())                          # starts the reader thread
        sink.append({"event": "probe"})         # the sink's own connection
        deadline = time.monotonic() + 3.0
        while store.connections < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert store.connections == 2
    finally:
        pose.close()
        sink.close()


def test_A_REPLAY_KEEPS_THE_SYNCHRONOUS_READ(store, tmp_path):
    """A replay's clock is the recording's (391's beat rule), so its pose is
    read inside the tick, from the sink, exactly as before 393."""
    sink = tick_mod.StoreSocketLedger(store.path)
    pose = tick_mod.pose_reader_for(sink, faces_path=str(tmp_path / "f.json"),
                                    wall=time.time)
    try:
        assert pose.background is False
    finally:
        pose.close()
        sink.close()


def test_SINK_DETAIL_CARRIES_THE_POSE_READS_AGE(store, tmp_path):
    """`gaze.sink_detail.counters` -- `tick_summary.stage_counters
    ["gaze.sink_detail"]` -- says how old the pose a tick took was."""
    sink = tick_mod.StoreSocketLedger(store.path)
    pose = tick_mod.pose_reader_for(sink, faces_path=None, wall=time.time)
    stage = pgaze.GazeStage(_StubPersons(), pose=pose,
                            sink=pgaze.GazeDocument(str(tmp_path / "gaze.json")),
                            beat=False)
    try:
        deadline = time.monotonic() + 3.0
        while pose.reads_taken < 1 and time.monotonic() < deadline:
            pose(_slot())
            stage(_slot())
            time.sleep(0.02)
        time.sleep(0.05)
        pose(_slot())
        counters = stage.describe()["sink_detail"]["counters"]
        assert counters["pose_reads_taken"] >= 1
        assert counters["pose_read_age_ms_max_60s"] > 0.0
        assert pose.describe()["read"]["off_tick"] is True
    finally:
        stage.close()
        pose.close()
        sink.close()
