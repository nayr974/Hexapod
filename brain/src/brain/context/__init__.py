"""Context assembly: the prompt shape that keeps the prefix budget.

Task 08 Part D. The public names:

* `ContextAssembler` -- bootstrap files, the empty prelude and recall slots,
  the `Now` block, the user message, and `messages` for the gateway.
* `PrefixAligner` / `AlignedPrefix` -- the startup padding to a 1,600-token
  block boundary, counted by an injected `TokenCounter`.
* `tier_a_counter` -- that counter, backed by Tier A's `/tokenize`.
* `TurnUsage` -- the gateway's `usage` on its way to the store's `runs` row.
"""

from __future__ import annotations

from .align import (
    BLOCK_TOKENS,
    AlignedPrefix,
    AlignmentError,
    PrefixAligner,
    align_filler,
)
from .assembly import AssembledContext, ContextAssembler, TurnUsage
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
from .tokenizer import tier_a_counter

__all__ = [
    "BLOCK_TOKENS",
    "DEFAULT_TZ",
    "ORDER",
    "TAIL_BUDGET_TOKENS",
    "AlignedPrefix",
    "AlignmentError",
    "AssembledContext",
    "BootstrapFile",
    "ContextAssembler",
    "PrefixAligner",
    "TailBlock",
    "TokenCounter",
    "TurnUsage",
    "align_filler",
    "approx_tokens",
    "fit_tail",
    "load_bootstrap",
    "render_bootstrap",
    "render_now",
    "render_tail",
    "tier_a_counter",
]
