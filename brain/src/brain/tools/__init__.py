"""The brain's tools: one registry, one loop, families that come and go.

    from brain.tools import Tool, ToolContext, ToolRegistry

    async def echo(args, ctx):
        return {"said": args["text"]}

    registry = ToolRegistry()
    registry.register_family("demo", [
        Tool(name="echo", description="Say it back.", family="demo",
             parameters={"type": "object",
                         "properties": {"text": {"type": "string"}},
                         "required": ["text"], "additionalProperties": False},
             executor=echo, timeout_s=2.0, read_only=True),
    ])
    engine = RunEngine(store=store, gateway=gateway, tools=registry)

Layout:

* `registry.py`  `Tool`, `ToolResult`, `ToolContext`, `ToolRegistry`: the
                 OpenAI function definitions, the per-tool timeout, the
                 families integrations register and withdraw at runtime, and
                 the rule that an executor's failure is a result string.

The loop that consumes these lives in `brain.turn.engine` -- the plan makes it
engine-driven (`REWRITE-PLAN.md:431-432`) and there is exactly one of it, which
is the first discrepancy `docs/rules/tools.md` records against RRRobot (T1).
"""

from __future__ import annotations

from .registry import (
    DEFAULT_FAMILY,
    DEFAULT_TOOL_TIMEOUT_S,
    UNKNOWN_TOOL,
    Executor,
    Tool,
    ToolContext,
    ToolRegistry,
    ToolResult,
    error_result,
    parse_arguments,
)

__all__ = [
    "DEFAULT_FAMILY",
    "DEFAULT_TOOL_TIMEOUT_S",
    "UNKNOWN_TOOL",
    "Executor",
    "Tool",
    "ToolContext",
    "ToolRegistry",
    "ToolResult",
    "error_result",
    "parse_arguments",
]
