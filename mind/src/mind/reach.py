"""BRIEF 730: THE VALUE OF WHAT IT HAS, design 3.4 with every function stated.

`docs/research/what-it-brings-up-design-2026-12-01.md` section 3.4, for the
producers landing B builds (`found`, `feed`, `followup`):

    value = BASE x interest x fresh x new x grounded x link

* `BASE`: 8.0 for each of the three (landing C makes them console settings);
* `his(subject)`: `n = sum of 0.5^(age / 14 d)` over his turns on the subject
  in 30 days that no robot line on it preceded; `his = 1 - 0.5^(n / 2)` (one
  fresh mention 0.29, two 0.50, four 0.75);
* `mine(subject)`: the charge of an interest of its own on the subject; with
  no such entry, a taste's `stance x n / (n + 1)` (`spent.opinion_taste`),
  never below 0;
* `interest = 0.25 + 0.75 x X`; `X = max(his, 0.75)` for a follow-up (a plan
  he told it is his by nature), `max(his, mine)` for the others;
* `fresh = 0.6 + 0.4 x 0.5^(age / h)`, `h` by origin (`FRESH_H_S`);
* `new = 1 - 0.5 x s`, `s` the largest share of the note's content words found
  in one robot line he heard in 14 days;
* `grounded`: 1.0 told or found, 0.75 seen and confirmed, 0.5 thought only or
  the camera unconfirmed;
* `link`: 1.5 when the words matcher joins the item to one of his last three
  turns in an open conversation, else 1.0.

NOTHING IS A VETO: every term is a weight with a floor above zero, and the
gate is the one decider. "On the subject" is 716's one matcher
(`subject.turn_on`, `subject.match`) with the store's lexicon.

THE READ (`context`) is one per collect, off the voice path (the agenda's
collect runs on a worker thread every ten minutes), and is kept until a newer
turn lands, so three producers in one collect share it. Pure functions below
it take the `Context`, so a test or the bench drives them on fixtures.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import math
import threading
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import subject as subj
from .common import HIS_SOURCES, StoreLike, epoch, is_his_words, read_state

log = logging.getLogger("mind.reach")

DAY_S = 86400.0
HOUR_S = 3600.0

#: Design 3.4's BASE, 8.0 each (a console setting each at landing C).
BASE: dict[str, float] = {"found": 8.0, "feed": 8.0, "followup": 8.0}
#: `fresh`'s half-life by origin (design 3.4). `found` is 7 d for a question
#: resolved by search and 2 h for a lookup made right after a talk (design
#: 3.3: "a `fresh` half-life of 2 h, so it is told at the next lapse").
FRESH_H_S: dict[str, float] = {"feed": 12 * HOUR_S, "followup": 24 * HOUR_S,
                               "found": 7 * DAY_S, "found_after_talk": 2 * HOUR_S}
FRESH_FLOOR = 0.6
#: `his`: the look-back and the half-life of one mention.
HIS_WINDOW_S = 30 * DAY_S
HIS_HL_S = 14 * DAY_S
#: A follow-up's `X` floor: a plan he told it is his by nature.
FOLLOWUP_X = 0.75
#: `new`: the robot lines he heard that count, and the weight of the overlap.
HEARD_WINDOW_S = 14 * DAY_S
NEW_WEIGHT = 0.5
#: `link`: his last three turns, inside an open conversation (the newest of
#: his turns no older than `OPEN_S`), and the weight.
LINK = 1.5
LINK_TURNS = 3
OPEN_S = 300.0
#: `grounded` by the item's best standing.
GROUNDED: dict[str, float] = {"told": 1.0, "found": 1.0, "seen_confirmed": 0.75,
                              "thought": 0.5, "seen": 0.5}
#: The interests' and the tastes' rows.
INTERESTS_STATE = "mind.interests"
OPINIONS_STATE = "mind.opinions"


@dataclass(frozen=True)
class HisTurn:
    """One turn of his: id, when, its words, and the words of the robot line
    it answered (empty when it answered none)."""

    id: int
    at: float
    words: frozenset[str]
    before: frozenset[str] = frozenset()
    text: str = ""


@dataclass
class Context:
    """What one collect's producers price against. Built by `context`."""

    now: float
    his: list[HisTurn] = field(default_factory=list)
    #: The robot lines he heard (`speech_outcome` spoken), `(at, words)`.
    heard: list[tuple[float, frozenset[str]]] = field(default_factory=list)
    #: `(names, charge)` of each active interest.
    interests: list[tuple[tuple[str, ...], float]] = field(default_factory=list)
    #: `(target, taste)` of each active taste with a positive taste.
    tastes: list[tuple[str, float]] = field(default_factory=list)
    lexicon: Any = None


# ------------------------------------------------------------------ the terms


def interest(x: float) -> float:
    return 0.25 + 0.75 * max(0.0, min(1.0, float(x)))


def fresh(age_s: float, half_life_s: float) -> float:
    age = max(0.0, float(age_s))
    return FRESH_FLOOR + (1.0 - FRESH_FLOOR) * 0.5 ** (age / max(1.0, float(half_life_s)))


def his_of(ctx: Context, *texts: str, strict: bool = False, on: Any = None) -> float:
    """Design 3.4's `his`: his un-preceded turns on the subject, aged. Pure.

    `strict`: a turn is on the subject by `subject.match_words` (shared words,
    a distinctive word, an alias, initials) and NOT by the turn mode's "every
    word of the shorter is in the longer", which lets a one-word turn of his
    ("Power?") join every headline holding the word. `on` is any other test
    of `(his words, the subject's words, lexicon)`."""
    about = subj.union(*(subj.words(t) for t in texts if t))
    if not about:
        return 0.0
    on = on or (subj.match_words if strict else subj.turn_on_words)
    n = 0.0
    for t in ctx.his:
        age = ctx.now - t.at
        if age < 0 or age > HIS_WINDOW_S:
            continue
        if not on(t.words, about, ctx.lexicon):
            continue
        #: A turn that answered a robot line on the subject is not him
        #: raising it (`subject.lines_of`'s `his_before`, the other way round).
        if t.before and subj.match_words(t.before, about, ctx.lexicon):
            continue
        n += 0.5 ** (age / HIS_HL_S)
    return 1.0 - 0.5 ** (n / 2.0)


def his_turns_on(ctx: Context, *texts: str, limit: int = 3,
                 strict: bool = False, on: Any = None) -> list[HisTurn]:
    """His newest un-preceded turns on the subject, newest first. Pure."""
    about = subj.union(*(subj.words(t) for t in texts if t))
    on = on or (subj.match_words if strict else subj.turn_on_words)
    out = []
    for t in sorted(ctx.his, key=lambda h: -h.at):
        if about and on(t.words, about, ctx.lexicon) and not (
                t.before and subj.match_words(t.before, about, ctx.lexicon)):
            out.append(t)
            if len(out) >= limit:
                break
    return out


def mine_of(ctx: Context, *texts: str) -> float:
    """Design 3.4's `mine`: the charge of an interest on the subject, else a
    positive taste on it, else 0. Pure."""
    about = [t for t in texts if t]
    best = 0.0
    for names, charge in ctx.interests:
        if any(subj.match(t, n, ctx.lexicon) for t in about for n in names if n):
            best = max(best, float(charge))
    if best > 0.0:
        return min(1.0, best)
    for target, taste in ctx.tastes:
        if any(subj.match(t, target, ctx.lexicon) for t in about):
            best = max(best, float(taste))
    return max(0.0, min(1.0, best))


def new_of(ctx: Context, text: str, knows: Iterable[str] = (),
           subject: Iterable[str] = ()) -> float:
    """Design 3.4's `new`: `1 - 0.5 x s`. Pure.

    BRIEF 773: the share against `knows` is of the text's words LESS the
    words that name its subject (`subject`: `telling.subject_words`), since
    every line the look found on the subject holds its name; with nothing
    left that share is 0. The share against `ctx.heard` is of all of them."""
    mine = subj.words(text)
    if not mine:
        return 1.0
    share = 0.0
    for at, said in ctx.heard:
        if ctx.now - at > HEARD_WINDOW_S:
            continue
        share = max(share, len(mine & said) / len(mine))
    rest = frozenset(mine) - frozenset(subject)
    if rest:
        for line in knows:
            share = max(share, len(rest & subj.words(line)) / len(rest))
    return 1.0 - NEW_WEIGHT * share


def link_of(ctx: Context, *texts: str) -> float:
    """Design 3.4's `link`: 1.5 when one of his last three turns, in an open
    conversation, is on the item's subject. Pure."""
    about = subj.union(*(subj.words(t) for t in texts if t))
    last = sorted(ctx.his, key=lambda h: -h.at)[:LINK_TURNS]
    if not about or not last or ctx.now - last[0].at > OPEN_S:
        return 1.0
    return LINK if any(subj.turn_on_words(t.words, about, ctx.lexicon) for t in last) else 1.0


def value(origin: str, *, x: float, age_s: float, ctx: Context, note: str,
          grounded: str = "found", fresh_key: str = "", link_texts: Sequence[str] = (),
          knows: Iterable[str] = ()) -> tuple[float, dict[str, float]]:
    """The product, and its terms by name (for the item's `why` and the
    bench). Pure."""
    terms = {
        "base": BASE.get(origin, 8.0),
        "interest": interest(x),
        "fresh": fresh(age_s, FRESH_H_S.get(fresh_key or origin, DAY_S)),
        "new": new_of(ctx, note, knows),
        "grounded": GROUNDED.get(grounded, 0.5),
        "link": link_of(ctx, *(link_texts or (note,))),
    }
    v = math.prod(terms.values())
    return round(v, 4), {k: round(t, 4) for k, t in terms.items()}


def terms_words(terms: Mapping[str, float]) -> str:
    """`8 x 0.81 x 0.97 x 1 x 1 x 1` as the item's why says it."""
    return " x ".join(f"{k} {v:g}" for k, v in terms.items())


# -------------------------------------------------------------------- the read

_CACHE: dict[int, tuple[tuple[Any, ...], Context]] = {}

#: BRIEF 816: the window's read, every turn of it by the session's index
#: (`turns_session_id`, `(session_id, id)`: a seek, already in id order), with
#: no row limit. 814's 6,000-row cap (`TURN_SCAN`) was 5,486 rows short of
#: biting on 12-05 and rising 124 to 201 a day; a cap is not the window.
WINDOW_SQL_HEAD = (
    "SELECT id, ts, role, source, text, speech_outcome, superseded_by FROM turns "
    "WHERE session_id = ? AND ts >= ? AND ts <= ? AND ")
#: BRIEF 823: the window's columns, in the order `WINDOW_SQL_HEAD` names them.
WINDOW_COLUMNS = ("id", "ts", "role", "source", "text", "speech_outcome", "superseded_by")
#: BRIEF 823: THE WINDOW COMES BACK AS ONE ROW. `sqlite3` lets go of the GIL
#: for every row it steps and must take it back before the next; the brain's
#: collect shares the GIL with some fifteen busy threads, so a 5,486-row read
#: paid a wait for the GIL per row (live 12-05 the `followups` stage took
#: 2.75 s for what costs 0.13 to 0.27 s of CPU read-only off the brain). The
#: same rows, as one JSON array in one row, are one step; the order is put
#: back by id in Python, so it does not rest on the aggregate's.
WINDOW_ONE_ROW = (
    "SELECT json_group_array(json_array(" + ", ".join(WINDOW_COLUMNS) + ")) FROM ({})")


class KeepTally:
    """BRIEF 823: what the window reads inside one `keep_tally()` block made
    of the keep: `hit` turns whose words were held, `made` turns whose words
    were made, `none` reads with no keep held for the store, `cached`
    contexts served from `_CACHE` with no read. The agenda's collect puts
    them on each faculty's line of the job row."""

    def __init__(self) -> None:
        self.hit = 0
        self.made = 0
        self.none = 0
        self.cached = 0

    def touched(self) -> bool:
        return bool(self.hit or self.made or self.none or self.cached)

    def fields(self) -> dict[str, int]:
        """The line's fields: `keep_hit` and `keep_made` always, `keep_none`
        and `context_cached` when not zero."""
        out = {"keep_hit": self.hit, "keep_made": self.made}
        if self.none:
            out["keep_none"] = self.none
        if self.cached:
            out["context_cached"] = self.cached
        return out


_TALLY: contextvars.ContextVar[KeepTally | None] = contextvars.ContextVar(
    "mind_reach_keep_tally", default=None)


@contextlib.contextmanager
def keep_tally() -> Iterator[KeepTally]:
    """Count the keep's hits and makes inside the block (`KeepTally`); a
    context variable, so a block on a worker thread counts its own."""
    tally = KeepTally()
    token = _TALLY.set(tally)
    try:
        yield tally
    finally:
        _TALLY.reset(token)


def _tally() -> KeepTally | None:
    return _TALLY.get()


class TurnWords:
    """BRIEF 816: the words of each turn of the window, kept by turn id.

    The read's cost was never the SQL (a seek, about 12 ms on 5,500 rows) but
    Python making words (`subject.words`) from every row each time the
    context's key moved: 0.3 to 2 s a collect. A turn's `ts` and `text` are
    never changed once written (the store's two UPDATEs on `turns` set
    `speech_outcome` and `superseded_by` only), so its words are made once:

    * BUILT once by the brain's warm memory keeper at boot, on a worker
      thread (`brain.context.warm_memory.WarmMemory.build_turn_words`);
    * EXTENDED by each collect's window read: a row it does not hold (the
      turns after `max_id`) has its words made and kept; a held row is
      taken only when its `ts` and `text` are the ones it was made from;
    * DROPPED past the window's edge: what one read holds is exactly that
      read's rows, so a turn the window no longer reaches is let go.

    The read itself is made every time, whole: `speech_outcome` and
    `superseded_by` change after a row is written, and the keep holds words
    only, so the context equals the whole read's, turn for turn.

    Handed to reach by `hold_words` (keyed by its store), so the mind imports
    nothing of the brain; a store with no keep held reads as before. Used on a
    worker thread only (the agenda's collect, the keeper's build): never on
    the event loop."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._lock = threading.Lock()
        #: id -> (ts, text, at, words).
        self._held: dict[int, tuple[Any, Any, float | None, frozenset[str]]] = {}
        self.max_id = 0
        self.built = False
        self.build_ms: int | None = None
        self.counters: dict[str, int] = {"reads": 0, "made": 0, "kept": 0, "dropped": 0}

    def holds(self, turn_id: int) -> bool:
        with self._lock:
            return int(turn_id) in self._held

    def __len__(self) -> int:
        with self._lock:
            return len(self._held)

    def resolve(self, rows: Sequence[Mapping[str, Any]]
                ) -> list[tuple[float | None, frozenset[str]]]:
        """`(at, words)` of each row of one window read, in order; the held
        set becomes exactly these rows. A worker thread only."""
        out: list[tuple[float | None, frozenset[str]]] = []
        held: dict[int, tuple[Any, Any, float | None, frozenset[str]]] = {}
        made = 0
        with self._lock:
            old = self._held
            for r in rows:
                rid, ts, text = int(r["id"]), r.get("ts"), r.get("text")
                got = old.get(rid)
                if got is None or got[0] != ts or got[1] != text:
                    got = (ts, text, epoch(ts), subj.words(text))
                    made += 1
                held[rid] = got
                out.append((got[2], got[3]))
            kept = len(held) - made
            tally = _tally()
            if tally is not None:
                tally.hit += kept
                tally.made += made
            self.counters["reads"] += 1
            self.counters["made"] += made
            self.counters["kept"] += kept
            self.counters["dropped"] += len(old) - sum(1 for k in held if k in old)
            self._held = held
            self.max_id = max(held) if held else 0
        return out

    def build(self, *, now: float | None = None, session: str | None = None) -> int:
        """The boot build (a worker thread): held for its store first, so a
        collect meanwhile shares this work, then the window read once. The
        number of turns held. Never raises."""
        from .interests import live_session

        hold_words(self)
        began = time.monotonic()
        try:
            _his_and_heard(self.store, now=time.time() if now is None else float(now),
                           session=session or live_session(), keep=self)
        except Exception:  # noqa: BLE001 - the first collect builds it then
            log.warning("reach: the turns' words were not built", exc_info=True)
            return 0
        self.built = True
        self.build_ms = int((time.monotonic() - began) * 1000)
        return len(self)

    def health(self) -> dict[str, Any]:
        return {"built": self.built, "build_ms": self.build_ms, "held": len(self),
                "max_id": self.max_id, **self.counters}


#: BRIEF 816: the keep held for each store (`id(store)`; its `store` checked).
_KEEPS: dict[int, TurnWords] = {}


def hold_words(keep: TurnWords) -> None:
    """Hand `keep` to `context` for its store (the brain's warm memory)."""
    _KEEPS[id(keep.store)] = keep


def keep_of(store: Any) -> TurnWords | None:
    keep = _KEEPS.get(id(store))
    return keep if keep is not None and keep.store is store else None


def _his_and_heard(store: StoreLike, *, now: float, session: str,
                   keep: TurnWords | None = None
                   ) -> tuple[list[HisTurn], list[tuple[float, frozenset[str]]]]:
    since = now - max(HIS_WINDOW_S, HEARD_WINDOW_S)
    from .common import iso

    marks = ",".join("?" for _ in HIS_SOURCES)
    sql = (WINDOW_SQL_HEAD
           + f"(role = 'assistant' OR (role = 'user' AND source IN ({marks}))) ORDER BY id")
    got = store.read_sql(  # type: ignore[attr-defined]
        WINDOW_ONE_ROW.format(sql), (session, iso(since), iso(now), *HIS_SOURCES))
    raw = got[0][0] if got else None
    rows = [dict(zip(WINDOW_COLUMNS, r, strict=True)) for r in json.loads(raw or "[]")]
    rows.sort(key=lambda r: int(r["id"]))
    return _his_and_heard_rows(rows, keep=keep)


def _his_and_heard_rows(rows: list[dict[str, Any]], *, keep: TurnWords | None
                        ) -> tuple[list[HisTurn], list[tuple[float, frozenset[str]]]]:
    """`_his_and_heard` over the window's rows (dicts of `WINDOW_COLUMNS`,
    in id order). Pure but for the keep."""
    if keep is not None:
        made = keep.resolve(rows)
    else:
        made = [(epoch(r.get("ts")), subj.words(r.get("text"))) for r in rows]
        tally = _tally()
        if tally is not None:
            tally.made += len(rows)
            tally.none += 1
    his: list[HisTurn] = []
    heard: list[tuple[float, frozenset[str]]] = []
    before: frozenset[str] = frozenset()
    for r, (at, said) in zip(rows, made, strict=True):
        if at is None:
            continue
        if r.get("role") == "assistant":
            if said:
                before = said
                if str(r.get("speech_outcome") or "") == "spoken":
                    heard.append((at, said))
            continue
        if not is_his_words(r):
            continue
        his.append(HisTurn(id=int(r["id"]), at=at, words=said, before=before,
                           text=str(r.get("text") or "")))
        before = frozenset()
    return his, heard


def _interests(store: StoreLike) -> list[tuple[tuple[str, ...], float]]:
    row = read_state(store, INTERESTS_STATE) or {}
    out = []
    for e in row.get("interests") or ():
        if not isinstance(e, Mapping) or str(e.get("status") or "active") != "active":
            continue
        names = tuple(str(n) for n in [e.get("topic"), *(e.get("names") or ())]
                      if isinstance(n, str) and n.strip())
        charge = e.get("charge")
        if names and isinstance(charge, (int, float)) and charge > 0:
            out.append((names, float(charge)))
    return out


def _tastes(store: StoreLike) -> list[tuple[str, float]]:
    from .spent import opinion_taste

    row = read_state(store, OPINIONS_STATE) or {}
    out = []
    for target, o in (row.get("opinions") or {}).items():
        if not isinstance(o, Mapping) or str(o.get("status") or "active") != "active":
            continue
        taste = opinion_taste(o)
        if taste > 0:
            out.append((str(o.get("target") or target), taste))
    return out


def context(store: StoreLike, *, now: float, session: str | None = None) -> Context:
    """One collect's `Context`, kept until a newer turn or interests row. A
    failed read is an empty context (every term at its neutral value). Never
    raises."""
    from .interests import live_session

    sid = session or live_session()
    try:
        newest = subj.max_turn_id(store)
        row = store.get("state", INTERESTS_STATE) or {}
        key = (sid, newest, str(row.get("updated_at") or row.get("ts") or ""),
               int(now // HOUR_S))
        held = _CACHE.get(id(store))
        if held is not None and held[0] == key:
            ctx = held[1]
            ctx.now = now
            tally = _tally()
            if tally is not None:
                tally.cached += 1
            return ctx
        his, heard = _his_and_heard(store, now=now, session=sid, keep=keep_of(store))
        ctx = Context(now=now, his=his, heard=heard, interests=_interests(store),
                      tastes=_tastes(store), lexicon=subj.lexicon(store))
        _CACHE.clear()
        _CACHE[id(store)] = (key, ctx)
        return ctx
    except Exception:  # noqa: BLE001 - a reading never costs the agenda
        log.warning("reach: the context could not be read", exc_info=True)
        return Context(now=now)


# ------------------------------------------------------------- told once

#: The producers whose item is told once: origin -> module. The act site
#: (`brain.social.perform`) marks a spoken one told through `told` below and
#: drops its item.
TOLD_ONCE: dict[str, str] = {"found": "mind.found", "followup": "mind.followups",
                             "feed": "mind.feed", "interest": "mind.interests",
                             #: BRIEF 859: his ask, brought back once and closed.
                             "asked": "mind.asked",
                             #: BRIEF 867: a view of its own, told once per state.
                             "position": "mind.position"}
#: The row each producer's note is read from, by its items' `store_key`
#: prefix: the gate holds that read ahead of its tick
#: (`brain.social.moment.Gate._hold_offer_notes`), so pricing one of these
#: items reads nothing on the loop.
NOTE_ROWS: dict[str, str] = {"found.": "mind.found", "followup.": "mind.followups",
                             "feed.": "mind.feed",
                             #: BRIEF 752: an interest's note, or a taste's.
                             "interest.": "mind.interests",
                             "interest.taste.": "mind.opinions",
                             #: BRIEF 859: his ask's note (`asked.note`).
                             "asked.": "mind.asked",
                             #: BRIEF 867: a telling's note (`position.note`).
                             "position.": "mind.position.tell"}


def told(store: StoreLike, origin: str, key: str, *, now: float) -> bool:
    """Mark the producer's entry behind `key` told. Never raises."""
    module = TOLD_ONCE.get(str(origin or ""))
    if not module or not key:
        return False
    try:
        import importlib

        return bool(importlib.import_module(module).told(store, key, now=now))
    except Exception:  # noqa: BLE001 - a missing mark never costs the act
        log.warning("reach: %s could not be marked told", key, exc_info=True)
        return False


__all__ = ["BASE", "Context", "FRESH_H_S", "GROUNDED", "HisTurn", "KeepTally", "LINK",
           "TOLD_ONCE", "TurnWords", "context", "fresh", "his_of", "his_turns_on",
           "hold_words", "interest", "keep_of", "keep_tally", "link_of", "mine_of", "new_of",
           "terms_words", "told", "value"]
