"""Topics: a thing is worked on before it is brought up. BRIEF 369.

`personality.md` 3.4 (the agenda and its writers), 4.1 (mulling) and 4.3 (the
reflective faculties), on Ryan's word (decision 142): "these topics should flow
through the curiosity or other systems, where the robot can refine and reflect
on a topic ... Or at least the robot is not pushed towards the refined topics?"

ONE TOPIC, ONE ROW. A topic IS a curiosity row (`curiosity.<...>`): this module
adds no table and no second key grammar. It adds four fields to the row:

* `work`        -- the pieces of work on it, `{kind, pass, ts, chars, text}`;
* `rederived`   -- how many reflective passes re-derived what it already held;
* `joined`      -- how many arms from other writers matched it instead of
                   arming a row of their own;
* `merged_into` -- on a duplicate row, the key of the topic that absorbed it
                   (the row is never deleted), and `merged` on the absorber.

THE THREE STATES, and the fourth thing:

* WORK       -- a piece adds something the topic's text did not already hold
                (a DETAIL from a mull, a research result, a later reflective
                pass with new content);
* REDERIVED  -- the same content again: counted, and NOT work;
* JOINED     -- a new arm (loom, reverie, the inner life's IDEA) that matches a
                live topic attaches to it and arms no row of its own; the join
                is then classified as work or rederived by the same test;
* MERGED     -- an existing duplicate topic gets a pointer on first touch.

NOTHING IS RAISED RAW. A topic reaches the agenda only once it has been worked
`BRAIN_TOPIC_RAISE_MIN_WORK` times (default 2) on DISTINCT passes, as ONE item
of origin `topic` valued 3.0 + 1.0 per piece of work, capped at 7.0. Intention,
goal, relief's bid and deliberation keep their own routes and values.

THE SIMILARITY IS STDLIB AND TOKEN-SET: content words (stop words out,
possessives folded), and the score is containment |A & B| / min(|A|, |B|) --
`curiosity.containment`'s rule and for its reason -- with at least
`MIN_SHARED` words in common, so one shared word ("music", "ryan") is never a
join. No model call.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import agenda, cooling, residents
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    cas_row,
    epoch,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.topics")

WRITER = "mind.topics"
#: The agenda's own ledger source (`agenda.LEDGER_SOURCE`, `social`): a topic's
#: rows are about wants and a census of one want's life reads one series.
LEDGER_SOURCE = agenda.LEDGER_SOURCE
#: The render row `/health.mind.topics` reads, so `/health` never scans the
#: curiosity table per request (`loop._drives_health`'s rule).
STATE = "mind.topics"
EVENT = "topic.work"
EVENT_MERGED = "topic.merged"

ORIGIN = "topic"

SIMILARITY_ENV = "BRAIN_TOPIC_SIMILARITY"
DEFAULT_SIMILARITY = 0.6
RAISE_MIN_WORK_ENV = "BRAIN_TOPIC_RAISE_MIN_WORK"
DEFAULT_RAISE_MIN_WORK = 2
WORK_LIFT_ENV = "BRAIN_TOPIC_WORK_LIFT"
DEFAULT_WORK_LIFT = 0.05

#: The item's value: 3.0 plus 1.0 per piece of work, capped at 7.0. At the
#: default bar (two pieces) that is 5.0, which is `agenda.VALUE_BY_ORIGIN
#: ["topic"]` -- so a topic AT the bar takes the table's price and one worked
#: past it names its own (`agenda.self_priced`).
VALUE_BASE = 3.0
VALUE_PER_WORK = 1.0
VALUE_CAP = 7.0

#: At least this many content words in common, or the score is 0.
MIN_SHARED = 2

WORK_FIELD = "work"
REDERIVED_FIELD = "rederived"
JOINED_FIELD = "joined"
MERGED_INTO_FIELD = "merged_into"
MERGED_FIELD = "merged"
#: **BRIEF 697 A (1): AN IDEA'S ROUTING TEXT IS ITS ITEM'S MOMENT AND WHY.**
#: The inner life's `IDEA <subject> | <moment>` once minted its topic's
#: question from the WHOLE line (664: 28 of 31 IDEA names carried the
#: ` | <moment>` and "next time ..." text). The question is the subject now
#: (`inner_life.idea_parts`); the moment it named and the rest of the line
#: are stamped on the record it MADE (`stamp_idea`) and the topic's item
#: carries them (`agenda_items`). A record without them is as before.
IDEA_MOMENT_FIELD = "idea_moment"
IDEA_WHY_FIELD = "idea_why"
IDEA_WHY_CHARS = 300
#: The work ring's bound: the row is read back into prompts.
WORK_KEPT = 12
WORK_TEXT_CHARS = 300

STATE_WORK = "work"
STATE_REDERIVED = "rederived"
STATE_JOINED = "joined"
STATE_SAME_PASS = "same_pass"

#: What a piece of work can be (brief 369 (3)).
KIND_DETAIL = "detail"
KIND_REFLECTION = "reflection"

TOP_SHOWN = 5

_WORD = re.compile(r"[a-z0-9']+")


def _stop() -> frozenset[str]:
    from .curiosity import _STOPWORDS

    return frozenset(_STOPWORDS) | frozenset(cooling.STOP)


# ------------------------------------------------------------------ the knobs


def _env_float(name: str, default: float, env: Mapping[str, str] | None,
               *, low: float, high: float) -> float:
    source = os.environ if env is None else env
    raw = str(source.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if low <= value <= high else default


def similarity_bar(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_TOPIC_SIMILARITY`, default 0.6, in (0, 1]."""
    value = _env_float(SIMILARITY_ENV, DEFAULT_SIMILARITY, env, low=0.0, high=1.0)
    return value if value > 0.0 else DEFAULT_SIMILARITY


def raise_min_work(env: Mapping[str, str] | None = None) -> int:
    """`BRAIN_TOPIC_RAISE_MIN_WORK`, default 2, at least 1."""
    return int(_env_float(RAISE_MIN_WORK_ENV, float(DEFAULT_RAISE_MIN_WORK), env,
                          low=1.0, high=100.0))


def work_lift(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_TOPIC_WORK_LIFT`, default 0.05, in [0, 0.5]."""
    return _env_float(WORK_LIFT_ENV, DEFAULT_WORK_LIFT, env, low=0.0, high=0.5)


# ------------------------------------------------------------ the similarity


def words(text: Any) -> set[str]:
    """Content words: lowercased, possessives folded, stop words out, > 2 chars."""
    stop = _stop()
    out: set[str] = set()
    for raw in _WORD.findall(str(text or "").lower()):
        word = (raw[:-2] if raw.endswith("'s") else raw).replace("'", "")
        if len(word) > 2 and word not in stop:
            out.add(word)
    return out


def score(a: Any, b: Any) -> float:
    """Token-set containment of two texts, 0 under `MIN_SHARED` common words."""
    mine = a if isinstance(a, set) else words(a)
    theirs = b if isinstance(b, set) else words(b)
    shared = mine & theirs
    if len(shared) < MIN_SHARED:
        return 0.0
    return len(shared) / min(len(mine), len(theirs))


def held(row: Mapping[str, Any]) -> set[str]:
    """Everything the topic already holds: its question, details and work."""
    out = words(row.get("question") or row.get("text") or "")
    for detail in row.get("details") or ():
        if isinstance(detail, Mapping):
            out |= words(detail.get("text"))
    for piece in row.get(WORK_FIELD) or ():
        if isinstance(piece, Mapping):
            out |= words(piece.get("text"))
    return out


def adds_something(row: Mapping[str, Any], text: str, *,
                   bar: float | None = None) -> bool:
    """Does `text` add what the topic did not already hold? The re-derivation test.

    The SAME similarity bar, directed at the new text: the share of its content
    words the topic already holds. At or above the bar it is a re-derivation.
    """
    bar = similarity_bar() if bar is None else bar
    new = words(text)
    if not new:
        return False
    return len(new & held(row)) / len(new) < bar


# ------------------------------------------------------------ the population


def _question(row: Mapping[str, Any]) -> str:
    return str(row.get("question") or row.get("text") or "").strip()


#: BRIEF 764 (2): A QUESTION HE HAS ANSWERED IS NOT RAISED AGAIN, by any
#: writer. Live 12-03 01:13:51Z: a topic (`curiosity.loom-1a2369bed94`,
#: armed 12-02 11:55Z) offered "Did you say 'slight spire' or 'Slay the
#: Spire'?" after he had answered "Was 'Slight Ispire' a typo for Slay the
#: Spire, or a different game?" at 03:58Z (resolved via asked). A row whose
#: question shares at least `TWIN_MIN_SHARED` content words with a question he
#: answered, `TWIN_SHARE` of the shorter's, is that question again.
ANSWERED_VIA: tuple[str, ...] = ("asked",)
TWIN_MIN_SHARED = 2
TWIN_SHARE = 0.75


def answered_twin(store: StoreLike, row: Mapping[str, Any], *,
                  answered: Sequence[tuple[str, dict[str, Any]]] | None = None,
                  index: TwinIndex | None = None) -> str:
    """BRIEF 764 (2): the key of a question he answered that this row asks
    again (the words matcher's content words, `TWIN_SHARE` of the shorter),
    or "". Reads the resolved rows unless handed them (`answered`) or their
    index (`index`, BRIEF 810: `twin_index`). Never raises."""
    if index is None:
        memo: dict[str, frozenset[str]] = {}
        if len(_words_of(_question(row), memo)) < TWIN_MIN_SHARED:
            return ""
        try:
            pool = answered if answered is not None else residents.read_resolved_curiosities(store)
        except Exception:  # noqa: BLE001 - an unread pool holds nothing back
            return ""
        index = TwinIndex(pool, memo=memo)
    return index.twin(row)


#: **BRIEF 810: THE TWIN TEST IS A LOOKUP, NOT A PAIRWISE SCAN.** On live
#: (12-05) pursuit's 352 asked rows were each compared with the 838 answered
#: by computing BOTH questions' words (`subject.words`, its `_initials_of`)
#: for every pair: 248,094 calls a collect, 15 s of the agenda's 25 to 29.
#: Now each question's words are computed ONCE per collect (asked and
#: answered alike, `WORDS_CACHE` in the collect's cache), and the answered
#: pool is indexed by word (`TwinIndex`): a row's candidates are the answered
#: rows sharing at least `TWIN_MIN_SHARED` of its words, and on those only
#: the comparison is the one it always was, in the pool's order. A row
#: sharing fewer could never pass it, so the answer is the pairwise one, row
#: for row (the 810 test holds the old function beside it).
TWIN_INDEX_CACHE = "topics.twin_index"
WORDS_CACHE = "topics.question_words"


def _words_of(text: str, memo: dict[str, frozenset[str]]) -> frozenset[str]:
    """`subject.words(text)`, once per text in `memo`."""
    found = memo.get(text)
    if found is None:
        from . import subject as subj

        found = memo[text] = subj.words(text)
    return found


class TwinIndex:
    """BRIEF 810: the answered pool (`ANSWERED_VIA` resolved rows, in its
    order) with each question's words, indexed by word."""

    def __init__(self, pool: Iterable[tuple[str, Mapping[str, Any]]], *,
                 memo: dict[str, frozenset[str]] | None = None) -> None:
        self.memo: dict[str, frozenset[str]] = memo if memo is not None else {}
        self.keys: list[str] = []
        self.words: list[frozenset[str]] = []
        self.by_word: dict[str, list[int]] = {}
        for key, other in pool:
            if str(other.get("status") or "") != "resolved" \
                    or str(other.get("resolve_via") or "") not in ANSWERED_VIA:
                continue
            theirs = _words_of(_question(other), self.memo)
            at = len(self.keys)
            self.keys.append(str(key))
            self.words.append(theirs)
            for word in theirs:
                self.by_word.setdefault(word, []).append(at)

    def _candidates(self, mine: Iterable[str]) -> list[int]:
        """The answered rows, in pool order, sharing `TWIN_MIN_SHARED` or more
        of `mine`; every row when that floor is under one word."""
        if TWIN_MIN_SHARED < 1:
            return list(range(len(self.keys)))
        counts: dict[int, int] = {}
        for word in mine:
            for at in self.by_word.get(word, ()):
                counts[at] = counts.get(at, 0) + 1
        return sorted(at for at, n in counts.items() if n >= TWIN_MIN_SHARED)

    def twin(self, row: Mapping[str, Any]) -> str:
        """`answered_twin` for `row` against this pool."""
        mine = _words_of(_question(row), self.memo)
        if len(mine) < TWIN_MIN_SHARED:
            return ""
        for at in self._candidates(mine):
            theirs = self.words[at]
            shared = mine & theirs
            if len(shared) >= TWIN_MIN_SHARED and \
                    len(shared) >= TWIN_SHARE * min(len(mine), len(theirs)):
                return self.keys[at]
        return ""


def twin_index(store: StoreLike, *, cache: dict[str, Any] | None = None) -> TwinIndex:
    """BRIEF 810: the answered pool's `TwinIndex`; in a collect (its `cache`,
    `agenda.collect_cache`) built once from the collect's one read of the
    pool (`curiosity.resolved_rows`) and held, with every question's words."""
    from .curiosity import resolved_rows

    if cache is None:
        return TwinIndex(resolved_rows(store))
    held = cache.get(TWIN_INDEX_CACHE)
    if held is None:
        held = cache[TWIN_INDEX_CACHE] = TwinIndex(
            resolved_rows(store, cache=cache), memo=cache.setdefault(WORDS_CACHE, {}))
    return held


def is_topic(key: str, row: Mapping[str, Any], now: float) -> bool:
    """A LIVE topic: an open curiosity, unexpired, not merged, not a glance.

    A glance (`curiosity.view.*`) is excluded: "I haven't seen a pen in this
    room before." is a noticing, not a topic, and every glance shares its template
    words with every other one.
    """
    from .curiosity import is_open

    if not is_open(row) or row.get(MERGED_INTO_FIELD):
        return False
    if residents.is_glance(key, row):
        return False
    expires = epoch(row.get("expires_at"))
    if expires is not None and now >= expires:
        return False
    return bool(_question(row))


def live(store: StoreLike, now: float) -> list[tuple[str, dict[str, Any]]]:
    """Every live topic, highest effective salience first."""
    from .curiosity import effective_salience, open_rows

    #: BRIEF 808: in a collect, the collect's one read (`agenda.collect_cache`).
    out = [(k, r) for k, r in open_rows(store, cache=agenda.collect_cache())
           if is_topic(k, r, now)]
    out.sort(key=lambda kr: -effective_salience(kr[1], now))
    return out


def work_count(row: Mapping[str, Any]) -> int:
    """Pieces of work on DISTINCT passes."""
    passes = {str(p.get("pass")) for p in (row.get(WORK_FIELD) or ())
              if isinstance(p, Mapping)}
    return len(passes)


def raisable(row: Mapping[str, Any], env: Mapping[str, str] | None = None) -> bool:
    return work_count(row) >= raise_min_work(env)


def value_for(row: Mapping[str, Any]) -> float:
    return min(VALUE_CAP, VALUE_BASE + VALUE_PER_WORK * work_count(row))


def match(store: StoreLike, texts: Iterable[str], *, now: float, ref: str = "",
          population: Sequence[tuple[str, dict[str, Any]]] | None = None,
          ) -> tuple[str, float] | None:
    """The live topic these texts are about: its own ref first, else the best
    score at or above `BRAIN_TOPIC_SIMILARITY`. `None` when it is new.

    `texts` is every reading of the arm (an IDEA's subject alone, and its
    subject with the rest of its line); the best one counts.
    """
    pool = live(store, now) if population is None else list(population)
    ref = str(ref or "")
    if ref:
        target = follow(store, ref)
        for key, _row in pool:
            if key == target:
                return key, 1.0
    bar = similarity_bar()
    candidates = [w for w in (words(t) for t in texts) if w]
    best: tuple[str, float] | None = None
    for key, row in pool:
        #: BRIEF 697 B: a loom, reverie or preoccupation arm is asked by its
        #: line to him and keeps the thought it came from (`thought`); both
        #: are readings of it, as an IDEA's two are of a new arm.
        theirs = [words(t) for t in (_question(row), str(row.get("thought") or "")) if t]
        top = max((score(mine, t) for mine in candidates for t in theirs if t), default=0.0)
        if top >= bar and (best is None or top > best[1]):
            best = (key, top)
    return best


def served_on_the_loop(store: Any) -> bool:
    """BRIEF 809: is `store` the brain's read-ahead, answering this thread
    (the loop) inside its `serving()`? Duck-typed (`mind` does not import the
    brain): only a store whose `serving_on_the_loop()` says `True` is."""
    on = getattr(store, "serving_on_the_loop", None)
    try:
        return callable(on) and on() is True
    except Exception:  # noqa: BLE001 - not known is not serving
        return False


def merged_pointers(store: StoreLike) -> dict[str, str]:
    """BRIEF 809: every curiosity row's `merged_into`, by key, from ONE read
    of the rows carrying it (`residents.read_merged_curiosities`, 648's
    narrowed read). A key absent here carries no pointer."""
    return {k: str(row.get(MERGED_INTO_FIELD) or "")
            for k, row in residents.read_merged_curiosities(store)}


def record_row(store: StoreLike, key: str) -> dict[str, Any] | None:
    """BRIEF 809: a curiosity record's payload by its key (`residents._raw`),
    and inside the moment's `serving()` on the loop first from the held sets
    no live-row scan holds -- the resolved rows and the rows carrying
    `merged_into` -- so a record that left the live rows is not read by its
    key there. A row in neither is read by its key as before (the live scan,
    or 798's held `get`). Anywhere else it is that one `get`.

    BRIEF 814: AND NEVER A READ ON THE LOOP. 811's first hour said one miss
    stack, `_raw` <- `record_row` <- `record_reading` <- `_taste_of`, for a
    key in neither held set nor the live scan (a curiosity archived without a
    `merged_into`, 2,043 such rows on gx10-1 12-05, or one no row holds) and
    no 798 hold. Such a key is asked of the read-ahead's `taken_ahead`: what
    the prefetch holds for it (a held `get`, the live scan's member, the
    tick's own write) is its answer; a key it does not hold is answered as
    absent for this tick (`None`: the taste's fault reading) and its `get` is
    taken on the prefetch's worker thread for the next tick, never on the
    loop."""
    key = str(key or "")
    if served_on_the_loop(store) and key.startswith(residents.CURIOSITY_PREFIX):
        for rows in (residents.read_merged_curiosities(store),
                     residents.read_resolved_curiosities(store)):
            for k, row in rows:
                if k == key:
                    return dict(row)
        ahead = getattr(store, "taken_ahead", None)
        if callable(ahead):
            try:
                held, row = ahead("get", "state", key)
            except Exception:  # noqa: BLE001 - not answered is absent
                return None
            payload = (row or {}).get("json") if held else None
            return dict(payload) if isinstance(payload, dict) else None
    return residents._raw(store, key)


def follow(store: StoreLike, key: str, *, hops: int = 4) -> str:
    """A key, through any `merged_into` pointers, to the topic that holds it.

    BRIEF 809: INSIDE THE MOMENT'S `serving()`, ON THE LOOP, NO ROW IS READ
    BY ITS KEY. 804's boot said `residents._raw` <- `follow` <- `_taste_of`
    on the loop: a want's record, found by a key first known in the tick, was
    not taken ahead. There the pointers come from the moment's HELD set of
    every curiosity row carrying `merged_into` (`hold_tick_reads`'
    `moment.curiosities.merged_into`, 805's keeper: re-read only when the
    table changed): a row in it points where its `merged_into` says, a
    curiosity key not in it points nowhere -- what a read of its row would
    have said. A key outside `curiosity.` is read as before. Anywhere else
    (every worker-thread and plain-store caller) each hop is one `get`."""
    held = merged_pointers(store) if served_on_the_loop(store) else None
    seen = set()
    current = str(key or "")
    for _ in range(hops):
        if held is not None and current.startswith(residents.CURIOSITY_PREFIX):
            nxt = held.get(current, "")
        else:
            row = residents._raw(store, current)
            nxt = str((row or {}).get(MERGED_INTO_FIELD) or "")
        if not nxt or nxt in seen:
            break
        seen.add(current)
        current = nxt
    return current


# ----------------------------------------------------------------- the work


def note_work(store: StoreLike, key: str, text: str, *, kind: str, now: float,
              pass_id: Any = None, writer: str = "", joined: bool = False,
              ) -> str | None:
    """One piece of work on topic `key`: `work`, `rederived` or `same_pass`.

    Returns the state, or None when `key` is not a live topic. A piece that
    adds something lifts the topic's salience by `BRAIN_TOPIC_WORK_LIFT` (the
    decayed salience is committed first, so the lift is on what it is NOW),
    promotes an ephemeral row to durable -- a topic worked on is one the robot
    is keeping -- and, on the topic's first touch, merges its live duplicates.
    """
    from .curiosity import decayed_salience

    key = follow(store, key)
    row = residents._raw(store, key)
    if row is None or not is_topic(key, row, now):
        return None
    pass_id = str(round(float(now), 3) if pass_id is None else pass_id)
    first_touch = not (row.get(WORK_FIELD) or row.get(REDERIVED_FIELD)
                       or row.get(JOINED_FIELD))
    if joined:
        row[JOINED_FIELD] = int(row.get(JOINED_FIELD) or 0) + 1
    #: BRIEF 712 (1): HOW NEW, against what the row holds BEFORE this piece
    #: is on it: 369's test graded (`recent_yield.novelty`).
    from . import recent_yield

    novel = recent_yield.novelty(held(row), text)
    if not adds_something(row, text):
        state = STATE_REDERIVED
        row[REDERIVED_FIELD] = int(row.get(REDERIVED_FIELD) or 0) + 1
    else:
        passes = {str(p.get("pass")) for p in (row.get(WORK_FIELD) or ())
                  if isinstance(p, Mapping)}
        state = STATE_SAME_PASS if pass_id in passes else STATE_WORK
        ring = [p for p in (row.get(WORK_FIELD) or ()) if isinstance(p, Mapping)]
        ring.append({"kind": str(kind), "pass": pass_id, "ts": round(float(now), 3),
                     "chars": len(str(text or "")),
                     "text": truncate(str(text or "").strip(), WORK_TEXT_CHARS)})
        row[WORK_FIELD] = ring[-WORK_KEPT:]
        if state == STATE_WORK:
            row["salience"] = round(min(1.0, decayed_salience(row, now) + work_lift()), 6)
            row["last_decay_ts"] = now
            row["last_touched_ts"] = now
            if row.get("ephemeral"):
                row["ephemeral"] = False
    #: BRIEF 712 (1): THE PASS LEAVES ITS YIELD ON THE ROW: new or not (a
    #: re-derivation is a pass that found nothing new), and how new.
    recent_yield.on_row(row, pass_id=pass_id, novelty=novel,
                        new=state != STATE_REDERIVED, now=now, by=recent_yield.BY_WORK)
    residents._write(store, key, row)
    recent_yield.summarise(store, recent_yield.KIND_CURIOSITY, key, recent_yield.ring(row),
                           strength=_strength(row))
    merged = merge_duplicates(store, key, now=now) if first_touch else []
    _ledger(store, {"event": EVENT, "topic": key, "state": state, "kind": str(kind),
                    "joined": bool(joined), "work": work_count(row),
                    "writer": str(writer or ""), "merged": len(merged),
                    "chars": len(str(text or ""))})
    return state


def merge_duplicates(store: StoreLike, key: str, *, now: float) -> list[str]:
    """Point every live duplicate of `key` at it. NO ROW IS DELETED.

    A duplicate is a live topic whose question scores at or above the bar
    against this one's. Its work (none, for any row written before 369) is
    left where it is and its key now resolves here through `follow`.
    """
    row = residents._raw(store, key)
    if row is None:
        return []
    mine = words(_question(row))
    bar = similarity_bar()
    merged: list[str] = []
    for other, other_row in live(store, now):
        if other == key:
            continue
        if score(mine, words(_question(other_row))) < bar:
            continue
        #: BRIEF 579: its own copy of the one row (`read_curiosities` hands
        #: back the social read-ahead's shared snapshot).
        residents._write(store, other, {**other_row, MERGED_INTO_FIELD: key})
        merged.append(other)
    if merged:
        row = residents._raw(store, key) or row
        row[MERGED_FIELD] = sorted(set(row.get(MERGED_FIELD) or ()) | set(merged))
        residents._write(store, key, row)
        _ledger(store, {"event": EVENT_MERGED, "topic": key, "merged": merged})
    return merged


def join(store: StoreLike, texts: Sequence[str], *, now: float, writer: str,
         content: str = "", ref: str = "", pass_id: Any = None,
         ) -> dict[str, Any] | None:
    """A new arm from `writer`: JOIN the live topic it matches, or None.

    None means "no live topic matches; arm your own row as before". A join
    arms nothing; its content (`content`, else the longest text) is then work
    or a re-derivation on the topic it joined.
    """
    texts = [str(t) for t in texts if str(t or "").strip()]
    if not texts:
        return None
    found = match(store, texts, now=now, ref=ref)
    if found is None:
        return None
    key, top = found
    body = content or max(texts, key=len)
    state = note_work(store, key, body, kind=KIND_REFLECTION, now=now,
                      pass_id=pass_id, writer=writer, joined=True)
    if state is None:
        return None
    return {"state": STATE_JOINED, "topic": key, "score": round(top, 4), "work": state}


# ------------------------------------------------------------- the readers


def under_bar(store: StoreLike, now: float, *, limit: int) -> list[dict[str, str]]:
    """Live topics not yet raisable, highest salience first: what to work next.

    The same `{key, question}` shape as `curiosity.armed`, so relief's
    go-deeper choice offers these by name with no second reader.
    """
    out = []
    for key, row in live(store, now):
        if raisable(row):
            continue
        out.append({"key": key, "question": _question(row)})
        if len(out) >= limit:
            break
    return out


def next_to_work(store: StoreLike, now: float, *,
                 skip: Callable[[str, float], bool] | None = None,
                 ) -> dict[str, Any] | None:
    """THE MULL'S PICK: the highest-salience live topic under the raise bar.

    BRIEF 413 (3): `skip(key, strength)` passes a topic over (the inner life's
    "offered inside the hour and not risen"), so the pick ROTATES to the next
    live topic rather than offering one thought to every pass. `strength` is
    the row's stored `salience` -- what a reinforcement raises, never the
    decayed reading, which only falls. The pick carries it as `strength`.
    """
    for key, row in live(store, now):
        if raisable(row):
            continue
        strength = _strength(row)
        if skip is not None and skip(key, strength):
            continue
        return {"key": key, "question": _question(row), "strength": strength}
    return None


def _strength(row: Mapping[str, Any]) -> float:
    value = row.get("salience")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def with_details(row: Mapping[str, Any], *, limit: int = 2, chars: int = 160,
                 question_chars: int | None = None, own_errors: bool = True,
                 now: float | None = None, detail_first: bool = False,
                 detail_chars: int | None = None) -> str:
    """A topic as words: its question, then what has been found on it.

    BRIEF 728: `detail_first` (the raise's note, `residents.note_for_key`): a
    topic with a SOURCED detail (`telling.sourced_details`) is what it found,
    the newest first, and carries no question -- research that answers a
    question is told, not asked again (design 3.2). A topic with none reads as
    below.

    `question_chars` bounds the question so a long realization cannot push
    its own findings out of a bounded note (`residents.note_for_key`).

    BRIEF 716 (c): `own_errors=False` leaves out a finding about its own
    error (`recount.own_error`): the note quoted to him (`note_for_key`) said
    "What I invented was the day" at 12-01 01:09Z, a thought that 697 B keeps.
    BRIEF 723: given `now`, a finding about his body that only the camera saw,
    past the hour (`worth.finding_let_go`), is not quoted; it stays on the row.
    """
    from . import worth
    from .recount import own_error

    if detail_first:
        from .telling import sourced_details

        told = [truncate(" ".join(str(d.get("text") or "").split()),
                         chars if detail_chars is None else detail_chars)
                for d in reversed(sourced_details(row, now=now))][:limit]
        if told:
            return "; and before that, ".join(told)
    text = _question(row)
    if question_chars is not None:
        text = truncate(text, question_chars)
    found = [truncate(str(d.get("text") or "").strip(), chars)
             for d in (row.get("details") or ())
             if isinstance(d, Mapping) and not worth.finding_let_go(d, now=now)]
    if not found:
        found = [truncate(str(p.get("text") or "").strip(), chars)
                 for p in (row.get(WORK_FIELD) or ())
                 if isinstance(p, Mapping) and p.get("kind") == KIND_DETAIL]
    from .telling import unresolved

    #: BRIEF 733 (A): "nothing settles it" is not what it found.
    found = [f for f in found if f and (own_errors or not own_error(f))
             and not unresolved(f)][-limit:]
    if found:
        text += " -- what I've found: " + "; ".join(found)
    return text


def for_prompt(store: StoreLike, now: float, *, limit: int) -> list[dict[str, str]]:
    """`mind_say`'s list: WORKED topics first (most work, then salience), each
    with its details; then the rest by salience. `[{key, text}]`."""
    rows = live(store, now)
    worked = sorted((kr for kr in rows if work_count(kr[1]) > 0),
                    key=lambda kr: -work_count(kr[1]))
    rest = [kr for kr in rows if work_count(kr[1]) == 0]
    out = []
    for key, row in [*worked, *rest][:limit]:
        out.append({"key": key, "text": with_details(row)})
    return out


# -------------------------------------------------------------- the writer


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """THE ONE AGENDA WRITER FOR TOPICS: one Item per RAISABLE topic.

    Origin `topic`, value 3.0 + 1.0 per piece of work (cap 7.0), the topic's
    key as `store_key` (so 367's habituation spends the topic it raised), and
    the moment `attentive_episode` -- a worked thought is said to someone who
    is attending, loom's moment for loom's reason. The words come from the row
    through `residents.note_for_key`, which carries the details.

    Also writes the render row `/health.mind.topics` reads.
    """
    del tz
    items: list[agenda.Item] = []
    rows = live(store, now)
    from .recount import own_error

    answered: TwinIndex | None = None
    for key, row in rows:
        #: BRIEF 716 (c): a topic about its own error is kept as a thought,
        #: never raised (the asked route's rule, `pursuit.asked_rows`).
        if not raisable(row) or own_error(_question(row)):
            continue
        #: BRIEF 733 (A): a question it could not place for him is not raised.
        from .telling import unplaced

        if unplaced(store, row, now=now):
            continue
        #: BRIEF 827 (2): nor a topic whose line put an ask to him that he
        #: answered, until new work lands on it (`curiosity.ask_answered`).
        from .curiosity import ask_answered

        if ask_answered(row):
            continue
        #: BRIEF 764 (2): nor a question he has answered, asked again.
        if answered is None:
            #: BRIEF 808: in a collect, the collect's one read; BRIEF 810:
            #: indexed by word, each question's words once a collect.
            answered = twin_index(store, cache=agenda.collect_cache())
        if answered_twin(store, row, index=answered):
            continue
        #: BRIEF 758: one resting on overheard speech alone is raised (741 (4)
        #: reversed), worded as overheard.
        moment, why = idea_routing(row)
        items.append(agenda.Item(
            subject=key, origin=ORIGIN,
            target=row.get("person") if isinstance(row.get("person"), str) else None,
            best_moment=moment,
            value_asked=value_for(row),
            #: BRIEF 740 (1): its work, so the candidate prices it at the
            #: tick's settings (`agenda.priced`).
            work=work_count(row),
            why=why, store_key=key,
            topic_key=cooling.topic_key(_question(row)),
            #: BRIEF 368: the topic IS the family its cooling is keyed on.
            family=key,
        ))
    render(store, now, rows=rows)
    return items


def idea_routing(row: Mapping[str, Any]) -> tuple[str, str]:
    """BRIEF 697 A (1): a topic item's moment and why: the IDEA's own when it
    named them (`IDEA_MOMENT_FIELD`, `IDEA_WHY_FIELD`), else loom's moment
    and the origin, as before. Pure."""
    moment = str(row.get(IDEA_MOMENT_FIELD) or "")
    if moment not in agenda.RAISE_MOMENTS:
        moment = agenda.MOMENT_ATTENTIVE
    why = " ".join(str(row.get(IDEA_WHY_FIELD) or "").split())
    return moment, truncate(why, IDEA_WHY_CHARS) if why else ORIGIN


def stamp_idea(store: StoreLike, key: str, *, moment: str, why: str) -> bool:
    """BRIEF 697 A (1): the IDEA's moment and the rest of its line, on the
    record that IDEA MADE (noted once: `times` past one is a record another
    note made, and it is never written over). Nothing to stamp, nothing
    written. A compare-and-set; never raises."""
    moment = moment if moment in agenda.RAISE_MOMENTS else ""
    why = truncate(" ".join(str(why or "").split()), IDEA_WHY_CHARS)
    if not key.startswith("curiosity.") or not (moment or why):
        return False

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or as_float(row.get("times"), 1.0) > 1 or \
                row.get(IDEA_MOMENT_FIELD) or row.get(IDEA_WHY_FIELD):
            return None
        out = dict(row)
        if moment:
            out[IDEA_MOMENT_FIELD] = moment
        if why:
            out[IDEA_WHY_FIELD] = why
        return out

    try:
        return cas_row(store, key, change, writer=WRITER) is not None
    except Exception:  # noqa: BLE001 - a stamp never costs the mint
        log.warning("topics: the idea's routing on %s was not stamped", key,
                    exc_info=True)
        return False


def render(store: StoreLike, now: float, *,
           rows: Sequence[tuple[str, dict[str, Any]]] | None = None) -> dict[str, Any]:
    """The counts `/health.mind.topics` carries, written to `state.mind.topics`."""
    from .curiosity import effective_salience
    from .residents import read_merged_curiosities

    rows = live(store, now) if rows is None else rows
    #: BRIEF 648: the merged rows (migration 0028's index), not the ledger.
    merged = sum(1 for _k, r in read_merged_curiosities(store) if r.get(MERGED_INTO_FIELD))
    raised_map = (agenda.load(store).get("raised") or {})
    raised = sum(1 for ident in raised_map if str(ident).startswith(f"{ORIGIN}:"))
    top = sorted(rows, key=lambda kr: (-work_count(kr[1]),
                                       -effective_salience(kr[1], now)))[:TOP_SHOWN]
    out = {
        "ts": round(float(now), 3),
        "live": len(rows),
        "worked": sum(1 for _k, r in rows if work_count(r) > 0),
        "raisable": sum(1 for _k, r in rows if raisable(r)),
        "raised": raised,
        "rederived": sum(int(r.get(REDERIVED_FIELD) or 0) for _k, r in rows),
        "joined": sum(int(r.get(JOINED_FIELD) or 0) for _k, r in rows),
        "merged": merged,
        "min_work": raise_min_work(),
        "top": [{"topic": k, "work": work_count(r)} for k, r in top],
    }
    try:
        write_state(store, STATE, out, writer=WRITER)
    except Exception:  # noqa: BLE001 - the render never costs the collect
        log.warning("topics: the render row was not written", exc_info=True)
    return out


#: `/health.mind.topics`'s keys, in one place, so the reader and its test agree.
HEALTH_KEYS = ("live", "worked", "raisable", "raised", "rederived", "joined",
               "merged", "top")


def health(store: StoreLike) -> dict[str, Any]:
    """`/health.mind.topics`, from the render row: ABSENT reads as None."""
    row = read_state(store, STATE) or {}
    return {name: row.get(name) for name in HEALTH_KEYS}


def _ledger(store: StoreLike, row: Mapping[str, Any]) -> None:
    try:
        append_ledger(store, LEDGER_SOURCE, dict(row), writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the work
        log.warning("topics: a ledger row was not written", exc_info=True)


__all__ = [
    "DEFAULT_RAISE_MIN_WORK", "DEFAULT_SIMILARITY", "DEFAULT_WORK_LIFT", "HEALTH_KEYS",
    "ORIGIN", "RAISE_MIN_WORK_ENV", "SIMILARITY_ENV", "STATE", "TWIN_INDEX_CACHE",
    "VALUE_BASE", "WORDS_CACHE", "TwinIndex", "answered_twin", "twin_index",
    "VALUE_CAP", "VALUE_PER_WORK", "WORK_LIFT_ENV", "adds_something", "agenda_items",
    "follow", "for_prompt", "health", "join", "live", "match", "merge_duplicates",
    "next_to_work", "note_work", "raisable", "render", "score", "under_bar",
    "value_for", "with_details", "words", "work_count",
]
