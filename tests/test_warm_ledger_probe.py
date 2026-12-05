"""TASK 46 ITEM 3, the missing half: the warm's probe on the LEDGER row.

WHAT ORDERED THIS FILE. The periodic warm shipped with its probe working --
`/health.prefix_warm_periodic.last` read `{"ok": true, "ms": 1122,
"prompt_tokens": 16163, "cached_tokens": 15200, "uncached": 963,
"uncached_clean": true}` at 01:28:57Z on 2026-09-19 -- and the ledger row for
that same warm carried seventeen keys, none of them the probe's. `/health`
keeps a single `last`, so thirty-five warms in a night leave ONE readable
number and "what did `uncached` do over the night", the question that sets the
120 s interval, stays a reconstruction. `row_keys.py` had declared
`WARM_PERIODIC`, `WARM_CACHE_QUERIES`, `WARM_CACHE_HITS`, `WARM_UNCACHED` and
`WARM_UNCACHED_CLEAN` for exactly this and nothing wrote them to the series.

THESE TESTS READ THE ROW BACK OUT OF A REAL STORE. Not the dict `warm_prefix`
returns, not the ledger sink's `write` argument, not `/health`: a `Store` on
disk, `store_ledger_sink`, and `store.query("ledger", ...)` with
`json.loads`. CLAUDE.md, the rule this whole part exists for -- "a reader
whose key has no writer is a test failure, not a null" -- is only enforced by
an assertion that travels the writer's whole path, and the five constants sat
declared and unwritten for a day because every test asserted on the return
value of the function that was about to throw them away.

NOTHING HERE IS STUBBED THAT CAN BE REAL. The gateway is the real
`ModelGateway` over an `httpx.MockTransport`; the ledger sink is the real
`store_ledger_sink` over a real `Store`; the `/metrics` scrape is the real
`context.align.prefix_cache_totals` parsing a real vLLM metrics page over a
stubbed `httpx.Client`; the periodic loop is the real `PeriodicWarm` with
`counters=None`, i.e. the production reader, not its test injection.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

import httpx
import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context.warm_loop import PeriodicWarm
from brain.gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
from brain.gateway_voice.ingest import INGEST
from brain.row_keys import (
    WARM_CACHE_HITS,
    WARM_CACHE_QUERIES,
    WARM_PERIODIC,
    WARM_UNCACHED,
    WARM_UNCACHED_CLEAN,
)
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]

#: The live warm of 2026-09-19T01:28:57Z, so a row in a failure message is
#: recognisable as the one that ordered the part.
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
    """The two counters as vLLM publishes them, beside the per-device gauges
    a `startswith` match would swallow."""
    return "\n".join([
        "# TYPE vllm:prefix_cache_queries_total counter",
        "vllm:gpu_prefix_cache_queries_total 999999.0",
        "vllm:gpu_prefix_cache_hits_total 888888.0",
        f"vllm:prefix_cache_queries_total {queries}",
        f"vllm:prefix_cache_hits_total {hits}",
        "vllm:num_requests_running 0.0",
        "",
    ])


class Metrics:
    """A stub `httpx.Client` serving one `/metrics` page per scrape.

    The real `prefix_cache_totals` does the parsing, so the exact-name match
    and the "absent, never zero" rule are exercised rather than faked.
    """

    pages: list[str] = []
    calls = 0
    urls: list[str] = []

    def __init__(self, *a: Any, **kw: Any) -> None:
        pass

    def __enter__(self) -> Metrics:
        return self

    def __exit__(self, *a: Any) -> bool:
        return False

    def get(self, url: str) -> Any:
        Metrics.calls += 1
        Metrics.urls.append(url)
        page = Metrics.pages.pop(0) if Metrics.pages else ""

        class Response:
            text = page

            def raise_for_status(self) -> None:
                return None

        return Response()


@pytest.fixture
def metrics(monkeypatch: pytest.MonkeyPatch) -> type[Metrics]:
    """The scrape, armed with the pair of readings a warm will take."""
    Metrics.pages = []
    Metrics.calls = 0
    Metrics.urls = []
    monkeypatch.setattr(httpx, "Client", Metrics)
    return Metrics


def arm(before: tuple[float, float], after: tuple[float, float]) -> None:
    """The two readings the probe takes around one call."""
    Metrics.pages = [metrics_page(*before), metrics_page(*after)]


@pytest.fixture(autouse=True)
def clean_ingest() -> Any:
    INGEST.clear()
    yield
    INGEST.clear()


def handler(request: httpx.Request) -> httpx.Response:
    assert request.url.path == "/v1/chat/completions", request.url
    return httpx.Response(
        200, headers={"content-type": "text/event-stream"}, content=SSE.encode()
    )


def brain_with_store(tmp_path: pathlib.Path) -> tuple[Brain, Store, ModelGateway]:
    """A real Brain, a real gateway over a mock transport, a real store."""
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
    """Every `consumer=warm` gateway row in the store, oldest first.

    THE READ-BACK. `store.query` against the file on disk and `json.loads` of
    the column the sink wrote -- the path a person answering "what did
    `uncached` do over the night" would take, and the only one that can fail
    when a key has no writer.
    """
    from brain.store.read_ahead import drain_store_writer_now

    #: BRIEF 798b (3): the gateway's rows are made on the store's writer.
    drain_store_writer_now()
    out = []
    for row in store.query("ledger", {"source": "model_gateway"}, order="id asc"):
        payload = json.loads(row["json"])
        if (payload.get("tags") or {}).get("consumer") == "warm":
            out.append(payload)
    return out


# =====================================================================
# 1. a periodic warm's ledger row carries all five fields
# =====================================================================


@pytest.mark.asyncio
async def test_a_periodic_warm_writes_the_five_probe_fields_to_the_ledger(
    tmp_path: pathlib.Path, metrics: type[Metrics]
) -> None:
    """Read back out of the store, not off the writer's return value.

    The negative is in the same function and it is the one that ordered this
    file: the row is asserted key by key against the constants, so a build
    that writes them only to `/health` fails here, which is what the shipped
    build did for a day.
    """
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        arm((1_000.0, 500.0), (1_000.0 + PROMPT_TOKENS, 500.0 + PROMPT_TOKENS - UNCACHED))
        INGEST.open("robot", "s1").note(640)
        loop = PeriodicWarm(brain, period_s=120.0, counters=None)
        # the guards are satisfied: ready, a mic, no run, and never warmed
        brain.ready = True
        brain._warm_last_at = None
        loop._started_at = -10_000.0
        assert loop.hold() is None, loop.hold()

        returned = await loop.tick()
        assert returned is not None and returned["ok"] is True
    finally:
        await gateway.aclose()

    rows = warm_rows(store)
    assert len(rows) == 1, "one synthetic turn, one ledger row"
    row = rows[0]

    # the five that had no writer
    assert row[WARM_PERIODIC] is True
    assert row[WARM_CACHE_QUERIES] == PROMPT_TOKENS
    assert row[WARM_CACHE_HITS] == PROMPT_TOKENS - UNCACHED
    assert row[WARM_UNCACHED] == UNCACHED
    assert row[WARM_UNCACHED_CLEAN] is True
    # beside, not instead of, the columns the row has always carried
    assert row["prompt_tokens"] == PROMPT_TOKENS
    assert row["cached_tokens"] == CACHED_TOKENS
    assert row["method"] == "stream_turn" and row["tier"] == "a"
    #: BRIEF 665: the loop's warm is on his turn's path for the speech hold.
    assert row["tags"] == {"consumer": "warm", "hold_exempt": "turn_path"}
    assert row["system_sha"]

    # the probe read the engine's own page, twice, around the one call
    assert metrics.calls == 2
    assert metrics.urls == [TIER_A + "/metrics"] * 2
    # and `/health` shows the SAME reading, not a second one
    assert brain.health()["prefix_warm"][WARM_UNCACHED] == UNCACHED
    assert loop.snapshot()["last"][WARM_UNCACHED] == UNCACHED


# =====================================================================
# 2. a non-periodic warm is distinguishable, and carries the probe too
# =====================================================================


@pytest.mark.asyncio
async def test_a_startup_warm_says_periodic_false_and_still_carries_the_probe(
    tmp_path: pathlib.Path, metrics: type[Metrics]
) -> None:
    """The eviction question is about all warms, not only the timed ones.

    `WARM_PERIODIC` is a BOOLEAN on every warm row and not a key that is
    sometimes absent: on the ledger an absent key cannot be told from a build
    that never wrote it, which is the fault this part closes. So the
    assertion is `is False`, not `not in`.
    """
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        arm((10.0, 5.0), (10.0 + PROMPT_TOKENS, 5.0 + PROMPT_TOKENS - UNCACHED))
        result = await brain.warm_prefix()          # the startup / fold path
        assert result["ok"] is True
    finally:
        await gateway.aclose()

    row = warm_rows(store)[0]
    assert row[WARM_PERIODIC] is False, "a warm nobody timed"
    assert row[WARM_CACHE_QUERIES] == PROMPT_TOKENS
    assert row[WARM_UNCACHED] == UNCACHED
    assert row[WARM_UNCACHED_CLEAN] is True


@pytest.mark.asyncio
async def test_the_two_kinds_are_separable_in_one_query(
    tmp_path: pathlib.Path, metrics: type[Metrics]
) -> None:
    """The point of the flag: select the timed warms from the series.

    Both kinds in one store, then the selection a person would actually make.
    A flag that only ever takes one value separates nothing, so both values
    are present before the query is run.
    """
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        arm((0.0, 0.0), (float(PROMPT_TOKENS), float(PROMPT_TOKENS - UNCACHED)))
        await brain.warm_prefix()

        arm((100_000.0, 50_000.0),
            (100_000.0 + PROMPT_TOKENS, 50_000.0 + PROMPT_TOKENS - 4_000))
        INGEST.open("robot", "s1").note(640)
        loop = PeriodicWarm(brain, period_s=120.0, counters=None)
        brain.ready = True
        brain._warm_last_at = None
        loop._started_at = -10_000.0
        await loop.tick()
    finally:
        await gateway.aclose()

    rows = warm_rows(store)
    assert len(rows) == 2
    timed = [r for r in rows if r[WARM_PERIODIC]]
    untimed = [r for r in rows if not r[WARM_PERIODIC]]
    assert len(timed) == len(untimed) == 1
    assert untimed[0][WARM_UNCACHED] == UNCACHED
    assert timed[0][WARM_UNCACHED] == 4_000
    # the series is what was missing: two warms, two readable `uncached`
    assert [r[WARM_UNCACHED] for r in rows] == [UNCACHED, 4_000]


# =====================================================================
# 3. the two readings the probe refuses to invent
# =====================================================================


@pytest.mark.asyncio
async def test_a_shared_window_is_flagged_and_a_dead_scrape_is_absent_on_the_row(
    tmp_path: pathlib.Path, metrics: type[Metrics]
) -> None:
    """`uncached_clean: false`, and no `uncached` key at all.

    Both negatives read back off the stored row. The dirty case is the normal
    one on this engine -- `appraiser` alone ran 156 calls in a day against a
    different prefix -- and the absent case is the rule a zero would break:
    a zero is a reading, a failed scrape is not.
    """
    brain, store, gateway = brain_with_store(tmp_path)
    try:
        # another consumer's request landed inside the window
        arm((0.0, 0.0), (float(PROMPT_TOKENS + 4_000), 2_000.0))
        await brain.warm_prefix()

        # the engine did not answer either scrape
        Metrics.pages = ["", ""]
        await brain.warm_prefix()
    finally:
        await gateway.aclose()

    dirty, blind = warm_rows(store)
    assert dirty[WARM_UNCACHED] == PROMPT_TOKENS + 4_000 - 2_000
    assert dirty[WARM_UNCACHED_CLEAN] is False, "kept and flagged, never dropped"

    assert WARM_UNCACHED not in blind
    assert WARM_CACHE_QUERIES not in blind
    assert WARM_CACHE_HITS not in blind
    assert WARM_UNCACHED_CLEAN not in blind
    # the warm itself still happened and the row still says which kind it was
    assert blind["prompt_tokens"] == PROMPT_TOKENS
    assert blind[WARM_PERIODIC] is False


# =====================================================================
# 4. the hook itself
# =====================================================================


@pytest.mark.asyncio
async def test_an_extra_never_overwrites_a_column_and_a_broken_provider_is_harmless(
    tmp_path: pathlib.Path, metrics: type[Metrics]
) -> None:
    """The two ways a caller's hook could damage the row it rides on.

    `extra` is a guest: a key that collides with a declared column is dropped,
    and a provider that raises costs the row its extras and the call nothing.
    Both asserted against the stored row, and both with a positive beside them
    so neither passes against a hook that does nothing at all.
    """
    from brain.gateway import TurnRequest

    brain, store, gateway = brain_with_store(tmp_path)
    try:
        def greedy(row: Any) -> dict[str, Any]:
            return {"prompt_tokens": -1, "tier": "z", WARM_UNCACHED: 7}

        def angry(row: Any) -> dict[str, Any]:
            raise RuntimeError("the probe is broken")

        for extra in (greedy, angry):
            req = TurnRequest(tier="a", priority=1, deadline_s=30.0,
                              messages=[{"role": "user", "content": "hi"}],
                              max_tokens=8, tags={"consumer": "warm"},
                              ledger_extra=extra)
            async for _delta in gateway.stream_turn(req):
                pass
    finally:
        await gateway.aclose()

    guarded, broken = warm_rows(store)
    assert guarded["prompt_tokens"] == PROMPT_TOKENS, "the column, not the guest"
    assert guarded["tier"] == "a"
    assert guarded[WARM_UNCACHED] == 7, "and the guest that collides with nothing lands"

    assert WARM_UNCACHED not in broken
    assert broken["prompt_tokens"] == PROMPT_TOKENS, "the call is untouched"
