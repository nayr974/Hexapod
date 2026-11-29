"""TASK 46, THE TAIL ITEM: the periodic warm's prompt ends at the SEALED
BOUNDARY, and that is what makes its probe readable.

WHAT ORDERED THIS FILE (Part P, read 2026-09-19 on gx10-1). The warm rendered
a volatile tail of **291-318 tokens** and **0 of them were ever reused by a
turn**. Not an n=1 observation: the cache unit is **800** (the gcd of all 144
tier-A `cached_tokens` that day), the prefix and the history region are both
padded to 800, and the whole tail is **under half a block** -- so it begins on
the grid and can never join a hittable block. The one `system_sha`-matched
warm/turn pair cached exactly `14,400 + 3x800`, the system-message boundary,
with not one tail token carried. `## Self` was byte-identical across three
renders and STILL unreusable, because the room block above it changes length
(`Seen 1 s ago` -> `Seen 0 s ago`, `35 s ago` -> `43 s ago`) and moves its
offset: **prefix caching is positional.**

THE ~290 ms SAVED IS INCIDENTAL. THE PROBE IS THE POINT. `uncached` read a
flat ~310 on every warm, which cannot distinguish *the prefix is still
resident* from *a block was evicted and re-paid* -- the one question the 120 s
loop exists to answer. With the tail gone it reads `SEALED_TAIL_TOKENS` when
the prefix is whole and `SEALED_TAIL_TOKENS + 800k` when k blocks have gone.
`test_the_probe_can_finally_tell_resident_from_evicted` is that difference,
run both ways in one function.

**THE FLOOR IS 17, NOT 0, AND THESE TESTS ARE WRITTEN AGAINST 17.** This
template REFUSES a system-only message list: `POST /tokenize` and the chat
endpoint both answer `400 "No user query found in messages."`, measured twice
against the live engine on :18300. The engine double below answers that same
400 to a user-less body, so a build that tried to reach 0 fails here instead
of falling back in silence -- which is exactly how tonight's 2,096-token
calibration defect happened (`context/tokenizer.py:_calibrate`).

WHAT IS REAL HERE AND WHAT IS NOT. Real: the `Brain`, the `ContextAssembler`
over the repo's own `prompts/`, the `ModelGateway`, `store_ledger_sink` over a
`Store` on disk, `context.align.prefix_cache_totals` parsing a vLLM metrics
page, and the live blocks -- `room` and `self` are the **recorded text of
2026-09-18T18:38Z**, read from `bench/46/gx10-1/partP/r3.json`, the render the
Part P read measured. Not real: the engine, which is a double that renders
this template's wrapper token counts (measured below) and models an 800-block
prefix cache, because residency and eviction cannot be commanded on the live
one.

**EVERY ASSERTION READS THE ROW BACK OUT OF THE STORE** -- `store.query` off
the SQLite file and `json.loads` of the column -- never `warm_prefix`'s return
value and never `/health`. Five declared keys sat unwritten for a day because
the tests asserted on the writer's return value; that standard is not
repeated here.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

import httpx
import pytest
from brain.app import WARM_TEXT, Brain, Config
from brain.context import ContextAssembler
from brain.context.align import AlignedPrefix
from brain.context.assembly import (
    SEALED_TAIL_TOKENS,
    SEALED_TAIL_TOKENS_THINKING,
    sealed_tail_tokens,
)
from brain.context.warm_loop import PeriodicWarm
from brain.gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
from brain.gateway_voice.ingest import INGEST
from brain.row_keys import (
    SYSTEM_SHA,
    WARM_PERIODIC,
    WARM_SEALED_TAIL,
    WARM_TAIL_FALLBACK,
    WARM_UNCACHED,
    WARM_UNCACHED_CLEAN,
    system_sha,
)
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]
TIER_A = "http://tier-a.test"

# =====================================================================
# the template, as this engine renders it
# =====================================================================

#: The three pieces of the 17, from `return_token_strs` on :18300,
#: 2026-09-19, `qwen3.8-flash-next`, `enable_thinking: false`, n=1 each:
#:
#:   <|im_start|>system\n ... <|im_end|>\n                         5
#:   <|im_start|>user\n<|im_end|>\n                                5
#:   <|im_start|>assistant\n<think>\n\n</think>\n\n                7
#:
#: A two-token system body ("SYSTEMBODY") came back at 19 against a raw
#: count of 2: remainder **17**, and the system-only form answered 400.
SYSTEM_WRAPPER_TOKENS = 5
USER_WRAPPER_TOKENS = 5
GENERATION_PROMPT_TOKENS = 7

#: The engine's cache unit. `bench/46/gx10-1` Part P: the gcd of all 144
#: tier-A `cached_tokens` on 2026-09-18, and the step both the prefix
#: alignment and the history region are padded to.
BLOCK = 800

#: The live seal at 02:22Z on 2026-09-19 (`/health.prefix_warm.cached_tokens`
#: = 16,000 = 20 x 800), used verbatim so a number in a failure message is
#: recognisable as the box's own.
SEAL_BLOCKS = 20
SEAL_TOKENS = BLOCK * SEAL_BLOCKS


def test_the_seventeen_is_the_templates_own_arithmetic_and_not_a_guess() -> None:
    """The constant the implementation targets, decomposed.

    Written first and on purpose: an implementation aimed at 0 does not fail
    loudly on this engine, it hits `400 "No user query found in messages."`
    and falls back. The floor is a system message **plus an empty user
    message**, and it is 17.
    """
    assert (SYSTEM_WRAPPER_TOKENS + USER_WRAPPER_TOKENS
            + GENERATION_PROMPT_TOKENS) == SEALED_TAIL_TOKENS == 17
    assert sealed_tail_tokens(False) == SEALED_TAIL_TOKENS == 17
    # With thinking ON the generation prompt is `<|im_start|>assistant\n
    # <think>\n` -- 5, not 7 -- and the template's 38-token reasoning preamble
    # renders at the HEAD of the system message, inside the seal, where the
    # cache hits it. Measured the same way, same call, same day: remainder 53
    # over a 2-token system body = 38 + 5 + 5 + 5.
    assert sealed_tail_tokens(True) == SEALED_TAIL_TOKENS_THINKING == 15


# =====================================================================
# the engine double
# =====================================================================


def live_blocks() -> dict[str, str]:
    """The room and self blocks as they actually rendered on the night.

    `bench/46/gx10-1/partP/r3.json`, 2026-09-18T18:38:10Z -- the second of the
    three renders whose `## Self` was byte-identical and still uncacheable.
    """
    return json.loads((REPO / "bench/46/gx10-1/partP/r3.json").read_text())


class Live:
    """`assembly.LiveBlockSource`: the two blocks, from the recorded render."""

    def __init__(self, blocks: dict[str, str]) -> None:
        self.blocks = blocks

    def room(self, now: float) -> str:
        return self.blocks["room"]

    def self_block(self, now: float) -> str:
        return self.blocks["self"]


class Engine:
    """vLLM's chat endpoint at this template's shape, with an 800-block cache.

    `prompt_tokens` is RENDERED, not stipulated: every message pays its
    wrapper and its body, so a build that puts a tail back in the user message
    is counted for it. Bodies are counted by whitespace word, which is why the
    tail's excess here is a word count and not Part P's measured 291-318 --
    the test asserts the sealed excess is EXACTLY 17 and the full-tail excess
    is an order of magnitude more, which is the claim.

    `resident_blocks` is the state the live engine will not let a test set:
    how many leading 800-token blocks of the prefix are in the KV pool.
    """

    def __init__(self, *, resident_blocks: int = 0) -> None:
        self.resident_blocks = resident_blocks
        self.queries = 0.0
        self.hits = 0.0
        self.bodies: list[dict[str, Any]] = []
        self.refuse_empty_user = False

    def count(self, messages: list[dict[str, Any]]) -> int:
        total = GENERATION_PROMPT_TOKENS
        for message in messages:
            total += (SYSTEM_WRAPPER_TOKENS if message.get("role") == "system"
                      else USER_WRAPPER_TOKENS)
            total += len((message.get("content") or "").split())
        return total

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        self.bodies.append(body)
        messages = body.get("messages") or []
        user = [m for m in messages if m.get("role") == "user"]
        if not user or (self.refuse_empty_user and not (user[-1].get("content") or "")):
            # The measured refusal, verbatim. `refuse_empty_user` is the
            # hypothetical the implementation has to survive: an engine that
            # rejects the empty user turn as well.
            return httpx.Response(400, json={"error": {
                "message": "No user query found in messages.",
                "type": "BadRequestError", "param": None, "code": 400}})
        prompt = self.count(messages)
        cached = min(self.resident_blocks, prompt // BLOCK) * BLOCK
        self.queries += prompt
        self.hits += cached
        # The call itself fills what it prefilled.
        self.resident_blocks = max(self.resident_blocks, prompt // BLOCK)
        sse = (
            'data: {"choices":[{"index":0,"delta":{"content":"ok"}}]}\n\n'
            'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],'
            f'"usage":{{"prompt_tokens":{prompt},"completion_tokens":1,'
            f'"prompt_tokens_details":{{"cached_tokens":{cached}}}}}}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=sse.encode())

    def metrics_page(self) -> str:
        return "\n".join([
            "vllm:gpu_prefix_cache_queries_total 999999.0",
            f"vllm:prefix_cache_queries_total {self.queries}",
            f"vllm:prefix_cache_hits_total {self.hits}",
            "",
        ])


class MetricsClient:
    """A stub `httpx.Client` serving the engine's OWN counters at scrape time.

    Not a pre-armed pair of pages: the probe's window has to close around the
    call the engine actually served, or "resident" and "evicted" would be the
    test's assertion rather than the engine's reading.
    """

    engine: Engine | None = None
    calls = 0

    def __init__(self, *a: Any, **kw: Any) -> None:
        pass

    def __enter__(self) -> MetricsClient:
        return self

    def __exit__(self, *a: Any) -> bool:
        return False

    def get(self, url: str) -> Any:
        MetricsClient.calls += 1
        page = MetricsClient.engine.metrics_page() if MetricsClient.engine else ""

        class Response:
            text = page

            def raise_for_status(self) -> None:
                return None

        return Response()


@pytest.fixture(autouse=True)
def clean_ingest() -> Any:
    INGEST.clear()
    yield
    INGEST.clear()
    MetricsClient.engine = None


def brain_with_store(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
                     *, resident_blocks: int = 0
                     ) -> tuple[Brain, Store, ModelGateway, Engine]:
    """A real Brain and store; the engine double behind a real gateway.

    The prefix is an `AlignedPrefix` of exactly `SEAL_TOKENS` words, which is
    what `align()` produces in the process: a stable prefix padded to a whole
    multiple of the block. Without that the "seal" would not be on the grid
    and neither `cached_tokens` nor `uncached` would mean what they mean live.
    """
    engine = Engine(resident_blocks=resident_blocks)
    MetricsClient.engine = engine
    MetricsClient.calls = 0
    monkeypatch.setattr(httpx, "Client", MetricsClient)

    store = Store.open(tmp_path / "brain.db")
    gateway = ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url=TIER_A, served_model_name="tier-a"),
            b=TierConfig(base_url="http://tier-b.test", served_model_name="tier-b"),
        ),
        ledger=store_ledger_sink(store),
        transport=httpx.MockTransport(engine.handle),
    )
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=TIER_A,
                         history=False))
    brain.assembler = ContextAssembler(REPO / "prompts", live=Live(live_blocks()))
    seal_text = " ".join(f"w{i}" for i in range(SEAL_TOKENS))
    brain.assembler.aligned = AlignedPrefix(
        text=seal_text, tokens_before=SEAL_TOKENS, tokens_after=SEAL_TOKENS,
        filler_words=0, calls=0, note="the test's own seal, on the 800 grid")
    brain.gateway = gateway
    brain.store = store
    return brain, store, gateway, engine


def warm_rows(store: Store) -> list[dict[str, Any]]:
    """THE READ-BACK: every `consumer=warm` row off the file, oldest first."""
    out = []
    for row in store.query("ledger", {"source": "model_gateway"}, order="id asc"):
        payload = json.loads(row["json"])
        if (payload.get("tags") or {}).get("consumer") == "warm":
            out.append(payload)
    return out


async def periodic_warm(brain: Brain) -> None:
    """One tick of the real loop with its guards satisfied."""
    INGEST.open("robot", "s1").note(640)
    loop = PeriodicWarm(brain, period_s=120.0, counters=None)
    brain.ready = True
    brain._warm_last_at = None
    loop._started_at = -10_000.0
    assert loop.hold() is None, loop.hold()
    await loop.tick()


# =====================================================================
# 1. the prompt ends at the seal, and the remainder is the template's
# =====================================================================


@pytest.mark.asyncio
async def test_the_warms_prompt_is_the_seal_plus_the_templates_remainder(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`prompt_tokens == seal + 17`, and the old shape in the same function.

    BOTH ARMS RUN HERE so the claim is a comparison and not a bare number: the
    second warm is issued with the shipped-until-tonight shape (the latch
    `Brain._warm_sealed_tail` off, which is also the engine-refused fallback
    path), against the same seal, the same prompts and the same recorded live
    blocks. The difference between the two `prompt_tokens` IS the tail.
    """
    brain, store, gateway, engine = brain_with_store(tmp_path, monkeypatch)
    try:
        await periodic_warm(brain)
        brain._warm_sealed_tail = False          # the shape before this part
        brain._warm_last_at = None
        await periodic_warm(brain)
    finally:
        await gateway.aclose()

    sealed, full = warm_rows(store)

    # -- the sealed arm: the seal, and the template's remainder, and no more.
    #    THE NUMBER IS ASSERTED BEFORE THE FLAG, so a build without the shape
    #    fails here saying what it actually sent rather than `KeyError`.
    assert sealed["prompt_tokens"] - SEAL_TOKENS == SEALED_TAIL_TOKENS == 17, (
        "the warm's prompt must end at the sealed boundary; it is "
        f"{sealed['prompt_tokens'] - SEAL_TOKENS} tokens above it")
    assert sealed["prompt_tokens"] == SEAL_TOKENS + SEALED_TAIL_TOKENS
    assert sealed[WARM_SEALED_TAIL] is True

    # -- the full arm: the same seal, and a tail above it
    assert full[WARM_SEALED_TAIL] is False
    tail_words = len(" ".join([
        "## Now", live_blocks()["room"], live_blocks()["self"], WARM_TEXT]).split())
    assert full["prompt_tokens"] > sealed["prompt_tokens"] + 100, (
        "the shape before this part carried a tail of hundreds of tokens; "
        f"this engine counts {tail_words} words of it")
    assert full["prompt_tokens"] - SEAL_TOKENS > 100

    # -- and the empty user message is EMPTY, not ABSENT
    body = engine.bodies[0]
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["messages"][1] == {"role": "user", "content": ""}
    assert WARM_TEXT not in body["messages"][1]["content"]


# =====================================================================
# 2. the probe can finally tell resident from evicted
# =====================================================================


@pytest.mark.asyncio
async def test_the_probe_can_finally_tell_resident_from_evicted(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`uncached` = 17 resident, 17 + 800k evicted -- and ~310 either way before.

    THE WHOLE VALUE OF THE PART, as one function. Four warms: two on the
    sealed shape (resident, then one block evicted) and two on the old shape
    under the identical engine states. The sealed pair differ by exactly one
    block; the old pair differ by exactly one block too -- but each of the old
    readings is a three-figure number whose composition a reader cannot see,
    which is the sense in which a flat ~310 "cannot distinguish still-resident
    from evicted and re-paid".
    """
    brain, store, gateway, engine = brain_with_store(tmp_path, monkeypatch)
    try:
        await periodic_warm(brain)               # fills the cache
        brain._warm_last_at = None
        await periodic_warm(brain)               # RESIDENT
        engine.resident_blocks -= 1              # one block evicted
        brain._warm_last_at = None
        await periodic_warm(brain)               # EVICTED

        brain._warm_sealed_tail = False
        engine.resident_blocks = SEAL_BLOCKS
        brain._warm_last_at = None
        await periodic_warm(brain)               # old shape, resident
        engine.resident_blocks -= 1
        brain._warm_last_at = None
        await periodic_warm(brain)               # old shape, one block evicted
    finally:
        await gateway.aclose()

    rows = warm_rows(store)
    assert len(rows) == 5
    _fill, resident, evicted, old_resident, old_evicted = rows

    # -- after: the reading IS the answer. Asserted first, so a build without
    #    the shape fails on the number it read and not on a missing key.
    assert resident[WARM_UNCACHED] == SEALED_TAIL_TOKENS == 17, (
        "a resident prefix must read the template's remainder and nothing "
        f"else; it read {resident[WARM_UNCACHED]}")
    assert evicted[WARM_UNCACHED] == SEALED_TAIL_TOKENS + BLOCK == 817, (
        "one evicted block must read as one evicted block; it read "
        f"{evicted[WARM_UNCACHED]}")
    assert evicted[WARM_UNCACHED] - resident[WARM_UNCACHED] == BLOCK

    # every row says which shape its number was measured in
    assert [r[WARM_SEALED_TAIL] for r in rows] == [True, True, True, False, False]
    assert all(r[WARM_PERIODIC] is True for r in rows)
    assert all(r[WARM_UNCACHED_CLEAN] is True for r in rows), "no other consumer"

    # -- before: the same one-block difference, buried under a tail nobody can
    #    subtract from the outside. Neither number is 17 and neither is 817.
    assert old_resident[WARM_UNCACHED] > 100
    assert old_resident[WARM_UNCACHED] not in (SEALED_TAIL_TOKENS,
                                               SEALED_TAIL_TOKENS + BLOCK)
    assert old_evicted[WARM_UNCACHED] - old_resident[WARM_UNCACHED] == BLOCK
    assert old_resident[WARM_UNCACHED] % BLOCK != 0

    # and the eviction is visible on `cached_tokens` too, from the same row
    assert resident["cached_tokens"] == SEAL_TOKENS
    assert evicted["cached_tokens"] == SEAL_TOKENS - BLOCK


# =====================================================================
# 3. the turn's own cache hit is untouched
# =====================================================================


def test_the_sealed_warm_renders_the_same_system_message_and_tools_as_a_turn(
    tmp_path: pathlib.Path
) -> None:
    """`system_sha` and `tools` are not touched by this part. Verified, not assumed.

    The tail was never in the system message -- `assembly.build` renders
    `now`/`room`/`self`/`recall` into the USER message and only
    `system_context` (which a warm never carries) reaches the system one --
    and `row_keys.system_sha` hashes the leading system message plus the
    `tools` list and nothing else. So this is three byte comparisons: the
    sealed warm against the full-tail warm, and both against A TURN'S OWN
    BUILD, which is the comparand that decides whether the turn hits the block
    the warm cached.
    """
    assembler = ContextAssembler(REPO / "prompts", live=Live(live_blocks()))
    specs = [{"type": "function",
              "function": {"name": "look", "parameters": {"type": "object"}}}]

    sealed = assembler.build(WARM_TEXT, sealed_only=True)
    full = assembler.build(WARM_TEXT)
    turn = assembler.build("Ryan: what time is it", speaker=None)

    assert sealed.messages[0] == full.messages[0] == turn.messages[0]
    assert sealed.messages[0]["role"] == "system"
    assert system_sha(sealed.messages, specs) == system_sha(full.messages, specs)
    assert system_sha(sealed.messages, specs) == system_sha(turn.messages, specs)
    assert system_sha(sealed.messages, None) == system_sha(turn.messages, None)
    # the tools digest is still part of it, so this cannot pass by the hash
    # ignoring `tools` (task 12 Part E: the warm that omitted them shared
    # three tokens with the turn's prompt)
    assert system_sha(sealed.messages, specs) != system_sha(sealed.messages, None)

    # the user message is the ONLY thing that moved
    assert sealed.messages[1] == {"role": "user", "content": ""}
    assert full.messages[1]["content"] != ""
    assert sealed.tail_tokens == 0 and full.tail_tokens > 0
    assert sealed.slots == () and sealed.truncated == ()
    # the history region is still carried: the seal is the point of the shape
    assert (sealed.history_turns, sealed.history_blocks) == (
        full.history_turns, full.history_blocks)


@pytest.mark.asyncio
async def test_the_request_on_the_wire_keeps_its_tools_and_its_system_sha(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same claim where it counts: on the body the gateway sent.

    Both shapes issued against one engine; the `system_sha` on the two stored
    rows must be the same string, and the `tools` field on the two bodies must
    be the same object. If the tail had ever reached the system message this
    is the assertion that would fail.
    """
    brain, store, gateway, engine = brain_with_store(tmp_path, monkeypatch)
    try:
        await periodic_warm(brain)
        brain._warm_sealed_tail = False
        brain._warm_last_at = None
        await periodic_warm(brain)
    finally:
        await gateway.aclose()

    sealed, full = warm_rows(store)
    assert sealed[SYSTEM_SHA] == full[SYSTEM_SHA]
    assert sealed[SYSTEM_SHA], "a warm that rendered no system message is the finding"
    sealed_body, full_body = engine.bodies
    assert sealed_body["messages"][0] == full_body["messages"][0]
    assert sealed_body.get("tools") == full_body.get("tools")
    assert sealed_body["chat_template_kwargs"] == full_body["chat_template_kwargs"]
    assert sealed_body["max_tokens"] == full_body["max_tokens"]
    assert sealed_body["priority"] == full_body["priority"]


# =====================================================================
# 4. the engine refusing the shape anyway
# =====================================================================


@pytest.mark.asyncio
async def test_a_refused_sealed_shape_falls_back_loudly_and_on_the_ledger(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the engine rejects the empty user turn too, it says so in the series.

    THE DEFECT THIS PREVENTS IS ALREADY ON THE RECORD. The same `400 "No user
    query found in messages."` fell back in silence in
    `context/tokenizer.py:_calibrate` and every token count on this box ran
    2,096 low for a day. So the fallback here: latches for the life of the
    process (no second wasted call per warm), retries once so the brain keeps
    warming, writes `sealed_tail: false` AND the engine's own refusal string
    to the row, and logs at ERROR.
    """
    brain, store, gateway, engine = brain_with_store(tmp_path, monkeypatch)
    engine.refuse_empty_user = True
    try:
        first = await brain.warm_prefix()
        assert first["ok"] is True, "the brain keeps warming; it does not stop"
        assert brain._warm_sealed_tail is False, "latched, not re-tried per warm"
        second = await brain.warm_prefix()
        assert second["ok"] is True
    finally:
        await gateway.aclose()

    refused, retried, later = warm_rows(store)
    # the refused attempt is on the ledger as a 400, in the sealed shape
    assert refused[WARM_SEALED_TAIL] is True
    assert refused["error"] == "EngineError"
    assert "No user query found in messages." in refused["error_message"]
    # the retry carries the full tail AND the reason, so no reader can mistake
    # it for a build that never had the sealed shape
    assert retried[WARM_SEALED_TAIL] is False
    assert "No user query found in messages." in retried[WARM_TAIL_FALLBACK]
    assert retried["prompt_tokens"] > SEAL_TOKENS + SEALED_TAIL_TOKENS
    # and the latch holds: the next warm goes straight to the full tail, once
    assert later[WARM_SEALED_TAIL] is False
    assert len(warm_rows(store)) == 3, "one refusal, one retry, one later warm"


@pytest.mark.asyncio
async def test_a_system_only_prompt_would_be_refused_by_this_engine(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reason the floor is 17 and not 0, asserted rather than asserted-about.

    The engine double answers the measured 400 to a message list with no user
    turn at all. A `sealed_only` build that dropped the user message instead
    of emptying it would take this path on every warm.
    """
    brain, store, gateway, engine = brain_with_store(tmp_path, monkeypatch)
    try:
        from brain.gateway import EngineError, TurnRequest

        req = TurnRequest(tier="a", priority=1, deadline_s=30.0,
                          messages=[{"role": "system", "content": "anything"}],
                          max_tokens=8, tags={"consumer": "warm"})
        with pytest.raises(EngineError) as caught:
            async for _delta in gateway.stream_turn(req):
                pass
        assert caught.value.status_code == 400
        assert "No user query found in messages." in str(caught.value)
    finally:
        await gateway.aclose()
