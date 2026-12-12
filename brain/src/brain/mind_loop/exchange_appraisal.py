"""BRIEF 628: how each exchange landed reaches the mood.

Decision 231, his words: "if I do something it dislikes once, more or less no
change, but if I keep doing something it doesn't like it's mood shift should
accellerate like a person's might." Before this nothing read how his words
landed: the route's dv/da are deliberately ignored (`route_effects.apply`) and
the subconscious can raise a `feel` episode and no more, so a conversation
could not move the mood at all.

THE APPRAISAL. After each exchange -- his turn and the robot's reply -- ONE
Tier B judgement of how it landed FOR THE ROBOT: `liked`, `disliked` or
`nothing`, how strongly (0 to 2), the cause in a few words (what he did or
said: teased it, thanked it, cut it off) and at most one emotion tag. It is
made from the exchange's text, the robot's mood, stance, tastes and warmth
toward him, and the robot's OWN emotion tags in its reply (what it expressed
is evidence of what it felt). It is a judgement; there is no word list.

WHICH MODEL. Tier B, gx10-2's, the way the mind's other Tier B judgements
are made (`subconscious`, `predict`, `loom`): one `complete_json` at the
ambient priority under the consumer tag `CONSUMER`. Never the reply's model
(Tier A). Not the closed-question decision engine (`brain.decision`): its
`Question` admits 2 to 6 options and generates nothing, and the cause is a
few words of the model's own (task 314 found the same of the verdict's
target).

WHEN. It starts at the reply's LAST TOKEN: `RunEngine._finalize` hands the
finished exchange to `exchange` (the engine's `exchange_done` hook), and
nothing is asked before that. It is deferrable work under 598's hold: it does
not start while a reply is coming or being spoken or his turn is being
admitted (`scheduler.hold.wait_to_start`), and its call runs in its own
deferrable scope, so a reply becoming certain aborts it in flight
(`ModelGateway.abort_deferrable`) and it is asked again after. The task is
made in a FRESH context: `_finalize` runs inside the reply's own
`deferrable.outside()`, and a task that inherited it would never wait.

ABORTED ON HIS ONSET (decision 216). His speech onset (`on_onset`, from
`BrainApp._on_speech_onset`) aborts a call in flight, as it does the fold.
Nothing is lost: the exchange stays pending, and the next exchange's
appraisal covers both. A reply he cut off is pending the same way. A new
exchange while an appraisal is still waiting or in flight supersedes it the
same way: one call, covering every exchange not yet appraised.

WHAT IT MOVES. `mood.exchange_row`: a push of 627's fast layer by `DISLIKE`
or `LIKE` times the strength, its cause `"<who>:<what>"`, so the same cause
repeated meets 627's momentum; the episode it names, if any, raised. The
standing causes for this person are shown to the model with the instruction
to reuse their words for the same thing, which is what lets a repeat meet its
trace. An exchange that lands as nothing moves nothing and writes no push.

THE RECORD. Each appraisal is one `ledger` row, `source='mood'`, event
`mood.exchange`, with its verdict, cause and what it applied, for the
console. Decision 220: it lands live; there is no switch.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import logging
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from mind.common import DEFAULT_TZ, MISHEARD_WORD_LINE, append_ledger, as_float, read_state

from mind import mood as mood_engine
from mind import people as people_engine

from ..context.emotion_tags import parse_reply
from ..gateway import AmbientAborted, AmbientHeld, BadJson, JsonRequest, deferrable
from ..scheduler.hold import wait_to_start
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.exchange_appraisal")

WRITER = "brain.mind_loop"
#: The gateway's consumer tag, and the deferrable scope's name.
CONSUMER = "exchange_appraisal"
LEDGER_SOURCE = mood_engine.LEDGER_SOURCE
LEDGER_EVENT = "mood.exchange"

TIER = "b"
PRIORITY = 1
#: Nobody waits on it; the bound only keeps a wedged call from holding the
#: next exchange's appraisal. The subconscious's Tier B call is 3 s on a
#: longer prompt and a longer answer.
DEADLINE_S = 6.0
#: `{"landed": "disliked", "strength": 2, "cause": "<six words>", "feeling":
#: "affectionate"}` is under 40 tokens; twice that is the margin.
MAX_TOKENS = 80
#: BRIEF 949: `"raised": "yes", "on_raised": "no"` is about 15 more.
MAX_TOKENS_RAISED = 100
#: BRIEF 721: sampled as JUDGING (`turn/sampling.py`, `TABLE`); no temperature of its own.

#: Exchanges one appraisal covers at most (a run of aborts piles them up);
#: the oldest go first. Each side's text is cut to `TEXT_CHARS`.
PENDING_MAX = 4
TEXT_CHARS = 600
#: A cause is a few words: at most this many, and this many characters.
CAUSE_WORDS = 6
CAUSE_CHARS = 48
#: The standing causes shown for this person, most-pressed first.
STANDING_MAX = 6
#: The cause's `who` when the speaker has no name.
SOMEONE = "someone"

APPRAISED = "appraised"
FAILED = "failed"

SYSTEM = (
    "You are the inner feelings of a small robot on a desk. Judge how one "
    "exchange of a conversation (what the person said, and the robot's reply) "
    "landed FOR THE ROBOT, given its mood, its tastes, how warm it is toward "
    "the person, and what it expressed in its own reply (its emotion tags are "
    "evidence of what it felt). Most exchanges land as nothing: ordinary "
    "talk, questions and requests are nothing unless something in them "
    "touched the robot.\n"
    "Answer with:\n"
    "- landed: liked, disliked or nothing.\n"
    "- strength: 0 to 2: 1 a little, 2 clearly; 0 with nothing.\n"
    "- cause: what the person did or said, in a few words, from the "
    "robot's side (for example: teased it, thanked it, cut it off, ignored its "
    "question, shared something it cares about, repeated a thing it had asked "
    "him not to); empty with nothing. If it is the same kind of thing as one "
    "of the standing causes listed, use that cause's words exactly.\n"
    "- feeling: at most one emotion the exchange left the robot with, or empty.\n"
    #: BRIEF 775: his words are machine-heard; a slip is read by what fits.
    + MISHEARD_WORD_LINE
)


#: BRIEF 949 (design 3.3 (4)): the two fields the schema gains when a raised
#: taste is handed over. They can only REFUSE it: `raised` no (the thing was
#: not in fact the subject) and `on_raised` no (the exchange did not land on
#: it); they never choose or widen a taste.
RAISED = "raised"
ON_RAISED = "on_raised"
YES, NO = "yes", "no"
RAISED_ASK = (
    "The robot's own match found a thing it has a taste for in what the person "
    "said (named below as the raised taste). Also answer:\n"
    "- raised: yes if that thing was in fact the subject of what the person "
    "said, else no.\n"
    "- on_raised: yes if how the exchange landed (liked or disliked) was about "
    "that thing, else no."
)


def schema(raised: bool = False) -> dict[str, Any]:
    props: dict[str, Any] = {
        "landed": {"type": "string", "enum": list(mood_engine.LANDED)},
        "strength": {"type": "integer", "minimum": 0,
                     "maximum": mood_engine.EXCHANGE_STRENGTH_MAX},
        "cause": {"type": "string"},
        "feeling": {"type": "string", "enum": ["", *mood_engine.EMOTION_TAGS]},
    }
    required = ["landed", "strength", "cause", "feeling"]
    if raised:
        props[RAISED] = {"type": "string", "enum": [YES, NO]}
        props[ON_RAISED] = {"type": "string", "enum": [YES, NO]}
        required += [RAISED, ON_RAISED]
    return {"type": "object", "additionalProperties": False, "required": required,
            "properties": props}


# ------------------------------------------------------------ the exchange


@dataclass(frozen=True)
class Exchange:
    """One exchange: his words, the robot's spoken reply and its own tags."""

    heard: str
    said: str
    tags: tuple[str, ...]
    who: str
    run_id: str
    #: He spoke again before the reply finished (the run did not end FINAL).
    cut_off: bool = False
    #: BRIEF 949: the taste his turn raised, chosen by code at the turn
    #: (`mind.taste_raised.Raised.as_row`: key, label, felt, L), or None.
    raised: Any = None


def raised_of(batch: Sequence[Exchange]) -> dict[str, Any] | None:
    """BRIEF 949: the raised taste an appraisal is handed: the newest
    exchange's of the batch that has one."""
    for ex in reversed(list(batch)):
        if isinstance(ex.raised, dict) and ex.raised.get("key"):
            return ex.raised
    return None


def who_key(who: str | None) -> str:
    """The cause's `who`: the speaker's name as a key, or `SOMEONE`."""
    key = re.sub(r"[^a-z0-9]+", "_", str(who or "").strip().lower()).strip("_")
    return key or SOMEONE


def cause_words(text: Any) -> str:
    """A cause in a few words, lower case, on one line: the KEY the momentum
    is kept under, so the same words spelt twice are one cause."""
    words = re.sub(r"[^a-z0-9' ]+", " ", str(text or "").lower()).split()
    return " ".join(words[:CAUSE_WORDS])[:CAUSE_CHARS].strip()


@dataclass(frozen=True)
class Verdict:
    landed: str
    strength: int
    cause: str
    feeling: str
    #: BRIEF 949: the appraisal's yes to the raised taste (False when none was
    #: handed, or its answer is anything but yes: it can only refuse).
    raised: bool = False
    on_raised: bool = False


def validate(reply: Any, *, raised: bool = False) -> Verdict | None:
    """The answer, or None for one that is not an answer. A liked or disliked
    of strength 0 is nothing. BRIEF 949: with a raised taste handed, its two
    fields read yes only as the literal yes; `on_raised` needs `raised`."""
    if not isinstance(reply, dict):
        return None
    if raised:
        got = validate(reply)
        if got is None:
            return None
        is_raised = reply.get(RAISED) == YES
        from dataclasses import replace

        return replace(got, raised=is_raised,
                       on_raised=is_raised and reply.get(ON_RAISED) == YES
                       and got.landed != mood_engine.LANDED_NOTHING)
    landed = reply.get("landed")
    strength = reply.get("strength")
    feeling = reply.get("feeling", "")
    if landed not in mood_engine.LANDED:
        return None
    if isinstance(strength, bool) or not isinstance(strength, int):
        return None
    if feeling not in ("", *mood_engine.EMOTION_TAGS):
        return None
    strength = max(0, min(mood_engine.EXCHANGE_STRENGTH_MAX, strength))
    if landed == mood_engine.LANDED_NOTHING or strength == 0:
        return Verdict(mood_engine.LANDED_NOTHING, 0, "", "")
    from mind.engagement import CAUSE_WORDS

    cause = cause_words(reply.get("cause")) or "something"
    #: BRIEF 944 (rider): a cause minted in engagement's own words is kept
    #: under their line words, never on engagement's key.
    return Verdict(landed, strength, CAUSE_WORDS.get(cause, cause), str(feeling))


# ------------------------------------------------------------- the prompt


def standing_causes(state: dict[str, Any] | None, who: str, now: float) -> list[str]:
    """The live traces for this person, most-pressed first, as their words."""
    from mind.engagement import CAUSE_WORDS

    prefix = f"{who}:"
    held = []
    for cause in ((state or {}).get("traces") or {}):
        #: BRIEF 944 (rider): engagement's own causes are not the appraisal's
        #: to copy; shown, their words were minted back onto one shared key.
        if str(cause).startswith(prefix) and str(cause)[len(prefix):] not in CAUSE_WORDS:
            t = mood_engine.trace_now(state or {}, cause, now)
            if abs(t) >= mood_engine.TRACE_FLOOR:
                held.append((abs(t), str(cause)[len(prefix):]))
    held.sort(key=lambda item: -item[0])
    return [words for _t, words in held[:STANDING_MAX]]


def _warmth_line(store: Any, who: str) -> str:
    try:
        people = people_engine.load(store).get("people") or {}
        key = people_engine.person_key(people, who)
        record = people.get(key) if key else None
    except Exception:  # noqa: BLE001 - a person unread is a line unsaid
        return ""
    if not isinstance(record, dict) or "warmth" not in record:
        return ""
    w = as_float(record.get("warmth"))
    feel = ("warm" if w >= mood_engine.ARRIVAL_WARM_AT
            else "cool" if w <= mood_engine.ARRIVAL_COOL_AT else "neutral")
    return f"Its warmth toward {who}: {feel} ({w:+.2f})"


def _clip(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= TEXT_CHARS else text[:TEXT_CHARS - 1] + "…"


def user_message(store: Any, batch: Sequence[Exchange], *, now: float) -> str:
    mood = read_state(store, mood_engine.STATE) or {}
    taste = read_state(store, "mind.taste") or {}
    who = batch[-1].who or "Someone"
    lines = ["About the robot:"]
    if mood.get("mood_line"):
        lines.append(str(mood["mood_line"]))  # rule 70's line carries its "Mood:"
    stance = (mood.get("stance") or {}).get("line")
    if stance:
        lines.append(f"Stance: {stance}")
    for key in ("line", "concept_line"):
        if taste.get(key):
            lines.append(str(taste[key]))
    warmth = _warmth_line(store, who) if batch[-1].who else ""
    if warmth:
        lines.append(warmth)
    standing = standing_causes(mood, who_key(batch[-1].who), now)
    lines.append("Standing causes: " + ("; ".join(standing) if standing else "none"))
    raised = raised_of(batch)
    if raised is not None:
        felt = as_float(raised.get("felt"))
        lines.append(f"Raised taste: {raised.get('label')} (it "
                     f"{'likes' if felt > 0 else 'dislikes'} it, felt {felt:+.2f})")
        lines.append(RAISED_ASK)
    lines.append("")
    lines.append("The exchange:" if len(batch) == 1
                 else f"The last {len(batch)} exchanges, oldest first, judged as one:")
    for ex in batch:
        lines.append(f"{ex.who or 'Someone'} said: \"{_clip(ex.heard)}\"")
        reply = f"The robot replied: \"{_clip(ex.said)}\""
        if ex.tags:
            reply += f" (its emotion tags: {', '.join(ex.tags)})"
        if ex.cut_off:
            reply += f" -- {ex.who or 'the person'} spoke over it before it finished"
        lines.append(reply)
    return "\n".join(lines)


# ------------------------------------------------------------ the faculty


class ExchangeAppraiser:
    """The one appraisal in flight and the exchanges it has not covered yet.

    `exchange` and `on_onset` are synchronous, never block and never raise:
    the first is called from the reply's terminal, the second from the VAD's
    onset."""

    def __init__(self, store: Any, gateway: Any, *, hold: Callable[[], Any] | None = None,
                 now: Callable[[], float] = time.time, tz: str = DEFAULT_TZ,
                 session_id: str = "reachy",
                 ahead: Callable[[], Awaitable[None]] | None = None) -> None:
        self.store = store
        #: BRIEF 646: the afterthought check is time-bound and goes first; the
        #: appraisal is not, and waits for it (`Afterthought.ahead`).
        self.ahead = ahead
        self.gateway = gateway
        self._hold = hold or (lambda: getattr(gateway, "ambient_hold", None))
        self.now = now
        self.tz = tz
        self.session_id = session_id
        self.pending: list[Exchange] = []
        self.task: asyncio.Task[Any] | None = None
        self.scope: deferrable.DeferrableScope | None = None
        self.counters: dict[str, int] = {
            "exchanges": 0, APPRAISED: 0, "pushed": 0, "nothing": 0, FAILED: 0,
            "aborted_onset": 0, "superseded": 0}

    # -- the two entries --------------------------------------------------

    def exchange(self, *, heard: str, said: str, who: str | None, run_id: str,
                 session_id: str, final: bool, raised: Any = None) -> bool:
        """The reply's last token: one exchange is complete. True when it was
        taken. A FINAL reply starts the appraisal of every pending exchange;
        one he cut off waits for his next."""
        try:
            if session_id != self.session_id or not str(heard or "").strip():
                return False
            speech, tags, _cues = parse_reply(str(said or ""), head=True)
            emotions = tuple(t.param for t in tags if t.is_emotion and t.param)
            if not speech.strip() and not emotions:
                return False
            self.pending.append(Exchange(heard=str(heard), said=speech.strip(), tags=emotions,
                                         who=str(who or ""), run_id=str(run_id),
                                         cut_off=not final,
                                         raised=dict(raised) if isinstance(raised, dict)
                                         else None))
            del self.pending[:-PENDING_MAX]
            self.counters["exchanges"] += 1
            if self.task is not None and not self.task.done():
                #: One call covers every exchange not yet appraised.
                self.counters["superseded"] += 1
                self._stop("a newer exchange")
            if final:
                #: A FRESH context: `_finalize` runs inside the reply's own
                #: `deferrable.outside()`, and a task that inherited it would
                #: neither wait on the hold nor be deferrable.
                loop = asyncio.get_running_loop()
                self.task = loop.create_task(self._appraise(),
                                             context=contextvars.Context())
            return True
        except Exception:  # noqa: BLE001 - an appraisal never costs the turn
            log.exception("exchange: the exchange of %s could not be taken", run_id)
            return False

    def on_onset(self) -> bool:
        """Decision 216: his speech onset aborts the appraisal's call in
        flight. The exchanges stay pending; the next exchange's appraisal
        covers them. True when a call was aborted."""
        try:
            if self.scope is None or self.task is None or self.task.done():
                return False
            self.counters["aborted_onset"] += 1
            self._stop("speech onset")
            log.info("exchange: his speech onset stopped the appraisal (%d pending); "
                     "the next exchange's covers it", len(self.pending))
            return True
        except Exception:  # noqa: BLE001 - an abort never breaks an onset
            log.debug("exchange: the onset abort failed", exc_info=True)
            return False

    def _stop(self, reason: str) -> None:
        scope = self.scope
        for call in list(getattr(scope, "calls", ()) or ()):
            with contextlib.suppress(Exception):
                call.abort(reason, force=True)
        if self.task is not None:
            self.task.cancel()

    # -- the call -----------------------------------------------------------

    async def _appraise(self) -> dict[str, Any] | None:
        while True:
            await wait_to_start(self._hold(), tier_b=True)
            if self.ahead is not None:
                with contextlib.suppress(Exception):
                    await self.ahead()
            batch = list(self.pending)
            if not batch:
                return None
            t0 = time.monotonic()
            with deferrable.deferrable(CONSUMER, nested=True) as scope:
                self.scope = scope
                try:
                    reply, error = await self._call(batch), None
                except AmbientAborted:
                    reply, error = None, None if scope.lost else "aborted"
                except AmbientHeld as exc:
                    reply, error = None, f"held: {exc}"
                except BadJson as exc:
                    reply, error = None, f"bad_json: {exc}"
                except TimeoutError:
                    reply, error = None, "deadline"
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - a failed call moves nothing
                    reply, error = None, f"{type(exc).__name__}: {exc}"
                finally:
                    self.scope = None
            if scope.lost:
                #: 598: a reply became certain; it waits that out and asks again.
                log.info("exchange: the appraisal lost its call to a reply coming; it "
                         "is asked after the reply")
                continue
            ms = int((time.monotonic() - t0) * 1000)
            taken = {id(ex) for ex in batch}
            self.pending = [ex for ex in self.pending if id(ex) not in taken]
            return self.apply(batch, reply, error=error, ms=ms)

    async def _call(self, batch: Sequence[Exchange]) -> Any:
        if self.gateway is None:
            raise RuntimeError("no gateway")
        req = JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user",
                       "content": user_message(self.store, batch, now=self.now())}],
            schema=schema(raised_of(batch) is not None), schema_name="exchange_appraisal",
            max_tokens=MAX_TOKENS_RAISED if raised_of(batch) is not None else MAX_TOKENS,
            **_sampling.request_kwargs(_sampling.JUDGING), tags={"consumer": CONSUMER})
        return await asyncio.wait_for(self.gateway.complete_json(req), DEADLINE_S + 1.0)

    # -- the effect ---------------------------------------------------------

    def apply(self, batch: Sequence[Exchange], reply: Any, *, error: str | None = None,
              ms: int = 0) -> dict[str, Any]:
        """One appraisal: the push, the episode, and its ledger row."""
        now = self.now()
        handed = raised_of(batch)
        verdict = None if error else validate(reply, raised=handed is not None)
        row: dict[str, Any] = {
            "event": LEDGER_EVENT, "ts": now, "run_ids": [ex.run_id for ex in batch],
            "covers": len(batch), "ms": ms, "tier": TIER}
        scale = 1.0
        if handed is not None:
            row["raised_taste"] = str(handed.get("key"))
        if verdict is None:
            self.counters[FAILED] += 1
            row.update(outcome=FAILED, error=error or "not an answer")
            append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
            return row
        self.counters[APPRAISED] += 1
        row.update(outcome=APPRAISED, landed=verdict.landed, strength=verdict.strength,
                   feeling=verdict.feeling)
        cause = f"{who_key(batch[-1].who)}:{verdict.cause}"
        if handed is not None:
            from mind import taste_raised

            row.update({RAISED: verdict.raised, ON_RAISED: verdict.on_raised})
            if verdict.on_raised:
                #: Design 3.3 (4): today's push scaled by 1 + g·L; the cause
                #: records the taste id (the row's `raised_taste`).
                scale = taste_raised.scale(as_float(handed.get("L")))
                row["scale"] = round(scale, 4)
            if verdict.raised:
                #: Design 3.3 (5): freshness rises only when raised is yes.
                try:
                    row["fresher"] = bool(taste_raised.confirm_raised(
                        self.store, str(handed.get("key")), now))
                except Exception:  # noqa: BLE001 - F unmoved never costs the push
                    log.warning("exchange: the raised taste's freshness was not moved",
                                exc_info=True)
        #: `exchange_row` is the one judge of "moves nothing": a `nothing`
        #: reads and writes no row there.
        applied = mood_engine.exchange_row(
            self.store, now, landed=verdict.landed, strength=verdict.strength, cause=cause,
            feeling=verdict.feeling, nuance=verdict.cause, tz=self.tz, scale=scale)
        if verdict.landed == mood_engine.LANDED_NOTHING:
            self.counters["nothing"] += 1
        else:
            row["cause"] = cause
            row["pushed"] = bool(applied)
        if applied:
            self.counters["pushed"] += 1
            row.update(dv=round(as_float(applied.get("dv")), 4),
                       da=round(as_float(applied.get("da")), 4),
                       trace=round(as_float(applied.get("trace")), 4),
                       #: BRIEF 847: the trace's multiplier it met.
                       mult=round(as_float(applied.get("mult"), 1.0), 4))
        append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
        return row

    def health(self) -> dict[str, Any]:
        return {"pending": len(self.pending),
                "in_flight": bool(self.task is not None and not self.task.done()),
                **self.counters}


__all__ = [
    "CONSUMER", "LEDGER_EVENT", "LEDGER_SOURCE", "ON_RAISED", "RAISED", "SYSTEM", "TIER",
    "Exchange", "ExchangeAppraiser", "Verdict", "cause_words", "raised_of", "schema",
    "standing_causes",
    "user_message", "validate", "who_key",
]
