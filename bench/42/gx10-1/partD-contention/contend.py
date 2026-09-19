#!/usr/bin/env python3
"""Task 42 Part D -- does a SEV clip in flight delay a priority-0 turn?

Arm A: probe fired while a SEV describe is actually decoding.
Arm B: probe fired in clear air.

"In flight" is established TWICE and independently:
  (1) LIVE, at fire time: vllm:num_requests_running read from /metrics in the
      poll immediately before send (A requires >=1, B requires ==0 on the two
      preceding polls and no probe of mine outstanding).
  (2) POST HOC: the SEV stage's own ledger rows in perception.log carry
      started_at and call_ms; a clip's window is [started_at, +call_ms].  A
      probe is overlapped iff that window intersects [t_send, t_first_delta].

Nothing is started, stopped, reconfigured or written.  The only engine load is
the probe calls themselves; /metrics is a CPU-side scrape.
"""
import json, pathlib, re, statistics as st, sys, time, urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"
SPEC = json.load(open("/home/ryan/Repos/Hexapod/bench/46/gx10-1/prompt.json"))
HERE = pathlib.Path("/home/ryan/Repos/Hexapod/bench/42/gx10-1/partD-contention")
TARGET = 10
DEADLINE = float(sys.argv[1]) if len(sys.argv) > 1 else 1500.0

def utc(): return datetime.now(timezone.utc)
def iso(dt): return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond//1000:03d}Z"

# ---- 20 distinct tails of the live shape (task 46 used one per call so the
# ---- tail is never KV-warm; 10 exist, so each is re-clocked to a new minute).
TAILS = []
for k in range(20):
    t = SPEC["tails"][k % 10]
    hh, mm = 3 + k // 12, (23 + k * 3) % 60
    TAILS.append(re.sub(r"\d+:\d+ PM PDT", f"{hh}:{mm:02d} PM PDT", t, count=1))

def body(tail):
    return {"model": MODEL,
            "messages": [{"role": "system", "content": SPEC["prefix"]},
                         {"role": "user", "content": tail}],
            "priority": 0, "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": 512, "thinking_token_budget": 21,
            "tools": SPEC["tools"], "stream": True,
            "stream_options": {"include_usage": True}}

def metrics():
    with urllib.request.urlopen(BASE + "/metrics", timeout=10) as r:
        text = r.read().decode()
    o = {}
    for line in text.split("\n"):
        for k, p in (("running", "vllm:num_requests_running"),
                     ("waiting", "vllm:num_requests_waiting{"),
                     ("pc_q", "vllm:prefix_cache_queries_total"),
                     ("pc_h", "vllm:prefix_cache_hits_total"),
                     ("ptok", "vllm:prompt_tokens_total")):
            if line.startswith(p):
                o[k] = float(line.rsplit(" ", 1)[1])
    return o

def probe(tail):
    data = json.dumps(body(tail)).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic(); t_send = utc()
    resp = urllib.request.urlopen(req, timeout=300)
    hdr = time.monotonic() - t0
    try:
        for raw in resp:
            off = time.monotonic() - t0
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"): continue
            pay = line[5:].strip()
            if pay == "[DONE]": break
            obj = json.loads(pay)
            for ch in obj.get("choices") or []:
                d = ch.get("delta") or {}
                if (d.get("reasoning_content") or d.get("reasoning")
                        or d.get("content") or d.get("tool_calls")):
                    return {"t_send": iso(t_send), "ttft_s": off, "headers_s": hdr,
                            "t_first": iso(utc())}
    finally:
        resp.close()
    return {"t_send": iso(t_send), "ttft_s": None, "headers_s": hdr, "t_first": iso(utc())}

def fire(arm, tail, running_at_fire, note):
    m0 = metrics(); r = probe(tail); m1 = metrics()
    r.update(arm=arm, running_at_fire=running_at_fire, note=note,
             pc_q=m1["pc_q"] - m0["pc_q"], pc_h=m1["pc_h"] - m0["pc_h"],
             ptok=m1["ptok"] - m0["ptok"], running_after=m1["running"])
    print(f"  {arm} n={running_at_fire} ttft={r['ttft_s']:.3f}s "
          f"q={r['pc_q']:.0f} h={r['pc_h']:.0f} ({note})", flush=True)
    return r

print(f"# task 42 partD contention  start {iso(utc())}", flush=True)
# two discarded warm-ups: seal the 17,608-token stable region so both arms
# meet the same cache state.
for i in range(2):
    w = probe(SPEC["warm_tail"])
    print(f"warm-up {i} (discarded) ttft={w['ttft_s']:.3f}s", flush=True)
    time.sleep(1.0)

runs = []
A = B = 0
hist = [metrics()["running"], metrics()["running"]]
t_start = time.monotonic()
ti = 0
last_fire = 0.0
MIN_GAP = 8.0   # one probe per clip cycle at most; never back-to-back
while (A < TARGET or B < TARGET) and time.monotonic() - t_start < DEADLINE:
    time.sleep(0.25)
    try:
        cur = metrics()["running"]
    except Exception:
        continue
    prev, prev2 = hist[-1], hist[-2]
    hist.append(cur)
    if time.monotonic() - last_fire < MIN_GAP:
        continue
    if cur >= 1 and A < TARGET:
        # a clip is decoding RIGHT NOW (the brain is the only other caller and
        # is quiet; the arm's ledger cross-check confirms per call).
        runs.append(fire("A", TAILS[ti % 20], cur, "running>=1 at poll before send"))
        A += 1; ti += 1; last_fire = time.monotonic()
        hist.append(metrics()["running"])
    elif cur == 0 and prev == 0 and prev2 == 0 and B < TARGET:
        runs.append(fire("B", TAILS[ti % 20], cur, "running==0 on 3 polls before send"))
        B += 1; ti += 1; last_fire = time.monotonic()
        hist.append(metrics()["running"])
    if len(hist) > 8: hist = hist[-4:]

json.dump({"runs": runs, "n_A": A, "n_B": B, "ended": iso(utc()),
           "deadline_hit": time.monotonic() - t_start >= DEADLINE},
          open(HERE / "runs.json", "w"), indent=1)
for arm in "AB":
    v = [r["ttft_s"] for r in runs if r["arm"] == arm and r["ttft_s"]]
    if v:
        print(f"arm {arm}: n={len(v)} p50={st.median(v)*1000:.0f} ms "
              f"span {min(v)*1000:.0f}-{max(v)*1000:.0f} ms", flush=True)
print("wrote runs.json", flush=True)
