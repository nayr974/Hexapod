"""TASK 158 D3: "is it worth raising now", asked at the one site L4 job 1 runs.

Brief 158 step 5. Before every words call for a rung 4 or 5 the decision engine
is asked whether the robot should `raise` this want now, `hold` it for later or
`drop` it for today; above `BRAIN_DECIDE_WORTH_MIN_P` the answer decides, below
it the call runs exactly as today.

**FOUR THINGS ARE THE SAME ANSWER, AND THAT IS THE DESIGN.** The knob off, no
client configured, a call that failed, and an answer under the floor all leave
the robot on the path it walks today. Only the last three write a row; the knob
off writes nothing and opens no socket, because a question nobody asked is not
a sample and a row for it would make the fallback count unreadable.

**`hold` IS THE OPTION THAT NEEDED A CONTRACT CHANGE.** `Moment.hold_candidate`
takes a CANDIDATE and `perform` takes a `Mapping`; `tick` built the decision
dicts and discarded the candidate objects. The candidate now travels ON the
decision (`moment.py`'s `_decide`, with the row-safety argument at the line),
which is what makes `hold` reachable here. Where it is NOT reachable -- an
obligation, which bypasses the queue by design, or a decision carrying no
candidate -- the hold is NOT quietly served as a drop: the call runs as today
and the row records `chosen: hold` with `consumed: false`, so a hold that could
not be honoured is counted rather than converted into the one outcome that
cannot be undone.

**A HELD CANDIDATE COMES BACK WITHOUT ITS `meta`, AND THAT IS NOT D3's BUG.**
`Candidate.as_row` (`mind/candidates.py:238`) writes source, target, value,
rung, shelf life, obligation and `why` -- no `meta` -- so `from_row` rebuilds a
candidate with `meta={}` and the flushed decision carries no `subject`, no
`origin` and NO `agenda_id`. Two consequences, measured here rather than
guessed: D3's state on a re-offered want reads `unknown` for the two fields the
brief names, and a consumed `drop` on one cannot be honoured (it is counted in
`unhonoured` and the call runs, never silently turned into something else).
It also means the EXISTING path loses the agenda join on exactly the items that
waited -- `perform` passes `agenda_id=""` to `l4.words` for every held agenda
candidate, which predates this task. It is not repaired here because the fix
puts the item's subject and his roster key into `state.social.moment`, which
`Moment.describe` persists under the `social` source, and that source's rule is
kinds, times and counts. Recorded in results 158 as a finding with that tension
stated, and pinned by a test so nobody reads the `unknown` as a bug in D3.

**`drop` IS THE AGENDA'S OWN SAME-DAY DECLINE, not a second mechanism.**
`agenda.mark_raised` under the SAME ident `agenda.due` checks with
`spent_today` -- `str(row["id"] or item.ident())`, the expression
`to_candidate` already uses for `agenda_id`. A private "dropped" set here would
be a second place the rule lives, and the first time the two disagreed the item
would come back the same evening.

**NO TEXT OF RYAN'S IS IN THE STATE.** The subject is the faculty's own word
for what it wants to raise and the origin is which faculty wanted it; the rest
is an openness band, a conversation state word and a number of seconds. His
transcript is not here, the row keeps lengths (`decision.rows` refuses a
`state` key by name), and the target -- which IS his roster key -- is
deliberately left out.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from .. import row_keys as rk
from ..decision import client as dclient
from ..decision import rows as drows
from ..decision.inert import inert_rows
from ..decision.questions import (
    DEFAULT_MIN_P,
    RESPONSE,
    RESPONSE_TO_VERDICT,
    WORTH,
    WORTH_DROP,
    WORTH_HOLD,
    WORTH_RAISE,
    consume,
    knob_on,
)

log = logging.getLogger("brain.social.decide")

WRITER = "brain.social.decide"

#: The knobs, in the ALLOWLIST form (`questions.knob_on`): a typo leaves D3 off,
#: which is the safe direction. Named here rather than in `app.py` so the knob
#: and the thing it gates are read in one file.
KNOB_WORTH = "BRAIN_DECIDE_WORTH"
KNOB_WORTH_MIN_P = "BRAIN_DECIDE_WORTH_MIN_P"

#: `live_answer` where D3 held or dropped: the call never ran, so there is no
#: live answer to compare the engine's against. The brief names this word, and a
#: reader of the rows must be able to tell "the live path said nothing" from
#: "the live path was never asked".
LIVE_NOT_RUN = "not_run"

#: What the words job reported, as the four words the brief asks `live_answer`
#: to carry. A MAPPING and not a chain of `if`s: `l4.words` can return `capped`
#: or any of E2's five refusals, and every one of them means the robot did not
#: speak for a reason that is not silence by choice -- which is `aborted`, the
#: default below. Spelled as data so a new refusal in `l4` lands in the right
#: bucket without this file knowing its name.
LIVE_SPOKE = "spoke"
LIVE_STAY_SILENT = "stay_silent"
LIVE_LOWER_RUNG = "lower_rung"
LIVE_ABORTED = "aborted"
_LIVE_FOR_REASON: Mapping[str, str] = {
    "": LIVE_SPOKE,
    "stay_silent": LIVE_STAY_SILENT,
    "instead": LIVE_LOWER_RUNG,
    #: BRIEF 774: a check line it said first is a line spoken.
    "first": LIVE_SPOKE,
}
LIVE_ANSWERS: tuple[str, ...] = (
    LIVE_SPOKE, LIVE_STAY_SILENT, LIVE_LOWER_RUNG, LIVE_ABORTED, LIVE_NOT_RUN,
)

#: Said where the producer carries none, rather than left blank: a reader of the
#: rows can then tell a curiosity (which has no subject by construction) from an
#: agenda item whose subject failed to travel.
UNKNOWN = "unknown"


def live_answer_for(said: Mapping[str, Any]) -> str:
    """The words job's outcome as one of the brief's four words.

    `spoke` is the run's OWN terminal and not the submission's, the same test
    `perform` makes for the act row's `delivered`: a turn that was admitted and
    then aborted is `aborted`, because the question D3 is being scored against
    is whether the robot should have opened its mouth, not whether a request
    was accepted.
    """
    reason = str(said.get("reason") or "")
    if reason == "" and said.get("admitted") is not True:
        #: Admitted false with no reason is not a success with a missing field;
        #: it is a run that produced nothing and named nothing.
        return LIVE_ABORTED
    return _LIVE_FOR_REASON.get(reason, LIVE_ABORTED)


def worth_state(*, subject: str, origin: str, openness: str,
                conversation: str, since_turn_s: float | None) -> str:
    """The D3 state, in the five readings the brief names and nothing else.

    EVERY FIELD IS PRINTED, including the ones that are unknown, because a state
    whose shape changes with what happened to be readable gives the engine a
    different question on a quiet tick than on a busy one -- and the rows would
    then not be one population. An unreadable reading is the word `unknown`.
    """
    seconds = (UNKNOWN if since_turn_s is None
               else f"{max(0.0, float(since_turn_s)):.0f}")
    return "\n".join((
        f"What the robot could raise: {subject or UNKNOWN}",
        f"Which part of the robot wants to raise it: {origin or UNKNOWN}",
        f"How open the moment looks: {openness or UNKNOWN}",
        f"The conversation right now: {conversation or UNKNOWN}",
        f"Seconds since the person last finished speaking: {seconds}",
    ))


@dataclass(frozen=True)
class Consulted:
    """One D3 consultation: what the engine said and whether it decides.

    `action` is what the caller should DO and is always one of the three
    options: it is `raise` whenever today's path should run, whatever the
    reason, so a caller cannot forget one of the four ways that happens.
    `consumed` says whether the engine's answer is what put it there.
    """

    action: str
    chosen: str | None
    consumed: bool
    min_p: float
    probs: Mapping[str, float] | None = None
    latency_ms: int | None = None
    state_chars: int | None = None
    fallback: bool = False
    fallback_reason: str | None = None


class WorthDecider:
    """D3's consumer. Asks, applies, and records -- in that order, three calls.

    THREE CALLS AND NOT ONE because `live_answer` is only knowable after the
    words call has run, and a row written before it would carry the engine's
    answer with no live answer to score it against, which is the one column H4
    reads. `record` is the last of the three INSIDE THIS CLASS, on every branch.

    **AT THE CALL SITE IT IS NOT, AND THE SENTENCE THAT USED TO STAND HERE
    READ AS A GUARANTEE.** `perform.py:158` calls `ask` -- which moves `asked`
    (`:263`) and `consumed` (`:305`) -- then `perform.py:182` awaits
    `l4.words` UNWRAPPED, and the row is written only afterwards at
    `perform.py:202`. (Those five numbers are gx10-1's finding with the line
    numbers RE-READ on the merged tree: task 166 made `ask` a coroutine and
    added comment to both files, so every line it cited had moved by the time
    the two commits met. The finding is unchanged; a citation that survives a
    rebase unread is the stale-citation fault with a renumber as its cause.)
    A raise out of `l4.words` propagates past all of
    that to `moment.py:2205-2208`, which logs it and drops it, so the counters
    have moved and NO ROW EXISTS for the ask. Closing that is `perform.py`'s
    error handling, not this docstring's; it is recorded here because a reader
    of this class cannot otherwise see it.

    **AND `asked` IS NOT A DENOMINATOR FOR `rows`**, in either direction. The
    state-build failure path (`:256-262`) returns a `malformed` `Consulted`
    BEFORE `asked += 1` at `:263`, so a row can exist with no ask counted; and
    the hole above means an ask can be counted with no row. `rows` is counted
    on itself for exactly that reason, and the pair is read as two numbers
    rather than a ratio.
    """

    def __init__(self, *, client: Any, get: Any, store: Any, moment: Any) -> None:
        self._client = client
        self._get = get
        self._store = store
        self._moment = moment
        #: Counters, for `/health` and the census: asked but not consumed is the
        #: shadow sample, and the two outcomes are counted apart because a `hold`
        #: and a `drop` cost the robot very different things.
        self.asked = 0
        self.consumed = 0
        self.held = 0
        self.dropped = 0
        self.unhonoured = 0
        self.rows = 0
        self.fallbacks: dict[str, int] = {}

    # ---- the knob and the floor --------------------------------------

    def on(self) -> bool:
        """`BRAIN_DECIDE_WORTH`, read LIVE at the moment of use.

        Read here and not captured at construction, for `_speech_enabled`'s
        reason: this path's one irreversible act is speaking to Ryan, and a knob
        somebody set an hour ago is the last thing that should decide it.
        """
        try:
            return knob_on(self._get, KNOB_WORTH)
        except Exception:  # noqa: BLE001 - an unreadable knob is an off knob
            log.warning("decide: the worth knob could not be read", exc_info=True)
            return False

    def min_p(self) -> float:
        """`BRAIN_DECIDE_WORTH_MIN_P`, defaulting to the brief's 0.8."""
        return read_floor(self._get, KNOB_WORTH_MIN_P, DEFAULT_MIN_P[WORTH.kind])

    # ---- ask ---------------------------------------------------------

    async def ask(self, decision: Mapping[str, Any]) -> Consulted | None:
        """Put D3 to the engine. None means the knob is off: no call, no row.

        NEVER RAISES. Every caller is on the act path and an exception here
        would turn an opinion into a silence Ryan would notice.

        **ASYNC FROM TASK 166, BECAUSE ITS ONE CALLER IS A COROUTINE.**
        `perform._words` is `async def`, so this seam can wait properly: the
        socket work runs in the client's worker and the loop waits with a TOTAL
        deadline instead of sitting inside a read. Before 166 this was a
        synchronous `urllib` call made from the event loop, stalling the turn in
        flight, the voice gateway and every HTTP route for the length of it.
        """
        if not self.on():
            return None
        floor = self.min_p()
        try:
            #: BRIEF 522: on a worker thread -- `_conversation` reads the
            #: scene row, and `ask` runs on the loop in `perform`, outside
            #: the read-ahead's `serving()`.
            state = await asyncio.to_thread(self._state, decision)
        except Exception:  # noqa: BLE001 - an unreadable state is a fallback
            log.warning("decide: the worth state could not be built", exc_info=True)
            return Consulted(action=WORTH_RAISE, chosen=None, consumed=False,
                             min_p=floor, fallback=True,
                             fallback_reason=dclient.REASON_MALFORMED)
        self.asked += 1
        if self._client is None:
            #: The knob is ON and there is no client: a configuration fault, and
            #: it gets a row with a reason rather than a silent pass-through, so
            #: "D3 is armed" and "D3 is answering" are different readings.
            self._note(dclient.REASON_NOT_CONFIGURED)
            return Consulted(action=WORTH_RAISE, chosen=None, consumed=False,
                             min_p=floor, state_chars=len(state), fallback=True,
                             fallback_reason=dclient.REASON_NOT_CONFIGURED)

        #: **THE REASON COMES FROM THE CLIENT'S OWN COUNTER DELTA**, not from a
        #: second guess here. `decide` returns None for six different reasons and
        #: notes exactly one of them on itself; reading the delta across the call
        #: is the same move the migration follower makes -- count the outcome the
        #: owner recorded, never re-derive it from what was attempted.
        before = dict(self._client.fallbacks)
        try:
            answer = await self._client.decide_async(state, WORTH)
        except Exception:  # noqa: BLE001 - the client promises not to, in writing
            log.warning("decide: the client raised", exc_info=True)
            self._note(dclient.REASON_MALFORMED)
            return Consulted(action=WORTH_RAISE, chosen=None, consumed=False,
                             min_p=floor, state_chars=len(state), fallback=True,
                             fallback_reason=dclient.REASON_MALFORMED)
        if answer is None:
            reason = _moved(before, self._client.fallbacks)
            self._note(reason)
            return Consulted(action=WORTH_RAISE, chosen=None, consumed=False,
                             min_p=floor, state_chars=len(state), fallback=True,
                             fallback_reason=reason)

        chosen = consume(answer, min_p=floor)
        #: A CLEARED `raise` IS CONSUMED. Its effect is today's path either way,
        #: which is what makes it the safe option to name -- but the engine DID
        #: decide, and H4's consumed share would otherwise count only the two
        #: answers that suppress and read as though the engine rarely clears the
        #: floor. The effect is in `action`; the record is in `consumed`.
        if chosen is None:
            return Consulted(action=WORTH_RAISE, chosen=answer.chosen,
                             consumed=False, min_p=floor, probs=answer.probs,
                             latency_ms=answer.latency_ms,
                             state_chars=answer.state_chars)
        self.consumed += 1
        return Consulted(action=chosen, chosen=chosen, consumed=True,
                         min_p=floor, probs=answer.probs,
                         latency_ms=answer.latency_ms,
                         state_chars=answer.state_chars)

    # ---- apply -------------------------------------------------------

    def apply(self, consulted: Consulted,
              decision: Mapping[str, Any], *, at: float) -> Consulted:
        """Carry out a consumed `hold` or `drop`. Returns what actually happened.

        **A HOLD OR A DROP THAT COULD NOT BE CARRIED OUT COMES BACK AS A
        `raise` WITH `consumed` FALSE**, never as the other one. The returned
        `Consulted` still carries `chosen`, so the row says the engine asked for
        a hold and the hold did not happen -- which is a count somebody can read
        -- rather than recording a decision that was not taken.
        """
        if consulted.action == WORTH_HOLD:
            if self._hold(decision):
                self.held += 1
                return consulted
        elif consulted.action == WORTH_DROP:
            if self._drop(decision, at=at):
                self.dropped += 1
                return consulted
        else:
            return consulted
        self.unhonoured += 1
        self.consumed -= 1
        return replace(consulted, action=WORTH_RAISE, consumed=False)

    def _hold(self, decision: Mapping[str, Any]) -> bool:
        candidate = decision.get("candidate")
        if candidate is None:
            log.warning("decide: a consumed hold with no candidate on the decision")
            return False
        try:
            #: False for an OBLIGATION, which bypasses the queue by design
            #: (`hold_candidate`'s own docstring: a promise held behind four
            #: curiosities quietly becomes a lie). Not an error, and not a drop.
            return bool(self._moment.hold_candidate(candidate))
        except Exception:  # noqa: BLE001 - a failed hold is the live path
            log.warning("decide: holding the candidate raised", exc_info=True)
            return False

    def _drop(self, decision: Mapping[str, Any], *, at: float) -> bool:
        ident = str(decision.get("agenda_id") or "")
        if not ident:
            #: Only an agenda item can be dropped for the day, because the
            #: same-day decline is the AGENDA's rule and a curiosity or a rhythm
            #: candidate has no row to mark. Nothing is invented here.
            log.info("decide: a consumed drop on a decision with no agenda id")
            return False
        from mind import agenda

        try:
            state = agenda.load(self._store)
            agenda.mark_raised(state, ident, now=float(at))
            saved = bool(agenda.save(self._store, state))
            #: **THE RAISE LEAVES A ROW (197 step 3), AND ONLY ON A SAVE.**
            #: `mark_raised` is pure state by design, so the row is written
            #: here, where the store is -- and AFTER the save, so a raise that
            #: failed to persist leaves no record claiming it happened. The
            #: row carries a `ref`, never the ident: `Item.ident()` is
            #: `origin:target:slug(subject)[:48]` and is the subject in words.
            if saved:
                #: TASK 213 item 3: `EVENT_DECLINED`, not `EVENT_RAISED`. This
                #: path is the engine saying DON'T, and it wrote the raise event
                #: for as long as that event existed -- so `agenda.raised` has
                #: always counted declines and never a raise. `mark_raised`
                #: above is still the right primitive: its map is a spent-today
                #: marker and a decline does spend the item's turn. Only the
                #: ledger event's name was wrong.
                agenda.log_lifecycle(self._store, agenda.EVENT_DECLINED,
                                     ident=ident, now=float(at))
            return saved
        except Exception:  # noqa: BLE001 - a failed drop is the live path
            log.warning("decide: the agenda item could not be declined",
                        exc_info=True)
            return False

    # ---- record ------------------------------------------------------

    def record(self, consulted: Consulted, *, live_answer: str,
               at: float, run_id: Any = None) -> dict[str, Any] | None:
        """Write the `social.decision` row. Always last, on every branch."""
        try:
            row = drows.decision_row(
                kind=WORTH.kind, options=WORTH.options, probs=consulted.probs,
                chosen=consulted.chosen, live_answer=live_answer,
                consumed=consulted.consumed, min_p=consulted.min_p, ts=float(at),
                fallback=consulted.fallback,
                fallback_reason=consulted.fallback_reason,
                latency_ms=consulted.latency_ms,
                state_chars=consulted.state_chars,
                run_id=(str(run_id) if run_id else None))
        except Exception:  # noqa: BLE001 - a row never costs the act
            log.warning("decide: the decision row could not be built", exc_info=True)
            return None
        try:
            self._store.append("ledger", {"source": rk.DECISION_SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001 - a row never costs the act
            log.warning("decide: the decision row failed", exc_info=True)
            return row
        self.rows += 1
        self._inert_rows(at=float(at))
        return row

    def _inert_rows(self, *, at: float) -> None:
        """255 step 4: one row per floor that has just gone quiet for good.

        Here rather than inside the watch because the watch has no store and
        must not grow one. Directly after the decision row, on the branch that
        wrote one, so a spell's row and the decision that completed it land
        together.
        """
        inert_rows(self._store, writer=WRITER, event=rk.FLOOR_INERT_EVENT,
                   source=rk.DECISION_SOURCE, at=at)

    # ---- the state ---------------------------------------------------

    def _state(self, decision: Mapping[str, Any]) -> str:
        conversation, since = self._conversation()
        return worth_state(
            subject=str(decision.get("subject") or ""),
            origin=str(decision.get("origin") or ""),
            openness=self._openness(),
            conversation=conversation, since_turn_s=since)

    def _openness(self) -> str:
        """`Moment.openness`, the live attribute, and NOT `decision["openness"]`.

        **A GATE DECISION CARRIES NO `openness` KEY.** Measured on a real
        `Gate.decide` dict (26 keys: `welcome`, `benefit`, `intrude`, `drive`,
        `gain`, … and no openness), which is also why `perform.rows_act`'s
        `decision.get("openness")` has been writing `""` onto every remark act
        row -- a separate finding, recorded in results 158 rather than repaired
        here. Reading it off the decision would have given the engine the word
        `unknown` on every call, and the state would have looked fine.
        """
        try:
            return str(getattr(self._moment, "openness", "") or "")
        except Exception:  # noqa: BLE001 - an unreadable openness is unknown
            return ""

    def _conversation(self) -> tuple[str, float | None]:
        """The scene row's conversation state and its seconds-since reading.

        READ HERE AND NOT PASSED IN: the decision was made earlier in the tick
        and the question is about NOW. An unreadable row is `unknown` and None,
        which `worth_state` prints, rather than a zero that would read to the
        engine as "he has only just stopped talking".
        """
        from . import rows as srows

        try:
            stored = self._store.get("state", srows.SCENE_STATE)
        except Exception:  # noqa: BLE001 - an unreadable scene is unknown
            return "", None
        #: **THE PAYLOAD IS UNDER `json`**, as `MomentTask._scene` reads it: a keyed
        #: `state` row carries the store's own columns beside it, and the first
        #: version of this method read `conversation` off the ROW and would have
        #: found `unknown` on every tick -- a reader guessing a writer's shape, with
        #: a convincing blank as the only symptom.
        payload = (stored or {}).get("json") if isinstance(stored, Mapping) else None
        block = payload.get("conversation") if isinstance(payload, Mapping) else None
        if not isinstance(block, Mapping):
            return "", None
        since = block.get("since_last_turn_end_s")
        return (str(block.get("state") or ""),
                float(since) if isinstance(since, (int, float))
                and not isinstance(since, bool) else None)

    def _note(self, reason: str) -> None:
        self.fallbacks[reason] = self.fallbacks.get(reason, 0) + 1

    def describe(self) -> dict[str, Any]:
        """The counts, for `/health`'s social block. Numbers only.

        REACHED BY `MomentTask.describe()` UNDER `"worth"`, which is what makes
        the sentence above true. It was not until 2026-10-13: this method had
        no caller in the tree while its docstring named `/health`, so the
        counters were written, correct and readable nowhere -- a docstring that
        answers "is this readable" with a yes, the fault `/health`'s social
        block was itself built to fix.
        """
        return {"asked": self.asked, "consumed": self.consumed,
                "held": self.held, "dropped": self.dropped,
                "unhonoured": self.unhonoured, "rows": self.rows,
                "fallbacks": dict(self.fallbacks)}


# ===================================== D1, addressed: BUILT, WITH NO CONSUMER

#: **THESE TWO NAMES HAVE NO READER AND THAT IS DELIBERATE.** RYAN-DECISIONS 61,
#: his words: "sounds good, we can start without 'is he talking to me' until we
#: do some baseline measurements". D1's question, its option vocabulary and its
#: one-sided suppression rule are built (`decision/questions.py`'s `ADDRESSED`
#: and `ADDRESSED_SUPPRESSING`, with `consume(allowed=...)` as the only way to
#: spend them), and the consumer at the turn path is not. The knob names live
#: here so gx10-1's `brain.env` and the results file have one spelling to use,
#: and so the thing that is missing is a CONSUMER rather than a name.
#:
#: Recorded as UNREACHABLE and not as implemented (the rule-that-cannot-be-
#: exercised rule), and pinned by a test that asserts nothing reads them -- which
#: goes red the day a consumer lands, which is the day this comment is wrong.
KNOB_ADDRESSED = "BRAIN_DECIDE_ADDRESSED"
KNOB_ADDRESSED_MIN_P = "BRAIN_DECIDE_ADDRESSED_MIN_P"

#: Every knob brief 158 step 8 names, in the order the questions are armed in.
#: A reader of the results file, and gx10-1's step line, work from this tuple
#: rather than from six strings typed in six places. `WIRED` is the subset a
#: consumer actually reads, so "declared" and "live" are two readings and not
#: one list somebody has to check against the source.
KNOBS: tuple[str, ...] = (
    "BRAIN_DECIDE_WORTH", "BRAIN_DECIDE_WORTH_MIN_P",
    "BRAIN_DECIDE_RESPONSE", "BRAIN_DECIDE_RESPONSE_MIN_P",
    KNOB_ADDRESSED, KNOB_ADDRESSED_MIN_P,
)
WIRED_KNOBS: tuple[str, ...] = (
    "BRAIN_DECIDE_WORTH", "BRAIN_DECIDE_WORTH_MIN_P",
    "BRAIN_DECIDE_RESPONSE", "BRAIN_DECIDE_RESPONSE_MIN_P",
)


# ======================================================= D2, the response class

KNOB_RESPONSE = "BRAIN_DECIDE_RESPONSE"
KNOB_RESPONSE_MIN_P = "BRAIN_DECIDE_RESPONSE_MIN_P"

#: How many of the session's newest user turns are fetched before the window is
#: applied. The window is `OUTCOME_WINDOW_S` and a person cannot say more than a
#: handful of things inside one; 20 is far above that and bounds the read so a
#: long session never walks its whole history. The read PRINTS what it found
#: (`utterances_seen`) so an empty window announces itself rather than reading
#: as "he said nothing".
RESPONSE_TURN_LOOKBACK = 20


def response_state(*, kind: str, rung: int, utterance: str) -> str:
    """D2's state: the act kind and rung, and the person's own words.

    **THIS IS THE ONE STATE THAT CARRIES HIS SPEECH**, and it goes to the engine
    and nowhere else: `decision.rows` refuses a `state` key by name, so the row
    keeps `state_chars` and the utterance exists in this process for the length
    of one call. The brief says so in step 6 -- the whole question is whether the
    person engaged with what the robot said, which cannot be asked of a length.
    """
    return "\n".join((
        f"What the robot did: {kind or UNKNOWN} (rung {int(rung)})",
        f"What the person then said: {utterance}",
    ))


def response_window_read(session_id: str, lookback: int = RESPONSE_TURN_LOOKBACK,
                         ) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """BRIEF 557c: `first_utterance_in_window`'s one `query`, as `(args,
    kwargs)`. Its window is applied in Python, so the call is fixed by the
    session alone: the answerer holds exactly this in the social moment's
    read-ahead at construction (`bid.Answerer`), and a reply window closing
    for the first time after boot is answered off the loop.

    BRIEF 571: THE REPLY POPULATION, `mind.cooling`'s, NOT A PAIR OF ITS OWN.
    Until 571 this read `source IN ('voice','web')` and his reply filed as
    overheard was a silent window. The filter stays IN SQL, for the lookback's
    reason (`first_utterance_in_window`): the robot's own rows must not eat the
    bound; who replied is still `cooling.first_reply`'s, on these rows."""
    from mind import cooling

    return ("turns",), {"where": {"session_id": session_id, "role": cooling.REPLY_ROLE,
                                  "source": list(cooling.REPLY_SOURCES)},
                        "order": "id desc", "limit": int(lookback)}


def response_own_read(session_id: str) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """BRIEF 571: the robot's own last lines on the session, for the
    heard-back test (`cooling.heard_back`): read only when room speech is in
    the window, and held ahead beside the window's read (`bid.Answerer`)."""
    from mind import cooling

    return ("turns",), {"where": {"session_id": session_id, "role": cooling.ROBOT_ROLE},
                        "order": "id desc", "limit": cooling.OWN_LINES}


def first_utterance_in_window(store: Any, *, session_id: str, after_ts: str,
                              window_s: float, spoken: bool = False,
                              lookback: int = RESPONSE_TURN_LOOKBACK) -> tuple[str, int]:
    """The person's first words inside the act's response window, and the DENOMINATOR.

    **THE WINDOW IS APPLIED IN PYTHON, NOT IN SQL**, deliberately. This store's
    `ts` is ISO text and three different ways of writing a bound against it have
    each cost this repository a wrong answer: a `datetime('now')` space against
    the column's `T` (too few), an epoch integer against text (everything), and
    a trailing `Z` dropping the boundary second (one short). A bounded read by
    `session_id` and `role` plus a parse here cannot fail any of those ways.

    RETURNS THE COUNT IT LOOKED AT BESIDE THE ANSWER, because `""` from "he said
    nothing in the window" and `""` from "this read is blind" are the same value
    and mean opposite things -- the convincing-zero rule. A caller with a zero
    denominator does not ask the engine.

    **AND THE PERSON'S WORDS ARE THE PERSON'S** (task 220). This read is the one
    place in the tree where a `role='user'` row becomes the sentence "What the
    person then said: ..." in front of the engine, and `role='user'` is NOT his:
    the social layer's own remark is such a row (migration 0020) and so are the
    presence greeting and the two proposer turns (task 163). **BRIEF 571: WHO
    REPLIED IS `mind.cooling.first_reply`'s**, the one decision every reader of
    take-up goes through: his channels or room speech inside the window, never
    the robot's own rows and never its own speech heard back. Room speech only
    when the act was `spoken` (571 (a)): a frame's window is his channels. Ties are broken
    by row id there (`turns.ts` is millisecond text and the read is newest
    first), so the first is the first.
    """
    from mind import cooling

    try:
        args, kwargs = response_window_read(session_id, lookback)
        rows_found = store.query(*args, **kwargs)
    except Exception:  # noqa: BLE001 - an unreadable store is a fallback
        log.warning("decide: the response window's turns could not be read",
                    exc_info=True)
        return "", 0
    seen = len(rows_found)
    start = _epoch(after_ts)
    if start is None:
        return "", seen
    end = start + float(window_s)
    said = [r for r in rows_found if str(r.get("text") or "")]
    own: list[str] = []
    if spoken and any(r.get("source") == cooling.OVERHEARD_SOURCE for r in said):
        try:
            args, kwargs = response_own_read(session_id)
            own = [str(r.get("text") or "") for r in store.query(*args, **kwargs)]
        except Exception:  # noqa: BLE001 - an unread line is no echo
            log.warning("decide: the robot's own lines could not be read", exc_info=True)
    got = cooling.first_reply(said, start=start, end=end, spoken=spoken,
                              session=str(session_id or ""), own=own)
    return ("" if got is None else str(got.get("text") or "")), seen


class ResponseDecider:
    """D2's consumer, at the outcome writer. Asks, maps, records -- three calls.

    **THE LIVE CLASS IS THE ATTENTIVE LEVEL AND THE PHRASE LIST IS NOT IN IT.**
    Design 3.11's table describes today's path as "`TOLD_SILENT_RE` (a phrase
    list) for negative; `attentive` level for positive", and only the second half
    is wired: `bid.verdict_for` reads the attentive level alone, and
    `TOLD_SILENT_RE` is applied by the MIND LOOP (`capture_told_silent`) to stamp
    one GLOBAL `told_silent_at` with no person and no act in it, which the gate
    consumes as a damper. So the phrase list has never classified a response.
    It is evaluated here as the sibling flag the brief asks for -- beside the
    engine's answer, on the same utterance, deciding nothing -- which is what
    makes the two comparable for the first time. The dependency arrow in the
    design table was not a wiring; recorded in results 158 rather than quietly
    treated as one.
    """

    def __init__(self, *, client: Any, get: Any, store: Any) -> None:
        self._client = client
        self._get = get
        self._store = store
        self.asked = 0
        self.consumed = 0
        self.no_utterance = 0
        self.blind_reads = 0
        self.rows = 0
        self.fallbacks: dict[str, int] = {}

    def on(self) -> bool:
        try:
            return knob_on(self._get, KNOB_RESPONSE)
        except Exception:  # noqa: BLE001 - an unreadable knob is an off knob
            log.warning("decide: the response knob could not be read", exc_info=True)
            return False

    def min_p(self) -> float:
        return read_floor(self._get, KNOB_RESPONSE_MIN_P,
                          DEFAULT_MIN_P[RESPONSE.kind])

    def verdict(self, act: Mapping[str, Any], *, live_verdict: str,
               window_s: float, at: float, session_id: str,
               window: Callable[[], tuple[str, int]] | None = None) -> str:
        """The verdict to write: the engine's where it decided, else the writer's.

        ONE RETURN VALUE and the row written inside, because the outcome writer's
        job is to write one row and this must not turn it into a branch it has to
        remember to close. The live verdict is returned unchanged on every path
        that does not consume -- the knob off (no row either), no utterance, a
        blind read, a failure, an answer under the floor.

        **BRIEF 327 CLAUSE 1: `window` IS THE READ, AND IT IS THE OUTCOME
        WINDOW'S OWN.** This method used to read `turns` from the ACT's `ts`.
        For a frame that is the instant the act happened and the right bound;
        for a SPOKEN act it is the moment the words were committed, some twenty
        seconds before the robot stopped talking, while the outcome window 326
        opens starts at the speech's END. So D2 was asked about four seconds of
        the robot's own speech, counted `no_utterance`, and never consumed --
        `verdict_by: decider` was reachable for a glance and effectively never
        for a remark, which is a dead top rung on the acts the precedence was
        built for.

        `Answerer.score` now passes the window it is scoring (`_WindowRead` over
        `entry.from_ts`), so the start is the entry's and the read is made ONCE
        per act and shared with the reply branch. The fallback below is the
        pre-327 bound and is reached only by a caller that passes no window: it
        keeps this class usable on its own and it is NOT the production path.
        """
        if not self.on():
            return live_verdict
        floor = self.min_p()
        #: THE SESSION ID COMES FROM THE ANSWERER, which owns it. A second copy
        #: on this object would be a second source of truth for the one field
        #: that decides whose turns are read -- and an unfiltered or wrongly
        #: filtered population is this repository's oldest fault (the bench
        #: sessions pooled with Ryan's).
        if window is not None:
            utterance, seen = window()
        else:
            utterance, seen = first_utterance_in_window(
                self._store, session_id=session_id,
                after_ts=str(act.get("ts") or ""), window_s=window_s)
        if seen == 0:
            #: A BLIND READ, NOT A SILENT WINDOW. No row: there is no sample here
            #: and a fallback row would say the engine was asked when it was not.
            self.blind_reads += 1
            return live_verdict
        if not utterance:
            self.no_utterance += 1
            return live_verdict

        hit = bool(_told_silent_re().search(utterance))
        self.asked += 1
        kind = str(act.get("kind") or "")
        rung = int(act.get("rung") or 0)
        state = response_state(kind=kind, rung=rung, utterance=utterance)
        if self._client is None:
            self._note(dclient.REASON_NOT_CONFIGURED)
            self._row(chosen=None, probs=None, live=live_verdict, consumed=False,
                      floor=floor, at=at, latency=None, chars=len(state),
                      hit=hit, fallback=dclient.REASON_NOT_CONFIGURED)
            return live_verdict

        before = dict(self._client.fallbacks)
        #: **TASK 166: SUBMITTED, NOT WAITED FOR.** This method is reached from
        #: `Answerer.score` <- `MomentTask.tick` <- the run loop with no `await`
        #: anywhere on the way, so it can neither block the loop nor wait for
        #: the worker. `decide_nowait` collects an answer already submitted for
        #: THIS act and otherwise submits and returns at once, counted
        #: `deferred`. The key is the act's own stamp so a late answer cannot be
        #: handed to a different act's question -- which would score one
        #: posterior on another act's verdict.
        #:
        #: WHAT IT COSTS: an act scored in the same tick as its submission is
        #: scored on the live verdict, and the engine's opinion for that act is
        #: lost unless something asks again with the same key. Keeping the act
        #: pending one more tick would recover it; that is the POSTERIOR's
        #: timing and not this task's (results 166 section 4).
        act_key = f"{RESPONSE.kind}:{act.get('ts') or at}"
        try:
            answer = self._client.decide_nowait(state, RESPONSE, key=act_key)
        except Exception:  # noqa: BLE001 - the client promises not to, in writing
            log.warning("decide: the client raised on a response", exc_info=True)
            answer = None
            reason = dclient.REASON_MALFORMED
        else:
            reason = "" if answer is not None else _moved(before,
                                                          self._client.fallbacks)
        if answer is None:
            self._note(reason)
            self._row(chosen=None, probs=None, live=live_verdict, consumed=False,
                      floor=floor, at=at, latency=None, chars=len(state),
                      hit=hit, fallback=reason)
            return live_verdict

        chosen = consume(answer, min_p=floor)
        if chosen is None:
            self._row(chosen=answer.chosen, probs=answer.probs, live=live_verdict,
                      consumed=False, floor=floor, at=at,
                      latency=answer.latency_ms, chars=answer.state_chars, hit=hit)
            return live_verdict
        #: **THE MAPPING IS THE QUESTION'S, NOT THIS CALL SITE'S.**
        #: `RESPONSE_TO_VERDICT` lives beside the option vocabulary because
        #: `unrelated` scoring `none` rather than `negative` is a claim about what
        #: the words mean, not a detail of where they are consumed.
        self.consumed += 1
        self._row(chosen=chosen, probs=answer.probs, live=live_verdict,
                  consumed=True, floor=floor, at=at, latency=answer.latency_ms,
                  chars=answer.state_chars, hit=hit)
        return RESPONSE_TO_VERDICT[chosen]

    def _row(self, *, chosen: str | None, probs: Any, live: str, consumed: bool,
             floor: float, at: float, latency: int | None, chars: int | None,
             hit: bool | None, fallback: str | None = None) -> None:
        try:
            row = drows.decision_row(
                kind=RESPONSE.kind, options=RESPONSE.options, probs=probs,
                chosen=chosen, live_answer=live, consumed=consumed, min_p=floor,
                ts=float(at), fallback=bool(fallback), fallback_reason=fallback,
                latency_ms=latency, state_chars=chars, regex_hit=hit)
        except Exception:  # noqa: BLE001 - a row never costs an outcome
            log.warning("decide: the response row could not be built", exc_info=True)
            return
        try:
            self._store.append("ledger", {"source": rk.DECISION_SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001 - a row never costs an outcome
            log.warning("decide: the response row failed", exc_info=True)
            return
        self.rows += 1
        #: 255 step 4, the same reason as `WorthDecider._inert_rows`.
        inert_rows(self._store, writer=WRITER, event=rk.FLOOR_INERT_EVENT,
                   source=rk.DECISION_SOURCE, at=float(at))

    def _note(self, reason: str) -> None:
        self.fallbacks[reason] = self.fallbacks.get(reason, 0) + 1

    def describe(self) -> dict[str, Any]:
        """The counts, for `/health`'s social block. Numbers only.

        REACHED BY `MomentTask.describe()` UNDER `"response"`, and under its
        own key rather than merged with D3's: the two questions have their own
        knob, their own floor and their own counters, and one block for both
        would make a fallback on D2 read as a fallback on D3. Like D3's, this
        had no caller at all until 2026-10-13.
        """
        return {"asked": self.asked, "consumed": self.consumed,
                "no_utterance": self.no_utterance,
                "blind_reads": self.blind_reads, "rows": self.rows,
                "fallbacks": dict(self.fallbacks)}


def _told_silent_re() -> Any:
    """`mind.route.TOLD_SILENT_RE`, the ONE phrase list, imported and not copied.

    A second copy here would be two spellings of one rule, and the first time
    somebody added a phrase to one of them the sibling flag would stop meaning
    what its name says.
    """
    from mind.route import TOLD_SILENT_RE

    return TOLD_SILENT_RE


def _epoch(stamp: str) -> float | None:
    """An ISO stamp from this store to epoch seconds, or None.

    `Z` is accepted because every stamp this repo writes carries one and
    `fromisoformat` did not take it before 3.11; a stamp that cannot be parsed
    is None, which every caller treats as "not in the window" rather than 0.0.
    """
    import datetime as _dt

    text = (stamp or "").strip()
    if not text:
        return None
    try:
        return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def read_floor(get: Any, name: str, default: float) -> float:
    """One question's floor from the env, or its default. ONE parser for all three.

    A floor that cannot be parsed is the DEFAULT and never 0.0: a typo must not
    turn a guard off, which is the direction the allowlist knob already fails
    in. Written once here because three questions read three knobs the same way,
    and a second copy is where the two would eventually disagree.
    """
    default = float(default)
    try:
        raw = str(get(name, "") or "").strip()
    except Exception:  # noqa: BLE001 - an unreadable floor is the default
        return default
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        log.warning("decide: %s is not a number; using %.2f", name, default)
        return default
    if not 0.0 <= value <= 1.0:
        log.warning("decide: %s is %.4f, outside [0, 1]; using %.2f",
                    name, value, default)
        return default
    return value


def _moved(before: Mapping[str, int], after: Mapping[str, int]) -> str:
    """Which fallback counter the client moved across one call.

    A client that returned None notes exactly one reason, so exactly one key
    moves. If none did, the client is wrong rather than this module, and
    `malformed` is the least wrong bucket to group it into -- the WARNING is the
    signal, not the bucket, because a reason invented here would be a word no
    other reader of these rows knows.
    """
    for reason in dclient.FALLBACK_REASONS:
        if after.get(reason, 0) > before.get(reason, 0):
            return reason
    log.warning("decide: the client returned None and noted no reason")
    return dclient.REASON_MALFORMED


__all__ = [
    "KNOBS",
    "KNOB_ADDRESSED",
    "KNOB_ADDRESSED_MIN_P",
    "KNOB_RESPONSE",
    "KNOB_RESPONSE_MIN_P",
    "KNOB_WORTH",
    "KNOB_WORTH_MIN_P",
    "LIVE_ABORTED",
    "LIVE_ANSWERS",
    "LIVE_LOWER_RUNG",
    "LIVE_NOT_RUN",
    "LIVE_SPOKE",
    "LIVE_STAY_SILENT",
    "WORTH_DROP",
    "WORTH_HOLD",
    "WORTH_RAISE",
    "WIRED_KNOBS",
    "WRITER",
    "Consulted",
    "ResponseDecider",
    "WorthDecider",
    "first_utterance_in_window",
    "read_floor",
    "response_state",
    "live_answer_for",
    "worth_state",
]
