#!/usr/bin/env python3
"""249 step 2: the two frozen nightly legs, dry run and repair.

RUN WITH `--dry-run` FIRST, ALWAYS. The write arm is reached only with
`--state <name>` AND `--apply`, and refuses unless the live row count equals
the dry run's.

Why this file exists rather than two `UPDATE` statements: `attempts_of`'s own
docstring forbids a repair from printing `attempts: 0` for a leg whose key is
ABSENT, because that 0 is the function's default and not a reading. So every
print here carries the key's PRESENCE beside its value, and the row the repair
would write is composed by importing the production reader rather than by
re-spelling its arithmetic.

NEVER `Store.open`: the live brain holds the write lock. Reads go through a
`mode=ro` URI; the one write path takes an explicit busy timeout and reports
it, and fails rather than retrying blind.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys

DB = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
RO_URI = f"file:{DB}?mode=ro"
RW_URI = f"file:{DB}"
BUSY_TIMEOUT_MS = 5000

#: Named LITERALLY, never matched by pattern. These two keys are the whole
#: population of this repair; a `LIKE` here would be a crossing.
LEGS = ("nightly:becoming@2026-09-28", "nightly:people@2026-09-12")

WRITER = "mind.nightly.repair249"


def _mind():
    """Import the production module and ASSERT which file answered."""
    import mind.nightly as n
    print(f"mind.nightly.__file__ = {n.__file__}")
    assert "/mind/src/mind/nightly.py" in n.__file__, n.__file__
    print(f"  RETRY_MAX_ATTEMPTS   = {n.RETRY_MAX_ATTEMPTS}")
    print(f"  RETRY_LOOKBACK_DAYS  = {n.RETRY_LOOKBACK_DAYS}")
    print(f"  ABANDON_LOOKBACK_DAYS= {n.ABANDON_LOOKBACK_DAYS}")
    print(f"  STATUS[ABANDONED]    = {n.STATUS[n.ABANDONED]!r}")
    return n


def read_leg(conn: sqlite3.Connection, key: str) -> dict | None:
    cur = conn.execute(
        "select key, ts, updated_at, writer, schedule, misfire_policy, "
        "after_guards, last_start, last_end, last_status, running_pid, "
        "wall_cap_s from jobs where key = ?", (key,))
    row = cur.fetchone()
    if row is None:
        return None
    cols = [d[0] for d in cur.description]
    out = dict(zip(cols, row))
    out["after_guards"] = json.loads(out["after_guards"] or "{}")
    return out


def presence_print(key: str, row: dict | None, n) -> None:
    """Every key's PRESENCE beside its value. ABSENT IS NOT 0."""
    print(f"\n--- {key} ---")
    if row is None:
        print("  ROW: ABSENT (no such jobs key) -- this repair has no subject")
        return
    print(f"  ROW: PRESENT   last_status={row['last_status']!r}  "
          f"ts={row['ts']}  updated_at={row['updated_at']}  writer={row['writer']}")
    guards = row["after_guards"]
    for name in ("attempts", "abandoned_after", "abandoned_reason",
                 "state", "target_date", "cadence", "faculty"):
        if name in guards:
            print(f"  after_guards.{name:<16} PRESENT  value={guards[name]!r}")
        else:
            print(f"  after_guards.{name:<16} ABSENT   (no key; NOT 0, NOT None)")
    print(f"  attempts_of(row) -> {n.attempts_of(row)}"
          f"   <-- the FUNCTION'S READING; it is the DEFAULT when the key is ABSENT")
    print(f"  retryable-by-attempts? {n.attempts_of(row)} < {n.RETRY_MAX_ATTEMPTS}"
          f" = {n.attempts_of(row) < n.RETRY_MAX_ATTEMPTS}")


def proposed(row: dict, state: str, n) -> dict:
    """The EXACT column set this repair would hand `jobs`, by state name.

    `Store.set` writes only the columns named, plus `updated_at` and `writer`,
    so this dict IS the diff.
    """
    guards = dict(row["after_guards"])
    status_before = row["last_status"]
    if state == "abandoned-production":
        #: Byte-for-byte what `abandon_exhausted` writes, so the repaired row
        #: is indistinguishable from one the production walk retired. Note
        #: `abandoned_after` is `attempts_of(row)` = 0 on these two legs: the
        #: DEFAULT, written as though it were a count.
        guards["abandoned_after"] = n.attempts_of(row)
        guards["abandoned_reason"] = (
            f"owed for {n.RETRY_MAX_ATTEMPTS} attempts and never completed; "
            f"last status {status_before}")
    elif state == "abandoned-with-attempts":
        #: The brief's wording ("retired as `abandoned` with `attempts`
        #: written"). Differs from production in one field: `attempts` is
        #: written so the row is self-consistent with having been retired at
        #: the ceiling, and `abandoned_after` reads it instead of the default.
        guards["attempts"] = n.RETRY_MAX_ATTEMPTS
        guards["abandoned_after"] = n.RETRY_MAX_ATTEMPTS
        guards["abandoned_reason"] = (
            f"retired by the 249 step 2 data repair; frozen at "
            f"{status_before} outside every retry and abandon walk "
            f"({n.RETRY_LOOKBACK_DAYS}/{n.ABANDON_LOOKBACK_DAYS} days) and "
            f"never offered; attempts written because the key was ABSENT")
    else:
        raise SystemExit(f"unknown --state {state!r}")
    return {"after_guards": json.dumps(guards, sort_keys=True),
            "last_status": n.STATUS[n.ABANDONED]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--state", choices=("abandoned-production",
                                        "abandoned-with-attempts"))
    args = ap.parse_args()
    print(f"argv = {sys.argv}")
    print(f"db   = {DB}")
    if not args.dry_run and not args.apply:
        raise SystemExit("pass --dry-run or --apply")

    n = _mind()
    ro = sqlite3.connect(RO_URI, uri=True)
    rows = {k: read_leg(ro, k) for k in LEGS}
    for k in LEGS:
        presence_print(k, rows[k], n)

    dry_count = sum(1 for r in rows.values() if r is not None)
    print(f"\nDRY RUN COUNT (rows this repair would touch) = {dry_count}"
          f"  of {len(LEGS)} named keys")

    if args.state is None:
        print("\nNO --state GIVEN: no row shown, and nothing written.")
        print("The target state is the design owner's to name; see results 249")
        print("section on step 2. A data repair to a state nobody specified is")
        print("not a repair.")
        ro.close()
        return 0

    for k in LEGS:
        if rows[k] is None:
            continue
        print(f"\n=== WOULD WRITE to {k} (state={args.state}) ===")
        for col, val in proposed(rows[k], args.state, n).items():
            print(f"  {col} = {val}")
        print(f"  (+ updated_at = <now>, writer = {WRITER!r}; every other "
              f"column untouched -- Store.set semantics)")

    if not args.apply:
        print("\nDRY RUN ONLY. Nothing written. The target's mtime is the proof:")
        print(f"  mtime = {os.stat(DB).st_mtime_ns}")
        ro.close()
        return 0

    #: ---- the write arm ----------------------------------------------------
    rw = sqlite3.connect(RW_URI, uri=True, timeout=BUSY_TIMEOUT_MS / 1000.0)
    rw.execute(f"pragma busy_timeout = {BUSY_TIMEOUT_MS}")
    got = rw.execute("pragma busy_timeout").fetchone()[0]
    print(f"\nbusy_timeout requested {BUSY_TIMEOUT_MS} ms, reported {got} ms")
    #: THE REFUSING INVARIANT, inside the script and not in prose: the live
    #: count is re-read on the WRITE connection at the moment of acting, and
    #: must equal the dry run's. A row that changed under us is a stop.
    live = rw.execute(
        "select count(*) from jobs where key in (?, ?)", LEGS).fetchone()[0]
    if live != dry_count:
        rw.close()
        raise SystemExit(f"REFUSED: live count {live} != dry-run count {dry_count}")
    for k in LEGS:
        before = read_leg(rw, k)
        if before is None:
            raise SystemExit(f"REFUSED: {k} vanished between the two reads")
        if before["last_status"] == n.STATUS[n.ABANDONED]:
            raise SystemExit(f"REFUSED: {k} is already abandoned; nothing to do")
    print(f"INVARIANT HELD: live {live} == dry run {dry_count}")

    try:
        with rw:
            for k in LEGS:
                cols = proposed(rows[k], args.state, n)
                sets = ", ".join(f"{c} = ?" for c in cols)
                rw.execute(
                    f"update jobs set {sets}, updated_at = "
                    f"strftime('%Y-%m-%dT%H:%M:%fZ','now'), writer = ? "
                    f"where key = ?",
                    (*cols.values(), WRITER, k))
                print(f"WROTE {k}")
    except sqlite3.OperationalError as exc:
        rw.close()
        raise SystemExit(f"STOP: the write could not be taken cleanly: {exc}")

    print("\n=== READ BACK, by the same literal keys ===")
    for k in LEGS:
        after = read_leg(rw, k)
        b = rows[k]
        print(f"\n--- {k} ---")
        print(f"  last_status   BEFORE {b['last_status']!r}  AFTER {after['last_status']!r}")
        for name in ("attempts", "abandoned_after", "abandoned_reason"):
            bp = "PRESENT " + repr(b["after_guards"][name]) if name in b["after_guards"] else "ABSENT"
            ap_ = "PRESENT " + repr(after["after_guards"][name]) if name in after["after_guards"] else "ABSENT"
            print(f"  after_guards.{name:<16} BEFORE {bp}   AFTER {ap_}")
        print(f"  updated_at    BEFORE {b['updated_at']}  AFTER {after['updated_at']}")
        print(f"  writer        BEFORE {b['writer']}  AFTER {after['writer']}")
    rw.close()
    ro.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
