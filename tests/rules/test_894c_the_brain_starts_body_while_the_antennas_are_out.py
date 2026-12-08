"""Brief 894 (c): the brain starts `body` while the antennas are out.

The Pi's daemon runs with `--mockup-sim` and its startup app launches `body`
only on an antenna touch, which cannot fire. PLANNING'S RULING: no env flag;
the setting governs. With `body.antennas_present` false and the robot NOT
attached, a daemon that is running with no current app gets ONE
`start-app/body` call per such state, with a ledger row. Attached, the poll
does nothing at all. With the setting true, nothing.

A fake daemon behind the injected `call`; the Pi is never addressed.
"""

from __future__ import annotations

from pathlib import Path

from brain.body import app_start

START = ("POST", "/api/apps/start-app/body")


class FakeDaemon:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.running = True
        self.current: dict | None = None

    def __call__(self, base: str, path: str, method: str = "GET"):
        assert base == "http://fake-daemon"
        self.calls.append((method, path))
        if path == "/api/daemon/status":
            if not self.running:
                return None, "refused"
            return 200, {"type": "daemon_status", "state": "running", "version": "1.10.0"}
        if path == "/api/apps/current-app-status":
            return 200, self.current
        if path == "/api/apps/start-app/body":
            return 200, {"job_id": "x"}
        raise AssertionError(path)

    def starts(self) -> list:
        return [c for c in self.calls if c == START]


def _starter(daemon: FakeDaemon, *, present: bool = False, attached: int = 0,
             rows: list | None = None) -> app_start.BodyAppStarter:
    return app_start.BodyAppStarter(
        setting=lambda: present, attached=lambda: attached,
        ledger=(rows if rows is not None else []).append,
        call=daemon, base="http://fake-daemon")


def test_running_no_app_setting_false_detached_one_start_and_no_second() -> None:
    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, rows=rows)
    for _ in range(6):
        starter.check()
    assert daemon.starts() == [START], daemon.calls
    assert len(rows) == 1 and rows[0]["event"] == app_start.STARTED_EVENT
    assert rows[0]["app"] == "body"


def test_a_new_no_app_state_gets_one_more_start() -> None:
    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, rows=rows)
    starter.check()
    # the app came up, then went away: a new state, one more call
    daemon.current = {"info": {"name": "body"}, "state": "running"}
    starter.check()
    daemon.current = None
    starter.check()
    starter.check()
    assert len(daemon.starts()) == 2 and len(rows) == 2
    # the daemon went down and came back with no app: one more
    daemon.running = False
    starter.check()
    daemon.running = True
    starter.check()
    starter.check()
    assert len(daemon.starts()) == 3 and len(rows) == 3


def test_setting_true_makes_no_call_at_all() -> None:
    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, present=True, rows=rows)
    for _ in range(3):
        starter.check()
    assert daemon.calls == [] and rows == []


def test_robot_attached_makes_no_call_at_all() -> None:
    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, attached=1, rows=rows)
    for _ in range(3):
        starter.check()
    assert daemon.calls == [] and rows == []


def test_the_env_flag_is_gone_and_the_brain_builds_the_poll_unconditionally() -> None:
    app_py = Path(app_start.__file__).resolve().parents[1] / "app.py"
    source = app_py.read_text(encoding="utf-8")
    assert "BRAIN_BODY_APP_START" not in source
    assert "cfg.body_app_start" not in source


def test_under_test_the_default_call_never_starts_its_loop() -> None:
    # No injected `call`: the real daemon route. A test brain must never
    # address the Pi, so `start()` refuses under a test run.
    starter = app_start.BodyAppStarter(
        setting=lambda: False, attached=lambda: 0, base="http://fake-daemon")
    starter.start()
    assert starter._task is None


def test_the_period_is_written_beside_its_number() -> None:
    assert app_start.PERIOD_S == 30.0
