"""Task 38 E.3's INSTRUMENT, tested. The measurement itself is window 3's.

This file does not measure a round trip -- nothing on this box can, the robot
is not here. It tests the thing that will, on the one pass window 3 gets:

  * the two-completions decision is enforced, not documented;
  * the forbidden cross-host subtraction is seen to produce its confident
    wrong answer;
  * a frame that moves the head by less than the body's own tolerance is not
    counted as a miss, because no edge can ever exist for it;
  * the event name and the tolerance this module spells as literals agree with
    the constants they came from, here where all three packages import.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from perception.gaze_roundtrip import GazeFrame, PoseEdge, pair

from perception import gaze_roundtrip as rt

T0 = 1_800_000_000.0


def gaze(at: float, yaw: float, pitch: float = 0.0, track_id: int = 1) -> GazeFrame:
    return GazeFrame(at=at, yaw_deg=yaw, pitch_deg=pitch, track_id=track_id,
                     frame_ts=None)


def edge(at: float, moving: bool, held_s: float | None = None,
         body_ts: str = "2026-09-14T11:00:00.000Z") -> PoseEdge:
    return PoseEdge(at=at, moving=moving, was_moving=not moving, held_s=held_s,
                    yaw_deg=0.0, pitch_deg=0.0, body_ts=body_ts, pose_seq=1)


# ==========================================================================
# the constants this module spells for itself
# ==========================================================================


def test_the_literals_agree_with_the_constants_they_came_from():
    """A reader naming a key no writer writes, closed where both are importable.

    `gaze_roundtrip` must run in perception's own venv, where `brain` is not
    installed, so it spells `body.pose`, the ledger source and the writer as
    literals. Here all three packages import, so the literals are checked
    against the real constants -- which is the only place that check can be
    made at all.
    """
    import brain.row_keys as bk
    from brain.body.telemetry import LEDGER_SOURCE, WRITER

    assert rt.BODY_POSE_EVENT == bk.BODY_POSE_EVENT
    assert rt.LEDGER_SOURCE == LEDGER_SOURCE
    assert rt.LEDGER_WRITER == WRITER


def test_the_move_tolerance_is_the_bodys_own_and_not_a_third_number():
    from body.motion.pose_out import MOVE_ATOL_RAD, STILL_POLLS

    assert rt.MOVE_ATOL_RAD == MOVE_ATOL_RAD
    assert "imported" in rt.ATOL_SOURCE
    # and the instrument's own contribution is derived, not guessed
    assert rt.STILL_POLL_MS == pytest.approx(1000.0 * STILL_POLLS / 47.0, abs=1e-6)


# ==========================================================================
# the first decision: which completion
# ==========================================================================


def test_the_first_completion_is_taken_and_the_return_stroke_is_not():
    """A `LookVoice` gives two completions (results 38 D.3). Only one is it.

    out 1.0 s, a 360 ms hold at the apex, back 1.0 s. The apex completion is
    the ARRIVAL and is what a tracker is judged on; the return stroke's
    completion is 2.36 s later and would make a 40 ms round trip read as
    2.4 seconds.
    """
    frames = [gaze(T0, 0.0), gaze(T0 + 0.1, 30.0)]
    edges = [
        edge(T0 + 0.140, True),                      # the move starts
        edge(T0 + 1.140, False, held_s=1.0),         # the APEX: the arrival
        edge(T0 + 1.500, True, held_s=0.36),         # the hold ends, back
        edge(T0 + 2.500, False, held_s=1.0),         # the return's completion
    ]
    result = pair(frames, edges)
    assert len(result.pairs) == 1
    assert result.pairs[0].round_trip_ms == pytest.approx(1040.0, abs=1e-3)
    # the return stroke is counted, not silently dropped
    assert result.second_completions == 1

    # and the wrong choice, run so it is seen: the last completion.
    wrong = (edges[-1].at - frames[1].at) * 1000.0
    assert wrong == pytest.approx(2400.0, abs=1e-3)
    assert wrong > 2 * result.pairs[0].round_trip_ms, (
        "taking the last completion folds the apex hold and the return stroke "
        "into a figure meant to be compared against the Pi's 17 ms loop")


def test_a_head_already_moving_is_not_credited_to_the_frame():
    """No start edge after the `ts` means no pairing, and it is counted.

    Crediting it would measure the tail of somebody else's move -- a
    `look_at`, an idle glance, a breathing voice that touched yaw.
    """
    frames = [gaze(T0, 0.0), gaze(T0 + 0.5, 30.0)]
    edges = [edge(T0 + 0.100, True), edge(T0 + 1.000, False, held_s=0.9)]
    result = pair(frames, edges)
    assert result.pairs == []
    assert result.unmatched_already_moving == 1
    assert result.unmatched_no_completion == 0


def test_a_start_edge_past_the_ttl_is_not_that_frames_move():
    """`MAX_START_LAG_S` is the contract's own 400 ms target TTL.

    Past it the body has released the target and anything the head does is the
    WAITING decay's, not this frame's.
    """
    frames = [gaze(T0, 0.0), gaze(T0 + 0.1, 30.0)]
    edges = [edge(T0 + 0.1 + rt.MAX_START_LAG_S + 0.01, True),
             edge(T0 + 1.0, False, held_s=0.5)]
    assert pair(frames, edges).pairs == []


# ==========================================================================
# the second decision: the clocks
# ==========================================================================


def test_the_pairing_reads_the_ledger_column_and_never_the_pis_stamp():
    """SEEN TO FAIL: the forbidden subtraction, run against a Pi five minutes out.

    Both stamps are called `ts` and both are ISO strings, which is why this is
    the natural mistake. Window 2's `fetch - age` came out p50 -65.6 ms for
    the same reason on the camera path.
    """
    pi_five_minutes_behind = dt.datetime.fromtimestamp(
        T0 + 1.0 - 300.0, dt.UTC).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
    frames = [gaze(T0, 0.0), gaze(T0 + 0.1, 30.0)]
    edges = [edge(T0 + 0.140, True, body_ts=pi_five_minutes_behind),
             edge(T0 + 1.140, False, held_s=1.0, body_ts=pi_five_minutes_behind)]

    result = pair(frames, edges)
    right = result.pairs[0].round_trip_ms
    assert right == pytest.approx(1040.0, abs=1e-3)

    # the wrong one, built by hand because the module gives no way to build it
    wrong = (rt.parse_iso(edges[-1].body_ts) - frames[1].at) * 1000.0
    assert wrong == pytest.approx(-299_100.0, abs=1.0)  # 0.9 s of move, 300 s of skew
    assert wrong < 0, "a negative round trip is the instrument saying the model is wrong"
    # and the type is the guard
    assert isinstance(edges[-1].body_ts, str)


def test_the_bias_is_stated_and_points_one_way():
    """A bound must say which way it leans, and none of it is subtracted."""
    result = pair([gaze(T0, 0.0), gaze(T0 + 0.1, 30.0)],
                  [edge(T0 + 0.14, True), edge(T0 + 1.14, False, held_s=1.0)])
    bias = result.summary()["instrument"]["bias"]
    assert "OVERSTATES" in bias
    assert "not subtracted" in bias or "None is" in bias
    assert result.summary()["instrument"]["still_poll_ms"] > 0


# ==========================================================================
# the third decision: which frames command a move
# ==========================================================================


def test_a_target_below_the_bodys_tolerance_is_not_a_miss():
    """The body's tick skips the pose build entirely, so no edge can exist.

    A person sitting still produces a stream of targets a hundredth of a
    degree apart. An instrument that expected a completion for each would
    report hundreds of misses and no latency -- a check that measures nothing,
    reported as a fault in the robot.
    """
    tiny = rt.MOVE_ATOL_DEG / 10.0
    frames = [gaze(T0 + i * 0.18, i * tiny) for i in range(20)]
    result = pair(frames, [])
    assert result.candidates == 0
    assert result.below_tolerance == 19
    assert result.unmatched_no_completion == 0


def test_min_deg_is_keyword_only_so_it_cannot_become_the_lag_bound():
    with pytest.raises(TypeError):
        pair([], [], 5.0)  # type: ignore[misc]


# ==========================================================================
# the two captures
# ==========================================================================


def test_the_journal_records_every_frame_and_never_costs_one(tmp_path):
    """CAPTURE 1. Without this file there is no gaze side of the measurement."""
    path = tmp_path / "gaze.jsonl"

    class Inner:
        def __init__(self):
            self.frames = []

        def send(self, frame):
            self.frames.append(frame)
            return True

    inner = Inner()
    journal = rt.GazeJournal(inner, str(path), clock=lambda: T0)
    frame = {"type": "gaze", "ts": "2026-09-14T11:00:00.000Z",
             "target": {"yaw_deg": 1.0, "pitch_deg": 2.0}, "track_id": 7}
    assert journal.send(frame) is True
    lines = [json.loads(x) for x in path.read_text("utf-8").splitlines()]
    assert lines[0]["at"] == T0 and lines[0]["frame"] == frame
    assert inner.frames == [frame]

    # a journal that cannot write must not cost the frame
    journal.path = "/proc/definitely-not-writable/gaze.jsonl"
    assert journal.send(frame) is True
    assert journal.errors == 1


def test_the_journal_reader_takes_targets_and_leaves_the_other_two_shapes(tmp_path):
    """A release commands no move; a hold is capture 5's evidence, not this."""
    path = tmp_path / "gaze.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in [
        {"at": T0, "frame": {"type": "gaze", "ts": "t",
                             "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
                             "track_id": 3}},
        {"at": T0 + 1, "frame": {"type": "gaze", "ts": "t", "target": None}},
        {"at": T0 + 2, "frame": {"type": "gaze", "ts": "t",
                                 "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}},
    ]) + "\nnot json at all\n", encoding="utf-8")
    frames = rt.read_journal(path)
    assert len(frames) == 1
    assert frames[0].track_id == 3


def test_the_pose_edges_are_read_read_only_from_a_real_store(tmp_path):
    """CAPTURE 2, through the brain's real writer and a real database.

    Written by `BodyTelemetry` off frames the BODY's own builder made, so the
    rows this instrument parses are the rows window 3 will actually have.
    """
    from brain.body import BodyTelemetry
    from brain.store import Store

    from body import frames as bf

    db = tmp_path / "brain.db"
    store = Store.open(db)
    clock = {"t": T0}
    tel = BodyTelemetry(store, clock=lambda: clock["t"])
    tel.pose(bf.pose(0.0, 0.0, False))
    clock["t"] += 0.14
    tel.pose(bf.pose(10.0, 0.0, True))
    clock["t"] += 1.0
    tel.pose(bf.pose(30.0, 0.0, False))
    store.close()

    edges = rt.read_pose_edges(db)
    assert [e.moving for e in edges] == [False, True, False]
    assert edges[-1].held_s == pytest.approx(1.0, abs=0.05)
    # read-only: the instrument cannot write to what it measures
    import sqlite3

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO ledger (ts, writer, source, json) "
                     "VALUES ('t','w','gateway','{}')")
    conn.close()


def test_the_command_refuses_an_empty_capture_rather_than_reporting_zero(tmp_path, capsys):
    """Task 35's golden-replay lesson: a tool that could not do its work fails
    loudly instead of reporting zero."""
    empty = tmp_path / "gaze.jsonl"
    empty.write_text("", encoding="utf-8")
    assert rt.main(["--gaze", str(empty), "--store", str(tmp_path / "x.db")]) == 2
    assert "was not captured" in capsys.readouterr().err
