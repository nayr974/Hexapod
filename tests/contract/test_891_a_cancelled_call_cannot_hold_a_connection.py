"""BRIEF 891: a cancelled call cannot hold one of the tier's connections.

12-06 02:42-03:29Z every Tier B consumer failed with `httpx.PoolTimeout` at
3 s for 47 minutes while the engine sat idle, in the run of agenda submits
his turns cancelled. The mechanism, reproduced here against a real HTTP
server on loopback with the production client (`ModelGateway._pool`'s
`httpx.AsyncClient`, its `Limits` and its pool timeout): a request task that
is cancelled TWICE, the second cancel landing while httpcore is still closing
the response after the first, leaves its connection `ACTIVE` in the pool with
no request on it, for ever. A voice turn does exactly that: the abort cancels
the request (`abort_ambient`), and the consumer's own cancellation reaches the
same request a loop tick later. Eight of those and the pool is gone.

1. N in-flight Tier B one-shot calls cancelled as a voice turn cancels them
   (the abort, and the consumer's cancel on each of the next few ticks),
   then one more call: it gets a connection;
2. the same for Tier A's client, which is the same `Pool`;
3. a streamed call cancelled mid-body releases its connection;
4. the pool's counts (`pool_health`: slots, connections in use and idle,
   waiters) read zero in use once every call has ended;
5. a connection left `ACTIVE` with no request on it, by whatever path, is
   closed before the next call takes a slot, and counted (`reaped`).

The test orders by events the stub sets (every request arrived, the first
chunk read) and by loop ticks (`call_soon`), never by a sleep.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any

import pytest
import pytest_asyncio
from brain.gateway import (
    CompletionRequest,
    GatewayConfig,
    InMemoryLedger,
    ModelGateway,
    TierConfig,
    TurnRequest,
    deferrable,
)
from brain.gateway.pool import POOL_MAX_CONNECTIONS

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

#: A guard against a hang, never an ordering: every wait below is on an event.
GUARD_S = 60.0

#: The last message that makes the stub hold its answer (a one-shot call's
#: whole response, a stream's body after its first chunk) until the client
#: goes away.
HOLD = "hold"


class _Stub:
    """An OpenAI-shaped chat endpoint on loopback, in the test's own loop."""

    def __init__(self) -> None:
        self.held = 0
        self.want = 0
        self.all_held = asyncio.Event()
        self.server: asyncio.base_events.Server | None = None
        self.port = 0
        self.writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = int(self.server.sockets[0].getsockname()[1])

    async def stop(self) -> None:
        assert self.server is not None
        self.server.close()
        for writer in list(self.writers):
            writer.close()
        await self.server.wait_closed()

    def expect(self, n: int) -> None:
        self.held, self.want = 0, n
        self.all_held.clear()

    async def _serve(self, reader: asyncio.StreamReader,
                     writer: asyncio.StreamWriter) -> None:
        self.writers.add(writer)
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                length = 0
                for line in head.split(b"\r\n"):
                    if line.lower().startswith(b"content-length:"):
                        length = int(line.split(b":", 1)[1])
                body = json.loads(await reader.readexactly(length)) if length else {}
                hold = body.get("messages", [{}])[-1].get("content") == HOLD
                if body.get("stream"):
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                                 b"Transfer-Encoding: chunked\r\n\r\n")
                    self._chunk(writer, _sse("Hi"))
                    await writer.drain()
                    if hold and not await self._held(reader):
                        return
                    self._chunk(writer, _sse(" there.") + b"data: [DONE]\n\n")
                    writer.write(b"0\r\n\r\n")
                else:
                    if hold and not await self._held(reader):
                        return
                    out = json.dumps({"id": "chatcmpl-891", "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": "ok"},
                         "finish_reason": "stop"}]}).encode()
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                                 b"Content-Length: %d\r\n\r\n%s" % (len(out), out))
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.writers.discard(writer)
            writer.close()

    async def _held(self, reader: asyncio.StreamReader) -> bool:
        """Count the hold, then wait for the client to go away (EOF)."""
        self.held += 1
        if self.held >= self.want:
            self.all_held.set()
        with contextlib.suppress(ConnectionError):
            await reader.read()
        return False

    @staticmethod
    def _chunk(writer: asyncio.StreamWriter, data: bytes) -> None:
        writer.write(b"%x\r\n%s\r\n" % (len(data), data))


def _sse(text: str) -> bytes:
    return ("data: " + json.dumps({"id": "chatcmpl-891", "choices": [
        {"index": 0, "delta": {"content": text}}]}) + "\n\n").encode()


@pytest_asyncio.fixture
async def stub() -> Any:
    srv = _Stub()
    await srv.start()
    try:
        yield srv
    finally:
        await srv.stop()


def _gateway(stub: _Stub) -> ModelGateway:
    url = f"http://127.0.0.1:{stub.port}"
    return ModelGateway(GatewayConfig(
        a=TierConfig(base_url=url, served_model_name="tier-a", connect_timeout_s=2.0),
        b=TierConfig(base_url=url, served_model_name="tier-b", connect_timeout_s=2.0),
    ), ledger=InMemoryLedger())


def _completion(tier: str, text: str, consumer: str) -> CompletionRequest:
    return CompletionRequest(tier=tier, priority=1, deadline_s=30.0,
                             messages=[{"role": "user", "content": text}],
                             max_tokens=8, tags={"consumer": consumer,
                                                 "session": "bench-891"})


def _stream(tier: str, text: str, consumer: str) -> TurnRequest:
    return TurnRequest(tier=tier, priority=1, deadline_s=None,
                       messages=[{"role": "user", "content": text}], max_tokens=8,
                       tags={"consumer": consumer, "session": "bench-891"})


def _voice_turn_cancels(gw: ModelGateway, tier: str, tasks: list[asyncio.Task[Any]],
                        *, ticks: int) -> None:
    """What his turn does to the robot's calls in flight: the aborts (the
    reply's `abort_deferrable`, which is what reaches a Tier B call, and the
    admission's `abort_ambient`, which reaches a Tier A one), and the consumer's own task cancelled
    (the submit his turn took) `ticks` loop iterations later. Which tick it
    lands on in the brain is the scheduler's; the leak needs one in httpcore's
    close, so the tests walk the first few."""
    gw.abort_deferrable(reason="a reply is coming")
    gw.abort_ambient(tier=tier, reason="speech onset")
    loop = asyncio.get_running_loop()

    def later(left: int, task: asyncio.Task[Any]) -> None:
        if left <= 0:
            task.cancel()
        else:
            loop.call_soon(later, left - 1, task)

    for task in tasks:
        later(ticks, task)


async def _deferrable(work: Any) -> Any:
    """The consumer's task: deferrable work (the mull, a pass, the agenda),
    so the reply's abort reaches its Tier B call."""
    with deferrable.deferrable("bench-891"):
        return await work


async def _ended(tasks: list[asyncio.Task[Any]]) -> None:
    await asyncio.gather(*tasks, return_exceptions=True)


async def _one_more_call_gets_a_connection(gw: ModelGateway, tier: str) -> None:
    """Fails as `PoolTimeout` (a `DeadlineExceeded` or `TierUnavailable`) at
    the pool's own 3 s bound when every connection is held."""
    reply = await gw.complete(_completion(tier, "again", "next"))
    assert reply.text == "ok"


def _no_connection_in_use(gw: ModelGateway, tier: str) -> None:
    health = gw.pool_health(tier)
    assert health["in_use"] == 0, health
    assert health["conn_in_use"] == 0, health
    assert health["waiting"] == 0, health


# ---------------------------------- 1 and 2: one-shot calls, both tiers


@pytest.mark.parametrize("tier", ["b", "a"])
@pytest.mark.parametrize("ticks", range(8))
async def test_one_shot_calls_cancelled_by_a_voice_turn_leave_a_connection(
        stub, tier, ticks):
    gw = _gateway(stub)
    try:
        async with asyncio.timeout(GUARD_S):
            stub.expect(POOL_MAX_CONNECTIONS)
            tasks = [asyncio.ensure_future(_deferrable(
                gw.complete(_completion(tier, HOLD, "exchange_appraisal"))))
                for _ in range(POOL_MAX_CONNECTIONS)]
            await stub.all_held.wait()
            _voice_turn_cancels(gw, tier, tasks, ticks=ticks)
            await _ended(tasks)
            await _one_more_call_gets_a_connection(gw, tier)
            _no_connection_in_use(gw, tier)
    finally:
        await gw.aclose()


# ------------------------------------- 3: a stream cancelled mid-body


@pytest.mark.parametrize("tier", ["b", "a"])
@pytest.mark.parametrize("ticks", range(8))
async def test_a_stream_cancelled_mid_body_releases_its_connection(stub, tier, ticks):
    gw = _gateway(stub)
    try:
        async with asyncio.timeout(GUARD_S):
            stub.expect(POOL_MAX_CONNECTIONS)
            first: list[asyncio.Event] = []

            async def read(seen: asyncio.Event) -> None:
                async for _delta in gw.stream_turn(_stream(tier, HOLD, "warm")):
                    seen.set()

            tasks = []
            for _ in range(POOL_MAX_CONNECTIONS):
                seen = asyncio.Event()
                first.append(seen)
                tasks.append(asyncio.ensure_future(read(seen)))
            await stub.all_held.wait()
            for seen in first:
                await seen.wait()
            _voice_turn_cancels(gw, tier, tasks, ticks=ticks)
            await _ended(tasks)
            await _one_more_call_gets_a_connection(gw, tier)
            _no_connection_in_use(gw, tier)
    finally:
        await gw.aclose()


# ------------------------------------------------------ 4: the counts


async def test_the_pool_counts_read_zero_in_use_after_all_calls_end(stub):
    from brain.row_keys import HEALTH_GATEWAY_POOL_KEYS

    gw = _gateway(stub)
    try:
        async with asyncio.timeout(GUARD_S):
            assert set(gw.pool_health("b")) == HEALTH_GATEWAY_POOL_KEYS
            stub.expect(3)
            tasks = [asyncio.ensure_future(_deferrable(gw.complete(_completion("b", HOLD, "pass"))))
                     for _ in range(3)]
            await stub.all_held.wait()
            held = gw.pool_health("b")
            assert held["in_use"] == 3 and held["conn_in_use"] == 3, held
            assert set(held) == HEALTH_GATEWAY_POOL_KEYS
            _voice_turn_cancels(gw, "b", tasks, ticks=1)
            await _ended(tasks)
            await gw.complete(_completion("b", "again", "next"))
            after = gw.pool_health("b")
            assert after["in_use"] == 0 and after["conn_in_use"] == 0, after
            assert after["waiting"] == 0 and after["conn_idle"] >= 1, after
    finally:
        await gw.aclose()


# ------------------------------------- 5: an orphan by any other path


async def test_a_connection_no_request_holds_is_reaped_before_the_next_call(stub):
    """The leak made bare on the gateway's own client: requests cancelled
    twice, the second cancel one tick after the first, inside httpcore's
    close. The gateway's next call closes those connections and goes out."""
    gw = _gateway(stub)
    try:
        async with asyncio.timeout(GUARD_S):
            client = gw.client("b")
            url = f"http://127.0.0.1:{stub.port}/v1/chat/completions"
            body = {"messages": [{"role": "user", "content": HOLD}]}
            stub.expect(POOL_MAX_CONNECTIONS)
            tasks = [asyncio.ensure_future(client.post(url, json=body))
                     for _ in range(POOL_MAX_CONNECTIONS)]
            await stub.all_held.wait()
            loop = asyncio.get_running_loop()
            for task in tasks:
                task.cancel()
                loop.call_soon(task.cancel)
            await _ended(tasks)
            leaked = gw.pool_health("b")
            assert leaked["conn_in_use"] == POOL_MAX_CONNECTIONS, leaked
            assert leaked["in_use"] == 0, leaked
            await _one_more_call_gets_a_connection(gw, "b")
            after = gw.pool_health("b")
            assert after["reaped"] == POOL_MAX_CONNECTIONS, after
            assert after["conn_in_use"] == 0, after
    finally:
        await gw.aclose()
