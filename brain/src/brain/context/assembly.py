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

import asyncio
import collections
import contextlib
import dataclasses
import inspect
import logging
import pathlib
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any
from zoneinfo import ZoneInfo

from mind.common import HIS_NAME, WEB_SOURCE, typed_head
from mind.engagement import TALK_LIVELY

from ..row_keys import MIND_INNER_LIFE_STATE_KEY, MIND_LAST_THOUGHT, ROOM_GIST
from ..store.holders import HolderStopped
from . import bootstrap as _bootstrap
from . import invited as _invited
from .align import (
    BLOCK_TOKENS,
    AlignedPrefix,
    ElasticSpan,
    PrefixAligner,
    StaleAlignmentError,
    seal_user_turn,
)
from .blocks import (
    DEFAULT_TZ,
    GIST_MAX_AGE_S,
    GIST_MAX_CHARS,
    PAGE_NO_ROOM,
    PAGE_NOT_SUBJECT,
    PAGE_ON_TURN_ROOM_TOKENS,
    PAGE_OWN_LINE,
    PAGE_STALE_LIST,
    REMARK_TAIL_BUDGET_TOKENS,
    ROOM_BUDGET_TOKENS,
    ROOM_FRESH_S,
    SELF_BUDGET_TOKENS,
    SELF_EXTRA_KEYS,
    SELF_LINES,
    SUBCONSCIOUS_CARRIED_KEY,
    SUBCONSCIOUS_SURFACE_KEY,
    TAIL_BUDGET_TOKENS,
    TailBlock,
    TokenCounter,
    approx_tokens,
    as_epoch,
    fit_tail,
    last_thought_on,
    matches_on_turn,
    noticed_line,
    on_my_mind_on_turn_matched,
    one_view_instruction,
    pick_noticed,
    render_now,
    render_on_my_mind_on_turn,
    render_other_reading,
    render_page_on_turn,
    render_room,
    render_self,
    render_tail,
    render_thought,
    room_sight_of,
    scene_line,
    stale_on_turn,
    view_cost,
    views_of,
    without_views,
)
from .history import (
    DEFAULT_FOLD_BACKSTOP_BLOCKS,
    DEFAULT_FOLD_SILENCE_S,
    DEFAULT_LAYOUT,
    DEFAULT_ROBOT_LABEL,
    HISTORY_TURN_CHARS,
    NO_TAIL_SESSIONS,
    READ_TAIL_HERE,
    HeldHistory,
    HistoryReseed,
    HistorySource,
    SessionHistory,
    history_ceiling,
    tail_messages,
)
from .invited import InvitedMind

_LOG = logging.getLogger(__name__)

#: The delimiter that opens the `system_context` section of the system
#: message. Task 10 Part A.1: a fenced, named section, so the model can tell
#: the standing prompt from one turn's directive, and so a reader of a
#: captured prompt can too.
SYSTEM_CONTEXT_HEADER = "--- system_context ---"
SYSTEM_CONTEXT_DELIM = "\n\n" + SYSTEM_CONTEXT_HEADER + "\n"

#: The tail slot the directive occupies, named once. `build` writes it, the
#: two readers below it read it, and task 98's block walk reads it a third
#: time; CLAUDE.md's rule is that a reader and a writer share the key as one
#: constant, never as three strings.
SYSTEM_CONTEXT_SLOT = "system_context"

#: The tail slot the room-and-scene block occupies, named once, for the same
#: reason as the line above. TASK 104 ITEM 4 gave that slot a THIRD reader --
#: the turn engine, which takes the FITTED slot's text (post-trim, the bytes
#: the model got) to put its length and its hash on the `turn_request` ledger
#: row -- and the engine lives in another package, which is exactly the hop
#: `pcm_sec`/`pcm_seconds` fell down.
ROOM_SLOT = "room"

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


async def read_ambient(assembler: Any, text: str, *, session_id: str) -> dict[str, Any]:
    """BRIEF 905: an ambient build's (the warm's) live reads, taken ahead on a
    worker thread (`take_ahead`) as a turn's are (618), as the `build`
    keyword that serves them (`{"ahead": reads}`), or `{}`: reads that raise,
    or an assembler without `take_ahead`, and the build reads as before.

    Live 12-08 21:54-22:02Z: since 900 a warm starts at every reply landing,
    while the reply plays, and its `assembler.build` read every live block
    ON THE LOOP. His next turn's reads, on their worker, could not resume
    the turn until that build gave the loop back: 878-1,869 ms in
    `ahead_ms`. The same reads and the same render, off the loop."""
    take = getattr(assembler, "take_ahead", None)
    if not callable(take) or not session_id:
        return {}
    try:
        ahead = await asyncio.to_thread(take, session_id, user_text=text)
    except HolderStopped:
        #: BRIEF 908: refused at the stop; never read on the loop instead.
        raise
    except Exception:  # noqa: BLE001 - unread is read where it is asked for
        _LOG.debug("assembly: the ambient build's reads were not taken ahead",
                   exc_info=True)
        return {}
    return {} if ahead is None else {"ahead": ahead}


async def build_ambient(assembler: Any, text: str, *, session_id: str,
                        **kwargs: Any) -> Any:
    """BRIEF 905: `assembler.build` for ambient work, its reads taken ahead
    (`read_ambient`) and the build on the loop from them."""
    ahead = await read_ambient(assembler, text, session_id=session_id)
    return assembler.build(text, session_id=session_id, **kwargs, **ahead)


def _directive_units(text: str) -> Any:
    """BRIEF 962: the directive's whole units for `fit_tail` (`l4.frame_units`),
    None for a directive with no closing instruction."""
    from ..social.l4 import frame_units

    return frame_units(text)


def _directive_closing(text: str) -> str | None:
    """BRIEF 962: the directive's closing instruction (`l4.frame_closing`)."""
    from ..social.l4 import frame_closing

    return frame_closing(text) if str(text or "").strip() else None


class FrameWithoutPoint(RuntimeError):
    """BRIEF 962b: a social frame that opens an urge and carries no point is
    never sent (`l4.frame_point` is "")."""


def _directive_point(text: str) -> str | None:
    """BRIEF 962b: the item's point as the directive words it (`l4.frame_point`)."""
    from ..social.l4 import frame_point

    return frame_point(text) if str(text or "").strip() else None


def _directive_social(text: str) -> bool:
    """BRIEF 963: is the directive a social frame (`l4.social_frame`)?"""
    from ..social.l4 import social_frame

    return social_frame(text)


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


# =============================================================== task 98: the
# console's prompt ring. **MEMORY ONLY, AND THAT IS THE DESIGN.**
#
# Ryan asked to see "all the context that's fed to the robot each prompt in its
# own tab". The prompt is his conversation -- his turns, the robot's replies,
# his memories -- and this repo's privacy rule is that his words live in the
# brain's own store and NOTHING ELSE records them. So the ring:
#
#   * writes nothing: not a `state` row, not a `ledger` row, not a log line,
#     not a file, not a metric. A restart empties it, and that is correct.
#   * never logs the text, at any level, including on its own error path --
#     the `except` below logs the exception's TYPE and not the exception,
#     because a rendered block in a traceback is the same leak as an echoed
#     env file;
#   * holds no text on `PromptBlock` at all (a block is a span: name, kind,
#     tokens, offsets), and marks `CapturedPrompt.system`, `.user` and
#     `.scene` `repr=False`, so no `repr()`, `%r` or dataclass print of a ring
#     entry can put his prompt in a transcript;
#   * is bounded per session (`PROMPT_RING_PER_SESSION`) AND in sessions
#     (`PROMPT_RING_SESSIONS`, least-recently-built evicted first), because a
#     brain that ran for a week and met a new session id every hour would
#     otherwise keep every one of them.
#
# The one reader is `GET /api/prompt*` behind `CONSOLE_TOKEN`
# (`brain/console/prompt_views.py`, `docs/contracts/console-api.md`): his own
# console, his own token, his own words.

#: How many assembled contexts the ring keeps PER SESSION. Twenty turns is
#: what the picker shows; the 21st evicts the oldest of that session and of
#: no other.
PROMPT_RING_PER_SESSION = 20

#: How many sessions the ring keeps at once, least-recently-built evicted
#: first. One process serves the robot's session, the inner voice's, the
#: appraiser's and any probe's, so this is not one: it is small enough that
#: the whole ring is bounded (sessions x per-session x one prompt) and large
#: enough that the robot's session is never evicted by ambient traffic.
PROMPT_RING_SESSIONS = 8

#: `PromptBlock.kind` values that sit BELOW the seal -- the part of the system
#: message the engine's prefix cache can hit. Everything else (the per-turn
#: directive, every tail slot) is paid for on every single turn.
SEALED_KINDS = ("bootstrap", "prelude", "filler", "history")


@dataclasses.dataclass(frozen=True)
class PromptBlock:
    """One named span of one message: what it is, what it cost, whether it moved.

    **It carries no text.** `start`/`end` index into `CapturedPrompt.system` or
    `.user` (see `CapturedPrompt.text_of`), so a block can be named, counted
    and logged without the prompt travelling with it.

    `tokens` is the assembler's own counter over this block's own text -- the
    same `count_tokens` that built the turn -- except on a tail slot, where it
    is the count of the slot's text as `fit_tail` counted it, so the slots sum
    to `AssembledContext.tail_tokens` exactly rather than approximately.

    `cached` is three-valued on purpose: True below the seal and byte-identical
    to the previous assembly of this session, False above the seal or changed,
    and **None when the ring has no earlier assembly to compare against** --
    the engine may well hold the block, and a ring that said "recomputed"
    because it had only just started would be asserting something it does not
    know.
    """

    name: str
    kind: str
    #: Which message this span is in: `system` or `user`.
    role: str
    tokens: int
    start: int = -1
    end: int = -1
    cached: bool | None = None
    why: str = ""
    note: str = ""

    @property
    def chars(self) -> int:
        return 0 if self.start < 0 else self.end - self.start

    @property
    def sealed(self) -> bool:
        """Is this span below the seal (cacheable), whatever it did this turn?"""
        return self.kind in SEALED_KINDS


@dataclasses.dataclass(frozen=True)
class CapturedPrompt:
    """One turn's assembled context, as the ring holds it.

    `system` and `user` are the two message bodies verbatim -- they are the
    point of the tab -- and both are `repr=False` for the reason the module
    comment gives.
    """

    id: int
    session_id: str
    #: The clock the turn was built with, and the first build of this turn.
    at: float
    first_at: float
    #: How many times this same turn was assembled (a paced turn is built once
    #: per burst and once per tool iteration; they are one entry, the last).
    assemblies: int
    system: str = dataclasses.field(repr=False)
    user: str = dataclasses.field(repr=False)
    blocks: tuple[PromptBlock, ...] = ()
    seal: Mapping[str, Any] = dataclasses.field(default_factory=dict)
    prefix_tokens: int = 0
    tail_tokens: int = 0
    history_tokens: int = 0
    history_turns: int = 0
    history_blocks: int = 0
    truncated: tuple[str, ...] = ()
    scene: Mapping[str, Any] | None = dataclasses.field(default=None, repr=False)
    #: What makes two assemblies the same turn. See `PromptRing.record`.
    key: tuple[Any, ...] = dataclasses.field(default=(), repr=False)
    #: BRIEF 582: the conversation's tail, `(role, text)` oldest first,
    #: between the system message and the last user message (`user`, which
    #: carries the tail slots and his words).
    tail: tuple[tuple[str, str], ...] = dataclasses.field(default=(), repr=False)

    def text_of(self, block: PromptBlock) -> str:
        """The block's own text, sliced out of the message it spans."""
        source = self.system if block.role == "system" else self.user
        return "" if block.start < 0 else source[block.start:block.end]

    @property
    def messages(self) -> tuple[tuple[str, str], ...]:
        """The messages, in the order the gateway sends them (BRIEF 582: the
        conversation's tail between the system message and the last)."""
        return (("system", self.system), *self.tail, ("user", self.user))

    @property
    def total_tokens(self) -> int:
        return self.prefix_tokens + self.tail_tokens


class PromptRing:
    """The last `per_session` assembled contexts of the last `sessions` sessions.

    In memory, per process. Nothing here writes to the store, the ledger, a
    file or a log line; `health()` is counts only.
    """

    def __init__(self, per_session: int = PROMPT_RING_PER_SESSION,
                 sessions: int = PROMPT_RING_SESSIONS) -> None:
        self.per_session = max(1, int(per_session))
        self.max_sessions = max(1, int(sessions))
        self._sessions: collections.OrderedDict[str, collections.deque[CapturedPrompt]] = \
            collections.OrderedDict()
        self._next_id = 1
        #: Counts, for `/api/prompt`'s header and for `/health`-shaped reading.
        self.recorded = 0        # entries appended
        self.coalesced = 0       # re-assemblies of a turn already held
        self.warms = 0           # sealed-boundary prefix warms, never held
        self.evicted = 0         # entries pushed out by the per-session bound
        self.evicted_sessions = 0

    # -- writing ------------------------------------------------------------
    def baseline(self, session_id: str, key: tuple[Any, ...]) -> CapturedPrompt | None:
        """The entry a new assembly is compared against for `cached`.

        The PREVIOUS TURN, not this turn's own earlier burst: an assembly whose
        key matches the newest entry is going to replace it, so the comparison
        has to skip it or every re-assembly would read "nothing changed".
        """
        bucket = self._sessions.get(session_id)
        if not bucket:
            return None
        if bucket[-1].key == key:
            return bucket[-2] if len(bucket) > 1 else None
        return bucket[-1]

    def record(self, entry: CapturedPrompt) -> CapturedPrompt:
        """Hold one assembly. Returns the entry as it was stored (with its id).

        A paced turn is assembled once per burst and once per tool iteration,
        and those are the same turn with the same words: an assembly whose
        `key` matches the newest entry of its session REPLACES it, keeping the
        original id (so a console URL stays valid) and counting the repeat.
        Otherwise it is appended, the oldest of that session falling off at
        `per_session`.
        """
        bucket = self._sessions.get(entry.session_id)
        if bucket is None:
            bucket = collections.deque(maxlen=self.per_session)
            self._sessions[entry.session_id] = bucket
        self._sessions.move_to_end(entry.session_id)
        if bucket and bucket[-1].key == entry.key and entry.key:
            held = bucket[-1]
            entry = dataclasses.replace(
                entry, id=held.id, first_at=held.first_at,
                assemblies=held.assemblies + 1)
            bucket[-1] = entry
            self.coalesced += 1
        else:
            entry = dataclasses.replace(entry, id=self._next_id)
            self._next_id += 1
            if len(bucket) == bucket.maxlen:
                self.evicted += 1
            bucket.append(entry)
            self.recorded += 1
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)
            self.evicted_sessions += 1
        return entry

    # -- reading ------------------------------------------------------------
    def latest(self, session_id: str | None = None) -> CapturedPrompt | None:
        if session_id:
            bucket = self._sessions.get(session_id)
            return bucket[-1] if bucket else None
        newest: CapturedPrompt | None = None
        # shadow-lint: ignore -- the `bucket` above is bound inside `if
        # session_id:`, which RETURNS on the next line, so this loop runs only
        # when that branch did not.
        for bucket in self._sessions.values():
            if bucket and (newest is None or bucket[-1].at >= newest.at):
                newest = bucket[-1]
        return newest

    def get(self, prompt_id: int) -> CapturedPrompt | None:
        for bucket in self._sessions.values():
            for entry in bucket:
                if entry.id == prompt_id:
                    return entry
        return None

    def entries(self, session_id: str | None = None) -> list[CapturedPrompt]:
        """Newest first, one session's or every session's."""
        if session_id:
            return list(reversed(self._sessions.get(session_id) or ()))
        out = [e for bucket in self._sessions.values() for e in bucket]
        out.sort(key=lambda e: e.at, reverse=True)
        return out

    def sessions(self) -> list[dict[str, Any]]:
        return [{"session_id": sid, "held": len(bucket),
                 "latest_id": bucket[-1].id if bucket else None,
                 "latest_at": bucket[-1].at if bucket else None}
                for sid, bucket in self._sessions.items()]

    def health(self) -> dict[str, Any]:
        """Counts only. No session's text, and no text at all."""
        return {"per_session": self.per_session, "max_sessions": self.max_sessions,
                "sessions": len(self._sessions),
                "held": sum(len(b) for b in self._sessions.values()),
                "recorded": self.recorded, "coalesced": self.coalesced,
                "warms_skipped": self.warms, "evicted": self.evicted,
                "evicted_sessions": self.evicted_sessions}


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

    BRIEF 941 (a), decision 393: the person read takes STANDING people only
    (`retired_mark` '': no `merged_into`, no `retired_reason`), on migration
    0034's `entities_person_standing`, so a merged or retired row never sits
    inside the LIMIT and pushes a live person off the roster.
    """
    rows = list(store.query("entities", where={"kind": "person", "retired_mark": ""},
                            order="last_seen desc", limit=persons))
    rows += list(store.query("entities", where={"kind": "object"},
                             order="last_seen desc", limit=objects))
    return rows


#: BRIEF 380 (1): how many `sev_event` rows one turn reads, newest first. A
#: SCAN WIDTH, not a line count -- `blocks.happening` keeps the emitted events
#: of the last 180 s and prints five. 875 describes a day is one every ~100 s
#: on average and a burst of motion fires every few seconds, so 40 covers the
#: window on the busiest minute; the read is migration 0016's indexed
#: `(source, event, id desc)`, never a source scan.
SCENE_EVENT_SCAN = 40
#: Perception's ledger source and SEV's event, the writer's own spellings
#: (`perception/sev.py`: `SEV_WRITER` appends under `perception`).
SCENE_EVENT_SOURCE = "perception"


def scan_scene_events(store: Any, *, limit: int = SCENE_EVENT_SCAN) -> list[dict[str, Any]]:
    """The newest `sev_event` ledger rows, newest first. A store error is the
    caller's to swallow. BRIEF 380; one reader for the room block and the
    inner life's scene trigger, so the two cannot disagree about what happened.
    """
    from ..row_keys import SEV_EVENT

    return list(store.query("ledger", where={"source": SCENE_EVENT_SOURCE,
                                             "event": SEV_EVENT},
                            order="id desc", limit=int(limit)))


#: BRIEF 618: every `state` key `LiveBlockSource` reads for one build, so a
#: build served from `take_ahead` reads none of them on the loop.
LIVE_STATE_KEYS: tuple[str, ...] = tuple(dict.fromkeys((
    "room_now", ENROLMENT_PROVISIONAL_KEY, MIND_INNER_LIFE_STATE_KEY,
    SUBCONSCIOUS_SURFACE_KEY, SUBCONSCIOUS_CARRIED_KEY,
    *(key for key, _ in SELF_LINES), *SELF_EXTRA_KEYS)))


@dataclasses.dataclass(frozen=True)
class LiveReads:
    """BRIEF 618: one build's live-block reads, taken on a worker thread.

    `RunEngine` awaits `ContextAssembler.take_ahead` before it builds a turn's
    messages and hands the answer to `build`, so the loop renders the blocks
    from rows already read -- the same rows, read through the store's read
    connections an `await` before the build, instead of a dozen `get`s and
    five queries on the loop inside it (live 2026-11-24: 17 of 616's
    `loop.reply_hold` rows were `own_line.ended_after`'s query, 5 more these
    `get`s). A read that raised is kept as what the live read made of it
    (no row, no entities, no line)."""

    session_id: str
    states: Mapping[str, Any]
    entities: tuple[dict[str, Any], ...]
    events: tuple[dict[str, Any], ...]
    lexicon: Any
    own_line: str
    bid: Any
    #: BRIEF 715 (c): the record's section for a turn of his that challenges
    #: a recount (`social.log_check.block`), searched here; "" otherwise.
    log_check: str = ""
    #: BRIEF 720 (c): the camera lines his corrections closed for this
    #: exchange (`social.sight_close.reads`): `{"ids", "stems", "by"}`.
    sight_closed: Mapping[str, Any] = dataclasses.field(default_factory=dict)
    #: BRIEF 750: the follower's note as the reply reads it
    #: (`social.thread_note.block`: frozen at his onset); "" for none.
    thread: str = ""
    #: BRIEF 793 (1): `HistorySource.hold_tail`'s reads (`history.HeldTail`),
    #: taken here with the rest by `ContextAssembler.take_ahead`; None when
    #: they are not there, and then the build keeps the hold it has and
    #: reads nothing for it (`hold_tail`'s docstring says why that is right).
    tail: Any = None
    #: BRIEF 859b (3): his withdrawal named no single ask: the open asks by
    #: subject and the question which (`mind.asked.ask_which_block`); "".
    ask_which: str = ""
    #: BRIEF 888 (b): what it has worked out on an ask his turn is on
    #: (`mind.asked.working_block`); "".
    ask_working: str = ""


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
        #: TASK 230 step 2's one-shot: the wall clock at which the CURRENT blind
        #: stretch began, or None when the last block rendered a roster. It lives
        #: here rather than in `render_room` because the block is a pure function
        #: of its row by design (`blocks.py`'s own note) and because this object
        #: is per-process, so the clause fires once per transition and not once
        #: per reader. It is deliberately NOT persisted: after a brain restart
        #: there is no conversation history carrying the stale blind sentence, so
        #: there is nothing to correct and the clause would be noise.
        self._blind_since: float | None = None
        #: BRIEF 618: the reads `take_ahead` took for the build now running
        #: (`serving`), or None: read live.
        self._ahead: LiveReads | None = None
        #: BRIEF 720 (3): the scene events the last rendered room block
        #: carried (ledger ids), for the turn_request row. Set by every render.
        self.shown_events: tuple[int, ...] = ()

    def take_ahead(self, session_id: str | None, *, user_text: str = "",
                   pending: str = "") -> LiveReads:
        """BRIEF 618: every read one build makes here, for a worker thread.
        Reads only: no clock, no render, nothing kept on this object. BRIEF 715
        (c): `user_text` is his turn, for the challenge's search of the log.
        BRIEF 733 (B): `pending` is his turn's words when the build is HIS
        (a voice turn), whose row may not be written yet (`own_line.block`);
        "" for any other build."""
        #: BRIEF 905: each read stamps its end (`ahead_laps.lap`), so a slow
        #: turn's `ahead_ms` names the read that carried it.
        from . import ahead_laps as _laps

        states = {key: self._read_state(key) for key in LIVE_STATE_KEYS}
        _laps.lap("states")
        try:
            entities = tuple(scan_entities(self.store, persons=self.person_limit,
                                           objects=self.entity_limit))
        except Exception:  # noqa: BLE001
            self.log.debug("live blocks: entities unreadable", exc_info=True)
            entities = ()
        _laps.lap("entities")
        try:
            events = tuple(scan_scene_events(self.store))
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("live blocks: scene events unreadable", exc_info=True)
            events = ()
        _laps.lap("events")
        from mind import asked as _asked
        from mind import subject

        from ..social import last_bid as _last_bid
        from ..social import log_check as _log_check
        from ..social import own_line as _own_line
        from ..social import sight_close as _sight_close
        from ..social import thread_note as _thread_note

        session = str(session_id or "")
        lexicon = subject.lexicon(self.store)
        _laps.lap("lexicon")
        #: BRIEF 733 (B): his words, for a build read ahead of his row.
        own_line = _own_line.block(self.store, session_id=session,
                                   pending=str(pending or ""))
        _laps.lap("own_line")
        bid = _last_bid.block_reads(self.store)
        _laps.lap("bid")
        log_check = _log_check.block(self.store, session_id=session,
                                     user_text=str(user_text or ""))
        _laps.lap("log_check")
        sight_closed = _sight_close.reads(self.store, session_id=session,
                                          user_text=str(user_text or ""))
        _laps.lap("sight")
        thread = _thread_note.block(self.store, session)
        _laps.lap("thread")
        ask_which = _asked.ask_which_block(self.store)
        _laps.lap("ask_which")
        ask_working = _asked.working_block(
            self.store, session=session, pending=str(pending or user_text or ""),
            lexicon=lexicon)
        _laps.lap("ask_working")
        return LiveReads(
            session_id=session, states=states, entities=entities, events=events,
            lexicon=lexicon, own_line=own_line, bid=bid, log_check=log_check,
            sight_closed=sight_closed, thread=thread, ask_which=ask_which,
            ask_working=ask_working)

    @contextlib.contextmanager
    def serving(self, ahead: LiveReads | None) -> Iterator[None]:
        """BRIEF 618: answer this source's reads from `ahead` until the block
        ends. On the loop, around one synchronous build: nothing else runs
        between its set and its clear."""
        before = self._ahead
        self._ahead = ahead
        try:
            yield
        finally:
            self._ahead = before

    def _state(self, key: str) -> Any:
        ahead = self._ahead
        if ahead is not None and key in ahead.states:
            return ahead.states[key]
        return self._read_state(key)

    def _read_state(self, key: str) -> Any:
        try:
            row = self.store.get("state", key)
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("live blocks: state %r unreadable", key, exc_info=True)
            return None
        return None if row is None else row.get("json")

    def room(self, now: float) -> str:
        return self.room_and_gist(now)[0]

    def room_and_gist(self, now: float, *,
                      for_reply: bool = True) -> tuple[str, Mapping[str, Any] | None]:
        """The rendered room block, and the scene gist the row carried.

        Two returns from one read, and the second is task 98's whole reason for
        touching this method: `render_room` clamps the gist to
        `GIST_MAX_CHARS` and folds it into one `Scene (vlm, ...)` line, so the
        FULL text -- p50 333 chars of it, `blocks.GIST_MAX_CHARS`'s note --
        exists nowhere the console could see. It is handed back here rather
        than re-read at the route, because a second read a minute later is a
        different gist and would caption the turn with a scene the model never
        saw. The payload is `state.room_now.gist` exactly as
        `perception/room.py:_gist_fold` wrote it (`text`, `ts`, `age_s`,
        `tier`, `etag`); `None` when the row carries no fold.
        """
        room = self._state("room_now")
        ahead = self._ahead
        if ahead is not None:
            entities, events = list(ahead.entities), list(ahead.events)
        else:
            try:
                entities = scan_entities(self.store, persons=self.person_limit,
                                         objects=self.entity_limit)
            except Exception:  # noqa: BLE001
                self.log.debug("live blocks: entities unreadable", exc_info=True)
                entities = []
            try:
                events = scan_scene_events(self.store)
            except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
                self.log.debug("live blocks: scene events unreadable", exc_info=True)
                events = []
        shown: list[int] = []
        text = render_room(room, entities, now=now,
                           budget=self.room_budget, count_tokens=self.count_tokens,
                           provisional=self._provisional(now),
                           seeing_after_blind_s=self._blind_transition(room, now),
                           events=events, closed=self.sight_closed(), shown=shown,
                           for_reply=for_reply)
        self.shown_events = tuple(shown)
        gist = room.get(ROOM_GIST) if isinstance(room, Mapping) else None
        return text, (gist if isinstance(gist, Mapping) else None)

    def _blind_transition(self, room: Any, now: float) -> float | None:
        """How long the robot was blind, on the FIRST seeing block after a
        blind stretch, and None on every other block. Task 230 step 2.

        The one-shot is the assignment to None on the way out: the clause is
        returned once and the stretch is forgotten, so the NEXT block gets None
        even though it is also a seeing block. Driven both ways by
        `test_the_transition_clause_fires_once_and_not_on_the_next_block`.

        A store read that failed open to `room is None` counts as blind, which
        is the honest reading -- a brain that cannot read the row cannot see --
        and means a store hiccup mid-conversation is also corrected once when
        it clears.
        """
        if room_sight_of(room, now, fresh_s=ROOM_FRESH_S).blind:
            if self._blind_since is None:
                self._blind_since = now
            return None
        if self._blind_since is None:
            return None
        blind_for = max(0.0, now - self._blind_since)
        self._blind_since = None
        return blind_for

    def _provisional(self, now: float) -> dict[str, str]:
        """Task 32 Part B.2: entity key -> an unconfirmed name, from one row.

        One `get` of `enrolment.provisional`, not a scan: `brain/tools/enrolment.py`
        keeps every pending name in that single row precisely so this costs the
        same as any other live block line.
        """
        return provisional_names(self._state(ENROLMENT_PROVISIONAL_KEY), now)

    def last_thought(self) -> Mapping[str, Any] | None:
        """`state.mind.inner_life.last_thought`, or None. **BRIEF 330.**

        One keyed `get`, like every other read here, and read on every turn
        rather than cached for this class's own stated reason.

        **None COVERS TWO DIFFERENT FACTS ON PURPOSE** -- no row at all (the
        faculty has never run, or is off) and a cursor row with no
        `last_thought` (it has run and no pass closed with a line) -- because
        nothing downstream acts differently on them: both mean no pass has a
        thought to carry. What is NOT merged into None is a `last_thought`
        payload that is present and unusable (blank text, no `at`): that comes
        back as the mapping it is and `render_thought` refuses it, so a future
        writer of a malformed row is refused by the renderer's own arms rather
        than hidden by this read.

        It takes no `now`: unlike the room and the self block this is not a
        rendering, and the freshness rules belong to `render_thought`, which is
        where the turn the thought is compared against is known.
        """
        row = self._state(MIND_INNER_LIFE_STATE_KEY)
        if not isinstance(row, Mapping):
            return None
        thought = row.get(MIND_LAST_THOUGHT)
        return thought if isinstance(thought, Mapping) else None

    def room_unknown(self, now: float) -> bool:
        """BRIEF 745: `state.room_now` is past room-sense's bound
        (`mind.vitals.room_unknown`). One keyed `get`; never raises."""
        from mind.vitals import room_unknown

        try:
            return room_unknown(self._state("room_now"), now)
        except Exception:  # noqa: BLE001 - a read never costs a turn
            return False

    def subconscious_surface(self) -> Mapping[str, Any] | None:
        """BRIEF 457: `state.mind.subconscious.surface`, or None. One `get`."""
        row = self._state(SUBCONSCIOUS_SURFACE_KEY)
        return row if isinstance(row, Mapping) else None

    def subconscious_carried(self) -> tuple[Any, ...]:
        """BRIEF 463 (2): the spent thoughts' keys off
        `state.mind.subconscious.carried`, `()` for none. One `get`."""
        row = self._state(SUBCONSCIOUS_CARRIED_KEY)
        ids = row.get("ids") if isinstance(row, Mapping) else None
        return tuple(ids) if isinstance(ids, list) else ()

    def subject_lexicon(self) -> Any:
        """BRIEF 508: the store's lexicon for the one matcher
        (`mind.subject.lexicon`: two state reads). Never raises."""
        if self._ahead is not None:
            return self._ahead.lexicon
        from mind import subject

        return subject.lexicon(self.store)

    def own_line(self, session_id: str) -> str:
        """BRIEF 506 (1): the tail section for the robot's own unprompted line,
        when the turn being built is one of his that it still answers
        (`brain.social.own_line.block`), else "". Read-only; never raises."""
        ahead = self._ahead
        if ahead is not None and ahead.session_id == str(session_id or ""):
            return ahead.own_line
        from ..social import own_line as _own_line

        return _own_line.block(self.store, session_id=session_id)

    def ask_which(self, session_id: str) -> str:
        """BRIEF 859b (3): the question which ask he took back, when his
        withdrawal named no single one; else "". Never raises."""
        ahead = self._ahead
        if ahead is not None and ahead.session_id == str(session_id or ""):
            return str(getattr(ahead, "ask_which", "") or "")
        from mind import asked as _asked

        return _asked.ask_which_block(self.store)

    def ask_working(self, session_id: str, user_text: str = "") -> str:
        """BRIEF 888 (b): what it has worked out on an ask his turn is on
        (`mind.asked.working_block`), else "". Never raises."""
        ahead = self._ahead
        if ahead is not None and ahead.session_id == str(session_id or ""):
            return str(getattr(ahead, "ask_working", "") or "")
        from mind import asked as _asked

        return _asked.working_block(self.store, session=str(session_id or ""),
                                    pending=str(user_text or ""),
                                    lexicon=self.subject_lexicon())

    def thread(self, session_id: str) -> str:
        """BRIEF 750: the follower's note for the turn being built
        (`brain.social.thread_note.block`), else "". Never raises."""
        ahead = self._ahead
        if ahead is not None and ahead.session_id == str(session_id or ""):
            return ahead.thread
        from ..social import thread_note as _thread_note

        return _thread_note.block(self.store, session_id)

    def sight_closed(self, session_id: str | None = None) -> Mapping[str, Any]:
        """BRIEF 720 (c): what his corrections closed, from `ahead` (read by
        `take_ahead` on a worker thread); `{}` with no reads taken ahead, or
        for another session's build. Never raises."""
        ahead = self._ahead
        if ahead is None or (session_id is not None
                             and ahead.session_id != str(session_id or "")):
            return {}
        return dict(getattr(ahead, "sight_closed", None) or {})

    def log_check(self, session_id: str, user_text: str, now: float) -> str:
        """BRIEF 715 (c): the record's section for a turn of his that
        challenges a recount, from `ahead` (searched by `take_ahead` on a worker
        thread, BRIEF 715 (i)); "" with no reads taken ahead -- the search is
        never made on the loop. Never raises."""
        ahead = self._ahead
        if ahead is not None and ahead.session_id == str(session_id or ""):
            return str(getattr(ahead, "log_check", "") or "")
        return ""

    def bid_cause(self, now: float) -> tuple[str, dict[str, Any] | None]:
        """BRIEF 556: the line for the robot's own last wordless act and its
        record (`brain.social.last_bid.block`), or ("", None). Read-only."""
        from ..social import last_bid as _last_bid

        if self._ahead is not None:
            return _last_bid.block_from(self._ahead.bid, now=now)
        return _last_bid.block(self.store, now=now)

    def invited_reads(self, now: float) -> InvitedMind:
        """BRIEF 641: what the invited section is made of, read from the store
        (`invited.read_invited`). For a worker thread; never raises."""
        return _invited.read_invited(self.store, now=now)

    def talk_state(self, now: float) -> str:
        """BRIEF 633 (1): the state of the talk (`mind.engagement.talk_state`)
        off 632's row, the one the self block's clause reads. Never raises."""
        from mind import engagement

        try:
            held = self._state(engagement.STATE)
            return engagement.talk_state(held if isinstance(held, Mapping) else None, now)
        except Exception:  # noqa: BLE001 - a read never costs a turn
            self.log.debug("live blocks: the talk state unreadable", exc_info=True)
            return engagement.TALK_ORDINARY

    def self_block(self, now: float, prelude: str = "", inner: bool = False,
                   turn: str | None = None) -> str:
        rows = {key: self._state(key) for key, _ in SELF_LINES}
        rows.update({key: self._state(key) for key in SELF_EXTRA_KEYS})
        #: BRIEF 500 (3): the turn's own words, so the goal line is given to a
        #: turn on its subject only (`self_block._goal`).
        if turn is not None:
            from .self_block import TURN_TEXT_KEY
            rows[TURN_TEXT_KEY] = str(turn)
        #: BRIEF 404: what the sealed prelude carries, so the goal line has one
        #: owner (`self_block._goal`).
        if prelude:
            from .self_block import PRELUDE_TEXT_KEY
            rows[PRELUDE_TEXT_KEY] = prelude
        return render_self(rows, now=now, budget=self.self_budget,
                           count_tokens=self.count_tokens,
                           soma_enabled=self.soma_enabled, inner=inner)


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
    #: BRIEF 463 (5): the subconscious's line this prompt CARRIED, as the
    #: fitted tail kept it (`text`, `strength`, `ledger_id`, `rule`), or None.
    #: The engine records it on the request's row and spends it at the reply.
    noticed: Mapping[str, Any] | None = None
    #: BRIEF 556: the bid's cause line this prompt CARRIED (`at`, `state`,
    #: `text`), or None. The engine records it on the request's row.
    bid_cause: Mapping[str, Any] | None = None
    #: BRIEF 582: the conversation's tail as the message list carries it,
    #: `(role, text)` oldest first, between the system message and the last
    #: user message. Empty is the two-message shape.
    tail: tuple[tuple[str, str], ...] = ()
    #: BRIEF 641: on a turn the matcher read as his asking what is on its
    #: mind, `{phrasing, tokens}` and -- when the fitted section carried one --
    #: the item (`id`, `text`, `origin`, `store_key`, `mark`); None otherwise.
    #: The engine raises an agenda item the reply was on (origin `invited`).
    invited: Mapping[str, Any] | None = None
    #: BRIEF 633 (1): the state of the talk this prompt was told
    #: (`mind.engagement.talk_state`), and -- in the LIVELY state only, where
    #: the reply may go on to them -- `(key, text)` of the On-my-mind items it
    #: carried (the tail's own section's, then the sealed section's). The
    #: engine marks one the reply took up raised (`_raise_taken_up`).
    talk: str = ""
    offered: tuple[tuple[str, str], ...] = ()
    #: BRIEF 720 (3): the camera lines this prompt carried and what was closed:
    #: `{"happening_ids": [...], "closed": {"ids", "stems", "by"}}`, or None
    #: when no room block rode. The engine records it on the request's row.
    sightings: Mapping[str, Any] | None = None
    #: BRIEF O2 (rider): the page ids whose "What I think:" line this prompt
    #: CARRIED, as the fitted tail kept it, by both of 866's routes (the page
    #: section and the late tail's warm items). The engine records them on
    #: the run's `late_context` row (`views_rode`).
    views_rode: tuple[str, ...] = ()
    #: BRIEF 867: the page whose card rode in the page section (with a view
    #: or none), on the `late_context` row as `pages_rode`.
    pages_rode: tuple[str, ...] = ()
    #: BRIEF 923 (c): every page his turn matched, `{"page", "rode",
    #: "reason"}`, the reason one did not ride (`blocks.PAGE_DECLINES`) or
    #: None; on the `late_context` row as `pages_matched`.
    pages_matched: tuple[Mapping[str, Any], ...] = ()
    #: BRIEF 962: whether the directive's closing instruction (the choice a
    #: social frame's reply is checked on, `l4.frame_closing`) is the fitted
    #: directive's end; None when the directive carries none. On the
    #: `turn_request` row as `choice_present`.
    choice_present: bool | None = None
    #: BRIEF 962b: whether the item's point (`l4.frame_point`) rode, None
    #: when the directive carries none; and the names of the frame's units
    #: the cut dropped (`blocks.CutUnit.name`). On the `turn_request` row as
    #: `item_present` and `frame_dropped`.
    item_present: bool | None = None
    frame_dropped: tuple[str, ...] = ()

    @property
    def slot_names(self) -> tuple[str, ...]:
        return tuple(s.name for s in self.slots)

    @property
    def tail_text(self) -> str:
        """The fitted tail slots as sent: the last message (BRIEF 582: on the
        conversation shape too, where they share it with his words)."""
        return self.messages[-1].get("content", "") if len(self.messages) > 1 else ""


def _message_text(message: Mapping[str, Any]) -> str:
    """A message's text for a word count: its content and any calls."""
    parts = [str(message.get("content") or "")]
    for call in message.get("tool_calls") or ():
        fn = call.get("function") or {}
        parts.append(f"{fn.get('name', '')} {fn.get('arguments', '')}")
    return " ".join(p for p in parts if p)


def tail_fingerprint(system: str, tail: list[dict[str, Any]]) -> str:
    """BRIEF 583: what a tail pad was measured on: the system message before
    the pad and the tail's messages, as bytes."""
    import hashlib
    import json

    digest = hashlib.sha256(system.encode())
    digest.update(json.dumps(tail, sort_keys=True, default=str).encode())
    return digest.hexdigest()


#: TASK 110 B.2's knob: how many of the region's last lines to repeat
#: immediately before the user's new line, inside the UNCACHED tail.
#:
#: DEFAULTS TO 0, WHICH IS TODAY. Unset or 0 renders no block at all -- not an
#: empty one -- so a restart that does not name it changes nothing about the
#: prompt. 2 is the arm results 109 B's finding asks for: the robot's last
#: line and the user's previous one.
#:
#: WHAT IT COSTS, stated because it is not free like B.1's header was: these
#: lines are already in the prompt once, inside the aligned region, and this
#: repeats them BELOW the alignment boundary where nothing is cached. ~50 to
#: 150 uncached tokens a turn, ~30 to 90 ms on the fit. The alignment does not
#: move -- the tail is below it -- so there is no re-align and no re-warm.
#: **BRIEF 330's tail slot**, named once here like `RECAP_SLOT` and
#: `ROOM_SLOT`: `build` writes it, the console's prompt tab shows it under this
#: name, and nothing spells it twice.
THOUGHT_SLOT = "thought"
#: BRIEF 645: what was looked up early for this turn (`turn.late_context`).
LATE_SLOT = "late_context"
#: BRIEF 779: the other listen's reading, one line just after his words, on
#: his spoken turn when the two listens differed in words. No slot otherwise.
HEARD_SLOT = "other_reading"
#: BRIEF 457 (5): the subconscious's one line, beside the thought.
NOTICED_SLOT = "noticed"
#: BRIEF 641: `## He asked what is on my mind`, on a turn of his that asks.
#: No slot at all otherwise (110 B.2's rule).
INVITED_SLOT = "invited"
#: BRIEF 502 (1): the On-my-mind items held out of the seal (the robot spoke
#: on their subject lately and he had not raised it), given to a turn of his
#: ON that subject only. No slot at all otherwise (110 B.2's rule).
ON_MY_MIND_TURN_SLOT = "on_my_mind_turn"
#: TOPIC PAGES (3.7): the `short` form of the page a turn of his is on. No
#: slot at all otherwise (110 B.2's rule), and none when it has no room.
PAGE_ON_TURN_SLOT = "page_on_turn"
#: BRIEF 506 (1): the robot's own unprompted line (and a finding's whole
#: substance), given to every turn of his after it until he changes the
#: subject or the conversation ends (`brain.social.own_line`). Just above his
#: words, protected, and the budget widens by its size, so nothing else in
#: the tail gives ground for it. No slot at all otherwise (110 B.2's rule).
OWN_LINE_SLOT = "own_line"
#: BRIEF 750: the follower's note (`brain.social.thread_note`): where the talk
#: is, as the robot reads it, at most 60 tokens, just above the own-line
#: block, protected, the budget widened by its size (506's rule). Frozen at
#: his onset, so a speculation and its commit carry the same bytes. No slot
#: otherwise.
THREAD_SLOT = "thread"
#: BRIEF 715 (c): his turn challenges what the robot said passed between them
#: ("When did you ask that?", "Show me the line.", "There's nothing in the log
#: about that."): what its recent lines claimed and what the live log's search
#: returned (`brain.social.log_check`), just above his words, protected. No
#: slot otherwise.
LOG_CHECK_SLOT = "log_check"
#: BRIEF 556: why the robot just moved on its own (`brain.social.last_bid.
#: line`): one plain line, just above his words, protected, the budget widened
#: by its size (506's rule), spent by 355's take-up. No slot otherwise.
BID_CAUSE_SLOT = "bid_cause"
#: BRIEF 859b (3): his withdrawal named no single ask of his: which are open,
#: by subject, and to ask him which he meant; protected, just above his
#: words. No slot otherwise.
ASK_WHICH_SLOT = "ask_which"
#: BRIEF 888 (b): his turn is on something he asked it to think over: where
#: its thinking stands and the candidates with his latest word on each
#: (`mind.asked.working_block`), as its own working. Just above his words,
#: the last block to give ground, paid for by widening the budget by its size
#: (866's rule) and riding whole or not at all (876's): a tail that would cut
#: it drops it entire. No slot otherwise.
ASK_WORKING_SLOT = "ask_working"
#: BRIEF 465 (1): the inner life's private observation and frame, the LAST
#: block of its pass's user message (never the system position).
INNER_FRAME_SLOT = "inner_frame"

RECAP_TAIL_ENV = "BRAIN_RECAP_TAIL_LINES"
RECAP_SLOT = "recap"
RECAP_HEAD = "The last thing said, immediately before this:"


def recap_tail_lines() -> int:
    """How many lines the recap repeats. 0 -- no block -- unless the knob says.

    Read at call time for the reason B.1's header is: an arm is selected by
    the environment of the process running it.
    """
    import os

    raw = (os.environ.get(RECAP_TAIL_ENV) or "").strip()
    if not raw.isdigit():
        return 0
    return max(0, min(int(raw), 8))


def render_recap(lines: list[str]) -> str:
    """The recap block, or `""` when there is nothing to recap."""
    if not lines:
        return ""
    return "\n".join([RECAP_HEAD, *lines])


def his_words_line(user_text: str, speaker: str | None, *, typed: bool = False) -> str:
    """His words as the reply's last line. BRIEF 959 (a): a TYPED turn is
    headed as the history will head the same row once it joins the region
    (`history.row_label`'s untagged typed row is his name; `typed_head`), so
    the line reads the same on this turn and every turn after. PURE."""
    if typed:
        return f"{typed_head(speaker or HIS_NAME, WEB_SOURCE)}: {user_text}"
    return f"{speaker}: {user_text}" if speaker else user_text



class ContextAssembler:
    """Builds the prompt for every turn; aligns the prefix once at startup."""

    #: BRIEF 923 (c): the in-memory page list. Installing a fresh one (boot,
    #: 04:00, a re-seal) forgets the pages written since the last one.
    @property
    def pages_on_turn(self) -> tuple[Mapping[str, Any], ...]:
        return self._pages_on_turn

    @pages_on_turn.setter
    def pages_on_turn(self, entries: tuple[Mapping[str, Any], ...]) -> None:
        self._pages_on_turn = tuple(entries or ())
        self.pages_written = set()

    def note_page_written(self, table: str, key: Any = None) -> None:
        """BRIEF 923 (c): a store write hook on `state`: a page row written
        after the list was built is remembered by id, ONE string test and no
        read, so a turn on it that the list could not hand says `stale_list`."""
        k = str(key or "")
        if table == "state" and k.startswith("mind.page."):
            self.pages_written.add(k.removeprefix("mind.page."))

    def __init__(self, prompts_root: str | pathlib.Path, *, tz: str = DEFAULT_TZ,
                 session_type: str = "main", block: int = BLOCK_TOKENS,
                 tail_budget: int = TAIL_BUDGET_TOKENS,
                 count_tokens: TokenCounter = approx_tokens,
                 clock: Callable[[], float] = time.time,
                 live: LiveBlockSource | None = None,
                 prelude: str = "",
                 history: HistorySource | None = None,
                 history_max_blocks: int | None = None,
                 history_robot_label: str = DEFAULT_ROBOT_LABEL,
                 history_turn_chars: int = HISTORY_TURN_CHARS,
                 history_layout: str = DEFAULT_LAYOUT,
                 history_fold_silence_s: float = DEFAULT_FOLD_SILENCE_S,
                 history_fold_backstop_blocks: int = DEFAULT_FOLD_BACKSTOP_BLOCKS,
                 on_history_reseed: Callable[[SessionHistory], None] | None = None,
                 prompts: PromptRing | None = None,
                 prompt_vars: Mapping[str, str] | None = None,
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
        #: 432: `None` is the span over this assembler's block (`history_ceiling`).
        self.history_max_blocks = history_ceiling(history_max_blocks, block)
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
        #: BRIEF 793 (1): the held tail of the build now running (`build`,
        #: from its `ahead`), or `READ_TAIL_HERE` outside one: read in place.
        self._held_tail: Any = READ_TAIL_HERE
        #: BRIEF 583: per session, `(fingerprint, filler)` -- the padding that
        #: lands the system message AND the tail through the last reply on a
        #: block boundary (`pad_tail`), valid only while both are the bytes it
        #: was measured on.
        self.tail_pads: dict[str, tuple[str, str, bool]] = {}
        #: Task 98: the last few assembled contexts, in memory, for the
        #: console's Prompt tab. Nothing is persisted; see `PromptRing`.
        self.prompts = prompts if prompts is not None else PromptRing()
        self.reseeds: list[HistoryReseed] = []
        self.log = logger or _LOG
        #: BRIEF 686: the state dir the identity files are re-read from at
        #: night (`reload_bootstrap`); None is the default one. A test names
        #: its own.
        self.state_dir: str | pathlib.Path | None = None
        self.files = _bootstrap.load_bootstrap(self.prompts_root, session_type)
        #: BRIEF 430: the bootstrap's `{{name}}` values, read ONCE by the caller
        #: at boot (`Brain.start`) and rendered here, so they are fixed for the
        #: boot. None is every value at its no-data default -- what a test that
        #: builds an assembler without a store gets.
        if prompt_vars is None:
            from ..tools.camera import prompt_variables
            prompt_vars = prompt_variables(None)
        self.prompt_vars = dict(prompt_vars)
        self.bootstrap_prefix = _bootstrap.render_bootstrap(self.files, self.prompt_vars)
        #: BRIEF 436: the stable prefix's one elastic span (a prompt file's
        #: `<!-- elastic -->` marker), and how many of its parts the installed
        #: bootstrap seal dropped. `bootstrap_prefix` is always rendered with
        #: that drop, so the console's sections are the bytes that were sealed.
        self.elastic: ElasticSpan | None = self._elastic_span()
        self.elastic_drop = 0
        self._prelude = prelude.strip()
        #: BRIEF 502 (1): `(key, text)` of the On-my-mind items the sealed
        #: section held out under subject pressure (`Prelude.on_my_mind_held`),
        #: set wherever the prelude is (boot, 04:00, a re-seal). The tail
        #: gives a turn on one of their subjects that item; the seal is not
        #: touched, so the per-turn choice costs no re-seal.
        self.on_my_mind_held: tuple[tuple[str, str], ...] = ()
        #: BRIEF 641: `(key, text)` of each item the sealed section CARRIES
        #: (`Prelude.on_my_mind_wording`), set where `on_my_mind_held` is: the
        #: invited section's last fallback, so a mind whose only content is
        #: sealed is never told it is empty.
        self.on_my_mind_carried: tuple[tuple[str, str], ...] = ()
        #: TOPIC PAGES (3.7): each page's names, gist and `short` form
        #: (`Prelude.pages_on_turn`) and the lexicon read with them, set
        #: wherever the prelude is. The turn matches against THIS list: no
        #: store read, no model call, no embed on the critical path.
        self.pages_written: set[str] = set()
        self.pages_on_turn: tuple[Mapping[str, Any], ...] = ()
        self.pages_lexicon: Any = None
        #: `_static_counts`: the bootstrap and prelude pieces with their token
        #: counts, keyed by the prelude and the elastic drop they were taken with.
        self._static_piece_cache: (
            tuple[tuple[str, int], list[tuple[str, str, str, int]]] | None) = None
        self.aligned: AlignedPrefix | None = None
        #: The bootstrap files' own block boundary. Everything at or below it
        #: survives the 04:00 prelude rebuild; see `align`.
        self.bootstrap_aligned: AlignedPrefix | None = None

    def _elastic_span(self) -> ElasticSpan | None:
        """BRIEF 436: the bootstrap's one marked span, or None. Two or more
        is an authoring slip, said once and none used: which one to cut
        would be the code's choice, and the brief makes it the author's."""
        owners = [(f, _bootstrap.count_elastic_spans(f.text)) for f in self.files]
        spans = sum(n for _f, n in owners)
        if spans != 1:
            if spans > 1:
                self.log.warning("context: %d elastic spans in the bootstrap files (%s); "
                                 "none is used, so a skipped seal is not absorbed",
                                 spans, ", ".join(f"{f.name}.md" for f, n in owners if n))
            return None
        owner = next(f for f, n in owners if n)
        files, variables = self.files, self.prompt_vars
        return ElasticSpan(
            render=lambda k: _bootstrap.render_bootstrap(files, variables, k),
            parts=_bootstrap.elastic_parts(owner.text), name=f"{owner.name}.md")

    def _set_elastic(self, drop: int) -> None:
        self.elastic_drop = drop
        self.bootstrap_prefix = _bootstrap.render_bootstrap(self.files, self.prompt_vars, drop)

    def reload_bootstrap(self) -> bool:
        """BRIEF 686: THE IDENTITY FILES READ AGAIN, AT NIGHT. Called by the
        04:00 rebuild before it re-seals (`prelude.rebuild_prelude_and_rewarm`),
        so a soul the robot changed at night (or one he saved that day) is
        sealed then and never in his day. True when a file's bytes moved.

        THE SEALED TEXT DOES NOT MOVE HERE: `prefix` is the installed
        alignment's text until the rebuild installs the new seals in one step,
        so a turn between the two is served the old soul whole.
        """
        files = _bootstrap.load_bootstrap(self.prompts_root, self.session_type,
                                          state_dir=self.state_dir)
        if [(f.name, f.sha256) for f in files] == [(f.name, f.sha256) for f in self.files]:
            return False
        self.files = files
        self.elastic = self._elastic_span()
        self.bootstrap_prefix = _bootstrap.render_bootstrap(self.files, self.prompt_vars,
                                                            self.elastic_drop)
        self._static_piece_cache = None
        return True

    def seal_health(self) -> dict[str, object]:
        """`/health.context.seal` (BRIEF 436; keys `HEALTH_CONTEXT_SEAL_KEYS`)."""
        head = self.bootstrap_aligned
        return {"elastic_trimmed": head.elastic_trimmed if head is not None else 0,
                "elastic_span": self.elastic.name if self.elastic is not None else None}

    def _live_self_block(self, stamp: float, inner: bool = False,
                         turn: str | None = None) -> str:
        """The live Self block, told what the sealed prelude carries (404).

        A live source without the `prelude` keyword (a test double, an older
        shape) is called the way it always was -- asked by signature, never by
        catching a `TypeError`, which would hide invariant 15's kind of fault.
        """
        method = self.live.self_block
        try:
            params = inspect.signature(method).parameters
        except (TypeError, ValueError):
            params = {}
        kwargs: dict[str, Any] = {}
        if "prelude" in params:
            kwargs["prelude"] = self.prefix
        #: BRIEF 465 (1): asked only of a source that takes it.
        if inner and "inner" in params:
            kwargs["inner"] = True
        #: BRIEF 500 (3): the turn's words, asked only of a source that takes them.
        if turn is not None and "turn" in params:
            kwargs["turn"] = turn
        return method(stamp, **kwargs)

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
        head, aligned, prelude_skipped = self._compute_alignment(
            self._prelude, count_tokens)
        self._set_elastic(head.elastic_drop)
        self.bootstrap_aligned = head
        self.aligned = aligned
        self._log_aligned(head, prelude_skipped)
        return self.aligned

    def _compute_alignment(self, prelude: str, count_tokens: TokenCounter | None = None,
                           ) -> tuple[AlignedPrefix, AlignedPrefix, int]:
        """The two seals of `align`, computed and NOT installed. Blocking.

        Split out by brief 404 so an off-turn re-seal can measure a new
        prelude while the brain keeps serving the old one, and install both
        halves in one step (`install_prelude`): a turn never sees the window
        `set_prelude` opens, where `aligned` is None.
        """
        counter = count_tokens or self.count_tokens
        aligner = PrefixAligner(counter, block=self.block, logger=self.log)
        #: BRIEF 436: always from the span written whole, so a re-seal that
        #: no longer skips gives the words back.
        whole = _bootstrap.render_bootstrap(self.files, self.prompt_vars)
        head = aligner.align(whole, elastic=self.elastic)
        if not prelude:
            return head, head, 0
        boot = (whole if not head.elastic_drop else
                _bootstrap.render_bootstrap(self.files, self.prompt_vars, head.elastic_drop))
        base = boot + "\n\n" + prelude
        full = aligner.align(head.text + "\n\n" + prelude)
        prelude_skipped = full.skipped
        aligned = AlignedPrefix(
            text=full.text,
            tokens_before=counter(base),
            tokens_after=full.tokens_after,
            filler_words=head.filler_words + full.filler_words,
            calls=head.calls + full.calls,
            note=(f"bootstrap {head.tokens_before} -> {head.tokens_after}; "
                  f"with the prelude -> {full.tokens_after}"),
            block=self.block,
            # Two seals, so two chances to lose a block; the line carries
            # the sum AND the two halves, because a reader who cannot see
            # which seal lost it cannot act on it.
            skipped=head.skipped + full.skipped,
            # Growth in the BOOTSTRAP moves both bases, so the composite's
            # slack is whichever seal runs out first.
            slack=min(head.slack, full.slack),
            # BRIEF 616: `full` counted this text as `tokens_after`.
            counted_by=full.counted_by,
        )
        return head, aligned, prelude_skipped

    def prepare_prelude(self, text: str, count_tokens: TokenCounter | None = None,
                        ) -> tuple[str, AlignedPrefix, AlignedPrefix]:
        """BRIEF 404: align a candidate prelude without installing it."""
        text = (text or "").strip()
        head, aligned, _ = self._compute_alignment(text, count_tokens)
        return text, head, aligned

    def install_prelude(self, text: str, head: AlignedPrefix,
                        aligned: AlignedPrefix) -> None:
        """BRIEF 404: the prelude and BOTH seals it was measured with, at once.

        No await and no I/O, so on the event loop nothing can run between the
        three assignments.
        """
        self._prelude = (text or "").strip()
        self._set_elastic(head.elastic_drop)
        self.bootstrap_aligned = head
        self.aligned = aligned

    def _log_aligned(self, head: AlignedPrefix, prelude_skipped: int) -> None:
        self.log.info(
            "context: %d bootstrap files, prefix %d -> %d tokens (+%d padding); "
            "bootstrap sealed at %d, the prelude owns the %d token(s) above it; "
            "block %d, skipped %d (bootstrap %d + prelude %d), slack %d, elastic_trimmed %d",
            len(self.files), self.aligned.tokens_before, self.aligned.tokens_after,
            self.aligned.padding_tokens, head.tokens_after,
            self.aligned.tokens_after - head.tokens_after,
            self.block, self.aligned.skipped, head.skipped, prelude_skipped,
            self.aligned.slack, head.elastic_trimmed)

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
                #: TASK 110 B.5: the region stamps its lines in the robot's
                #: timezone, the same one the Now block renders in.
                #:
                #: AS A `tzinfo`, NOT AS THE NAME, and this one line stopped the
                #: robot answering. `self.tz` is a zone NAME (the `__init__`
                #: signature below, `tz: str = DEFAULT_TZ`, "America/Vancouver")
                #: because `render_now` and the Now block take the name and call
                #: `ZoneInfo` themselves. `SessionHistory` declares
                #: `tz: datetime.tzinfo | None` and hands it straight to
                #: `datetime.fromtimestamp(epoch, tz)` in `line_stamp`,
                #: `line_day` and `day_label` (`history.py:716-739`), so the
                #: string raised `TypeError: tzinfo argument must be None or of
                #: a tzinfo subclass, not type 'str'` inside `refresh_history`
                #: -- on EVERY turn, before a single word could be assembled.
                #:
                #: THE HARM WAS LATENT; THE SIGNAL WAS NOT LATENT ONE SECOND.
                #: No turn was taken between the mute at 2026-09-25T18:19:17Z
                #: and the unmute at 2026-09-28T01:40:40.624Z, so the first six
                #: runs after the microphone reopened all errored, 03:59:40Z to
                #: 04:05:41Z -- four of Ryan's and two of the inner voice's --
                #: and the robot said nothing. But `brain.log` had carried this
                #: exception as a WARNING since 46 ms after the boot that landed
                #: B.5, because the prefix warm and the pre-warm reseal both
                #: catch `Exception` (`app.py:2808-2813`, `reseal_history`'s
                #: "Never raises"), and the `history_reseed` ledger row -- which
                #: 27 of the 30 previous boots wrote within 0.6 s of starting --
                #: went MISSING for ten consecutive boots. Nine of those ten
                #: were deliberate publishes whose step lines read the child pid
                #: and the knobs, and none asked for that row.
                #:
                #: Two components agreed on the name `tz` and disagreed on its
                #: TYPE, and a shared name is not a shared type. What no test
                #: caught is narrower than "the wiring": twelve call sites do
                #: drive `refresh_history`, but the raising lines sit behind
                #: `if history_line_stamps():` (`history.py:1297`), which
                #: defaults OFF in code, and every knob-ON test builds
                #: `SessionHistory` by hand with a real `tzinfo`. The untested
                #: cell was knob-ON times the assembler's own wiring, which is
                #: the cell `tests/rules/test_history_line_stamps.py` now
                #: occupies. See `docs/results/111-phase-5-carried-items.md` #9.
                tz=ZoneInfo(self.tz) if self.tz else None,
                robot_label=self.history_robot_label, turn_chars=self.history_turn_chars,
                layout=self.history_layout,
                fold_silence_s=self.history_fold_silence_s,
                fold_backstop_blocks=self.history_fold_backstop_blocks)
            self.histories[session_id] = region
        return region

    def refresh_history(self, session_id: str, *,
                        now: float | None = None) -> SessionHistory | None:
        """Read the session's new `turns` rows into its region.

        `None` when no `HistorySource` was given, which is the no-history
        prompt every caller sent before task 13. BRIEF 793 (1): inside a build
        served ahead the tail's hold comes from the reads taken ahead
        (`_held_tail`), never from a read here.
        """
        if self.history is None or not session_id:
            return None
        region = self.session_history(session_id)
        #: BRIEF 582: `now` for the tail's idle gap, asked only of a source
        #: that takes it (a double that predates it refreshes as it did).
        try:
            params = inspect.signature(self.history.refresh).parameters
        except (TypeError, ValueError):
            params = {}  # type: ignore[assignment]
        held = self._held_tail
        if "held" in params and held is not READ_TAIL_HERE:
            self.history.refresh(region, now=now, held=held)
        elif "now" in params:
            self.history.refresh(region, now=now)
        else:
            self.history.refresh(region)
        return region

    def pad_tail(self, session_id: str, counter: TokenCounter | None = None
                 ) -> dict[str, Any]:
        """BRIEF 583: pad the system message so that it AND the tail through
        the last reply end on a block boundary. Blocking (`/tokenize`).

        The engine caches whole blocks (invariant 1), and 582's tail sits
        past the system message's boundary, so every turn of a run re-read the
        whole tail: +174 tokens, +50 ms on 582's bench. With this pad, the
        bytes the warm after a reply ends on are a whole number of blocks, and
        the next turn's only uncached tokens are his message (this turn's
        context and his words) and the template's few tokens around it -- the
        floor the block grid allows. The filler is the aligner's own
        (`align_filler`), at the end of the system message, after the region;
        it is re-measured after every reply and used only while the system
        message and the tail are the bytes it was measured on.

        `counter` must count the system message with the tail after it: the
        process passes `tier_a_counter(...).with_after(tail)`'s maker as
        `counter.with_after`; a plain counter (a test's) is wrapped by adding
        the tail's own count. Never raises; returns what it did.
        """
        out: dict[str, Any] = {"ran": False, "session": session_id}
        region = self.histories.get(session_id)
        source = self.history
        if (region is None or self.aligned is None or source is None
                or not getattr(source, "holds_tail", False)
                or session_id in NO_TAIL_SESSIONS):
            self.tail_pads.pop(session_id, None)
            out["reason"] = "no held tail"
            return out
        tail_msgs, _owed = tail_messages(source.tail(region))
        if not tail_msgs:
            self.tail_pads.pop(session_id, None)
            out["reason"] = "the tail is empty"
            return out
        base = self.prefix + region.region_text()
        count = counter or self.count_tokens
        maker = getattr(count, "with_after", None)
        if callable(maker):
            measure = maker(tail_msgs)
        else:
            extra = sum(count(_message_text(m)) for m in tail_msgs)

            def measure(text: str, _extra: int = extra) -> int:
                return count(text) + _extra
        try:
            aligned = PrefixAligner(measure, block=self.block, logger=self.log).align(base)
        except Exception as exc:  # noqa: BLE001 - an unpadded tail is 582's shape
            self.tail_pads.pop(session_id, None)
            out["error"] = f"{type(exc).__name__}: {exc}"
            return out
        self.tail_pads[session_id] = (tail_fingerprint(base, tail_msgs),
                                      aligned.text[len(base):], False)
        out.update(ran=True, tokens=aligned.tokens_after, filler_words=aligned.filler_words,
                   calls=aligned.calls, tail_messages=len(tail_msgs))
        return out

    def confirm_tail_pad(self, session_id: str) -> bool:
        """BRIEF 583: the warm carrying this session's pad completed, so a
        turn may now send it. Returns whether there was a pad to confirm."""
        pad = self.tail_pads.get(session_id)
        if pad is None:
            return False
        self.tail_pads[session_id] = (pad[0], pad[1], True)
        return True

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
        #
        # BRIEF 616: and none at all when the counter renders the prompt the
        # alignment was counted with (`AlignedPrefix.counted_by`, stamped from
        # `tier_a_counter`'s `prompt_key`): its count of that very text IS
        # the recorded length, so the per-turn seal after a reply does not ask
        # the engine a question whose answer it holds. Another rendering (a
        # tool set that moved) still counts, and still refuses.
        key = getattr(counter, "prompt_key", "")
        if isinstance(key, str) and key and key == self.aligned.counted_by:
            base_now = self.aligned.tokens_after
        else:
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
    def take_ahead(self, session_id: str | None, *, user_text: str = "",
                   pending: str = "") -> LiveReads | None:
        """BRIEF 618: the live source's reads for one build of `session_id`,
        for a worker thread (`asyncio.to_thread`); `build(..., ahead=)` then
        renders from them. None with no live source (or one that predates
        this): the build reads as it did. BRIEF 715 (c): `user_text` is his
        turn, for the challenge's search of the log."""
        take = getattr(self.live, "take_ahead", None)
        if take is None:
            return None
        try:
            if pending:
                reads = take(session_id, user_text=user_text, pending=pending)
            else:
                reads = take(session_id, user_text=user_text)
        except TypeError:  # a live source (or double) before 715
            reads = take(session_id)
        #: BRIEF 793 (1): and the tail's hold, read here with the rest.
        if isinstance(reads, LiveReads):
            reads = dataclasses.replace(reads, tail=self.read_tail(session_id))
            from .ahead_laps import lap

            lap("tail")  # BRIEF 905
        return reads

    @contextlib.contextmanager
    def tail_held(self, held: Any) -> Iterator[None]:
        """BRIEF 798 (4): the tail's hold for one synchronous block on the
        loop (a refresh or a warm's build), from `read_tail` awaited on a
        worker thread just before: `hold_tail` takes it and reads nothing, as
        a build served ahead does (793). None (not read) keeps the hold."""
        before, self._held_tail = self._held_tail, held
        try:
            yield
        finally:
            self._held_tail = before

    def read_tail(self, session_id: str | None) -> Any:
        """BRIEF 793 (1): `HistorySource.read_tail` for the session's region,
        on the caller's (worker) thread; None with no source that holds a
        tail, or a read that raised. Reads `self.histories` and the region's
        two integers only: nothing is changed here."""
        if not session_id:
            return None
        region = self.histories.get(str(session_id))
        #: BRIEF 798b (1): every read of the refresh and the tail, not the
        #: hold's alone (`HistorySource.read_ahead`), from the region's
        #: numbers as they stand.
        ahead = getattr(self.history, "read_ahead", None)
        if callable(ahead):
            try:
                if region is None:
                    return ahead(str(session_id))
                return ahead(str(session_id), boundary_seq=int(region.boundary_seq),
                             last_row_id=int(region.last_row_id),
                             hold_from=int(region.hold_from),
                             pending=tuple(region.pending_row_ids()))
            except Exception:  # noqa: BLE001 - unread is read where it is asked for
                _LOG.debug("assembly: the history was not read ahead", exc_info=True)
                return None
        read = getattr(self.history, "read_tail", None)
        if read is None:
            return None
        try:
            if region is None:
                return read(str(session_id))
            return read(str(session_id), boundary_seq=int(region.boundary_seq),
                        since=int(region.hold_from))
        except Exception:  # noqa: BLE001 - an unread tail is a hold kept
            _LOG.debug("assembly: the tail was not read ahead", exc_info=True)
            return None

    def build(self, user_text: str, *, recall: str = "", room: str | None = None,
              self_block: str | None = None, speaker: str | None = None,
              now: float | None = None, session_id: str | None = None,
              system_context: str = "",
              sealed_only: bool = False,
              inner_life: bool = False,
              ahead: LiveReads | None = None,
              invited: InvitedMind | None = None,
              late: str = "",
              other_reading: str = "",
              typed: bool = False,
              remark: bool = False) -> AssembledContext:
        """One turn's `messages`, with the tail cut to the budget.

        **BRIEF 963: `remark`** says the turn answers nobody (the `social`
        trigger: a remark, its retry, an afterthought): its tail is fitted to
        `REMARK_TAIL_BUDGET_TOKENS`, every other turn's to `tail_budget`.

        **BRIEF 959: `typed`** says his words were TYPED (`turns.source`
        `web`): his last line is marked as the history marks it
        (`his_words_line`).

        **BRIEF 618: `ahead`** is `take_ahead`'s answer, awaited on a worker
        thread just before this call: the live blocks are rendered from it,
        so this synchronous build reads none of their rows on the loop.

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

        **BRIEF 330** adds one more slot between the live blocks and the
        user's words, and it is the only slot built from a row this method
        reads for itself: the inner life's last THOUGHT line
        (`state.mind.inner_life.last_thought`), rendered once -- when it is
        newer than this session's last assistant turn -- as "a thought of its
        own (not said aloud)". `render_thought` holds the rules and the
        comment at the insertion below holds the reasons.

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

        **BRIEF 465 (1), decision 178: `inner_life` IS THE PASS'S OWN TAIL.**
        The inner life's pass ran on this tail with its frame in the system
        position above the speaking self's lines, and the 500-token budget cut
        that frame mid-sentence (the frame alone is ~570 tokens). Its tail now
        renders no line written for the speaking self (`self_block.
        SPEAKING_LINES`, the reach-out hint, the thought-of-its-own block,
        `Just noticed:`, the recap) and carries the directive -- the private
        observation and the frame -- WHOLE, as the LAST block of the user
        message, outside the budget the live blocks share. The prefix and the
        history region are untouched.
        """
        serving = getattr(self.live, "serving", None)
        if ahead is not None and serving is not None:
            #: BRIEF 793 (1): the tail's hold from the same reads.
            before, self._held_tail = self._held_tail, getattr(ahead, "tail", READ_TAIL_HERE)
            try:
                with serving(ahead):
                    return self.build(user_text, recall=recall, room=room,
                                      self_block=self_block, speaker=speaker, now=now,
                                      session_id=session_id,
                                      system_context=system_context,
                                      sealed_only=sealed_only, inner_life=inner_life,
                                      invited=invited, late=late,
                                      other_reading=other_reading, typed=typed)
            finally:
                self._held_tail = before
        stamp = self.clock() if now is None else now
        #: Task 98: `state.room_now.gist` as the live source read it this turn,
        #: for the console's Scene line. None on every path that did not read
        #: the store -- a warm, or a caller that rendered its own room block.
        room_gist: Mapping[str, Any] | None = None
        #: TASK 110 B.2: fetched HERE rather than after the slots, because the
        #: recap is built from it and must be the region the prompt itself
        #: carries. One call, the same one that was below; nothing is read
        #: twice.
        region = self.refresh_history(session_id or "", now=stamp)
        #: BRIEF 463 (5): the line the fitted tail carried, for the row.
        noticed: dict[str, Any] | None = None
        picked: dict[str, Any] | None = None
        bid_cause: dict[str, Any] | None = None
        #: BRIEF 720 (3): the camera lines the fitted room block carried.
        sightings: dict[str, Any] | None = None
        #: BRIEF 962 (b): the directive's choice as the fitted tail carried it.
        choice_present: bool | None = None
        #: BRIEF 962b: its point, and the names of the frame's units cut.
        item_present: bool | None = None
        frame_dropped: tuple[str, ...] = ()
        rendered_room = False
        #: BRIEF 641: the invited section's item, as the fitted tail carried it.
        asked: dict[str, Any] | None = None
        #: BRIEF 633 (1): the talk's state, and what a lively reply may go on to.
        talk = ""
        offered: tuple[tuple[str, str], ...] = ()
        #: BRIEF 867: the page whose card the page section carried.
        page_rode: tuple[str, ...] = ()
        #: BRIEF 876: the page whose view the page section carried, by id.
        page_view: tuple[str, ...] = ()
        #: BRIEF 923 (c): every page his turn matched and why it did not ride.
        pages_matched: list[dict[str, Any]] = []
        #: BRIEF 877: the warm route's views, by the page ids the late tail
        #: carries from render (`blocks.Carried`).
        late_views: tuple[str, ...] = ()
        if sealed_only:
            # TASK 46, the tail item: the prompt ENDS AT THE SEALED BOUNDARY.
            # No live blocks are even rendered -- not trimmed to nothing,
            # never read -- so this path takes no `state`/`entities` rows and
            # cannot be made to differ by a clock that moved.
            fitted: list[TailBlock] = []
            tail_tokens, truncated, directive = 0, [], ""
        else:
            user = his_words_line(user_text, speaker, typed=typed)
            if room is None:
                # `room_and_gist` where the source has it (task 98), `room`
                # where it does not. `live` IS AN INJECTED SEAM and objects
                # that satisfy the two methods this class has always called
                # live in the tests (`tests/test_warm_sealed_tail.py:Live`);
                # a prompt must not change, or fail to build, because a
                # console view wanted one more field off the same read.
                if self.live is None:
                    room = ""
                elif hasattr(self.live, "room_and_gist"):
                    #: BRIEF 720: the inner life's pass keeps its passing moments.
                    try:
                        room, room_gist = self.live.room_and_gist(
                            stamp, for_reply=not inner_life)
                    except TypeError:  # a source (or double) before 720
                        room, room_gist = self.live.room_and_gist(stamp)
                    rendered_room = not inner_life
                else:
                    room = self.live.room(stamp)
                    rendered_room = True
            if self_block is None:
                self_block = (self._live_self_block(stamp, inner=inner_life,
                                                    turn=user_text)
                              if self.live is not None else "")
            slots = [
                TailBlock("now", render_now(stamp, self.tz), protected=True),
                TailBlock(ROOM_SLOT, room or ""),
                TailBlock("self", self_block or ""),
                TailBlock("recall", recall),
                TailBlock("user", user, protected=True),
                #: BRIEF 962: cut by whole lines, its choice kept last.
                TailBlock(SYSTEM_CONTEXT_SLOT, (system_context or "").strip(), protected=True,
                          units=_directive_units),
            ]
            #: BRIEF 779: when the two listens differed in words, the reading
            #: that did not stand, as one line just after his words. In the
            #: TAIL, so no cache moves; the stored turn and the history keep
            #: the text that stood. No slot at all otherwise (110 B.2's rule).
            heard = "" if inner_life else render_other_reading(other_reading)
            if heard:
                slots.insert([s.name for s in slots].index("user") + 1,
                             TailBlock(HEARD_SLOT, heard, protected=True))
            #: TASK 110 B.2. THE SLOT IS NOT CREATED AT ALL WHEN THERE IS
            #: NOTHING TO RECAP, and that is stronger than creating an empty
            #: one: with the knob off (the default) the slot LIST is
            #: byte-identical to what it was, so
            #: `test_live_blocks_are_read_from_the_store_in_the_rules_order`
            #: -- which asserts the exact sequence -- passes untouched and
            #: becomes the guard that the default really does change nothing.
            #: An empty slot would have made that test need editing, which is
            #: how a default quietly stops being the default.
            #:
            #: IMMEDIATELY BEFORE THE USER'S NEW LINE, which is the whole
            #: point: the robot's own last line back within a few tokens of
            #: the question. NOT protected -- under budget pressure the recap
            #: is the right thing to drop, since its content is already in the
            #: region above.
            recap = "" if inner_life else render_recap(
                region.recap_lines(recap_tail_lines()) if region is not None else [])
            if recap:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(RECAP_SLOT, recap))
            #: **BRIEF 330: THE ROBOT'S OWN LAST THOUGHT, ONCE.** Inserted at
            #: the recall slot's index, so it lands AFTER the three live blocks
            #: (`## Now`, the room, `## Self (live)`) and before his words,
            #: which is where the brief puts it -- in the tail, below the
            #: alignment boundary, so the cached prefix and the sealed history
            #: region are byte-identical whether it is there or not (driven by
            #: 330's own test, which compares the two system messages).
            #:
            #: THE SLOT IS NOT CREATED AT ALL WHEN THERE IS NOTHING TO SHOW,
            #: which is 110 B.2's rule above and stronger than an empty slot:
            #: the knob is ON by default, so this is what makes the DEFAULT
            #: provably change nothing for a brain whose inner life has no
            #: thought newer than its last reply --
            #: `test_live_blocks_are_read_from_the_store_in_the_rules_order`
            #: and the prompt tab's slot-sequence arm pass untouched.
            #:
            #: NOT PROTECTED, so under budget pressure it gives ground with
            #: the unprotected slots -- and `fit_tail` trims those in ASSEMBLY
            #: ORDER, front to back, so this one goes after the room and the
            #: self block and before recall. It is one line and the smallest
            #: thing in the tail, so in practice the overflow that reaches
            #: here (a long user turn, `fit_tail`'s own note) spends the room
            #: first and never gets this far; his words and the clock are
            #: protected and outrank it either way.
            #:
            #: The knob is read before the store is touched, so OFF costs no
            #: read at all; `hasattr` is the seam guard
            #: `room_and_gist` above already needs -- a `live` double that
            #: predates this method must not fail to build a prompt
            #: (`tests/test_warm_sealed_tail.py:Live`).
            thought = ""
            if not inner_life and last_thought_on() and self.live is not None and hasattr(
                    self.live, "last_thought"):
                thought = render_thought(
                    self.live.last_thought(), now=stamp,
                    last_turn_at=region.last_turn_at if region is not None else None)
            if thought:
                slots.insert([s.name for s in slots].index("recall"),
                             TailBlock(THOUGHT_SLOT, thought))
            #: BRIEF 502 (1): a held item, only when his turn is on it.
            #: BRIEF 508: by the one matcher, with the store's lexicon.
            held_on_turn = ""
            #: BRIEF 633 (1): the state of the talk, read off the live reads
            #: the self block's clause is rendered from (one row, `take_ahead`'s).
            if not inner_life and self.live is not None and hasattr(self.live, "talk_state"):
                talk = self.live.talk_state(stamp)
            lively = talk == TALK_LIVELY
            if not inner_life and self.on_my_mind_held and user_text:
                lex = (self.live.subject_lexicon() if self.live is not None
                       and hasattr(self.live, "subject_lexicon") else None)
                held_on_turn = render_on_my_mind_on_turn(
                    self.on_my_mind_held, user_text, lexicon=lex)
                if held_on_turn and lively:
                    on = {row["key"] for row in on_my_mind_on_turn_matched(
                        self.on_my_mind_held, user_text, lexicon=lex)}
                    offered += tuple((k, t) for k, t in self.on_my_mind_held
                                     if t and k in on)
            if lively:
                offered += tuple((k, t) for k, t in self.on_my_mind_carried
                                 if t and (k, t) not in offered)
            if held_on_turn:
                slots.insert([s.name for s in slots].index("recall"),
                             TailBlock(ON_MY_MIND_TURN_SLOT, held_on_turn))
            #: **BRIEF 641 (1): HE ASKED WHAT IS ON ITS MIND.** On a turn the
            #: lexical matcher reads as that invitation, the tail -- never the
            #: seal, so the prefix is byte-identical either way -- gets its own
            #: section: the agenda's one item, two findings, the last thoughts
            #: (`invited.render_invited`). Read on a worker thread while recall
            #: ran (`RunEngine._drive`) and handed in as `invited`; a caller
            #: that handed nothing (a test, a bench) is read here. Unprotected
            #: and fitted by `fit_tail` like any block. No slot otherwise.
            invited_text = ""
            phrasing = "" if inner_life else _invited.invitation(user_text)
            if phrasing:
                if invited is None:
                    invited = self.invited_reads(stamp)
                invited_text, asked = _invited.render_invited(
                    invited, self.on_my_mind_held, self.on_my_mind_carried,
                    shown=thought)
                asked = {**(asked or {}), "phrasing": phrasing}
            if invited_text:
                slots.insert([s.name for s in slots].index("recall"),
                             TailBlock(INVITED_SLOT, invited_text))
            #: BRIEF 457 (5): "Just noticed: ...", beside the thought and
            #: from its own row. No slot at all when there is nothing to show.
            #: BRIEF 463: a fresh thought (strength 3+, made after this
            #: session's previous reply) first, else the standing line; a
            #: thought a reply already carried is spent. Two keyed gets, in
            #: the TAIL: the prefix is untouched whatever is shown.
            if (not inner_life and self.live is not None
                    and hasattr(self.live, "subconscious_surface")):
                carried = (self.live.subconscious_carried()
                           if hasattr(self.live, "subconscious_carried") else ())
                closed_now = (self.live.sight_closed(session_id)
                              if hasattr(self.live, "sight_closed") else {})
                #: BRIEF 745: withheld while the room is unknown (a row past
                #: room-sense's bound): a notice is the camera's.
                unknown = (self.live.room_unknown(stamp)
                           if hasattr(self.live, "room_unknown") else False)
                picked = pick_noticed(
                    self.live.subconscious_surface(), now=stamp, carried=carried,
                    last_turn_at=region.last_turn_at if region is not None else None,
                    closed_stems=tuple(closed_now.get("stems") or ()),
                    room_unknown=unknown)
                if picked is not None:
                    slots.insert([s.name for s in slots].index("recall"),
                                 TailBlock(NOTICED_SLOT, noticed_line(picked)))
            #: BRIEF 963: a turn that answers nobody has its own budget.
            budget = REMARK_TAIL_BUDGET_TOKENS if remark else self.tail_budget
            #: BRIEF 506 (1): the line his turn answers, just above his words
            #: and after 110 B.2's recap, protected and paid for by widening
            #: the budget by its size (465's rule for a block that must arrive
            #: whole). Step 0: the 355 line that carried the finding was cut by
            #: the Self block's cap, and the reply answered overheard lyrics.
            note = ""
            if (not inner_life and session_id and self.live is not None
                    and hasattr(self.live, "thread")):
                note = self.live.thread(session_id)
            if note:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(THREAD_SLOT, note, protected=True))
                budget += self.count_tokens(note)
            own = ""
            if (not inner_life and session_id and self.live is not None
                    and hasattr(self.live, "own_line")):
                own = self.live.own_line(session_id)
            if own:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(OWN_LINE_SLOT, own, protected=True))
                budget += self.count_tokens(own)
            #: BRIEF 715 (c): challenged, the record's search, above his words.
            checked = ""
            if (not inner_life and session_id and user_text and self.live is not None
                    and hasattr(self.live, "log_check")):
                checked = self.live.log_check(session_id, user_text, stamp)
            if checked:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(LOG_CHECK_SLOT, checked, protected=True))
                budget += self.count_tokens(checked)
            #: BRIEF 859b (3): which ask he took back, when it could not tell.
            which = ""
            if (not inner_life and session_id and self.live is not None
                    and hasattr(self.live, "ask_which")):
                which = self.live.ask_which(session_id)
            if which:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(ASK_WHICH_SLOT, which, protected=True))
                budget += self.count_tokens(which)
            #: BRIEF 888 (b): its working on an ask his turn is on.
            working = ""
            if (not inner_life and session_id and user_text and self.live is not None
                    and hasattr(self.live, "ask_working")):
                working = self.live.ask_working(session_id, user_text)
            working_cost = self.count_tokens(working) if working else 0
            if working:
                slots.insert([s.name for s in slots].index("user"),
                             TailBlock(ASK_WORKING_SLOT, working))
                budget += working_cost
            #: BRIEF 556: why it just moved, nearest his words of all.
            if (not inner_life and self.live is not None
                    and hasattr(self.live, "bid_cause")):
                why_text, why_row = self.live.bid_cause(stamp)
                if why_text:
                    slots.insert([s.name for s in slots].index("user"),
                                 TailBlock(BID_CAUSE_SLOT, why_text, protected=True))
                    budget += self.count_tokens(why_text)
                    bid_cause = why_row
            if inner_life:
                #: BRIEF 465 (1): THE FRAME IS LAST AND WHOLE. The directive
                #: leaves the system position for its own slot at the end of
                #: the user message, and the budget widens by its size (370
                #: 3b's rule for the finished piece), so the live blocks keep
                #: their share and the frame is never cut.
                frame_text = (system_context or "").strip()
                slots = [s for s in slots if s.name != SYSTEM_CONTEXT_SLOT]
                slots.append(TailBlock(INNER_FRAME_SLOT, frame_text, protected=True))
                budget += self.count_tokens(frame_text) if frame_text else 0
            #: **TOPIC PAGES (3.7): THE PAGE HE IS TALKING ABOUT.** BRIEF 923
            #: (b): THE SECTION IS PAID FOR BY WIDENING THE BUDGET BY ITS OWN
            #: COST and is protected, so neither the late tail, a view line,
            #: the ask block nor a long tail displaces or shrinks it: it is
            #: sized into its own room (`PAGE_ON_TURN_ROOM_TOKENS`), never
            #: into what the tail has left. Every other slot's fitted text is
            #: byte-equal with pages on and off (the widening is its cost to
            #: the token). Live 12-07 17:38Z to 12-09 (876 sized it into the
            #: tail's room less the late tail's plain part): 2 of 324 turns
            #: of his drew one, against 7 of 119 before. If its room truly
            #: cannot hold it whole it yields whole, and the row says so
            #: (`pages_matched`). It sits at the recall slot's index.
            page_cost = 0
            if not inner_life and self.pages_on_turn and user_text:
                #: BRIEF 733 (B): his answer to its own line is on the
                #: exchange: the page must be the line's too (`own`).
                matched = matches_on_turn(self.pages_on_turn, user_text,
                                          lexicon=self.pages_lexicon, line=own)
                on_page = next((m for m in matched if not m.get("own_line_off")), None)
                for m in matched:
                    pid = str(m.get("id") or "")
                    reason = (PAGE_OWN_LINE if m.get("own_line_off")
                              else None if m is on_page else PAGE_NOT_SUBJECT)
                    pages_matched.append({"page": pid, "rode": False, "reason": reason})
                if on_page is not None:
                    section = render_page_on_turn(on_page, room=PAGE_ON_TURN_ROOM_TOKENS,
                                                  count_tokens=self.count_tokens)
                    if section:
                        page_rode = (str(on_page.get("id") or ""),)
                        #: BRIEF 876: the view is named by page id at render
                        #: (`render_page_on_turn` puts the entry's view in
                        #: every section it renders), never by its text.
                        if on_page.get("view"):
                            page_view = page_rode
                        slots.insert([s.name for s in slots].index("recall"),
                                     TailBlock(PAGE_ON_TURN_SLOT, section, protected=True))
                        page_cost = self.count_tokens(section)
                        budget += page_cost
                    else:
                        for m in pages_matched:
                            if m["reason"] is None:
                                m["reason"] = PAGE_NO_ROOM
            if not inner_life and user_text and self.pages_written:
                for pid in stale_on_turn(tuple(self.pages_written), self.pages_on_turn, user_text,
                                         lexicon=self.pages_lexicon):
                    pages_matched.append({"page": pid, "rode": False,
                                          "reason": PAGE_STALE_LIST})
            #: BRIEF 645 (spec 3, window 1): what was looked up early for this
            #: turn, and the one line while a lookup is in flight, read once by
            #: the engine (`RunEngine._late_tail`). In the TAIL, so the sealed
            #: prefix never moves; unprotected and under the budget like any
            #: block, just after recall, so it gives ground after the room,
            #: the self and recall. No slot when there is nothing.
            def with_late(slots: list[TailBlock], budget: int, late: str
                          ) -> tuple[list[TailBlock], int]:
                #: BRIEF 866: the view instruction once per prompt (the page
                #: section's, when it carries one), and a warm page's view
                #: paid for by widening the budget by it.
                page_text = next((s.text for s in slots if s.name == PAGE_ON_TURN_SLOT), "")
                merged, late = one_view_instruction([page_text, late])
                #: BRIEF 867 (b): the page section's line says both, when
                #: the late tail's view and a card with none ride together.
                if page_text and merged != page_text:
                    #: BRIEF 923 (b): still whole, still paid by widening.
                    budget += self.count_tokens(merged) - self.count_tokens(page_text)
                    slots = [TailBlock(PAGE_ON_TURN_SLOT, merged, protected=True)
                             if s.name == PAGE_ON_TURN_SLOT else s for s in slots]
                else:
                    slots = list(slots)
                budget += view_cost(late, self.count_tokens)
                slots.insert([s.name for s in slots].index("recall") + 1,
                             TailBlock(LATE_SLOT, late))
                return slots, budget

            plain_slots, plain_budget = list(slots), budget
            if late and not inner_life:
                late_views = views_of(late)
                slots, budget = with_late(plain_slots, plain_budget, late)
            fitted, tail_tokens, truncated = fit_tail(
                slots, budget=budget, count_tokens=self.count_tokens)
            #: BRIEF 888 (b): the ask's working rides whole or not at all
            #: (876's rule): a tail that cut it drops it entire, and its
            #: widening with it, and is fitted again.
            if working and ASK_WORKING_SLOT in truncated:
                plain_slots = [s for s in plain_slots if s.name != ASK_WORKING_SLOT]
                slots = [s for s in slots if s.name != ASK_WORKING_SLOT]
                plain_budget -= working_cost
                budget -= working_cost
                fitted, tail_tokens, truncated = fit_tail(
                    slots, budget=budget, count_tokens=self.count_tokens)
            #: BRIEF 877: a warm view line rides whole or not at all. When the
            #: late tail must be cut, its view lines yield ENTIRE (and their
            #: instruction) before any card or fact line is cut, and their
            #: pages are not named; the rest is fitted again without them, in
            #: the room they were paid (the budget stays as widened).
            if late and not inner_life and LATE_SLOT in truncated:
                late_views = ()
                plain = without_views(late)
                if plain != late:
                    if plain.strip():
                        slots, _plain = with_late(plain_slots, plain_budget, plain)
                    else:
                        slots = plain_slots
                    fitted, tail_tokens, truncated = fit_tail(
                        slots, budget=budget, count_tokens=self.count_tokens)
            #: BRIEF 923 (b): the page section is never shrunk: a tail that
            #: still cut it (the protected slots reached) drops it WHOLE, and
            #: its widening with it, and the row says no room.
            if page_cost and PAGE_ON_TURN_SLOT in truncated:
                plain_slots = [s for s in plain_slots if s.name != PAGE_ON_TURN_SLOT]
                slots = [s for s in slots if s.name != PAGE_ON_TURN_SLOT]
                budget -= page_cost
                fitted, tail_tokens, truncated = fit_tail(
                    slots, budget=budget, count_tokens=self.count_tokens)
                page_rode = page_view = ()
                for m in pages_matched:
                    if m["reason"] is None:
                        m["reason"] = PAGE_NO_ROOM
            if rendered_room and any(b.name == ROOM_SLOT and b.text for b in fitted):
                sightings = {
                    "happening_ids": list(getattr(self.live, "shown_events", ()) or ()),
                    "closed": (dict(self.live.sight_closed(session_id))
                               if hasattr(self.live, "sight_closed") else {}) or None}
            if picked is not None and any(b.name == NOTICED_SLOT for b in fitted):
                noticed = {"text": picked["text"], "strength": picked["strength"],
                           "ledger_id": picked["ledger_id"], "key": picked["key"],
                           "rule": picked["rule"]}
            directive = next((b.text for b in fitted if b.name == SYSTEM_CONTEXT_SLOT), "")
            #: BRIEF 962 (b): A FRAME WITHOUT ITS CHOICE IS NEVER SENT. The
            #: unit cut keeps it by construction; this is the assertion, and
            #: a fitted directive that lost it is put back to its floor.
            #: BRIEF 962b: AND NEVER WITHOUT ITS POINT, by the same assertion:
            #: a fit that lost either sends the directive whole.
            whole = (system_context or "").strip()
            closing = None if inner_life else _directive_closing(whole)
            point = None if inner_life else _directive_point(whole)
            frame_dropped = next((tuple(b.dropped) for b in fitted
                                  if b.name == SYSTEM_CONTEXT_SLOT), ())
            if closing is not None:
                choice_present = directive.endswith(closing)
            if point is not None:
                item_present = bool(point) and point in directive
            elif not inner_life and _directive_social(whole):
                #: BRIEF 963: every social request records it, cut or not: a
                #: frame with no item (`NO_WANT_FRAME`) carries no point.
                item_present = False
            if point == "":
                #: BRIEF 962b: an urge with no point is not sent: the run
                #: fails before its request, and the raise keeps its want
                #: (`l4.OUTCOME_ERROR` is in `l4.WANT_KEPT`).
                _LOG.error("assembly: a frame with no point was not sent (%d chars)",
                           len(whole))
                raise FrameWithoutPoint(len(whole))
            if choice_present is False or (point and item_present is False):
                _LOG.error("assembly: the directive's %s was lost in the fit (%d chars); "
                           "it is sent whole", "choice" if choice_present is False
                           else "point", len(directive))
                directive = whole
                fitted = [dataclasses.replace(b, text=directive, dropped=())
                          if b.name == SYSTEM_CONTEXT_SLOT else b for b in fitted]
                frame_dropped = ()
                choice_present = True if closing is not None else None
                item_present = True if point else item_present
            #: BRIEF 641: the item is the reply's to raise only if the fitted
            #: section still carries its words.
            if asked is not None:
                carried = next((b.text for b in fitted if b.name == INVITED_SLOT), "")
                asked["tokens"] = self.count_tokens(carried) if carried else 0
                if not carried or not asked.get("text") or asked["text"] not in carried:
                    asked = {k: v for k, v in asked.items()
                             if k in ("phrasing", "tokens")}
            #: BRIEF 556: recorded only as the fitted tail CARRIED it, whole.
            if bid_cause is not None and not any(
                    b.name == BID_CAUSE_SLOT and b.text == bid_cause.get("text")
                    for b in fitted):
                bid_cause = None
        #: BRIEF 582: THE END OF THE CONVERSATION AS THE MESSAGES IT WAS, AND
        #: APPEND-ONLY WITHIN A RUN. With a source that holds the tail
        #: (`HistorySource(tail=True)`, `BRAIN_CONVERSATION_SHAPE=messages`)
        #: the region holds what the tail does not, and the tail is the message
        #: list (`history.tail_messages`: his turns as user messages, the
        #: robot's delivered lines as assistant messages, well formed for the
        #: template, faithful to what was generated). The system message is
        #: then the prefix and the region ONLY -- nothing in it changes between
        #: two turns of a run -- and everything that changes per turn goes in
        #: the LAST user message: the tail slots in their order, the directive
        #: under its own header, then his words (a cut line's note just before
        #: them). The warm carries the same tail, so the next turn's request is
        #: the warm's with only his message new. The slots, their order, the
        #: budget and the fit are unchanged. The inner life's pass never carries
        #: one; a source that holds nothing builds the two messages it always did.
        conversation = (region is not None and not inner_life
                        and bool(getattr(self.history, "holds_tail", False))
                        and region.session_id not in NO_TAIL_SESSIONS)
        tail_msgs: list[dict[str, str]] = []
        owed = ""
        if conversation:
            #: BRIEF 798b (1): the tail's rows from the reads taken ahead.
            held = self._held_tail
            if isinstance(held, HeldHistory):
                tail_msgs, owed = tail_messages(self.history.tail(region, held))
            else:
                tail_msgs, owed = tail_messages(self.history.tail(region))
        prefix = self.prefix
        history_text = region.region_text() if region is not None else ""
        prefix_tokens = (self.aligned.tokens_after if self.aligned
                         else self.count_tokens(prefix))
        if history_text:
            prefix += history_text
            prefix_tokens += (region.sealed_blocks * self.block if region.sealed_blocks
                              else self.count_tokens(history_text))
        # **THE EMPTY USER MESSAGE IS NOT AN OVERSIGHT AND MUST NOT BE
        # "TIDIED" AWAY.** This template answers `400 "No user query found in
        # messages."` to a system-only list (measured twice on this engine,
        # `/tokenize` and the chat endpoint), so the floor is system + empty
        # user, `SEALED_TAIL_TOKENS` above the boundary and not zero.
        # BRIEF 417: the sealed shape's user turn is the aligner's own
        # (`align.SEAL_USER_TURN`), the one the prefix count also carries.
        if conversation:
            #: BRIEF 583: the tail's pad, when it was measured on these bytes.
            #: Only a warm (`sealed_only`) carries a pad its warm has not yet
            #: cached: a turn built before that warm completed (he spoke over
            #: it) would re-read the pad's block too, and is better off with
            #: 582's bytes (`confirm_tail_pad`).
            pad = self.tail_pads.get(session_id or "")
            if (pad is not None and tail_msgs and (pad[2] or sealed_only)
                    and pad[0] == tail_fingerprint(prefix, tail_msgs)):
                prefix += pad[1]
            messages = [{"role": "system", "content": prefix}, *(dict(m) for m in tail_msgs)]
            if sealed_only:
                if messages[-1]["role"] != "user":
                    messages.append(seal_user_turn())
            else:
                #: BRIEF 779: the other reading rides beside his words.
                words = render_tail([b for b in fitted if b.name in ("user", HEARD_SLOT)])
                said = "\n".join(t for t in (owed, words) if t)
                if messages[-1]["role"] == "user":
                    #: His earlier words had no reply delivered: they join his
                    #: words now, so the list never holds two user messages.
                    earlier = messages.pop()["content"]
                    said = f"{earlier}\n{said}" if said else earlier
                parts = [render_tail([b for b in fitted
                                      if b.name not in (SYSTEM_CONTEXT_SLOT, "user",
                                                        HEARD_SLOT)])]
                if directive:
                    parts.append(SYSTEM_CONTEXT_HEADER + "\n" + directive)
                parts.append(said)
                messages.append({"role": "user",
                                 "content": "\n\n".join(t for t in parts if t)})
        else:
            messages = apply_system_context([{"role": "system", "content": prefix}],
                                            directive)
            messages.append(seal_user_turn() if sealed_only else {
                "role": "user",
                "content": render_tail([b for b in fitted if b.name != SYSTEM_CONTEXT_SLOT])})
        tail = tuple((m["role"], m["content"]) for m in messages[1:-1])
        if region is not None and region.needs_reseal:
            self._signal_reseed(region)
        self._record_prompt(
            session_id=session_id or "", stamp=stamp, sealed_only=sealed_only,
            system=messages[0].get("content", ""), user=messages[-1].get("content", ""),
            fitted=fitted, directive=directive, history_text=history_text,
            prefix_tokens=prefix_tokens, tail_tokens=tail_tokens, region=region,
            room=room if not sealed_only else "", room_gist=room_gist,
            truncated=truncated, tail=tail, directive_in_user=conversation)
        return AssembledContext(
            messages=messages, prefix_tokens=prefix_tokens, tail_tokens=tail_tokens,
            slots=tuple(fitted), truncated=tuple(truncated),
            history_tokens=region.tokens if region is not None else 0,
            history_turns=region.turns if region is not None else 0,
            history_blocks=region.blocks if region is not None else 0,
            noticed=noticed, bid_cause=bid_cause, tail=tail, invited=asked,
            talk=talk, offered=offered, sightings=sightings,
            #: BRIEF 876: the page section's view by page id at render, when
            #: the section rode whole. BRIEF 877: the warm route's the same
            #: way, the ids the late tail carried, when it rode uncut.
            views_rode=tuple(dict.fromkeys([
                *(p for p in page_view if p and any(
                    b.name == PAGE_ON_TURN_SLOT and b.text for b in fitted)
                  and PAGE_ON_TURN_SLOT not in truncated),
                *(p for p in late_views if p and any(
                    b.name == LATE_SLOT and b.text for b in fitted)
                  and LATE_SLOT not in truncated)])),
            choice_present=choice_present,
            item_present=item_present,
            frame_dropped=frame_dropped,
            pages_rode=tuple(p for p in page_rode if p)
            if any(b.name == PAGE_ON_TURN_SLOT for b in fitted) else (),
            pages_matched=tuple(
                {**m, "rode": m["reason"] is None and m["page"] in page_rode
                 and any(b.name == PAGE_ON_TURN_SLOT and b.text for b in fitted)}
                for m in pages_matched))

    def invited_reads(self, now: float | None = None) -> InvitedMind | None:
        """BRIEF 641: the invited section's reads (`invited.read_invited`) on
        the live source's store, for a worker thread; None without one."""
        read = getattr(self.live, "invited_reads", None)
        if read is None:
            return None
        return read(self.clock() if now is None else now)

    # -- task 98: what the console shows ------------------------------------
    def _record_prompt(self, *, session_id: str, stamp: float, sealed_only: bool,
                       system: str, user: str, fitted: list[TailBlock],
                       directive: str, history_text: str, prefix_tokens: int,
                       tail_tokens: int, region: SessionHistory | None,
                       room: str, room_gist: Mapping[str, Any] | None,
                       truncated: list[str],
                       tail: tuple[tuple[str, str], ...] = (),
                       directive_in_user: bool = False) -> None:
        """Put this assembly in the console's ring. Never raises, never logs text.

        A prefix warm is counted and not held: it is not a turn, its user
        message is empty by design (task 46's tail item), and twenty of them
        would push every turn Ryan wants to look at out of the ring.

        THE EXCEPT CLAUSE LOGS THE EXCEPTION'S TYPE AND NOT THE EXCEPTION.
        `logging.exception` here, or a `%s` of the error, would put whatever
        string raised into `brain.log` -- and the strings in this function are
        his prompt. An instrument for looking at his words must not be the
        thing that records them.
        """
        ring = self.prompts
        if ring is None:
            return
        if sealed_only:
            ring.warms += 1
            return
        try:
            # WHAT MAKES TWO ASSEMBLIES THE SAME TURN: the user SLOT -- his
            # words -- and the history behind them. Not the rendered tail,
            # which carries the clock and the room block: `Seen 2 s ago` ->
            # `Seen 7 s ago` between two bursts of one reply would make every
            # burst a separate entry, and the picker would list four turns as
            # twenty. (Found in review; the clock line alone does it the first
            # time a paced turn crosses a minute.)
            said = next((b.text for b in fitted if b.name == "user"), "")
            key = (said, region.turns if region is not None else 0,
                   region.tokens if region is not None else 0)
            previous = ring.baseline(session_id, key)
            blocks = self._prompt_blocks(
                system=system, user=user, fitted=fitted, directive=directive,
                history_text=history_text, previous=previous,
                directive_in_user=directive_in_user)
            counted = sum(b.tokens for b in blocks if b.sealed)
            aligned, head = self.aligned, self.bootstrap_aligned
            seal = {
                "tokens": prefix_tokens,
                "block_tokens": self.block,
                "on_boundary": bool(self.block) and prefix_tokens % self.block == 0,
                "aligned": aligned is not None,
                "bootstrap_tokens": head.tokens_after if head is not None else None,
                "prefix_tokens": aligned.tokens_after if aligned is not None else None,
                "padding_tokens": aligned.padding_tokens if aligned is not None else None,
                "filler_words": aligned.filler_words if aligned is not None else None,
                "prelude_blocks": self.prelude_blocks,
                "history_blocks": region.sealed_blocks if region is not None else 0,
                "history_sealed_at": region.sealed_at if region is not None else None,
                "counted_tokens": counted,
                # THE TWO NUMBERS ARE TAKEN BY DIFFERENT INSTRUMENTS AND THE
                # DIFFERENCE IS PUBLISHED RATHER THAN BURIED. `tokens` above
                # is the aligner's: on the robot that is the ENGINE's own
                # `/tokenize` (`Brain.prefix_token_counter`), which is what
                # sealed the prefix on a block boundary. `counted` is the sum
                # of the blocks under `self.count_tokens`, the word-budget
                # approximation (`blocks.approx_tokens`) the tail is budgeted
                # with. In a test where one counter does both they agree
                # within a token or two; on the robot the gap is the gap
                # between the two counters, not missing text -- which is why
                # it is a named field and not folded into a block that would
                # then be wrong.
                "residual_tokens": prefix_tokens - counted,
                "tail_budget_tokens": self.tail_budget,
            }
            if previous is not None and previous.system == system:
                # One string per session while the prefix holds still, instead
                # of one per turn. The ring is bounded either way; this is why
                # the bound is cheap.
                system = previous.system
            ring.record(CapturedPrompt(
                id=0, session_id=session_id, at=stamp, first_at=stamp, assemblies=1,
                system=system, user=user, blocks=blocks, seal=seal,
                prefix_tokens=prefix_tokens, tail_tokens=tail_tokens,
                history_tokens=region.tokens if region is not None else 0,
                history_turns=region.turns if region is not None else 0,
                history_blocks=region.blocks if region is not None else 0,
                truncated=tuple(truncated),
                scene=self._scene(room_gist, now=stamp, room=room), key=key,
                tail=tail))
        except Exception as exc:  # noqa: BLE001 - a console view is never a turn
            self.log.debug("context: the prompt ring skipped one assembly (%s)",
                           type(exc).__name__)

    def _span(self, kind: str, name: str, source: str, start: int, end: int,
              *, note: str = "", tokens: int | None = None) -> PromptBlock:
        """One span of the system message, counted by the assembler's counter."""
        return PromptBlock(name=name, kind=kind, role="system",
                           tokens=(self.count_tokens(source[start:end])
                                   if tokens is None else tokens),
                           start=start, end=end, note=note)

    @staticmethod
    def _gap_span(source: str, start: int, end: int) -> tuple[int, int] | None:
        """The non-whitespace core of what lies between two pieces, or None.

        THE TRIM IS NOT TIDINESS. The separator above the `system_context`
        section is `"\n\n" + the header`, so a gap taken raw would hand the
        filler block two more newlines on a turn that carries a directive than
        on a turn that does not -- and the filler would then read RECOMPUTED on
        every such turn, which is false: those two bytes belong to the
        directive's own section, below which nothing moved. The whitespace is
        left out of every block instead, which is what the partition test
        allows and what the prompt's own shape means.
        """
        text = source[start:end]
        if not text.strip():
            return None
        lead = len(text) - len(text.lstrip())
        trail = len(text) - len(text.rstrip())
        return start + lead, end - trail

    def _static_counts(self) -> list[tuple[str, str, str, int]]:
        """The pieces that are the same bytes on every turn, counted once.

        The bootstrap files and the prelude are tens of kilobytes and do not
        move between turns; counting them per assembly would put a 43 kB
        `str.split` on the TURN PATH for the sake of a console view (measured
        on gx10-1: 0.305 ms a build against 0.013 ms without it, and a paced
        turn assembles several times). The cache is rebuilt when the prelude
        changes, which is once a day at 04:00, and `self.files` is loaded once
        at construction.
        """
        cached = getattr(self, "_static_piece_cache", None)
        drop = getattr(self, "elastic_drop", 0)
        if cached is not None and cached[0] == (self._prelude, drop):
            return cached[1]
        pieces: list[tuple[str, str, str, int]] = []
        for f in self.files:
            section = _bootstrap.render_section(f, getattr(self, "prompt_vars", None), drop)
            pieces.append(("bootstrap", f"{f.name}.md", section,
                           self.count_tokens(section)))
        if self._prelude:
            pieces.append(("prelude", "daily prelude", self._prelude,
                           self.count_tokens(self._prelude)))
        self._static_piece_cache = ((self._prelude, drop), pieces)
        return pieces

    def _static_pieces(self) -> list[tuple[str, str, str]]:
        return [(kind, name, text) for kind, name, text, _n in self._static_counts()]

    def _prompt_blocks(self, *, system: str, user: str, fitted: list[TailBlock],
                       directive: str, history_text: str,
                       previous: CapturedPrompt | None,
                       directive_in_user: bool = False) -> tuple[PromptBlock, ...]:
        """The system message split into the parts that built it, then the tail.

        The split is a WALK OVER THE MESSAGE THAT WAS SENT, not a second
        assembly: each piece is located in the text by `str.find` from the last
        piece's end, and whatever lies between two pieces is the aligner's
        filler and is labelled as such. So the spans are in order, do not
        overlap, and everything they leave out is whitespace -- which is what
        `tests/rules/test_console_prompt_tab.py` asserts, and is the reason
        this cannot drift from the prompt the way a re-render would.

        A tail slot's `tokens` is `count_tokens(slot.text)`, the same count
        `fit_tail` summed into `AssembledContext.tail_tokens`, so the slots add
        up to that number exactly. Its span is found in the rendered user
        message, where `render_tail` wrote the stripped text.
        """
        pieces: list[tuple[str, str, str]] = list(self._static_pieces())
        if history_text:
            pieces.append(("history", "session history", history_text))
        if directive and not directive_in_user:
            # TWO PIECES, AND THE SPLIT IS THE ARITHMETIC. The delimiter is
            # ours (`SYSTEM_CONTEXT_DELIM`, task 10 Part A.1) and the directive
            # is the slot `fit_tail` budgeted, so charging the header to the
            # slot would make the tail blocks sum to more than
            # `AssembledContext.tail_tokens` -- by exactly the header, every
            # turn a directive is carried.
            pieces.append(("delimiter", "system_context marker",
                           SYSTEM_CONTEXT_HEADER))
            pieces.append(("directive", SYSTEM_CONTEXT_SLOT, directive))
        counts = {(kind, name): n for kind, name, _text, n in self._static_counts()}
        blocks: list[PromptBlock] = []
        cursor, after = 0, "the head of the prompt"
        for kind, name, text in pieces:
            at = system.find(text, cursor)
            if at < 0:
                # The caller rendered its own prefix, or the text moved between
                # the assembly and this walk. Named, with nothing counted,
                # rather than silently absent.
                blocks.append(PromptBlock(name=name, kind=kind, role="system",
                                          tokens=0, note="not found in the "
                                          "system message as it was sent"))
                continue
            gap = self._gap_span(system, cursor, at)
            if gap is not None:
                blocks.append(self._span("filler", f"filler after {after}", system,
                                         *gap,
                                         note="the aligner's padding to the "
                                              "next block boundary"))
            blocks.append(self._span(kind, name, system, at, at + len(text),
                                     tokens=counts.get((kind, name))))
            cursor, after = at + len(text), name
        gap = self._gap_span(system, cursor, len(system))
        if gap is not None:
            blocks.append(self._span("filler", f"filler after {after}", system,
                                     *gap,
                                     note="the aligner's padding to the next "
                                          "block boundary"))

        for slot in fitted:
            if slot.name == SYSTEM_CONTEXT_SLOT and not directive_in_user:
                continue  # rendered into the system message, blocked above
            text = slot.text or ""
            stripped = text.strip()
            #: BRIEF 582: on the conversation shape the directive is a span of
            #: his user message, under its header.
            at = user.find(stripped) if stripped else -1
            blocks.append(PromptBlock(
                name=slot.name, kind="tail", role="user",
                tokens=self.count_tokens(text) if text else 0,
                start=at, end=(at + len(stripped)) if at >= 0 else -1,
                note="empty this turn" if not stripped else ""))

        return tuple(self._cache_state(b, system, previous) for b in blocks)

    def _cache_state(self, block: PromptBlock, system: str,
                     previous: CapturedPrompt | None) -> PromptBlock:
        """Did the engine's prefix cache hold this block, or was it re-prefilled?

        Two conditions, and both are needed: the block is BELOW THE SEAL (a
        prefix cache is positional -- task 46 Part P -- so nothing above the
        seal can be reused whatever it says), and its bytes are what the
        previous assembly of this session sent. `None` when the ring holds no
        previous assembly: the engine's own answer to that turn is on the
        `runs` row's `cached_tokens`, and guessing here would be inventing it.
        """
        if not block.sealed:
            return dataclasses.replace(
                block, cached=False,
                why="above the seal: sent and prefilled on every turn")
        if previous is None:
            return dataclasses.replace(
                block, cached=None,
                why="no earlier assembly of this session is in the ring")
        mine = system[block.start:block.end] if block.start >= 0 else ""
        for other in previous.blocks:
            if other.name == block.name and other.kind == block.kind:
                if previous.text_of(other) == mine:
                    return dataclasses.replace(
                        block, cached=True,
                        why="below the seal and byte-identical to the previous "
                            "assembly of this session")
                return dataclasses.replace(
                    block, cached=False,
                    why="below the seal, but its bytes changed since the "
                        "previous assembly")
        return dataclasses.replace(
            block, cached=False,
            why="below the seal, and new since the previous assembly")

    def _scene(self, gist: Mapping[str, Any] | None, *, now: float,
               room: str) -> dict[str, Any] | None:
        """The Scene line as the model got it, beside the whole gist and its age.

        `line` is lifted OUT OF THE RENDERED ROOM BLOCK, not re-derived: what
        the model read is what the console shows, including the clamp. `text`
        is the gist entire -- 99 percent of live gists are longer than the 140
        characters the line carries (`blocks.GIST_MAX_CHARS`), and the unread
        remainder is precisely what nothing has ever shown Ryan.

        **CORRECTED 2026-09-25 (task 104 item 4): NOT "any trim the tail
        budget took".** `build` hands this the PRE-`fit_tail` `room` string,
        and `fit_tail` works on `dataclasses.replace` copies, so a block the
        budget trimmed away still shows its Scene line here. The trim IS
        visible in `truncated`, and the field that reads the fitted bytes is
        the `turn_request` row's `room_block` (`turn/rows.py`). The sentence
        stood for a task because nothing had a reason to compare the two.

        `withheld` says why there is no line when there is a gist, in the
        vocabulary of `blocks._gist_line`'s four refusals.
        """
        line = scene_line(room) or None
        if gist is None and line is None:
            return None
        text = gist.get("text") if isinstance(gist, Mapping) else None
        text = text if isinstance(text, str) else ""
        stamp = as_epoch(gist.get("ts")) if isinstance(gist, Mapping) else None
        age = None if stamp is None else max(0.0, now - stamp)
        withheld = None
        if line is None:
            if not isinstance(gist, Mapping):
                withheld = "state.room_now carries no gist fold"
            elif not text.strip():
                withheld = "the gist is empty"
            elif stamp is None:
                withheld = "the gist carries no readable ts"
            elif age is not None and age > GIST_MAX_AGE_S:
                withheld = (f"the gist is {age:.0f} s old, past the "
                            f"{GIST_MAX_AGE_S:.0f} s window")
            else:
                withheld = ("the room block is blind, or the line was trimmed "
                            "out of the tail")
        return {
            "line": line,
            "in_prompt": line is not None,
            "text": text or None,
            "chars": len(text),
            "ts": gist.get("ts") if isinstance(gist, Mapping) else None,
            "age_s": age,
            "tier": gist.get("tier") if isinstance(gist, Mapping) else None,
            "etag": gist.get("etag") if isinstance(gist, Mapping) else None,
            "max_chars": GIST_MAX_CHARS,
            "max_age_s": GIST_MAX_AGE_S,
            "withheld": withheld,
        }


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
