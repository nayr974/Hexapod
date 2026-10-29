#!/usr/bin/env python3
"""Brief 291 step 4: the after-table over Ryan's turns on the decision-116 boot.

Reads the per-reply CSV `bench/291/legs.py` writes (one row per turn of his,
every stamp and every leg) and prints the table with the EXCLUSIONS applied by
RUN ID, printing the excluded rows and their reason rather than dropping them
silently. A median over an excluded row is printed too, as the control, so the
effect of the exclusion is visible and not asserted.

Three populations are printed for every leg:
  ALL      every turn of his in the window (the denominator)
  CLEAN    the headline: the phantom and the two 60 s-cap turns removed
  EXCLUDED what was taken out, row by row

Per-source breakdown is printed for every population (CLAUDE.md: a population
about his turns prints it; `role='user'` alone is not him).
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys

LEGS = [
    ("L1 first token -> first clause done", "L1"),
    ("L2 first clause -> TTS request", "L2"),
    ("L3 TTS request -> TTS first byte", "L3"),
    ("L4 TTS first byte -> first chunk whole", "L4"),
    ("L5 first chunk -> first frame on socket", "L5"),
    ("L6 first frame -> first audible frame", "L6"),
    ("TOTAL first token -> first audible", "TOTAL"),
]
EXTRA = ["audio.start minus first frame (ms)", "buffered_at_start_ms",
         "filler_ahead_ms", "clause_chars"]


def stats(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    p95 = vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))]
    return len(vals), statistics.median(vals), p95, vals[0], vals[-1]


def fnum(r, key):
    v = r.get(key)
    if v in (None, ""):
        return None
    return float(v)


def table(label, rows):
    print(f"\n## {label}   (turns = {len(rows)})")
    src = {}
    for r in rows:
        src[r["source"]] = src.get(r["source"], 0) + 1
    print("   per source: " + (", ".join(f"{k}={v}" for k, v in sorted(src.items())) or "NONE"))
    print(f"   {'leg':46s} {'n':>3s} {'median':>9s} {'p95':>9s} {'min':>8s} {'max':>8s}")
    for col, _short in LEGS:
        s = stats(fnum(r, col) for r in rows)
        if s is None:
            print(f"   {col:46s} {0:>3d}    ABSENT (no row carried this leg)")
            continue
        n, med, p95, lo, hi = s
        print(f"   {col:46s} {n:>3d} {med:9.1f} {p95:9.1f} {lo:8.1f} {hi:8.1f}")
    for col in EXTRA:
        s = stats(fnum(r, col) for r in rows)
        if s is None:
            print(f"   {col:46s} {0:>3d}    ABSENT")
            continue
        n, med, p95, lo, hi = s
        print(f"   {col:46s} {n:>3d} {med:9.1f} {p95:9.1f} {lo:8.1f} {hi:8.1f}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--exclude", action="append", default=[],
                    metavar="RUN_ID=reason", help="a run id to exclude and why")
    a = ap.parse_args()
    excl = {}
    for item in a.exclude:
        rid, _, why = item.partition("=")
        excl[rid] = why
    rows = list(csv.DictReader(open(a.csv)))
    print(f"# csv {a.csv}")
    print(f"# his turns in the window: {len(rows)}")
    boots = sorted({r["boot"] for r in rows})
    print(f"# boots represented: {boots}  (one boot or the table is not cut right)")
    kept = [r for r in rows if r["run_id"] not in excl]
    gone = [r for r in rows if r["run_id"] in excl]
    print("\n# EXCLUDED, row by row, with the reason:")
    for r in gone:
        legs = ", ".join(
            f"{s}={r[c] or 'ABSENT'}" for c, s in LEGS if c in r)
        print(f"#   {r['turn_ts']}  {r['run_id']}  {excl[r['run_id']]}")
        print(f"#       {legs}")
    table("CLEAN -- the headline population", kept)
    table("ALL his turns in the window (control, includes the excluded)", rows)
    if gone:
        table("EXCLUDED only (printed so the exclusion's effect is visible)", gone)
    return 0


if __name__ == "__main__":
    sys.exit(main())
