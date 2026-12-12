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
import datetime
import json
import logging
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from mind.common import HIS_NAME, WEB_SOURCE, typed_head
from mind.robot_name import CANONICAL_NAME as _ROBOT_NAME
from mind.robot_name import NAMES as _ROBOT_NAMES
from mind.words import HeadLabels

from ..row_keys import (
    HIS_TURN_SOURCES,
    SWALLOWED_SITE_HISTORY_BOUNDARY,
    TOOL_LOOP_CALLS,
    TOOL_LOOP_EVENT,
    TOOL_LOOP_EVENT_KEY,
    TOOL_LOOP_RUN_ID,
    TOOL_LOOP_SOURCE,
    is_superseded,
)
from .align import ALIGN_HEAD, AlignedPrefix, PrefixAligner, align_filler
from .blocks import WORDS_PER_TOKEN
from .canned import is_canned
from .emotion_tags import spoken_len, strip_tags, strip_unknown_brackets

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

#: BRIEF 383: the key `HistorySource.refresh` puts the RESOLVED speaker name
#: under, on its own copy of a `turns` row. Not a `turns` column: the column
#: `speaker` keeps the raw diarizer tag by contract (`schema.sql`), and the
#: name is resolved at render time, as `label_for` does for the live line.
SPEAKER_LABEL_KEY = "speaker_label"

#: TASK 137 E2. A `turns` row with `role='user'` and `source='social'` is the
#: ROBOT'S OWN IMPULSE, not a person's turn: the proactive submitter writes one
#: where a person's turn would go, because the user/assistant pairing is what every
#: reader of this file is built on and `role` cannot change without breaking it.
#:
#: **THIS IS THE ONE PLACE A WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH.**
#: Without the branch below, `label` falls through to the speaker or `USER_LABEL`
#: and the model reads the robot's own stage direction as something Ryan said --
#: and then answers it as if he had. It is the `_who` family of fault the repo has
#: paid for twice (a row's meaning read off the wrong column), with the worst
#: possible blast radius, which is why its test seeds the row through the engine's
#: own writer rather than by hand.
SOCIAL_SOURCE = "social"

#: TASK 163. **EVERY `turns.source` THE ROBOT WRITES, AND WHAT THIS RENDERER
#: PUTS IN PLACE OF ITS TEXT.** `None` means "keep the row's own text" and only
#: the LABEL changes.
#:
#: WHY A TABLE AND NOT A SECOND `elif`: `:1312` tested `== SOCIAL_SOURCE`, so
#: the robot's other three paths fell through to the `else` and were rendered
#: under RYAN'S LABEL -- the exact fault task 137 E2 wrote its warning in
#: capitals about, surviving in this file for the three paths it did not name.
#: A table makes the renderer TOTAL over the robot's sources, and
#: `test_turn_source.py` asserts these keys equal `turn.states`'
#: `ROBOT_TURN_SOURCES.values()`, so a fifth source added there reds HERE
#: instead of silently falling through again.
#:
#: WHY THE DUPLICATE SPELLINGS STAY: `turn/engine.py:96` imports this module, so
#: importing `turn.states` back would be a cycle -- the same arrangement
#: `social/rows.py` has, and the equality test is what keeps them from drifting.
#: **`SOCIAL_SOURCE` above was held equal by NOTHING until task 163** (the
#: existing test covers `states`, `social/rows`, `submit` and `deliver`, and not
#: this file, which is one of the two render sites the mechanism exists for).
#:
#: `presence` KEEPS ITS TEXT. `wake.text` is a short description of what the
#: robot noticed ("Ryan just arrived"), not a 200-character directive, and it is
#: worth keeping in the history; only the attribution was wrong. The other two
#: carry our own instruction text and take a marker, as `social` does.
ROBOT_ROW_MARKERS: dict[str, str | None] = {
    "social": "[spoke first, unprompted]",
    "presence": None,
    "iv_proposal": "[noticed something and formed an impulse]",
    "iv_proposal_deliver": "[had an impulse waiting and voiced it]",
    #: BRIEF 429: the inner life's pass on `reachy-iv`. Its text is the pass's
    #: directive, which rendered as a `user:` line until the row had a source.
    "inner_life": "[thought to itself]",
    #: BRIEF 535: a timer he set, firing. Its text is the firing's directive.
    "timer": "[a timer he set went off]",
}
#: THE MARKER IS SHORT ON PURPOSE. The submitter's directive is about 200
#: characters and would sit in the history of every remark for the rest of the
#: session at `HISTORY_TURN_CHARS` each; what a later turn needs to know is only
#: THAT the robot spoke unprompted. The inner voice's `DELIVER_TEXT` is the same
#: shape of fixed marker for the same reason.
SOCIAL_MARKER = "[spoke first, unprompted]"

#: BRIEF 383: WHAT A `presence` ROW IS, RENDERED AS WHAT IT IS. Task 163 moved
#: it from Ryan's label to the robot's, which made a wake's text ("Ryan just
#: arrived") read as something the ROBOT SAID -- and on 2026-11-07 gx10-2's read
#: of the 04:19Z exchange counted every "Ryan" the model read in its history as
#: a third-person note like that one. It is neither his speech nor the robot's:
#: it is a note the robot made to itself about the room. So it carries NO
#: speaker label at all, and says in the robot's own voice that it is a note.
#: The row's own text is kept (task 163's reason stands).
#:
#: BRIEF 398 (1) goes one step further: the note is not in the history at all
#: (`SessionHistory._entry`), and 383's "(my own note, not speech: ...)"
#: wrapper went with it.
PRESENCE_SOURCE = "presence"

#: BRIEF 509: WHAT THE MICROPHONE OVERHEARD IS NOT HIS WORDS. A `turns` row
#: with `source='overheard'` is room speech the addressing classifier did not
#: admit as a turn (`RunEngine.overheard`): it carries the diarizer's tag and,
#: since 394, his binding -- and until 509 `_entry` rendered it under the
#: binder's NAME like any turn of his, so on 2026-11-16 the reply to his
#: "Yeah." (r0e255b8bf936) answered four "Fix You" lyric lines (28141-28144)
#: as if he had said them. Step 0: 130 of his last 200 replies carried such a
#: line under "Ryan". The row is not rewritten: the render reads its
#: `source`, and the line is labelled as what it was, which the robot may
#: think about and does not answer as his.
OVERHEARD_SOURCE = "overheard"
HEARD_LABEL = "heard in the room"
#: An overheard line while a track plays (the writer's record, below) that no
#: speaker was identified for is the music, not a person.
MUSIC_LABEL = "the music"
#: The key `HistorySource.labelled` puts the track under, on its own copy of
#: an overheard row the writer recorded as heard during it
#: (`RunEngine._record_heard_during_track`). Not a `turns` column.
HEARD_DURING_KEY = "heard_during_track"
#: That record: one `gateway` ledger row per overheard line written while
#: `mind.music.playing` named a track, keyed by the row's session and
#: `turn_seq` and written BEFORE the row, so no refresh can see the row
#: without it.
HEARD_DURING_EVENT = "overheard.during_track"


#: BRIEF 792: THE LABELS THIS WRITER PUTS AT A LINE'S HEAD, which the model
#: reads in every prompt and so may open a reply with (turn 52192 opened
#: `[spoke first, unprompted]`). `mind.words.words_for_him` drops them at a
#: REPLY's head on every path (the voice, the presynth, the `turns` row the
#: console's transcript draws); this is the one owner of the set. The
#: bracketed notes: every robot path's marker and the silence marker.
HEAD_MARKERS: frozenset[str] = frozenset(
    {m for m in ROBOT_ROW_MARKERS.values() if m} | {SOCIAL_MARKER, SILENT_MARKER})
#: The room's labels, written `heard in the room: ...` and `the music
#: ("Fix You"): ...` (the music's may carry its track's title).
ROOM_LABELS: frozenset[str] = frozenset({HEARD_LABEL, MUSIC_LABEL})
TITLED_LABELS: frozenset[str] = frozenset({MUSIC_LABEL})
#: How many speaker names one session's set keeps (a guard, not a policy).
NAMES_IN_USE_MAX = 32


class NamesInUse:
    """BRIEF 792: per session, the speaker labels its history is using: the
    robot's own (`SessionHistory.robot_label`) and every name a line was
    written under (`SessionHistory._entry`, `HistorySource.tail`). Lowercased,
    whitespace folded. Process-wide and bounded; never raises."""

    def __init__(self) -> None:
        self._by: dict[str, set[str]] = {}

    def note(self, session_id: str | None, label: str | None) -> None:
        name = " ".join(str(label or "").split()).lower()
        if not session_id or not name or len(name) > 60:
            return
        names = self._by.setdefault(str(session_id), set())
        if name in names or len(names) >= NAMES_IN_USE_MAX:
            return
        names.add(name)

    def of(self, session_id: str | None) -> frozenset[str]:
        return frozenset(self._by.get(str(session_id or ""), ()))

    def clear(self) -> None:
        self._by.clear()


NAMES_IN_USE = NamesInUse()


def head_labels(session_id: str | None = None, *,
                robot_label: str | None = None) -> HeadLabels:
    """BRIEF 792: the labels a reply of `session_id` may not open with: the
    history's markers, the room's labels, the robot's own name (the default,
    and `robot_label` when given) and the names this session's history is
    using. Never raises."""
    robot = {" ".join(str(r).split()).lower()
             for r in (DEFAULT_ROBOT_LABEL, robot_label, *_ROBOT_NAMES) if r}
    return HeadLabels(
        markers=frozenset(" ".join(m.split()).lower() for m in HEAD_MARKERS),
        names=frozenset(ROOM_LABELS) | robot | NAMES_IN_USE.of(session_id),
        titled=TITLED_LABELS)



def overheard_line_words(row: Mapping[str, Any]) -> int:
    """BRIEF 531: about the words one overheard row adds to the region (its
    label, its text and a stamp), counted without a render. What
    `Brain._on_turn_row` sums to seal the region once a block of overheard
    lines is open; a seal per line would add a padded block per line."""
    return _words(f"{HEARD_LABEL}: {_collapse(str(row.get('text') or ''))}") + 1


#: `compaction.py:_who` returns the robot's own name for an assistant row.
#: A knob (`BRAIN_HISTORY_ROBOT_LABEL`) because this brain's persona files are
#: placeholders and the name is not in them yet. BRIEF 971: the robot's name
#: (`mind.robot_name`), lower case as the label always was.
DEFAULT_ROBOT_LABEL = _ROBOT_NAME.lower()


#: BRIEF 533: A RECALLED LINE SAYS WHAT IT WAS. Until 533 recall labelled a
#: `turns` hit `speaker or role` -- `speaker_1`, `user`, `assistant` -- so a
#: reply spoken in full, one his barge cut off, a line only overheard and his
#: own turn all came back the same shape (step 0, his last 200 voice turns:
#: 1,383 hits, 1,057 of his turns under a diarizer tag or `user` and never his
#: name, 238 robot replies under `assistant` of which 75 were cut, cancelled,
#: silent or unrecorded, 19 overheard lines under a speaker's tag, 68 of the
#: robot's own memory notes under `ledger/memory`). The robot said so itself
#: on 2026-11-17 16:56:53Z ("Every line comes back the same shape").
#:
#: `row_label` is THE ONE LABELLING of a `turns` row: `SessionHistory._entry`
#: and `context.recall` both call it, so a row reads as the same speaker in
#: the history and in a recalled line, and there is no second speller to
#: drift. What became of a reply's audio (`said_aloud`) is added by recall
#: only: the history line is fixed when the row joins the region, before the
#: gateway's `audio.end` writes `turns.speech_outcome` (`mind_loop/
#: speech_outcome.py`: a reply reads `silent` or nothing at its terminal and
#: `spoken` some seconds later), so the history would bake a wrong word into
#: its cached bytes, where recall reads the row as it stands. No row is
#: rewritten: the label is made at render from what the row already says.
SAID_ALOUD = "said aloud"
SAID_CUT = "cut off before its end"
SAID_NOT = "never said aloud"
#: A row older than the column's writer (or one whose mark never arrived):
#: the row does not say, and the line says that plainly rather than guess.
SAID_UNKNOWN = "not recorded whether it was said aloud"
#: `turns.speech_outcome` -> the words. `silent` and `cancelled` are both a
#: reply nobody heard (`speech_outcome.classify`).
SAID_BY_OUTCOME: dict[str, str] = {
    "spoken": SAID_ALOUD,
    "cut": SAID_CUT,
    "cancelled": SAID_NOT,
    "silent": SAID_NOT,
}
#: The robot's own note, which was never speech: a `presence` row (the
#: history leaves it out, 398) and, in recall, the memory family's own ledger
#: rows (a moment marked, a curiosity, a fact filed).
OWN_NOTE = "own note, not speech"


@dataclasses.dataclass(frozen=True)
class RowLabel:
    """BRIEF 533: who a `turns` row's line is under, and what stands for it.

    `label` is the line's head (`Reachy`, `Ryan`, `heard in the room`, `the
    music ("Fix You")`, `speaker_2`). `marker` is the short robot-path marker
    the history prints IN PLACE of a directive's text (`ROBOT_ROW_MARKERS`),
    or None when the row's own words are the line. `kind` names the case for
    a reader that counts: `reply`, `robot_path`, `note`, `overheard`, `his`.
    """

    label: str
    marker: str | None
    kind: str


def row_label(row: Mapping[str, Any], *, robot_label: str = DEFAULT_ROBOT_LABEL) -> RowLabel:
    """BRIEF 533: THE ONE LABELLING of a `turns` row, for the history and recall.

    The row as `HistorySource.labelled` hands it on (its bound name under
    `SPEAKER_LABEL_KEY`, an overheard row's track under `HEARD_DURING_KEY`).
    Never raises, never reads the store.
    """
    robot = robot_label or DEFAULT_ROBOT_LABEL
    source = row.get("source")
    if row.get("role") == "assistant":
        return RowLabel(robot, None, "reply")
    if source == PRESENCE_SOURCE:
        return RowLabel(f"{robot} ({OWN_NOTE})", None, "note")
    if source in ROBOT_ROW_MARKERS:
        #: TASK 137 E2 / 163: the robot's own impulse, under the ROBOT's label,
        #: with a short marker in place of our own instruction text. `None`
        #: keeps the row's own words.
        return RowLabel(robot, ROBOT_ROW_MARKERS[str(source)], "robot_path")
    if source == OVERHEARD_SOURCE:
        #: BRIEF 509: NOT ADMITTED, SO NOT HIS WORDS. Heard in the room -- or,
        #: heard while a track played (`HEARD_DURING_KEY`) with no speaker
        #: identified (no bound name), the music. Never the name.
        track = row.get(HEARD_DURING_KEY)
        if isinstance(track, Mapping) and not row.get(SPEAKER_LABEL_KEY):
            title = _collapse(str(track.get("title") or ""))
            return RowLabel(f'{MUSIC_LABEL} ("{title}")' if title else MUSIC_LABEL,
                            None, "overheard")
        return RowLabel(HEARD_LABEL, None, "overheard")
    #: BRIEF 383 (1): HIS NAME, NOT THE DIARIZER'S TAG. `HistorySource.labelled`
    #: resolves the row's own binding through `binder.label_for`, the ONE
    #: resolution the live line uses, and leaves it as `speaker_label`. An
    #: unbound tag keeps its tag; a row nobody resolved keeps today's.
    #: BRIEF 959 (c): an untagged TYPED row is his (the console is his), as
    #: the subconscious's THE TALK names it (`subconscious.row_speaker`).
    untagged = HIS_NAME if source == WEB_SOURCE else USER_LABEL
    return RowLabel(_collapse(str(row.get(SPEAKER_LABEL_KEY) or ""))
                    or _collapse(str(row.get("speaker") or "")) or untagged,
                    None, "his")


def said_aloud(row: Mapping[str, Any]) -> str:
    """BRIEF 533: what became of a robot reply's audio, from `speech_outcome`."""
    return SAID_BY_OUTCOME.get(str(row.get("speech_outcome") or ""), SAID_UNKNOWN)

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

#: The register line: one sentence in the **robot's own voice** at the top of
#: the summary block, rendered by this module rather than asked of the model,
#: so it is there whatever the model wrote.
#:
#: Task 14 Part F.0 is the reason. The first persisted summary on `reachy`
#: landed at 00:12:56Z and the next nine replies collapsed to "I hear you."
#: Its ten lines were *every one of them a line about what Ryan said* --
#: "Ryan recites...", "Ryan states...", "Ryan mentions..." -- because the old
#: prompt asked for facts and on that corpus the facts were all his. The
#: summary had replaced several hundred verbatim examples of how this robot
#: answers with a third-person note about the other person, and the model
#: answered in the register the prompt gave it.
#:
#: The planning session's ruling, 2026-09-07, verbatim: "The history summary
#: carries the robot's register: it is written in the first person as the
#: robot's own recap of both sides, it keeps the robot's last two replies
#: verbatim inside the summary block, and the newest sealed block is never
#: folded, so the model always sees recent examples of its own voice."
#:
#: `{robot}` is `BRAIN_HISTORY_ROBOT_LABEL` (`DEFAULT_ROBOT_LABEL`), which is
#: the same name the robot's own replayed lines carry. It is a placeholder
#: name for a placeholder persona: **Ryan's `SOUL.md` is the durable anchor**
#: for the robot's voice (`prompts/PROVENANCE.md`, "Placeholders"), and the
#: file in `prompts/` is filler that says so in its first line. This block
#: keeps the register from drifting between summaries; it does not supply one.
SUMMARY_REGISTER = (
    "This is my own recap, in my own words: I am {robot}, I was in this "
    "conversation, and both sides of it below are mine to remember."
)

#: The line the verbatim replies are quoted under. They are the robot's own
#: last replies before the fold, kept inside the summary block so a fold can
#: never leave the prompt without a recent example of the robot's own voice
#: (Part F.0's third property: the verbatim tail confirmed the collapse).
SUMMARY_VERBATIM_NOTE = (
    "My own last words before this point, quoted exactly as I said them:"
)

#: How many of them. Two: one is an accident, three is a paragraph of the
#: block's budget spent on text the region may still hold verbatim anyway.
SUMMARY_VERBATIM_REPLIES = 2

#: The shortest reply that is worth quoting as an example of the robot's own
#: voice. Task 14 Part F.6.2.3 measured why there is a floor at all: the first
#: fold on this code (2026-09-07 02:49:26Z, `reachy`) kept
#: `reachy: "[stayed silent]"` and `reachy: "Roger -- copy: we"` -- a silence
#: marker, which is by definition not the robot's voice, and sixteen
#: characters of a reply a later turn superseded mid-sentence. Neither is an
#: example of anything. `SILENT_MARKER` is excluded outright and anything
#: under this many characters is passed over **while a longer candidate
#: exists**; if none does, the newest are kept anyway, because two poor
#: examples are still better than none.
SUMMARY_VERBATIM_MIN_CHARS = 24

#: The summary call's own system message. The smallest faithful thing: the
#: region's text in, a bounded recap out, no tools and no persona file --
#: what it does carry, since Part F.0, is the **register**: this is the robot
#: writing about a conversation it was in, not a stenographer about someone
#: else's.
SUMMARY_SYSTEM = (
    "You are {robot}, a robot, writing a private note to yourself about a "
    "conversation you are in the middle of. Write in the first person, about "
    "what you said as well as what they said. Reply with the note and nothing "
    "else: no preamble, no heading, no apology."
)

#: The instruction the region's text is handed under.
SUMMARY_INSTRUCTION = (
    "Recap the conversation below in at most {sentences} short lines, oldest "
    "first, in the first person as {robot}: what they said and what I said, "
    "both sides, in my own voice (\"I asked\", \"they told me\", \"I said\"). "
    "Keep names, numbers, preferences, commitments and anything the person "
    "asked to have remembered. Add nothing that is not in it."
)

#: BRIEF 605: THE FOLD SUMMARISES WHAT IT IS GIVEN. The shape of a fold over a
#: region that already has a summary. Until 605 the prior summary rode at the
#: FRONT of the "conversation below", above the new turns, under an instruction
#: to recap it "oldest first" in at most ten lines: the prior summary is itself
#: ten such lines, so the recap the model was asked for was the one it had in
#: front of it, and on gx10-1 102 of 239 folds since 11-17 handed it back
#: unchanged (on the five 11-23 `reachy` echoes rebuilt from their rows, Tier A
#: echoed 5 of 5 again; with the prior summary taken out it echoed none, and
#: with the budget doubled it kept the prior's ten lines and wrote the new
#: turns after them). Now the prior summary is labelled as MY NOTE SO FAR, the
#: material to be extended; the new turns follow it under their own heading;
#: and the instruction comes LAST, asks about the new turns, and splits the
#: line budget so the note so far is shortened to make room for them. On the
#: 102 echoed inputs replayed (bench/605): Tier A 60 echoes in the old shape,
#: 2 in this one; Tier B 27 and 1; the rerun over the turns alone, 0 of 3.
#:
#: BRIEF 615: THE STATED LINES ARE THE LINES IT KEEPS. 605's finding was that a
#: long prior note is what gets echoed, and its request said "shorten the note
#: so far to at most 5 lines" while showing the model all of it. Now the note is
#: CUT to its last `SUMMARY_PRIOR_LINES` lines before it is shown
#: (`fold_note`), and the request states that constant. And the recap's own
#: length, by planning's ruling (b): the fold's reply is cut to its FIRST
#: `SUMMARY_LINES` lines, oldest first, before it is used
#: (`summary_body(lines=)`, from `Brain.summarise_history`), and both requests
#: state that constant. Without a stated length, 19 of 102 Tier A folds and 13
#: of Tier B's ran to the 256-token cut (bench/615 at c5af92d0; 605: 2 and 2).
SUMMARY_PRIOR_HEADING = (
    "My note so far on this conversation. It covers what was said before the "
    "lines below, and it is out of date:"
)
SUMMARY_SINCE_HEADING = "What has been said since my note, oldest first, one line each:"
SUMMARY_EXTEND_INSTRUCTION = (
    "Rewrite my note so it covers what has been said since. At most "
    "{sentences} short lines, oldest first, in the first person as {robot}: "
    "keep the note so far to at "
    "most {kept} lines and give the rest to what has been said since -- what "
    "they said and what I said, both sides, in my "
    "own voice (\"I asked\", \"they told me\", \"I said\"). Keep names, "
    "numbers, preferences, commitments and anything the person asked to have "
    "remembered. Add nothing that is in neither."
)

#: BRIEF 615: how much of the note so far a fold is shown, in lines: its LAST
#: ones, the newest. The clip `fold_note` applies and the figure the request
#: states ("keep the note so far to at most N lines"). Five is the share 605's
#: request already asked the model to keep of its ten-line budget.
SUMMARY_PRIOR_LINES = 5


def fold_note(prior: str) -> str:
    """BRIEF 615: the note so far as a fold is shown it: its last
    `SUMMARY_PRIOR_LINES` non-blank lines (read at call time)."""
    lines = [line for line in (prior or "").strip().splitlines() if line.strip()]
    return "\n".join(lines[-max(1, int(SUMMARY_PRIOR_LINES)):])


#: BRIEF 605: the joint between a summary and the block a refused fold's rerun
#: wrote from the new turns alone (`SessionHistory.begin_summary`).
SUMMARY_JOIN = "\n"

#: How many lines the summary may run to, and the token bound on the reply.
#: BRIEF 615: the first is now a clip (`summary_body(lines=)` keeps the
#: reply's first `SUMMARY_LINES`) and the figure the request states.
#: `BRAIN_HISTORY_SUMMARY_MAX_TOKENS` is the second one's knob: it has to fit
#: inside one block (1,568 tokens on gx10-1) with room for the turns that
#: arrive while the call is in flight, or the summary would not shrink the
#: region it replaces.
#:
#: **256, and 10 lines, since task 14 Part D.10** (was 384 and 12). Defect
#: D-D1: the output, not the input, is what the summary call spends its wall
#: time on. Every measured call decodes at **9.5-10.3 tok/s** -- E.2's three
#: firings were 273 tokens in 28,804 ms, 241 in 25,650 and 208 in 24,560, and
#: `reachy`'s one completion (2026-09-06 23:36:01Z, `ledger`) was 306 tokens in
#: 29,692 ms, 10.3 tok/s -- so 384 tokens is **37-40 s of decode alone**
#: against a 30 s deadline that could never cover it. 256 tokens is ~25-27 s,
#: and the deadline below now pays for it explicitly rather than hoping.
SUMMARY_LINES = 10
DEFAULT_SUMMARY_MAX_TOKENS = 256

#: `BRAIN_HISTORY_SUMMARY_DEADLINE_S`, and since task 14 Part D.10 it is a
#: **floor**, not the deadline: the deadline is sized from the call
#: (`summary_deadline_s` below). A background Tier A completion at priority 1
#: is behind every spoken turn, so what the deadline bounds is a summary that
#: never comes back, not a turn.
DEFAULT_SUMMARY_DEADLINE_S = 30.0

#: The two allowances the deadline is built from, both measured on gx10-1 and
#: both knobs (`BRAIN_HISTORY_SUMMARY_S_PER_INPUT_TOKEN`,
#: `BRAIN_HISTORY_SUMMARY_S_PER_OUTPUT_TOKEN`).
#:
#: * **input**: task 12 measured Tier A prefill at ~0.48 ms per uncached
#:   token; 0.6 ms carries the 25 % margin a background call can afford.
#: * **output**: 9.5-10.3 tok/s measured over four completed summaries (see
#:   `DEFAULT_SUMMARY_MAX_TOKENS`) is 97-105 ms per token; 0.13 s per token
#:   carries the same margin, and it is the term that dominates.
#:
#: At the shipped bounds -- ~8,000 input tokens (half of `reachy`'s region) and
#: 256 output -- that is 30 + 4.8 + 33.3 = **68 s**, against the 30 s that
#: failed 34 times out of 34 in Part D.9.
SUMMARY_S_PER_INPUT_TOKEN = 0.0006
SUMMARY_S_PER_OUTPUT_TOKEN = 0.13

#: The share of the region one summary folds in: the **oldest half** of the
#: entries, not the whole region (task 14 Part D.10, D-D1 fix (b)). Three
#: reasons, in the order they matter:
#:
#: 1. the prompt stays bounded as the region grows -- `reachy` sent 16,590
#:    tokens into a call whose deadline assumed a probe's 934;
#: 2. the newest half stays **verbatim**, so the robot's memory of the last
#:    few minutes is never a condensation;
#: 3. the call gets cheaper as the ceiling gets closer, rather than more
#:    expensive, so the failure mode is a shorter memory and not a stall.
#:
#: **Since task 14 Part F.6 the half is counted in BLOCKS, not entries, and
#: the newest sealed block is excluded before the half is taken** (the ruling
#: quoted at `SUMMARY_REGISTER`): under `per_turn` one seal is one turn is one
#: block, so at a ceiling of eight the fold takes the oldest four of the seven
#: foldable blocks and the newest sealed turn stays verbatim whatever happens.
#: `summary_split` falls back to this fraction of the *entries* when the
#: region has no seal marks to count -- a `spend_down` region, or one rebuilt
#: from the store and not yet sealed.
SUMMARY_FRACTION = 0.5

#: The floor between two summaries of one region. Nothing in the design needs
#: it -- a fold that halves the region leaves it well under the ceiling -- and
#: it is here because the fold is now a fraction of the *blocks*: a ceiling
#: low enough that one fold cannot get under it would otherwise summarise on
#: every seal. A minute is far below the ~8-turn cadence a real region
#: summarises at (Part D.10.5: 4,624 -> 1,991 -> 1,669 -> 1,133 prompt tokens)
#: and far above the tight loop it guards against.
SUMMARY_MIN_INTERVAL_S = 60.0

#: The retry after a failed summary: 60 s, doubling to a 10-minute cap, reset
#: by a summary that lands. The shape (and the numbers within a factor) of
#: `brain.integrations.base.Backoff`, which task 12 Part D set for the probes,
#: and the fix for the other half of D-D1: the failing call was re-made at the
#: next terminal turn, so a summary that could not finish was retried every
#: ~50 s for the life of the process -- 34 calls, 34 deadlines, 17 minutes of
#: Tier A queue slots spent on a call that could not succeed.
SUMMARY_RETRY_MIN_S = 60.0
SUMMARY_RETRY_MAX_S = 600.0
SUMMARY_RETRY_FACTOR = 2.0

#: A summary deferred because the robot was speaking is not a failure: it is
#: the yield rule working (`REWRITE-PLAN.md` 6.1). The next terminal turn is
#: normally seconds away, so the wait is short and the backoff is untouched.
SUMMARY_HELD_RETRY_S = 5.0

#: The `state` key one session's summary is persisted under. Task 14 Part
#: D.10, D-D1 fix (d); the row's shape is in `docs/contracts/store.md`.
SUMMARY_STATE_PREFIX = "history.summary."


def summary_state_key(session_id: str) -> str:
    return SUMMARY_STATE_PREFIX + (session_id or "")

#: The bound on what is sent to be summarised. The region is already bounded by
#: `max_blocks`, so this only catches a pathological one.
SUMMARY_INPUT_CHARS = 60_000

#: The bound on the summary that comes back, in chars, before it is installed.
SUMMARY_OUTPUT_CHARS = 4_000

#: The ceiling. Under `per_turn` (the default) it is a count of **turns**,
#: because one terminal turn is one seal is one block; under `spend_down` it is
#: a count of blocks of transcript. `BRAIN_HISTORY_MAX_BLOCKS`.
#:
#: **THE ARITHMETIC IS WRITTEN OUT HERE BECAUSE A STALE COPY OF IT LET THIS
#: DRIFT FOR TWO WEEKS** (task 46, 2026-09-18). What this constant is sized by
#: is the region IN TOKENS, which is `max_blocks x the block size` -- so it
#: moves when the block moves, and the block did. This note used to read
#: "8 x 1,568 = 12,544 tokens of region": true while Tier A's block was 1,568,
#: and `BRAIN_PREFIX_BLOCK` has been **800** since 2026-09-11, which quietly
#: made the same eight **6,400 tokens**, half the region eight was chosen for,
#: with nothing anywhere saying so. **16 x 800 = 12,800 tokens of region**,
#: which is what the number always meant.
#:
#: Measured at sixteen (`docs/results/46-turn-chain.md` Part J, gx10-1,
#: 2026-09-18, qwen3.8-flash-next on :18300): the whole prompt is **26,896
#: tokens**, 7.5 % of the engine's 359,122-token KV pool and a fifth of its
#: `max_model_len` of **131,072** -- not the 65,536 this note used to quote,
#: which was the pre-task-28 engine (`docs/results/11-addendum.md:46`). Over
#: 15.3 h and 239 requests that pool took 0 preemptions and 0 capacity waits.
#:
#: **The ceiling stopped being the latency knob, twice over.** Task 14 Part E
#: measured `spend_down` at two to eight blocks and set four, because
#: first-token time grew 1,127 -> 2,331 ms; Part E.2 measured `per_turn` on the
#: same ten inputs at 217 ms with no region, 831 ms at four and 972 ms at
#: eight, a marginal **45 ms a held block**, and set eight. Part J re-measured
#: at the 800-token block and that 45 ms **does not reappear** -- which is why
#: doubling is affordable. What it buys is not a cheaper turn but **half the
#: folds**: 96 -> 48 a week, amortized fold cost **122 -> 61 ms a turn**, for
#: +1.4 s on a summary call that fires half as often. Not 24: 19,200 of region
#: is a 33,296-token prompt, 3,700 past the largest prompt anything on this box
#: has been measured at (the 29,600-token warm probe).
#:
#: The live brain sets `BRAIN_HISTORY_MAX_BLOCKS=16` explicitly
#: (`~/.config/hexapod/brain.env`, not in git; `deploy/brain.env.example`
#: carries the same line), so this default is what a box without that line
#: gets. The two are kept equal on purpose: the env line winning silently over
#: a different default is the second half of the drift above.
#: **395 STAGE (ii), 2026-11-08: 400, THE SAME 12,800-TOKEN SPAN AT GEMMA 4'S
#: 32-TOKEN BLOCK** (12,800 / 32), kept equal to `deploy/brain.env.example` as
#: the paragraph above requires. The span is the quantity; 16 was 12,800 at the
#: 800 block and the live qwen38-flash brain ran 8 at 1,600, the same span.
#: **432, 2026-11-11: THE SPAN IS NOW THE CONSTANT, AND THE BLOCKS ARE DERIVED.**
#: 400 was the span only at Gemma 4's 32-token block; at the live Qwen's 1,600
#: it was 640,000 tokens. So the default is no longer a count of blocks:
#: `HISTORY_SPAN_TOKENS` is the quantity and `history_ceiling` divides it by
#: the block the brain reads at boot (`align.resolve_block_size(...).tokens`),
#: 8 at 1,600 and 400 at 32. `BRAIN_HISTORY_MAX_BLOCKS` is still an override,
#: in blocks, and wins when set.
HISTORY_SPAN_TOKENS = 12_800


def history_ceiling(max_blocks: int | None, block: int) -> int:
    """The region's ceiling in blocks: an explicit count wins, else the span.

    `max_blocks` is `BRAIN_HISTORY_MAX_BLOCKS` (or a caller's own count);
    `None` means the default, `HISTORY_SPAN_TOKENS` over `block`, never less
    than one block.
    """
    if max_blocks is not None:
        return max(1, int(max_blocks))
    return max(1, HISTORY_SPAN_TOKENS // max(1, int(block)))

#: **The fold waits for silence** (task 18 Part E; the ruling recorded at the
#: close of task 14, `docs/rules/brain-core.md` section 8). The summary call
#: is background work: it takes ~20 s, and task 14 F.6.2.3 measured that under
#: continuous speech it never lands at all -- 52 deferrals, 0 summaries, the
#: region 8 -> 10 blocks -- because the yield rule's second half aborts it for
#: every voice turn and its post-abort retry is 5 s while turns arrive every
#: 15-30 s. So the fold is not attempted until the session has been quiet for
#: this long. Nothing else changes: the region is still SEALED after every
#: terminal turn (~45 ms a block) and still warmed, so the only thing that
#: waits is the condensation, and the region may run over its ceiling
#: meanwhile. `BRAIN_HISTORY_FOLD_SILENCE_S`.
#:
#: Twenty seconds is the planning session's number. It is above the 15-30 s
#: turn spacing F.6.2.3 measured only in its lower half, which is deliberate:
#: a fold is wanted in the first gap that is longer than a person's own pause,
#: not after a minute of it.
DEFAULT_FOLD_SILENCE_S = 20.0

#: **The backstop** (task 18 Part E, the same ruling). Waiting for silence
#: alone would let a conversation that never pauses grow the region without
#: bound, so at `max_blocks + this` SEALED blocks the fold runs whatever the
#: room is doing -- and, once it is past its own prefill, exempt from the
#: voice abort, so it can actually finish. Four blocks is ~6,272 tokens of
#: slack above the ceiling, which at the 45 ms a held block costs (Part E.2)
#: is 180 ms of first-token time, and at the ~100 tokens an exchange the robot
#: measures is 60-odd turns of unbroken speech before it fires.
#:
#: 0 disables the wait entirely (the backstop is the ceiling, which is the
#: pre-task-18 behaviour). `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS`.
DEFAULT_FOLD_BACKSTOP_BLOCKS = 4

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


# =====================================================================
# TASK 73 D.1: THE BARE PROMISE, AND WHY IT IS CUT FROM THE FOLD
# =====================================================================
#
# On 2026-09-23 between 08:07:09Z and 08:16:34Z the robot answered five of
# Ryan's lookup questions with a promise -- "Give me a sec, let me pull it
# properly" -- and made no tool call. At 08:08:22Z it narrated the mechanism
# itself, unprompted: "I've been saying 'give me a sec' twice and coming back
# with the same sentence both times." Its own unanswered promises were in its
# context, in this region, and it was imitating them.
#
# Part C measured the intervention on a reconstruction of the failing request,
# sent to the engine directly. Cutting the bare-promise turns out of the
# folded history took the announce-without-calling rate from 14.1 % (9/64) to
# 3.8 % (3/80), Fisher two-sided p = 0.0341. That is the whole warrant for
# this code and it is the only intervention here: the bracketed-note variant
# ("[no lookup was made]") was never measured and is not built.
#
# WHAT IS AND IS NOT CHANGED. The turn stays in `turns` exactly as spoken and
# in the ledger exactly as written. Ryan's record of what his robot said is
# not edited. The ONLY thing that changes is whether the line is carried into
# the MODEL's folded history, which is a rendering of that record and not the
# record. `SessionHistory.promises_cut` counts what was left out and
# `/health.history` publishes it, so the omission is visible from outside the
# process rather than silent.
#
# THE PREDICATE IS NOT INVENTED HERE. It is the one that defines the measured
# population, published and runnable at
# `bench/73/gx10-1/partB/b1_promise.py` (`TAG`, `VERBS`, `RE_TIME`,
# `RE_INTENT`, `strip_tags`, `is_promise`), copied shape for shape.
# `tests/rules/test_promise_history_cut.py` holds this module's answer and
# that script's answer equal over the full 173-turn population CSV, because
# Part B's own finding was that an unreproducible predicate is not a
# population, and a second silently-different predicate here would make the
# 3.8 % figure a claim about code that does not exist.

#: Leading cues are peeled so that "[EMOTION:thinking] Let me look at ..."
#: still counts as OPENING with a promise. `b1_promise.TAG`.
_PROMISE_TAG = re.compile(r'^(?:\s*\[[A-Z_]+:[^\]]*\]\s*)+')

#: `b1_promise.VERBS`.
_PROMISE_VERBS = (
    r"(look|check|pull|search|find|dig|read|grab|see|ground|fetch|retrieve"
    r"|take a look|have a look|go look|go and look)")

#: (A) the turn buys time without naming the act. `b1_promise.RE_TIME`.
_PROMISE_TIME = re.compile(
    r"^(?:(?:give me|gimme) (?:a )?(?:sec|second|moment|minute)"
    r"|one sec(?:ond)?|hang on|hold on|two secs|checking\b)", re.I)

#: (B) the turn states the intent to go and look. `b1_promise.RE_INTENT`.
_PROMISE_INTENT = re.compile(
    r"^(?:let me|lemme|i'?ll|i am going to|i'?m going to|i'?m gonna"
    r"|gonna|going to)\s+"
    r"(?:actually\s+|just\s+|quickly\s+|really\s+|go\s+|properly\s+)*"
    + _PROMISE_VERBS, re.I)


def strip_promise_tags(text: str) -> str:
    """`b1_promise.strip_tags`: peel every leading `[TAG:value]` cue."""
    prev, stripped = None, text.lstrip()
    while prev != stripped:
        prev = stripped
        stripped = _PROMISE_TAG.sub("", stripped).lstrip()
    return stripped.strip()


def opens_with_promise(text: str | None) -> bool:
    """`b1_promise.is_promise`: does this turn OPEN with a look-it-up promise.

    Opens, not contains. A turn that answers and then offers to check further
    is not this population; the population is turns whose FIRST clause is the
    promise, because that is the shape the model imitates.
    """
    if not text:
        return False
    stripped = strip_promise_tags(text)
    return bool(_PROMISE_TIME.match(stripped) or _PROMISE_INTENT.match(stripped))


#: BRIEF 678 (4): a sentence end, for `ends_on_promise`.
_SENTENCE_END = re.compile(r"(?<=[.!?\u2026])\s+")


def ends_on_promise(text: str | None) -> bool:
    """BRIEF 678 (4): does this reply END on a look-it-up promise -- its last
    sentence opening as `opens_with_promise` reads a turn's opening?

    `opens_with_promise` is the measured population's predicate (task 73,
    held equal to `b1_promise`) and is not widened. This reads the other end:
    on 11-25 he asked for the news and was told "Fair enough. Let me look."
    with no call, and the turn before it "Something for you? Let me check
    what I've got." -- each a promise after an acknowledgement, which the
    opening test never sees, so 670's continuation could not catch either.
    """
    if not text:
        return False
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if strip_promise_tags(p)]
    if not paragraphs:
        return False
    sentences = [s for s in _SENTENCE_END.split(strip_promise_tags(paragraphs[-1]))
                 if s.strip()]
    return bool(sentences) and opens_with_promise(sentences[-1])


def is_bare_promise(text: str | None, tool_calls: int | None) -> bool:
    """A promise that produced no tool call -- the turn D.1 does not carry.

    `tool_calls` is the run's `tool_loop.calls` total, or **None when no
    `tool_loop` row was found for the run at all**, and the None case is the
    one that decides the sign of every error this predicate can make.

      * `None` -> NOT a bare promise. No row is not evidence of no call. A
        store read that failed, a ledger row outside the scan window, a
        `HistorySource` a caller did not give the map to, and the nine
        2026-09-06 promise turns from before the tool loop existed all arrive
        here as None, and every one of them must leave the turn in the
        history. Cutting on absent evidence loses a real turn out of the
        robot's memory for ever; failing to cut leaves today's behaviour,
        which is the thing being improved and not a thing being broken.
      * `> 0` -> NOT a bare promise. **THIS IS THE CASE A NAIVE
        IMPLEMENTATION GETS WRONG**, and there is a live instance of it: turn
        7301 of 2026-09-23T08:07:41Z opens "[EMOTION:thinking] Give me a sec
        — I want to get the actual details right" AND its run
        `r61021f07214f` reads `calls 1`. A cut on the promise text alone
        deletes that turn. Part C's arm 1, the arm that measured the effect,
        dropped rows 7298 and 7302 and kept 7301.
      * `0` -> a bare promise. The loop ran, the model was offered tools, and
        it announced a lookup it did not make.

    This is `b1_promise`'s `kept` with its `None` folded in on the safe side:
    `kept is True` -> carried, `kept is False` -> cut, `kept is None` (no
    `tool_loop` row) -> carried.
    """
    if tool_calls is None or tool_calls > 0:
        return False
    return opens_with_promise(text)


#: **BRIEF 465 (3), decision 178: A SLIP IS NOT A LESSON.** The inner life's
#: grammar: the parser's kinds (`mind_loop.deliver.INNER_LIFE_KINDS`, held
#: equal by `tests/rules/test_465_...`) and the closing THOUGHT line. Spelled
#: here because this module is below the mind loop and must not import it.
INNER_LIFE_GRAMMAR: tuple[str, ...] = (
    "GOAL", "NOTE", "REFLECT", "REMEMBER", "FEEL", "WONDER", "IDEA", "RESOLVE",
    "DETAIL", "REACT", "SELF", "THOUGHT")
_GRAMMAR_LINE_RE = re.compile(rf"^(?:{'|'.join(INNER_LIFE_GRAMMAR)})\b")
#: The silence spellings (`deliver.SENTINELS`): a pass that wrote only one of
#: them said nothing, which is not a slip.
_SILENCE_LINES = frozenset({"STAY_SILENT", "HEARTBEAT_OK", "SAY: STAY_SILENT"})
#: `turns.source` of the pass's own user row (`states.ROBOT_TURN_SOURCES`).
INNER_LIFE_ROW_SOURCE = "inner_life"


#: **BRIEF 697 B (7), planning's added item: AN EARLIER IDEA LINE TEACHES ITS
#: SHAPE.** 697 A found the IDEA pass copies the shape of the IDEA lines in its
#: own history (bench/697a/idea_counts.json: 9 of 10 sayable when the history
#: held sentences, 1 of 25 when it held bare noun phrases), so asking for a
#: sentence changed little while the history held "IDEA the Enterprise models
#: | ...". RENDERING ONLY: an earlier IDEA line is shown only when what is
#: before its bar is a sentence (it ends . ? or !); any other is left out of
#: the history the pass is shown. It was first shown in another form, "(a
#: thing I meant to raise: <subject>)", and on bench/697b the pass copied THAT
#: form in place of IDEA lines (42 such lines), so a bare line is not shown in
#: any form. A line is judged by the words it is NAMED by (`idea_name`). No
#: `turns` row is rewritten and no model call re-words one.
_IDEA_LINE_RE = re.compile(r"^\s*IDEA\b(.*)$")
_SENTENCE_END_RE = re.compile(r"[.?!][\"'\u201d\u2019)]*$")


def idea_is_sentence(subject: str) -> bool:
    """697 B (7): are an IDEA's name's words a sentence? Pure."""
    return bool(_SENTENCE_END_RE.search(" ".join(str(subject or "").split())))


def idea_name(body: str) -> str:
    """697 B (7): the words an IDEA line is named by, as 697 A mints it
    (`inner_life.idea_parts`, which this module is below): what is before the
    bar, or, when a moment stands in the subject's slot ("noticed | Ask what
    ..."; 43 of the 188 distinct IDEA lines in bench/697b's replayed
    histories), what follows it, past a leading moment. Pure."""
    from mind.agenda import RAISE_MOMENTS

    head, sep, after = str(body or "").partition("|")
    head, after = head.strip(), after.strip()
    if sep and head.lower().strip(" :;,.-") in RAISE_MOMENTS and after:
        first, _sp, rest = after.partition(" ")
        if first.lower().strip(" :;,.-") in RAISE_MOMENTS and rest.strip():
            return rest.strip(" :;,-")
        return after
    return head


def idea_examples(text: str | None) -> str:
    """697 B (7): an inner-life pass's output as its history shows it: each
    IDEA line whose subject is not a sentence is left out. Pure; every other
    line, and a text with no such line, is returned as it was."""
    raw = str(text or "")
    kept = []
    for line in raw.split("\n"):
        m = _IDEA_LINE_RE.match(line)
        if m and not idea_is_sentence(idea_name(m.group(1))):
            continue
        kept.append(line)
    return "\n".join(kept) if len(kept) != raw.count("\n") + 1 else raw


def spoke_instead(text: str | None) -> bool:
    """BRIEF 465 (3): did an inner-life pass answer instead of thinking?

    True when the output has words and not one grammar line -- only speaking
    tags and words, like the 15:54:40Z pass's `[EMOTION:happy] [LOOK:ryan]
    Hey Ryan.` An empty output (the frame's "write nothing") or a silence
    spelling is not a slip. A line that NAMES a kind counts even if the
    parser refuses it: the pass tried to think.
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines or all(line in _SILENCE_LINES for line in lines):
        return False
    return not any(_GRAMMAR_LINE_RE.match(line) for line in lines)


#: TASK 110 B.5, Ryan 2026-09-26: "We should include short timestamps in the
#: conversation log." The Now block and recall carry minutes; the history
#: region's lines carry none, so nothing in the replayed conversation says
#: when any of it happened.
#:
#: DEFAULTS TO OFF IN CODE. gx10-1 turns it on at the landing, on his word.
HISTORY_LINE_STAMPS_ENV = "BRAIN_HISTORY_LINE_STAMPS"

#: The marker written at the region's start and whenever the date changes.
#:
#: `--- Friday 26 Sep ---`, the brief's own spelling, rather than the ISO date:
#: measured **7 or 8 tokens against 14** for `--- 2026-09-26 ---`, identical on
#: all four Qwen tokenizers on this box and over all 365 days of 2026
#: (`bench/110/gx10-2/b5_cost.py`). The full weekday name is FREE -- it
#: tokenizes to the same 7 or 8 as the abbreviation -- so nothing is bought by
#: shortening it. The year is redundant in a region that spans days at most.
DAY_MARKER = "--- {day} ---"


def history_line_stamps() -> bool:
    """Whether history lines carry a stamp. Read at call time, as 110's others."""
    import os

    return (os.environ.get(HISTORY_LINE_STAMPS_ENV) or "").strip().lower() in (
        "1", "true", "yes", "on")


def line_epoch(row: Mapping[str, Any]) -> float | None:
    """The row's own `ts` as an epoch, or None. **NO CLOCK IS CONSULTED.**

    Not `row_epoch`, and the difference is the whole cacheability property.
    `row_epoch` clamps a future stamp to now, which is right for the silence
    timer it was written for (task 18 E: a clock that moved should make the
    fold WAIT) and wrong here: the two boxes' clocks are skewed by up to about
    3 s and not by a constant (the ledger rule in CLAUDE.md), so a row the
    store stamped a second ahead of this box would render at `now` -- and
    `now` moves on every render, so that line's bytes would move on every
    turn and the sealed region would be re-prefilled for ever.

    A row with no `ts` or an unparseable one gets NO STAMP rather than an
    invented one: the honest line is today's line.
    """
    return _ts_epoch(row.get("ts"))


def line_stamp(epoch_s: float, tz: datetime.tzinfo | None) -> str:
    """`HH:MM` in the robot's timezone, from the ROW'S OWN ts.

    **NEVER THE TIME OF RENDERING, and that is what keeps the region
    cacheable.** A stamp taken at render time would change every one of these
    lines on every turn, so the aligned region -- whose whole value is that its
    bytes do not move -- would be re-prefilled on every call. From the row's
    `ts` a line is fixed the moment it is written and the seal can still pad
    it once.
    """
    at = datetime.datetime.fromtimestamp(epoch_s, tz or datetime.UTC)
    return at.strftime("%H:%M")


def line_day(epoch_s: float, tz: datetime.tzinfo | None) -> str:
    """The calendar day, for comparing one entry to the last."""
    at = datetime.datetime.fromtimestamp(epoch_s, tz or datetime.UTC)
    return at.strftime("%Y-%m-%d")


def day_label(epoch_s: float, tz: datetime.tzinfo | None) -> str:
    """The day as the marker writes it: `Friday 26 Sep`. See `DAY_MARKER`."""
    at = datetime.datetime.fromtimestamp(epoch_s, tz or datetime.UTC)
    return at.strftime("%A %-d %b")


def row_epoch(row: Mapping[str, Any], now: float | None = None) -> float:
    """A `turns` row's own wall clock, for the silence timer. Task 18 Part E.

    The store stamps `ts` in ISO-8601 UTC. Using it rather than "now" is what
    makes a restart honest: a brain that comes up into a room that stopped
    talking an hour ago has a region whose last turn is an hour old, and the
    fold it owes should fire immediately rather than 20 s after the process
    started. A row with no `ts`, an unparseable one, or one stamped in the
    future (a clock that moved) reads as now, which is the conservative
    direction: the fold waits.
    """
    at = time.time() if now is None else float(now)
    stamp = _ts_epoch(row.get("ts"))
    if stamp is None:
        return at
    return min(at, stamp)


def _ts_epoch(raw: Any) -> float | None:
    """The store's ISO-8601 UTC `ts` as an epoch, or None if it is not one.

    One spelling of the parse for both readers, so a stamp and a silence timer
    can never disagree about what a row's `ts` says; they differ only in what
    they do about a clock, which is each caller's own business.
    """
    if not raw:
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.UTC)
    return stamp.timestamp()


def _iso_minus(stamp: str, seconds: float) -> str | None:
    """`stamp` less `seconds`, in the store's OWN `ts` spelling. Task 73 D.1.

    The comparison this feeds is a string comparison inside SQLite, so the
    cutoff has to be built in the same alphabet as the column: ISO-8601 with
    a `T`, microseconds, and a trailing `Z`. `datetime('now','-30 seconds')`
    returns a SPACE where the store writes a `T`, and `T` sorts above a
    space, so a cutoff built that way filters nothing it is meant to filter
    -- 63 rows in a window that held none (task 39, 2026-09-15 06:10Z).

    `None` for a stamp this cannot parse, which the caller reads as "no
    window, no row, carry the turn".
    """
    text = str(stamp or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        at = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=datetime.UTC)
    lo = (at - datetime.timedelta(seconds=seconds)).astimezone(datetime.UTC)
    return lo.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def summary_messages(region_text: str, *, chars: int = SUMMARY_INPUT_CHARS,
                     robot: str = DEFAULT_ROBOT_LABEL,
                     prior: str = "") -> list[dict[str, str]]:
    """The whole summary prompt: the region's text in, a bounded recap out.

    Deliberately the smallest faithful thing. No persona file, no tools, no
    room model, no recall -- this is not a turn, it is a condensation of text
    the brain already holds, and anything else in the prompt is a way for the
    summary to acquire something the conversation never said.

    What it does carry, since task 14 Part F.6, is the **register**: `robot`
    is the name the region's own replayed lines use, and both messages ask for
    a first-person recap of *both sides* rather than a third-person note about
    the other person. Part F.0 measured what the third-person prompt cost --
    ten summary lines each beginning "Ryan ...", and nine consecutive replies
    of "I hear you."

    BRIEF 605: `prior` is the summary the region already has, when the fold
    is to extend it (`SessionHistory.fold_prior`). It is then NOT part of the
    conversation to recap: it goes first as the note so far, the new turns
    follow under their own heading, and the instruction comes last and asks
    about them (`SUMMARY_EXTEND_INSTRUCTION`; why at its definition). With no
    prior -- the day's first fold, or a refused fold's rerun over the new
    turns alone -- the request is the recap of `region_text` it always was.

    BRIEF 615: the note is shown as `fold_note` cuts it, its last
    `SUMMARY_PRIOR_LINES` lines, and the request states that number.
    """
    body = (region_text or "")[:chars]
    name = robot or DEFAULT_ROBOT_LABEL
    note = fold_note(prior)
    if note:
        kept = max(1, int(SUMMARY_PRIOR_LINES))
        return [
            {"role": "system", "content": SUMMARY_SYSTEM.format(robot=name)},
            {"role": "user",
             "content": SUMMARY_PRIOR_HEADING + "\n\n" + note + "\n\n"
             + SUMMARY_SINCE_HEADING + "\n\n" + body + "\n\n"
             + SUMMARY_EXTEND_INSTRUCTION.format(sentences=int(SUMMARY_LINES), kept=kept,
                                                 robot=name)},
        ]
    return [
        {"role": "system", "content": SUMMARY_SYSTEM.format(robot=name)},
        {"role": "user",
         "content": SUMMARY_INSTRUCTION.format(sentences=int(SUMMARY_LINES), robot=name)
         + "\n\n" + body},
    ]


def summary_deadline_s(input_tokens: int, max_tokens: int, *,
                       floor: float = DEFAULT_SUMMARY_DEADLINE_S,
                       per_input_token: float = SUMMARY_S_PER_INPUT_TOKEN,
                       per_output_token: float = SUMMARY_S_PER_OUTPUT_TOKEN) -> float:
    """The deadline for one summary call, sized from the call itself.

    Defect D-D1 (`docs/results/14-mind-slice-1.md` D.9.6) in one line: the
    deadline was a constant 30 s and the call is not a constant. On `reachy`
    the input was **16,590 tokens** and the output bound 384, so the call
    needed ~8 s of prefill (0.48 ms/token, task 12) plus ~37 s of decode
    (9.5-10.3 tok/s, measured) and could not have finished inside 30 s under
    any load; it failed 34 times out of 34 across Part D's three arms.

    So: a floor for the fixed costs (queue, round trip, the engine's own
    prefill of the system message), plus an allowance per input token, plus an
    allowance per output token. Every term is a knob and every default is a
    measurement, not a guess.
    """
    return (max(0.0, float(floor))
            + max(0, int(input_tokens)) * max(0.0, float(per_input_token))
            + max(0, int(max_tokens)) * max(0.0, float(per_output_token)))


def approx_region_tokens(text: str, scale: float = 1.0) -> int:
    """The cheap word-count estimate of a piece of region text, rebased.

    The same arithmetic `SessionHistory.tokens` uses -- words / 0.75, times the
    ratio the last `/tokenize` seal measured -- so the deadline is sized on the
    counter the region already trusts and no extra `/tokenize` call is made on
    a background path.
    """
    return int(round(_words(text) / WORDS_PER_TOKEN * max(0.1, float(scale))))


def summary_body(text: str, *, limit: int = SUMMARY_OUTPUT_CHARS,
                 drop_partial: bool = False, lines: int | None = None) -> str:
    """What the model sent back, made safe to put in the system message.

    `_collapse` per line -- the same anti-injection guard a replayed turn gets,
    and with more reason: this text is model output about a conversation and it
    lands *above* every verbatim turn. Blank lines go, the whole thing is
    clipped, and a reply that is nothing but markup collapses to nothing, which
    the caller reads as a failed summary.
    """
    kept = [line for line in map(_collapse, (text or "").splitlines()) if line]
    if drop_partial and len(kept) > 1:
        # `finish_reason == "length"`: the reply was cut at `max_tokens`, so
        # the last line is half a sentence. One line of a ten-line
        # condensation is a cheaper loss than a fragment in the system prompt.
        kept = kept[:-1]
    if lines is not None:
        #: BRIEF 615, planning's ruling (b): a fold's reply keeps its first
        #: `lines` lines, oldest first -- the figure its request states. After
        #: the partial line goes, so a cut reply keeps whole lines.
        kept = kept[:max(1, int(lines))]
    return _clip("\n".join(kept), limit)


def _quotable(line: str) -> bool:
    """Is this rendered reply an example of the robot's own voice?

    Task 14 Part F.6.2.3. Two things are not: the silence marker, which is the
    absence of a reply, and a fragment left by a run a later turn superseded
    mid-sentence. Both were what the first live fold picked.
    """
    body = line.split('"', 1)[-1].rstrip('"') if '"' in line else line
    return SILENT_MARKER not in body and len(body.strip()) >= SUMMARY_VERBATIM_MIN_CHARS


def _pick_verbatim(previous: Sequence[str], folded: Sequence[str],
                   want: int = SUMMARY_VERBATIM_REPLIES) -> list[str]:
    """The `want` newest quotable replies, newest last.

    The candidates are the previous block's quotes followed by this fold's, so
    a fold with nothing usable in it carries the last usable ones forward
    rather than replacing them with a silence marker. One good example is
    better than one good and one bad, so a short list is not padded; the
    unquotable lines are used only when there is **nothing** else, because
    none at all is what Part F.0 measured and is the worse failure.
    """
    everything = [str(x) for x in (*previous, *folded) if str(x).strip()]
    good = [x for x in everything if _quotable(x)]
    return (good or everything)[-want:]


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

    def quoted(self) -> str:
        """The line as one quoted example, for the summary block.

        `line` is `f"{label}: {body}"` (`SessionHistory._entry`), and the body
        has already been through `_collapse`, so the quotes cannot be closed
        by anything the speaker said. Task 14 Part F.6.
        """
        head = f"{self.label}: "
        #: BRIEF 383: ONE LABEL. With the line stamps on, `line` is
        #: `"19:48 Reachy: ..."` (and may open with a day marker), so a
        #: `startswith(head)` missed and the whole line -- label and all -- was
        #: quoted under the label again: `Reachy: "19:48 Reachy: ..."`. The
        #: label is found where it is, and only the words after it are quoted.
        at = self.line.find(head) if self.label else -1
        body = self.line[at + len(head):] if at >= 0 else self.line
        return f'{self.label}: "{body}"'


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
    #: TASK 104 ITEM 4. `SessionHistory.promises_cut` at the seal: how many
    #: bare-promise turns this region has not carried since it was last reset.
    #:
    #: IT IS HERE BECAUSE THE FIX HAD NO DURABLE RECORD THAT IT HAD EVER
    #: FIRED. Task 73 D.1's cut published this counter on `/health.history`
    #: and nowhere else, so it died with each process: across the 17 brain
    #: restarts since the fix landed, `promises_cut` appeared in ZERO ledger
    #: rows and "did the cut ever act on his history" could not be answered
    #: (results 104 §5, the same family as `/health.mind.reflective` and
    #: `intent_call.gate`). Defaulted so every construction site that predates
    #: it -- and every reader of an older row -- is unchanged.
    #:
    #: IT IS NOT `dropped`. `dropped` is the ceiling shedding its oldest
    #: entries, a capacity number; this is a turn deliberately left out of the
    #: model's view. A row from before 2026-09-25 has neither this key nor a
    #: zero for it, so a window spanning that day branches on key presence.
    promises_cut: int = 0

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
    #: Task 14 Part D.10. `input_tokens` is the estimate the deadline was
    #: sized from, `deadline_s` the deadline that estimate produced, and
    #: `kept` how many entries stayed verbatim. Without the first two, D-D1's
    #: "34 calls, 34 deadlines" was a row that said `deadline_s: 30` and never
    #: said what it was 30 seconds *for*.
    input_tokens: int = 0
    deadline_s: float = 0.0
    kept: int = 0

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

    def __init__(self, session_id: str, *, block: int, max_blocks: int | None = None,
                 tz: datetime.tzinfo | None = None,
                 robot_label: str = DEFAULT_ROBOT_LABEL,
                 turn_chars: int = HISTORY_TURN_CHARS,
                 headroom_tokens: int = RESEAL_HEADROOM_TOKENS,
                 layout: str = DEFAULT_LAYOUT,
                 fold_silence_s: float = DEFAULT_FOLD_SILENCE_S,
                 fold_backstop_blocks: int = DEFAULT_FOLD_BACKSTOP_BLOCKS) -> None:
        self.session_id = session_id
        #: `spend_down` or `per_turn`; anything else is the default. See the
        #: `LAYOUT_*` constants above for what each one costs.
        self.layout = layout if layout in HISTORY_LAYOUTS else DEFAULT_LAYOUT
        self.block = max(1, int(block))
        self.max_blocks = history_ceiling(max_blocks, self.block)
        self.robot_label = robot_label or DEFAULT_ROBOT_LABEL
        NAMES_IN_USE.note(session_id, self.robot_label)  # BRIEF 792
        #: TASK 110 B.5: the robot's timezone, for the line stamps, and the
        #: day the last entry fell on so a marker is written EXACTLY at a
        #: change and nowhere else.
        self.tz = tz
        self._last_day: str | None = None
        self.turn_chars = max(1, int(turn_chars))
        self.headroom_words = max(1, int(round(headroom_tokens * WORDS_PER_TOKEN)))
        #: Task 18 Part E: the two fold knobs. `fold_silence_s` is how long the
        #: session must have been quiet before a fold is attempted at all;
        #: `fold_backstop_blocks` is how far over the ceiling the region may
        #: run before the fold stops waiting for silence.
        self.fold_silence_s = max(0.0, float(fold_silence_s))
        self.fold_backstop_blocks = max(0, int(fold_backstop_blocks))
        self.entries: list[HistoryTurn] = []
        #: Rows of a run whose assistant row has not landed. The in-flight turn
        #: lives here, which is what keeps the current user message out of the
        #: history *and* out of the tail twice. Rules section 5: "History
        #: snapshot precedes persist ... so it is appended exactly once".
        self._pending: list[HistoryTurn] = []
        self._pending_run: str | None = None
        #: BRIEF 465 (3): the pending run is an inner-life pass, and the day
        #: marker as it stood before its first line (a skipped pass gives it
        #: back, so the next line still opens the day).
        self._pending_inner = False
        self._day_before_pending: str | None = None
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
        self.sealed_filler_units: tuple[str, ...] | None = None
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self.sealed_at: float | None = None
        #: Measured tokens per approximated token at the last seal. 1.0 until
        #: a real count has been taken. `/health.history.scale`.
        self.scale = 1.0
        self.reseeds = 0
        self.dropped = 0
        #: TASK 73 D.1. Bare-promise turns this region did not carry into the
        #: fold -- `is_bare_promise` above. Counted rather than merely done,
        #: and published on `/health.history`, because a turn left out of the
        #: model's history is an omission a reader outside the process has no
        #: other way to see. It is NOT `dropped`: `dropped` is the ceiling
        #: shedding its oldest entries and is a capacity number.
        self.promises_cut = 0
        #: BRIEF 465 (3): inner-life passes that spoke instead of thinking and
        #: were left out of this region (`spoke_instead`).
        self.spoke_skipped = 0
        #: BRIEF 687: lines he talked past, left out at ingest (the merged
        #: run's row carries their words).
        self.superseded_cut = 0
        #: BRIEF 727 (a): robot lines nobody heard (`UNDELIVERED_OUTCOMES`),
        #: left out at ingest (`append_rows`).
        self.unheard_cut = 0
        #: BRIEF 842 (3): the engine's fixed lines left out at ingest.
        self.canned_cut = 0
        #: BRIEF 727 (a): the pending run holds a line of his.
        self._pending_his = False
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
        #: BRIEF 604: the turns the fold in flight was GIVEN, as (first, last)
        #: `turns.id`, claimed by `begin_summary`. `summary_refusal` accepts an
        #: output only for the region its input was read from.
        self._fold_input: tuple[int, int] | None = None
        #: BRIEF 605: the summary the fold in flight was asked to EXTEND
        #: (`summary_messages(prior=)`), or "" when it recaps its turns alone;
        #: and the input of the last fold that was refused, or None. While a
        #: refusal stands the next fold is not the request that was refused:
        #: it is given the new turns ALONE, and its block is joined to the
        #: summary (`_fold_joins`). Region state, cleared by the fold that
        #: lands; not a count.
        self.fold_prior = ""
        self._fold_refused: tuple[int, int] | None = None
        self._fold_joins = False
        self.summary_failures = 0
        #: Task 14 Part F.6: the robot's own last replies before the fold,
        #: rendered as quoted lines and kept INSIDE the summary block, so a
        #: fold can never leave the prompt without a recent example of the
        #: robot's own voice. Carried across a re-summary and across a
        #: restart (the persisted row's `verbatim`).
        self.summary_verbatim: list[str] = []
        #: Task 14 Part D.10. The highest `turns.id` a summary has folded in
        #: (0 = none), the wall-clock instant before which no new call may be
        #: made, and the backoff that instant is computed from. All three are
        #: on `/health.history` and the first two ride the persisted state row
        #: `history.summary.<session>`, so a restart neither loses the summary
        #: nor re-summarises the turns it already covers.
        self.summary_upto = 0
        self.summary_retry_at = 0.0
        self.summary_backoff_s = 0.0
        #: Calls that did not happen because the robot was speaking. Not
        #: failures: the yield rule (`REWRITE-PLAN.md` 6.1) working.
        self.summary_deferred = 0
        #: Task 18 Part E. The wall clock of the last TERMINAL turn this region
        #: took in (the assistant row: `append_rows` joins a run to the region
        #: when its reply lands, never mid-reply), the silence timer's only
        #: state. `None` on a region nothing has been said to. It is taken from
        #: the row's own `ts` where that parses, so a brain that restarts into
        #: a quiet room folds at once rather than waiting out its own start.
        self.last_turn_at: float | None = None
        #: BRIEF 577: the first row id held out of the region for the message
        #: list's tail (`HistorySource.hold_tail`), 0 for none. Only ever
        #: moves forward, so a row that left the tail joins the region at its
        #: end and never leaves it again.
        self.hold_from = 0
        #: BRIEF 577: overheard rows inside the held range already taken in.
        self._early: set[int] = set()
        #: Folds not attempted because the session was still talking, and folds
        #: that ran on the backstop rather than on silence. Both on
        #: `/health.history`, because "the summariser did nothing for an hour"
        #: has to be readable as a decision rather than as a fault.
        self.deferred_silence = 0
        self.backstop_folds = 0
        #: When the silence gate would next open. Deliberately NOT
        #: `summary_retry_at`: that one is the failure backoff and the yield
        #: rule's deferral, and `may_summarise` refuses while it is in the
        #: future -- which would put the backstop behind the very gate it
        #: exists to overrule. The silence gate is asked separately, by
        #: `fold_ready`, and `next_fold_at` is what a caller arms on.
        self.fold_wait_until = 0.0
        #: True straight after `install_summary`: the next seal renders the
        #: whole region (summary block first, then the turns kept verbatim and
        #: whatever arrived while the call ran) and estimates the block count
        #: from the text rather than counting turns. Task 14 Part E.2 counted
        #: "1 + the turns since", which is right only while a summary folds in
        #: the WHOLE region; D.10 folds in the oldest half, so the count that
        #: restarts is one block for the summary plus however many blocks the
        #: kept turns actually measure.
        self._after_summary = False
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
        #: BRIEF 718 (5): the cut points of the rows `append_rows` is taking.
        self._cut_points: dict[int, int] = {}
        #: How many entries `_sealed_text` already contains.
        self.sealed_entries = 0
        #: `per_turn` only, task 14 Part F.6: `sealed_entries` as it stood
        #: after each seal, so the region knows where its **block boundaries**
        #: are. One seal is one block, so `_seal_marks[k-1]` is the number of
        #: entries inside the first `k` blocks and `_seal_marks[-1]` is the
        #: newest sealed block's end. The fold reads this and nothing else:
        #: the ruling is "fold the oldest half of the blocks EXCLUDING the
        #: newest", and without the marks there is no way to say which entries
        #: the newest block holds.
        self._seal_marks: list[int] = []
        self._text: str | None = None

    # -- the rows ----------------------------------------------------------
    def reset(self, boundary_seq: int) -> None:
        """A new service day. The region empties; nothing is deleted."""
        self.entries.clear()
        #: TASK 110 B.5. With the day left behind, the first line of the new
        #: day would carry a marker here and NOT carry one in the same region
        #: rebuilt from the same rows after a restart, so one set of rows would
        #: have two spellings and the rebuilt prefix would miss the cache by 8
        #: tokens and everything after them. The day belongs to the entries.
        self._last_day = None
        self._pending.clear()
        self._pending_run = None
        self._pending_inner = False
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
        self.promises_cut = 0
        self.spoke_skipped = 0
        self.superseded_cut = 0
        self.unheard_cut = 0
        self.canned_cut = 0
        self._pending_his = False
        self.summary = ""
        self.summary_words = 0
        self.summary_at = None
        self.summaries = 0
        self.summarised = 0
        self.summary_in_flight = False
        self._fold_input = None
        self.fold_prior = ""
        self._fold_refused = None
        self._fold_joins = False
        self.summary_failures = 0
        self.summary_upto = 0
        self.summary_retry_at = 0.0
        self.summary_backoff_s = 0.0
        self.summary_deferred = 0
        self.deferred_silence = 0
        self.backstop_folds = 0
        self.fold_wait_until = 0.0
        self.last_turn_at = None
        self.hold_from = 0
        self._early = set()
        self.summary_verbatim = []
        self._after_summary = False
        self._sealed_text = ""
        self.sealed_entries = 0
        self._seal_marks = []
        self._text = None

    def pending_row_ids(self) -> list[int]:
        """BRIEF 687: the user rows held pending, so `HistorySource.refresh`
        can ask whether the merge has since marked one superseded."""
        return [e.row_id for e in self._pending if e.role == "user"]

    def append_rows(self, rows: Sequence[Mapping[str, Any]],
                    *, tool_calls_by_run: Mapping[str, int] | None = None,
                    superseded: Sequence[int] | set[int] | None = None,
                    cut_points: Mapping[int, int] | None = None) -> int:
        """Take `turns` rows in id order; return how many entries were added.

        A run's rows are held back until its assistant row lands, so a turn
        joins the history **once the run is terminal** and never mid-reply.
        A run that never wrote an assistant row -- the superseded-merge abort
        of rules section 5 -- is flushed as it stands the moment a later run
        appears, so one missing reply cannot wedge the region forever.

        TASK 73 D.1. `tool_calls_by_run` maps `run_id` to that run's
        `tool_loop.calls` total, and an assistant row whose run is in the map
        with a zero, whose text opens with a look-it-up promise, is not
        carried (`is_bare_promise`). A run ABSENT from the map is carried:
        see that function for why the absence must fall on that side.
        `HistorySource.refresh` builds the map; a caller that passes none
        cuts nothing, which is this method's pre-D.1 behaviour exactly.

        The cut happens HERE, at ingest, and that is what keeps the seal
        still. The entry never enters `entries`, so it is never rendered into
        `_sealed_text` and no byte the engine already holds moves; the region
        simply carries one line fewer into the block it is filling. Editing
        an ALREADY-SEALED region would be the expensive shape -- Part C's arm
        1 rebuilt the region with the rows removed and its first request read
        `cached 19200` against a 24 000-token seal, 4 800 tokens re-prefilled
        -- and this path never does that. Measured in
        `tests/rules/test_promise_history_cut.py`.

        BRIEF 687. A LINE HE TALKED PAST is left out at ingest too, by the
        same rule and for the same reason. Its row (`superseded_by` set,
        `row_keys.is_superseded`) is never made an entry; and since his row is
        written at its run's start and only marked when the merged run's row
        is appended, a row taken in BEFORE the mark is still `_pending` -- its
        run wrote no reply -- and is dropped from there when `superseded`
        (the ids `HistorySource.refresh` read back as marked) names it. It
        joins the region only when a later run's row flushes it, and by then
        that row exists and the mark with it, so no sealed byte ever moves.

        BRIEF 718 (5). A LINE HE BARGED IS THE WORDS HE HEARD. `cut_points`
        (`turns.id -> spoken_chars`, `HistorySource.cut_points`) ends a cut
        reply where the tail ends it (`said_line`), at ingest like the cuts
        above, so the region never keeps what he did not hear and no sealed
        byte moves. A cut with no point known is kept whole, as the tail does.
        """
        added = 0
        calls = tool_calls_by_run or {}
        self._cut_points = dict(cut_points or {})
        cut = set(superseded or ())
        if cut and self._pending:
            kept = [e for e in self._pending if not (e.role == "user" and e.row_id in cut)]
            if len(kept) != len(self._pending):
                self.superseded_cut += len(self._pending) - len(kept)
                if not kept:
                    self._last_day = self._day_before_pending
                self._pending[:] = kept
        for row in rows:
            row_id = int(row.get("id") or 0)
            if row_id <= self.last_row_id or row_id <= self.boundary_seq:
                continue
            if row_id in self._early:
                #: Taken in early (room speech, below); the cursor passes it
                #: only once nothing held lies before it.
                if not self.hold_from or row_id < self.hold_from:
                    self.last_row_id = row_id
                continue
            if self.hold_from and row_id >= self.hold_from:
                #: BRIEF 577: in the tail, not the region; read again next
                #: time. The silence timer still hears its reply.
                if row.get("role") == "assistant":
                    at = row_epoch(row)
                    self.last_turn_at = (at if self.last_turn_at is None
                                         else max(self.last_turn_at, at))
                elif (row.get("role") == "user" and row.get("run_id") is None
                      and row.get("source") == OVERHEARD_SOURCE):
                    #: Room speech is not the conversation: it joins the
                    #: region at once, as 531 has it, so his arrival never
                    #: finds it open; the tail never carries it.
                    self._early.add(row_id)
                    entry = self._entry(row_id, None, "user", row)
                    if entry is not None:
                        self.entries.append(entry)
                        self.lines_words += entry.words
                        self._text = None
                        added += 1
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
                self._pending_inner = False
                self._pending_his = False
            if not self._pending:
                self._day_before_pending = self._last_day
            if role == "user" and row.get("source") == INNER_LIFE_ROW_SOURCE:
                self._pending_inner = True
            if role == "user" and (is_superseded(row) or row_id in cut):
                #: BRIEF 687: never an entry, so never a line or a day marker.
                self.superseded_cut += 1
                entry = None
            elif (role == "assistant" and not self._pending_inner
                  and str(row.get("speech_outcome") or "") in UNDELIVERED_OUTCOMES):
                #: BRIEF 727 (a): A LINE THAT WAS NOT HEARD IS NOT IN THE
                #: HISTORY AS SAID, as the tail leaves it out (`said_line`) and
                #: 718 (5) ends a barged one where he stopped hearing it. A
                #: reply to him is his turn's silence (the marker an empty
                #: SILENT run gets); a line the robot started itself and never
                #: said leaves the region whole, its marker line with it. At
                #: ingest, so no sealed byte moves; the row is untouched.
                self.unheard_cut += 1
                if self._pending_his:
                    entry = self._entry(row_id, run, role, {**row, "text": ""})
                else:
                    self._pending.clear()
                    self._last_day = self._day_before_pending
                    entry = None
            else:
                if role == "user" and row_label(row).kind == "his":
                    self._pending_his = True
                entry = self._entry(row_id, run, role, row,
                                    inner=role == "assistant" and self._pending_inner)
            if entry is not None and role == "assistant" and is_canned(row.get("text")):
                #: BRIEF 842 (3): A CANNED LINE IS NOT A LINE OF HIS
                #: CONVERSATION (`context/canned.py`). Left out at ingest like
                #: a bare promise; the user row it answered stays, so the
                #: words he said reach the first real reply.
                self.canned_cut += 1
                entry = None
            if (entry is not None and role == "assistant"
                    and is_bare_promise(strip_unknown_brackets(str(row.get("text") or "")),
                                        calls.get(run) if run else None)):
                # Task 73 D.1. Left out of the MODEL's history and out of
                # nothing else: the `turns` row and every ledger row of this
                # run are untouched, and the transcript reads as it was
                # spoken. The user turn it answered is NOT cut -- Part C's
                # arm 1 dropped rows 7298 and 7302 and kept 7297 and 7300 --
                # so the question stays and only the empty promise goes.
                self.promises_cut += 1
                entry = None
            if (role == "assistant" and self._pending_inner
                    and spoke_instead(str(row.get("text") or ""))):
                #: BRIEF 465 (3): the pass that answered instead of thinking
                #: is left out WHOLE -- its marker line and its reply -- so no
                #: later pass learns from it. At ingest, like D.1's cut: the
                #: `turns` rows are untouched and no sealed byte moves.
                self._pending.clear()
                self._last_day = self._day_before_pending
                self.spoke_skipped += 1
                entry = None
            if entry is not None:
                self._pending.append(entry)
            if run is None and role == "user" and row.get("source") == OVERHEARD_SOURCE:
                #: BRIEF 531: AN OVERHEARD LINE HAS NO REPLY TO WAIT FOR. Held
                #: pending like a run's user row, it joined the region only
                #: when the NEXT turn's own row flushed it -- after every seal
                #: and warm -- so an arrival after an absence prefilled every
                #: line the music left (step 0: 24000 cached of 36921). It
                #: joins now, so a seal can take it before he is back.
                added += self._flush_pending()
            if role == "assistant":
                # Terminal: the pair is complete and joins the region. This
                # runs whether or not the entry was kept: a cut promise is
                # still a terminal turn, so the user row it holds pending must
                # still flush and the silence timer must still arm. (Before
                # D.1 the only `entry is None` was an empty user row, which
                # never reached this branch, and `continue` was safe.)
                added += self._flush_pending()
                self._pending_run = None
                self._pending_inner = False
                self._pending_his = False
                # Task 18 Part E: the silence timer arms on every terminal
                # turn, whether or not this region is anywhere near its
                # ceiling. It is the session's clock, not the fold's.
                self.last_turn_at = row_epoch(row)
        if self._early:
            self._early = {i for i in self._early if i > self.last_row_id}
        return added

    def _entry(self, row_id: int, run: str | None, role: str,
               row: Mapping[str, Any], *, inner: bool = False) -> HistoryTurn | None:
        raw = str(row.get("text") or "")
        #: BRIEF 697 B (7): an inner-life pass's earlier IDEA lines teach only
        #: the sentence shape (`idea_examples`); rendering only.
        text = _collapse(idea_examples(raw) if inner else raw)
        #: BRIEF 533: the label is `row_label`'s, the one labelling recall
        #: shares; the BODY and the rows left out are the history's own.
        head = row_label({**row, "role": role}, robot_label=self.robot_label)
        if head.kind == "reply":
            # BRIEF 400: the reply's tags stay (the model learns its tag habit
            # from its own lines) and any other bracket goes, or the model
            # reads back the `[whisper]` the speaker never said and writes
            # more of it. The `turns` row is untouched.
            text = _collapse(strip_unknown_brackets(text))
            if row.get("speech_outcome") == "cut" and text:
                #: BRIEF 718 (5): as the tail ends it (`cut_line`).
                text = cut_line(text, self._cut_points.get(row_id))
            # `compaction.py:43-52`: the marker, never the draft. This brain
            # persists `""` for a SILENT run, so empty *is* the silence.
            body = text or SILENT_MARKER
        elif head.kind == "note":
            #: BRIEF 398 (1), on 383's note: A NOTE IS NOT A LINE OF THE
            #: CONVERSATION AT ALL. 383 rendered it unlabelled, "(my own note,
            #: not speech: ...)" -- still a line of the transcript, which the
            #: model may answer or quote. The wake reaches the model where an
            #: instruction goes, in its own turn's system position
            #: (`engine.note_in_instruction_position`), and the history
            #: carries the reply it led to and nothing of the note. The
            #: `turns` row is untouched.
            return None
        elif head.kind == "robot_path":
            #: TASK 137 E2, widened to all four robot paths by task 163.
            #: Checked BEFORE the empty-text return below, so such a row can
            #: never fall through to the user arm by being empty. `None`
            #: keeps the row's own words -- `presence` only needed its
            #: ATTRIBUTION fixed, not its text hidden.
            body = head.marker if head.marker is not None else (text or SILENT_MARKER)
        else:
            #: BRIEF 509 (overheard) and 383 (1) (his name): `row_label`.
            if not text:
                return None
            body = text
        NAMES_IN_USE.note(self.session_id, head.label)  # BRIEF 792
        #: BRIEF 959 (a): a line of his he TYPED says so, from the row's own
        #: `source`, fixed here as the line joins the region.
        label = (typed_head(head.label, row.get("source")) if head.kind == "his"
                 else head.label)
        clipped = _clip(body, self.turn_chars)
        line = f"{label}: {clipped}" if label else clipped
        if history_line_stamps():
            # TASK 110 B.5. Both the stamp and the day come from THIS ROW's
            # ts, so the line is fixed when it is written. The marker is baked
            # into the line rather than inserted at render time, so every
            # reader that joins these lines -- the prompt, the seal, the
            # unsealed tail -- sees the same bytes without each having to know
            # about days.
            at = line_epoch(row)
            if at is not None:
                day = line_day(at, self.tz)
                line = f"{line_stamp(at, self.tz)} {line}"
                #: A marker at the region's START as well as at every date
                #: change (the planning session's ruling, 2026-09-25, on the
                #: literal reading this first shipped as): with it only at a
                #: change, the first line's date was never stated and every
                #: stamp before the first change was a dayless `09:14`. It is
                #: 8 tokens once per region, and `_last_day` is None both for
                #: a fresh region and for one rebuilt from the store, so the
                #: two produce the same bytes here as everywhere else.
                if day != self._last_day:
                    line = DAY_MARKER.format(day=day_label(at, self.tz)) + "\n" + line
                self._last_day = day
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
        """`per_turn` at its ceiling, with no call in flight and none owed.

        The replacement for drop-oldest, and the reason `per_turn` has no
        drop-oldest: Part E.6 measured the turn after a drop paying 8.2 s,
        because dropping the oldest block shifts every byte above it and the
        whole region is re-prefilled.
        """
        return self.may_summarise()

    def may_summarise(self, now: float | None = None) -> bool:
        """`needs_summary` with the clock made explicit, for the backoff.

        Task 14 Part D.10, the third part of the D-D1 fix. Before it, a summary
        that failed was re-made at the **next terminal turn** -- so on `reachy`,
        where the call could not succeed at all, one was issued every ~50 s for
        the life of the process. The retry is now the integrations' shape: 60 s
        after the first failure, doubling to a 10-minute cap, cleared the
        moment one lands.
        """
        if self.layout != LAYOUT_PER_TURN or not self.entries:
            return False
        if self.summary_in_flight or not self.at_ceiling:
            return False
        at = time.time() if now is None else float(now)
        if self.summary_retry_at and at < self.summary_retry_at:
            return False
        if self.summary_at and at - self.summary_at < SUMMARY_MIN_INTERVAL_S:
            # Task 14 Part F.6: the fold is now a fraction of the BLOCKS, and
            # a ceiling low enough that one fold cannot get under it would
            # otherwise summarise on every seal. The region is served in full
            # while it waits, exactly as it is while a call is in flight.
            return False
        return True

    # -- the fold's two gates (task 18 Part E) -----------------------------
    def silent_for(self, now: float | None = None) -> float:
        """Seconds since the last terminal turn. `inf` on a region with none.

        `inf` rather than 0 on purpose: a region rebuilt from the store with
        no turn of its own has nothing to wait for, and a session nobody is
        talking to is the definition of quiet.
        """
        if self.last_turn_at is None:
            return float("inf")
        at = time.time() if now is None else float(now)
        return max(0.0, at - self.last_turn_at)

    @property
    def at_backstop(self) -> bool:
        """Ceiling plus `fold_backstop_blocks` SEALED blocks: fold regardless.

        Sealed blocks, not the open one, because that is the count the ceiling
        itself is expressed in (`at_ceiling`) and the count task 14 F.6.2.3
        watched go 8 -> 10 under speech. `fold_backstop_blocks = 0` makes this
        the ceiling itself, which is the pre-task-18 behaviour: no wait at all.
        """
        return self.sealed_blocks >= self.max_blocks + self.fold_backstop_blocks

    def fold_wait_s(self, now: float | None = None) -> float:
        """How much longer the silence gate has to run. 0 when it is open."""
        if self.at_backstop:
            return 0.0
        return max(0.0, self.fold_silence_s - self.silent_for(now))

    def fold_ready(self, now: float | None = None) -> bool:
        """`may_summarise`, and the room has stopped talking (or the backstop).

        The task 14 ruling in one line (`docs/rules/brain-core.md` section 8):
        the fold waits for `fold_silence_s` of session silence, and at
        ceiling + `fold_backstop_blocks` it stops waiting. The seal and the
        warm are NOT gated on any of this -- they still run after every
        terminal turn, which is what keeps the region's cost at ~45 ms a block
        while it waits.
        """
        at = time.time() if now is None else float(now)
        if not self.may_summarise(at):
            return False
        return self.at_backstop or self.silent_for(at) >= self.fold_silence_s

    def defer_for_silence(self, now: float | None = None) -> float:
        """The region wants a fold and the session is still talking.

        Not a failure and not the yield rule's deferral either: no call was
        made, nothing was refused, and the backoff is untouched. It rides the
        same `summary_retry_at` the other two deferrals use, so the one armed
        retry in `Brain._arm_summary_retry` covers all three. Returns the wait.
        """
        at = time.time() if now is None else float(now)
        wait = self.fold_wait_s(at)
        self.deferred_silence += 1
        self.fold_wait_until = max(self.fold_wait_until, at + wait)
        return wait

    def next_fold_at(self) -> float:
        """The earliest wall-clock instant a fold is worth attempting.

        The furthest out of the three things that hold one back: the failure
        backoff and the yield rule's deferral (both `summary_retry_at`), and
        the silence gate (`fold_wait_until`) -- except at the backstop, where
        the silence gate does not apply at all. It is what
        `Brain._arm_summary_retry` sleeps until, so ONE armed task covers
        every reason a fold is waiting.
        """
        if self.at_backstop:
            return self.summary_retry_at
        return max(self.summary_retry_at, self.fold_wait_until)

    def note_backstop_fold(self) -> None:
        """This fold ran on the backstop, not on silence. One counter, so the
        two branches of the ruling can be told apart from outside."""
        self.backstop_folds += 1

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

    def register_line(self) -> str:
        """The summary block's first sentence, in the robot's own voice."""
        return SUMMARY_REGISTER.format(robot=self.robot_label)

    def summary_block_lines(self) -> list[str]:
        """The whole summary block, or nothing when there is no summary.

        Four parts, in this order, and each is there for a measured reason
        (task 14 Part F.0 and the ruling quoted at `SUMMARY_REGISTER`):

        1. the marker and the note -- a condensation must be legible as one;
        2. the **register line**, in the first person, so the block reads as
           the robot's own recap rather than a third-person report on the
           person it is talking to;
        3. the model's recap;
        4. the robot's own last replies before the fold, **verbatim**, so the
           prompt keeps recent examples of this robot's voice however much of
           the transcript the fold took.
        """
        if not self.summary:
            return []
        parts = ["", SUMMARY_MARKER, "", SUMMARY_NOTE, "", self.register_line(),
                 "", self.summary]
        if self.summary_verbatim:
            parts += ["", SUMMARY_VERBATIM_NOTE, *self.summary_verbatim]
        return parts

    def summary_block_words(self) -> int:
        return _words("\n".join(self.summary_block_lines()))

    def lines_text(self) -> str:
        """Header, intro, the summary block if there is one, then one line per
        entry. Cached; grows by append only between summaries."""
        if not self.entries:
            return ""
        if self._text is None:
            parts = [HISTORY_HEADER, "", HISTORY_INTRO]
            parts += self.summary_block_lines()
            parts += [""] + [e.line for e in self.entries]
            self._text = "\n".join(parts)
        return self._text

    def recap_lines(self, n: int) -> list[str]:
        """The last `n` entry lines, oldest first, for task 110 B.2's recap.

        **FROM THE REGION, WHICH IS THE ONE THE PROMPT IS BUILT FROM**, and not
        from a copy taken earlier: `ContextAssembler.build` calls
        `refresh_history` before it reads this, so the entries here are the
        rows the store has now. A recap assembled from a stale copy would show
        the turn before last and be worse than no recap, because it would look
        right.

        Returns fewer than `n` when the session has fewer, and `[]` on a
        session with no exchange yet — the first turn has nothing to recap and
        must carry no block at all.
        """
        if n <= 0 or not self.entries:
            return []
        return [e.line for e in self.entries[-n:]]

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
        return "\n\n" + lines + (align_filler(words, self.sealed_filler_units)
                                   if words > 0 else "\n")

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
            self._seal_marks = []
            self._text = None
        return dropped

    # -- the summary that replaces the sealed blocks (task 14 Part E.2) ----
    def foldable_blocks(self) -> list[int]:
        """The seal marks a fold may cut on: every one but the newest block's.

        `_seal_marks[-1]` ends the newest sealed block and is dropped here,
        which is the whole of "the newest sealed block is never folded". With
        two blocks sealed that leaves one mark, so the fold takes one block --
        the ruling's own case.
        """
        marks = [m for m in self._seal_marks if 0 < m <= len(self.entries)]
        return marks[:-1]

    def summary_split(self, fraction: float = SUMMARY_FRACTION) -> int:
        """How many of the oldest entries one summary folds in.

        **The oldest half of the blocks, excluding the newest** (task 14 Part
        F.6). One `per_turn` seal is one block, so the marks left by the seals
        are the block boundaries: drop the newest, take that fraction of what
        is left rounded *up*, and cut on the mark it lands on. At a ceiling of
        eight that folds four blocks and keeps four -- the newest sealed turn
        among them, always.

        Part F.0 is why the newest is excluded. The fold used to take half the
        *entries* wherever that landed, so the region behind the summary got
        shorter at every fold, and by the end every verbatim exchange left in
        it was `fragment` -> `"I hear you."`: a fourteen-line few-shot
        demonstration of the collapsed reply, sealed there by the collapse.
        Whatever else a fold does, it now leaves the last sealed exchange
        standing.

        The fraction-of-entries rule is kept as the fallback for a region with
        no marks -- `spend_down`, or a region rebuilt from the store and not
        yet sealed. Either way the cut lands on a **run boundary**, so a
        person's line and the robot's answer to it are summarised together or
        not at all: half a run in the condensation and half of it verbatim
        would read as two different exchanges.
        """
        n = len(self.entries)
        if n <= 1:
            return n
        share = max(0.05, min(1.0, float(fraction)))
        marks = self.foldable_blocks()
        if marks:
            blocks = max(1, min(len(marks), math.ceil(len(marks) * share)))
            cut = min(n - 1, marks[blocks - 1])
        else:
            cut = max(1, min(n - 1, int(n * share)))
        run = self.entries[cut - 1].run_id
        if run is not None:
            while cut < n and self.entries[cut].run_id == run:
                cut += 1
            if cut >= n:  # the whole region is one run: keep it whole
                cut = n
        return cut

    def begin_summary(self, fraction: float = SUMMARY_FRACTION) -> tuple[str, int, int]:
        """Claim the summary call. Returns (text to summarise, up to, turns).

        The region is left exactly as it is: it keeps serving every turn,
        verbatim, until `install_summary` lands. There is no window in which
        the robot has no history -- which is the difference between this and
        drop-oldest, where the turns are gone the moment the reseal runs.

        `up to` is the highest `turns.id` the summary covers. Turns that arrive
        while the call is in flight are past it and stay verbatim, which is
        what "the count restarts at the summary plus the turns since" means.

        **The oldest half, not the whole region** (task 14 Part D.10, D-D1 fix
        (b)). Part E.2 summarised everything the region held, which is fine on
        a 16-turn probe (934 prompt tokens) and is not fine on the robot: on
        `reachy` the same call carried **16,590 tokens** and its 30 s deadline
        never had a chance. Folding the oldest half keeps the prompt bounded
        whatever the ceiling is, keeps the newest half **verbatim**, and leaves
        a region that is the summary block plus the turns nobody has finished
        talking about.

        BRIEF 605: the text is the TURNS the fold takes, and nothing else. An
        existing summary is not in it: it is `fold_prior`, which the request
        carries as the note the turns extend (`summary_messages(prior=)`), so
        a second summary still condenses the first rather than dropping it,
        but the model is asked about the new turns, not handed a recap to
        recap. And a fold claimed while a refusal stands (`refuse_summary`)
        is NOT the request that was refused: `fold_prior` is empty, the model
        recaps the new turns alone, and `install_summary` joins that block to
        the summary as a second block (`_fold_joins`).
        """
        cut = self.summary_split(fraction)
        lines = [e.line for e in self.entries[:cut]]
        self._fold_joins = bool(self.summary) and self._fold_refused is not None
        self.fold_prior = "" if self._fold_joins else self.summary
        if self.fold_prior:
            text = "\n".join(lines)
        else:
            text = "\n".join([HISTORY_HEADER, "", HISTORY_INTRO, "", *lines])
        self.summary_in_flight = True
        self._fold_input = (self.entries[0].row_id, self.entries[cut - 1].row_id)
        return text, self.entries[cut - 1].row_id, cut

    def summary_refusal(self, text: str, upto_row_id: int) -> str | None:
        """BRIEF 604: why this fold's output may not replace the turns, or None.

        A fold's output is accepted only if it was made from the turns it
        replaces. Three ways it is not:

        * nothing claimed it: no `begin_summary` gave a model these turns, or
          the region no longer begins with the turn the input began with (it
          was reset or rebuilt under the call);
        * it would pop a turn past the last one its input carried;
        * it is the prior summary unchanged while it folds turns. On gx10-1
          on 11-23 (04:41Z to 05:43Z) five `reachy` folds were each given 15
          to 40 new turns and Tier A handed back the 579-character summary it
          was given, word for word (139 completion tokens each time); the
          install popped the turns, and the prompt forgot 157 turns of the
          evening.

        An empty body is not a refusal here: `install_summary` returns 0 for
        it and the caller treats it as a failed call, as before.
        """
        body = summary_body(text)
        if not body:
            return None
        folds = [e for e in self.entries if e.row_id <= int(upto_row_id)]
        if not folds:
            return None
        claim = self._fold_input
        if claim is None or self.entries[0].row_id != claim[0]:
            return "it was not made from the turns the region holds"
        if int(upto_row_id) > claim[1]:
            return "it would fold turns its input did not carry"
        #: BRIEF 615: the model is shown the note cut to its last lines
        #: (`fold_note`), so that clip handed back is the same echo.
        if self.summary and body in (self.summary, fold_note(self.summary)):
            return "it is the prior summary unchanged"
        return None

    def refuse_summary(self) -> None:
        """BRIEF 604: the output was refused (`summary_refusal`). NOTHING IS
        WRITTEN: the turns stay in the region, verbatim, and the summary stays
        what it was. Not a failure, so no backoff; not a deferral, so no retry
        is armed: the region is still at its ceiling, so the next seal finds
        the fold due again by its own state (`needs_summary`), with whatever
        the room has said since in its input. No counter, timer or cap.

        BRIEF 605: and that next fold is not this request again. The refusal
        is remembered (`_fold_refused`) until a fold lands, and while it
        stands `begin_summary` gives the model the new turns alone and the
        block it writes is joined to the summary."""
        self.summary_in_flight = False
        self._fold_refused = self._fold_input or self._fold_refused
        self._fold_input = None
        self.summary_retry_at = 0.0
        self.fold_wait_until = 0.0

    def drop_unsummarised(self, upto_row_id: int) -> int:
        """BRIEF 605: AT THE CONTEXT'S HARD EDGE, A REFUSED FOLD'S TURNS LEAVE
        THE PROMPT'S HISTORY WITHOUT A SUMMARY. A CORRECTNESS BOUND, NOT A
        TUNING ONE: at the edge (`Brain._history_at_hard_edge`) the next
        request cannot be made at all until the region is smaller, and the
        fold that would have made it smaller was refused (`summary_refusal`),
        so the oldest turns -- the ones that fold was given, up to
        `upto_row_id` -- go. THE ONLY PLACE A `per_turn` REGION DROPS A TURN
        UNSUMMARISED. Nothing is deleted: the `turns` rows are whole and
        recall reaches them; the summary stays what it was and so does
        `summary_upto`, because no summary covers them. The seal is cleared,
        as an install clears it, so the caller re-seals. Returns how many
        entries left; the caller logs one WARNING with that count."""
        self.summary_in_flight = False
        self._fold_input = None
        self._fold_joins = False
        self.fold_prior = ""
        dropped = 0
        while self.entries and self.entries[0].row_id <= int(upto_row_id):
            gone = self.entries.pop(0)
            self.lines_words -= gone.words
            dropped += 1
        if dropped:
            self.dropped += dropped
            self._sealed_text = ""
            self.sealed_entries = 0
            self._seal_marks = []
            self.sealed_blocks = 0
            self.sealed_filler_words = 0
            self.sealed_lines_words = 0
            self.sealed_tokens = 0
            self._text = None
        return dropped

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
        if self.summary_refusal(body, upto_row_id) is not None:
            #: BRIEF 604: a fold not made from the turns it replaces takes
            #: none of them. The caller asks `summary_refusal` first and says
            #: why; this is the guard no caller can skip.
            return 0
        self._fold_input = None
        if self._fold_joins and self.summary:
            #: BRIEF 605: a refused fold's rerun recapped the new turns ALONE;
            #: its block is joined to the summary, which it extends.
            body = self.summary + SUMMARY_JOIN + body
        self._fold_refused = None
        self._fold_joins = False
        self.fold_prior = ""
        stamp = time.time() if now is None else now
        folded = 0
        replies: list[str] = []
        while self.entries and self.entries[0].row_id <= upto_row_id:
            gone = self.entries.pop(0)
            self.lines_words -= gone.words
            if gone.role == "assistant":
                replies.append(gone.quoted())
            folded += 1
        # The robot's last replies among the turns this fold takes away. They
        # go INSIDE the block, so the prompt keeps examples of the robot's own
        # voice however much of the transcript the fold took (task 14 Part
        # F.6, and Part F.0 for what their absence cost). A fold with fewer
        # than two usable replies in it keeps the previous block's, oldest
        # dropped first -- which is also what makes a re-summary carry them
        # forward -- and `_pick_verbatim` is what "usable" means.
        kept_replies = _pick_verbatim(self.summary_verbatim, replies)
        self.summary = body
        self.summary_verbatim = kept_replies
        words = self.summary_block_words()
        self.lines_words += words - self.summary_words
        self.summary_words = words
        self.summary_at = stamp
        self.summaries += 1
        self.summarised += folded
        self.summary_in_flight = False
        self.summary_upto = max(self.summary_upto, int(upto_row_id))
        # One that landed clears the backoff: the next ceiling is a fresh
        # event, not the next attempt at this one.
        self.summary_retry_at = 0.0
        self.summary_backoff_s = 0.0
        # Task 18 Part E: and the silence gate's own wait, so a fold that
        # landed does not leave the next one waiting on a stale instant.
        self.fold_wait_until = 0.0
        # The count restarts at the summary block plus the blocks the turns
        # that were KEPT verbatim measure -- `seal` estimates that from the
        # text, which is the only honest count once the fold is a fraction.
        self._after_summary = True
        # The region's first bytes have changed, so none of it is cached any
        # more and none of it may be treated as frozen: the next seal renders
        # it whole (summary block first, then the turns since) and re-warms it.
        self._sealed_text = ""
        self.sealed_entries = 0
        # The block boundaries went with them. The next seal re-measures the
        # whole region, so the turns kept verbatim become the first mark and
        # every turn after it adds its own.
        self._seal_marks = []
        self.sealed_blocks = 0
        self.sealed_filler_words = 0
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self._text = None
        return folded

    def fail_summary(self, *, now: float | None = None) -> float:
        """The call did not come back. Keep the region and back off.

        "What if the summary call fails: keep the region at the ceiling and
        retry, never block a turn." The region is untouched, so the robot still
        remembers everything it did a second ago.

        **When** it retries is task 14 Part D.10's change. Part E.2 retried at
        the next terminal turn, which on `reachy` meant 34 calls that could not
        succeed, one every ~50 s, each holding a Tier A slot for its whole 30 s
        deadline (D.9.6, D-D1). The retry is now 60 s after the first failure,
        doubling to a 10-minute cap -- the shape task 12 Part D set for the
        integration probes -- and `install_summary` clears it. Returns the
        wait, for the caller's log line.
        """
        at = time.time() if now is None else float(now)
        self.summary_in_flight = False
        self._fold_input = None
        self.summary_failures += 1
        wait = (SUMMARY_RETRY_MIN_S if self.summary_backoff_s <= 0 else
                min(SUMMARY_RETRY_MAX_S, self.summary_backoff_s * SUMMARY_RETRY_FACTOR))
        self.summary_backoff_s = wait
        self.summary_retry_at = at + wait
        return wait

    def defer_summary(self, *, now: float | None = None,
                      wait: float = SUMMARY_HELD_RETRY_S) -> None:
        """The call did not happen: the robot was speaking. Not a failure.

        `REWRITE-PLAN.md` 6.1's yield rule reaches the summariser at two
        places -- here, before the region is even claimed, and structurally at
        the gateway (`ModelGateway._check_ambient_hold`). Neither counts
        against the backoff: nothing was tried and nothing failed.
        """
        at = time.time() if now is None else float(now)
        self.summary_in_flight = False
        self._fold_input = None
        self.summary_deferred += 1
        self.summary_retry_at = max(self.summary_retry_at, at + max(0.0, float(wait)))

    def adopt_summary(self, text: str, upto_row_id: int, *,
                      at: float | None = None, covered: int = 0,
                      verbatim: Sequence[str] = ()) -> bool:
        """Install a summary this process did not write: the persisted one.

        Task 14 Part D.10, D-D1 fix (d). Part E.2 left the summary in memory
        only, so a restart rebuilt the region from `turns`, found it over the
        ceiling and paid for the same condensation again (E.2.12.4, "the robot
        can pay two summaries either side of a restart" -- and on `reachy`,
        where the call never completed, it paid for it every ~50 s forever).
        The `state` row `history.summary.<session>` carries the text and the
        turn range; `HistorySource.refresh` adopts it before the first row is
        read, so the turns it covers are never replayed at all.

        Only ever called on an empty region (a fresh process, or a region just
        reset by a day boundary), which is why it does not have to fold
        anything: `last_row_id` moves up to the range's end and `refresh`
        starts there.
        """
        body = summary_body(text)
        if not body or self.entries or self.summary:
            return False
        self.summary = body
        # Task 14 Part F.6: the quoted replies ride the persisted row, so a
        # restart does not lose the robot's own examples of its own voice --
        # the region they were folded out of is not replayed either.
        self.summary_verbatim = _pick_verbatim(
            [], [line for line in (_collapse(str(v)) for v in (verbatim or ())) if line])
        self.summary_words = self.summary_block_words()
        self.lines_words += self.summary_words
        self.summary_at = at
        self.summary_upto = int(upto_row_id)
        self.summarised += max(0, int(covered))
        self.last_row_id = max(self.last_row_id, int(upto_row_id))
        self._text = None
        return True

    def invalidate_seal(self) -> bool:
        """The prefix this region was sealed ONTO has moved. Drop the seal.

        Task 70 Part A.3. A seal is a measurement of this region taken above
        one particular base (`seal`'s `base_tokens`) and a set of bytes padded
        to a boundary above it; when the base moves -- a realign after a tool
        family lands, the 04:00 prelude rebuild -- both are wrong, and neither
        announces it. Nothing below the region's first byte is cached any more
        either, so there is nothing to preserve by keeping the old bytes.

        The same fields `install_summary` clears, and for the same reason it
        clears them: the next seal must render the region whole and re-measure
        it, rather than treat what is already sealed as frozen. Returns
        whether there was a seal to drop, so a caller can say what it did.
        """
        had = self.sealed_blocks > 0 or bool(self._sealed_text)
        self._sealed_text = ""
        self.sealed_entries = 0
        self._seal_marks = []
        self.sealed_blocks = 0
        self.sealed_filler_words = 0
        self.sealed_lines_words = 0
        self.sealed_tokens = 0
        self._text = None
        return had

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
        if self._after_summary:
            # Straight after `install_summary`: one block for the summary plus
            # whatever the turns kept verbatim measure. The estimate is the
            # same cheap word count the first seal of a process uses, and for
            # the same reason -- the region's first bytes have just moved, so
            # there is nothing sealed to count from.
            want = max(1, self.estimated_blocks)
            self._after_summary = False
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
            # One seal is one block, so this seal's end is a block boundary
            # and the fold has somewhere to cut (task 14 Part F.6). A seal
            # that added nothing (the ceiling's re-pad) does not add a mark.
            if not self._seal_marks or self._seal_marks[-1] != self.sealed_entries:
                self._seal_marks.append(self.sealed_entries)
            approx = _words(self._sealed_text) / WORDS_PER_TOKEN
        else:
            approx = (self.head_words + self.lines_words + aligned.filler_words
                      + _ALIGN_HEAD_WORDS) / WORDS_PER_TOKEN
        self.scale = min(2.0, max(0.5, region_tokens / approx)) if approx > 0 else 1.0
        self.sealed_blocks = blocks
        self.sealed_filler_words = aligned.filler_words
        #: 405: the units the seal was counted with, for `region_text`.
        self.sealed_filler_units = aligned.units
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
            # TASK 104 ITEM 4. The counter as it stands at this seal, so the
            # fold's own ledger row says whether task 73 D.1 has ever fired.
            promises_cut=self.promises_cut,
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
            # Task 73 D.1: bare-promise turns this region did not carry.
            "promises_cut": self.promises_cut,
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
            # Task 14 Part F.6: the register line and the quoted replies are
            # what stop a fold from taking the robot's own voice out of the
            # prompt (Part F.0), so both are visible from outside the process.
            "summary_register": self.register_line() if self.summary else "",
            "summary_verbatim": list(self.summary_verbatim),
            "summary_blocks": list(self._seal_marks),
            "summary_at": self.summary_at,
            "summary_in_flight": self.summary_in_flight,
            "summary_failures": self.summary_failures,
            # Task 14 Part D.10: the turn range the summary covers, the
            # backoff, and the calls the yield rule deferred. Without these
            # `summary_failures: 12` was the only visible symptom of D-D1 and
            # it said nothing about why or when the next attempt would be.
            "summary_upto": self.summary_upto,
            "summary_backoff_s": self.summary_backoff_s,
            "summary_retry_at": self.summary_retry_at,
            "summary_deferred": self.summary_deferred,
            # Task 18 Part E: the fold's two gates, and why it is or is not
            # folding right now. `silent_for_s` is the live silence timer,
            # `deferred_silence` counts the folds the timer held back, and
            # `backstop_folds` counts the ones that ran anyway at ceiling + N.
            "fold_silence_s": self.fold_silence_s,
            "fold_backstop_blocks": self.fold_backstop_blocks,
            "backstop_blocks": self.max_blocks + self.fold_backstop_blocks,
            "last_turn_at": self.last_turn_at,
            "silent_for_s": (None if self.last_turn_at is None
                             else round(self.silent_for(), 3)),
            "at_ceiling": self.at_ceiling,
            "at_backstop": self.at_backstop,
            "fold_ready": self.fold_ready(),
            "deferred_silence": self.deferred_silence,
            "backstop_folds": self.backstop_folds,
            "fold_wait_until": self.fold_wait_until,
            "next_fold_at": self.next_fold_at(),
        }


# =====================================================================
# BRIEF 582: the end of the conversation, as the messages it was
# =====================================================================

#: BRIEF 582 (decisions 206, 207; replaces 577 and 578). His report on 577's
#: shape: "The robot consistantly doesn't seem to use the last thing it said
#: to me as context when replying" -- the greeting "[EMOTION:happy] Back
#: again. [LOOK:ryan]" was one line of the region inside the SYSTEM message,
#: and "Yes, robot." was answered "Yes to what?". 577 made the end of the
#: conversation real messages and 13 of 33 replies then ended after 11-16
#: tokens (581, reverted). 582 keeps the messages and changes what they say:
#:
#: * FAITHFUL TO WHAT WAS GENERATED. A run that called a tool is shown with
#:   its calls and their results in the template's own roles (`tail_messages`:
#:   the promise it opened on, the assistant's `tool_calls`, one `tool` message
#:   per call from `tool_calls`, then the rest of the reply), never as its
#:   spoken words alone ("Searching"), which teach "say Searching and stop". A
#:   promise with NO call after it (a bare promise) is never a turn of the
#:   tail: it and everything before it stay in the system history
#:   (`tail_start`). The bench's first run (582 results) showed the tail
#:   holding no call at all teaches the same thing: a promise, then `stop`.
#: * A CUT LINE ends where his barge-in cut it, with NO mark of its own (the
#:   model never wrote one), and the next user message opens with `CUT_NOTE`:
#:   an interruption by him, never a way of speaking.
#: * THE TEMPLATE IS WELL FORMED for every tail (`tail_messages`): it opens on
#:   a user message, roles alternate, and it ends with his. An unprompted line
#:   (a greeting, a bid) was never answering anything, so it gets a user-side
#:   stand-in before it (`STAND_IN_BY_SOURCE`).
#: * APPEND-ONLY WITHIN A RUN (578). The tail's rows are held out of the region
#:   (`SessionHistory.hold_from`, forward only) and the hold moves only at the
#:   idle gap, at his arrival, past a tool run, or when the tail passes
#:   `TAIL_MAX` (then it keeps the newest `TAIL_KEEP`): between two turns of a
#:   live exchange the system message does not change and the request for
#:   turn N+1 is turn N's with the reply and his words appended.
#:
#: Left out of the message list as before: a robot path's note row, an
#: undelivered line (`cancelled`/`silent`), a tag-only wordless act (556's
#: cause slot carries it), and a run of the inner life or an impulse formed on
#: the session. Stage tags follow `strip_unknown_brackets`, the rule the
#: region's replies use (brief 400), which keeps the tags the model wrote.
TAIL_IDLE_S = 300.0
TAIL_MAX = 16
TAIL_KEEP = 8
#: The rows one tail read takes, newest first: room speech is rows too, and a
#: song's lyrics overheard after his last turn must not push it out of view.
TAIL_SCAN = 200
#: `turns.source` of a run whose reply is never spoken on this session.
UNSPOKEN_RUN_SOURCES = frozenset({"inner_life", "iv_proposal"})
#: `speech_outcome` values of a line that never reached the room.
UNDELIVERED_OUTCOMES = frozenset({"cancelled", "silent"})
#: The sessions whose region holds no tail: the inner life's and the impulse
#: proposer's (`mind_loop.deliver.PROPOSER_SESSION`), whose lines are not
#: speech. Held equal by 582's test.
NO_TAIL_SESSIONS = frozenset({"reachy-iv"})
#: The `speech_outcome_set` stamp (`mind_loop.speech_outcome`), spelled here
#: because that module imports the mind loop; held equal by 582's test.
SPEECH_OUTCOME_EVENT = "speech_outcome_set"
SPEECH_OUTCOME_SPOKEN_CHARS = "spoken_chars"
#: The calls one tail line shows, and the characters of one result it keeps.
TAIL_CALLS_MAX = 8
TAIL_RESULT_CHARS = 1200
#: What opens the user message after a line his barge-in cut.
CUT_NOTE = ("(he talked over you there, so you stopped; he heard only what you had "
            "said up to that point)")
#: The user-side stand-in before an unprompted line, by the run's source.
STAND_IN_UNPROMPTED = "(nobody said anything to you; you spoke up on your own)"
STAND_IN_BY_SOURCE: dict[str, str] = {
    "presence": "(he came into the room; nobody had said anything to you yet)",
    "timer": "(a timer he set went off)",
}
#: Appended to his user message when the robot's next line was not an answer
#: to it (his turn's reply was never delivered, then it spoke up on its own).
STAND_IN_AFTER_HIM = "(you did not answer that; a little later you spoke up on your own)"


#: What a finished spoken line ends on, once its tags are stripped.
SENTENCE_ENDS = tuple(".!?\u2026\"')\u201d\u2019*~")


def ends_a_sentence(text: str) -> bool:
    """BRIEF 582: does `text` (a reply, tags kept) end on a sentence end?
    The live window of 577's cuts (582 results) shows a reply that stopped
    mid-sentence ("What are you up") fed back as a whole turn, and the next
    reply stopping the same way ("I said up to. What are you up to")."""
    said = strip_tags(text).rstrip()
    return not said or said.endswith(SENTENCE_ENDS)


def cut_line(text: str, spoken_chars: int | None) -> str:
    """BRIEF 582: `text` (tags kept) ended where `spoken_chars` of its speech
    had been said, on a whole word, with no mark. Unknown is the line whole."""
    words = text.split()
    if not words:
        return ""
    if spoken_chars is None or spoken_chars <= 0:
        return " ".join(words)
    kept: list[str] = []
    for word in words:
        if kept and spoken_len(" ".join(kept)) >= spoken_chars:
            break
        kept.append(word)
    return " ".join(kept)


def said_line(row: Mapping[str, Any], spoken_chars: int | None = None) -> str:
    """One assistant row as the words that reached the room, or "" when none
    did. Pure."""
    if str(row.get("speech_outcome") or "") in UNDELIVERED_OUTCOMES:
        return ""
    text = _collapse(strip_unknown_brackets(_collapse(str(row.get("text") or ""))))
    if not spoken_len(text):
        return ""
    if row.get("speech_outcome") == "cut":
        return cut_line(text, spoken_chars)
    return text


@dataclasses.dataclass(frozen=True)
class TailLine:
    """One line of the tail: its row, its run, its role, its words.

    `source` is the run's own `turns.source` (an assistant line's is its run's
    user row's: `presence`, `social`, `voice` ...); `cut` says his barge-in
    ended it; `tool` says the run called a tool or opened on a promise."""

    row_id: int
    run_id: str | None
    role: str
    content: str
    at: float | None
    his: bool
    source: str = ""
    cut: bool = False
    tool: bool = False
    #: BRIEF 582: the reply stopped mid-sentence on its own (not his cut):
    #: no sentence end once its tags are stripped. Like a bare promise it is
    #: never a turn of the tail (`tail_start`).
    unfinished: bool = False
    #: BRIEF 582: the run's executed calls, `{name, arguments, result}`
    #: (`tool_calls` rows, oldest first); `tool` is then False.
    calls: tuple[Mapping[str, Any], ...] = ()


def tail_lines(rows: Sequence[Mapping[str, Any]], *, robot_label: str = DEFAULT_ROBOT_LABEL,
               cut_points: Mapping[int, int] | None = None,
               tool_calls: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
               ) -> list[TailLine]:
    """`rows` (one session's labelled `turns`, OLDEST FIRST) as the lines they
    were, oldest first, and nothing for a row that is not a line of the
    conversation. Pure."""
    cuts = cut_points or {}
    calls_by_run = tool_calls or {}
    sources = {str(r.get("run_id")): str(r.get("source") or "") for r in rows
               if r.get("role") == "user" and r.get("run_id")}
    answered = {str(r.get("run_id")) for r in rows
                if r.get("role") == "assistant" and r.get("run_id")}
    #: A turn of his whose run wrote no reply and that a later turn of his
    #: followed was a merge's fragment: the later turn's text carries it.
    his_runs = [str(r.get("run_id")) for r in rows if r.get("role") == "user"
                and r.get("run_id") and str(r.get("source") or "") in HIS_TURN_SOURCES]
    newest_his = his_runs[-1] if his_runs else None
    out: list[TailLine] = []
    for row in rows:
        role = row.get("role")
        run = str(row["run_id"]) if row.get("run_id") else None
        row_id = int(row.get("id") or 0)
        if role == "assistant":
            source = sources.get(run or "", "")
            if source in UNSPOKEN_RUN_SOURCES:
                continue
            raw = str(row.get("text") or "")
            if is_canned(raw):
                continue  # BRIEF 842 (3): the engine's fixed line, not the robot's
            line = said_line(row, cuts.get(row_id))
            if line:
                calls = tuple(calls_by_run.get(run or "", ()))
                tool = not calls and opens_with_promise(strip_unknown_brackets(raw))
                cut = row.get("speech_outcome") == "cut"
                out.append(TailLine(row_id, run, "assistant", line, line_epoch(row), False,
                                    source=source, cut=cut, tool=tool, calls=calls,
                                    unfinished=not cut and not ends_a_sentence(line)))
            continue
        if role != "user":
            continue
        head = row_label(row, robot_label=robot_label)
        if head.kind != "his":
            continue  # a robot path's note, or room speech (the region's)
        text = _collapse(str(row.get("text") or ""))
        if not text:
            continue
        source = str(row.get("source") or "")
        if (source in HIS_TURN_SOURCES and run and run not in answered
                and run != newest_his):
            continue
        #: BRIEF 959 (a): marked as the region marks it (`typed_head`).
        out.append(TailLine(row_id, run, "user",
                            f"{typed_head(head.label, source)}: {text}", line_epoch(row),
                            source in HIS_TURN_SOURCES, source=source))
    return out


def in_hand(lines: Sequence[TailLine]) -> int:
    """How many of `lines`' newest are the turn in hand: his words of the
    newest run after the robot's last line, which the request carries as its
    own user message (a merge's earlier fragments never reach here,
    `tail_lines`)."""
    n = 0
    newest = lines[-1].run_id if lines else None
    for line in reversed(lines):
        if line.role == "assistant" or not line.his or line.run_id != newest:
            break
        n += 1
    return n


def tail_start(rows: Sequence[Mapping[str, Any]], *, now: float,
               robot_label: str = DEFAULT_ROBOT_LABEL, hold: int = 0,
               tool_calls: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
               max_tokens: int = 0) -> int:
    """BRIEF 582: the first row id of the tail over `rows` (one session's
    labelled `turns`, OLDEST FIRST, the newest `TAIL_SCAN`). Every row from it
    on is held out of the region. Pure.

    Walking back from the newest line: the idle gap, his arrival, the current
    `hold`, a bare promise and an unfinished reply each end the tail. It is
    the tail it was (the hold does not move) until one of those happens or it
    passes `TAIL_MAX` lines,
    when it keeps the newest `TAIL_KEEP`. It never opens on a reply whose
    question it left out. With no line, the turn in hand's first row, or the
    next row id: the next exchange is the tail's.
    """
    if not rows:
        return int(hold)
    newest = max(int(r.get("id") or 0) for r in rows)
    arrival = max((int(r.get("id") or 0) for r in rows
                   if r.get("role") == "user" and r.get("source") == PRESENCE_SOURCE),
                  default=0)
    lines = tail_lines(rows, robot_label=robot_label, tool_calls=tool_calls)
    hand = in_hand(lines)
    body = lines[:len(lines) - hand] if hand else list(lines)
    held = lines[len(body):]
    ref = next((line.at for line in held if line.at is not None), now)
    kept: list[TailLine] = []
    for line in reversed(body):
        if line.row_id < hold or line.row_id < arrival or line.tool or line.unfinished:
            break
        if line.at is not None and ref - line.at > TAIL_IDLE_S:
            break
        kept.append(line)
        if line.at is not None:
            ref = line.at
    kept.reverse()
    if len(kept) > TAIL_MAX:
        kept = kept[-TAIL_KEEP:]
    #: BRIEF 583: and by its size. Past `max_tokens` (about one block) it
    #: rolls into the seal and keeps its newest half, so the warm that carries
    #: it after each reply re-reads at most a block or so.
    if max_tokens > 0 and sum(line_tokens(x) for x in kept) > max_tokens:
        while kept and sum(line_tokens(x) for x in kept) > max_tokens // 2:
            kept.pop(0)
    #: Never open on a reply whose question was left out.
    asked = {line.run_id for line in kept if line.role == "user" and line.run_id}
    his_runs = {str(r.get("run_id")) for r in rows if r.get("role") == "user"
                and r.get("run_id") and str(r.get("source") or "") in HIS_TURN_SOURCES}
    while kept and kept[0].role == "assistant" and kept[0].run_id in his_runs \
            and kept[0].run_id not in asked:
        kept.pop(0)
    #: BRIEF 733 (B): A LINE NOT HEARD YET IS HELD, NOT CUT. A robot path's
    #: line is marked `silent` at its run's terminal and `spoken` at its
    #: `audio.end`, seconds later (live 12-02 15:11: 8252041, 8252064); a
    #: refresh between the two took the region past it and 727 (a)'s cut left
    #: it out for good, so his answer was built without the line he answered.
    #: While it is the NEWEST row it is the tail's, read again next time; once
    #: any row follows it, its outcome stands and the region takes it as before.
    pending = provisional_run(rows)
    if pending is not None:
        start = min(int(r.get("id") or 0) for r in rows
                    if str(r.get("run_id") or "") == pending)
        if not kept:
            return start
        first = kept[0]
        note = min((int(r.get("id") or 0) for r in rows if first.run_id
                    and str(r.get("run_id") or "") == first.run_id), default=first.row_id)
        return min(first.row_id, note, start)
    if not kept:
        return held[0].row_id if held else newest + 1
    first = kept[0]
    #: A robot path's line holds its note row with it, so a run is never split.
    note = min((int(r.get("id") or 0) for r in rows if first.run_id
                and str(r.get("run_id") or "") == first.run_id), default=first.row_id)
    return min(first.row_id, note)


#: BRIEF 733 (B): the outcome a robot path's line carries between its run's
#: terminal and its `audio.end` (`speech_outcome._write`'s no-audio branch).
PROVISIONAL_OUTCOME = "silent"


def provisional_run(rows: Sequence[Mapping[str, Any]]) -> str | None:
    """The run of the NEWEST row when it is a spoken path's line still marked
    `silent` (its audio may not have started yet), else None. `rows` are one
    session's, oldest first. Pure."""
    if not rows:
        return None
    last = max(rows, key=lambda r: int(r.get("id") or 0))
    run = str(last.get("run_id") or "")
    if (last.get("role") != "assistant" or not run
            or str(last.get("speech_outcome") or "") != PROVISIONAL_OUTCOME):
        return None
    sources = {str(r.get("source") or "") for r in rows
               if r.get("role") == "user" and str(r.get("run_id") or "") == run}
    if sources & set(UNSPOKEN_RUN_SOURCES):
        return None
    return run


def line_tokens(line: TailLine) -> int:
    """BRIEF 583: about the tokens one tail line costs, by its words (and its
    calls' results, clipped as `tool_run_messages` clips them)."""
    words = _words(line.content)
    for call in line.calls:
        words += _words(_clip(_json_text(call.get("result") or ""), TAIL_RESULT_CHARS))
        words += _words(_json_text(call.get("arguments") or {}))
    return int(math.ceil(words / WORDS_PER_TOKEN)) + 4


def tail_messages(lines: Sequence[TailLine]) -> tuple[list[dict[str, Any]], str]:
    """BRIEF 582: the tail's lines as chat messages, and the note owed to the
    user message that follows them ("" or `CUT_NOTE`). Pure.

    WELL FORMED FOR EVERY TAIL: the list opens on a user message, user and
    assistant alternate, and it ends on an assistant line or a user message
    (the caller's final user message merges into a trailing user one). His
    two turns in a row are one user message; an unprompted line gets its
    stand-in; a cut line's note opens the next user message.
    """
    out: list[dict[str, Any]] = []
    pending = ""
    for line in lines:
        if line.role == "user":
            content = f"{pending}\n{line.content}" if pending else line.content
            pending = ""
            if out and out[-1]["role"] == "user":
                out[-1]["content"] += "\n" + content
            else:
                out.append({"role": "user", "content": content})
            continue
        unprompted = not line.his and line.source not in HIS_TURN_SOURCES
        if out and out[-1]["role"] == "user":
            if unprompted and not pending:
                out[-1]["content"] += "\n" + STAND_IN_AFTER_HIM
        else:
            stand_in = STAND_IN_BY_SOURCE.get(line.source, STAND_IN_UNPROMPTED)
            out.append({"role": "user",
                        "content": f"{pending}\n{stand_in}" if pending else stand_in})
        pending = ""
        if line.calls:
            out.extend(tool_run_messages(line))
        else:
            out.append({"role": "assistant", "content": line.content})
        if line.cut:
            pending = CUT_NOTE
    return out, pending


def _json_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def tool_run_messages(line: TailLine) -> list[dict[str, Any]]:
    """BRIEF 582: a run that called tools, as the engine sent it: the words
    said before the call (its first sentence, when more follows) with
    the `tool_calls`, one `tool` message per result, then the rest of the
    reply. Ids are the row's own, so the bytes are the same every turn."""
    text = line.content
    before, after = "", text
    #: The row keeps the words, not where the call fell. On the hold path the
    #: call lands on the continuation, after the first sentence was spoken
    #: (`RunEngine._stream`), so that sentence goes before the call.
    match = re.match(r"^(.*?[.!?\u2026])\s+(\S.*)$", text, re.S)
    if match:
        before, after = match.group(1), match.group(2)
    ids = [f"call_{line.row_id}_{i}" for i in range(len(line.calls))]
    out: list[dict[str, Any]] = [{
        "role": "assistant", "content": before,
        "tool_calls": [{"id": ident, "type": "function", "function": {
            "name": str(call.get("name") or ""),
            "arguments": _json_text(call.get("arguments") or {})}}
            for ident, call in zip(ids, line.calls, strict=True)]}]
    for ident, call in zip(ids, line.calls, strict=True):
        out.append({"role": "tool", "tool_call_id": ident,
                    "content": _clip(_json_text(call.get("result") or ""),
                                     TAIL_RESULT_CHARS)})
    out.append({"role": "assistant", "content": after})
    return out


def well_formed(messages: Sequence[Mapping[str, Any]]) -> list[str]:
    """BRIEF 582: what is wrong with `messages` as a chat for this template,
    or [] -- one system message first, then user and assistant alternating
    (an assistant message with `tool_calls` may be followed by its `tool`
    messages and the assistant after them), never an empty assistant message,
    and it ends on a user message. Pure; the property test's oracle."""
    faults: list[str] = []
    if not messages or messages[0].get("role") != "system":
        return ["the first message is not the system message"]
    prev = "system"
    for index, message in enumerate(messages[1:], 1):
        role = str(message.get("role") or "")
        if role == "system":
            faults.append(f"message {index}: a second system message")
        elif role == "tool":
            if prev not in ("assistant_calls", "tool"):
                faults.append(f"message {index}: a tool message with no call before it")
            role = "tool"
        elif role == "assistant":
            if not str(message.get("content") or "").strip() and not message.get("tool_calls"):
                faults.append(f"message {index}: an empty assistant message")
            if prev in ("assistant", "assistant_calls"):
                faults.append(f"message {index}: two assistant messages in a row")
            if prev == "system":
                faults.append(f"message {index}: an assistant message right after the system")
            role = "assistant_calls" if message.get("tool_calls") else "assistant"
        elif role == "user":
            if prev == "user":
                faults.append(f"message {index}: two user messages in a row")
            if prev == "assistant_calls":
                faults.append(f"message {index}: a call with no result")
        else:
            faults.append(f"message {index}: role {role!r}")
        prev = role
    if prev != "user":
        faults.append("it does not end on a user message (a dangling assistant end)")
    return faults



#: BRIEF 793 (1): `HistorySource.hold_tail`'s default: read the tail here.
READ_TAIL_HERE: Any = object()


@dataclasses.dataclass(frozen=True)
class HeldTail:
    """BRIEF 793 (1): `hold_tail`'s reads, made ahead on a worker thread.

    Live 2026-12-04 20:20:21Z (turn 52284, "Good.") the loop was held 526 ms
    inside `hold_tail`'s `turns` read while his reply was built: commit to
    submit 759 ms. `ContextAssembler.take_ahead` now makes this read with the
    build's other reads ahead (`HistorySource.read_tail`, awaited on a worker
    thread at the commit, `RunEngine._take_ahead`), and the build hands it to
    `hold_tail`, which then reads nothing. `boundary_seq` and `since` are the
    region's as the read saw them: a region whose day boundary has moved
    since does not take these rows."""

    session_id: str
    boundary_seq: int
    #: The hold the `tool_calls` probe was taken from.
    since: int
    #: The newest `TAIL_SCAN` rows above the boundary, NEWEST first, as read.
    rows: tuple[Mapping[str, Any], ...]
    tool_calls: Mapping[str, list[dict[str, Any]]]


@dataclasses.dataclass(frozen=True)
class HeldHistory:
    """BRIEF 798b (1): EVERY read one refresh of a region and its tail make,
    taken ahead on a worker thread (`HistorySource.read_ahead`).

    793 and 798 took the tail's hold ahead (`HeldTail`), and the refresh
    went on reading the rest on the loop: the day boundary, the persisted
    summary, the new `turns` rows with their speaker labels and overheard
    tracks, `tool_calls_by_run`'s `tool_loop` rows (797b's 13 s), the
    pending marks and the cut points; then the build's `tail()` read the
    tail's rows, labels, `tool_calls` and cut points again. Each is here,
    read against the region as it stood (`last_row_id`, `hold_from`, the
    pending ids), so `refresh` and `tail` apply them on the loop and read
    nothing. A region that has moved since takes only what still applies:
    rows past its own `last_row_id`, and a tail whose rows cover its hold;
    otherwise that one read is made where it is asked for, as before."""

    session_id: str
    #: `state.day_boundary` as read (the region's own when unreadable).
    boundary_seq: int
    #: `state.history.summary.<session>`, or None.
    summary: Mapping[str, Any] | None
    #: The region's `last_row_id` the rows were read above.
    last_row_id: int
    #: The new `turns` rows, labelled (`labelled`), oldest first.
    rows: tuple[Mapping[str, Any], ...]
    tool_calls_by_run: Mapping[str, int]
    #: The region's pending user rows when read, and the ones marked.
    pending: frozenset[int]
    superseded: frozenset[int]
    cut_points: Mapping[int, int]
    #: The tail's hold (793), or None.
    tail: HeldTail | None
    #: The region's hold when read; `tail_rows` are every row from it on,
    #: oldest first, his labelled, with their calls and cut points.
    tail_from: int
    #: The lowest hold `tail_rows` are whole from (a full scan starts late).
    tail_floor: int
    tail_rows: tuple[Mapping[str, Any], ...]
    tail_calls: Mapping[str, list[dict[str, Any]]]
    tail_cuts: Mapping[int, int]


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
                 limit: int = 400,
                 swallowed: Callable[[str, BaseException], None] | None = None,
                 label_for: Callable[[Any, Any, Any], str | None] | None = None,
                 tail: bool = False, tail_tokens: int = 0) -> None:
        self.store = store
        #: BRIEF 577: hold the conversation's end out of the region for the
        #: message list (`hold_tail`, `tail`). The brain's own source sets it
        #: (`Brain.start`); off, the region takes every row, as before 577.
        self.holds_tail = bool(tail)
        #: BRIEF 583: the tail's size bound in tokens (`tail_start`), 0 none.
        self.tail_tokens = max(0, int(tail_tokens))
        self.log = logger or _LOG
        self.limit = max(1, int(limit))
        #: Task 123: the brain's swallowed-exception recorder, or None.
        self._swallowed = swallowed
        #: BRIEF 383 (1): `(speaker, speaker_epoch, turn_seq) -> label`, the
        #: live line's own resolution. `None` is `binder.label_for` over this
        #: source's store -- the one owner the live line, the console's route
        #: and its live event already share (task 303) -- imported at call
        #: time because `brain.turn` imports this module.
        self._label_for = label_for

    def speaker_label(self, row: Mapping[str, Any]) -> str | None:
        """The bound NAME for a user row's tag, or None. Never raises.

        BRIEF 383 (1). The row's own binding, keyed on its own
        `<epoch>:<turn_seq>:<tag>`, which is the binding the live line read
        when that turn was the live one: `RunEngine.bind_speaker_to_face`
        writes it before the turn row is persisted, so it is there by the time
        this reads the row. A tag with no binding, or a binding with no name,
        answers None and the line keeps its tag.
        """
        speaker = row.get("speaker")
        if not speaker or row.get("role") != "user":
            return None
        try:
            resolve = self._label_for
            if resolve is None:
                from ..turn import binder as _binder

                label = _binder.label_for(self.store, speaker, row.get("speaker_epoch"),
                                          row.get("turn_seq"))
            else:
                label = resolve(speaker, row.get("speaker_epoch"), row.get("turn_seq"))
        except Exception:  # noqa: BLE001 - a label is not worth a turn
            self.log.debug("history: speaker label unresolved", exc_info=True)
            return None
        if not label or str(label) == str(speaker):
            return None
        return str(label)

    def labelled(self, rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        """`rows`, with each bound user row carrying `SPEAKER_LABEL_KEY`.

        A COPY of the row, never the store's own mapping: the `turns` row keeps
        its raw tag (`schema.sql`), and only the rendering learns the name.
        """
        heard = self.heard_during(rows)
        out: list[Mapping[str, Any]] = []
        for row in rows:
            name = self.speaker_label(row)
            extra: dict[str, Any] = {SPEAKER_LABEL_KEY: name} if name else {}
            track = heard.get((str(row.get("session_id") or ""), row.get("turn_seq")))
            if track and row.get("source") == OVERHEARD_SOURCE:
                extra[HEARD_DURING_KEY] = track
            out.append({**row, **extra} if extra else row)
        return out

    #: How far before the oldest overheard row its record is looked for: the
    #: writer appends it just BEFORE the row, so the gap is the append's own.
    HEARD_LOOKBACK_S = 60.0
    #: The records one refresh reads, at most.
    HEARD_SCAN = 500

    def heard_during(self, rows: Sequence[Mapping[str, Any]]
                     ) -> dict[tuple[str, Any], Mapping[str, Any]]:
        """BRIEF 509: `(session_id, turn_seq) -> track` for the overheard
        `rows` the writer recorded as heard while a track played. One query,
        none when `rows` hold no overheard line. Never raises."""
        overheard = [r for r in rows if r.get("source") == OVERHEARD_SOURCE]
        stamps = sorted(str(r.get("ts")) for r in overheard if r.get("ts"))
        if not stamps:
            return {}
        since = _iso_minus(stamps[0], self.HEARD_LOOKBACK_S)
        where: dict[str, Any] = {"source": "gateway", "event": HEARD_DURING_EVENT}
        try:
            #: BRIEF 667: an id floor, not a `ts` range (`_gateway_id_floor`):
            #: this read, under recall's `_hydrate_turns`, held his request
            #: 4-19 s; the read is now `ledger_source_event_id`.
            if since:
                floor = self._gateway_id_floor(since)
                if floor is None:
                    return {}
                where["id"] = {">=": floor}
            found = self.store.query("ledger", where=where, order="id asc",
                                     limit=self.HEARD_SCAN)
        except Exception:  # noqa: BLE001 - an unread record is a line heard in the room
            self.log.debug("history: overheard-track records unreadable", exc_info=True)
            return {}
        out: dict[tuple[str, Any], Mapping[str, Any]] = {}
        for entry in found:
            body = entry.get("json")
            if isinstance(body, Mapping) and body.get("title"):
                out[(str(body.get("session_id") or ""), body.get("turn_seq"))] = {
                    "title": str(body.get("title") or ""),
                    "artist": str(body.get("artist") or "")}
        return out

    def boundary_seq(self, unreadable: int = 0) -> int:
        """`state.day_boundary.boundary_seq`, or 0 before the first boundary.

        `Store.day_boundary`: "The boundary key is the highest turn id at the
        moment of the boundary, not a timestamp ... so history queries scope
        with ``id > boundary_seq``."

        TASK 123: a read that RAISES returns `unreadable`, and `refresh` passes
        the boundary the history already has. It used to return 0, which
        `refresh` read as a new day and RESET the region: one store hiccup
        emptied the day's conversation out of the prompt, and because
        `last_row_id` survives a reset those turns were not read back, until a
        restart. An unreadable boundary is not a new one.
        """
        try:
            row = self.store.get("state", "day_boundary")
        except Exception as exc:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: state.day_boundary unreadable", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_HISTORY_BOUNDARY, exc)
            return int(unreadable)
        record = (row or {}).get("json") if row else None
        if not isinstance(record, Mapping):
            return 0
        try:
            return int(record.get("boundary_seq") or 0)
        except (TypeError, ValueError):
            return 0

    def summary_row(self, session_id: str) -> Mapping[str, Any] | None:
        """`state.history.summary.<session>`, or None. Task 14 Part D.10.

        The shape is in `docs/contracts/store.md` ("history.summary.<session>"):
        `text`, `verbatim`, `upto_row_id`, `covered`, `boundary_seq`, `at`,
        `chars` (`verbatim` since task 14 Part F.6; a row without it adopts
        with no quoted replies until the next fold writes some). Read
        the same way every other state read here is -- swallowed on error,
        because a store hiccup must cost a memory and never a turn.
        """
        try:
            row = self.store.get("state", summary_state_key(session_id))
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: %s unreadable", summary_state_key(session_id),
                           exc_info=True)
            return None
        record = (row or {}).get("json") if row else None
        return record if isinstance(record, Mapping) else None

    def adopt_summary(self, history: SessionHistory, *,
                      record: Any = READ_TAIL_HERE) -> bool:
        """Put the persisted summary back on an empty region, if it fits.

        "Fits" is one condition: the row was written inside the day the region
        is scoped to (`boundary_seq`). A summary of yesterday's conversation
        has nothing to do with a region that starts at this morning's boundary,
        and the day boundary is exactly the line the region resets on.
        """
        if history.entries or history.summary:
            return False
        #: BRIEF 798b (1): a record read ahead (`read_ahead`) is taken as read.
        if record is READ_TAIL_HERE:
            record = self.summary_row(history.session_id)
        if not record:
            return False
        try:
            upto = int(record.get("upto_row_id") or 0)
            boundary = int(record.get("boundary_seq") or 0)
            covered = int(record.get("covered") or 0)
        except (TypeError, ValueError):
            return False
        if upto <= 0 or boundary != history.boundary_seq:
            return False
        verbatim = record.get("verbatim")
        adopted = history.adopt_summary(
            str(record.get("text") or ""), upto,
            at=record.get("at"), covered=covered,
            # Task 14 Part F.6. A row written before this field existed has
            # none, and a region that adopts it simply has no quoted replies
            # until its next fold.
            verbatim=tuple(verbatim) if isinstance(verbatim, (list, tuple)) else ())
        if adopted:
            self.log.info("history: session %s adopted the persisted summary "
                          "(%d turn(s) up to row %d, %d char(s))",
                          history.session_id, covered, upto, len(history.summary))
        return adopted

    def refresh(self, history: SessionHistory, *, now: float | None = None,
                held: Any = READ_TAIL_HERE) -> int:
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
        if isinstance(held, HeldHistory) and held.session_id == history.session_id:
            return self._apply_held(history, held, now=now)
        boundary = self.boundary_seq(unreadable=history.boundary_seq)
        if boundary != history.boundary_seq:
            history.reset(boundary)
        # Task 14 Part D.10: the summary a previous process wrote goes back on
        # BEFORE the rows are read, so the turns it covers are never replayed.
        self.adopt_summary(history)
        #: BRIEF 577: the tail is held out BEFORE the rows are taken in.
        #: BRIEF 793 (1): from the build's read ahead, when it hands one.
        self.hold_tail(history, now=now,
                       held=held.tail if isinstance(held, HeldHistory) else held)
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
        cut = [r for r in rows if r.get("role") == "assistant"
               and r.get("speech_outcome") == "cut"]
        return history.append_rows(self.labelled(rows),
                                   tool_calls_by_run=self.tool_calls_by_run(rows),
                                   superseded=self.superseded_pending(history, rows),
                                   cut_points=self.cut_points(cut) if cut else None)

    def _apply_held(self, history: SessionHistory, held: HeldHistory, *,
                    now: float | None) -> int:
        """BRIEF 798b (1): `refresh` from `read_ahead`'s reads, reading
        nothing: the same steps in the same order. Rows the region has taken
        since the read are skipped; a pending row the read did not see is
        kept (an unread mark, as before)."""
        if held.boundary_seq != history.boundary_seq:
            history.reset(held.boundary_seq)
        self.adopt_summary(history, record=held.summary)
        self.hold_tail(history, now=now, held=held.tail)
        rows = [r for r in held.rows if int(r.get("id") or 0) > history.last_row_id]
        if not rows:
            return 0
        superseded = {i for i in history.pending_row_ids() if i in held.superseded}
        return history.append_rows(rows, tool_calls_by_run=dict(held.tool_calls_by_run),
                                   superseded=superseded,
                                   cut_points=dict(held.cut_points) or None)

    def read_ahead(self, session_id: str, *, boundary_seq: int | None = None,
                   last_row_id: int = 0, hold_from: int = 0,
                   pending: Sequence[int] = ()) -> HeldHistory | None:
        """BRIEF 798b (1): every read `refresh` and `tail` make for the
        region, for a worker thread. Reads only; the region's numbers are
        handed in, nothing on it is touched. None with no session."""
        if not session_id:
            return None
        region_boundary = 0 if boundary_seq is None else int(boundary_seq)
        boundary = self.boundary_seq(unreadable=region_boundary)
        summary = self.summary_row(session_id)
        floor = max(int(last_row_id), boundary)
        try:
            raw = self.store.query(
                "turns", where={"session_id": session_id, "id": {">": floor}},
                order="id asc", limit=self.limit)
        except Exception:  # noqa: BLE001 - unread rows are rows read next time
            self.log.debug("history: turns unreadable for %s", session_id, exc_info=True)
            raw = []
        pending_ids = frozenset(int(i) for i in pending)
        superseded: frozenset[int] = frozenset()
        if pending_ids and raw:
            try:
                found = self.store.query("turns", where={"id": sorted(pending_ids)})
                superseded = frozenset(int(r["id"]) for r in found if is_superseded(r))
            except Exception:  # noqa: BLE001 - an unread mark is a row kept
                self.log.debug("history: pending marks unreadable for %s", session_id,
                               exc_info=True)
        cut = [r for r in raw if r.get("role") == "assistant"
               and r.get("speech_outcome") == "cut"]
        tail = self.read_tail(session_id, boundary_seq=region_boundary,
                              since=int(hold_from))
        tail_rows: list[Mapping[str, Any]] = []
        tail_floor = 0
        if tail is not None and tail.rows:
            ordered = list(reversed(tail.rows))
            if len(ordered) >= TAIL_SCAN:
                tail_floor = int(ordered[0].get("id") or 0)
            tail_rows = [self.labelled([r])[0] if r.get("role") == "user"
                         and str(r.get("source") or "") in HIS_TURN_SOURCES else r
                         for r in ordered if int(r.get("id") or 0) >= int(hold_from)]
        tail_cut = [r for r in tail_rows if r.get("role") == "assistant"
                    and r.get("speech_outcome") == "cut"]
        return HeldHistory(
            session_id=str(session_id), boundary_seq=boundary, summary=summary,
            last_row_id=int(last_row_id), rows=tuple(self.labelled(raw)),
            tool_calls_by_run=self.tool_calls_by_run(raw), pending=pending_ids,
            superseded=superseded, cut_points=self.cut_points(cut) if cut else {},
            tail=tail, tail_from=int(hold_from), tail_floor=tail_floor,
            tail_rows=tuple(tail_rows),
            tail_calls=dict(tail.tool_calls) if tail is not None else {},
            tail_cuts=self.cut_points(tail_cut) if tail_cut else {})

    def superseded_pending(self, history: SessionHistory,
                           rows: Sequence[Mapping[str, Any]]) -> set[int]:
        """BRIEF 687: which of the region's pending user rows the merge has
        marked since they were read. One primary-key read, and only when new
        rows arrived (a pending row is flushed only by a later row). Never
        raises: an unread mark is a row kept, as before."""
        pending = history.pending_row_ids()
        if not pending or not rows:
            return set()
        try:
            found = self.store.query("turns", where={"id": pending})
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: pending marks unreadable for %s",
                           history.session_id, exc_info=True)
            return set()
        return {int(r["id"]) for r in found if is_superseded(r)}

    def read_tail(self, session_id: str, *, boundary_seq: int | None = None,
                  since: int = 0) -> HeldTail | None:
        """BRIEF 793 (1): every read `hold_tail` makes, for a worker thread.
        Reads only: nothing on `history` is touched. `boundary_seq` is the
        region's (None: none built yet, so the store's own, as `refresh`
        would read it first); `since` the region's hold. None when this
        source holds no tail for the session, or a read raised."""
        if not self.holds_tail or not session_id or session_id in NO_TAIL_SESSIONS:
            return None
        boundary = (self.boundary_seq(unreadable=0) if boundary_seq is None
                    else int(boundary_seq))
        try:
            rows = self.store.query(
                "turns", where={"session_id": session_id, "id": {">": boundary}},
                order="id desc", limit=TAIL_SCAN)
        except Exception:  # noqa: BLE001 - an unread tail is a hold kept
            self.log.debug("history: turns unreadable for %s", session_id, exc_info=True)
            return None
        ordered = list(reversed(rows))
        return HeldTail(session_id=str(session_id), boundary_seq=boundary,
                        since=int(since), rows=tuple(rows),
                        tool_calls=self.tool_calls_of(ordered, since=int(since)))

    def hold_tail(self, history: SessionHistory, *, now: float | None = None,
                  held: Any = READ_TAIL_HERE) -> int:
        """BRIEF 582: move `history.hold_from` to the tail's start by
        `tail_start`, never back. One indexed read, and one `tool_calls` probe
        per reply since the hold. Returns the hold. Never raises: an unread
        tail holds what it held.

        BRIEF 793 (1): `held` is the build's: a `HeldTail` read ahead on a
        worker thread (`read_tail`), whose rows are taken instead of a read;
        or None -- not there, or read under a boundary or a hold the region
        has since left -- and then NOTHING is read: the hold stays where it
        is. That is right because the hold only ever moves forward: kept, the
        region (the system message, the prefix the last warm cached) is
        byte-for-byte what it was, and every row since sits in the tail, so
        his turn still carries the whole conversation, each line once; the
        cost is a tail longer by the lines since, for this build only, and
        the next read moves it. A wait on the loop for the read is the 526 ms
        this exists to remove. The default reads here, as before 793 (the
        reseal and the warm, after a reply)."""
        if not self.holds_tail or history.session_id in NO_TAIL_SESSIONS:
            return history.hold_from
        if held is READ_TAIL_HERE:
            got = self.read_tail(history.session_id,
                                 boundary_seq=int(history.boundary_seq),
                                 since=history.hold_from)
        else:
            if isinstance(held, HeldHistory):
                held = held.tail
            got = held if isinstance(held, HeldTail) else None
            if got is not None and (got.session_id != history.session_id
                                    or got.boundary_seq != int(history.boundary_seq)
                                    or got.since > history.hold_from):
                got = None
        if got is None or not got.rows:
            return history.hold_from
        #: Unlabelled: the bound only asks WHICH rows are his, not his name,
        #: and a label is a store read per row.
        ordered = list(reversed(got.rows))
        start = tail_start(ordered,
                           now=time.time() if now is None else float(now),
                           robot_label=history.robot_label, hold=history.hold_from,
                           tool_calls=got.tool_calls,
                           max_tokens=self.tail_tokens)
        history.hold_from = max(history.hold_from, start, history.last_row_id + 1)
        return history.hold_from

    def tool_calls_of(self, rows: Sequence[Mapping[str, Any]], *,
                      since: int = 0) -> dict[str, list[dict[str, Any]]]:
        """BRIEF 582: `run_id -> its executed calls` (`tool_calls`, indexed on
        `run_id`, oldest first) for `rows`' assistant rows from id `since` on.
        Never raises: an unread table is a run that called none."""
        out: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            run = row.get("run_id")
            if row.get("role") != "assistant" or not run or int(row.get("id") or 0) < since:
                continue
            try:
                found = self.store.query("tool_calls", where={"run_id": str(run)},
                                         order="id asc", limit=TAIL_CALLS_MAX)
            except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
                self.log.debug("history: tool_calls unreadable for %s", run, exc_info=True)
                continue
            if found:
                out[str(run)] = [{"name": str(c.get("name") or ""),
                                  "arguments": c.get("arguments"),
                                  "result": c.get("error") or c.get("result")} for c in found]
        return out

    def tail(self, history: SessionHistory, held: Any = None) -> list[TailLine]:
        """BRIEF 582: the rows held out of the region, as lines, oldest first,
        without the turn in hand (`tail_messages` makes them messages). Never
        raises: unread is no tail.

        BRIEF 798b (1): `held` is the build's `HeldHistory`; when its rows
        cover the hold as it now stands (the hold only moves forward), the
        lines are made from them and nothing is read here."""
        if not history.hold_from:
            return []
        hold = int(history.hold_from)
        if (isinstance(held, HeldHistory) and held.session_id == history.session_id
                and held.tail is not None
                and held.tail.boundary_seq == int(history.boundary_seq)
                and hold >= max(held.tail_from, held.tail_floor)):
            return self._tail_lines(
                history, [r for r in held.tail_rows if int(r.get("id") or 0) >= hold],
                cut_points=dict(held.tail_cuts) or None, tool_calls=held.tail_calls)
        try:
            rows = self.store.query(
                "turns", where={"session_id": history.session_id,
                                "id": {">=": int(history.hold_from)}},
                order="id asc", limit=TAIL_SCAN)
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: turns unreadable for %s", history.session_id,
                           exc_info=True)
            return []
        cut = [r for r in rows if r.get("role") == "assistant"
               and r.get("speech_outcome") == "cut"]
        #: Only his rows are named (a store read each); room speech is the
        #: region's and never a tail line.
        rows = [self.labelled([r])[0] if r.get("role") == "user"
                and str(r.get("source") or "") in HIS_TURN_SOURCES else r for r in rows]
        return self._tail_lines(history, rows,
                                cut_points=self.cut_points(cut) if cut else None,
                                tool_calls=self.tool_calls_of(rows))

    @staticmethod
    def _tail_lines(history: SessionHistory, rows: Sequence[Mapping[str, Any]], *,
                    cut_points: Mapping[int, int] | None,
                    tool_calls: Mapping[str, list[dict[str, Any]]]) -> list[TailLine]:
        """`tail`'s lines from its rows, read or held. Reads nothing."""
        for row in rows:  # BRIEF 792: the tail's speaker labels are in use too
            if row.get("role") == "user":
                NAMES_IN_USE.note(history.session_id,
                                  row_label(row, robot_label=history.robot_label).label)
        lines = tail_lines(rows, robot_label=history.robot_label,
                           cut_points=dict(cut_points) if cut_points else None,
                           tool_calls=dict(tool_calls))
        hand = in_hand(lines)
        return lines[:len(lines) - hand] if hand else lines

    def _gateway_id_floor(self, since: str) -> int | None:
        """BRIEF 667: the first `gateway` ledger id stamped at or after
        `since`, or None when there is none. One seek on `ledger_source_ts`.
        A window over gateway rows is this floor and an `id >=`, never a `ts`
        range beside the event: that took `ledger_source_ts` and ran
        `json_extract` on every gateway row in the window (1.5-2.5 s warm on
        gx10-1 for a line from October, inside his turn's recall). Raises
        what the store raises; the callers' own `except` takes it."""
        first = self.store.query("ledger", where={"source": "gateway", "ts": {">=": since}},
                                 order="ts asc", limit=1)
        return int(first[0]["id"]) if first else None

    def cut_points(self, rows: Sequence[Mapping[str, Any]]) -> dict[int, int]:
        """BRIEF 577: `turns.id -> spoken_chars` for cut rows, from the
        newest stamp of each. Never raises. BRIEF 667: windowed by an id
        floor (`_gateway_id_floor`), not a `ts` range."""
        stamps = sorted(str(r.get("ts")) for r in rows if r.get("ts"))
        where: dict[str, Any] = {"source": "gateway", "event": SPEECH_OUTCOME_EVENT}
        try:
            since = _iso_minus(stamps[0], 1.0) if stamps else None
            if since:
                floor = self._gateway_id_floor(since)
                if floor is None:
                    return {}
                where["id"] = {">=": floor}
            found = self.store.query("ledger", where=where, order="id asc", limit=200)
        except Exception:  # noqa: BLE001 - an unread cut point is a line marked cut
            self.log.debug("history: speech outcome stamps unreadable", exc_info=True)
            return {}
        wanted = {int(r.get("id") or 0) for r in rows}
        out: dict[int, int] = {}
        for entry in found:
            body = entry.get("json")
            if not isinstance(body, Mapping) or body.get("outcome") != "cut":
                continue
            try:
                turn_id = int(body.get("turn_id") or 0)
                chars = body.get(SPEECH_OUTCOME_SPOKEN_CHARS)
            except (TypeError, ValueError):
                continue
            if turn_id in wanted and isinstance(chars, int) and not isinstance(chars, bool):
                out[turn_id] = chars
        return out

    # -- task 73 D.1 -------------------------------------------------------
    #: How far BEFORE an assistant turn's own `ts` the `tool_loop` row for its
    #: run is looked for. The two rows are written in the same `_finalize`
    #: pass -- `_record_tool_loop` runs in the `finally` of `_stream`'s tool
    #: loop and the `turns` row is appended after `_stream` returns -- so the
    #: ledger row is always stamped at or before the turn row. Measured over
    #: every assistant turn in the store that has one (3,393 pairs): the
    #: ledger row lands between 41 ms before the turn row and exactly on it.
    #: Thirty seconds is that worst case times 730.
    #:
    #:     with l as (select json_extract(json,'$.run_id') r, ts from ledger
    #:                where source='gateway'
    #:                  and json_extract(json,'$.event')='tool_loop')
    #:     select count(*), min(round((julianday(l.ts)-julianday(t.ts))*86400,3)),
    #:            max(round((julianday(l.ts)-julianday(t.ts))*86400,3))
    #:     from turns t join l on l.r=t.run_id where t.role='assistant';
    #:     -> 3393|-0.041|0.0
    TOOL_LOOP_WINDOW_S = 30.0

    #: The row ceiling on one scan. `store.query` takes one operator per
    #: column, so the window is opened with `ts >= lo` and closed in python
    #: on the turn's own `ts`; this is what stops a pathological burst from
    #: making the read unbounded. Measured over the 934 assistant turns since
    #: 2026-09-15: the busiest 30 s window before any of them held 207
    #: `source='gateway'` rows, mean 55.
    TOOL_LOOP_SCAN_ROWS = 512

    def tool_calls_by_run(
        self, rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
        """`run_id -> tool_loop.calls`, for the promise turns among `rows`.

        TASK 73 D.1, and the reason this read is cheap enough to sit on the
        fold path: it runs at all only for an assistant row that OPENS with a
        look-it-up promise, which is about ten turns a day in this store (173
        in seventeen days), and for each of those it is one indexed range
        scan over `ledger_source_ts` bounded at `TOOL_LOOP_SCAN_ROWS`. An
        ordinary refresh does no work here beyond the text test.

        WHY THE LEDGER AND NOT THE `tool_calls` TABLE, which is indexed on
        `run_id` and would need no window. `tool_calls` holds one row per
        EXECUTED call and the `tool_loop` row counts the calls the model
        ASKED for, and over the 173 promise turns the two disagree on four --
        r95c15181e8f8, rc71ec1c8a25e, r538444ed39a5, r1004186b0dad -- every
        one a turn that kept its call and has no `tool_calls` row. Reading
        the cheaper table would cut four real turns out of the robot's
        memory, and `calls` is also the exact field
        `bench/73/gx10-1/partB/b1_promise.py` defines the measured population
        by. Same field, or the 3.8 % is about a different population.

        A store error is swallowed and the map comes back short, which by
        `is_bare_promise`'s None rule means nothing is cut. A history read
        costs a memory, never a turn -- the same contract `refresh` keeps.
        """
        wanted: dict[str, str] = {}
        for row in rows:
            if row.get("role") != "assistant":
                continue
            run = row.get("run_id")
            if not run or not opens_with_promise(row.get("text")):
                continue
            stamp = str(row.get("ts") or "")
            if stamp:
                wanted[str(run)] = stamp
        found: dict[str, int] = {}
        for run, stamp in wanted.items():
            row = self._tool_loop_row(run, stamp)
            if row is not None:
                try:
                    found[run] = int(row.get(TOOL_LOOP_CALLS) or 0)
                except (TypeError, ValueError):
                    continue
        return found

    def _tool_loop_row(self, run_id: str, turn_ts: str) -> Mapping[str, Any] | None:
        """The `tool_loop` ledger row for one run, or None."""
        since = _iso_minus(turn_ts, self.TOOL_LOOP_WINDOW_S)
        if since is None:
            return None
        try:
            rows = self.store.query(
                "ledger",
                where={"source": TOOL_LOOP_SOURCE, "ts": {">=": since}},
                # BRIEF 797b: by `ts` so the plan seeks `ledger_source_ts`.
                # Ordered by id, 797's `ledger_source_id` and its ANALYZE
                # walked every gateway row from the oldest (13 s on the loop
                # in his reply at 02:12Z 12-05).
                order="ts asc, id asc", limit=self.TOOL_LOOP_SCAN_ROWS,
            )
        except Exception:  # noqa: BLE001 - a store hiccup must not cost a turn
            self.log.debug("history: ledger unreadable for run %s", run_id,
                           exc_info=True)
            return None
        for row in rows:
            if str(row.get("ts") or "") > turn_ts:
                # Past the turn's own stamp: the row cannot be this run's,
                # because the engine writes it before the `turns` row.
                break
            record = row.get("json")
            if not isinstance(record, Mapping):
                continue
            if (record.get(TOOL_LOOP_EVENT_KEY) == TOOL_LOOP_EVENT
                    and str(record.get(TOOL_LOOP_RUN_ID) or "") == run_id):
                return record
        return None

