#!/usr/bin/env python3
"""Part F: GPU power/util over the nightly window and the whole armed span.

Reads bench/18/partF/night/gpu.csv (1 Hz, nvidia-smi) and prints p50/p90/max W,
energy in W.h by trapezoid over the sample gaps, utilisation, and the throttle
reason mask.  Read-only.
"""
import csv
import pathlib
import statistics as st
from datetime import UTC, datetime

HERE = pathlib.Path(__file__).resolve().parent
ROWS = []
for name in ("night/gpu-0515-0545.csv", "night/gpu.csv"):
    p = HERE / name
    if not p.exists():
        continue
    with p.open() as fh:
        for r in csv.DictReader(fh):
            try:
                t = datetime.fromisoformat(r["iso_timestamp"]).astimezone(UTC)
                w = float(r["gpu_power_w"])
            except (ValueError, KeyError):
                continue
            ROWS.append((t, w, r))
ROWS.sort(key=lambda x: x[0])

def span(lo, hi):
    return [r for r in ROWS if lo <= r[0] <= hi]

def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * q
    f, c = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)

def report(label, lo, hi):
    rows = span(lo, hi)
    if not rows:
        print(f"{label}: no samples")
        return
    w = [r[1] for r in rows]
    wh = 0.0
    for a, b in zip(rows, rows[1:], strict=False):
        dt = (b[0] - a[0]).total_seconds()
        if 0 < dt <= 5.0:                     # ignore the sampler gap
            wh += (a[1] + b[1]) / 2.0 * dt / 3600.0
    util, temp, sm = [], [], []
    thr = set()
    for _, _, r in rows:
        for key, acc in (("gpu_util_pct", util), ("gpu_temp_c", temp), ("gpu_sm_mhz", sm)):
            try:
                acc.append(float(r[key]))
            except (ValueError, KeyError, TypeError):
                pass
        thr.add(r.get("throttle_reasons", "NA"))
    print(f"{label}")
    print(f"  window          {lo.isoformat()} .. {hi.isoformat()}")
    covered = (rows[-1][0] - rows[0][0]).total_seconds()
    print(f"  samples         {len(rows)}  ({covered:.0f} s covered)")
    print(f"  power W         p50 {pct(w, .5):.2f}  p90 {pct(w, .9):.2f}  "
          f"max {max(w):.2f}  min {min(w):.2f}  mean {st.fmean(w):.2f}")
    print(f"  energy          {wh * 1000:.2f} mW.h  ({wh:.5f} W.h)")
    if util:
        print(f"  util %          p50 {pct(util, .5):.0f}  p90 {pct(util, .9):.0f}  "
              f"max {max(util):.0f}")
    if temp:
        print(f"  temp C          p50 {pct(temp, .5):.0f}  max {max(temp):.0f}")
    if sm:
        print(f"  sm MHz          p50 {pct(sm, .5):.0f}  max {max(sm):.0f}")
    print(f"  throttle masks  {sorted(thr)}   (0x0 = none)")
    print()

U = UTC
report("WINDOW  nightly_window fire -> done",
       datetime(2026, 9, 7, 8, 45, 0, tzinfo=U), datetime(2026, 9, 7, 8, 46, 34, tzinfo=U))
report("BECOMING model call (gateway start -> deadline)",
       datetime(2026, 9, 7, 8, 45, 0, tzinfo=U), datetime(2026, 9, 7, 8, 46, 31, tzinfo=U))
report("ARMED SPAN  sampler restart -> stop",
       datetime(2026, 9, 7, 7, 15, 56, tzinfo=U), datetime(2026, 9, 7, 8, 48, 10, tzinfo=U))
report("IDLE BASELINE  10 min before the window",
       datetime(2026, 9, 7, 8, 35, 0, tzinfo=U), datetime(2026, 9, 7, 8, 44, 59, tzinfo=U))
report("FIRST SAMPLER  05:15-05:45 (catch-up window ran before it, 05:05)",
       datetime(2026, 9, 7, 5, 15, 0, tzinfo=U), datetime(2026, 9, 7, 5, 45, 0, tzinfo=U))
