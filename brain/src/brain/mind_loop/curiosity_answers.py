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

BRIEF 725: A QUESTION HE HAS ANSWERED IS CLOSED. The live store, 11-26 to
12-01 (bench/725): the word filter above kept the asked row out of the call
whenever his short answer shared fewer than its floor's words with a long
question ("Karaoke." to the mic, "No, I don't have a red box." to the red
box: 0.2 against 0.25); a raise closed the row its item named though its line
asked another; a question asked inside a reply was booked nowhere; and one
turn, "Tell me all the things you're curious about.", closed 24 questions
because the robot's reply listed them. Now:

* (C3) THE LINE BEFORE HIS TURN IS BOOKED (`mind.voiced`): each question it
  asked against the row it voiced -- a row of its frame (the raise's item,
  the reply's On-my-mind or invited item, by id) the question is ON by
  meaning (`VOICED_BAR`), else the nearest open row at that bar, else a
  question row MINTED from the spoken words (`voiced.mintable`), so his
  answer has something to close and becomes his told fact.
* (C1) THE CALL ALWAYS SEES THE ROWS THE LINE VOICED, first, each as the
  question was spoken, and beside them the few open rows NEAREST IN MEANING
  to the line and his words (`NEAR_BAR`, at most `NEAR_FEW`): the store's
  embedder (bge-small, `Gateway.embed`), the rows' vectors held in this
  process and made on worker threads, never on the loop. The word filter is
  only the fallback of a brain with no embedder.
* (C4) a loom, reverie or preoccupation row the line voiced is shown as the
  question it asked, and closes like any other.
* (C5) the robot's own words are never his answer (`SYSTEM`), a request of
  his to the robot answers nothing (`asks_the_robot`), and the rows a turn
  can close are only those shown: the voiced ones and those his words bear
  on by meaning. The ledger row names what was shown (`shown`, `voiced`).

BRIEF 725c: A NEIGHBOUR CLOSES ONLY ON A STATEMENT THAT ANSWERS IT. The
backlog's dry run (turns 32717 to 45893) closed NEAREST rows his words only
touched: "Doing what?" closed "What are you making?", "Hungry?" a dish row,
"Eat yourself robot." settled a reverie, and "Reachy has a bug right now" the
question of WHICH bug. For a row the line before his turn did NOT ask aloud
(a nearest row, any loom or reverie row not voiced) -- `hold_to_statement`:

* (i) his turn that is itself a question, a request or a command (no
  sentence of it states anything: `turn_asks`) answers none of them, in code,
  whatever the judgement said.
* (ii) the judgement writes, per pick, ONE STATEMENT of his answer drawn from
  his words alone (`statements` in the schema). A pick with none is refused,
  and the statement must answer what the question asks (`answers_it`, a
  deterministic floor under the prompt's instruction): drawn from his words
  and the question's own (no third word), and carrying something of his the
  question did not already say -- a "what" or "which" the thing named, a
  "did" or "is" that, or his yes or no. A conclusion is decided by his words
  on its own subject, or his yes or no.
* (iii) his words are read against the voiced rows first: what a voiced row
  he answered spent (the words of his in its statement, or all of his words
  when it was given none) is not spent again on a neighbour, which must carry
  an answer of its own.

The VOICED rows are judged as before. The answer stored is his words, as
before; the statement is kept on the ledger row (`statements`), with each
refused pick and why (`refused`).

BRIEF 725d (the 725c backlog re-run, ruled by planning): (a) a neighbour's
statement must share a content word with THAT row's question, a yes or no
too (one statement closed an Audi model row and two others, turn 43307);
(b) a quote mark is no letter of his word (36212); (c) a command's verb opens
its sentence, only a word calling the robot before it ("And play ..." is
speech carried on, 38205); (d) a statement all in the question's own words
only touches it, whatever polarity it holds (44924). The dry backlog keeps
each failed call as {turn, error} (`scrub`).

Decision 220: it lands live; there is no switch. No counter, timer or cap
decides anything here: the judgement decides.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import re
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
#: BRIEF 725c: each pick's statement (`STATEMENT_CHARS` at most), budgeted per
#: row shown: the bound only keeps the reply whole, it decides nothing.
STATEMENT_CHARS = 240
STATEMENT_TOKENS = 64
TEXT_CHARS = 600
QUESTION_CHARS = 240

#: BRIEF 725: the two meaning bars, cosine under bge-small (symmetric encode),
#: from the instances (bench/725/b1_bars.py; gx10-2, 2026-12-01):
#: VOICED -- a spoken question against the row it was asked from: on 0.60 to
#: 0.89 (median 0.73), off 0.45 to 0.62 (the black case against the black
#: cylinder, 0.62, the top). At 0.65 every clear one is on and none off; a
#: weak one under it is minted, not lost.
VOICED_BAR = 0.65
#: NEAR -- the line and his words against an open question: bearing on it
#: 0.55 to 0.83, not 0.45 to 0.54 ("Tell me all the things you're curious
#: about." against the Alec rows, 0.45 to 0.54). Few: the call is shown the
#: nearest `NEAR_FEW` at or above it.
NEAR_BAR = 0.55
NEAR_FEW = 6
#: The rows' vectors are made a batch at a time on a worker thread.
EMBED_BATCH = 64
EMBED_DEADLINE_S = 20.0
EMBED_PRIORITY = 2
#: The robot line's outcomes that reached the room (`turns.speech_outcome`;
#: None is a row from before the column).
HEARD_OUTCOMES = ("spoken", "cut", None, "")

#: BRIEF 725 (C5): his words that ask the ROBOT to tell or list: they answer
#: none of its questions, whatever its reply then said. 12-01 05:45Z, "Tell me
#: all the things you're curious about." closed 24.
ASKS_THE_ROBOT: tuple[str, ...] = (
    "tell me", "list", "what are you curious", "what are you wondering",
    "what's on your mind", "what is on your mind", "what do you want to know",
    "what are you thinking", "ask me", "what questions", "anything you want to",
)
_FILLER = ("so", "okay", "ok", "well", "um", "uh", "hey", "robot", "reachy", "alright")

PASS_EXCHANGE = "exchange"
PASS_SWEEP = "sweep"
#: BRIEF 638c: the one-time pass for the realizations, after 638's.
PASS_SETTLE = "settle"
#: BRIEF 725: the backlog's pass, run by `tools/answer_backlog_725.py`.
PASS_BACKLOG = "backlog"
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
    "that asks something more than his words settle is not answered. The "
    "robot's own words -- what it said before, its reply, a list it gave -- "
    "are never the person's answer, and a request of his (\"tell me ...\") "
    "answers nothing.\n"
    "Then the robot's own conclusions may follow, numbered on: statements it "
    "drew itself, not questions. A conclusion is SETTLED when his words, read "
    "with the exchange, decide it -- they confirm it, or they contradict it "
    "(what he says outranks what the robot inferred). It is not settled when "
    "his words only touch its topic.\n"
    "Read his words against the questions marked as asked him aloud FIRST. "
    "Every other question or conclusion (one NOT asked him aloud) he can only "
    "have answered in passing, and it is answered or settled only when you "
    "can write his answer to it as ONE STATEMENT drawn from his words alone "
    "that answers what it asks: a \"which\" names one, a \"did\" or \"is\" "
    "says yes or no, a \"what\" gives the thing; for a conclusion, the "
    "statement confirms or contradicts it. Words that only touch its topic "
    "do not answer it. When his words are themselves a question, a request "
    "or a command, they answer none of the questions not asked aloud. Words "
    "that answer a question asked aloud are not also the answer to another "
    "unless they answer that one on their own.\n"
    "Answer with `answered`: the numbers of the questions his words answer, "
    "`settled`: the numbers of the conclusions his words settle or "
    "contradict, and `statements`: for every number you give, its one "
    "statement in his own words that names what it is about in that "
    "question's own words (\"the headphones: he has two pairs, one wireless\"); "
    "any may be an empty list.\n"
    "Last, `denied`: the numbers of the questions asked him aloud whose PREMISE "
    "his words deny -- the thing the question took as given is not so (asked "
    "where the white phone goes, he says he has no white phone; asked about the "
    "game he held, he says it was not the game). A plain answer is not a "
    "denial; may be an empty list."
)


#: BRIEF 750: the follower's note rides this call; its part of the prompt.
THREAD_HEAD = "ALSO, `thread`: the robot's note of the talk."

#: **BRIEF 888 (a): HIS TURN ON AN ASK'S SUBJECT IS PLACED ON THE ASK.** When
#: the exchange is on something he asked the robot to think over
#: (`mind.asked.talk_on`, THE ONE MATCHER's turn mode), this call also reads,
#: per ask, the candidates the exchange puts forward and his explicit word on
#: each, with the words each rests on (`ask` in its schema; planning's ruling
#: 12-07 in `ASK_RULES`, held by `AskFold._grounded` and
#: `mind.asked.add_candidates`); `mind.asked.place_talk` keeps them on the
#: ask with his words. One call: with no curiosity close to the
#: exchange the call carries the ask's part alone (`ASK_ALONE`).
ASK_HEAD = "ALSO, `ask`: what he asked the robot to think over."
ASK_RULES = (
    "Each ask below is a question the person asked the robot to think over. A "
    "candidate is an answer to THAT ask's own question which he or the robot puts "
    "forward in this exchange as an answer to it. A person or thing he mentions, a "
    "word in a joke, an item in a list of something else, or anything said about "
    "another topic is not a candidate, even if it could be one. List in `ask`, by the "
    "ask's number, each candidate this exchange puts forward or gives his word on, "
    "with `words`: the exact words from this exchange it rests on, copied as said, "
    "that name the candidate. `by` is whose words they are: `robot` for the robot's "
    "line, whose word is always `offered`, whatever the robot says of it; `him` for "
    "his own words. His word is `scrapped` only when his words reject that candidate "
    "outright, by name; anything else of his on it (putting it forward, liking it, "
    "joking, hedging, waiting to agree, denying something else he heard) is "
    "`offered`. The ask's standing text and notes are the "
    "robot's own thinking, shown for context: a name there is not put forward by this "
    "exchange. Leave out a candidate the exchange says nothing new about."
)
ASK_ALONE = ("You read one exchange between a person and a small robot, and what the "
             "person has asked the robot to think over.\n" + ASK_RULES)
#: The bound only keeps the reply whole; it decides nothing.
ASK_TOKENS_BASE = 24
#: Each entry quotes the words it rests on: 160 cut 18 of 230 replies
#: mid-string on the 888 dry run (12-08).
ASK_TOKENS_PER = 480
ASK_NOTES_SHOWN = 4
ASK_NOTE_CHARS = 240


def schema(n: int, questions: int | None = None) -> dict[str, Any]:
    """`questions` of the `n` are questions (numbered first); the rest are
    conclusions (638c). All questions when not given."""
    q = n if questions is None else questions
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["answered", "settled", "statements", "denied"],
        "properties": {
            "answered": {"type": "array",
                         "items": {"type": "integer", "minimum": 1, "maximum": max(1, q)}},
            "settled": {"type": "array",
                        "items": {"type": "integer", "minimum": q + 1,
                                  "maximum": max(q + 1, n)}},
            #: BRIEF 726 ruling (1): the questions asked aloud whose premise
            #: his words deny.
            "denied": {"type": "array",
                       "items": {"type": "integer", "minimum": 1, "maximum": max(1, q)}},
            #: BRIEF 725c (ii): per number given, his answer as one statement.
            "statements": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["number", "statement"],
                "properties": {
                    "number": {"type": "integer", "minimum": 1, "maximum": max(1, n)},
                    "statement": {"type": "string", "maxLength": STATEMENT_CHARS}}}},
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


def _said_at(line: Mapping[str, Any]) -> float | None:
    """BRIEF 727: when the line was said, from its `turns` row's stamp."""
    import datetime

    try:
        return datetime.datetime.fromisoformat(
            str(line.get("ts") or "").replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def denied_of(reply: Any, voiced: int) -> list[int]:
    """BRIEF 726 ruling (1): the 0-based indices of the rows ASKED ALOUD (the
    first `voiced`) whose premise his words denied. Anything else is no
    denial: a number out of range, a row not asked aloud, a malformed list."""
    items = reply.get("denied") if isinstance(reply, dict) else None
    if not isinstance(items, list):
        return []
    got = _numbers([i for i in items if isinstance(i, int) and not isinstance(i, bool)],
                   1, max(0, int(voiced)))
    return got or []


def deny(store: Any, keys: Sequence[str], *, turn_id: int, now: float) -> list[str]:
    """BRIEF 726 ruling (1): HIS PREMISE-DENIAL. Each row is kept as denied
    (`worth.note_denied`: the kind's standing reads it as a brush-off, never
    a win), and a page's question has its gap line RETIRED
    (`page_cards.retire_gap`), so it is never minted again from it. The row
    itself closes through `close` beside the answered ones. Never raises."""
    from mind import page_cards, worth

    out: list[str] = []
    for key in keys:
        try:
            worth.note_denied(store, key, turn_id=turn_id, now=now)
            row = curiosity_engine._raw_row(store, key) or {}
            if str(row.get("origin") or "") == page_cards.ASK_ORIGIN and row.get("about"):
                page_cards.retire_gap(store, str(row["about"]), key, by=f"turn:{int(turn_id)}",
                                      why="he denied its premise", now=now)
            out.append(key)
        except Exception:  # noqa: BLE001 - a denial unkept is the plain close
            log.warning("answers: the denial of %s was not kept", key, exc_info=True)
    return out


def statements_of(reply: Any, n: int) -> dict[int, str]:
    """BRIEF 725c (ii): the reply's statements, by 0-based index: the first
    non-empty one given for each number in range. A malformed item is no
    statement (its pick is then refused, not the whole reply)."""
    out: dict[int, str] = {}
    items = reply.get("statements") if isinstance(reply, dict) else None
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        number, text = item.get("number"), item.get("statement")
        if isinstance(number, bool) or not isinstance(number, int) \
                or not isinstance(text, str) or not 1 <= number <= n:
            continue
        text = " ".join(text.split())
        if text and number - 1 not in out:
            out[number - 1] = text
    return out


# ------------------------------------------------- BRIEF 725c: the neighbours

#: (i) a sentence that opens on these asks the robot for something.
_REQUEST_OPEN = ("can you", "could you", "would you", "will you", "won't you", "please",
                 "let's", "let us", "let me", "i want you", "i need you", "you should",
                 "you need to", "you have to", "you gotta", "go ahead")
#: (i) a sentence that opens on one of these verbs is a command ("Eat yourself
#: robot."). A floor, not a grammar: the prompt's instruction holds the rest.
#: BRIEF 725d (c): the verb must OPEN the sentence; only a word calling the
#: robot (`_VOCATIVE`) may come before it. A conjunction or a filler before
#: it ("And play some play the spire with Allison.") is speech carried on.
IMPERATIVES = frozenset("""
eat go come stop look tell show give say do don't be get put take turn play listen
wait shut move try make keep check find remember forget ask sing dance read write
open close call bring help hold leave quit start run pick set use watch think guess
imagine describe explain repeat speak talk answer ignore calm relax chill hush shush
mute unmute sit stand follow focus drink sleep wake shout whisper count spell name
""".split())
_TURN_FILLER = frozenset((*_FILLER, "oh", "hmm", "hm", "ah", "yeah", "yes", "no", "nope",
                          "yep", "like", "and", "but", "now"))
_VOCATIVE = frozenset(("robot", "reachy", "hey"))
_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]*")
_WORD_RE = re.compile(r"[a-z0-9']+")
#: The question words that open a question, after an "About X:" head.
_ABOUT_RE = re.compile(r"^\s*about\s+[^:?]{1,160}:\s*", re.I)
_YES_NO = frozenset("""did does do is are was were has have had can could would will should
whether if shall may might am""".split())
#: Words that are never his answer's content: the function words, and the
#: vague ones that name nothing ("a bug right now").
_NOT_CONTENT = frozenset("""
a an the and or but so of to in on at by for from with into onto about as than then
i me my mine you your yours he him his she her it its it's we us our they them their
this that these those there here what which who whom whose where when why how whether
if is are was were be been being am do does did done doing has have had having can
could would will should shall may might must not no yes yeah yep nope okay ok oh um uh
well just like really kind sort thing things stuff something anything everything right
now currently today actually basically maybe probably also too very there's that's
i'm i've i'd i'll you're he's she's they're we're it'd got get gets one ones robot
reachy ryan say says said tell told
""".split())
_POLAR = frozenset("yes yeah yep yup no nope nah not never none nothing neither nor".split())


#: BRIEF 725d: a secret's shapes in an error's text, cut before it is kept.
_SECRET_RE = re.compile(
    r"(?i)((?:bearer|api[_-]?key|token|authorization|password|secret)\s*[=:]?\s*)[^\s,;]+")


def scrub(text: Any) -> str:
    """BRIEF 725d: an error's text as kept on a report: a credential's value
    after its name redacted, clipped to `TEXT_CHARS`. Pure."""
    return _clip(_SECRET_RE.sub(r"\1[redacted]", str(text or "")), TEXT_CHARS)


def _sentences(text: Any) -> list[str]:
    plain = " ".join(str(text or "").replace("\u2019", "'").split())
    return [x.strip() for x in _SENTENCE_RE.findall(plain) if x.strip()]


def _sentence_reading(sentence: str) -> str | None:
    """A sentence of his: "question", "request", "command", or "" for one
    that states something; None for filler alone ("Um.")."""
    words = _words(sentence)
    called = words[:]
    while called and called[0] in _VOCATIVE:
        called.pop(0)
    while words and words[0] in _TURN_FILLER:
        words.pop(0)
    if not words:
        return None
    plain = " ".join(words)
    if asks_the_robot(plain) or any(plain == p or plain.startswith(p + " ")
                                    for p in _REQUEST_OPEN):
        return "request"
    from mind.pursuit import _QUESTION_OPEN_RE

    if sentence.endswith("?") or (_QUESTION_OPEN_RE.match(plain)
                                  and not sentence.endswith((".", "!"))):
        return "question"
    if called and called[0] in IMPERATIVES:
        return "command"
    return ""


def turn_asks(heard: Any) -> str:
    """BRIEF 725c (i): is his turn itself a question, a request or a command
    -- no sentence of it states anything? Returns that reading, or "" for a
    turn that states something (or holds filler alone). Pure."""
    readings = [r for r in (_sentence_reading(x) for x in _sentences(heard)) if r is not None]
    if not readings or "" in readings:
        return ""
    return readings[0]


def _words(text: Any) -> list[str]:
    """BRIEF 725d (b): the words of a text, a quote mark around one not a
    letter of it ("'programming'" is his "programming")."""
    plain = str(text or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    return [w for w in (raw.strip("'") for raw in _WORD_RE.findall(plain)) if w]


def _stems(text: Any) -> set[str]:
    from mind.subject import stem

    out = set()
    for raw in _words(text):
        word = raw[:-2] if raw.endswith("'s") else raw
        if word in _NOT_CONTENT or word in _POLAR or (len(word) < 3 and not word.isdigit()):
            continue
        out.add(stem(word))
    return out


def _polar(text: Any) -> bool:
    words = _words(text)
    return any(w in _POLAR or w.endswith("n't") for w in words)


def question_word(question: Any) -> str:
    """BRIEF 725c: what the question asks for: "which", "yes/no" (a did, is,
    whether ...) or "what" (every other: the thing itself). Pure."""
    plain = _ABOUT_RE.sub("", str(question or "")).strip().lstrip("\"'“")
    first = (_words(plain) or [""])[0]
    if first == "which":
        return "which"
    if first in _YES_NO:
        return "yes/no"
    return "what"


#: BRIEF 879 (b): the question's own words a yes/no statement without his yes
#: or no must hold (`topics.MIN_SHARED`'s figure).
YES_NO_SHARED = 2


def answers_it(question: Any, statement: Any, heard: Any, *, conclusion: bool = False,
               spent: set[str] | frozenset[str] = frozenset()) -> str:
    """BRIEF 725c (ii, iii): "" when the statement answers what the question
    asks, else why not. Deterministic, the floor under the prompt:

    * the statement is drawn from his words alone: each content word of it is
      his or the question's own (stems, `mind.subject.stem`);
    * BRIEF 725d (a) a QUESTION's statement is ON it: it shares a content
      word with that row's own question (its "About X:" head included), his
      yes or no too;
    * a QUESTION is answered by something of his it did not already say (his
      content words the question's own text lacks, its "About X:" head
      aside, the vague ones out): what a "what" gives and a "which" names;
      (d) a statement all in the question's own words only touches it, a
      polarity word in it notwithstanding ("Grumpy Allison is not worth
      knowing" to "Is 'Grumpy Allison is not worth knowing' about ...");
    * a CONCLUSION is decided by words of his said of its own subject: his
      turn shares a content word with it, and the statement quotes that word
      of his (BRIEF 738 (2); before 738 a word of his and ANOTHER word of the
      conclusion's, or his yes or no, would do);
    * (iii) `spent`: the words a voiced row he answered already took; what is
      left of his own after them must answer this row on its own."""
    said = _stems(statement)
    his = _stems(heard)
    asks = _stems(question)
    if not said and not _polar(statement):
        return "an empty statement"
    if said - asks - his:
        return "not drawn from his words alone: " + ", ".join(sorted(said - asks - his))
    own = (said & his) - _stems(_ABOUT_RE.sub("", str(question or "")))
    yes_no = _polar(statement) and _polar(heard)
    if conclusion:
        #: BRIEF 738 (2): ONE TURN OF HIS CANNOT SETTLE A REALISATION IT SHARES
        #: NO CONTENT WORD WITH, whatever the statement says (47724, "nothing
        #: in the log", settled 21 realisations about the lamp, an otter story,
        #: a pistachio bag), and the statement must QUOTE HIS WORDS ON ITS
        #: SUBJECT: a word of his that is the realisation's too. Until 738 a
        #: statement with a word of his and another of the realisation's, not
        #: the same word, passed.
        if not his & asks:
            return "his words share no word with it"
        if not (said & his) and not yes_no:
            return "nothing of his words"
        if not (said & his & asks):
            return "does not quote his words on its subject"
    elif not said & asks:
        return "shares no word with its question"
    elif question_word(question) == "yes/no" and not yes_no \
            and len(said & asks) < YES_NO_SHARED:
        #: BRIEF 879 (b): a "did" or "is" is answered by his yes or no, or by
        #: a statement that says the thing it asks about (at least
        #: `YES_NO_SHARED` of its words). 12-06 03:37Z "They were still gonna
        #: go down." (said to someone else) shares one word, "down", with
        #: "Did you actually put the Aeonglass down tonight?" and says
        #: neither.
        return "says neither yes nor no to it"
    elif not own:
        return "only touches its topic"
    if spent and not ((said & his) if conclusion else own) - spent:
        return "spent on the question asked aloud"
    return ""


def hold_to_statement(heard: Any, pool: Sequence[tuple[str, Mapping[str, Any], float]],
                      nvoiced: int, picked: tuple[list[int], list[int]],
                      statements: Mapping[int, str]
                      ) -> tuple[tuple[list[int], list[int]], list[dict[str, str]],
                                 dict[str, str]]:
    """BRIEF 725c: the picks the rule admits. The voiced rows (`pool[:nvoiced]`)
    pass as before; every other pick needs (i) a turn of his that states
    something, (ii) a statement that answers it (`answers_it`) and (iii) an
    answer left after what the voiced rows he answered spent. Returns the
    admitted picks, the refused (key, why, statement) and the admitted
    statements by key. Pure."""
    reading = turn_asks(heard)
    q = split(pool)
    #: (iii) what the voiced rows he answered took of his words: the words of
    #: his in each one's statement, or ALL of them when it gave none.
    spent: set[str] = set()
    for i in picked[0] + picked[1]:
        if i < nvoiced:
            given = statements.get(i)
            spent |= (_stems(given) & _stems(heard)) if given else _stems(heard)
    refused: list[dict[str, str]] = []
    kept: dict[str, str] = {}

    def admit(i: int) -> bool:
        if i < nvoiced:
            return True
        key, row, _s = pool[i]
        said = statements.get(i, "")
        why = f"his words are a {reading}" if reading else ""
        if not why and not said:
            why = "no statement"
        if not why:
            why = answers_it(row.get("question") or row.get("text"), said, heard,
                             conclusion=i >= q, spent=frozenset(spent))
        if why:
            refused.append({"key": key, "why": why, "statement": said})
            return False
        kept[key] = said
        return True

    out = ([i for i in picked[0] if admit(i)], [i for i in picked[1] if admit(i)])
    return out, refused, kept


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


@dataclass(frozen=True)
class AskFold:
    """BRIEF 888 (a): the asks his turn is on, for the exchange's one call."""

    turn_id: int
    heard: str
    asked: str
    at: float
    asks: tuple[tuple[str, dict[str, Any]], ...]
    #: How many of an ask's newest notes since its standing text are shown,
    #: as context only (no candidate is taken from them).
    notes_shown: int = ASK_NOTES_SHOWN
    #: The robot's reply, for the grounding of a name (`entries`).
    said: str = ""

    def schema(self) -> dict[str, Any]:
        from mind import asked as _asked

        return {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["ask", "name", "word", "by", "words"],
            "properties": {
                "ask": {"type": "integer", "minimum": 1, "maximum": max(1, len(self.asks))},
                "name": {"type": "string", "maxLength": _asked.NAME_CHARS},
                "word": {"type": "string", "enum": list(_asked.CALL_WORDS)},
                "by": {"type": "string", "enum": [_asked.BY_HIM, _asked.BY_ROBOT]},
                "words": {"type": "string", "maxLength": _asked.WORDS_CHARS}}}}

    @property
    def tokens(self) -> int:
        return ASK_TOKENS_BASE + ASK_TOKENS_PER * len(self.asks)

    def user(self) -> str:
        from mind import asked as _asked

        lines: list[str] = []
        for n, (_key, item) in enumerate(self.asks, start=1):
            lines.append(f"Ask {n}: {_clip(_asked.display(item), QUESTION_CHARS)}")
            standing = str(item.get(_asked.STANDING_TEXT) or "")
            if standing:
                lines.append(f"Where its thinking stands: {_clip(standing)}")
            since = float(item.get(_asked.STANDING_AT) or 0.0)
            notes = [str(n_.get("text") or "") for n_ in item.get("notes") or ()
                     if isinstance(n_, Mapping) and float(n_.get("at") or 0.0) > since]
            for note in notes[-self.notes_shown:] if self.notes_shown > 0 else ():
                lines.append(f"- its own note (context): {_clip(note, ASK_NOTE_CHARS)}")
            cands = [c for c in item.get(_asked.CANDIDATES) or ()
                     if isinstance(c, Mapping) and c.get("name")]
            lines.append("Its candidates so far: " + ("; ".join(
                f"{c['name']} = {c.get('word') or _asked.WORD_OFFERED}"
                f" ({c.get('by') or _asked.BY_ROBOT})" for c in cands)
                if cands else "none listed yet"))
        lines.append("Which answers to an ask's own question does this exchange put "
                     "forward, or give his explicit word on? Name a listed candidate again "
                     "only when this exchange changes his word on it.")
        return "\n".join(lines)

    def _grounded(self, i: int, name: str, by: str, word: str,
                  words: str) -> tuple[str, str] | None:
        """BRIEF 888, planning's ruling (12-07), where code can check it:
        `(by, word)` to keep, or None. WHO SAID IT AND THE TURN: `words` must
        be in THIS exchange, in the speaker's own text (his turn for `him`;
        the line before it or the reply for `robot`), and name the
        candidate. The robot's mention is `offered`, never more. Never a
        field word, never the ask's subject; nothing by `working` (the
        ask's notes are context, not this exchange). Whether he kept or
        scrapped one he has put forward is the call's reading of his
        explicit words (`ASK_RULES`); `mind.asked.add_candidates` holds the
        rest (a word only on a candidate already put forward). PURE."""
        from mind import asked as _asked

        key = _asked.name_key(name)
        _k, item = self.asks[i]
        if (not key or key in {_asked.name_key(w) for w in (*_asked.WORDS, *_asked.BYS)}
                or key == _asked.name_key(_asked.display(item))):
            return None
        quote = _asked.name_key(words)
        if not quote or key not in quote:
            return None
        if by == _asked.BY_HIM:
            #: Planning's fallback (12-08 dry run): no "running"; his word is
            #: offered or his explicit rejection.
            return ((by, word if word == _asked.WORD_SCRAPPED else _asked.WORD_OFFERED)
                    if quote in _asked.name_key(self.heard) else None)
        if by == _asked.BY_ROBOT and any(quote in _asked.name_key(t)
                                         for t in (self.asked, self.said)):
            return by, _asked.WORD_OFFERED
        return None

    def entries(self, reply: Any) -> dict[int, list[dict[str, Any]]]:
        """The reply's candidates per ask (0-based); a malformed one is none,
        and one its texts do not ground (`_grounded`) is none."""
        from mind import asked as _asked

        out: dict[int, list[dict[str, Any]]] = {}
        got = reply.get("ask") if isinstance(reply, Mapping) else None
        for e in got if isinstance(got, list) else ():
            if not isinstance(e, Mapping) or isinstance(e.get("ask"), bool) \
                    or not isinstance(e.get("ask"), int):
                continue
            i = int(e["ask"]) - 1
            if not 0 <= i < len(self.asks) or e.get("word") not in _asked.WORDS \
                    or e.get("by") not in _asked.BYS or not str(e.get("name") or "").strip():
                continue
            got = self._grounded(i, str(e["name"]), str(e["by"]), str(e["word"]),
                                 str(e.get("words") or ""))
            if got is not None:
                out.setdefault(i, []).append({"name": str(e["name"]), "word": got[1],
                                              "by": got[0], "words": str(e["words"])})
        return out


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
    from mind import turn_marks

    if turn_marks.resolves_nothing(store, rows[0]):
        #: BRIEF 879 (b): a turn marked overheard (his word, by a row) or
        #: not his resolves nothing.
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


def line_before(store: Any, session_id: str, turn_id: int) -> dict[str, Any] | None:
    """BRIEF 725: the robot's line before his turn, as its row (its run and
    its speech outcome), or None."""
    try:
        rows = store.query("turns", where={"session_id": session_id, "role": "assistant",
                                           "id": {"<": int(turn_id)}},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - no line before is an exchange without one
        return None
    return dict(rows[0]) if rows else None


class RowVectors:
    """BRIEF 725 (C1): the open rows' vectors, held in this process, each with
    the words it was made from (a row whose question changed is made again).
    Made by `Gateway.embed` on its worker thread; read on a worker thread."""

    def __init__(self) -> None:
        self.held: dict[str, tuple[str, list[float]]] = {}

    @staticmethod
    def text(row: Mapping[str, Any]) -> str:
        return _clip(str(row.get("question") or row.get("text") or ""), TEXT_CHARS)

    def missing(self, live: Sequence[tuple[str, Mapping[str, Any]]]) -> list[tuple[str, str]]:
        out = []
        for key, row in live:
            words = self.text(row)
            if words and self.held.get(key, ("",))[0] != words:
                out.append((key, words))
        return out

    def keep(self, rows: Sequence[tuple[str, str]], vectors: Sequence[Sequence[float]]) -> None:
        for (key, words), vector in zip(rows, vectors, strict=False):
            self.held[key] = (words, [float(x) for x in vector])

    def prune(self, keys: set[str]) -> None:
        for key in [k for k in self.held if k not in keys]:
            del self.held[key]

    def nearest(self, vector: Sequence[float], keys: Sequence[str], *, bar: float,
                few: int) -> list[tuple[str, float]]:
        """The `few` of `keys` nearest `vector`, at or above `bar` (cosine:
        the vectors are unit length), nearest first."""
        got = [(k, self.held[k][1]) for k in keys if k in self.held]
        if not got:
            return []
        try:
            import numpy as np

            sims = np.asarray([v for _k, v in got], dtype=np.float32) @ \
                np.asarray(vector, dtype=np.float32)
            scored = [(k, float(x)) for (k, _v), x in zip(got, sims, strict=False)]
        except ImportError:  # pragma: no cover - numpy is onnxruntime's
            scored = [(k, sum(a * b for a, b in zip(v, vector, strict=False))) for k, v in got]
        scored = [ks for ks in scored if ks[1] >= bar]
        scored.sort(key=lambda ks: -ks[1])
        return scored[:few]


def rank_frames(q_vecs: Sequence[Sequence[float]], f_vecs: Mapping[str, Sequence[float]]
                ) -> list[list[tuple[float, str]]]:
    """BRIEF 798 (6): per question vector, `(cosine, key)` of every frame
    row's vector, nearest first. Pure: run on a worker thread."""
    return [sorted(((cosine(vector, v), k) for k, v in f_vecs.items()), reverse=True)
            for vector in q_vecs]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return float(sum(x * y for x, y in zip(a, b, strict=False)))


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


#: BRIEF 725: the key a dry run gives a row it would mint.
MINT_KEY = "(minted)"
#: BRIEF 725 (C1): the mark on a question the robot asked him aloud in the
#: line before his words.
ASKED_ALOUD = "(asked him aloud just before)"


def asks_the_robot(heard: Any) -> bool:
    """BRIEF 725 (C5): are his words a request to the robot to tell or list
    (`ASKS_THE_ROBOT`, at their start, less a filler word)? Pure."""
    import re as _re

    words = _re.findall(r"[a-z0-9']+", str(heard or "").lower().replace("\u2019", "'"))
    while words and words[0] in _FILLER:
        words.pop(0)
    plain = " ".join(words)
    return any(plain == p or plain.startswith(p + " ") for p in ASKS_THE_ROBOT)


def exchange_lines(asked: str, heard: str, said: str) -> str:
    """The exchange as the call reads it: the line before, his words, the reply."""
    lines = []
    if asked:
        lines.append(f"The robot had said: \"{_clip(asked)}\"")
    lines.append(f"The person said: \"{_clip(heard)}\"")
    if said:
        lines.append(f"The robot replied: \"{_clip(said)}\"")
    return "\n".join(lines)


def user_message(asked: str, heard: str, said: str,
                 pool: Sequence[tuple[str, Mapping[str, Any], float]],
                 voiced: int = 0) -> str:
    lines = exchange_lines(asked, heard, said).split("\n")
    q = split(pool)
    if q:
        lines.append("")
        lines.append("The robot's open questions:")
    for n, (_key, row, _score) in enumerate(pool, start=1):
        if n == q + 1:
            lines.append("")
            lines.append(CONCLUSIONS_HEAD)
        question = str(row.get("question") or row.get("text") or "")
        mark = f" {ASKED_ALOUD}" if n <= voiced else ""
        lines.append(f"{n}. {_clip(question, QUESTION_CHARS)}{mark}")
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
                 now: Callable[[], float] = time.time, session_id: str = "reachy",
                 yielding: Any = None) -> None:
        self.store = store
        self.gateway = gateway
        #: BRIEF 725: a judge run OUTSIDE the brain (the backlog tool) has no
        #: gateway of the brain's to abort its calls: `yielding.call(make)`
        #: waits out the voice, abandons a call the voice needs the GPU for and
        #: issues it again (`tools/answer_backlog_725.py: VoiceYield`). None in
        #: the brain, whose gateway yields its ambient calls itself.
        self.yielding = yielding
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
            NOT_AN_ANSWER: 0, "booked": 0, "minted": 0, "requests": 0, "by_words": 0}
        #: BRIEF 725 (C1): the open rows' vectors.
        self.vectors = RowVectors()
        #: BRIEF 750: the follower's note (`social.thread_note.Follower`),
        #: written by this call where it runs (`thread` in its schema), by the
        #: follower's own call where it does not. None: no note.
        self.follower: Any = None

    # -- the two entries --------------------------------------------------

    def exchange(self, *, heard: str, said: str, who: str | None, run_id: str,
                 session_id: str, final: bool) -> bool:
        """The reply's last token: one exchange of his is complete. True when
        it was taken. A FINAL reply starts the judging; his words in a reply
        he cut off are judged with his next."""
        try:
            if self.follower is not None and session_id == self.session_id:
                #: BRIEF 750: the note frozen for his turn is spent.
                self.follower.exchange_done(session_id)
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
            await wait_to_start(self._hold(), tier_b=True)
            #: The reads (every curiosity row, scored) and below the writes (a
            #: resolve re-renders, a sibling scan reads them all again) are on
            #: a worker thread: 618's reason, the loop is the reply's.
            prepared = await self.gather(ex, pass_name=pass_name)
            follower = self.follower if pass_name == PASS_EXCHANGE else None
            #: BRIEF 888 (a): the asks his turn is on, read with the rest.
            ask = (await asyncio.to_thread(self.ask_fold, ex)
                   if pass_name == PASS_EXCHANGE else None)
            if prepared is None:
                if follower is not None:
                    #: BRIEF 750: no judgement runs; the follower's own call
                    #: writes the note at the same point.
                    await follower.write(ex.session_id)
                if ask is None:
                    return None
                #: BRIEF 888 (a): the call carries the ask's part alone.
                prepared = (ask.turn_id, ask.heard, ask.asked, [], 0)
                follower = None
            turn_id, heard, asked, pool, nvoiced = prepared
            #: BRIEF 750: the note rides this call (one call, not two).
            fold = (await asyncio.to_thread(follower.prepare, ex.session_id)
                    if follower is not None else None)
            t0 = time.monotonic()
            with deferrable.deferrable(CONSUMER, nested=True) as scope:
                self.scopes.append(scope)
                try:
                    reply, error = await self._call(asked, heard, ex.said, pool,
                                                    nvoiced, fold=fold, ask=ask), None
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
            if fold is not None and isinstance(reply, dict) and not error:
                from ..social.thread_note import BY_JUDGEMENT

                await asyncio.to_thread(follower.apply, fold, reply.get("thread"),
                                        by=BY_JUDGEMENT)
            if ask is not None:
                await asyncio.to_thread(self.apply_ask, ex, ask, reply, error=error)
                if not pool:
                    return None
            return await asyncio.to_thread(self.apply, ex, turn_id, heard, pool, reply,
                                           error=error, ms=ms, pass_name=pass_name,
                                           nvoiced=nvoiced)

    # -- BRIEF 725: what the line asked, and the rows nearest in meaning ------

    def _embedder(self) -> Any:
        return getattr(self.gateway, "embed", None) if self.gateway is not None else None

    async def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        embed = self._embedder()
        if not texts:
            return []
        return [list(v) for v in await embed(list(texts), deadline_s=EMBED_DEADLINE_S,
                                             priority=EMBED_PRIORITY,
                                             tags={"consumer": CONSUMER})]

    async def index(self, live: Sequence[tuple[str, Mapping[str, Any]]]) -> int:
        """Make the vectors of the open rows not yet held, a batch at a time
        (the embedder's worker thread). Returns how many were made."""
        todo = self.vectors.missing(live)
        for at in range(0, len(todo), EMBED_BATCH):
            chunk = todo[at:at + EMBED_BATCH]
            self.vectors.keep(chunk, await self._embed([w for _k, w in chunk]))
        self.vectors.prune({k for k, _r in live})
        return len(todo)

    def _read(self, ex: Exchange) -> tuple[int, str, dict[str, Any] | None, str,
                                            list[tuple[str, dict[str, Any]]],
                                            dict[str, Any] | None] | None:
        """On a worker thread: his turn, the line before it (its row and its
        speech), the open rows, and the line's frame and booking."""
        from mind import voiced

        turn_id, heard = ex.turn_id, ex.heard
        if not turn_id:
            found = his_turn(self.store, ex.run_id)
            if found is None:
                return None
            turn_id, heard = found
        line = line_before(self.store, ex.session_id, turn_id)
        asked = ex.asked if ex.asked is not None else (_speech(line.get("text"))
                                                        if line else "")
        live = topics.live(self.store, self.now())
        entry = voiced.entry(self.store, str((line or {}).get("run_id") or ""))
        return turn_id, heard, line, asked, live, entry

    async def book(self, line: Mapping[str, Any] | None, entry: Mapping[str, Any] | None,
                   live: Sequence[tuple[str, Mapping[str, Any]]], *,
                   dry: bool = False) -> list[dict[str, Any]]:
        """BRIEF 725 (C3): what the line before his turn asked, each question
        against the row it voiced (`mind.voiced`); booked once. A line that
        never reached the room asks nothing. `dry` writes nothing (a row that
        would be minted is named `MINT_KEY`)."""
        from mind import voiced

        got = voiced.booked(entry)
        if got is not None:
            return got
        if line is None or line.get("speech_outcome") not in HEARD_OUTCOMES:
            return []
        run_id = str(line.get("run_id") or "")
        asked = voiced.questions_in(_speech(line.get("text")))
        origin = str((entry or {}).get("origin") or voiced.ORIGIN_REPLY)
        frame = [str(k) for k in (entry or {}).get("frame") or ()]
        rows = await asyncio.to_thread(
            lambda: {k: r for k in frame if (r := curiosity_engine._raw_row(self.store, k))})
        out: list[dict[str, Any]] = []
        #: A line with no question that put a frame row to him (a raise said as
        #: a statement) is read whole, against its frame alone.
        whole = not asked and bool(rows)
        if whole:
            asked = [_clip(_speech(line.get("text")), QUESTION_CHARS)]
        #: BRIEF 887 (b): A LINE WITH NO QUESTION AND NO FRAME is read whole
        #: against the robot's own open OFFERS alone ("Want to hear it?"): one
        #: it told in other words was made aloud, and 879's asked-aloud rule
        #: closes it on his next turn. 12-08 01:58:40 and 02:01:22 the teaser
        #: was told so and booked to nothing.
        offers = {k: r for k, r in live if voiced.is_offer(r.get("question"))} \
            if not asked and not rows else {}
        if offers:
            said = _clip(_speech(line.get("text")), QUESTION_CHARS)
            if said:
                vectors = await self._embed([said, *(RowVectors.text(r)
                                                     for r in offers.values())])
                near_offer = await asyncio.to_thread(
                    rank_frames, vectors[:1], dict(zip(offers, vectors[1:], strict=False)))
                if near_offer and near_offer[0] and near_offer[0][0][0] >= VOICED_BAR:
                    best = near_offer[0][0]
                    out.append({"question": str(offers[best[1]].get("question") or said),
                                "key": best[1], "how": voiced.OFFER,
                                "score": round(best[0], 4)})
        if asked:
            vectors = await self._embed([*asked, *(RowVectors.text(r) for r in rows.values())])
            q_vecs, f_vecs = vectors[:len(asked)], dict(zip(rows, vectors[len(asked):],
                                                            strict=False))
            keys = [k for k, _r in live]
            #: BRIEF 798 (6): each question's cosines to the frame's rows,
            #: sorted, on a worker thread.
            ranked = await asyncio.to_thread(rank_frames, q_vecs, f_vecs)
            for question, vector, scored in zip(asked, q_vecs, ranked, strict=False):
                if scored and scored[0][0] >= VOICED_BAR:
                    out.append({"question": question, "key": scored[0][1], "how": voiced.FRAME,
                                "score": round(scored[0][0], 4)})
                    continue
                if whole:
                    out.append({"question": question, "key": "", "how": voiced.NONE})
                    continue
                near = self.vectors.nearest(vector, keys, bar=VOICED_BAR, few=1)
                if near:
                    out.append({"question": question, "key": near[0][0],
                                "how": voiced.MEANING, "score": round(near[0][1], 4)})
                    continue
                key = ""
                if voiced.mintable(question, origin=origin):
                    if dry:
                        key = MINT_KEY
                    else:
                        made = await asyncio.to_thread(
                            curiosity_engine.add, self.store, question, now=self.now(),
                            resolve_via=curiosity_engine.ROUTE_ASKED,
                            origin=voiced.MINT_ORIGIN)
                        key = str(made.get("key") or "")
                        if key:
                            self.counters["minted"] += 1
                out.append({"question": question, "key": key,
                            "how": voiced.MINTED if key else voiced.NONE})
        if not dry and run_id:
            await asyncio.to_thread(voiced.book, self.store, run_id, out, now=self.now(),
                                    said_at=_said_at(line))
            self.counters["booked"] += 1
        return out

    async def gather(self, ex: Exchange, *, pass_name: str = PASS_EXCHANGE,
                     dry: bool = False) -> tuple[int, str, str, list[Any], int] | None:
        """His turn, the line before it, and the pool: the rows the line
        voiced first (C1, C4), then the open rows nearest in meaning to the
        line and his words. None when there is nothing to ask about. With no
        embedder (or a failed embed) the word filter's pool, as before 725."""
        if self._embedder() is None:
            got = await asyncio.to_thread(self.prepare, ex, pass_name=pass_name)
            return None if got is None else (*got, 0)
        read = await asyncio.to_thread(self._read, ex)
        if read is None:
            return None
        turn_id, heard, line, asked, live, entry = read
        try:
            await self.index(live)
            booking = [] if pass_name == PASS_SETTLE else await self.book(
                line, entry, live, dry=dry)
            query = (await self._embed([" ".join(f"{asked} {heard}".split())]))[0]
        except Exception:  # noqa: BLE001 - an embed that failed is the word filter
            log.warning("answers: the meaning pool failed for turn %s; the word filter",
                        turn_id, exc_info=True)
            got = await asyncio.to_thread(self.prepare, ex, pass_name=pass_name)
            return None if got is None else (*got, 0)
        rows = dict(live)
        #: A row the booking just minted (or one the live read did not hold).
        extra = [str(b.get("key") or "") for b in booking
                 if b.get("key") and b.get("key") != MINT_KEY and b.get("key") not in rows]
        if extra:
            rows.update(await asyncio.to_thread(lambda: {
                k: r for k in extra
                if (r := curiosity_engine._raw_row(self.store, k)) is not None
                and curiosity_engine.is_open(r)}))
        voiced_pool: list[tuple[str, dict[str, Any], float]] = []
        for b in booking:
            key = str(b.get("key") or "")
            if not key or any(key == k for k, _r, _s in voiced_pool):
                continue
            if key == MINT_KEY:
                shown = {"question": b.get("question"), "kind": "question"}
            elif key in rows:
                #: C4: shown as the question it asked, whatever the row's kind.
                shown = {**rows[key], "question": b.get("question"), "kind": "question"}
            else:
                continue
            voiced_pool.append((key, shown, 1.0))
        taken = {k for k, _r, _s in voiced_pool}
        settle_only = pass_name == PASS_SETTLE
        keys = [k for k, r in live if k not in taken
                and (curiosity_engine.is_realization(k, r) or not settle_only)]
        near = self.vectors.nearest(query, keys, bar=NEAR_BAR, few=NEAR_FEW)
        asks = [(k, rows[k], sc) for k, sc in near
                if not curiosity_engine.is_realization(k, rows[k])]
        thoughts = [(k, rows[k], sc) for k, sc in near
                    if curiosity_engine.is_realization(k, rows[k])]
        pool = [*voiced_pool, *asks, *thoughts]
        if not pool:
            self.counters["no_candidates"] += 1
            return None
        return turn_id, heard, asked, pool, len(voiced_pool)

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
                    pool: Sequence[tuple[str, Mapping[str, Any], float]],
                    nvoiced: int = 0, *, fold: Any = None, ask: AskFold | None = None) -> Any:
        if self.gateway is None:
            raise RuntimeError("no gateway")
        if pool or ask is None:
            system, user = SYSTEM, user_message(asked, heard, said, pool, nvoiced)
            shape = schema(len(pool), split(pool))
            tokens = MAX_TOKENS_BASE + (MAX_TOKENS_PER + STATEMENT_TOKENS) * len(pool)
            if ask is not None:
                #: BRIEF 888 (a): the ask's part, after the judgement's.
                system = f"{system}\n\n{ASK_HEAD}\n{ASK_RULES}"
                user = f"{user}\n\n{ASK_HEAD}\n{ask.user()}"
                shape = {**shape, "required": [*shape["required"], "ask"],
                         "properties": {**shape["properties"], "ask": ask.schema()}}
                tokens += ask.tokens
        else:
            #: BRIEF 888 (a): no curiosity is close; the ask's part alone.
            system = ASK_ALONE
            user = f"{exchange_lines(asked, heard, said)}\n\n{ask.user()}"
            shape = {"type": "object", "additionalProperties": False, "required": ["ask"],
                     "properties": {"ask": ask.schema()}}
            tokens = ask.tokens
        if fold is not None:
            #: BRIEF 750: the follower's note, in the same call: its words
            #: after the judgement's, its fields under `thread`.
            system = f"{SYSTEM}\n\n{THREAD_HEAD}\n{fold.system}"
            user = f"{user}\n\n{THREAD_HEAD}\n{fold.user()}"
            shape = {**shape, "required": [*shape["required"], "thread"],
                     "properties": {**shape["properties"], "thread": fold.schema()}}
            tokens += fold.tokens
        req = JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            schema=shape, schema_name="curiosity_answer",
            max_tokens=tokens,
            **_sampling.request_kwargs(_sampling.JUDGING), tags={"consumer": CONSUMER})
        if self.yielding is not None:
            return await self.yielding.call(lambda: asyncio.wait_for(
                self.gateway.complete_json(req), DEADLINE_S + 1.0))
        return await asyncio.wait_for(self.gateway.complete_json(req), DEADLINE_S + 1.0)

    # -- BRIEF 888 (a): his turn on an ask --------------------------------

    def ask_fold(self, ex: Exchange) -> AskFold | None:
        """On a worker thread: the asks his turn is on (`mind.asked.talk_on`
        over his turn, the talk just before it and the reply), or None.
        Never raises."""
        from mind import asked as _asked
        from mind import subject as _subject

        try:
            if ex.session_id != self.session_id:
                return None
            turn_id, heard = ex.turn_id, ex.heard
            if not turn_id:
                found = his_turn(self.store, ex.run_id)
                if found is None:
                    return None
                turn_id, heard = found
            texts, row = _asked.talk_texts(self.store, session=ex.session_id, turn=turn_id)
            on = _asked.talk_on(_asked.load(self.store), texts, reply=ex.said,
                                lexicon=_subject.lexicon(self.store))
            if not on:
                return None
            at = epoch((row or {}).get("ts")) or self.now()
            before = ex.asked if ex.asked is not None else robot_before(
                self.store, ex.session_id, int(turn_id))
            return AskFold(turn_id=int(turn_id), heard=str(heard), asked=before,
                           at=float(at), said=str(ex.said or ""),
                           asks=tuple((_asked.key_of(i), dict(i)) for i in on))
        except Exception:  # noqa: BLE001 - an unread ask costs the judgement nothing
            log.warning("answers: the asks of %s were not read", ex.run_id, exc_info=True)
            return None

    def apply_ask(self, ex: Exchange, ask: AskFold, reply: Any, *,
                  error: str | None = None) -> int:
        """BRIEF 888 (a): his turn placed on each ask it is on, with the
        candidates the call read (none when it failed: his words still are).
        The number placed."""
        from mind import asked as _asked

        entries = {} if error else ask.entries(reply)
        placed = 0
        for i, (key, _item) in enumerate(ask.asks):
            got, _ = _asked.place_talk(self.store, key, turn=ask.turn_id, said=ask.heard,
                                       at=ask.at, candidates=entries.get(i, ()),
                                       now=self.now(), run_id=ex.run_id)
            placed += got == "placed"
        self.counters["ask_placed"] = self.counters.get("ask_placed", 0) + placed
        return placed

    # -- the effect ---------------------------------------------------------

    def apply(self, ex: Exchange, turn_id: int, heard: str,
              pool: Sequence[tuple[str, Mapping[str, Any], float]], reply: Any, *,
              error: str | None = None, ms: int = 0,
              pass_name: str = PASS_EXCHANGE, nvoiced: int = 0) -> dict[str, Any]:
        """One judgement: what it closed, and its ledger row."""
        now = self.now()
        picked = None if error else validate(reply, len(pool), split(pool))
        row: dict[str, Any] = {
            "event": LEDGER_EVENT, "at": iso(now), "pass": pass_name, "run_id": ex.run_id,
            "turn": int(turn_id), "candidates": len(pool), "ms": ms, "tier": TIER,
            #: BRIEF 725 (C5): what the call was shown, the voiced rows first.
            "shown": [k for k, _r, _s in pool], "voiced": [k for k, _r, _s in pool[:nvoiced]]}
        if picked is None:
            self.counters[FAILED] += 1
            row.update(outcome=FAILED, error=error or "not an answer")
            append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
            return row
        self.counters[JUDGED] += 1
        #: BRIEF 654 (3): A DENIAL IS NOT AN ANSWER. Words of his that did not
        #: recognise the subject or would not take it (`cooling.declined`)
        #: answer and settle nothing, whatever the judgement read in them.
        from mind import cooling, turn_marks

        from ..social import own_line as _own_line

        if turn_marks.marked(self.store, turn_id):
            #: BRIEF 879 (b): a turn marked overheard or not his resolves
            #: nothing, a question asked aloud included (planning's ruling
            #: (B)-narrow), whatever the judgement read in it.
            picked = ([], [])
            row["declined"] = True
            row["reading"] = "marked"
        elif _own_line.asks_again(heard):
            #: 764 (3): he asks for the line again, or says he did not hear
            #: it: never an answer (12-02 ~18:02Z, "I didn't hear you ...
            #: What did you say?" closed the oranges question).
            picked = ([], [])
            row["declined"] = True
            row["reading"] = "asks_again"
        elif asks_the_robot(heard):
            #: BRIEF 725 (C5): a request of his to the robot answers nothing,
            #: whatever the robot's reply then listed.
            picked = ([], [])
            row["declined"] = True
            row["reading"] = "request"
            self.counters["requests"] += 1
        elif cooling.declined(heard):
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
        #: BRIEF 725c: a row not asked aloud closes only on a statement of his
        #: that answers it; the voiced rows as before.
        picked, refused, stated = hold_to_statement(heard, pool, nvoiced, picked,
                                                    statements_of(reply, len(pool)))
        if refused:
            row["refused"] = refused
        if stated:
            row["statements"] = stated
        keys = [pool[i][0] for i in picked[0]]
        #: BRIEF 726 ruling (1): A ROW ASKED ALOUD WHOSE PREMISE HE DENIED is
        #: closed with his words (never asked again), whatever reading above
        #: emptied the picks, and kept as denied.
        denied = ([] if row.get("reading") == "asks_again"
                  else [pool[i][0] for i in denied_of(reply, nvoiced)])
        keys += [k for k in denied if k not in keys]
        if denied:
            row["denied"] = deny(self.store, denied, turn_id=turn_id, now=now)
            #: BRIEF 738 (4): his denial is no take-up of the line it denied.
            from ..social import own_line

            own_line.denied_by_judgement(self.store, int(turn_id), now=now)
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
            from mind import turn_marks

            if turn_marks.resolves_nothing(self.store, turn):
                #: BRIEF 879 (b): marked overheard or not his.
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

    # -- BRIEF 725: the backlog, dry first -----------------------------------

    async def would_close(self, ex: Exchange) -> dict[str, Any] | None:
        """One exchange judged by 725's rules and WRITTEN NOWHERE: what it
        was shown and what it would close (a row it would mint is
        `MINT_KEY`). None when there was nothing to ask about."""
        prepared = await self.gather(ex, pass_name=PASS_EXCHANGE, dry=True)
        if prepared is None:
            return None
        turn_id, heard, asked, pool, nvoiced = prepared
        return await self.verdict(ex, turn_id, heard, asked, pool, nvoiced)

    async def verdict(self, ex: Exchange, turn_id: int, heard: str, asked: str,
                      pool: Sequence[tuple[str, Mapping[str, Any], float]],
                      nvoiced: int) -> dict[str, Any]:
        """One call on this pool and the rules after it, WRITTEN NOWHERE:
        what closes and settles, each with its statement, and (725c) each
        pick of a row not asked aloud that the rule refused."""
        from mind import cooling

        try:
            reply, error = await self._call(asked, heard, ex.said, pool, nvoiced), None
        except Exception as exc:  # noqa: BLE001 - a failed call closes nothing
            reply, error = None, f"{type(exc).__name__}: {exc}"
        picked = None if error else validate(reply, len(pool), split(pool))
        reading = ""
        if picked is not None and (asks_the_robot(heard) or cooling.declined(heard)
                                   or cooling.not_taken_up(heard, asked)):
            reading, picked = "not an answer", ([], [])
        refused: list[dict[str, Any]] = []
        said = statements_of(reply, len(pool)) if picked is not None else {}
        if picked is not None:
            picked, refused, _stated = hold_to_statement(heard, pool, nvoiced, picked, said)
        questions = {k: str(r.get("question") or r.get("text") or "") for k, r, _s in pool}
        voiced_keys = {k for k, _r, _s in pool[:nvoiced]}
        out = {"turn": int(turn_id), "heard": heard, "asked": asked,
               "shown": [k for k, _r, _s in pool], "voiced": nvoiced,
               "error": error, "reading": reading, "closes": [], "settles": [],
               "refused": [{**r, "question": questions.get(r["key"], ""),
                            "voiced": r["key"] in voiced_keys} for r in refused]}
        for index in (picked or ([], []))[0]:
            key, row, _s = pool[index]
            out["closes"].append({"key": key, "question": str(row.get("question") or ""),
                                  "voiced": index < nvoiced,
                                  "statement": said.get(index, "")})
        for index in (picked or ([], []))[1]:
            key, row, _s = pool[index]
            out["settles"].append({"key": key, "question": str(row.get("question") or ""),
                                   "statement": said.get(index, "")})
        return out

    async def rejudge(self, ex: Exchange, *, voiced_keys: Sequence[str],
                      keys: Sequence[str]) -> dict[str, Any] | None:
        """BRIEF 725c: a past judgement asked again, WRITTEN NOWHERE. The pool
        is the rows that judgement had as voiced (shown first, as the line
        asked them when its booking holds the words) and `keys`, the rows it
        closed that were not, shown whatever their status now. None when his
        turn cannot be read or none of the rows exists."""
        from mind import voiced as voiced_book

        read = await asyncio.to_thread(self._read, ex)
        if read is None:
            return None
        turn_id, heard, line, asked, _live, entry = read
        spoken = {str(b.get("key") or ""): str(b.get("question") or "")
                  for b in voiced_book.booked(entry) or ()}

        def rows() -> tuple[list[Any], list[Any]]:
            first, rest = [], []
            for key in voiced_keys:
                got = curiosity_engine._raw_row(self.store, key)
                if got is not None and key not in keys:
                    first.append((key, {**got, "question": spoken.get(key) or got.get(
                        "question") or got.get("text"), "kind": "question"}, 1.0))
            asks = [(k, r, 1.0) for k in keys
                    if (r := curiosity_engine._raw_row(self.store, k)) is not None]
            rest = [x for x in asks if not curiosity_engine.is_realization(x[0], x[1])] + \
                [x for x in asks if curiosity_engine.is_realization(x[0], x[1])]
            return first, rest

        first, rest = await asyncio.to_thread(rows)
        if not rest:
            return None
        return await self.verdict(ex, turn_id, heard, asked, [*first, *rest], len(first))

    async def backlog(self, *, apply: bool = False,
                      upto: int | None = None) -> dict[str, Any]:
        """BRIEF 725: his voice and web turns since the oldest open row was
        born, oldest first, judged by 725's rules. DRY by default: what each
        would close, written nowhere; `apply` judges each as the hook does
        (`judge`, ledger pass `backlog`). A row a dry turn would close is
        counted once, at the first turn that closes it."""
        todo = await asyncio.to_thread(self.sweep_turns, after=0, upto=upto)
        report: dict[str, Any] = {"turns": len(todo), "judged": 0, "closes": [],
                                  "settles": [], "refused": [], "mints": 0, "requests": 0,
                                  "errors": 0, "error_rows": []}
        seen: set[str] = set()
        #: BRIEF 725c: a refused key is reported once, at its first turn.
        seen_refused: set[str] = set()
        for ex in todo:
            if apply:
                row = await self.judge(ex, pass_name=PASS_BACKLOG)
                if row is not None:
                    report["judged"] += 1
                    report["closes"].extend({"turn": ex.turn_id, "key": c["key"]}
                                            for c in row.get("closed") or ())
                continue
            got = await self.would_close(ex)
            if got is None:
                continue
            report["judged"] += 1
            report["errors"] += bool(got["error"])
            if got["error"]:
                #: BRIEF 725d: each failed call's cause, not only its count.
                report["error_rows"].append({"turn": got["turn"],
                                             "error": scrub(got["error"])})
            report["requests"] += got["reading"] == "not an answer"
            for c in got["closes"]:
                if c["key"] == MINT_KEY:
                    report["mints"] += 1
                elif c["key"] in seen:
                    continue
                seen.add(c["key"])
                report["closes"].append({"turn": got["turn"], "heard": got["heard"],
                                         "asked": got["asked"], **c})
            for c in got["settles"]:
                if c["key"] not in seen:
                    seen.add(c["key"])
                    report["settles"].append({"turn": got["turn"], "heard": got["heard"], **c})
            for r in got["refused"]:
                if r["key"] not in seen_refused:
                    seen_refused.add(r["key"])
                    report["refused"].append({
                        "turn": got["turn"], "heard": got["heard"], "key": r["key"],
                        "question": r["question"], "statement": r["statement"],
                        "why": r["why"], "voiced": r["voiced"]})
        return report

    def health(self) -> dict[str, Any]:
        return {"pending": len(self.pending),
                "in_flight": bool(self.task is not None and not self.task.done()),
                "sweeping": bool(self.sweep_task is not None and not self.sweep_task.done()),
                **self.counters}


__all__ = [
    "CONCLUSIONS_HEAD", "CONSUMER", "LEDGER_EVENT", "LEDGER_SOURCE", "PASS_SETTLE", "STATE",
    "SYSTEM", "TIER", "AnswerJudge", "Exchange", "answers_it", "candidates", "close",
    "his_turn", "hold_to_statement", "question_word", "robot_before", "schema", "settle",
    "split", "statements_of", "turn_asks", "user_message", "validate",
    "denied_of", "deny",
]
