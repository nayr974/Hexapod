"""BRIEF 393 (1): the outgoing child's stop finishes inside its budget.

Every restart on gx10-1 since 2026-10-29 03:23Z but seven wrote, from the
OUTGOING child:

    ERROR brain.app: brain: shutdown did not finish inside its 3.0 s budget;
    last step 'stop', abandoning the rest and exiting (task 36 A.2)

The brief's reading was that it began with 390's order change (perception
stopped first) and that 'stop' waited on a store-socket peer that had gone.
The log does not bear that out: across `brain.log` and its 14 rotations, 54
stops ran 3.006 to 3.252 s, the first at 2026-10-29 03:23Z, before 390
existed; the seven clean ones since (10-29 02:46Z, 10-30 11:29Z and 12:38Z,
11-07 08:47Z, 10:35Z, 11:37Z, 12:40Z, 0.009 to 0.030 s) are exactly the
children that never opened a Roon client. 292 (2026-10-29 01:46Z) made the
shutdown close the Roon clients; the scrobbler, whose cron is `*/10 6-23`
local (UTC-7), is what opens one. Six of the seven children lived only
between 01:00 and 06:00 local; the seventh (stopped 10-29 02:46Z) had started
before 292 was committed, so it had no close to wait on.

THE STEP. `Brain.stop` -> `integrations.aclose` -> roon's `_aclose` ->
`RoonClients.close_all` -> `RoonAdapter.close` -> `RoonApi.stop()` ->
`RoonApiWebSocket.stop()` -> `WebSocketApp.close()` -> `WebSocket.close(
timeout=3)`, which reads frames for up to 3 s waiting for the core's close
reply -- a reply the socket's own `run_forever` thread reads first. So it
waits the full 3 s, SYNCHRONOUSLY, on the event loop. The 3.0 s deadline
then fires at the next await and the rest of 'stop' (the engine, the voice
engines, the gateway, the store socket and the store's close) is abandoned.
Two stops measured 3.077 s and 3.252 s: a cancelled await always reads
3.00x, a blocking call can overrun, which is how the shape gave it away.

Both arms here drive the library's own classes (`roonapi` 0.1.6,
`websocket-client` 1.9.2) against a real websocket server on loopback. The
before-fix timing is the library's 3 s; after, the close sends its frame and
shuts the socket at once.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import pathlib
import socket
import tempfile
import threading
import time

import pytest
import roonapi as roonapi_pkg
from brain.app import Brain, Config
from brain.integrations import roon
from brain.integrations.secrets import IntegrationEnv
from brain.store import Store
from brain.store.server import StoreServer
from roonapi import roonapi as roonapi_mod
from roonapi.roonapi import RoonApi
from roonapi.roonapisocket import RoonApiWebSocket

from tests.rules.live_state import no_live_state_dir  # noqa: F401

TOKEN = "tok-393"


@pytest.fixture(autouse=True)
def pristine():
    """The module singletons and the library's class name, restored -- the
    same three `test_roon_client_leak.py` guards, for the same reason."""
    before = roonapi_mod.RoonApiWebSocket
    roon.CLIENTS.reset()
    roon.SOCKET_WATCH.reset()
    try:
        yield
    finally:
        roonapi_mod.RoonApiWebSocket = before
        roon.CLIENTS.reset()
        roon.SOCKET_WATCH.reset()


@pytest.fixture
def core():
    """A websocket peer on loopback that never answers a close -- as the core does.

    MEASURED, gx10-1, 2026-11-07, `websocket-client` 1.9.2 in the live venv: a
    bare `WebSocketApp` to the Roon core's `ws://10.0.0.31:9330/api` (the
    handshake and nothing else, read by a `run_forever` thread exactly as
    `RoonApiWebSocket` reads it), then `close()`: **3.004 s** at the library's
    default, **0.000 s** with `timeout=0`. The core's reply never reaches the
    closer. So this peer completes the RFC 6455 handshake and then reads and
    discards everything, close frames included. A peer that answers the close
    and drops the TCP connection -- `websockets`' own server does -- lets the
    library's wait end at once and would hide the defect.

    Its own thread, because the defect blocks the CALLER's thread for 3 s.
    """
    import base64
    import hashlib

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    port = listener.getsockname()[1]
    held: list[socket.socket] = []
    done = threading.Event()

    def serve() -> None:
        listener.settimeout(0.2)
        while not done.is_set():
            try:
                conn, _ = listener.accept()
            except OSError:
                continue
            held.append(conn)
            request = b""
            while b"\r\n\r\n" not in request:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                request += chunk
            key = next(line.split(b":", 1)[1].strip()
                       for line in request.split(b"\r\n")
                       if line.lower().startswith(b"sec-websocket-key:"))
            accept = base64.b64encode(hashlib.sha1(
                key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
            conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\n"
                         b"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                         b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n")
            threading.Thread(target=_discard, args=(conn,), daemon=True).start()

    def _discard(conn: socket.socket) -> None:
        with contextlib.suppress(OSError):
            while conn.recv(4096):
                pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        done.set()
        thread.join(5.0)
        for conn in held:
            with contextlib.suppress(OSError):
                conn.close()
        listener.close()


@pytest.fixture
def library_shaped(monkeypatch, core):
    """`RoonApi` as `RoonAdapter.connect` resolves it, built the library's way.

    Only `__init__` is ours: the core's registration handshake cannot be
    spoken here, so the client opens the library's own `RoonApiWebSocket` to
    the loopback core and waits for `on_open`, which is the state a client is
    in after `connect()`. `stop` IS the library's `RoonApi.stop` -- the
    function whose wait is the defect.
    """
    built: list = []

    class LibraryShapedRoonApi:
        _exit = False
        _roonsocket = None

        def __init__(self, appinfo, token, host, port, blocking_init=True):
            self._roonsocket = RoonApiWebSocket(f"ws://{host}:{port}/api")
            self._roonsocket.start()
            deadline = time.monotonic() + 5.0
            while not self._roonsocket.connected and time.monotonic() < deadline:
                time.sleep(0.01)
            assert self._roonsocket.connected, "the client never connected"
            built.append(self)

        stop = RoonApi.stop

    monkeypatch.setattr(roonapi_pkg, "RoonApi", LibraryShapedRoonApi)
    return built


def _tokened(tmp_path: pathlib.Path, port: int) -> IntegrationEnv:
    path = tmp_path / "roon.token"
    path.write_text(TOKEN, encoding="utf-8")
    return IntegrationEnv(
        {"ROON_CORE": f"127.0.0.1:{port}", roon.TOKEN_FILE_KEY: str(path)},
        path="(test)", exists=True, mode=0o600,
    )


def test_A_CONNECTED_ROON_CLIENT_CLOSES_WITHOUT_THE_CLOSE_FRAME_WAIT(
        library_shaped, core):
    """THE CAUSE. Before 393 this close took the library's 3 s, every time."""
    adapter = roon.CLIENTS.get("127.0.0.1", core, TOKEN)
    adapter.connect()
    api = library_shaped[0]
    reader = api._roonsocket
    began = time.monotonic()
    assert adapter.close() is True
    took = time.monotonic() - began
    assert took < 1.0, f"the close waited {took:.3f} s for the core's close frame"
    # The client is ended, not merely abandoned: both exit flags the library's
    # threads test are set, so the watcher does not reconnect it and the
    # socket thread takes the "closed" branch, not "unexpectedly disconnected".
    assert api._exit is True and reader._exit is True


def test_STOP_WITHOUT_THE_WAIT_LEAVES_AN_UNRECOGNISED_CLIENT_TO_ITS_OWN_STOP():
    """A client that is not the library's shape is not reached into: the
    caller falls back to `stop()` (`test_roon_client_leak.py`'s doubles)."""

    class Shapeless:
        pass

    assert roon.stop_without_close_wait(Shapeless()) is False


def _bare_brain(config: Config) -> Brain:
    brain = Brain(config)
    brain.scheduler = None
    brain._warm_task = None
    brain._warm_resume = None
    return brain


@pytest.mark.asyncio
async def test_A_SHUTDOWN_WITH_A_LIVE_ROON_CLIENT_AND_THE_STORE_PEER_GONE_FITS(
        library_shaped, core, tmp_path, caplog):
    """THE LINE. The real `Brain.shutdown` under the deployed budget (3.0 s),
    with the real roon integration holding a connected client and a store
    socket whose one client -- perception -- has already gone, which is the
    state `tools/restart_ordered.py` leaves the outgoing child in. Before 393
    it wrote the ERROR, named 'stop', and never reached "brain stopped"."""
    integration = roon.build(_tokened(tmp_path, core), clients=roon.CLIENTS)
    roon.CLIENTS.get("127.0.0.1", core, TOKEN).connect()
    assert roon.CLIENTS.live() == 1

    class Integrations:
        """The supervisor's `aclose`, which is a loop over each integration's."""

        async def aclose(self) -> None:
            await integration.aclose()

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="393-stop-"))
    store = Store.open(tmp / "throwaway.db")
    server = StoreServer(store, tmp / "store.sock")
    await server.start()
    reader, writer = await asyncio.open_unix_connection(str(tmp / "store.sock"))
    writer.write(b'{"id": 1, "method": "get", "args": {"table": "state", '
                 b'"key": "body_pose"}}\n')
    await writer.drain()
    await asyncio.wait_for(reader.readline(), timeout=2.0)
    writer.close()                      # perception stopped first
    await writer.wait_closed()

    brain = _bare_brain(Config())
    brain.integrations = Integrations()
    brain.store = store
    brain.store_server = server
    began = asyncio.get_running_loop().time()
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await asyncio.wait_for(brain.shutdown(), timeout=10.0)
    took = asyncio.get_running_loop().time() - began
    assert "did not finish inside its" not in caplog.text, caplog.text
    assert "brain stopped" in caplog.text, "the teardown never reached its end"
    assert took < 1.0, took
    assert roon.CLIENTS.live() == 0


@pytest.mark.asyncio
async def test_A_STOP_PAST_ITS_BUDGET_NAMES_THE_STEP_INSIDE_stop(caplog):
    """THE INSTRUMENT. 'stop' was one step of nine closes, so the line could
    not say which one held it; this line was read for 45 restarts as the
    store socket. Each close inside `Brain.stop` now names itself."""
    config = Config(shutdown_timeout_s=1.2, shutdown_drain_s=0.2)
    brain = _bare_brain(config)

    class Hangs:
        async def aclose(self) -> None:
            await asyncio.Event().wait()

    brain.integrations = Hangs()
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await asyncio.wait_for(brain.shutdown(), timeout=5.0)
    assert "last step 'stop.integrations'" in caplog.text, caplog.text
