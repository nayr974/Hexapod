"""The 2026-12-03 pool fault: a full Tier A pool never starves his turn, and
never silences the robot's own calls.

22:21:48Z-23:43Z on gx10-1 the brain sent no Tier A chat request for 80
minutes: all eight connections of the tier's `httpx` pool were held by streams
nothing read, and a turn's wait for one was bounded only by its deadline,
which a turn does not have. 29 runs ended on "no provider event in 120 s",
nine of them his voice turns.

1. with eight of the robot's streams leaked, his turn's POST leaves within
   the bound and its first token comes back (the oldest robot stream is
   closed for it, and its holder reads `PoolPreempted`);
2. with eight of HIS streams leaked, his turn still goes out, on a fresh
   client, and the old client is closed behind it;
3. one of the robot's own calls on a full pool fails within `POOL_ACQUIRE_S`
   as `PoolExhausted` (a `TierUnavailable`), with a loud line naming the
   in-use count -- a stream and a one-shot call alike;
4. `pool_health` carries the in-use and max counts, and in-use returns to 0.

The stand-in Tier A is a real HTTP server on loopback (uvicorn), so the
`httpx` pool's own limit is what is under test, not a mock's absence of one.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import threading
import time
from typing import Any

import pytest
import uvicorn
from brain.gateway import (
    CompletionRequest,
    GatewayConfig,
    InMemoryLedger,
    ModelGateway,
    TextDelta,
    TierConfig,
    TierUnavailable,
    TurnRequest,
)
from brain.gateway.errors import PoolExhausted, PoolPreempted
from brain.gateway.pool import (
    HIS_POOL_WAIT_S,
    HIS_TURN_TAG,
    POOL_ACQUIRE_S,
    POOL_MAX_CONNECTIONS,
)
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

#: A request whose last message says this is held open after one chunk, as a
#: leaked stream's connection is: the engine has answered, nobody reads on.
LEAK = "leak"
#: What every bound here is measured against: the bound itself plus slack for
#: a loaded test box, never the 120 s the fault took to show.
SLACK_S = 2.0


def _chunk(text: str) -> str:
    return "data: " + json.dumps(
        {"id": "chatcmpl-pool", "choices": [{"index": 0, "delta": {"content": text}}]}
    ) + "\n\n"


def _app() -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Any:
        body = await request.json()
        last = body["messages"][-1]["content"]
        if not body.get("stream"):
            return JSONResponse({"id": "chatcmpl-pool", "choices": [
                {"index": 0, "message": {"role": "assistant", "content": "ok"},
                 "finish_reason": "stop"}]})

        async def sse() -> Any:
            yield _chunk("Hi")
            if last == LEAK:
                for _ in range(600):
                    if await request.is_disconnected():
                        return
                    await asyncio.sleep(0.05)
            yield _chunk(" there.")
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse(), media_type="text/event-stream")

    return app


class _Server:
    def __init__(self) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = int(sock.getsockname()[1])
        self.server = uvicorn.Server(uvicorn.Config(
            _app(), host="127.0.0.1", port=self.port, log_level="error", lifespan="off"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + 15
        while not self.server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        if not self.server.started:  # pragma: no cover - the box is broken
            raise RuntimeError("stand-in Tier A did not start")

    def stop(self) -> None:
        self.server.should_exit = True
        self.server.force_exit = True
        self.thread.join(timeout=10)


@pytest.fixture(scope="module")
def server() -> Any:
    srv = _Server()
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()


def _gateway(server: _Server) -> ModelGateway:
    url = f"http://127.0.0.1:{server.port}"
    return ModelGateway(GatewayConfig(
        a=TierConfig(base_url=url, served_model_name="tier-a", connect_timeout_s=2.0),
        b=TierConfig(base_url=url, served_model_name="tier-b", connect_timeout_s=2.0),
    ), ledger=InMemoryLedger())


def _turn(text: str, *, his: bool, consumer: str = "turn", priority: int = 0) -> TurnRequest:
    tags = {"consumer": consumer, "session": "bench-pool"}
    if his:
        tags[HIS_TURN_TAG] = "1"
    return TurnRequest(tier="a", priority=priority, deadline_s=None,
                       messages=[{"role": "user", "content": text}], max_tokens=16,
                       tags=tags)


async def _leak(gw: ModelGateway, n: int, *, his: bool, consumer: str) -> list[Any]:
    """`n` streams opened and read to their first delta, then left: what an
    abandoned run's stream is."""
    leaked = []
    for _ in range(n):
        stream = gw.stream_turn(_turn(LEAK, his=his, consumer=consumer))
        first = await asyncio.wait_for(stream.__anext__(), 5)
        assert isinstance(first, TextDelta)
        leaked.append(stream)
    return leaked


async def _first_text(gw: ModelGateway, req: TurnRequest) -> tuple[str, Any]:
    stream = gw.stream_turn(req)
    first = await stream.__anext__()
    return first.text, stream


async def _close_all(streams: list[Any]) -> None:
    for stream in streams:
        try:
            await stream.aclose()
        except Exception:  # noqa: BLE001, S110 - a preempted stream may raise on close
            pass


# ------------------------------------- 1. robot streams leaked: preempted


async def test_his_turn_on_a_pool_of_leaked_robot_streams_gets_its_first_token(server):
    gw = _gateway(server)
    leaked = await _leak(gw, POOL_MAX_CONNECTIONS, his=False, consumer="warm")
    try:
        t0 = time.monotonic()
        text, stream = await asyncio.wait_for(
            _first_text(gw, _turn("hello", his=True)), HIS_POOL_WAIT_S + SLACK_S)
        assert text == "Hi"
        assert time.monotonic() - t0 < HIS_POOL_WAIT_S + SLACK_S
        rest = [d async for d in stream]
        assert any(getattr(d, "text", "") == " there." for d in rest)
        #: The oldest robot stream gave up its slot, and says so when read.
        with pytest.raises(PoolPreempted):
            async for _ in leaked[0]:
                pass
    finally:
        await _close_all(leaked)
        await gw.aclose()


# -------------------------------- 2. his own streams leaked: fresh client


async def test_his_turn_on_a_pool_of_his_own_leaked_streams_goes_out_on_a_fresh_client(
        server):
    gw = _gateway(server)
    leaked = await _leak(gw, POOL_MAX_CONNECTIONS, his=True, consumer="turn")
    old = gw.client("a")
    try:
        text, stream = await asyncio.wait_for(
            _first_text(gw, _turn("hello", his=True)), HIS_POOL_WAIT_S + SLACK_S)
        assert text == "Hi"
        await stream.aclose()
        assert gw.client("a") is not old
        for _ in range(100):
            if old.is_closed:
                break
            await asyncio.sleep(0.01)
        assert old.is_closed, "the old client is closed behind his turn"
    finally:
        await _close_all(leaked)
        await gw.aclose()


# -------------------------------- 3. the robot's own call: bounded, loud


@pytest.mark.parametrize("kind", ["stream", "complete"])
async def test_a_robot_call_on_a_full_pool_fails_loudly_within_the_bound(
        server, caplog, kind):
    gw = _gateway(server)
    leaked = await _leak(gw, POOL_MAX_CONNECTIONS, his=True, consumer="turn")
    caplog.set_level(logging.ERROR, logger="brain.gateway")
    try:
        t0 = time.monotonic()
        with pytest.raises(TierUnavailable) as caught:
            if kind == "stream":
                req = _turn("pass", his=False, consumer="inner_life", priority=2)
                await asyncio.wait_for(
                    _first_text(gw, req), POOL_ACQUIRE_S + SLACK_S)
            else:
                req = CompletionRequest(
                    tier="a", priority=1, deadline_s=None, max_tokens=8,
                    messages=[{"role": "user", "content": "x"}],
                    tags={"consumer": "appraiser"})
                await asyncio.wait_for(gw.complete(req), POOL_ACQUIRE_S + SLACK_S)
        assert isinstance(caught.value, PoolExhausted)
        assert caught.value.in_use == POOL_MAX_CONNECTIONS
        assert time.monotonic() - t0 < POOL_ACQUIRE_S + SLACK_S
        loud = [r.getMessage() for r in caplog.records if "pool exhausted" in r.getMessage()]
        assert loud and f"{POOL_MAX_CONNECTIONS} of {POOL_MAX_CONNECTIONS}" in loud[0], loud
    finally:
        await _close_all(leaked)
        await gw.aclose()


# --------------------------------------------- 4. the count, for /health


async def test_pool_health_counts_the_slots_held_and_returns_to_zero(server):
    gw = _gateway(server)
    try:
        def slots() -> dict[str, int]:
            health = gw.pool_health("a")
            return {"in_use": health["in_use"], "max": health["max"]}

        assert slots() == {"in_use": 0, "max": POOL_MAX_CONNECTIONS}
        leaked = await _leak(gw, 3, his=False, consumer="warm")
        assert slots() == {"in_use": 3, "max": POOL_MAX_CONNECTIONS}
        #: BRIEF 891: httpx's own count beside the slots.
        assert gw.pool_health("a")["conn_in_use"] == 3
        await _close_all(leaked)
        assert gw.pool_health("a")["in_use"] == 0
    finally:
        await gw.aclose()


async def test_health_carries_the_tier_a_pool(server):
    """`/health.gateway.pool`: the Tier A pool's in-use and max counts, nested
    under `gateway` (so no `HEALTH_WRITES` entry), its keys held equal to
    `row_keys.HEALTH_GATEWAY_POOL_KEYS`; None before the gateway is built."""
    from brain.app import Brain, Config
    from brain.row_keys import HEALTH_GATEWAY_POOL_KEYS

    brain = Brain(Config())
    assert brain.health()["gateway"]["pool"] is None
    brain.gateway = _gateway(server)
    try:
        leaked = await _leak(brain.gateway, 2, his=False, consumer="warm")
        pool = brain.health()["gateway"]["pool"]
        assert set(pool) == HEALTH_GATEWAY_POOL_KEYS
        assert (pool["in_use"], pool["max"]) == (2, POOL_MAX_CONNECTIONS)
        #: BRIEF 891: Tier B's pool beside it, the same keys.
        assert set(brain.health()["gateway"]["pool_b"]) == HEALTH_GATEWAY_POOL_KEYS
        await _close_all(leaked)
        assert brain.health()["gateway"]["pool"]["in_use"] == 0
    finally:
        await brain.gateway.aclose()
