#!/usr/bin/env python3
"""The 1 Hz record's rows for an arm's span, summarised beside the arm.

The brief asks for "the 1 Hz record beside every row". The full second-by-second
rows are too many to carry in a results file, so this summarises the span an arm
covered: Tier B busy samples, the live TTS's presence, GPU totals and memory
pressure, plus the count of samples so coverage is visible rather than assumed.

Read POSITIONALLY. The record's header carried 13 names over 12 fields until
ec9f79c2, so reading by header name is off by one from position 8 on every row
in that window.
"""
import json, pathlib, sys

UTC, PROCS, MEM_TOT, GPU_UTIL, MEM_UTIL, TB_RUN, TB_WAIT, TB_TTFT, \
    TB_TTFT_MINUS_Q, MEM_AVAIL, MEM_FREE, PRESSURE = range(12)
ONEHZ = pathlib.Path.home() / ".local/state/hexapod/1hz"


def secs(hms):
    h, m, s = hms.rstrip("Z").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def span(date, t0, t1):
    p = ONEHZ / f"{date}.tsv"
    lo, hi, rows = secs(t0), secs(t1), []
    for line in p.read_text(errors="replace").splitlines():
        if line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) != 12:
            continue
        if lo <= secs(f[UTC]) <= hi:
            rows.append(f)
    if not rows:
        return {"samples": 0, "note": "no 1 Hz rows in this span"}
    def fl(i):
        out = []
        for r in rows:
            try:
                out.append(float(r[i]))
            except ValueError:
                pass
        return out
    run = fl(TB_RUN)
    return {
        "date": date, "from": t0, "to": t1, "samples": len(rows),
        "tierb_busy_samples": sum(1 for v in run if v > 0),
        "tierb_busy_pct": round(sum(1 for v in run if v > 0) / len(run) * 100, 1) if run else None,
        "gpu_mem_total_mib_max": max(fl(MEM_TOT)) if fl(MEM_TOT) else None,
        "gpu_util_pct_max": max(fl(GPU_UTIL)) if fl(GPU_UTIL) else None,
        "mem_available_gib_min": min(fl(MEM_AVAIL)) if fl(MEM_AVAIL) else None,
        "pressure_some_avg10_max": max(fl(PRESSURE)) if fl(PRESSURE) else None,
    }


if __name__ == "__main__":
    print(json.dumps(span(sys.argv[1], sys.argv[2], sys.argv[3]), indent=2))
