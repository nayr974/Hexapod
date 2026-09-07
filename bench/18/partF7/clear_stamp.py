#!/usr/bin/env python3
"""Clear the nightly stamps that must be re-run for one target date.

Task 18 Part F.7. The night of 2026-09-06 stamped every faculty `success`,
including `becoming`, whose comprehension never came back
(`docs/results/18-mind-slice-2.md` F.3). F2 makes an `ok: false` outcome an
`error` stamp from now on, but **the row already written is still a success**,
so the resume guard would skip becoming for that date for ever. This deletes
the rows that have to be re-run, and nothing else.

Which rows, and why exactly these three:

  * `nightly:becoming@2026-09-06`  -- the failed comprehension itself.
  * `nightly:mood_integrate@...`   -- it ran and returned
    `{"ok": true, "skipped": "no texture and no summary"}`: it did nothing,
    *because* there was no digest. Re-running it is not a re-application.
  * `nightly:episodic@...`         -- the same shape:
    `{"ok": true, "skipped": "digest has no day_summary"}`.

Deliberately NOT cleared: `people`, `rituals`, `intentions`, `concepts`,
`self_intentions`. Each of those ran its whole pass on the night (people saw
two people and seeded a curiosity; intentions made a model call and left one
open). The rules' reason for the stamp is that "integrations are NOT
idempotent -- interest deltas re-apply, mood re-nudges" (2026-06-11), so a
second run of a faculty that already did its work is a change to the store,
not a repair. The cost is recorded instead: for 2026-09-06 those five never
see a digest. `--all-downstream` clears them too, for whoever decides
otherwise.

    uv run python bench/18/partF7/clear_stamp.py                 # print only
    uv run python bench/18/partF7/clear_stamp.py --yes           # delete them

Without `--yes` the store is opened read-only (`mode=ro`) and nothing can be
written. With `--yes` it is one `DELETE` per key, in one transaction, on a
WAL database the brain is still using.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

STORE = "/home/ryan/.local/share/hexapod/hexapod.db"
DATE = "2026-09-06"
#: becoming, plus the two that ran empty for want of its digest.
FACULTIES = ("becoming", "mood_integrate", "episodic")
#: The five that did their own work on the night. Re-running them re-applies
#: integrations the rules say are not idempotent.
DOWNSTREAM = ("people", "rituals", "intentions", "concepts", "self_intentions")


def key(faculty: str, date: str) -> str:
    """`mind.nightly.stamp_name`, repeated so this script imports nothing."""
    return f"nightly:{faculty}@{date}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--date", default=DATE)
    ap.add_argument("--faculties", default=",".join(FACULTIES),
                    help="comma-separated; the default is the three above")
    ap.add_argument("--all-downstream", action="store_true",
                    help="also clear the five that ran their own pass")
    ap.add_argument("--yes", action="store_true", help="actually delete the rows")
    args = ap.parse_args()

    names = [n.strip() for n in args.faculties.split(",") if n.strip()]
    if args.all_downstream:
        names += [n for n in DOWNSTREAM if n not in names]
    keys = [key(n, args.date) for n in names]

    uri = f"file:{args.store}" + ("" if args.yes else "?mode=ro")
    conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = {}
        for k in keys:
            row = conn.execute("SELECT * FROM jobs WHERE key = ?", (k,)).fetchone()
            rows[k] = dict(row) if row else None

        print(f"store {args.store}")
        print(f"date  {args.date}")
        print(f"mode  {'DELETE' if args.yes else 'read-only (no --yes)'}\n")
        for k in keys:
            row = rows[k]
            if row is None:
                print(f"  {k}: NOT PRESENT (nothing to clear)")
                continue
            guards = row.get("after_guards")
            detail = json.loads(guards) if isinstance(guards, str) else (guards or {})
            outcome = (detail or {}).get("outcome") or {}
            print(f"  {k}")
            print(f"    last_status {row.get('last_status')}  "
                  f"start {row.get('last_start')}  end {row.get('last_end')}")
            print(f"    outcome     {json.dumps(outcome)[:300]}")
        present = [k for k in keys if rows[k] is not None]
        if not args.yes:
            print(f"\n{len(present)} row(s) would be deleted. Re-run with --yes.")
            return 0
        with conn:
            for k in present:
                conn.execute("DELETE FROM jobs WHERE key = ?", (k,))
        left = [k for k in present
                if conn.execute("SELECT 1 FROM jobs WHERE key = ?", (k,)).fetchone()]
        print(f"\ndeleted {len(present)} row(s): {', '.join(present)}")
        print("still present after the delete:", left or "none")
        return 1 if left else 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
