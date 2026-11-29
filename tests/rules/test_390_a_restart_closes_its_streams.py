"""BRIEF 390 (1): a restart with a streaming response open closes it cleanly.

At every restart on 2026-11-07 (10:35:29Z, 11:37:48Z, 12:40:21Z) the OUTGOING
child wrote, inside the new boot's first minute:

    ERROR:    Cancel 1 running task(s), timeout graceful shutdown exceeded
    ERROR:    Exception in ASGI application
    ... starlette/responses.py ... listen_for_disconnect ...
    asyncio.exceptions.CancelledError: Task cancelled, timeout graceful shutdown exceeded

The one streaming response the brain serves is the console's `GET /api/events`
(`StreamingResponse(sse_stream(...))`), and an SSE stream never ends on its
own: uvicorn's `Server.shutdown` waited `timeout_graceful_shutdown` (2 s) for
it and then cancelled it. As built: `brain.app.draining_server` runs
`Brain.before_drain` at the top of that shutdown, which ends every stream
(`EventBus.close_streams`), so the response completes inside the drain.

Real uvicorn on a unix socket this test binds, a real SSE client, the real
`sse_stream` and `EventBus`. The control arm is plain `uvicorn.Server`, so the
harness is seen to reproduce the two lines before the fix is seen to stop them.
"""

from __future__ import annotations

import asyncio
import logging
import time

import pytest
import uvicorn
from brain.console.events import EventBus, sse_stream
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from tests.rules.live_state import no_live_state_dir  # noqa: F401

DRAIN_S = 0.5


def _app(bus: EventBus) -> FastAPI:
    app = FastAPI()

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        # `console/api.py`'s `/events` route, less its auth and scope.
        return StreamingResponse(sse_stream(bus, heartbeat_s=30.0),
                                 media_type="text/event-stream")

    return app


async def _serve_and_stop(make_server, caplog, tmp_path) -> tuple[list[str], bytes, float]:
    tmp_path.mkdir()
    bus = EventBus()
    #: A UNIX socket, not loopback TCP: the suite's outbound-socket guard is
    #: about addresses, and a socket file under tmp_path reaches nothing else.
    uds = str(tmp_path / "brain.sock")
    config = uvicorn.Config(_app(bus), uds=uds, log_config=None,
                            access_log=False, timeout_graceful_shutdown=DRAIN_S)
    sock = config.bind_socket()
    server = make_server(config, bus)
    with caplog.at_level(logging.INFO):
        serving = asyncio.create_task(server.serve(sockets=[sock]))
        for _ in range(200):
            if server.started:
                break
            await asyncio.sleep(0.01)
        reader, writer = await asyncio.open_unix_connection(uds)
        writer.write(b"GET /api/events HTTP/1.1\r\nHost: brain\r\n\r\n")
        await writer.drain()
        got = b""
        while b"event: hello" not in got:
            got += await asyncio.wait_for(reader.read(4096), 2.0)
        assert bus.subscribers == 1, "the stream is open at the stop"
        began = time.monotonic()
        server.should_exit = True
        await asyncio.wait_for(serving, 10.0)
        took = time.monotonic() - began
        rest = await asyncio.wait_for(reader.read(), 2.0)
        writer.close()
    errors = [f"{r.name}: {r.getMessage()}" for r in caplog.records
              if r.levelno >= logging.ERROR]
    return errors, got + rest, took


@pytest.mark.asyncio
async def test_a_restart_with_a_stream_open_closes_it_without_the_cancel_line(
        caplog, tmp_path):
    """RED BEFORE 390: `draining_server` and `close_streams` did not exist.

    THE CONTROL ARM FIRST: plain uvicorn, as the brain served before 390, so
    the harness is seen to write the two lines before the fix is seen to stop
    them."""
    errors, _body, took = await _serve_and_stop(
        lambda config, bus: uvicorn.Server(config), caplog, tmp_path / "a")
    assert any("Cancel 1 running task(s), timeout graceful shutdown exceeded" in e
               for e in errors), errors
    assert any("Exception in ASGI application" in e for e in errors), errors
    assert took >= DRAIN_S
    caplog.clear()

    from brain.app import draining_server

    async def before_drain(bus: EventBus) -> None:
        bus.close_streams()

    errors, body, took = await _serve_and_stop(
        lambda config, bus: draining_server(
            uvicorn, config, before_drain=lambda: before_drain(bus)),
        caplog, tmp_path / "b")
    assert errors == []
    assert took < DRAIN_S, "closed inside the drain, not at its timeout"
    #: The response ENDED: chunked encoding's last chunk reached the client.
    assert body.endswith(b"0\r\n\r\n"), body[-40:]


@pytest.mark.asyncio
async def test_the_brain_ends_its_streams_and_its_relay_before_the_drain():
    """`Brain.before_drain`, on a bare brain: the bus is closed (a late
    subscriber ends at once) and the relay is stopped."""
    from brain.app import Brain, Config

    class _Relay:
        stopped = 0

        async def stop(self) -> None:
            self.stopped += 1

    brain = Brain(Config())
    brain.events = EventBus()
    brain.gaze_relay = relay = _Relay()
    early = brain.events.subscribe()
    await brain.before_drain()
    assert early.closed and brain.events.streams_closed == 1
    assert relay.stopped == 1
    late = brain.events.subscribe()
    assert late.closed, "a stream that subscribes during the drain ends at once"
    assert await asyncio.wait_for(late.get(30.0), 1.0) == []
