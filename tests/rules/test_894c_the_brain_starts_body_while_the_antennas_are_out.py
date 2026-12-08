"""Brief 894 (c): the brain starts `body` while the antennas are out.

The Pi's daemon runs with `--mockup-sim` and its startup app launches `body`
only on an antenna touch, which cannot fire. With `body.antennas_present`
false the brain posts `start-app/body` once per daemon start when the daemon
runs, no app is current and no robot is attached. With it true, nothing.

A fake daemon behind the injected `call`; the Pi is never addressed.
"""

from __future__ import annotations

from brain.body import app_start


class FakeDaemon:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.status: dict | None = {"type": "daemon_status", "state": "running",
                                    "version": "1.10.0"}

    def __call__(self, base: str, path: str, method: str = "GET"):
        assert base == "http://fake-daemon"
        self.calls.append((method, path))
        if path == "/api/daemon/status":
            return (200, self.status) if self.status is not None else (None, "refused")
        if path == "/api/apps/current-app-status":
            return 200, None
        if path == "/api/apps/start-app/body":
            return 200, {"job_id": "x"}
        raise AssertionError(path)

    def starts(self) -> list:
        return [c for c in self.calls if c == ("POST", "/api/apps/start-app/body")]


def _starter(daemon: FakeDaemon, present: bool, rows: list) -> app_start.BodyAppStarter:
    return app_start.BodyAppStarter(
        setting=lambda: present, attached=lambda: 0, ledger=rows.append,
        call=daemon, base="http://fake-daemon")


def test_with_the_setting_false_one_start_per_daemon_start_and_a_row() -> None:
    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, False, rows)
    for _ in range(5):
        starter.check()
    assert len(daemon.starts()) == 1, daemon.calls
    assert len(rows) == 1 and rows[0]["event"] == app_start.STARTED_EVENT
    assert rows[0]["daemon_start"] == "edge#0"
    # the daemon goes away and comes back: a new start, one more post
    daemon.status = None
    starter.check()
    daemon.status = {"type": "daemon_status", "state": "running"}
    starter.check()
    starter.check()
    assert len(daemon.starts()) == 2 and rows[-1]["daemon_start"] == "edge#1"


def test_with_a_robot_attached_or_the_setting_true_nothing_is_started() -> None:
    daemon, rows = FakeDaemon(), []
    starter = app_start.BodyAppStarter(
        setting=lambda: False, attached=lambda: 1, ledger=rows.append,
        call=daemon, base="http://fake-daemon")
    starter.check()
    assert daemon.starts() == [] and rows == []

    daemon, rows = FakeDaemon(), []
    starter = _starter(daemon, True, rows)
    for _ in range(3):
        starter.check()
    assert daemon.calls == [] and rows == []
