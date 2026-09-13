"""Context assembly: the prompt shape that keeps the prefix budget.

Task 08 Part D. The public names:

* `ContextAssembler` -- bootstrap files and the daily prelude in the stable
  prefix; the `Now`, `Room model` and `Self` blocks, the recall slot and the
  user message in the tail; `messages` for the gateway.
* `LiveBlockSource` / `render_room` / `render_self` -- the two live blocks,
  rendered from the store's `state` and `entities` rows (task 11 Part D.1).
* `render_prelude` / `prelude_for_store` / `rebuild_prelude_and_rewarm` --
  the daily prelude in the stable prefix, and the 04:00 rebuild the scheduler
  calls (task 11 Part D.2).
* `RenderedViews` -- `SELF.md` and `ROOM.md`, written by the store's view hook
  from the same rows and never read back (task 11 Part D.3).
* `SessionHistory` / `HistorySource` / `HistoryReseed` -- the session's own
  conversation in the stable prefix, append-only, re-sealed a block at a time
  (task 13 Part E).
* `PrefixAligner` / `AlignedPrefix` -- the startup padding to the engine's own
  block boundary (`resolve_block_size`), counted by an injected `TokenCounter`.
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
    DEFAULT_BLOCK_TOKENS,
    DEFAULT_TIER_A_LOG,
    AlignedPrefix,
    AlignmentError,
    BlockSize,
    PrefixAligner,
    align_filler,
    block_size_from_log,
    block_size_from_metrics,
    resolve_block_size,
)
from .assembly import (
    ENTITY_SCAN,
    PERSON_SCAN,
    SYSTEM_CONTEXT_DELIM,
    SYSTEM_CONTEXT_HEADER,
    AssembledContext,
    ContextAssembler,
    LiveBlockSource,
    TurnUsage,
    apply_system_context,
    scan_entities,
)
from .blocks import (
    DEFAULT_TZ,
    ROOM_BUDGET_TOKENS,
    ROOM_FRESH_S,
    ROOM_MAX_NAMES,
    ROOM_PRESENT_S,
    SELF_BUDGET_TOKENS,
    SELF_LINES,
    SOMA_FRESH_S,
    TAIL_BUDGET_TOKENS,
    TailBlock,
    TokenCounter,
    ago,
    approx_tokens,
    as_epoch,
    fit_tail,
    render_now,
    render_room,
    render_self,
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
    spoken_len,
    strip_tags,
)
from .history import (
    DEFAULT_LAYOUT,
    DEFAULT_MAX_BLOCKS,
    DEFAULT_ROBOT_LABEL,
    DEFAULT_SUMMARY_DEADLINE_S,
    DEFAULT_SUMMARY_LINES,
    DEFAULT_SUMMARY_MAX_TOKENS,
    HISTORY_HEADER,
    HISTORY_INTRO,
    HISTORY_LAYOUTS,
    HISTORY_TURN_CHARS,
    LAYOUT_PER_TURN,
    LAYOUT_SPEND_DOWN,
    RESEAL_HEADROOM_TOKENS,
    SILENT_MARKER,
    SUMMARY_FRACTION,
    SUMMARY_MARKER,
    SUMMARY_REGISTER,
    SUMMARY_RETRY_MAX_S,
    SUMMARY_RETRY_MIN_S,
    SUMMARY_S_PER_INPUT_TOKEN,
    SUMMARY_S_PER_OUTPUT_TOKEN,
    SUMMARY_VERBATIM_NOTE,
    HistoryReseed,
    HistorySource,
    HistorySummary,
    HistoryTurn,
    SessionHistory,
    approx_region_tokens,
    summary_body,
    summary_deadline_s,
    summary_messages,
    summary_state_key,
)
from .prelude import (
    PRELUDE_FILE_TOKENS,
    PRELUDE_HEADER,
    PRELUDE_TOTAL_TOKENS,
    Prelude,
    PreludeRewarm,
    memory_files,
    prelude_for_store,
    rebuild_prelude_and_rewarm,
    render_prelude,
)
from .tokenizer import tier_a_counter
from .views import RenderedViews, default_views_dir, render_room_view, render_self_view

__all__ = [
    "BLOCK_TOKENS",
    "DEFAULT_BLOCK_TOKENS",
    "DEFAULT_MAX_BLOCKS",
    "DEFAULT_ROBOT_LABEL",
    "DEFAULT_TIER_A_LOG",
    "DEFAULT_TZ",
    "EPISODE_TAGS",
    "DEFAULT_LAYOUT",
    "DEFAULT_SUMMARY_DEADLINE_S",
    "DEFAULT_SUMMARY_LINES",
    "DEFAULT_SUMMARY_MAX_TOKENS",
    "HISTORY_HEADER",
    "HISTORY_LAYOUTS",
    "LAYOUT_PER_TURN",
    "LAYOUT_SPEND_DOWN",
    "SUMMARY_MARKER",
    "SUMMARY_REGISTER",
    "SUMMARY_VERBATIM_NOTE",
    "HISTORY_INTRO",
    "HISTORY_TURN_CHARS",
    "ORDER",
    "PRELUDE_FILE_TOKENS",
    "PRELUDE_HEADER",
    "PRELUDE_TOTAL_TOKENS",
    "RESEAL_HEADROOM_TOKENS",
    "ROOM_BUDGET_TOKENS",
    "ROOM_FRESH_S",
    "SELF_BUDGET_TOKENS",
    "SELF_LINES",
    "SILENT_MARKER",
    "SOMA_FRESH_S",
    "SYSTEM_CONTEXT_DELIM",
    "SYSTEM_CONTEXT_HEADER",
    "TAG_INSTRUCTIONS",
    "TAIL_BUDGET_TOKENS",
    "ActionTag",
    "AlignedPrefix",
    "AlignmentError",
    "BlockSize",
    "AssembledContext",
    "BootstrapFile",
    "ContextAssembler",
    "EmotionSpan",
    "HistoryReseed",
    "HistorySource",
    "HistoryTurn",
    "LiveBlockSource",
    "PrefixAligner",
    "HistorySummary",
    "SessionHistory",
    "summary_body",
    "summary_messages",
    "resolve_block_size",
    "Prelude",
    "PreludeRewarm",
    "RenderedViews",
    "TailBlock",
    "TokenCounter",
    "TurnUsage",
    "ago",
    "align_filler",
    "block_size_from_log",
    "block_size_from_metrics",
    "apply_system_context",
    "approx_tokens",
    "as_epoch",
    "default_views_dir",
    "fit_tail",
    "instruct_for",
    "load_bootstrap",
    "memory_files",
    "parse_reply",
    "parse_tags",
    "prelude_for_store",
    "rebuild_prelude_and_rewarm",
    "render_bootstrap",
    "render_now",
    "render_prelude",
    "ROOM_MAX_NAMES",
    "ROOM_PRESENT_S",
    "ENTITY_SCAN",
    "PERSON_SCAN",
    "scan_entities",
    "render_room",
    "render_room_view",
    "render_self",
    "render_self_view",
    "render_tail",
    "spoken_len",
    "strip_tags",
    "tier_a_counter",

    "SUMMARY_FRACTION",
    "SUMMARY_RETRY_MAX_S",
    "SUMMARY_RETRY_MIN_S",
    "SUMMARY_S_PER_INPUT_TOKEN",
    "SUMMARY_S_PER_OUTPUT_TOKEN",
    "approx_region_tokens",
    "summary_deadline_s",
    "summary_state_key",]
