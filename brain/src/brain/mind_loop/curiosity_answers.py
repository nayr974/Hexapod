"""BRIEF 638: a curiosity he answers is resolved.

Decision 239, his words: "the robot doesn't seem to be marking its curiosities
as resolved. I've answered it's curiosity about the mouse-charger green-glow
twice now, but it's still thinking about it as a unresolved curiosity". Before
this exactly one route bound an answer to a question: an AGENDA raise naming a
curiosity, answered inside `cooling.ASKED_WINDOW_S` of the raise
(`agenda.resolve_asked`), and only while that very row was still open. His
first answer came after the robot brought the glow up inside an ordinary
reply (no raise, and no open row about it at that moment); his second came
107 s after a raise of a row the decay had already archived, so the raise's
window bound his non-answer before it and the archived row closed nothing.
Neither touched the dozens of open siblings of the same question.

THE RULE. After each exchange of his (his voice or web turn and the robot's
reply), the live curiosities CLOSE TO WHAT WAS SAID -- `topics.live`, each
question against the exchange's content words by `inner_life.bind_score`,
the lexical match a scene event binds by (380/384) -- are put to ONE Tier B
judgement of whether his words answer them. The exchange is his turn, the
robot's reply, and the robot's line before his turn (where an agenda raise
or a reply asked the question), so it does not matter how the question came
up: raised through the agenda, brought up inside a reply, or not brought up
at all (he volunteered it). Nothing closer than that is asked; an exchange
close to no curiosity costs no call.

ON A YES the curiosity is resolved through `curiosity.resolve` with his turn's
words verbatim as the answer, `via="asked"` and `source="turn:<id>"`: his
answer is kept as a `fact.*` row in his words with his turn as its source
(`people.told_fact`, decision 214: never an inference stored as his words),
and 626's lift is felt once for the answer. Every OPEN SIBLING of the same
question closes with it (`curiosity.siblings`: 310's topic key, or 369's
closeness at the merge bar, or a row already merged into it), its
`resolved_why` naming the row it duplicates, and no second fact or lift.

IT STAYS RESOLVED. `curiosity.answered` refuses a new question his stored
answer already covers, on every writer of a question (`curiosity.add`, the
inner life's WONDER and IDEA, the `note_curiosity` tool), and the inner life
is shown what he has answered (`inner_life.answered_block`).

WHEN. As 628's appraisal: it starts at the reply's LAST TOKEN (the engine's
`exchange_done` hook), waits out 598's hold (`wait_to_start`), and its call
runs in its own deferrable scope, so a reply becoming certain aborts it
(`ModelGateway.abort_deferrable`) and his speech onset aborts it
(`on_onset`, decision 216); either way it is asked again after. The task is
made in a FRESH context (`_finalize` runs inside the reply's `outside()`).

RUN ONCE OVER WHAT STANDS (5). `sweep` applies the same rule, once, to his
voice and web turns on the robot's session since the birth of the oldest
live curiosity, oldest first, each rebuilt from the turns table as the hook
would have handed it on. Its cursor (`STATE`'s `sweep`) is the last turn it
judged, so a restart resumes it rather than repeating it, and `done` stops
it for good. Nothing is deleted: a row is resolved, its reason on the row and
on the ledger (`curiosity.answered`, one row per judgement).

BRIEF 638c: A REALIZATION HIS ANSWER SETTLES CLOSES WITH IT. After 638's
pass nineteen rows about the glow stood after "It's a mouse charger":
fourteen were the loom's realizations -- statements, which 638 only ever
asked whether his words ANSWER -- and five distinct questions his answer
does not settle. The loom and reverie rows close to the exchange (sharing
`topics.MIN_SHARED` content words with it: a long sentence never reaches
`bind_score`'s floor against a whole exchange) are shown to the same one
judgement as the robot's own CONCLUSIONS, apart from the questions, and it
names the ones his words settle or contradict (a told fact outranks an
inference, decision 214). Each closes through `curiosity.resolve` with his
words, his turn as its source and `curiosity.SETTLED_WHY` as its reason;
no fact is written for it (it is not a question he answered) and no lift
is felt. The loom and reverie are shown what he told on their beats' topic
(`curiosity.told_block`). Run once over what stands as 638 was: the
`settle` pass, after 638's, judges his turns again for the realizations
alone, from the five days of beats before the oldest live one
(`loom.LIVED_S`), with its own cursor.

Decision 220: it lands live; there is no switch. No counter, timer or cap
decides anything here: the judgement decides.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mind.common import append_ledger, epoch, iso, read_state, write_state

from mind import curiosity as curiosity_engine
from mind import topics

from ..context.emotion_tags import parse_reply
from ..gateway import AmbientAborted, AmbientHeld, BadJson, JsonRequest, deferrable
from ..row_keys import HIS_TURN_SOURCES, is_his_words
from ..scheduler.hold import wait_to_start
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.curiosity_answers")

WRITER = "brain.mind_loop"
#: The gateway's consumer tag, and the deferrable scope's name.
CONSUMER = "curiosity_answer"
LEDGER_SOURCE = curiosity_engine.LEDGER_SOURCE
LEDGER_EVENT = "curiosity.answered"
SWEEP_EVENT = "curiosity.answer_sweep"
#: The one state row: the one-time pass's cursor.
STATE = "mind.curiosity_answers"

TIER = "b"
PRIORITY = 1
#: Nobody waits on it; the bound only keeps a wedged call from holding the
#: next exchange's judgement.
DEADLINE_S = 8.0
#: The answer is a short list of numbers.
MAX_TOKENS_BASE = 24
MAX_TOKENS_PER = 4
#: BRIEF 721: sampled as JUDGING (`turn/sampling.py`, `TABLE`); no temperature of its own.
TEXT_CHARS = 600
QUESTION_CHARS = 240

PASS_EXCHANGE = "exchange"
PASS_SWEEP = "sweep"
#: BRIEF 638c: the one-time pass for the realizations, after 638's.
PASS_SETTLE = "settle"
#: The one-time passes, in order; each keeps its cursor under its own name
#: in `STATE`.
SWEEPS = (PASS_SWEEP, PASS_SETTLE)

JUDGED = "judged"
FAILED = "failed"
#: BRIEF 716 (b): his words refused the line or heard a confession: not judged.
NOT_AN_ANSWER = "not_an_answer"

SYSTEM = (
    "You judge whether what a person said answers questions a small robot "
    "has been wondering about. You are shown one exchange: what the robot "
    "said just before, what the person said, and the robot's reply; then the "
    "robot's open questions, numbered. A question is ANSWERED when the "
    "person's own words, read with the exchange, settle what it asks. It is "
    "not answered when he declines or puts it off (\"not now\"), changes the "
    "subject, asks something back, only mentions the topic, or when the "
    "answer is the robot's own guess rather than what he said. A question "
    "that asks something more than his words settle is not answered.\n"
    "Then the robot's own conclusions may follow, numbered on: statements it "
    "drew itself, not questions. A conclusion is SETTLED when his words, read "
    "with the exchange, decide it -- they confirm it, or they contradict it "
    "(what he says outranks what the robot inferred). It is not settled when "
    "his words only touch its topic.\n"
    "Answer with `answered`: the numbers of the questions his words answer, "
    "and `settled`: the numbers of the conclusions his words settle or "
    "contradict; either may be an empty list."
)


def schema(n: int, questions: int | None = None) -> dict[str, Any]:
    """`questions` of the `n` are questions (numbered first); the rest are
    conclusions (638c). All questions when not given."""
    q = n if questions is None else questions
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["answered", "settled"],
        "properties": {
            "answered": {"type": "array",
                         "items": {"type": "integer", "minimum": 1, "maximum": max(1, q)}},
            "settled": {"type": "array",
                        "items": {"type": "integer", "minimum": q + 1,
                                  "maximum": max(q + 1, n)}},
        },
    }


def _numbers(items: Any, low: int, high: int) -> list[int] | None:
    out: list[int] = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, int):
            return None
        if low <= item <= high and item - 1 not in out:
            out.append(item - 1)
    return out


def validate(reply: Any, n: int,
             questions: int | None = None) -> tuple[list[int], list[int]] | None:
    """The 0-based indices his words answer (of the questions) and settle (of
    the conclusions, 638c), or None for a reply that is not an answer.
    Out-of-range numbers are not answers; repeats count once; a reply with
    no `settled` settles nothing."""
    q = n if questions is None else questions
    if not isinstance(reply, dict) or not isinstance(reply.get("answered"), list):
        return None
    settled = reply.get("settled", [])
    if not isinstance(settled, list):
        return None
    answered = _numbers(reply["answered"], 1, q)
    closed = _numbers(settled, q + 1, n)
    if answered is None or closed is None:
        return None
    return answered, closed


# ------------------------------------------------------------ the exchange


@dataclass(frozen=True)
class Exchange:
    """One exchange of his: his words, the robot's reply, and its run."""

    heard: str
    said: str
    who: str
    run_id: str
    session_id: str
    #: Set by the sweep, which reads it from the turns table; the hook's
    #: exchange finds it by its run when it is judged.
    turn_id: int = 0
    #: The robot's line before his turn, when the sweep already read it.
    asked: str | None = None


def _speech(text: Any) -> str:
    speech, _tags, _cues = parse_reply(str(text or ""), head=True)
    return " ".join(speech.split())


def _clip(text: str, chars: int = TEXT_CHARS) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= chars else text[:chars - 1] + "…"


def his_turn(store: Any, run_id: str) -> tuple[int, str] | None:
    """His turn of this run: (id, text), from `turns`. None when it is not
    there or is not his (voice or web)."""
    try:
        rows = store.query("turns", where={"run_id": str(run_id), "role": "user"},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is an uncited answer
        log.warning("answers: the turn of %s was not read", run_id, exc_info=True)
        return None
    if not rows or not is_his_words(rows[0]):
        #: BRIEF 687: not his, or a line he talked past (the merge's row).
        return None
    return int(rows[0]["id"]), str(rows[0].get("text") or "")


def robot_before(store: Any, session_id: str, turn_id: int) -> str:
    """The robot's line before his turn: where a question was raised."""
    try:
        rows = store.query("turns", where={"session_id": session_id, "role": "assistant",
                                           "id": {"<": int(turn_id)}},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - no line before is an exchange without it
        return ""
    return _speech(rows[0].get("text")) if rows else ""


def candidates(store: Any, texts: Sequence[str], *, who: str = "",
               now: float, questions: bool = True) -> list[tuple[str, dict[str, Any], float]]:
    """The live curiosities close to the exchange: the questions closest
    first, then the realizations (638c) closest first.

    The exchange's content words less the speaker's name (`event_referent`'s
    rule: a name shared with every question about him is not a referent),
    against each live topic's question by `bind_score` -- `bind_event`'s own
    match. A REALIZATION (`curiosity.is_realization`) is a long sentence, and
    against a whole exchange it never reaches `bind_score`'s floor, so it is
    close when it shares `topics.MIN_SHARED` content words with it: the
    judgement, not the match, decides whether his words settle it.
    `questions=False` takes the realizations alone (the `settle` pass)."""
    from .inner_life import bind_score

    referent: set[str] = set()
    for text in texts:
        referent |= topics.words(text)
    referent -= topics.words(who)
    if not referent:
        return []
    asks, thoughts = [], []
    for key, row in topics.live(store, now):
        question = str(row.get("question") or row.get("text") or "")
        if curiosity_engine.is_realization(key, row):
            theirs = topics.words(question)
            if len(referent & theirs) >= topics.MIN_SHARED:
                thoughts.append((key, row, topics.score(referent, theirs)))
        elif questions:
            score = bind_score(referent, question)
            if score > 0.0:
                asks.append((key, row, score))
    asks.sort(key=lambda kr: -kr[2])
    thoughts.sort(key=lambda kr: -kr[2])
    return asks + thoughts


def split(pool: Sequence[tuple[str, Mapping[str, Any], float]]) -> int:
    """How many of the pool are questions: `candidates` puts them first."""
    return sum(1 for key, row, _score in pool
               if not curiosity_engine.is_realization(key, row))


#: BRIEF 638c: the realizations' section of the prompt.
CONCLUSIONS_HEAD = "The robot's own conclusions (statements it drew itself, not questions):"


def user_message(asked: str, heard: str, said: str,
                 pool: Sequence[tuple[str, Mapping[str, Any], float]]) -> str:
    lines = []
    if asked:
        lines.append(f"The robot had said: \"{_clip(asked)}\"")
    lines.append(f"The person said: \"{_clip(heard)}\"")
    if said:
        lines.append(f"The robot replied: \"{_clip(said)}\"")
    q = split(pool)
    if q:
        lines.append("")
        lines.append("The robot's open questions:")
    for n, (_key, row, _score) in enumerate(pool, start=1):
        if n == q + 1:
            lines.append("")
            lines.append(CONCLUSIONS_HEAD)
        question = str(row.get("question") or row.get("text") or "")
        lines.append(f"{n}. {_clip(question, QUESTION_CHARS)}")
    lines.append("")
    if q == len(pool):
        lines.append("Which of these do the person's words answer?")
    elif not q:
        lines.append("Which of these do the person's words settle or contradict?")
    else:
        lines.append("Which questions do the person's words answer, and which "
                     "conclusions do they settle or contradict?")
    return "\n".join(lines)


def _quiet(*_args: Any) -> None:
    """A sibling's resolve feels nothing of its own: the answer's lift is
    felt once, on the question it answered."""


def close(store: Any, keys: Sequence[str], *, answer: str, turn_id: int,
          now: float) -> list[dict[str, str]]:
    """Resolve each judged key with his words, then its open siblings.

    Returns what closed and why. A row no longer open is left as it is (a
    resolve meanwhile, an archive). The first resolve feels 626's lift; the
    rest are quiet."""
    source = f"{curiosity_engine.TOLD_SOURCE_PREFIX}{int(turn_id)}"
    closed: list[dict[str, str]] = []
    done: set[str] = set()

    def one(key: str, why: str, *, sibling: bool) -> None:
        row = curiosity_engine._raw_row(store, key)
        if key in done or row is None or not curiosity_engine.is_open(row):
            return
        quiet = bool(closed)
        out = curiosity_engine.resolve(
            store, key, answer, now=now, via=curiosity_engine.ROUTE_ASKED, source=source,
            why=why, tell=not sibling,
            mood=_quiet if quiet else None, emote=_quiet if quiet else None)
        if out.get("ok"):
            done.add(key)
            closed.append({"key": key, "why": why})

    for key in keys:
        one(key, f"he answered it in turn {int(turn_id)}", sibling=False)
    for key in [c["key"] for c in closed if not c["why"].startswith("the same question")]:
        for other in curiosity_engine.siblings(store, key):
            one(other, f"the same question as {key}", sibling=True)
    return closed


def settle(store: Any, keys: Sequence[str], *, answer: str, turn_id: int,
           now: float) -> list[str]:
    """BRIEF 638c: close each realization his words settled or contradicted,
    with his words, his turn as the source and `SETTLED_WHY` as the reason.

    A realization is the robot's own conclusion, not a question he answered:
    no `fact.*` row is written for it (his answer's fact is the question's)
    and no lift is felt. A row no longer open is left as it is."""
    source = f"{curiosity_engine.TOLD_SOURCE_PREFIX}{int(turn_id)}"
    out: list[str] = []
    for key in keys:
        row = curiosity_engine._raw_row(store, key)
        if key in out or row is None or not curiosity_engine.is_open(row):
            continue
        got = curiosity_engine.resolve(
            store, key, answer, now=now, via=curiosity_engine.ROUTE_ASKED, source=source,
            why=curiosity_engine.SETTLED_WHY, tell=False, mood=_quiet, emote=_quiet)
        if got.get("ok"):
            out.append(key)
    return out


# ------------------------------------------------------------ the faculty


class AnswerJudge:
    """The judgements in flight and the exchanges not judged yet.

    `exchange` and `on_onset` are synchronous, never block and never raise:
    the first is called from the reply's terminal, the second from the VAD's
    onset."""

    def __init__(self, store: Any, gateway: Any, *, hold: Callable[[], Any] | None = None,
                 now: Callable[[], float] = time.time, session_id: str = "reachy") -> None:
        self.store = store
        self.gateway = gateway
        self._hold = hold or (lambda: getattr(gateway, "ambient_hold", None))
        self.now = now
        self.session_id = session_id
        self.pending: list[Exchange] = []
        self.task: asyncio.Task[Any] | None = None
        self.sweep_task: asyncio.Task[Any] | None = None
        self.scopes: list[deferrable.DeferrableScope] = []
        self.counters: dict[str, int] = {
            "exchanges": 0, "no_candidates": 0, JUDGED: 0, "answered": 0, "closed": 0,
            "settled": 0, FAILED: 0, "aborted_onset": 0, "aborted_reply": 0, "swept": 0,
            NOT_AN_ANSWER: 0}

    # -- the two entries --------------------------------------------------

    def exchange(self, *, heard: str, said: str, who: str | None, run_id: str,
                 session_id: str, final: bool) -> bool:
        """The reply's last token: one exchange of his is complete. True when
        it was taken. A FINAL reply starts the judging; his words in a reply
        he cut off are judged with his next."""
        try:
            if session_id != self.session_id or not str(heard or "").strip():
                return False
            self.pending.append(Exchange(heard=str(heard), said=_speech(said),
                                         who=str(who or ""), run_id=str(run_id),
                                         session_id=str(session_id)))
            self.counters["exchanges"] += 1
            if final and (self.task is None or self.task.done()):
                #: A FRESH context: `_finalize` runs inside the reply's own
                #: `deferrable.outside()`, and a task that inherited it would
                #: neither wait on the hold nor be deferrable.
                loop = asyncio.get_running_loop()
                self.task = loop.create_task(self._drain(), context=contextvars.Context())
            return True
        except Exception:  # noqa: BLE001 - a judgement never costs the turn
            log.exception("answers: the exchange of %s could not be taken", run_id)
            return False

    def on_onset(self) -> bool:
        """Decision 216: his speech onset aborts the call in flight. The
        exchange is judged again once he is done. True when one was aborted."""
        try:
            stopped = self._abort("speech onset")
            if stopped:
                self.counters["aborted_onset"] += 1
                log.info("answers: his speech onset stopped the judgement; it is "
                         "asked again after")
            return stopped
        except Exception:  # noqa: BLE001 - an abort never breaks an onset
            log.debug("answers: the onset abort failed", exc_info=True)
            return False

    def _abort(self, reason: str) -> bool:
        stopped = False
        for scope in list(self.scopes):
            for call in list(getattr(scope, "calls", ()) or ()):
                try:
                    if call.abort(reason, force=True):
                        #: The reason, so the loss is counted as his onset.
                        scope.lost.append(reason)
                        stopped = True
                except Exception:  # noqa: BLE001 - one refused abort never costs the rest
                    continue
        return stopped

    # -- the judging --------------------------------------------------------

    async def _drain(self) -> None:
        while self.pending:
            ex = self.pending[0]
            await self.judge(ex, pass_name=PASS_EXCHANGE)
            if self.pending and self.pending[0] is ex:
                self.pending.pop(0)

    async def judge(self, ex: Exchange, *, pass_name: str) -> dict[str, Any] | None:
        """One exchange, judged: asked again until no reply or onset took its
        call. None when nothing was close enough to ask about."""
        while True:
            await wait_to_start(self._hold())
            #: The reads (every curiosity row, scored) and below the writes (a
            #: resolve re-renders, a sibling scan reads them all again) are on
            #: a worker thread: 618's reason, the loop is the reply's.
            prepared = await asyncio.to_thread(self.prepare, ex, pass_name=pass_name)
            if prepared is None:
                return None
            turn_id, heard, asked, pool = prepared
            t0 = time.monotonic()
            with deferrable.deferrable(CONSUMER, nested=True) as scope:
                self.scopes.append(scope)
                try:
                    reply, error = await self._call(asked, heard, ex.said, pool), None
                except AmbientAborted:
                    reply, error = None, None if scope.lost else "aborted"
                except AmbientHeld as exc:
                    reply, error = None, f"held: {exc}"
                except BadJson as exc:
                    reply, error = None, f"bad_json: {exc}"
                except TimeoutError:
                    reply, error = None, "deadline"
                except asyncio.CancelledError:
                    if not scope.lost:
                        raise
                    reply, error = None, None
                except Exception as exc:  # noqa: BLE001 - a failed call closes nothing
                    reply, error = None, f"{type(exc).__name__}: {exc}"
                finally:
                    self.scopes.remove(scope)
            if scope.lost:
                #: 598 / 216: a reply became certain or he spoke; asked again
                #: once that is over.
                if "speech onset" not in scope.lost:
                    self.counters["aborted_reply"] += 1
                log.info("answers: the judgement of turn %s lost its call; it is asked "
                         "again", turn_id)
                continue
            ms = int((time.monotonic() - t0) * 1000)
            return await asyncio.to_thread(self.apply, ex, turn_id, heard, pool, reply,
                                           error=error, ms=ms, pass_name=pass_name)

    def prepare(self, ex: Exchange, *,
                pass_name: str = PASS_EXCHANGE) -> tuple[int, str, str, list[Any]] | None:
        """His turn, the robot's line before it, and the curiosities close to
        the exchange; None when there is nothing to ask. The `settle` pass
        (638c) asks about the realizations alone: the questions had 638's."""
        turn_id, heard = ex.turn_id, ex.heard
        if not turn_id:
            found = his_turn(self.store, ex.run_id)
            if found is None:
                return None
            turn_id, heard = found
        asked = ex.asked if ex.asked is not None else robot_before(
            self.store, ex.session_id, turn_id)
        pool = candidates(self.store, [heard, ex.said, asked], who=ex.who, now=self.now(),
                          questions=pass_name != PASS_SETTLE)
        if not pool:
            self.counters["no_candidates"] += 1
            return None
        return turn_id, heard, asked, pool

    async def _call(self, asked: str, heard: str, said: str,
                    pool: Sequence[tuple[str, Mapping[str, Any], float]]) -> Any:
        if self.gateway is None:
            raise RuntimeError("no gateway")
        req = JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": user_message(asked, heard, said, pool)}],
            schema=schema(len(pool), split(pool)), schema_name="curiosity_answer",
            max_tokens=MAX_TOKENS_BASE + MAX_TOKENS_PER * len(pool),
            **_sampling.request_kwargs(_sampling.JUDGING), tags={"consumer": CONSUMER})
        return await asyncio.wait_for(self.gateway.complete_json(req), DEADLINE_S + 1.0)

    # -- the effect ---------------------------------------------------------

    def apply(self, ex: Exchange, turn_id: int, heard: str,
              pool: Sequence[tuple[str, Mapping[str, Any], float]], reply: Any, *,
              error: str | None = None, ms: int = 0,
              pass_name: str = PASS_EXCHANGE) -> dict[str, Any]:
        """One judgement: what it closed, and its ledger row."""
        now = self.now()
        picked = None if error else validate(reply, len(pool), split(pool))
        row: dict[str, Any] = {
            "event": LEDGER_EVENT, "at": iso(now), "pass": pass_name, "run_id": ex.run_id,
            "turn": int(turn_id), "candidates": len(pool), "ms": ms, "tier": TIER}
        if picked is None:
            self.counters[FAILED] += 1
            row.update(outcome=FAILED, error=error or "not an answer")
            append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
            return row
        self.counters[JUDGED] += 1
        #: BRIEF 654 (3): A DENIAL IS NOT AN ANSWER. Words of his that did not
        #: recognise the subject or would not take it (`cooling.declined`)
        #: answer and settle nothing, whatever the judgement read in them.
        from mind import cooling

        if cooling.declined(heard):
            picked = ([], [])
            row["declined"] = True
        #: **BRIEF 716 (b): NOR A CHALLENGE, NOR HIS HEARING A CONFESSION.**
        #: 11-30 22:25Z "There's absolutely nothing in the log about that."
        #: closed two head-wobble questions as his answer (a challenge is now
        #: `declined`, above); 12-01 01:10Z "That is true.", to "Turns out I
        #: made the whole thing up", closed the confession's question with it.
        #: The one rule on his words with the line before them
        #: (`cooling.not_taken_up`): nothing answered, nothing settled.
        elif cooling.not_taken_up(heard, ex.asked if ex.asked is not None
                                  else robot_before(self.store, ex.session_id, int(turn_id))):
            picked = ([], [])
            row["declined"] = True
            row["reading"] = cooling.READ_TOLD
            self.counters[NOT_AN_ANSWER] += 1
        keys = [pool[i][0] for i in picked[0]]
        closed = close(self.store, keys, answer=heard, turn_id=turn_id, now=now) \
            if keys else []
        #: BRIEF 638c: the realizations his words settled or contradicted.
        settled = settle(self.store, [pool[i][0] for i in picked[1]], answer=heard,
                         turn_id=turn_id, now=now) if picked[1] else []
        self.counters["answered"] += len(keys)
        self.counters["closed"] += len(closed)
        self.counters["settled"] += len(settled)
        row.update(outcome=JUDGED, answered=keys, closed=closed, settled=settled)
        append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
        if closed or settled:
            log.info("answers: his turn %s answered %d curiosity(ies); %d closed, %d "
                     "realization(s) settled", turn_id, len(keys), len(closed), len(settled))
        return row

    # -- the one-time pass (5) ----------------------------------------------

    def start_sweep(self) -> asyncio.Task[Any] | None:
        """Start the one-time passes on the running loop, in a fresh context:
        638's, then 638c's. Never raises."""
        try:
            if self.sweep_task is not None and not self.sweep_task.done():
                return self.sweep_task
            loop = asyncio.get_running_loop()
            self.sweep_task = loop.create_task(self._sweeps(), context=contextvars.Context())
            return self.sweep_task
        except Exception:  # noqa: BLE001 - a pass not started is a pass at the next boot
            log.exception("answers: the one-time pass could not start")
            return None

    async def _sweeps(self) -> None:
        for pass_name in SWEEPS:
            await self.sweep(pass_name=pass_name)

    def _sweep_state(self, pass_name: str = PASS_SWEEP) -> dict[str, Any]:
        state = read_state(self.store, STATE) or {}
        sweep = state.get(pass_name)
        return dict(sweep) if isinstance(sweep, Mapping) else {}

    def _save_sweep(self, sweep: Mapping[str, Any], pass_name: str = PASS_SWEEP) -> None:
        state = dict(read_state(self.store, STATE) or {})
        state[pass_name] = dict(sweep)
        write_state(self.store, STATE, state, writer=WRITER)

    def sweep_turns(self, *, after: int, upto: int | None,
                    pass_name: str = PASS_SWEEP) -> list[Exchange]:
        """His voice and web turns on the robot's session since the oldest live
        curiosity was born, after `after` and through `upto`, oldest first,
        each as the hook would have handed it on.

        BRIEF 638c: the `settle` pass reaches back from the oldest live
        REALIZATION by the five days of beats it may rest on (`loom.LIVED_S`):
        a realization is drawn after what he said, so its own birth would
        start the window past the words that settle it."""
        from mind.loom import LIVED_S

        now = self.now()
        live = topics.live(self.store, now)
        if pass_name == PASS_SETTLE:
            live = [(k, r) for k, r in live if curiosity_engine.is_realization(k, r)]
        born = [epoch(r.get("first_seen")) or epoch(r.get("created_at")) for _k, r in live]
        born = [b - LIVED_S if pass_name == PASS_SETTLE else b
                for b in born if b is not None]
        if not born:
            return []
        where: dict[str, Any] = {"session_id": self.session_id, "role": "user",
                                 "source": list(HIS_TURN_SOURCES), "id": {">": int(after)},
                                 "ts": {">=": iso(min(born))}}
        rows = self.store.query("turns", where=where, order="id asc")
        out = []
        for turn in rows:
            if upto is not None and int(turn["id"]) > upto:
                break
            if not is_his_words(turn):
                #: BRIEF 687: a line he talked past; the merged row follows.
                continue
            run_id = str(turn.get("run_id") or "")
            said = ""
            if run_id:
                replies = self.store.query("turns", where={"run_id": run_id,
                                                           "role": "assistant"},
                                           order="id asc")
                said = " ".join(_speech(r.get("text")) for r in replies).strip()
            out.append(Exchange(
                heard=str(turn.get("text") or ""), said=said, who="", run_id=run_id,
                session_id=self.session_id, turn_id=int(turn["id"]),
                asked=robot_before(self.store, self.session_id, int(turn["id"]))))
        return out

    async def sweep(self, *, pass_name: str = PASS_SWEEP) -> dict[str, Any]:
        """BRIEF 638 (5): the rule, run once over what stands. Resumes from its
        cursor; does nothing once done. BRIEF 638c: `pass_name=PASS_SETTLE`
        is the same, once more, for the realizations alone, under its own
        cursor."""
        sweep = self._sweep_state(pass_name)
        if sweep.get("done"):
            return sweep
        if "upto" not in sweep:
            last = self.store.query("turns", where={"session_id": self.session_id},
                                    order="id desc", limit=1)
            sweep = {"upto": int(last[0]["id"]) if last else 0, "through": 0,
                     "judged": 0, "closed": 0, "started": iso(self.now())}
            self._save_sweep(sweep, pass_name)
        todo = await asyncio.to_thread(self.sweep_turns, after=int(sweep.get("through") or 0),
                                       upto=int(sweep.get("upto") or 0), pass_name=pass_name)
        for ex in todo:
            row = await self.judge(ex, pass_name=pass_name)
            if row is not None:
                sweep["judged"] = int(sweep.get("judged") or 0) + 1
                sweep["closed"] = int(sweep.get("closed") or 0) + len(row.get("closed") or ()) \
                    + len(row.get("settled") or ())
                self.counters["swept"] += 1
            sweep["through"] = ex.turn_id
            self._save_sweep(sweep, pass_name)
        sweep["done"] = True
        sweep["finished"] = iso(self.now())
        self._save_sweep(sweep, pass_name)
        append_ledger(self.store, LEDGER_SOURCE, {
            "event": SWEEP_EVENT, "at": sweep["finished"], "pass": pass_name,
            "upto": sweep.get("upto"), "judged": sweep.get("judged"),
            "closed": sweep.get("closed")}, writer=WRITER)
        log.info("answers: the one-time %s pass judged %s turn(s) and closed %s row(s)",
                 pass_name, sweep.get("judged"), sweep.get("closed"))
        return sweep

    def health(self) -> dict[str, Any]:
        return {"pending": len(self.pending),
                "in_flight": bool(self.task is not None and not self.task.done()),
                "sweeping": bool(self.sweep_task is not None and not self.sweep_task.done()),
                **self.counters}


__all__ = [
    "CONCLUSIONS_HEAD", "CONSUMER", "LEDGER_EVENT", "LEDGER_SOURCE", "PASS_SETTLE", "STATE",
    "SYSTEM", "TIER", "AnswerJudge", "Exchange", "candidates", "close", "his_turn",
    "robot_before", "schema", "settle", "split", "user_message", "validate",
]
