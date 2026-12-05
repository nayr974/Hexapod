"""BRIEF 727 (b): a reply does not ask again what he has answered.

Ryan, 2026-12-01: "After I told it an answer to the "white phone" question, it
did not resolve it then repeated it to an unrelated statement". Run
`r1a5a9cb39eb5` (18:17:50Z, turn 48155) answered his "Alec has nothing to do
with how our conversations go." with a word-for-word copy of its own 18:08
question "Ryan, quick question. Where does the white phone go when you carry
it out of my sight?" (turn 48139), which he had answered at 48140 ("I don't
have a white phone, I only have a black phone.") and 725's judgement had
resolved.

THE CHECK, ON THE HEAD, BEFORE ANY AUDIO. `HeadGuard` sits where the reply's
released text goes onward (after 515's thinking filter and 692's read-back
guard, ahead of the echo guard and the voice). It reads the reply's OPENING:

* a first sentence that opens with a question word or an auxiliary ("Where",
  "Do", "Who's"), after a vocative ("Ryan, ..."), is held to its end; ending
  in "?" it is CHECKED, else released;
* a first sentence that announces a question ("Quick question.", "I was
  wondering, ...") is held with the sentence after it, and that one is
  checked when it ends in "?";
* anything else is released at its first word. STATEMENTS ARE NOT CHECKED.

The check (`Checker.check`) compares the question, by 716's meaning bar
(`mind.subject.MEANING_BAR`, 707's embedder), with the questions voiced in
this session that 725 booked (`mind.voiced`) and that are now resolved by him:
answered (`curiosity.answered_by_him`) or their premise denied (726,
`worth.DENIED_FIELD`). Those are read and embedded when his turn is committed
(`Checker.prepare`, beside recall, off the path), so on the head only the
question itself is embedded, on the gateway's worker thread. A session with no
such question costs nothing at all: no hold beyond the sentence, no embed.

A HIT drops the attempt before any audio (`AskedAgain`, raised from the
engine's settle) and the reply is requested ONCE more with one tail line:
`line_for` -- that it asked this at <time> and he answered <his words>. A
miss releases the held sentence as it was. No count, no cap, no timer
(`EMBED_DEADLINE_S` is the embedder's failure bound: a vector that does not
come is a miss, never a wait).
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger(__name__)

#: The `ledger` row (`source='gateway'`) one check writes.
EVENT = "asked_again"
CONSUMER = "turn.asked_again"
#: The embedder's failure bound (in process, ~3 ms a query): no vector is a miss.
EMBED_DEADLINE_S = 1.0
EMBED_PRIORITY = 0
#: The run's late tail opens with this when a hit re-requests the reply.
LINE_HEAD = "Already asked and answered"

OUTCOME_HIT = "hit"
OUTCOME_MISS = "miss"

_TAGS = re.compile(r"^(?:\s*\[[A-Za-z_]+(?::[^\]]*)?\])*\s*")
_WORD = re.compile(r"[A-Za-z0-9'’]+")
#: A sentence end: "?" or "!" at once; "." or "…" only before a space (a
#: decimal or an initial is not an end).
_END = re.compile(r"[?!]+|[.…]+(?=\s)")

#: The first words of a question (after a vocative).
INTERROGATIVES = frozenset("""
who what when where why how which whose whom
do does did is are was were am can could would will should shall may might must
have has had
who's what's where's when's why's how's which's who'd what'd where'd how'd why'd
isn't aren't wasn't weren't don't doesn't didn't can't couldn't wouldn't won't
shouldn't haven't hasn't hadn't mightn't mustn't
""".split())

#: Openings that announce a question: the question is what follows them.
LEAD_INS: tuple[tuple[str, ...], ...] = tuple(tuple(p.split()) for p in (
    "quick question", "a quick question", "one question", "one quick question",
    "a question", "question for you", "random question", "another question",
    "one more question", "just curious", "out of curiosity", "i'm curious",
    "i am curious", "i was wondering", "i wonder", "i've been wondering",
    "i have a question", "i have a quick question", "i've got a question",
    "can i ask you something", "let me ask you something", "can i ask",
    "let me ask", "curious",
))

#: At most this many vocatives are skipped ("Okay, Ryan, where ...").
VOCATIVES_MAX = 2


def _norm(word: str) -> str:
    return word.lower().replace("’", "'")


@dataclasses.dataclass(frozen=True)
class Head:
    """`opening`'s verdict on a reply's opening: `hold`, `pass` or `check`;
    for `check`, `question` (the question as 725 books one) and `end`, the
    index in the text through which the question runs."""

    state: str
    question: str = ""
    end: int = 0


HOLD = Head("hold")
PASS = Head("pass")


def _sentence(text: str, at: int, *, final: bool) -> tuple[int, str] | None:
    """The sentence starting at `at`: `(its end index, its last mark)`, or
    None while it is still arriving. At `final` the text's end is an end."""
    m = _END.search(text, at)
    if m is not None:
        return m.end(), m.group(0)[-1]
    if final:
        return len(text), ""
    return None


def _skip_vocatives(text: str, at: int, *, final: bool) -> int | None:
    """Past a vocative or a filler with its comma ("Ryan, ", "Okay, ").
    None while the first word could still be one."""
    for _ in range(VOCATIVES_MAX):
        m = _WORD.match(text, at)
        if m is None:
            return at
        after = m.end()
        if after >= len(text):
            return at if final else None
        if text[after] != ",":
            return at
        at = after + 1
        while at < len(text) and text[at].isspace():
            at += 1
    return at


def _lead(words: Sequence[str], complete: bool) -> str:
    """`full` when `words` open with a lead-in, `prefix` while they could
    still become one, else ``""``. `complete`: the last word is whole."""
    for phrase in LEAD_INS:
        n = len(phrase)
        if len(words) >= n and tuple(words[:n]) == phrase and (len(words) > n or complete):
            return "full"
    for phrase in LEAD_INS:
        k = len(words)
        if 0 < k <= len(phrase):
            head = tuple(words[:k - 1]) == phrase[:k - 1]
            last = phrase[k - 1] == words[-1] if complete else phrase[k - 1].startswith(words[-1])
            if head and last and (k < len(phrase) or not complete):
                return "prefix"
    return ""


def _question_of(text: str, start: int, end: int) -> str:
    """The question as 725 books one (`voiced.questions_in`: a short one is
    read with the sentence before it), from the held text through `end`."""
    from mind import voiced

    got = voiced.questions_in(text[:end])
    return got[-1] if got else " ".join(text[start:end].split())


def opening(text: str, *, final: bool = False) -> Head:
    """THE HEAD'S VERDICT on a reply's opening (`text`, as released so far).
    Pure. `final`: no more text is coming."""
    lead = _TAGS.match(text)
    at = lead.end() if lead else 0
    if at >= len(text) or (text[at:].startswith("[") and "]" not in text[at:]):
        return PASS if final else HOLD
    at = _skip_vocatives(text, at, final=final)
    if at is None:
        return HOLD
    first = _sentence(text, at, final=final)
    body = text[at:first[0]] if first else text[at:]
    words = [_norm(w) for w in _WORD.findall(body)]
    complete = first is not None or bool(re.search(r"[^A-Za-z0-9'’]$", body))
    if not words:
        return PASS if final or first else HOLD
    kind = _lead(words, complete)
    if kind == "prefix":
        return PASS if final else HOLD
    if kind == "full":
        if first is None:
            return HOLD
        end, mark = first
        if mark == "?":
            return Head("check", _question_of(text, at, end), end)
        #: The lead-in was a sentence of its own: the next one is the question.
        nxt = end
        while nxt < len(text) and text[nxt].isspace():
            nxt += 1
        if nxt >= len(text):
            return PASS if final else HOLD
        second = _sentence(text, nxt, final=final)
        if second is None:
            return HOLD
        if second[1] == "?":
            return Head("check", _question_of(text, nxt, second[0]), second[0])
        return PASS
    if words[0] not in INTERROGATIVES:
        if len(words) == 1 and not complete:
            #: "Wh..." may still become "Where": the word is not whole yet.
            if any(q.startswith(words[0]) for q in INTERROGATIVES):
                return PASS if final else HOLD
        return PASS
    if len(words) == 1 and not complete:
        return PASS if final else HOLD
    if first is None:
        return HOLD
    end, mark = first
    if mark == "?":
        return Head("check", _question_of(text, at, end), end)
    return PASS


class HeadGuard:
    """One reply's guard over its opening (`opening`). `feed` returns what may
    go on now ("" while it holds); a `check` verdict leaves it `waiting` with
    `question` until the engine settles it (`release` on a miss, `drop` on a
    hit). Once released it passes everything."""

    __slots__ = ("active", "buffer", "question", "waiting", "dropped", "checked")

    def __init__(self) -> None:
        self.active = True
        self.buffer = ""
        self.question = ""
        self.waiting = False
        self.dropped = False
        self.checked = False

    def feed(self, text: str) -> str:
        if not self.active:
            return text
        self.buffer += text
        if self.waiting:
            return ""
        return self._decide(final=False)

    def finish(self) -> str:
        """The stretch ended: decide on what is held. "" if it now waits."""
        if not self.active or self.waiting:
            return ""
        return self._decide(final=True)

    def _decide(self, *, final: bool) -> str:
        head = opening(self.buffer, final=final)
        if head.state == "hold":
            return ""
        if head.state == "check":
            self.question = head.question
            self.waiting = True
            return ""
        return self.release()

    def release(self) -> str:
        """Everything held goes on, and the guard stands down."""
        out, self.buffer = self.buffer, ""
        self.active = self.waiting = False
        return out

    def drop(self) -> str:
        """A hit: what was held is never spoken; the attempt ends."""
        out, self.buffer = self.buffer, ""
        self.active = self.waiting = False
        self.dropped = True
        return out


# ---------------------------------------------------------------- the store


@dataclasses.dataclass(frozen=True)
class Asked:
    """One question voiced in this session and resolved by him since."""

    question: str
    key: str
    at: float | None
    answer: str
    how: str


@dataclasses.dataclass(frozen=True)
class Hit:
    """A head question near one he has resolved."""

    asked: Asked
    question: str
    score: float


def _iso_epoch(value: Any) -> float | None:
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def session_floor(store: Any) -> float | None:
    """The instant this session (the robot's day) opened: `state.day_boundary`'s
    `at`. None when it cannot be read (no floor)."""
    try:
        row = store.get("state", "day_boundary")
    except Exception:  # noqa: BLE001 - an unread boundary is no floor
        return None
    record = (row or {}).get("json") if isinstance(row, Mapping) else None
    return _iso_epoch(record.get("at")) if isinstance(record, Mapping) else None


def resolution(row: Mapping[str, Any] | None) -> str:
    """`answered`, `denied` or "": how he resolved a booked row."""
    from mind.worth import DENIED_FIELD

    from mind import curiosity

    if not isinstance(row, Mapping):
        return ""
    if str(row.get("status") or "") != curiosity.RESOLVED:
        return ""
    if row.get(DENIED_FIELD):
        return "denied"
    return "answered" if curiosity.answered_by_him(row) else ""


def resolved_voiced(store: Any, *, since: float | None = None) -> list[Asked]:
    """THE QUESTIONS TO CHECK AGAINST: each question 725 booked against a row
    it voiced (`mind.voiced`), said at or after `since`, whose row he has
    since resolved (`resolution`). Reads only; never raises."""
    from mind.common import read_state

    from mind import curiosity, voiced

    try:
        ring = read_state(store, voiced.STATE) or {}
    except Exception:  # noqa: BLE001 - an unread ring is nothing to check
        return []
    out: list[Asked] = []
    seen: set[str] = set()
    rows: dict[str, Any] = {}
    for line in ring.get(voiced.LINES_KEY) or ():
        if not isinstance(line, Mapping):
            continue
        at = line.get("said_at", line.get("at", line.get("booked_at")))
        at = float(at) if isinstance(at, int | float) else None
        if since is not None and at is not None and at < since:
            continue
        for booked in voiced.booked(line) or ():
            key = str(booked.get("key") or "")
            question = " ".join(str(booked.get("question") or "").split())
            if not key or booked.get("how") not in voiced.VOICED or not question \
                    or question in seen:
                continue
            if key not in rows:
                try:
                    rows[key] = curiosity._raw_row(store, key)
                except Exception:  # noqa: BLE001
                    rows[key] = None
            how = resolution(rows[key])
            if not how:
                continue
            seen.add(question)
            out.append(Asked(question, key, at, str((rows[key] or {}).get("answer") or ""),
                             how))
    return out


def nearest_hit(mine: Sequence[float], pairs: Sequence[tuple[Asked, Any]], question: str,
                bar: float) -> Hit | None:
    """BRIEF 798 (6): the nearest asked question at `bar` or over, as `check`
    took it inline. Pure: run on a worker thread."""
    best: Hit | None = None
    for item, vector in pairs:
        if not vector:
            continue
        score = _cosine(mine, vector)
        if score >= bar and (best is None or score > best.score):
            best = Hit(item, question, round(score, 4))
    return best


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    num = sum(float(x) * float(y) for x, y in zip(a, b, strict=False))
    den = (sum(float(x) * float(x) for x in a) * sum(float(y) * float(y) for y in b)) ** 0.5
    return num / den if den else 0.0


def clock_of(at: float | None, tz: Any = None) -> str:
    """`11:08 AM`, in the robot's zone (a name or a tzinfo)."""
    if at is None:
        return "earlier"
    zone: Any = tz
    if isinstance(tz, str) and tz:
        try:
            from zoneinfo import ZoneInfo

            zone = ZoneInfo(tz)
        except Exception:  # noqa: BLE001
            zone = None
    stamp = datetime.datetime.fromtimestamp(float(at), zone or datetime.UTC)
    return stamp.strftime("%I:%M %p").lstrip("0")


def line_for(hit: Hit, tz: Any = None) -> str:
    """THE ONE TAIL LINE a re-request carries: what it asked, when, and his
    words."""
    asked = hit.asked
    said = f'he answered "{asked.answer}"' if asked.answer else "he answered it"
    if asked.how == "denied":
        said = (f'he answered "{asked.answer}" (the question took for granted something '
                "that is not so)") if asked.answer else "he said its premise was not so"
    return (f'{LINE_HEAD}: you asked him "{asked.question}" at {clock_of(asked.at, tz)} '
            f"and {said}.")


class Checker:
    """The engine's check (`RunEngine.asked_again`): the session's resolved
    voiced questions, read and embedded at his turn's commit (`prepare`), and
    the head question compared with them (`check`)."""

    def __init__(self, store: Any, embed: Any, *, bar: float | None = None,
                 tz: Any = None) -> None:
        from mind import subject

        self.store = store
        self.embed = embed
        self.bar = float(subject.MEANING_BAR if bar is None else bar)
        self.tz = tz
        self._vectors: dict[str, list[float]] = {}
        self._prepared: dict[str, asyncio.Future[list[Asked]]] = {}

    async def _vectors_of(self, texts: Sequence[str]) -> list[list[float]] | None:
        if self.embed is None or not texts:
            return None
        try:
            got = await self.embed(list(texts), deadline_s=EMBED_DEADLINE_S,
                                   priority=EMBED_PRIORITY, tags={"consumer": CONSUMER})
        except Exception:  # noqa: BLE001 - no vector is a miss
            log.warning("asked again: the embed failed", exc_info=True)
            return None
        return [[float(x) for x in v] for v in got or ()]

    async def _read(self) -> list[Asked]:
        def read() -> list[Asked]:
            return resolved_voiced(self.store, since=session_floor(self.store))

        asked = await asyncio.to_thread(read)
        todo = [a.question for a in asked if a.question not in self._vectors]
        if todo:
            got = await self._vectors_of(todo)
            for text, vector in zip(todo, got or (), strict=False):
                self._vectors[text] = vector
        held = {a.question for a in asked}
        for gone in [t for t in self._vectors if t not in held]:
            del self._vectors[gone]
        return asked

    def prepare(self, run_id: str) -> None:
        """At his turn's commit: read and embed what a head may be checked
        against, as a task. Never raises."""
        try:
            self._prepared[str(run_id)] = asyncio.ensure_future(self._read())
        except Exception:  # noqa: BLE001
            log.warning("asked again: nothing prepared for %s", run_id, exc_info=True)

    def forget(self, run_id: str) -> None:
        task = self._prepared.pop(str(run_id), None)
        if task is not None and not task.done():
            task.cancel()

    async def asked(self, run_id: str) -> list[Asked]:
        task = self._prepared.get(str(run_id))
        if task is None:
            self.prepare(run_id)
            task = self._prepared.get(str(run_id))
        if task is None:
            return []
        try:
            return list(await asyncio.shield(task))
        except Exception:  # noqa: BLE001 - nothing read is nothing to check
            return []

    async def check(self, run_id: str, question: str) -> tuple[Hit | None, dict[str, Any]]:
        """The head question against the session's resolved voiced questions.
        `(the hit or None, what it cost)`. Never raises."""
        t0 = time.perf_counter()
        asked = await self.asked(run_id)
        waited = (time.perf_counter() - t0) * 1000
        cost: dict[str, Any] = {"against": len(asked), "prepare_wait_ms": round(waited, 3),
                                "embed_ms": None}
        if not asked or not question.strip():
            return None, cost
        t1 = time.perf_counter()
        got = await self._vectors_of([question])
        cost["embed_ms"] = round((time.perf_counter() - t1) * 1000, 3)
        if not got:
            return None, cost
        #: BRIEF 798 (6): the scan over every resolved question's vector, a
        #: pure-Python cosine each, on a worker thread: this runs on his reply.
        pairs = [(item, self._vectors.get(item.question)) for item in asked]
        best = await asyncio.to_thread(nearest_hit, got[0], pairs, question, self.bar)
        return best, cost


class AskedAgain(Exception):  # noqa: N818 - a signal, as `asyncio.CancelledError` is
    """Raised by the engine's settle on a hit: the attempt ends before any
    audio and `_drive_turn` requests the reply once more with the line."""

    def __init__(self, hit: Hit, dropped: str) -> None:
        super().__init__(hit.asked.question)
        self.hit = hit
        self.dropped = dropped


__all__ = [
    "CONSUMER", "EVENT", "INTERROGATIVES", "LEAD_INS", "LINE_HEAD", "OUTCOME_HIT",
    "OUTCOME_MISS", "Asked", "AskedAgain", "Checker", "Head", "HeadGuard", "Hit",
    "clock_of", "line_for", "opening", "resolution", "resolved_voiced", "session_floor",
]
