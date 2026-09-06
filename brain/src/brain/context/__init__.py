"""Context assembly: the prompt shape that keeps the prefix budget.

Task 08 Part D. The public names:

* `ContextAssembler` -- bootstrap files, the empty prelude and recall slots,
  the `Now` block, the user message, and `messages` for the gateway.
* `PrefixAligner` / `AlignedPrefix` -- the startup padding to a 1,600-token
  block boundary, counted by an injected `TokenCounter`.
* `tier_a_counter` -- that counter, backed by Tier A's `/tokenize`.
* `TurnUsage` -- the gateway's `usage` on its way to the store's `runs` row.
* `apply_system_context` -- the body's per-turn directive merged into the
  leading system message as a delimited final section (task 10 Part A.1).
* `emotion_tags` -- the one emotion-tag table the brain owns (plan 6.1), the
  action-tag strip, and the `EmotionSpan` register stepping. Task 09 Part C.
"""

from __future__ import annotations

from .align import (
    BLOCK_TOKENS,
    AlignedPrefix,
    AlignmentError,
    PrefixAligner,
    align_filler,
)
from .assembly import (
    SYSTEM_CONTEXT_DELIM,
    SYSTEM_CONTEXT_HEADER,
    AssembledContext,
    ContextAssembler,
    TurnUsage,
    apply_system_context,
)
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
from .bootstrap import ORDER, BootstrapFile, load_bootstrap, render_bootstrap
from .emotion_tags import (
    EPISODE_TAGS,
    TAG_INSTRUCTIONS,
    ActionTag,
    EmotionSpan,
    instruct_for,
    parse_reply,
    parse_tags,
    strip_tags,
)
from .tokenizer import tier_a_counter

__all__ = [
    "BLOCK_TOKENS",
    "DEFAULT_TZ",
    "EPISODE_TAGS",
    "ORDER",
    "SYSTEM_CONTEXT_DELIM",
    "SYSTEM_CONTEXT_HEADER",
    "TAG_INSTRUCTIONS",
    "TAIL_BUDGET_TOKENS",
    "ActionTag",
    "AlignedPrefix",
    "AlignmentError",
    "AssembledContext",
    "BootstrapFile",
    "ContextAssembler",
    "EmotionSpan",
    "PrefixAligner",
    "TailBlock",
    "TokenCounter",
    "TurnUsage",
    "align_filler",
    "apply_system_context",
    "approx_tokens",
    "fit_tail",
    "instruct_for",
    "load_bootstrap",
    "parse_reply",
    "parse_tags",
    "render_bootstrap",
    "render_now",
    "render_tail",
    "strip_tags",
    "tier_a_counter",
]
