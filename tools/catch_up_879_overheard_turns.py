#!/usr/bin/env python3
"""BRIEF 879 DATA: turns 54368-54370 were said to someone else, by rows.

Planning's DATA RULING (12-07, on Ryan's word, superseding the NOTE's reverie
reading): "his word is that turns 54368-54370 were said to someone else. By
rows (nothing deleted): mark t54368, t54369, t54370 as OVERHEARD on his word
of today (cite the ruling), and WITHDRAW every open item whose only grounds
are those turns: preoccupation 1a24a609230 and reverie 1a2496ba9ff, plus any
other item found resting only on them. Supersede the Aeonglass curiosity's
answer so it reads unanswered."

The rows, in order:

1. `mind.turn_mark.t<id>` (mark `overheard`, the ruling its `by`) and one
   `turn.marked` ledger row, per turn (`mind.turn_marks.mark`).
2. Each item withdrawn: one `curiosity.withdrawn` ledger row, then 408's
   retirement stamped with it (`curiosity.retire`: an open row archived
   `retracted`, a closed one only stamped `retracted_by`/`retracted_why`),
   and its `page.unfiled` rows (`pages.withdraw`). The named two, plus every
   `curiosity.*` row whose `beat_ids`/`cites` name only those turns.
3. Each `curiosity.*` row RESOLVED by one of those turns (`resolved_source`)
   reads unanswered: `answer` "", the old answer, stamp, source and why kept
   as `*_was`, status `archived` (`archived_why` `unanswered`), and
   `answer_superseded` naming the ruling; one `curiosity.answer_superseded`
   ledger row each.
4. Each `fact.*` row his "answer" was kept as (`told_in` one of those turns)
   is `retracted` (447's mark; never deleted), with the ruling as its why.

Rows elsewhere that name those turns but do not rest on them only are
listed under `seen`, untouched.

Usage (the default is the dry run; it opens the store READ-ONLY):

    tools/catch_up_879_overheard_turns.py [--dry-run] [--db PATH]
    tools/catch_up_879_overheard_turns.py --apply [--db PATH]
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
WRITER = "tools.catch_up_879"
TURNS = (54368, 54369, 54370)
NAMED = ("curiosity.preoccupation-po-1a24a609230", "curiosity.reverie-1a2496ba9ff")
RULING = ("his word (planning DATA RULING, brief 879, 2026-12-07): turns 54368-54370 "
          "were said to someone else, not to the robot")
BY = "ruling:879"
EVENT_SUPERSEDED = "curiosity.answer_superseded"
UNANSWERED = "unanswered"


def _json(got: Any) -> dict[str, Any] | None:
    body = got.get("json") if isinstance(got, Mapping) else None
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return None
    return dict(body) if isinstance(body, Mapping) else None


def _names_turns(row: Mapping[str, Any]) -> bool:
    from mind import turn_marks

    named = turn_marks.turn_ids_of([*(row.get("beat_ids") or ()), *(row.get("cites") or ()),
                                    row.get("resolved_source") or "",
                                    row.get("told_in") or ""])
    return bool(named & set(TURNS))


def plan(store: Any, *, now: float) -> dict[str, Any]:
    """Every row the apply would write, in order, and what was seen. Reads only."""
    from mind.common import iso
    from mind.residents import read_curiosities

    from mind import turn_marks

    out: dict[str, Any] = {"marks": [], "withdraw": [], "unanswer": [], "facts": [],
                           "seen": []}
    for tid in TURNS:
        if turn_marks.marked(store, tid) == turn_marks.MARK_OVERHEARD:
            continue
        row = turn_marks.mark_row(tid, mark=turn_marks.MARK_OVERHEARD, why=RULING, by=BY,
                                  at=now)
        out["marks"].append({"state": turn_marks.key_of(tid), "json": row,
                             "ledger": {"event": turn_marks.EVENT_MARKED, **row}})
    rows = dict(read_curiosities(store))
    for key in NAMED:
        if key not in rows:
            got = _json(store.get("state", key))
            if got is not None:
                rows[key] = got
    for key in sorted(rows):
        row = rows[key]
        if not isinstance(row, Mapping):
            continue
        rests = turn_marks.rests_only_on(row, TURNS)
        if (key in NAMED or rests) and row.get("retracted_by") is None:
            grounds, _other = turn_marks.grounds_of(row)
            led = turn_marks.withdraw_row(key, by=BY, why=RULING, at=now,
                                          grounds=sorted(grounds))
            out["withdraw"].append({
                "state": key, "status_was": row.get("status"),
                "stamp": {"retracted_by": "<the curiosity.withdrawn row's id>",
                          "retracted_why": f"withdrawn: {RULING}",
                          **({"status": "archived", "archived_why": "retracted"}
                             if str(row.get("status") or "open") in ("open", "pursuing")
                             else {})},
                "ledger": led, "pages": "page.unfiled on every page filing it"})
        src = turn_marks.turn_ids_of([row.get("resolved_source") or ""])
        if src & set(TURNS) and str(row.get("status") or "") == "resolved":
            change = {"status": "archived", "archived_why": UNANSWERED, "answer": "",
                      "answer_was": row.get("answer"),
                      "resolved_at_was": row.get("resolved_at"),
                      "resolved_source_was": row.get("resolved_source"),
                      "resolved_why_was": row.get("resolved_why"),
                      "answer_superseded": {"by": BY, "why": RULING, "at": iso(now)}}
            out["unanswer"].append({
                "state": key, "set": change, "drop": ["resolved_at", "resolved_source",
                                                      "resolved_why"],
                "ledger": {"event": EVENT_SUPERSEDED, "key": key, "by": BY, "why": RULING,
                           "answer_was": row.get("answer"),
                           "resolved_source_was": row.get("resolved_source"),
                           "at": iso(now)}})
        elif _names_turns(row) and not (key in NAMED or rests):
            out["seen"].append({"state": key, "status": row.get("status"),
                                "beat_ids": row.get("beat_ids"), "cites": row.get("cites"),
                                "resolved_source": row.get("resolved_source")})
    for got in store.query("state", where={"key": {"like": "fact.%"}}):
        body = _json(got)
        if not body or body.get("status") in ("retracted", "superseded"):
            continue
        if turn_marks.turn_ids_of([body.get("told_in") or ""]) & set(TURNS):
            out["facts"].append({"state": got["key"], "fact": body.get("fact"),
                                 "who": body.get("who"),
                                 "set": {"status": "retracted", "why": RULING,
                                         "retracted_at": iso(now)}})
    for like in ("%agenda%", "%goal%", "page%", "mind.page%"):
        for got in store.query("state", where={"key": {"like": like}}):
            text = json.dumps(_json(got) or {})
            hits = [t for t in TURNS if f"t{t}" in text or f"turn:{t}" in text
                    or f"\"{t}\"" in text]
            if hits:
                out["seen"].append({"state": got["key"], "names_turns": hits})
    return out


def apply(store: Any, *, now: float) -> dict[str, Any]:
    """Write the plan's rows. Nothing is deleted."""
    from mind.common import append_ledger

    from mind import people, turn_marks

    todo = plan(store, now=now)
    done: dict[str, Any] = {"marks": [], "withdraw": [], "unanswer": [], "facts": []}
    for m in todo["marks"]:
        if turn_marks.mark(store, m["json"]["turn"], mark=turn_marks.MARK_OVERHEARD,
                           why=RULING, by=BY, now=now, writer=WRITER):
            done["marks"].append(m["state"])
    for w in todo["withdraw"]:
        grounds = [int(g[1:]) for g in w["ledger"]["grounds"]]
        if turn_marks.withdraw(store, w["state"], by=BY, why=RULING, now=now,
                               grounds=grounds):
            done["withdraw"].append(w["state"])
    for u in todo["unanswer"]:
        row = _json(store.get("state", u["state"])) or {}
        for name in u["drop"]:
            row.pop(name, None)
        row.update(u["set"])
        store.set("state", u["state"], {"json": row}, writer=WRITER)
        append_ledger(store, "memory", u["ledger"], writer=WRITER)
        done["unanswer"].append(u["state"])
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    for f in todo["facts"]:
        row = _json(store.get("state", f["state"])) or {}
        row.update(f["set"])
        store.set("state", f["state"], {"json": row}, writer=WRITER)
        if f.get("who") and f.get("fact"):
            people.withdraw_fact(store, str(f["who"]), str(f["fact"]), date=day,
                                 status=people.FACT_RETRACTED)
        done["facts"].append(f["state"])
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the rows (default)")
    mode.add_argument("--apply", action="store_true", help="write the rows")
    parser.add_argument("--db", default=str(DB))
    args = parser.parse_args(argv)
    from brain.store import Store

    now = time.time()
    if args.apply:
        with Store.open(args.db) as store:
            out = apply(store, now=now)
    else:
        with Store.open_read_only(args.db) as store:
            out = plan(store, now=now)
    json.dump(out, sys.stdout, indent=1, default=str)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
