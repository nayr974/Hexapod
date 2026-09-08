#!/usr/bin/env python3
"""Task 24 E.5: GPU power and host memory over the Part E windows, rank 1.

Reads the 1 Hz samplers started before the rank (rank1-gpu.csv via the live
snapshot, rank1-mem.csv) and reduces each named UTC window to min/mean/max.
Windows are given as label,start,end with HH:MM:SS on 2026-09-08.

Usage: mk-e5-table.py <gpu.csv> <mem.csv> <label,HH:MM:SS,HH:MM:SS> ...
"""
import sys, statistics

gpu_f, mem_f = sys.argv[1], sys.argv[2]
wins = []
for a in sys.argv[3:]:
    lab, s, e = a.split(",")
    wins.append((lab, s, e))

def hms(ts):
    # "2026/09/08 07:31:08.123" or "2026/09/08 07:31:08"
    return ts.strip().split(" ")[1].split(".")[0]

gpu = []
for line in open(gpu_f):
    if line.startswith("timestamp") or not line.strip():
        continue
    f = [x.strip() for x in line.split(",")]
    if len(f) < 7:
        continue
    try:
        gpu.append((hms(f[0]), float(f[1].split()[0]), float(f[2].split()[0]),
                    float(f[3].split()[0]), float(f[5]), float(f[6].split()[0])))
    except Exception:
        continue

mem = []
for line in open(mem_f):
    if line.startswith("timestamp") or not line.strip():
        continue
    f = [x.strip() for x in line.split(",")]
    if len(f) < 4:
        continue
    try:
        mem.append((hms(f[0]), int(f[1]) / 1048576.0, int(f[2]) / 1048576.0, int(f[3]) / 1048576.0))
    except Exception:
        continue

def sel(rows, s, e):
    return [r for r in rows if s <= r[0] <= e]

def mmm(vals, fmt="%.1f"):
    if not vals:
        return "n/a"
    return (fmt + " / " + fmt + " / " + fmt) % (min(vals), statistics.mean(vals), max(vals))

print("| window | samples | GPU power W min/mean/max | GPU util % min/mean/max | SM clock MHz mean | temp C max | MemFree GiB min/mean/max | MemAvailable GiB min/mean/max | SwapFree GiB |")
print("|---|---:|---|---|---:|---:|---|---|---:|")
for lab, s, e in wins:
    g = sel(gpu, s, e)
    m = sel(mem, s, e)
    print("| %s (%s-%sZ) | %d | %s | %s | %s | %s | %s | %s | %s |" % (
        lab, s, e, len(g),
        mmm([r[1] for r in g], "%.1f"),
        mmm([r[3] for r in g], "%.0f"),
        ("%.0f" % statistics.mean([r[5] for r in g])) if g else "n/a",
        ("%.0f" % max(r[4] for r in g)) if g else "n/a",
        mmm([r[1] for r in m], "%.2f"),
        mmm([r[2] for r in m], "%.2f"),
        ("%.2f" % min(r[3] for r in m)) if m else "n/a"))
