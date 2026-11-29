"""Task 10 Part A.3: the synthetic turn that warms the prefix at brain start.

Task 09 finding 11: "a cold prefix costs 6.6 s on the first turn after a brain
restart -- `cached 0` on turn 1 against `cached 14112` on every turn after
it", and that first turn was a person speaking. The brain now spends that
turn on itself, and says `warming` on `/health` while it does.

Task 12 Part E finding 2 is that bill paid a second time: the warm was issued
with no `tools` field, and this model's chat template renders the tool
definitions at the *head* of the system message, before the merged system
content. The warm therefore warmed a prompt that shared three tokens with the
turn's -- `prompt 15946, cached 0, TTFT 7366 ms` on the first turn after a
restart. The warm now carries `ToolRegistry.specs()`, the same list the engine
sends, and the tests below assert that identity against the engine's own
renderer rather than against a copy of it.

Task 12's closing addition 1 finishes the job on the other side: the
ALIGNMENT now counts the tools text too, so the boundary the padding lands on
is the boundary of the prompt the engine sends. Measured on this box
(`bench/12/realign/00-aligned-totals.txt`): the bootstrap seal moves 12,544 ->
14,112 and the whole prefix 14,112 -> 15,680, and the 1,436 tokens of tool
definitions that were re-prefilled on every turn are inside the seal. The
tests below cover the counter's `tools` field, the seal, and what happens when
an integration family moves the registry at runtime.

The gateway is stubbed here; the cost of the real warm turn against live
Tier A is a measurement, recorded in
`docs/results/10-turn-latency-and-hardening.md` A3 and `bench/10/partA/`, and
the Part E numbers in `docs/results/12-brain-slice-3.md` and `bench/12/partE/`.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import math
import pathlib
from types import SimpleNamespace

import httpx
import pytest
from brain.app import WARM_PRIORITY, WARM_TEXT, Brain, Config
from brain.context import ContextAssembler
from brain.context.align import ALIGN_HEAD, BlockSize, PrefixAligner
from brain.context.tokenizer import tier_a_counter
from brain.gateway import EngineError, UsageDelta
from brain.row_keys import WARM_SEALED_TAIL
from brain.tools import ToolRegistry
from brain.tools.registry import Tool
from brain.turn.engine import RunEngine

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]


async def _noop(arguments, context):  # pragma: no cover - never executed here
    return {}


def tool(name: str, *, family: str = "core") -> Tool:
    return Tool(name=name, description=f"{name} does {name} things.",
                parameters={"type": "object", "properties": {}}, executor=_noop,
                family=family)


def registry_out_of_order() -> ToolRegistry:
    """Three tools registered in an order that is not the rendered one.

    `ToolRegistry.specs` sorts by name, so a registry filled backwards is the
    only way to tell "the warm renders the specs" from "the warm happens to
    have the same list lying around in the same order".
    """
    registry = ToolRegistry()
    registry.register_family("web", [tool("web_search", family="web"),
                                     tool("web_fetch", family="web")])
    registry.register_family("camera", [tool("camera", family="camera")])
    return registry


class WarmGateway:
    """Records the request; yields one usage delta, as Tier A does last."""

    def __init__(self, fail: BaseException | None = None) -> None:
        self.requests: list[object] = []
        self.fail = fail

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        if self.fail is not None:
            raise self.fail
        yield UsageDelta(prompt_tokens=14_407, cached_tokens=14_112, completion_tokens=3)


def brain_with(gateway: WarmGateway, **cfg) -> Brain:
    cfg.setdefault("tier_a_url", OFFLINE_TIER_A)
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), **cfg))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = gateway
    return brain


def test_the_knob_defaults_on_and_zero_turns_it_off():
    assert Config.from_env({}).prefix_warm is True
    assert Config.from_env({"BRAIN_PREFIX_WARM": "0"}).prefix_warm is False
    assert Config.from_env({"BRAIN_PREFIX_WARM": "false"}).prefix_warm is False
    assert Config.from_env({"BRAIN_PREFIX_WARM_MAX_TOKENS": "16"}).prefix_warm_max_tokens == 16


def test_health_says_warming_until_the_warm_turn_finishes():
    gateway = WarmGateway()
    brain = brain_with(gateway)
    assert brain.health()["status"] == "warming"
    assert brain.health()["prefix_warm"] is None


@pytest.mark.asyncio
async def test_the_warm_turn_is_one_short_ambient_turn_on_the_prefix():
    """Task 18's 2026-09-07 ruling moved the priority from 0 to 1.

    It was 0 -- the turn's own priority -- from task 10 Part A.3 until the
    engine-contention audit measured this call straddling roughly half the
    replies' audio in every one of Ryan's spoken sessions, at p50 3.5-4.7 s
    and up to 12.4 s, immune to both halves of the yield rule for the one
    reason that at priority 0 it is not ambient. Everything else about the
    request is untouched: same messages, same tools, same tiny `max_tokens`,
    same tag, and the turn's own thinking flag -- which was `False` until task
    40 turned reasoning on for the turn (2026-09-17) and is now whatever
    `Config.thinking` is, because the warm's whole job is to cache the prompt
    the turn sends.
    """
    gateway = WarmGateway()
    brain = brain_with(gateway)
    result = await brain.warm_prefix()

    assert len(gateway.requests) == 1, "one synthetic turn, not a loop"
    req = gateway.requests[0]
    assert req.tier == "a" and req.priority == WARM_PRIORITY == 1
    #: BRIEF 516: the default is off, matching the live `BRAIN_THINKING=0`.
    assert req.thinking is brain.config.thinking is False
    assert req.max_tokens == 8
    assert req.tags == {"consumer": "warm"}
    # the assembler's own messages, so the aligned prefix is what Tier A caches
    assert [m["role"] for m in req.messages] == ["system", "user"]
    assert req.messages[0]["content"] == brain.assembler.prefix
    # TASK 46, the tail item: the prompt ENDS AT THE SEALED BOUNDARY. The user
    # message is EMPTY -- not `WARM_TEXT`, not a live block -- because Part P
    # measured the warm's 291-318-token tail and found 0 of it ever reused by
    # a turn. It is empty and NOT ABSENT: this template answers 400 "No user
    # query found in messages." to a system-only list, so the floor is
    # `SEALED_TAIL_TOKENS` (17) above the seal, not 0.
    assert req.messages[1] == {"role": "user", "content": ""}
    assert WARM_TEXT not in req.messages[1]["content"]
    assert result[WARM_SEALED_TAIL] is True

    assert result["ok"] is True and result["ran"] is True
    assert (result["prompt_tokens"], result["cached_tokens"]) == (14_407, 14_112)
    assert result["ms"] >= 0
    assert brain.ready is True
    assert brain.health()["status"] == "ok"
    assert brain.health()["prefix_warm"]["cached_tokens"] == 14_112


@pytest.mark.asyncio
async def test_the_warm_carries_the_registrys_specs_in_the_engines_own_order():
    """Task 12 Part E finding 2: the warmed prompt is the turn's prompt.

    The list is compared against `RunEngine._tool_specs`, the renderer the
    interactive turn uses, called on a stand-in that carries the same registry
    -- so this fails the day the two stop agreeing, which is the day the warm
    goes back to warming a prompt nobody sends. Byte-identical, not merely
    equal by name: the JSON is what the chat template folds into the prompt.
    """
    gateway = WarmGateway()
    brain = brain_with(gateway)
    brain.tools = registry_out_of_order()
    result = await brain.warm_prefix()

    req = gateway.requests[0]
    engine_specs = RunEngine._tool_specs(SimpleNamespace(tools=brain.tools))
    assert req.tools == engine_specs
    assert json.dumps(req.tools) == json.dumps(engine_specs)
    assert [spec["function"]["name"] for spec in req.tools] == [
        "camera", "web_fetch", "web_search"], "sorted by name, as specs() renders them"
    assert result["tools"] == 3
    assert brain.health()["prefix_warm"]["tools"] == 3


@pytest.mark.asyncio
async def test_an_empty_registry_sends_no_tools_field_exactly_as_the_engine_does():
    """`ToolRegistry.specs` renders `None`, not `[]` (`registry.py:51-52`), and
    `gateway._body` omits a falsy `tools`. A brain whose families have not
    landed yet warms the prompt its turns actually send."""
    gateway = WarmGateway()
    brain = brain_with(gateway)
    brain.tools = ToolRegistry()
    result = await brain.warm_prefix()

    assert brain.warm_tool_specs() is None
    assert gateway.requests[0].tools is None
    assert result["tools"] == 0
    # and a brain built without a registry at all (a test, an older tree)
    bare = brain_with(WarmGateway())
    assert bare.tools is None and bare.warm_tool_specs() is None


@pytest.mark.asyncio
async def test_a_registry_that_raises_costs_the_warm_its_tools_and_nothing_else(caplog):
    """The engine's rule for a broken registry, kept here: a turn with no
    tools, never a failed start (`RunEngine._tool_specs`)."""
    class Broken(ToolRegistry):
        def specs(self, *, read_only: bool = False):
            raise RuntimeError("the registry is broken")

    gateway = WarmGateway()
    brain = brain_with(gateway)
    brain.tools = Broken()
    result = await brain.warm_prefix()

    assert gateway.requests[0].tools is None
    assert result["ok"] is True and result["tools"] == 0
    assert brain.ready is True


@pytest.mark.asyncio
async def test_the_04_00_rewarm_carries_the_same_tools_as_the_startup_warm(tmp_path):
    """`prelude._rewarm` calls this object's `warm_prefix`, so the daily
    re-warm is the startup warm and inherits the `tools` field with it. The
    scheduler's `prefix_rewarm` handler resolves `Brain.rewarm_prefix`, which
    is `rebuild_prelude_and_rewarm(self)` -- the callable driven here."""
    from brain.context.prelude import rebuild_prelude_and_rewarm

    gateway = WarmGateway()
    brain = brain_with(gateway, align=False)   # no /tokenize call from a unit test
    brain.tools = registry_out_of_order()
    result = await rebuild_prelude_and_rewarm(brain, memory_root=tmp_path, warm=True)

    assert result.warmed is True
    assert len(gateway.requests) == 2
    assert gateway.requests[0].tools == RunEngine._tool_specs(
        SimpleNamespace(tools=brain.tools))
    assert gateway.requests[0].tags == {"consumer": "warm"}


@pytest.mark.asyncio
async def test_a_tier_that_is_down_still_leaves_the_brain_ready():
    """A brain that never became ready would be worse than a cold prefix."""
    gateway = WarmGateway(fail=EngineError("tier a: HTTP 503", tier="a", status_code=503, body=""))
    brain = brain_with(gateway)
    result = await brain.warm_prefix()
    assert result["ok"] is False and "EngineError" in result["error"]
    assert brain.ready is True and brain.health()["status"] == "ok"


@pytest.mark.asyncio
async def test_the_knob_off_means_ready_from_the_first_health_probe():
    gateway = WarmGateway()
    brain = brain_with(gateway, prefix_warm=False)
    assert brain.ready is True and brain.health()["status"] == "ok"
    assert gateway.requests == []


# --------------------------------------------------------------------------
# Task 12, closing addition 1: the alignment counts the tools text
#
#     "Realign with the tools text in place: build the registry before align()
#     so the seals include the rendered specs, and re-warm; the prize is the
#     full prefix cached and TTFT back near 150 ms."
#
# The `/tokenize` half is offline here (an `httpx.MockTransport` records the
# body); the live counts are `bench/12/realign/00-aligned-totals.txt`.
# --------------------------------------------------------------------------


class FakeCounter:
    """`tier_a_counter`'s stand-in: words, plus one token per tool.

    The count is deliberately a function of the `tools` list as well as the
    text, because that is the property the whole change rests on -- this
    model's template renders the tool definitions INSIDE the system message,
    so a count taken without them is a count of a different prompt. It records
    every spec list it was built with, so a test can say which alignment saw
    which registry.
    """

    def __init__(self) -> None:
        self.built: list = []

    def __call__(self, specs=None):
        self.built.append(specs)
        extra = len(specs or ())
        return lambda text: len(text.split()) + extra


def test_the_counter_sends_the_tools_field_and_omits_it_when_there_is_none(monkeypatch):
    """`/tokenize` takes `tools` -- `TokenizeChatRequest` on this box's
    `/openapi.json` carries it as `list[ChatCompletionToolsParam] | None`,
    "A list of tools the model may call" -- and the counter forwards the
    registry's rendered specs verbatim.

    A falsy value omits the field entirely, which is `gateway._body`'s own
    rule and is what a brain with an empty registry sends.
    """
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        words = len(str(body["messages"][0]["content"]).split())
        return httpx.Response(200, json={"count": words + len(body.get("tools") or [])})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda *a, **kw: real_client(*a, **{**kw, "transport": transport}),
    )
    specs = registry_out_of_order().specs()

    assert tier_a_counter("http://tier-a", "tier-a", tools=specs)("one two three") == 6
    assert bodies[-1]["tools"] == specs
    assert json.dumps(bodies[-1]["tools"]) == json.dumps(specs), "byte-identical"
    # the rest of the body is task 03's form; BRIEF 417 adds the seal's user turn
    assert bodies[-1]["messages"] == [{"role": "system", "content": "one two three"},
                                      {"role": "user", "content": ""}]
    assert bodies[-1]["add_generation_prompt"] is False
    assert bodies[-1]["add_special_tokens"] is False
    assert bodies[-1]["chat_template_kwargs"] == {"enable_thinking": False}

    for empty in (None, []):
        assert tier_a_counter("http://tier-a", "tier-a", tools=empty)("one two three") == 3
        assert "tools" not in bodies[-1]


def aligned_brain(**cfg) -> tuple[Brain, FakeCounter]:
    """A brain with a registry, a tiny block, and a counter that sees tools."""
    counter = FakeCounter()
    brain = brain_with(WarmGateway(), **cfg)
    brain.tools = registry_out_of_order()
    brain.block_size = BlockSize(8, "env", "a tiny block, so the test can count")
    brain.assembler = ContextAssembler(REPO / "prompts", block=8,
                                       count_tokens=lambda t: len(t.split()))
    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    return brain, counter


#: `ALIGN_HEAD`'s own cost under the stub counter above (`len(text.split())`).
#: It is the FIXED PRICE OF PADDING AT ALL: `align_filler(0)` is the empty
#: string, so a base that is not already on a boundary cannot be moved without
#: paying this header first, and `align.py:581` then aims at the first boundary
#: strictly above `base + head + 1`. (`:536` before the 2026-09-25 log-line
#: patch, which added the block, `skipped` and `slack` to both lines and moved
#: every line number in the file; nothing it does feeds a decision.)
#:
#: On the box the same quantity is **34 real tokens**, read three ways out of
#: the live alignment lines (total minus base minus filler words, each filler
#: word being exactly one token): `13198 -> 14400, 1168 filler words` and
#: `13412 -> 14400, 954 filler words` and `14527 -> 16000, 1439 filler words`,
#: 2026-09-24/25 in `~/.local/state/hexapod/log/brain.log`. Three different
#: filler counts giving the same 34 is what rules out a per-word error.
STUB_ALIGN_HEAD_TOKENS = len(ALIGN_HEAD.split())


def sealed_total(base: int, block: int, *, head: int = STUB_ALIGN_HEAD_TOKENS) -> int:
    """What `PrefixAligner.align` returns for a prefix counting `base` tokens.

    Two branches, both read off the source rather than off a fixture:

    * `align.py:552-565` -- a base already on a boundary needs no filler and
      is returned UNPADDED, with zero slack, and says so on its line.
    * `align.py:581` -- anything else aims at
      `block * ceil((base + head + 1) / block)`, because the header goes in
      before the first filler word does.

    **So the aligned total is not a monotone function of the base**, and the
    only discontinuity is the early return: the last `head` tokens below every
    boundary cannot reach that boundary and pay the next one instead, while
    the boundary itself pays nothing. With `block=8` and `head=26` that is a
    four-block step; on the box (`block=1600`, `head=34`) it is one block,
    1,600 cached-prefix tokens on every turn for as long as the prompt sits
    there, and 34 of the bootstrap's 988 tokens of headroom are in that zone.
    Asserted here rather than papered over, so a change to either branch is a
    failing test and not a silent block.
    """
    if base % block == 0:
        return base
    return block * math.ceil((base + head + 1) / block)


def test_the_alignment_seals_the_prompt_the_turn_sends():
    """The seal is computed over the tools-bearing prompt, and the brain
    records WHICH specs it was computed with.

    `bench/12/realign/00-aligned-totals.txt` is the same assertion against the
    live tokenizer: bootstrap 12,544 -> 14,112 and the full prefix
    14,112 -> 15,680, both still whole multiples of the 1,568-token block.
    """
    brain, counter = aligned_brain()
    brain._align()

    assert brain.aligned is not None
    assert brain.aligned.tokens_after % 8 == 0, "a whole block, WITH the tools"
    assert counter.built == [brain.warm_tool_specs()], "counted once, with the specs"
    assert brain.aligned_tool_specs == brain.warm_tool_specs()
    assert brain.health()["prefix_tokens"] == brain.aligned.tokens_after
    assert brain.health()["prefix_tools"] == 3


def test_an_empty_registry_seals_the_no_tools_prompt():
    """Which is the prompt its turns send: `specs()` renders `None`, the
    counter omits the field, and the seal is the one this brain had before
    any of this."""
    brain, counter = aligned_brain()
    brain.tools = ToolRegistry()
    brain._align()
    assert counter.built == [None]
    assert brain.aligned_tool_specs is None
    assert brain.health()["prefix_tools"] == 0


def test_the_alignment_is_skipped_when_the_knob_is_off():
    brain, counter = aligned_brain(align=False)
    brain._align()
    assert brain.aligned is None and counter.built == []


def test_a_tier_that_is_down_at_align_time_leaves_the_brain_serving():
    """Unchanged by the closing additions, and the reason `_align` swallows:
    a brain that will not start is worse than an unaligned prefix."""
    brain, _ = aligned_brain()

    def down(specs=None):
        raise httpx.ConnectError("no route to tier a")

    brain.prefix_token_counter = down  # type: ignore[method-assign]
    brain._align()
    assert brain.aligned is None
    assert brain.health()["prefix_tokens"] is None
    assert brain.health()["prefix_tools"] == 0


# --------------------------------------------------------------------------
# ... and what happens when an integration moves the registry at runtime
# --------------------------------------------------------------------------


def realignable(**cfg) -> Brain:
    """An aligned brain, subscribed to its own registry, as `start()` leaves it."""
    brain, _ = aligned_brain(**cfg)
    brain._align()
    brain.tools.subscribe(brain._on_tools_changed)
    return brain


@pytest.mark.asyncio
async def test_a_family_that_lands_at_runtime_realigns_and_rewarms():
    """**The rule.** The template puts the tool definitions BEFORE the
    bootstrap files, so an integration family arriving on its first successful
    probe (`REWRITE-PLAN.md:494-496`) does not change the tail -- it moves the
    whole stable prefix and invalidates every cache block of it. Any registry
    change that moves the rendered specs therefore re-pads and re-warms,
    exactly as the 04:00 prelude rebuild does."""
    brain = realignable()
    sealed = brain.aligned.tokens_after
    warmed = len(brain.gateway.requests)

    brain.tools.register_family("music", [tool("roon_play", family="music")])
    assert brain._realign_task is not None
    result = await brain._realign_task

    assert result["ran"] is True and result["ok"] is True
    assert result["tools"] == 4
    assert brain.aligned.tokens_after % 8 == 0, "still a whole block"
    assert result["prefix_tokens_before"] == sealed
    assert brain.aligned_tool_specs == brain.warm_tool_specs()
    assert [s["function"]["name"] for s in brain.aligned_tool_specs] == [
        "camera", "roon_play", "web_fetch", "web_search"]
    # ... and one warm turn on the new prefix, carrying the new specs
    assert len(brain.gateway.requests) == warmed + 1
    assert brain.gateway.requests[-1].tools == brain.aligned_tool_specs
    assert brain.health()["realign"]["ok"] is True
    assert brain.health()["prefix_tools"] == 4


@pytest.mark.asyncio
async def test_a_family_re_registered_with_the_same_tools_is_not_a_change():
    """The guard that keeps this from firing six times a minute: a REACHABLE
    integration is re-probed at the 10 s floor and `register_family` replaces
    it wholesale every time. The prefix only moves when the rendered JSON
    does, so the comparison is on the specs and not on the event."""
    brain = realignable()
    brain.tools.register_family("music", [tool("roon_play", family="music")])
    await brain._realign_task
    before = dict(brain.realign)
    sealed = brain.aligned.tokens_after

    for _ in range(5):
        brain.tools.register_family("music", [tool("roon_play", family="music")])
    assert brain._realign_task.done()
    assert brain.realign == before, "no second realign was scheduled"
    assert brain.aligned.tokens_after == sealed


@pytest.mark.asyncio
async def test_a_withdrawal_moves_the_prefix_too():
    """A family that goes is the same shift in the other direction: the
    integration went unreachable and its tools left the head of the prompt.

    **What this line used to assert, and why it was not the invariant**
    (2026-09-25, reading task 104's `prompts/TOOLS.md` edit). It said
    `tokens_after <= with_music`: a smaller tool set cannot cost more tokens.
    That is true of the BASE count and false of the SEAL, and it passed at HEAD
    by coincidence -- `FakeCounter` charges one token per spec, so the two arms
    of this test are two bases one token apart, and at HEAD the withdrawn arm
    happened to land on 7512, an exact multiple of the 8-token test block, and
    was returned with no padding at all. Task 104's `+276` moved the whole
    prompt tree and the exact multiple moved with it, onto the arm that KEEPS
    the tool: with-music 7728 unpadded, withdrawn 7727 -> 7760. The withdrawal
    did not get worse; the comparison was reading one arm's luck.

    So the total is asserted against the aligner's own contract
    (`sealed_total`), which holds at every base, and the monotonicity is
    asserted where it is real: on `tokens_before`.
    """
    brain = realignable()
    brain.tools.register_family("music", [tool("roon_play", family="music")])
    await brain._realign_task
    with_music = brain.aligned.tokens_after
    base_with_music = brain.aligned.tokens_before

    brain._realign_after = 0.0
    brain.tools.withdraw_family("music")
    result = await brain._realign_task
    assert result["ran"] is True
    assert brain.aligned_tool_specs is not None
    assert "roon_play" not in [s["function"]["name"] for s in brain.aligned_tool_specs]

    # The seal was recomputed against the SMALLER tool set. This is the
    # quantity the old `<=` could not see: a realign that never re-counted
    # would keep the four-tool base and the four-tool total, and `<=` passes on
    # an unchanged total.
    assert brain.aligned.tokens_before == base_with_music - 1, (
        "the base is one token smaller, because one spec left the count")
    assert brain.aligned.tokens_after % 8 == 0, "still a whole block"
    # ... and it is the smallest block that base can reach, so a withdrawal
    # never buys a block it did not need.
    assert brain.aligned.tokens_after == sealed_total(brain.aligned.tokens_before, 8)
    # The honest form of the old line, and a real bound: a withdrawal can cost
    # at most the one boundary `ALIGN_HEAD` will not fit under, never more.
    # `sealed_total(b) <= block*ceil(b/block) + block*ceil(head/block)` and
    # `block*ceil(b/block)` is monotone, so this holds for every prompt tree.
    assert brain.aligned.tokens_after <= with_music + 8 * math.ceil(
        STUB_ALIGN_HEAD_TOKENS / 8), (
        f"withdrawing a family cost more than one ALIGN_HEAD's worth of "
        f"boundary: {with_music} -> {brain.aligned.tokens_after}")


# --------------------------------------------------------------------------
# ... and the log line that could not see any of the above (2026-09-25)
# --------------------------------------------------------------------------
#: The three alignment lines the LIVE brain wrote at its 04:04:01Z start,
#: `~/.local/state/hexapod/log/brain.log` (block 1,600, `ALIGN_HEAD` 34 real
#: tokens): `13688 -> 14400, 678 filler words`, `14527 -> 16000, 1439` and
#: `16785 -> 17600, 781`. All three land on the FIRST boundary above the base,
#: so all three read `skipped 0` -- and they read the same under this file's
#: 26-token stub header (28 under 383, 26 before it and since 384), which is
#: why the stub can stand in for the box here.
LIVE_BASES = ((13688, 14400), (14527, 16000), (16785, 17600))

#: The base the withdrawal test above lands on once task 104's `+276` has
#: moved the prompt tree, and the shape that produced the red. `block=8` is
#: smaller than `ALIGN_HEAD`, so the header cannot fit under FOUR boundaries
#: and the seal goes to the fifth: 7,727 -> 7,760, `skipped 4`.
FAILING_SHAPE = (7727, 8, 4)


def align_at(base_tokens: int, block: int, *, minimum: int = 0):
    """One alignment of a prefix counting exactly `base_tokens` stub tokens.

    The aligner's own logger, so `caplog` sees what the brain's log would.
    """
    text = " ".join(["word"] * base_tokens)
    return PrefixAligner(lambda t: len(t.split()), block=block).align(
        text, minimum=minimum)


def alignment_lines(caplog) -> list[tuple[int, str]]:
    """`(levelno, message)` for the alignment lines, rendered as logged."""
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name == "brain.context.align"]


def test_the_alignment_line_carries_the_block_and_the_boundaries_it_passed(caplog):
    """**The finding this closes.** `align.py` returned a seal and logged
    base, total, filler words and count -- and neither the block nor the
    boundary it passed, so `13412 -> 14400` and `14380 -> 16000` are the same
    shape of line and only arithmetic against a block size the line does not
    carry separates them. Tonight's landing was verified by PREDICTING the
    numbers and reading them back; the running process could not have told us,
    and a test was the only instrument that ever saw a boundary round the
    wrong way (`a23ebcb0`).

    Driven BOTH ways, because a marker that cannot be silent is not a marker:
    **4 on the shape that failed, 0 on all three of tonight's live lines.**
    """
    base, block, expect = FAILING_SHAPE
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        aligned = align_at(base, block)

    # the decision is the one the contract predicts, and this patch did not
    # touch it
    assert aligned.tokens_after == sealed_total(base, block) == 7760
    assert aligned.skipped == expect == 4
    assert aligned.block == block
    # ... and it is ON THE LINE, not merely on the object
    info = [m for lvl, m in alignment_lines(caplog) if lvl == logging.INFO]
    assert len(info) == 1
    assert "block 8" in info[0] and "skipped 4" in info[0], info[0]

    for live_base, live_seal in LIVE_BASES:
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="brain.context.align"):
            clean = align_at(live_base, 1600)
        assert clean.tokens_after == sealed_total(live_base, 1600) == live_seal
        assert clean.skipped == 0, f"{live_base} -> {clean.tokens_after}"
        assert clean.block == 1600
        line = [m for lvl, m in alignment_lines(caplog) if lvl == logging.INFO][0]
        assert f"{live_base} -> {live_seal} tokens" in line
        assert "block 1600" in line and "skipped 0" in line, line


def test_a_skipped_boundary_is_loud_and_says_what_to_trim(caplog):
    """A number nobody reads is not an instrument. `skipped > 0` costs a whole
    block of cached prefix on EVERY turn for as long as the prompt sits there
    (1,600 tokens on the box), so it is a WARNING, and it carries the
    actionable number: how far under the boundary the base sits, what
    `ALIGN_HEAD` costs, and how many tokens to TRIM to seal at the lower
    boundary instead.

    The trim is `base + ALIGN_HEAD + 1 - boundary`, which is the exact cut
    that puts the base at the largest value still sealing at `boundary`:
    7,727 - head (26 stub words since brief 384) = 7,701, and
    `sealed_total(7701, 8)` is 7,728.
    """
    #: 395 stage (ii): THE WARNING IS INVARIANT 14'S, block > ALIGN_HEAD, so it
    #: is driven at the box's own 1,600 here. `FAILING_SHAPE`'s block 8 sits
    #: under the stub's 26-token head -- the artefact regime invariant 14 names,
    #: and the one Gemma 4's 32-token block is really in -- where every base off
    #: a boundary skips and the aligner now says so at INFO, marked structural.
    base, block = 1599, 1600
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        aligned = align_at(base, block)

    warnings = [m for lvl, m in alignment_lines(caplog) if lvl >= logging.WARNING]
    assert len(warnings) == 1, alignment_lines(caplog)
    line = warnings[0]
    assert "SKIPPED 1 whole 1600-token block(s)" in line, line
    assert "the base counts 1599" in line, line
    assert "only 1 token(s) under the 1600 boundary" in line, line
    assert f"ALIGN_HEAD costs {STUB_ALIGN_HEAD_TOKENS} tokens" in line, line
    assert f"go to {aligned.tokens_after} instead" in line, line
    assert f"TRIM {STUB_ALIGN_HEAD_TOKENS} token(s)" in line, line
    assert "stop paying 1600 cached prefix tokens on every turn" in line, line
    # and the trim is not a slogan: it lands on the lower boundary
    assert sealed_total(base - STUB_ALIGN_HEAD_TOKENS, block) == 1600

    # the structural regime: the same skip, at INFO, named as structural
    caplog.clear()
    fbase, fblock, _ = FAILING_SHAPE
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        align_at(fbase, fblock)
    lines = alignment_lines(caplog)
    assert [m for lvl, m in lines if lvl >= logging.WARNING] == [], lines
    assert any("skipped 4" in m and "structural" in m for _, m in lines), lines

    # ... and it is SILENT on a clean landing. A guard that cannot be silent
    # is a guard nobody will read twice.
    for live_base, _seal in LIVE_BASES:
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="brain.context.align"):
            align_at(live_base, 1600)
        assert [m for lvl, m in alignment_lines(caplog) if lvl >= logging.WARNING] == []


def test_a_base_already_on_a_boundary_says_its_slack_is_zero(caplog):
    """`align.py`'s early return seals with **zero slack** -- the seal IS the
    base, so one token of prompt growth puts the base one above a boundary and
    the next seal pays `ALIGN_HEAD` and a whole block for it. It used to log
    "already a multiple of N; no filler added", which reads like the ideal
    case at the cliff edge.

    It still costs ONE token count, which is the other half of the contract:
    measuring the header here would be a second POST to the engine.
    """
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        aligned = align_at(16000, 1600)

    assert aligned.tokens_after == aligned.tokens_before == 16000
    assert aligned.filler_words == 0 and aligned.calls == 1
    assert aligned.slack == 0 and aligned.skipped == 0 and aligned.block == 1600
    line = [m for lvl, m in alignment_lines(caplog) if lvl == logging.INFO][0]
    assert "SLACK 0" in line and "costs a whole 1600-token block" in line, line
    assert [m for lvl, m in alignment_lines(caplog) if lvl >= logging.WARNING] == []

    # the padded branch reports the real thing: how far the base may grow
    # before the seal moves up. 14400 - 13688 - head - 1 (26 stub words
    # since brief 384 gave the header planning's sentence).
    padded = align_at(13688, 1600)
    assert STUB_ALIGN_HEAD_TOKENS == 26
    assert padded.slack == 14400 - 13688 - STUB_ALIGN_HEAD_TOKENS - 1 == 685


def test_a_caller_that_asked_for_a_floor_is_not_reported_as_a_skipped_boundary(caplog):
    """The one input that raises a seal for a reason that is NOT the header:
    `SessionHistory.seal` passes `minimum=base + want * block`
    (`history.py:1810`), so a seal a whole block above the base is that caller
    getting exactly what it asked for. `skipped` is measured against the
    LOWEST boundary this call could have reached -- the next multiple above
    the base, or the floor when the floor is higher -- so the history's every
    reseal does not shout.
    """
    floor = 13688 + 2 * 1600
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        aligned = align_at(13688, 1600, minimum=floor)

    assert aligned.tokens_after == 1600 * math.ceil(floor / 1600) == 17600
    assert aligned.tokens_after > sealed_total(13688, 1600), "the floor bound it"
    assert aligned.skipped == 0
    assert [m for lvl, m in alignment_lines(caplog) if lvl >= logging.WARNING] == []


def test_the_context_line_carries_the_block_and_both_seals_skipped_counts(caplog):
    """The second of the two lines. `assembly.py` prints base, total, padding
    and the two seals -- and had no block and no boundary either, and it is
    the line the brain writes at every start.

    Two seals means two chances to lose a block, so the line carries the sum
    and both halves.
    """
    asm = ContextAssembler(REPO / "prompts", block=8,
                           count_tokens=lambda t: len(t.split()))
    asm.set_prelude("Today is a Thursday and the kitchen light is on.")
    with caplog.at_level(logging.INFO, logger="brain.context.assembly"):
        aligned = asm.align()

    head = asm.bootstrap_aligned
    assert aligned.block == 8
    assert head.tokens_after % 8 == 0 and aligned.tokens_after % 8 == 0
    line = [r.getMessage() for r in caplog.records
            if r.name == "brain.context.assembly" and "context:" in r.getMessage()][0]
    # the sum AND the two halves, so a reader can see WHICH seal lost a block
    prelude_skipped = aligned.skipped - head.skipped
    assert prelude_skipped >= 0
    assert (f"block 8, skipped {aligned.skipped} "
            f"(bootstrap {head.skipped} + prelude {prelude_skipped})") in line, line
    assert f"slack {aligned.slack}" in line, line
    assert aligned.slack <= head.slack, "the bootstrap's own headroom bounds it"


@pytest.mark.asyncio
async def test_the_throttle_is_the_floor_between_two_realigns():
    """`BRAIN_TOOL_REALIGN_MIN_S`, 300 s by default. A flapping integration
    costs one realign and one warm turn per window, not one per probe -- and
    the delayed realign re-reads the registry when it runs, so a burst
    collapses into one."""
    assert Config.from_env({}).tool_realign_min_s == 300.0
    brain = realignable()
    slept: list[float] = []

    async def record(delay):
        slept.append(delay)

    original = asyncio.sleep
    asyncio.sleep = record  # type: ignore[assignment]
    try:
        brain.tools.register_family("music", [tool("roon_play", family="music")])
        await brain._realign_task
        assert slept == [], "the first one is not throttled"
        # the second lands inside the window
        brain.tools.register_family("lights", [tool("ha_light", family="lights")])
        await brain._realign_task
    finally:
        asyncio.sleep = original  # type: ignore[assignment]
    assert len(slept) == 1 and 0 < slept[0] <= 300.0
    assert brain.realign["throttled_s"] == pytest.approx(slept[0], abs=1e-3)
    # and it re-read the registry after the wait: both families are in the seal
    assert [s["function"]["name"] for s in brain.aligned_tool_specs] == [
        "camera", "ha_light", "roon_play", "web_fetch", "web_search"]


@pytest.mark.asyncio
async def test_the_knob_off_keeps_the_startup_seal():
    """`BRAIN_TOOL_REALIGN=0`: the brain keeps the seal it started with and
    accepts the drift, which costs one prefill of the moved region per turn.
    Nothing is scheduled, so nothing can go wrong in front of a person."""
    assert Config.from_env({"BRAIN_TOOL_REALIGN": "0"}).tool_realign is False
    brain = realignable(tool_realign=False)
    sealed = brain.aligned.tokens_after
    warmed = len(brain.gateway.requests)

    brain.tools.register_family("music", [tool("roon_play", family="music")])
    assert brain._realign_task is None
    assert brain.aligned.tokens_after == sealed
    assert len(brain.gateway.requests) == warmed


@pytest.mark.asyncio
async def test_a_realign_that_fails_keeps_the_prefix_the_brain_had():
    """Tier A went down between the probe and the realign. The old seal is
    still a real boundary of a real prompt; a half-applied one would not be."""
    brain = realignable()
    sealed = brain.aligned.tokens_after
    specs_before = brain.aligned_tool_specs

    def down(specs=None):
        raise httpx.ConnectError("no route to tier a")

    brain.prefix_token_counter = down  # type: ignore[method-assign]
    brain.tools.register_family("music", [tool("roon_play", family="music")])
    result = await brain._realign_task

    assert result["ok"] is False and "ConnectError" in result["error"]
    assert brain.aligned.tokens_after == sealed
    assert brain.aligned_tool_specs == specs_before
    assert brain.health()["realign"]["ok"] is False


@pytest.mark.asyncio
async def test_the_startup_registrations_do_not_each_schedule_a_realign():
    """`start()` subscribes AFTER `_align`, so the four core families are
    inside the seal that was just computed rather than four reasons to
    recompute it. Asserted here as the property: a brain that has not aligned
    schedules nothing, whatever the registry does."""
    brain = brain_with(WarmGateway())
    brain.tools = ToolRegistry()
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.tools.subscribe(brain._on_tools_changed)
    brain.tools.register_family("camera", [tool("camera", family="camera")])
    assert brain.aligned is None
    assert brain._realign_task is None


def test_every_family_this_process_registers_is_inside_the_startup_seal():
    """**Task 70 Part A.3.** The test above asserts the property a brain with
    no alignment has; this one asserts the ORDER `start()` puts its own
    registrations in, which is the thing that was wrong.

    `rest` (task 43 Part B.3) is a tool like any other and was registered
    BELOW `_align`, so the boot seal was counted with eight tools while the
    registry rendered nine (the brain's own log, 2026-09-22 02:31:56: "prefix
    aligned 12855 -> 14400 (8 tool(s) counted)", then "family rest registered
    ... scheduling a realign", then the same string counting 12,892 with
    nine). The realign that followed is what every region sealed in the
    meantime took a stale base from.

    Asserted on the source because `Brain.start()` cannot be driven here: it
    opens the store, builds the gateway and spends up to ten `/tokenize`
    POSTs on the live engine. `tests/contract/test_console_api.py` reads
    source for the same reason.
    """
    source = inspect.getsource(Brain.start)
    rest = source.index('self.tools.register_family("rest"')
    align = source.index("await self._align_at_boot()")  # 488 (3): off the loop
    subscribe = source.index("self.tools.subscribe(self._on_tools_changed)")
    gates = source.index("self.gates = GateStack(")
    assert gates < rest < align, (
        "the `rest` family is registered BEFORE the startup alignment, or the "
        "seal is a count of a prompt this process does not send")
    assert align < subscribe, (
        "and the subscription stays after it, or the four core families each "
        "schedule a realign of a prefix they are already counted in")


def test_a_watcher_that_raises_does_not_break_the_registry():
    """`register_family` is called from an integration probe's own task, and a
    mutation that failed because an observer did would leave the probe holding
    an exception it cannot act on."""
    registry = ToolRegistry()
    seen: list[str] = []

    def angry(family):
        seen.append(family)
        raise RuntimeError("no")

    unsubscribe = registry.subscribe(angry)
    registry.register_family("music", [tool("roon_play", family="music")])
    assert "roon_play" in registry
    assert seen == ["music"]
    unsubscribe()
    registry.withdraw_family("music")
    assert seen == ["music"], "unsubscribed"


# ==========================================================================
# The deferred warm (task 18, the planning session's ruling of 2026-09-07)
# ==========================================================================
#
# The engine-contention audit of Ryan's spoken sessions
# (`docs/results/18-mind-slice-2.md`) measured this call -- `warm`, tier a,
# **priority 0** -- straddling roughly half the replies' audio windows in
# every session, p50 3.5-4.7 s and up to 12.4 s, 76-77 a session, and immune
# to the yield rule for the reason that at the turn's own priority it is not
# ambient. The ruling: run it at the held priority, and let the speech hold
# DEFER it -- not skip it, not abort it -- until the last audio chunk.
#
# `tests/rules/test_yield.py` section 5c drives the same rule end to end
# against a real `ModelGateway` and a real reply's stream; these are the
# warm's own side of it.


def held_brain(gateway, *, held: bool = True):
    """A brain whose valve is a real `SpeechHold`, held or open."""
    from brain.scheduler.hold import SpeechHold

    hold = SpeechHold()
    brain = brain_with(gateway)
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    if held:
        hold.hold("first token of r1")
    return brain, hold


@pytest.mark.asyncio
async def test_a_warm_under_a_reply_is_deferred_and_not_issued():
    gateway = WarmGateway()
    brain, hold = held_brain(gateway)

    result = await brain.warm_prefix("reachy")

    assert result["deferred"] is True and result["ran"] is False
    assert gateway.requests == [], "never issued while the audio is going out"
    assert brain.warm_deferrals()["pending"] == ["reachy"]
    assert brain.warm_deferrals()["deferred"] == 1
    # A deferral is not a failure and must not leave `/health` warming for the
    # length of a conversation.
    assert brain.ready is True and brain.health()["status"] == "ok"
    assert brain.health()["prefix_warm_deferrals"]["pending"] == ["reachy"]
    assert hold.health()["release_waiters"] == 1


@pytest.mark.asyncio
async def test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out():
    gateway = WarmGateway()
    brain, hold = held_brain(gateway)
    for _ in range(4):
        await brain.warm_prefix("reachy")
    assert gateway.requests == []

    hold.release("audio.end")
    # A real sleep, not `sleep(0)`: TASK 46 ITEM 3 gave the warm its
    # prefix-cache probe, whose first `/metrics` reading is taken off the
    # event loop (`asyncio.to_thread`) BEFORE the request goes out, so the
    # resume is now a thread round trip rather than a handful of loop turns.
    # What this loop asserts -- one warm owed, not one per seal -- is
    # unchanged; only the budget it waits within is.
    #
    # TASK 97 C.2, 2026-09-24: THE LOOP NOW WAITS ON BOTH THINGS IT ASSERTS.
    # `gateway.requests` fills the moment `stream_turn` is CALLED; `brain.warm`
    # is only assigned in `warm_prefix`'s `finally`, several statements and one
    # `asyncio.wait` (`VoiceAdmission.run_warm` spawns `_issue` as its own
    # TASK) later. Breaking on the request alone therefore let the test read
    # `brain.warm` while it was still the DEFERRED dict, and `ok` is False on
    # that one: measured 12 failures in 3,000 runs at `:682`, every one of them
    # `assert brain.warm["ok"] is True` and none of them anything else. The
    # budget is unchanged (200 x 5 ms); only the predicate is, and a warm that
    # never completes still exhausts it and still fails the assertions below.
    #
    # The rate is condition-dependent, which is why it read as an intermittent
    # rather than as a bug: 7 of 768 (0.91 %) with the memcpy instrument under
    # 22 GB/s against 2 of 1,083 (0.18 %) at 25 and above, and 8 of 734
    # (1.09 %) with the GPU drawing 30 W or more against 4 of 2,266 (0.18 %)
    # below it. Task 97 Part C's mechanism -- the engine's decode taking the
    # unified pool's DRAM bandwidth -- does not CAUSE this; it widens the
    # window between the two events by about five-fold.
    for _ in range(200):
        await asyncio.sleep(0.005)
        if gateway.requests and brain.warm.get("ok") is True:
            break

    assert len(gateway.requests) == 1, "one warm owed, not one per seal"
    assert gateway.requests[0].priority == WARM_PRIORITY
    assert brain.warm_deferrals() == {**brain.warm_deferrals(), "resumed": 1,
                                      "dropped": 0, "pending": []}
    assert brain.warm["ok"] is True


@pytest.mark.asyncio
async def test_an_open_valve_warms_now_and_registers_nothing():
    """The unheld path is byte-for-byte what it was: no pending record, no
    release waiter, one request."""
    gateway = WarmGateway()
    brain, hold = held_brain(gateway, held=False)

    result = await brain.warm_prefix("reachy")

    assert result["ok"] is True and len(gateway.requests) == 1
    assert brain.warm_deferrals()["deferred"] == 0
    assert brain.warm_deferrals()["pending"] == []
    assert hold.health()["release_waiters"] == 0


@pytest.mark.asyncio
async def test_a_brain_with_no_valve_at_all_warms_as_it_always_did():
    """Every brain built outside the lifespan -- the benches, most tests --
    has neither scheduler nor mind; its independent onset guard is quiet."""
    gateway = WarmGateway()
    brain = brain_with(gateway)
    assert brain._speech_hold().held() is False
    assert (await brain.warm_prefix())["ok"] is True
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_a_reply_that_starts_between_the_check_and_the_call_defers_too():
    """The gateway's own check is the one that cannot be forgotten. A warm
    that was issued a moment before the first token is refused there, and the
    refusal is a deferral rather than a failed warm."""
    from brain.gateway import AmbientHeld

    gateway = WarmGateway(fail=AmbientHeld("the robot is speaking", tier="a",
                                           priority=1, consumer="warm"))
    brain, hold = held_brain(gateway, held=False)

    hold.hold("first token of r1")
    # the valve went up after `_defer_warm` had already said "not held"
    brain._warm_loop = asyncio.get_running_loop()
    result = await brain.warm_prefix("reachy", resumed=True)

    assert result["deferred"] is True and "error" not in result
    assert brain.warm_deferrals()["pending"] == ["reachy"], "owed, not lost"


@pytest.mark.asyncio
async def test_an_aborted_warm_is_not_a_failed_one():
    """A person spoke while the warm was decoding: the turn path took the
    slot back and the turn's own prefill warms the same prefix."""
    from brain.gateway import AmbientAborted

    gateway = WarmGateway(fail=AmbientAborted("aborted for voice", tier="a",
                                              priority=1, consumer="warm"))
    brain, _hold = held_brain(gateway, held=False)

    result = await brain.warm_prefix("reachy")

    assert result["aborted"] is True and "error" not in result
    assert result["ok"] is False and brain.ready is True
    assert brain.warm_deferrals()["pending"] == [], "nothing to retry"


# --------------------------------------------------------------------------
# task 40, 2026-09-17: the alignment counts the prompt the turn THINKS with
# --------------------------------------------------------------------------

#: The reasoning preamble this model's chat template renders at the HEAD of
#: the system message when `enable_thinking` is true -- "Reasoning effort is
#: set to xhigh. Please think carefully through the task, ..." -- measured on
#: gx10-1 at 2026-09-17 22:17:54Z through Tier A's own `/tokenize`, constant
#: over a 40-word and an 8,900-token system message. **38, not the 36 first
#: reported**: 36 is the net shift of a generation-prompted turn, which also
#: drops two tokens because `<think>\n\n</think>\n\n` becomes `<think>\n`.
#: This is a shift and not a constant both counts carry -- with the flag off
#: the line does not exist at all.
PREAMBLE_TOKENS = 38

#: The live block size, so the arithmetic in this test is the arithmetic on
#: the box: 38 is not a multiple of 800, so a prefix aligned without the
#: preamble lands 38 tokens inside a block and the seal buys nothing.
BLOCK = 800


def tokenize_stub(monkeypatch, bodies: list[dict]) -> None:
    """A `/tokenize` that models the template: words, one token per tool, and
    the reasoning preamble when the flag is on. It is the template fact and
    nothing else -- the point of the test is that the counter's body decides
    which of the two prompts is counted.

    **This stub ACCEPTS the system-only form**, which is the counter's primary
    path and the one every engine before task 28 took. Qwen3.8-Flash-Next does
    not: it answers 400, the counter falls back to an empty user turn and a
    calibrated overhead, and that overhead cancels the preamble exactly --
    measured, and asserted below in
    `test_this_engines_400_fallback_absorbs_the_preamble`.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "prompt" in body:  # BRIEF 417: the calibration's plain form, no wrapper here
            return httpx.Response(200, json={"count": len(str(body["prompt"]).split())})
        count = len(str(body["messages"][0]["content"]).split())
        count += len(body.get("tools") or [])
        if body["chat_template_kwargs"]["enable_thinking"]:
            count += PREAMBLE_TOKENS
        return httpx.Response(200, json={"count": count})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda *a, **kw: real_client(*a, **{**kw, "transport": transport}),
    )


#: Task 97 D.3: the one shape in this file that cannot take `OFFLINE_TIER_A`.
#: `thinking_brain` aligns through the REAL `tier_a_counter`, and `Brain.start`
#: leaves `aligned` at None when there is no Tier A URL at all, so an empty
#: string turns the alignment tests into no-ops that still pass their first
#: assertion. The counter here runs against `tokenize_stub`'s
#: `httpx.MockTransport`, which resolves nothing and opens no socket, so the
#: URL only has to be a URL. It is deliberately NOT loopback: if the stub is
#: ever removed, the guard refuses it by the non-loopback rule rather than
#: letting it dial something real.
STUB_TIER_A = "http://tier-a.test"


def thinking_brain(monkeypatch, bodies: list[dict], **cfg) -> Brain:
    """A brain aligned through the REAL `tier_a_counter`, against that stub."""
    tokenize_stub(monkeypatch, bodies)
    cfg.setdefault("tier_a_url", STUB_TIER_A)
    brain = brain_with(WarmGateway(), **cfg)
    brain.tools = registry_out_of_order()
    brain.block_size = BlockSize(BLOCK, "env", "the live block, for the arithmetic")
    brain.assembler = ContextAssembler(REPO / "prompts", block=BLOCK,
                                       count_tokens=lambda t: len(t.split()))
    return brain


def _sent_count(brain: Brain, *, thinking: bool) -> int:
    """The sealed prefix, counted the way the TURN will be sent."""
    counter = tier_a_counter(brain.config.tier_a_url, brain.config.tier_a_model,
                             tools=brain.warm_tool_specs(), enable_thinking=thinking)
    return counter(brain.assembler.prefix)


def test_the_alignment_counts_the_prompt_the_turn_thinks_with(monkeypatch):
    """**The second edit that had to travel with the first** (task 40).

    `enable_thinking` prepends a +38-token preamble at the head of the system
    message, exactly where task 12 found the tool definitions. So a prefix
    sealed on a count taken with the flag off, and then SENT with it on, is 38
    tokens longer than the boundary it was padded to: all 12,000 aligned
    prefix tokens shift and every cached block below the seal is missed.

    **On an engine that answers the system-only form**, which this stub does
    and gx10-1's does not -- see the next test for what actually happens
    there, and say the difference rather than letting this test imply the
    boundary moved on the box.

    The assertion is deliberately not "the aligner was told the right thing"
    -- it is the count of the prompt the engine will receive, taken through a
    counter built independently of the one the alignment used.
    """
    bodies: list[dict] = []
    brain = thinking_brain(monkeypatch, bodies, thinking=True)
    assert brain.config.thinking is True, "the knob turned on (off by default since 516)"
    brain._align()
    aligned_bodies = list(bodies)

    assert brain.aligned is not None, "the alignment ran"
    assert aligned_bodies, "and it went through /tokenize"

    # The assertion that matters, first: the prompt the engine will receive,
    # counted through a counter this alignment never touched.
    sent = _sent_count(brain, thinking=True)
    assert sent % BLOCK == 0, (
        f"the sealed prefix is {sent % BLOCK} tokens past its {BLOCK}-token "
        f"block boundary as the turn sends it ({sent} tokens): the aligner "
        f"counted a prompt the engine will not receive")
    # BRIEF 417: no count is sent system-only now, so EVERY engine takes the
    # calibrated path, and its overhead is measured through the same flag:
    # the preamble cancels here exactly as it does on gx10-1
    # (`test_this_engines_400_fallback_absorbs_the_preamble`). Before 417
    # this stub accepted the system-only form and the difference was
    # PREAMBLE_TOKENS; the seal stays on the count either way.
    assert sent - _sent_count(brain, thinking=False) == 0
    assert brain.aligned.tokens_after == sent, "the seal is that same count"
    assert {b["chat_template_kwargs"]["enable_thinking"] for b in aligned_bodies
            if "messages" in b} == {True}, (
        "every count the alignment took was of the thinking prompt")


def test_turning_thinking_off_puts_the_alignment_back_where_it_was(monkeypatch):
    """The knob travels both ways: `BRAIN_THINKING=0` is the pre-task-40
    brain, and its aligner counts the no-preamble prompt, because that is the
    one its turns send."""
    bodies: list[dict] = []
    brain = thinking_brain(monkeypatch, bodies, thinking=False)
    brain._align()
    aligned_bodies = list(bodies)

    assert {b["chat_template_kwargs"]["enable_thinking"] for b in aligned_bodies
            if "messages" in b} == {False}
    sent = _sent_count(brain, thinking=False)
    assert sent % BLOCK == 0 and brain.aligned.tokens_after == sent


def test_the_knob_defaults_off_and_the_budget_is_the_measured_one():
    """`BRAIN_THINKING` / `BRAIN_THINKING_BUDGET`, read like every neighbour.

    BRIEF 516: off when unset (the live child runs `BRAIN_THINKING=0`, and
    515 found the thinking preamble moves the sealed prefix).

    21 is 20 reasoning tokens at the 20.83 tok/s measured on 2026-09-17, which
    is ~0.96 s -- Ryan's "1 s or something to that effect" -- and
    `reasoning_tokens = budget - 1` held on every budgeted run.
    """
    from brain.turn.engine import DEFAULT_THINKING_BUDGET

    assert Config.from_env({}).thinking is False
    assert Config.from_env({"BRAIN_THINKING": "1"}).thinking is True
    assert Config.from_env({}).thinking_budget == DEFAULT_THINKING_BUDGET == 21
    assert Config.from_env({"BRAIN_THINKING": "0"}).thinking is False
    assert Config.from_env({"BRAIN_THINKING": "false"}).thinking is False
    assert Config.from_env({"BRAIN_THINKING_BUDGET": "42"}).thinking_budget == 42


def test_the_warm_the_aligner_and_the_turn_send_one_prompt(monkeypatch):
    """Three readers of one field (`Config.thinking`), asserted together
    because the fault is any two of them disagreeing: a warm that caches a
    prompt the turn does not send is task 12 Part E finding 2 (`cached 0`,
    7,366 ms), and an aligner that pads a prompt the turn does not send is the
    same fault one field over.
    """
    bodies: list[dict] = []
    brain = thinking_brain(monkeypatch, bodies)
    brain._align()
    engine = RunEngine(store=None, gateway=brain.gateway,
                       thinking=brain.config.thinking,
                       thinking_budget=brain.config.thinking_budget)

    asyncio.run(brain.warm_prefix())
    warm = brain.gateway.requests[-1]

    assert {b["chat_template_kwargs"]["enable_thinking"] for b in bodies
            if "messages" in b} == {engine.thinking}
    assert warm.thinking is engine.thinking is False  # BRIEF 516: off by default
    assert engine.thinking_budget == 21


def test_health_reports_the_thinking_the_process_is_actually_sending(monkeypatch):
    """A knob only a restart can move is read off the running process.

    Same rule as `decode_pacing` (task 11's addendum: a flipped knob must be
    readable from the process, not inferred from a turn), and it matters more
    here because this one changes the templated prompt: "the tree says nothing
    about the process" (`CLAUDE.md`, task 34). So the field is the ENGINE's
    values where there is an engine, and the config's only before `start()`.
    """
    bodies: list[dict] = []
    brain = thinking_brain(monkeypatch, bodies, thinking=True)
    assert brain.health()["thinking"] == {"enabled": True, "budget": 21}

    # A process built with the knob turned down reports what IT sends, even
    # though this Config still says otherwise.
    brain.engine = RunEngine(store=None, gateway=brain.gateway,
                             thinking=False, thinking_budget=8)
    assert brain.config.thinking is True
    assert brain.health()["thinking"] == {"enabled": False, "budget": 8}, (
        "the engine's values, not the config object's")


def test_this_engines_400_fallback_absorbs_the_preamble(monkeypatch):
    """**Measured on gx10-1, 2026-09-17 22:18:39Z, and it refutes the obvious
    reading of the test above.**

    Qwen3.8-Flash-Next answers 400 "No user query found in messages" to the
    system-only form, so the live counter takes task 28's fallback: an empty
    user turn, and a constant overhead calibrated against the plain `prompt`
    form. That calibration goes through the SAME `enable_thinking`, so the
    preamble is inside both terms and cancels:

        thinking=False   chat(probe) 20, plain 10 -> overhead 10, count 10
        thinking=True    chat(probe) 58, plain 10 -> overhead 48, count 10

    So on this box the flag changes no count, moves no padding and re-seals
    nothing; it is passed because it is the prompt the turn actually sends,
    which is what makes the count right on an engine that does not 400. What
    the flag does move here is the REAL prompt -- the prefix sits 38 tokens
    further in, so the seal lands 48 tokens past a block boundary where it
    used to land 10 past one. That is a bounded one-block cost the aligner
    cannot see, and a separate piece of work.
    """
    bodies: list[dict] = []
    wrapper = 10  # system wrapper + the empty user turn, as measured

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "prompt" in body:  # the plain form the calibration compares against
            return httpx.Response(200, json={"count": len(str(body["prompt"]).split())})
        messages = body["messages"]
        if len(messages) == 1:  # system-only: what this engine refuses
            return httpx.Response(400, json={"message": "No user query found in messages."})
        count = len(str(messages[0]["content"]).split()) + wrapper
        if body["chat_template_kwargs"]["enable_thinking"]:
            count += PREAMBLE_TOKENS
        return httpx.Response(200, json={"count": count})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda *a, **kw: real_client(*a, **{**kw, "transport": transport}),
    )

    text = "one two three"
    thinking = tier_a_counter("http://tier-a", "tier-a", enable_thinking=True)(text)
    plain = tier_a_counter("http://tier-a", "tier-a", enable_thinking=False)(text)

    assert {b["chat_template_kwargs"]["enable_thinking"] for b in bodies
            if "messages" in b} == {True, False}, "both flags really went out"
    assert thinking == plain == 3, (
        "the fallback's calibrated overhead is measured through the same flag, "
        "so the preamble is in both terms and cancels")


# --------------------------------------------------------------------------
# TASK 46 INSTRUMENT B: the warm's prompt and the turn's, as one hash
# --------------------------------------------------------------------------


def read_only_tool(name: str, *, family: str = "core") -> Tool:
    return Tool(name=name, description=f"{name} reads.", parameters={"type": "object",
                "properties": {}}, executor=_noop, family=family, read_only=True)


def test_the_warm_the_turn_AND_a_read_only_turn_all_hash_to_one_prompt():
    """**Task 46 instrument B, both writers against one recipe.**

    "The warm caches the prompt the turn sends" has been asserted on this box
    four times and MEASURED never: the evidence was always `cached_tokens` on
    the turn after it, which is an inference through the engine's block
    allocator and took six readings to answer once. A hash of the rendered
    prompt head answers it in one comparison, so this test is the shape of that
    comparison: the warm's own row (`app.py:warm_prefix`, `/health.prefix_warm`)
    against the row the gateway writes for the turn's call
    (`gateway/ledger.py:LedgerRow.system_sha`) -- two writers, ONE key and ONE
    digest, both out of `brain/row_keys.py`.

    **THE NEGATIVE HALF WAS THE POINT OF THIS TEST UNTIL TASK 177 REMOVED ITS
    SUBJECT, and the digest still does the work.** A `Turn.read_only` turn
    used to be rendered the registry's read-only SUBSET, and since this
    model's template puts the tool definitions at the head of the system
    message it genuinely diverged at the top and HAD to hash differently.
    Ryan's decision 70 ("Show the full list") ended the subset -- that
    divergence was costing the robot's own turns the whole of his resident
    prefix, 5.8 s against 0.8 s (results 172) -- so the three digests are now
    ONE, which is the landing's own instrument: if 177 had widened the offer
    and left anything else differing at the head, this equality would fail.

    The digest's sensitivity is kept by `test_the_digest_sees_a_tool_list_change`
    below, which changes the rendered list and watches the hash move: a
    digest that could not see that would call every warm equal to every turn
    and quietly certify task 12 Part E's fault (`cached 0`, TTFT 7,366 ms) as
    a match.
    """
    from brain.gateway.gateway import _Call
    from brain.row_keys import SYSTEM_SHA
    from brain.turn.turns import Run, Turn

    registry = ToolRegistry()
    registry.register_family("core", [tool("camera"), read_only_tool("recall")])
    gateway = WarmGateway()
    brain = brain_with(gateway)
    brain.tools = registry

    asyncio.run(brain.warm_prefix(session_id="s-hash"))
    warm_sha = brain.warm[SYSTEM_SHA]
    assert warm_sha is not None and brain.warm["ok"] is True

    engine = RunEngine(store=None, gateway=gateway, assembler=brain.assembler,
                       tools=registry)

    def turn_sha(*, read_only: bool) -> str | None:
        turn = Turn(text=WARM_TEXT, session_id="s-hash", read_only=read_only)
        run = Run(run_id="r-hash", session_id="s-hash", turn=turn, generation=0,
                  started_at=0.0)
        run.tool_specs = engine._tool_specs(run)
        # The production writer, on the request the engine really builds.
        return _Call("stream_turn", engine._request_for(run)).row(None).system_sha

    assert turn_sha(read_only=False) == warm_sha, (
        "one assembler state, one prompt head: the warm cached what the turn sends"
    )
    #: TASK 177: the robot's own turn shares his prompt head, which is the
    #: whole point of decision 70 and the thing results 172 measured the cost
    #: of. Equality here is the landing's instrument, not a weakening: see the
    #: sensitivity arm below.
    #: **BRIEF 512 MOVED THIS FROM A DIGEST TO THE PREFIX ITSELF.** A
    #: read-only turn's directive now opens on the line naming the tools the
    #: registry would refuse, and the digest hashes the whole system message,
    #: directive included -- so the honest assertion is the one the cache
    #: reads: the same tools, and his system text as the read-only turn's
    #: LEADING text, the line only past it (the tail).
    def request(*, read_only: bool):
        turn = Turn(text=WARM_TEXT, session_id="s-hash", read_only=read_only)
        run = Run(run_id="r-hash", session_id="s-hash", turn=turn, generation=0,
                  started_at=0.0)
        run.tool_specs = engine._tool_specs(run)
        return engine._request_for(run)

    def system_of(req) -> str:
        return next(m["content"] for m in req.messages if m.get("role") == "system")

    own, his = request(read_only=True), request(read_only=False)
    assert own.tools == his.tools, (
        "since task 177 a read_only turn is offered the same tools")
    assert system_of(own).startswith(system_of(his)), (
        "a read_only turn must share the warm's prefix; its line is tail only")
    assert "camera" in system_of(own)[len(system_of(his)):]

    #: **THE SENSITIVITY ARM, because three equalities in a row is exactly the
    #: shape of a digest that cannot see anything.** Withdraw a family and the
    #: rendered list changes; the hash must move. Without this, a `system_sha`
    #: that returned a constant would pass every assertion above.
    registry.withdraw_family("core")
    registry.register_family("core", [tool("camera")])
    assert turn_sha(read_only=False) != warm_sha, (
        "the digest did not see the tool list change"
    )
