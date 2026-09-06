#!/usr/bin/env python3
"""Talk to the reachy-mini-daemon's HTTP API, and start the app without racing it.

Task 10 Part A.4. Task 09 Part D left a defect behind
(`bench/09/partD/05-rollback.txt` §5c, follow-up 1, and finding 17 of
`docs/results/09-voice-gateway-and-robot-deploy.md`):

    `systemctl restart reachy-mini-daemon` returns when systemd has the unit,
    not when uvicorn is listening on :8000. `robot_rollback.py` fired its
    start-app POST ~1 s later; the daemon's HTTP server was ~12 s behind it
    (07:27:05Z restart -> 07:27:17Z "Uvicorn running"), so the POST came back
    **HTTP 000** into a closed port and the rollback left the robot with no
    app. The real POSTs in that record were issued by hand from a wrapper that
    waited for the daemon first. This module is that wrapper, in the tools.

Three phases, each bounded, each with a knob:

  1. poll `GET /api/daemon/status` every `poll_interval_s` until it answers,
     giving up after `daemon_deadline_s` (default 60 s). If it never answers,
     the POST is **not** issued and the caller exits non-zero.
  2. `POST /api/apps/start-app/<app>` -- the call the Reachy Mini Control
     app's launch button makes -- exactly once.
  3. poll `GET /api/apps/current-app-status` until `state` is `running`,
     giving up after `app_deadline_s` (default 90 s). A `state` of `error`
     fails immediately and loudly, quoting the daemon's own `error` field.

`/api/daemon/status` is the liveness probe rather than `current-app-status`
because it is the one route that answers something meaningful the instant the
HTTP server is up: `bench/07/partB/endpoints.md` §4 lists the daemon's
read-only routes, and `current-app-status` answers `null` when no app is
loaded, which is indistinguishable from "not up yet" only by the transport
error. Both are read-only; neither makes the robot act. Verified against the
live daemon 2026-09-06: `GET /api/daemon/status` -> 200 with
`{"type":"daemon_status", ..., "state":"running", ...}`.

WHY A TRANSPORT OBJECT. The three loops are the whole point of the fix and
they have to be testable without a robot (`make test` runs offline). So every
request goes through a `Transport`, and `time.sleep`/`time.monotonic` are
injected too; the unit tests in `tests/deploy/` drive the same code with a
stub that answers from a script and a clock that advances on `sleep`.

MASKING. The daemon's `error` field is the tail of the app's stderr and its
status bodies can carry a URL with a `token=` query parameter (the Pi's
cortex client logs one; `bench/09/partD/05-rollback.txt` masking header).
Everything this module prints goes through `_common.mask_text` first, so the
rule of task 09 Part A.2 -- a secret value is never printed, anywhere --
survives into a failure message that is pasted into a results file.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import die, mask_text, note  # noqa: E402

#: The reachy-mini-daemon's HTTP API, and the app this repo deploys. A daemon
#: restart tears down whatever app it was holding and starts none of its own
#: (`/api/apps/startup-app` is null on this robot), so a deploy or a rollback
#: that only restarted the daemon would leave the robot with no app running.
DAEMON_PORT = 8000
APP_NAME = "rrrobot"

#: Defaults for the three knobs, all overridable per-run from the CLI.
DAEMON_DEADLINE_S = 60.0   # measured need after a restart: ~12 s
APP_DEADLINE_S = 90.0      # measured: `starting` -> `running` in ~7-10 s
POLL_INTERVAL_S = 1.0
HTTP_TIMEOUT_S = 15.0      # per request; the same -m 15 the curl call used

#: `current-app-status` states, from the daemon's own vocabulary as observed
#: in bench/07/partB/endpoints.md §8 and bench/09/partD/05-rollback.txt §5d.
STATE_RUNNING = "running"
STATE_ERROR = "error"


# ---------------------------------------------------------------------------
# The transport seam
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Response:
    """One HTTP attempt.

    `status` is None when there was no HTTP response at all -- connection
    refused, DNS failure, timeout -- which is exactly the case the race
    produced (curl's `HTTP 000`). `error` then carries the transport's own
    message. A response with a status always has a body, possibly empty.
    """

    status: int | None
    body: str = ""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status is not None and 200 <= self.status < 300

    def json(self) -> object | None:
        try:
            return json.loads(self.body)
        except (ValueError, TypeError):
            return None

    def describe(self) -> str:
        if self.status is None:
            return f"no response ({mask_text(self.error or 'unknown error')})"
        return f"HTTP {self.status}"


class Transport(Protocol):
    """Anything that can make one request and come back with a `Response`.

    Deliberately narrow: no sessions, no retries, no redirects to configure.
    The retry policy is this module's loops, so the stub in the tests only has
    to answer from a list.
    """

    def request(self, method: str, url: str, timeout: float) -> Response:
        ...


class UrllibTransport:
    """The real one. Stdlib only, like everything else in `body/deploy/`.

    `curl` would have done as well and is what task 09's record shows, but a
    subprocess cannot report *why* a connect failed without parsing curl's
    exit code, and the whole value of the fix is telling a `Connection
    refused` (the daemon is still coming up, keep polling) apart from a 500.
    """

    def request(self, method: str, url: str, timeout: float) -> Response:
        req = urllib.request.Request(url, method=method)  # noqa: S310 -- http:// literal
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                return Response(status=resp.status,
                                body=resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:  # pragma: no cover - the body is best-effort
                pass
            return Response(status=exc.code, body=body, error=str(exc.reason))
        except Exception as exc:  # URLError, socket.timeout, OSError
            return Response(status=None, error=f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class StartAppConfig:
    """Where the daemon is, and how long each phase may take."""

    host: str
    port: int = DAEMON_PORT
    app: str = APP_NAME
    daemon_deadline_s: float = DAEMON_DEADLINE_S
    app_deadline_s: float = APP_DEADLINE_S
    poll_interval_s: float = POLL_INTERVAL_S
    http_timeout_s: float = HTTP_TIMEOUT_S

    @property
    def base(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def daemon_status_url(self) -> str:
        return f"{self.base}/api/daemon/status"

    @property
    def start_app_url(self) -> str:
        return f"{self.base}/api/apps/start-app/{self.app}"

    @property
    def app_status_url(self) -> str:
        return f"{self.base}/api/apps/current-app-status"


def add_start_app_args(parser: argparse.ArgumentParser) -> None:
    """The knobs, shared by robot-deploy and robot-rollback."""
    g = parser.add_argument_group("starting the app after the daemon restart")
    g.add_argument("--skip-start-app", action="store_true",
                   help=f"do not POST /api/apps/start-app/{APP_NAME} after the "
                        f"daemon restart; the robot is left with no app running")
    g.add_argument("--daemon-timeout", type=float, default=DAEMON_DEADLINE_S,
                   metavar="S",
                   help=f"seconds to wait for the daemon's HTTP API to answer "
                        f"before giving up without posting (default {DAEMON_DEADLINE_S:g})")
    g.add_argument("--app-timeout", type=float, default=APP_DEADLINE_S, metavar="S",
                   help=f"seconds to wait for the app to reach '{STATE_RUNNING}' "
                        f"(default {APP_DEADLINE_S:g})")
    g.add_argument("--poll-interval", type=float, default=POLL_INTERVAL_S, metavar="S",
                   help=f"seconds between polls (default {POLL_INTERVAL_S:g})")


def config_from_args(args: argparse.Namespace) -> StartAppConfig:
    return StartAppConfig(
        host=args.robot_host,
        daemon_deadline_s=args.daemon_timeout,
        app_deadline_s=args.app_timeout,
        poll_interval_s=args.poll_interval,
    )


# ---------------------------------------------------------------------------
# The three phases
# ---------------------------------------------------------------------------

Echo = Callable[[str], None]


def _echo(msg: str) -> None:
    print(msg, flush=True)


def wait_for_daemon(cfg: StartAppConfig, transport: Transport, *,
                    sleep: Callable[[float], None] = time.sleep,
                    clock: Callable[[], float] = time.monotonic,
                    echo: Echo = _echo) -> int:
    """Poll the daemon's status route until it answers. Returns the poll count.

    Raises SystemExit(1) -- via `die` -- when the deadline passes, and the
    caller must not POST after that: a POST into a closed port is the bug this
    function exists to remove, and reporting `HTTP 000` as success is how the
    rollback silently left the robot with no app.
    """
    echo(f"  poll  GET {cfg.daemon_status_url}  "
         f"(every {cfg.poll_interval_s:g} s, up to {cfg.daemon_deadline_s:g} s)")
    start = clock()
    polls = 0
    last = Response(status=None, error="not attempted")
    while True:
        polls += 1
        last = transport.request("GET", cfg.daemon_status_url, cfg.http_timeout_s)
        if last.ok:
            waited = clock() - start
            echo(f"        daemon API answered after {polls} "
                 f"{'poll' if polls == 1 else 'polls'} ({waited:.1f} s)")
            return polls
        if clock() - start >= cfg.daemon_deadline_s:
            die(f"the daemon's HTTP API at {cfg.daemon_status_url} did not answer "
                f"within {cfg.daemon_deadline_s:g} s ({polls} polls; last: "
                f"{last.describe()}).\n"
                f"  No start-app POST was issued -- posting into a closed port is "
                f"what this wait exists to prevent (task 09 finding 17).\n"
                f"  The robot is left with no app running. Check the daemon:\n"
                f"    ssh {cfg.host} 'systemctl status reachy-mini-daemon'")
        sleep(cfg.poll_interval_s)


def post_start_app(cfg: StartAppConfig, transport: Transport, *,
                   echo: Echo = _echo) -> Response:
    """The POST the Reachy Mini Control app's launch button makes. Once."""
    echo(f"  $     POST {cfg.start_app_url}")
    resp = transport.request("POST", cfg.start_app_url, cfg.http_timeout_s)
    echo(f"        {resp.describe()}  {mask_text(resp.body.strip())}")
    if not resp.ok:
        die(f"start-app POST failed: {resp.describe()}.\n"
            f"  body: {mask_text(resp.body.strip()) or '<empty>'}")
    return resp


def _app_state(resp: Response) -> tuple[str | None, str | None]:
    """(state, error) from a `current-app-status` body, or (None, None).

    The route answers the JSON literal `null` when no app is loaded
    (`bench/07/partB/endpoints.md` §7.4), which is a legitimate "not yet"
    while the daemon is still bringing the app up, not a failure.
    """
    doc = resp.json()
    if not isinstance(doc, dict):
        return None, None
    state = doc.get("state")
    error = doc.get("error")
    return (state if isinstance(state, str) else None,
            error if isinstance(error, str) else None)


def wait_for_app_running(cfg: StartAppConfig, transport: Transport, *,
                         sleep: Callable[[float], None] = time.sleep,
                         clock: Callable[[], float] = time.monotonic,
                         echo: Echo = _echo) -> int:
    """Poll `current-app-status` until `running`. Returns the poll count.

    `error` fails immediately with the daemon's own `error` field, masked.
    That field is a stderr *tail*, not a cause (task 09 finding, 05-rollback
    §5d), so the message says where the cause actually lives.
    """
    echo(f"  poll  GET {cfg.app_status_url}  "
         f"(every {cfg.poll_interval_s:g} s, up to {cfg.app_deadline_s:g} s)")
    start = clock()
    polls = 0
    seen: list[str] = []
    while True:
        polls += 1
        resp = transport.request("GET", cfg.app_status_url, cfg.http_timeout_s)
        state, error = _app_state(resp)
        if state and (not seen or seen[-1] != state):
            seen.append(state)
            echo(f"        {clock() - start:6.1f} s  state={state}")
        if state == STATE_RUNNING:
            echo(f"        app '{cfg.app}' is {STATE_RUNNING} after "
                 f"{clock() - start:.1f} s ({polls} "
                 f"{'poll' if polls == 1 else 'polls'})")
            return polls
        if state == STATE_ERROR:
            die(f"app '{cfg.app}' reached state '{STATE_ERROR}' after "
                f"{clock() - start:.1f} s.\n"
                f"  daemon error field (masked, and it is a stderr TAIL, not the "
                f"cause):\n    {mask_text(error or '<null>')}\n"
                f"  The cause is in the Pi's journal:\n"
                f"    ssh {cfg.host} 'journalctl -u reachy-mini-daemon.service "
                f"-o short-iso -n 200 --no-pager'")
        if clock() - start >= cfg.app_deadline_s:
            die(f"app '{cfg.app}' did not reach '{STATE_RUNNING}' within "
                f"{cfg.app_deadline_s:g} s ({polls} polls; states seen: "
                f"{' -> '.join(seen) or 'none'}; last: {resp.describe()}, "
                f"body {mask_text(resp.body.strip()) or '<empty>'}).\n"
                f"  The robot may have no app running. Check the Pi's journal:\n"
                f"    ssh {cfg.host} 'journalctl -u reachy-mini-daemon.service "
                f"-o short-iso -n 200 --no-pager'")
        sleep(cfg.poll_interval_s)


def start_app_after_restart(cfg: StartAppConfig, *, dry_run: bool = False,
                            transport: Transport | None = None,
                            sleep: Callable[[float], None] = time.sleep,
                            clock: Callable[[], float] = time.monotonic,
                            echo: Echo = _echo) -> None:
    """Wait for the daemon, start the app, wait for it to be running.

    The whole of task 10 Part A.4 in one call, so `robot_deploy.py` and
    `robot_rollback.py` cannot drift apart on it.
    """
    note(f"Starting {cfg.app} (the daemon restart took it down)")
    if dry_run:
        print(f"  DRY-RUN poll GET {cfg.daemon_status_url} every "
              f"{cfg.poll_interval_s:g} s until it answers, "
              f"deadline {cfg.daemon_deadline_s:g} s")
        print(f"  DRY-RUN POST {cfg.start_app_url}")
        print(f"  DRY-RUN poll GET {cfg.app_status_url} every "
              f"{cfg.poll_interval_s:g} s until state={STATE_RUNNING}, "
              f"deadline {cfg.app_deadline_s:g} s")
        return
    transport = transport or UrllibTransport()
    wait_for_daemon(cfg, transport, sleep=sleep, clock=clock, echo=echo)
    post_start_app(cfg, transport, echo=echo)
    wait_for_app_running(cfg, transport, sleep=sleep, clock=clock, echo=echo)
