"""The whole app, with no brain, for long enough to have died the old way.

REWRITE-PLAN 6.6's measured fault: the deployed app exits about two minutes
after start when the gateway is unreachable, and "the whole robot goes dark
when the brain host is down."

results 37 B.1.5 is why that is not merely annoying: **an app that exits is
not restarted.** `monitor_process` sets DONE or ERROR, logs, releases the
robot lock and stops; `Restart=on-failure` on the unit covers the DAEMON.
And a DONE app makes `restart-current-app` answer 400 for ever (B.1.7), so
the robot sits appless until someone POSTs `start-app`.

Two minutes is too long for a test, so the test asserts the PROPERTY instead:
with a brain that refuses every connection, the app is still serving its
local surface, still reporting its status, and still on the backoff schedule
after several failed attempts -- and nothing in the process has called for an
exit.
"""

from __future__ import annotations

import http.client
import json
import socket
import threading
import time

from body.shell import config as configmod
from body.shell.app import BodyShell


def a_closed_port() -> int:
    """A port nothing is listening on: bind it, read it, give it back."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_the_body_comes_up_with_no_brain_and_stays_up(tmp_path) -> None:
    dead = a_closed_port()
    cfg = configmod.Config(
        brain_url=f"ws://127.0.0.1:{dead}/robot",
        token="t" * 43,
        http_hosts=("127.0.0.1",),
        http_port=0,
        status_period_s=0.2,
        tick_s=0.02,
        journal_socket=str(tmp_path / "no-journald-here"),
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    try:
        time.sleep(1.8)  # 0.25 + 0.5 + 1.0 = three delays and a fourth attempt

        # 1. It is alive, and every thread it needs is alive with it.
        assert shell.link.is_alive()
        assert shell.status.is_alive()
        alive = {t.name for t in threading.enumerate()}
        assert {"body-brain-link", "body-status"} <= alive
        # ONE SERVE THREAD PER BOUND ADDRESS since task 40 B3 (the surface no
        # longer binds a wildcard), so this counts them rather than naming
        # one: a second address that bound with no thread behind it would be a
        # socket nobody accepts on, which is exactly the shape a fixed name
        # would have hidden.
        serving = {name for name in alive if name.startswith("body-http-")}
        assert serving == {f"body-http-{host}" for host in cfg.http_hosts}

        # 2. It tried, failed, and backed off on the schedule.
        assert shell.link.stats.attempts >= 4
        assert shell.link.stats.connects == 0
        assert shell.link.stats.delays[:3] == [0.25, 0.5, 1.0]
        assert shell.link.connected is False

        # 3. It kept reporting.
        assert shell.status.emitted >= 5
        assert shell.status.delivered == 0
        assert shell.status.last_frame["brain_reachable"] is False

        # 4. The local surface answered throughout, which is the half of 6.6
        #    that matters to the robot: "it serves its local functions and
        #    reports brain unreachable on its own surface, reconnecting".
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/status")
        payload = json.loads(conn.getresponse().read())
        conn.close()
        assert payload["link"]["connected"] is False
        assert payload["link"]["attempts"] >= 4
        assert payload["health"]["brain_reachable"] is False

        # 5. And the journal writer degraded rather than dying, which is what
        #    it will do on gx10-1 and would do on a Pi without journald.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/camera/latest.jpg")
        assert conn.getresponse().status == 503
        conn.close()
    finally:
        shell.stop()

    # 6. And it stops when it is told to, which is the other half: the daemon
    #    sends SIGINT and waits 20 s before killing the tree
    #    (`09-manager-restart.txt`).
    shell.link.join(timeout=5)
    assert not shell.link.is_alive()
    shell.status.join(timeout=5)
    assert not shell.status.is_alive()


def test_no_brain_url_at_all_is_not_a_reason_to_exit(tmp_path) -> None:
    """The `.env` could be missing REACHYD_URL. The robot still gets an app."""
    cfg = configmod.Config(
        brain_url="", http_hosts=("127.0.0.1",), http_port=0, status_period_s=0.2, tick_s=0.02
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    try:
        time.sleep(0.4)
        assert shell.status.emitted >= 2
        assert shell.link.stats.attempts == 0
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/healthz")
        assert conn.getresponse().status == 200
        conn.close()
    finally:
        shell.stop()
