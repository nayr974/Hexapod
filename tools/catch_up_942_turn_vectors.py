#!/usr/bin/env python3
"""Brief 942 (b2, decision 393): the catch-up that fills
`turn_vectors_standing` (migration 0035) with the STANDING turns' vectors
already in `embeddings`, for the turns embedded before the vector's writer
(`recall.write_embeddings_for` -> `Store.stand_turn_vector`) kept it.

Recall's vec0 fallback (`recall._standing_nearest`) searches the side table
and reads `embeddings` only while the side table is empty, so run this
between the brain's stop and its start. Nothing is deleted from
`embeddings` or `turns`; a side-table row whose turn has since been
superseded is removed (the mark removes it too).

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and the counts printed: turn vectors in `embeddings`, standing and
superseded, side rows held, to add, to remove. `--apply` opens the store
(migrating it to 0035 if it is not), adds every missing standing row
(the newest `embeddings` row per turn) and removes every superseded one; it
is REFUSED while `brain.service` is active. IDEMPOTENT: a second dry run
after the apply shows `to_add: 0` and `to_remove: 0`.

USAGE
    tools/catch_up_942_turn_vectors.py [--db PATH]
    tools/catch_up_942_turn_vectors.py --apply [--db PATH]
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
SIDE = "turn_vectors_standing"
WRITER = "tools.catch_up_942_turn_vectors"

#: The newest `embeddings` row of each standing turn.
_WANT = ('SELECT max(e.id) AS eid, e.source_id AS tid FROM embeddings e '
         'JOIN turns t ON t.id = e.source_id '
         "WHERE e.source_table = 'turns' AND t.superseded_by IS NULL "
         'GROUP BY e.source_id')


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def plan(conn: Any) -> dict[str, Any]:
    """What the side table should hold beside what it holds."""
    vectors = conn.execute("SELECT count(*) FROM embeddings "
                           "WHERE source_table = 'turns'").fetchone()[0]
    dead_vectors = conn.execute(
        "SELECT count(*) FROM embeddings e JOIN turns t ON t.id = e.source_id "
        "WHERE e.source_table = 'turns' AND t.superseded_by IS NOT NULL").fetchone()[0]
    want = {int(tid): int(eid) for eid, tid in conn.execute(_WANT).fetchall()}
    try:
        held = {int(r[0]) for r in conn.execute(f"SELECT id FROM {SIDE}").fetchall()}
        absent = False
    except sqlite3.OperationalError:
        held, absent = set(), True
    add = sorted(set(want) - held)
    remove = sorted(held - set(want))
    return {"turn_vectors": vectors, "superseded_vectors": dead_vectors,
            "standing_turns_with_a_vector": len(want), "side_rows": len(held),
            "side_table_absent": absent, "add": [(t, want[t]) for t in add],
            "remove": remove}


def run(db: str, *, apply: bool, active: Any = brain_active) -> dict[str, Any]:
    from brain.store import Store

    if not apply:
        with Store.open_read_only(db) as store:
            got = plan(store._conn)
    else:
        word = active()
        if word not in ("inactive", "failed"):
            raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                             "writes turn vectors and would write between this read and "
                             "this write")
        with Store.open(db) as store:
            conn = store._conn
            got = plan(conn)
            with store._lock:
                conn.execute("BEGIN")
                try:
                    for tid in got["remove"]:
                        conn.execute(f"DELETE FROM {SIDE} WHERE id = ?", (tid,))
                    for tid, eid in got["add"]:
                        conn.execute(
                            f"INSERT INTO {SIDE} (id, embedding, source_table, source_id, "
                            "text, ts, writer) SELECT ?, embedding, 'turns', ?, text, ts, ? "
                            "FROM embeddings WHERE id = ?", (tid, tid, WRITER, eid))
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
            got["added"], got["removed"] = len(got["add"]), len(got["remove"])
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
