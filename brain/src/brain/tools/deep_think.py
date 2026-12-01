"""deep_think: one streamed Tier A call with thinking on, capped and salvaged.

Task 12 Part C.2, `REWRITE-PLAN.md:473-474` ("`deep_think` becomes a Tier A
call with thinking enabled and a larger budget, behind the same spoken
placeholder"), `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 4 (port note:
**re-derive**), and the **6.1 additions of 2026-09-06**, whose decision is quoted whole in
`config.py` above `DEFAULT_DEEP_THINK_WALL_S`.

What carries from RRRobot's `deep_think.py`:

* the name and the one-string `question` schema (`deep_think.py:53-59`),
* the `_SYSTEM` prompt **verbatim** (`deep_think.py:24-28`): "Return ONLY a
  clear, considered answer or line of reasoning the robot can relay -- no
  preamble, no meta-commentary about thinking",
* the error shapes: an empty question, an empty answer ("empty reasoning"),
  and any failure as `{"ok": false, "error": ...}` rather than an exception,
* and the spoken placeholder, which is the model's own line and stays so.

What is new, and had to be decided here rather than carried:

* **Tier A, not a fresh Claude Opus one-shot.** The router, `MODEL_ID_OPUS`
  and the whole Claude CLI go with `REWRITE-PLAN.md:502-503`.
* **`priority=0`** (task 12 Part C.2). A turn is blocked on this call and the
  robot has already said "let me think about that properly" out loud; the
  admission queue must not put it behind a nightly job.
* **No recursion, explicitly.** In RRRobot it fell out of the family split
  (`deep_think.py:20-21`: "`families={\"openai\"}` ONLY ... -> no recursion,
  for free"). With one flat registry that property has to be built: this
  request carries no `tools`, so the reasoning call cannot call anything --
  including itself.
* **Not read-only.** It writes nothing, but the inner-voice proposer
  escalating every stray thought to a priority-0 thinking call on the voice
  tier is exactly what RRRobot's family split prevented.

## The four things the 6.1 additions changed

**1. It streams.** `stream_turn`, not `complete`. Three things follow, and
the first is the one that matters:

* the run engine's 120 s watchdog is an **inactivity** timer, and every delta
  this loop pulls is a provider event, so `ctx.progress()` on each one keeps
  the OUTER run alive for as long as this call is producing anything --
  including while it is producing nothing but thinking. On this box that is a
  tick every ~92 ms (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`).
* the wall cap can be enforced on the tool's own clock, and
* the reasoning is **in hand** when the cap fires, which is what makes the
  salvage below possible at all. `complete` would have thrown it away.

**2. A native thinking budget.** `thinking_token_budget` is a real field on
this vLLM's chat API and this build honours it: reasoning stops at the budget,
`</think>` is closed *for* the model, and the answer follows in `content`
(measured, `config.py` `DEFAULT_DEEP_THINK_THINKING_BUDGET`). It is not a
`max_tokens` standing in for a budget, and it undoes Part C's third finding:
with `--reasoning-parser qwen3` a `max_tokens` that runs out mid-reasoning is
an empty answer by construction, and a `thinking_token_budget` that runs out
is a closed thought and an answer.

**3. A wall cap and one salvage request.** When the cap fires -- or when the
stream ends with reasoning and no answer -- the tool asks Tier A **once
more, with thinking off**, to answer from the reasoning it already has
(`FALLBACK_SYSTEM`, the tail of the reasoning, `deadline_s`
`FALLBACK_DEADLINE_S`). A partial answer the robot can say beats
`empty reasoning`, which is what a capped call used to return.

**4. The placeholder is declared, not spoken here.** `Tool.placeholder` is
the *backstop*: the engine speaks it only when the turn has emitted nothing at
all by the time this tool runs. `prompts/TOOLS.md` asks the model for its own
short varied line before any slow call and the engine flushes the held head as
speech the moment a `tool_call` delta arrives, so on a turn that opens with a
lead -- which is most of them -- this string is never used. It exists because
task 12 Part E turn 6 opened straight into `deep_think` with nothing said.
"""

from __future__ import annotations

import contextlib
import logging
import time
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

#: The salvage request's system line. Thinking is OFF on it: the point is to
#: spend no more time thinking, only to land what has already been thought.
FALLBACK_SYSTEM = (
    "You ran out of time part-way through thinking about a question. Your own "
    "reasoning so far follows. Answer the question from it now, in a few "
    "sentences. Do not reason any further, do not apologise, and do not "
    "mention that you were interrupted. Return ONLY the answer."
)

#: The salvage request's budget. It is a short answer off a prompt that is
#: already in hand, so it is small on purpose: at the 10.7 tok/s this box
#: decodes, 320 tokens is ~30 s, which is `FALLBACK_DEADLINE_S`.
FALLBACK_DEADLINE_S = 30.0
FALLBACK_MAX_TOKENS = 320

#: How much of the reasoning the salvage request carries, from the END: the
#: conclusion of a thought is at its end, and the wall cap fires precisely
#: when there is more of it than fits. ~1,000 tokens.
FALLBACK_CONTEXT_CHARS = 4_000

#: The dead-air backstop, spoken by the engine ONLY when the turn has said
#: nothing yet (see the module docstring, point 4). The wording is the one
#: `prompts/TOOLS.md:109` and the tool description below both name, so the
#: backstop and the model's own habit say the same thing.
PLACEHOLDER = "Let me think about that properly."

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


def _ticker(ctx: Any) -> Any:
    """`ctx.progress`, made safe to call in a hot loop.

    Off the engine there is no hook (a probe, a test, a direct call), and a
    hook that raises must not cost the turn its answer: the tool's job is the
    answer, and the watchdog tick is the engine's business.
    """
    hook = getattr(ctx, "progress", None)
    if not callable(hook):
        return lambda: None

    def tick() -> None:
        try:
            hook()
        except Exception:  # noqa: BLE001 - a broken hook is not a failed tool
            log.debug("deep_think: the progress hook raised", exc_info=True)

    return tick


def build(config: ToolsConfig) -> list[Tool]:
    """The deep_think family: one tool."""
    from ..gateway import (
        CompletionRequest,
        DeadlineExceeded,
        ReasoningDelta,
        TextDelta,
        TurnRequest,
    )
    from ..turn import sampling as _sampling

    def record(ctx: Any, row: dict[str, Any]) -> None:
        """One `ledger` row per call: what the thinking cost and how it ended.

        `source='gateway'`, the label the tool loop's own `tool_loop` row uses
        (`docs/results/12-brain-slice-3.md`, migration 0005). Best-effort: a
        store that refuses the row must not cost the turn its answer.
        """
        store = getattr(ctx, "store", None)
        if store is None:
            return
        try:
            store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": "deep_think",
                        "run_id": getattr(ctx, "run_id", "") or "",
                        "session_id": getattr(ctx, "session_id", "") or "",
                        **row,
                    },
                },
                writer="brain.tools.deep_think",
            )
        except Exception:  # noqa: BLE001
            log.exception("the deep_think ledger row was not stored")

    async def salvage(ctx: Any, question: str, reasoning: str) -> str:
        """One more request, thinking OFF: answer from what is already thought."""
        completion = await ctx.gateway.complete(
            CompletionRequest(
                tier="a",
                priority=0,
                deadline_s=FALLBACK_DEADLINE_S,
                thinking=False,
                messages=[
                    {"role": "system", "content": FALLBACK_SYSTEM},
                    {"role": "user", "content": question},
                    {
                        "role": "user",
                        "content": (
                            "Your reasoning so far:\n"
                            + reasoning[-FALLBACK_CONTEXT_CHARS:]
                        ),
                    },
                ],
                max_tokens=FALLBACK_MAX_TOKENS,
                #: BRIEF 721: answering from its own reasoning is thinking.
                **_sampling.request_kwargs(_sampling.THINKING),
                tags={"tool": "deep_think", "phase": "fallback"},
            )
        )
        return (completion.text or "").strip()

    async def deep_think(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        question = str(arguments.get("question") or "").strip()
        if not question:
            # `deep_think.py:33-34`, verbatim.
            return {"ok": False, "error": "question is required"}
        if ctx.gateway is None:
            # `deep_think.py:36`, re-worded for the tier that replaced Opus.
            return {"ok": False, "error": "deep_think unavailable (no model gateway)"}

        tick = _ticker(ctx)
        started = time.monotonic()
        wall_s = config.deep_think_wall_s
        thinking: list[str] = []
        spoken: list[str] = []
        thinking_deltas = 0
        capped = False
        failure: str | None = None

        def wall_ms() -> int:
            return int((time.monotonic() - started) * 1000)

        tick()
        try:
            stream = ctx.gateway.stream_turn(
                TurnRequest(
                    tier="a",
                    priority=0,
                    deadline_s=wall_s,
                    thinking=True,
                    thinking_budget=config.deep_think_thinking_budget,
                    messages=[
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": question},
                    ],
                    max_tokens=config.deep_think_max_tokens,
                    #: BRIEF 721: thinking on stays on its card; nothing sent.
                    **_sampling.request_kwargs(_sampling.ON_CARD),
                    tags={"tool": "deep_think"},
                )
            )
            try:
                async for delta in stream:
                    # EVERY delta, before anything else is done with it: this
                    # is the outer run's inactivity watchdog being fed by the
                    # inner call's tokens, thinking ones included.
                    tick()
                    if isinstance(delta, ReasoningDelta):
                        thinking_deltas += 1
                        thinking.append(delta.text)
                    elif isinstance(delta, TextDelta):
                        spoken.append(delta.text)
                    if time.monotonic() - started >= wall_s:
                        capped = True
                        break
            finally:
                closer = getattr(stream, "aclose", None)
                if closer is not None:
                    with contextlib.suppress(Exception):
                        await closer()
        except DeadlineExceeded as exc:
            # The gateway's own deadline is the same wall, reached from the
            # other side (a stream that stopped producing).
            capped = True
            failure = f"{type(exc).__name__}: {exc}"
        except Exception as exc:  # noqa: BLE001 - `deep_think.py:49-51`
            log.warning("deep_think failed", exc_info=True)
            if not thinking:
                return {"ok": False, "error": f"deep_think failed: {type(exc).__name__}: {exc}"}
            capped = True
            failure = f"{type(exc).__name__}: {exc}"

        answer = "".join(spoken).strip()
        reasoning = "".join(thinking).strip()
        fallback_used = False

        if not answer and reasoning:
            # The cap fired inside `<think>`, or the budget closed it and the
            # stream ended before the answer did. Either way the thinking is
            # in hand, which is the whole reason this call streams.
            fallback_used = True
            tick()
            try:
                answer = await salvage(ctx, question, reasoning)
            except Exception as exc:  # noqa: BLE001
                log.warning("deep_think fallback failed", exc_info=True)
                failure = failure or f"{type(exc).__name__}: {exc}"
                answer = ""
            tick()

        record(
            ctx,
            {
                "thinking_tokens": thinking_deltas,
                "thinking_chars": len(reasoning),
                "answer_chars": len(answer),
                "wall_ms": wall_ms(),
                "capped": bool(capped),
                "fallback_used": bool(fallback_used),
                "wall_s": wall_s,
                "thinking_budget": config.deep_think_thinking_budget,
                "error": failure,
            },
        )

        if not answer:
            # `deep_think.py:47`, verbatim, and now genuinely the last resort:
            # the model produced no answer AND no reasoning to salvage one
            # from, or the salvage request itself failed.
            return {"ok": False, "error": failure or "empty reasoning"}
        result: dict[str, Any] = {"ok": True, "answer": answer}
        if capped:
            # The model is told, because a capped answer is one it should hedge
            # rather than relay as a finished thought.
            result["capped"] = True
        if fallback_used:
            result["partial"] = True
        return result

    return [
        Tool(
            name="deep_think",
            description=DESCRIPTION,
            parameters=PARAMETERS,
            executor=deep_think,
            #: The registry's `asyncio.wait_for` is the BACKSTOP and must never
            #: be what ends a healthy call: the wall cap ends the thinking, the
            #: salvage request has its own deadline after it, and this is both
            #: plus a margin. Asserted by a test, because the ordering is the
            #: whole reason the tool can report `capped` instead of vanishing
            #: into a `deep_think timed out after ...` from the registry.
            timeout_s=config.deep_think_wall_s + FALLBACK_DEADLINE_S + 5.0,
            family=FAMILY,
            read_only=False,
            # Task 12, closing addition 3: the announce rule reads this, and
            # `deep_think` is the slowest tool there is. The number is the
            # thinking budget at the decode rate Part C measured five times
            # (10.5-10.8 tok/s), which is the call's own design point: 1,200
            # tokens of reasoning is ~112 s.
            expected_s=config.deep_think_thinking_budget / 10.7,
            placeholder=PLACEHOLDER,
        )
    ]
