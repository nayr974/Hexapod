"""BRIEF 725: a question the robot voices is BOOKED against what it asked.

Planning's reading of the live store (bench/725, 11-26 to 12-01): of 44 raises,
13 named no curiosity at all, and in 6 of the 20 that did, the line asked
something else ("which coastal animal is the best one?" under a row about the
transcriber's names), so his reply closed the wrong row and the question asked
had none to close. A question asked inside a reply was booked nowhere: no
`taken_up` raise in five days, 139 reply questions answered.

ONE ROW, `STATE`: a ring of the robot's spoken lines, each keyed by its RUN.

* THE FRAME (`note_frame`): what the prompt put to the line -- the raise's
  item's curiosity (`social.perform._mark_raised`), a lively reply's
  On-my-mind items its words are on and an invited reply's item
  (`turn.engine`) -- written when the line is spoken, by id, no text read.
* THE BOOKING (`book`): what the line ACTUALLY asked, written by the answer
  judgement (`brain.mind_loop.curiosity_answers`) when his next turn comes,
  one entry per question in the line (`questions_in`): the row it voiced
  (`FRAME`: a frame row the question is on, by meaning; `MEANING`: else the
  nearest open row; `MINTED`: else a question row minted from the spoken
  words, `mintable`), or `NONE`.

The judgement always shows the booked rows to its call (C1), and
`agenda.resolve_asked` closes nothing a line did not voice (C2). Pure helpers
and two `cas_row` writes; never raises.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

from .common import cas_row, read_state, truncate

STATE = "mind.voiced"
WRITER = "mind.voiced"
#: The ring's bound: the lines whose answers are still to come.
RING = 128
LINES_KEY = "lines"

FRAME = "frame"
MEANING = "meaning"
MINTED = "minted"
NONE = "none"
#: BRIEF 887 (b): a line with no question and no frame that told one of the
#: robot's own open OFFERS in other words ("I've been sitting on it all day
#: and I've got one I actually like." for "I've got a name I like. Want to
#: hear it?"): the offer was made aloud, so his next turn answers it.
OFFER = "offer"
#: The bookings that name a row the line voiced.
VOICED = (FRAME, MEANING, MINTED, OFFER)

#: The origin a raise's frame is noted under, and a reply's.
ORIGIN_RAISE = "raise"
ORIGIN_REPLY = "reply"
#: The origin a minted row carries (`curiosity.add`).
MINT_ORIGIN = "voiced"

#: A question this short (content words) is read with the sentence before it.
CONTEXT_BELOW = 4
QUESTION_CHARS = 300

_TAG = re.compile(r"\[[A-Z_]+(?::[^\]]*)?\]")
_SENTENCE = re.compile(r"[^.?!]*[.?!]+|[^.?!]+$")
_WORD = re.compile(r"[a-z0-9']+")

#: A reply's question that is an offer, a request to repeat or a check on
#: the robot itself is not a question about him or his world: never minted.
NOT_MINTED: tuple[str, ...] = (
    "want me to", "do you want me", "shall i", "should i", "can i ", "could i ",
    "may i ", "say it again", "say that again", "could you say", "can you say",
    "could you repeat", "did i get", "you want the", "want to hear", "you good",
    "still there", "can you hear", "you hear me",
)


#: BRIEF 887 (b): the openings of a question that is the robot's offer to
#: tell or do something it holds, not a question about him.
OFFERS: tuple[str, ...] = ("want to hear", "want me to", "do you want me", "shall i",
                           "should i tell", "you want the")


def is_offer(question: Any) -> bool:
    """BRIEF 887 (b): is this stored question the robot's own offer? Pure."""
    low = " ".join(str(question or "").lower().replace("\u2019", "'").split())
    return any(o in low for o in OFFERS)


def _plain(text: Any) -> str:
    return " ".join(_TAG.sub(" ", str(text or "")).split())


def questions_in(text: Any) -> list[str]:
    """The questions a spoken line asked, in order: each sentence ending in
    `?`, read with the sentence before it when it is short (`CONTEXT_BELOW`
    content words: "Which one is it?" is asked of what came before). Pure."""
    from . import topics

    sentences = [s.strip() for s in _SENTENCE.findall(_plain(text)) if s.strip()]
    out: list[str] = []
    for i, sentence in enumerate(sentences):
        if not sentence.endswith("?") or len(topics.words(sentence)) < 1:
            continue
        asked = sentence
        if len(topics.words(sentence)) < CONTEXT_BELOW and i > 0 \
                and not sentences[i - 1].endswith("?"):
            asked = f"{sentences[i - 1]} {sentence}"
        out.append(truncate(asked, QUESTION_CHARS))
    return out


def mintable(question: str, *, origin: str) -> bool:
    """May a question with no row be minted? A RAISE's always (the agenda
    chose to ask it); a REPLY's when it asks about him or his world -- it says
    "you" -- holds three content words, and is no offer, repeat or check
    (`NOT_MINTED`). Pure."""
    from . import topics

    plain = " ".join(_WORD.findall(str(question or "").lower()))
    if len(topics.words(question)) < 2:
        return False
    if origin == ORIGIN_RAISE:
        return True
    padded = f" {plain} "
    if any(f" {p.strip()} " in padded for p in NOT_MINTED):
        return False
    about_him = any(w == "you" or w.startswith(("you'", "your")) for w in plain.split())
    return about_him and len(topics.words(question)) >= 3


def _lines(row: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    got = (row or {}).get(LINES_KEY)
    return [dict(x) for x in got if isinstance(x, Mapping)] if isinstance(got, list) else []


def entry(store: Any, run_id: str) -> dict[str, Any] | None:
    """The line of this run, or None."""
    if not run_id:
        return None
    for line in _lines(read_state(store, STATE)):
        if str(line.get("run_id") or "") == str(run_id):
            return line
    return None


def _merge(store: Any, run_id: str, update: Any) -> bool:
    if not run_id:
        return False

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        lines = _lines(out)
        found = next((x for x in lines if str(x.get("run_id") or "") == str(run_id)), None)
        if found is None:
            found = {"run_id": str(run_id)}
            lines.append(found)
        update(found)
        out[LINES_KEY] = lines[-RING:]
        return out

    return cas_row(store, STATE, change, writer=WRITER) is not None


def note_frame(store: Any, run_id: str, keys: Sequence[str], *, origin: str,
               now: float | None = None) -> bool:
    """The rows the prompt put to this line, by id. Never raises."""
    keys = [str(k) for k in keys if str(k or "").startswith("curiosity.")]
    if not keys and origin != ORIGIN_RAISE:
        #: A raise is noted with no row too: its question may be minted.
        return False
    at = time.time() if now is None else float(now)

    def update(line: dict[str, Any]) -> None:
        line["frame"] = sorted({*(line.get("frame") or ()), *keys})
        line.setdefault("origin", origin)
        if origin == ORIGIN_RAISE:
            line["origin"] = ORIGIN_RAISE
        line.setdefault("at", round(at, 3))

    try:
        return _merge(store, run_id, update)
    except Exception:  # noqa: BLE001 - a frame not noted is a booking by meaning
        return False


def book(store: Any, run_id: str, booked: Sequence[Mapping[str, Any]], *,
         now: float | None = None, said_at: float | None = None) -> bool:
    """What the line asked, each question with the row it voiced. Once.
    BRIEF 727: `said_at`, when the line was said (its `turns` row), so a
    reply that would ask it again can say when it was asked."""
    at = time.time() if now is None else float(now)

    def update(line: dict[str, Any]) -> None:
        line["booked"] = [dict(b) for b in booked]
        line["booked_at"] = round(at, 3)
        if said_at is not None:
            line["said_at"] = round(float(said_at), 3)

    try:
        return _merge(store, run_id, update)
    except Exception:  # noqa: BLE001 - an unbooked line is booked again next time
        return False


def booked(line: Mapping[str, Any] | None) -> list[dict[str, Any]] | None:
    """The line's booking, or None when it has not been booked."""
    if not isinstance(line, Mapping) or "booked" not in line:
        return None
    return [dict(b) for b in line.get("booked") or () if isinstance(b, Mapping)]


def voiced_keys(line: Mapping[str, Any] | None) -> list[str]:
    """The rows the line voiced, in its order."""
    out: list[str] = []
    for b in booked(line) or ():
        key = str(b.get("key") or "")
        if key and b.get("how") in VOICED and key not in out:
            out.append(key)
    return out


__all__ = [
    "FRAME", "MEANING", "MINTED", "MINT_ORIGIN", "NONE", "OFFER", "OFFERS", "ORIGIN_RAISE",
    "ORIGIN_REPLY", "STATE", "VOICED", "book", "booked", "entry", "is_offer", "mintable",
    "note_frame",
    "questions_in", "voiced_keys",
]
