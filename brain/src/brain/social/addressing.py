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
import math
import re
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from ..speaking_state import CEILING_S as _SPEAKING_CEILING_S
from . import doubt as _doubt
from . import rows

__all__ = [
    "ABSENCE_HYSTERESIS_S",
    "Addressing",
    "AMBIENT_GAP_MIN_S",
    "DECISION_103_WINDOW_S",
    "REPLY_FLOOR_S",
    "REPLY_GAP_MAX_S",
    "REPLY_WINDOW_S",
    "ROSTER_CANNOT_TELL",
    "SPEAKER_REPORT_BOUND_S",
    "SPEAKING_HOLD_S",
    "PRESENCE_GREET_GRACE_S",
    "Step",
    "Transition",
    "WITHDRAW_S",
    "arrival_in_conversation",
    "closed",
    "dismissal_candidate_in",
    "step_aborted_over_talk",
    "step_dismissed",
    "step_not_for_me",
    "MUTE_REQUEST_PHRASES",
    "MUTE_REQUEST_ACK_LINE",
    "mute_request_in",
    "MUTE_TAKE_BACK_PHRASES",
    "mute_take_back_in",
    "CALL_ALONE",
    "CALL_CLOSING",
    "CALL_CLOSING_MAX_WORDS",
    "CALL_OPENERS",
    "CALL_OPENING",
    "Call",
    "name_call",
    "name_token",
    "not_a_reply_line",
    "other_call",
    "step_arrival",
    "ended_without_reply",
    "step_robot_spoke",
    "step_speaker_drained",
    "step_speech_ended",
    "step_speech_started",
    "step_tick",
    "step_voice",
    "step_wake",
]


#: **RYAN-DECISIONS 103, 2026-10-23, in his words: "I think this is too
#: agressive let's up this to 30 seconds after the robot has last finished
#: speaking (important that it's after the robot finishes speaking, not when
#: it starts speaking), and gaze dropping should only matter after this
#: duration".** Supersedes 94 ("a 20 second reply window instead of 12"),
#: which is kept here because the figure's history is the reason the base
#: matters: three of his turns went overheard on 2026-10-23 (brief 259), two
#: from a detection-gap `departure` and the window measured from the wrong
#: end of the robot's own sentence.
#:
#: The window is measured from the END OF THE ROBOT'S SPEECH and not from the
#: turn's terminal state, because the thing he is replying to is the sound in
#: the room. **THAT SENTENCE WAS TRUE OF THE INTENT AND FALSE OF THE CODE
#: UNTIL 260**: the only stamp was taken BEFORE `perform` (`moment.py`, whose
#: own docstring said "about to speak"), so a 15.3 s utterance left 4.68 s of
#: the 20 s window by the time the robot fell quiet and a 41.8 s one expired
#: the window 21.8 s before the sentence ended (gx10-1's measurement, results
#: 259). The start-of-speech stamp survives as a PROVISIONAL base -- a turn
#: arriving mid-sentence must not be judged against nothing -- and the end of
#: speech re-stamps it.
#:
#: **296 STEP 2: 30.0 IS NOW THE FLOOR'S FLOOR AND NOT THE WINDOW.** His
#: words are kept as `DECISION_103_WINDOW_S` below and the window is the
#: GREATER of his figure and a floor taken from his own measured reply gaps,
#: because 103's 30 s was itself set by feel (94's 20 s, "upped") and the
#: rule is that a decision floor comes from the question's measured
#: distribution.
DECISION_103_WINDOW_S = 30.0

#: **THE DISTRIBUTION, FROM RESULTS 296 SECTION 3 (gx10-1's read; the census
#: query lives in that section and is not re-typed here).** Every turn of his
#: on his own channels in the day, paired with the most recent `body.speaker`
#: drained row at or before it, splits into two populations with NOTHING
#: between them:
#:
#:   * his REPLIES, n=10, gaps **4.383 s to 29.669 s** (4.383, 5.087, 5.247,
#:     5.542, 6.662, 8.852, 10.525, 14.298, 17.215, 29.669);
#:   * his other turns, n=47, every one **>= 300 s** from any drained frame
#:     -- room speech, not replies.
#:
#: The band 30-300 s holds **0 of 57**. That matters twice: it is why the
#: selection `gap_s < 30` did not censor the reply population (there was
#: nothing between 30 s and 300 s for it to cut off), and it is the room
#: this floor is placed in.
REPLY_GAP_MAX_S = 29.669
AMBIENT_GAP_MIN_S = 300.0

#: **THE FLOOR, AND WHICH FIGURE WAS TAKEN.** Not the measured maximum:
#: with n=10 the distribution-free chance that his NEXT reply is slower than
#: all ten observed is 1/(n+1) = 9.1 percent, so a window at 29.669 s would
#: refuse about one reply in eleven by construction -- and 29.669 s is under
#: the 30.0 s already running, which would make this landing's length change
#: INERT, a floor that announces itself by doing nothing.
#:
#: So the figure is taken from the EMPTY BAND the two populations leave: the
#: geometric mean of its measured edges, `sqrt(29.669 * 300.0)` =
#: **94.344 s**. A scale-free placement -- the same ratio (3.18x) from the
#: slowest reply he made as from the nearest turn that was not one -- and it
#: reclassifies **nothing measured**: all 10 replies stay inside, all 47
#: other turns stay outside, which is the pin in
#: `tests/rules/test_296_unanswered_window.py`.
#:
#: It is a FLOOR and not a claim about his patience: it bounds a small
#: sample's tail with the only room the measurement offers. The cost is
#: bounded by the same two populations -- within 94.344 s of the robot's last
#: audible frame the day held no turn of his that was not a reply.
REPLY_FLOOR_S = round(math.sqrt(REPLY_GAP_MAX_S * AMBIENT_GAP_MIN_S), 3)

#: His word is a lower bound on the window and the measurement may only
#: raise it. Spelled as a `max` so a later reading landing under 30 s cannot
#: quietly shorten what he ruled.
REPLY_WINDOW_S = max(DECISION_103_WINDOW_S, REPLY_FLOOR_S)

#: **296: THE DEPARTURE CLOCK KEEPS 260'S FIGURE, WHICH WAS `REPLY_WINDOW_S`
#: BY REUSE AND IS NOW ITS OWN NAME.** 260 sized the absence hysteresis
#: against the detection gaps it was built for -- nine leaves and twelve
#: re-key enters for one track in fifteen minutes, re-keying 13.5 s later
#: (results 259 section 3.2) -- and spelled it as the reply window because
#: the two figures happened to be equal. Sizing the reply window from his
#: reply gaps is not a reading about perception's re-keys, so the two part
#: company here rather than one landing silently tripling the other.
ABSENCE_HYSTERESIS_S = 30.0

#: **296: HOW LONG "THE ROBOT IS SPEAKING" IS BELIEVED WITHOUT ITS FALLING
#: EDGE.** The rising edge suspends the reply window (the window is measured
#: from the END of the robot's speech, so it cannot be running during it),
#: and a suspension nothing can clear would be a conversation that never
#: closes again -- the exact shape of the 2 h 45 m hard mute brief 228 step
#: 1b found, inverted. `speaking_state`'s own docstring names the case: "a
#: gateway killed mid-reply never writes its falling edge".
#:
#: **IT IS `speaking_state.CEILING_S`, IMPORTED AND NOT RE-SPELLED.** That
#: module publishes the same predicate to perception with
#: `deadline_wall = now + CEILING_S`, past which the row reads NOT BUSY. The
#: brain's two readers of one predicate stop believing it at the same
#: instant, which is what "a set two modules agree on has ONE owner both
#: import" means here; a second figure chosen in this file would be a second
#: answer to "is the robot still talking".
#:
#: It clears the longest reply measured by a wide margin: results 296
#: section 3.1's four long replies ran 23.872 s to 54.528 s of audio.
SPEAKING_HOLD_S = _SPEAKING_CEILING_S

#: **260 AMENDMENT (2026-10-24): HOW LATE A `speaker_report` MAY STILL MOVE
#: THE BASE.** Past this many seconds after the gateway's drain the report is
#: recorded and the provisional base STANDS.
#:
#: THE MEASURED LAG IS 1.5 TO 2.0 s -- the body reports once the device has
#: drained and the gateway writes when it stops sending (`turn/played.py`'s
#: own measurement, and results 267's 1.929 s between the two instants on the
#: sentence before Ryan's complaint). This is 5.0 s because a bound has three
#: jobs here and the measurement only sets the first:
#:
#:   1. It must clear the measured lag with room for a loaded Pi or a
#:      reconnecting socket (contract 2.4's 250 ms to 5 s backoff), so a
#:      healthy report is never refused. 2.5x the measured maximum.
#:   2. It must be SMALL AGAINST `REPLY_WINDOW_S`, because every second of
#:      slack here is a second a late report could add to the window. 5.0 is
#:      a sixth of 30.0, so the worst admitted re-stamp lengthens the window
#:      by a sixth and cannot turn a closed conversation into an open one by
#:      much more than the tick cadence already does (results 266 measured
#:      closes at 30.012 to 41.691 s against the 30.000 s bound). **296
#:      WIDENED THE WINDOW AND THEREFORE ONLY STRENGTHENS THIS CLAUSE** --
#:      5.0 is a nineteenth of 94.344 -- so the bound is left where its own
#:      measurement put it rather than scaled by a figure about his replies,
#:      which is not a reading about the Pi's lag.
#:   3. It must be short against the gap between the robot's drain and his
#:      answer, so that a base being re-stamped is never in doubt by the time
#:      a turn is judged against it. The one such gap results 267 measured is
#:      30.754 s, which is the whole finding behind this amendment; 5.0 s is
#:      a sixth of it. That is ONE gap and not a distribution, and it is
#:      cited as an order of magnitude rather than as a bound.
#:
#: **IT IS NOT A TIMER AND NOTHING WAITS ON IT.** There is no scheduled
#: fallback to the gateway base, because the gateway base is what is already
#: standing: the fallback is the ABSENCE of a re-stamp, which costs no clock
#: and cannot fire late. A report that never comes is a turn on the gateway
#: base, and the `body.speaker` row that would have said so is absent too.
SPEAKER_REPORT_BOUND_S = 5.0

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
#: BRIEF 484 (12): now the HALF-LIFE of the withdrawal's pressure
#: (`moment.WITHDRAW_W`), never a deadline: alone it lasts these 30 minutes,
#: and his next turn to the robot brings it back sooner.
WITHDRAW_S = 1800.0

#: The roster words this module treats as "cannot tell" rather than as a count.
#: `turn.gates.room_age` is the one place the age is computed and its `why` is
#: one of `fresh`, `stale`, `no-row`, `no-ts` (`gates.py:571-581`). Only
#: `fresh` is a statement about now; the other three are a statement about
#: nothing, and the row says which.
ROSTER_CANNOT_TELL = frozenset({"stale", "no-row", "no-ts"})

#: **BRIEF 357: HOW LONG AFTER AN ADMITTED VOICE TURN AN ARRIVAL IS NOT
#: GREETED.** `BRAIN_PRESENCE_GREET_GRACE_S`, read by `GateConfig`. 30 s is
#: the reply window's own figure (decision 103's, `DECISION_103_WINDOW_S`):
#: a man who spoke inside it is in a conversation whether or not the state
#: machine opened one (the roster's "cannot tell" admits without opening).
#: BRIEF 487: NOT A REFUSAL (486 wrote KEPT; it guards no engine, boot or
#: measurement): it defines a conversation going on (the reply window), so a
#: greeting inside it is not owed, and refuses no greeting that is.
PRESENCE_GREET_GRACE_S = 30.0


# --------------------------------------------------------------- the state


@dataclasses.dataclass(frozen=True)
class Addressing:
    """The persisted state, as `state.social.addressing` carries it.

    FROZEN, so a transition RETURNS a new state rather than mutating one in
    place: a caller that writes the row and then discovers the transition
    raised cannot leave the two disagreeing. Every field is a scalar or None --
    nothing here holds an utterance's text, by the privacy rule that a row
    records the LENGTH of what it handled (CLAUDE.md).

    `spoke_at` is when the robot's own speech ENDED -- the base of the
    `REPLY_WINDOW_S` reply window (103's 30 s until 296, a floor from his
    measured reply gaps since; the figure is not restated here). **TRUE OF
    THE CODE SINCE 260 AND NOT BEFORE IT**: `step_robot_spoke` stamps the
    occasion, before `perform` speaks, and `step_speech_ended` re-stamps it
    at the falling edge of the speaking predicate. None means the robot has
    not spoken in this episode, which is why an OPENING with no `spoke_at`
    cannot time out (there is no window to be past).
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
    #: **260: WHEN THE ROOM FIRST READ EMPTY, NOT WHETHER IT DID.** A single
    #: absent tick used to close a live conversation: `_tick_addressing`
    #: passes `present=bool(present)` with no hysteresis, and on 2026-10-23
    #: two of Ryan's three overheard turns followed a `departure` taken 7 ms
    #: after a `person.leave` for a track that re-keyed 13.5 s later -- nine
    #: leaves and twelve re-key enters for one track in fifteen minutes
    #: (results 259 §3.2). He never left. None means the room is present as
    #: far as this state knows; a float is the first absent tick's stamp and
    #: a present tick clears it.
    absent_since: float | None = None
    #: **260 AMENDMENT (2026-10-24): THE RUN WHOSE AUDIO `spoke_at` IS THE
    #: END OF**, so the Pi's `speaker_report` can be matched to the base it
    #: is allowed to move. None when no run has been named yet -- which is
    #: every `step_robot_spoke` stamp, since the occasion precedes the run's
    #: audio -- or when there is no base.
    spoke_run: str | None = None
    #: Which instant `spoke_at` is: `gateway` (this process stopped sending)
    #: or `speaker` (the Pi said the device drained). **None IF AND ONLY IF
    #: `spoke_at` IS None**, which is what stops "a base of no kind" from
    #: being a state this machine can reach.
    spoke_base: str | None = None
    #: **296: WHEN THE ROBOT'S CURRENT AUDIO STARTED, or None when it is not
    #: speaking.** The rising edge of the one speaking predicate
    #: (`speaking_state.SpeakingWriter.note`), the twin of the falling edge
    #: `step_speech_ended` already took.
    #:
    #: **IT IS NOT A SECOND BASE AND IT NEVER BECOMES ONE.** `spoke_at` is
    #: the END of speech and stays the only base; this field answers one
    #: question, "has the window started yet", and the answer is no while
    #: the robot is still talking. Without it the window ran from the end of
    #: the PREVIOUS reply straight through the current one: the measured
    #: close fired **11.189 s before the robot's own last audible frame**
    #: and his answer 6.662 s after that frame was gated `overheard`
    #: (results 296 sections 0 and 2.1, 4 of 4 `unanswered` closes).
    speaking_since: float | None = None
    #: **BRIEF 843: WHO RENEWS THIS OPEN CONVERSATION NEXT -- HIS SIDE.**
    #: One of `rows.ADDRESSING_RENEWALS`, None outside OPEN; its vocabulary
    #: and the three words' meanings are `rows.ADDRESSING_RENEWAL_HIS`'s.
    #:
    #: **THE MEASURED FAULT.** 12-06 02:36Z to 03:36Z, he was talking to
    #: somebody else in a game's voice chat and 375 of 387 voice turns were
    #: admitted `open`: OPEN admitted every line, and every line of the
    #: robot's -- the canned lost line among them, 244 times, and replies
    #: the room's next line talked over -- re-stamped the window the next
    #: room line fell into. Now a reply that ran to its end keeps the window
    #: open for ONE answer of his; a line that was not a reply, or was cut
    #: off, keeps none; and beyond that one answer only a line of his with
    #: its own evidence is admitted.
    #:
    #: None in an OPEN state (built directly, or read back by `from_row`) is
    #: read as `his`: the pre-843 behaviour, so an OPEN nobody told about
    #: renewal still admits.
    renewal: str | None = None
    #: 843c: the conversation's doubt (`social/doubt.py`), and when it last
    #: moved. On CLOSED, the doubt it closed on (only a direct opener opens).
    doubt: float = 0.0
    doubt_at: float | None = None
    #: **BRIEF 904 (c): THE RUN WHOSE RISING EDGE SET `speaking_since`**, so
    #: the Pi's drain report for that run can end a mark whose gateway
    #: falling edge was lost (`step_speaker_drained`). None with no mark.
    speaking_run: str | None = None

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
            rows.ADDRESSING_ABSENT_SINCE: self.absent_since,
            rows.ADDRESSING_SPOKE_RUN: self.spoke_run,
            rows.ADDRESSING_SPOKE_BASE: self.spoke_base,
            rows.ADDRESSING_SPEAKING_SINCE: self.speaking_since,
            rows.ADDRESSING_RENEWAL: self.renewal,
            rows.ADDRESSING_DOUBT: self.doubt,
            rows.ADDRESSING_DOUBT_AT: self.doubt_at,
            rows.ADDRESSING_SPEAKING_RUN: self.speaking_run,
        }

    @property
    def open(self) -> bool:
        return self.state == rows.ADDRESSING_OPEN

    @property
    def opening(self) -> bool:
        return self.state == rows.ADDRESSING_OPENING

    def speaking(self, now: float) -> bool:
        """296: is the robot's own audio still playing, as far as this knows?

        `speaking_since` is set at the rising edge and cleared at the falling
        one, and the bound is what makes a LOST falling edge survivable: past
        `SPEAKING_HOLD_S` the mark is not believed, exactly as perception
        stops believing the `state.voice.speaking` row past its own
        `deadline_wall`. False -- not an exception and not a hang -- is the
        answer a gateway killed mid-reply gets.
        """
        if self.speaking_since is None:
            return False
        return (now - self.speaking_since) < SPEAKING_HOLD_S

    def window_left(self, now: float) -> float | None:
        """Seconds left in the reply window, or None when there is no window.

        None is NOT 0.0 and the difference is the whole point: 0.0 means the
        window ran out (close by `silence`), None means the robot has not
        spoken, so nothing is being waited for.

        **296: WHILE THE ROBOT IS SPEAKING THE ANSWER IS THE WHOLE WINDOW**,
        because the window is measured from the END of its speech and that
        end has not happened. A figure counting down during the robot's own
        sentence is the measured fault: the close fired 11.189 s before the
        last audible frame. The full window rather than None, because None
        here means "the robot has not spoken" and it is speaking right now --
        two different states, kept different.
        """
        if not self.opening:
            return None
        if self.speaking(now):
            return REPLY_WINDOW_S
        if self.spoke_at is None:
            return None
        return max(0.0, self.spoke_at + REPLY_WINDOW_S - now)

    def inside_window(self, now: float) -> bool:
        """Is the robot's reply window still running, in ANY state?

        **NOT `window_left`, and the difference is why this exists.** That one
        answers only for OPENING, because `silence` is an OPENING close; this
        one is decision 103's "gaze dropping should only matter after this
        duration", which is about an OPEN conversation too. Keeping them
        separate rather than widening `window_left` leaves the `None`-is-not-
        `0.0` contract on the health surface exactly as 228 step 1b left it.

        False when nothing has been stamped: no speech in this episode is no
        window, and a close that wants one is free to happen.

        **296: TRUE WHILE THE ROBOT IS SPEAKING, WHATEVER `spoke_at` SAYS.**
        The base in force during a reply is the END of the PREVIOUS one, so
        reading it here is reading the wrong sentence's clock -- which is
        how `step_tick` came to close a conversation `unanswered` while the
        robot was 11.189 s from its own last audible frame, with his answer
        6.662 s after that frame gated `overheard` (results 296 section 0).
        """
        if self.speaking(now):
            return True
        if self.spoke_at is None:
            return False
        return (now - self.spoke_at) < REPLY_WINDOW_S

    def absent_for(self, now: float) -> float | None:
        """Seconds the room has read empty, or None if it reads present.

        None rather than 0.0, for `window_left`'s reason: nothing is being
        waited for, which is a different fact from "the wait just started".
        """
        if self.absent_since is None:
            return None
        return max(0.0, now - self.absent_since)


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
    #: 260 AMENDMENT: the absence the DEPARTURE decision read, in seconds.
    #: Taken from `Addressing.absent_for(now)` -- the same method `/health`
    #: derives its own figure from -- and never recomputed at the writer,
    #: because a second subtraction against a second clock is how one
    #: quantity becomes two.
    absent_for_s: float | None = None
    #: **336: THE KEY OF THE TURN THAT CAUSED THIS TRANSITION.** None when no
    #: turn caused it -- a tick's decay or departure, an arrival, the robot
    #: opening its own conversation -- which is the honest value and the one
    #: that lets a reader count his turns' transitions without a time window.
    #: Results 334 finding 3: only 91 of 1,276 asks had a transition row
    #: within the two seconds every read of this row had to use.
    #:
    #: It is DATA here, like `dismissal_confirmed`: the machine stays pure and
    #: the caller (`turn/gates.py`) is the only thing that knows a turn.
    run_id: str | None = None
    #: **BRIEF 394: HOW THE ROBOT'S OWN SPOKEN ACT CHOSE `who`** (one of
    #: `rows.WHO_SOURCES`). Set by `step_robot_spoke` alone; None elsewhere.
    who_source: str | None = None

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
            rows.ADDRESSING_ABSENT_FOR_S: self.absent_for_s,
            rows.ADDRESSING_RUN_ID: self.run_id,
            rows.ADDRESSING_WHO_SOURCE: self.who_source,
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
    #: **260 AMENDMENT (2026-10-24): WHICH BASE IS IN FORCE FOR THE RUN THIS
    #: STEP WAS ASKED ABOUT**, set by `step_speaker_drained` and by nothing
    #: else, and None on every other step.
    #:
    #: It is on the Step rather than read off `state.spoke_base` by the
    #: caller because the two answer different questions: the state's field
    #: is the base for whatever run the state is holding, and this is the
    #: base for the run in the report -- a report for run B arriving while
    #: the state holds a `speaker` base for run A must answer `gateway`, and
    #: reading the state would answer `speaker`.
    base: str | None = None
    #: Whether the caller stores the utterance as `turns.source='overheard'`.
    #: NEW BEHAVIOUR, not a re-pointing: the writer exists (`engine.py:1480`)
    #: with one caller on the body's websocket and no production emitter, and a
    #: gate DROP has always written a `turn_dropped` ledger row and NO `turns`
    #: row at all (brief 228's 08:45Z correction, point 1). So the overheard
    #: half of this landing is a row the robot has never written in anger.
    overhear: bool = False
    #: **843: THE EVIDENCE OF ITS OWN A LINE INSIDE OPEN CARRIED**
    #: (`question`, `unmute`, `gaze`), None when it carried none or the step
    #: was not such a line. Rides the gate row's `detail.addressing`.
    evidence: str | None = None
    #: **843c: WHAT MOVED THE DOUBT** on this line (`doubt.MOVED_*`), None
    #: when it did not move. Rides the gate row with the doubt itself.
    doubt_moved: str | None = None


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


#: **BRIEF 671 (RYAN: "1, ONLY A DIRECT CALL WAKES IT"): THE WORDS THAT MAY
#: STAND AHEAD OF THE NAME IN A CALL, AND THE ONLY TABLE OF THEM.** A greeting
#: or an attention word, one or two words long, as many as he likes and in any
#: order ("Hey Reachy", "Okay, thanks Reachy", "Excuse me, Reachy"). Answers
#: are deliberately NOT here -- `yes`, `yeah`, `no`, `so`, `well` -- because
#: "Yeah, Reachy is a new record." (gx10-1, about the album) begins exactly
#: like a call and is not one. Lowercase, one entry per phrase.
CALL_OPENERS: tuple[str, ...] = (
    "hey", "hi", "hello", "hiya", "howdy", "yo", "oi", "oy",
    "okay", "ok", "oh", "ah", "um", "uh", "er",
    "listen", "look", "please", "sorry", "excuse me", "pardon me", "pardon",
    "thanks", "thank you", "morning", "good morning", "good afternoon",
    "evening", "good evening", "good night", "goodnight", "night",
    "bye", "goodbye",
)
#: **671: HOW SHORT A LINE MAY BE AND STILL CLOSE ON THE NAME WITH NO COMMA.**
#: A closing name set off by a comma or a sentence stop is a call at any
#: length ("What time is it, Reachy?"); one run straight on is a call only
#: when at most this many words of its sentence stand ahead of it ("Are you
#: glad Reachy?" 3, "be quiet reachy" 2), because 29 of the 81 closing names
#: in his 161 named turns on gx10-1 came with no comma, and the long ones of
#: those are told ABOUT it ("... I'll call you Reachy."). 4, not more: "I gave
#: the charger to Reachy." is 5 and is a mention.
CALL_CLOSING_MAX_WORDS = 4
#: 671: the positions a call can take, as the reading names them.
CALL_ALONE = "alone"
CALL_OPENING = "opening"
CALL_CLOSING = "closing"

_WORD_RE = re.compile(r"[^\W_][\w'’\-]*")
_POSSESSIVE_RE = re.compile(r"^['’]s\b", re.IGNORECASE)
#: What sets a closing name off from the words ahead of it: a comma, a dash,
#: a colon or semicolon, or the stop of the sentence before ("... spider?
#: Reachy?").
_SET_OFF = (",", ";", ":", "-", "–", "—", ".", "?", "!", "…")


@dataclasses.dataclass(frozen=True)
class Call:
    """Where in the line the robot was CALLED (671): the token, its position
    and its span in the text the reading was given."""

    token: str
    position: str
    start: int
    end: int


def _openers_only(words: Sequence[str], names: set[str]) -> bool:
    """True when every word is a name or part of a `CALL_OPENERS` phrase."""
    phrases = sorted((p.split() for p in CALL_OPENERS), key=len, reverse=True)
    i = 0
    while i < len(words):
        if words[i] in names:
            i += 1
            continue
        for phrase in phrases:
            if words[i:i + len(phrase)] == phrase:
                i += len(phrase)
                break
        else:
            return False
    return True


def name_call(text: str, names: Sequence[str]) -> Call | None:
    """The robot's name IN A CALLING POSITION, or None. Brief 671's reading.

    THREE POSITIONS, AND A NAME IN NONE OF THEM IS A MENTION:

    * **alone** -- the line is the name and nothing else ("Reachy.",
      "Reachy? Reachy!");
    * **opening** -- nothing ahead of it but `CALL_OPENERS` words and the name
      again ("Reachy, what time is it?", "Hey Reachy, are you there?");
    * **closing** -- nothing after it, and set off by a comma or a stop, or
      run straight on in a sentence of at most `CALL_CLOSING_MAX_WORDS`
      words ahead of it ("What time is it, Reachy?", "Are you glad Reachy?").

    **HOW THE CLOSING POSITION IS DECIDED, AND WHY NOT BY THE ENGINE.** The
    brief offered the decision engine's addressed question failing closed.
    It is not used: D1 has been asked in shadow since 255 and nothing has ever
    consumed its answer (RYAN-DECISIONS 61), 335 took it OFF the turn's path
    because its latency was additive on every turn (p90 112 ms, max 456 ms),
    and failing closed would make every decision-service outage a robot that
    cannot be called from across an empty room. Position and length are
    pure, cost one regex, and are the same answer on every box.

    A possessive ("Reachy's cousin") is never a call. The match is
    `name_pattern`'s, so what counts as the name is still the gate's list.
    """
    from ..turn.gates import name_pattern

    pattern = name_pattern(names)
    text = text or ""
    if pattern is None:
        return None
    lowered = {n.strip().lower() for n in names if n and n.strip()}
    for found in pattern.finditer(text):
        before, after = text[:found.start()], text[found.end():]
        if _POSSESSIVE_RE.match(after):
            continue
        ahead = [w.lower() for w in _WORD_RE.findall(before)]
        behind = [w.lower() for w in _WORD_RE.findall(after)]
        token = found.group(0).strip().lower()
        if not ahead and all(w in lowered for w in behind):
            position = CALL_ALONE
        elif _openers_only(ahead, lowered):
            position = CALL_OPENING
        elif not behind:
            sentence = re.split(r"[.?!…]\s", before)[-1]
            set_off = before.rstrip().endswith(_SET_OFF)
            if not (set_off or len(_WORD_RE.findall(sentence)) <= CALL_CLOSING_MAX_WORDS):
                continue
            position = CALL_CLOSING
        else:
            continue
        return Call(token=token, position=position, start=found.start(), end=found.end())
    return None


#: **BRIEF 843: WORDS THAT TAKE A NAME'S PLACE AT THE END OF A LINE AND NAME
#: NOBODY** ("..., man.", "..., Okay?"). Lowercase. A capitalised word set
#: off at the end of a line that is not one of these, not a `CALL_OPENERS`
#: word and not the robot's own name is read as somebody else being called.
OTHER_CALL_NOT_NAMES: frozenset[str] = frozenset({
    "i", "man", "dude", "bro", "buddy", "mate", "sir", "guys", "everyone",
    "everybody", "all", "folks", "yeah", "yes", "no", "right", "too",
    "then", "now", "though", "anyway", "again", "here", "there", "please",
    "lol", "haha", "god", "jesus", "christ",
})
_CAPITAL_WORD = r"([A-Z][a-z][\w'’\-]*)"
#: Closing: set off by a comma, a dash, a colon or semicolon, and the last
#: word of the line ("Can't hear you, Allison.").
_OTHER_CLOSING_RE = re.compile(r"[,;:\-–—]\s*" + _CAPITAL_WORD + r"\s*[.?!…]*\s*$")
#: Opening: a greeting word, then the name ("Hey Allison, ...").
_OTHER_OPENING_RE = re.compile(
    r"^\s*(?i:hey|hi|hello|hiya|yo|oi|okay|ok|thanks|thank you|sorry|bye|goodbye)"
    r"[\s,]+" + _CAPITAL_WORD + r"\b(?!['’]s)")


def other_call(text: str, names: Sequence[str]) -> str | None:
    """BRIEF 843: the name of SOMEBODY ELSE in a calling position, or None.

    Evidence that a line is not said to the robot: "Can't hear you,
    Allison." (12-06, a game's voice chat). Two positions, the two of
    `name_call`'s three that a capital letter can tell from a sentence's
    first word: CLOSING (set off by a comma or a dash, the line's last word)
    and OPENING after a greeting ("Hey Allison, ..."). A word alone on its
    line is not read: "Nice." is shaped exactly like "Allison.".

    The word must be capitalised (the STT capitalises names), not the
    robot's own name (`names`, the gate's list), not a `CALL_OPENERS` word
    and not one of `OTHER_CALL_NOT_NAMES`. Pure; returns the word as heard.
    """
    text = text or ""
    robot = {n.strip().lower() for n in names if n and n.strip()}
    openers = {w for phrase in CALL_OPENERS for w in phrase.split()}
    for pattern in (_OTHER_CLOSING_RE, _OTHER_OPENING_RE):
        found = pattern.search(text)
        if found is None:
            continue
        word = found.group(1)
        low = word.lower()
        if low in robot or low in openers or low in OTHER_CALL_NOT_NAMES:
            continue
        if name_token(word, names) is not None:
            continue
        return word
    return None


def called_known(text: str, names: Sequence[str],
                 known_names: Collection[str] | None) -> str | None:
    """BRIEF 843b (3): the name of a person the robot KNOWS, called in the
    line (`other_call`), or None. `known_names` is the caller's set (a
    labelled person row, a name in `mind.people`, a name in the room's
    roster), compared lowercased; None or empty knows nobody, so an unknown
    name -- on 11-29 to 12-06, five of five its own name misheard -- is
    never evidence against a line. Pure."""
    word = other_call(text, names)
    if word is None or not known_names:
        return None
    known = {str(n).strip().lower() for n in known_names if n and str(n).strip()}
    return word if word.lower() in known else None


def not_a_reply_line(text: Any) -> bool:
    """BRIEF 843 (a): is this line of the robot's NOT a reply to him -- one
    of the engine's canned lines -- by its words? Pure.

    `LOST_LINE` ("Sorry, I lost that. Could you say it again?") is the line
    the engine says in place of a reply it could not make (brief 534); it
    asks a question, so `question_floor` read it as a question holding the
    floor for his answer, and every room line after it was his turn. 842's
    `OFFLINE_NOTICE` and `OFFLINE_ACK` are the same kind of line.

    **842'S SET IS THE ONE SET.** `context/canned.py` (brief 842) holds the
    fixed lines and `is_canned`; until it is on the tree this reads the one
    line that exists without it, `turn.engine.LOST_LINE`. Both imports are
    function-local, for `name_token`'s reason.
    """
    words = " ".join(str(text or "").split())
    if not words:
        return False
    try:
        from ..context.canned import is_canned
    except ImportError:  # before 842: the lost line is the only canned line
        from ..turn.engine import LOST_LINE

        return words == LOST_LINE
    return bool(is_canned(words))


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


#: **BRIEF 501 (DECISION 190): "MUTE YOURSELF" -- A SEPARATE LIST, NOT AN EIGHTH
#: DISMISSAL PHRASE.** Ryan: "In addition to the "be quiet" feature where it
#: goes back to overhearing things, add a "mute yourself" command that turns
#: on the actual microphone mute". "Be quiet" stays exactly as it is, so these
#: are NOT in `mind.route.TOLD_SILENT_PHRASES` (a hit there would also
#: withdraw and close the conversation); they are read on the same route --
#: the gate, after the addressing gate admitted his voice turn -- by
#: `mute_request_in` below. The same plain shape the dismissal list allows:
#: word-bounded, case-insensitive, one alternation per entry. The INDEX rides
#: on the `body.mute_by_voice` row's `cause`, as the dismissal row's does.
MUTE_REQUEST_PHRASES: tuple[str, ...] = (
    "mute yourself",
    "mute your mic(?:rophone)?",
    "mute the mic(?:rophone)?",
)

#: The line his turn carries into the reply so the robot says ONE short
#: acknowledgement; the mute itself goes on when that audio has ended
#: (`GateStack.note_speaker_drained`). No negation in it, so it is never a
#: directive the echo guard would refuse a restatement of.
MUTE_REQUEST_ACK_LINE = (
    "He has asked you to mute your microphone. Answer with one short "
    "acknowledgement of a few words, such as \"Muting my microphone.\" "
    "The microphone mutes as soon as you finish speaking."
)


def mute_request_in(text: str) -> int | None:
    """Which mute phrase this utterance carries, as its INDEX, or None.

    BRIEF 501. A phrase preceded by a negation in the two words before it
    ("don't mute yourself", "do not mute the mic") is not a request; neither is
    "unmute yourself", which the word boundary already refuses. Pure: the gate
    decides whether the turn was his and the robot's to answer.
    """
    import re

    body = text or ""
    for i, phrase in enumerate(MUTE_REQUEST_PHRASES):
        for found in re.finditer(r"\b(?:" + phrase + r")\b", body, re.IGNORECASE):
            before = body[: found.start()].lower().split()[-2:]
            if any(w in _MUTE_NEGATIONS for w in before):
                continue
            return i
    return None


_MUTE_NEGATIONS = frozenset({"don't", "dont", "don\u2019t", "not", "never", "no"})


#: **BRIEF 511: HIS BARGING WORDS TAKE THE MUTE BACK.** A "mute yourself" whose
#: acknowledgement he speaks over still mutes (`GateStack` holds the request
#: apart from the spoken line), unless the words he spoke over it take it
#: back. Two shapes, both read only on a turn of his that reached the gate
#: while a request of his was still owed or cut:
#:
#: * an OPENING negation -- the words start, after any of `_TAKE_BACK_FILLERS`,
#:   with one of `_MUTE_NEGATIONS` (501's own set) or "nope"/"nah": "no,
#:   don't", "wait, never mind", "don't mute yourself", "not yet";
#: * one of these phrases anywhere, word-bounded and case-insensitive.
#:
#: A sentence that is itself a mute request ("mute yourself" again) never
#: takes it back. "Stop" does not either: it agrees with a mute. The INDEX
#: rides on the `body.mute_taken_back` row; `len(MUTE_TAKE_BACK_PHRASES)` is
#: the opening negation.
MUTE_TAKE_BACK_PHRASES: tuple[str, ...] = (
    "never ?mind",
    "forget (?:it|that)",
    "cancel (?:it|that)",
    "(?:don'?t|don\u2019t|do not) mute",
    "keep (?:listening|the mic(?:rophone)? on)",
    "stay unmuted",
    "not yet",
)

_TAKE_BACK_OPENERS = _MUTE_NEGATIONS | {"nope", "nah"}
_TAKE_BACK_FILLERS = frozenset({
    "wait", "oh", "um", "uh", "er", "actually", "hang", "hold", "on", "sorry",
    "reachy", "hey",
})


def mute_take_back_in(text: str) -> int | None:
    """Does this utterance take a "mute yourself" back? Its INDEX, or None.

    BRIEF 511. Pure: the gate decides whose turn it was and that a request
    was waiting. `len(MUTE_TAKE_BACK_PHRASES)` means the opening negation.
    """
    import re

    body = text or ""
    if not body.strip() or mute_request_in(body) is not None:
        return None
    for i, phrase in enumerate(MUTE_TAKE_BACK_PHRASES):
        if re.search(r"\b(?:" + phrase + r")\b", body, re.IGNORECASE):
            return i
    words = [w.strip(".,!?;:\"()-") for w in body.lower().replace("\u2019", "'").split()]
    for word in (w for w in words if w):
        if word in _TAKE_BACK_FILLERS:
            continue
        return len(MUTE_TAKE_BACK_PHRASES) if word in _TAKE_BACK_OPENERS else None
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
    run_id: str | None = None,
    question: bool = False,
    spoke: bool = False,
    nobody: bool = False,
    robot_names: Sequence[str] | None = None,
    unmuted: bool = False,
    gaze: bool = False,
    known_names: Collection[str] | None = None,
    n_present: int | None = None,
    fits: bool | None = None,
    doubt_lines: float | None = None,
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
    2. a CONFIRMED dismissal (253) -- read before the state's own answer, so
       a confirmed "not now" closes an OPEN conversation instead of being
       answered inside it. **AND BEFORE THE NAME SINCE 260 AMENDMENT 2**,
       which is Ryan's own phrasing and not a corner: see below.
    3. the name (opener 1) -- an absolute open, from any state, carrying its
       token.
    4. the state -- OPEN and OPENING admit; OPENING also promotes to OPEN,
       because a reply inside the window IS the conversation starting.
    5. the roster's word -- the fail-open, admitted and named.
    6. CLOSED with nothing above it -- overheard, and not answered.

    **BRIEF 520 / DECISION 194: `question`** is the caller's reading that a
    question the robot put to him is pending (`question_floor.read`: no mute,
    no "be quiet" of his, not another speaker's line, not answered, the
    subject kept, the conversation not ended). DATA here, like
    `dismissal_confirmed`. Where clauses 4 to 6 would overhear him -- an
    OPENING aimed at nobody, a window run out, CLOSED -- the line opens the
    conversation by `question` and is answered. The name and a confirmed
    dismissal are read above it and are untouched.

    **BRIEF 532 / DECISION 196: `spoke`** is the same reading for a line the
    robot spoke that asked nothing, inside its reply window
    (`question_floor`'s `spoke`): it opens where `question` opens, by
    `spoke`. Whichever route spoke, the floor is read from the one record
    they all write, so this clause never depends on what that route noted.

    **260 AMENDMENT 2, AND IT IS A MEASURED FAULT AND NOT A CORNER.** Ryan
    said **"Not now, Reachy."** at 20:04Z on 2026-10-23 and the robot
    answered. Clauses 2 and 3 were the other way round, so an utterance
    carrying BOTH a name and a confirmed dismissal opened by `name` and the
    dismissal clause was never reached -- and addressing somebody by name
    while telling them to stop is ordinary English, so the sentence that
    carries both is the NORMAL way to say it, not a rare one. The clause that
    ends the conversation now outranks the clause that starts one.

    **336: THE TURN'S KEY RIDES ON THE TRANSITION THIS TURN CAUSES.**
    `run_id` is the caller's -- `RunEngine.submit` mints it before the gate --
    and it is DATA here in exactly the sense `dismissal_confirmed` is: this
    module learns nothing from it and only puts it where the row can carry
    it. It reaches the two transitions THIS UTTERANCE causes (the open and
    the dismissal's close) and NOT the `silence` close below, which the clock
    caused and this turn merely discovered: a key on that row would credit
    his turn with a timeout that had already happened.

    **643 / DECISION 243: `nobody`** is the caller's reading that the room
    row is fresh, the camera working, and nobody is in view or held present
    (`rows.ADDRESSING_WHY_NOBODY_VISIBLE`). There an utterance is admitted
    only when it carries the robot's NAME -- `robot_names`, the sleep name
    gate's list (`GateConfig.all_names`; `names` when None), through the one
    matcher (`name_token`). Read right after `in_flight` and before
    everything else, so a waiting question, an open conversation and a reply
    window admit nothing; the line is overheard, why `nobody-visible`.
    **671: AND THE NAME MUST BE A CALL** (`name_call`: alone, opening or
    closing); a name told about the robot is overheard, why
    `name-mentioned`. A calling line is admitted and OPENS NOTHING -- no transition, the state as
    it was -- so in a room still empty the next line needs the name again.
    A confirmed dismissal that names the robot still closes, as below.

    **BRIEF 801: `unmuted`** is the caller's reading that his console unmute,
    faded by time and by the lines since and weighed with the line's other
    evidence (`unmute_evidence.weigh`: the music and a second voice outweigh
    it), carries this line. DATA here, like `question`: it opens where
    `question` and `spoke` open, by `unmute`, after both of them.

    **BRIEF 843b: INSIDE AN OPEN CONVERSATION HIS NEXT LINE IS ADMITTED
    UNLESS THERE IS EVIDENCE AGAINST IT** (personality.md 3.2). 843 admitted
    a line inside OPEN only where `Addressing.renewal` held a place for it
    (one answer per whole reply; none after a reply he cut off; none where
    the question floor read the line off the reply's subject). Replayed over
    his own 745 exchange lines of 11-29 to 12-06 that refused 156 (20.9%),
    "It's a card inside the spire." and "Why do you make things up?" among
    them: being off the reply's subject is not evidence against a line, and
    neither is his having cut the reply off (his barge-in IS him talking to
    it). So inside OPEN: evidence of its own (`question`, `spoke`,
    `unmuted`, `gaze`) admits it `renewed`; any other line is admitted
    `open`; the only refusals are the evidence against below. `renewal` is
    still kept on the state and the row, as a record of who spoke last,
    and refuses nothing. The question floor's reading still rides the gate
    row (`detail.addressing.question`) for reading.

    **EVIDENCE AGAINST, THE ONLY TWO** (843b (3)):

    * **the line calls a KNOWN person by name** (`other_call` finds the
      name; `known_names`, the caller's set of the people it knows -- a
      labelled person row, a name in `mind.people`, a name in the room's
      roster -- holds it): "Can't hear you, Allison." is overheard, why
      `names-another`, from any state. An UNKNOWN name is not evidence:
      replayed, five of five such refusals were the robot's own name
      misheard ("Ramot", "Roba", "Sorichi", "Hey Owl", "Hirobot"), and a
      name the people record files under the robot itself ("Richie") is
      left out of `known_names` by the caller, so it counts FOR. None (the
      caller could not read who it knows) knows nobody.
    * **a second voice inside OPEN**: the conversation was opened with one
      diarizer tag (`who`, `speaker_N`), this line is another tag
      (`speaker_2` against `speaker_1`), and the room holds more than one
      person (`n_present`, the room's count): overheard, why
      `second-voice`. In a room of one a second tag is the diarizer
      relabelling HIM (`question_floor`'s `other_speaker` reads it the same
      way): replayed, ten of his 745 lines changed tag with one person in
      the room ("Why would I want you to look at the boom?"). A `who` that
      is a person (`id:Ryan`) or unset, or a room count unknown, cannot tell,
      and refuses nothing.

    **ONLY A CONFIRMED ONE WINS.** An unconfirmed candidate still falls
    through to the name, exactly as before: 253 put the engine between a
    candidate phrase and a close precisely because "I'm busy" is a thing
    people say in the middle of a conversation they are having, and a name in
    the same sentence is evidence for the conversation, not against it. The
    pair -- candidate AND confirmation -- is still the invariant.
    """
    word = _roster_word(roster)
    chars = _chars(text)
    who = (speaker or "").strip() or None
    #: 520 and 532: the floor's open, and the reason its row carries.
    floor_by = (rows.ADDRESSING_BY_QUESTION if question
                else rows.ADDRESSING_BY_SPOKE if spoke
                else rows.ADDRESSING_BY_UNMUTE if unmuted else None)

    if in_flight:
        return dataclasses.replace(
            Step(state=state), admit=True, why=rows.ADDRESSING_WHY_IN_FLIGHT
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
    #: **260 AMENDMENT 2: AND IT IS READ BEFORE THE NAME.** `token` is taken
    #: first so the row can carry the name this utterance DID hold -- "Not
    #: now, Reachy." is a dismissal that named the robot, and a row that said
    #: `token: null` would lose the only evidence that the two clauses had
    #: ever been in contention.
    #:
    #: `admit` STAYS True. 228's design is that the dismissal is his turn and
    #: belongs in his transcript, so the robot answers it ("Okay.") and what
    #: the close buys is the withdrawal, not a deletion. **Whether it should
    #: answer at all is RYAN-DECISIONS 105, asked 2026-10-23 20:07Z and
    #: open**; this change does not pre-empt it.
    token = name_token(text, names)
    robot = names if robot_names is None else robot_names
    if nobody and name_token(text, robot) is None:
        return Step(
            state=dataclasses.replace(state, overheard=state.overheard + 1),
            transition=None,
            admit=False,
            why=rows.ADDRESSING_WHY_NOBODY_VISIBLE,
            overhear=True,
        )
    #: **671: WITH NOBODY IN VIEW THE NAME COUNTS ONLY AS A CALL.** At
    #: 02:20:56Z on 2026-11-28 "The one that Richie likes." (rewritten
    #: "Reachy") was answered in an empty room: a name inside a sentence about
    #: the robot is a mention, refused like any other line there.
    if nobody and name_call(text, robot) is None:
        return Step(
            state=dataclasses.replace(state, overheard=state.overheard + 1),
            transition=None,
            admit=False,
            why=rows.ADDRESSING_WHY_NAME_MENTIONED,
            overhear=True,
        )
    if dismissal_confirmed and dismissal_candidate_in(text) is not None:
        return _close(
            state,
            now=now,
            reason=rows.ADDRESSING_BY_DISMISSAL,
            chars=chars,
            roster=word,
            who=who or state.who,
            admit=True,
            token=token,
            run_id=run_id,
        )

    if nobody:
        #: 643: named, in a room with nobody in view: answered, and no
        #: conversation or window is opened by it.
        return Step(state=state, admit=True, why=rows.ADDRESSING_BY_NAME)

    if token is not None:
        named = _open(
            state,
            who=who or state.who,
            now=now,
            reason=rows.ADDRESSING_BY_NAME,
            token=token,
            chars=chars,
            roster=word,
            run_id=run_id,
        )
        #: 843c: its name is direct evidence and clears any doubt (`_open`
        #: builds the state fresh, doubt 0); the row says so when there was.
        return (dataclasses.replace(named, doubt_moved=_doubt.MOVED_NAME)
                if state.doubt > 0.0 else named)

    #: 843 / 843b: somebody else the robot KNOWS called by name is evidence
    #: against, whatever else the line or the state would have admitted it
    #: on; an unknown name is not (five of five were its own, misheard).
    if called_known(text, robot, known_names) is not None:
        return Step(
            state=dataclasses.replace(state, overheard=state.overheard + 1),
            transition=None,
            admit=False,
            why=rows.ADDRESSING_WHY_NAMES_ANOTHER,
            overhear=True,
        )

    if state.open:
        return _in_open(state, speaker=who, question=question, spoke=spoke,
                        unmuted=unmuted, gaze=gaze, n_present=n_present, now=now,
                        fits=fits, doubt_lines=doubt_lines, chars=chars, roster=word,
                        run_id=run_id,
                        near_miss=other_call(text, robot) is not None,
                        unmatched=_doubt.unmatched(who, n_present))

    if state.opening:
        left = state.window_left(now)
        #: **359 / DECISION 138: AN OPENING AIMED AT NOBODY ADMITS NOBODY.**
        #: A `reply` is an answer to the person the robot opened on; with
        #: `who` None there is no such person, and at 19:01:57Z on 2026-11-01
        #: that let his own unaddressed line in 63.5 s after a glance. Held
        #: overheard, counted, the window left standing; the name and a
        #: confirmed dismissal are read above and are untouched.
        if state.who is None and (left is None or left > 0.0):
            if floor_by is not None:
                return _open(state, who=who, now=now,
                             reason=floor_by, token=None,
                             chars=chars, roster=word, run_id=run_id)
            return Step(
                state=dataclasses.replace(state, overheard=state.overheard + 1),
                transition=None,
                admit=False,
                why=rows.ADDRESSING_WHY_NO_WHO,
                overhear=True,
            )
        if left is None or left > 0.0:
            return _open(
                state,
                who=who or state.who,
                now=now,
                reason=rows.ADDRESSING_BY_REPLY,
                token=None,
                chars=chars,
                roster=word,
                run_id=run_id,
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
            run_id=run_id,
            question=question,
            spoke=spoke,
            unmuted=unmuted,
            gaze=gaze,
            known_names=known_names,
        )
        #: 520: a Step carries one row, and for his answer it is the open
        #: his turn caused, so the row agrees with the OPEN state it leaves;
        #: the window's run-out is the clock's and judged no utterance.
        if after.transition is not None and after.why == floor_by:
            return after
        return dataclasses.replace(after, transition=shut.transition or after.transition)

    #: 843c: a conversation closed by doubt opens again only on something
    #: direct: his answer to its question, the unmute, its name (above). A
    #: line that merely followed its last line (`spoke`) does not.
    if floor_by is not None and not (state.doubt > 0.0
                                     and floor_by == rows.ADDRESSING_BY_SPOKE):
        return _open(state, who=who, now=now, reason=floor_by,
                     token=None, chars=chars, roster=word, run_id=run_id)

    if word in ROSTER_CANNOT_TELL and state.doubt <= 0.0:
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


def _in_open(state: Addressing, *, speaker: str | None, question: bool, spoke: bool,
             unmuted: bool, gaze: bool, n_present: int | None = None,
             now: float = 0.0, fits: bool | None = None,
             doubt_lines: float | None = None, chars: int = 0,
             roster: str | None = None, run_id: str | None = None,
             near_miss: bool = False, unmatched: bool = False) -> Step:
    """843b: a line of his inside OPEN, the name, a dismissal and a known
    person called read above. Admitted unless a second voice: evidence of
    its own admits it `renewed` (`renewal` `his`), any other line `open`.
    No counter and no timer: the window's close stays `step_tick`'s
    (`unanswered`), and a canned line moves no base (`step_speech_ended`).

    **843c: AND UNLESS DOUBT HAS REACHED ITS LEVEL** (`social/doubt.py`).
    Direct evidence -- his answer to its question, the unmute, his gaze, a
    near-miss of its name (`other_call` found a name it does not know) --
    clears the doubt, and so does a line that fits (`spoke`, or `fits`).
    A line the floor read off the robot's subject (`fits` False) adds a
    line to the doubt eased by the quiet since it last moved; a line the
    floor could not judge (`fits` None) leaves it to ease. At the level
    (`doubt_lines`; None: doubt off, 843b as it was) the conversation
    closes `doubt` and this line is overheard.

    **BRIEF 904 (b): A VOICE MATCHED TO NOBODY IN VIEW** (`unmatched`,
    `doubt.unmatched`) adds `doubt.UNMATCHED` to the eased doubt, with or
    without the floor's reading of it, and its merely following the robot's
    line (`spoke`, `fits`) clears nothing; direct evidence still clears it.
    """
    if second_voice(state.who, speaker, n_present):
        return Step(
            state=dataclasses.replace(state, overheard=state.overheard + 1),
            transition=None,
            admit=False,
            why=rows.ADDRESSING_WHY_SECOND_VOICE,
            overhear=True,
        )
    evidence = (rows.ADDRESSING_BY_QUESTION if question
                else rows.ADDRESSING_BY_SPOKE if spoke
                else rows.ADDRESSING_BY_UNMUTE if unmuted
                else rows.ADDRESSING_EVIDENCE_GAZE if gaze else None)
    direct = (_doubt.MOVED_QUESTION if question
              else _doubt.MOVED_UNMUTE if unmuted
              else _doubt.MOVED_GAZE if gaze
              else _doubt.MOVED_NEAR_MISS if near_miss else None)
    doubt, moved = state.doubt, None
    against = unmatched and doubt_lines is not None and _doubt.UNMATCHED > 0.0
    if direct is not None or ((spoke or fits is True) and not against):
        if doubt > 0.0:
            moved = direct or _doubt.MOVED_FITS
        doubt = 0.0
    elif doubt_lines is not None:
        eased = _doubt.eased(doubt, state.doubt_at, now, REPLY_WINDOW_S)
        if fits is False:
            doubt, moved = eased + _doubt.LINE, _doubt.MOVED_UNFITTING
        elif eased != doubt:
            doubt, moved = eased, _doubt.MOVED_EASED
        if against:
            #: 904 (b): the voice is nobody's in view.
            doubt = (eased if moved is None else doubt) + _doubt.UNMATCHED
            moved = moved if moved == _doubt.MOVED_UNFITTING else _doubt.MOVED_UNMATCHED
    if doubt_lines is not None and _doubt.at_level(doubt, doubt_lines):
        shut = _close(state, now=now, reason=rows.ADDRESSING_BY_DOUBT, chars=chars,
                      roster=roster, admit=False, run_id=run_id)
        return dataclasses.replace(
            shut, state=dataclasses.replace(shut.state, doubt=doubt, doubt_at=now),
            overhear=True, doubt_moved=moved)
    renewed = dataclasses.replace(state, renewal=rows.ADDRESSING_RENEWAL_HIS,
                                  doubt=doubt,
                                  doubt_at=now if moved is not None else state.doubt_at)
    if evidence is not None:
        return Step(state=renewed, admit=True, why=rows.ADDRESSING_WHY_RENEWED,
                    evidence=evidence, doubt_moved=moved)
    return Step(state=renewed, admit=True, why=rows.ADDRESSING_WHY_OPEN,
                doubt_moved=moved)


#: The diarizer's own tag for a voice it has not bound to a person.
DIARIZER_TAG_PREFIX = "speaker_"


def second_voice(who: str | None, speaker: str | None, n_present: int | None) -> bool:
    """843b (3): is `speaker` a SECOND voice in a conversation opened with
    `who`, in a room of `n_present`? Only two diarizer tags can be told apart
    (`speaker_1` against `speaker_2`), and only with more than one person in
    the room: in a room of one another tag is the diarizer relabelling him.
    A person key (`id:Ryan`), either side unset or the count unknown cannot
    tell, and is not evidence. Pure."""
    a, b = (who or "").strip().lower(), (speaker or "").strip().lower()
    return (n_present is not None and n_present > 1
            and a.startswith(DIARIZER_TAG_PREFIX) and b.startswith(DIARIZER_TAG_PREFIX)
            and a != b)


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


def arrival_in_conversation(
    state: Addressing,
    *,
    voice_admitted_at: float | None,
    now: float,
    grace_s: float = PRESENCE_GREET_GRACE_S,
) -> str | None:
    """BRIEF 357: is an arrival greeting owed, or is there a conversation?

    Returns the clause that held (`open`, `opening`, `voice <n>s ago`) or
    None when the room is quiet and the greeting is owed. PURE: the state and
    the last admitted voice turn's stamp are what the gate stack already
    holds, so the caller adds no store read.

    **ABOUT THE CONVERSATION, NOT THE PERSON** (the brief, amended at launch).
    Live at 01:15Z on 2026-11-01 his voice opened the state with `who:
    "speaker_1"` -- a diarizer tag -- and the wake said `arrival:Ryan`, so a
    subject-against-`who` match would not have fired. A greeting spoken into
    an open conversation is the fault whoever opened it, and greeting a
    newcomer mid-conversation is the social decider's business, not the
    wake's. So `who` is not read here at all.

    The grace is INCLUSIVE (`<=`): 30 s after his turn skips, 31 s greets.
    A stamp in the future (a clock the caller did not share) is not "recent".
    """
    if state.open:
        return rows.ADDRESSING_OPEN
    if state.opening:
        return rows.ADDRESSING_OPENING
    if voice_admitted_at is not None:
        age = now - voice_admitted_at
        if 0.0 <= age <= grace_s:
            return f"voice {age:.1f}s ago"
    return None


def step_dismissed(
    state: Addressing,
    *,
    now: float,
    who: str | None,
    text: str = "",
    names: tuple[str, ...] | list[str] = (),
    roster: str | None = None,
    run_id: str | None = None,
) -> Step:
    """BRIEF 886: his "be quiet" in other words, read by the reply's `go_quiet`.

    The SAME close `step_voice` takes on a confirmed dismissal phrase
    (`ADDRESSING_BY_DISMISSAL`, admitted, `who` the turn's speaker or the
    state's): back to CLOSED, so his next lines are overheard, and the caller
    (`GateStack._addressing_apply`) withdraws that person's bids as it does
    for the phrase. Its transition carries what `step_voice`'s would: the
    line's length, the name in it (`token`) and the roster's word. Pure.
    """
    return _close(
        state,
        now=now,
        reason=rows.ADDRESSING_BY_DISMISSAL,
        chars=_chars(text),
        roster=_roster_word(roster),
        who=who or state.who,
        admit=True,
        token=name_token(text, names),
        run_id=run_id,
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


def step_robot_spoke(state: Addressing, *, who: str | None, now: float,
                     who_source: str | None = None) -> Step:
    """The robot is saying something unprompted -- the window's PROVISIONAL base.

    **THE OCCASION, NOT THE BASE, SINCE 260.** This fires before `perform`
    speaks (`moment.py:_note_spoke`, whose comment argues the ordering), so
    a turn arriving mid-sentence is judged against something rather than
    against nothing; `step_speech_ended` re-stamps it when the audio stops,
    which is the end RYAN-DECISIONS 103 names.

    From CLOSED this is an OPENING (a remark or a question is the robot opening
    a conversation, brief 228 step 4's second site). Inside an OPEN
    conversation it changes no state and only re-stamps the base, because "a
    robot-initiated utterance while already OPEN changes nothing" (the brief's
    own line).

    **BRIEF 394: `who_source`** is how the caller chose `who` (one of
    `rows.WHO_SOURCES`) and rides the OPENING's row; it decides nothing here.
    A `who` of None is still the opening aimed at nobody, and decision 138's
    refusal in `step_voice` is untouched.
    """
    if state.open:
        #: 843: the DECISION holds no place for his answer: a remark talked
        #: over, or never played, keeps none. Its audio's falling edge, if
        #: it runs to its end, is what holds one (`step_speech_ended`).
        return Step(
            state=dataclasses.replace(
                state, spoke_at=now,
                spoke_base=rows.ADDRESSING_BASE_GATEWAY, spoke_run=None),
            admit=True,
            why=rows.ADDRESSING_WHY_OPEN,
        )
    return _opening(
        state, who=who, now=now, reason=rows.ADDRESSING_BY_REMARK, spoke_at=now,
        spoke_base=rows.ADDRESSING_BASE_GATEWAY, who_source=who_source,
    )


def step_speech_started(
    state: Addressing, *, now: float, run_id: str | None = None
) -> Step:
    """296 STEP 2: THE ROBOT'S AUDIO BEGAN. The reply window is not running.

    **THE WINDOW IS ANCHORED ON THE ROBOT'S SPEECH END AND HAD NO WAY TO
    KNOW A SENTENCE HAD STARTED.** 260 gave the falling edge a producer
    (`step_speech_ended`) and the room's own end a re-stamp
    (`step_speaker_drained`), and both land AFTER the sentence. Nothing
    marked the beginning, so between his turn and the end of the robot's
    answer the only base in force was the end of the PREVIOUS answer, and
    `step_tick` kept counting against it: the measured close fired at
    base + 30.936 s, **11.189 s before the robot's own last audible frame**,
    and his reply 6.662 s later was judged against CLOSED and stored
    `overheard` (results 296 sections 0, 2.1 and 3.1 -- 4 of 4 `unanswered`
    closes in the day have this shape, every one of them during a 23.9 s to
    54.5 s reply).
    """
    if state.state == rows.ADDRESSING_CLOSED:
        #: **IT OPENS NOTHING**, for `step_speech_ended`'s reason: the robot
        #: speaking into a closed conversation is `step_robot_spoke`'s
        #: decision to make and this edge does not quietly take it. `run_id`
        #: is taken for the signature's symmetry with the falling edge and
        #: is not stamped: the run the BASE belongs to is set where the base
        #: is set, and a run id on a state with no base is the "a base of no
        #: kind" pair `spoke_base` exists to prevent.
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_CLOSED)
    return Step(
        state=dataclasses.replace(state, speaking_since=now,
                                  speaking_run=(str(run_id) if run_id else None)),
        admit=True,
        why=state.state,
    )


def step_speech_ended(
    state: Addressing, *, now: float, run_id: str | None = None,
    line: str = rows.ADDRESSING_LINE_REPLY,
) -> Step:
    """260 STEP 2: THE ROBOT'S AUDIO STOPPED. Re-stamp the window's base.

    **RYAN-DECISIONS 103: "after the robot finishes speaking, not when it
    starts speaking".** `step_robot_spoke` is the OCCASION -- the robot is
    about to say something -- and `REPLY_WINDOW_S`'s comment above explains
    why that stamp has to stand as a provisional base. This is the base
    itself, taken at the falling edge of the one speaking predicate
    (`speaking_state.SpeakingWriter.note`), and it is the figure
    `window_left` is finally measuring from.

    **IT TRANSITIONS NOTHING AND IT OPENS NOTHING.** `step_robot_spoke`
    cannot be reused for this: outside OPEN it routes to `_opening`, which
    builds a FRESH `Addressing` -- a new `since`, a cleared `token`, an
    `overheard` of 0 and (since 260) a dropped `absent_since`. Re-stamping
    an OPENING through it would restart the episode clock and wipe the
    absence hysteresis of the conversation it was meant to extend. OPENING
    is also the state that MATTERS here: `window_left` returns None unless
    `state.opening`, so the remark path -- which leaves the state OPENING --
    is the whole of the 15.3 s and 41.8 s faults results 259 measured.

    **CLOSED IS A NO-OP AND NOT AN OPEN.** Nothing is waiting for a reply,
    so there is no base to move; opening a conversation off the end of the
    robot's own audio is a different decision from the one 103 makes, and
    this step does not quietly take it. The voice reply path, which stamps
    nothing at all today, therefore gains a base only inside a conversation
    something else already opened.

    A `perform` that declines to speak never reaches this: `note` writes
    only on a CHANGE, so a reply with no audio has no falling edge to take.
    That is the brief's "it should not move it", true by construction rather
    than by a guard somebody has to remember.

    **BRIEF 843: WHAT THE LINE WAS DECIDES WHETHER IT RENEWS** (`line`, one
    of `rows.ADDRESSING_LINES`). A REPLY inside OPEN re-stamps the base and
    keeps the window open for ONE answer of his (`renewal` `answer`), or,
    after a line of his that came in on the window alone, only for his
    answer to this line (`replied`). A line that is NOT A
    REPLY (a canned fault line, 842's engine-down notice) opens and renews
    nothing: no re-stamp (`renewal` `spent`, a record that refuses nothing
    since 843b). The speaking mark is cleared, since the audio did stop;
    and where an OPEN conversation has no base at all the edge starts one,
    so `unanswered` can close a conversation the robot never really
    answered -- a clock started, not a window renewed.

    **843b: A REPLY CUT OFF IS READ AS A REPLY.** 843 had a reply he cut
    off (`cut`: cancelled or talked over) keep no window. Replayed over his
    own 745 exchange lines of 11-29 to 12-06, 63 of the 156 lines it
    refused fell outside a window that a reply he talked over had not
    moved. His barge-in IS him talking to it: a cut reply re-stamps the
    base at THIS edge, the moment it was cut, as a whole reply's end does
    (the Pi's drain report for the run may then move it to the room's end,
    `step_speaker_drained`, as for any reply).
    """
    if state.state == rows.ADDRESSING_CLOSED:
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_CLOSED)
    if state.open and line == rows.ADDRESSING_LINE_NOT_A_REPLY:
        return Step(state=_close_clock(dataclasses.replace(
            state, speaking_since=None, speaking_run=None,
            renewal=rows.ADDRESSING_RENEWAL_SPENT),
            now=now), admit=True, why=state.state)
    if state.open and line == rows.ADDRESSING_LINE_CUT:
        #: **BRIEF 904 (b): A REPLY CUT OFF NO LONGER RENEWS.** Only a reply
        #: heard to its end keeps the window: in the 12-08 20:00 call every
        #: reply the room talked over re-stamped the window the next room
        #: line fell into. The mark is cleared (the audio did stop), the base
        #: stays where the last whole reply put it, and a conversation with
        #: no base gets one, so `unanswered` can close it. His barge-in is
        #: still his line: it is admitted, and its own reply renews.
        return Step(state=_close_clock(dataclasses.replace(
            state, speaking_since=None, speaking_run=None), now=now),
            admit=True, why=state.state)
    if line == rows.ADDRESSING_LINE_NOT_A_REPLY:
        #: 843: an OPENING's base is the robot's own opening line; a line
        #: that was not a reply does not move it.
        return Step(state=dataclasses.replace(state, speaking_since=None,
                                              speaking_run=None),
                    admit=True, why=state.state)
    #: `absent_since` IS NOT TOUCHED. The absence clock is about the room and
    #: this edge is about the robot; a conversation 20 s into a departure
    #: countdown is still 20 s into it after the robot stops talking.
    #:
    #: **260 AMENDMENT (2026-10-24): `spoke_run` IS SET HERE AND NOWHERE
    #: ELSE**, because this is the first edge that knows which run the audio
    #: belonged to -- `SpeakingWriter.note` has carried `run_id` since task
    #: 75 B.2 and dropped it before the hook, so the id was already at the
    #: edge and only the last two frames of the wiring were missing. The
    #: stamp is still the GATEWAY's drain and is still provisional; what
    #: changes is that the report which supersedes it can now be recognised.
    #: **296: AND THE SPEAKING MARK IS CLEARED HERE AND NOWHERE ELSE.** This
    #: instant is both "the window's base" and "the robot stopped talking",
    #: and they are one edge; clearing it anywhere else would let the two
    #: disagree, which is the state the pre-296 code was permanently in.
    return Step(
        state=dataclasses.replace(
            state, spoke_at=now, spoke_run=(str(run_id) if run_id else None),
            spoke_base=rows.ADDRESSING_BASE_GATEWAY, speaking_since=None,
            speaking_run=None,
            #: 843b: a record of who spoke last (the robot answered), which
            #: refuses nothing; a cut reply is a reply.
            renewal=(state.renewal if not state.open
                     else rows.ADDRESSING_RENEWAL_ANSWER)),
        admit=True,
        why=state.state,
    )


def _close_clock(state: Addressing, *, now: float) -> Addressing:
    """843: an OPEN state with no base gets one at `now` -- the clock
    `unanswered` closes on, started; a base already standing is not moved."""
    if not state.open or state.spoke_at is not None:
        return state
    return dataclasses.replace(state, spoke_at=now, spoke_run=None,
                               spoke_base=rows.ADDRESSING_BASE_GATEWAY)


def ended_without_reply(state: Addressing, *, now: float) -> Step:
    """BRIEF 843 (a): his turn's run ended with no reply to him.

    A canned fault line (`turn.engine.LOST_LINE`), 842's engine-down
    notice, a withheld or silent run: none of them is evidence that a
    conversation is under way, so it opens and renews nothing. Inside OPEN
    the conversation is `spent` -- only a line of his with its own evidence
    is admitted after it -- and a conversation with no base gets one, so it
    can close `unanswered`. Any other state is handed back as it was.

    THE CALLER IS THE RUN'S END, NOT ITS AUDIO (`GateStack.on_terminal`): a
    silent run has no audio edge, and a canned line's terminal comes before
    its audio. The audio's own falling edge, when there is one, then
    arrives as `step_speech_ended(line=not_a_reply)` and moves nothing more.

    Not named `step_*`: it is an input's consequence on the run's END, not a
    transition (it writes no row), and the producer pin in
    `tests/rules/test_social_addressing_producers.py` holds the `step_*`
    set to the inputs that are.
    """
    if not state.open:
        return Step(state=state, admit=True, why=state.state)
    return Step(state=_close_clock(dataclasses.replace(
        state, renewal=rows.ADDRESSING_RENEWAL_SPENT), now=now),
        admit=True, why=state.state)


def step_aborted_over_talk(state: Addressing, *, now: float,
                           doubt_lines: float | None) -> Step:
    """BRIEF 904 (b): a reply to his line died before any of its audio
    because talk went on over it. Evidence against: inside OPEN it adds
    `doubt.ABORTED` to the eased doubt and, at the level, closes the
    conversation `doubt` (no line to overhear: the close is the clock's
    kind, `admit` True). Any other state, or doubt off, is handed back."""
    if not state.open or doubt_lines is None:
        return Step(state=state, admit=True, why=state.state)
    doubt = _doubt.added(state.doubt, state.doubt_at, now, REPLY_WINDOW_S, _doubt.ABORTED)
    if _doubt.at_level(doubt, doubt_lines):
        shut = _close(state, now=now, reason=rows.ADDRESSING_BY_DOUBT)
        return dataclasses.replace(
            shut, state=dataclasses.replace(shut.state, doubt=doubt, doubt_at=now),
            doubt_moved=_doubt.MOVED_ABORTED)
    return Step(state=dataclasses.replace(state, doubt=doubt, doubt_at=now),
                admit=True, why=state.state, doubt_moved=_doubt.MOVED_ABORTED)


def step_not_for_me(state: Addressing, *, now: float, who: str | None = None,
                    run_id: str | None = None, doubt_lines: float | None = None) -> Step:
    """BRIEF 904 (a): the reply's own reading (`not_for_me`): the line it was
    handed was not addressed to it. The conversation closes `doubt`, so it
    is overhearing again and only something direct opens it (its name, an
    arrival, his answer to its question, the unmute; the CLOSED clause of
    `step_voice`), and the doubt it closed on is at least the level. The
    line itself was the turn; the caller marks its row overheard. A CLOSED
    state is handed back. Pure."""
    if state.state == rows.ADDRESSING_CLOSED:
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_CLOSED)
    level = float(_doubt.DOUBT_LINES if doubt_lines is None else doubt_lines)
    shut = _close(state, now=now, reason=rows.ADDRESSING_BY_DOUBT,
                  who=who or state.who, admit=False, run_id=run_id)
    return dataclasses.replace(
        shut, state=dataclasses.replace(shut.state, doubt=max(state.doubt, level),
                                        doubt_at=now),
        overhear=True, doubt_moved=_doubt.MOVED_NOT_FOR_ME)


def step_speaker_drained(
    state: Addressing,
    *,
    now: float,
    run_id: str | None,
    bound_s: float = SPEAKER_REPORT_BOUND_S,
) -> Step:
    """260 AMENDMENT: the Pi says the DEVICE drained. Re-stamp the base.

    **THE ROOM GOES QUIET AFTER THIS PROCESS DOES, AND RYAN'S 103 IS ABOUT
    THE ROOM.** `step_speech_ended` takes the falling edge of the gateway's
    speaking predicate -- the instant the brain stopped handing the socket
    PCM -- and results 267 measured the room draining 1.929 s later, so the
    first turn after a reply missed its 30 s window by 0.754 s that the
    room's own end would have admitted. This step is the room's end, as near
    as the brain can know it: the `speaker_report` frame the body sends once
    the device has finished playing.

    **THE STAMP IS `now` ON THIS GATE'S CLOCK AND NOT THE ROW'S `ts`,
    ALTHOUGH THE RULING NAMES THE ROW'S `ts`, AND THE TWO ARE THE SAME
    INSTANT.** The ruling's point is WHICH EVENT is stamped -- the brain's
    receipt of the report, never the Pi's `frame_ts`, which is another host's
    clock an hour and some seconds away (`body/telemetry.py:speaker_report`,
    trap 3). `Store.append` stamps that receipt as wall-clock text and
    `spoke_at` is CLOCK_MONOTONIC, compared against `window_left`'s `now`;
    subtracting one domain from the other is the two-clock fault this layer
    has already paid for twice (`from_row`'s discarded stamps, and the damper
    aged across two domains, 2026-10-13). So the gate reads its own clock at
    the instant the row is written, which is the same event in the domain the
    arithmetic happens in.

    **IT MOVES A BASE AND IT TRANSITIONS NOTHING**, for `step_speech_ended`'s
    reasons. Five cases refuse and leave the provisional base standing, and
    `base` on the Step says which base the run is on either way, because the
    `body.speaker` row carries that word and a row that could not say whether
    the re-stamp TOOK would be a row recording its own occasion:

      * CLOSED, or no base at all. Nothing is waiting for a reply; there is
        no window to move and this step does not open one.
      * A run the state is not holding. `turn/played.py` argues this at
        length: a per-session slot hands a reply the previous reply's figure
        whenever its own report is missing, which is a silent, cumulative
        error, and there is no nearest-in-time arm here to fall into.
      * A run already re-stamped. The body emits one report per reply from
        two sites (drain and cancel) and a duplicate must not walk the base
        forward; `window_left` subtracts this stamp from a live `now`.
      * Later than `bound_s` past the gateway's drain. The constant's own
        comment sets the three jobs that fix it at 5.0 s.
      * EARLIER than the gateway's drain, which no clock this process reads
        should produce and which would SHORTEN the window if it did. A guard
        against a reading rather than against a scenario: `max()` would have
        hidden it, and a base that can only move forward is a sentence a
        reader can check.
    """
    gateway = rows.ADDRESSING_BASE_GATEWAY
    speaker = rows.ADDRESSING_BASE_SPEAKER
    key = str(run_id) if run_id else None
    #: **BRIEF 904 (c): THE ROOM'S END OF A RUN WHOSE GATEWAY EDGE WAS LOST.**
    #: The mark still names this run, so its falling edge never reached
    #: this machine (`speaking_state`'s refused foreign edge, a socket that
    #: never wrote one), and `inside_window` would believe the robot is
    #: talking for `SPEAKING_HOLD_S` (180 s) after it went quiet: the 12-08
    #: 20:08:00-20:11:33Z gap of 213 s that did not close a 94.344 s window.
    #: The device has drained, so the mark ends here; whether the reply was
    #: heard to its end is not known, so it renews nothing (904 (b)).
    if (key is not None and state.state != rows.ADDRESSING_CLOSED
            and state.speaking_since is not None and state.speaking_run == key):
        ended = step_speech_ended(state, now=now, run_id=key,
                                  line=rows.ADDRESSING_LINE_CUT)
        ended_state = dataclasses.replace(ended.state, speaking_since=None,
                                          speaking_run=None)
        if not state.open and ended_state.spoke_at is not None:
            ended_state = dataclasses.replace(ended_state, spoke_at=now, spoke_run=key,
                                              spoke_base=speaker)
        return Step(state=ended_state, admit=True, why=state.state, base=speaker)
    if (state.state == rows.ADDRESSING_CLOSED or state.spoke_at is None
            or key is None or state.spoke_run != key):
        return Step(state=state, admit=True, why=state.state, base=gateway)
    if state.spoke_base == speaker:
        #: Already the room's end for THIS run, so `speaker` is the honest
        #: word for the duplicate's row: the base it reports is the one in
        #: force, and the refusal is about moving it, not about what it is.
        return Step(state=state, admit=True, why=state.state, base=speaker)
    if now < state.spoke_at or (now - state.spoke_at) > float(bound_s):
        return Step(state=state, admit=True, why=state.state, base=gateway)
    return Step(
        state=dataclasses.replace(state, spoke_at=now, spoke_base=speaker),
        admit=True,
        why=state.state,
        base=speaker,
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
    """The closes nothing says out loud: decay, departure, mute, silence,
    and -- since 271 -- an OPEN conversation nobody answered.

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
        #: **643: THE ABSENCE CLOCK RUNS IN CLOSED TOO**, still with no row:
        #: `absent_for` is how the gate learns the room has emptied, and the
        #: robot's own question (520) waits on that event whatever state the
        #: conversation is in (`GateStack._note_room_left`).
        if not present and state.absent_since is None:
            state = dataclasses.replace(state, absent_since=now)
        elif present and state.absent_since is not None:
            state = dataclasses.replace(state, absent_since=None)
        return Step(state=state, admit=True, why=rows.ADDRESSING_WHY_CLOSED)

    #: RYAN'S HAND, AND IT STAYS IMMEDIATE. 103 is about the room's readings
    #: being noisy; a mute is a person pressing a button and there is nothing
    #: noisy about it.
    if muted:
        return _close(state, now=now, reason=rows.ADDRESSING_BY_MUTE)

    #: **260: THE ABSENCE CLOCK, AND IT TICKS WHETHER OR NOT IT CLOSES.** The
    #: first absent tick starts it, any present tick clears it, and only
    #: `REPLY_WINDOW_S` of CONTINUOUS absence is a departure. This is the only
    #: branch that changes `state` without closing, which is also why it is
    #: written before the window test: the clock has to advance on a tick
    #: that the window then refuses to close on, or a gap that straddles the
    #: window would restart its own timer for ever.
    if not present:
        started = now if state.absent_since is None else state.absent_since
        waiting = dataclasses.replace(state, absent_since=started)
        #: 296: `ABSENCE_HYSTERESIS_S` and no longer `REPLY_WINDOW_S`. The
        #: two were one figure because 260's reading made them equal, not
        #: because one is the other; sizing the reply window from his reply
        #: gaps must not re-size a clock sized against perception's re-keys.
        if (now - started) >= ABSENCE_HYSTERESIS_S and not waiting.inside_window(now):
            #: THE DECIDING QUANTITY TRAVELS ONTO THE ROW. `absent_for` is
            #: the same accessor `/health` derives its figure from, called on
            #: the state the decision was made from, so the row cannot
            #: disagree with the reason it was written for. Results 266: this
            #: was on 0 of 313 rows and a departure could not be read back
            #: for how long the person had been gone.
            return _close(waiting, now=now,
                          reason=rows.ADDRESSING_BY_DEPARTURE,
                          absent_for_s=waiting.absent_for(now))
        #: Absent, but not for long enough -- or inside the window, where
        #: decision 103 says nothing closes. The state travels so the next
        #: tick can tell a 1 s gap from a 31 s one.
        return Step(state=waiting, admit=True, why=waiting.state)
    if state.absent_since is not None:
        #: PRESENT AGAIN: the clock is cleared rather than left to expire,
        #: because nine leaves and twelve re-key enters in fifteen minutes
        #: (results 259 §3.2) would otherwise accumulate into a departure
        #: from a room he never left.
        state = dataclasses.replace(state, absent_since=None)

    left = state.window_left(now)
    if left is not None and left <= 0.0:
        return _close(state, now=now, reason=rows.ADDRESSING_BY_SILENCE)

    #: **260 / DECISION 103: "gaze dropping should only matter after this
    #: duration".** Decay closes only once the robot's own speech has been
    #: over for the whole window. With `spoke_at` None -- he spoke and the
    #: robot has not finished answering -- `inside_window` is False but the
    #: window never ran, so the explicit `spoke_at is not None` is what keeps
    #: decay from closing a conversation the robot has not yet answered.
    if (
        state.open
        and best_f is not None
        and follow_f is not None
        and best_f < follow_f
        and state.spoke_at is not None
        and not state.inside_window(now)
    ):
        return _close(state, now=now, reason=rows.ADDRESSING_BY_DECAY)

    #: **271 / DECISION 104 (b): AN OPEN CONVERSATION CLOSES BY ITS OWN
    #: SILENCE.** His "Yes." to closing 30 s after the robot's last speech
    #: with no reply. Before 271 an OPEN state closed only on gaze decay, a
    #: departure, the mute or a dismissal -- say the name once and a silent
    #: room kept it answering unaddressed speech indefinitely.
    #:
    #: **IT SITS BELOW DECAY ON PURPOSE, AND THE ORDER IS LOAD-BEARING.**
    #: This predicate is strictly weaker than decay's -- decay is this plus
    #: a gaze figure under the band -- so putting it ABOVE would make
    #: `ADDRESSING_BY_DECAY` unreachable for the only state that can produce
    #: it, deleting a reason from the publish read while every test still
    #: passed. Below, the specific cause keeps its word and this one takes
    #: the rest, which is what "one close per tick and the order is the
    #: precedence" means at the top of this function.
    #:
    #: **"WITH NO REPLY" IS CARRIED BY `spoke_at`, NOT BY A SECOND CLOCK.**
    #: A turn of his inside the window is answered by the robot, and that
    #: answer re-stamps `spoke_at`; so a window that has run out IS a window
    #: nothing arrived in. `inside_window` is reused rather than widened,
    #: per the same contract `window_left`'s docstring states.
    if state.open and state.spoke_at is not None and not state.inside_window(now):
        return _close(state, now=now, reason=rows.ADDRESSING_BY_UNANSWERED)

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
    run_id: str | None = None,
) -> Step:
    opened = Addressing(
        state=rows.ADDRESSING_OPEN,
        who=who,
        since=now,
        opened_by=reason,
        token=token,
        overheard=0,
        spoke_at=None,
        #: 843: every open leaves `his` -- his lines until the robot replies
        #: are his turn.
        renewal=rows.ADDRESSING_RENEWAL_HIS,
        #: 296: THE ROBOT'S MOUTH DOES NOT STOP BECAUSE THE CONVERSATION
        #: RE-OPENED. He can say the name over the robot's own sentence --
        #: that is what a barge-in IS -- and dropping the mark here would
        #: hand the next tick a window it thinks has already run.
        speaking_since=state.speaking_since,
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
            run_id=run_id,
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
    spoke_base: str | None = None,
    who_source: str | None = None,
) -> Step:
    #: `spoke_base` IS NOT DEFAULTED FROM `spoke_at`. Every caller that
    #: passes a stamp passes its kind beside it, because the pair's whole
    #: contract is "None if and only if there is no base", and a default
    #: computed here would make a caller that forgot one look exactly like a
    #: caller that meant the other.
    opening = Addressing(
        state=rows.ADDRESSING_OPENING,
        who=who,
        since=now,
        opened_by=reason,
        token=None,
        overheard=0,
        spoke_at=spoke_at,
        spoke_base=spoke_base,
        #: 296, for `_open`'s reason: the mark belongs to the audio, not to
        #: the episode this transition starts.
        speaking_since=state.speaking_since,
    )
    return Step(
        state=opening,
        transition=Transition(
            frm=state.state,
            to=rows.ADDRESSING_OPENING,
            reason=reason,
            who=who,
            overheard=state.overheard,
            who_source=who_source,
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
    token: str | None = None,
    absent_for_s: float | None = None,
    run_id: str | None = None,
) -> Step:
    """A close KEEPS the overheard count on the row and resets it on the state.

    `admit` is True for a dismissal (the utterance that dismissed the robot is
    his turn and belongs in his transcript; what it buys is the withdrawal, not
    a deletion) and irrelevant to the clock-driven closes, which judge no
    utterance.

    `token` is 260 AMENDMENT 2's: "Not now, Reachy." carries a wake name AND a
    dismissal, and the row has to be able to say so. Without it the one
    utterance in the census that holds both would be indistinguishable on the
    surface from a dismissal that named nobody -- and that difference is the
    whole subject of the amendment. None on every clock-driven close, which
    judges no utterance and therefore saw no name.
    """
    shut = closed(now)
    return Step(
        state=shut,
        transition=Transition(
            frm=state.state,
            to=rows.ADDRESSING_CLOSED,
            reason=reason,
            who=who if who is not None else state.who,
            token=token,
            chars=chars,
            roster=roster,
            overheard=state.overheard,
            absent_for_s=absent_for_s,
            run_id=run_id,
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
    #: **260: AND THE ABSENCE CLOCK IS DROPPED FOR `spoke_at`'S REASON,
    #: STATED ONCE MORE BECAUSE IT IS THE OPPOSITE OF WHAT IT LOOKS LIKE.**
    #: `absent_since` is CLOCK_MONOTONIC, so a stamp from a previous boot is
    #: not an older reading of this clock but a reading of a different one,
    #: and `now - that` is a number with no meaning. A restored state reads
    #: PRESENT, so the first absent tick after a restart starts a fresh
    #: 30 s clock instead of inheriting one that might fire immediately --
    #: which is the detection-gap close this brief exists to stop, wearing a
    #: restart as a disguise.
    absent_since = None
    #: **AND SO ARE THE BASE'S TWO COMPANIONS**, by construction rather than
    #: by a line: `spoke_run` and `spoke_base` are left at their defaults
    #: because `spoke_at` above is, and the trio's contract is that
    #: `spoke_base` is None if and only if `spoke_at` is. A restored state
    #: holding a run id for a base it no longer has would be a report from
    #: the next boot's body re-stamping a window that does not exist.
    #:
    #: **296: `speaking_since` IS DROPPED THE SAME WAY AND FOR THE SAME
    #: REASON.** It is CLOCK_MONOTONIC, and a restored mark would suspend
    #: the reply window of the boot that read it -- for up to
    #: `SPEAKING_HOLD_S` on a stamp from a process whose mouth is not even
    #: connected. A restored state reads NOT SPEAKING.
    return Addressing(
        state=state,
        absent_since=absent_since,
        who=str(who) if isinstance(who, str) and who else None,
        since=since,
        opened_by=str(opened_by) if isinstance(opened_by, str) and opened_by else None,
        token=str(token) if isinstance(token, str) and token else None,
        overheard=overheard,
        spoke_at=spoke_at,
    )
