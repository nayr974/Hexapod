#!/usr/bin/env python3
"""Task 24 E.2 addendum: TTFT by streaming, one request per prompt.

decode-bench.sh sends stream=false, so it cannot separate prefill from decode.
This sends the same body with stream=true, times the first content token
(TTFT), the last token (wall), and reports the decode-only rate over the
tokens after the first. Also reports the /metrics spec-decode deltas,
including the per-position counters (K=7 -> positions 0..6).

Usage: uv run --no-project python ttft-stream.py <url> <prompt.txt> <label> <max_tokens>
"""
import json, sys, time, urllib.request, os

URL, SRC, LABEL, MAXTOK = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])

CD = "vllm:spec_decode_num_draft_tokens_total"
CA = "vllm:spec_decode_num_accepted_tokens_total"
CN = "vllm:spec_decode_num_drafts_total"
CP = "vllm:spec_decode_num_accepted_tokens_per_pos_total"

def metrics():
    out = {"draft": 0.0, "accept": 0.0, "drafts": 0.0, "pos": {}}
    txt = urllib.request.urlopen(URL + "/metrics", timeout=10).read().decode()
    for line in txt.splitlines():
        if line.startswith("#"):
            continue
        name = line.split("{")[0].split(" ")[0]
        if name == CD: out["draft"] = float(line.split()[-1])
        elif name == CA: out["accept"] = float(line.split()[-1])
        elif name == CN: out["drafts"] = float(line.split()[-1])
        elif name == CP:
            p = line.split('position="')[1].split('"')[0]
            out["pos"][int(p)] = float(line.split()[-1])
    return out

body = {"model": "glm-5.3-flash",
        "messages": [{"role": "user", "content": open(SRC).read().strip()}],
        "max_tokens": MAXTOK, "temperature": 0, "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False}}

m0 = metrics()
req = urllib.request.Request(URL + "/v1/chat/completions",
    data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
t0 = time.time()
ttft = None
chunks = 0
usage = {}
text = []
with urllib.request.urlopen(req, timeout=900) as r:
    for raw in r:
        line = raw.decode().strip()
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload == "[DONE]":
            break
        d = json.loads(payload)
        if d.get("usage"):
            usage = d["usage"]
        for ch in d.get("choices", []):
            piece = (ch.get("delta") or {}).get("content") or ""
            if piece:
                if ttft is None:
                    ttft = time.time() - t0
                chunks += 1
                text.append(piece)
t1 = time.time()
m1 = metrics()

wall = t1 - t0
ct = usage.get("completion_tokens") or chunks
pt = usage.get("prompt_tokens")
dd = m1["draft"] - m0["draft"]
da = m1["accept"] - m0["accept"]
dn = m1["drafts"] - m0["drafts"]
print("prompt          : %s (%s)" % (LABEL, SRC))
print("prompt tokens   : %s" % pt)
print("completion tok  : %s (%d streamed content chunks)" % (ct, chunks))
print("TTFT            : %.3f s" % ttft if ttft is not None else "TTFT: n/a")
print("wall            : %.3f s" % wall)
print("tok/s (wall)    : %.2f" % (ct / wall))
if ttft is not None and ct > 1:
    print("tok/s (decode)  : %.2f   (%d-1 tokens over wall-TTFT = %.3f s)" % (
        (ct - 1) / (wall - ttft), ct, wall - ttft))
print("drafts          : %.0f   draft tokens %.0f   accepted %.0f" % (dn, dd, da))
if dd:
    print("acceptance      : %.1f %%   accept_len %.2f tok/step" % (100 * da / dd, 1 + da / dn if dn else float("nan")))
pos = {p: m1["pos"].get(p, 0) - m0["pos"].get(p, 0) for p in sorted(m1["pos"])}
if dn:
    print("per-position    : " + "  ".join("p%d=%.0f (%.0f%%)" % (p, v, 100 * v / dn) for p, v in pos.items()))
print("first 200 chars : %r" % ("".join(text)[:200]))
