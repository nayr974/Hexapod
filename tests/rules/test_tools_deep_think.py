"""deep_think: a streamed Tier A call, thinking on, capped, salvaged.

Task 12 Part C.2 and the **6.1 additions of 2026-09-06**
(`docs/results/12-brain-slice-3.md`, "deep_think (6.1 additions)"). What is
asserted here is the four things the port note says had to be decided rather
than carried -- the tier, the priority, the budget and the no-recursion
property -- plus the five the additions decided:

* every delta of the inner call ticks `ctx.progress`, which is the outer run's
  120 s inactivity watchdog (the tool's half of the contract; the engine's half
  is `tests/rules/test_run_engine.py`),
* the thinking budget is vLLM's own `thinking_token_budget` and rides the
  request,
* the wall cap is the tool's own clock,
* the cap is followed by exactly ONE more request with thinking OFF that
  answers from the reasoning already in hand, and
* the registry's `timeout_s` is the backstop and cannot fire before the wall
  cap plus that request.

Offline: the gateway is a double that scripts deltas and records its requests.
"""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from brain.gateway import (
    Completion,
    DeadlineExceeded,
    ReasoningDelta,
    TextDelta,
    Usage,
    UsageDelta,
)
from brain.tools import ToolContext, ToolRegistry
from brain.tools import deep_think as deep_think_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio


class ScriptedGateway:
    """`stream_turn` yields the scripted deltas; `complete` is the salvage.

    `stall` parks the stream after the scripted deltas, which is how the wall
    cap is reached without waiting one out.
    """

    def __init__(
        self,
        deltas=(),
        *,
        completion: str = "Because the premise is false.",
        error: Exception | None = None,
        complete_error: Exception | None = None,
        stall: bool = False,
        on_delta=None,
    ) -> None:
        self.deltas = list(deltas)
        self.completion = completion
        self.error = error
        self.complete_error = complete_error
        self.stall = stall
        self.on_delta = on_delta
        self.requests: list[object] = []
        self.closed = 0

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        try:
            if self.error is not None:
                raise self.error
            for delta in self.deltas:
                if self.on_delta is not None:
                    self.on_delta()
                yield delta
            yield UsageDelta(prompt_tokens=80, cached_tokens=0, completion_tokens=400)
            if self.stall:
                await asyncio.Event().wait()
        finally:
            self.closed += 1

    async def complete(self, req):
        self.requests.append(req)
        if self.complete_error is not None:
            raise self.complete_error
        return Completion(
            text=self.completion,
            usage=Usage(prompt_tokens=80, cached_tokens=0, completion_tokens=40),
            finish_reason="stop",
        )


class Ticks:
    """A `ToolContext.progress` hook that counts."""

    def __init__(self, raises: bool = False) -> None:
        self.n = 0
        self.raises = raises

    def __call__(self) -> None:
        self.n += 1
        if self.raises:
            raise RuntimeError("the engine's hook blew up")


class MemoryStore:
    def __init__(self) -> None:
        self.rows: list[tuple[str, dict]] = []

    def append(self, table, row, *, writer=""):
        self.rows.append((table, dict(row)))
        return len(self.rows)


def build(**overrides):
    cfg = dataclasses.replace(ToolsConfig.from_env({}), **overrides)
    return deep_think_tool.build(cfg)[0], cfg


def thinking(*parts: str):
    return [ReasoningDelta(text=p) for p in parts]


async def run(tool, arguments, gateway, **ctx):
    return await tool.executor(arguments, ToolContext(gateway=gateway, run_id="r1", **ctx))


def ledger_rows(store):
    return [row for table, row in store.rows if table == "ledger"]


# --------------------------------------------------------------------------
# 1. what carries from RRRobot
# --------------------------------------------------------------------------


async def test_the_tool_carries_rrrobots_name_and_schema():
    tool, _ = build()
    assert tool.name == "deep_think"
    assert tool.family == "deep_think"
    assert tool.parameters["required"] == ["question"]
    assert tool.parameters["properties"]["question"]["type"] == "string"
    assert tool.parameters["additionalProperties"] is False


async def test_the_system_prompt_is_rrrobots_verbatim():
    """`deep_think.py:24-28`, the one string the port note carries verbatim."""
    assert deep_think_tool.SYSTEM == (
        "Return ONLY a clear, considered answer or line of reasoning the robot "
        "can relay -- no preamble, no meta-commentary about thinking."
    )


async def test_the_description_still_asks_for_the_spoken_placeholder():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 2: the placeholder is a prompt
    rule."""
    tool, _ = build()
    assert "let me think about that properly" in tool.description
    assert "NOT routine turns" in tool.description


async def test_it_is_not_on_the_read_only_surface():
    """RRRobot keeps it out of `mcp_ro` (`deep_think.py:60`, families={openai})."""
    tool, _ = build()
    assert tool.read_only is False
    registry = ToolRegistry()
    registry.register_family("deep_think", [tool])
    assert registry.specs(read_only=True) is None


# --------------------------------------------------------------------------
# 2. the request
# --------------------------------------------------------------------------


async def test_the_call_is_a_streamed_tier_a_priority_zero_thinking_request():
    gateway = ScriptedGateway([*thinking("we ", "weigh "), TextDelta(text="Steel.")])
    tool, cfg = build(deep_think_wall_s=33.0, deep_think_max_tokens=1234,
                      deep_think_thinking_budget=321)
    result = await run(tool, {"question": "Is the halting problem relevant here?"}, gateway)
    assert result == {"ok": True, "answer": "Steel."}
    req = gateway.requests[0]
    assert req.tier == "a"
    assert req.priority == 0
    assert req.thinking is True
    assert req.thinking_budget == 321
    assert req.deadline_s == 33.0, "the wall cap is also the request's deadline"
    assert req.max_tokens == 1234
    assert cfg.deep_think_wall_s == 33.0
    assert len(gateway.requests) == 1, "no salvage request on a call that answered"


async def test_the_thinking_budget_reaches_the_wire_as_thinking_token_budget():
    """The field vLLM 0.28.0 on this box takes, verified live 2026-09-06 16:27Z
    (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`)."""
    from brain.gateway.gateway import _body
    from brain.gateway.types import TierConfig, TurnRequest

    #: Spelled out, not taken from a removed `GatewayConfig.default()`: there
    #: is no code default for a service URL (147 B.2), and `_body` dials
    #: nothing -- only `served_model_name` reaches the body it builds.
    cfg = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a")
    body = _body(
        cfg,
        TurnRequest(
            tier="a", priority=0, deadline_s=None, thinking=True, thinking_budget=1200,
            messages=[{"role": "user", "content": "x"}],
        ),
        stream=True,
    )
    assert body["thinking_token_budget"] == 1200
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    # Omitted when it is not asked for, so no other caller's shape moves.
    plain = _body(
        cfg,
        TurnRequest(tier="a", priority=0, deadline_s=None,
                    messages=[{"role": "user", "content": "x"}]),
        stream=True,
    )
    assert "thinking_token_budget" not in plain


async def test_the_reasoning_call_is_offered_no_tools_so_it_cannot_recurse():
    """`deep_think.py:20-21`: in RRRobot no-recursion came free from the family
    split. With one flat registry it is this: the request carries no tools."""
    gateway = ScriptedGateway([TextDelta(text="no")])
    tool, _ = build()
    await run(tool, {"question": "why"}, gateway)
    assert getattr(gateway.requests[0], "tools", None) is None


async def test_the_question_is_the_only_user_message():
    gateway = ScriptedGateway([TextDelta(text="Rayleigh scattering.")])
    tool, _ = build()
    await run(tool, {"question": "  Why is the sky blue?  "}, gateway)
    messages = gateway.requests[0].messages
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"] == deep_think_tool.SYSTEM
    assert messages[1]["content"] == "Why is the sky blue?"


# --------------------------------------------------------------------------
# 3. the watchdog tick -- the tool's half of the inactivity contract
# --------------------------------------------------------------------------


async def test_every_delta_ticks_the_runs_watchdog_including_the_thinking_ones():
    """The 6.1 addition: reasoning deltas are provider events, and the OUTER
    run has to see the INNER call's. One tick per delta, thinking included."""
    ticks = Ticks()
    gateway = ScriptedGateway([*thinking("a", "b", "c", "d"), TextDelta(text="yes")])
    tool, _ = build()
    result = await run(tool, {"question": "q"}, gateway, progress=ticks)
    assert result["ok"] is True
    # one before the request, one per delta (4 thinking + 1 text + 1 usage).
    assert ticks.n == 7


async def test_a_call_that_only_ever_thinks_still_ticks():
    """The case the whole change is for: three minutes of `reasoning` chunks
    and not one character of `content`. Before this, `complete` blocked the
    tool with no signal at all and the run's watchdog was not even armed."""
    ticks = Ticks()
    gateway = ScriptedGateway(thinking(*[f"t{i}" for i in range(40)]))
    tool, _ = build()
    await run(tool, {"question": "q"}, gateway, progress=ticks)
    # 1 before the request + 40 thinking + 1 usage, then 2 around the salvage
    # request, which is where a call with reasoning and no answer ends up.
    assert ticks.n == 44


async def test_a_progress_hook_that_raises_does_not_cost_the_answer():
    ticks = Ticks(raises=True)
    gateway = ScriptedGateway([TextDelta(text="fine")])
    tool, _ = build()
    assert await run(tool, {"question": "q"}, gateway, progress=ticks) == {
        "ok": True, "answer": "fine"
    }


async def test_no_progress_hook_is_fine():
    """Off the engine -- a probe, a test, `bench/12/partC/live_tools.py`."""
    gateway = ScriptedGateway([TextDelta(text="fine")])
    tool, _ = build()
    assert (await run(tool, {"question": "q"}, gateway))["ok"] is True


# --------------------------------------------------------------------------
# 4. the wall cap and the one salvage request
# --------------------------------------------------------------------------


async def test_the_wall_cap_ends_the_stream_and_salvages_an_answer():
    """The decision, verbatim: "when the cap is hit the model is asked once,
    without thinking, to answer from what it has"."""
    clock = {"t": 0.0}
    real = deep_think_tool.time.monotonic

    def tick_clock():
        clock["t"] += 1.0

    gateway = ScriptedGateway(
        thinking(*[f"chunk {i} " for i in range(10)]),
        completion="On balance, steel.",
        on_delta=tick_clock,
        stall=True,
    )
    tool, _ = build(deep_think_wall_s=5.0)
    monotonic = lambda: clock["t"]  # noqa: E731
    deep_think_tool.time.monotonic = monotonic
    try:
        result = await run(tool, {"question": "wood or steel?"}, gateway)
    finally:
        deep_think_tool.time.monotonic = real

    assert result == {"ok": True, "answer": "On balance, steel.", "capped": True,
                      "partial": True}
    assert gateway.closed == 1, "the capped stream is closed, not left hanging"
    assert len(gateway.requests) == 2, "exactly ONE more request"
    salvage = gateway.requests[1]
    assert salvage.thinking is False, "the salvage request does not think again"
    assert salvage.deadline_s == deep_think_tool.FALLBACK_DEADLINE_S
    assert salvage.max_tokens == deep_think_tool.FALLBACK_MAX_TOKENS
    assert [m["role"] for m in salvage.messages] == ["system", "user", "user"]
    assert salvage.messages[0]["content"] == deep_think_tool.FALLBACK_SYSTEM
    assert salvage.messages[1]["content"] == "wood or steel?"
    assert "chunk 0" in salvage.messages[2]["content"]
    assert salvage.messages[2]["content"].endswith("chunk 4")


async def test_the_salvage_context_is_the_TAIL_of_the_reasoning():
    """A conclusion is at the end of a thought, and the cap fires exactly when
    there is more reasoning than fits."""
    gateway = ScriptedGateway(thinking("A" * 9_000 + "THE-END"), completion="ok")
    tool, _ = build()
    await run(tool, {"question": "q"}, gateway)
    carried = gateway.requests[1].messages[2]["content"]
    assert carried.endswith("THE-END")
    assert len(carried) <= deep_think_tool.FALLBACK_CONTEXT_CHARS + 40


async def test_reasoning_with_no_answer_salvages_even_without_the_cap():
    """`empty reasoning` used to be the whole result here. It is now the
    salvage request's input."""
    gateway = ScriptedGateway(thinking("hmm "), completion="Wood, for a small stream.")
    tool, _ = build()
    result = await run(tool, {"question": "q"}, gateway)
    assert result == {"ok": True, "answer": "Wood, for a small stream.", "partial": True}
    assert "capped" not in result


async def test_a_deadline_from_the_gateway_is_the_same_cap_from_the_other_side():
    gateway = ScriptedGateway(
        thinking("half a thought"),
        completion="Steel, just.",
        error=None,
    )

    class Deadline(ScriptedGateway):
        async def _run(self):
            for delta in self.deltas:
                yield delta
            raise DeadlineExceeded("tier a: deadline of 180.0 s passed", tier="a")

    gateway = Deadline(thinking("half a thought"), completion="Steel, just.")
    tool, _ = build()
    result = await run(tool, {"question": "q"}, gateway)
    assert result["ok"] is True
    assert result["capped"] is True and result["partial"] is True


async def test_the_answer_survives_a_cap_that_lands_after_it():
    """A cap with an answer in hand needs no salvage: it is flagged, not redone."""
    clock = {"t": 0.0}
    real = deep_think_tool.time.monotonic
    gateway = ScriptedGateway(
        [ReasoningDelta(text="t"), TextDelta(text="Steel.")],
        on_delta=lambda: clock.__setitem__("t", clock["t"] + 4.0),
        stall=True,
    )
    tool, _ = build(deep_think_wall_s=5.0)
    deep_think_tool.time.monotonic = lambda: clock["t"]
    try:
        result = await run(tool, {"question": "q"}, gateway)
    finally:
        deep_think_tool.time.monotonic = real
    assert result == {"ok": True, "answer": "Steel.", "capped": True}
    assert len(gateway.requests) == 1


# --------------------------------------------------------------------------
# 5. every failure is a result body (`deep_think.py:49-51`)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arguments", "gateway", "expected"),
    [
        ({}, ScriptedGateway(), "question is required"),
        ({"question": "   "}, ScriptedGateway(), "question is required"),
        ({"question": "x"}, ScriptedGateway([TextDelta(text="  ")]), "empty reasoning"),
        ({"question": "x"}, ScriptedGateway([]), "empty reasoning"),
        (
            {"question": "x"},
            ScriptedGateway(error=RuntimeError("tier a said no")),
            "deep_think failed",
        ),
    ],
)
async def test_every_failure_is_a_result_body(arguments, gateway, expected):
    tool, _ = build()
    result = await run(tool, arguments, gateway)
    assert result["ok"] is False
    assert expected in result["error"]


async def test_a_salvage_request_that_fails_is_still_a_result_body():
    gateway = ScriptedGateway(thinking("half "), complete_error=RuntimeError("no"))
    tool, _ = build()
    result = await run(tool, {"question": "x"}, gateway)
    assert result["ok"] is False and "RuntimeError" in result["error"]


async def test_no_gateway_is_a_result_body():
    tool, _ = build()
    result = await tool.executor({"question": "x"}, ToolContext(gateway=None))
    assert result == {"ok": False, "error": "deep_think unavailable (no model gateway)"}


async def test_a_bad_question_never_reaches_the_engine():
    gateway = ScriptedGateway()
    tool, _ = build()
    await run(tool, {}, gateway)
    assert gateway.requests == []


async def test_through_the_registry_a_failure_is_still_a_result():
    tool, _ = build()
    registry = ToolRegistry()
    registry.register_family("deep_think", [tool])
    gateway = ScriptedGateway(error=RuntimeError("boom"))
    result = await registry.execute(
        "deep_think", '{"question": "hard"}', ToolContext(gateway=gateway)
    )
    assert result.ok is True  # the executor returned; the *tool* reports failure
    assert result.result["ok"] is False
    assert "boom" in result.result["error"]


# --------------------------------------------------------------------------
# 6. the timeout ordering, and the ledger row
# --------------------------------------------------------------------------


async def test_the_registry_timeout_cannot_fire_before_the_wall_cap_and_the_salvage():
    """Task 12's item 3: `timeout_s` >= the wall cap + the fallback, so the
    registry's `asyncio.wait_for` is a backstop and never the thing that ends a
    healthy call. (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3: RRRobot has no timeout at
    all.)"""
    for wall in (20.0, 90.0, 180.0, 600.0):
        tool, cfg = build(deep_think_wall_s=wall)
        assert cfg.deep_think_wall_s == wall
        assert tool.timeout_s > wall + deep_think_tool.FALLBACK_DEADLINE_S
    tool, _ = build()
    assert tool.timeout_s == 180.0 + 30.0 + 5.0


async def test_the_default_budget_fits_inside_the_default_wall_at_the_measured_rate():
    """1,600 tokens at the 10.5-10.8 tok/s five Part C runs measured is ~150 s,
    inside the 180 s wall: on a healthy box the budget ends the call."""
    _tool, cfg = build()
    assert cfg.deep_think_max_tokens / 10.5 < cfg.deep_think_wall_s
    assert cfg.deep_think_max_tokens > cfg.deep_think_thinking_budget, (
        "the thinking budget and the answer share max_tokens on vLLM"
    )


async def test_one_ledger_row_per_call_with_the_four_fields():
    store = MemoryStore()
    gateway = ScriptedGateway([*thinking("a", "b"), TextDelta(text="Steel.")])
    tool, _ = build()
    await run(tool, {"question": "q"}, gateway, store=store, session_id="s1")
    (row,) = ledger_rows(store)
    assert row["source"] == "gateway"
    payload = row["json"]
    assert payload["event"] == "deep_think"
    assert payload["run_id"] == "r1" and payload["session_id"] == "s1"
    assert payload["thinking_tokens"] == 2
    assert payload["capped"] is False and payload["fallback_used"] is False
    assert payload["wall_ms"] >= 0
    assert payload["answer_chars"] == len("Steel.")


async def test_the_ledger_row_marks_a_capped_call_and_its_salvage():
    store = MemoryStore()
    gateway = ScriptedGateway(thinking("a", "b", "c"), completion="Steel.")
    tool, _ = build()
    await run(tool, {"question": "q"}, gateway, store=store)
    (row,) = ledger_rows(store)
    assert row["json"]["fallback_used"] is True
    assert row["json"]["thinking_tokens"] == 3


async def test_a_store_that_refuses_the_row_does_not_cost_the_answer():
    class Angry:
        def append(self, *a, **k):
            raise RuntimeError("disk full")

    gateway = ScriptedGateway([TextDelta(text="Steel.")])
    tool, _ = build()
    assert await run(tool, {"question": "q"}, gateway, store=Angry()) == {
        "ok": True, "answer": "Steel."
    }


async def test_the_placeholder_is_declared_on_the_tool():
    """The engine speaks it only when the turn has said nothing; the rule
    itself is still the model's own line (`prompts/TOOLS.md`)."""
    tool, _ = build()
    assert tool.placeholder == deep_think_tool.PLACEHOLDER
    assert "think" in tool.placeholder.lower()


async def test_deep_think_is_the_slowest_announced_tool_and_says_so():
    """Task 12, closing addition 3, generalised from this tool: `expected_s`
    is what the announce rule reads, and `deep_think`'s is its own design
    point -- the 1,200-token thinking budget at the 10.5-10.8 tok/s Part C
    measured five times, which is about two minutes."""
    from brain.tools import SLOW_TOOL_S

    tool, cfg = build()
    assert tool.announced is True
    assert tool.expected_s > SLOW_TOOL_S
    assert tool.expected_s == pytest.approx(cfg.deep_think_thinking_budget / 10.7)
    assert tool.expected_s > 100.0, "the slowest tool the brain has"
    assert tool.spoken_placeholder == deep_think_tool.PLACEHOLDER
