"""Brief 802 Part A: the guided gesture session's capture (`perception/gestures_kept.py`).

For the whole session perception keeps EVERY frame it receives, at the size and
rate it receives them (the Pi's own JPEG bytes, no pacing, no downscale), each
with its capture time, under `<root>/<UTC day>/<session>/` mode 700. The
session is the console's `state.yardstick.gestures` row, read off the tick by
the capture's own reader; the tick's only cost is one ring append and, while a
session is open, one `put_nowait` to a bounded queue a writer thread drains. A
full queue drops the frame, counts it and reports it; it never blocks the tick.

  a session keeps every frame offered between start and stop and none outside
  (the frames received between the start and the reader's first sight of the
  row are taken from the ring);
  the bound ends a session with no stop;
  a frame directory is mode 700 (root, day, session), each file 600;
  a full queue drops and counts, and the count is in the session's record;
  a session id that is not the console's shape is refused, nothing written;
  the tick offers every fresh frame and no stale one.

Every day is derived from the wall clock the test seeds (no date literal).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import stat
import time
from typing import Any

import pytest
from perception.ingest_head import Frame

#: A wall clock derived from now, so the UTC day is read off it.
WALL0 = float(int(time.time()))
#: The Pi's frames at about 9 Hz, each with distinct bytes.
STEP = 0.11


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _session_id(at: float) -> str:
    return "g-" + dt.datetime.fromtimestamp(at, dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def _day(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).strftime("%Y-%m-%d")


def _frame(n: int, at: float, *, age_ms: float | None = 40.0) -> Frame:
    payload = b"\xff\xd8pi-frame-%05d\xff\xd9" % n
    return Frame(etag=f'"salt-j{n}"', seq=n, salt="salt", recv_ts=_iso(at),
                 recv_monotonic=at - WALL0, fetch_ms=8.0, decode_ms=4.0,
                 bytes_len=len(payload), payload=payload, frame_age_ms=age_ms,
                 arrived_at=at)


class Rows:
    """`state.yardstick.gestures` as the console writes it, behind `get`."""

    def __init__(self) -> None:
        self.row: dict[str, Any] | None = None
        self.reads = 0

    def get(self, table: str, key: str) -> dict[str, Any] | None:
        assert (table, key) == ("state", "yardstick.gestures")
        self.reads += 1
        return None if self.row is None else {"key": key, "json": dict(self.row)}

    def start(self, at: float, *, bound_s: float = 300.0, session: str | None = None) -> str:
        sid = session or _session_id(at)
        self.row = {"session": sid, "day": _day(at), "started_at": at,
                    "started_ts": _iso(at), "bound_s": bound_s,
                    "passes": ["near", "far"], "stopped_at": None, "ended_by": None}
        return sid

    def stop(self, at: float) -> None:
        assert self.row is not None
        self.row = dict(self.row, stopped_at=at, ended_by="stop")


class Clock:
    def __init__(self, at: float) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


def _capture(tmp_path: pathlib.Path, rows: Rows, clock: Clock, **kw: Any):
    from perception.gestures_kept import GestureCapture

    return GestureCapture(tmp_path / "gestures", get=rows.get, wall=clock,
                          start_threads=False, **kw)


def _kept(root: pathlib.Path, at: float, sid: str) -> list[dict[str, Any]]:
    path = root / _day(at) / sid / "frames.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _record(root: pathlib.Path, at: float, sid: str) -> dict[str, Any]:
    return json.loads((root / _day(at) / sid / "capture.json").read_text())


def test_a_session_keeps_every_frame_between_start_and_stop_and_none_outside(tmp_path):
    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    root = tmp_path / "gestures"
    start, stop = WALL0 + 1.0, WALL0 + 3.0
    offered: list[Frame] = []
    reader_saw_start = reader_saw_stop = False
    for n in range(45):
        at = WALL0 + n * STEP
        clock.at = at
        if at >= start and rows.row is None:
            sid = rows.start(start)
        if at >= stop and rows.row and rows.row["stopped_at"] is None:
            rows.stop(stop)
        #: the reader runs a little behind the row, as it does off the tick
        if not reader_saw_start and at >= start + 0.4:
            cap.poll()
            reader_saw_start = True
        if not reader_saw_stop and at >= stop + 0.7:
            cap.poll()
            reader_saw_stop = True
        f = _frame(n, at)
        offered.append(f)
        cap.offer(f)
    cap.drain()
    kept = _kept(root, start, sid)
    want = [f for f in offered if start <= f.arrived_at < stop]
    assert [k["seq"] for k in kept] == [f.seq for f in want], "every frame, none outside"
    assert want[0].arrived_at < start + 0.4, "the frames before the reader saw it are kept"
    day = root / _day(start) / sid
    for k, f in zip(kept, want, strict=True):
        assert (day / k["file"]).read_bytes() == f.payload, "the Pi's bytes, as received"
        assert k["bytes"] == len(f.payload)
        assert k["received_at"] == pytest.approx(f.arrived_at)
        assert k["captured_at"] == pytest.approx(f.arrived_at - 0.040), "its capture time"
    rec = _record(root, start, sid)
    assert rec["frames"] == len(want) and rec["dropped"] == 0
    assert rec["ended_by"] == "stop" and rec["end_at"] == pytest.approx(stop)
    assert rec["bytes"] == sum(len(f.payload) for f in want)
    assert rec["open"] is False


def test_the_bound_ends_a_session_with_no_stop(tmp_path):
    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    root = tmp_path / "gestures"
    sid = rows.start(WALL0, bound_s=2.0)
    cap.poll()
    offered = []
    for n in range(40):
        at = WALL0 + n * STEP
        clock.at = at
        if n % 5 == 0:
            cap.poll()
        f = _frame(n, at)
        offered.append(f)
        cap.offer(f)
    clock.at = WALL0 + 10.0
    cap.poll()
    cap.drain()
    kept = _kept(root, WALL0, sid)
    assert [k["seq"] for k in kept] == [f.seq for f in offered if f.arrived_at < WALL0 + 2.0]
    rec = _record(root, WALL0, sid)
    assert rec["ended_by"] == "bound" and rec["open"] is False
    assert cap.describe()["open"] is None


def test_the_bound_is_capped_here_whatever_the_row_says(tmp_path):
    from perception import gestures_kept as gk

    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    rows.start(WALL0, bound_s=10 * gk.MAX_BOUND_S)
    cap.poll()
    assert cap.describe()["open"]["end_at"] == pytest.approx(WALL0 + gk.MAX_BOUND_S)
    assert "fill the disk" in gk.BOUND_WHY


def test_a_frame_directory_is_mode_700_and_each_file_600(tmp_path):
    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    root = tmp_path / "gestures"
    sid = rows.start(WALL0)
    cap.poll()
    cap.offer(_frame(1, WALL0 + 0.1))
    cap.drain()
    for d in (root, root / _day(WALL0), root / _day(WALL0) / sid):
        assert stat.S_IMODE(os.stat(d).st_mode) == 0o700, d
    for f in (root / _day(WALL0) / sid).iterdir():
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600, f


def test_a_full_queue_drops_counts_and_reports_and_never_blocks(tmp_path):
    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock, queue_max=4)
    root = tmp_path / "gestures"
    sid = rows.start(WALL0)
    cap.poll()
    for n in range(10):
        clock.at = WALL0 + n * STEP
        t0 = time.perf_counter()
        cap.offer(_frame(n, clock.at))
        assert time.perf_counter() - t0 < 0.05, "an offer never waits"
    rows.stop(WALL0 + 5.0)
    clock.at = WALL0 + 6.0
    cap.poll()
    cap.drain()
    rec = _record(root, WALL0, sid)
    #: four frames fill the queue and the other six are dropped, counted
    assert rec["frames"] + rec["dropped"] == 10 and rec["dropped"] >= 6
    assert cap.describe()["counters"]["dropped"] == rec["dropped"]


def test_a_session_id_that_is_not_the_consoles_shape_writes_nothing(tmp_path):
    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    rows.start(WALL0, session="../../escape")
    cap.poll()
    cap.offer(_frame(1, WALL0 + 0.1))
    cap.drain()
    assert cap.describe()["open"] is None
    assert cap.describe()["counters"]["refused_rows"] == 1
    assert not (tmp_path / "gestures").exists()
    assert not (tmp_path / "escape").exists()


def test_nothing_is_kept_with_no_session_and_the_ring_is_bounded(tmp_path):
    from perception import gestures_kept as gk

    rows, clock = Rows(), Clock(WALL0)
    cap = _capture(tmp_path, rows, clock)
    for n in range(400):
        clock.at = WALL0 + n * STEP
        cap.offer(_frame(n, clock.at))
    cap.poll()
    cap.drain()
    assert not (tmp_path / "gestures").exists()
    assert cap.describe()["ring"] <= gk.RING_MAX


def test_the_root_is_outside_the_scene_ring_the_repo_and_bench():
    from perception import gestures_kept as gk
    from perception import scenes_kept

    root = pathlib.Path(gk.DEFAULT_DIR).expanduser().resolve()
    scenes = pathlib.Path(scenes_kept.DEFAULT_DIR).expanduser().resolve()
    repo = pathlib.Path(__file__).resolve().parents[2]
    assert scenes not in (root, *root.parents) and root not in scenes.parents
    assert repo not in root.parents
    assert "bench" not in root.parts


def test_the_tick_offers_every_fresh_frame_and_no_stale_one():
    from perception.ingest_head import FrameSlot
    from perception.tick import PerceptionTick

    class Ingest:
        def __init__(self) -> None:
            self.n = 0

        def poll(self):
            from perception.ingest_head import FetchResult

            self.n += 1
            fresh = self.n % 2 == 1
            f = _frame(self.n, WALL0 + self.n * STEP)
            slot = FrameSlot(frame=f, fresh=fresh, age_s=0.0, camera="ok",
                             camera_ok=True, dark_s=0.0, frozen_s=0.0)
            return slot, FetchResult(kind="fresh" if fresh else "unchanged", status=200,
                                     etag=f.etag, fetch_ms=1.0, recv_ts=f.recv_ts,
                                     recv_monotonic=f.recv_monotonic)

    class Capture:
        def __init__(self) -> None:
            self.seen: list[int] = []

        def offer(self, frame) -> None:
            self.seen.append(frame.seq)

    class Sink:
        def append(self, value, *, writer="x") -> None:
            pass

    cap = Capture()
    tick = PerceptionTick(ingest=Ingest(), ledger=Sink(), capture=cap)
    tick._publish = lambda slot, result: None  # the fault line is not this test's
    for _ in range(6):
        tick.tick()
    assert cap.seen == [1, 3, 5]
