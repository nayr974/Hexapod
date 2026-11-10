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
* `config.py`    `ToolsConfig`: every `BRAIN_*` knob the five families read,
                 with the defaults and the reason each one has the value it
                 has (task 12 Part C).
* `families.py`  `register_core_families(registry, store=, gateway=,
                 config=)`: the one wiring point, RRRobot's
                 `build_registry` (`tools/__init__.py:16-25`) without the
                 router. Returns the family names it registered.
* `camera.py`    one frame on demand, downscaled to 640 px, described by
                 **Tier B** -- the vision model the plan gives the scene gist
                 (`REWRITE-PLAN.md:637`) -- or by Tier A when the call asks
                 for `detail`. The tool returns the description.
* `deep_think.py` one Tier A call with thinking on, priority 0, a deadline
                 from a knob, behind the model's own spoken placeholder.
* `memory.py`    `remember_fact`, `mark_moment`, `note_curiosity`: the
                 model's three writes into the store.
* `web.py`       `web_search` (ddgs, no key) and `web_fetch`, both
                 read-only.

The loop that consumes these lives in `brain.turn.engine` -- the plan makes it
engine-driven (`REWRITE-PLAN.md:431-432`) and there is exactly one of it, which
is the first discrepancy `docs/rules/archive/tools-rrrobot-2026-09-06.md` records
against RRRobot (T1).
"""

from __future__ import annotations

from .config import CORE_FAMILIES, ToolsConfig
from .families import build_core_families, register_core_families
from .registry import (
    DEFAULT_FAMILY,
    DEFAULT_PLACEHOLDER,
    DEFAULT_TOOL_TIMEOUT_S,
    SLOW_TOOL_S,
    UNKNOWN_ARGUMENT,
    UNKNOWN_TOOL,
    Executor,
    Tool,
    ToolContext,
    ToolRegistry,
    ToolResult,
    error_result,
    parse_arguments,
    unknown_arguments,
)

__all__ = [
    "CORE_FAMILIES",
    "DEFAULT_FAMILY",
    "DEFAULT_PLACEHOLDER",
    "DEFAULT_TOOL_TIMEOUT_S",
    "SLOW_TOOL_S",
    "UNKNOWN_ARGUMENT",
    "UNKNOWN_TOOL",
    "Executor",
    "Tool",
    "ToolContext",
    "ToolRegistry",
    "ToolResult",
    "ToolsConfig",
    "build_core_families",
    "error_result",
    "parse_arguments",
    "register_core_families",
    "unknown_arguments",
]
