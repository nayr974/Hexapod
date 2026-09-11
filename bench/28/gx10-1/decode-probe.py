#!/usr/bin/env python3
"""Task 28 Part C: one 200-token decode, timed. Used either side of a page-cache
eviction to price the PLE mmap table's residency."""
import json, sys, time, urllib.request
S = "http://127.0.0.1:18300"
body = json.dumps({
    "model": "qwen3.8-flash-next",
    "messages": [{"role": "user", "content": "Describe a hexapod robot walking gait in detail, at length."}],
    "temperature": 0, "max_tokens": 200,
    "chat_template_kwargs": {"enable_thinking": False},
}).encode()
req = urllib.request.Request(S + "/v1/chat/completions", data=body,
                             headers={"Content-Type": "application/json"})
t0 = time.time()
d = json.load(urllib.request.urlopen(req, timeout=600))
el = time.time() - t0
n = d["usage"]["completion_tokens"]
print(f"{n} tok in {el:.2f} s = {n/el:.2f} tok/s")
