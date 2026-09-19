#!/usr/bin/env python3
"""Engine occupancy, read from the engine and not from the stage's rows.

A describe that is later filtered writes no sev_event row but still occupies
the engine, so the occupancy that matters is read from
vllm:num_requests_running.  4 Hz, CPU-side, no engine load.  Each sample is
stamped so this session's own probe calls can be excluded afterwards.
"""
import json, sys, time, urllib.request
from datetime import datetime, timezone
N = int(sys.argv[1])
out = []
for _ in range(N):
    t = datetime.now(timezone.utc)
    try:
        with urllib.request.urlopen("http://127.0.0.1:18300/metrics", timeout=5) as r:
            for line in r.read().decode().split("\n"):
                if line.startswith("vllm:num_requests_running"):
                    out.append((t.strftime("%H:%M:%S.") + f"{t.microsecond//1000:03d}",
                                float(line.rsplit(" ", 1)[1]))); break
    except Exception:
        pass
    time.sleep(0.25)
json.dump(out, open("/home/ryan/Repos/Hexapod/bench/42/gx10-1/partD-contention/duty.json", "w"))
busy = sum(1 for _, v in out if v >= 1)
print(f"occupancy: {busy}/{len(out)} samples busy = {100.0*busy/len(out):.1f}% "
      f"(4 Hz, {len(out)*0.25:.0f}s wall, includes this session's own probes)")
