#!/usr/bin/env python3
"""A read-only census of the live store: `ledger` rows per source, and turns/runs.

    uv run python bench/14/partF/store_rows.py --label before
    uv run python bench/14/partF/store_rows.py --label after --since <iso> --until <iso>

Part F's hour has to answer "ledger row growth over the hour, rows/hour by
source", which `docs/results/14-mind-slice-1.md` C.2 calls the quiet-job rule's
proof: the four 10 s mind jobs are `quiet` and write no scheduler history, so
the only rows an idle hour may grow are the mind's own (`appraiser`, `route`,
`mood`, `soma`, `taste`, `rhythm`, `intent`) plus whatever the model gateway
writes for the calls those make.

The store is opened `mode=ro` through a URI: this never writes, never migrates
and never takes the write lock off the running brain.
"""

from __future__ import annotations

import argparse
import pathlib
import sqlite3

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def connect() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="")
    ap.add_argument("--since", default=None, help="ISO instant; rows at or after it")
    ap.add_argument("--until", default=None, help="ISO instant; rows at or before it")
    a = ap.parse_args()

    con = connect()
    print(f"# store census ({a.label})")
    print(f"# store: {STORE}")
    if a.since:
        print(f"# window: {a.since} .. {a.until}")
    print()
    print("| table | rows | max id |")
    print("|---|---|---|")
    for table in ("ledger", "turns", "runs", "tool_calls", "state", "entities"):
        n, mx = con.execute(f"SELECT COUNT(*), COALESCE(MAX(id), 0) FROM {table}").fetchone()
        print(f"| {table} | {n} | {mx} |")
    print()
    print("| ledger source | rows, all time |")
    print("|---|---|")
    for src, n in con.execute(
        "SELECT source, COUNT(*) FROM ledger GROUP BY source ORDER BY 2 DESC"
    ):
        print(f"| `{src}` | {n} |")

    if a.since and a.until:
        print()
        print("| ledger source | rows in the window | rows/hour |")
        print("|---|---|---|")
        import datetime as dt

        t0 = dt.datetime.fromisoformat(a.since.replace("Z", "+00:00"))
        t1 = dt.datetime.fromisoformat(a.until.replace("Z", "+00:00"))
        hours = max((t1 - t0).total_seconds() / 3600.0, 1e-9)
        total = 0
        for src, n in con.execute(
            "SELECT source, COUNT(*) FROM ledger WHERE ts >= ? AND ts <= ? "
            "GROUP BY source ORDER BY 2 DESC",
            (a.since, a.until),
        ):
            total += n
            print(f"| `{src}` | {n} | {n / hours:.1f} |")
        print(f"| **all** | **{total}** | **{total / hours:.1f}** |")
        print()
        for table, col in (("turns", "ts"), ("runs", "ts"), ("tool_calls", "ts")):
            n = con.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {col} >= ? AND {col} <= ?",
                (a.since, a.until),
            ).fetchone()[0]
            print(f"- `{table}` rows in the window: **{n}**")
        print(f"- window length: {hours * 3600:.0f} s ({hours:.3f} h)")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
