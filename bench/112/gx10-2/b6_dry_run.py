"""Task 112 B.6: migration 0016's DRY RUN, for gx10-1 to read mincore against.

    .venv/bin/python bench/112/gx10-2/b6_dry_run.py /path/to/hexapod.db [workdir]

WHAT IT DOES AND DOES NOT DO. It copies the live store with `.backup` (a byte copy
of an open WAL database is not guaranteed consistent), builds the index on the
COPY, and prints each plan before and after. It never writes the live store and
reads it only to copy it. The real apply is gx10-1's, afterwards, with these
numbers in hand.

WHY PYTHON AND NOT A SHELL SCRIPT, and this is a correction to my first version:
the plan depends on the QUERY, and the two things that changed it here were the
SELECT LIST and nothing else. With `id, ts, json` selected -- which is what the
series actually selects -- the index cannot be covering, because the payload has
to come off the row; selecting `id` alone reads COVERING and is a plan the
application never gets. A dry run that prints a plan for a query the caller does
not make is a dry run reporting the wrong thing, so this one issues the series'
own SQL with bound parameters through the same driver.

THE PAGE-CACHE QUESTION IS WHAT THE mincore READ IS FOR. The index is about
20 MB -- `source`, the event string and a rowid per row, never the payload -- two
orders below the writes the page-cache rule came from. gx10-1 reads mincore on
the engine's shard before and after THIS run, and that number decides whether the
real apply needs an announced outage or can go at any quiet moment. Nothing here
decides that from the other box.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sqlite3
import sys
import time

#: The series' own query, verbatim in shape: the select list is what decides
#: whether an index can cover, so it is not simplified for the dry run.
FILTERED = ("SELECT id, ts, json FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?")
CONTROL = "SELECT id, ts, json FROM ledger WHERE source = ? ORDER BY id DESC LIMIT ?"
#: The shape every PRODUCTION ledger reader uses -- `mind/people.py:243,291`,
#: `mind/episodic.py:266` and the console's own source-only scans: a `source`
#: filter with an explicit `order="id desc"` and a limit. Listed separately from
#: CONTROL, though the text is the same, because it is the query nobody wants
#: slower and the one `source` now leads two indexes for.
#:
#: NOT the quiet gate. Its clauses read `runs` -- no non-terminal run in the
#: window, no engine-side ERROR run since the serve line -- plus two HTTP probes,
#: and 0016 indexes `ledger` only, so it cannot reach the gate. gx10-1 asked for
#: the gate's plan; the gate has no ledger query to plan.
PRODUCTION_READER = CONTROL
SCAN = 8_001
MIG = (pathlib.Path(__file__).resolve().parents[3]
       / "brain/src/brain/store/migrations/0016_ledger_event_index.sql")


def plan(db: sqlite3.Connection, sql: str, params: tuple) -> str:
    return " | ".join(r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql, params))


def timed(db: sqlite3.Connection, sql: str, params: tuple) -> tuple[int, float]:
    t0 = time.perf_counter()
    n = len(db.execute(sql, params).fetchall())
    return n, (time.perf_counter() - t0) * 1000.0


def report(db: sqlite3.Connection, when: str) -> None:
    for label, sql, params in (
        ("the series' filtered query ", FILTERED, ("gateway", "turn_marks", SCAN)),
        ("the control, source only  ", CONTROL, ("gateway", SCAN)),
        #: gx10-1's addition: `source` now leads two indexes, so the query every
        #: production reader makes is planned here too, before and after.
        ("a production ledger reader", PRODUCTION_READER, ("perception", SCAN)),
    ):
        n, ms = timed(db, sql, params)
        print(f"  {when:6} {label}")
        print(f"         plan: {plan(db, sql, params)}")
        print(f"         rows: {n}   {ms:.1f} ms")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    store = pathlib.Path(argv[1])
    work = pathlib.Path(argv[2] if len(argv) > 2 else "/dev/shm/b6-dry-run")
    if not store.is_file():
        print(f"cannot read {store}", file=sys.stderr)
        return 2
    if not MIG.is_file():
        print(f"cannot read {MIG}", file=sys.stderr)
        return 2

    work.mkdir(parents=True, exist_ok=True)
    copy = work / "copy.db"
    print(f"== source {store} ({store.stat().st_size / 1e6:.0f} MB)")
    print(f"== copy   {copy}")
    print(f"   on {shutil.disk_usage(work) and os.statvfs(work).f_bsize and work}"
          f" -- /dev/shm by default, so the COPY is not a write to the NVMe")
    src = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    dst = sqlite3.connect(copy)
    src.backup(dst)
    src.close()
    dst.close()

    db = sqlite3.connect(copy)
    rows = db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
    before = copy.stat().st_size
    print(f"== ledger rows {rows:,}, copy {before / 1e6:.0f} MB\n")
    report(db, "BEFORE")

    print(f"\n== applying {MIG.name} to the COPY")
    t0 = time.perf_counter()
    db.executescript(MIG.read_text())
    db.execute("ANALYZE")
    db.commit()
    took = time.perf_counter() - t0
    after = copy.stat().st_size
    print(f"   {took:.2f} s; file {before / 1e6:.0f} -> {after / 1e6:.0f} MB "
          f"(index +{(after - before) / 1e6:.0f} MB)\n")
    report(db, "AFTER")
    db.close()

    print(f"\n== the copy is left at {copy} for inspection. Remove it with:")
    print(f"   rm -f {copy} {copy}-wal {copy}-shm && rmdir {work}")
    print("== and the real apply is gx10-1's, after its mincore read.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
