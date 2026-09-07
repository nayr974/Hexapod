#!/usr/bin/env python3
"""task 15 D.3: the two link arms against task 13 check 1 and task 14 Part F.

Reads only the arms' own artefacts (measure.md / arm-summary.md / arm-extras.md)
and the store snapshot each arm took; writes the comparison table to stdout.
No network, no writes outside stdout.
"""
import json, pathlib, re, sqlite3, sys, datetime

REPO = pathlib.Path(__file__).resolve().parents[3]

def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs: return None
    import math
    k = max(1, math.ceil(p/100*len(xs)))
    return xs[k-1]

def pi_rows(path):
    """the `ws-speak summary` table out of a measure.md"""
    rows=[]
    for line in path.read_text().splitlines():
        m = re.match(r"\|\s*(r[0-9a-f]{12})\s*\|\s*([\d:.]+)\s*\|\s*([\d.]+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(yes|no)\s*\|", line)
        if m:
            rows.append(dict(run=m.group(1), end=m.group(2), wall=float(m.group(3)),
                             spoken=int(m.group(4)), underruns=int(m.group(5)),
                             behind=int(m.group(6)), chunks=int(m.group(7)),
                             slow=int(m.group(8)), max_gap=int(m.group(9)),
                             buffered=int(m.group(10)), in_chain=m.group(11)=="yes"))
    return rows

def behind_pct(rows, joined_only=True):
    out=[]
    for r in rows:
        if joined_only and not r["in_chain"]: continue
        if r["chunks"] == 0 or r["wall"] <= 0: continue
        out.append(100.0*r["behind"]/(r["wall"]*1000.0))
    return out

def ambient(rows):
    return [r for r in rows if not r["in_chain"]]

ARMS = {
  "task 14 Part F (Wi-Fi)":        REPO/"bench/14/partF/turns/measure.md",
  "D.3 arm 1, link, contended":    REPO/"bench/15/partD/turns-perturbed/measure.md",
  "D.3 arm 2, link, quieter start":REPO/"bench/15/partD/turns/measure.md",
}

print("# task 15 D.3: the Pi's TTS chunk arrival over the head link vs Wi-Fi")
print("#", datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"))
print("# `behind_ms` is the Pi's own per-chunk arrival deficit summed over the reply")
print("# (rrrobot/audio_subprocess.py:873, `_ws_arrival_behind_ms += deficit_ms`);")
print("# `slow` counts chunks that arrived later than their playback deadline;")
print("# `max_gap` is the longest silence between two chunks. Divided by the reply's")
print("# own wall time it is comparable across arms with different reply lengths.")
print()
print("| arm | rows | joined | ambient rows | chunks (joined) | underruns/100 chunks | behind % of reply wall p50 / p90 / max | slow % of chunks p50 | max_gap ms p50 / max |")
print("|---|---|---|---|---|---|---|---|---|")
for name, path in ARMS.items():
    if not path.exists():
        print(f"| {name} | MISSING {path} |"); continue
    rows = pi_rows(path)
    j = [r for r in rows if r["in_chain"]]
    amb = ambient(rows)
    ch = sum(r["chunks"] for r in j); un = sum(r["underruns"] for r in j)
    bp = behind_pct(rows)
    sl = [100.0*r["slow"]/r["chunks"] for r in j if r["chunks"]]
    mg = [r["max_gap"] for r in j if r["chunks"]]
    f = lambda v: "-" if v is None else f"{v:.1f}"
    print(f"| {name} | {len(rows)} | {len(j)} | {len(amb)} | {ch} | "
          f"{(100.0*un/ch if ch else 0):.2f} | {f(pct(bp,50))} / {f(pct(bp,90))} / {f(max(bp) if bp else None)} | "
          f"{f(pct(sl,50))} | {pct(mg,50)} / {max(mg) if mg else '-'} |")
print()
print("## the ambient rows themselves (turns the harness did not feed -- the robot's own microphone)")
print()
print("| arm | run | end (UTC) | wall s | spoken chars | chunks |")
print("|---|---|---|---|---|---|")
for name, path in ARMS.items():
    if not path.exists(): continue
    for r in ambient(pi_rows(path)):
        print(f"| {name} | `{r['run']}` | {r['end']} | {r['wall']:.2f} | {r['spoken']} | {r['chunks']} |")
