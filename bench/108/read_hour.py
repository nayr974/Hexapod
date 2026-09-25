#!/usr/bin/env python3
"""Task 108 A.1: the hour of 1 Hz record with the second pass resident.

Read POSITIONALLY against the 12 names in hexapod-1hz-sampler.py's COLS, not
by header name: that file records that a 13-name header sits over 12-field
rows from 2026-09-23T23:24Z, so a header-name reader is off by one.
"""
import pathlib, statistics, sys

COLS = ["utc", "gpu_procs", "gpu_mem_total_mib", "gpu_util_pct",
        "gpu_mem_util_pct", "tierb_running", "tierb_waiting",
        "tierb_ttft_count", "tierb_ttft_minus_queue",
        "mem_available_gib", "mem_free_gib", "pressure_some_avg10"]
I = {n: i for i, n in enumerate(COLS)}


def main(start, end):
    f = pathlib.Path.home() / ".local/state/hexapod/1hz/2026-09-25.tsv"
    rows, last_procs = [], ""
    for line in f.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        p = line.split("\t")
        if len(p) < 12:
            continue
        if p[1] != "=":
            last_procs = p[1]
        ts = p[0][:8]
        if start <= ts <= end:
            rows.append((p, last_procs))
    if not rows:
        print("  NO ROWS in the window"); return
    mem = [float(p[I["mem_available_gib"]]) for p, _ in rows]
    gmem = [float(p[I["gpu_mem_total_mib"]]) for p, _ in rows]
    gutil = [float(p[I["gpu_util_pct"]]) for p, _ in rows]
    pres = [float(p[I["pressure_some_avg10"]]) for p, _ in rows]
    print(f"  window {rows[0][0][0]} .. {rows[-1][0][0]}   n={len(rows)} samples")
    def stat(name, v, unit):
        print(f"  {name:22s} min {min(v):8.2f}  p50 {statistics.median(v):8.2f}  "
              f"max {max(v):8.2f}  {unit}")
    stat("MemAvailable", mem, "GiB")
    stat("GPU mem (all procs)", gmem, "MiB")
    stat("GPU util", gutil, "%")
    stat("pressure some avg10", pres, "")
    # the second pass's own share, from the delta-encoded proc list
    pid = sys.argv[3] if len(sys.argv) > 3 else None
    if pid:
        own = []
        for _, procs in rows:
            for item in (procs or "").split(";"):
                if item.startswith(pid + ":"):
                    own.append(float(item.split(":")[1]))
        if own:
            print(f"  second pass GPU MiB    min {min(own):8.1f}  "
                  f"p50 {statistics.median(own):8.1f}  max {max(own):8.1f}  MiB"
                  f"   (pid {pid}, n={len(own)})")
        else:
            print(f"  second pass pid {pid} not present in any proc list in the window")


main(sys.argv[1], sys.argv[2])
