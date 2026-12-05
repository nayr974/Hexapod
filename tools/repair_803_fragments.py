#!/usr/bin/env python3
"""Brief 803 (2): what is already held on a fragment of his is retracted.

personality.md 3.4 and 6.2. Ryan's ruling on the remark of
2026-12-05T04:31:28Z ("Ryan, did you ever get to the game thing from this
afternoon? The ask got cut off and I never heard the rest."): "we should try to
prevent questions about small fragments of words, these things make sense to
clarify in the immediate moment, not days later". 803 refuses a new mint on a
turn of his that was cut off or incomplete (`mind.fragment`); this tool
retracts what was minted on one before it, judged by the same test
(`fragment.ending`, how the turn ended by its own record):

* `detail`    -- a sourced detail on an open curiosity whose source cites such
                 a turn (11-21's `turn 37641`, "How about"): moved from
                 `details` to `retracted_details`, and the topic work it made
                 (same stamp) from `work` to `retracted_work`;
* `curiosity` -- an open curiosity whose own grounds (`cites`, `beat_ids`,
                 `rests_on`) hold such a turn: archived, `archived_why`
                 `retracted`, `retracted_by` this brief (its agenda item then
                 leaves with it, 654 (4));
* `agenda`    -- an agenda item whose grounds (`telling.all_grounds`, as the
                 frame reads them) hold such a turn: moved from `items` to
                 `fragment_archived` on the agenda's row;
* `followup`  -- an untold, unclosed follow-up citing such a turn: closed in
                 place (`closed_at`, `closed_why` `fragment`);
* `goal`      -- an open goal of the pass citing such a turn (`t<id>`):
                 abandoned, `retired` `fragment` (the archive takes it, 471).

NOTHING IS DELETED: every row it moves is kept on its own record, and one
`fragment.retracted` ledger row (source `route`) names every key it moved.
THIS ITEM FIRST: `FIRST_KEY`, the curiosity whose detail on turn 37641 was
raised as a topic at 04:31:28Z, and the agenda item standing on it, lead the
plan and are applied first.

DRY RUN IS THE DEFAULT and opens the store read-only (`mode=ro`): it prints
the counts per kind (`counts`, in `KINDS` order) and their total (`count`).
`--apply --expect N` re-plans on the writable store and refuses unless both
the dry run's total and `--expect` equal it; the live run's total is the dry
run's.

USAGE
    tools/repair_803_fragments.py [--db PATH] [--rows] [--except ID ...] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "fragment.retracted"
WRITER = "tools.repair_803_fragments"
BRIEF = "803"
#: The item first: the curiosity whose detail rested on turn 37641.
FIRST_KEY = "curiosity.does-he-keep-the-monitor-off-while-he-s-53a04df5"
DETAIL, CURIOSITY, AGENDA, FOLLOWUP, GOAL = (
    "detail", "curiosity", "agenda", "followup", "goal")
KINDS: tuple[str, ...] = (DETAIL, CURIOSITY, AGENDA, FOLLOWUP, GOAL)
AGENDA_ARCHIVE = "fragment_archived"
CLOSED_WHY = "fragment"


def _iso(wall: float) -> str:
    from mind.common import iso

    return iso(wall)


def _stamp(value: Any) -> float | None:
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def _first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """This item first, then the rest in their order."""
    return sorted(rows, key=lambda r: 0 if r.get("key") == FIRST_KEY else 1)


def _curiosity_rows(store: Any) -> list[dict[str, Any]]:
    from mind import fragment, residents

    out: list[dict[str, Any]] = []
    for key, row in residents.read_live_curiosities(store):
        own = fragment.cut_ground(store, [row.get("cites") or (), row.get("beat_ids") or (),
                                          row.get("rests_on") or ()])
        if own is not None:
            out.append({"kind": CURIOSITY, "key": key, "turn": own[0], "ending": own[1]})
            continue
        for d in row.get("details") or ():
            if not isinstance(d, Mapping):
                continue
            cut = fragment.cut_ground(store, str(d.get("source") or ""))
            if cut is not None:
                out.append({"kind": DETAIL, "key": key, "ts": _stamp(d.get("ts")),
                            "source": str(d.get("source") or "")[:200],
                            "turn": cut[0], "ending": cut[1]})
    return out


def _agenda_rows(store: Any, *, now: float) -> list[dict[str, Any]]:
    from mind.common import read_state

    from mind import agenda, fragment, telling

    state = read_state(store, agenda.STATE) or {}
    out: list[dict[str, Any]] = []
    for row in state.get("items") or ():
        if not isinstance(row, Mapping):
            continue
        item = agenda.from_row(row)
        if item is None:
            continue
        decision = {"origin": item.origin, "store_key": item.store_key,
                    "candidate_why": item.why, "event_text": item.event_text}
        refs: list[Any] = [telling.all_grounds(store, decision, now=now)]
        if item.origin == "connect":
            refs.append(item.why)
        cut = fragment.cut_ground(store, refs)
        if cut is not None:
            out.append({"kind": AGENDA, "id": str(row.get("id") or ""),
                        "key": item.store_key, "origin": item.origin,
                        "turn": cut[0], "ending": cut[1]})
    return out


def _followup_rows(store: Any) -> list[dict[str, Any]]:
    from mind import followups, fragment

    out: list[dict[str, Any]] = []
    for e in followups.load(store)["entries"]:
        if e.get("told_at") or e.get("closed_at"):
            continue
        cut = fragment.cut_ground(store, [int(c) for c in e.get("cites") or ()
                                          if str(c).isdigit()])
        if cut is not None:
            out.append({"kind": FOLLOWUP, "id": str(e.get("id") or ""),
                        "turn": cut[0], "ending": cut[1]})
    return out


def _goal_rows(store: Any) -> list[dict[str, Any]]:
    from mind.common import read_state

    from mind import fragment, goals

    state = read_state(store, goals.STATE) or {}
    out: list[dict[str, Any]] = []
    for g in state.get("goals") or ():
        if not isinstance(g, Mapping) or str(g.get("origin") or "pass") == "ryan":
            continue
        if str(g.get("status") or goals.ACTIVE) not in goals.OPEN_STATUSES:
            continue
        turns = [c for c in g.get(goals.CITES_FIELD) or () if str(c).startswith("t")]
        cut = fragment.cut_ground(store, turns)
        if cut is not None:
            out.append({"kind": GOAL, "id": str(g.get("id") or ""),
                        "turn": cut[0], "ending": cut[1]})
    return out


def _named(row: Mapping[str, Any], names: frozenset[str]) -> bool:
    return bool(names) and (row.get("id") in names or row.get("key") in names)


def plan(store: Any, *, now: float | None = None,
         leave: tuple[str, ...] = ()) -> dict[str, Any]:
    """Every held thing on a fragment of his, this item first. Reads only.
    `leave`: ids or keys held out (`--except`), listed and not counted."""
    now = time.time() if now is None else float(now)
    names = frozenset(leave)
    found = _first([*_curiosity_rows(store), *_agenda_rows(store, now=now),
                    *_followup_rows(store), *_goal_rows(store)])
    rows = [r for r in found if not _named(r, names)]
    left = [r for r in found if _named(r, names)]
    counts = [sum(1 for r in rows if r["kind"] == k) for k in KINDS]
    return {"counts": counts, "count": sum(counts), "kinds": list(KINDS),
            "first": FIRST_KEY, "rows": rows, "left_out": left}


def _retract_details(store: Any, key: str, stamps: set[float], why: list[dict[str, Any]],
                     now: float) -> dict[str, Any] | None:
    from mind.common import cas_row

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        keep, gone = [], []
        for d in row.get("details") or ():
            (gone if isinstance(d, Mapping) and _stamp(d.get("ts")) in stamps
             else keep).append(d)
        if not gone:
            return None
        row["details"] = keep
        mark = {"by": WRITER, "brief": BRIEF, "at": _iso(now), "fragments": why}
        row.setdefault("retracted_details", []).extend({**dict(d), **mark} for d in gone)
        work_keep, work_gone = [], []
        for w in row.get("work") or ():
            (work_gone if isinstance(w, Mapping) and _stamp(w.get("ts")) in stamps
             else work_keep).append(w)
        if work_gone:
            row["work"] = work_keep
            row.setdefault("retracted_work", []).extend({**dict(w), **mark} for w in work_gone)
        return row

    return cas_row(store, key, change, writer=WRITER)


def apply(store: Any, *, expect: int | None = None, dry: Mapping[str, Any] | None = None,
          now: float | None = None, leave: tuple[str, ...] = ()) -> dict[str, Any]:
    from mind.common import append_ledger, cas_row, state_key

    from mind import agenda, followups, goals, residents

    now = time.time() if now is None else float(now)
    p = plan(store, now=now, leave=leave)
    if dry is not None and p["count"] != int(dry["count"]):
        raise SystemExit(f"refused: the store now gives {p['count']}, the dry run read "
                         f"{dry['count']}")
    if expect is not None and p["count"] != int(expect):
        raise SystemExit(f"refused: the store gives {p['count']}, --expect said {expect}")
    moved: list[dict[str, Any]] = []
    #: Details by their curiosity, in plan order (this item first).
    details: dict[str, list[dict[str, Any]]] = {}
    for r in p["rows"]:
        if r["kind"] == DETAIL:
            details.setdefault(r["key"], []).append(r)
    for key, rs in details.items():
        why = [{"turn": r["turn"], "ending": r["ending"], "ts": r["ts"]} for r in rs]
        if _retract_details(store, key, {r["ts"] for r in rs}, why, now) is not None:
            moved.extend({"kind": DETAIL, "key": key, "ts": r["ts"]} for r in rs)
    for r in p["rows"]:
        if r["kind"] != CURIOSITY:
            continue
        residents.drop_curiosity(store, r["key"], now, "retracted", fields={
            "retracted_by": f"brief {BRIEF}",
            "retracted_fragment": {"turn": r["turn"], "ending": r["ending"]}})
        moved.append({"kind": CURIOSITY, "key": r["key"]})
    agenda_ids = {r["id"]: r for r in p["rows"] if r["kind"] == AGENDA}
    if agenda_ids:
        def agenda_change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None:
                return None
            items = list(row.get("items") or ())
            gone = [i for i in items if isinstance(i, Mapping) and str(i.get("id")) in agenda_ids]
            if not gone:
                return None
            row["items"] = [i for i in items if i not in gone]
            row.setdefault(AGENDA_ARCHIVE, []).extend(
                {**dict(i), "archived_at": _iso(now), "archived_by": WRITER,
                 "fragment": {"turn": agenda_ids[str(i.get("id"))]["turn"],
                              "ending": agenda_ids[str(i.get("id"))]["ending"]}}
                for i in gone)
            return row

        if cas_row(store, state_key(agenda.STATE), agenda_change, writer=WRITER) is not None:
            moved.extend({"kind": AGENDA, "id": i} for i in agenda_ids)
    follow_ids = {r["id"] for r in p["rows"] if r["kind"] == FOLLOWUP}
    if follow_ids:
        def follow_change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None:
                return None
            hit = False
            for e in row.get("entries") or ():
                if isinstance(e, dict) and str(e.get("id")) in follow_ids \
                        and not e.get("closed_at"):
                    e["closed_at"], e["closed_why"] = _iso(now), CLOSED_WHY
                    hit = True
            return row if hit else None

        if cas_row(store, state_key(followups.STATE), follow_change,
                   writer=WRITER) is not None:
            moved.extend({"kind": FOLLOWUP, "id": i} for i in sorted(follow_ids))
    goal_ids = {r["id"] for r in p["rows"] if r["kind"] == GOAL}
    if goal_ids:
        def goal_change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None:
                return None
            hit = False
            for g in row.get("goals") or ():
                if isinstance(g, dict) and str(g.get("id")) in goal_ids:
                    g["status"] = goals.ABANDONED
                    g[goals.RETIRED_FIELD] = CLOSED_WHY
                    g["closed_at"] = _iso(now)
                    hit = True
            return row if hit else None

        if cas_row(store, state_key(goals.STATE), goal_change, writer=WRITER) is not None:
            moved.extend({"kind": GOAL, "id": i} for i in sorted(goal_ids))
    if not moved:
        return {"written": False, "moved": 0, **p}
    by = append_ledger(store, "route", {
        "event": EVENT, "brief": BRIEF, "at": _iso(now), "counts": p["counts"],
        "kinds": list(KINDS), "first": FIRST_KEY, "moved": moved,
        "why": "held on a turn of his that was cut off or incomplete (803)"},
        writer=WRITER)
    return {"written": True, "ledger": by, "moved": len(moved), **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's count; required to apply")
    ap.add_argument("--rows", action="store_true", help="print every row, not only counts")
    ap.add_argument("--except", dest="leave", action="append", default=[], metavar="ID",
                    help="an item's id or key to leave out (repeatable); the count, and "
                         "so --expect, is taken without it")
    args = ap.parse_args(argv)
    leave = tuple(args.leave)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store, leave=leave)
    shown = dry if args.rows else {k: v for k, v in dry.items() if k != "rows"}
    if not args.apply:
        print(json.dumps({"dry_run": True, **shown}, indent=1, ensure_ascii=False, default=str))
        return 0
    if args.expect is None:
        print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
        return 2
    with Store.open(args.db) as store:
        out = apply(store, expect=int(args.expect), dry=dry, leave=leave)
    out = out if args.rows else {k: v for k, v in out.items() if k != "rows"}
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
