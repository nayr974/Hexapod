#!/usr/bin/env python3
"""bench/11/addendum/decide.py -- the peer's rule, applied to the two arms.

The rule, unchanged from Part F's brief: leave `first_clause_hold` on **only
if** its `eos -> first audio sent` p50 is under 3 s **and** its underruns are
no worse than the continuous arm's. Both halves are read off the arms' own
files rather than retyped: the p50 out of each `measure.md`'s joined chain
rows (clean turns only, task 10's rule), the underruns and chunk counts out of
each `measure.md`'s `ws-speak summary` table, joined rows only.

    python3 bench/11/addendum/decide.py <arm1-dir> <arm2-dir>
"""
from __future__ import annotations

import json
import pathlib
import sys


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    r = max(1, round(q * len(s) + 0.5))
    return s[min(r, len(s)) - 1]


def arm(d: pathlib.Path) -> dict:
    rows = json.loads((d / "chain.json").read_text())
    clean = {r["run_id"] for r in rows
             if r.get("role") == "drive" and r.get("anchor") == "speech_end"
             and r.get("run_id")}
    text = (d / "measure.md").read_text()
    fa, und, chunks, joined = [], 0, 0, 0
    chain = text.split("## The chain, per turn", 1)[1].split("##", 1)[0]
    for line in chain.splitlines():
        if not line.startswith("| r"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if c[0] in clean:
            try:
                fa.append(float(c[8]))
            except ValueError:
                pass
    pi = text.split("## The Pi's playback", 1)[1]
    for line in pi.splitlines():
        if line.startswith("| r") and line.rstrip().endswith("| yes |"):
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            und += int(c[4]); chunks += int(c[6]); joined += 1
    return {"dir": d.name, "n_clean": len(fa),
            "fa_p50": pct(fa, 0.50), "fa_p90": pct(fa, 0.90),
            "underruns": und, "chunks": chunks, "joined": joined,
            "rate": (100.0 * und / chunks) if chunks else None}


def main() -> int:
    a, b = (arm(pathlib.Path(p)) for p in sys.argv[1:3])
    for x in (a, b):
        print(f"{x['dir']}: first audio p50 {x['fa_p50']} / p90 {x['fa_p90']} s "
              f"over {x['n_clean']} clean turns; underruns {x['underruns']} over "
              f"{x['joined']} joined turns, {x['chunks']} chunks, "
              f"{x['rate']:.3f} per 100 chunks")
    under_3 = b["fa_p50"] is not None and b["fa_p50"] < 3.0
    no_worse = b["underruns"] <= a["underruns"]
    print()
    print(f"first-clause-hold first audio p50 < 3 s: {under_3} ({b['fa_p50']})")
    print(f"underruns <= continuous:                 {no_worse} "
          f"({b['underruns']} vs {a['underruns']}; by rate "
          f"{b['rate']:.3f} vs {a['rate']:.3f} per 100 chunks)")
    print()
    print("DECISION: leave BRAIN_DECODE_PACING=first_clause_hold"
          if (under_3 and no_worse) else
          "DECISION: set BRAIN_DECODE_PACING=off and restart once more")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
