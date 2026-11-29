"""TASK 135 PART A, plan C2: answering. Rungs 0 and 1 only.

**THE PERSON'S BIDS COME FIRST** (design 3.4, requirement 2). RRRobot answered
gestures, arrivals, strangers, touch and sound; what it never answered was a
bare LOOK. This module answers two bids and nothing else:

  * TURNS TO LOOK AT THE ROBOT, detected by a `social.opening` row of kind
    `attentive_episode`: answered with a `glance` (rung 0) if the policy is not
    already `follow`, and with `emotion curious 0.2` (rung 1) once the episode
    has lasted >= 2 s.
  * SAYS SOMETHING TO THE ROOM, detected by a `social.opening` row of kind
    `ambient_gate`: answered with a `glance`. B1's five-minute habituation is
    ALREADY applied by the scene that wrote the row, so it is not re-applied
    here -- one place decides how often the room's talk is worth a look.
  * A TOUCH IS NOT A BID (RYAN-DECISIONS 20), and an addressed utterance is the
    turn system's, not this module's.

**CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the RE-ADMISSION LOOP'S
figure, not attention's.** Three samples, gx10-1's: a1a2 101 enters / 211 flips in 2 h
(2.09 per enter), a quiet present hour 6 / 15 (2.50), a second present hour 62 / 117
(1.89). Per HOUR spans 15 to 117 and tracks the enter rate (6 to 62 an hour); per ENTER
spans only 1.89 to 2.50, so per-enter is the quantity that survives and an hourly rate
is not a design constant. **The reasoning below holds whatever the rate is**: the rule
is to read the opening ROW and never the raw flip, which is true at 117 an hour and at
15.
IT FIRES ON THE OPENING ROW, NEVER ON THE RAW FLIP (deviation 3, brief 135).
`person.attentive_flip` fires about 100 times per present hour with a p25 dwell
of 6.6 s (results 130 s1), and task 131 put the hold -- >= 10 s not attentive,
then attentive held >= 5 s -- in the scene that writes the opening. So the
habituation and the hold both live upstream, and this module's job is to decide
whether to ANSWER an opening that already deserves answering. Reading the flip
here would reintroduce the hundred.

NOTHING HERE SPEAKS. A glance and an antenna emotion are rungs 0 and 1; speech
is D3's and is not in this task. Behind `BRAIN_SOCIAL_ANSWER`, allowlist form,
default off.

TWO RULES THAT ARE EASY TO GET WRONG AND ARE WHY THE ROWS LOOK AS THEY DO:

  * `delivered` COMES FROM THE QUEUED COUNT of `Hub.broadcast_robot`, which
    returns `(queued, dropped)`. A robot with no client takes every decision and
    reaches nobody; an outcome scored on such an act would be scoring the
    brain's own intention. So `delivered` is `queued > 0`, and an undelivered act
    still writes its `social.act` row -- the decision happened and the record
    says it reached nothing.
  * OUTCOMES ARE SCORED ON THE LEVEL, never the edge. A held gaze reads positive
    for as long as it is held; scoring the instant would miss the behaviour
    entirely, and the plan names the mutant that does it.
"""

from __future__ import annotations

import datetime as _dt
import logging
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

from mind import receptivity

from ..body.v2 import build_emotion
from . import rows

log = logging.getLogger("brain.social.bid")

#: BRIEF 521: `Answerer.address` with no bearing handed in reads its own.
_UNREAD = object()

WRITER = "brain.social.bid"

#: The knob, allowlist form, default off.
ANSWER_ENV = "BRAIN_SOCIAL_ANSWER"

#: Rung 1's frame, exactly as design 3.4 writes it: the antennas, at a low
#: intensity, and the tag the emotion map already normalises `intrigued` and
#: `interested` onto (`body/emotion.py:185-187`).
RUNG1_TAG = "curious"
RUNG1_INTENSITY = 0.2

#: BRIEF 326: how many already-ended runs are remembered for the race described
#: on `Answerer._ended_runs`. The race is milliseconds wide and the robot
#: performs one raise at a time (`submit`'s `run_in_flight` refusal), so one
#: entry would do; 32 is a bound on a wiring fault rather than a cut on real
#: traffic, and an entry is a run id and one word.
ENDED_RUNS_CAP = 32


def answerable(*, kind: str, speaking: bool, resting: bool,
               pressure: float = 0.0, want: float = 1.0) -> bool:
    """Whether an opening of `kind` may be answered at all.

    THREE REFUSALS, each a different question, and NONE of them about the kind:

      * `speaking` -- the robot is talking, and an act now competes with its own
        voice (plan C2: "no act while `speaking` or `resting`");
      * `resting` -- read from the same in-process scalar C1 reads, never from
        the `body.rest` row (deviation 2);
      * the per-person PRESSURE of the last act (BRIEF 484 (12); was a 30 s
        refractory), so a person who glances up repeatedly is not answered on
        every glance unless the look is held: `want` must clear `pressure`.

    THE VOCABULARY LIVES IN `rung_for` AND NOWHERE ELSE. This function had a
    fourth refusal -- a kind check -- and the audit scored its removal as a HOLE:
    `rung_for` already returns None for every kind it does not map, so the two
    guards covered the same ground and neither could be shown to matter. One
    place decides which bids exist, which is also the place that decides what
    answers them; `kind` stays in the signature because the call site reads more
    honestly with it and a future condition may well be kind-specific.
    """
    del kind                               # the vocabulary is `rung_for`'s
    if speaking or resting:
        return False
    return float(want) > float(pressure)


def answer_want(episode_s: float | None) -> float:
    """BRIEF 484 (12): an opening's want: 1, plus one per `EPISODE_RUNG1_S`
    the attentive episode has lasted (None, "the row did not say", is 0)."""
    held = max(0.0, float(episode_s)) if isinstance(episode_s, (int, float)) else 0.0
    return 1.0 + held / rows.EPISODE_RUNG1_S


def rung_for(*, kind: str, episode_s: float | None, policy_kind: str | None,
             who: str | None = None) -> int | None:
    """Which rung answers this opening, or None for "nothing to do".

    RUNG 0 IS A GLANCE AND IT IS SKIPPED WHEN THE ROBOT IS ALREADY LOOKING. "if
    the policy is not already `follow`, a `glance`" (3.4) -- a glance at someone
    the head is already following is a no-op the person cannot see, and writing
    an act row for it would put undeliverable acts in the census.

    RUNG 1 IS ADDITIVE AND NEEDS THE EPISODE TO HAVE LASTED: ">= 2 s". An
    episode length of None is NOT zero -- it is "the opening row did not say" --
    so it declines rather than guessing short.

    BRIEF 452: THE ROOM'S CHANGES ARE ANSWERED TOO, wordlessly. An activity
    change is a glance unless the head is already following, and the antennas
    (`curious` 0.2, rung 1, additive like the attentive look's) when the change
    is one named person's (`who`, which the scene sets only on the SEV actor's
    fail-closed rule). An arrival is a glance toward the arrival; its greeting
    stays with the wake path.

    BRIEF 467 (1): A PAUSE IS NAMED BESIDE THE AMBIENT GATE -- a glance toward
    who spoke, unless the head is already following. It was None, and with no
    glance or emotion in the queue at a wordless occasion 462's five pauses
    decided nothing. The gate's own wordless candidates
    (`moment.wordless_candidates`) are offered at both kinds as well.
    """
    if kind == rows.OPENING_ACTIVITY_CHANGE:
        if isinstance(who, str) and who:
            return rows.RUNG_EMOTION
        return None if policy_kind == "follow" else rows.RUNG_GLANCE
    if kind in (rows.OPENING_AMBIENT_GATE, rows.OPENING_ARRIVAL,
                rows.OPENING_PAUSE_AFTER_SPEECH):
        return None if policy_kind == "follow" else rows.RUNG_GLANCE
    if kind != rows.OPENING_ATTENTIVE:
        return None
    if episode_s is not None and episode_s >= rows.EPISODE_RUNG1_S:
        return rows.RUNG_EMOTION
    if policy_kind == "follow":
        return None
    return rows.RUNG_GLANCE


def act_row(*, ts: str, kind: str, rung: int, who: str | None, why: str,
            opening: str | None, delivered: bool, clients: int,
            openness: str, f: float | None,
            parts: list[str] | None = None,
            #: TASK 213: present on EVERY act row, defaulted for the rungs that
            #: have no want (a glance and an emotion are not about an agenda
            #: item). 0 and "" rather than None for the same reason `parts` is
            #: `[]`: this row's own declared set is asserted EQUAL, so a key that
            #: appears only on remarks would make two shapes of one row.
            subject_chars: int = 0, origin: str = "",
            #: TASK 355: THE WANT IN WORDS, beside its length and its shelf --
            #: the text the words frame quotes (`l4.want_text`), "" for an act
            #: with no want and for a keyed item whose row did not resolve.
            want: str = "",
            render: str | None = None,
            #: BRIEF 367 (1): what caused the act (`cause_row`), None when the
            #: caller had none to give.
            cause: Mapping[str, Any] | None = None,
            #: BRIEF 473: the addressing look of a line spoken up with
            #: (`rows.ADDRESS_LOOKS`) and its bearing; None for an act that
            #: speaks no line.
            look: str | None = None,
            look_bearing_deg: float | None = None,
            #: BRIEF 632: decided at a raised engagement level.
            engaged: bool = False,
            #: BRIEF 690 (1): a spoken act's words outcome and a dropped
            #: line's reason; None on an act that asked for no words.
            outcome: str | None = None,
            unspeakable: str | None = None) -> dict[str, Any]:
    """`social.act`: one row per act TRIED, delivered or not.

    `parts` names the FRAME TYPES an act was composed of and never their
    contents, so a reader of the census can see that a rung 2 really was a
    glance plus an emotion plus a tick without the row carrying a word. `render`
    is non-null only when some part of the act is a STAND-IN for something the
    design asked for and the robot does not have yet (D3's tick).
    """
    return {"event": rows.ACT, "ts": ts, "kind": kind, "rung": int(rung),
            "who": who, "why": why, "opening": opening,
            "delivered": bool(delivered), "clients": int(clients),
            "openness": openness,
            "f": None if f is None else round(float(f), 4),
            "parts": list(parts or []), "render": render,
            "subject_chars": int(subject_chars), "origin": origin,
            "want": str(want or ""),
            "cause": None if cause is None else dict(cause),
            "look": look,
            "look_bearing_deg": (None if look_bearing_deg is None
                                 else round(float(look_bearing_deg), 1)),
            "engaged": bool(engaged),
            "outcome": outcome, "unspeakable": unspeakable}


#: BRIEF 367: the cause's kind for an act that ANSWERED his look (`answer`).
CAUSE_ANSWER = "answer"
#: BRIEF 380 (3): the cause's kind for an act that raised a REACTION -- the
#: scene event it is about, its ledger id as `source` and its text as `why`,
#: rather than the agenda item that carried it.
CAUSE_EVENT = "event"
#: The cause's fields, in order. Every cause row has every one.
#: BRIEF 374: `empty_bid_step`, the want-less run's step the act was priced at
#: (want-less bids delivered before it and not taken up), last.
#: BRIEF 382: `immediate` (bool), `immediate_by` (which threshold: the
#: agenda's `IMMEDIATE_STRONG` or `IMMEDIATE_CONVERSATION`, None when not
#: immediate) and `immediate_match` (the conversational match named, None
#: otherwise), last.
CAUSE_FIELDS: tuple[str, ...] = ("kind", "source", "why", "value", "cost",
                                 "pressure", "act_p", "empty_bid", "opening",
                                 "empty_bid_step", "immediate", "immediate_by",
                                 "immediate_match")


def _num(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 4)
    return None


def cause_row(*, kind: str, source: str = "", why: str = "", value: Any = None,
              cost: Any = None, pressure: Any = None, act_p: Any = None,
              empty_bid: Any = None, opening: str | None = None,
              empty_bid_step: Any = None, immediate_by: str | None = None,
              immediate_match: str | None = None) -> dict[str, Any]:
    """BRIEF 367 (1): ONE shape for what caused an act.

    `kind` is the producer (`curiosity`, `rhythm`, `agenda`, `mull`) or
    `answer`; `source` is where it lives (the curiosity's key, the agenda
    ident, the drive's own name, the answered opening's event); `why` is the
    cause in the producer's own words, "" when it had none -- never invented;
    the four numbers are the gate's terms as decided (`cost` is the floor the
    act cleared, with any empty-bid term in it); `opening` is the opening's kind;
    `empty_bid_step` (374) is the want-less run's step the gate priced it at,
    None for an act that did not come through the gate; `immediate_by` (382)
    is which threshold made a reaction immediate, `immediate` whether one did,
    `immediate_match` the conversational match it named.
    """
    by = str(immediate_by or "") or None
    return {"kind": str(kind or ""), "source": str(source or ""),
            "why": str(why or "").strip(),
            "value": _num(value), "cost": _num(cost), "pressure": _num(pressure),
            "act_p": _num(act_p), "empty_bid": _num(empty_bid),
            "opening": opening if isinstance(opening, str) and opening else None,
            "empty_bid_step": (int(empty_bid_step) if isinstance(empty_bid_step, int)
                               and not isinstance(empty_bid_step, bool) else None),
            "immediate": by is not None, "immediate_by": by,
            "immediate_match": (str(immediate_match or "") or None) if by else None}


def cause_of(decision: Mapping[str, Any]) -> dict[str, Any] | None:
    """The cause of a GATE decision (`MomentTask._decide`'s dict), or None for a
    mapping that did not come through the gate (it names no producer)."""
    kind = str(decision.get("source") or "")
    if not kind:
        return None
    source = str(decision.get("cause_source") or "")
    why = str(decision.get("why_text") or "")
    #: BRIEF 380 (3): A REACTION'S CAUSE IS THE EVENT, not the agenda item that
    #: carried it -- "what caused this bid" is what he just did.
    if decision.get("event_id"):
        kind, source = CAUSE_EVENT, str(decision.get("event_id") or "")
        why = str(decision.get("event_text") or "")
    return cause_row(kind=kind, source=source, why=why,
                     value=decision.get("value"), cost=decision.get("floor"),
                     pressure=decision.get("pressure"), act_p=decision.get("act_p"),
                     empty_bid=decision.get("empty_bid"),
                     opening=decision.get("opening"),
                     empty_bid_step=decision.get("empty_bid_step"),
                     #: BRIEF 382: an immediate reaction says so, and why.
                     immediate_by=decision.get("immediate") or None,
                     immediate_match=decision.get("immediate_match") or None)


def outcome_row(*, ts: str, act: str, kind: str, rung: int, who: str | None,
                verdict: str, level: Any, window_s: float,
                posterior: str, window_from: str, verdict_by: str,
                origin: str = "", engaged: bool = False) -> dict[str, Any]:
    """`social.outcome`: only for a DELIVERED act, and on the LEVEL.

    `posterior` is ANSWERED and never pooled with initiations (design 3.4,
    HRI 8): the same glance answering a look and starting an interaction are
    different evidence about different questions, and one posterior over both
    would learn neither.

    **IT IS A PARAMETER FROM TASK 141 commit 2 AND IT IS REQUIRED.** Until then the
    field was the literal ANSWERED on every row, so the INITIATED posterior could
    not have had a row however long the robot ran -- the literal-where-a-quantity-
    belongs fault that 139.1 found in `pressure=0.0`, in one key of one row. It has
    no default, because a default would let a new caller mislabel an initiation as
    an answer silently, and that row would teach the wrong posterior.

    **BRIEF 325: `origin` IS THE AGENDA ORIGIN AND IT IS CARRIED, NEVER JOINED.**
    `mind/motive_gains.py` folds one posterior per origin over these rows; the
    field is read off the ACT row by `Bid.score`, and the act row got it from the
    DECISION (`perform.rows_act`'s `origin=str(decision.get("origin") or "")`).
    Nothing anywhere matches an outcome to an act by `ts`, which is the point:
    the two sides of such a join are not in one clock domain.

    **BRIEF 326: `window_from` AND `verdict_by` ARE REQUIRED, FOR `posterior`'s
    REASON AND NOT FOR SYMMETRY.** Each of them has a value that is right for
    most rows and wrong for the rows this brief exists to add: a default
    `window_from` of `act` would silently claim a remark's window opened before
    its own speech, which is exactly the mislabel clause 2 removes, and a
    default `verdict_by` of `level` would attribute a reply's verdict to the
    roster. One caller passes both today (`Answerer.score`), and what the
    absence of a default buys is the SECOND caller.

    IT DOES HAVE A DEFAULT, unlike `posterior` one paragraph up, and the
    difference is that `""` is a READING here rather than a mislabel. Every rung
    0 to 3 act legitimately carries it -- a glance is not about an agenda item --
    exactly as `act_row`'s own `origin` does, and the fold's `no_origin` counter
    is what makes those rows visible rather than silent.
    """
    if verdict not in rows.OUTCOME_VERDICTS:
        raise ValueError(f"not a verdict: {verdict!r}")
    if posterior not in rows.POSTERIORS:
        raise ValueError(f"not a posterior: {posterior!r}")
    if window_from not in rows.OUTCOME_WINDOW_FROMS:
        raise ValueError(f"not a window base: {window_from!r}")
    if verdict_by not in rows.OUTCOME_VERDICT_BYS:
        raise ValueError(f"not a verdict author: {verdict_by!r}")
    return {"event": rows.OUTCOME, "ts": ts, "act": act, "kind": kind,
            "rung": int(rung), "who": who, "verdict": verdict,
            "posterior": posterior, "window_s": float(window_s),
            "level": level, "origin": str(origin or ""),
            "window_from": window_from, "verdict_by": verdict_by,
            "engaged": bool(engaged)}


class _Waiting(NamedTuple):
    """One act whose outcome window is RUNNING, and what the row will say.

    BRIEF 326 REPLACED A THREE-TUPLE WITH THIS, and the two fields it adds are
    both about the WINDOW rather than the act: `window_from` is the word the row
    carries and `from_ts` is the instant it names, as the store writes a
    timestamp (ISO wall), because that is what the reply read is bounded by.
    A pair would have let the word and the instant disagree -- the two-spellings
    fault in one tuple -- so they are set together at the one site that opens a
    window and never computed again.

    **BRIEF 329 ADDS THE THIRD FIELD OF THAT SAME FACT: `window_s`.** The two
    windows are no longer one number -- a spoken act waits
    `rows.SPOKEN_OUTCOME_WINDOW_S` (10.0, decision 127) and a frame keeps
    `rows.OUTCOME_WINDOW_S` (4.0) -- so "which window is this act's" is a
    question with an answer per entry. It is set in the same breath as the word
    and the instant, and `score`, `_utterances` and the decider's call all read
    it off the entry: a module constant read at any of those three would be a
    second spelling of this field, which is the fault this tuple was built
    against, and the quiet form of it is a row that LABELS ten seconds of
    evidence four.

    NO DEFAULT, deliberately: a default would be right for one of the two
    windows and silently wrong for the other.
    """

    deadline: float
    act: dict[str, Any]
    posterior: str
    window_from: str
    from_ts: str
    window_s: float


class _Awaiting(NamedTuple):
    """BRIEF 326: one act whose window has NOT OPENED YET, keyed by its run.

    `abandon_at` is the leak bound and not a deadline to score at: a run whose
    speech never ends writes no outcome row (`rows.AWAIT_SPEECH_END_S`).
    """

    abandon_at: float
    act: dict[str, Any]
    posterior: str


class _WindowRead:
    """BRIEF 327 CLAUSE 1: **ONE read of his utterances per act, with ONE start.**

    Before 327 one scored act could produce TWO reads of `turns` bounded on TWO
    different instants: 158 D2 read from the ACT's `ts` (`decide.py`'s
    `after_ts=act["ts"]`) while 326's reply branch read from the entry's
    `from_ts`. For a frame those are the same instant and the two agreed; for a
    SPOKEN act the act's `ts` is the moment the words were committed, some
    twenty seconds before the speech ends, so D2 was reading the robot's own
    talking time -- `no_utterance` every time, never consumed, and
    `verdict_by: decider` unreachable on exactly the acts 326 built it for.

    **THE START IS THE ENTRY's, BECAUSE THE ENTRY IS WHAT KNOWS IT.** `_Waiting`
    already carries `from_ts` beside the word the row prints (`window_from`),
    set together at the one site that opens a window -- so there is nothing to
    derive here and nothing that can disagree.

    **AND IT IS LAZY, WHICH IS NOT AN OPTIMISATION.** The decider's own contract
    is that a knob nobody turned on "writes nothing and opens no socket, because
    a question nobody asked is not a sample"; and a frame scored with no decider
    wired read `turns` zero times before this brief. An eager read in `score`
    would add a store read to both of those paths. So the read happens at the
    first consumer that asks for it, at most once, and both consumers get the
    same pair -- including the DENOMINATOR, because `""` from "he said nothing"
    and `""` from "this read is blind" are the same value and mean opposite
    things.
    """

    __slots__ = ("_read", "_got")

    def __init__(self, read: Callable[[], tuple[str, int]]) -> None:
        self._read = read
        self._got: tuple[str, int] | None = None

    def __call__(self) -> tuple[str, int]:
        if self._got is None:
            self._got = self._read()
        return self._got


def _deferred_count(decider: Any) -> int:
    """The decider's own `deferred` fallback count, or 0 if it keeps none.

    TASK 166. Read from the OWNER's counter rather than inferred from the
    verdict, because a deferral and a real `live_verdict` answer return the
    same string. A decider double that keeps no `fallbacks` reads 0 here and
    so never defers, which is the right behaviour for a double that answers
    at once.
    """
    from ..decision import client as dclient

    counts = getattr(decider, "fallbacks", None)
    if not isinstance(counts, dict):
        return 0
    return int(counts.get(dclient.REASON_DEFERRED, 0) or 0)


def verdict_for(*, attentive_after: bool | None) -> str:
    """The LEVEL read after the window: still attending, or not.

    `None` -- the person left, or the roster could not say -- is NEUTRAL and not
    negative: an absent reading is not evidence the act failed, and scoring it
    negative would teach the posterior that answering drives people away.
    """
    if attentive_after is None:
        return rows.OUTCOME_NEUTRAL
    return rows.OUTCOME_POSITIVE if attentive_after else rows.OUTCOME_NEGATIVE


def valence_tag(valence: float) -> str | None:
    """TASK 136 D3: rung 3's emotion tag, chosen by VALENCE. None means "nothing".

    "an emotion <= 0.4 by valence, NEVER `surprised`" (plan D3). The forbidden
    tag is not a matter of taste: a surprise is a reflex the body already owns
    (`SurprisedImpulseVoice`), and an INITIATION that looks like a startle reads
    as the robot being alarmed by its own idea.

    A valence near zero returns None rather than a neutral tag, because rung 3
    exists to express something and "nothing in particular" is better said by
    staying still than by a tag chosen to fill the slot.
    """
    if valence >= 0.25:
        return "happy"
    if valence <= -0.25:
        return "sad"
    return None


def compose(rung: int, *, valence: float = 0.0,
            beeps: bool = True) -> tuple[list[str], str | None]:
    """The frame TYPES a rung is composed of, and its stand-in label if any.

    Returned rather than sent, so the composition can be asserted per rung by
    type and field without a hub -- which is D3's test list -- and so the one
    place that decides what a rung IS is not also the place that writes frames.

    `beeps` OFF SUPPRESSES THE TICK AND NOTHING ELSE (contract 4.7, and the
    plan's "rung 3's `sfx` gated on `beeps`" applied at rung 2 as well, where
    the only sfx is the tick). A rung 2 with beeps off is still a glance and an
    emotion: the gate silences the sound, it does not cancel the act.
    """
    if rung == rows.RUNG_GLANCE:
        return ([rows.ACT_GLANCE], None)
    if rung == rows.RUNG_EMOTION:
        return (["emotion"], None)
    if rung == rows.RUNG_COMPOSED:
        parts = [rows.ACT_GLANCE, "emotion"]
        if beeps:
            parts.append("sfx")
            return (parts, rows.RENDER_STANDIN_TICK)
        return (parts, None)
    if rung == rows.RUNG_VALENCE:
        return (["emotion"] if valence_tag(valence) else [], None)
    return ([], None)


async def kept(answerer: Any) -> None:
    """BRIEF 521: wait for the want `answerer.initiate` kept on a worker
    thread (`Answerer.keep_bid`, started there when it was called on the
    loop), so the caller's next write follows it as before. Nothing for any
    other answerer, or when nothing was kept."""
    if not isinstance(answerer, Answerer):
        return
    pending = getattr(answerer, "_kept", None)
    answerer._kept = None
    if pending is not None:
        try:
            await pending
        except Exception:  # noqa: BLE001 - `record` never raises; a lost want is a log
            log.warning("bid: the act's want was not kept", exc_info=True)


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class Answerer:
    """C2: turns a `social.opening` row into an act at rung 0 or 1, and scores it.

    IT OWNS NO STATE THE MOMENT ALREADY HOLDS. The cooldowns live on `Moment`
    (one row, one truth), the habituation lives in the scene that writes the
    opening, and the hold lives in the opening's own detector. What is here is
    the decision and the two rows.
    """

    def __init__(
        self, store: Any, moment: Any, *, hub: Any = None, relay: Any = None,
        session_id: str = "", clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time, booted_at: float | None = None,
    ) -> None:
        self._store = store
        self._moment = moment
        #: BRIEF 389: the process's boot instant ON THIS ANSWERER'S CLOCK, or
        #: None (no boot: every test double). 387's minute after boot held the
        #: gate's want-less bids and not these answers, and an answer to a look
        #: is a want-less act too: the hold is whole only with this door shut.
        self._booted_at = None if booted_at is None else float(booted_at)
        #: BRIEF 389: answers refused, by the refusal's reason. `booting` is
        #: the only one: every other decline is `declined` alone, as before.
        self.declined_by: dict[str, int] = {}
        self._hub = hub
        self._relay = relay
        #: BRIEF 521: the want `initiate` is keeping on a worker thread.
        self._kept: Any = None
        #: BRIEF 521: looks at a thing resolved ahead (`resolve_look`).
        self._looks: dict[str, Any] = {}
        #: BRIEF 473: the run an addressing claim is held for: None with no
        #: claim, "" while the words run that will speak it is in flight.
        self._address_run: str | None = None
        self._session_id = session_id
        if session_id:
            #: BRIEF 557c: `_utterances`' one read, held in the social moment's
            #: read-ahead (nothing on a plain store), so the first spoken act
            #: whose window closes after boot is scored off the loop.
            from ..store.read_ahead import hold
            from .decide import response_own_read, response_window_read

            args, kwargs = response_window_read(session_id)
            hold(store, "answerer.reply_window", "query", *args, **kwargs)
            #: BRIEF 571: and the robot's own lines, for the heard-back test.
            args, kwargs = response_own_read(session_id)
            hold(store, "answerer.own_lines", "query", *args, **kwargs)
        self._clock = clock
        self._wall = wall
        self.acts = 0
        self.delivered = 0
        self.declined = 0
        self.outcomes = 0
        #: How many answers the ANSWERED posterior made plainer, for the census.
        self.plainer = 0
        #: Acts whose outcome window is RUNNING (`_Waiting`).
        #: THE POSTERIOR IS CARRIED FROM THE ACT AND NOT DERIVED AT SCORING TIME
        #: (task 141 commit 2): by the time the window closes the act row looks the
        #: same either way -- a rung 2 is a rung 2 -- and only the method that made
        #: it knows whether it was answering or starting.
        self._pending: list[_Waiting] = []
        #: BRIEF 326: acts whose window has NOT OPENED, keyed by the run whose
        #: speech will open it. A remark is twenty seconds long and the window is
        #: four, so this map is what stops the robot scoring its own talking as
        #: the answer. Bounded by `rows.AWAIT_SPEECH_END_S` and not by a count:
        #: one entry per raise and a raise is rare (294 delivered rung-4 acts in
        #: the store's whole life, gx10-1 2026-10-30).
        self._awaiting: dict[str, _Awaiting] = {}
        #: BRIEF 326: runs whose speech END HAS ALREADY LANDED, with the edge's
        #: own reason. **IT EXISTS FOR AN ORDER, NOT FOR A CACHE.** `l4.words`
        #: returns at the RUN's terminal and the first PCM arrives 0.41 to 0.59 s
        #: after it (task 75 Part B), so a reply cancelled at its very start can
        #: reach its falling edge while `perform` is still writing the agenda
        #: marks that precede the registration. Without this the edge would find
        #: no entry, the registration would then wait for a second edge that
        #: never comes, and the act would be abandoned 180 s later -- silently
        #: and only for the cancelled replies, which is the half of the
        #: population the withdrawal is about.
        self._ended_runs: OrderedDict[str, str] = OrderedDict()
        #: Registrations the window opened for at the speech's end, and the two
        #: ways one never gets a row. Counters rather than logs, because an
        #: unwired edge reads exactly like a robot that never speaks.
        self.speech_end_opened = 0
        self.speech_end_withdrawn = 0
        #: BRIEF 327 CLAUSE 3: the SOCKET's own word, counted apart from the
        #: barge's. `reply_cancelled` and `socket_closed` are withdrawn for the
        #: same reason -- no sound reached him -- and they are two different
        #: faults: the first is him interrupting, the second is the gateway
        #: losing its socket mid-reply. One counter for both would make a day of
        #: dropped sockets read as a day of barge-ins, so the two are DISJOINT
        #: and a reader who wants "withdrawn at all" adds them.
        self.speech_end_closed = 0
        self.speech_end_abandoned = 0
        #: Verdicts a voice turn of HIS decided (326 clause 3).
        self.verdict_by_reply = 0
        #: TASK 166: acts held for one more tick because the response decider
        #: DEFERRED (its call is off the loop now, so an answer that is not
        #: ready yet arrives on a later tick). Keyed by the act's own stamp,
        #: counting the asks spent, so the bound below is per act and not
        #: global.
        self._deferred_asks: dict[str, int] = {}
        #: Acts scored on the live verdict because the bound was reached: the
        #: service is slower than DEFER_MAX_ASKS ticks or down. Non-zero here
        #: is a reading about the SERVICE, and it is the only place a posterior
        #: that gave up is visible.
        self.verdict_gave_up = 0
        #: Acts whose engine verdict arrived on a later tick and was used.
        self.verdict_deferred = 0
        #: BRIEF 367 (4): delivered acts with no want, and every delivered act
        #: by its state (`last_bid.STATES`).
        self.wantless = 0
        self.by_cause: dict[str, int] = {}

    def answer(self, opening: dict[str, Any], *, speaking: bool = False,
               episode_s: float | None = None,
               in_conversation: bool = False) -> dict[str, Any] | None:
        """One opening in, one `social.act` row out (or None). Writes the row.

        An act row is written even when the frame reached nobody, because the
        DECISION is the thing being recorded and "it reached nothing" is part of
        it. Nothing is written when the answer is "do nothing" -- a declined
        opening is the detector working, not an act.
        """
        kind = str(opening.get("kind") or "")
        who = opening.get("who")
        #: TASK 171 STEP 2: THE ONE PREDICATE. This read was
        #: `rest_factor() <= 0.0`, i.e. depth EXACTLY 1.0, so a dozing robot
        #: answered openings at every depth below full sleep -- and with
        #: `app.py` passing the watcher the factor was 1.0 regardless, so it
        #: could not have refused at any depth at all.
        #: BRIEF 459: `quiet()`, from the first heavy blink and latched.
        resting = self._moment.quiet()
        if not answerable(kind=kind, speaking=speaking, resting=resting,
                          pressure=self._act_pressure(who),
                          want=answer_want(episode_s)):
            self.declined += 1
            #: BRIEF 453 x 459: a quiet refusal is counted under its own name.
            if resting and not speaking:
                self.declined_by[rows.DECLINE_QUIET] = (
                    self.declined_by.get(rows.DECLINE_QUIET, 0) + 1)
            return None
        #: BRIEF 389: NO ANSWER IN THE MINUTE AFTER BOOT, with the gate's own
        #: reason (`empty_bid.BOOT_REFUSAL`). A rule, like the gate's: no row,
        #: no cooldown set, nothing banked -- the look is simply not answered
        #: while the room is being re-read.
        if self.boot_hold_left() > 0.0:
            from . import empty_bid

            self.declined += 1
            self.declined_by[empty_bid.BOOT_REFUSAL] = (
                self.declined_by.get(empty_bid.BOOT_REFUSAL, 0) + 1)
            return None
        policy_kind = getattr(self._moment, "_policy_kind", None)
        rung = rung_for(kind=kind, episode_s=episode_s, policy_kind=policy_kind,
                        who=who if isinstance(who, str) else None)
        if rung is None:
            self.declined += 1
            return None
        rung = self._plainer(rung, who, policy_kind=policy_kind)
        #: TASK 156 (b): a conversation in progress forbids the facing channel.
        #: DEFAULT False, so a caller that does not pass it gets the UNBOUNDED
        #: animation -- today's behaviour -- rather than a silently flattened
        #: one. The permissive default is the right way round here: a missing
        #: reading must not quietly suppress an animation Ryan has asked to keep.
        queued, parts, render = self._send(rung, who, facing=not in_conversation)
        row = act_row(
            ts=_iso(self._wall()),
            kind=rows.ACT_GLANCE if rung == rows.RUNG_GLANCE else rows.ACT_EMOTION,
            rung=rung, who=who, why=kind, opening=opening.get("event"),
            delivered=queued > 0, clients=queued,
            openness=self._moment.openness,
            f=self._moment.focus_of(who) if isinstance(who, str) else None,
            parts=parts, render=render,
            #: BRIEF 367: an answer's cause is the look it answered.
            cause=cause_row(kind=CAUSE_ANSWER, source=str(opening.get("event") or ""),
                            why=kind, opening=kind))
        self._append(row)
        self.acts += 1
        if queued > 0:
            self.delivered += 1
            self._count_cause(row)
            #: BRIEF 367 (2): the next turn is told it answered his look.
            from . import last_bid

            last_bid.record(self._store, row, at=self._wall())
            #: ONLY A DELIVERED ACT GETS AN OUTCOME, which is why the pending
            #: list is appended to here and not above the send.
            self.register(row, posterior=rows.POSTERIOR_ANSWERED)
        if isinstance(who, str):
            self._moment._cooldowns[who] = self._clock() + rows.ACT_COOLDOWN_S
        return row

    def scene_glance(self, arming: Mapping[str, Any], *, who: str | None,
                     speaking: bool = False) -> dict[str, Any] | None:
        """BRIEF 452 (3): ONE glance toward a scene arming's source. Writes the row.

        For a scene event that armed the inner life BELOW `IMMEDIATE_BAND`: the
        speech band's reaction is the inner life's (382), and what it does not
        take gets a wordless look. Answer's doors, in answer's order -- speaking
        or asleep, the per-who pressure (484), the boot hold -- and the glance is
        skipped where it is invisible (the head already following). Nothing here
        touches the inner life's cursor, so the scene pressure does not move.
        """
        #: BRIEF 459: `quiet()` -- no wordless bid once the eyes blink.
        if not answerable(kind=rows.WHY_SCENE_ARM, speaking=speaking,
                          resting=self._moment.quiet(),
                          pressure=self._act_pressure(who)):
            self.declined += 1
            return None
        if self.boot_hold_left() > 0.0:
            self.declined += 1
            return None
        policy_kind = getattr(self._moment, "_policy_kind", None)
        if policy_kind == "follow":
            self.declined += 1
            return None
        queued, parts, render = self._send(rows.RUNG_GLANCE, who)
        row = act_row(
            ts=_iso(self._wall()), kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE,
            who=who, why=rows.WHY_SCENE_ARM, opening=None,
            delivered=queued > 0, clients=queued,
            openness=self._moment.openness,
            f=self._moment.focus_of(who) if isinstance(who, str) else None,
            parts=parts, render=render,
            cause=cause_row(kind=CAUSE_EVENT,
                            source=str(arming.get("ledger_id") or ""),
                            why=str(arming.get("text") or "")))
        self._append(row)
        self.acts += 1
        if queued > 0:
            self.delivered += 1
            self._count_cause(row)
            #: BRIEF 556: a look of its own at what he did is kept for his
            #: next turn like any bid (step 0: never kept before 556).
            self._keep_bid_off_loop(row, agenda_id="")
        if isinstance(who, str):
            self._moment._cooldowns[who] = self._clock() + rows.ACT_COOLDOWN_S
        return row

    def music_start(self, scrobble: Mapping[str, Any], *, who: str | None,
                    ledger_id: int, speaking: bool = False,
                    in_conversation: bool = False) -> dict[str, Any] | None:
        """BRIEF 452 RULING (8): ONE rung-1 emotion (`curious` 0.2) at a track
        start while he is present. Writes the row.

        Outside the speech caps and the per-who refractory (a track start is
        rare and is the room's, not a bid at him); refused while the robot
        speaks, once quiet (459) and in the boot hold. No words, no outcome.
        """
        #: BRIEF 459: `quiet()` -- no wordless bid once the eyes blink.
        if speaking or self._moment.quiet() or self.boot_hold_left() > 0.0:
            self.declined += 1
            return None
        queued, parts, render = self._send(rows.RUNG_EMOTION, who,
                                           facing=not in_conversation)
        if not parts:
            self.declined += 1
            return None
        title = str(scrobble.get("title") or "")
        artist = str(scrobble.get("artist") or "")
        row = act_row(
            ts=_iso(self._wall()), kind=rows.ACT_EMOTION, rung=rows.RUNG_EMOTION,
            who=who, why=rows.WHY_MUSIC_START, opening=None,
            delivered=queued > 0, clients=queued,
            openness=self._moment.openness,
            f=self._moment.focus_of(who) if isinstance(who, str) else None,
            parts=parts, render=render,
            cause=cause_row(kind=CAUSE_EVENT, source=str(ledger_id),
                            why=f"{title} by {artist}" if artist else title))
        self._append(row)
        self.acts += 1
        if queued > 0:
            self.delivered += 1
            self._count_cause(row)
            #: BRIEF 556: the eyes it flashed at a track start, kept for his
            #: next turn with the track as its cause.
            self._keep_bid_off_loop(row, agenda_id="")
        return row

    def boot_hold_left(self, now: float | None = None) -> float:
        """BRIEF 389: seconds left of the boot hold on this answerer's clock."""
        from . import empty_bid

        at = self._clock() if now is None else float(now)
        return empty_bid.boot_hold_left(self._booted_at, at)

    def _plainer(self, rung: int, who: Any, *, policy_kind: str | None) -> int:
        """TASK 141 commit 2: a low ANSWERED posterior makes the answer PLAINER.

        **IT NEVER REFUSES ONE** (design section 4: the robot is reciprocal from day
        one). A person who looks is answered however the posterior reads; what the
        posterior buys is the SIZE of the answer, rung 1 falling back to the bare
        glance of rung 0. Learning to ignore somebody who has stopped responding
        warmly would be learning the one thing the design rules out -- and a refusal
        would also starve the posterior that produced it, since a person never
        answered writes no outcome rows and the counts would freeze at the reading
        that caused the silence.

        THE DEMOTION IS SKIPPED WHERE RUNG 0 IS INVISIBLE. `rung_for` declines a
        glance at somebody the head is already following, because the person cannot
        see it; demoting into that case would turn a plainer answer into no answer,
        which is the refusal this method exists not to make, so the rung 1 stands.

        Below `PER_PERSON_ROWS` outcomes this reads the shared prior (0.5) and
        changes nothing, which is why a stranger is answered fully.
        """
        if rung != rows.RUNG_EMOTION or policy_kind == "follow":
            return rung
        try:
            welcome = receptivity.mean(self._store, who, rows.POSTERIOR_ANSWERED)
        except Exception:  # noqa: BLE001 - an unreadable posterior answers fully
            log.warning("bid: the answered posterior could not be read",
                        exc_info=True)
            return rung
        if welcome >= rows.WELCOME_PLAIN_BELOW:
            return rung
        self.plainer += 1
        return rows.RUNG_GLANCE

    def initiate(self, *, rung: int, who: str | None, why: str,
                 in_conversation: bool = False,
                 valence: float = 0.0, beeps: bool = True,
                 speaking: bool = False,
                 #: TASK 355: what the act is FOR, resolved by the caller
                 #: (`perform._want_of`, or `l4` with the same three values).
                 #: Defaults are an act with no want, which is a reading.
                 want: str = "", subject_chars: int = 0, origin: str = "",
                 agenda_id: str = "",
                 #: BRIEF 367 (1): what caused it (`cause_row`/`cause_of`), the
                 #: opening's kind (it was hardcoded None), and the empty-bid
                 #: key the gate priced it under (`empty_bid.key_for`).
                 cause: Mapping[str, Any] | None = None,
                 opening: str | None = None,
                 bid_key: str | None = None,
                 #: BRIEF 449 x 452: a LOOK's object -- the label a curiosity's
                 #: opportunity matched. The glance part turns the head to it
                 #: (`look.glance_for`) instead of to `who`'s face.
                 look_at: str | None = None,
                 #: BRIEF 467 (1): rung 1's tag when the candidate carried one
                 #: (the mood's, `moment.mood_emotion`); None is `RUNG1_TAG`.
                 emotion: str | None = None) -> dict[str, Any] | None:
        """TASK 136 D3: an act the robot STARTS, at rungs 2 and 3. Writes the row.

        BRIEF 521: called on the loop (`perform`, `l4`), the want is kept
        (`keep_bid`, a store read and write) on a worker thread, which the
        caller awaits through `kept`; the act itself stays on the loop.

        SEPARATE FROM `answer` BECAUSE THE EVIDENCE IS DIFFERENT, not because the
        frames are: an initiation's outcome belongs to a different posterior
        (design 3.4, HRI 8), and pooling them would learn neither. D2's gate is
        what decides WHETHER and at which rung; this is what the decision does.

        A RUNG 3 WHILE SPEAKING IS REFUSED, and so is any rung while resting:
        rung 3 is an expression stacked on nothing else, and on top of the
        robot's own voice it reads as a twitch rather than a feeling (plan D3).
        """
        #: TASK 171 STEP 2: the ACT's own door, the third of the three, now
        #: reading the same predicate as the gate and the drain. This is the
        #: funnel every rung 0 to 3 reaches (`perform.py:108`), so an
        #: `asleep()` here is "no bid for attention of any kind while asleep"
        #: (Ryan, 08:3xZ): no beep, no expression, no composed move.
        #: BRIEF 459: `quiet()` -- no act of any rung once the eyes blink.
        if speaking or self._moment.quiet():
            self.declined += 1
            return None
        queued, parts, render = self._send(rung, who, valence=valence,
                                           beeps=beeps,
                                           facing=not in_conversation,
                                           look_at=look_at, emotion=emotion)
        if not parts:
            self.declined += 1
            return None
        row = act_row(
            ts=_iso(self._wall()),
            kind=rows.ACT_COMPOSED if rung == rows.RUNG_COMPOSED else rows.ACT_EMOTION,
            rung=rung, who=who, why=why,
            opening=opening if isinstance(opening, str) and opening else None,
            delivered=queued > 0, clients=queued,
            openness=self._moment.openness,
            f=self._moment.focus_of(who) if isinstance(who, str) else None,
            parts=parts, render=render,
            subject_chars=subject_chars, origin=origin, want=want, cause=cause)
        self._append(row)
        #: TASK 355: a DELIVERED act's want is kept for the conversation that
        #: answers it. BRIEF 367: and a delivered act's CAUSE when it had no
        #: want. `record` refuses an undelivered row itself.
        self._keep_bid_off_loop(row, agenda_id=agenda_id)
        self.acts += 1
        if queued > 0:
            self.delivered += 1
            self._count_cause(row)
            #: BRIEF 367 (3b): A DELIVERED WANT-LESS ACT RAISES THE PRICE OF
            #: THE NEXT ONE aimed the same way (`empty_bid`'s key rule).
            if not str(want or "").strip():
                from . import empty_bid

                note = getattr(self._moment, "note_empty_bid", None)
                if callable(note):
                    note(bid_key or empty_bid.key_for(who))
            #: TASK 141 commit 2: AN INITIATION IS SCORED TOO, into its own
            #: posterior. Before this it was not scored at all -- `initiate` wrote
            #: its act row and registered nothing -- so "does he mind being
            #: approached", the one question the initiate path exists to learn the
            #: answer to, had no evidence by construction. Delivered only, for
            #: `answer`'s reason: an act that reached nobody cannot be received.
            self.register(row, posterior=rows.POSTERIOR_INITIATED)
        if isinstance(who, str):
            self._moment._cooldowns[who] = self._clock() + rows.ACT_COOLDOWN_S
        return row

    def resolve_look(self, look_at: str) -> Any:
        """BRIEF 521: the glance at a thing (`look.glance_for`, an `entities`
        read) resolved ahead, on the caller's worker thread, for the next
        `initiate(look_at=)` to use. Never raises: unresolved, `initiate`
        reads it itself."""
        if not look_at:
            return None
        try:
            from ..body.look import glance_for

            policy = glance_for(self._store, look_at, now=self._wall())
        except Exception:  # noqa: BLE001 - an unresolved thing is read at the act
            log.warning("bid: the look at %r did not resolve ahead", look_at,
                        exc_info=True)
            return None
        self._looks[look_at] = policy
        return policy

    def keep_bid(self, row: Mapping[str, Any], *, agenda_id: str = "") -> Any:
        """TASK 355: a delivered act's want, kept for the conversation
        (`last_bid.record`)."""
        from . import last_bid

        return last_bid.record(self._store, row, at=self._wall(), agenda_id=agenda_id)

    def _keep_bid_off_loop(self, row: Mapping[str, Any], *, agenda_id: str) -> None:
        """BRIEF 521: `keep_bid` inline off the loop; on the loop, started on a
        worker thread and left in `_kept` for the caller's `kept`."""
        import asyncio
        import functools

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self.keep_bid(row, agenda_id=agenda_id)
            return
        self._kept = loop.run_in_executor(
            None, functools.partial(self.keep_bid, dict(row), agenda_id=agenda_id))

    def register(self, act: dict[str, Any], *, posterior: str,
                 run_id: Any = None) -> None:
        """Put one DELIVERED act on the window, to be scored when it closes.

        **ONE NAMED SEAM INSTEAD OF THREE `_pending.append` LINES**, extracted by
        brief 325 and behaviour-identical: `answer` and `initiate` both come
        through here, so "which acts get an outcome row" is one question with one
        answer a reader can find.

        **AND UNTIL BRIEF 326 THE ANSWER WAS NO FOR A RAISE.** The agenda's
        own acts are rung 4 and 5 -- `agenda.to_candidate` asks for
        `RUNG_RAISE` -- and those are performed by `social/perform.py`, which
        wrote its act row straight to the ledger and registered nothing here. So
        every `social.outcome` row written before 326 is rung 0 or 2 (2,489 of
        2,489 on gx10-1, 2026-10-30; 47 rung 0 and 2,442 rung 2), while 351
        rung-4 act rows carry a real origin and 294 of them are delivered.
        **AND THE `origin` ON THOSE 2,489 ROWS IS ABSENT, NOT `""`** -- re-read
        on the live store 2026-10-30 12:5xZ, `json_type(json,'$.origin')` null
        on 2,489 of 2,489: 325 landed at the 12:38:41Z restart and the newest
        outcome row is 08:12:58Z, so no row has yet been written by the code
        that carries the key. A reader of that window branches on KEY PRESENCE
        and never on `""`.

        **BRIEF 326: `run_id` MAKES THIS THE RAISE'S REGISTRATION TOO.**
        `perform._words` calls it from the one place it writes the act row. A
        run id means "this act is a SPOKEN one": the window does not open now,
        it opens at the end of that run's speech (`note_speech_end`), because
        `rows.OUTCOME_WINDOW_S` is 4 s and was sized for a glance -- a remark
        scored four seconds into its own twenty would read its own talking as
        the answer.

        **A GLANCE STILL OPENS ITS WINDOW HERE, AND THAT IS NOT AN OVERSIGHT.**
        A rung 0 to 3 act is a FRAME: it is sent and it is over, so the act and
        the end of the act are one instant and `OUTCOME_FROM_ACT` is the true
        word for its row. The discriminator is the run id -- a thing only a
        spoken act has -- and not a rung test, which is what a reader would
        reach for and which would then have to be kept in step with
        `rows.KIND_FOR_RUNG` for ever.
        """
        rid = str(run_id or "")
        if not rid:
            #: **BRIEF 329: A FRAME KEEPS FOUR SECONDS.** Decision 127 is about
            #: replies, and this branch is the one a glance, an emotion and a
            #: composed act with no run take. Widening it would have changed
            #: what 2,489 live rows' successors mean with no ruling behind it.
            self._pending.append(_Waiting(
                self._clock() + rows.OUTCOME_WINDOW_S, act, posterior,
                rows.OUTCOME_FROM_ACT, str(act.get("ts") or ""),
                rows.OUTCOME_WINDOW_S))
            return
        #: THE EDGE MAY ALREADY HAVE LANDED. See `_ended_runs`: the registration
        #: and the falling edge are produced by two different awaits and the
        #: order is not guaranteed for a reply cancelled at its start.
        ended = self._ended_runs.pop(rid, None)
        if ended is not None:
            self._open_at_speech_end(act, posterior, reason=ended)
            return
        self._awaiting[rid] = _Awaiting(
            self._clock() + rows.AWAIT_SPEECH_END_S, act, posterior)

    def last_bearing(self, who: Any) -> dict[str, Any] | None:
        """BRIEF 521: `who`'s newest stored bearing (`person_last_bearing`),
        the one store read `address` makes, for a caller to take on a worker
        thread and hand in as `seen`. None with no relay or nobody named.
        Never raises."""
        if self._relay is None or not isinstance(who, str) or not who:
            return None
        try:
            from ..console.perception_views import person_last_bearing

            return person_last_bearing(self._store, who, now=self._wall())
        except Exception:  # noqa: BLE001 - a look never costs the line
            log.warning("bid: the bearing of %r could not be read", who, exc_info=True)
            return None

    def address(self, who: Any, *, seen: Any = _UNREAD) -> dict[str, Any]:
        """BRIEF 473: before a line the robot speaks up with, turn to `who`.

        Decision 182: at his live face track when the relay has one, else at
        the direction he was LAST SEEN (`perception_views.person_last_bearing`,
        whatever its age, decision 83), claimed through the relay -- the one
        arbiter of the head -- with the reason `addressing`, and held until
        `unaddress` (the line's speech end, or a run that spoke nothing).
        Returns `{look, bearing_deg}` for the act row; `look: none` and no
        claim when there is no relay, nobody named, or no bearing of his was
        ever stored. Never raises.
        """
        none = {"look": rows.ADDRESS_LOOK_NONE, "bearing_deg": None}
        relay = self._relay
        if relay is None or not isinstance(who, str) or not who:
            return none
        try:
            from ..body.gaze_relay import CLAIM_ADDRESSING
            from ..speaking_state import CEILING_S

            #: BRIEF 493: the speaking row's own ceiling is the claim's
            #: HALF-LIFE, not its end: released by the speech end, his answer
            #: or his leaving, it otherwise fades against the next claimant,
            #: so a lost speech edge cannot hold the head for ever. It is no
            #: window on his bearing.
            #: On the RELAY's clock (`now` omitted): this answerer's is
            #: monotonic and the relay's is wall.
            if relay.face_live(who):
                yaw = relay.policy.last_face_yaw
                if not relay.claim_head(who, reason=CLAIM_ADDRESSING,
                                        half_life_s=CEILING_S):
                    return none
                self._address_run = ""
                return {"look": rows.ADDRESS_LOOK_LIVE,
                        "bearing_deg": None if yaw is None else round(float(yaw), 1)}
            if seen is _UNREAD:
                #: BRIEF 521: read here only for a caller off the loop; the
                #: loop's caller (`perform.address_listener`) hands it in.
                from ..console.perception_views import person_last_bearing

                seen = person_last_bearing(self._store, who, now=self._wall())
            if seen is None:
                return none
            if not relay.claim_head(who, reason=CLAIM_ADDRESSING, half_life_s=CEILING_S,
                                    yaw_deg=float(seen["yaw_deg"]),
                                    pitch_deg=float(seen.get("pitch_deg") or 0.0)):
                return none
            self._address_run = ""
            return {"look": rows.ADDRESS_LOOK_LAST_SEEN,
                    "bearing_deg": float(seen["yaw_deg"])}
        except Exception:  # noqa: BLE001 - a look never costs the line
            log.warning("bid: the addressing look at %r failed", who, exc_info=True)
            return none

    def addressed(self, run_id: Any) -> None:
        """BRIEF 473: the claimed line is run `run_id`; its speech end releases.

        The edge can land before this (a reply cancelled at its first PCM,
        326's race), in which case `_ended_runs` already holds it and the
        claim is released now."""
        if self._address_run is None:
            return
        rid = str(run_id or "")
        if not rid:
            self.unaddress()
            return
        self._address_run = rid
        if rid in self._ended_runs:
            self.unaddress()

    def note_answered(self) -> bool:
        """BRIEF 493 (3): HE ANSWERED -- a turn of his landed -- so the line
        he answered no longer holds the head. Bound in `app` to his `turns`
        row (`_addressing_answered`). Never raises."""
        return self.unaddress()

    def unaddress(self) -> bool:
        """BRIEF 473: release the addressing claim, if one is held. Never raises."""
        if self._address_run is None:
            return False
        self._address_run = None
        relay = self._relay
        if relay is None:
            return False
        try:
            return bool(relay.release_claim())
        except Exception:  # noqa: BLE001 - a release never breaks a reply
            log.warning("bid: the addressing claim was not released", exc_info=True)
            return False

    def note_speech_end(self, run_id: Any, *, reason: str = "") -> bool:
        """BRIEF 326: **THIS RUN'S SPEECH HAS STOPPED.** Never raises.

        The producer is `speaking_state.SpeakingWriter`'s FALLING EDGE, bound in
        `app._addressing_speech_ended` beside 260's own consumer of it. Returns
        whether a window was opened, for the test and for the caller.

        **WHY THAT EDGE AND NOT `turns.speech_outcome`.** The brief names the
        column and the column cannot answer: on the live driven path the first
        PCM chunk arrives 0.41 to 0.59 s AFTER the run's terminal, so
        `RECORDER.note_run_end` writes `speech_outcome = 'silent'` over a reply
        that has not made a sound yet and `audio.end` corrects it seconds later
        (`speaking_state.py`'s own measured paragraph, task 75 Part B). A reader
        of that column at this instant would withdraw the registrations of
        replies that were about to be spoken. The falling edge IS the state: it
        fires once per reply whichever edge ended it, it is already deduped by
        `note`'s change test, and it carries the run id the audio belonged to.

        **`reply_cancelled` WITHDRAWS AND NOTHING ELSE DOES.** It is one of a
        closed set of four words declared in `row_keys` (`SPEAKING_REASON_*`),
        it is the gateway's own name for the barge-in and abort paths, and it is
        NOT constant over the live population: of 294 delivered rung-4 acts on
        gx10-1, their runs' `turns.speech_outcome` reads `spoken` 259,
        `cancelled` 19, `silent` 13, none 3 (joined on the act row's run id,
        2026-10-30). A reply nobody heard is not evidence about how he received
        it, so it earns no row at all -- the same bargain the "delivered only"
        rule strikes one rung lower.
        """
        rid = str(run_id or "")
        if not rid:
            return False
        #: BRIEF 473: the line the head was claimed for is over.
        if self._address_run is not None and self._address_run == rid:
            self.unaddress()
        try:
            entry = self._awaiting.pop(rid, None)
            if entry is None:
                #: Remembered for the race above, and ONLY when nothing was
                #: waiting: a run whose entry was just consumed must not leave a
                #: word behind for a second registration to find.
                self._ended_runs[rid] = str(reason or "")
                self._ended_runs.move_to_end(rid)
                while len(self._ended_runs) > ENDED_RUNS_CAP:
                    self._ended_runs.popitem(last=False)
                return False
            return self._open_at_speech_end(entry.act, entry.posterior,
                                            reason=str(reason or ""))
        except Exception:  # noqa: BLE001 - an edge never breaks a reply
            log.warning("bid: the speech end of run %s was not consumed", rid,
                        exc_info=True)
            return False

    def _open_at_speech_end(self, act: dict[str, Any], posterior: str, *,
                            reason: str) -> bool:
        """Open the window NOW, or withdraw it. Under `note_speech_end`'s rules.

        **BRIEF 327 CLAUSE 2: `socket_closed` WITHDRAWS EXACTLY AS
        `reply_cancelled` DOES, AND IT IS A SECOND WORD AND NOT A SECOND
        RULE.** The bargain is the one 326 struck: a reply nobody heard is not
        evidence about how he received it, so it earns no row. The two words
        differ only in whose fault the silence was -- his barge, or this
        gateway losing the socket mid-reply (`session.aclose`) -- and that
        difference is kept in the COUNTERS and not in the behaviour.

        Of `row_keys`' four closed `SPEAKING_REASON_*` words, `clause_enqueued`
        is the RISING edge and never reaches here, `reply_drained` opens the
        window, and the other two withdraw. Before 327 the fourth had no writer
        at all, and the brief's premise about what a dropped socket arrived here
        spelled was wrong in the direction that matters: it was NOT
        `reply_cancelled` (that write happens in `_cancel_tts`, which `aclose`
        reaches after `_finish_turn`, and `SpeakingWriter.note`'s change test
        swallows the second edge). It was `reply_drained` -- so a reply whose
        socket died mid-speech OPENED a four-second window and earned a row
        scored on an answer to speech nobody heard the end of.
        """
        from ..row_keys import SPEAKING_REASON_CANCELLED, SPEAKING_REASON_CLOSED

        if reason == SPEAKING_REASON_CLOSED:
            self.speech_end_closed += 1
            return False
        if reason == SPEAKING_REASON_CANCELLED:
            self.speech_end_withdrawn += 1
            return False
        #: **BRIEF 329: TEN SECONDS, AND IT IS RYAN'S OWN RULING.** Decision
        #: 127, his words: "Learning from your replies: four seconds for a reply
        #: is too short, make it 10 seconds." This is the one site that opens a
        #: SPEECH-END window, so it is the one site that names the constant --
        #: the row's label and the window's read both come off the entry.
        self._pending.append(_Waiting(
            self._clock() + rows.SPOKEN_OUTCOME_WINDOW_S, act, posterior,
            rows.OUTCOME_FROM_SPEECH_END, _iso(self._wall()),
            rows.SPOKEN_OUTCOME_WINDOW_S))
        self.speech_end_opened += 1
        return True

    def _abandon_stale(self, now: float) -> None:
        """BRIEF 326: drop registrations whose speech never ended. No rows.

        13 of 294 delivered rung-4 acts have `turns.speech_outcome = 'silent'`
        and 3 have no mark at all (gx10-1, 2026-10-30): a run whose words were
        admitted and whose audio never opened never turns `_busy` True, so
        `SpeakingWriter.note` has no change to make and NO EDGE EVER FIRES.
        Counted, because 5.4% of raises waiting for ever is a wiring reading and
        not a detail -- and no row is written, because "the audio never
        happened" is not evidence about how he received it.
        """
        stale = [rid for rid, entry in self._awaiting.items()
                 if now >= entry.abandon_at]
        for rid in stale:
            self._awaiting.pop(rid, None)
            self.speech_end_abandoned += 1
        if stale:
            log.info("bid: %d registration(s) abandoned; their speech never "
                     "ended inside %.0f s", len(stale), rows.AWAIT_SPEECH_END_S)

    def score(self, *, attentive: dict[str, bool] | None = None,
              decider: Any = None) -> list[dict[str, Any]]:
        """Score every pending act whose window has closed. On the LEVEL.

        `attentive` is the roster's current reading per person -- a LEVEL, read
        now, not an edge remembered from the moment of the act. A person missing
        from it reads None, which is neutral.

        **TASK 158 D2 IS CONSULTED HERE AND CHANGES ONE FIELD.** `decider` is
        None on every process that did not wire it and on every box with
        `BRAIN_DECIDE_RESPONSE` off, and then this method is bit-for-bit what it
        was: `verdict_for`'s attentive-level class goes onto the row. With the
        knob on, the engine's answer replaces that class ONLY above the floor,
        and the live class travels to the row D2 writes either way, so the two
        are a labelled pair rather than one number replacing another.
        """
        now = self._clock()
        #: BRIEF 326: the leak bound on the awaiting map, taken here because
        #: this is the one method the social tick already calls every tick.
        self._abandon_stale(now)
        due = [entry for entry in self._pending if now >= entry.deadline]
        self._pending = [entry for entry in self._pending if now < entry.deadline]
        written: list[dict[str, Any]] = []
        held: list[_Waiting] = []
        for entry in due:
            deadline, act, posterior = entry.deadline, entry.act, entry.posterior
            who = act.get("who")
            level = None if attentive is None or not isinstance(who, str) \
                else attentive.get(who)
            verdict = verdict_for(attentive_after=level)
            verdict_by = rows.OUTCOME_BY_LEVEL
            #: BRIEF 327 CLAUSE 1: the window THIS ENTRY is being scored on,
            #: read at most once and handed to both consumers. See
            #: `_WindowRead`: the start is `entry.from_ts` -- the speech-end
            #: instant for a spoken act, the act's own `ts` for a frame -- so
            #: 158 D2 and the reply branch can no longer be looking at two
            #: different four-second windows for one act.
            window = _WindowRead(lambda e=entry: self._utterances(e))
            if decider is not None:
                #: **TASK 166: THE DECIDER'S CALL IS OFF THE LOOP, SO ITS
                #: ANSWER CAN ARRIVE ON A LATER TICK -- AND THIS ACT HAS TO
                #: STILL BE HERE WHEN IT DOES.** Before 166 the two lines
                #: above removed the act from `_pending` in the same breath as
                #: selecting it, asked once, wrote the row and dropped it, so a
                #: deferred answer had nothing to receive it and D2 would have
                #: been consulted-but-never-consumed: every row
                #: `fallback_reason: deferred` and the engine's verdict
                #: discarded, which is a feature on in the knobs and off in
                #: effect (ruled by the planning session 2026-10-13, option 1).
                #:
                #: WHETHER IT DEFERRED IS READ FROM THE DECIDER'S OWN COUNTER,
                #: never re-derived from the verdict it returned -- which is
                #: this module's established move (`decide.py:250`'s "count the
                #: outcome the owner recorded"), and the only honest one here,
                #: because a deferral and a genuine `live_verdict` answer are
                #: the same return value.
                key = str(act.get("ts") or deadline)
                before_deferred = _deferred_count(decider)
                #: WHETHER THE ENGINE'S ANSWER WAS THE ONE WRITTEN IS READ FROM
                #: THE DECIDER'S OWN `consumed` COUNTER, for `_deferred_count`'s
                #: reason above and not as a second derivation: `verdict`
                #: returns the LIVE verdict unchanged on every path that did not
                #: consume (the knob off, no utterance, a blind read, a failure,
                #: an answer under the floor), so a comparison of the two
                #: strings cannot tell "the engine agreed" from "the engine was
                #: never asked".
                before_consumed = int(getattr(decider, "consumed", 0) or 0)
                try:
                    verdict = decider.verdict(
                        act, live_verdict=verdict,
                        #: BRIEF 329: THE ENTRY'S WINDOW AND NOT THE MODULE'S.
                        #: Reached only by the fallback inside `verdict` (the
                        #: production path reads `window`), and a wrong span
                        #: here would be a second answer to "which window is
                        #: this act's" sitting one branch away from the right
                        #: one.
                        window_s=entry.window_s, at=self._wall(),
                        session_id=self._session_id, window=window)
                except Exception:  # noqa: BLE001 - an opinion never costs a row
                    log.warning("bid: the response decider raised", exc_info=True)
                    verdict = verdict_for(attentive_after=level)
                else:
                    if _deferred_count(decider) > before_deferred:
                        asks = self._deferred_asks.get(key, 0) + 1
                        if asks < rows.DEFER_MAX_ASKS:
                            #: HELD, and no row is written this tick: the row
                            #: is still written exactly once per act.
                            self._deferred_asks[key] = asks
                            held.append(entry)
                            continue
                        #: THE BOUND. The service has had its chances; the
                        #: live verdict is the honest answer and the giving up
                        #: is counted rather than silent.
                        self._deferred_asks.pop(key, None)
                        self.verdict_gave_up += 1
                        log.warning(
                            "bid: the response decider deferred %d times for "
                            "one act; scoring on the live verdict", asks)
                    elif self._deferred_asks.pop(key, None):
                        #: The answer arrived on a later tick and was used.
                        self.verdict_deferred += 1
                if int(getattr(decider, "consumed", 0) or 0) > before_consumed:
                    verdict_by = rows.OUTCOME_BY_DECIDER
            #: **BRIEF 326 CLAUSE 3: A VOICE TURN OF HIS INSIDE THE WINDOW IS
            #: POSITIVE, WHATEVER THE ATTENTIVE LEVEL SAYS.** Design 3.8's
            #: answered moment is the lived one: a person who REPLIED answered,
            #: and scoring that negative because the roster's level read False
            #: at the window's close -- he looked at his screen while speaking
            #: -- teaches the posterior the opposite of what happened.
            #:
            #: **IT IS THE LEVEL THIS REPLACES AND NEVER 158 D2**, which is why
            #: it is below the decider's block and not above it. The brief's
            #: clause names the level ("regardless of the attentive level") and
            #: says D2 is untouched; and pre-empting D2 here would not soften it
            #: but KILL it, because the one case D2 writes a row at all is an
            #: utterance in the act's window -- the same read, so every row it
            #: would ever write is a row this branch would have taken first.
            #: An engine answer consumed above its own floor is a verdict ABOUT
            #: that reply and strictly better informed than "there was one".
            #:
            #: **AND IT IS ASKED FOR A SPOKEN ACT ONLY, WHICH IS A NARROWING
            #: THE EXISTING SUITE FORCED AND NOT A SOFTENING.** Asked for every
            #: row, this reds `test_social_decide_response.py`'s
            #: `test_A_DECIDER_THAT_RAISES_LEAVES_THE_WRITERS_CLASS_UNTOUCHED`:
            #: that arm seeds a turn of his AND an inattentive level on a rung-2
            #: act and asserts NEGATIVE, so a reply branch over frames would
            #: have flipped a landed 158 D2 expectation -- and brief 326's
            #: clause 4 says in two places that nothing but the row count moves
            #: for rungs 0 to 3 ("rung 0 and 2 rows are byte-identical to before
            #: except the two new fields"). The arm is EVIDENCE and this code is
            #: what moved.
            #:
            #: It is also the right line on the merits. 3.8's answered moment is
            #: a reply to something the robot SAID; for a glance the robot said
            #: nothing, and a turn of his in the four seconds after one is not
            #: an answer to it -- it is him talking, which is what an
            #: `ambient_gate` opening is made of. This module's own header is
            #: explicit for that case: "OUTCOMES ARE SCORED ON THE LEVEL, never
            #: the edge."
            #:
            #: ASKED EVEN WHERE THE LEVEL ALREADY READS POSITIVE, deliberately:
            #: a short-circuit there would make `verdict_by: reply` appear only
            #: on the rows where the two DISAGREED, and a census of "how many
            #: outcomes a reply decided" would read the disagreements and call
            #: them the population.
            if (entry.window_from == rows.OUTCOME_FROM_SPEECH_END
                    and verdict_by == rows.OUTCOME_BY_LEVEL
                    and self._replied_in(window)):
                verdict = rows.OUTCOME_POSITIVE
                verdict_by = rows.OUTCOME_BY_REPLY
                self.verdict_by_reply += 1
            row = outcome_row(
                ts=_iso(self._wall()), act=act.get("why") or "", kind=act["kind"],
                rung=act["rung"], who=who, verdict=verdict,
                #: BRIEF 329: **THE WINDOW THIS ROW WAS ACTUALLY SCORED
                #: OVER**, off the entry: 10.0 for a spoken act (decision 127)
                #: and 4.0 for a frame. A constant read here would be the
                #: label-not-the-arithmetic fault at the one field a census of
                #: the two populations depends on.
                level=level, window_s=entry.window_s, posterior=posterior,
                #: BRIEF 325: **FROM THE ACT ROW, WHICH CARRIED IT FROM THE
                #: DECISION.** `act` here is the `act_row` dict this answerer
                #: registered, not a row fetched back out of the ledger, so this
                #: is a field read off an object in hand and not a join. `""`
                #: for every act with no agenda item behind it.
                origin=str(act.get("origin") or ""),
                #: BRIEF 326: both read off the entry, which is the one place
                #: that knows which instant the window opened at and which
                #: decider spoke for this row.
                window_from=entry.window_from, verdict_by=verdict_by,
                #: BRIEF 632: from the act row, never joined.
                engaged=bool(act.get("engaged")))
            self._append(row)
            self.outcomes += 1
            written.append(row)
        #: Back on the pending list, at their own deadlines, so the next tick
        #: asks again. Appended rather than prepended: order within one tick is
        #: the deadline's and not this loop's.
        self._pending.extend(held)
        return written

    def _utterances(self, entry: _Waiting) -> tuple[str, int]:
        """THE one read of his turns inside this entry's window, and its denominator.

        **THE POPULATION IS THE RULE'S AND THE READER IS THE ONE THAT EXISTS.**
        `decide.first_utterance_in_window` is already the tree's reader of this
        exact question -- `session_id` plus `role='user'` plus
        `source IN ('voice','web')` off `row_keys.HIS_TURN_SOURCES`, with the
        window applied in Python because this store's `ts` is ISO text and three
        different SQL bounds against it have each cost a wrong answer. Spelling
        it again here would be a second population for one question, which is
        the fault that module's own docstring was written about.

        **THE START IS THE ENTRY's `from_ts` AND NOTHING ELSE** (brief 327): the
        instant the window opened, which for a spoken act is the end of the
        speech and for a frame is the act's own `ts`. `_Waiting` set the word and
        the instant together, so neither this nor D2 computes one.

        **AND THE SPAN IS THE ENTRY's TOO** (brief 329): 10 s from a speech
        end (decision 127, "four seconds for a reply is too short, make it 10
        seconds") and 4 s from a frame. The read and the row's `window_s` come
        off the same field, so a row can never label a window this read did
        not take.

        **THE SESSION IS THE ANSWERER'S**, which owns it (`app.py` passes
        `cfg.session_id`), for the reason the response decider gives at its own
        read: a second copy would be a second source of truth for the one field
        that decides whose turns are counted, and an unfiltered population is
        this repository's oldest fault. With no session id this returns a BLIND
        read -- `("", 0)` -- and not a silent window: a box that cannot say
        whose turn it is does not get to call anything a reply, and it does not
        get to tell the engine he said nothing either.
        """
        if not self._session_id or not entry.from_ts:
            return "", 0
        try:
            from .decide import first_utterance_in_window

            return first_utterance_in_window(
                self._store, session_id=self._session_id,
                after_ts=entry.from_ts, window_s=entry.window_s,
                #: BRIEF 571 (a): room speech answers a spoken act only.
                spoken=entry.window_from == rows.OUTCOME_FROM_SPEECH_END)
        except Exception:  # noqa: BLE001 - an unreadable store is a blind read
            log.warning("bid: the window's turns could not be read", exc_info=True)
            return "", 0

    def _replied_in(self, window: _WindowRead) -> bool:
        """BRIEF 326: did a voice turn of HIS land inside this window?

        **BRIEF 327: THE READ IS NO LONGER TAKEN HERE**, it is asked for. The
        population, the reader and the session are all `_utterances`'s now, and
        the pair this receives is the SAME pair 158 D2 was handed -- one read of
        his turns per act, from one start. What is left here is the predicate.

        **IT READS THE DENOMINATOR WITH THE ZERO.** `""` from "he said nothing"
        and `""` from "this read is blind" are the same value and mean opposite
        things: a blind read is NOT a silent window, so it falls through to the
        level exactly as the pre-326 code did.
        """
        utterance, seen = window()
        #: `bool(seen)` IS BELT AND BRACE AND THE SWEEP SAYS SO: a non-empty
        #: utterance implies a non-zero denominator, so dropping it changes no
        #: answer (mutation M15 found no arm). It stays because the pair is the
        #: convincing-zero rule written down at the one place a zero here would
        #: reach a posterior, and a later reader of that function's contract
        #: should find both halves asked.
        return bool(seen) and bool(utterance)

    # ---- the seams ---------------------------------------------------

    def _send(self, rung: int, who: Any, *, valence: float = 0.0,
              beeps: bool = True, facing: bool = True,
              look_at: str | None = None,
              emotion: str | None = None,
              ) -> tuple[int, list[str], str | None]:
        """The rung's frames, through `broadcast_robot`. Returns (queued, parts, render).

        Rung 0 is a policy on the relay rather than a frame of its own: the relay
        is the one writer of the gaze slot (design 3.1), so a glance is set as a
        policy and the relay pushes the targets. Its "queued" is therefore the
        relay's own client count, which is what `delivered` has to mean for it.

        A COMPOSED RUNG IS DELIVERED IF ANY PART WAS, and the parts that went are
        what the row names: a rung 2 whose tick was suppressed by `beeps` is still
        a delivered glance and emotion, and the row says so by carrying two parts
        rather than three (task 136 D3).
        """
        parts, render = compose(rung, valence=valence, beeps=beeps)
        if not parts:
            return (0, [], None)
        queued = 0
        sent: list[str] = []
        try:
            for part in parts:
                if part == rows.ACT_GLANCE:
                    got = self._glance(who, look_at=look_at)
                elif part == "emotion":
                    got = self._emotion(rung, valence, facing=facing, tag=emotion)
                else:
                    got = self._sfx()
                if got > 0:
                    sent.append(part)
                queued = max(queued, got)
        except Exception:  # noqa: BLE001 - an act never costs a turn
            log.warning("bid: send failed (rung %s)", rung, exc_info=True)
            return (0, sent, render)
        return (queued, sent, render if "sfx" in sent else None)

    def _emotion(self, rung: int, valence: float, *, facing: bool = True,
                 tag: str | None = None) -> int:
        """The emotion frame for a rung. Tag and intensity are the plan's.

        TASK 156 (b): `facing=False` forbids this animation from moving where the
        head points, and APPLIES TO EVERY EMOTION-BEARING RUNG rather than only to
        `RUNG_COMPOSED`. The brief says "a composed act's animation", and read as
        the rung constant that would miss the rung the symptom actually comes
        from: an ANSWER is rung 0 or 1 (`answerable`/`rung_for`), and rung 1 IS
        the bare `curious` emotion (`RUNG1_TAG`) whose 49 deg sway at weight 2.0
        is what Ryan saw during replies. Bounding only rung 2 would leave every
        answer swaying and the fix would read as landed.
        """
        if rung == rows.RUNG_VALENCE:
            tag = valence_tag(valence)
            if tag is None or tag == rows.RUNG3_FORBIDDEN_TAG:
                return 0
            intensity = min(rows.RUNG3_MAX_INTENSITY,
                            rows.RUNG3_MAX_INTENSITY * abs(valence))
        elif rung == rows.RUNG_COMPOSED:
            tag, intensity = RUNG1_TAG, rows.RUNG2_INTENSITY
        else:
            #: BRIEF 467 (1): a wordless occasion's emotion is the mood's tag,
            #: at rung 1's own low intensity.
            tag, intensity = (tag or RUNG1_TAG), RUNG1_INTENSITY
        if self._hub is None:
            return 0
        queued, _dropped = self._hub.broadcast_robot(
            self._session_id, build_emotion(tag, intensity, facing=facing))
        return int(queued)

    def _sfx(self) -> int:
        """Rung 2's tick, as a STAND-IN. `face_lock` is a camera fact on the Pi
        (`body/sfx.py:58`) and the bank D3 asks for does not exist, so the row
        says `render: standin_tick` rather than letting a borrowed sound pass for
        the one the design wanted."""
        from ..body.v2 import build_sfx
        if self._hub is None:
            return 0
        queued, _dropped = self._hub.broadcast_robot(
            self._session_id, build_sfx(rows.SFX_FACE_LOCK))
        return int(queued)

    def _glance(self, who: Any, *, look_at: str | None = None) -> int:
        from ..body.gaze_policy import Glance
        if self._relay is None:
            return 0
        dwell = sum(rows.GLANCE_ASIDE_DWELL_S) / 2.0
        policy: Any = None
        if look_at:
            #: BRIEF 449 x 452 (6): A LOOK TURNS THE HEAD TO THE THING, through
            #: the `[LOOK:]` tag's own route and hold. None when the room has
            #: no bearing for it -- the head is never turned toward an absence,
            #: and the act falls back to the face glance it always was.
            from ..body.look import glance_for

            try:
                #: BRIEF 521: resolved ahead on a worker thread by a caller on
                #: the loop (`resolve_look`); read here only when it was not.
                ahead = self._looks.pop(look_at, _UNREAD)
                policy = (glance_for(self._store, look_at, now=self._wall())
                          if ahead is _UNREAD else ahead)
            except Exception:  # noqa: BLE001 - an unresolved thing is a face glance
                log.warning("bid: the look at %r did not resolve", look_at,
                            exc_info=True)
                policy = None
        if policy is None:
            policy = Glance(who=who if isinstance(who, str) else None, dwell_s=dwell)
        self._relay.set_policy(policy, now=self._clock())
        robots = getattr(self._hub, "robot_clients", None)
        if callable(robots):
            return int(len(robots(self._session_id) or ()))
        return 1 if self._hub is not None else 0

    def _act_pressure(self, who: Any) -> float:
        """BRIEF 484 (12): the last act on `who`'s pressure now (0.0 with none).
        The moment keeps `at + ACT_COOLDOWN_S` (`_cooldowns`), so `at` is read
        back from it and the persisted shape is unchanged."""
        if not isinstance(who, str):
            return 0.0
        until = getattr(self._moment, "_cooldowns", {}).get(who)
        if until is None:
            return 0.0
        from mind.common import pressure

        return pressure(float(until) - rows.ACT_COOLDOWN_S, now=self._clock(),
                        weight=rows.ACT_W, half_life=rows.ACT_COOLDOWN_S)

    def _append(self, row: dict[str, Any]) -> None:
        try:
            self._store.append("ledger", {"source": rows.SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001
            log.warning("bid: ledger append failed", exc_info=True)

    def _count_cause(self, row: Mapping[str, Any]) -> None:
        """BRIEF 367 (4): a DELIVERED act counted by its state (`last_bid.state_of`)."""
        from . import last_bid

        state = last_bid.state_of(row)
        self.by_cause[state] = self.by_cause.get(state, 0) + 1
        if state in last_bid.WANTLESS_STATES:
            self.wantless += 1

    def describe(self) -> dict[str, Any]:
        return {"acts": self.acts, "delivered": self.delivered,
                #: BRIEF 367 (4): beside the total, the DELIVERED acts that had
                #: nothing to say, and every delivered act by its state -- a
                #: want, a cause and no want, neither, or an answer to his look.
                "wantless": self.wantless,
                "by_cause": dict(sorted(self.by_cause.items())),
                "declined": self.declined, "outcomes": self.outcomes,
                #: BRIEF 389: the boot hold's refusals of an answer, by reason,
                #: and what is left of the minute after boot.
                "declined_by": dict(sorted(self.declined_by.items())),
                "boot_hold_left_s": round(self.boot_hold_left(), 3),
                "pending": len(self._pending), "plainer": self.plainer,
                #: BRIEF 326: the raise's own four. `awaiting` non-zero is a
                #: remark being spoken right now; `abandoned` non-zero is a run
                #: whose speech never ended, and `opened` at zero over a day
                #: with raises is an unwired edge -- which is the one fault a
                #: deferred registration can have and which no row would show.
                "awaiting": len(self._awaiting),
                "speech_end_opened": self.speech_end_opened,
                "speech_end_withdrawn": self.speech_end_withdrawn,
                #: BRIEF 327 CLAUSE 3: beside `withdrawn` and DISJOINT from it.
                #: `withdrawn` is his barge (`reply_cancelled`); this is the
                #: gateway losing the socket mid-reply (`socket_closed`, whose
                #: writer this brief added). Both withdrew and neither wrote a
                #: row, and a day of one reads nothing like a day of the other.
                "speech_end_closed": self.speech_end_closed,
                "speech_end_abandoned": self.speech_end_abandoned,
                "verdict_by_reply": self.verdict_by_reply,
                #: BRIEF 329: **BOTH WINDOWS, BY NAME, IN ONE GET.** A knob's
                #: state is read from the running child and never from a brief
                #: (CLAUDE.md, EVIDENCE), and a constant that decides how long
                #: the robot waits for his answer is no different. Named in
                #: pairs because one key would leave a reader of a
                #: `window_s: 4.0` row unable to tell a FRAME from a remark on
                #: a box that does not have this landing.
                "spoken_window_s": rows.SPOKEN_OUTCOME_WINDOW_S,
                "frame_window_s": rows.OUTCOME_WINDOW_S}


__all__ = [
    "ANSWER_ENV",
    "compose",
    "valence_tag",
    "RUNG1_INTENSITY",
    "RUNG1_TAG",
    "Answerer",
    "WRITER",
    "act_row",
    "answer_want",
    "answerable",
    "outcome_row",
    "rung_for",
    "verdict_for",
]
