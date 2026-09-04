#!/usr/bin/env python3
"""Part E warm-up: 3 requests (16k interactive-shaped, small, image) after a
server restart, so the first-request Triton/FlashInfer JIT spike never lands
inside a timed run. Reuses loadgen's own prompt builders."""
import os, sys, time, json
sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/01")
import httpx
import loadgen as L

# Task 02 Part A/B: BASE and MODEL are now env-overridable so the same warm-up
# can be run against Tier B (127.0.0.1:8004, "tier-b") as well as Tier A. The
# defaults are exactly task 01's values, so `python bench/01/warmup.py` with no
# environment is unchanged. Same variable names as bench/01/vllm/probe.py.
#   VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b python bench/01/warmup.py
BASE = os.environ.get("VLLM_BASE", "http://127.0.0.1:8000").rstrip("/")
if not BASE.endswith("/v1"):
    BASE += "/v1"
MODEL = os.environ.get("SERVED", "tier-a")

def post(name, body):
    t0 = time.monotonic()
    r = httpx.post(f"{BASE}/chat/completions", json=body, timeout=300.0)
    dt = time.monotonic() - t0
    ok = r.status_code == 200
    pt = ct = None
    if ok:
        u = r.json().get("usage") or {}
        pt, ct = u.get("prompt_tokens"), u.get("completion_tokens")
    print(f"warmup {name:12s} status={r.status_code} {dt:6.2f}s prompt_tokens={pt} completion_tokens={ct}", flush=True)
    if not ok:
        print(r.text[:400], flush=True)
    return ok

rng = L.Rng(L.stream_seed("interactive", 0))
msgs = L.build_interactive_messages(rng)
base = {"model": MODEL, "max_tokens": 32, "temperature": 0.7,
        "chat_template_kwargs": {"enable_thinking": False}, "priority": 0}
ok1 = post("interactive16k", dict(base, messages=msgs))

ok2 = post("small", {"model": MODEL, "messages": [{"role": "user", "content": "Hello, how are you?"}],
                     "max_tokens": 8, "temperature": 0.0,
                     "chat_template_kwargs": {"enable_thinking": False}, "priority": 1})

rng = L.Rng(L.stream_seed("scene", 0))
smsgs = L.build_scene_messages(rng, L.scene_data_url())
ok3 = post("scene_image", {"model": MODEL, "messages": smsgs, "max_tokens": 24, "temperature": 0.0,
                           "chat_template_kwargs": {"enable_thinking": False}, "priority": 1})
sys.exit(0 if (ok1 and ok2 and ok3) else 1)
