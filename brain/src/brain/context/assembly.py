"""Assembling one turn's prompt: stable prefix, volatile tail, user last.

Order, `docs/rules/brain-core.md` section 8 and task 08 Part D.2:

    static bootstrap files (AGENTS, SOUL, TOOLS, IDENTITY, USER)
    + the daily prelude  (stable for the whole session; task 11 Part D)
    [ + the block-alignment filler: still stable, still cached ]
    + this session's history (append-only, sealed on a block; task 13 Part E)
    [ + the `system_context` section, when the turn carries one ]
    ---- system message ends; everything below is volatile ----
    live blocks          `Now` -> `Room model (live)` -> `Self (live)`
    recall slot          (Part C fills it)
    the user message     (last)

Task 11 Part D moved the prelude up. It used to be the first slot of the
tail, where RRRobot had it (`engine.py:328`, "prepend the daily prelude to the
FIRST turn only"). REWRITE-PLAN 6.1 as corrected by task 08: it is about 700
tokens and stable for the whole session, so it "sits in the stable prefix
immediately after the bootstrap files, and the prefix is re-padded to the
1,600-token boundary at each 04:00 boundary when the prelude changes". (The
boundary is the engine's own, resolved at startup -- 1,568 on this box, not
6.1's 1,600; `align.resolve_block_size`.) It goes
before the filler, never after: the filler is what puts the last block
boundary at the end of the prefix, and anything below it is uncached.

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

Task 13 Part E adds the one thing that was still missing from the prompt: the
session's own conversation. It goes between the prelude's block boundary and
the tail, append-only and padded to a whole block of its own, so the cached
prefix grows in 1,568-token steps as the transcript does and the tail stays
where it is. `brain/context/history.py` holds the rule, the arithmetic and
what was and was not carried from RRRobot's compaction.
"""

from __future__ import annotations

import dataclasses
import logging
import pathlib
import time
from collections.abc import Callable, Mapping
from typing import Any

from . import bootstrap as _bootstrap
from .align import (
    BLOCK_TOKENS,
    AlignedPrefix,
    PrefixAligner,
    StaleAlignmentError,
)
from .blocks import (
    DEFAULT_TZ,
    ROOM_BUDGET_TOKENS,
    SELF_BUDGET_TOKENS,
    SELF_LINES,
    TAIL_BUDGET_TOKENS,
    TailBlock,
    TokenCounter,
    approx_tokens,
    fit_tail,
    render_now,
    render_room,
    render_self,
    render_tail,
)
from .history import (
    DEFAULT_FOLD_BACKSTOP_BLOCKS,
    DEFAULT_FOLD_SILENCE_S,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_BLOCKS,
    DEFAULT_ROBOT_LABEL,
    HISTORY_TURN_CHARS,
    HistoryReseed,
    HistorySource,
    SessionHistory,
)

_LOG = logging.getLogger(__name__)

#: The delimiter that opens the `system_context` section of the system
#: message. Task 10 Part A.1: a fenced, named section, so the model can tell
#: the standing prompt from one turn's directive, and so a reader of a
#: captured prompt can too.
SYSTEM_CONTEXT_HEADER = "--- system_context ---"
SYSTEM_CONTEXT_DELIM = "\n\n" + SYSTEM_CONTEXT_HEADER + "\n"

#: TASK 46, THE TAIL ITEM. What a prompt that ENDS AT THE SEALED BOUNDARY
#: costs above that boundary -- the chat template's own remainder, and nothing
#: else. Both numbers measured on gx10-1 against the live engine's
#: `/tokenize` on 2026-09-19 (n=1 each, one box, one template,
#: `unsloth/Qwen3.8-27B-NVFP4` as served on :18300), from
#: `return_token_strs` on a two-character system body:
#:
#:   thinking OFF: `<|im_start|>system\n...<|im_end|>\n` **5**
#:               + `<|im_start|>user\n<|im_end|>\n`      **5**
#:               + `<|im_start|>assistant\n<think>\n\n</think>\n\n` **7** = **17**
#:   thinking ON:  the same 5 + 5, and a generation prompt of
#:               `<|im_start|>assistant\n<think>\n` **5** = **15**.
#:               (The template's 38-token reasoning preamble is NOT here: it
#:               renders at the HEAD of the system message, inside the region
#:               the seal covers and the cache hits.)
#:
#: **THE NUMBER IS 17 AND NOT 0, AND THAT IS THE WHOLE REASON IT HAS A NAME.**
#: This template REFUSES a system-only message list: `POST /tokenize` and the
#: chat endpoint both answer `400 "No user query found in messages."`, measured
#: twice on this engine. The floor a warm can reach is therefore a system
#: message plus an **empty user message**, not a system message alone. An
#: implementation written against 0 does not fail loudly -- it hits that 400
#: and falls back, which is exactly how tonight's 2,096-token calibration
#: defect happened (`context/tokenizer.py:_calibrate`).
SEALED_TAIL_TOKENS = 17
SEALED_TAIL_TOKENS_THINKING = 15


def sealed_tail_tokens(thinking: bool = False) -> int:
    """The template remainder above the seal, for the flag the call sends.

    One function so writer and reader share the number: `Brain.warm_prefix`
    puts it on the warm's row and the tests assert `prompt_tokens == seal +
    sealed_tail_tokens(thinking)`. `thinking` is `chat_template_kwargs
    .enable_thinking`, which is one of the four fields that change what the
    template renders -- see `Brain.warm_prefix`.
    """
    return SEALED_TAIL_TOKENS_THINKING if thinking else SEALED_TAIL_TOKENS


#: `brain/tools/enrolment.py:PROVISIONAL_STATE_KEY` -- the one `state` row the
#: unconfirmed names live in (task 32 Part B.2). Named here rather than imported
#: so `brain.context` does not depend on `brain.tools`; a test pins the two
#: strings equal, which is the same arrangement `PROVISIONAL_PREFIX` has in
#: `blocks.py`.
ENROLMENT_PROVISIONAL_KEY = "enrolment.provisional"


def provisional_names(payload: Any, now: float) -> dict[str, str]:
    """`state.enrolment.provisional`'s payload -> entity key -> unconfirmed name.

    Expired entries are dropped here as well as at the tool, because a block
    rendered by a brain whose enrolment tool has not run since the expiry would
    otherwise still show the guess.

    Module level and not a method because `context/views.py` needs the same
    mapping for `ROOM.md`'s `As the prompt sees it` fence, and that fence going
    without it is the whole of 2026-09-12's "the provisional never renders"
    (see `render_room_view`). One reader, two callers.
    """
    pending = payload.get("pending") if isinstance(payload, Mapping) else None
    if not isinstance(pending, Mapping):
        return {}
    out: dict[str, str] = {}
    for entry in pending.values():
        if not isinstance(entry, Mapping):
            continue
        expires = entry.get("expires_at")
        if not isinstance(expires, (int, float)) or isinstance(expires, bool):
            continue
        if float(expires) <= now:
            continue
        key, name = entry.get("entity_key"), entry.get("name")
        if isinstance(key, str) and isinstance(name, str) and key and name:
            out[key] = name
    return out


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


#: How many `entities` rows one turn reads, `last_seen desc`. **It is a scan
#: width, not a roster length** -- `render_room` still prints at most
#: `ROOM_MAX_ENTITIES` lines, so widening this cannot lengthen the block; it
#: only changes *which* names reach it and what the "(N more not listed.)"
#: line counts.
#:
#: Twelve was the old value and twelve is not enough now that object lines
#: collapse by class. A class reaches the roster only if one of its rows is
#: inside this window, and gx10-1's window is packed with re-mints of the same
#: few things: at 00:56Z on 2026-09-13 the freshest 12 rows held 7 distinct
#: object classes out of the table's 22, the freshest 32 held 13, and the
#: freshest 64 held 14. At 00:52Z, the roster that started this fix, the top of
#: that window was three `shelf` rows and an `armchair` -- collapsing a
#: window that narrow would have freed slots and had nothing to put in them.
#:
#: 64 rows of a 246-row table, ordered on an indexed column, read once per turn
#: out of a local SQLite file on NVMe. `LiveBlockSource` already reads on every
#: turn rather than caching, for the 06-10 ghost-roster reason, and this is the
#: same read with a larger LIMIT.
ENTITY_SCAN = 64

#: **People are scanned at the old width and objects at the new one**, and the
#: asymmetry is not tidiness -- it is the whole of why a single wider scan was
#: abandoned. `_entity_sort_key` ranks every person above every object with no
#: freshness test at all, so widening one shared scan promotes *stale* person
#: rows past every object: on gx10-1 at 01:00Z a flat 64-row scan put `Ryan
#: (seen 2 min ago)` and `anon:5e25b8 (seen 15 min ago)` on the roster and cut
#: the object classes reaching the model from four to two. That is the same
#: starvation this task exists to fix, arriving from the other side.
#:
#: Twelve is what the prompt path has always read, so person lines come out
#: byte-for-byte what they were; only the object half of the roster is wider.
PERSON_SCAN = 12


def scan_entities(store: Any, *, persons: int = PERSON_SCAN,
                  objects: int = ENTITY_SCAN) -> list[dict[str, Any]]:
    """The `entities` rows a roster is rendered from: two reads, one list.

    Ordering is `render_room`'s job (`_entity_sort_key`), so this concatenates
    and does not sort. A store error in either read is the caller's to swallow.
    """
    rows = list(store.query("entities", where={"kind": "person"},
                            order="last_seen desc", limit=persons))
    rows += list(store.query("entities", where={"kind": "object"},
                             order="last_seen desc", limit=objects))
    return rows


class LiveBlockSource:
    """The `state` and `entities` rows the two live blocks are rendered from.

    `docs/contracts/store.md`: `state.room_now` (frozen by task 11 Part B) and
    the `entities` table are the room; the `self.*` rows and `state.rest` are
    the self. This class is the only thing in the context package that touches
    the store, and it is read-only.

    It reads on every turn rather than caching: the store is a local SQLite
    file on NVMe, two keyed `get`s and one small `query` are microseconds, and
    a cached room model is exactly the ghost roster the 06-10 outage put in
    front of the model (`docs/rules/brain-core.md` section 8). A store error is
    swallowed -- the blocks degrade to blind and empty, which is honest, and
    no turn is lost to a read.
    """

    def __init__(self, store: Any, *, entity_limit: int = ENTITY_SCAN,
                 person_limit: int = PERSON_SCAN,
                 count_tokens: TokenCounter = approx_tokens,
                 room_budget: int | None = ROOM_BUDGET_TOKENS,
                 self_budget: int | None = SELF_BUDGET_TOKENS,
                 soma_enabled: bool = True,
                 logger: logging.Logger | None = None) -> None:
        self.store = store
        self.entity_limit = entity_limit
        self.person_limit = person_limit
        self.count_tokens = count_tokens
        self.room_budget = room_budget
        self.self_budget = self_budget
        self.soma_enabled = soma_enabled
        self.log = logger or _LOG

    def _state(self, key: str) -> Any:
        try:
            row = self.store.get("state", key)
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("live blocks: state %r unreadable", key, exc_info=True)
            return None
        return None if row is None else row.get("json")

    def room(self, now: float) -> str:
        try:
            entities = scan_entities(self.store, persons=self.person_limit,
                                     objects=self.entity_limit)
        except Exception:  # noqa: BLE001
            self.log.debug("live blocks: entities unreadable", exc_info=True)
            entities = []
        return render_room(self._state("room_now"), entities, now=now,
                           budget=self.room_budget, count_tokens=self.count_tokens,
                           provisional=self._provisional(now))

    def _provisional(self, now: float) -> dict[str, str]:
        """Task 32 Part B.2: entity key -> an unconfirmed name, from one row.

        One `get` of `enrolment.provisional`, not a scan: `brain/tools/enrolment.py`
        keeps every pending name in that single row precisely so this costs the
        same as any other live block line.
        """
        return provisional_names(self._state(ENROLMENT_PROVISIONAL_KEY), now)

    def self_block(self, now: float) -> str:
        rows = {key: self._state(key) for key, _ in SELF_LINES}
        return render_self(rows, now=now, budget=self.self_budget,
                           count_tokens=self.count_tokens,
                           soma_enabled=self.soma_enabled)


@dataclasses.dataclass(frozen=True)
class AssembledContext:
    """One turn's prompt, ready for `ModelGateway.stream_turn`."""

    messages: list[dict[str, str]]
    prefix_tokens: int
    tail_tokens: int
    slots: tuple[TailBlock, ...]
    truncated: tuple[str, ...]
    #: Task 13 Part E: what the session history contributed to the prefix. All
    #: zero when the turn carried no session id, which is every caller before
    #: this task and the tests that only care about the tail.
    history_tokens: int = 0
    history_turns: int = 0
    history_blocks: int = 0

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
                 live: LiveBlockSource | None = None,
                 prelude: str = "",
                 history: HistorySource | None = None,
                 history_max_blocks: int = DEFAULT_MAX_BLOCKS,
                 history_robot_label: str = DEFAULT_ROBOT_LABEL,
                 history_turn_chars: int = HISTORY_TURN_CHARS,
                 history_layout: str = DEFAULT_LAYOUT,
                 history_fold_silence_s: float = DEFAULT_FOLD_SILENCE_S,
                 history_fold_backstop_blocks: int = DEFAULT_FOLD_BACKSTOP_BLOCKS,
                 on_history_reseed: Callable[[SessionHistory], None] | None = None,
                 logger: logging.Logger | None = None) -> None:
        self.prompts_root = pathlib.Path(prompts_root)
        self.tz = tz
        self.session_type = session_type
        self.block = block
        self.tail_budget = tail_budget
        self.count_tokens = count_tokens
        self.clock = clock
        #: Reads the `state` and `entities` rows the live blocks render from.
        #: None means the two blocks are empty, which is what a test that only
        #: cares about the prefix wants and what the brain does before
        #: perception exists.
        self.live = live
        #: Task 13 Part E. `None` means the prompt carries no conversation
        #: history, which is exactly what every caller got before this task
        #: and what a prefix-only test wants. The regions are per session id:
        #: one assembler serves the robot's session and any probe session at
        #: once, and their transcripts are not each other's.
        self.history = history
        self.history_max_blocks = max(1, int(history_max_blocks))
        self.history_robot_label = history_robot_label
        self.history_turn_chars = max(1, int(history_turn_chars))
        #: Task 14 Part E.2: `spend_down` or `per_turn`, handed to every region
        #: this assembler makes (`brain/context/history.py`, the `LAYOUT_*`
        #: constants). One process, one layout.
        self.history_layout = history_layout
        # Task 18 Part E: the fold's silence gate and its backstop, carried to
        # every region this assembler makes.
        self.history_fold_silence_s = max(0.0, float(history_fold_silence_s))
        self.history_fold_backstop_blocks = max(0, int(history_fold_backstop_blocks))
        #: Called from `build()` when a region has spent its padding. The
        #: handler re-seals and re-warms off the turn path
        #: (`brain.app.Brain._on_history_reseed`); it is a callback rather than
        #: work done here because a `/tokenize` alignment is up to ten
        #: synchronous POSTs and this runs on the event loop.
        self.on_history_reseed = on_history_reseed
        self.histories: dict[str, SessionHistory] = {}
        self.reseeds: list[HistoryReseed] = []
        self.log = logger or _LOG
        self.files = _bootstrap.load_bootstrap(self.prompts_root, session_type)
        self.bootstrap_prefix = _bootstrap.render_bootstrap(self.files)
        self._prelude = prelude.strip()
        self.aligned: AlignedPrefix | None = None
        #: The bootstrap files' own block boundary. Everything at or below it
        #: survives the 04:00 prelude rebuild; see `align`.
        self.bootstrap_aligned: AlignedPrefix | None = None

    # -- the stable prefix -------------------------------------------------
    @property
    def prelude(self) -> str:
        """The daily prelude, stable for the session. `brain/context/prelude.py`."""
        return self._prelude

    @property
    def base_prefix(self) -> str:
        """Bootstrap files, then the prelude. What `align()` pads."""
        if not self._prelude:
            return self.bootstrap_prefix
        return self.bootstrap_prefix + "\n\n" + self._prelude

    def set_prelude(self, text: str) -> bool:
        """Replace the prelude; return whether it changed.

        The alignment is dropped when it does: a prefix whose text moved is a
        prefix whose padding no longer lands on a block boundary, and serving
        the stale `AlignedPrefix` would report a boundary the tokenizer would
        not agree with. The caller re-aligns (`rebuild_prelude_and_rewarm`).
        """
        text = (text or "").strip()
        if text == self._prelude:
            return False
        self._prelude = text
        self.aligned = None
        self.bootstrap_aligned = None
        return True

    # -- startup -----------------------------------------------------------
    def align(self, count_tokens: TokenCounter | None = None) -> AlignedPrefix:
        """Pad the stable prefix to a whole block, and give the prelude its own.

        `count_tokens` defaults to the assembler's own counter; the process
        passes `tokenizer.tier_a_counter(...)` so the padding is measured by
        the engine that will cache it.

        Two boundaries, not one. The bootstrap files are padded to a block
        boundary *first*, and only then does the prelude go on and get padded
        to the next one::

            [ AGENTS .. USER | filler ][ daily prelude | filler ]
            |<------- n whole blocks -->||<--- one block --->|

        This is what makes the 04:00 rebuild cost what REWRITE-PLAN 6.1 says it
        costs -- "the cache re-warms once a day". A prefix cache is a *prefix*
        cache: every block from the first changed token onward is invalid. With
        one boundary at the end, tomorrow's prelude would land in the middle of
        the last bootstrap block and take that block and every filler block
        after it with it. With the bootstrap sealed on its own boundary, the
        prelude and its filler are the only thing that moves, and the re-warm
        is exactly one block -- about 1.6 s of prefill at task 03's
        1 ms per uncached token, once a day, at 04:00, with nobody in the room.

        The prelude is capped well under a block (`PRELUDE_TOTAL_TOKENS`, 700),
        so "one block" is the honest number and not an average.
        """
        counter = count_tokens or self.count_tokens
        aligner = PrefixAligner(counter, block=self.block, logger=self.log)
        head = aligner.align(self.bootstrap_prefix)
        self.bootstrap_aligned = head
        if not self._prelude:
            self.aligned = head
        else:
            full = aligner.align(head.text + "\n\n" + self._prelude)
            self.aligned = AlignedPrefix(
                text=full.text,
                tokens_before=counter(self.base_prefix),
                tokens_after=full.tokens_after,
                filler_words=head.filler_words + full.filler_words,
                calls=head.calls + full.calls,
                note=(f"bootstrap {head.tokens_before} -> {head.tokens_after}; "
                      f"with the prelude -> {full.tokens_after}"),
            )
        self.log.info(
            "context: %d bootstrap files, prefix %d -> %d tokens (+%d padding); "
            "bootstrap sealed at %d, the prelude owns the %d token(s) above it",
            len(self.files), self.aligned.tokens_before, self.aligned.tokens_after,
            self.aligned.padding_tokens, head.tokens_after,
            self.aligned.tokens_after - head.tokens_after)
        return self.aligned

    @property
    def prefix(self) -> str:
        """The stable system message: aligned if `align()` has run, else the
        bare bootstrap text plus the prelude (a test or a tier-less start)."""
        return self.aligned.text if self.aligned else self.base_prefix

    @property
    def prelude_blocks(self) -> int:
        """How many cache blocks a prelude change invalidates. One, by design."""
        if self.aligned is None or self.bootstrap_aligned is None:
            return 0
        return (self.aligned.tokens_after - self.bootstrap_aligned.tokens_after) // self.block

    # -- the session's history (task 13 Part E) -----------------------------
    def session_history(self, session_id: str) -> SessionHistory:
        """The region for one session, created on first sight."""
        region = self.histories.get(session_id)
        if region is None:
            region = SessionHistory(
                session_id, block=self.block, max_blocks=self.history_max_blocks,
                robot_label=self.history_robot_label, turn_chars=self.history_turn_chars,
                layout=self.history_layout,
                fold_silence_s=self.history_fold_silence_s,
                fold_backstop_blocks=self.history_fold_backstop_blocks)
            self.histories[session_id] = region
        return region

    def refresh_history(self, session_id: str) -> SessionHistory | None:
        """Read the session's new `turns` rows into its region.

        `None` when no `HistorySource` was given, which is the no-history
        prompt every caller sent before task 13.
        """
        if self.history is None or not session_id:
            return None
        region = self.session_history(session_id)
        self.history.refresh(region)
        return region

    def seal_history(self, session_id: str,
                     count_tokens: TokenCounter | None = None) -> HistoryReseed | None:
        """Re-pad one session's region to the next whole block. Blocking.

        The `/tokenize` half of a reseed. `count_tokens` defaults to the
        assembler's own counter; the process passes
        `Brain.prefix_token_counter()`, so the region is sealed by the same
        engine, with the same tools on the count, that sealed the bootstrap
        files and the prelude below it.

        Requires an alignment: the region sits on top of the aligned prefix and
        its boundary is measured from that prefix's own. Before `align()` has
        run there is nothing to sit on and this is a no-op.

        Raises `StaleAlignmentError` (task 70 Part A.3) when that alignment's
        recorded size is not what its own text counts under `count_tokens` --
        the prefix moved and this seal would be measured from a base that no
        longer exists. A refusal, not a `None`: `None` here means "there was
        nothing to seal", which a caller is right to ignore, and this is the
        one thing a caller must not ignore.
        """
        region = self.histories.get(session_id)
        if region is None or self.aligned is None or not region.entries:
            return None
        counter = count_tokens or self.count_tokens
        # TASK 70 PART A.3, AND THIS ONE COMPARISON IS THE WHOLE FAULT.
        # `region.seal` computes the region's size as
        # `aligned.tokens_after - base_tokens`, a subtraction of two counts
        # that are only comparable if they were taken of the same prompt by
        # the same counter. `self.aligned.tokens_after` was recorded when
        # `align()` last ran; `counter` renders the tool specs AS OF NOW
        # (`Brain.prefix_token_counter`). Between a family landing and
        # `realign_and_rewarm` finishing they are two different prompts, and
        # `align()` only assigns `self.aligned` at its end, so a seal that
        # lands inside a realign subtracts a nine-tool count from an
        # eight-tool one and records a region 164 tokens larger than it is --
        # for ever, because the region keeps the BYTES the alignment produced
        # and not the target (`history.py`, `_sealed_text`).
        #
        # So the base is re-counted here, with the counter this seal is about
        # to use, and a disagreement refuses the seal. Refusing rather than
        # re-aligning: `align()` would move the prefix the brain is serving
        # from underneath `Brain.aligned` and `Brain.aligned_tool_specs`
        # without a re-warm, which is the same class of fault one level up.
        # `Brain.reseal_history` and `Brain._seal_before_warm` both record the
        # failure and keep the previous seal, and the realign that made the
        # base stale re-seals every region itself when it settles
        # (`Brain.realign_and_rewarm`).
        #
        # One extra `/tokenize` POST per seal, on the worker thread the seal
        # already runs on, against up to ten for the alignment it guards.
        base_now = counter(self.aligned.text)
        if base_now != self.aligned.tokens_after:
            raise StaleAlignmentError(
                f"the aligned prefix counts {base_now} tokens now and was "
                f"sealed at {self.aligned.tokens_after}: session {session_id} "
                f"would be sealed against a base measured with another tool "
                f"set, and would keep the difference in its bytes"
            )
        aligner = PrefixAligner(counter, block=self.block, logger=self.log)
        reseed = region.seal(self.aligned.text, self.aligned.tokens_after, aligner)
        if reseed is not None:
            self.reseeds.append(reseed)
            self.log.info(
                "history: session %s re-sealed (%s) -- %d turn(s), %d block(s) -> %d, "
                "prefix %d -> %d tokens, %d filler words%s",
                reseed.session_id, reseed.reason, reseed.turns, reseed.blocks_before,
                reseed.blocks_after, reseed.prefix_tokens_before,
                reseed.prefix_tokens_after, reseed.filler_words,
                f", {reseed.dropped} oldest turn(s) dropped" if reseed.dropped else "",
            )
        return reseed

    def history_health(self, session_id: str | None = None) -> dict[str, Any]:
        """`/health.history`: the named session's region, and every other one."""
        sessions = sorted(self.histories)
        primary = session_id if session_id in self.histories else (
            sessions[0] if sessions else None)
        body: dict[str, Any] = {
            "enabled": self.history is not None,
            "layout": self.history_layout,
            "max_blocks": self.history_max_blocks,
            "sessions": len(self.histories),
            "reseeds": sum(r.reseeds for r in self.histories.values()),
        }
        if primary is not None:
            body.update(self.histories[primary].health())
        else:
            body.update({"session": session_id, "turns": 0, "tokens": 0, "blocks": 0,
                         "sealed_at": None, "reseeds": 0})
        if len(sessions) > 1:
            body["others"] = [self.histories[s].health() for s in sessions if s != primary]
        return body

    # -- per turn ----------------------------------------------------------
    def build(self, user_text: str, *, recall: str = "", room: str | None = None,
              self_block: str | None = None, speaker: str | None = None,
              now: float | None = None, session_id: str | None = None,
              system_context: str = "",
              sealed_only: bool = False) -> AssembledContext:
        """One turn's `messages`, with the tail cut to the budget.

        The tail is the live blocks in the rules' order, then recall, then the
        user's words. `docs/rules/brain-core.md` section 8: "Live block order
        `## Now` -> `## Room model (live)` (or the blind block) -> `## Self
        (live)`", carried verbatim, with the clock first for its recorded
        reason -- "Authoritative wall clock first, so it anchors everything
        below it (and the resident stops guessing the time from room
        lighting)"; then "dynamic prefix order: prelude -> live -> recall".

        `room` and `self_block` default to the `live` source's rendering of the
        store's rows; passing them explicitly is the test seam and the way a
        caller with rows already in hand avoids a second read.

        `recall` is Part C's rendered block, handed in rather than fetched:
        recall is an awaited call under a 0.4 s deadline and "recall is
        garnish" (section 11) -- an empty string is the failure mode, and
        `build` stays synchronous.

        `session_id` is task 13 Part E's one addition to this signature, and
        the only thing the engine has to hand over: given it, the assembler
        reads that session's own `turns` rows itself (`history.HistorySource`)
        and puts them in the stable prefix, between the prelude's block
        boundary and the tail. Omitted -- the prefix warm, a test, every caller
        before this task -- the prompt carries no history at all and the prefix
        is byte-for-byte what task 12 sealed. The current turn's user row is
        held back until its run is terminal, so it appears once, in the tail,
        and joins the history on the turn after.

        `sealed_only` is TASK 46's tail item and belongs to the prefix warm
        and nothing else: the prompt ends at the SEALED BOUNDARY -- the stable
        prefix plus the session's history region -- with no `now`, no `room`,
        no `self`, no recall and no user words, and therefore no
        `system_context` either. `user_text` is ignored on this path.

        WHY A WARM MUST NOT RENDER A TAIL IT CANNOT CACHE (46 Part P, read
        2026-09-19 on gx10-1): the warm's tail measured **291-318 tokens** and
        **0 of them were ever reused by a turn**. The cache unit is **800**
        (the gcd of all 144 tier-A `cached_tokens` that day), prefix and
        history are both padded to 800, and the whole tail is under half a
        block -- so it starts on-grid and can never join a hittable block. The
        one `system_sha`-matched warm/turn pair cached exactly `14,400 +
        3x800`, the system-message boundary, with not one tail token carried.
        `## Self` was byte-identical across three renders and STILL
        unreusable, because the room block above it changes length (`Seen 1 s
        ago` -> `Seen 0 s ago`) and moves its offset: **prefix caching is
        positional.**

        The saved ~290 ms per warm is incidental. The point is the PROBE: with
        the tail gone, a warm's `uncached` reads `SEALED_TAIL_TOKENS` while
        the prefix is resident and 800xk when a block has been evicted -- a
        clean eviction signal, where a flat ~310 every time cannot tell
        "still resident" from "evicted and re-paid".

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
        if sealed_only:
            # TASK 46, the tail item: the prompt ENDS AT THE SEALED BOUNDARY.
            # No live blocks are even rendered -- not trimmed to nothing,
            # never read -- so this path takes no `state`/`entities` rows and
            # cannot be made to differ by a clock that moved.
            fitted: list[TailBlock] = []
            tail_tokens, truncated, directive = 0, [], ""
        else:
            user = f"{speaker}: {user_text}" if speaker else user_text
            if room is None:
                room = self.live.room(stamp) if self.live is not None else ""
            if self_block is None:
                self_block = self.live.self_block(stamp) if self.live is not None else ""
            slots = [
                TailBlock("now", render_now(stamp, self.tz), protected=True),
                TailBlock("room", room or ""),
                TailBlock("self", self_block or ""),
                TailBlock("recall", recall),
                TailBlock("user", user, protected=True),
                TailBlock("system_context", (system_context or "").strip(), protected=True),
            ]
            fitted, tail_tokens, truncated = fit_tail(
                slots, budget=self.tail_budget, count_tokens=self.count_tokens)
            directive = next(b.text for b in fitted if b.name == "system_context")
        prefix = self.prefix
        region = self.refresh_history(session_id or "")
        history_text = region.region_text() if region is not None else ""
        prefix_tokens = (self.aligned.tokens_after if self.aligned
                         else self.count_tokens(prefix))
        if history_text:
            prefix += history_text
            prefix_tokens += (region.sealed_blocks * self.block if region.sealed_blocks
                              else self.count_tokens(history_text))
        messages = apply_system_context([{"role": "system", "content": prefix}], directive)
        # **THE EMPTY USER MESSAGE IS NOT AN OVERSIGHT AND MUST NOT BE
        # "TIDIED" AWAY.** This template answers `400 "No user query found in
        # messages."` to a system-only list (measured twice on this engine,
        # `/tokenize` and the chat endpoint), so the floor is system + empty
        # user, `SEALED_TAIL_TOKENS` above the boundary and not zero.
        messages.append({"role": "user",
                         "content": "" if sealed_only else render_tail(
                             [b for b in fitted if b.name != "system_context"])})
        if region is not None and region.needs_reseal:
            self._signal_reseed(region)
        return AssembledContext(
            messages=messages, prefix_tokens=prefix_tokens, tail_tokens=tail_tokens,
            slots=tuple(fitted), truncated=tuple(truncated),
            history_tokens=region.tokens if region is not None else 0,
            history_turns=region.turns if region is not None else 0,
            history_blocks=region.blocks if region is not None else 0)

    def _signal_reseed(self, region: SessionHistory) -> None:
        """Tell the process the region has outgrown its seal, and serve anyway.

        The turn in hand keeps the region it was built with: a reseal changes
        the padding under the prefix, and doing that between a paced turn's
        bursts -- or between a tool call and its result -- would make
        `continue_final_message` resume a prompt the engine never saw. The
        handler runs after this turn, throttled, and the next turn gets the new
        seal. Never raises: a brain that could not schedule a re-warm is a
        brain with a slightly off-boundary prefix, not a lost turn.
        """
        if self.on_history_reseed is None:
            return
        try:
            self.on_history_reseed(region)
        except Exception:  # noqa: BLE001 - a re-warm is never worth the turn
            self.log.exception("history: the reseed hook failed for session %s",
                               region.session_id)
