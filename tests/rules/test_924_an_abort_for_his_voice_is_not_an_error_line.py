"""Brief 924 (2): an ambient call aborted for a newer exchange is not an error line.

Live 2026-12-09 23:11:37Z: "Task exception was never retrieved ... coro=
<ModelGateway._post_now()> exception=AmbientAborted('tier b: exchange_appraisal
is ambient (priority 1) and was aborted_for_voice (a newer exchange) ...')".
A newer exchange stops the appraisal in flight (`ExchangeAppraiser._stop`): it
aborts the call AND cancels the appraisal's task. The cancel reaches
`ModelGateway._post_yielding` in its `asyncio.wait` on the attempt's own task
(the `_post_now` future), which it then left unread while that task finished
with the abort's `AmbientAborted`; asyncio reported it at the task's death.

The real gateway over `httpx.MockTransport`, the real appraiser, a fresh store.
No sleep, no date literal: the engine's requests are held on events.
"""

from __future__ import annotations

import asyncio
import contextlib
import gc
import json
import logging

import httpx
import pytest
from brain.gateway import ModelGateway
from brain.gateway.types import GatewayConfig, TierConfig
from brain.mind_loop.exchange_appraisal import ExchangeAppraiser

pytestmark = pytest.mark.asyncio


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-924.db") as handle:
        yield handle


class _Engine:
    """Tier B: every request is held on its own event until released."""

    def __init__(self) -> None:
        self.seen = 0
        self.gates: list[asyncio.Event] = []

    async def handler(self, request: httpx.Request) -> httpx.Response:
        self.seen += 1
        gate = asyncio.Event()
        self.gates.append(gate)
        await gate.wait()
        return httpx.Response(200, json={
            "id": "chatcmpl-924", "choices": [{"message": {"content": json.dumps({})},
                                               "finish_reason": "stop"}]})


async def _until(predicate) -> None:
    for _ in range(4000):
        if predicate():
            return
        await asyncio.sleep(0)
    raise AssertionError("not reached")


def _exchange(appraiser: ExchangeAppraiser, run_id: str) -> bool:
    return appraiser.exchange(heard="where did I put my keys", said="By the mug.",
                              who="Ryan", run_id=run_id, session_id="reachy", final=True)


async def test_a_newer_exchange_aborting_the_appraisal_logs_no_never_retrieved_error(
        store, caplog):
    loop = asyncio.get_running_loop()
    reported: list[dict] = []
    before = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, ctx: reported.append(ctx))
    engine = _Engine()
    tier = TierConfig(base_url="http://tier.test/v1", served_model_name="m")
    try:
        with caplog.at_level(logging.INFO):
            async with ModelGateway(GatewayConfig(a=tier, b=tier),
                                    transport=httpx.MockTransport(engine.handler)) as gw:
                appraiser = ExchangeAppraiser(store, gw, hold=lambda: None)
                assert _exchange(appraiser, "r1")
                await _until(lambda: engine.seen == 1)
                first = appraiser.task
                #: The newer exchange: the call in flight is aborted, its task
                #: cancelled, and a new appraisal covers both.
                assert _exchange(appraiser, "r2")
                assert appraiser.counters["superseded"] == 1
                with contextlib.suppress(asyncio.CancelledError):
                    await first
                await _until(lambda: engine.seen == 2)
                second = appraiser.task
                second.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await second
                for gate in engine.gates:
                    gate.set()
                for _ in range(50):
                    await asyncio.sleep(0)
            del first, second, appraiser
            for _ in range(3):
                gc.collect()
                await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(before)
    never = [ctx for ctx in reported if "never retrieved" in str(ctx.get("message", ""))]
    assert never == [], f"an abort for a newer exchange was an error line: {never}"
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR
              and "AmbientAborted" in (r.getMessage() + str(r.exc_info))]
    assert errors == []
