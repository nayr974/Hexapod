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

The gateway is stubbed here; the cost of the real warm turn against live
Tier A is a measurement, recorded in
`docs/results/10-turn-latency-and-hardening.md` A3 and `bench/10/partA/`, and
the Part E numbers in `docs/results/12-brain-slice-3.md` and `bench/12/partE/`.
"""

from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace

import pytest
from brain.app import WARM_TEXT, Brain, Config
from brain.context import ContextAssembler
from brain.gateway import EngineError, UsageDelta
from brain.tools import ToolRegistry
from brain.tools.registry import Tool
from brain.turn.engine import RunEngine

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
async def test_the_warm_turn_is_one_short_priority_zero_turn_on_the_prefix():
    gateway = WarmGateway()
    brain = brain_with(gateway)
    result = await brain.warm_prefix()

    assert len(gateway.requests) == 1, "one synthetic turn, not a loop"
    req = gateway.requests[0]
    assert req.tier == "a" and req.priority == 0 and req.thinking is False
    assert req.max_tokens == 8
    assert req.tags == {"consumer": "warm"}
    # the assembler's own messages, so the aligned prefix is what Tier A caches
    assert [m["role"] for m in req.messages] == ["system", "user"]
    assert req.messages[0]["content"] == brain.assembler.prefix
    assert req.messages[1]["content"].endswith(WARM_TEXT)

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
    assert len(gateway.requests) == 1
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
