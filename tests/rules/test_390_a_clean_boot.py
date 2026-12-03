"""BRIEF 390 (1, 3): a boot writes no WARNING or ERROR in its first minute.

Every boot since 383 read ERROR 2 / WARNING 3, "all known lines", so the step
line's first-minute count could not tell a clean boot from a broken one. Three
of the five were written by the NEW child (gx10-1 `brain.log`, 2026-11-07
10:35:33Z, 11:37:51Z, 12:40:25Z):

  * `mind: mind_propose is not registered either` -- brief 173's announcement
    of a supersede the moment's gate makes on purpose, at WARNING, every boot;
  * `gaze feed: stale ...` and `gaze relay: stale ...` -- the relay's FIRST
    poll read the outgoing perception's last document (958, 1085, 984 ms old
    against a 400 ms horizon), because `tools/restart_ordered.py` restarted
    perception only after the new brain's socket answered.

As built: the supersede is said once at INFO on the job's own line, and the
WARNING is kept for the orphan 173 meant (a registered job none of whose hands
is registered); the relay reports nothing until its first fresh document or
`GAZE_BOOT_QUIET_S`; the tool stops perception BEFORE the brain and starts it
after the socket answers, so perception is never replaced under a running
relay. The outgoing child's two ERROR lines are
`test_390_a_restart_closes_its_streams.py`.

THE HARNESS IS THE BOOT'S PARTS, NOT A WHOLE `Brain.start()`: a whole boot in
a test has no engine, no embedder snapshot and no docker log, writes WARNINGs
about exactly those, and dials Tier A, which the suite's socket guard refuses.
So the first minute is driven through the components that wrote the known
lines, on the live knob set and the live restart's timeline, with a manual
clock -- and the relay carries the boot quiet `brain/app.py` hands it.
"""

from __future__ import annotations

import json
import logging
import pathlib
import sys

from brain.body import Hub
from brain.body.gaze_relay import GazeRelay

from .test_mind_loop import StubGateway, _FakeScheduler, make_loop

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import restart_ordered  # noqa: E402

#: The live restart of 2026-11-07 12:40:21Z, relative to the brain's stop
#: (gx10-1 journal, `-o short-precise`): the relay's first poll came 3.63 s
#: after the brain's stop began (12:40:21.932 -> 12:40:25.561), and the NEW
#: perception wrote its first document 6.72 s after that (-> 12:40:32.283).
RELAY_FIRST_POLL_S = 3.63
NEW_PRODUCER_FIRST_DOC_S = RELAY_FIRST_POLL_S + 6.72
POLL_S = 1.0 / 30.0
HEARTBEAT_S = 0.1
T0 = 1_794_000_000.0


class _Clock:
    def __init__(self, at: float) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at


def _write(path: pathlib.Path, ts: float, seq: int = 0) -> None:
    path.write_text(json.dumps({"ts": ts, "seq": seq, "frames": []}))


def _warnings(caplog) -> list[str]:
    return [f"{r.levelname} {r.name}: {r.getMessage()}" for r in caplog.records
            if r.levelno >= logging.WARNING]


def _app_relay(tmp_path: pathlib.Path, clock: _Clock) -> GazeRelay:
    """The relay with the boot quiet `brain/app.py` hands it (asserted below
    against a real `Brain.start()`)."""
    from brain.body.gaze_relay import GAZE_BOOT_QUIET_S

    return GazeRelay(Hub(), path=tmp_path / "gaze.json", clock=clock,
                     boot_quiet_s=GAZE_BOOT_QUIET_S)


def _first_minute(relay: GazeRelay, clock: _Clock, gaze: pathlib.Path, *,
                  writes) -> None:
    """Poll from the relay's first poll to 60 s after it, at 30 Hz, letting
    `writes(t)` say whether the producer rewrote the document at t."""
    t = RELAY_FIRST_POLL_S
    next_beat = None
    while t < RELAY_FIRST_POLL_S + 60.0:
        clock.at = T0 + t
        if writes(t) and (next_beat is None or t >= next_beat):
            _write(gaze, T0 + t)
            next_beat = t + HEARTBEAT_S
        relay.poll(now=T0 + t)
        t += POLL_S


def test_a_boot_on_the_new_restart_order_writes_no_gaze_warning(tmp_path, caplog):
    """THE NEW ORDER: perception stopped before the brain (its last document
    0.3 s before the stop), started after the socket answered. RED BEFORE 390:
    the first poll reported `stale` at WARNING, twice over."""
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    _write(gaze, T0 - 0.3)                       # the outgoing producer's last
    relay = _app_relay(tmp_path, clock)
    with caplog.at_level(logging.INFO):
        _first_minute(relay, clock, gaze,
                      writes=lambda t: t >= NEW_PRODUCER_FIRST_DOC_S)
    assert _warnings(caplog) == []
    feed = relay.snapshot(now=clock.at)["feed"]
    assert feed["condition"] == "idle"
    assert feed["boot"]["ended_by"] == "frame"
    assert feed["boot"]["held"] > 100, "the stale polls were seen, and held"
    assert relay.counters.rewinds == 0


def test_the_old_order_is_the_cause(tmp_path, caplog):
    """THE OLD ORDER, for the record of why the tool changed: perception ran
    across the brain's restart and was replaced ~1 s after the new brain came
    up. Even with the boot quiet, the replaced producer's silence after the
    relay's first fresh frame is a real stale and is reported -- so the line
    stops only when perception is not replaced under a running relay."""
    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    _write(gaze, T0 + RELAY_FIRST_POLL_S - 1.0)
    relay = _app_relay(tmp_path, clock)
    with caplog.at_level(logging.INFO):
        _first_minute(relay, clock, gaze,
                      writes=lambda t: (RELAY_FIRST_POLL_S + 0.05 <= t
                                        < RELAY_FIRST_POLL_S + 0.1)
                      or t >= NEW_PRODUCER_FIRST_DOC_S)
    assert any("gaze feed: stale" in line for line in _warnings(caplog))


def test_a_perception_that_never_writes_is_still_reported_inside_the_minute(
        tmp_path, caplog):
    """The instrument is not blinded: no fresh document by the quiet's end is
    one `stale` transition, at WARNING, inside the first minute."""
    from brain.body.gaze_relay import GAZE_BOOT_QUIET_S

    clock = _Clock(T0)
    gaze = tmp_path / "gaze.json"
    _write(gaze, T0 - 0.3)
    relay = _app_relay(tmp_path, clock)
    with caplog.at_level(logging.INFO):
        _first_minute(relay, clock, gaze, writes=lambda t: False)
    said = [w for w in _warnings(caplog) if "gaze feed: stale" in w]
    assert len(said) == 1, _warnings(caplog)
    feed = relay.snapshot(now=clock.at)["feed"]
    assert feed["boot"]["ended_by"] == "timeout"
    assert feed["condition"] == "stale"
    assert GAZE_BOOT_QUIET_S < 60.0, "reported inside the boot's first minute"


def test_the_brain_builds_its_relay_with_the_boot_quiet():
    """The wiring, read off `brain/app.py`'s one `GazeRelay(...)` call. (A
    real `Brain.start()` dials Tier A, which the suite's socket guard refuses.)
    """
    import ast

    tree = ast.parse((REPO / "brain" / "src" / "brain" / "app.py").read_text())
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "GazeRelay"]
    assert len(calls) == 1, "one relay is built"
    given = {kw.arg: kw.value for kw in calls[0].keywords}
    assert isinstance(given.get("boot_quiet_s"), ast.Name)
    assert given["boot_quiet_s"].id == "GAZE_BOOT_QUIET_S"


def test_the_mind_attaches_on_the_live_knobs_without_a_warning(tmp_path, caplog):
    """`BRAIN_SOCIAL_MOMENT=1`, as gx10-1 runs. RED BEFORE 390: `mind_propose
    is not registered either` at WARNING."""
    from brain.store import Store

    with Store.open(tmp_path / "mind.db") as store:
        loop = make_loop(store, StubGateway())
        loop.config.social_moment = True
        with caplog.at_level(logging.INFO, logger="brain.mind_loop"):
            registered = loop.attach(_FakeScheduler())
    assert "mind_propose" not in registered
    assert _warnings(caplog) == []
    assert any(r.getMessage().startswith("mind: mind_propose not registered")
               and "mind_appraise" in r.getMessage() for r in caplog.records)


def test_the_orphan_brief_173_meant_is_still_a_warning():
    """The detector moved to where the fault can occur: a REGISTERED armed job
    none of whose hands is registered."""
    from brain.mind_loop.loop import MindLoop

    assert MindLoop.orphaned_jobs(["mind_propose", "mind_mood"]) == ["mind_propose"]
    assert MindLoop.orphaned_jobs(["mind_propose", "mind_appraise"]) == []
    assert MindLoop.orphaned_jobs([]) == []


def test_the_restart_stops_perception_first_and_starts_it_after_the_socket(capsys):
    """RED BEFORE 390: the brain was restarted first and perception RESTARTED
    after, which is the old order the stale lines came from."""
    ran: list[list[str]] = []

    class _Done:
        returncode = 0

    def run(argv, check=False):
        ran.append(list(argv))
        return _Done()

    def wait(path, **_kw):
        ran.append(["<the socket answered>"])
        return True, 1.3, 3, "answered"

    rc = restart_ordered.main(["--socket", "/nonexistent.sock"], run=run, wait=wait,
                              stages=lambda *_a, **_k: (True, "perception mode: full"))
    assert rc == restart_ordered.EXIT_OK
    assert ran == [
        ["systemctl", "--user", "stop", "perception.service"],
        ["systemctl", "--user", "restart", "brain.service"],
        ["<the socket answered>"],
        ["systemctl", "--user", "start", "perception.service"],
    ]
    assert "sudo" not in capsys.readouterr().out


def test_a_perception_stop_that_fails_restarts_nothing(capsys):
    ran: list[list[str]] = []

    class _Failed:
        returncode = 1

    def run(argv, check=False):
        ran.append(list(argv))
        return _Failed()

    rc = restart_ordered.main(["--socket", "/nonexistent.sock"], run=run,
                              wait=lambda *a, **k: (True, 0.0, 1, ""))
    assert rc == restart_ordered.EXIT_PERCEPTION_STOP_FAILED == 7
    assert ran == [["systemctl", "--user", "stop", "perception.service"]]
