"""The session's own conversation, in the stable prefix, append-only.

Task 13 Part E. Until this module existed the prompt carried **no conversation
history at all**: `RunEngine._messages_for` (`brain/turn/engine.py`, `_messages_for`)
built one system message from `ContextAssembler.build` and one user message,
and the golden port said so in as many words -- "There is no history
compaction in this brain ... there is no conversation history in the request
at all" (`tests/golden/test_compaction.py:12-18`). A robot that cannot answer
"what did I just ask you" is not a robot that has passed Phase 2, so this is
scope, not a gap to record.

Where it goes
-------------

Inside the stable region, **after** the prelude's own block boundary and
before the volatile tail::

    [ AGENTS .. USER      | filler ]   9 blocks   14,112   (measured, task 12)
    [ daily prelude       | filler ]   1 block    15,680
    [ ## Conversation so far
      <one line per turn, append-only>
                          | filler ]   k blocks   15,680 + k x 1,568
    --- system_context ---                        (charged to the 500 tail)
    ---- system message ends ----
    Now / Room / Self / recall / user             (the <= 500 token tail)

`docs/rules/brain-core.md` section 8, "History placement", verbatim: "history
rows precede the per-turn user message". RRRobot put them there as separate
`user`/`assistant` messages on the OpenAI path; here they are one block of
text in the system message, because that is the only place they can be that
is *above* the last block boundary. Anything below it is re-prefilled on every
turn, and a transcript that grows all day is the last thing that should be.

Append-only, and what that buys
-------------------------------

REWRITE-PLAN 6.1: "History compaction is append-only with periodic reseed so
the cached prefix extends past the system prompt ... reseed when the appended
history crosses one 1,600-token attention block (task 01's cache granularity),
so the cached prefix grows in whole blocks and the volatile tail stays under
its 500-token budget." Task 01 measured the granularity that sentence rests
on (`docs/results/01-gx10-baseline-and-tier-a.md`, Part D: "Prefix caching
therefore works at ~1,600-token granularity, not the usual 16"), and tasks 10
and 11 corrected the constant to this engine's own **1,568**.

The mechanic, in one paragraph. A prefix cache is a *prefix* cache: the engine
hashes the prompt in whole blocks from token 0 and reuses the leading run of
blocks whose token content is byte-identical to something it has served. The
history text only ever grows at its end, so turn N+1's prompt agrees with
turn N's up to the point turn N's text stopped. Everything below that point is
therefore still cached, and `cached_tokens` is::

    1,568 x floor( (15,680 + header + history_text_as_of_the_previous_turn)
                   / 1,568 )

which **holds** while the appended text stays inside one block and **steps up
by exactly 1,568** the turn after it crosses one. That is the whole proof, and
it is why the filler goes *after* the transcript and never in front of it.

The reseed
----------

The region is padded to a whole number of blocks, exactly as the prelude is,
and the padding is spent down rather than recomputed: an appended turn takes
its tokens out of the filler, so the region's total size does not move and the
prefix keeps ending on a block boundary on every turn. When the filler is
nearly gone (`RESEAL_HEADROOM_TOKENS`) the region is **re-sealed** one block
higher against Tier A's own `/tokenize` -- the same counter the startup
alignment and the 04:00 rebuild use -- and the prefix is re-warmed, throttled
the way the tools realign is (`brain.app.Brain._on_tools_changed`). One
`ledger` row per reseed.

Three things the reseed is for, and one it is not:

* it re-measures the region against `/tokenize`, which re-bases the cheap
  word-budget count this module uses between reseeds (`scale`);
* it enforces the ceiling (`max_blocks`), which is the only place the oldest
  turns are dropped, and the only event that invalidates history blocks
  already cached -- which is why it is also the event that re-warms;
* it keeps the stable prefix ending on a block boundary, so the volatile tail
  starts on one.

It is **not** what produces the step-up in `cached_tokens`: append-only growth
produces that on its own, per the arithmetic above. The reseed makes the step
observable at a known moment and pays for the block that has just been
completed, rather than leaving the first turn after a crossing to pay it.

What is NOT carried from RRRobot
--------------------------------

`brain/reachyd/turn/compaction.py` at `fae7481` is the shape this is measured
against (read-only; see `docs/results/13-...`, Part E). Its rule "condensed
head (one line per older turn, oldest dropped first) + verbatim tail;
deterministic, no model call" (`docs/rules/brain-core.md` section 11) is
carried in three of its four parts -- one line per turn, oldest dropped first,
no model call -- and its **condensed head is deliberately dropped**. A head
that is re-condensed as the tail moves rewrites the *first* bytes of the
region on every turn, which invalidates every history block below it: it is
precisely the opposite of append-only, and REWRITE-PLAN 6.1's re-derivation
("append-only with periodic reseed", the cadence "designed here, not carried")
is the decision that supersedes it. Summarisation by a model call is not in
scope and the rules do not ask for it: the RRRobot rule says "deterministic
squeeze only (clip + drop-oldest): no model calls in the turn path", and
compaction "shapes what RIDES A PROMPT, never what is remembered" -- every
turn stays in `turns` whatever this block drops.

Carried verbatim:

* **role labels**, `compaction.py:_who`: the bound label or the raw speaker or
  `user` for a person, and the robot's own name for the reply. No timestamps:
  RRRobot's replay lines carried none, and a clock in the stable prefix would
  be a per-turn token cost for nothing.
* **`[stayed silent]`**, `compaction.py:43-52`: "replaying that draft lets the
  resident misread its own unspoken prose as something it said -- the
  confabulation seed". This brain persists the empty string for a SILENT run
  (`engine.py:_terminal_for`, rules section 4), so the marker is what an empty
  assistant row renders as.
* **the per-turn clip**, 1,200 chars (`compaction.py:20`, port note
  "re-derive"): carried as the bound on one enormous turn, in chars, because
  that is the unit the rule is in.

Re-derived: each turn is **one whitespace-collapsed line**. RRRobot's verbatim
tail kept the line breaks; here the text is being replayed inside a *system*
message, so recall's own anti-injection rule ("collapse newlines",
`recall.py`) applies with more force, and a one-line-per-turn region is one
whose token count can be kept incrementally instead of re-counted.

The session boundary
--------------------

Per session id, and reset at 04:00 without deleting anything.
`docs/contracts/store.md` rule 1 and `Store.day_boundary`: "The boundary key is
the highest turn id at the moment of the boundary ... so history queries scope
with ``id > boundary_seq``." That is exactly how this module scopes, so the
04:00 boundary empties the region without a delete and the rules' "Boundary,
not delete" (`session.py:173-188`) is carried without a second mechanism. The
new day's first turn seals a fresh region.

This module holds no store state of its own: the region is derived from
`turns` and `state.day_boundary` on every turn, so a brain restart rebuilds
the identical text from the same rows. `docs/contracts/store.md` therefore
gains nothing.
"""

from __future__ import annotations

import dataclasses
import logging
import time
from collections.abc import Mapping, Sequence
from typing import Any

from .align import ALIGN_HEAD, AlignedPrefix, PrefixAligner, align_filler
from .blocks import WORDS_PER_TOKEN

_LOG = logging.getLogger(__name__)

#: The block's own header. Short on purpose: it is inside the stable prefix and
#: it is paid for once, but every word of it is a word the transcript cannot
#: have.
HISTORY_HEADER = "## Conversation so far"

#: One sentence of framing, for the same reason the recall block carries one:
#: the model must be able to tell replayed words from words just spoken. It is
#: not an untrusted-content guard -- these are this session's own turns, and
#: the user's newest words are in the tail either way -- it is a "this already
#: happened" marker.
HISTORY_INTRO = (
    "Earlier turns of this session, oldest first, one line each. They already "
    "happened; the live message is at the end of this turn, not here."
)

#: `compaction.py:20` (`TAIL_TURN_CHARS`), port note "re-derive": the clip on
#: one replayed turn. Carried in chars, which is the unit the rule is in.
HISTORY_TURN_CHARS = 1200

#: `compaction.py:43-52`, verbatim. An assistant row with no text is a SILENT
#: run (`engine.py:_terminal_for`; rules section 4, "SILENT persistence").
SILENT_MARKER = "[stayed silent]"

#: `compaction.py:_who`: "user" when the row names no speaker.
USER_LABEL = "user"

#: `compaction.py:_who` returns the robot's own name for an assistant row.
#: A knob (`BRAIN_HISTORY_ROBOT_LABEL`) because this brain's persona files are
#: placeholders and the name is not in them yet.
DEFAULT_ROBOT_LABEL = "reachy"

#: The ceiling, in whole engine blocks. 4 x 1,568 = 6,272 tokens of transcript,
#: which with the 15,680-token prefix and the 500-token tail is a 22,452-token
#: prompt against Tier A's `max_model_len` of 65,536
#: (`docs/results/11-addendum.md:46`). At the ~150 tokens an exchange runs to
#: that is about forty exchanges. `BRAIN_HISTORY_MAX_BLOCKS`.
#:
#: **Four, not eight, and the reason is first-token time.** Task 14 Part E
#: measured ten harness turns at each of two, four, six and eight blocks with
#: the region full at its ceiling, against a no-history baseline
#: (`docs/results/14-mind-slice-1.md` Part E, 2026-09-06): post-gate
#: request-1 TTFT p50 213 ms with no history, then 1,127 / 1,619 / 2,202 /
#: 2,331 ms at two / four / six / eight blocks. A cached block itself costs
#: only 15-50 ms; the rest is the one block of region the append re-reads,
#: which is paid at any ceiling. No ceiling is within 0.5 s of the no-history
#: baseline, so the brief's bar was applied to what this knob actually
#: controls -- cost over the cheapest region that still remembers anything,
#: two blocks -- and four is the largest value inside it (+492 ms; +92 ms
#: like for like).
DEFAULT_MAX_BLOCKS = 4

#: How little filler is left before the region is re-sealed a block higher.
#: It has to clear `ALIGN_HEAD` (about 30 tokens) with room for one more turn,
#: or the reseal would land with no slack and trigger again immediately.
RESEAL_HEADROOM_TOKENS = 96

#: `ALIGN_HEAD` costs this many *words*; the filler is sized in words because
#: `approx_tokens` is words / 0.75 and the bookkeeping below is exact in words.
_ALIGN_HEAD_WORDS = len(ALIGN_HEAD.split())


def _words(text: str) -> int:
    return len(text.split())


def _collapse(text: str) -> str:
    """One line, no fences, nothing that could close the block or forge a role.

    Recall's guard (`recall.py`, "Anti-injection") applied to replayed turns:
    they reach the *system* message here, so a line that could open a heading
    or a fence gets its first character neutralised.
    """
    line = " ".join((text or "").split())
    while line[:1] in {"#", ">", "`", "-", "*"}:
        line = line[1:].lstrip()
    return line


def _clip(text: str, limit: int = HISTORY_TURN_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


@dataclasses.dataclass(frozen=True)
class HistoryTurn:
    """One replayed exchange line, and what it cost."""

    row_id: int
    run_id: str | None
    role: str
    label: str
    line: str

    @property
    def words(self) -> int:
        return _words(self.line)


@dataclasses.dataclass(frozen=True)
class HistoryReseed:
    """One reseal. The `ledger` row and `/health.history.reseeds` are this."""

    session_id: str
    reason: str
    turns: int
    dropped: int
    blocks_before: int
    blocks_after: int
    prefix_tokens_before: int
    prefix_tokens_after: int
    filler_words: int
    scale: float
    at: float

    def as_dict(self) -> dict[str, Any]:
        record = dataclasses.asdict(self)
        record["event"] = "history_reseed"
        return record


class SessionHistory:
    """One session's replayed transcript: the entries, the seal, the filler.

    Everything here is derived from `turns` rows, so nothing is lost by a
    restart. The seal (`sealed_blocks`, `sealed_filler_words`) is the only
    state that costs a `/tokenize` call, and it is recomputed from the same
    rows the next time the region grows.
    """

    def __init__(self, session_id: str, *, block: int, max_blocks: int = DEFAULT_MAX_BLOCKS,
                 robot_label: str = DEFAULT_ROBOT_LABEL,
                 turn_chars: int = HISTORY_TURN_CHARS,
                 headroom_tokens: int = RESEAL_HEADROOM_TOKENS) -> None:
        self.session_id = session_id
        self.block = max(1, int(block))
        self.max_blocks = max(1, int(max_blocks))
        self.robot_label = robot_label or DEFAULT_ROBOT_LABEL
        self.turn_chars = max(1, int(turn_chars))
        self.headroom_words = max(1, int(round(headroom_tokens * WORDS_PER_TOKEN)))
        self.entries: list[HistoryTurn] = []
        #: Rows of a run whose assistant row has not landed. The in-flight turn
        #: lives here, which is what keeps the current user message out of the
        #: history *and* out of the tail twice. Rules section 5: "History
        #: snapshot precedes persist ... so it is appended exactly once".
        self._pending: list[HistoryTurn] = []
        self._pending_run: str | None = None
        #: The highest `turns.id` this region has seen, and the boundary it is
        #: scoped to. Both from the store.
        self.last_row_id = 0
        self.boundary_seq = 0
        #: Words in the header, the intro and every entry line. The whole
        #: incremental counter is this integer.
        self.lines_words = 0
        #: The seal: capacity in blocks, the exact filler `/tokenize` found,
        #: and the `lines_words` it was computed at.
        self.sealed_blocks = 0
        self.sealed_filler_words = 0
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self.sealed_at: float | None = None
        #: Measured tokens per approximated token at the last seal. 1.0 until
        #: a real count has been taken. `/health.history.scale`.
        self.scale = 1.0
        self.reseeds = 0
        self.dropped = 0
        self._text: str | None = None

    # -- the rows ----------------------------------------------------------
    def reset(self, boundary_seq: int) -> None:
        """A new service day. The region empties; nothing is deleted."""
        self.entries.clear()
        self._pending.clear()
        self._pending_run = None
        self.boundary_seq = int(boundary_seq)
        self.last_row_id = max(self.last_row_id, int(boundary_seq))
        self.lines_words = 0
        self.sealed_blocks = 0
        self.sealed_filler_words = 0
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self.sealed_at = None
        self.reseeds = 0
        self.dropped = 0
        self._text = None

    def append_rows(self, rows: Sequence[Mapping[str, Any]]) -> int:
        """Take `turns` rows in id order; return how many entries were added.

        A run's rows are held back until its assistant row lands, so a turn
        joins the history **once the run is terminal** and never mid-reply.
        A run that never wrote an assistant row -- the superseded-merge abort
        of rules section 5 -- is flushed as it stands the moment a later run
        appears, so one missing reply cannot wedge the region forever.
        """
        added = 0
        for row in rows:
            row_id = int(row.get("id") or 0)
            if row_id <= self.last_row_id or row_id <= self.boundary_seq:
                continue
            self.last_row_id = row_id
            role = str(row.get("role") or "")
            if role not in ("user", "assistant"):
                continue
            run_id = row.get("run_id")
            run = None if run_id is None else str(run_id)
            if run != self._pending_run:
                added += self._flush_pending()
                self._pending_run = run
            entry = self._entry(row_id, run, role, row)
            if entry is None:
                continue
            self._pending.append(entry)
            if role == "assistant":
                # Terminal: the pair is complete and joins the region.
                added += self._flush_pending()
                self._pending_run = None
        return added

    def _entry(self, row_id: int, run: str | None, role: str,
               row: Mapping[str, Any]) -> HistoryTurn | None:
        text = _collapse(str(row.get("text") or ""))
        if role == "assistant":
            # `compaction.py:43-52`: the marker, never the draft. This brain
            # persists `""` for a SILENT run, so empty *is* the silence.
            body = text or SILENT_MARKER
            label = self.robot_label
        else:
            if not text:
                return None
            body = text
            label = _collapse(str(row.get("speaker") or "")) or USER_LABEL
        line = f"{label}: {_clip(body, self.turn_chars)}"
        return HistoryTurn(row_id=row_id, run_id=run, role=role, label=label, line=line)

    def _flush_pending(self) -> int:
        if not self._pending:
            return 0
        moved = len(self._pending)
        for entry in self._pending:
            self.entries.append(entry)
            self.lines_words += entry.words
        self._pending.clear()
        self._text = None
        return moved

    # -- the rendered region -----------------------------------------------
    @property
    def turns(self) -> int:
        return len(self.entries)

    @property
    def head_words(self) -> int:
        """The header and the intro, which the entries share the block with."""
        return _words(HISTORY_HEADER) + _words(HISTORY_INTRO)

    @property
    def filler_words(self) -> int:
        """What is left of the seal's padding after the appends spent it.

        Words, not tokens, and exact: the filler is `align_filler(w)`, which
        `approx_tokens` counts as `(w + ALIGN_HEAD words) / 0.75`, so a turn
        that added `k` words takes exactly `k` words out of the padding and
        the region's approximate size does not move.
        """
        if self.sealed_blocks <= 0:
            return 0
        spent = self.lines_words - self.sealed_lines_words
        return max(0, self.sealed_filler_words - spent)

    @property
    def needs_reseal(self) -> bool:
        """The padding is gone (or was never taken); reseal a block higher."""
        if not self.entries:
            return False
        if self.sealed_blocks <= 0:
            return True
        return self.filler_words <= self.headroom_words

    @property
    def tokens(self) -> int:
        """The transcript's own tokens, header and intro included, scaled by
        the ratio the last `/tokenize` seal measured. The filler is not in it:
        this is what the conversation costs, not what the region reserves."""
        if not self.entries:
            return 0
        return int(round((self.head_words + self.lines_words) / WORDS_PER_TOKEN * self.scale))

    @property
    def blocks(self) -> int:
        return self.sealed_blocks

    def lines_text(self) -> str:
        """Header, intro, one line per entry. Cached; grows by append only."""
        if not self.entries:
            return ""
        if self._text is None:
            body = "\n".join(e.line for e in self.entries)
            self._text = f"{HISTORY_HEADER}\n\n{HISTORY_INTRO}\n\n{body}"
        return self._text

    def region_text(self) -> str:
        """What goes between the aligned prelude and the tail, filler and all.

        Empty until the first exchange lands, so a brain with nothing said to
        it yet sends exactly the prefix task 12 sealed at 15,680.
        """
        lines = self.lines_text()
        if not lines:
            return ""
        words = self.filler_words
        return "\n\n" + lines + (align_filler(words) if words > 0 else "\n")

    # -- the reseal --------------------------------------------------------
    def drop_to_ceiling(self) -> int:
        """Drop whole blocks of the oldest turns; return how many lines went.

        The ceiling rule, and the only place anything leaves the region.
        `docs/rules/brain-core.md` section 11, "condensed head ... oldest
        dropped first": the drop order is carried, the condensing is not (see
        the module docstring). One whole block is freed rather than one turn,
        so this costs one re-warm every ~`max_blocks` blocks of conversation
        instead of one per turn -- and it is the only event that invalidates a
        history block that was already cached, which is why the caller
        re-warms after it.
        """
        budget = int((self.max_blocks - 1) * self.block * WORDS_PER_TOKEN) - self.head_words
        dropped = 0
        while self.entries and self.lines_words > budget:
            gone = self.entries.pop(0)
            self.lines_words -= gone.words
            dropped += 1
        if dropped:
            self.dropped += dropped
            self._text = None
        return dropped

    def seal(self, base_text: str, base_tokens: int, aligner: PrefixAligner,
             *, now: float | None = None) -> HistoryReseed | None:
        """Pad the region to the next whole block against a real token count.

        `base_text` is the aligned prefix this region sits on top of (the
        bootstrap files, the prelude and their filler) and `base_tokens` is its
        sealed size; `aligner` carries Tier A's `/tokenize` as its counter, the
        same one `Brain.prefix_token_counter` builds for the startup alignment
        and the 04:00 rebuild.

        Returns the reseed record, or `None` when there is nothing to seal.
        Never leaves the region in a half-sealed state: either the new seal is
        installed whole or the old one is kept.
        """
        if not self.entries:
            return None
        stamp = time.time() if now is None else now
        before = self.sealed_blocks
        reason = "grew"
        dropped = 0
        want = before + 1
        if want > self.max_blocks:
            dropped = self.drop_to_ceiling()
            want = self.max_blocks
            reason = "ceiling"
        elif before == 0:
            reason = "first"
        lines = self.lines_text()
        base = base_text + "\n\n" + lines
        aligned: AlignedPrefix = aligner.align(base, minimum=base_tokens + want * self.block)
        region_tokens = aligned.tokens_after - base_tokens
        blocks = max(1, region_tokens // self.block)
        approx = (self.head_words + self.lines_words + aligned.filler_words
                  + _ALIGN_HEAD_WORDS) / WORDS_PER_TOKEN
        self.scale = min(2.0, max(0.5, region_tokens / approx)) if approx > 0 else 1.0
        self.sealed_blocks = blocks
        self.sealed_filler_words = aligned.filler_words
        self.sealed_lines_words = self.lines_words
        self.sealed_tokens = region_tokens
        self.sealed_at = stamp
        self.reseeds += 1
        return HistoryReseed(
            session_id=self.session_id, reason=reason, turns=len(self.entries),
            dropped=dropped, blocks_before=before, blocks_after=blocks,
            prefix_tokens_before=base_tokens + before * self.block,
            prefix_tokens_after=aligned.tokens_after,
            filler_words=aligned.filler_words, scale=round(self.scale, 4), at=stamp,
        )

    def health(self) -> dict[str, Any]:
        """`/health.history`. One session's region, in the words the brief asks
        for: session, turns, tokens, blocks, sealed_at, reseeds."""
        return {
            "session": self.session_id,
            "turns": self.turns,
            "tokens": self.tokens,
            "blocks": self.blocks,
            "sealed_at": self.sealed_at,
            "reseeds": self.reseeds,
            "dropped": self.dropped,
            "filler_words": self.filler_words,
            "max_blocks": self.max_blocks,
            "boundary_seq": self.boundary_seq,
            "scale": round(self.scale, 4),
            "pending": len(self._pending),
        }


class HistorySource:
    """The `turns` rows and the day boundary the region is built from.

    The second thing in the context package that touches the store, and it is
    read-only for the same reasons `LiveBlockSource` is: the store is a local
    SQLite file, the reads are one keyed `get` and one indexed `query` over
    `turns_session_seq`, and a store error is swallowed -- a turn is never lost
    to a history read. What degrades is the robot's memory of the last ten
    minutes, which is honest and visible on `/health`.
    """

    def __init__(self, store: Any, *, logger: logging.Logger | None = None,
                 limit: int = 400) -> None:
        self.store = store
        self.log = logger or _LOG
        self.limit = max(1, int(limit))

    def boundary_seq(self) -> int:
        """`state.day_boundary.boundary_seq`, or 0 before the first boundary.

        `Store.day_boundary`: "The boundary key is the highest turn id at the
        moment of the boundary, not a timestamp ... so history queries scope
        with ``id > boundary_seq``."
        """
        try:
            row = self.store.get("state", "day_boundary")
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: state.day_boundary unreadable", exc_info=True)
            return 0
        record = (row or {}).get("json") if row else None
        if not isinstance(record, Mapping):
            return 0
        try:
            return int(record.get("boundary_seq") or 0)
        except (TypeError, ValueError):
            return 0

    def refresh(self, history: SessionHistory) -> int:
        """Bring `history` up to date. Returns the entries it gained.

        Idempotent within a turn: the engine calls `build()` once per streaming
        path and again for every tool iteration, and each of those reads the
        same rows -- the current run's user row is held pending, and its
        assistant row is not written until `_finalize`. So the continuation and
        the tool loop see the same history the first request did, which is what
        `continue_final_message` requires: burst k+1 must be burst k's prompt
        plus its tokens, and a prefix that moved underneath it would be a cache
        miss and a different conversation.
        """
        boundary = self.boundary_seq()
        if boundary != history.boundary_seq:
            history.reset(boundary)
        try:
            rows = self.store.query(
                "turns",
                where={"session_id": history.session_id, "id": {">": history.last_row_id}},
                order="id asc", limit=self.limit,
            )
        except Exception:  # noqa: BLE001
            self.log.debug("history: turns unreadable for %s", history.session_id,
                           exc_info=True)
            return 0
        return history.append_rows(rows)

