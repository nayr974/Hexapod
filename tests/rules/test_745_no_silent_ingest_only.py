"""BRIEF 745 (2): perception does not come up without its stages, silently.

THE DEFECT (gx10-1, 2026-12-02 20:52:27Z, 23:52:03Z, 2026-12-03 00:46:10Z):
`main` tried `build_stages` once; on its exception it ran the ingest loop for
the life of the process. Three restarts came up that way (`tick_started`
ledger 8328918, 8351675, 8354416: `"mode": "ingest"`, `"error":
"AttributeError: 'str' object has no attribute 'get'"`) and stayed so for 49,
54 and 20 minutes, each until the next restart, with nothing on `/health` and
nothing in `tools/restart_ordered.py`'s step lines to say so.

Now: a failed build is tried again until it builds, each failure an ERROR row
with its cause; `state.perception.stages` carries the mode for
`/health.perception.mode`; and the ordered restart reads it and reports a
perception that came up without its stages as failed, with the traceback's
last line.
"""

from __future__ import annotations

import logging
import pathlib
import sys
import threading
from types import SimpleNamespace

import pytest

from perception import row_keys as pk
from perception import tick as tick_mod

REPO = pathlib.Path(__file__).resolve().parents[2]
if str(REPO / "tools") not in sys.path:
    sys.path.insert(0, str(REPO / "tools"))

CAUSE = "AttributeError: 'str' object has no attribute 'get'"


class Sink:
    """A store double with the production signatures."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.sets: dict[str, dict] = {}

    def append(self, value, *, writer: str = tick_mod.WRITER) -> None:
        self.rows.append(dict(value))

    def set(self, table, key, value, *, writer: str) -> None:
        self.sets[key] = value

    def query(self, table, where=None, order=None, limit=None):
        return []

    def get(self, table, key):
        return None

    store_bound = True


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _failing_then(n_fail: int, stages: list):
    calls = {"n": 0}

    def build():
        calls["n"] += 1
        if calls["n"] <= n_fail:
            row: dict = {"embedding": "not a row"}
            row["embedding"].get("x")  # the 12-02 AttributeError, raised for real
        return stages, {"mode": "full", "stages": ["room"]}, (lambda: None), (lambda _n: None)

    return build, calls


def test_a_failed_build_is_tried_again_until_it_builds_each_failure_an_error_row(caplog):
    """RED before 745: there was no builder; one failure was ingest-only for
    the life of the process."""
    sink, clock = Sink(), Clock()
    room_stage = SimpleNamespace(name="room")
    build, calls = _failing_then(2, [room_stage])
    builder = tick_mod.StageBuilder(build, sink=sink, clock=clock, retry_s=30.0)
    with caplog.at_level(logging.ERROR, logger="perception.tick"):
        assert builder.attempt() is False
    tick = tick_mod.PerceptionTick(stages=builder.stages, ledger=sink,
                                   stages_info=builder.info, stage_builder=builder)
    assert tick.stages == []
    assert sink.sets[pk.STAGES_STATE_KEY]["json"][pk.STAGES_MODE] == pk.STAGES_MODE_INGEST
    assert sink.sets[pk.STAGES_STATE_KEY]["json"][pk.STAGES_ERROR] == CAUSE

    clock.t += 10.0
    assert tick._retry_stages() is False and calls["n"] == 1, "not before its cadence"
    clock.t += 21.0
    assert tick._retry_stages() is False and calls["n"] == 2
    clock.t += 31.0
    assert tick._retry_stages() is True and calls["n"] == 3
    assert tick.stages == [room_stage], "the tick runs the stages from now on"
    assert builder.built and not builder.due()

    failed = [r for r in sink.rows if r.get("event") == pk.STAGES_FAILED_EVENT]
    assert [r["attempt"] for r in failed] == [1, 2]
    assert all(r["level"] == "ERROR" and r["cause"] == CAUSE for r in failed)
    assert all("test_745_no_silent_ingest_only.py" in r["where"] for r in failed)
    built = [r for r in sink.rows if r.get("event") == pk.STAGES_BUILT_EVENT]
    assert built == [{"event": pk.STAGES_BUILT_EVENT, "attempt": 3,
                      "after": CAUSE, "mode": "full"}]
    state = sink.sets[pk.STAGES_STATE_KEY]["json"]
    assert state[pk.STAGES_MODE] == pk.STAGES_MODE_FULL
    assert state[pk.STAGES_ERROR] is None and state[pk.STAGES_ATTEMPTS] == 3
    assert state[pk.STAGES_NAMES] == ["room"]
    assert any(CAUSE in r.getMessage() for r in caplog.records
               if r.levelno >= logging.ERROR)


def test_the_entry_point_hands_the_tick_a_builder_that_keeps_trying(monkeypatch):
    """RED before 745: `main` caught the build's exception once and handed the
    tick a fixed empty stage list."""
    sink = Sink()
    seen: dict = {}

    def failing(*_a, **_k):
        raise AttributeError("'str' object has no attribute 'get'")

    def run(self, **_kw):
        seen["tick"] = self

    monkeypatch.setattr(tick_mod, "build_stages", failing)
    monkeypatch.setattr(tick_mod, "open_ledger", lambda *_a: (sink, "test sink"))
    monkeypatch.setattr(tick_mod.PerceptionTick, "run", run)
    monkeypatch.setattr(tick_mod.signal, "signal", lambda *_a: None)
    assert tick_mod.main(["--max-ticks", "1"]) == 0
    tick = seen["tick"]
    assert tick._stage_builder is not None and not tick._stage_builder.built
    assert [r["event"] for r in sink.rows if r.get("event") == pk.STAGES_FAILED_EVENT] \
        == [pk.STAGES_FAILED_EVENT]
    assert sink.sets[pk.STAGES_STATE_KEY]["json"][pk.STAGES_MODE] == "ingest"


def test_a_build_that_fails_at_the_load_stops_what_it_started(monkeypatch, tmp_path):
    """RED before 745: a load failure left the stages it had built running
    (their threads), and a rebuild would start a second set."""
    for env in ("PERCEPTION_OBJECTS", "PERCEPTION_GIST", "PERCEPTION_SEV"):
        monkeypatch.setenv(env, "0")
    closed: list[str] = []

    class StubFaceStage:
        def __init__(self, **kw):
            from perception.faces_stage import FrameFaces
            self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
            self.frame = None

        def stages(self):
            return []

        def describe(self):
            return {}

        def close(self):
            closed.append("faces")

    def load(self, *_a, **_k):
        raise AttributeError("'str' object has no attribute 'get'")

    monkeypatch.setattr("perception.faces_stage.FaceStage", StubFaceStage)
    monkeypatch.setattr("perception.persons_store.LedgerStore.load", load)
    before = {t.ident for t in threading.enumerate()}
    with pytest.raises(AttributeError):
        tick_mod.build_stages(Sink(), faces_path=str(tmp_path / "faces.json"),
                              gaze_path=str(tmp_path / "gaze.json"), crops=False)
    assert closed == ["faces"], "close_all ran before the exception left"
    leaked = [t.name for t in threading.enumerate()
              if t.ident not in before and t.is_alive()]
    assert leaked == [], leaked


def test_health_carries_the_mode():
    """RED before 745: `/health.perception` had no mode."""
    from brain.app import Brain

    row = {pk.STAGES_MODE: "ingest", pk.STAGES_ERROR: CAUSE, pk.STAGES_ATTEMPTS: 2,
           pk.STAGES_STARTED_AT: "2026-12-02T20:52:27.000Z", "pid": 7,
           pk.STAGES_NAMES: [], "ts": "2026-12-02T20:53:00.000Z"}

    class Store:
        def get(self, table, key):
            if (table, key) == ("state", pk.STAGES_STATE_KEY):
                return {"json": row}
            return None

    health = Brain._perception_health(SimpleNamespace(store=Store()))
    assert health["mode"] == "ingest"
    assert health["stages"][pk.STAGES_ERROR] == CAUSE
    assert health["stages"][pk.STAGES_ATTEMPTS] == 2


# ------------------------------------------------- the ordered restart's step


def _restart(monkeypatch, capsys, stages_rows):
    import restart_ordered as ro

    ran: list[list[str]] = []

    class _Done:
        returncode = 0

    def run(argv, check=False, **_kw):
        ran.append(list(argv))
        return _Done()

    reads = iter(stages_rows)

    def read(_path):
        return next(reads, stages_rows[-1])

    clock = Clock()

    def sleep(s):
        clock.t += s

    rc = ro.main(["--socket", "/nonexistent.sock", "--stages-ceiling-s", "60",
                  "--poll-s", "5"],
                 run=run, wait=lambda *_a, **_k: (True, 1.0, 1, "answered"),
                 stages=lambda path, since, **kw: ro.wait_for_stages(
                     path, since, read=read, clock=clock, sleep=sleep, **kw))
    return rc, capsys.readouterr().out, ro


def _row(mode, error=None, started="2999-01-01T00:00:00.000Z"):
    return {pk.STAGES_MODE: mode, pk.STAGES_ERROR: error, pk.STAGES_ATTEMPTS: 1,
            pk.STAGES_STARTED_AT: started, pk.STAGES_NAMES: ["pose", "room"],
            "pid": 42}


def test_a_restart_that_comes_up_without_stages_is_reported_failed(monkeypatch, capsys):
    """RED before 745: the tool said `done` whatever perception's mode."""
    rc, out, ro = _restart(monkeypatch, capsys, [_row("ingest", CAUSE)])
    assert rc == ro.EXIT_STAGES_MISSING == 9
    line = next(x for x in out.splitlines() if "WITHOUT its stages" in x)
    assert CAUSE in line


def test_a_restart_with_its_stages_says_full(monkeypatch, capsys):
    rc, out, ro = _restart(monkeypatch, capsys, [_row("full")])
    assert rc == ro.EXIT_OK
    assert "perception mode: full" in out


def test_the_last_childs_row_is_not_read_as_this_ones(monkeypatch, capsys):
    """A row from before the start is the previous process's, never this one's."""
    old = _row("full", started="2000-01-01T00:00:00.000Z")
    rc, out, ro = _restart(monkeypatch, capsys, [old])
    assert rc == ro.EXIT_STAGES_MISSING
    assert "no stages row from the new perception" in out
