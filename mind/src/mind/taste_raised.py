"""BRIEF 949: A TASTE RAISED IN TALK (design 3.3, Part C). Pure, but for its reads.

docs/research/taste-depth-design-2026-12-11.md 3.3, with planning's
restatements (binding, 12-12):

* THE RAISED TASTE IS CHOSEN BY CODE ALONE. His utterance's in-process embed
  (the short ones quick recall skips included) against the standing tastes'
  vectors, over a nearness floor (`NEAR_FLOOR`), one at most. No engine call
  before the first token; the match with its embed under 5 ms at p99
  (`brain.context.raised_taste`, turn-latency invariant 25).
* THE APPRAISAL MAY ONLY REFUSE IT: its `raised` and `on_raised` say no;
  they never choose or widen a taste (`brain.mind_loop.exchange_appraisal`).
* ITEM 6 IS DROPPED: no strength is read from a reply (947b's fixed s), so
  the line cannot deepen a taste by its wording; an occasion still counts
  once per exchange. `primed` stays a mark on the occasion, nothing more.

WHAT A TASTE'S VECTOR IS BUILT FROM (`sources`). Not its label alone: the
standing labels include "the whole thing", "that one", "the name", "please"
and "read it", and a label's vector meets ordinary talk. A taste has ONE
VECTOR PER OCCASION, each made from the label and HIS WORDS THAT DREW THE
REACTION in that exchange (his newest turn before the robot's reacting line,
inside the exchange: `drew_words`), so "the whole thing" (four occasions
about Akira, a task, a Samsung story and a joke) is four vectors, each its
own thing, and his utterance is put to the nearest one. An occasion with no
turn of his to read (a row rebuilt from its evidence, `from: row`, or a turn
not found) gives the label alone, marked `label`; the match tools print how
many of each.

THE STANDING TASTES (`standing`): the rows the self block's taste line can
name (`taste.line_picks`' filter without its limit): a depth, not retired,
not joined, a label with a content word, |felt| at least `taste.LINE_MIN_L`.
Before 947b's apply no row has a depth, so nothing stands and no line rides.

THE LINE (`line`), placed directly after the mood line: what it is, liked or
disliked, how much (`strength_word` of L) and how long (since its first
occasion). Plain wording; it does not tell the reply what to do.

THE MOOD (`scale`): when the appraisal says `on_raised`, today's push times
`1 + g·L` (`GAIN` g 1.0), held under the trace multiplier's bound by its
shape (`mind.mood.push`, `scale`); the trace is banked from the unscaled
size, so the scaling and 948's repeat multiplier do not compound.

FRESHNESS (`confirm_raised`): `raised` yes moves F only
(`taste_depth.raised`), never L.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import StoreLike, as_float, as_int, row_writer, truncate

#: The nearness floor: the raised taste's best occasion vector at or over this
#: cosine (bge-small, both sides embedded as passages). One at most.
NEAR_FLOOR = 0.80
#: Design 3.3 (4): the push is scaled by `1 + GAIN * L` when it landed on it.
GAIN = 1.0
#: His words that drew an occasion, cut for the vector's text.
DREW_CHARS = 300
#: The line's strength word, on L (947b's fixed s 0.6: one occasion is 0.18,
#: three spaced returns about 0.4, many about 0.6).
STRENGTH_WORDS: tuple[tuple[float, str], ...] = ((0.25, "a little"), (0.45, "clearly"),
                                                  (math.inf, "deeply"))
#: The source marks (what a vector was made from), for the tools and the DONE.
FROM_EXCHANGE = "exchange"
FROM_LABEL = "label"
DAY = 86400.0
#: The occasion field naming the reacting line(s).
TURNS = "turns"
#: His own turns (CLAUDE.md's population); the user-role rows before a
#: reacting line that are not his (presence, social, overheard) are passed.
HIS_SOURCES = frozenset({"voice", "web"})
HIS_SCAN = 8


@dataclass(frozen=True)
class Source:
    """One vector's text: the taste, the occasion's exchange, what it is made of."""

    key: str
    text: str
    made_from: str
    exchange: Any = None


@dataclass(frozen=True)
class Raised:
    """The one raised taste of a turn."""

    key: str
    label: str
    felt: float
    level: float
    score: float
    line: str

    def as_row(self) -> dict[str, Any]:
        return {"key": self.key, "label": self.label, "felt": round(self.felt, 4),
                "L": round(self.level, 4), "score": round(self.score, 4), "line": self.line}


def standing(state: Mapping[str, Any] | None, now: float) -> list[tuple[str, dict[str, Any]]]:
    """The tastes a turn can raise (see the module docstring). Pure."""
    from . import taste

    if not isinstance(state, Mapping):
        return []
    out = []
    for key, row in taste.reader_rows(state, "things"):
        if not taste.has_depth(row) or taste.retired(row) or row.get(taste.JOINED):
            continue
        if not taste.has_content_word(taste._label(key, row)):
            continue
        if abs(taste.felt(row, now)) < taste.LINE_MIN_L:
            continue
        out.append((key, row))
    return out


def occasions_of(state: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    """A survivor's occasions: its own and its joined rows' (947a's pointer),
    one per exchange, in time order."""
    from . import taste

    targets = state.get("targets") if isinstance(state.get("targets"), Mapping) else {}
    rows = [targets.get(key)] + [r for k, r in targets.items()
                                 if isinstance(r, Mapping) and k != key
                                 and taste.survivor(targets, str(k)) == key]
    seen: set[Any] = set()
    out = []
    for row in rows:
        for occ in (row or {}).get(taste.OCCASIONS) or ():
            if not isinstance(occ, Mapping):
                continue
            mark = occ.get("exchange") if occ.get("exchange") is not None else id(occ)
            if mark in seen:
                continue
            seen.add(mark)
            out.append(dict(occ))
    out.sort(key=lambda o: as_float(o.get("at")))
    return out


def drew_words(store: StoreLike, *, session_id: str, occasion: Mapping[str, Any]) -> str:
    """His newest turn before the occasion's reacting line, inside its
    exchange (id at or after the exchange's first turn). "" when there is
    none to read. Never raises."""
    turns = [as_int(t) for t in occasion.get(TURNS) or () if as_int(t) > 0]
    if not turns:
        return ""
    floor = as_int(occasion.get("exchange"))
    try:
        rows = list(store.query("turns", where={"session_id": session_id, "role": "user",
                                                "id": {"<": min(turns)}},
                                order="id desc", limit=HIS_SCAN) or ())
    except Exception:  # noqa: BLE001 - an unread turn is the label alone
        return ""
    for row in rows:
        if floor and as_int(row.get("id")) < floor:
            return ""
        #: HIS words only: a presence line, an own-initiative prompt or an
        #: overheard line before the reacting line is not what drew it.
        if str(row.get("source") or "") in HIS_SOURCES:
            return " ".join(str(row.get("text") or "").split())
    return ""


def reacting_words(store: StoreLike, *, occasion: Mapping[str, Any]) -> str:
    """The robot's own reacting line(s) of the occasion (its spoken text,
    tags stripped). "" when unread. Never raises."""
    from . import taste

    out = []
    for t in occasion.get(TURNS) or ():
        try:
            rows = list(store.query("turns", where={"id": as_int(t)}, limit=1) or ())
        except Exception:  # noqa: BLE001
            continue
        if rows and rows[0].get("role") == "assistant":
            out.append(taste.spoken_text(rows[0]) or "")
    return " ".join(" ".join(out).split())


def sources(state: Mapping[str, Any], key: str, row: Mapping[str, Any], *,
            words: Callable[[Mapping[str, Any]], str]) -> list[Source]:
    """One vector text per occasion: the label and his words that drew it;
    the label alone (once) where no occasion has words of his."""
    from . import taste

    label = taste._label(key, row)
    out: list[Source] = []
    seen: set[str] = set()
    for occ in occasions_of(state, key):
        his = truncate(words(occ) or "", DREW_CHARS).strip()
        if not his:
            continue
        text = f"{label}: {his}"
        if text in seen:
            continue
        seen.add(text)
        out.append(Source(key, text, FROM_EXCHANGE, occ.get("exchange")))
    if not out:
        out.append(Source(key, label, FROM_LABEL))
    return out


def strength_word(level: float) -> str:
    for edge, word in STRENGTH_WORDS:
        if level < edge:
            return word
    return STRENGTH_WORDS[-1][1]


def how_long(first_at: float | None, now: float) -> str:
    """Since its first occasion, in plain words."""
    if first_at is None:
        return ""
    days = max(0.0, (now - float(first_at)) / DAY)
    if days < 1.0:
        return "since today"
    if days < 14.0:
        n = int(days)
        return f"for {n} day{'s' if n != 1 else ''}"
    if days < 61.0:
        return f"for {int(days // 7)} weeks"
    return f"for {int(days // 30)} months"


def line(state: Mapping[str, Any], key: str, row: Mapping[str, Any], now: float) -> str:
    """The one line of state: what it is, liked or disliked, how much, how long."""
    from . import taste, taste_depth

    label = taste._label(key, row)
    depth = row.get(taste.DEPTH)
    lv = taste_depth.level(depth, now)
    felt = taste.felt(row, now)
    occ = occasions_of(state, key)
    first = as_float(occ[0].get("at")) if occ and occ[0].get("at") is not None else \
        (as_float(depth.get("t")) if isinstance(depth, Mapping) and depth.get("t") else None)
    verb = "like" if felt > 0 else "dislike"
    span = how_long(first, now)
    stale = taste_depth.freshness(depth, now) < taste.STALE_F
    tail = f", {span}" if span else ""
    while_ = f" ({taste.STALE_MARK})" if stale else ""
    return f"Raised just now: {label}. You {verb} it {strength_word(lv)}{tail}{while_}."


def raised_of(state: Mapping[str, Any], key: str, score: float, now: float) -> Raised | None:
    """The `Raised` of a standing taste's key, or None when it no longer stands."""
    from . import taste, taste_depth

    row = ((state.get("targets") or {}) if isinstance(state, Mapping) else {}).get(key)
    if not isinstance(row, Mapping) or not taste.has_depth(row):
        return None
    return Raised(key=key, label=taste._label(key, row), felt=taste.felt(row, now),
                  level=taste_depth.level(row[taste.DEPTH], now), score=float(score),
                  line=line(state, key, row, now))


def best(scores: Iterable[tuple[str, float]], floor: float = NEAR_FLOOR
         ) -> tuple[str, float] | None:
    """The nearest taste at or over the floor (a taste's score is its best
    occasion's), one at most; ties by key."""
    top: dict[str, float] = {}
    for key, score in scores:
        if score > top.get(key, -math.inf):
            top[key] = float(score)
    over = [(k, s) for k, s in top.items() if s >= floor]
    if not over:
        return None
    over.sort(key=lambda ks: (-ks[1], ks[0]))
    return over[0]


def scale(level: float, gain: float = GAIN) -> float:
    """Design 3.3 (4): what the push is multiplied by when the exchange landed
    on the raised taste (`mind.mood.push` holds the product under its bound)."""
    return 1.0 + gain * max(0.0, min(1.0, float(level)))


@row_writer
def confirm_raised(store: StoreLike, key: str, now: float | None = None) -> bool:
    """Design 3.3 (5): the appraisal said the thing was in fact the subject:
    the survivor's freshness rises (F only, never L). False when the row has
    no depth (before 947b's apply) or is not held."""
    from . import taste, taste_depth

    at = time.time() if now is None else float(now)
    state = taste.load(store)
    targets = dict(state.get("targets") or {})
    home = taste.survivor(targets, str(key))
    row = targets.get(home)
    if not isinstance(row, Mapping) or not taste.has_depth(row) or taste.retired(row):
        return False
    held = dict(row)
    held[taste.DEPTH] = taste_depth.raised(held[taste.DEPTH], at, taste_depth.read(store))
    targets[home] = held
    state["targets"] = targets
    taste.save(store, state)
    return True


def made_from(srcs: Sequence[Source]) -> dict[str, int]:
    """How many vectors of each kind (the DONE's and the tools' count)."""
    out = {FROM_EXCHANGE: 0, FROM_LABEL: 0}
    for s in srcs:
        out[s.made_from] = out.get(s.made_from, 0) + 1
    return out


__all__ = ["FROM_EXCHANGE", "FROM_LABEL", "GAIN", "NEAR_FLOOR", "Raised", "Source", "best",
           "confirm_raised", "drew_words", "how_long", "line", "made_from", "occasions_of",
           "raised_of", "scale", "sources", "standing", "strength_word"]
