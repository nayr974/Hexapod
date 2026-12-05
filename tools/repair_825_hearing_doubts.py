#!/usr/bin/env python3
"""Brief 825: what is already held as a doubt about what was heard, or on
overheard talk alone, is retracted.

personality.md 3.4. Ryan, on the remark of 2026-12-05T20:53:21Z (turn 53223,
"Did you actually say those, or was that my ears making things up?"): "just
asking to clarify transcription, not an interesting question, and only
potentially useful in the moment after any confusion but I think this is from
some random overheard conversation yesterday". 825 refuses a new mint of
either kind (`mind.hearing`); this tool retracts what was minted before it,
judged by the same test (`hearing.judge`), each row naming its reason
(`hearing_doubt` or `overheard_only`):

* `detail`    -- a sourced detail on an open curiosity that is a doubt about
                 what was heard, or whose source's turns were all overheard
                 (11-20's "the garbled names came through the input channel",
                 `turns 36869, 36872-36875`): moved from `details` to
                 `retracted_details`, and the topic work it made (same stamp)
                 from `work` to `retracted_work`;
* `curiosity` -- an open curiosity whose question is such a doubt, or whose
                 own grounds (`cites`, `beat_ids`, `rests_on`, the turns its
                 quoted stretches came from) are overheard turns alone:
                 archived, `archived_why` `retracted`, `retracted_by` this
                 brief (its agenda item then leaves with it, 654 (4));
* `agenda`    -- an agenda item judged so on its ask and its grounds
                 (`agenda.item_asks`, `agenda.item_grounds`): moved from
                 `items` to `hearing_archived` on the agenda's row;
* `followup`  -- an untold, unclosed follow-up so judged: closed in place
                 (`closed_at`, `closed_why` the reason);
* `goal`      -- an open goal of the pass so judged: abandoned, `retired` the
                 reason (the archive takes it, 471).

NOTHING IS DELETED: every row it moves is kept on its own record, and one
`hearing.retracted` ledger row (source `route`) names every key it moved.
THIS ITEM FIRST: `FIRST_KEY`, the curiosity whose detail on the overheard
turns was raised at 20:53:21Z, leads the plan and is applied first.

DRY RUN IS THE DEFAULT and opens the store read-only (`mode=ro`): it prints
the counts per kind (`counts`, in `KINDS` order), their total (`count`) and,
with `--rows`, each row with its reason. `--apply --expect N` re-plans on the
writable store and refuses unless both the dry run's total and `--expect`
equal it.

USAGE
    tools/repair_825_hearing_doubts.py [--db PATH] [--rows] [--except ID ...] [--apply --expect N]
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
EVENT = "hearing.retracted"
WRITER = "tools.repair_825_hearing_doubts"
BRIEF = "825"
#: The item first: the curiosity whose detail rested on turns 36869-36875.
FIRST_KEY = "curiosity.given-that-relation-r-grades-rather-tha-6da97470"
DETAIL, CURIOSITY, AGENDA, FOLLOWUP, GOAL = (
    "detail", "curiosity", "agenda", "followup", "goal")
KINDS: tuple[str, ...] = (DETAIL, CURIOSITY, AGENDA, FOLLOWUP, GOAL)
AGENDA_ARCHIVE = "hearing_archived"
#: How much of an item's words a dry-run row shows, so planning can read it.
SHOWN_CHARS = 160


def _iso(wall: float) -> str:
    from mind.common import iso

    return iso(wall)


def _stamp(value: Any) -> float | None:
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def _shown(text: Any) -> str:
    return " ".join(str(text or "").split())[:SHOWN_CHARS]


def _why(reason: str, text: Any) -> dict[str, Any]:
    """A hearing doubt's row shows what the backstop read (cues, quotes)."""
    from mind import hearing

    return hearing.evidence(text) if reason == hearing.HEARING_DOUBT else {}


def _first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """This item first, then the rest in their order."""
    return sorted(rows, key=lambda r: 0 if r.get("key") == FIRST_KEY else 1)


def _curiosity_rows(store: Any) -> list[dict[str, Any]]:
    from mind import hearing, residents

    out: list[dict[str, Any]] = []
    for key, row in residents.read_live_curiosities(store):
        asks = [str(row.get(f) or "") for f in ("question", "to_him", "thought")]
        own = hearing.judge(store, text=asks, refs=[
            row.get("cites") or (), row.get("beat_ids") or (), row.get("rests_on") or ()])
        if own is not None:
            out.append({"kind": CURIOSITY, "key": key, "reason": own[0], "turns": own[1],
                        "words": _shown(row.get("question")), **_why(own[0], asks)})
            continue
        for d in row.get("details") or ():
            if not isinstance(d, Mapping):
                continue
            found = hearing.judge(store, text=str(d.get("text") or ""),
                                  refs=str(d.get("source") or ""))
            if found is not None:
                out.append({"kind": DETAIL, "key": key, "ts": _stamp(d.get("ts")),
                            "source": str(d.get("source") or "")[:200],
                            "reason": found[0], "turns": found[1],
                            "words": _shown(d.get("text")),
                            **_why(found[0], str(d.get("text") or ""))})
    return out


def _agenda_rows(store: Any, *, now: float) -> list[dict[str, Any]]:
    from mind.common import read_state

    from mind import agenda, hearing

    state = read_state(store, agenda.STATE) or {}
    out: list[dict[str, Any]] = []
    for row in state.get("items") or ():
        if not isinstance(row, Mapping):
            continue
        item = agenda.from_row(row)
        if item is None:
            continue
        found = hearing.judge(store, text=agenda.item_asks(store, item),
                              refs=agenda.item_grounds(store, item, now=now))
        if found is not None:
            out.append({"kind": AGENDA, "id": str(row.get("id") or ""),
                        "key": item.store_key, "origin": item.origin,
                        "reason": found[0], "turns": found[1],
                        "words": _shown(" / ".join(agenda.item_asks(store, item))),
                        **_why(found[0], agenda.item_asks(store, item))})
    return out


def _followup_rows(store: Any) -> list[dict[str, Any]]:
    from mind import followups, hearing

    out: list[dict[str, Any]] = []
    for e in followups.load(store)["entries"]:
        if e.get("told_at") or e.get("closed_at"):
            continue
        found = hearing.judge(store, text=[str(e.get("about") or ""), str(e.get("ask") or "")],
                              refs=[int(c) for c in e.get("cites") or () if str(c).isdigit()])
        if found is not None:
            out.append({"kind": FOLLOWUP, "id": str(e.get("id") or ""),
                        "reason": found[0], "turns": found[1],
                        "words": _shown(e.get("about")),
                        **_why(found[0], [str(e.get("about") or ""), str(e.get("ask") or "")])})
    return out


def _goal_rows(store: Any) -> list[dict[str, Any]]:
    from mind.common import read_state

    from mind import goals, hearing

    state = read_state(store, goals.STATE) or {}
    out: list[dict[str, Any]] = []
    for g in state.get("goals") or ():
        if not isinstance(g, Mapping) or str(g.get("origin") or "pass") == "ryan":
            continue
        if str(g.get("status") or goals.ACTIVE) not in goals.OPEN_STATUSES:
            continue
        turns = [c for c in g.get(goals.CITES_FIELD) or () if str(c).startswith("t")]
        found = hearing.judge(store, text=[str(g.get(f) or "") for f in (
            "title", "motivation", "next_step", "step")], refs=turns)
        if found is not None:
            out.append({"kind": GOAL, "id": str(g.get("id") or ""),
                        "reason": found[0], "turns": found[1],
                        "words": _shown(g.get("title")),
                        **_why(found[0], [str(g.get("title") or ""),
                                          str(g.get("next_step") or "")])})
    return out


def _named(row: Mapping[str, Any], names: frozenset[str]) -> bool:
    return bool(names) and (row.get("id") in names or row.get("key") in names)


def plan(store: Any, *, now: float | None = None,
         leave: tuple[str, ...] = ()) -> dict[str, Any]:
    """Every held doubt about what was heard, and every held thing on
    overheard talk alone, this item first. Reads only. `leave`: ids or keys
    held out (`--except`), listed and not counted."""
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
        mark = {"by": WRITER, "brief": BRIEF, "at": _iso(now), "hearing": why}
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
        why = [{"reason": r["reason"], "turns": r["turns"], "ts": r["ts"]} for r in rs]
        if _retract_details(store, key, {r["ts"] for r in rs}, why, now) is not None:
            moved.extend({"kind": DETAIL, "key": key, "ts": r["ts"], "reason": r["reason"]}
                         for r in rs)
    for r in p["rows"]:
        if r["kind"] != CURIOSITY:
            continue
        residents.drop_curiosity(store, r["key"], now, "retracted", fields={
            "retracted_by": f"brief {BRIEF}",
            "retracted_hearing": {"reason": r["reason"], "turns": r["turns"]}})
        moved.append({"kind": CURIOSITY, "key": r["key"], "reason": r["reason"]})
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
                 "hearing": {"reason": agenda_ids[str(i.get("id"))]["reason"],
                             "turns": agenda_ids[str(i.get("id"))]["turns"]}}
                for i in gone)
            return row

        if cas_row(store, state_key(agenda.STATE), agenda_change, writer=WRITER) is not None:
            moved.extend({"kind": AGENDA, "id": i, "reason": r["reason"]}
                         for i, r in agenda_ids.items())
    follow = {r["id"]: r["reason"] for r in p["rows"] if r["kind"] == FOLLOWUP}
    if follow:
        def follow_change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None:
                return None
            hit = False
            for e in row.get("entries") or ():
                if isinstance(e, dict) and str(e.get("id")) in follow \
                        and not e.get("closed_at"):
                    e["closed_at"], e["closed_why"] = _iso(now), follow[str(e.get("id"))]
                    hit = True
            return row if hit else None

        if cas_row(store, state_key(followups.STATE), follow_change,
                   writer=WRITER) is not None:
            moved.extend({"kind": FOLLOWUP, "id": i, "reason": follow[i]}
                         for i in sorted(follow))
    goal_ids = {r["id"]: r["reason"] for r in p["rows"] if r["kind"] == GOAL}
    if goal_ids:
        def goal_change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None:
                return None
            hit = False
            for g in row.get("goals") or ():
                if isinstance(g, dict) and str(g.get("id")) in goal_ids:
                    g["status"] = goals.ABANDONED
                    g[goals.RETIRED_FIELD] = goal_ids[str(g.get("id"))]
                    g["closed_at"] = _iso(now)
                    hit = True
            return row if hit else None

        if cas_row(store, state_key(goals.STATE), goal_change, writer=WRITER) is not None:
            moved.extend({"kind": GOAL, "id": i, "reason": goal_ids[i]}
                         for i in sorted(goal_ids))
    if not moved:
        return {"written": False, "moved": 0, **p}
    by = append_ledger(store, "route", {
        "event": EVENT, "brief": BRIEF, "at": _iso(now), "counts": p["counts"],
        "kinds": list(KINDS), "first": FIRST_KEY, "moved": moved,
        "why": "a doubt about what was heard, or held on overheard talk alone (825)"},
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
