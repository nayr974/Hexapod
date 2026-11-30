"""BRIEF 712: interest follows what is new, and tapers as it learns.

`personality.md` section 6 (wanting: curiosities, topics, goals) and 5.3
(tastes). Ryan, 2026-11-30, asked whether an appeal that follows the fall in
prediction error "would push the robot into fixating on certain things?";
told that it could on a rich topic unless yield is counted against what it
already knows, and that 708's variety figure can watch it: "Yes".

WHAT WAS LIVE: a topic or curiosity was priced by its pieces of work (3.0 plus
1.0 a piece, `topics.value_for`) and only re-derived work was zeroed; 707's
taste rose with passes, steps, reinforcements and days and never fell for
effort that found nothing. A subject circled without learning anything stayed
as valuable as one that paid.

**(1) YIELD IS RECORDED, ON THE RECORD'S OWN ROW** (`FIELD`, a ring of the last
`KEPT` passes). Each pass or research step on a record leaves one entry:
whether it produced something NEW AGAINST WHAT THE RECORD ALREADY HOLDS, and
how new. No new model call; the judgement is the pass's own outputs:

* the WORDS: the share of a piece's content words the record does not already
  hold (its question, details and work: `topics.held`), 369's re-derivation
  test made graded (`novelty`). New is 369's own line: under the 0.6 bar held.
* the MEANING: once the pass's findings are embedded for recall (566's
  `finding_vectors`, bge-small, the embedder 707 uses), a finding within
  `NEAR_BAR` cosine of one the record already holds is a re-statement, however
  its words differ (`near`; the brain side reads the vectors, `brain/
  mind_loop/yield_near.py`). Set from 14 days of 986 findings (bench/712/
  near_712.out.json): above the 95th percentile of the word-new findings'
  nearest cosine (0.867); 16 of 486 word-new findings and 37 of 50 re-derived
  ones are at or over it.
* the record's minting counts as one typical new thing before its first pass.
* a pass that WORKED the record and wrote nothing on it (the inner life's
  "working <key>", a goal's lookup that found nothing) is an entry with
  nothing new (`note_empty`).

**(2) INTEREST FOLLOWS RECENT YIELD** (`reading`). Each entry's newness counts
as `min(1, novelty / TYPICAL_NEW)` (a typical new finding reads 1), halved for
every `MEMORY_PASSES` passes on the record since it; the record's RECENT YIELD
is the best of those. Its factor is `1 - STRENGTH x (1 - FLOOR) x (1 - yield)`:
1.0 on a record that just found something typical, falling as passes find
nothing, never under `FLOOR` (above zero: a faded record is still a row and
still raisable), and ONE new finding restores it (the passes before it no
longer count). A record with no entry reads 1.0. It scales the record's value
on the agenda at the one crossing (`agenda.to_candidate`'s `yield_of`) and
its spend in 707's taste (`spent.taste_of_history`).

**(3) IT TAPERS AS IT LEARNS.** Newness is measured against what the record
holds, and what it holds grows with each finding, so each pass on a
well-worked subject has less left to find: its later findings read less new
and its yield falls by itself. The value is `min(7, 3 + work) x factor`
(bounded by 7) and the taste is `x / (1 + x)` of `spent x factor` (bounded by
1): nothing rises without bound with passes (bench/712/curve_712.out.json).

**(4) THE NEXT PASS ON THE RECORD JUST WORKED COSTS MORE**, by the existing
arithmetic: the inner life's offer bar (484 (10), `inner_life.offer_bar`,
`OFFER_W` 2.0 halving every `OFFER_HL_S` 3600 s) now counts EVERY pass on a
topic (`passes_as_offers` from this row), not only the pass it was offered to;
a goal keeps its own step pressure (484 (3), `goals.step_held`).

`STRENGTH` is the one number to turn down if 708's variety reading narrows.

COMPOSITION (712 with 711 and 698b): at the agenda's one crossing the value is
`item.value x cooling x motive gain x worth (711) x yield (712)`, one product;
698b's affect (whose taste term carries this yield on its spend) multiplies
that same value after, at the gate's price (`moment.Gate.price`). None reads
another's factor.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from .common import as_float, cas_row, read_state

log = logging.getLogger("mind.recent_yield")

WRITER = "mind.recent_yield"
#: The record's own ring of passes.
FIELD = "yields"
KEPT = 16
#: The one row every reader of a record's reading reads once (the moment's
#: tick, the inner life's pick, the console): `{records: {"<kind>:<key>": ...}}`.
STATE = "mind.recent_yield"
RECORDS_KEY = "records"
RECORDS_KEPT = 400

KIND_CURIOSITY = "curiosity"
KIND_GOAL = "goal"

#: Who left an entry.
BY_WORK = "work"
BY_EMPTY = "empty"
BY_LOOKUP = "lookup"
BY_STEP = "step"

#: bench/712/near_712.out.json: the median word-newness of the 486 findings
#: the words called new (0.75), so a typical new finding reads 1.0.
TYPICAL_NEW = 0.75
#: A new entry's weight halves every this many passes on the record after it.
MEMORY_PASSES = 2.0
#: The fade's floor: cooling's own quarter (`cooling.FLOOR`), above zero.
FLOOR = 0.25
#: THE ONE NUMBER TO TURN DOWN (0 switches the scaling off, 1 is full).
STRENGTH = 1.0
#: Cosine under bge-small at or above which a finding is a re-statement of
#: one the record already holds (bench/712/near_712.out.json).
NEAR_BAR = 0.88


# ------------------------------------------------------------- the judgement


def novelty(held: set[str], text: Any) -> float:
    """The share of `text`'s content words `held` does not hold, 0..1; 0 for
    text with no content word. 369's re-derivation test, graded. PURE."""
    from .topics import words

    new = words(text)
    if not new:
        return 0.0
    return round(1.0 - len(new & held) / len(new), 4)


def is_new(value: float, *, bar: float | None = None) -> bool:
    """369's line: new when under `bar` of its words are already held."""
    from .topics import similarity_bar

    bar = similarity_bar() if bar is None else bar
    return float(value) > 1.0 - bar


def weight(entry: Mapping[str, Any]) -> float:
    """One entry's newness as it counts: 0 for nothing new, else
    `min(1, novelty / TYPICAL_NEW)`. PURE."""
    if not entry.get("new"):
        return 0.0
    return min(1.0, max(0.0, as_float(entry.get("novelty"))) / TYPICAL_NEW)


# -------------------------------------------------------------------- the ring


def ring(row: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    got = (row or {}).get(FIELD) if isinstance(row, Mapping) else None
    return [dict(e) for e in got if isinstance(e, Mapping)] if isinstance(got, list) else []


def noted(entries: Sequence[Mapping[str, Any]], *, pass_id: Any, novelty: float,
          new: bool, now: float, by: str) -> list[dict[str, Any]]:
    """The ring with one pass noted. A second piece of the SAME pass folds
    into its entry (new if either was; the newer of the two). PURE."""
    pid = str(pass_id)
    out = [dict(e) for e in entries]
    for entry in out:
        if str(entry.get("pass")) == pid:
            entry["new"] = bool(entry.get("new")) or bool(new)
            entry["novelty"] = round(max(as_float(entry.get("novelty")), float(novelty)), 4)
            if new:
                entry["by"] = by
            return out[-KEPT:]
    out.append({"pass": pid, "at": round(float(now), 3), "new": bool(new),
                "novelty": round(float(novelty), 4), "by": str(by)})
    return out[-KEPT:]


def refined(entries: Sequence[Mapping[str, Any]], *, pass_id: Any,
            cosine: float) -> list[dict[str, Any]]:
    """The ring with pass `pass_id`'s meaning read: its nearest cosine to what
    the record held kept, and a finding at or over `NEAR_BAR` no longer new.
    PURE."""
    pid = str(pass_id)
    out = [dict(e) for e in entries]
    for entry in out:
        if str(entry.get("pass")) == pid:
            entry["near"] = round(float(cosine), 4)
            if float(cosine) >= NEAR_BAR:
                entry["new"] = False
    return out


def recent_yield(entries: Sequence[Mapping[str, Any]]) -> float | None:
    """The best entry's weight, halved for every `MEMORY_PASSES` passes after
    it; None with no entry (nothing to judge). THE RECORD'S MINTING COUNTS AS
    ONE TYPICAL NEW THING before its first pass, so a record fades from 1.0
    pass by pass and never drops to the floor on its first empty pass (on
    gx10-1 a loom row's first passes are often joins that re-derive it). PURE."""
    if not entries:
        return None
    n = len(entries)
    best = 0.5 ** (n / MEMORY_PASSES)
    return round(max(best, *(weight(e) * 0.5 ** ((n - 1 - i) / MEMORY_PASSES)
                             for i, e in enumerate(entries))), 4)


def factor_of(value: float | None, *, strength: float | None = None) -> float:
    """`1 - STRENGTH x (1 - FLOOR) x (1 - yield)`; 1.0 for None. PURE."""
    if value is None:
        return 1.0
    s = STRENGTH if strength is None else max(0.0, min(1.0, float(strength)))
    return round(1.0 - s * (1.0 - FLOOR) * (1.0 - max(0.0, min(1.0, float(value)))), 4)


def reading(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the row and the page show: the yield, its factor, the passes in
    the ring, those since the last new one, and that one's newness. PURE."""
    got = recent_yield(entries)
    since = 0
    last_new: dict[str, Any] | None = None
    for entry in reversed(list(entries)):
        if entry.get("new"):
            last_new = dict(entry)
            break
        since += 1
    return {"yield": got, "factor": factor_of(got), "passes": len(entries),
            "since_new": since if last_new is not None else len(entries),
            "last_new": None if last_new is None else as_float(last_new.get("novelty")),
            "last_at": as_float(entries[-1].get("at")) if entries else None}


def read_of_row(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """`reading` of a record row's ring. PURE."""
    return reading(ring(row))


# ----------------------------------------------------------------- the writers


def record_id(kind: str, key: str) -> str:
    return f"{kind}:{key}"


def summarise(store: Any, kind: str, key: str, entries: Sequence[Mapping[str, Any]], *,
              strength: float | None = None) -> None:
    """The record's reading onto `STATE`, under `record_id`. `strength` is a
    topic's salience at the pass (the offer bar's own term). Never raises."""
    got = reading(entries)
    if strength is not None:
        got["strength"] = round(float(strength), 6)
    rid = record_id(kind, key)

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        held = dict(out.get(RECORDS_KEY) or {})
        held[rid] = got
        if len(held) > RECORDS_KEPT:
            order = sorted(held, key=lambda k: as_float((held[k] or {}).get("last_at")))
            for old in order[:len(held) - RECORDS_KEPT]:
                held.pop(old, None)
        out[RECORDS_KEY] = held
        return out

    try:
        cas_row(store, STATE, change, writer=WRITER)
    except Exception:  # noqa: BLE001 - the summary never costs the pass
        log.warning("recent yield: %s was not summarised", rid, exc_info=True)


def on_row(row: dict[str, Any], *, pass_id: Any, novelty: float, new: bool, now: float,
           by: str) -> dict[str, Any]:
    """`row` with one pass noted on its ring (in place, and returned)."""
    row[FIELD] = noted(ring(row), pass_id=pass_id, novelty=novelty, new=new, now=now, by=by)
    return row


def note_empty(store: Any, key: str, *, pass_id: Any, now: float, by: str = BY_EMPTY) -> bool:
    """A pass that WORKED curiosity `key` and wrote nothing on it: one entry
    with nothing new, unless the pass already left one (a piece it wrote).
    A compare-and-set on the record's row; never raises."""
    pid = str(pass_id)
    seen: list[dict[str, Any]] = []

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or any(str(e.get("pass")) == pid for e in ring(row)):
            return None
        out = on_row(dict(row), pass_id=pid, novelty=0.0, new=False, now=now, by=by)
        seen[:] = [dict(out)]
        return out

    try:
        wrote = cas_row(store, key, change, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("recent yield: the empty pass on %s was not noted", key, exc_info=True)
        return False
    if wrote is None:
        return False
    summarise(store, KIND_CURIOSITY, key, ring(wrote), strength=_salience(wrote))
    return True


def refine(store: Any, key: str, *, pass_id: Any, cosine: float) -> bool:
    """The pass's finding embedded: its nearness onto curiosity `key`'s
    entry for that pass. A compare-and-set; never raises."""
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        before = ring(row)
        after = refined(before, pass_id=pass_id, cosine=cosine)
        if after == before:
            return None
        return {**row, FIELD: after}

    try:
        wrote = cas_row(store, key, change, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("recent yield: the nearness on %s was not kept", key, exc_info=True)
        return False
    if wrote is None:
        return False
    summarise(store, KIND_CURIOSITY, key, ring(wrote), strength=_salience(wrote))
    return True


def _salience(row: Mapping[str, Any]) -> float:
    value = row.get("salience")
    return 0.0 if isinstance(value, bool) or not isinstance(value, (int, float)) else float(value)


# ----------------------------------------------------------------- the readers


def read(store: Any) -> dict[str, Any]:
    """The summary row, or {}. Never raises."""
    try:
        return dict(read_state(store, STATE) or {})
    except Exception:  # noqa: BLE001
        log.warning("recent yield: the summary row could not be read", exc_info=True)
        return {}


def of_item(row: Mapping[str, Any], state: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The reading of the record an agenda row stands on (`spent.record_of`:
    by its id, no text matched), or None (no record, or never worked). PURE."""
    from . import spent

    record = spent.record_of({}, row)
    if record is None:
        return None
    kind, key = record
    got = ((state or {}).get(RECORDS_KEY) or {}).get(record_id(kind, key))
    if not isinstance(got, Mapping):
        return None
    return {**dict(got), "record": record_id(kind, key), "product": float(
        got.get("factor") if isinstance(got.get("factor"), (int, float)) else 1.0)}


def passes_as_offers(state: Mapping[str, Any] | None) -> dict[str, dict[str, float]]:
    """(4): every topic's LAST PASS as an offer entry (`{key: {at, strength}}`),
    for the inner life's offer bar. PURE."""
    out: dict[str, dict[str, float]] = {}
    prefix = KIND_CURIOSITY + ":"
    for rid, got in ((state or {}).get(RECORDS_KEY) or {}).items():
        if not str(rid).startswith(prefix) or not isinstance(got, Mapping):
            continue
        at, strength = got.get("last_at"), got.get("strength")
        if isinstance(at, (int, float)) and isinstance(strength, (int, float)) \
                and not isinstance(at, bool) and strength > 0:
            out[str(rid)[len(prefix):]] = {"at": float(at), "strength": float(strength)}
    return out


__all__ = [
    "BY_EMPTY", "BY_LOOKUP", "BY_STEP", "BY_WORK", "FIELD", "FLOOR", "KEPT", "KIND_CURIOSITY",
    "KIND_GOAL", "MEMORY_PASSES", "NEAR_BAR", "RECORDS_KEY", "STATE", "STRENGTH",
    "TYPICAL_NEW", "WRITER", "factor_of", "is_new", "note_empty", "noted", "novelty",
    "of_item", "on_row", "passes_as_offers", "read", "read_of_row", "reading", "recent_yield",
    "record_id", "refine", "refined", "ring", "summarise", "weight",
]
