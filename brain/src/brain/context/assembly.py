"""Assembling one turn's prompt: stable prefix, volatile tail, user last.

Order, `docs/rules/brain-core.md` section 8 and task 08 Part D.2:

    static bootstrap files (AGENTS, SOUL, TOOLS, IDENTITY, USER)
    [ + the block-alignment filler: still stable, still cached ]
    [ + the `system_context` section, when the turn carries one ]
    ---- system message ends; everything below is volatile ----
    daily prelude slot   (first turn of a session; empty this slice)
    live blocks          (`Now` only this slice)
    recall slot          (empty this slice)
    the user message     (last)

The split into two messages is the shape task 03 measured and the shape the
aligner counts: one system message that is byte-identical on every turn, one
user message that is not.

Task 10 Part A.1 adds the one thing that can join the system message per
turn: the body's `system_context` (body protocol v1, 3.1). It is appended to
the *first* system message as a delimited final section and never sent as a
second `system` turn -- Qwen3's chat template refuses a system message that
is not first, and task 09 Part D.5 lost two live turns to exactly that
("System message must be at the beginning", HTTP 400). Appending it *after*
the aligned prefix text leaves every cached block below it byte-identical, so
the prefix cache survives; what the section costs is charged to the 500-token
tail budget, where a per-turn directive belongs.
"""

from __future__ import annotations

import dataclasses
import logging
import pathlib
import time
from collections.abc import Callable, Mapping

from . import bootstrap as _bootstrap
from .align import BLOCK_TOKENS, AlignedPrefix, PrefixAligner
from .blocks import (
    DEFAULT_TZ,
    TAIL_BUDGET_TOKENS,
    TailBlock,
    TokenCounter,
    approx_tokens,
    fit_tail,
    render_now,
    render_tail,
)

_LOG = logging.getLogger(__name__)

#: The delimiter that opens the `system_context` section of the system
#: message. Task 10 Part A.1: a fenced, named section, so the model can tell
#: the standing prompt from one turn's directive, and so a reader of a
#: captured prompt can too.
SYSTEM_CONTEXT_HEADER = "--- system_context ---"
SYSTEM_CONTEXT_DELIM = "\n\n" + SYSTEM_CONTEXT_HEADER + "\n"


def apply_system_context(messages: list[dict[str, str]], text: str) -> list[dict[str, str]]:
    """Merge a per-turn directive into the leading system message.

    The section is appended to the first `system` message's content; when
    there is none (the assembler-less path in `RunEngine._request_for`), one
    is inserted at the head. Never a second `system` turn: body protocol v1
    carries the field, and how it reaches the model is the brain's business
    (task 09 Part D.5, task 10 Part A.1).
    """
    directive = (text or "").strip()
    if not directive:
        return messages
    section = SYSTEM_CONTEXT_DELIM + directive
    out = [dict(m) for m in messages]
    for message in out:
        if message.get("role") == "system":
            message["content"] = message.get("content", "") + section
            return out
    return [{"role": "system", "content": section.lstrip("\n")}, *out]


@dataclasses.dataclass(frozen=True)
class TurnUsage:
    """What the gateway's `usage` block owes the store.

    `docs/contracts/model-gateway.md`: `usage` carries `prompt_tokens`,
    `cached_tokens`, `completion_tokens`, the second from
    `usage.prompt_tokens_details.cached_tokens`. Task 08 Part D.4: "every
    `runs` row records `prompt_tokens` and `cached_tokens` ... so the
    uncached count per turn is a queryable number." Part C wires this to the
    store's `runs` row.
    """

    prompt_tokens: int | None = None
    cached_tokens: int | None = None
    completion_tokens: int | None = None

    @property
    def uncached_tokens(self) -> int | None:
        if self.prompt_tokens is None or self.cached_tokens is None:
            return None
        return self.prompt_tokens - self.cached_tokens

    @classmethod
    def from_usage(cls, usage: Mapping[str, object] | None) -> TurnUsage:
        """Accepts the gateway's normalised block or a raw OpenAI one."""
        if not usage:
            return cls()
        details = usage.get("prompt_tokens_details") or {}
        cached = usage.get("cached_tokens")
        if cached is None and isinstance(details, Mapping):
            cached = details.get("cached_tokens")
        def as_int(value: object) -> int | None:
            return int(value) if isinstance(value, (int, float)) else None

        return cls(as_int(usage.get("prompt_tokens")), as_int(cached),
                   as_int(usage.get("completion_tokens")))


@dataclasses.dataclass(frozen=True)
class AssembledContext:
    """One turn's prompt, ready for `ModelGateway.stream_turn`."""

    messages: list[dict[str, str]]
    prefix_tokens: int
    tail_tokens: int
    slots: tuple[TailBlock, ...]
    truncated: tuple[str, ...]

    @property
    def slot_names(self) -> tuple[str, ...]:
        return tuple(s.name for s in self.slots)


class ContextAssembler:
    """Builds the prompt for every turn; aligns the prefix once at startup."""

    def __init__(self, prompts_root: str | pathlib.Path, *, tz: str = DEFAULT_TZ,
                 session_type: str = "main", block: int = BLOCK_TOKENS,
                 tail_budget: int = TAIL_BUDGET_TOKENS,
                 count_tokens: TokenCounter = approx_tokens,
                 clock: Callable[[], float] = time.time,
                 logger: logging.Logger | None = None) -> None:
        self.prompts_root = pathlib.Path(prompts_root)
        self.tz = tz
        self.session_type = session_type
        self.block = block
        self.tail_budget = tail_budget
        self.count_tokens = count_tokens
        self.clock = clock
        self.log = logger or _LOG
        self.files = _bootstrap.load_bootstrap(self.prompts_root, session_type)
        self.base_prefix = _bootstrap.render_bootstrap(self.files)
        self.aligned: AlignedPrefix | None = None

    # -- startup -----------------------------------------------------------
    def align(self, count_tokens: TokenCounter | None = None) -> AlignedPrefix:
        """Pad the stable prefix to a whole block, once, and log the counts.

        `count_tokens` defaults to the assembler's own counter; the process
        passes `tokenizer.tier_a_counter(...)` so the padding is measured by
        the engine that will cache it.
        """
        aligner = PrefixAligner(count_tokens or self.count_tokens,
                                block=self.block, logger=self.log)
        self.aligned = aligner.align(self.base_prefix)
        self.log.info("context: %d bootstrap files, prefix %d -> %d tokens (+%d padding)",
                      len(self.files), self.aligned.tokens_before,
                      self.aligned.tokens_after, self.aligned.padding_tokens)
        return self.aligned

    @property
    def prefix(self) -> str:
        """The stable system message: aligned if `align()` has run, else the
        bare bootstrap text (a test or a tier-less start)."""
        return self.aligned.text if self.aligned else self.base_prefix

    # -- per turn ----------------------------------------------------------
    def build(self, user_text: str, *, prelude: str = "", recall: str = "",
              speaker: str | None = None, now: float | None = None,
              system_context: str = "") -> AssembledContext:
        """One turn's `messages`, with the tail cut to the budget.

        `system_context` is the body's per-turn directive (contract 3.1). It
        is a tail slot -- budgeted, and trimmed with the rest -- but it is
        rendered into the *system* message, after the aligned prefix, as a
        delimited final section: the prefix's cached blocks stay
        byte-identical and Tier A never sees a trailing `system` turn (task 10
        Part A.1). Its place in the slot list is its trim priority, and it is
        last: of the protected slots it gives ground first, because the user's
        own words outrank a directive about them -- and the clock, as ever,
        goes last of all.
        """
        stamp = self.clock() if now is None else now
        user = f"{speaker}: {user_text}" if speaker else user_text
        slots = [
            TailBlock("prelude", prelude),
            TailBlock("now", render_now(stamp, self.tz), protected=True),
            TailBlock("recall", recall),
            TailBlock("user", user, protected=True),
            TailBlock("system_context", (system_context or "").strip(), protected=True),
        ]
        fitted, tail_tokens, truncated = fit_tail(
            slots, budget=self.tail_budget, count_tokens=self.count_tokens)
        directive = next(b.text for b in fitted if b.name == "system_context")
        prefix = self.prefix
        messages = apply_system_context([{"role": "system", "content": prefix}], directive)
        messages.append({"role": "user",
                         "content": render_tail([b for b in fitted
                                                 if b.name != "system_context"])})
        prefix_tokens = (self.aligned.tokens_after if self.aligned
                         else self.count_tokens(prefix))
        return AssembledContext(messages=messages, prefix_tokens=prefix_tokens,
                                tail_tokens=tail_tokens, slots=tuple(fitted),
                                truncated=tuple(truncated))
