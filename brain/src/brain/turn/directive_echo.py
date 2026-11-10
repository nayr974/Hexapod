"""BRIEF 398: an inner directive is never spoken -- the deliverer's vote.

`docs/architecture/personality.md` 3.5 (what reaches speech). At 01:26:40Z on
2026-11-08 (turn 19566) the robot said aloud "Ryan's back at the desk and I'm
not meant to greet...": the inner life's arrival directive of turn 19564
("Greeting them is not this thought's to do") read back as speech. An
instruction to the model about what NOT to do became the thing it did.

WHAT THIS MODULE IS. The lexical judgment the engine asks at a robot-own spoken
turn's terminal, before a byte reaches the speaker: does the reply RESTATE one
of the brain's own directives? Nothing here speaks, holds or retries; the
engine (`RunEngine._directive_refused`, `_retry_without_directive`) owns that.

**A DIRECTIVE'S DISTINCTIVE PHRASES.** A directive is split into sentences
(and clauses at `;` and `:`); a phrase is DISTINCTIVE when it carries an
INSTRUCTION WORD -- a negation (`not`, `never`, `no`, `nothing`, `-n't`, ...),
all folded to one token -- and at least `MIN_TOKENS` content tokens in all.
That is the signature of the defect: "Greeting them is not this thought's to
do" is an instruction about what not to do, and "not meant to greet" is that
instruction said aloud. A descriptive sentence ("Ryan just came into the
room") is not distinctive, so a reply that merely greets him, or says what the
directive described, can never be refused by it. Content tokens are
`mind.topics`' content words, stemmed by `mind.seen_activity`'s crude stemmer
(381's own two tokenisers, not a third), so "greeting" and "greet" are one.

**THE VOTE IS 381'S: THREE LEXICAL JUDGES, AND ALL THREE MUST AGREE**
(`mind/seen_activity.py`, "NOVEL BY A 3/3 VOTE"; precision over recall --
any judge that dissents keeps the reply). Per distinctive phrase:

  1. `vote_shared`  -- the reply shares at least `topics.MIN_SHARED` (2) of the
     phrase's tokens: 381's canon floor, so one common word is never a match;
  2. `vote_contain` -- those shared tokens are at least
     `seen_activity.CONTAIN_BAR` (0.5) of the phrase: 381's containment bar;
  3. `vote_instruction` -- the shared tokens include the phrase's instruction
     word: the reply restates the INSTRUCTION, not only its topic.

The incident, worked: "Greeting them is not this thought's to do." is
{greet, NOT, thought}; "Ryan's back at the desk and I'm not meant to greet"
shares {greet, NOT} -- two (vote 1), 2/3 of the phrase (vote 2), and the
negation is among them (vote 3). "Hey Ryan, good to see you back" shares
nothing with it. The bars are 381's and are not re-picked here.

**WHICH DIRECTIVES.** A turn's own `Turn.directives` (each robot-own builder
names the instruction text it wrote -- never the content it asks to be voiced,
so a delivered impulse restated is not refused) and, for `RECENT_S`, every
directive a turn driven on ANY session carried (`RecentDirectives`, one per
engine, and one engine serves every session): the inner life's
arrival directive lives on `reachy-iv` and the reply that read it back was on
`reachy`, so a vote over the speaking turn's own directives alone would not
have seen it.

`/health.voice.refused_directive` and `.retried` are `COUNTS`, process
counters like `BRACKET_COUNTS` beside them; the ledger row is
`speech.refused_directive` (`EVENT`, `ROW_WRITES`).
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from mind import seen_activity, topics

#: The ledger row, `source='gateway'` (the echo guard's source: a verdict on
#: what the speaker is handed).
EVENT = "speech.refused_directive"
SOURCE = "gateway"
#: The row's keys, exactly. `attempt` 1 is the first reply; 2 is the retry,
#: refused again, after which nothing is said. `retried` says whether this
#: refusal led to a retry. `phrase` is the directive's own words (OURS);
#: `reply` is the robot's refused reply, clipped -- the robot's own words, kept
#: so a false refusal can be read (CLAUDE.md, decision 107: rows may carry them).
ROW_WRITES = frozenset({
    "event", "run_id", "session_id", "trigger", "attempt", "retried",
    "phrase", "directive_chars", "from_turn", "reply", "reply_chars",
    "shared", "contain",
})
REPLY_CLIP = 200

#: A phrase needs this many tokens IN ALL (the instruction word included) to be
#: distinctive -- one fewer than `topics.MIN_SHARED` could never pass vote 1.
MIN_TOKENS = 2
#: 381's bars, by import.
MIN_SHARED = topics.MIN_SHARED
CONTAIN_BAR = seen_activity.CONTAIN_BAR

#: The one token every negation folds to.
NOT = "not"
NEGATIONS = frozenset({
    "not", "no", "never", "nothing", "nor", "none", "cannot", "neither",
    "nobody", "nowhere",
})

#: How long a directive another turn carried stays in the vote. The inner
#: voice's own grounding window (`deliver.GROUNDING_WINDOW_S`, 600 s): what was
#: said out front that long ago is still "just now" to it, and this is the same
#: question asked the other way round.
RECENT_S = 600.0
#: The most directives kept. A bound on memory, not a policy: at the live rate
#: (a handful of robot-own turns an hour) it is never reached.
RECENT_MAX = 64

_WORD = re.compile(r"[a-z0-9']+")
_TAG = re.compile(r"\[[^\]]*\]")
_SPLIT = re.compile(r"(?<=[.!?;:])\s+|\n+")


def _token(raw: str) -> str:
    """One word as the vote reads it: NOT, a stemmed content word, or ""."""
    word = raw.strip("'")
    if word in NEGATIONS or word.endswith("n't"):
        return NOT
    base = (word[:-2] if word.endswith("'s") else word).replace("'", "")
    if not base or base not in topics.words(base):
        return ""
    return next(iter(seen_activity.stems(base)), "")


def tokens(text: Any) -> frozenset[str]:
    """The text's tokens: negations as `NOT`, content words stemmed."""
    lowered = _TAG.sub(" ", str(text or "").lower().replace("’", "'"))
    return frozenset(t for t in (_token(w) for w in _WORD.findall(lowered)) if t)


def phrases(directive: Any) -> list[tuple[str, frozenset[str]]]:
    """The directive's DISTINCTIVE phrases, `(text, tokens)`, in order."""
    out = []
    for piece in _SPLIT.split(str(directive or "")):
        text = piece.strip()
        found = tokens(text)
        if NOT in found and len(found) >= MIN_TOKENS:
            out.append((text, found))
    return out


def vote_shared(phrase: frozenset[str], reply: frozenset[str]) -> bool:
    """Vote 1: at least `MIN_SHARED` of the phrase's tokens are in the reply."""
    return len(phrase & reply) >= MIN_SHARED


def vote_contain(phrase: frozenset[str], reply: frozenset[str]) -> bool:
    """Vote 2: the shared tokens are at least `CONTAIN_BAR` of the phrase."""
    return bool(phrase) and len(phrase & reply) / len(phrase) >= CONTAIN_BAR


def vote_instruction(phrase: frozenset[str], reply: frozenset[str]) -> bool:
    """Vote 3: the reply restates the phrase's instruction word."""
    return NOT in (phrase & reply)


VOTES = (vote_shared, vote_contain, vote_instruction)


@dataclass(frozen=True)
class Refusal:
    """A reply that restates a directive: which phrase, of which directive."""

    phrase: str
    directive: str
    shared: int
    contain: float
    from_turn: bool


def restates(reply: Any, directives: Iterable[str], *,
             own: Sequence[str] = ()) -> Refusal | None:
    """The first directive phrase all three judges say the reply restates.

    `own` is the speaking turn's own directives (the ones a retry can remove);
    they are judged first, so a refusal names the directive in the prompt when
    there is one. None means the reply may be spoken.
    """
    said = tokens(reply)
    if not said:
        return None
    seen: set[str] = set()
    ordered = [(d, True) for d in own] + [(d, False) for d in directives]
    for directive, mine in ordered:
        text = str(directive or "")
        if not text.strip() or text in seen:
            continue
        seen.add(text)
        for phrase, found in phrases(text):
            if all(vote(found, said) for vote in VOTES):
                shared = len(found & said)
                return Refusal(phrase=phrase, directive=text, shared=shared,
                               contain=round(shared / len(found), 3),
                               from_turn=mine)
    return None


def strip_directive(text: str | None, directive: str) -> str | None:
    """`text` with the directive removed, whitespace tidied; None stays None."""
    if text is None:
        return None
    if not directive:
        return text
    out = text.replace(directive, "")
    return re.sub(r"\n{3,}", "\n\n", out).strip()


class RecentDirectives:
    """Every directive a driven turn carried, for `RECENT_S`. Process memory.

    Thread-safe because the engine is not the only caller of `/health`; never
    raises, because a record of what was said is never worth a turn.
    """

    def __init__(self, *, window_s: float = RECENT_S, cap: int = RECENT_MAX) -> None:
        self.window_s = float(window_s)
        self._items: deque[tuple[float, str]] = deque(maxlen=int(cap))
        self._lock = threading.Lock()

    def note(self, directives: Iterable[str], *, now: float | None = None) -> None:
        at = time.time() if now is None else float(now)
        with self._lock:
            for text in directives:
                if isinstance(text, str) and text.strip() and phrases(text):
                    self._items.append((at, text))

    def recent(self, *, now: float | None = None) -> list[str]:
        at = time.time() if now is None else float(now)
        with self._lock:
            return [text for ts, text in self._items if at - ts <= self.window_s]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class DirectiveCounts:
    """`/health.voice.refused_directive` and `.retried`, since the process began."""

    FIELDS = ("refused_directive", "retried")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts = dict.fromkeys(self.FIELDS, 0)

    def note_refused(self) -> None:
        with self._lock:
            self._counts["refused_directive"] += 1

    def note_retried(self) -> None:
        with self._lock:
            self._counts["retried"] += 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)

    def reset(self) -> None:
        with self._lock:
            self._counts = dict.fromkeys(self.FIELDS, 0)


COUNTS = DirectiveCounts()


__all__ = [
    "COUNTS",
    "EVENT",
    "ROW_WRITES",
    "VOTES",
    "DirectiveCounts",
    "RecentDirectives",
    "Refusal",
    "phrases",
    "restates",
    "strip_directive",
    "tokens",
]
