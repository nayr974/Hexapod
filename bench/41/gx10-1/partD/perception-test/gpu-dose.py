#!/usr/bin/env python3
"""Phase-level: mean GPU idle utilisation (sampled with the engine idle, just
before each phase's bench) against that phase's pooled decode rate."""
import json, os, statistics, re
BASE = os.path.dirname(os.path.abspath(__file__))
runs = json.load(open(os.path.join(BASE, "analysis.json")))["runs"]
FILES = {"A": "phaseA-perception-on", "B": "phaseB-perception-off",
         "C": "phaseC-perception-back", "D": "phaseD-perception-off",
         "E": "phaseE-perception-on"}
NOTE = {"A": "perception ON  (up 1 d 21 h)", "B": "perception OFF (stopped 03:52:42Z)",
        "C": "perception ON  (restarted 03:57:22Z, 23 s before)",
        "D": "perception OFF for the first 67 s only",
        "E": "perception ON  (up 6.6 min, settled)"}
DROP = {"B": 1, "C": 0}   # B's first sample is the tail of the stop itself
L = ["| phase | state | GPU idle util, 12 samples | mean util | idle power W | pooled decode p50 |",
     "|---|---|---|---:|---|---:|"]
pts = []
for tag, d in FILES.items():
    p = os.path.join(BASE, d, "gpu-idle.txt")
    if not os.path.exists(p): continue
    util, pw = [], []
    for line in open(p):
        m = re.match(r"\s*(\d+) %,\s*([\d.]+) W", line)
        if m: util.append(int(m.group(1))); pw.append(float(m.group(2)))
    k = DROP.get(tag, 0)
    util, pw = util[k:], pw[k:]
    v = [r["tps"] for r in runs if r["phase"] == tag]
    p50 = statistics.median(v) if v else float("nan")
    mu = statistics.mean(util)
    pts.append((tag, mu, p50))
    L.append(f"| {tag} | {NOTE[tag]} | {min(util)}–{max(util)} % | {mu:.1f} % | "
             f"{min(pw):.2f}–{max(pw):.2f} | {p50:.3f} |")
L.append("")
L.append("Ordered by mean idle GPU utilisation:")
for tag, mu, p50 in sorted(pts, key=lambda x: x[1]):
    L.append(f"  {mu:5.1f} %  ->  {p50:.3f} tok/s   (phase {tag}, {NOTE[tag]})")
md = "\n".join(L) + "\n"
open(os.path.join(BASE, "gpu-dose.md"), "w").write(md)
print(md)
