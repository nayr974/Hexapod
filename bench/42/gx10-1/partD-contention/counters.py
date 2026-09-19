#!/usr/bin/env python3
"""Occupancy from COUNTERS, not from the num_requests_running gauge.

The gauge read 8.1% over 214 s, which cannot be reconciled with the
sev_event rows alone (~105 rows/hour x 4.35 s = a 12.7% floor), so the
gauge under-reads and is not the occupancy number.  These are monotonic
counters: the TTFT histogram's count is one per request that produced a
token, and iteration_tokens/prompt_tokens say how much work went through.
CPU-side only; no engine call is made.
"""
import json, re, sys, time, urllib.request
from datetime import datetime, timezone
KEYS = ("vllm:time_to_first_token_seconds_count",
        "vllm:e2e_request_latency_seconds_count",
        "vllm:e2e_request_latency_seconds_sum",
        "vllm:prompt_tokens_total", "vllm:generation_tokens_total")
def snap():
    with urllib.request.urlopen("http://127.0.0.1:18300/metrics", timeout=10) as r:
        t = r.read().decode()
    o = {}
    for line in t.split("\n"):
        for k in KEYS:
            if line.startswith(k):
                o[k] = float(line.rsplit(" ", 1)[1])
    return o
a = snap(); t0 = time.time(); ta = datetime.now(timezone.utc)
time.sleep(float(sys.argv[1]))
b = snap(); dt = time.time() - t0; tb = datetime.now(timezone.utc)
d = {k: b.get(k, 0) - a.get(k, 0) for k in KEYS}
n = d["vllm:e2e_request_latency_seconds_count"]
busy = d["vllm:e2e_request_latency_seconds_sum"]
print(f"window {ta.strftime('%H:%M:%S')}Z -> {tb.strftime('%H:%M:%S')}Z  ({dt:.0f}s)")
print(f"  requests completed      {n:.0f}   -> {n*3600/dt:.0f}/hour")
print(f"  summed e2e latency      {busy:.1f} s -> {100*busy/dt:.1f}% engine occupancy")
print(f"  prompt tokens billed    {d['vllm:prompt_tokens_total']:.0f}")
print(f"  generation tokens       {d['vllm:generation_tokens_total']:.0f}")
json.dump({"dt_s": dt, "delta": d, "from": ta.isoformat(), "to": tb.isoformat()},
          open("counters.json", "w"), indent=1)
