"""BRIEF 391: perception's write cadence stays inside the relay's horizon.

THE FINDING (390's restart, gx10-1, 2026-11-07): with the boot quiet correctly
ended at the first fresh frame, the new brain read a gaze document 455 ms old
against the relay's 400 ms horizon (14:27:13.620Z); later `last_error` read
408 ms and `feed.flaps` 3, with nobody in frame.

THE CAUSE, MEASURED (read-only, 14:32Z to 14:36Z):

  * `gaze.json`'s mtime over 120 s: 645 writes, interval p50 153 ms, p90 291,
    p99 382, max 470, 162 over 250 ms and 6 over 400 -- a ~270 ms gap about
    every 545 ms.
  * `tick_summary.stages` over the 61 rows from 13:35Z to 14:35Z: `pose` p50
    0.38 to 0.58 ms and p95 179 to 189 ms in EVERY minute, max 647 ms; `room`
    and `publish` max about 200 ms; every other stage under 18 ms.
  * `pose` is `PoseReader.poll`, a synchronous `get` over the store socket,
    answered on the brain's event loop. The document was written only from
    inside the tick (`GazeStage.__call__` -> `heartbeat`), so every wait the
    tick made on the brain was a gap in the document.

AS BUILT: the heartbeat is also asked from a beat thread of its own
(`GazeStage.beat_once`, every `BEAT_POLL_S`), gated on the tick having reached
the stage within `BEAT_TICK_ALIVE_S`, so a STOPPED tick still goes stale at
the relay; and the document times its own landed writes
(`interval_max_ms_60s`, on `tick_summary.stage_counters["gaze.sink_detail"]`).
The horizon and the relay are unchanged.
"""

from __future__ import annotations

import heapq
import json
import pathlib
import threading
import time

from brain.body import Hub
from brain.body.gaze_relay import GazeRelay
from perception.body_pose import PoseReader
from perception.ingest_head import FrameSlot

from perception import gaze as pgaze
from perception import tick as tick_mod

T0 = 1_794_061_000.0
#: The live tick: `PERCEPTION_PULL_HZ=14` on gx10-1.
TICK_PERIOD_S = 1.0 / 14.0
#: A pass with no store wait: `tick_summary.stages.total.p50_ms` read 18.6.
FAST_PASS_S = 0.019
#: A pass whose `pose` read waited on the brain: p95 180 to 189 ms, every
#: minute of the hour; about one pass in five (mean 36.4 ms over p50 0.4).
POSE_WAIT_S = 0.185
POSE_WAIT_EVERY = 5
#: The hour's longest `pose` read, 647 ms (14:28:06Z); and how often a pass
#: that long is put in the fixture (once in ~6 s, more often than live).
SLOW_PASS_S = 0.647
SLOW_PASS_EVERY = 84
RELAY_POLL_S = 1.0 / 30.0


class _StubPersons:
    people = None
    tracker = None


def _slot(at: float) -> FrameSlot:
    """A stale tick: nobody in frame, so the gaze stage only heartbeats --
    the live condition of the finding (`feed.condition` idle)."""
    return FrameSlot(frame=None, fresh=False, age_s=0.1, camera="ok", camera_ok=True,
                     dark_s=0.0, frozen_s=0.0, frame_age_ms=None,
                     frame_arrived_at=at)


def _stage(path: pathlib.Path, mono, wall, **kw) -> pgaze.GazeStage:
    doc = pgaze.GazeDocument(str(path), clock=wall)
    # The document's own interval record runs on the simulated clock where
    # it has one (391); the control arm needs only the writes.
    if hasattr(doc, "_mono"):
        doc._mono = mono
    return pgaze.GazeStage(_StubPersons(), pose=PoseReader(lambda *a: None),
                           sink=doc, clock=mono, wall=wall, **kw)


# ==========================================================================
# 1. the writer's interval under a slow pass stays under the horizon
# ==========================================================================


def _document_gaps_across_a_slow_pass(path: pathlib.Path, **kw) -> list[float]:
    """Real threads and the real clock: one pass reaches the gaze stage, the
    next waits `SLOW_PASS_S` (the hour's longest pose read) before it does.
    The gaps are between distinct envelope `ts` values a 2 ms sampler saw."""
    stage = pgaze.GazeStage(_StubPersons(), pose=PoseReader(lambda *a: None),
                            sink=pgaze.GazeDocument(str(path)), **kw)
    seen: list[float] = []
    stop = threading.Event()

    def sample() -> None:
        while not stop.is_set():
            try:
                ts = json.loads(path.read_text("utf-8"))["ts"]
            except (OSError, ValueError, KeyError):
                ts = None
            if ts is not None and (not seen or ts != seen[-1]):
                seen.append(ts)
            time.sleep(0.002)

    sampler = threading.Thread(target=sample, daemon=True)
    try:
        stage(_slot(time.time()))
        sampler.start()
        time.sleep(SLOW_PASS_S)            # the next pass, waiting on the store
        stage(_slot(time.time()))
        time.sleep(0.15)
    finally:
        stop.set()
        if sampler.is_alive():
            sampler.join(timeout=1.0)
        getattr(stage, "close", lambda: None)()   # 391's; the control has none
    return [b - a for a, b in zip(seen, seen[1:], strict=False)]


def test_a_slow_pass_no_longer_opens_a_gap_in_the_document(tmp_path):
    """RED BEFORE 391: the document was written only from the tick, so a pass
    that waited 647 ms on the store left a 647 ms gap at the relay.

    The control arm first: the same pass with the beat off (every hand-driven
    rig's default) opens the gap, so the second arm is measuring the fix and
    not a rig that cannot fail."""
    gaps = _document_gaps_across_a_slow_pass(tmp_path / "control.json")
    assert max(gaps) * 1000.0 > pgaze.TARGET_TTL_MS, gaps

    gaps = _document_gaps_across_a_slow_pass(tmp_path / "gaze.json", beat=True)
    assert gaps, "the sampler saw the document rewritten"
    assert max(gaps) * 1000.0 < pgaze.TARGET_TTL_MS, gaps


def test_a_stopped_tick_stops_the_beat(tmp_path):
    """`stale` keeps meaning "the writer stopped": the beat writes only while
    the tick has reached the stage within `BEAT_TICK_ALIVE_S`, and not before
    the first tick at all."""
    path = tmp_path / "gaze.json"
    mono, wall = [100.0], [T0]
    stage = _stage(path, lambda: mono[0], lambda: wall[0])

    assert stage.beat_once(now=mono[0]) is False
    assert not path.exists(), "no beat before the first tick"

    stage(_slot(wall[0]))                              # the tick's own write
    assert stage.heartbeats == 1
    mono[0] += 0.05
    assert stage.beat_once(now=mono[0]) is False, "not due yet"
    mono[0] += 0.075
    wall[0] += 0.125
    assert stage.beat_once(now=mono[0]) is True
    assert stage.beats_off_tick == 1

    # the tick goes quiet: the beat carries it up to the bound, and no further
    while mono[0] < 100.0 + pgaze.BEAT_TICK_ALIVE_S - pgaze.BEAT_POLL_S:
        mono[0] += pgaze.BEAT_POLL_S
        wall[0] += pgaze.BEAT_POLL_S
        stage.beat_once(now=mono[0])
    written = json.loads(path.read_text("utf-8"))["ts"]
    assert written > T0 + pgaze.BEAT_TICK_ALIVE_S - 0.2
    mono[0] = 100.0 + pgaze.BEAT_TICK_ALIVE_S + 0.01
    wall[0] = T0 + pgaze.BEAT_TICK_ALIVE_S + 0.01
    assert stage.beat_once(now=mono[0]) is False
    assert stage.beat_polls_withheld == 1
    assert json.loads(path.read_text("utf-8"))["ts"] == written

    # the next pass brings it back
    stage(_slot(wall[0]))
    mono[0] += pgaze.HEARTBEAT_PERIOD_S
    assert stage.beat_once(now=mono[0]) is True
    assert stage.describe()["counters"]["beat_polls_withheld"] == 1


# ==========================================================================
# 2. the health field: the last minute's max write interval
# ==========================================================================


def test_the_last_minutes_max_write_interval_is_on_tick_summary(tmp_path):
    """RED BEFORE 391: nothing in perception measured its own write interval;
    the only reading was the relay's `stale` after the fact."""
    mono, wall = [10.0], [T0]
    doc = pgaze.GazeDocument(str(tmp_path / "gaze.json"),
                             clock=lambda: wall[0], mono=lambda: mono[0])
    counters = doc.describe()["counters"]
    assert counters["intervals_60s"] == 0
    assert "interval_max_ms_60s" not in counters, "a max of nothing is not 0 ms"

    for step in (0.0, 0.1, 0.1, 0.45, 0.1):            # one 450 ms gap
        mono[0] += step
        assert doc.heartbeat()
    counters = doc.describe()["counters"]
    assert counters["interval_max_ms_60s"] == 450.0
    assert counters["intervals_over_horizon"] == 1
    assert counters["intervals_over_target"] == 1
    assert counters["intervals"] == 4

    stage = pgaze.GazeStage(_StubPersons(), pose=PoseReader(lambda *a: None),
                            sink=doc, clock=lambda: mono[0], wall=lambda: wall[0])
    row = tick_mod.PerceptionTick(stages=[stage],
                                  ledger=tick_mod.LogLedger("test")).summary_row()
    on_row = row["stage_counters"]["gaze.sink_detail"]
    assert on_row["interval_max_ms_60s"] == 450.0
    assert on_row["intervals_over_horizon"] == 1

    # a minute of 100 ms writes later, the 450 has rolled out of the window
    # and stays in the lifetime max
    for _ in range(int(pgaze.WRITE_INTERVAL_WINDOW_S / 0.1) + 5):
        mono[0] += 0.1
        doc.heartbeat()
    counters = doc.describe()["counters"]
    assert counters["interval_max_ms_60s"] < 101.0
    assert counters["interval_max_ms"] == 450.0


def test_the_deployed_builder_turns_the_beat_on_and_a_replay_does_not(
        monkeypatch, tmp_path):
    """The beat is the deployed path's (`faces_path` None, the live gaze
    document); a replay, which passes its own `faces_path`, writes from the
    tick as before."""
    from perception.faces_stage import FrameFaces

    class StubFaceStage:
        def __init__(self, **kw):
            self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
            self.frame = None

        def stages(self):
            return []

        def describe(self):
            return {}

        def close(self):
            pass

    monkeypatch.setattr("perception.faces_stage.FaceStage", StubFaceStage)
    sink = tick_mod.LogLedger("test")
    _s, info, close, _save = tick_mod.build_stages(
        sink, gaze_path=str(tmp_path / "gaze.json"), persist=False, crops=False)
    close()
    assert info["gaze"]["beat"]["on"] is True
    _s, info, close, _save = tick_mod.build_stages(
        sink, faces_path=str(tmp_path / "faces.json"), persist=False, crops=False)
    close()
    assert info["gaze"]["beat"]["on"] is False


# ==========================================================================
# 3. the relay's flaps do not rise over a minute at the production cadence
# ==========================================================================


def _a_minute_at_the_live_cadence(tmp_path: pathlib.Path, *, beat: bool):
    """Perception's tick (14 Hz, `run`'s resync-when-behind), with the pose
    wait on one pass in five and a 647 ms pass every 84th, against the real
    relay polling at 30 Hz -- one shared simulated clock, events in time
    order. The beat polls every `BEAT_POLL_S`, as its thread does, when on."""
    path = tmp_path / "gaze.json"
    now = [0.0]
    mono = lambda: now[0]          # noqa: E731
    wall = lambda: T0 + now[0]     # noqa: E731
    stage = _stage(path, mono, wall)
    relay = GazeRelay(Hub(), path=path, clock=wall)

    events: list[tuple[float, int, str]] = []
    # the tick's passes: the gaze stage is reached at the END of each pass
    t, k, next_at = 0.0, 0, 0.0
    while t < 75.0:
        k += 1
        cost = FAST_PASS_S
        if k % POSE_WAIT_EVERY == 0:
            cost += POSE_WAIT_S
        if k % SLOW_PASS_EVERY == 0:
            cost += SLOW_PASS_S
        heapq.heappush(events, (t + cost, 0, "gaze"))
        next_at += TICK_PERIOD_S
        done = t + cost
        if done > next_at:
            behind = done - next_at
            next_at += TICK_PERIOD_S * (int(behind / TICK_PERIOD_S) + 1)
        t = next_at
    if beat:
        b = 0.0
        while b < 75.0:
            heapq.heappush(events, (b, 1, "beat"))
            b += pgaze.BEAT_POLL_S
    r = 0.5
    while r < 75.0:
        heapq.heappush(events, (r, 2, "relay"))
        r += RELAY_POLL_S

    marks: dict[str, tuple[int, int]] = {}
    while events:
        at, _o, what = heapq.heappop(events)
        now[0] = at
        if what == "gaze":
            stage(_slot(wall()))
        elif what == "beat":
            stage.beat_once(now=at)
        else:
            relay.poll(now=wall())
        if "start" not in marks and at >= 10.0:
            marks["start"] = (relay.feed.flaps, relay.counters.stale)
        if "end" not in marks and at >= 70.0:
            marks["end"] = (relay.feed.flaps, relay.counters.stale)
    return marks, stage.sink.describe()["counters"]


def test_the_relays_flaps_do_not_rise_over_a_minute_at_the_live_cadence(tmp_path):
    """RED BEFORE 391 (there was no beat to drive).

    The control arm first: the tick-only writer under this minute goes stale
    and flaps, as the live relay did (stale 82 of 8,205 polls, flaps 18), so
    the fixture carries the fault. With the beat, the same minute costs the
    relay no stale poll and no flap, and the document's own max interval
    sits under 300 ms."""
    (tmp_path / "control").mkdir()
    marks, _ = _a_minute_at_the_live_cadence(tmp_path / "control", beat=False)
    assert marks["end"][1] > marks["start"][1], marks
    assert marks["end"][0] > marks["start"][0], marks

    marks, counters = _a_minute_at_the_live_cadence(tmp_path, beat=True)
    assert marks["end"] == marks["start"], marks
    assert marks["end"][1] == 0, "not one stale poll"
    assert counters["interval_max_ms_60s"] < pgaze.WRITE_INTERVAL_TARGET_MS
    assert counters["intervals_over_target"] == 0
    assert counters["intervals_over_horizon"] == 0
