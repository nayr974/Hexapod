#!/usr/bin/env python3
"""Recompute gx10-1's GPU cost of perception over the window the speech numbers belong to.

The published pair (13.68 -> 15.04 W) was taken over the sampler's whole ~7.7 min window,
of which the matched speech measurement is 62 s.  The rest is the `turns` harness, which
did not run alike in the two cells.  This script differences the speak windows instead,
and cross-checks against the four quiet minutes before speech in each cell.

    python3 recompute_gx10_1_power.py          # run from this directory
"""
import csv, math, json
from datetime import datetime

CELLS = {
    "OFF": ("cell1-perception-off", "2026-09-12T04:24:31.237Z", "2026-09-12T04:25:33.674Z",
            ["04:24", "04:25", "04:26", "04:27"]),
    "ON":  ("cell2-perception-on-room-empty", "2026-09-12T04:54:54.359Z", "2026-09-12T04:55:55.800Z",
            ["04:54", "04:55", "04:56", "04:57"]),
}


def q(values, p):
    """Nearest-rank percentile -- the same convention as the rest of task 31."""
    v = sorted(values)
    return v[max(1, math.ceil(p * len(v))) - 1]


def rows(cell):
    with open(f"{cell}/gpu.csv") as fh:
        for r in csv.DictReader(fh):
            yield (datetime.fromisoformat(r["iso_timestamp"]),
                   float(r["gpu_power_w"]), float(r["gpu_util_pct"]))


def main():
    speak, quiet = {}, {}
    for arm, (cell, s, u, mins) in CELLS.items():
        s = datetime.fromisoformat(s.replace("Z", "+00:00"))
        u = datetime.fromisoformat(u.replace("Z", "+00:00"))
        all_rows = list(rows(cell))
        w = [r for r in all_rows if s <= r[0] <= u]
        speak[arm] = {"n": len(w), "seconds": round((u - s).total_seconds(), 1),
                      "power_p50": q([r[1] for r in w], .5),
                      "power_p95": q([r[1] for r in w], .95),
                      "power_max": max(r[1] for r in w),
                      "util_p50": q([r[2] for r in w], .5),
                      "util_p95": q([r[2] for r in w], .95)}
        quiet[arm] = [q([r[1] for r in all_rows if r[0].strftime("%H:%M") == m], .5) for m in mins]

    print("=== matched speak windows ===")
    for arm in ("OFF", "ON"):
        d = speak[arm]
        print(f"  perception {arm:3s}  n={d['n']:3d} ({d['seconds']}s)  power p50 {d['power_p50']:6.2f}"
              f"  p95 {d['power_p95']:6.2f}  max {d['power_max']:6.2f}"
              f"   util p50 {d['util_p50']:4.1f}%  p95 {d['util_p95']:4.1f}%")
    print(f"  -> {speak['ON']['power_p50'] - speak['OFF']['power_p50']:+.2f} W,"
          f" {speak['ON']['util_p50'] - speak['OFF']['util_p50']:+.1f} utilisation points")

    print("\n=== quiet minutes before speech (no samples shared with the above) ===")
    deltas = [on - off for off, on in zip(quiet["OFF"], quiet["ON"])]
    for i, (off, on, d) in enumerate(zip(quiet["OFF"], quiet["ON"], deltas)):
        print(f"  minute {i}   OFF {off:6.2f} W    ON {on:6.2f} W    {d:+.2f} W")
    print(f"  -> {min(deltas):+.2f} .. {max(deltas):+.2f} W, spread {max(deltas) - min(deltas):.2f} W")

    print("\n" + json.dumps({"speak_windows": speak, "quiet_minute_deltas": [round(d, 2) for d in deltas]},
                            indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
