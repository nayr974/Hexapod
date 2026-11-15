"""BRIEF 487 (2): a boot's first minutes carry no gaze WARNING for a flap.

Two boots running (gx10-1 `brain.log`, 2026-11-15) wrote one WARNING each and
nothing else from the relay:

    04:19:08,921 gaze relay: stale (544 ms old against a 400 ms horizon)
    05:25:12,352 gaze relay: stale (789 ms old against a 400 ms horizon)

NOT BOOT ORDER: both are long after the boot quiet (brief 390) had ended on
the new producer's first fresh document (113 s and 73 s after the boot), and
neither boot wrote `gaze feed: stale`, the settled condition's line, so the
document was fresh again inside `CONDITION_DWELL_S`. A FLAP, and the feed
counts a flap and logs nothing; the relay's once-per-life `gaze relay: stale`
line was the one path that applied no dwell, so the first sub-dwell flap of
every life was a WARNING. The age reads as a brain-loop stall: perception's
tick waits on the brain's store socket, its beat stops `BEAT_TICK_ALIVE_S`
(2.0 s) after the tick's last pass, and a relay polling on the same stalled
loop reads the document `stall - 2.0 s` old on its first poll after.

As built: the line waits for the SETTLED condition, the same dwell the feed
applies; a stall that outlives it says both lines, as before.
"""

from __future__ import annotations

import json
import logging
import pathlib
import time

from brain.body import Hub
from brain.body.gaze_relay import (
    CONDITION_DWELL_S,
    GAZE_BOOT_QUIET_S,
    GazeRelay,
)

POLL_S = 1.0 / 30.0
HEARTBEAT_S = 0.1
#: perception's beat gate (`perception.gaze.BEAT_TICK_ALIVE_S`), restated:
#: the brain package keeps no import of perception.
BEAT_TICK_ALIVE_S = 2.0
FIRST_DOC_S = 10.35        # 390's measured relay-first-poll -> first document
T0 = float(int(time.time()))


class _Clock:
    def __init__(self, at: float) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


def _write(path: pathlib.Path, ts: float, **extra: object) -> None:
    path.write_text(json.dumps({"ts": ts, "seq": 0, "frames": [], **extra}))


def _warnings(caplog) -> list[str]:
    return [f"{r.levelname} {r.name}: {r.getMessage()}" for r in caplog.records
            if r.levelno >= logging.WARNING]


def _boot(tmp_path: pathlib.Path, *, stall_at: float, stall_s: float,
          relay_blocked: bool, until: float = 150.0) -> GazeRelay:
    """A boot from the relay's first poll to `until` s, at 30 Hz.

    The producer heartbeats from `FIRST_DOC_S`. At `stall_at` the brain's loop
    stalls for `stall_s`: the producer's beat stops `BEAT_TICK_ALIVE_S` into
    it (its tick waits on the brain's socket) and resumes one poll after the
    loop runs again; with `relay_blocked` the relay polls nothing meanwhile,
    as the live relay did.
    """
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    # the outgoing producer's last, marked stopped (brief 393), 3.63 s before
    # the relay's first poll (390's measured restart)
    _write(gaze, T0 - 3.63, stopped=True)
    relay = GazeRelay(Hub(), path=gaze, clock=clock,
                      boot_quiet_s=GAZE_BOOT_QUIET_S)
    t, next_beat = 0.0, FIRST_DOC_S
    while t < until:
        in_stall = stall_at <= t < stall_at + stall_s
        # the tick resumes once the loop answers its socket call, which is
        # after the relay's own first poll on that loop
        beat_stopped = stall_at + BEAT_TICK_ALIVE_S <= t < stall_at + stall_s + POLL_S
        clock.at = T0 + t
        if t >= next_beat and not beat_stopped:
            _write(gaze, T0 + t)
            next_beat = t + HEARTBEAT_S
        if not (relay_blocked and in_stall):
            relay.poll(now=T0 + t)
        t += POLL_S
    return relay


def test_a_stall_the_dwell_outlasts_writes_no_warning(tmp_path, caplog):
    """THE 05:25:12 BOOT: a 2.8 s stall 73 s in, the relay's first poll after
    it reading the document 789 ms old. RED BEFORE 487: `gaze relay: stale`
    at WARNING."""
    with caplog.at_level(logging.INFO):
        relay = _boot(tmp_path, stall_at=73.0, stall_s=2.8, relay_blocked=True)
    assert _warnings(caplog) == []
    assert relay.counters.stale >= 1, "the stale document was read, and counted"
    assert relay.feed.flaps >= 1, "as the flap it is"
    assert relay.feed.condition == "idle"
    assert relay.feed.boot_ended_by == "frame"


def test_the_544_ms_boot_writes_no_warning_either(tmp_path, caplog):
    """THE 04:19:08 BOOT: 113 s in, 544 ms, and the relay polling throughout
    (the stale polls run about 0.1 s, well inside the dwell). RED BEFORE 487."""
    with caplog.at_level(logging.INFO):
        relay = _boot(tmp_path, stall_at=113.0, stall_s=2.55, relay_blocked=False)
    assert _warnings(caplog) == []
    assert relay.counters.stale >= 1
    assert relay.feed.condition == "idle"


def test_a_stall_past_the_dwell_still_says_both_lines(tmp_path, caplog):
    """KEPT: a producer that stops longer than the dwell is a fault, and the
    relay says so on both lines, once each."""
    stall = BEAT_TICK_ALIVE_S + CONDITION_DWELL_S + 1.0
    with caplog.at_level(logging.INFO):
        relay = _boot(tmp_path, stall_at=73.0, stall_s=stall, relay_blocked=False)
    said = _warnings(caplog)
    assert sum("gaze feed: stale" in w for w in said) == 1, said
    assert sum("gaze relay: stale" in w for w in said) == 1, said
    assert relay.feed.entries["stale"] == 1
