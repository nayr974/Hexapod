"""BRIEF 957: ITS OWN REPLY IS NOT GROUND FOR A RECORD.

personality.md sections 4 and 7; decision 402. Ryan, 12-11: an invented
memory is "fine character so long as it's not stored as record of fact".

The instance (12-11 08:20Z, reply t61682): asked "Do you dream?", the robot
said "it comes out as a diary I don't trust afterwards ... I got a bit of one
last night about the shelf." By 16:00Z that line had come to rest as the inner
life's gist ("The shelf made it into last night's diary ..."), two moments
("... got the honest answer, diary included") and thirteen curiosities ("What
does the diary say about tonight?"). No row of anything that happened held a
diary or a dream: only its own spoken line did.

THE RULE, ONE OWNER:

* Where its own reply is read as a source it is LABELLED as something it
  SAID (`SAID_WHO`, `SAID_NOTE`), never shown as what happened.
* A stored claim about its OWN past or its own records (a dream, a diary, a
  journal, something it did last night or yesterday: `claims_own_past`)
  needs a ground other than its own spoken line: a row of what happened
  (`lived`: `selfhood.resolve`'s lived evidence, test_789's ground for a
  self-observation, less the `spoken` kind -- its own reply). One resting on
  its reply alone, or on nothing, is REFUSED at the write (`gate`), with one
  `own_word.refused` row naming the site. Every writer of a claim asks it:
  self-observations, moments (the inner life's NOTE, REFLECT, REMEMBER and
  the memory tool's `mark_moment`), findings (the inner life's RESOLVE and
  DETAIL), facts about itself, the inner life's gist, and curiosities'
  premises (`premise=True`: a question presupposes what it asks about).

The reply itself is untouched: what it says aloud is character.

A recount of an exchange ("I asked him yesterday", "he told me last night")
is 715's (`recount.claims`) and is not a claim about its own past here: its
own asking IS its spoken line. A record word owned by him or another person
("his diary dates", "she dreamed") is not its own.

`mind` imports nothing (`mind/pyproject.toml`): the store is duck-typed.
Never raises: a read that fails grounds nothing.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any

from .common import append_ledger, iso, truncate

log = logging.getLogger(__name__)

WRITER = "mind.own_word"
LEDGER_SOURCE = "route"
REFUSED_EVENT = "own_word.refused"
#: The refusal's reason, on every site's drop and row.
WHY = "own_word_only"
#: The robot's own reply, where a reader is shown it (the inner life's
#: grounding and conversation blocks): something it SAID.
SAID_WHO = "you said (out loud)"
SAID_NOTE = ("A line of yours here is what you SAID, not a record of what "
             "happened: a dream, a diary, a memory or something you did that it "
             "tells of is not true because you said it, and is never kept as fact.")
#: The kind `selfhood.resolve` gives its own reply said aloud: never a ground
#: for a claim about its own past.
SPOKEN = "spoken"
CLAIM_CHARS = 200

#: Its records: a diary, its journal, a dream it had. A bare "journal" is
#: a paper a search found, and "dreaming" is reverie's wish: neither is here.
_RECORD_RE = re.compile(
    r"\b(diary|diaries|dreamt|dreamed|dreams?(?=\s+diary)|(?<=my\s)journal|"
    r"(?<=my\s)dreams?|(?<=last night's\s)dreams?)\b", re.I)
#: A diary date is his calendar, never its record.
_CALENDAR_RE = re.compile(r"\bdiary\s+dates?\b", re.I)
#: The words before a record word that make it another's; any other
#: possessive does too ("Pepys's diary"), except a day's ("last night's").
_OWNERS = frozenset({"his", "he", "he'd", "ryan", "she", "she'd", "her", "they", "they'd",
                     "their"})
_DAY_POSSESSIVE = frozenset({"night's", "tonight's", "today's", "yesterday's", "morning's",
                             "day's", "week's"})
_OWNER_SPAN = 4
#: "the diary of ..." is someone's.
_OF_RE = re.compile(r"\s+of\b", re.I)
#: A time in its past ("I got a bit of one last night").
_PAST_RE = re.compile(
    r"\b(last\s+night|yesterday|this\s+morning|earlier\s+today|overnight|"
    r"the\s+other\s+(?:night|day)|while\s+(?:you|he)\s+(?:were|was)\s+"
    r"(?:away|out|gone|asleep))\b", re.I)
_I_RE = re.compile(r"\bI(?:'m|’m|'ve|’ve|'d|’d)?\b")
_WORD_RE = re.compile(r"[A-Za-z'’]+")
_SENTENCE_RE = re.compile(r"[^.?!]+[.?!]?[\"”']?")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.findall(str(text or "")) if s.strip()]


def _owned_by_another(sentence: str, start: int, end: int) -> bool:
    if _OF_RE.match(sentence, end):
        return True
    before = [w.lower().replace("’", "'")
              for w in _WORD_RE.findall(sentence[:start])][-_OWNER_SPAN:]
    return any(w in _OWNERS or (w.endswith("'s") and w not in _DAY_POSSESSIVE
                                and w not in ("it's", "that's", "what's", "there's",
                                              "here's", "who's", "he's", "she's"))
               for w in before)


def _records(sentence: str) -> bool:
    plain = _CALENDAR_RE.sub(" ", sentence)
    return any(not _owned_by_another(plain, m.start(), m.end())
               for m in _RECORD_RE.finditer(plain))


def claims_own_past(text: Any, *, premise: bool = False) -> bool:
    """Does `text` state something of the robot's OWN past or records? PURE.

    A sentence counts when it names its records (a diary, a journal, a dream
    it had) not owned by another, or puts "I" at a time in its past (last
    night, yesterday, this morning ...) without recounting an exchange
    (`recount.claims`). A question claims nothing, unless `premise`: then its
    presupposition counts ("What does the diary say about tonight?")."""
    from .recount import claims

    for sentence in _sentences(str(text or "")):
        if sentence.rstrip("\"”' ").endswith("?") and not premise:
            continue
        if _records(sentence):
            return True
        if _PAST_RE.search(sentence) and _I_RE.search(sentence) and not claims(sentence):
            return True
    return False


def as_refs(cites: Any) -> list[str]:
    """Refs in `selfhood.resolve`'s `table:id` shape, from what a writer
    holds: ref text (`turn 12`, `tool 4`, `ledger:88`), or 738's cite dicts
    (`{"table": "ledger", "id": 5}`). A run cite names no row. PURE."""
    from .selfhood import parse_refs

    out: list[str] = []
    items: Iterable[Any] = cites if isinstance(cites, list | tuple | set) else [cites]
    for item in items:
        if isinstance(item, Mapping):
            table = str(item.get("table") or "")
            table = {"turn": "turns", "tool": "tool_calls"}.get(table, table)
            if table in ("turns", "tool_calls", "ledger") and str(item.get("id") or "").isdigit():
                out.append(f"{table}:{int(item['id'])}")
        elif item is not None:
            out += parse_refs(str(item))
    return list(dict.fromkeys(out))


def lived(store: Any, refs: Iterable[str]) -> list[dict[str, Any]]:
    """The refs that are a row of what HAPPENED: `selfhood.resolve`'s lived
    evidence (an act, a lived ledger row, a moment marked outside the inner
    life), never its own reply said aloud (`SPOKEN`; his turn resolves to
    that reply too). Never raises."""
    from .selfhood import resolve

    out = []
    for ref in dict.fromkeys(str(r) for r in refs or ()):
        try:
            got = resolve(store, ref)
        except Exception:  # noqa: BLE001 - a ref that cannot be read grounds nothing
            log.warning("own_word: %s could not be resolved", ref, exc_info=True)
            got = None
        if got is not None and got.get("kind") != SPOKEN:
            out.append(got)
    return out


def refusal(store: Any, text: Any, refs: Any = (), *, premise: bool = False) -> str:
    """`WHY` when `text` claims its own past and no ref is a row of what
    happened; "" otherwise. Reads the store only for such a claim."""
    if not claims_own_past(text, premise=premise):
        return ""
    return "" if lived(store, as_refs(refs)) else WHY


def refuse(store: Any, *, site: str, text: Any, refs: Any = (), now: float | None = None,
           writer: str = WRITER) -> int | None:
    """THE REFUSAL, COUNTED ON A ROW: the site, the claim's first words and
    the refs it offered. Never raises."""
    import time

    at = time.time() if now is None else float(now)
    try:
        return append_ledger(store, LEDGER_SOURCE, {
            "event": REFUSED_EVENT, "site": str(site), "why": WHY,
            "claim": truncate(" ".join(str(text or "").split()), CLAIM_CHARS),
            "refs": as_refs(refs), "at": round(at, 3), "ts": iso(at)}, writer=writer)
    except Exception:  # noqa: BLE001 - accounting never costs the refusal
        log.warning("own_word: the refusal row was not written", exc_info=True)
        return None


def gate(store: Any, *, site: str, text: Any, refs: Any = (), now: float | None = None,
         premise: bool = False, writer: str = WRITER) -> str:
    """The one call a writing site makes: `refusal`, and its row when it
    refuses. "" when the write may go ahead."""
    why = refusal(store, text, refs, premise=premise)
    if why:
        refuse(store, site=site, text=text, refs=refs, now=now, writer=writer)
    return why


__all__ = [
    "LEDGER_SOURCE", "REFUSED_EVENT", "SAID_NOTE", "SAID_WHO", "SPOKEN", "WHY", "WRITER",
    "as_refs", "claims_own_past", "gate", "lived", "refusal", "refuse",
]
