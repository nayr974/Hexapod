"""deep_think: one Tier A call with thinking on and a bigger budget.

Task 12 Part C.2, `REWRITE-PLAN.md:473-474` ("`deep_think` becomes a Tier A
call with thinking enabled and a larger budget, behind the same spoken
placeholder") and `docs/rules/tools.md` section 4 (port note: **re-derive**).

What carries from RRRobot's `deep_think.py`:

* the name and the one-string `question` schema (`deep_think.py:53-59`),
* the `_SYSTEM` prompt **verbatim** (`deep_think.py:24-28`): "Return ONLY a
  clear, considered answer or line of reasoning the robot can relay -- no
  preamble, no meta-commentary about thinking",
* the error shapes: an empty question, an empty answer ("empty reasoning"),
  and any failure as `{"ok": false, "error": ...}` rather than an exception,
* and the spoken placeholder, which is a **prompt rule** and not code
  (`docs/rules/tools.md` section 2, last-but-two row; `AGENTS.md:162`).

What is new, and had to be decided here rather than carried:

* **Tier A, not a fresh Claude Opus one-shot.** The router, `MODEL_ID_OPUS`
  and the whole Claude CLI go with `REWRITE-PLAN.md:502-503`.
* **`priority=0`** (task 12 Part C.2). A turn is blocked on this call and the
  robot has already said "let me think about that properly" out loud; the
  admission queue must not put it behind a nightly job.
* **A deadline, from `BRAIN_DEEP_THINK_DEADLINE_S`.** RRRobot's `deep_think`
  has no timeout at all (`docs/rules/tools.md` T3), so a stuck reasoner could
  only be ended by the 120 s run watchdog.
* **`max_tokens` from `BRAIN_DEEP_THINK_MAX_TOKENS`** (default 2048 against
  the turn's own 512). On vLLM the thinking tokens come out of the same
  budget, so this is the reasoning *and* the answer.
* **No recursion, explicitly.** In RRRobot it fell out of the family split
  (`deep_think.py:20-21`: "`families={\"openai\"}` ONLY, so the Opus reasoner
  ... does NOT get it -> no recursion, for free"). With one flat registry that
  property has to be built: this executor calls `gateway.complete`, which
  offers **no tools at all**, so the reasoning call cannot call anything --
  including itself.

**Where the spoken placeholder comes from.** The engine already has the
mechanism and no hook is needed: the model emits one short line of visible
text *before* the tool call, and `brain.turn.engine._consume` flushes the
held head as speech the moment a `tool_call` delta arrives
(`engine.py:1269-1279`, carrying RRRobot's `engine.py:1198-1206`, "A tool call
means this is a WORKING turn ... flush it as speech NOW"). What is missing is
only the instruction to the model, and that is `prompts/TOOLS.md`, rewritten
in this part. So the placeholder is a prompt rule with an engine that already
honours it, not a string this tool returns.

**Not read-only.** It writes nothing, but `read_only` is "safe for the
inner-voice proposer's surface", and the proposer escalating every stray
thought to a priority-0 thinking call on the voice tier is exactly what
RRRobot's family split prevented.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from .config import ToolsConfig
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "deep_think"

#: `deep_think.py:24-28`, verbatim.
SYSTEM = (
    "Return ONLY a clear, considered answer or line of reasoning the robot "
    "can relay -- no preamble, no meta-commentary about thinking."
)

#: `deep_think.py:53-57`, re-derived: the sentence naming a "slower, more
#: capable model that can use tools (memory, web)" is not true here -- the
#: reasoning call is offered no tools, by design (see the module docstring) --
#: so it is replaced. The placeholder instruction and "NOT routine turns"
#: carry, because they are what keep the tool off ordinary turns.
DESCRIPTION = (
    "Think a hard question through properly: one slow, deliberate pass with "
    "reasoning switched on and room to use it. For genuinely difficult "
    "reasoning, planning or nuanced judgment -- NOT routine turns. It takes a "
    "few seconds, so say a short 'let me think about that properly' first. "
    "Returns a considered answer to weave into your own reply."
)

PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "question": {
            "type": "string",
            "description": "The hard question, stated in full and on its own.",
        }
    },
    "required": ["question"],
    "additionalProperties": False,
}


def build(config: ToolsConfig) -> list[Tool]:
    """The deep_think family: one tool."""
    from ..gateway import CompletionRequest

    async def deep_think(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        question = str(arguments.get("question") or "").strip()
        if not question:
            # `deep_think.py:33-34`, verbatim.
            return {"ok": False, "error": "question is required"}
        if ctx.gateway is None:
            # `deep_think.py:36`, re-worded for the tier that replaced Opus.
            return {"ok": False, "error": "deep_think unavailable (no model gateway)"}
        try:
            completion = await ctx.gateway.complete(
                CompletionRequest(
                    tier="a",
                    priority=0,
                    deadline_s=config.deep_think_deadline_s,
                    thinking=True,
                    messages=[
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": question},
                    ],
                    max_tokens=config.deep_think_max_tokens,
                    tags={"tool": "deep_think"},
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - `deep_think.py:49-51`
            log.warning("deep_think failed", exc_info=True)
            return {"ok": False, "error": f"deep_think failed: {type(exc).__name__}: {exc}"}
        answer = (completion.text or "").strip()
        if not answer:
            # `deep_think.py:47`, verbatim. A thinking call that spends its
            # whole budget on reasoning and emits no answer lands here, which
            # is why the budget is a knob.
            return {"ok": False, "error": "empty reasoning"}
        return {"ok": True, "answer": answer}

    return [
        Tool(
            name="deep_think",
            description=DESCRIPTION,
            parameters=PARAMETERS,
            executor=deep_think,
            #: The gateway's own deadline ends the call; this is the backstop.
            timeout_s=config.deep_think_deadline_s + 3.0,
            family=FAMILY,
            read_only=False,
        )
    ]
