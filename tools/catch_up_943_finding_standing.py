#!/usr/bin/env python3
"""Brief 943 (c1, decision 393): the catch-up that makes the standing
findings' indexes (`standing_finding_fts`, `standing_finding_vectors`,
migration 0037) hold exactly the findings that stand, for the findings
withdrawn before their four writers told the store (`Store.settle_findings`).

Migration 0037 fills both with EVERY finding (so the reader returns what it
returned before); this takes the withdrawn ones out (a retracted goal or goal
finding, a retired or archived question, a page forgotten on request: the one
rule, `brain.context.findings.standing`) and puts in any standing one
missing. Nothing is deleted from `ledger`, `finding_fts` or
`finding_vectors`. Run it between the brain's stop and its start.

The default is a DRY RUN: the store opened READ-ONLY and the counts printed.
`--apply` opens the store (migrating it to 0037 if it is not), removes and
adds; it is REFUSED while `brain.service` is active. IDEMPOTENT: a second dry
run after the apply shows `to_add: 0` and `to_remove: 0`.

USAGE
    tools/catch_up_943_finding_standing.py [--db PATH]
    tools/catch_up_943_finding_standing.py --apply [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
WRITER = "tools.catch_up_943_finding_standing"


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def _ids(store: Any, sql: str) -> set[int]:
    try:
        return {int(r[0]) for r in store.read_sql(sql)}
    except sqlite3.OperationalError:
        return set()


def plan(store: Any) -> dict[str, Any]:
    """What the standing indexes should hold beside what they hold."""
    from brain.context import findings

    words = _ids(store, "SELECT rowid FROM finding_fts")
    vectors = _ids(store, "SELECT DISTINCT source_id FROM finding_vectors "
                          "WHERE source_table = 'ledger'")
    alive = findings.standing(store, words | vectors)
    held_words = _ids(store, "SELECT rowid FROM standing_finding_fts")
    held_vectors = _ids(store, "SELECT id FROM standing_finding_vectors")
    want_words, want_vectors = words & alive, vectors & alive
    add = (want_words - held_words) | (want_vectors - held_vectors)
    remove = (held_words - want_words) | (held_vectors - want_vectors)
    return {"findings": len(words | vectors), "standing": len(alive),
            "withdrawn": len((words | vectors) - alive),
            "standing_words_held": len(held_words), "standing_vectors_held": len(held_vectors),
            "add": sorted(add), "remove": sorted(remove)}


def run(db: str, *, apply: bool, active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    if not apply:
        with Store.open_read_only(db) as store:
            got = plan(store)
    else:
        word = active()
        if word not in ("inactive", "failed"):
            raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                             "writes findings and would write between this read and this "
                             "write")
        with Store.open(db) as store:
            got = plan(store)
            got["removed"] = store.drop_findings(got["remove"])
            got["added"] = store.stand_findings(got["add"], writer=WRITER)
    add, remove = got.pop("add"), got.pop("remove")
    return {"dry_run": not apply, **got, "to_add": len(add), "to_remove": len(remove)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
