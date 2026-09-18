#!/usr/bin/env python3
"""For every measured run, count the perception ledger rows written inside that
run's own window (ISO string cutoffs, read-only) and put them beside the run's
tok/s.  If perception is the load, its activity should predict the rate."""
import json, os, sqlite3, statistics

BASE = os.path.dirname(os.path.abspath(__file__))
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
runs = json.load(open(os.path.join(BASE, "analysis.json")))["runs"]
con = sqlite3.connect(DB, uri=True)
Q = ("SELECT count(*) FROM ledger WHERE source='perception' "
     "AND ts >= ? AND ts <= ?")

rows = []
for r in runs:
    n = con.execute(Q, (r["t0"], r["t1"])).fetchone()[0]
    dur = None
    rows.append({**r, "perception_rows": n})
con.close()

L = ["Query for every count below:",
     "    SELECT count(*) FROM ledger WHERE source='perception' AND ts >= '<t0>' AND ts <= '<t1>'",
     "    on file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro (ISO string cutoffs, no datetime('now'))",
     "",
     "| phase | workload | window | perception state | rows in window | tok/s |",
     "|---|---|---|---|---:|---:|"]
for r in sorted(rows, key=lambda x: x["t0"]):
    L.append(f"| {r['phase']} | {r['workload']} | {r['t0'][11:19]}–{r['t1'][11:19]} | "
             f"{r['perception']} | {r['perception_rows']} | {r['tps']:.3f} |")

L.append("")
zero = [r for r in rows if r["perception_rows"] == 0]
some = [r for r in rows if r["perception_rows"] > 0]
L.append(f"- runs with **0** perception rows in their window: n={len(zero)}, "
         f"tok/s {min(x['tps'] for x in zero):.3f}–{max(x['tps'] for x in zero):.3f}, "
         f"median {statistics.median([x['tps'] for x in zero]):.3f}")
L.append(f"- runs with **>0** perception rows in their window: n={len(some)}, "
         f"tok/s {min(x['tps'] for x in some):.3f}–{max(x['tps'] for x in some):.3f}, "
         f"median {statistics.median([x['tps'] for x in some]):.3f}")

# does row count predict rate among ON runs only?
on = [r for r in rows if r["perception"] == "ON"]
if on:
    lo = [r["tps"] for r in on if r["perception_rows"] <= statistics.median([x["perception_rows"] for x in on])]
    hi = [r["tps"] for r in on if r["perception_rows"] >  statistics.median([x["perception_rows"] for x in on])]
    L.append("")
    L.append(f"- among perception-ON runs only, split at the median row count "
             f"({statistics.median([x['perception_rows'] for x in on]):.0f} rows):")
    if lo: L.append(f"  - quieter half: n={len(lo)}, median {statistics.median(lo):.3f} tok/s, range {min(lo):.3f}–{max(lo):.3f}")
    if hi: L.append(f"  - busier half : n={len(hi)}, median {statistics.median(hi):.3f} tok/s, range {min(hi):.3f}–{max(hi):.3f}")

md = "\n".join(L) + "\n"
open(os.path.join(BASE, "dose-response.md"), "w").write(md)
json.dump(rows, open(os.path.join(BASE, "dose-response.json"), "w"), indent=1)
print(md)
