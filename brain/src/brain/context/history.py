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
is the decision that supersedes it. Every turn stays in `turns` whatever this
block drops: compaction "shapes what RIDES A PROMPT, never what is remembered".

**Summarisation, and the one place it is now in scope.** The RRRobot rule is
"deterministic squeeze only (clip + drop-oldest): no model calls in the turn
path", and that is still the whole of the `spend_down` layout. Task 14 Part E
then measured what drop-oldest costs *this* design: a drop shifts every byte
above it, so the region already cached is invalidated and the next turn paid
**8.2 s** (Part E.6). Under `per_turn` the drop is therefore replaced by one
Tier A call at priority 1, in the background, whose output becomes the
region's first block -- and the rule survives where it matters, because that
call is **not in the turn path**: no turn waits for it, a turn that arrives
while it is running is served the full verbatim region, and a call that fails
leaves the region exactly as it was.

Two layouts, one region
-----------------------

`BRAIN_HISTORY_LAYOUT` picks between them; see `LAYOUT_SPEND_DOWN` and
`LAYOUT_PER_TURN` below for what each one costs and why the second exists.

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
import math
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

#: `BRAIN_HISTORY_LAYOUT`. Two shapes for the same region; task 14 Part E.2.
#:
#: * **`spend_down`** -- task 13 Part E's shape, and what Part E measured. The
#:   region is padded once and every appended turn spends the padding down, so
#:   the block the transcript is growing into (and every filler byte behind it)
#:   differs from anything the engine has cached and is re-read on **every**
#:   turn. Part E's finding: that re-read is **+914 ms** of first-token time at
#:   *any* ceiling, two included, and a cached block of history costs only
#:   15-50 ms. The ceiling is therefore a weak lever on the thing that hurts.
#: * **`per_turn`** -- task 14 Part E.2. After **every terminal turn** the
#:   region is padded to the next block boundary, so the open block is empty
#:   when the next request is built. The padding is *interleaved* rather than
#:   trailing -- each turn's lines are followed by the filler that closes their
#:   own block::
#:
#:       [ ## Conversation so far .. turn 1 | filler ]   block 1
#:       [ turn 2                           | filler ]   block 2
#:       [ turn 3                           | filler ]   block 3
#:
#:   which makes the seal **append-only**: a seal adds the newest lines and
#:   their padding and rewrites nothing, so every block below the newest is
#:   byte-identical to what the engine already holds. Two consequences, and
#:   they are the whole point. A request built between two seals is the *exact*
#:   text the last seal produced, so the region is a complete cache hit and a
#:   turn's uncached tokens go back to the tail alone. And the re-warm that
#:   follows a seal re-prefills **one** block, not the region, so it can run in
#:   the background between two turns.
#:
#:   One seal is one turn is one block, so `max_blocks` becomes a count of
#:   *turns* rather than of lines, and the verbatim memory is shorter for the
#:   same prompt. Two rules come with it: the new block is warmed immediately
#:   in the background (the reseal throttle does not apply to a per-turn seal),
#:   and **nothing is ever dropped mid-session** -- at the ceiling the sealed
#:   blocks are replaced by ONE summary block written by Tier A in the
#:   background, because Part E.6 measured a drop-oldest costing the next turn
#:   **8.2 s** (the drop shifts every byte above it, so the whole region is
#:   re-prefilled) and a shorter verbatim memory is the better trade.
LAYOUT_SPEND_DOWN = "spend_down"
LAYOUT_PER_TURN = "per_turn"
HISTORY_LAYOUTS = (LAYOUT_SPEND_DOWN, LAYOUT_PER_TURN)

#: The compiled-in layout. `BRAIN_HISTORY_LAYOUT` is the knob.
#:
#: **`per_turn` since task 14 Part E.2** (`docs/results/14-mind-slice-1.md`
#: Part E.2, 2026-09-06 22:26-22:33Z). Twelve turns twice on fresh probe
#: sessions at a ceiling of eight, against Part E's own arms on the same ten
#: inputs: a turn's *uncached* tokens are **201-227** at every block count --
#: the no-history baseline is 222 -- where `spend_down` paid 1,949 at two
#: blocks and 3,674 at eight, and request-1 TTFT at eight blocks held is
#: **971 ms** against `spend_down`'s 2,331 at eight and 1,127 at *two*. The
#: whole of Part E's "+914 ms at any ceiling" is the open block, and closing
#: it after every turn is what removes it.
DEFAULT_LAYOUT = LAYOUT_PER_TURN

#: The summary block's own marker line. It opens the region, above the turns
#: that are still verbatim, so the model can tell a condensation from a
#: transcript -- the same reason `HISTORY_INTRO` exists.
SUMMARY_MARKER = "### Earlier in this session, summarised"

#: One sentence under the marker, for the same reason.
SUMMARY_NOTE = (
    "The turns before this point are no longer replayed one by one; this is a "
    "condensation of them. Every one of them is still in the robot's store."
)

#: The summary call's own system message. The smallest faithful thing: the
#: region's text in, a bounded summary out, no persona and no tools.
SUMMARY_SYSTEM = (
    "You condense the transcript of a conversation with a robot. Reply with "
    "the summary and nothing else: no preamble, no heading, no apology."
)

#: The instruction the region's text is handed under.
SUMMARY_INSTRUCTION = (
    "Summarise the conversation below in at most {sentences} short lines, "
    "oldest first. Keep names, numbers, preferences, commitments and anything "
    "the person asked to have remembered. Add nothing that is not in it."
)

#: How many lines the summary may run to, and the token bound on the reply.
#: `BRAIN_HISTORY_SUMMARY_MAX_TOKENS` is the second one's knob: it has to fit
#: inside one block (1,568 tokens on gx10-1) with room for the turns that
#: arrive while the call is in flight, or the summary would not shrink the
#: region it replaces.
DEFAULT_SUMMARY_LINES = 12
DEFAULT_SUMMARY_MAX_TOKENS = 384

#: `BRAIN_HISTORY_SUMMARY_DEADLINE_S`. The call is a background Tier A
#: completion at priority 1 -- behind every spoken turn -- so the deadline is
#: generous; what it bounds is a summary that never comes back, not a turn.
DEFAULT_SUMMARY_DEADLINE_S = 30.0

#: The bound on what is sent to be summarised. The region is already bounded by
#: `max_blocks`, so this only catches a pathological one.
SUMMARY_INPUT_CHARS = 60_000

#: The bound on the summary that comes back, in chars, before it is installed.
SUMMARY_OUTPUT_CHARS = 4_000

#: The ceiling. Under `per_turn` (the default) it is a count of **turns**,
#: because one terminal turn is one seal is one block; under `spend_down` it is
#: a count of blocks of transcript. 8 x 1,568 = 12,544 tokens of region, which
#: with the 15,680-token prefix and the 500-token tail is a ~28,700-token
#: prompt against Tier A's `max_model_len` of 65,536
#: (`docs/results/11-addendum.md:46`). `BRAIN_HISTORY_MAX_BLOCKS`.
#:
#: **Eight, and the reason is that the ceiling stopped being the latency
#: knob.** Task 14 Part E measured `spend_down` at two, four, six and eight
#: blocks and set four, because first-token time grew 1,127 -> 2,331 ms across
#: that range. Part E.2 then measured `per_turn` on the same ten inputs: 217 ms
#: with no region, 831 ms at four blocks and **972 ms at eight** (two runs,
#: agreeing within 15 ms at every point), with uncached tokens flat at ~217.
#: The marginal cost of a held block is **45 ms** over blocks two to eight --
#: Part E's own 15-50 ms -- so eight blocks costs 141 ms more than four and
#: buys twice the verbatim memory. Eight is also where the summary trade is
#: sized: at the ceiling the sealed blocks become one summary block, and eight
#: turns is the smallest window that is worth summarising rather than simply
#: forgetting.
DEFAULT_MAX_BLOCKS = 8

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


def summary_messages(region_text: str, *, lines: int = DEFAULT_SUMMARY_LINES,
                     chars: int = SUMMARY_INPUT_CHARS) -> list[dict[str, str]]:
    """The whole summary prompt: the region's text in, a bounded summary out.

    Deliberately the smallest faithful thing. No persona, no tools, no room
    model, no recall -- this is not a turn, it is a condensation of text the
    brain already holds, and anything else in the prompt is a way for the
    summary to acquire something the conversation never said.
    """
    body = (region_text or "")[:chars]
    return [
        {"role": "system", "content": SUMMARY_SYSTEM},
        {"role": "user",
         "content": SUMMARY_INSTRUCTION.format(sentences=lines) + "\n\n" + body},
    ]


def summary_body(text: str, *, limit: int = SUMMARY_OUTPUT_CHARS) -> str:
    """What the model sent back, made safe to put in the system message.

    `_collapse` per line -- the same anti-injection guard a replayed turn gets,
    and with more reason: this text is model output about a conversation and it
    lands *above* every verbatim turn. Blank lines go, the whole thing is
    clipped, and a reply that is nothing but markup collapses to nothing, which
    the caller reads as a failed summary.
    """
    kept = [_collapse(line) for line in (text or "").splitlines()]
    return _clip("\n".join(line for line in kept if line), limit)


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
    #: Task 14 Part E.2: which layout sealed this. On the `ledger` row so a
    #: region's history can be read back without the env file of the day.
    layout: str = LAYOUT_SPEND_DOWN

    def as_dict(self) -> dict[str, Any]:
        record = dataclasses.asdict(self)
        record["event"] = "history_reseed"
        return record


@dataclasses.dataclass(frozen=True)
class HistorySummary:
    """One summary call. The `ledger` row and `/health.history_summary`."""

    session_id: str
    turns: int
    blocks_before: int
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None
    chars: int
    ms: int
    ok: bool
    error: str | None
    at: float

    def as_dict(self) -> dict[str, Any]:
        record = dataclasses.asdict(self)
        record["event"] = "history_summary"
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
                 headroom_tokens: int = RESEAL_HEADROOM_TOKENS,
                 layout: str = DEFAULT_LAYOUT) -> None:
        self.session_id = session_id
        #: `spend_down` or `per_turn`; anything else is the default. See the
        #: `LAYOUT_*` constants above for what each one costs.
        self.layout = layout if layout in HISTORY_LAYOUTS else DEFAULT_LAYOUT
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
        #: Task 14 Part E.2, `per_turn` only: the summary block that replaced
        #: the sealed blocks at the ceiling, its words (counted inside
        #: `lines_words`, so the filler bookkeeping needs no second case), and
        #: the call's own state. `summary_in_flight` is what stops a second
        #: call being fired every turn while the first is still running.
        self.summary = ""
        self.summary_words = 0
        self.summary_at: float | None = None
        self.summaries = 0
        self.summarised = 0
        self.summary_in_flight = False
        self.summary_failures = 0
        #: What the next seal should ask for, set by `install_summary`: "the
        #: count restarts at 1 + the turns since" the summary was requested.
        self._restart_want: int | None = None
        #: `per_turn` only, and the whole mechanic of it: the region exactly as
        #: the last seal left it -- header, intro, every sealed line and the
        #: filler blocks between them -- ending on a block boundary. It is
        #: **only ever appended to**, which is why a per-turn seal invalidates
        #: one block and not the whole region: a seal adds the newest lines and
        #: the padding that closes their block, and every byte before that is
        #: the byte the engine already has. (Contrast `spend_down`, which
        #: re-renders the region from its lines and one trailing filler, so a
        #: seal moves every byte after the transcript's end.)
        self._sealed_text = ""
        #: How many entries `_sealed_text` already contains.
        self.sealed_entries = 0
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
        self.summary = ""
        self.summary_words = 0
        self.summary_at = None
        self.summaries = 0
        self.summarised = 0
        self.summary_in_flight = False
        self.summary_failures = 0
        self._restart_want = None
        self._sealed_text = ""
        self.sealed_entries = 0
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
    def estimated_blocks(self) -> int:
        """How many blocks the text alone would need, before any padding.

        Approximate on purpose -- it is the cheap word count rebased by the
        last `/tokenize` seal, not a token count -- and it is used for one
        thing: deciding whether a seal has to honour the ceiling *before* it
        asks the aligner for a boundary. Task 14 Part E.4.1: `seal` computed
        `want = sealed_blocks + 1`, which on the FIRST seal of a process is 1
        however long the transcript is, so every arm of Part E (and the robot
        at every restart) sealed at nine blocks against a ceiling of four and
        served that until the next reseal caught it.
        """
        if not self.entries:
            return 0
        approx = (self.head_words + self.lines_words) / WORDS_PER_TOKEN * self.scale
        return max(1, math.ceil(approx / self.block))

    @property
    def at_ceiling(self) -> bool:
        return self.sealed_blocks >= self.max_blocks

    @property
    def needs_reseal(self) -> bool:
        """Time to re-pad. What "time" means is the layout's whole difference.

        `spend_down`: when the padding is gone (or was never taken), which is
        every few turns. `per_turn`: the moment ANY line has been appended
        since the seal, so the open block is empty again before the next
        request is built -- except at the ceiling, where the region is left as
        it stands (spending its padding down, the old behaviour) until the
        summary that replaces it comes back. Resealing at the ceiling would
        rewrite the bytes after the transcript's end on every turn for nothing.
        """
        if not self.entries:
            return False
        if self.sealed_blocks <= 0:
            return True
        if self.layout == LAYOUT_PER_TURN:
            unsealed = self.lines_words - self.sealed_lines_words
            if self.at_ceiling:
                # Waiting for the summary. Let the appended lines gather in one
                # open block rather than re-padding above the ceiling every
                # turn; they are appended AFTER the last filler, so they cost
                # their own tokens and invalidate nothing already cached. The
                # safety valve is a whole block of them, which only happens if
                # the summary keeps failing.
                return unsealed > int(self.block * WORDS_PER_TOKEN)
            return unsealed != 0
        return self.filler_words <= self.headroom_words

    @property
    def needs_summary(self) -> bool:
        """`per_turn` at its ceiling, with no summary call already in flight.

        The replacement for drop-oldest, and the reason `per_turn` has no
        drop-oldest: Part E.6 measured the turn after a drop paying 8.2 s,
        because dropping the oldest block shifts every byte above it and the
        whole region is re-prefilled.
        """
        return (self.layout == LAYOUT_PER_TURN and bool(self.entries)
                and not self.summary_in_flight and self.at_ceiling)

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
        """Header, intro, the summary block if there is one, then one line per
        entry. Cached; grows by append only between summaries."""
        if not self.entries:
            return ""
        if self._text is None:
            parts = [HISTORY_HEADER, "", HISTORY_INTRO]
            if self.summary:
                parts += ["", SUMMARY_MARKER, "", SUMMARY_NOTE, "", self.summary]
            parts += [""] + [e.line for e in self.entries]
            self._text = "\n".join(parts)
        return self._text

    def unsealed_text(self) -> str:
        """The lines appended since the last seal. Empty on a `per_turn` region
        that has just been sealed, which is the state every request sees."""
        if self.sealed_entries >= len(self.entries):
            return ""
        return "\n".join(e.line for e in self.entries[self.sealed_entries:])

    def per_turn_body(self) -> str:
        """`per_turn`'s region: the frozen text, plus anything appended since.

        This is both what the prompt carries and what the next seal pads, so
        the seal can only ever append -- and the bytes a request sends are the
        bytes the last seal (and its warm) put in front of the engine.
        """
        if not self._sealed_text:
            return self.lines_text()
        new = self.unsealed_text()
        return self._sealed_text if not new else self._sealed_text + "\n" + new + "\n"

    def region_text(self) -> str:
        """What goes between the aligned prelude and the tail, filler and all.

        Empty until the first exchange lands, so a brain with nothing said to
        it yet sends exactly the prefix task 12 sealed at 15,680.
        """
        if not self.entries:
            return ""
        if self.layout == LAYOUT_PER_TURN:
            body = self.per_turn_body()
            return "\n\n" + (body if body.endswith("\n") else body + "\n")
        lines = self.lines_text()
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
        budget = (int((self.max_blocks - 1) * self.block * WORDS_PER_TOKEN)
                  - self.head_words - self.summary_words)
        dropped = 0
        while self.entries and self.lines_words > budget:
            gone = self.entries.pop(0)
            self.lines_words -= gone.words
            dropped += 1
        if dropped:
            self.dropped += dropped
            self._sealed_text = ""
            self.sealed_entries = 0
            self._text = None
        return dropped

    # -- the summary that replaces the sealed blocks (task 14 Part E.2) ----
    def begin_summary(self) -> tuple[str, int, int]:
        """Claim the summary call. Returns (text to summarise, up to, turns).

        The region is left exactly as it is: it keeps serving every turn,
        verbatim, until `install_summary` lands. There is no window in which
        the robot has no history -- which is the difference between this and
        drop-oldest, where the turns are gone the moment the reseal runs.

        `up to` is the highest `turns.id` the summary covers. Turns that arrive
        while the call is in flight are past it and stay verbatim, which is
        what "the count restarts at 1 + the turns since" means.
        """
        self.summary_in_flight = True
        return self.lines_text(), self.entries[-1].row_id, len(self.entries)

    def install_summary(self, text: str, upto_row_id: int,
                        *, now: float | None = None) -> int:
        """Replace every entry up to `upto_row_id` with one summary block.

        Returns how many entries were folded in. **Nothing is deleted**: those
        turns are `turns` rows and stay there, exactly as the ceiling rule's
        drop-oldest leaves them (`docs/rules/brain-core.md` section 11, "Every
        turn stays in `turns` whatever the region drops").

        The seal is cleared, so the caller re-seals immediately: the region's
        first bytes have changed, so nothing of it is cached any more and the
        next request would otherwise be served off an unsealed region.
        """
        body = summary_body(text)
        if not body:
            return 0
        stamp = time.time() if now is None else now
        folded = 0
        while self.entries and self.entries[0].row_id <= upto_row_id:
            gone = self.entries.pop(0)
            self.lines_words -= gone.words
            folded += 1
        words = _words(SUMMARY_MARKER) + _words(SUMMARY_NOTE) + _words(body)
        self.lines_words += words - self.summary_words
        self.summary = body
        self.summary_words = words
        self.summary_at = stamp
        self.summaries += 1
        self.summarised += folded
        self.summary_in_flight = False
        # The count restarts at one -- the summary block -- plus whatever
        # arrived while the call was in flight.
        self._restart_want = 1 + len(self.entries)
        # The region's first bytes have changed, so none of it is cached any
        # more and none of it may be treated as frozen: the next seal renders
        # it whole (summary block first, then the turns since) and re-warms it.
        self._sealed_text = ""
        self.sealed_entries = 0
        self.sealed_blocks = 0
        self.sealed_filler_words = 0
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self._text = None
        return folded

    def fail_summary(self) -> None:
        """The call did not come back. Keep the region and try again.

        "What if the summary call fails: keep the region at the ceiling and
        retry at the next seal, never block a turn." The region is untouched,
        so the robot still remembers everything it did a second ago; the next
        terminal turn sees `needs_summary` again and the call is re-made.
        """
        self.summary_in_flight = False
        self.summary_failures += 1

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
        if self._restart_want is not None:
            # Straight after `install_summary`: one block for the summary plus
            # the turns that arrived while it was being written.
            want = max(1, self._restart_want)
            self._restart_want = None
            reason = "summary"
        elif before == 0:
            reason = "first"
            # **The first seal of a process honours the ceiling.** Task 14
            # Part E.4.1: `want` was 1 on a first seal however long the
            # transcript was, so a restart re-read a 400-turn region and
            # sealed it at nine blocks against a ceiling of four, serving that
            # until the next reseal caught it ~31 s later (E.8). The estimate
            # is the cheap word count; it only has to be right about whether
            # the ceiling is in play.
            want = max(want, self.estimated_blocks)
        if want > self.max_blocks:
            want = self.max_blocks
            reason = "ceiling"
            if self.layout != LAYOUT_PER_TURN:
                dropped = self.drop_to_ceiling()
            # `per_turn` never drops: `needs_summary` is true from here and the
            # process replaces the sealed blocks with one summary block
            # instead. Until it lands the region is served as it stands.
        per_turn = self.layout == LAYOUT_PER_TURN
        lines = self.per_turn_body() if per_turn else self.lines_text()
        base = base_text + "\n\n" + lines
        aligned: AlignedPrefix = aligner.align(base, minimum=base_tokens + want * self.block)
        region_tokens = aligned.tokens_after - base_tokens
        blocks = max(1, region_tokens // self.block)
        if blocks > self.max_blocks and not per_turn:
            # The estimate above is a word count rebased at the last seal, so
            # on a FIRST seal (scale 1.0) it can be a block light: `reachy`'s
            # 400-turn region estimated 8 and measured 9 against a ceiling of 8
            # (2026-09-06 22:25Z). `blocks` is read back from the alignment
            # rather than clamped, so the only honest correction is to drop and
            # align again -- one extra `/tokenize` pass on a path that runs
            # once per process, against the 31 s window of a region twice its
            # ceiling that Part E.8 measured. `per_turn` never drops: its
            # over-ceiling seal is what asks for the summary.
            dropped += self.drop_to_ceiling()
            reason = "ceiling"
            lines = self.lines_text()
            aligned = aligner.align(base_text + "\n\n" + lines,
                                    minimum=base_tokens + self.max_blocks * self.block)
            region_tokens = aligned.tokens_after - base_tokens
            blocks = max(1, region_tokens // self.block)
        if per_turn:
            # `align` returns `prefix + align_filler(words)`, so the sealed
            # region is the aligned text with the base cut off the front and
            # nothing of it rewritten. Everything below the newest block stays
            # byte-identical, which is what the next request's `cached_tokens`
            # and the re-warm's one-block cost both come from.
            self._sealed_text = aligned.text[len(base_text) + 2:]
            self.sealed_entries = len(self.entries)
            approx = _words(self._sealed_text) / WORDS_PER_TOKEN
        else:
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
            layout=self.layout,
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
            "layout": self.layout,
            "sealed_entries": self.sealed_entries,
            "summaries": self.summaries,
            "summarised": self.summarised,
            "summary_chars": len(self.summary),
            # The first line of what the model wrote into the system prompt.
            # A model-written block in the stable prefix has to be readable
            # from outside the process, and the ledger row carries only its
            # size; this is the smallest thing that makes it auditable.
            "summary_head": self.summary[:200],
            "summary_at": self.summary_at,
            "summary_in_flight": self.summary_in_flight,
            "summary_failures": self.summary_failures,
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

