"""BRIEF 895: the two named holders that were plain blocking calls leave the loop.

885c's three-hour read (the 892 boot, 05:18:04Z to 08:18:04Z) named
`home_assistant.request` and `align._scrape_metrics` each twice among the
remaining holds, at about 200-500 ms each. Both are now awaited through
`asyncio.to_thread`, the route every other blocking call the loop reaches
already takes; nothing about WHEN they run or what they return changes.

* `HomeAssistantClient.request` sends on a worker thread, through a sync
  `httpx.Client` the thread opens; its errors, its 401/403/404/4xx mapping and
  its timeout are the same.
* The warm's AFTER reading of Tier A's `/metrics` (`row_provider`, resolved at
  ledger-row time inside the gateway's `stream_turn`) is taken by the
  provider's `prefetch` on a thread at that same moment -- after the call's
  last token, before its row -- and the row carries the same five fields.

Each path is checked two ways: 798's `on_the_loop` on the thread the blocking
call ran on, and a loop ticker beside a fake that sleeps 0.5 s in the blocking
call, whose largest gap must stay under a small bound. Red on 32a88e5f6.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import time
from typing import Any

import httpx
import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context.warm_loop import PeriodicWarm
from brain.gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
from brain.gateway_voice.ingest import INGEST
from brain.integrations import home_assistant as ha
from brain.row_keys import WARM_CACHE_QUERIES, WARM_PERIODIC, WARM_UNCACHED
from brain.store import Store
from brain.store.read_ahead import on_the_loop

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]

#: The fake's sleep inside the blocking call, and the largest loop gap allowed
#: beside it. The bound is far under the sleep and far over a tick's jitter.
SLOW_S = 0.5
HOLD_BOUND_S = 0.15
TICK_S = 0.005


async def ticked(work: Any) -> tuple[Any, list[float]]:
    """Await `work` with a loop ticker beside it; the ticker's gaps."""
    gaps: list[float] = []
    done = False

    async def ticker() -> None:
        last = time.monotonic()
        while not done:
            await asyncio.sleep(TICK_S)
            now = time.monotonic()
            gaps.append(now - last)
            last = now

    task = asyncio.create_task(ticker())
    await asyncio.sleep(0)
    try:
        return await work, gaps
    finally:
        done = True
        await task


def assert_loop_free(gaps: list[float]) -> None:
    assert len(gaps) >= int(SLOW_S / TICK_S / 4), f"the ticker barely ran: {len(gaps)} ticks"
    assert max(gaps) < HOLD_BOUND_S, f"the loop was held {max(gaps) * 1000:.0f} ms"


# ------------------------------------------------------------ Home Assistant


class SlowHA:
    """A Home Assistant whose answer blocks `delay_s` in the transport call."""

    def __init__(self, *, delay_s: float = 0.0, status: int = 200) -> None:
        self.delay_s = delay_s
        self.status = status
        self.on_loop: list[bool] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.on_loop.append(on_the_loop())
        if self.delay_s:
            time.sleep(self.delay_s)
        return httpx.Response(self.status, json={"message": "API running."})


@pytest.mark.asyncio
async def test_home_assistants_request_runs_off_the_loop() -> None:
    fake = SlowHA()
    client = ha.HomeAssistantClient("https://ha.invalid", "llat_t",
                                    transport=httpx.MockTransport(fake))
    try:
        response = await client.request("GET", "/api/")
        outcome = await client.probe()
    finally:
        await client.aclose()
    assert response.status_code == 200 and response.json() == {"message": "API running."}
    assert outcome.ok is True
    assert fake.on_loop == [False, False], f"on the loop: {fake.on_loop}"


@pytest.mark.asyncio
async def test_a_slow_home_assistant_answer_leaves_the_loop_free() -> None:
    fake = SlowHA(delay_s=SLOW_S)
    client = ha.HomeAssistantClient("https://ha.invalid", "llat_t",
                                    transport=httpx.MockTransport(fake))
    try:
        response, gaps = await ticked(client.request("GET", "/api/states"))
    finally:
        await client.aclose()
    assert response.status_code == 200
    assert_loop_free(gaps)


@pytest.mark.asyncio
async def test_home_assistants_errors_are_unchanged_off_the_loop() -> None:
    for status, words in ((401, "refused"), (403, "may not"), (404, "not found"),
                          (500, "HTTP 500")):
        client = ha.HomeAssistantClient("https://ha.invalid", "llat_t",
                                        transport=httpx.MockTransport(SlowHA(status=status)))
        try:
            with pytest.raises(ha.HomeAssistantError, match=words):
                await client.request("GET", "/api/states")
        finally:
            await client.aclose()

    def times_out(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = ha.HomeAssistantClient("https://ha.invalid", "llat_t",
                                    transport=httpx.MockTransport(times_out))
    try:
        with pytest.raises(httpx.TimeoutException):
            await client.request("GET", "/api/", timeout=0.1)
        outcome = await client.probe()
    finally:
        await client.aclose()
    assert outcome.ok is False and outcome.detail == "https://ha.invalid is unreachable"


# --------------------------------------------------------- the metrics scrape

PROMPT_TOKENS = 16_163
CACHED_TOKENS = 15_200
UNCACHED = 963
TIER_A = "http://tier-a.test"

SSE = (
    'data: {"choices":[{"index":0,"delta":{"content":"ok"}}]}\n'
    "\n"
    'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],'
    f'"usage":{{"prompt_tokens":{PROMPT_TOKENS},"completion_tokens":3,'
    f'"prompt_tokens_details":{{"cached_tokens":{CACHED_TOKENS}}}}}}}\n'
    "\n"
    "data: [DONE]\n"
    "\n"
)


def metrics_page(queries: float, hits: float) -> str:
    return (f"vllm:prefix_cache_queries_total {queries}\n"
            f"vllm:prefix_cache_hits_total {hits}\n")


class SlowMetrics:
    """A stub `httpx.Client` for `_scrape_metrics`: each GET blocks `SLOW_S`
    and notes whether it ran on the loop's thread."""

    pages: list[str] = []
    on_loop: list[bool] = []

    def __init__(self, *a: Any, **kw: Any) -> None:
        pass

    def __enter__(self) -> SlowMetrics:
        return self

    def __exit__(self, *a: Any) -> bool:
        return False

    def get(self, url: str) -> Any:
        SlowMetrics.on_loop.append(on_the_loop())
        time.sleep(SLOW_S)
        page = SlowMetrics.pages.pop(0) if SlowMetrics.pages else ""

        class Response:
            text = page

            def raise_for_status(self) -> None:
                return None

        return Response()


@pytest.fixture
def metrics(monkeypatch: pytest.MonkeyPatch) -> type[SlowMetrics]:
    SlowMetrics.pages = [metrics_page(1_000.0, 500.0),
                         metrics_page(1_000.0 + PROMPT_TOKENS,
                                      500.0 + PROMPT_TOKENS - UNCACHED)]
    SlowMetrics.on_loop = []
    monkeypatch.setattr(httpx, "Client", SlowMetrics)
    return SlowMetrics


@pytest.fixture(autouse=True)
def clean_ingest() -> Any:
    INGEST.clear()
    yield
    INGEST.clear()


def handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          content=SSE.encode())


def brain_with_store(tmp_path: pathlib.Path) -> tuple[Brain, Store, ModelGateway]:
    store = Store.open(tmp_path / "brain.db")
    gateway = ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url=TIER_A, served_model_name="tier-a"),
            b=TierConfig(base_url="http://tier-b.test", served_model_name="tier-b"),
        ),
        ledger=store_ledger_sink(store),
        transport=httpx.MockTransport(handler),
    )
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=TIER_A,
                         history=False))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = gateway
    brain.store = store
    return brain, store, gateway


def warm_rows(store: Store) -> list[dict[str, Any]]:
    from brain.store.read_ahead import drain_store_writer_now

    drain_store_writer_now()
    out = []
    for row in store.query("ledger", {"source": "model_gateway"}, order="id asc"):
        payload = json.loads(row["json"])
        if (payload.get("tags") or {}).get("consumer") == "warm":
            out.append(payload)
    return out


@pytest.mark.asyncio
async def test_the_periodic_warms_row_time_scrape_runs_off_the_loop_and_frees_it(
    tmp_path: pathlib.Path, metrics: type[SlowMetrics]
) -> None:
    """RED before 895: the AFTER scrape ran inside the gateway's row write, on
    the loop, and held it for the whole slow answer."""
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        INGEST.open("robot", "s1").note(640)
        loop = PeriodicWarm(brain, period_s=120.0, counters=None)
        brain.ready = True
        brain._warm_last_at = None
        loop._started_at = -10_000.0
        assert loop.hold() is None, loop.hold()
        returned, gaps = await ticked(loop.tick())
        assert returned is not None and returned["ok"] is True
    finally:
        await gateway.aclose()
    assert metrics.on_loop == [False, False], f"on the loop: {metrics.on_loop}"
    assert_loop_free(gaps)
    row = warm_rows(store)[0]
    assert row[WARM_PERIODIC] is True
    assert row[WARM_CACHE_QUERIES] == PROMPT_TOKENS
    assert row[WARM_UNCACHED] == UNCACHED


@pytest.mark.asyncio
async def test_the_startup_warms_row_time_scrape_runs_off_the_loop_and_frees_it(
    tmp_path: pathlib.Path, metrics: type[SlowMetrics]
) -> None:
    """The same through `warm_prefix`'s own provider, wrapped in `_with_shape`."""
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        result, gaps = await ticked(brain.warm_prefix())
        assert result["ok"] is True
    finally:
        await gateway.aclose()
    assert metrics.on_loop == [False, False], f"on the loop: {metrics.on_loop}"
    assert_loop_free(gaps)
    row = warm_rows(store)[0]
    assert row[WARM_PERIODIC] is False
    assert row[WARM_CACHE_QUERIES] == PROMPT_TOKENS
    assert row[WARM_UNCACHED] == UNCACHED
