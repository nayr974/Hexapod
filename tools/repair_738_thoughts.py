#!/usr/bin/env python3
"""Brief 738 (1): the thought-facts on a person's page are unfiled, and the
ones worded as his statement are retracted as his and kept as the robot's.

personality.md 7.2 and 8 ("Provenance"; 597's fact "stored as the robot's own
thought ... shown as its own thought and not his words wherever it surfaces").
737's audit: 103 `fact.ryan.*` rows of standing thought were filed on his
page, because `pages.file` had no standing check; 27 of the week's 129
thought-facts were worded as his statement, one (8004854) on an overheard
turn. 738 refuses both from here on (`pages.NOT_ABOUT_A_PERSON`,
`people.speaks_for_him`); this tool offers what stands.

WHAT IT OFFERS:
* UNFILE: every member of a person's page (his, `pages.PRIMARY`, or any page
  of kind person) that is a fact of standing thought or heard, as the page
  series holds it now. Each through `pages.unfile` with
  `pages.WHY_NOT_ABOUT_A_PERSON`: one `page.unfiled` row per filing, the card
  lines citing it struck in code; the fact row itself is untouched.
* WORDED: every `fact.*` row of standing thought, in force, worded as his
  statement and citing no turn of his (`people.speaks_for_him`: "turn N" in
  its words or `turn:<id>` among its rows, `turns.source IN ('voice','web')`),
  not marked yet. Each is marked `people.NOT_HIS_STATEMENT_FIELD` (when, by
  what, why): it stays in force as the robot's own thought, and every reader
  that shows it says "no turn of his is cited for what it says he said"
  (`memory.thought_mark`, the people view). Its words are not rewritten.

DRY RUN IS THE DEFAULT and opens the store read-only: it prints the counts
`[on his page, on other person pages, worded]` and every row.

`--apply --expect H,O,W` re-reads, refuses unless all three equal the dry
run's, makes the unfilings by their own writer and the marks by `cas_row`,
then writes ONE ledger row (`fact.repair_738`, source `memory`) naming what
was done, and gives each mark that row's id (BRIEF 763 (9)). NOTHING IS
DELETED. A second run offers nothing: what an earlier row named is left.

USAGE
    tools/repair_738_thoughts.py [--db PATH] [--apply --expect H,O,W]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "fact.repair_738"
WRITER = "tools.repair_738_thoughts"
LEDGER_SOURCE = "memory"


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


def unfilings(store: Any) -> list[dict[str, Any]]:
    """The thought or heard facts on a person's page, as the series holds them."""
    from mind import pages

    held, _out = pages.membership(pages.series(store))
    kinds = {str(p.get("id") or ""): p for p in pages.all_pages(store)}
    out = []
    for pid in sorted(held):
        page = kinds.get(pid) or {"id": pid}
        if not pages.is_person_page(page):
            continue
        for ref, m in sorted(held[pid].items()):
            if m.get("kind") == pages.K_FACT and m.get("standing") in pages.NOT_ABOUT_A_PERSON:
                out.append({"page": pid, "ref": ref, "standing": m.get("standing"),
                            "text": str(m.get("text") or "")[:160]})
    return out


def worded(store: Any) -> list[dict[str, Any]]:
    """The thought-facts in force worded as his statement with no turn of his cited."""
    from mind import people

    day = time.strftime("%Y-%m-%d", time.gmtime())
    out = []
    for row in store.query("state", where={"key": {"like": "fact.%"}}, order="key"):
        payload = row.get("json")
        if not isinstance(payload, dict) or not people.is_thought(payload):
            continue
        if not people.tool_fact_in_force(payload, date=day) or not payload.get("fact"):
            continue
        if payload.get(people.NOT_HIS_STATEMENT_FIELD):
            continue
        if people.speaks_for_him(store, payload):
            out.append({"key": str(row["key"]), "fact": str(payload.get("fact"))[:200]})
    return out


def repaired(store: Any) -> tuple[set[tuple[str, str]], set[str]]:
    """BRIEF 763 (9): the (page, ref) unfilings and the fact keys an earlier
    repair row named; neither is offered again."""
    pairs: set[tuple[str, str]] = set()
    keys: set[str] = set()
    for r in store.query("ledger", where={"source": LEDGER_SOURCE, "event": EVENT},
                         order="id"):
        body = r.get("json")
        if not isinstance(body, dict) or body.get("event") != EVENT:
            continue
        for pair in body.get("unfiled") or ():
            if isinstance(pair, list) and len(pair) == 2:
                pairs.add((str(pair[0]), str(pair[1])))
        keys.update(str(k) for k in body.get("worded") or ())
    return pairs, keys


def plan(store: Any) -> dict[str, Any]:
    from mind import pages

    pairs, keys = repaired(store)
    rows = [r for r in unfilings(store) if (r["page"], r["ref"]) not in pairs]
    his = [r for r in rows if r["page"] == pages.PRIMARY]
    other = [r for r in rows if r["page"] != pages.PRIMARY]
    words = [w for w in worded(store) if w["key"] not in keys]
    return {"counts": [len(his), len(other), len(words)], "unfile_his": his,
            "unfile_other": other, "worded": words}


def apply(store: Any, *, expect: tuple[int, int, int] | None = None,
          dry: dict[str, Any] | None = None, now: float | None = None) -> dict[str, Any]:
    from mind.common import cas_row

    from mind import pages, people

    now = time.time() if now is None else float(now)
    p = plan(store)
    if dry is not None and p["counts"] != list(dry["counts"]):
        raise SystemExit(f"refused: the store now gives {p['counts']}, the dry run read "
                         f"{list(dry['counts'])}")
    if expect is not None and p["counts"] != list(expect):
        raise SystemExit(f"refused: the store gives {p['counts']}, --expect said "
                         f"{list(expect)}")
    if not any(p["counts"]):
        return {"written": False, **p}
    rows = [*p["unfile_his"], *p["unfile_other"]]
    #: BRIEF 763 (9): THE CHANGES FIRST, then ONE row naming what was done
    #: (a ref skipped is not named), then each mark given the row's id.
    unfiled: list[list[str]] = []
    for pid in dict.fromkeys(r["page"] for r in rows):
        page = pages.load_page(store, pid)
        if page is None:
            continue
        changed = False
        for r in [r for r in rows if r["page"] == pid]:
            if pages.unfile(store, page, r["ref"], why=pages.WHY_NOT_ABOUT_A_PERSON, now=now):
                unfiled.append([r["page"], r["ref"]])
                changed = True
        if changed:
            pages.save_page(store, page, now=now)
    mark = {"at": _iso(now), "by": WRITER,
            "why": "worded as his statement; no turn of his cited (738)"}
    marked: list[str] = []
    for w in p["worded"]:
        def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None or row.get(people.NOT_HIS_STATEMENT_FIELD):
                return None
            return {**row, people.NOT_HIS_STATEMENT_FIELD: mark}

        if cas_row(store, w["key"], change, writer=WRITER) is not None:
            marked.append(w["key"])
    if not unfiled and not marked:
        return {"written": False, "unfiled": 0, "marked": 0, **p}
    by = store.append("ledger", {"source": LEDGER_SOURCE, "json": {
        "event": EVENT, "brief": "738", "at": round(now, 3), "ts": _iso(now),
        "counts": [sum(1 for u in unfiled if u[0] == pages.PRIMARY),
                   sum(1 for u in unfiled if u[0] != pages.PRIMARY), len(marked)],
        "offered": p["counts"], "unfiled": unfiled, "worded": marked,
        "why": "a thought (or heard) fact is no fact about a person; a thought worded "
               "as his statement with no turn of his cited is not his words"}},
        writer=WRITER)
    for key in marked:
        def cite(row: dict[str, Any] | None) -> dict[str, Any] | None:
            got = (row or {}).get(people.NOT_HIS_STATEMENT_FIELD)
            if not isinstance(got, dict) or got.get("by") != WRITER or "ledger" in got:
                return None
            return {**row, people.NOT_HIS_STATEMENT_FIELD: {**got, "ledger": by}}

        cas_row(store, key, cite, writer=WRITER)
    #: The people record's copy of each thought carries the mark at its next
    #: rebuild; the marked words are read through `memory.thought_mark` now.
    return {"written": True, "ledger": by, "unfiled": len(unfiled), "marked": len(marked),
            **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="H,O,W from the dry run; required to apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store)
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry}, indent=1, ensure_ascii=False, default=str))
        return 0
    if not args.expect:
        print("refused: --apply needs --expect H,O,W from the dry run", file=sys.stderr)
        return 2
    h, o, w = (int(x) for x in args.expect.split(","))
    with Store.open(args.db) as store:
        out = apply(store, expect=(h, o, w), dry=dry)
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
