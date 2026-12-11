"""BRIEF 945 (decision 395, Ryan: "I think they're valid, but you're right that
they don't really fit under the "tastes" label"): how the robot feels about
its OWN circumstances is kept as a kind of its own, never as a taste.

The origin judgement (930/930b, `taste_origin`) also says what a liking's
target is: a thing in the world (a taste, written as before), a state or
situation of the robot itself (the dark, being left, this loop, being handed
yesterday's words), or unclear. A state of its own is written HERE, one row
per circumstance in `mind.circumstance`: its words, its sign, its origin, the
grounds the judgement cited by row, the why, the turns it was said on.

READ BY: the mulling's own material (`brain.mind_loop.inner_life.
own_feelings_block`, a mull's frame) and `recall_memory`
(`brain.tools.memory._recall_feelings`). NO taste reader takes it: the gate's
gain, relief's "What you like", `goals.own_ground` and 928's exploring,
music's `_taste_match` and the opinion readers all read `mind.taste`,
`mind.standing.taste` or `mind.opinions`, and this row is none of them.

The held list's states (945 (c), `tools/catch_up_930_taste_cull.py
--target`) are MOVED here by row (`move`): the feeling written from the held
row, the taste row and its opinion marked moved (`taste.RETIRED` carrying
`moved_to`, so every taste reader drops it as it drops a retired one), their
history kept. Nothing is deleted.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    iso,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
)

log = logging.getLogger("mind.circumstance")

STATE = "mind.circumstance"
WRITER = "mind.circumstance"
VERSION = 1
#: The ledger rows (on the taste source, where the declined ones are): a
#: feeling written at the miner, and a held taste moved here.
LEDGER_SOURCE = "taste"
FELT_EVENT = "felt"
MOVED_EVENT = "moved"
#: Bounds on a row: the turns it was said on, its grounds, its words.
REFS_MAX = 12
GROUNDS_MAX = 8
WORDS_CHARS = 120
WHY_CHARS = 300
SPOKEN_CHARS = 160
#: The mulling's lines: the newest few.
MULL_MAX = 6
#: recall's lines on one query.
RECALL_MAX = 6


def empty_state() -> dict[str, Any]:
    return {"version": VERSION, "updated_at": None, "feelings": {}}


def load(store: StoreLike) -> dict[str, Any]:
    """The row, or an empty one. Never raises."""
    row = read_state(store, STATE)
    if not isinstance(row, Mapping):
        return empty_state()
    out = {**empty_state(), **dict(row)}
    if not isinstance(out.get("feelings"), Mapping):
        out["feelings"] = {}
    return out


def key_of(words: Any) -> str:
    return slug(str(words or ""))


def _merged(row: Mapping[str, Any] | None, felt: Mapping[str, Any], now: float
            ) -> dict[str, Any]:
    old = dict(row or {})
    refs = [*(old.get("refs") or ())]
    ref = felt.get("ref")
    if ref is not None and ref not in refs:
        refs.append(ref)
    return {
        "words": truncate(str(felt.get("words") or old.get("words") or ""), WORDS_CHARS),
        "sign": 1 if int(felt.get("sign") or 0) > 0 else -1,
        "origin": felt.get("origin") or old.get("origin"),
        "grounds": [dict(g) for g in felt.get("grounds") or old.get("grounds") or ()
                    ][:GROUNDS_MAX],
        "why": truncate(str(felt.get("why") or old.get("why") or ""), WHY_CHARS),
        "spoken": truncate(str(felt.get("spoken") or old.get("spoken") or ""),
                           SPOKEN_CHARS),
        "refs": refs[-REFS_MAX:],
        "n": int(old.get("n") or 0) + (0 if ref is not None and ref in (old.get("refs")
                                                                         or ()) else 1),
        "first_at": old.get("first_at") or iso(now),
        "last_at": iso(now),
        "from": felt.get("from") or old.get("from") or "verdict",
        **({"moved_from": felt["moved_from"]} if felt.get("moved_from") else {}),
    }


@row_writer
def note(store: StoreLike, felt: Iterable[Mapping[str, Any]], *, now: float) -> int:
    """Each feeling onto its row (one per circumstance, by the words' slug).
    `felt` items: `{words, sign, origin, grounds, why, ref, spoken}`. A turn
    already on the row is not counted twice. Returns how many were written."""
    state = load(store)
    feelings = dict(state["feelings"])
    wrote = 0
    for item in felt:
        key = key_of(item.get("words"))
        if not key:
            continue
        feelings[key] = _merged(feelings.get(key), item, now)
        wrote += 1
    if not wrote:
        return 0
    state["feelings"] = feelings
    state["updated_at"] = now
    save_guarded(store, STATE, state, writer=WRITER)
    return wrote


def felt_rows(store: StoreLike, felt: Sequence[Mapping[str, Any]], *, now: float) -> None:
    """One `taste.felt` ledger row per feeling written (outside the guarded
    run: a ledger row is a side effect)."""
    for item in felt:
        append_ledger(store, LEDGER_SOURCE, {
            "event": FELT_EVENT, "id": item.get("ref"), "words": item.get("words"),
            "sign": item.get("sign"), "origin": item.get("origin"),
            "why": item.get("why"), "grounds": list(item.get("grounds") or ()),
            "ts": now}, writer=WRITER)


def line_of(row: Mapping[str, Any]) -> str:
    """One feeling as a line of its own voice. Pure."""
    lean = "it sits well with you" if int(row.get("sign") or 0) > 0 \
        else "it sits badly with you"
    why = str(row.get("why") or "").strip()
    return f"{row.get('words')}: {lean}" + (f" ({why})" if why else "")


def _newest(store: StoreLike) -> list[Mapping[str, Any]]:
    feelings = load(store)["feelings"]
    rows = [r for r in feelings.values() if isinstance(r, Mapping) and r.get("words")]
    return sorted(rows, key=lambda r: str(r.get("last_at") or ""), reverse=True)


def mull_lines(store: StoreLike, *, limit: int = MULL_MAX) -> list[str]:
    """The mulling's own material: the newest feelings, as lines. Never raises."""
    try:
        return [line_of(r) for r in _newest(store)[:limit]]
    except Exception:  # noqa: BLE001 - an unread row is no line, never a wrong one
        log.warning("circumstance: the feelings could not be read", exc_info=True)
        return []


def recall(store: StoreLike, query: str, *, limit: int = RECALL_MAX) -> list[str]:
    """recall_memory's leg: the feelings whose words or why share a word of
    the query (every one when the query is empty), newest first."""
    want = [w for w in slug(query).split() if len(w) > 2]
    out: list[str] = []
    for row in _newest(store):
        hay = f"{row.get('words') or ''} {row.get('why') or ''}".lower()
        if want and not any(w in hay for w in want):
            continue
        out.append(line_of(row))
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------- 945 (c): the held states


def feeling_of(item: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    """A held taste (`taste_origin.held` item) judged a state of its own, as
    the feeling `note` writes. Pure."""
    return {"words": item["target"], "sign": item["polarity"],
            "origin": result.get("origin"), "why": result.get("why"),
            "grounds": list(result.get("grounds") or ()), "ref": item.get("ref"),
            "spoken": item.get("line"), "from": "moved",
            "moved_from": f"{item['what']}:{item['key']}"}


@row_writer
def move(store: StoreLike, judged: Iterable[Mapping[str, Any]], *,
         now: float) -> dict[str, int]:
    """945 (c), the apply: each held item judged a STATE (`target_is`), the
    judgement standing, is written as a feeling and its taste row / opinion marked moved, BY ROW,
    history kept, nothing deleted; the gated lines rebuilt. IDEMPOTENT: a
    row already marked is not held, and is skipped here. Counts
    `{taste, opinion, felt, skipped}`."""
    from . import becoming
    from . import taste as taste_engine
    from .taste_origin import TARGET_FIELD, TARGET_STATE

    #: Only a judgement that stands moves (a refused or undecided one, and a
    #: failed call, leave the row as it is).
    items = [j for j in judged
             if (j.get("result") or {}).get(TARGET_FIELD) == TARGET_STATE
             and not (j.get("result") or {}).get("failed")
             and not (j.get("result") or {}).get("refused")]
    counts = {"taste": 0, "opinion": 0, "felt": 0, "skipped": 0}
    if not items:
        return counts
    state = taste_engine.load(store)
    opinions = becoming.opinions_load(store)
    targets = state.get("targets") or {}
    rows = opinions.get("opinions") or {}
    moved: list[tuple[Mapping[str, Any], dict[str, Any]]] = []
    for item in items:
        result = item.get("result") or {}
        held_rows = targets if item["what"] == "taste" else rows
        row = held_rows.get(item["key"])
        if not isinstance(row, Mapping) or row.get(taste_engine.RETIRED):
            counts["skipped"] += 1
            continue
        mark = {"at": iso(now), "origin": result.get("origin"), "moved_to": STATE,
                "why": str(result.get("why") or ""),
                "grounds": [dict(g) for g in result.get("grounds") or ()]}
        new = {**dict(row), taste_engine.RETIRED: mark}
        if item["what"] == "opinion":
            new["status"] = "moved"
        held_rows[item["key"]] = new
        counts[item["what"]] += 1
        moved.append((item, feeling_of(item, result)))
    if not moved:
        return counts
    counts["felt"] = note(store, [f for _, f in moved], now=now)
    if counts["taste"]:
        state["targets"] = targets
        state["updated_at"] = now
        taste_engine.refresh_lines(state)
        taste_engine.save(store, state)
    if counts["opinion"]:
        opinions["opinions"] = rows
        becoming.opinions_save(store, opinions)
    for item, felt in moved:
        append_ledger(store, LEDGER_SOURCE, {
            "event": MOVED_EVENT, "what": item["what"], "key": item["key"],
            "words": felt["words"], "sign": felt["sign"], "why": felt["why"],
            "grounds": felt["grounds"], "ts": now}, writer=WRITER)
    return counts


__all__ = [
    "FELT_EVENT", "MOVED_EVENT", "STATE", "WRITER", "empty_state", "feeling_of",
    "felt_rows", "line_of", "load", "move", "mull_lines", "note", "recall",
]
