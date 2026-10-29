#!/usr/bin/env python3
"""TASK 300: the shape run's numbers, so the read is a tool and not a retype."""
from __future__ import annotations
import json, pathlib, statistics, sys

d = json.loads(pathlib.Path(sys.argv[1]).read_text())
rows = d["rows"]
by_id: dict[int, list] = {}
for r in rows:
    by_id.setdefault(r["id"], []).append(r)
items = {i["id"]: i for i in json.loads(pathlib.Path(sys.argv[2]).read_text())["items"]}

answered = sum(1 for r in rows if r["answered"])
same = [i for i, rs in by_id.items() if len({r["chosen"] for r in rs}) == 1]
first_inf = [i for i, rs in by_id.items() if rs[0]["chosen"] != "unclear"]
same_inf = [i for i in first_inf if i in same]
lat = sorted(r["latency_ms"] for r in rows if r["latency_ms"] is not None)
p = lambda q: lat[min(len(lat) - 1, int(round(q * (len(lat) - 1))))]
tops = sorted(r["top_p"] for r in rows if r["top_p"] is not None)

print(f"B1 answered      {answered}/{len(rows)}")
print(f"B2 self-consistent {len(same)}/{len(by_id)} = {len(same)/len(by_id):.2f}")
print(f"   given informative first {len(same_inf)}/{len(first_inf)}"
      f" = {len(same_inf)/len(first_inf):.2f}" if first_inf else "   no informative firsts")
print(f"B3 latency_ms p50 {p(0.5)} p95 {p(0.95)} min {lat[0]} max {lat[-1]}")
print(f"   top_p min {tops[0]:.4f} median {statistics.median(tops):.4f} max {tops[-1]:.4f}")
counts: dict[str, int] = {}
for r in rows:
    counts[r["chosen"]] = counts.get(r["chosen"], 0) + 1
print(f"   answers {dict(sorted(counts.items()))}")
print("   per line (kind -> first answer x3):")
for i in sorted(by_id):
    chosen = [r["chosen"] for r in by_id[i]]
    print(f"     {i:>2} {items[i]['kind']:<12} {','.join(chosen)}")
