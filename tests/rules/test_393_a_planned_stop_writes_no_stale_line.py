"""BRIEF 393 (4) and the race beside it: the relay's silences at a restart.

(4) `/health.body.gaze_relay.last_error` KEPT THE BOOT QUIET'S VALUE. 391's
read: "8860 ms old against a 400 ms horizon" for the whole life of the child.
During the boot quiet (390) the relay reads the OUTGOING perception's last
document, holds the silence -- no row, no line -- and still wrote its error
to `last_error`, where nothing ever cleared it. As built: the error written
while the quiet held is cleared when the quiet ends on a fresh document, and
its text is kept on `feed.boot.cleared_error`.

THE RACE. At 2026-11-07 18:11:56.926Z the OUTGOING child wrote "WARNING
brain.body.gaze_relay: gaze relay: stale (449 ms old against a 400 ms
horizon)". `tools/restart_ordered.py` stopped perception at about 18:11:56.5Z
and the old brain's relay is stopped only later, in `before_drain` (390), so
a poll in that gap read the stopped producer's document past the horizon. It
missed at 16:36Z and 17:34Z and hit at 18:11Z. As built: perception's
`GazeStage.close` (SIGTERM -> `close_all`) writes its last document marked
`"stopped": true` (`GazeDocument.stop`), and the relay reads that as
`stopped` -- INFO, no `last_error`, whatever its age. A producer that dies
without closing writes no such document and still reads `stale`.
`tools/restart_ordered.py` is unchanged.
"""

from __future__ import annotations

import json
import logging
import pathlib

from brain.body import Hub
from brain.body import gaze_relay as relay_mod
from brain.body.gaze_relay import GAZE_BOOT_QUIET_S, GazeRelay

from perception import gaze as pgaze

T0 = 1_794_000_000.0
POLL_S = 1.0 / 30.0


class _Clock:
    def __init__(self, at: float) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


class _StubPersons:
    people = None
    tracker = None


def _warnings(caplog) -> list[str]:
    return [f"{r.levelname} {r.name}: {r.getMessage()}" for r in caplog.records
            if r.levelno >= logging.WARNING]


def _write(path: pathlib.Path, ts: float, seq: int = 0) -> None:
    path.write_text(json.dumps({"ts": ts, "seq": seq, "frames": []}))


def test_LAST_ERROR_IS_EMPTY_AFTER_THE_BOOT_QUIET(tmp_path):
    """(4). The outgoing producer's document, 8.86 s old, read through the
    quiet; then the new producer's first document ends it."""
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    _write(gaze, T0 - 8.86)
    relay = GazeRelay(Hub(), path=gaze, clock=clock, boot_quiet_s=GAZE_BOOT_QUIET_S)
    for _ in range(30):
        relay.poll(now=clock.at)
        clock.at += POLL_S
    held = relay.snapshot(now=clock.at)
    assert held["feed"]["boot"]["ended_by"] is None
    assert held["last_error"] is not None and "stale" in held["last_error"]
    _write(gaze, clock.at, seq=1)                 # the new producer's first
    relay.poll(now=clock.at)
    snap = relay.snapshot(now=clock.at)
    assert snap["feed"]["boot"]["ended_by"] == "frame"
    assert snap["last_error"] is None, snap["last_error"]
    assert "stale" in (snap["feed"]["boot"]["cleared_error"] or "")


def test_A_REAL_ERROR_AFTER_THE_QUIET_IS_NOT_CLEARED(tmp_path):
    """Only the quiet's own error goes: a stale after the first frame is the
    running producer's, and it stands on `last_error` as before."""
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    _write(gaze, T0 - 8.86)
    relay = GazeRelay(Hub(), path=gaze, clock=clock, boot_quiet_s=GAZE_BOOT_QUIET_S)
    relay.poll(now=clock.at)
    _write(gaze, clock.at, seq=1)
    relay.poll(now=clock.at)
    clock.at += 5.0                               # the producer stops writing
    relay.poll(now=clock.at)
    snap = relay.snapshot(now=clock.at)
    assert snap["last_error"] is not None and "stale" in snap["last_error"]
    assert snap["feed"]["boot"]["cleared_error"] is not None   # the quiet's, earlier


def _running_relay(gaze: pathlib.Path, clock: _Clock) -> GazeRelay:
    """The outgoing child's relay: boot quiet long over, the feed idle."""
    relay = GazeRelay(Hub(), path=gaze, clock=clock, boot_quiet_s=GAZE_BOOT_QUIET_S)
    relay.poll(now=clock.at)
    return relay


def _producer(gaze: pathlib.Path, clock: _Clock) -> pgaze.GazeStage:
    return pgaze.GazeStage(_StubPersons(), pose=_NoPose(), clock=clock, wall=clock,
                           sink=pgaze.GazeDocument(str(gaze), clock=clock),
                           beat=False)


class _NoPose:
    def latest(self, *, now=None):
        return None


def _poll_for(relay: GazeRelay, clock: _Clock, seconds: float) -> None:
    end = clock.at + seconds
    while clock.at < end:
        relay.poll(now=clock.at)
        clock.at += POLL_S


def test_A_PLANNED_PERCEPTION_STOP_WRITES_NO_STALE_LINE(tmp_path, caplog):
    """THE RACE, both ways round with one harness: perception's own document,
    written by its own `GazeStage`, read by the outgoing child's relay for the
    ~0.4 s `restart_ordered.py` leaves between the two stops -- and for 5 s,
    longer than any restart takes. The control producer is killed (no
    `close`), and it must still read `stale` at WARNING."""
    from perception.ingest_head import FrameSlot

    def slot():
        return FrameSlot(frame=None, fresh=False, age_s=0.1, camera="ok",
                         camera_ok=True, dark_s=0.0, frozen_s=0.0,
                         frame_age_ms=None, frame_arrived_at=clock.at)

    # control: a killed producer
    clock = _Clock(T0)
    killed = tmp_path / "killed.json"
    stage = _producer(killed, clock)
    stage(slot())
    relay = _running_relay(killed, clock)
    with caplog.at_level(logging.INFO):
        _poll_for(relay, clock, 5.0)
    assert any("stale" in line for line in _warnings(caplog)), _warnings(caplog)
    caplog.clear()

    # the planned stop: SIGTERM -> close_all -> GazeStage.close
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    stage = _producer(gaze, clock)
    stage(slot())
    relay = _running_relay(gaze, clock)
    with caplog.at_level(logging.INFO):
        _poll_for(relay, clock, 0.2)
        stage.close()
        _poll_for(relay, clock, 5.0)
    assert _warnings(caplog) == []
    snap = relay.snapshot(now=clock.at)
    assert snap["feed"]["condition"] == relay_mod.FEED_STOPPED
    assert snap["last_error"] is None
    assert relay.counters.stopped > 0 and relay.counters.stale == 0
    document = json.loads(gaze.read_text())
    assert document[pgaze.DOCUMENT_STOPPED] is True
    # nothing written after the statement
    stage(slot())
    assert json.loads(gaze.read_text()) == document


def test_THE_TWO_SIDES_SPELL_THE_STOP_THE_SAME():
    """Perception keeps no import of the brain package, so the word is two
    constants held equal here, like `DOCUMENT_FIELDS`."""
    assert relay_mod.DOCUMENT_STOPPED == pgaze.DOCUMENT_STOPPED == "stopped"
