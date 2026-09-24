"""The hand-rolled RFC 6455 client, against a real server of the other kind.

A protocol implementation nobody has run against a foreign peer is a rule
that cannot be exercised yet, and CLAUDE.md says such a rule is recorded as
untested rather than as implemented. So this file runs it against
`websockets` 17.1 on loopback -- the same library family the brain serves
with (`uvicorn` with `ws="auto"`, contract 6.5) and the one the deployed Pi
app uses as a client (`websockets>=14.0` in the rrrobot wheel's METADATA).

`websockets` is a TEST dependency of the workspace venv here. It is not a
dependency of the wheel, and `tests/body/test_shell_packaging.py` is what
keeps it that way.
"""

from __future__ import annotations

import json
import threading
from time import sleep as _sleep

import pytest
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell import wsclient
from body.shell.link import BrainLink

from body import frames

websockets_server = pytest.importorskip("websockets.sync.server")

HELLO = {
    "type": "hello",
    "ts": "2026-09-14T03:12:00.004Z",
    "protocol": "body/2",
    "brain_id": "hexapod-gx10-1",
    "instance_id": "b41f0c2e9a77",
    "session_id": "reachy",
}


class Server:
    """A `/robot` stand-in: the token check and the refusal shape the brain has."""

    def __init__(self, handler) -> None:
        self.server = websockets_server.serve(handler, "127.0.0.1", 0)
        self.port = self.server.socket.getsockname()[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/robot"

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)


def test_the_handshake_the_frames_and_the_close_code() -> None:
    received: list[str] = []

    def handler(ws):
        ws.send("hello from the server")
        received.append(ws.recv())
        ws.send("x" * 200)          # 16-bit length path
        ws.send("y" * 70000)        # 64-bit length path
        ws.close(1012)

    server = Server(handler)
    try:
        sock = wsclient.connect(server.url, headers={"Authorization": "Bearer abc"})
        assert sock.recv() == "hello from the server"
        sock.send_text("from the body")
        assert len(sock.recv()) == 200
        assert len(sock.recv()) == 70000
        with pytest.raises(wsclient.WebSocketClosed) as excinfo:
            sock.recv()
        assert excinfo.value.code == 1012
        assert received == ["from the body"]
        sock.close()
    finally:
        server.close()


def test_a_server_that_refuses_the_upgrade_raises_rather_than_hangs() -> None:
    def reject(connection, request):
        return connection.respond(403, "no\n")

    server = websockets_server.serve(
        lambda ws: None, "127.0.0.1", 0, process_request=reject
    )
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(wsclient.WebSocketError) as excinfo:
            wsclient.connect(f"ws://127.0.0.1:{port}/robot")
        assert "403" in str(excinfo.value)
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_no_extension_is_negotiated_because_none_is_offered() -> None:
    """The server defaults to offering permessage-deflate; we never ask, so it
    must not be used. A compressed frame would decode as garbage here."""

    def handler(ws):
        assert ws.protocol.extensions == []
        ws.send("plain")
        ws.close(1000)

    server = Server(handler)
    try:
        sock = wsclient.connect(server.url)
        assert sock.recv() == "plain"
        sock.close()
    finally:
        server.close()


def test_a_ping_is_answered_from_inside_recv() -> None:
    pong = threading.Event()

    def handler(ws):
        waiter = ws.ping(b"are you there")
        if waiter.wait(timeout=5):
            pong.set()
        ws.send("done")
        ws.close(1000)

    server = Server(handler)
    try:
        sock = wsclient.connect(server.url)
        assert sock.recv() == "done"
        assert pong.is_set()
        sock.close()
    finally:
        server.close()


def test_the_link_talks_to_a_real_server_end_to_end() -> None:
    """hello -> verified -> status on the wire -> server closes -> reconnect.

    This is the whole of contract 2.0, 2.4 and 3.10 through a real socket,
    and it is the closest this box can get to the robot without one.
    """
    sessions: list[list[str]] = []
    started = threading.Event()

    def handler(ws):
        inbound: list[str] = []
        sessions.append(inbound)
        ws.send(json.dumps(HELLO))
        started.set()
        try:
            inbound.append(ws.recv(timeout=5))
        except Exception:  # noqa: BLE001 -- a timeout ends the session
            pass
        # 50 ms of real time, which the 100x clock below reads as 5 s: long
        # enough to be a session rather than a refusal.
        _sleep(0.05)
        ws.close(1012)

    server = Server(handler)
    cfg = configmod.Config(
        brain_url=server.url, token="t" * 43, brain_id="hexapod-gx10-1", tick_s=0.01
    )
    # A clock that runs 100x fast, so a session that really lasts 30 ms reads
    # as 3 s and lands OUTSIDE `AUTH_FAIL_WINDOW_S`. Without it this test
    # would have to sleep for more than two seconds twice: contract 2.4
    # classifies ANY close inside that window as a refusal, deliberately --
    # the cost of the rule is that a brain which drops a body immediately
    # after the handshake is indistinguishable from one refusing its token,
    # and the price of the confusion is one extra doubling of the backoff.
    import time as _time

    link = BrainLink(cfg, clockmod.Clock(mono=lambda: _time.monotonic() * 100.0))
    try:
        link.start()
        assert started.wait(timeout=5)
        # The body speaks only after `hello` has been VERIFIED -- not merely
        # after the socket is up. Contract 2.0 and invariant 15: "the brain
        # identifies itself before the body speaks".
        for _ in range(250):
            if link.brain_identity is not None and link.may_speak():
                break
            threading.Event().wait(0.02)
        assert link.connected is True
        assert link.brain_identity["brain_id"] == "hexapod-gx10-1"
        assert link.send(frames.status(app_version="0.1.0", uptime_s=1.0)) is True

        # The server closes; the body reconnects and is told who it is again.
        # Wait on the COUNTER THIS TEST ASSERTS, not on the server's session
        # list: the handler appends its session before the client has finished
        # its own handshake, so a wait on `sessions` can return with
        # `attempts=2, connects=1` and fail an assertion that was about to be
        # true. Seen once in five runs on 2026-09-14 before this was changed.
        #
        # TASK 97 C.2, 2026-09-24: THAT CHANGE FIXED ONE HALF OF THE RACE AND
        # LEFT THE OTHER. `stats.reconnects` is incremented on the CLIENT
        # thread the instant `_connect` returns (`link.py:275`, right after the
        # 101); `sessions.append` happens on the SERVER thread when
        # `websockets` invokes the handler. So a wait on `reconnects` alone can
        # return with `reconnects=1` and `len(sessions)==1`, and the very next
        # line asserted the quantity the wait had stopped watching. Measured
        # 2026-09-24: 1 failure in 25 runs at `:203`, GPU idle (3 %, 19 W,
        # memcpy 25 GB/s), so this is thread scheduling and NOT task 97 Part
        # C's bandwidth mechanism.
        #
        # The wait is now the CONJUNCTION of everything the three assertions
        # below read. The budget is unchanged (200 x 20 ms); a body that never
        # reconnects still exhausts it and still fails.
        for _ in range(200):
            if link.stats.reconnects >= 1 and len(sessions) >= 2:
                break
            threading.Event().wait(0.02)
        assert len(sessions) >= 2
        assert link.stats.reconnects >= 1
        assert link.stats.refusals == 0          # 1012 after a real session
        frame = json.loads(sessions[0][0])
        assert frame["type"] == "status"
        assert frame["brain_reachable"] is True
    finally:
        link.stop()
        server.close()


def test_a_4401_close_is_seen_as_the_refusal_it_is() -> None:
    """The deployed `/robot` accepts the socket and THEN closes it 4401."""

    def handler(ws):
        ws.close(4401, "unauthorized")

    server = Server(handler)
    try:
        sock = wsclient.connect(server.url, headers={"Authorization": "Bearer wrong"})
        with pytest.raises(wsclient.WebSocketClosed) as excinfo:
            sock.recv()
        assert excinfo.value.code == 4401
        assert frames.is_refusal(excinfo.value.code, 30.0) is True
        sock.close()
    finally:
        server.close()
