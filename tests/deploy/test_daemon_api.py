"""`body/deploy/daemon_api.py`: the start-app race fix, driven by a stub.

Task 10 Part A.4. The defect these tests pin down is task 09's finding 17
(`bench/09/partD/05-rollback.txt` 5c): `systemctl restart reachy-mini-daemon`
returns when systemd has the unit, the daemon's HTTP server is ~12 s behind
it, and `robot_rollback.py` posted `start-app` ~1 s later -- into a closed
port, `HTTP 000`, robot left with no app.

Everything here runs offline, in `make test`, with no robot: the module takes
its HTTP through a `Transport` and its `sleep`/`monotonic` as arguments, so a
scripted stub and a clock that only moves when the code sleeps reproduce a
60-second wait in microseconds. The four cases the brief names are
`test_daemon_up_after_n_polls_*`, `test_daemon_deadline_*`,
`test_app_reaches_running` and `test_app_reaches_error_*`.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = REPO_ROOT / "body" / "deploy"
if str(DEPLOY_DIR) not in sys.path:
    # body/deploy/ is stdlib-only scripts, not a package: a deploy has to work
    # before and after `uv sync` (body/deploy/README.md), so there is nothing
    # to import it as. The tools put the same directory on sys.path themselves.
    sys.path.insert(0, str(DEPLOY_DIR))

import daemon_api  # noqa: E402
from _common import mask_text  # noqa: E402

REFUSED = daemon_api.Response(status=None, error="URLError: [Errno 111] Connection refused")
DAEMON_UP = daemon_api.Response(status=200, body='{"type":"daemon_status","state":"running"}')

APP = daemon_api.APP_NAME


def app_status(state: str | None, error: str | None = None) -> daemon_api.Response:
    """A `current-app-status` body in the daemon's own shape.

    `state=None` renders the JSON literal `null`, which is what the route
    answers when no app is loaded (`bench/07/partB/endpoints.md` 7.4) -- a
    legitimate "not yet", not a failure.
    """
    if state is None:
        return daemon_api.Response(status=200, body="null")
    return daemon_api.Response(status=200, body=json.dumps({
        "info": {"name": "rrrobot", "source_kind": "installed"},
        "state": state,
        "error": error,
    }))


class FakeClock:
    """A monotonic clock that only advances when the code under test sleeps.

    This is what makes a 60 s deadline a microsecond test, and it is also the
    assertion that the loops sleep at all: a loop that spun without sleeping
    would never reach its deadline here and the test would hang.
    """

    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


class StubTransport:
    """Answers from a script, one entry per call, the last entry repeating.

    Records every (method, url) so a test can assert the POST was issued
    exactly once -- or, in the deadline case, not at all.
    """

    def __init__(self, **scripts: list[daemon_api.Response]) -> None:
        # keyed by the last path segment: "status", "current-app-status",
        # "start-app" (the POST, whose URL ends in the app name)
        self.scripts = scripts
        self.calls: list[tuple[str, str]] = []
        self._n: dict[str, int] = {}

    @staticmethod
    def _key(method: str, url: str) -> str:
        if method == "POST":
            return "post"
        return "daemon" if url.endswith("/api/daemon/status") else "app"

    def request(self, method: str, url: str, timeout: float) -> daemon_api.Response:
        self.calls.append((method, url))
        key = self._key(method, url)
        script = self.scripts.get(key)
        if not script:
            raise AssertionError(f"stub has no script for {key}: {method} {url}")
        i = min(self._n.get(key, 0), len(script) - 1)
        self._n[key] = i + 1
        return script[i]

    def posts(self) -> list[tuple[str, str]]:
        return [c for c in self.calls if c[0] == "POST"]


@pytest.fixture
def cfg() -> daemon_api.StartAppConfig:
    return daemon_api.StartAppConfig(host="10.0.0.43")


def _run(cfg: daemon_api.StartAppConfig, transport: StubTransport,
         clock: FakeClock, echo: Callable[[str], None] = lambda _m: None) -> None:
    daemon_api.start_app_after_restart(cfg, transport=transport, sleep=clock.sleep,
                                       clock=clock.monotonic, echo=echo)


# ---------------------------------------------------------------------------
# 1. the daemon comes up after N polls -> the POST is issued, once
# ---------------------------------------------------------------------------

def test_daemon_up_after_n_polls_issues_one_post(cfg):
    """Three refusals then a 200: the wait absorbs them and posts exactly once.

    This is the measured shape of the real thing -- 07:27:05Z restart,
    07:27:17Z "Uvicorn running" -- at one poll per second.
    """
    clock = FakeClock()
    transport = StubTransport(
        daemon=[REFUSED, REFUSED, REFUSED, DAEMON_UP],
        post=[app_status("starting")],
        app=[app_status("running")],
    )

    _run(cfg, transport, clock)

    daemon_polls = [c for c in transport.calls if c[1].endswith("/api/daemon/status")]
    assert len(daemon_polls) == 4                      # 3 refused + the one that answered
    assert clock.sleeps == [1.0, 1.0, 1.0]             # one second between each
    assert transport.posts() == [
        ("POST", "http://10.0.0.43:8000/api/apps/start-app/rrrobot")
    ]


def test_daemon_up_on_the_first_poll_does_not_sleep(cfg):
    """The happy path costs nothing: no sleep before the POST."""
    clock = FakeClock()
    transport = StubTransport(daemon=[DAEMON_UP], post=[app_status("starting")],
                              app=[app_status("running")])

    _run(cfg, transport, clock)

    assert clock.sleeps == []
    assert len(transport.posts()) == 1


def test_daemon_5xx_is_not_up_yet(cfg):
    """A 503 from a half-started server is a "keep polling", not an answer."""
    clock = FakeClock()
    transport = StubTransport(
        daemon=[daemon_api.Response(status=503, body="starting"), DAEMON_UP],
        post=[app_status("starting")], app=[app_status("running")])

    polls = daemon_api.wait_for_daemon(cfg, transport, sleep=clock.sleep,
                                       clock=clock.monotonic, echo=lambda _m: None)
    assert polls == 2


# ---------------------------------------------------------------------------
# 2. the deadline passes -> non-zero exit, and NO POST
# ---------------------------------------------------------------------------

def test_daemon_deadline_exceeded_exits_nonzero_and_never_posts(cfg, capsys):
    """The whole point of the fix: a daemon that never answers is not posted to.

    Posting anyway is what returned `HTTP 000` and left the robot with no app
    while `make robot-rollback` exited 0.
    """
    clock = FakeClock()
    transport = StubTransport(daemon=[REFUSED], post=[app_status("starting")],
                              app=[app_status("running")])

    with pytest.raises(SystemExit) as exc:
        _run(cfg, transport, clock)

    assert exc.value.code == 1
    assert transport.posts() == []
    assert clock.t >= cfg.daemon_deadline_s          # it waited the full 60 s
    err = capsys.readouterr().err
    assert "did not answer within 60 s" in err
    assert "No start-app POST was issued" in err


def test_daemon_deadline_is_a_knob(cfg):
    """--daemon-timeout / --poll-interval reach the loop."""
    clock = FakeClock()
    cfg.daemon_deadline_s = 5.0
    cfg.poll_interval_s = 0.5
    transport = StubTransport(daemon=[REFUSED])

    with pytest.raises(SystemExit):
        daemon_api.wait_for_daemon(cfg, transport, sleep=clock.sleep,
                                   clock=clock.monotonic, echo=lambda _m: None)

    assert clock.t == pytest.approx(5.0)
    assert set(clock.sleeps) == {0.5}


# ---------------------------------------------------------------------------
# 3. the app reaches running
# ---------------------------------------------------------------------------

def test_app_reaches_running(cfg):
    """`null` -> starting -> starting -> running, the observed sequence."""
    clock = FakeClock()
    transport = StubTransport(
        daemon=[DAEMON_UP], post=[app_status("starting")],
        app=[app_status(None), app_status("starting"), app_status("starting"),
             app_status("running")])

    _run(cfg, transport, clock)

    app_polls = [c for c in transport.calls
                 if c[1].endswith("/api/apps/current-app-status")]
    assert len(app_polls) == 4
    assert len(transport.posts()) == 1


def test_app_running_deadline_exceeded_exits_nonzero(cfg, capsys):
    """Stuck in `starting` past --app-timeout is a loud failure, not a shrug."""
    clock = FakeClock()
    transport = StubTransport(daemon=[DAEMON_UP], post=[app_status("starting")],
                              app=[app_status("starting")])

    with pytest.raises(SystemExit) as exc:
        _run(cfg, transport, clock)

    assert exc.value.code == 1
    assert clock.t >= cfg.app_deadline_s
    err = capsys.readouterr().err
    assert "did not reach 'running' within 90 s" in err
    assert "states seen: starting" in err


def test_post_failure_exits_nonzero_before_any_app_poll(cfg, capsys):
    """A non-2xx POST is fatal; nothing pretends the app is coming."""
    clock = FakeClock()
    transport = StubTransport(
        daemon=[DAEMON_UP],
        post=[daemon_api.Response(status=500, body='{"detail":"boom"}')],
        app=[app_status("running")])

    with pytest.raises(SystemExit) as exc:
        _run(cfg, transport, clock)

    assert exc.value.code == 1
    assert not [c for c in transport.calls
                if c[1].endswith("/api/apps/current-app-status")]
    assert "start-app POST failed: HTTP 500" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 4. the app reaches error -> non-zero exit carrying the error text, masked
# ---------------------------------------------------------------------------

def test_app_reaches_error_exits_nonzero_with_the_error_text(cfg, capsys):
    """The real failure from `bench/09/partD/05-rollback.txt` 5d, in short.

    The app died on a dead `CORTEX_WS_URL`; the daemon reported `error` with a
    stderr tail. The tool must exit non-zero and print that tail -- and say it
    is a tail, because diagnosing from it alone diagnoses the
    `_CalibCamera.__del__` bug instead of the cause.
    """
    clock = FakeClock()
    tail = ("Process exited with code 1\nRuntimeError: Audio subprocess error "
            "before ready: TimeoutError: timed out during opening handshake")
    transport = StubTransport(
        daemon=[DAEMON_UP], post=[app_status("starting")],
        app=[app_status("starting"), app_status("error", tail)])

    with pytest.raises(SystemExit) as exc:
        _run(cfg, transport, clock)

    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "reached state 'error'" in err
    assert "timed out during opening handshake" in err
    assert "stderr TAIL, not the cause" in err
    assert "journalctl -u reachy-mini-daemon.service" in err


def test_app_error_text_is_masked(cfg, capsys):
    """A token in the daemon's error field never reaches the terminal.

    The Pi logs its cortex URL with the token in the query string
    (`bench/09/partD/05-rollback.txt` masking header), so this is a real
    shape, not a hypothetical one.
    """
    clock = FakeClock()
    secret = "s3cr3t-token-value"
    tail = f"connecting ws://10.0.0.42:18800/v1/realtime?token={secret} failed"
    transport = StubTransport(
        daemon=[DAEMON_UP], post=[app_status("starting")],
        app=[app_status("error", tail)])

    with pytest.raises(SystemExit):
        _run(cfg, transport, clock)

    err = capsys.readouterr().err
    assert secret not in err
    assert f"token=<masked:{len(secret)} chars>" in err


# ---------------------------------------------------------------------------
# 5. dry run, and the shared masking helper
# ---------------------------------------------------------------------------

def test_dry_run_prints_the_three_steps_and_makes_no_request(cfg, capsys):
    transport = StubTransport()
    daemon_api.start_app_after_restart(cfg, dry_run=True, transport=transport)

    out = capsys.readouterr().out
    assert transport.calls == []
    assert "DRY-RUN poll GET http://10.0.0.43:8000/api/daemon/status" in out
    assert "DRY-RUN POST http://10.0.0.43:8000/api/apps/start-app/rrrobot" in out
    assert "DRY-RUN poll GET http://10.0.0.43:8000/api/apps/current-app-status" in out


@pytest.mark.parametrize(("raw", "expected"), [
    ("?token=abcdef", "?token=<masked:6 chars>"),
    ("CORTEX_AUTH_TOKEN=abcdef", "CORTEX_AUTH_TOKEN=<masked:6 chars>"),
    ("Authorization: Bearer abcdef", "Authorization: Bearer <masked:6 chars>"),
    ("REACHYD_URL=ws://10.0.0.42:18792/robot", "REACHYD_URL=ws://10.0.0.42:18792/robot"),
    ("", ""),
])
def test_mask_text(raw, expected):
    """Masking by key NAME, the task 09 Part A.2 rule, applied to free text."""
    assert mask_text(raw) == expected


def test_mask_text_is_idempotent():
    """Two passes must not mask the mask (`<masked:6` is not a secret)."""
    once = mask_text("?token=abcdef and API_KEY=xyz")
    assert mask_text(once) == once
