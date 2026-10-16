"""C4: the cache-granularity check. The one control that isolates block size
at ZERO request cost.

It is an aggregation over rows the suite writes anyway, so it costs no POST.

The instrument
--------------
Invariant 1's cache-granularity reading: the GCD of the NON-ZERO
`cached_tokens` values. The live engine's attention block is 1,600 tokens
(`bench/69/gx10-1/manifest.md:25`, `interface.py:915`; the brain's own
`/health` reports `engine_verification.block = 1600, block_agrees = true`).
The candidate's boot forces **2,960** (`194c-boot.log:84`, `interface.py:1051`
"Setting attention block size to 2960 tokens to ensure that attention page
size is >= mamba page size", and `:169` "kv lcm block sizes 2960").

THE FALSIFIABLE PREDICTION, fixed before the arm runs
-----------------------------------------------------
Over the candidate arm's own rows: the GCD of non-zero `cached_tokens` must be
**2960**, and every non-zero value must satisfy `% 2960 == 0`.

  * **1600** means the engine is NOT using the block it printed.
  * **16 or 4** means the prefix-hash granularity is not the attention block,
    and the whole prefix-alignment story changes.
  * anything else is a third thing and is reported as itself.

WHICH ROWS -- and this is a correction to the design doc
--------------------------------------------------------
The design doc's C4 cites the live control as "n=353 non-zero `cached_tokens`
rows over 7 days, GCD exactly 1600" from the production `runs` table. That
figure is real but it is **confounded as a measurement of the engine's block**:
the brain pads its sealed prefix to `BRAIN_PREFIX_BLOCK`, which is pinned to
**1600** by env (`/health`: `prefix_block = {tokens: 1600, source: "env"}`), so
multiples of 1600 in production can come from the brain's padding and not only
from the engine's allocation unit. An instrument whose subject appears on both
sides cannot separate them.

The BENCH rows have no brain in the path at all -- the bodies are task 60's
frozen bodies, byte-identical (R1), with no prefix padding -- so the bench-row
GCD is the unconfounded reading. It exists for the live engine already:

    bench/60/gx10-1/baseline/rows.json  144 rows, 142 non-zero, 5 distinct,
                                        GCD 1600, 0 violations of %1600
    bench/60/gx10-1/current/rows.json   144 rows, 142 non-zero, 2 distinct,
                                        GCD 1600, 0 violations of %1600
                                        (measured 2026-10-16)

So stage 4 reads C4 off L1, B1 and L2's own `rows.json`, and the production
census is reported beside them as a separate, differently-confounded figure.

Empty is not zero
-----------------
`cached_tokens` has three states in these rows and they are counted
separately: a non-zero integer, a measured **0** (two per arm in task 60's
retained runs -- the first touch of a fresh namespace), and **absent/None**
(the usage block did not carry it, which excludes the row under the keep rule
and must never be folded into the zeros).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
from pathlib import Path

PREDICTED_CANDIDATE_BLOCK = 2960
LIVE_BLOCK = 1600


def census(values: list) -> dict:
    nonzero = [v for v in values if isinstance(v, int) and not isinstance(v, bool) and v > 0]
    zeros = [v for v in values if isinstance(v, int) and not isinstance(v, bool) and v == 0]
    absent = [v for v in values if v is None]
    other = [v for v in values if not isinstance(v, int) or isinstance(v, bool)]
    other = [v for v in other if v is not None]
    gcd = 0
    for value in nonzero:
        gcd = math.gcd(gcd, value)
    return {
        "n_values": len(values),
        "n_nonzero": len(nonzero),
        "n_measured_zero": len(zeros),
        "n_absent_none": len(absent),
        "n_non_integer": len(other),
        "distinct_nonzero": sorted(set(nonzero)),
        "n_distinct_nonzero": len(set(nonzero)),
        "gcd": gcd if nonzero else None,
        "violations_mod_1600": sum(1 for v in nonzero if v % LIVE_BLOCK),
        "violations_mod_2960": sum(1 for v in nonzero if v % PREDICTED_CANDIDATE_BLOCK),
    }


def verdict(result: dict) -> str:
    if result["n_nonzero"] == 0:
        return ("UNDECIDED: no non-zero cached_tokens at all. That is ABSENT, "
                "not a GCD of 0 -- the arm hit no prefix cache and C4 says nothing.")
    gcd = result["gcd"]
    if gcd == PREDICTED_CANDIDATE_BLOCK and result["violations_mod_2960"] == 0:
        return f"PREDICTION HELD: GCD {gcd}, every non-zero value % 2960 == 0."
    if gcd == LIVE_BLOCK and result["violations_mod_1600"] == 0:
        return (f"GCD {gcd} == the LIVE block. On a candidate arm this means "
                "THE ENGINE IS NOT USING THE BLOCK IT PRINTED (2960).")
    if gcd in (4, 16):
        return (f"GCD {gcd}: the prefix-hash granularity is not the attention "
                "block. The whole prefix-alignment story changes; do not "
                "report a block-size signature.")
    return (f"GCD {gcd}: a third thing. 2960-violations "
            f"{result['violations_mod_2960']}, 1600-violations "
            f"{result['violations_mod_1600']}. Report it as itself.")


def from_rows(path: Path) -> dict:
    rows = json.loads(path.read_text())
    out = census([r.get("cached_tokens") for r in rows])
    out["source"] = str(path)
    out["source_kind"] = "bench rows.json (no brain in the path; unconfounded)"
    out["n_rows"] = len(rows)
    by_kind: dict[str, int] = {}
    for row in rows:
        by_kind[row.get("kind", "?")] = by_kind.get(row.get("kind", "?"), 0) + 1
    out["rows_by_kind"] = by_kind
    kept = sum(1 for r in rows if not r.get("exclusions"))
    out["rows_with_no_exclusions"] = kept
    return out


def from_db(db: str, days: int) -> dict:
    query = (
        "SELECT json_extract(usage,'$.prompt_tokens_details.cached_tokens') "
        "FROM runs WHERE ts >= date('now', ?)"
    )
    with sqlite3.connect(db, uri=True, timeout=5) as conn:
        columns = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
        # Read the path AT THE WRITER, not from a guess: find the column that
        # actually holds cached_tokens and say which one it was.
        candidates = [c for c in ("cached_tokens", "usage", "metrics") if c in columns]
        values: list = []
        used = None
        if "cached_tokens" in columns:
            used = "runs.cached_tokens"
            values = [r[0] for r in conn.execute(
                f"SELECT cached_tokens FROM runs WHERE ts >= date('now','-{days} day')")]
        elif "usage" in columns:
            used = "json_extract(runs.usage,'$.prompt_tokens_details.cached_tokens')"
            values = [r[0] for r in conn.execute(query, (f"-{days} day",))]
    out = census(values)
    out["source"] = db
    out["source_kind"] = (
        "production runs table -- CONFOUNDED as a block reading: the brain "
        "pads its sealed prefix to BRAIN_PREFIX_BLOCK (1600 by env), so "
        "multiples of 1600 here may be the brain's padding, not the engine's "
        "block. Reported beside the bench rows, never instead of them."
    )
    out["column_used"] = used
    out["columns_considered"] = candidates
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=Path, action="append", default=[],
                        help="an arm's rows.json; repeatable (L1, B1, L2)")
    parser.add_argument("--db", default="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro")
    parser.add_argument("--db-days", type=int, default=7)
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    print("### MARKER C4 block-size signature: GCD of non-zero cached_tokens")
    print(f"  live block {LIVE_BLOCK}   candidate predicted block {PREDICTED_CANDIDATE_BLOCK}")
    results = []
    for path in args.rows:
        if not path.exists():
            print(f"  {path}: ABSENT -- no file. Not a zero.")
            results.append({"source": str(path), "ABSENT": True})
            continue
        result = from_rows(path)
        results.append(result)
        print()
        print(f"  {path}")
        print(f"    rows {result['n_rows']}  by kind {result['rows_by_kind']}")
        print(f"    cached_tokens: non-zero {result['n_nonzero']}, "
              f"measured-zero {result['n_measured_zero']}, "
              f"ABSENT/None {result['n_absent_none']}, "
              f"non-integer {result['n_non_integer']}")
        print(f"    distinct non-zero ({result['n_distinct_nonzero']}): "
              f"{result['distinct_nonzero']}")
        print(f"    GCD {result['gcd']}   %1600 violations "
              f"{result['violations_mod_1600']}   %2960 violations "
              f"{result['violations_mod_2960']}")
        print(f"    VERDICT {verdict(result)}")

    if not args.no_db:
        print()
        try:
            result = from_db(args.db, args.db_days)
            results.append(result)
            print(f"  production runs, last {args.db_days} days  [{result['column_used']}]")
            print(f"    non-zero {result['n_nonzero']}, measured-zero "
                  f"{result['n_measured_zero']}, ABSENT/None {result['n_absent_none']}")
            print(f"    distinct non-zero {result['n_distinct_nonzero']}, "
                  f"GCD {result['gcd']}, %1600 violations "
                  f"{result['violations_mod_1600']}")
            print(f"    NOTE {result['source_kind']}")
        except Exception as exc:
            print(f"  production census UNREADABLE: {type(exc).__name__}: {exc}")
            print("  (that is ABSENT, not a zero)")

    if args.json_out:
        args.json_out.write_text(json.dumps(results, indent=2) + "\n")
        print(f"\n  wrote {args.json_out} ({args.json_out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
