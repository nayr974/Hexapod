"""Task 36 Part A: the brain has a shutdown path, and it is bounded.

Results 35, "The brain does not stop cleanly": 2026-09-13T21:34:19.097Z was
the first stop of `brain.service` by its unit in the service's life. SIGTERM
was ignored for systemd's 30 s default, SIGKILL took `uv`, `brain` and a
`python3` child, and the unit ended `failed`. Nothing was lost because SQLite
is crash-safe; that is luck, not design.

WHAT HELD THE LOOP, and these tests exist because reading alone would not have
settled it. `brain.log` stops dead after "scheduler stopped" and never reaches
`Brain.stop`'s own "brain stopped", so the hang is inside `Brain.stop`. The
step it is inside is `StoreServer.stop`, which awaits
`asyncio.Server.wait_closed()` -- and on Python 3.12 that waits until the
server is closed AND every accepted connection has been dropped (the 3.12.1
fix to the historical bug; the docstring in `asyncio/base_events.py` says so,
and `Server.close` only wakes its waiters `if self._active_count == 0`).
`StoreServer._serve` sits in `await reader.readline()` for the life of a
client, and perception's client is a long-lived connection that is not being
stopped. So `_active_count` never reached 0 and `wait_closed()` never
returned.

Reproduced with no brain at all in `bench/36/partA/repro_storeserver.py` and
end to end against a throwaway brain in `bench/36/partA/repro_sigterm.sh`
(0.31 s without a store-socket client, still alive after 61 s with one, then
0.20 s with one after the fix).

Every assertion here was run once against code that must fail it; the failing
output is in `bench/36/partA/seen-to-fail.txt` and the harness that produces
it is `bench/36/partA/seen_to_fail.py`. CLAUDE.md: "A check is seen to fail
before it is trusted."
"""

from __future__ import annotations

import asyncio
import logging
import pathlib
import tempfile

import pytest
from brain.app import (
    DEFAULT_SHUTDOWN_DRAIN_S,
    DEFAULT_SHUTDOWN_TIMEOUT_S,
    Brain,
    Config,
)
from brain.body import Hub, build_app
from brain.body.server import ConvergeState
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig, mount_voice
from brain.store import Store
from brain.store.server import StoreServer
from fastapi import FastAPI
from fastapi.testclient import TestClient

from brain import SERVICE_RESTART_CLOSE_CODE
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
BRAIN_UNIT = REPO / "deploy" / "brain.service"


def _directive(unit_text: str, name: str) -> list[str]:
    """Every value a directive is given, in file order. Same shape as
    `tests/deploy/test_unit_barriers.py:_directive`, repeated rather than
    imported so this file stands on its own."""
    return [
        line.split("=", 1)[1].strip()
        for line in unit_text.splitlines()
        if line.startswith(f"{name}=")
    ]


# ---------------------------------------------------------------------------
# A.1: what held the loop
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_store_socket_lets_go_of_an_idle_client_on_stop():
    """THE REGRESSION. One connected client that says nothing must not be able
    to hold `StoreServer.stop` open -- that is the 21:34:19Z hang exactly.

    The bound here is 2 s, which is a hundred times the 0.006 s the fixed path
    actually costs and still a twentieth of the 30 s systemd waited.
    """
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="a1-stop-"))
    store = Store.open(tmp / "throwaway.db")
    server = StoreServer(store, tmp / "store.sock")
    await server.start()
    _reader, writer = await asyncio.open_unix_connection(str(tmp / "store.sock"))
    try:
        # It must be a live, accepted connection before the stop, or the test
        # passes for the wrong reason -- the empty-list trap of results 35's
        # replay rules R2 and R4. One round trip proves the server accepted it.
        writer.write(b'{"id": 1, "method": "get", "args": {"key": "state.schema_version"}}\n')
        await writer.drain()
        assert await asyncio.wait_for(_reader.readline(), timeout=2.0)
        await asyncio.wait_for(server.stop(), timeout=2.0)
    finally:
        writer.close()
        store.close()


@pytest.mark.asyncio
async def test_the_store_socket_ends_the_client_rather_than_waiting_for_it():
    """The mechanism, not just the timing: the client sees EOF, because the
    server closed it. A client that is merely *ignored* would still be sitting
    there, and `wait_closed()` would still be waiting for it."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="a1-eof-"))
    store = Store.open(tmp / "throwaway.db")
    server = StoreServer(store, tmp / "store.sock")
    await server.start()
    reader, writer = await asyncio.open_unix_connection(str(tmp / "store.sock"))
    try:
        writer.write(b'{"id": 1, "method": "get", "args": {"key": "state.schema_version"}}\n')
        await writer.drain()
        await asyncio.wait_for(reader.readline(), timeout=2.0)
        await asyncio.wait_for(server.stop(), timeout=2.0)
        assert await asyncio.wait_for(reader.read(), timeout=2.0) == b""
    finally:
        writer.close()
        store.close()


# ---------------------------------------------------------------------------
# A.2: the shutdown path, and its bound
# ---------------------------------------------------------------------------


def _bare_brain(config: Config) -> Brain:
    """A `Brain` with nothing built. `__init__` only assigns attributes, so
    this is the real object and the real `shutdown`; only the steps are
    doubles."""
    brain = Brain(config)
    brain.scheduler = None
    brain._warm_task = None
    brain._warm_resume = None
    return brain


@pytest.mark.asyncio
async def test_shutdown_returns_on_its_deadline_when_a_step_never_does(caplog):
    """The whole point. A teardown step that never returns must cost the
    budget and not the process: on 2026-09-13 it cost thirty seconds and a
    SIGKILL on three processes."""
    config = Config(shutdown_timeout_s=1.2, shutdown_drain_s=0.2)
    brain = _bare_brain(config)
    reached = asyncio.Event()

    async def never() -> None:
        reached.set()
        await asyncio.Event().wait()

    brain.stop = never  # type: ignore[method-assign]
    loop = asyncio.get_running_loop()
    began = loop.time()
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await asyncio.wait_for(brain.shutdown(), timeout=5.0)
    elapsed = loop.time() - began
    assert reached.is_set(), "the step under test never ran"
    # budget = timeout - drain = 1.0 s. Generous upper bound so a loaded box
    # does not make this flaky; the assertion that matters is that it RETURNS.
    assert 0.9 <= elapsed < 3.0, elapsed
    text = caplog.text
    assert "did not finish inside its" in text, text
    assert "'stop'" in text, "the log must name the step it died on"


@pytest.mark.asyncio
async def test_shutdown_names_the_step_it_reached_on_a_clean_stop(caplog):
    """The same line on the happy path, so the log says what a normal stop
    costs and the next slice has a baseline instead of an impression."""
    brain = _bare_brain(Config())
    ran: list[str] = []

    async def stop() -> None:
        ran.append("stop")

    brain.stop = stop  # type: ignore[method-assign]
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await brain.shutdown()
    assert ran == ["stop"]
    assert "shutdown finished in" in caplog.text
    assert "did not finish inside its" not in caplog.text


@pytest.mark.asyncio
async def test_the_teardown_stops_the_scheduler_before_the_store():
    """Order, because a scheduler job that fires into a closed store is the
    other way this ends badly. `_teardown` is the whole of it."""
    brain = _bare_brain(Config())
    order: list[str] = []

    class FakeScheduler:
        async def stop(self) -> None:
            order.append("scheduler")

    async def stop() -> None:
        order.append("stop")

    brain.scheduler = FakeScheduler()
    brain.stop = stop  # type: ignore[method-assign]
    await brain.shutdown()
    assert order == ["scheduler", "stop"], order


def test_the_drain_share_fits_inside_the_budget():
    """uvicorn's connection drain and the lifespan teardown share ONE budget;
    a drain bigger than the whole thing leaves the teardown nothing."""
    assert 0 < DEFAULT_SHUTDOWN_DRAIN_S < DEFAULT_SHUTDOWN_TIMEOUT_S


def test_serve_hands_uvicorn_the_drain_bound(monkeypatch):
    """uvicorn's own `timeout_graceful_shutdown` defaults to `None`, which
    makes `Server.shutdown`'s `asyncio.wait_for` unbounded. Asserted against
    the `uvicorn.Config` the brain actually constructs, not against the source
    text: a check that reads the source passes for ever once someone renames
    the keyword."""
    import sys
    import types

    seen: list[dict] = []

    class FakeConfig:
        def __init__(self, app, **kwargs):
            seen.append(kwargs)
            self.app = app
            self.log_level = kwargs.get("log_level", "info")

        def bind_socket(self):
            return object()

    class FakeServer:
        def __init__(self, config):
            self.config = config

        async def serve(self, sockets=None):
            return None

    fake = types.ModuleType("uvicorn")
    fake.Config = FakeConfig  # type: ignore[attr-defined]
    fake.Server = FakeServer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uvicorn", fake)

    async def fake_start(self):
        return object()

    async def fake_stop(self):
        return None

    monkeypatch.setattr(Brain, "start", fake_start)
    monkeypatch.setattr(Brain, "stop", fake_stop)

    from brain.app import serve

    config = Config(shutdown_drain_s=2.5)
    config.voice = VoiceConfig(enabled=False)
    asyncio.run(serve(config))
    assert seen, "serve() built no uvicorn.Config"
    assert seen[0].get("timeout_graceful_shutdown") == 2.5, seen[0]


# ---------------------------------------------------------------------------
# A.2: the unit, and the two numbers
# ---------------------------------------------------------------------------


def test_the_units_stop_timeout_is_above_the_brains_own_budget():
    """The unit's number and the brain's number are read from ONE place each
    and compared here, so they cannot drift into two strings that disagree --
    the failure of results 34 (`pcm_sec` against `pcm_seconds`) and results 35
    (`present_duration_s` against `present_s`).

    TimeoutStopSec must be strictly greater than the brain's own deadline: if
    they were equal, a stop that used its whole budget would race systemd's
    killer and the unit would end `failed` for a shutdown that worked.
    """
    values = _directive(BRAIN_UNIT.read_text(encoding="utf-8"), "TimeoutStopSec")
    assert values == ["10"], values
    assert float(values[0]) > DEFAULT_SHUTDOWN_TIMEOUT_S, (
        f"TimeoutStopSec={values[0]} leaves the brain's {DEFAULT_SHUTDOWN_TIMEOUT_S} s "
        "budget no room to finish before systemd kills it"
    )


def test_the_unit_states_its_kill_mode_rather_than_inheriting_it():
    """`control-group`, and it is load-bearing: ExecStart is `uv run brain`,
    so the unit's main process is the `uv` wrapper and the brain is its child.
    `mixed` would SIGTERM the wrapper only and hope it forwards."""
    text = BRAIN_UNIT.read_text(encoding="utf-8")
    assert _directive(text, "KillMode") == ["control-group"]
    assert _directive(text, "KillSignal") == ["SIGTERM"]


def test_the_unit_says_why_the_bound_is_what_it_is():
    """CLAUDE.md: a decision is recorded where it is made. The old comment
    claimed 30 s was 'generous', from a 2026-09-06 measurement taken before
    perception existed; the unit must now carry the stop that disproved it."""
    text = BRAIN_UNIT.read_text(encoding="utf-8")
    for reason in (
        "21:34:19",
        "wait_closed",
        "BRAIN_SHUTDOWN_TIMEOUT_S",
        "resource_tracker",
        "bench/36/partA/repro_sigterm.sh",
    ):
        assert reason in text, f"the unit does not say {reason!r}"


# ---------------------------------------------------------------------------
# A.3: the close frame, readable from this process's own log
# ---------------------------------------------------------------------------


def test_the_body_socket_logs_the_close_frames_code(caplog):
    """A.3 asks for the Pi's close frame read from the gateway's own log and
    not from the Pi. The code arrives on the ASGI `websocket.disconnect`
    message, which uvicorn queues in the same three statements that write the
    CLOSE frame to the socket."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="a3-body-"))
    store = Store.open(tmp / "throwaway.db")
    app = build_app(engine=None, hub=Hub(), converge=ConvergeState(store))
    with caplog.at_level(logging.INFO, logger="brain.body.server"):
        with TestClient(app) as client:
            with client.websocket_connect("/robot") as ws:
                ws.close(code=SERVICE_RESTART_CLOSE_CODE)
    store.close()
    assert f"close {SERVICE_RESTART_CLOSE_CODE} service restart" in caplog.text, caplog.text


def test_the_voice_socket_logs_the_close_frames_code(caplog):
    """The same line on the voice gateway, which is the socket A.3 names."""
    app = FastAPI()
    mount_voice(
        app,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(),
        vad_factory=lambda: None,
    )
    with caplog.at_level(logging.INFO, logger="brain.gateway_voice.server"):
        with TestClient(app) as client:
            with client.websocket_connect("/v1/realtime") as ws:
                ws.close(code=SERVICE_RESTART_CLOSE_CODE)
    assert f"close {SERVICE_RESTART_CLOSE_CODE} service restart" in caplog.text, caplog.text


def test_the_close_code_is_one_constant_and_not_two_strings():
    """Both servers and this file read the same name. RFC 6455 1012 is
    uvicorn's choice, not ours, so the constant records whose it is."""
    from brain.body import server as body_server
    from brain.gateway_voice import server as voice_server

    assert body_server.SERVICE_RESTART_CLOSE_CODE is SERVICE_RESTART_CLOSE_CODE
    assert voice_server.SERVICE_RESTART_CLOSE_CODE is SERVICE_RESTART_CLOSE_CODE
    assert SERVICE_RESTART_CLOSE_CODE == 1012
