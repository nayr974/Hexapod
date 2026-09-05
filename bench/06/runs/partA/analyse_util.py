#!/usr/bin/env python3
"""Task 06 Part A step 1: GPU utilisation over the item-06 synthesis window.

Same reduction as `bench/05/runs/fish-util/README.md` §1: the window is the
`sent` -> `done` pair from the JSONL beside the CSV, and the "idle" figure is
every sample before the run started. The CSVs also cover idle time on either
side of the synthesis, so the window is what is quoted.

    python3 analyse_util.py
"""
import csv, datetime, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def rows(path):
    out = []
    for r in csv.DictReader(open(path)):
        try:
            out.append((datetime.datetime.fromisoformat(r["iso"]),
                        int(r["util_gpu_pct"]), float(r["power_w"]),
                        int(r["sm_mhz"])))
        except Exception:
            pass
    return out


def pct(v, q):
    s = sorted(v)
    k = (len(s) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return s[int(k)] if f == c else s[f] * (c - k) + s[c] * (k - f)


def window(jsonl):
    sent = done = None
    for line in open(jsonl):
        d = json.loads(line)
        if d.get("event") == "sent":
            sent = datetime.datetime.strptime(d["iso"], "%Y-%m-%dT%H:%M:%S%z")
        elif d.get("event") == "done":
            done = datetime.datetime.strptime(d["iso"], "%Y-%m-%dT%H:%M:%S%z")
    return sent, done


def report(name, csv_path, jsonl):
    a, b = window(os.path.join(HERE, jsonl))
    rs = rows(os.path.join(HERE, csv_path))
    w = [r for r in rs if a <= r[0] <= b]
    idle = [r for r in rs if r[0] < a]
    u = [r[1] for r in w]; p = [r[2] for r in w]; c = [r[3] for r in w]
    print("== %s   %s -> %s   (%d samples in window, %d in file)"
          % (name, a.time(), b.time(), len(w), len(rs)))
    print("   util %%   mean %.1f  p50 %.0f  p90 %.0f  min %d  max %d"
          % (sum(u) / len(u), pct(u, .5), pct(u, .9), min(u), max(u)))
    print("   power W  mean %.2f  p90 %.2f  max %.2f"
          % (sum(p) / len(p), pct(p, .9), max(p)))
    print("   SM MHz   p50 %.0f  min %d  max %d  distinct %s"
          % (pct(c, .5), min(c), max(c), sorted(set(c))))
    if idle:
        iu = [r[1] for r in idle]; ip = [r[2] for r in idle]
        print("   idle before the run: util p50 %.0f, power p50 %.2f W (n=%d)"
              % (pct(iu, .5), pct(ip, .5), len(idle)))


report("1 Hz", "util-1hz.csv", "synth-1hz.jsonl")
report("200 ms", "util-200ms.csv", "synth-200ms.jsonl")
