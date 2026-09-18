#!/usr/bin/env python3
"""Task 41 Part D perception test -- pool every run by the perception state that
was actually true during its window, not by the phase it was filed under.

Phase D is split: perception was down 04:04:39Z..04:05:46Z only (the coordinator
restarted it 53 s into D's bench), so D's runs are assigned by window.
Reads only; writes analysis.md / analysis.json."""
import json, os, statistics, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ARM1 = os.path.join(os.path.dirname(BASE), "arm1", "summary-mtp-off.json")
PERCEPTION_UP_AT = "2026-09-18T04:05:46Z"   # systemctl --user show ActiveEnterTimestamp
T28 = {"count": 24.941, "code": 24.882, "prose": 24.660}

PHASES = [
    ("arm1",  ARM1,                                      "ON",    "arm 1, 03:13:31-03:18:11Z, perception up since 09-16 06:05Z"),
    ("A",     f"{BASE}/phaseA-perception-on/summary-mtp-off.json",   "ON",    "03:47:37-03:52:41Z, perception up"),
    ("B",     f"{BASE}/phaseB-perception-off/summary-mtp-off.json",  "OFF",   "03:52:55-03:57:22Z, perception stopped 03:52:42Z"),
    ("C",     f"{BASE}/phaseC-perception-back/summary-mtp-off.json", "ON",    "03:57:45-04:02:22Z, 23 s after restart -- includes its warm-up"),
    ("D",     f"{BASE}/phaseD-perception-off/summary-mtp-off.json",  "SPLIT", "04:04:53-04:09:31Z, CONTAMINATED: perception restarted 04:05:46Z, 53 s in"),
    ("E",     f"{BASE}/phaseE-perception-on/summary-mtp-off.json",   "ON",    "04:12:25-04:16:52Z, perception up 6.6 min, settled"),
]

def load(p):
    with open(p) as f: return json.load(f)

runs, phase_rows = [], []
for tag, path, state, note in PHASES:
    if not os.path.exists(path):
        print("MISSING", path); continue
    d = load(path)
    for a in d["aggregates"]:
        w = a["workload"]
        for tps, win in zip(a["kept_tokens_per_sec"], a["kept_run_windows"]):
            st = state
            if state == "SPLIT":
                st = "OFF" if win[1] < PERCEPTION_UP_AT else "ON"
            runs.append({"phase": tag, "workload": w, "tps": tps,
                         "t0": win[0], "t1": win[1], "perception": st})
        phase_rows.append({"phase": tag, "note": note, "declared": state,
                           "workload": w, "p50": a["tps_p50"],
                           "min": a["tps_min"], "max": a["tps_max"],
                           "n": a["clean_kept"], "disc": a["discarded_total"]})

off = sorted(r["tps"] for r in runs if r["perception"] == "OFF")
on  = sorted(r["tps"] for r in runs if r["perception"] == "ON")

L = []
L.append("### Every run, filed by the perception state true during its own window\n")
L.append(f"- **perception OFF: n = {len(off)} runs, {min(off):.3f} – {max(off):.3f} tok/s, median {statistics.median(off):.3f}**")
L.append(f"- **perception ON : n = {len(on)} runs, {min(on):.3f} – {max(on):.3f} tok/s, median {statistics.median(on):.3f}**")
overlap = [v for v in on if v >= min(off)]
L.append(f"- runs in the ON set at or above the slowest OFF run: **{len(overlap)}** "
         f"(the two sets {'OVERLAP' if overlap else 'DO NOT OVERLAP'})")
L.append(f"- gap between the fastest ON run and the slowest OFF run: "
         f"{min(off) - max(on):+.3f} tok/s\n")

L.append("### Per phase\n")
L.append("| phase | perception | workload | p50 | min–max | n | disc | vs task 28 |")
L.append("|---|---|---|---:|---|---:|---:|---:|")
for r in phase_rows:
    d28 = (r["p50"] - T28[r["workload"]]) / T28[r["workload"]] * 100
    L.append(f"| {r['phase']} | {r['declared']} | {r['workload']} | {r['p50']:.3f} | "
             f"{r['min']:.3f} – {r['max']:.3f} | {r['n']} | {r['disc']} | {d28:+.1f} % |")

L.append("\n### Phase D run by run (the contaminated phase)\n")
L.append("| workload | window end | perception | tok/s |")
L.append("|---|---|---|---:|")
for r in runs:
    if r["phase"] == "D":
        L.append(f"| {r['workload']} | {r['t1']} | {r['perception']} | {r['tps']:.3f} |")

L.append("\n### OFF vs task 28, per workload (OFF runs only)\n")
L.append("| workload | task 28 | OFF runs today | median OFF | vs task 28 |")
L.append("|---|---:|---|---:|---:|")
for w in ("count", "code", "prose"):
    v = sorted(r["tps"] for r in runs if r["perception"] == "OFF" and r["workload"] == w)
    if not v: continue
    m = statistics.median(v)
    L.append(f"| {w} | {T28[w]:.3f} | {', '.join(f'{x:.3f}' for x in v)} | {m:.3f} | "
             f"{(m - T28[w]) / T28[w] * 100:+.1f} % |")

md = "\n".join(L) + "\n"
open(os.path.join(BASE, "analysis.md"), "w").write(md)
json.dump({"generated_utc": datetime.datetime.now(datetime.timezone.utc)
                            .strftime("%Y-%m-%dT%H:%M:%SZ"),
           "perception_up_at": PERCEPTION_UP_AT,
           "runs": runs, "phases": phase_rows,
           "off": off, "on": on}, open(os.path.join(BASE, "analysis.json"), "w"), indent=1)
print(md)
