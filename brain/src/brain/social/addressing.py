"""WHEN THE ROBOT IS BEING SPOKEN TO, AND WHEN IT IS MERELY IN THE ROOM.

Design 3.2 (addressing: the robot answers what is addressed to it and overhears
the rest) and brief 228 step 1. **This module decides nothing about WHAT to
say** -- it owns one question, "is this utterance mine to answer", and it
answers it from facts the caller reads, so there is no IO, no clock and no model
call in it. The gate reads the room and the store; this file is arithmetic over
what the gate hands it, which is what makes every transition testable from a
writer-built row rather than from a live engine.

WHAT IT REPLACES, AND WHY A STATE AND NOT A SCORE. The floor gate scored each
utterance alone (`gates.floor_score`): A against theta, plus two bypasses. Two
of its properties are the reason 228 exists.

  * THE SOLO BYPASS CLEARED 488 OF 502 GATED UTTERANCES in the census week
    (results 228's census part, gx10-1), because `n_present <= 1` is the
    ordinary state of this robot's room. A gate whose fast path takes 97.2
    percent of its traffic is not gating; and its input `n_present_from`
    returns **1 when the roster cannot be read at all**, so a dead perception
    file reads as "one person, so solo, so respond" (`gates.py:744-761`).
  * A SCORE HAS NO MEMORY, so "he said the name once and then kept talking"
    was a fresh question on every fragment. The week's one would-be floor drop
    was exactly that: the continuation of an utterance he had addressed by name
    1.8 s earlier (brief 228's 08:45Z amendment, point 5a).

So the question becomes a STATE with transitions, and the two properties above
become one line each: a conversation stays open until something closes it, and
an unreadable roster is a state the row NAMES rather than a 1 nobody can see.

THE FAIL-OPEN IS KEPT AND IS NOW LEGIBLE. `engine.py`'s reason for the bypass
("the floor gate must never mute a one-on-one chat over a dead perception
file") is honoured by `ROSTER_CANNOT_TELL`: when the roster is stale, absent or
undated, this module admits and writes the WORD it saw (`stale`, `no-row`,
`no-ts` -- `turn.gates.RoomAge.why`). What it will not do is infer a room's
population from a missing file. Admitting for a reason a row can carry is a
different act from admitting because a default happened to be 1.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any

from . import rows

__all__ = [
    "Addressing",
    "REPLY_WINDOW_S",
    "ROSTER_CANNOT_TELL",
    "Step",
    "Transition",
    "WITHDRAW_S",
    "closed",
    "dismissal_candidate_in",
    "name_token",
    "step_arrival",
    "step_robot_spoke",
    "step_tick",
    "step_voice",
    "step_wake",
]


#: RYAN-DECISIONS 94, in his words: "a 20 second reply window instead of 12".
#: The window is measured from the END OF THE ROBOT'S SPEECH and not from the
#: turn's terminal state, because the thing he is replying to is the sound in
#: the room (brief 228 step 4 names `speech_outcome` as the mark; step 1 only
#: stamps `spoke_at`, so the window has a base before it has a consumer).
REPLY_WINDOW_S = 20.0

#: RYAN-DECISIONS 94: "yes a hard dismissal should withraw it's bids for 15
#: minutes", AMENDED 2026-10-22 under 98 (his words: "let's make it not 15
#: minutes, let's make it 30 minutes"). Spelled in seconds because
#: `Moment.withdraw` takes `for_s`, and this is the value its FIRST production
#: caller passes (`moment.py:1445` had no caller outside tests, so the
#: `withdrawn` openness -- one of design 3.3's five states -- was unreachable
#: in production until 228 step 1 landed).
#:
#: **TASK 253 DOUBLED WHAT A WRONG ANSWER COSTS, WHICH IS WHY THE CONFIRMATION
#: LANDS IN THE SAME CHANGE.** Thirty minutes of withdrawn bids on a phrase
#: nobody aimed at the robot is the failure RYAN-DECISIONS 98 names, and it is
#: now twice as long as when he first worried about it.
WITHDRAW_S = 1800.0

#: The roster words this module treats as "cannot tell" rather than as a count.
#: `turn.gates.room_age` is the one place the age is computed and its `why` is
#: one of `fresh`, `stale`, `no-row`, `no-ts` (`gates.py:571-581`). Only
#: `fresh` is a statement about now; the other three are a statement about
#: nothing, and the row says which.
ROSTER_CANNOT_TELL = frozenset({"stale", "no-row", "no-ts"})


# --------------------------------------------------------------- the state


@dataclasses.dataclass(frozen=True)
class Addressing:
    """The persisted state, as `state.social.addressing` carries it.

    FROZEN, so a transition RETURNS a new state rather than mutating one in
    place: a caller that writes the row and then discovers the transition
    raised cannot leave the two disagreeing. Every field is a scalar or None --
    nothing here holds an utterance's text, by the privacy rule that a row
    records the LENGTH of what it handled (CLAUDE.md).

    `spoke_at` is when the robot's own speech ENDED, the base of the 20 s reply
    window; None means it has not spoken in this episode, which is why an
    OPENING with no `spoke_at` cannot time out (there is no window to be past).
    """

    state: str = rows.ADDRESSING_CLOSED
    who: str | None = None
    #: When this state was entered, on the GATE'S MONOTONIC CLOCK, or None for
    #: a state nobody has entered yet.
    #:
    #: **None AND NOT 0.0, AND THAT DEFAULT WAS A LIVE FAULT.** It was
    #: `float` with `closed()` defaulting to 0.0, and `gates.py` builds its
    #: boot state with a bare `closed()`. So every un-entered state carried a
    #: stamp of zero, and `/health.social.addressing`'s `open_for_s`, which
    #: is `now - since` on a monotonic clock, published THE BOX'S UPTIME --
    #: measured live by gx10-1 at 56941.433 s on a `closed` state 41 s after
    #: the brain started, tracking `/proc/uptime` to 13 ms.
    #:
    #: The health surface's own comment said "None when there is no stamp --
    #: an absence, not a zero", and it was right and unreachable: a default
    #: one file away supplied the zero its guard tested for. That is
    #: `a-getattr-default-cannot-report-absent`, inside the fix written to
    #: cure a stamp fault -- and WORSE THAN WHAT IT REPLACED, because the raw
    #: monotonic `since` looked like a number to question and 56941.433 looks
    #: like a plausible duration. A cure that makes a wrong answer more
    #: believable is a worse cure than none.
    since: float | None = None
    opened_by: str | None = None
    #: Opener 1's matched TOKEN -- a wake name, or the literal `robot`. On the
    #: row because `robot` is ordinary English in his speech and a name is not:
    #: the census put `\brobot\b` in 48 of 492 of his turns against the name's
    #: 11, so opener 1 is a 5.4x widening and the token is the only way to read
    #: the two apart afterwards (brief 228's 08:45Z amendment, point 5b).
    token: str | None = None
    #: How many utterances have been stored as `overheard` since this episode's
    #: last open. The console badge's number (step 1's surface), and it resets
    #: on an open rather than on a close, so "what did it miss while closed"
    #: survives into the conversation that follows.
    overheard: int = 0
    spoke_at: float | None = None

    def as_row(self) -> dict[str, Any]:
        """The `state` row's payload. Keys are `row_keys`', never typed here."""
        return {
            rows.ADDRESSING_STATE: self.state,
            rows.ADDRESSING_WHO: self.who,
            rows.ADDRESSING_SINCE: self.since,
            rows.ADDRESSING_OPENED_BY: self.opened_by,
            rows.ADDRESSING_TOKEN: self.token,
            rows.ADDRESSING_OVERHEARD: self.overheard,
            rows.ADDRESSING_SPOKE_AT: self.spoke_at,
        }

    @property
    def open(self) -> bool:
        return self.state == rows.ADDRESSING_OPEN

    @property
    def opening(self) -> bool:
        return self.state == rows.ADDRESSING_OPENING

    def window_left(self, now: float) -> float | None:
        """Seconds left in the reply window, or None when there is no window.

        None is NOT 0.0 and the difference is the whole point: 0.0 means the
        window ran out (close by `silence`), None means the robot has not
        spoken, so nothing is being waited for.
        """
        if not self.opening or self.spoke_at is None:
            return None
        return max(0.0, self.spoke_at + REPLY_WINDOW_S - now)


def closed(now: float | None = None) -> Addressing:
    """CLOSED, with nobody. **What a restart restores, always.**

    Brief 228 step 1: "restored at boot as CLOSED (a restart never resumes a
    conversation)". A persisted OPEN would otherwise outlive the process that
    earned it and answer the first thing said in an empty room hours later --
    the stale-status family (a state row answers "what is it now" and a
    restarted brain's "now" contains no conversation).
    """
    return Addressing(state=rows.ADDRESSING_CLOSED, since=now)


@dataclasses.dataclass(frozen=True)
class Transition:
    """One state change, as the `social.addressing` ledger row carries it."""

    frm: str
    to: str
    reason: str
    who: str | None = None
    token: str | None = None
    #: THE UTTERANCE'S LENGTH AND NEVER ITS TEXT. His words live in the brain's
    #: own store on the turn, and a service row records what it handled, not
    #: what was said (CLAUDE.md's privacy rule; the `tts_trace` and clip-ledger
    #: precedent). 0 for a transition no utterance caused.
    chars: int = 0
    #: The roster's own word when it was consulted, so an admission that
    #: happened because nothing could be read is told from one the state
    #: decided. None when the roster was not consulted on this transition.
    roster: str | None = None
    overheard: int = 0

    def as_row(self) -> dict[str, Any]:
        return {
            rows.ADDRESSING_FROM: self.frm,
            rows.ADDRESSING_TO: self.to,
            rows.ADDRESSING_REASON: self.reason,
            rows.ADDRESSING_WHO: self.who,
            rows.ADDRESSING_TOKEN: self.token,
            rows.ADDRESSING_CHARS: self.chars,
            rows.ADDRESSING_ROSTER: self.roster,
            rows.ADDRESSING_OVERHEARD: self.overheard,
        }


@dataclasses.dataclass(frozen=True)
class Step:
    """What one input did: the new state, the row to write, and the verdict.

    `transition` is None when the input changed nothing, which is NOT the same
    as a transition to the same state: a second utterance inside one open
    conversation writes no row, and a close followed by an open writes two.
    """

    state: Addressing
    transition: Transition | None = None
    admit: bool = True
    why: str = ""
    #: Whether the caller stores the utterance as `turns.source='overheard'`.
    #: NEW BEHAVIOUR, not a re-pointing: the writer exists (`engine.py:1480`)
    #: with one caller on the body's websocket and no production emitter, and a
    #: gate DROP has always written a `turn_dropped` ledger row and NO `turns`
    #: row at all (brief 228's 08:45Z correction, point 1). So the overheard
    #: half of this landing is a row the robot has never written in anger.
    overhear: bool = False


# ------------------------------------------------------------- the readings


def name_token(text: str, names: Sequence[str]) -> str | None:
    """The wake token this utterance carries, or None. Opener 1's reading.

    THE PATTERN IS THE GATE'S OWN, IMPORTED AND NOT RE-TYPED.
    `turn.gates.name_pattern` is the one word-boundary alternation in the brain
    ("'preachy' and 'reachyness' must NOT hit"), and a second regex here would
    be two spellings of one rule -- the fault this repo has recorded in both
    directions (a key, a phrase list, a `tz`). The import is function-local
    because `social` reaches `turn` that way already (`moment.py:1506`), which
    keeps this module importable by `turn.gates` with no cycle.

    Returns the MATCHED TEXT, lowercased, because the row carries the token and
    not a boolean: see `Addressing.token` for why `robot` must be legible
    against a name.
    """
    from ..turn.gates import name_pattern

    pattern = name_pattern(names)
    if pattern is None:
        return None
    found = pattern.search(text or "")
    return found.group(0).strip().lower() if found else None


def dismissal_candidate_in(text: str) -> int | None:
    """Which candidate phrase this utterance carries, as its INDEX, or None.

    `mind.route.DISMISSAL_CANDIDATE_RE` IS THE LIST, imported here as
    `decide._told_silent_re` imports its sibling, and a second importer is not
    a second spelling -- a copy would be. Both regexes are built from
    `TOLD_SILENT_PHRASES`, so the seven have one declaration; this one adds
    "I'm busy" (RYAN-DECISIONS 98) and `TOLD_SILENT_RE` does not.

    **A HIT IS A CANDIDATE AND BUYS NOTHING.** Before 253 this function was
    `dismissal_in` and returned a bool that closed the state and withdrew the
    person's bids on the spot. Ryan's words under 98: "I'm worried these words
    / phrases will get caught out of turn. Can we use the decision engine to
    decide if the given sentance is telling the robot to silence?" So the
    caller asks `questions.DISMISSAL` and only a confirmed answer acts.

    The INDEX rather than the phrase is returned because the row carries it:
    counting false friends by index is step 5's read, and an index cannot
    carry a fragment of what he said the way the matched text would.

    **ONLY ONE OF THE FIVE PHRASES BRIEF 228'S PROSE NAMED WAS AMONG THE
    SEVEN** ('not now'); 'quiet', 'stop' and 'later' still match nothing, and
    "I'm busy" matches here and only here, driven against the real regex
    rather than read off the brief (brief 228's 12:07Z amendment (a)).
    """
    from mind.route import DISMISSAL_CANDIDATE_PHRASES, DISMISSAL_CANDIDATE_RE

    found = DISMISSAL_CANDIDATE_RE.search(text or "")
    if found is None:
        return None
    #: The matched text against the list's own spellings, lowercased, so an
    #: index is a fact about the LIST and not about the regex's group order.
    hit = found.group(0).strip().lower()
    for i, phrase in enumerate(DISMISSAL_CANDIDATE_PHRASES):
        if _phrase_matches(phrase, hit):
            return i
    return None


def _phrase_matches(phrase: str, hit: str) -> bool:
    """Does this list entry produce this matched text? One entry, one regex."""
    import re

    return re.fullmatch(phrase, hit, re.IGNORECASE) is not None


def _chars(text: str | None) -> int:
    return len(text or "")


def _roster_word(roster: str | None) -> str | None:
    """The freshness word, normalised; None when the caller read no roster."""
    word = (roster or "").strip().lower()
    return word or None


# ---------------------------------------------------------- the transitions


def step_voice(
    state: Addressing,
    *,
    text: str,
    speaker: str | None,
    names: Sequence[str],
    now: float,
    roster: str | None = None,
    in_flight: bool = False,
    dismissal_confirmed: bool = False,
) -> Step:
    """A `voice` turn arrives. The one question this module exists to answer.

    THE ORDER IS THE TABLE, and each clause is here because something would
    otherwise be wrong:

    1. `in_flight` -- a fragment of an utterance already being answered is
       never re-asked. The floor gate tested `turn.supersedes_run_id`, which
       `_merge_locked` sets AFTER the gate runs, so its continuation clause
       fired 0 times against 80 merges and the week's single would-be drop was
       a merge the gate could not see (brief 228's point 5a). The caller passes
       the brain-side fact, so this clause cannot have that hole.
    2. the name (opener 1) -- an absolute open, from any state, carrying its
       token.
    3. a CONFIRMED dismissal (253) -- read before the state's own answer, so
       a confirmed "not now" closes
       an OPEN conversation instead of being answered inside it.
    4. the state -- OPEN and OPENING admit; OPENING also promotes to OPEN,
       because a reply inside the window IS the conversation starting.
    5. the roster's word -- the fail-open, admitted and named.
    6. CLOSED with nothing above it -- overheard, and not answered.
    """
    word = _roster_word(roster)
    chars = _chars(text)
    who = (speaker or "").strip() or None

    if in_flight:
        return dataclasses.replace(
            Step(state=state), admit=True, why=rows.ADDRESSING_WHY_IN_FLIGHT
        )

    token = name_token(text, names)
    if token is not None:
        return _open(
            state,
            who=who or state.who,
            now=now,
            reason=rows.ADDRESSING_BY_NAME,
            token=token,
            chars=chars,
            roster=word,
        )

    #: TASK 253: BOTH halves are required, and the second one is not this
    #: module's to decide. A candidate phrase alone no longer closes the state
    #: or withdraws anything; the caller puts the sentence to
    #: `questions.DISMISSAL` and passes back whether the engine confirmed it at
    #: the floor. `dismissal_confirmed` is DATA here -- the machine stays pure
    #: and the vocabulary (`dismissal` / `not_dismissal` / `unclear`) stays in
    #: `decision.questions`, consumed by `consume(allowed=...)` one caller up.
    #:
    #: A confirmed answer with no candidate cannot act either: the question is
    #: only ever asked on a candidate, so the pair is the invariant, and
    #: requiring both here means a future caller that asks on every turn
    #: cannot silently widen what silences the robot.
    if dismissal_confirmed and dismissal_candidate_in(text) is not None:
        return _close(
            state,
            now=now,
            reason=rows.ADDRESSING_BY_DISMISSAL,
            chars=chars,
            roster=word,
            who=who or state.who,
            admit=True,
        )

    if state.open:
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_OPEN)

    if state.opening:
        left = state.window_left(now)
        if left is None or left > 0.0:
            return _open(
                state,
                who=who or state.who,
                now=now,
                reason=rows.ADDRESSING_BY_REPLY,
                token=None,
                chars=chars,
                roster=word,
            )
        #: PAST THE WINDOW. The close is written with `silence` -- the robot
        #: spoke, nobody replied in time -- and THEN this utterance is judged
        #: against CLOSED, which is why the two are separate steps and the
        #: caller writes both rows.
        shut = _close(
            state, now=now, reason=rows.ADDRESSING_BY_SILENCE, chars=0, roster=word
        )
        after = step_voice(
            shut.state,
            text=text,
            speaker=speaker,
            names=names,
            now=now,
            roster=roster,
            in_flight=False,
        )
        return dataclasses.replace(after, transition=shut.transition or after.transition)

    if word in ROSTER_CANNOT_TELL:
        #: THE OLD BYPASS'S INTENT, KEPT, WITH ITS CAUSE ON THE ROW. No
        #: transition: a blind reading is not evidence a conversation started,
        #: so admitting one utterance must not open a conversation that then
        #: admits everything after it.
        return Step(
            state=state,
            admit=True,
            why=f"{rows.ADDRESSING_WHY_CANNOT_TELL}:{word}",
        )

    return Step(
        state=dataclasses.replace(state, overheard=state.overheard + 1),
        transition=None,
        admit=False,
        why=rows.ADDRESSING_WHY_OVERHEARD,
        overhear=True,
    )


def step_arrival(state: Addressing, *, who: str | None, now: float) -> Step:
    """Opener 2: somebody arrived and the robot greets them -- OPENING.

    THE PERSON COMES FROM THE WAKE, NEVER FROM THE TURN ROW. The arrival
    greeting reaches the engine as `presence.turn_for` (`presence.py:859-872`)
    with `via=None`, so `turns.source` is NULL for it -- one of the three robot
    paths that read identically to "a person on an unrecognised channel"
    (brief 163). A state machine that took its `who` from that turn would open
    with nobody; perception's `arrival:<name>` wake is what carries the person.
    """
    return _opening(
        state, who=who, now=now, reason=rows.ADDRESSING_BY_ARRIVAL
    )


def step_wake(
    state: Addressing, *, who: str | None, now: float, speaks_first: bool = False
) -> Step:
    """Opener 3: a touch or a console action.

    `speaks_first` is the brief's own fork: "OPEN with the person present, or
    OPENING if the robot speaks first". A touch is somebody addressing the
    robot with their hand, which is an open; a console action that makes the
    robot talk is the robot going first, which is a reply window.
    """
    if speaks_first:
        return _opening(state, who=who, now=now, reason=rows.ADDRESSING_BY_WAKE)
    return _open(
        state, who=who, now=now, reason=rows.ADDRESSING_BY_WAKE, token=None, chars=0
    )


def step_robot_spoke(state: Addressing, *, who: str | None, now: float) -> Step:
    """The robot finished saying something unprompted -- the window's base.

    From CLOSED this is an OPENING (a remark or a question is the robot opening
    a conversation, brief 228 step 4's second site). Inside an OPEN
    conversation it changes no state and only re-stamps the base, because "a
    robot-initiated utterance while already OPEN changes nothing" (the brief's
    own line).
    """
    if state.open:
        return Step(
            state=dataclasses.replace(state, spoke_at=now),
            admit=True,
            why=rows.ADDRESSING_WHY_OPEN,
        )
    return _opening(
        state, who=who, now=now, reason=rows.ADDRESSING_BY_REMARK, spoke_at=now
    )


def step_tick(
    state: Addressing,
    *,
    now: float,
    best_f: float | None = None,
    follow_f: float | None = None,
    present: bool = True,
    muted: bool = False,
) -> Step:
    """The closes nothing says out loud: decay, departure, mute, silence.

    ONE CLOSE PER TICK AND THE ORDER IS THE PRECEDENCE: the mute is Ryan's
    hand and outranks everything; a departure is a fact about the room; the
    silence window is about the robot's own speech; the decay is the engaged
    band ending. A tick on a CLOSED state is a no-op with no row, which is
    what makes this safe to call every tick.

    `best_f` is the moment's own figure (`Moment.gaze_decision`'s `best_f`, on
    the row since 242) and `follow_f` is its band edge, PASSED IN rather than
    imported, so this module holds no fourth spelling of rules 5's ladder.
    `best_f is None` closes nothing: an absent reading is not a low one.
    """
    if state.state == rows.ADDRESSING_CLOSED:
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_CLOSED)

    if muted:
        return _close(state, now=now, reason=rows.ADDRESSING_BY_MUTE)
    if not present:
        return _close(state, now=now, reason=rows.ADDRESSING_BY_DEPARTURE)

    left = state.window_left(now)
    if left is not None and left <= 0.0:
        return _close(state, now=now, reason=rows.ADDRESSING_BY_SILENCE)

    if (
        state.open
        and best_f is not None
        and follow_f is not None
        and best_f < follow_f
    ):
        return _close(state, now=now, reason=rows.ADDRESSING_BY_DECAY)

    return Step(state=state, admit=True, why=state.state)


# -------------------------------------------------------------- the writers


def _open(
    state: Addressing,
    *,
    who: str | None,
    now: float,
    reason: str,
    token: str | None,
    chars: int,
    roster: str | None = None,
) -> Step:
    opened = Addressing(
        state=rows.ADDRESSING_OPEN,
        who=who,
        since=now,
        opened_by=reason,
        token=token,
        overheard=0,
        spoke_at=None,
    )
    #: THE OVERHEARD COUNT GOES ON THE TRANSITION THAT CLEARS IT, or the number
    #: "how many did it miss before this opened" exists nowhere: the state's
    #: own field is already 0 by the time anybody reads the row.
    return Step(
        state=opened,
        transition=Transition(
            frm=state.state,
            to=rows.ADDRESSING_OPEN,
            reason=reason,
            who=who,
            token=token,
            chars=chars,
            roster=roster,
            overheard=state.overheard,
        ),
        admit=True,
        why=reason,
    )


def _opening(
    state: Addressing,
    *,
    who: str | None,
    now: float,
    reason: str,
    spoke_at: float | None = None,
) -> Step:
    opening = Addressing(
        state=rows.ADDRESSING_OPENING,
        who=who,
        since=now,
        opened_by=reason,
        token=None,
        overheard=0,
        spoke_at=spoke_at,
    )
    return Step(
        state=opening,
        transition=Transition(
            frm=state.state,
            to=rows.ADDRESSING_OPENING,
            reason=reason,
            who=who,
            overheard=state.overheard,
        ),
        admit=True,
        why=reason,
    )


def _close(
    state: Addressing,
    *,
    now: float,
    reason: str,
    chars: int = 0,
    roster: str | None = None,
    who: str | None = None,
    admit: bool = True,
) -> Step:
    """A close KEEPS the overheard count on the row and resets it on the state.

    `admit` is True for a dismissal (the utterance that dismissed the robot is
    his turn and belongs in his transcript; what it buys is the withdrawal, not
    a deletion) and irrelevant to the clock-driven closes, which judge no
    utterance.
    """
    shut = closed(now)
    return Step(
        state=shut,
        transition=Transition(
            frm=state.state,
            to=rows.ADDRESSING_CLOSED,
            reason=reason,
            who=who if who is not None else state.who,
            chars=chars,
            roster=roster,
            overheard=state.overheard,
        ),
        admit=admit,
        why=reason,
    )


def from_row(row: Mapping[str, Any] | None, *, now: float = 0.0) -> Addressing:
    """Read a persisted row back. **A restart always lands on CLOSED.**

    This exists for the console and for a test to read what was written, NOT
    for the boot path: `closed()` is what boot uses, and a row that says OPEN
    is read back as its own state only by a reader that asks for it. Kept
    separate so "restore" cannot accidentally become "resume" (step 1's rule),
    and total over a malformed row, which reads as CLOSED rather than raising
    inside a gate.

    **228 STEP 1b: THE PERSISTED CLOCK STAMPS ARE DISCARDED, AND THAT IS NOT
    A LOSS.** `since` and `spoke_at` are CLOCK_MONOTONIC, the row survives a
    reboot, and the row carries no boot id -- so a stamp read back after a
    restart belongs to a clock that no longer exists. `since` would decode
    through the console's non-negative age helper as a plausible age rather
    than an error; `spoke_at` is worse, because `window_left` subtracts it
    from a live `now` and `max(0.0, ...)` turns the nonsense into an exact
    0.0, which this layer spells "the reply window ran out".

    gx10-1 found the `since` half and sent it; the `spoke_at` half is its
    complement and is named here because a fix that guards one stamp and
    leaves its twin is results 253 section 7.8's fourth shape -- a correct
    narrowing whose complement went unwritten. Both are taken from `now`.

    This costs nothing today: the function has NO caller in any src dir, and
    its own first line says why. The guard is here for the day it gets one.
    """
    if not isinstance(row, Mapping):
        return closed(now)
    state = str(row.get(rows.ADDRESSING_STATE) or rows.ADDRESSING_CLOSED)
    if state not in rows.ADDRESSING_STATES:
        return closed(now)
    who = row.get(rows.ADDRESSING_WHO)
    token = row.get(rows.ADDRESSING_TOKEN)
    opened_by = row.get(rows.ADDRESSING_OPENED_BY)
    #: The twin of `since`, and it reaches arithmetic that `since` does not:
    #: `window_left` subtracts it from a live `now`. A restored OPENING keeps
    #: its state and loses its window, which is the direction that leaves the
    #: robot answering.
    spoke = None
    #: NOT `row.get(ADDRESSING_SINCE)` and NOT `now`: see the docstring. A
    #: monotonic stamp from a previous boot is not an older reading of this
    #: clock, it is a reading of a different one -- and `now` would be a
    #: fresh stamp claiming this state was entered at the moment it was read
    #: back, which is a different false answer. A restored state has NO
    #: stamp, which is what `since: float | None` now lets it say.
    since = None
    try:
        overheard = int(row.get(rows.ADDRESSING_OVERHEARD) or 0)
    except (TypeError, ValueError):
        overheard = 0
    try:
        spoke_at = None if spoke is None else float(spoke)
    except (TypeError, ValueError):
        spoke_at = None
    return Addressing(
        state=state,
        who=str(who) if isinstance(who, str) and who else None,
        since=since,
        opened_by=str(opened_by) if isinstance(opened_by, str) and opened_by else None,
        token=str(token) if isinstance(token, str) and token else None,
        overheard=overheard,
        spoke_at=spoke_at,
    )
