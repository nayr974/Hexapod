#!/usr/bin/env python3
"""Brief 942 (b3, decision 393): the catch-up that takes the facts withdrawn
BEFORE migration 0036's trigger (`ledger_recall_fts_withdrawn`) out of
recall's ledger index (`ledger_recall_fts`): for every withdrawal row
(`fact.retracted`/`fact.superseded`), the `remember_fact`/`told_fact` rows of
its key written before it and still held by the index, exactly the rows the
trigger removes for a withdrawal written after it; and the withdrawal rows
themselves still indexed (0036 puts their events on `ledger_recall_never`).

Nothing is deleted from `ledger`: an external-content FTS5 'delete' takes
the row out of the index only. Only a row the index holds is deleted (an
FTS5 MATCH on `fact` with its rowid), so a second run deletes nothing.

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and the counts printed: withdrawal rows, distinct keys withdrawn, index rows
to remove. `--apply` removes them in one transaction; it is REFUSED while
`brain.service` is active. IDEMPOTENT: a second dry run after the apply
shows `to_remove: 0`.

USAGE
    tools/catch_up_942_withdrawn_facts.py [--db PATH]
    tools/catch_up_942_withdrawn_facts.py --apply [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
SOURCES = "('perception', 'integration', 'scheduler', 'memory')"

_WITHDRAWALS = ("SELECT id, json_extract(json, '$.key') FROM ledger "
                f"WHERE source IN {SOURCES} AND json_extract(json, '$.event') "
                "IN ('fact.retracted', 'fact.superseded') "
                "AND json_extract(json, '$.key') IS NOT NULL")
#: The rows the 0036 trigger would have removed, still in the index.
_HELD = ("SELECT DISTINCT l.id, l.json, l.source FROM ledger l JOIN ledger w "
         "ON json_extract(w.json, '$.key') = json_extract(l.json, '$.key') AND l.id < w.id "
         f"WHERE l.source IN {SOURCES} "
         "AND json_extract(l.json, '$.event') IN ('remember_fact', 'told_fact') "
         f"AND w.source IN {SOURCES} "
         "AND json_extract(w.json, '$.event') IN ('fact.retracted', 'fact.superseded') "
         "AND EXISTS (SELECT 1 FROM ledger_recall_fts f "
         "WHERE f.ledger_recall_fts MATCH 'fact' AND f.rowid = l.id) "
         #: And the withdrawal rows themselves, never indexed since 0036.
         "UNION SELECT w.id, w.json, w.source FROM ledger w "
         f"WHERE w.source IN {SOURCES} "
         "AND json_extract(w.json, '$.event') IN ('fact.retracted', 'fact.superseded') "
         "AND EXISTS (SELECT 1 FROM ledger_recall_fts f "
         "WHERE f.ledger_recall_fts MATCH 'fact' AND f.rowid = w.id) ORDER BY 1")


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def plan(conn: Any) -> dict[str, Any]:
    withdrawals = conn.execute(_WITHDRAWALS).fetchall()
    held = [tuple(r) for r in conn.execute(_HELD).fetchall()]
    return {"withdrawal_rows": len(withdrawals),
            "keys_withdrawn": len({str(r[1]) for r in withdrawals}), "rows": held}


def run(db: str, *, apply: bool, active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    if not apply:
        with Store.open_read_only(db) as store:
            got = plan(store._conn)
    else:
        word = active()
        if word not in ("inactive", "failed"):
            raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                             "writes the ledger and would write between this read and "
                             "this write")
        with Store.open(db) as store:
            conn = store._conn
            with store._lock:
                conn.execute("BEGIN")
                try:
                    got = plan(conn)
                    for rid, text, source in got["rows"]:
                        conn.execute("INSERT INTO ledger_recall_fts (ledger_recall_fts, rowid, "
                                     "json, source) VALUES ('delete', ?, ?, ?)",
                                     (rid, text, source))
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
            got["removed"] = len(got["rows"])
    rows = got.pop("rows")
    return {"dry_run": not apply, **got, "to_remove": len(rows)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
