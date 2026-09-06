"""deep_think: one Tier A call, thinking on, priority 0, a deadline, no tools.

Task 12 Part C.2, `REWRITE-PLAN.md:473-474`, `docs/rules/tools.md` section 4.
What is asserted here is the four things the port note says had to be decided
rather than carried -- the tier, the priority, the deadline knob and the token
budget -- plus the no-recursion property, which in RRRobot fell out of the
family split and here has to be a fact about the request.

Offline: the gateway is a double that records its request.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.gateway import Completion, Usage
from brain.tools import ToolContext, ToolRegistry
from brain.tools import deep_think as deep_think_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio


class ScriptedGateway:
    def __init__(self, text: str = "Because the premise is false.", error=None) -> None:
        self.text = text
        self.error = error
        self.requests: list[object] = []

    async def complete(self, req):
        self.requests.append(req)
        if self.error is not None:
            raise self.error
        return Completion(
            text=self.text,
            usage=Usage(prompt_tokens=80, cached_tokens=0, completion_tokens=400),
            finish_reason="stop",
        )


def build(**overrides):
    cfg = dataclasses.replace(ToolsConfig.from_env({}), **overrides)
    return deep_think_tool.build(cfg)[0], cfg


async def run(tool, arguments, gateway):
    return await tool.executor(arguments, ToolContext(gateway=gateway, run_id="r1"))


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
    """`docs/rules/tools.md` section 2: the placeholder is a prompt rule."""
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


async def test_the_call_is_tier_a_priority_zero_thinking_with_the_knobs():
    gateway = ScriptedGateway()
    tool, cfg = build(deep_think_deadline_s=33.0, deep_think_max_tokens=1234)
    result = await run(tool, {"question": "Is the halting problem relevant here?"}, gateway)
    assert result == {"ok": True, "answer": "Because the premise is false."}
    req = gateway.requests[0]
    assert req.tier == "a"
    assert req.priority == 0
    assert req.thinking is True
    assert req.deadline_s == 33.0
    assert req.max_tokens == 1234
    assert cfg.deep_think_deadline_s == 33.0


async def test_the_reasoning_call_is_offered_no_tools_so_it_cannot_recurse():
    """`deep_think.py:20-21`: in RRRobot no-recursion came free from the family
    split. With one flat registry it is this: `complete` carries no tools."""
    gateway = ScriptedGateway()
    tool, _ = build()
    await run(tool, {"question": "why"}, gateway)
    assert getattr(gateway.requests[0], "tools", None) is None


async def test_the_question_is_the_only_user_message():
    gateway = ScriptedGateway()
    tool, _ = build()
    await run(tool, {"question": "  Why is the sky blue?  "}, gateway)
    messages = gateway.requests[0].messages
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"] == deep_think_tool.SYSTEM
    assert messages[1]["content"] == "Why is the sky blue?"


@pytest.mark.parametrize(
    ("arguments", "gateway", "expected"),
    [
        ({}, ScriptedGateway(), "question is required"),
        ({"question": "   "}, ScriptedGateway(), "question is required"),
        ({"question": "x"}, ScriptedGateway(text="  "), "empty reasoning"),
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


async def test_no_gateway_is_a_result_body():
    tool, _ = build()
    result = await tool.executor({"question": "x"}, ToolContext(gateway=None))
    assert result == {"ok": False, "error": "deep_think unavailable (no model gateway)"}


async def test_a_bad_question_never_reaches_the_engine():
    gateway = ScriptedGateway()
    tool, _ = build()
    await run(tool, {}, gateway)
    assert gateway.requests == []


async def test_the_registry_timeout_is_the_backstop_over_the_deadline():
    """`docs/rules/tools.md` T3: RRRobot's `deep_think` has no timeout at all."""
    tool, _ = build(deep_think_deadline_s=20.0)
    assert tool.timeout_s == 23.0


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
