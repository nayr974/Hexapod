#!/usr/bin/env python3
"""Task 41 Part D perception test: read the three phases' summaries and build
the comparison table.  Reads only; writes compare.md and compare.json."""
import json, os, statistics, sys, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ARM1 = os.path.join(os.path.dirname(BASE), "arm1", "summary-mtp-off.json")
PHASES = [("A", "phaseA-perception-on", "perception RUNNING (baseline)"),
          ("B", "phaseB-perception-off", "perception STOPPED"),
          ("C", "phaseC-perception-back", "perception RUNNING again")]
T28 = {"count": 24.941, "code": 24.882, "prose": 24.660}   # docs/results/28, 2026-09-11

def load(p):
    with open(p) as f:
        return json.load(f)

def agg(d):
    return {a["workload"]: a for a in d["aggregates"]}

out = {"generated_utc": datetime.datetime.now(datetime.timezone.utc)
                        .strftime("%Y-%m-%dT%H:%M:%SZ"),
       "task_28_reference": T28, "phases": {}}
rows = []
for tag, dirn, label in PHASES:
    p = os.path.join(BASE, dirn, "summary-mtp-off.json")
    if not os.path.exists(p):
        print(f"MISSING: {p}", file=sys.stderr); continue
    d = load(p); a = agg(d)
    out["phases"][tag] = {"label": label, "generated_utc": d["generated_utc"],
                          "workloads": {}}
    for w in ("count", "code", "prose"):
        s = a[w]
        out["phases"][tag]["workloads"][w] = {
            "tps_p50": s["tps_p50"], "tps_min": s["tps_min"],
            "tps_max": s["tps_max"], "tps_mean": s["tps_mean"],
            "kept": s["kept_tokens_per_sec"],
            "completion_tokens": s["kept_completion_tokens"],
            "clean_kept": s["clean_kept"], "discarded": s["discarded_total"],
            "windows": s["kept_run_windows"]}
        rows.append((tag, label, w, s))

lines = ["| phase | workload | p50 tok/s | min–max | n clean | disc | completion tokens | vs task 28 |",
         "|---|---|---:|---|---:|---:|---|---:|"]
for tag, label, w, s in rows:
    d28 = (s["tps_p50"] - T28[w]) / T28[w] * 100.0
    lines.append(f"| {tag} {label} | {w} | {s['tps_p50']:.3f} | "
                 f"{s['tps_min']:.3f} – {s['tps_max']:.3f} | {s['clean_kept']} | "
                 f"{s['discarded_total']} | {','.join(str(t) for t in s['kept_completion_tokens'])} | "
                 f"{d28:+.1f} % |")

# all nine runs per phase pooled
lines.append("")
lines.append("| phase | all 9 runs pooled: median | min | max | spread |")
lines.append("|---|---:|---:|---:|---:|")
for tag, dirn, label in PHASES:
    if tag not in out["phases"]:
        continue
    allv = [v for w in ("count", "code", "prose")
            for v in out["phases"][tag]["workloads"][w]["kept"]]
    med = statistics.median(allv)
    out["phases"][tag]["pooled"] = {"median": med, "min": min(allv),
                                    "max": max(allv), "n": len(allv),
                                    "spread_pct": (max(allv)-min(allv))/min(allv)*100}
    lines.append(f"| {tag} {label} | {med:.3f} | {min(allv):.3f} | {max(allv):.3f} | "
                 f"{(max(allv)-min(allv))/min(allv)*100:.1f} % |")

# B vs A and B vs C, per workload
if "A" in out["phases"] and "B" in out["phases"]:
    lines.append("")
    lines.append("| workload | A on | B off | B−A | C on | B−C |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for w in ("count", "code", "prose"):
        a = out["phases"]["A"]["workloads"][w]["tps_p50"]
        b = out["phases"]["B"]["workloads"][w]["tps_p50"]
        c = out["phases"].get("C", {}).get("workloads", {}).get(w, {}).get("tps_p50")
        cs = f"{c:.3f}" if c else "n/a"
        bc = f"{(b-c)/c*100:+.1f} %" if c else "n/a"
        lines.append(f"| {w} | {a:.3f} | {b:.3f} | {(b-a)/a*100:+.1f} % | {cs} | {bc} |")

md = "\n".join(lines) + "\n"
open(os.path.join(BASE, "compare.md"), "w").write(md)
json.dump(out, open(os.path.join(BASE, "compare.json"), "w"), indent=1)
print(md)
