"""The wake consumer: perception's `ledger` wakes become `presence` turns.

Task 31 Part B.6, the second half. The finding it closes is
`docs/results/31-head-perception-slice-1.md` Part B.3.9: perception mints wakes
and **delivers them nowhere**. There was no HTTP wake route, the store socket
carries `get/set/append/query` and no fifth call, every wake the brain runs is
an in-process `engine.submit` a second process cannot reach -- and so no `Turn`
in the repo was ever built with `trigger="presence"` though the admission
priority has been declared and unused since task 11 (`brain/turn/states.py:72`,
`"presence": 30`). (643: the gate stack's own `presence:*` verdicts are gone;
the room is the addressing decision's input, `addressing:nobody-visible`.)

**The transport is the ledger, read by a scheduler job.** Perception already
writes its wakes and its room events there as `source = "perception"` rows,
which `docs/contracts/store.md` calls "what the robot saw or heard about the
room". A row is a record with a store-stamped `ts` and an id that only goes up,
which is all a consumer needs; nothing new crosses the socket, no method is
added, and perception does not have to learn a second protocol. `mind_presence`
reads the rows past its cursor each tick and marks what it did with each one.

**NEVER `chat.send`.** B.3.9 found that path and rejected it on purpose: the
body websocket's `chat.send` submits at `trigger="voice"`, priority 100, which
is *turn injection as a person speaking* -- the text lands in `turns` as a user
utterance and is broadcast to the body as `user_message`. A robot that greets a
stranger because perception pretended to be the stranger is a worse fault than a
wake that never fires. A wake is the robot noticing something, so it is a turn
of its own trigger at its own priority, below every human utterance.

**THE WAKE ROW IS THE TRIGGER, AND IT IS THE ONLY TRIGGER.** Task 35 Part F,
2026-09-13: `WAKES` used to name two of ROOM.md's four event types --
`person.enter` and `person.identity_resolved` -- so any room-event row that
happened to carry a `kind` could speak. It names the wake row now
(`event == "wake"`, written by `perception/room.py`'s `LedgerWakeSink`),
carrying one of `docs/rules/perception.md` section 7's two kinds:

  * `arrival:<name>` -- perception's own re-greet rule already decided it:
    `REGREET_AFTER_SECONDS` 300 measured against the identity's last sighting
    **before this tick** (`perception/people.py:_maybe_arrival_wake`, Part A).
  * `unknown:<pid>:dwell` -- `ANON_WAKE_DWELL_S` 20 s of dwell, once per pid
    (`perception/persons.py`, `due_wakes` then `mark_wake_fired`).

**Why the raw enters and resolutions are records and not triggers.** Every rule
about when a person's presence is worth speaking about already lives in
perception: the 600 s identity linger, the 300 s re-greet, one dwell wake per
person, and Part G's two fixes on top of them. A consumer that also woke on
`person.enter` / `person.identity_resolved` would be a second, dumber arbiter
sitting downstream of all of that -- and Part C's rekey re-asks the enter
questions on every key change (three pids resolved to Ryan in four hours on
2026-09-13), so "greet on every re-mint" would be one `kind` field away at all
times. With the wake row as the sole trigger that is impossible **by
construction** rather than by a second suppression on the brain's side:
perception decides *when* the robot speaks about presence, the brain decides
*what it says*.

The four ROOM.md event types (`person.enter`, `person.leave`,
`person.identity_resolved`, `scene.lighting_change`) are still consumed and
still recorded here -- they are what the robot saw -- and never spoken.
`person.leave` never woke anyway (rules 7, `ENRICHMENT_ROUTES`: "a stranger's
exit fires nobody's trigger"; a robot that says goodbye to the door is the
fault, not the feature), and neither did `scene.lighting_change` (the room
model's hysteresis already throttles it to one per 45 s; it is context for the
next turn, not a reason for one).

A consumed row that does not wake is still marked delivered, so the cursor never
stalls behind rows nothing will ever speak. **Nor does it stall behind rows this
consumer does not own at all**: see `Batch` and `read_undelivered`, Part F.1.

**The vocabulary is section 7's, and the words are the brain's.** `arrival:<name>`
and `unknown:<pid>:dwell`, each rendered here into the text the model reads and
the `directive` beside it. RRRobot's daemon posted the prompt and the directive
over the wire (`presence.py:1930-1953`); this one does not, and that is
deliberate. A perception client may append `ledger` rows (`brain/store/acl.py`),
so a row that could supply its own `text` would be the ritual hole again with a
different key: arbitrary text, spoken. The row supplies a **kind**; the brain
supplies the sentence, and only the name or the pid inside the kind reaches it,
bounded by `NAME_RE` and `PID_RE`. Anything else in the `kind` position is
refused -- an unknown wake kind is recorded and never spoken.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from mind.common import append_ledger, epoch, iso, read_state, write_state

from ..row_keys import (
    GIST_PEOPLE_IN_FRAME,
    GIST_TS,
    PERSON_ENTER,
    PERSON_IDENTITY_RESOLVED,
    PERSON_LEAVE,
    ROOM_GIST,
    ROOM_IDENTITY_STATES,
    ROOM_ROSTER,
    ROSTER_IDENTITY,
    ROSTER_PID,
    ROSTER_STATUS,
    ROSTER_STATUS_UNKNOWN_STABLE,
    SCENE_LIGHTING_CHANGE,
)

#: TASK 219 STEP 4(b): THE ROOM ROW'S ONE AGE BOUND, imported from the brain's
#: ONE reader of that row. This module used to carry its own `read_room`, a
#: byte-for-byte sibling of `turn/gates.read_room` and equally unbounded; it is
#: gone, `mind_loop/loop.py` calls the one reader, and the bound comes from
#: where the bound is derived instead of being re-picked here.
from ..turn.gates import ROOM_MAX_AGE_S, room_age
from ..turn.states import PRESENCE_TRIGGER

log = logging.getLogger("brain.mind_loop.presence")

#: `ledger.source` for everything perception writes (`docs/contracts/store.md`).
SOURCE = "perception"

#: `json.event` on the row perception's `LedgerWakeSink` writes
#: (`perception/room.py:370`).
WAKE_EVENT = "wake"

#: `docs/rules/perception.md` section 7, and `perception/people.py`'s
#: `ROOM_EVENT_TYPES`, in the same order.
EVENT_TYPES = (
    #: Through the constants since task 133 Part B registered this file with
    #: `tools/row_keys_lint.py` -- an event name is the one key both sides
    #: select on, and these four were four literals.
    PERSON_ENTER,
    PERSON_LEAVE,
    PERSON_IDENTITY_RESOLVED,
    SCENE_LIGHTING_CHANGE,
)

#: Which `ledger` rows may carry a wake to the model at all: **the wake rows**,
#: and nothing else. Task 35 Part F, 2026-09-13 -- it held
#: `{"person.enter", "person.identity_resolved"}` until the planning session
#: moved the decision wholly into perception. See "THE WAKE ROW IS THE TRIGGER"
#: in the module docstring for the reasoning; `vocabulary()` is the table of
#: which kinds such a row may carry.
WAKES = frozenset({WAKE_EVENT})

#: `brain/turn/states.py`, `PRIORITY["presence"] = 30`. Named here so the turn
#: this module builds and the priority the admission rules declare cannot drift;
#: `Turn.priority` derives it from the trigger, and a test asserts the 30.
#: TASK 163: TAKEN FROM `turn.states`, not spelled here. `turn/engine.py` reads
#: this trigger to put `turns.source='presence'` on the user row and cannot
#: import this module, so the string lives beside its admission priority -- the
#: arrangement `social/submit.py` has had since 137 E2. The name stays `TRIGGER`
#: so this module's own call sites are unchanged.
TRIGGER = PRESENCE_TRIGGER

#: The mind's own bookkeeping row: the cursor, the counts, and whether delivery
#: was armed at the last tick. `state.mind.presence_wakes`, writer
#: `brain.mind_loop`. Under `mind.` and therefore **outside** what a perception
#: client may write (`brain/store/acl.py`), so nothing on the socket can rewind
#: the cursor and have a wake delivered twice.
CURSOR_STATE = "mind.presence_wakes"

#: Task 32, route 2. The dwell wake that has NOT yet been answered with a name,
#: per session. **Why it is here and not in `state.enrolment.provisional`**: the
#: provisional row is post-call state keyed by a name, and an unanswered wake has
#: no name yet -- a placeholder in that row would render into the Room model
#: block as "probably <nothing>" (`brain/context/blocks.py`). What this row holds
#: is a fact about a *wake*, which is this module's subject.
#:
#: **The ACL property, which is the reason for the `mind.` prefix and is
#: load-bearing.** `brain/store/acl.py`'s `PERCEPTION` may set `state` rows whose
#: key is `room_now` or begins `perception.`, and nothing else. This key begins
#: `mind.`, so **nothing on the store socket can forge an unresolved wake** and
#: so cause the brain to run an extraction and enrol a face. A perception client
#: can already mint the ledger row that *asks* for a wake; it cannot mint the
#: brain's record that one is outstanding. A test pins the refusal.
#:
#: **Why a sibling key and not a field inside `CURSOR_STATE`.** `save_cursor`
#: is a read-modify-write on a worker thread and so is this row's writer; folded
#: into one row, a cursor advance landing between this row's read and its write
#: would silently drop either the pending wake or the cursor. Two keys, one
#: writer each, no window. It is the same namespace, the same module and the
#: same ACL ceiling, which is all the neighbourhood was ever for.
PENDING_STATE = CURSOR_STATE + ".pending"

#: The payload's shape version (`enrolment.STATE_VERSION`'s rule).
PENDING_VERSION = 1

#: How long an unanswered dwell wake stays answerable. `IDENTITY_LINGER_S`
#: (`perception/people.py`, rules 6), the same 600 s `enrolment.PROVISIONAL_TTL_S`
#: takes and for the same reason: past it the room model has stopped claiming
#: the person is still about, so a wake about them has nothing left to attach to.
#: It is a ceiling, not the expected life -- the ordinary end of a pending wake
#: is a name or a refusal on the very next turn.
PENDING_TTL_S = 600.0

#: The opening of `_unknown_dwell`'s text, shared with it so the sentence the
#: model reads and the sentence this module recognises cannot drift. The pid is
#: read back out of the `[LOOK:...]` tag that the same function writes.
DWELL_PREFIX = (
    "[camera-presence] Someone whose face you have not registered has been in "
    "the room"
)

#: `DWELL_PREFIX` + the optional dwell clause + the `[LOOK:<pid>]` tag. The
#: middle is `[^.\[\]]*` and not `.*`, so a wake carrying a second sentence or
#: a second tag does not match: this decides whether the brain will later enrol
#: somebody, and it should recognise the sentence it wrote and nothing else.
DWELL_RE = re.compile(
    r"^" + re.escape(DWELL_PREFIX) + r"[^.\[\]]*\. \[LOOK:([A-Za-z0-9_\-]{1,24})\]$"
)

#: How many rows one tick will consume. A backlog drains over several ticks
#: rather than submitting a burst of turns at once.
BATCH = 50

#: A wake older than this is consumed and **not** spoken. Two reasons, and both
#: are load-bearing. A greeting is only a greeting while the person is still in
#: the doorway -- the room model's own person decay is 60 s. And this is what
#: makes it safe to run the consumer disabled (`MindConfig.presence_wakes` off)
#: while perception is proved: the rows minted during that window age out
#: instead of being spoken in a rush the moment delivery is armed.
MAX_AGE_S = 120.0
#: BRIEF 357: the `wake_delivered` row's `reason` (and `why`) on an arrival
#: consumed unspoken because a conversation was already going. A skip, never
#: "unknown wake kind" and never a failure.
ALREADY_IN_CONVERSATION = "already in conversation"

WRITER = "brain.mind_loop"

#: What a name and a pid may look like inside a wake kind. The kind string comes
#: off a `ledger` row, and a perception client is allowed to append those
#: (`brain/store/acl.py`), so the one piece of it that reaches the model is
#: bounded here: at most three name-shaped words, and the pid is the room
#: model's short handle. Without this, `arrival:<anything at all>` would be a
#: sentence of the caller's choosing dressed as a greeting -- the same fault the
#: ACL closes one layer up. It bounds the **shape** and is not a sanitiser: what
#: keeps this path safe is that the row picks a kind and the brain writes the
#: sentence, with the ACL deciding who may write a row at all.
NAME_RE = re.compile(r"[^\W\d_][\w'\-]{0,23}(?: [^\W\d_][\w'\-]{0,23}){0,2}")
PID_RE = re.compile(r"[A-Za-z0-9_\-]{1,24}")


# ======================================================================
# section 7's vocabulary
# ======================================================================


#: TASK 219 STEP 4(c): THE RETURN CLAUSE'S FLOOR, unchanged -- under a minute
#: away is not worth a sentence about time.
ARRIVAL_RETURN_FLOOR_S = 60.0


def _arrival(name: str, away_s: float | None,
             observed_s: float | None = None) -> tuple[str, str]:
    """The arrival wake's text and directive. A GAP HAS NO RETURN CLAUSE.

    TASK 219 STEP 4(c), and the row this repairs is turn 9667/9668 at
    2026-10-17T19:39:37Z: "It has been about 13 minutes since you last saw
    them", said to a man who had not left. `away_s` is NOT this process's
    arithmetic -- perception computes it (`perception/people.py`, the arrival
    wake) as `now - identity_last_seen[name]`, and
    `people.seed_identity_last_seen` re-seeds that map from `entities.last_seen`
    on every start. So an `away_s` of 780 s says only "the last row anybody
    wrote about him is 780 s old". It says nothing about whether a camera was
    pointed at the room for those 780 s, and on 2026-10-17 it was: perception
    ticked into a log-only sink from 19:26:41.681Z and a human restart at
    19:39:09Z ended it.

    `observed_s` is the other half, and perception is the only party that has
    it: how long the process that minted this wake had been watching, in the
    same clock and at the same instant as `away_s`. The clause is said only
    when the away interval fits inside it:

      * `away_s <= observed_s` -- WATCHED END TO END. "It has been about N
        minutes since you last saw them", exactly as before.
      * `away_s > observed_s` -- A GAP. The arrival still wakes the robot and
        he still greets the person; what he does not do is narrate an absence
        he cannot vouch for. **An arrival with no return clause**, which is
        also what a first meeting gets -- deliberately, because from the
        robot's side the two are the same state: somebody is here, and he
        cannot say when he last saw them.
      * `observed_s` ABSENT -- a gap, by the same reading. Every wake row
        written before step 4(c) landed has no such field, and `getattr`-style
        optimism here would be the one shape that cannot report ABSENT. The
        cost is bounded: `MAX_AGE_S` is 120 s, so only wake rows minted in the
        two minutes before the restart that carries this code can be affected,
        and the direction of the loss is one missing clause, never a false one.
    """
    when = ""
    if (away_s and away_s >= ARRIVAL_RETURN_FLOOR_S
            and observed_s is not None and away_s <= observed_s):
        when = f" It has been about {round(away_s / 60)} minutes since you last saw them."
    return (
        f"[camera-presence] {name} just arrived.{when}",
        f"Greet {name} the way you would greet someone you know walking back in: "
        "one short line, in your own voice. If you have nothing warm to say, say nothing.",
    )


def _unknown_dwell(pid: str, dwell_s: float | None) -> tuple[str, str]:
    """The dwell wake. Task 32 D.2, 2026-09-12: it used to say "someone you do
    not recognise", and that framing is what broke.

    The old sentence made the event about a STRANGER, so when the person turned
    out to be the one the model was already mid-conversation with, the whole
    wake stopped applying and the name that arrived was heard as a familiar
    voice saying a name rather than a face being introduced. Both halves are
    true at once -- the face is unregistered, the partner is familiar -- and
    the wake now says which one it is about, and what to do.

    **No conditional on knowing the person.** Ryan, 2026-09-12: "'if you know
    who you are talking to' is also confusing it ... it is acting as if that
    means I should already be registered." A clause the model can evaluate is
    a clause it can answer "yes, and therefore this is already done" to, which
    is the week-old-Ryan reasoning in another costume. The only condition left
    is whether it HAS a name, and a name it already knows them by counts.
    """
    held = f" for about {round(dwell_s)} seconds" if dwell_s else ""
    return (
        f"{DWELL_PREFIX}{held}. [LOOK:{pid}]",
        "Call `enrol_face` with the name you have for this person -- the one they "
        "just gave you, or the one you have been calling them in this conversation, "
        "even if they have not said it to you tonight -- and say you have done it. "
        "Your camera has not learned their face; knowing who you are "
        "talking to does not mean their face is registered, and faces are registered "
        "only by `enrol_face`, which you have right now. The name is provisional "
        "until they confirm it, so being unsure is not a reason to hold it back. "
        "Only if you have no name for them at all, ask for their name, once, "
        "briefly, and call `enrol_face` when they give it. If they would rather not "
        "say, let it go and do not ask again.",
    )


def vocabulary(kind: str, payload: Mapping[str, Any]) -> tuple[str, str] | None:
    """Section 7's two wake kinds as (text, directive), or None if it is neither.

    None is a refusal, not an omission: an unrecognised `kind` is recorded and
    never spoken. The kind string is parsed, never interpolated into the text --
    only the name or the pid it names reaches the model, so a `kind` carrying a
    sentence cannot become a sentence the robot says.
    """
    if kind.startswith("arrival:"):
        name = kind.split(":", 1)[1].strip()
        if not name or name.lower() == "none" or not NAME_RE.fullmatch(name):
            # TASK 210: None here is still a refusal to SPEAK, and for an
            # unnamed arrival (`arrival:anon:<pid>`, `arrival:tr:<id>`) it is
            # the designed answer rather than a fault -- `arrival_key` is what
            # tells the two apart, and the row still WAKES the robot. See its
            # docstring; the ordering is deliberate, because an unnamed arrival
            # must not reach `_arrival` and interpolate a roster key into a
            # sentence the robot says.
            return None
        #: TASK 219 STEP 4(c): `observed_s` rides the same wake row `away_s`
        #: does (`perception/people.py`, the arrival wake) and is read here
        #: with the same tolerance -- absent means a gap, see `_arrival`.
        return _arrival(name, _as_float(payload.get("away_s")),
                        _as_float(payload.get("observed_s")))
    pid = dwell_kind_pid(kind)
    if pid is not None:
        return _unknown_dwell(pid, _as_float(payload.get("dwell_s")))
    return None


#: TASK 210: the roster-key spellings an UNNAMED arrival wears. Perception
#: mints `arrival:<subject>` where the subject is the person's name when it has
#: one and the ROSTER KEY when it does not (`people.py:_maybe_arrival_wake`),
#: and a roster key is `anon:<pid>`, `tr:<track id>` or `id:<name>`. The two
#: spaces are disjoint because `NAME_RE` forbids a colon, which is what lets
#: one kind string carry both without a second field.
ROSTER_KEY_PREFIXES = ("anon:", "tr:", "id:")


def arrival_subject(kind: str) -> str | None:
    """The subject of any `arrival:` wake kind, named or not. One declaration.

    `dwell_kind_pid`'s sibling and for its stated reason: the mind loop decides
    whether a row WAKES THE ROBOT and `vocabulary` decides whether it SPEAKS,
    and if the two recognised an arrival by their own spellings a row could be
    an arrival to one and not to the other -- so the robot would wake for rows
    it would not speak for, or worse, speak for rows it had not woken for.
    """
    text = str(kind or "")
    if not text.startswith("arrival:"):
        return None
    subject = text.split(":", 1)[1].strip()
    return subject or None


def arrival_key(kind: str) -> str | None:
    """The ROSTER KEY of an unnamed arrival, or None for a named one.

    **TASK 210: THIS IS A DELIBERATE NON-SPEAKING KIND, NOT AN UNKNOWN ONE**,
    and the difference is the whole of why the function exists. Before 210 a
    wake kind that `vocabulary` could not render was logged as
    `"an unknown wake kind; not delivered"` -- a warning, correctly, because
    every such kind was a bug. An unnamed arrival is not: perception means it,
    the brain WAKES on it, and the robot deliberately says nothing, because
    there is nothing to say to somebody it cannot name and `unknown:<pid>:dwell`
    is already the wake that asks their name twenty seconds later. Logging it
    as unknown would put a warning a second into the log for a working robot
    and bury the real ones (results 35 W.4 is what happens when the two name
    paths are not reconciled).
    """
    subject = arrival_subject(kind)
    if subject is None or NAME_RE.fullmatch(subject):
        return None
    return subject if subject.startswith(ROSTER_KEY_PREFIXES) else None


def dwell_kind_pid(kind: str) -> str | None:
    """The pid in the wake KIND `unknown:<pid>:dwell`, or None for any other.

    TASK 133 PART B, AND IT IS ONE DECLARATION ON PURPOSE. `vocabulary` decides
    whether a row becomes the sentence that asks somebody their name, and the
    mind loop decides whether that sentence may be spoken; if the two recognised
    the kind by their own spellings, a wake could be a name-ask to one and not
    to the other, and the gate would be open on exactly the rows it could not
    recognise. So the recognition is here, once, and both call it.

    ITS SIBLING IS `dwell_pid` BELOW, AND THE DIFFERENCE IS THE INPUT, not the
    answer: that one reads the pid off the wake's TEXT (`DWELL_RE`), because the
    turn it serves does not carry a kind. This one reads the ROW's kind, which
    is the trigger (see "THE WAKE ROW IS THE TRIGGER" in the module docstring)
    and is what the consumer has in hand before any sentence exists.
    """
    parts = str(kind or "").split(":")
    if len(parts) != 3 or parts[0] != "unknown" or parts[2] != "dwell":
        return None
    return parts[1] if PID_RE.fullmatch(parts[1]) else None


def _as_float(value: Any) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


# ======================================================================
# TASK 133 PART B: THE ONE FAIL-CLOSED RULE ON THE NAME-ASK
# ======================================================================
#
# THE FAULT IT CLOSES, in Ryan's words on 2026-10-04 21:46Z: "The robot just
# asked for my name, but I'm the only person in view", and "I'm fairly sure it
# was a phantom second person. This has continued to occur since my last
# report."
#
# WHAT ACTUALLY SPOKE, read off the store that evening: the `wake` rows
# `unknown:450ed9:dwell` at 21:40:32.838Z and `unknown:496fdf:dwell` at
# 21:43:40.061Z -- THIS consumer, writer `brain.turn`, admission priority 30,
# `turns.source` NULL, no social row. He was in frame and he was KNOWN:
# `arrival:Ryan` at 21:36:19.275Z, and then fourteen `person.key_migrated` rows
# every one of them toward `id:Ryan`. The consolidation works; it is slower than
# the wake. The migrations landed 48 s and 5.3 s AFTER the ask. So the phantom
# is not a second person at all -- it is HIS OWN FACE, re-entering view, minted
# a fresh anon key, dwelling 20 s (`perception.persons.ANON_WAKE_DWELL_S`) and
# asked about before the key resolves.
#
# THE RULE, in one sentence: the dwell wake asks a name only when a FRESH
# frame's `people_in_frame` count EXCEEDS the number of people the room model
# has identified as present or seen within its own recency, AND the key the
# wake is about is not still resolving. Everything else is a NO-ASK: no room
# row, no fold, no frame time, a stale frame, no count, no identity census, no
# roster entry for the key, a key with a name on it or a key mid-resolution.
#
# WHY THE COUNT COMES FROM THE GIST FOLD AND NOT FROM THE BRAIN'S CAMERA TOOL.
# Both were read before this was built, and the deciding constraint is
# FRESHNESS, which the brief states as "a status code is not freshness and the
# age must be read, not assumed" (on 2026-10-03 a 22.5-hour-old frame was
# served at HTTP 200 for a whole day).
#
#   * The fold carries `ts`, which `gist.GistResult` documents as "wall clock at
#     the frame, not at the reply". The age is therefore a number this module
#     can compute and check. `brain/social/scene.py:_gist_reading` already reads
#     this fold exactly so -- age re-derived from `ts` against this clock, never
#     from the fold's own `age_s`, which is perception's age at PUBLISH.
#   * The camera tool has no such number and cannot get one. Results 133 A.4
#     censused all 189 camera results: `ok`, `description`, `frame`, `tier`,
#     `error`, `aborted_for_voice`, `look_ms`, `onset` -- no key matching
#     `person|people|present|nobody|count|face|empty|roster`, and none carrying
#     a time. Its transport is a plain GET of the Pi's `/camera/latest.jpg`,
#     whose only freshness signal is an ETag carrying the encoder's capture
#     SEQUENCE (`perception.ingest_head`, "Conditional GET") -- an equality
#     against a previous read, not an age in seconds -- and this tool neither
#     sends `If-None-Match` nor records the ETag.
#   * And the cost falls in the wrong place. A camera read is 6.7-14.2 s on
#     Tier A (`bench/12/partC/01-camera-live.txt`, and `BRAIN_CAMERA_TIER=a` is
#     live), on the engine serving the conversation -- which is why task 93 B.1
#     taught that tool to abort itself when Ryan starts to speak. This rule runs
#     on an ambient scheduler job, once per dwell wake, and there were fourteen
#     key migrations in one evening. Reading a state row costs microseconds.
#
# WHAT WAS CONSIDERED AND REJECTED as the count's source: the roster, `people`,
# `unknowns` and `n_present`. All four are the TRACK model, and the track model
# is where the phantom comes from -- results 133 A.4's ruling, "the confirmation
# cannot read the roster alone, because the roster IS the phantom". The gist is
# the independent modality that ruling names. Perception publishes no per-frame
# DETECTION count (`roster_frame` is a TF name, not a number), so there is no
# third seam to prefer.

#: THE FRESHNESS BOUND, AND IT IS THIS MODULE'S OWN `MAX_AGE_S`. A wake older
#: than 120 s is consumed and not spoken (`MAX_AGE_S` above, and the loop
#: enforces it), so a frame older than the oldest wake this consumer would speak
#: cannot be evidence about that wake: the two windows are deliberately one
#: number. It is also strictly tighter than the fold's own withholding bound
#: (`gist.GIST_MAX_AGE_S`, 180 s, which `docs/rules/perception.md` section 9
#: calls `SCENE_GIST_MAX_AGE_S`; the brain's mirror is `blocks.GIST_MAX_AGE_S`), so
#: perception withholding a stale fold and this rule refusing one cannot
#: disagree about which direction is safe.
#:
#: WHAT IT IS NOT: a tuned number. The gist runs on a 60 s cadence when the room
#: is active, so a published fold is ordinarily 0-60 s old and this bound
#: refuses only a gist that has stopped -- which is the case it is for.
CONFIRM_MAX_FRAME_AGE_S = MAX_AGE_S

#: A frame stamped AHEAD of this clock by more than this is refused rather than
#: read as "very fresh". Perception and the brain share gx10-1's clock, so a
#: second of jitter is possible and a minute is two clocks disagreeing -- and an
#: age computed from a clock that is not this one is not an age.
CONFIRM_MAX_FRAME_SKEW_S = 1.0

#: The one status that may be asked about, as an ALLOWLIST of exactly one word.
#: `unknown_stable` is the tracker's settled stranger: the embedder has looked
#: and cannot match this face to the bank (`perception.track`, rules 2's status
#: machine). Every other status is a NO-ASK, and that is the whole second half
#: of the rule -- `identifying` is the bank still being consulted, which is a
#: migration pending; `known` and `uncertain` are a face that HAS or HAD a name,
#: which is Ryan's own face on its way back to `id:Ryan`. An allowlist and never
#: a denylist, so a status perception adds later cannot open this gate.
CONFIRM_ASKABLE_STATUS = ROSTER_STATUS_UNKNOWN_STABLE


@dataclass(frozen=True)
class NameAsk:
    """The verdict on one name-ask. COUNTS, KINDS AND TIMES -- NEVER WORDS.

    `why` is built here from numbers and fixed phrases only: no name, no roster
    key, no gist sentence and no part of the model's answer reaches it, because
    it is written to the `wake_delivered` row's `why` and read out of the store.
    """

    allow: bool
    why: str
    people_in_frame: int | None = None
    identified: int | None = None
    frame_age_s: float | None = None


def frame_census(room: Any, *, now_wall: float) -> NameAsk:
    """BRIEF 413: the FRAME'S TWO NUMBERS -- people in frame and identified --
    read under the name-ask's own discipline, for every reader that needs them.

    `allow` is True when both numbers were READ (fresh row, fresh fold, a whole
    `people_in_frame`, an identity census), and the refusal is returned as is
    otherwise -- the name-ask's own words, so "1 in frame, 1 identified" means
    one thing whichever reader printed it. `name_ask_allowed` reads through
    this and then asks its key questions; `inner_life`'s arrival edge reads
    through it and asks only whether the frame bears one more person than it
    has identified. One reader of the numbers, so the name-ask and the arrival
    cannot disagree about who is in the room.
    """
    if not isinstance(room, Mapping):
        return NameAsk(False, "no room row")
    #: TASK 219 STEP 4(b): THE ROW'S OWN AGE, BOUNDED, AND STALE IS A REFUSAL
    #: HERE -- which is a reading this consumer's purpose demands rather than a
    #: default. Everything below compares a FRAME COUNT against a CENSUS of who
    #: the room model has identified as present or lingering, and the census
    #: (`ROOM_IDENTITY_STATES`) and the roster entry carry no clock of their
    #: own: they are only ever as current as the row they ride on. A frozen row
    #: therefore serves a frozen census, and the direction it fails in is the
    #: wrong one -- a person identified SINCE the freeze is missing from
    #: `identified`, which makes `count <= identified` false and OPENS the gate.
    #: That is the 2026-10-04 ask again, wearing a stale row. This rule's
    #: declared discipline is "fail-closed on every unknown", so a row older
    #: than perception's own cadence allows, or one that does not say when it
    #: was taken, is a refusal and never an ask.
    #:
    #: The gist fold's OWN age is still checked separately below against
    #: `CONFIRM_MAX_FRAME_AGE_S`: two different quantities, two bounds, and
    #: neither is read for the other.
    row_age = room_age(room, now_wall, max_age_s=ROOM_MAX_AGE_S)
    if row_age.why == "no-ts":
        return NameAsk(False, "room row has no readable ts")
    if not row_age.fresh:
        return NameAsk(False, f"room row {row_age.age_s:.0f}s old")
    fold = room.get(ROOM_GIST)
    if not isinstance(fold, Mapping):
        #: Perception withheld the fold (no gist in 180 s, or the stage is not
        #: attached), or the row predates the fold. Either way there is no frame
        #: to count, which is the brief's "no frame means no ask".
        return NameAsk(False, "no gist fold")
    seen = epoch(fold.get(GIST_TS))
    if seen is None:
        return NameAsk(False, "gist fold has no readable ts")
    age = now_wall - seen
    if age > CONFIRM_MAX_FRAME_AGE_S:
        return NameAsk(False, f"frame {age:.0f}s old", frame_age_s=round(age, 3))
    if age < -CONFIRM_MAX_FRAME_SKEW_S:
        return NameAsk(False, f"frame {-age:.0f}s ahead of the clock",
                       frame_age_s=round(age, 3))
    count = fold.get(GIST_PEOPLE_IN_FRAME)
    if not isinstance(count, int) or isinstance(count, bool):
        #: NO READING, and it is never read as 0 or 1. Absent on every row
        #: written before this task; null whenever the model did not answer the
        #: closed line or answered it with something that is not a whole number.
        #: Results 132 A4 measured that field unparseable on 2 of 40 answers --
        #: on the camera tool's body, the only body it has been measured on --
        #: so it is unreliable PER READING and the rule must never guess.
        return NameAsk(False, "no people_in_frame reading",
                       frame_age_s=round(age, 3))
    states = room.get(ROOM_IDENTITY_STATES)
    if not isinstance(states, Mapping):
        return NameAsk(False, "no identity census", count, frame_age_s=round(age, 3))
    #: THE DENOMINATOR IS THE SIZE OF THE CENSUS, NOT A FILTER OVER ITS VALUES.
    #: `people.identity_states` publishes `present` for a live known track and
    #: `uncertain` for a name confirmed within `IDENTITY_LINGER_S` (600 s) with
    #: an unresolved track in frame, and OMITS absent entirely (perception rules
    #: 6, "Consumers must treat `uncertain` as not-absent"). So every entry is a
    #: person this room model says is identified and about, which is exactly the
    #: brief's "already-identified people present or seen within a stated
    #: recency" -- and the recency is the producer's own 600 s, inherited rather
    #: than re-declared here where it could drift.
    #:
    #: Counting entries rather than matching words is also the FAIL-CLOSED
    #: reading: a state perception adds later would raise this number, which
    #: raises the bar for asking. The values are never read, so no name and no
    #: state word is needed here at all.
    #:
    #: WHAT IT COSTS, SAID PLAINLY. An identity seen within the linger but NOT
    #: in the room raises the bar too, so a genuine stranger standing alone in
    #: front of the camera within ten minutes of Ryan leaving is not asked their
    #: name. That is the brief's rule as written ("present **or seen within a
    #: stated recency**") and it is the direction that fails safe; it decays on
    #: its own at `perception.track.IDENTITY_LINGER_S`, and the price of the
    #: other direction is the 2026-10-04 asks.
    identified = len(states)
    return NameAsk(True, f"{count} in frame, {identified} identified",
                   count, identified, round(age, 3))


def frame_bears_one_more(census: NameAsk) -> bool:
    """BRIEF 413 (1): does the frame hold someone it has NOT identified?

    The name-ask's comparison, the other way up: `count > identified`. A census
    that could not be read bears nothing, which is the fail-closed reading the
    name-ask itself takes.
    """
    return (census.allow and census.people_in_frame is not None
            and census.identified is not None
            and census.people_in_frame > census.identified)


def name_ask_allowed(room: Any, *, pid: str, now_wall: float) -> NameAsk:
    """May the dwell wake about `pid` ask a name? Fail-closed on every unknown.

    `room` is `state.room_now`'s payload (the dict, not the row). Every refusal
    names itself, and NO branch here raises: a reader that can raise on a shape
    it did not expect is a reader that fails open the first time perception
    writes something new.

    BRIEF 413: the frame's numbers come from `frame_census`, the one reader the
    arrival edge shares; the key questions below are this rule's own.
    """
    census = frame_census(room, now_wall=now_wall)
    if not census.allow:
        return census
    count, identified, age = (census.people_in_frame, census.identified,
                              census.frame_age_s)
    if count is None or identified is None or age is None:
        return NameAsk(False, "no frame census", count, identified, age)
    entry = _roster_entry(room, pid)
    if entry is None:
        #: The wake is about a key the room model is not publishing. Nothing can
        #: be known about it, so nothing is asked.
        return NameAsk(False, "no roster entry for the key", count, identified,
                       round(age, 3))
    if entry.get(ROSTER_IDENTITY) is not None:
        return NameAsk(False, "the key already has an identity", count, identified,
                       round(age, 3))
    status = entry.get(ROSTER_STATUS)
    if status != CONFIRM_ASKABLE_STATUS:
        #: `identifying` is the common one and it is a migration pending.
        return NameAsk(False, "the key is still resolving", count, identified,
                       round(age, 3))
    if count <= identified:
        #: THE WHOLE OF RYAN'S FAULT, IN ONE COMPARISON. One person in frame and
        #: one person identified within the last ten minutes is that one person,
        #: whatever the key says.
        return NameAsk(False, f"{count} in frame, {identified} identified",
                       count, identified, round(age, 3))
    return NameAsk(True, f"{count} in frame, {identified} identified",
                   count, identified, round(age, 3))


#: **THIS MODULE'S `read_room` IS GONE, AND THAT IS TASK 219 STEP 4(b).** It
#: was a second spelling of `turn/gates.read_room` -- same row, same bare key,
#: same fail-open to None, same absence of any age check -- and "a name two
#: components both spell will be spelled two ways". `mind_loop/loop.py` calls
#: `turn/gates.read_room` now, `name_ask_allowed` below bounds the row's age
#: against `ROOM_MAX_AGE_S`, and `tests/rules/test_gates_room_age.py` fails if
#: a reader of this row reappears in this module.


def _roster_entry(room: Mapping[str, Any], pid: str) -> Mapping[str, Any] | None:
    """The roster entry whose `pid` is this wake's pid, or None.

    MATCHED ON `pid` AND NOT ON THE KEY, because the key is what moves: the wake
    carries the pid out of `unknown:<pid>:dwell`, and the entry it belongs to is
    keyed `anon:<pid>` until the migration rekeys it `id:<name>` (and both
    carried `pid='450ed9'` on the 2026-10-04 rows). One pid, one person, through
    the churn the key goes through.
    """
    roster = room.get(ROOM_ROSTER)
    if not isinstance(roster, list) or not pid:
        return None
    for entry in roster:
        if isinstance(entry, Mapping) and entry.get(ROSTER_PID) == pid:
            return entry
    return None


# ======================================================================
# the rows
# ======================================================================


@dataclass
class Wake:
    """One perception row the consumer has decided about."""

    row_id: int
    event: str
    at: float
    kind: str = ""
    text: str = ""
    directive: str = ""
    payload: Mapping[str, Any] = field(default_factory=dict)

    @property
    def speaks(self) -> bool:
        return bool(self.text)

    def identity(self) -> str | None:
        value = self.payload.get("identity")
        return str(value) if value else None


def parse(row: Mapping[str, Any], *, row_id: int, ts: float) -> Wake | None:
    """One `ledger` row as a `Wake`, or None if this consumer does not own it.

    Two shapes are accepted, because both are rows this consumer owns and must
    move its cursor past: the wake row (`event == "wake"`, the vocabulary in
    `kind`, `perception/room.py:370`) and a room-event row of one of the four
    ROOM.md types (`perception/room.py:788`).

    **Only the wake row can speak** (Part F, the module docstring). A room-event
    row is parsed, recorded and consumed; if one ever arrived carrying a `kind`
    it would be logged and still not spoken. Today none does: `SELECT COUNT(*)
    FROM ledger WHERE source='perception' AND json_extract(json,'$.event') IN
    ('person.enter','person.identity_resolved','person.leave',
    'scene.lighting_change') AND json_extract(json,'$.kind') IS NOT NULL` -> 0
    over the whole store on 2026-09-13.

    A wake row already marked `delivered` is not ours.
    """
    event = str(row.get("event") or "")
    if event == WAKE_EVENT:
        if row.get("delivered"):
            return None
        kind = str(row.get("kind") or "")
        event_type = str(row.get("event_type") or "") or _event_of(kind)
        if event_type not in EVENT_TYPES:  # a row naming a type section 7 does not
            event_type = _event_of(kind)
    elif event in EVENT_TYPES:
        kind = str(row.get("kind") or "")
        event_type = event
    else:
        return None
    wake = Wake(row_id=row_id, event=event_type, at=ts, kind=kind, payload=dict(row))
    if kind and event not in WAKES:
        # A room-event row carrying a wake kind. A record, not a trigger.
        log.info(
            "presence: ledger row %s is a %s carrying kind %r; recorded, not spoken "
            "(task 35 Part F: only a wake row wakes)",
            row_id, event_type, kind,
        )
    elif kind:
        spoken = vocabulary(kind, row)
        if spoken is None and arrival_key(kind) is not None:
            # TASK 210: wake only, by design. Recorded at info so a working
            # robot does not warn once per stranger, and named so a reader can
            # tell this from the line below it.
            log.info(
                "presence: ledger row %s is an unnamed arrival %r; it wakes the "
                "robot and does not speak (task 210 ruling 1)", row_id, kind,
            )
        elif spoken is None:
            log.warning(
                "presence: ledger row %s carries an unknown wake kind %r; not delivered",
                row_id, kind,
            )
        else:
            wake.text, wake.directive = spoken
    return wake


def _event_of(kind: str) -> str:
    """The event type a bare wake kind belongs to (section 7).

    Both of section 7's kinds are about a person who is now in the room, which
    is `person.enter`; the dwell wake is the same entry twenty seconds on, and
    the arrival wake is the same entry with a name. A row that says its own
    `event_type` is believed over this.
    """
    return PERSON_ENTER


@dataclass
class Batch:
    """One tick's read of the ledger: what was **scanned**, and what was ours.

    TASK 35 PART F.1, AND THE WHOLE OF WHY THIS TYPE EXISTS. `read_undelivered`
    used to return a bare list of the rows `parse` recognised, and the loop
    saved the cursor only to the last row it consumed. A `ledger` query for
    `source = "perception"` returns **every** perception row past the cursor --
    `tick_summary`, `camera_fault`, `object.enter`, this consumer's own
    `wake_delivered` records -- and this consumer owns few of them. So a run of
    `BATCH` consecutive rows that `parse` refuses returned an empty list, the
    loop saved no cursor, and the next tick read the same 50 rows for ever:
    a **wedge**, not a backlog. It happened at 2026-09-12T19:20:22Z on
    `gx10-1` -- one `wake_delivered`, 48 `tick_summary` rows across a quiet
    stretch and one `object.enter` -- and the consumer sat at id 34130 for 25
    hours while `mind_presence` reported success on every spin
    (`SELECT key, updated_at, json FROM state WHERE key='mind.presence_wakes'`).

    `scanned` is how many rows the query returned and `high_id` the largest id
    among them: the high-water mark of what this consumer has **looked at**,
    which is not the same as what it owns. A batch that scanned rows has made
    progress even when it parsed nothing, and the cursor may be saved to
    `high_id` -- the rows behind it have been read and decided (they are not
    ours). A batch that scanned **nothing** has made no progress and must leave
    the cursor alone: `high_id` is 0 there, and saving it would rewind the
    consumer to the beginning of the ledger.
    """

    wakes: list[Wake] = field(default_factory=list)
    scanned: int = 0
    high_id: int = 0


def read_undelivered(store: Any, *, after_id: int, limit: int = BATCH) -> Batch:
    """The perception rows past the cursor, oldest first, as a `Batch`.

    `ledger` ids only go up and the store stamps `ts` at the insert, so the
    cursor is the whole of "which rows have been delivered" -- there is no
    second write to the ledger row itself, which is append-only by contract.
    """
    try:
        rows = store.query(
            "ledger",
            where={"source": SOURCE, "id": {">": int(after_id)}},
            order="id",
            limit=int(limit),
        )
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("presence: the ledger could not be read", exc_info=True)
        # Nothing was scanned, so nothing may move: a failed read is not
        # evidence that the rows behind it were decided.
        return Batch()
    batch = Batch()
    for row in rows:
        try:
            row_id = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        # Scanned counts the row whatever it turns out to be -- a row this
        # consumer will never own is exactly the row the cursor has to get past.
        batch.scanned += 1
        batch.high_id = max(batch.high_id, row_id)
        payload = row.get("json")
        if not isinstance(payload, dict):
            continue
        wake = parse(payload, row_id=row_id, ts=epoch(row.get("ts")) or 0.0)
        if wake is not None:
            batch.wakes.append(wake)
    return batch


def newest_id(store: Any) -> int:
    """The newest perception row id, for a consumer that has never run.

    A brain that starts with a cursor of zero would walk every perception row
    ever written -- Part B.3's bench runs included -- and record a stale drop
    for each. The first tick adopts the present instead: nothing before the
    consumer existed was ever going to be delivered.
    """
    try:
        rows = store.query("ledger", where={"source": SOURCE}, order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        log.warning("presence: the ledger could not be read", exc_info=True)
        return 0
    return int(rows[0]["id"]) if rows else 0


def turn_for(wake: Wake, *, session_id: str) -> Any:
    """The `presence` turn. Priority 30 comes from the trigger, not from here."""
    from ..turn.turns import Turn

    return Turn(
        text=wake.text,
        session_id=session_id,
        trigger=TRIGGER,
        via=None,
        system_context=wake.directive or None,
        #: BRIEF 398: the ARRIVAL wake's directive is OURS and an instruction;
        #: a reply that restates it is refused before it is spoken. NOT the
        #: dwell wake's: that one tells the robot what to explain ("your camera
        #: has not learned their face ... say you have done it"), so a reply in
        #: its words is the reply it asks for, and a retry without it would
        #: lose the `enrol_face` it exists to get.
        directives=((wake.directive,)
                    if wake.directive and wake.kind.startswith("arrival:") else ()),
        # The wake's own ledger id, so a turn can be traced back to the row that
        # asked for it and a re-submission of the same row is recognisable.
        client_msg_id=f"presence:{wake.row_id}",
    )


def listener_of(kind: str) -> str | None:
    """BRIEF 474: the ROSTER KEY a speaking wake's line is said to, or None.

    A named arrival (`arrival:<Name>`) is said to `id:<Name>`, an unnamed one
    to its own roster key, and the stranger's name-ask (`unknown:<pid>:dwell`)
    to `anon:<pid>`. Read off the kind through `arrival_subject` and
    `dwell_kind_pid`, the one declaration of each.
    """
    subject = arrival_subject(kind)
    if subject is not None:
        if NAME_RE.fullmatch(subject):
            return f"id:{subject}"
        return subject if subject.startswith(ROSTER_KEY_PREFIXES) else None
    pid = dwell_kind_pid(kind)
    return f"anon:{pid}" if pid is not None else None


def record(
    store: Any,
    wake: Wake,
    *,
    now: float,
    spoke: bool,
    why: str,
    run_id: str | None = None,
    admission: str | None = None,
    reason: str | None = None,
    look: Mapping[str, Any] | None = None,
) -> int | None:
    """The delivery record: one `ledger` row per consumed wake.

    BRIEF 357: `reason` is written only when given -- the arrival consumed
    unspoken because a conversation was already going (`spoke: false,
    reason: "already in conversation"`), so a skip is never read as an
    unknown kind or a refusal. Every other row keeps its pre-357 shape.

    `source` stays `perception` -- the row is about what the robot saw, and it
    reads as one story beside the wake it answers -- and `writer` is
    `brain.mind_loop`, which is who decided. This is the "marked delivered" half
    that the append-only ledger cannot express by editing the wake row.
    """
    row: dict[str, Any] = {
        "event": "wake_delivered",
        "at": iso(now),
        "wake_id": wake.row_id,
        "wake_event": wake.event,
        "kind": wake.kind,
        "spoke": spoke,
        "why": why,
        "run_id": run_id,
        "admission": admission,
    }
    if reason is not None:
        row["reason"] = reason
    #: BRIEF 474: a SUBMITTED wake's addressing look (`rows.ADDRESS_LOOKS`)
    #: and its bearing, as `social.act` carries them for a spoken-up line.
    if look is not None:
        row["look"] = look.get("look")
        #: `bearing_deg` here is `perform.address_listener`'s result key, not a roster row.
        bearing = look.get("bearing_deg")  # row-keys-lint: ignore
        row["look_bearing_deg"] = None if bearing is None else round(float(bearing), 1)
    return append_ledger(store, SOURCE, row, writer=WRITER)


#: BRIEF 392 (2): the two room events that are a SIGHTING of a named person.
#: The arrival wake row is not one of them: it rides beside its own
#: `person.enter`, and counting both would stamp one sighting twice.
SIGHTING_EVENTS = (PERSON_ENTER, PERSON_LEAVE)


def sighted_name(store: Any, payload: Mapping[str, Any]) -> str | None:
    """The person a room event names: its `identity`, else its roster key
    resolved through `mind.people.record_key_for` (the `entities` table, never
    the key's suffix). None for an unnamed key. Raises what the store raises."""
    from mind import people as mind_people

    name = payload.get("identity")
    if not name:
        name = mind_people.record_key_for(store, payload.get("key"))
    return str(name) if name else None


def his_leave(store: Any, wake: Wake) -> bool:
    """BRIEF 489: is this consumed row a `person.leave` that names HIM?

    Him is `mind.people.PRIMARY`, matched case-blind (perception writes the
    gallery label, `Ryan`). A stranger's leave, an unnamed `anon:` leave and
    every other event are not his. Never raises: unknown is not a departure.
    """
    if wake.event != PERSON_LEAVE:
        return False
    return _names_him(store, wake.payload or {}, row_id=wake.row_id)


def _names_him(store: Any, payload: Mapping[str, Any], *, row_id: int) -> bool:
    """Does this room event name `mind.people.PRIMARY`? Never raises."""
    try:
        from mind import people as mind_people

        name = sighted_name(store, payload)
    except Exception:  # noqa: BLE001 - unknown is not him
        log.warning("presence: the person on row %s could not be named",
                    row_id, exc_info=True)
        return False
    return bool(name) and str(name).strip().lower() == mind_people.PRIMARY


#: BRIEF 644: one page of the walk over his `person.leave` / `person.enter`
#: rows. Each page is `source` + `event` (+ an `id` bound) ordered by id, the
#: shape migration 0016's `ledger_source_event_id` serves with no sort.
LEAVE_PAGE = 64


def due_leave(store: Any, *, now: float, after_s: float) -> tuple[Wake, float] | None:
    """**BRIEF 644 (decision 244): HIS LEAVE THAT IS DUE TO TAKE THE MUTE OFF.**

    Read from rows on every call, so a restart neither releases early nor
    loses the release. `(leave, gone_s)` when all four hold, else None:

      * the console mute is ON (`state.mute`; off reads nothing more);
      * his last `person.leave` was stamped at or after the mute was set (the
        walk goes newest-first and stops at the mute's `updated_at`, so a mute
        set after he left finds no leave and waits for the next);
      * that leave is `after_s` old by the row's own store stamp;
      * no `person.enter` or `person.identity_resolved` of his has been
        written since it (a return cancels; his next leave is a new last
        leave, so it starts a fresh wait).

    Never raises: a read that fails is not a departure.
    """
    from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row

    try:
        row = store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
        if not muted_from_row(row):
            return None
        since = epoch(row.get("updated_at")) if isinstance(row, Mapping) else None
        leave = _his_last_leave(store, since=since)
        if leave is None:
            return None
        gone_s = float(now) - float(leave.at)
        if gone_s < float(after_s):
            return None
        if _his_enter_after(store, leave.row_id):
            return None
    except Exception:  # noqa: BLE001 - a read never costs the tick
        log.warning("presence: the leave release could not be read", exc_info=True)
        return None
    return leave, gone_s


def _his_last_leave(store: Any, *, since: float | None) -> Wake | None:
    """His newest `person.leave` stamped at or after `since`, or None. With no
    `since` (a store double without `updated_at`) one page is read."""
    before: int | None = None
    while True:
        where: dict[str, Any] = {"source": SOURCE, "event": PERSON_LEAVE}
        if before is not None:
            where["id"] = {"<": before}
        rows = store.query("ledger", where=where, order="id desc", limit=LEAVE_PAGE)
        for row in rows:
            row_id = int(row["id"])
            ts = epoch(row.get("ts")) or 0.0
            if since is not None and ts < since:
                return None
            payload = row.get("json")
            if isinstance(payload, dict) and _names_him(store, payload, row_id=row_id):
                return Wake(row_id=row_id, event=PERSON_LEAVE, at=ts, payload=dict(payload))
        if len(rows) < LEAVE_PAGE or since is None:
            return None
        before = int(rows[-1]["id"])


#: BRIEF 644, planning's ruling: the room events that say he is BACK. His
#: `person.enter`, and his `person.identity_resolved` (he came back unnamed and
#: was named a moment later). An unnamed arrival never resolved to him is not.
RETURN_EVENTS = (PERSON_ENTER, PERSON_IDENTITY_RESOLVED)


def _his_enter_after(store: Any, after_id: int) -> bool:
    """Has a `RETURN_EVENTS` row naming him been written past ledger id
    `after_id`? One indexed walk per event (`source` + `event` + `id`, by id),
    never an `IN` that the index would have to sort."""
    return any(_his_event_after(store, event, after_id) for event in RETURN_EVENTS)


def _his_event_after(store: Any, event: str, after_id: int) -> bool:
    after = int(after_id)
    while True:
        rows = store.query(
            "ledger",
            where={"source": SOURCE, "event": event, "id": {">": after}},
            order="id", limit=LEAVE_PAGE,
        )
        for row in rows:
            payload = row.get("json")
            if isinstance(payload, dict) and _names_him(store, payload,
                                                        row_id=int(row["id"])):
                return True
        if len(rows) < LEAVE_PAGE:
            return False
        after = int(rows[-1]["id"])


def note_sighting(store: Any, wake: Wake) -> str | None:
    """Stamp `mind.people.<name>.last_seen` from a consumed room event. Never raises.

    BRIEF 392: the record the robot cites when asked "when did you last see
    me" is written HERE, as the enter happens, and not by the nightly pass from
    a column perception overwrites. The name is the row's `identity`, or --
    when a re-key leaves it null (`retired_from`) -- the roster key resolved
    through `people.record_key_for`, which is the `entities` table and never
    the key's own suffix. Returns the record key stamped, or None.
    """
    payload = wake.payload or {}
    if str(payload.get("event") or "") not in SIGHTING_EVENTS:
        return None
    try:
        from mind import people as mind_people

        name = sighted_name(store, payload)
        if not name:
            return None
        at = epoch(payload.get("at")) or float(wake.at or 0.0)
        if not at:
            return None
        record = mind_people.note_seen(store, name, at=at)
        return str(record.get("name") or name) if record else None
    except Exception:  # noqa: BLE001 - a sighting never costs the cursor
        log.warning("presence: the sighting on row %s could not be recorded",
                    wake.row_id, exc_info=True)
        return None


def cursor(store: Any) -> dict[str, Any]:
    return read_state(store, CURSOR_STATE) or {}


def last_id(store: Any) -> int:
    row = cursor(store)
    try:
        return int(row.get("last_id") or 0)
    except (TypeError, ValueError):
        return 0


def save_cursor(store: Any, *, now: float, last: int, enabled: bool, **counts: Any) -> None:
    row = cursor(store)
    row.update({"ts": now, "at": iso(now), "last_id": int(last), "enabled": bool(enabled)})
    for name, value in counts.items():
        row[name] = row.get(name, 0) + value if isinstance(value, int) else value
    write_state(store, CURSOR_STATE, row, writer=WRITER)



# ======================================================================
# task 32 route 2: the wake that has not been answered yet
# ======================================================================
#
# WHAT THIS ROW IS FOR
# --------------------
#
# The dwell wake asks the model to register a face. Route 1 was to make the
# model's own `enrol_face` call reliable by wording, and 8d817be says plainly
# how brittle that got: "the directive now nearly scripts the model ... D could
# not be pushed above ~12% with anything less directive."
#
# Route 2 does not ask harder. After a dwell wake, the next thing the person in
# front of the camera says is put through a **side extraction** with a JSON
# schema -- `{name, refused}` -- and if it yields a name the brain calls
# `enrol_face` itself, provisionally, and tells the main turn it has done so.
# The main turn is never hijacked: no forced tool (this vLLM validates a named
# `tool_choice` and does not enforce it -- measured 2026-09-12), no substituted
# reply.
#
# This row is the "after a dwell wake" half. It says: session S has an
# outstanding wake about pid P, nobody has answered it yet. Without it the
# extraction would have to run on every voice turn the robot ever takes, which
# is both a Tier A call per turn and -- far worse -- a standing invitation to
# enrol whoever happens to be in frame when a name is said out loud.
#
# THE CLEARING CONDITIONS, WHICH ARE THE WHOLE SAFETY ARGUMENT
# ------------------------------------------------------------
#
# A pending wake ends in exactly four ways and no other:
#
#   1. a name was extracted and `enrol_face` accepted it   -> `clear_pending`
#   2. the person refused to give one                      -> `clear_pending`
#   3. it expired (`PENDING_TTL_S`)                        -> `read_pending`
#      stops returning it; the row is rewritten on the next `mark_pending`
#   4. a newer dwell wake for the same session replaced it -> `mark_pending`
#
# **When none of them fire the wake stays pending, deliberately.** An
# extraction that returned `name: null` -- the person said something that was
# not a name -- leaves the wake outstanding, because the robot has asked and
# not yet been answered, and the answer often comes a turn later. The cost is
# one extraction per voice turn from the bound speaker, bounded by the 600 s
# TTL; `extractions` counts them so that cost is visible in the row.


def _pending_row(store: Any) -> dict[str, Any]:
    row = read_state(store, PENDING_STATE) or {}
    sessions = row.get("sessions")
    return dict(sessions) if isinstance(sessions, Mapping) else {}


def _write_pending(store: Any, sessions: Mapping[str, Any], *, now: float) -> None:
    write_state(
        store,
        PENDING_STATE,
        {
            "version": PENDING_VERSION,
            "at": iso(now),
            "sessions": {str(k): dict(v) for k, v in sessions.items()},
            "note": "dwell wakes that have been spoken and not yet answered with "
                    "a name. Written only by the brain; see the ACL note on "
                    "PENDING_STATE.",
        },
        writer=WRITER,
    )


def dwell_pid(text: str) -> str | None:
    """The pid of an unregistered-face dwell wake, read off its own text.

    `None` for every other turn -- an arrival wake, an ordinary utterance, a
    reply that happens to carry a `[LOOK:...]` tag (the action-tag grammar of
    `prompts/AGENTS.md` uses the same brackets, which is exactly why this
    matches the whole sentence and not the tag alone).

    The wake turn does not carry its `kind`, and the two places that would
    need it -- `turn_for`, which the mind loop calls, and a `Turn` a replay
    builds by hand -- must agree, so the text the model was shown is what is
    parsed. `DWELL_RE` is built from the same constant `_unknown_dwell`
    writes, and a test pins the round trip.
    """
    match = DWELL_RE.match((text or "").strip())
    return match.group(1) if match else None


#: The two things an outstanding wake can be waiting for, and the `stage` field
#: that says which. The row was single-stage until 2026-09-12's walk-in, where
#: the second half failed the same way the first had: the robot said "Ryan. Is
#: that right?", Ryan said "Yes.", the model replied "Right then. Ryan." and
#: **made no call**, so a name the person had agreed to expired unconfirmed.
#:
#: `STAGE_NAME` is "I asked who you are and you have not told me yet".
#: `STAGE_CONFIRM` is "I said a name back to you and you have not agreed to it
#: yet"; it carries `name`, the provisional that was written.
#:
#: One row, two stages, and not two rows: what both stages share is the guard
#: (a wake this session asked for, one person in view) and the clearing rules,
#: and a second row would be a second copy of both.
STAGE_NAME = "name"
STAGE_CONFIRM = "confirm"


def mark_pending(store: Any, *, session_id: str, pid: str, now: float,
                 run_id: str | None = None, stage: str = STAGE_NAME,
                 name: str = "") -> None:
    """Record that this session has a dwell wake outstanding about `pid`.

    One entry per session: a second wake supersedes the first, because the
    robot has just asked again and the answer that comes back answers the
    question it just asked.

    `stage` is `STAGE_NAME` (the default, and what a dwell wake writes) or
    `STAGE_CONFIRM`, which `mark_confirming` writes once a provisional exists.
    """
    sessions = _pending_row(store)
    sessions[str(session_id)] = {
        "pid": str(pid),
        "session_id": str(session_id),
        "run_id": run_id,
        "at": iso(now),
        "ts": float(now),
        "expires_at": float(now) + PENDING_TTL_S,
        "extractions": 0,
        "stage": str(stage),
        "name": str(name),
    }
    _write_pending(store, sessions, now=now)


def mark_confirming(store: Any, *, session_id: str, pid: str, name: str,
                    now: float, run_id: str | None = None) -> None:
    """The name is written down provisionally; now the person must agree to it.

    The same row, moved on a stage, with its TTL restarted -- the clock that
    matters is "how long since the robot asked the question that is
    outstanding", and the outstanding question has just changed.
    """
    mark_pending(store, session_id=session_id, pid=pid, now=now, run_id=run_id,
                 stage=STAGE_CONFIRM, name=name)


def read_pending(store: Any, *, session_id: str, now: float) -> dict[str, Any] | None:
    """This session's outstanding wake, or None. An expired one is None.

    `stage` is filled in for a row written before the field existed: those are
    all name wakes, which is what the whole row meant when it had one stage.
    A `STAGE_CONFIRM` row with no `name` is not answerable -- there is nothing
    to confirm -- and is treated as no pending wake at all.
    """
    entry = _pending_row(store).get(str(session_id))
    if not isinstance(entry, Mapping):
        return None
    expires = entry.get("expires_at")
    if not isinstance(expires, (int, float)) or isinstance(expires, bool):
        return None
    if float(expires) <= now:
        return None
    if not str(entry.get("pid") or ""):
        return None
    out = dict(entry)
    stage = str(out.get("stage") or STAGE_NAME)
    out["stage"] = stage if stage in (STAGE_NAME, STAGE_CONFIRM) else STAGE_NAME
    out["name"] = str(out.get("name") or "")
    if out["stage"] == STAGE_CONFIRM and not out["name"]:
        return None
    return out


def note_extraction(store: Any, *, session_id: str, now: float) -> None:
    """Count one extraction against this session's pending wake.

    Observability, not a gate: the design says an unanswered wake stays
    pending, and this is what makes "it has been pending for nine turns"
    something a person can read off the row rather than infer.
    """
    sessions = _pending_row(store)
    entry = sessions.get(str(session_id))
    if not isinstance(entry, Mapping):
        return
    entry = dict(entry)
    try:
        entry["extractions"] = int(entry.get("extractions") or 0) + 1
    except (TypeError, ValueError):
        entry["extractions"] = 1
    entry["last_extraction_at"] = iso(now)
    sessions[str(session_id)] = entry
    _write_pending(store, sessions, now=now)


def clear_pending(store: Any, *, session_id: str, now: float, why: str) -> None:
    """The wake has been answered (a name, or a refusal). Drop it."""
    sessions = _pending_row(store)
    if str(session_id) not in sessions:
        return
    sessions.pop(str(session_id), None)
    _write_pending(store, sessions, now=now)
    log.info("presence: the pending wake for %s cleared -- %s", session_id, why)


__all__ = [
    "ALREADY_IN_CONVERSATION",
    "BATCH",
    "Batch",
    "CURSOR_STATE",
    "DWELL_PREFIX",
    "DWELL_RE",
    "PENDING_STATE",
    "PENDING_TTL_S",
    "PENDING_VERSION",
    "EVENT_TYPES",
    "ARRIVAL_RETURN_FLOOR_S",
    "MAX_AGE_S",
    "SOURCE",
    "TRIGGER",
    "WAKES",
    "WAKE_EVENT",
    "Wake",
    "clear_pending",
    "cursor",
    "due_leave",
    "dwell_pid",
    "his_leave",
    "last_id",
    "listener_of",
    "STAGE_CONFIRM",
    "STAGE_NAME",
    "mark_confirming",
    "mark_pending",
    "newest_id",
    "note_extraction",
    "parse",
    "read_pending",
    "read_undelivered",
    "record",
    "save_cursor",
    "sighted_name",
    "turn_for",
    "vocabulary",
]
