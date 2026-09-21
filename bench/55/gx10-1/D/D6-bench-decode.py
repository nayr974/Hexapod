#!/usr/bin/env python3
"""Task 55 C.4 -- decode rate direct to the engine, streaming, its own short
prompt, never the robot's session, not through the brain. Boot 8 = MTP OFF.
Decode rate = (completion_tokens - 1) / (t_last_token - t_first_token)."""
import json, time, urllib.request
URL="http://127.0.0.1:18300/v1/chat/completions"
def run(i):
    body={"model":"qwen3.8-flash-next","stream":True,"stream_options":{"include_usage":True},
          "max_tokens":256,"temperature":0.0,"ignore_eos":True,
          "chat_template_kwargs":{"enable_thinking":False},
          "messages":[{"role":"user","content":f"Count upward from {i*1000} in words, one number per line, and do not stop."}]}
    req=urllib.request.Request(URL,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    t0=time.monotonic(); first=last=None; n_chunks=0; usage=None
    with urllib.request.urlopen(req,timeout=300) as r:
        for raw in r:
            line=raw.decode().strip()
            if not line.startswith("data:") or line=="data: [DONE]": continue
            d=json.loads(line[5:])
            if d.get("usage"): usage=d["usage"]
            for c in d.get("choices",[]):
                if (c.get("delta") or {}).get("content"):
                    now=time.monotonic(); first=first or now; last=now; n_chunks+=1
    ct=usage["completion_tokens"]
    rate=(ct-1)/(last-first) if last and first and last>first else float('nan')
    print(f"run {i}  ttft {(first-t0)*1000:7.1f} ms  completion {ct}  decode {rate:6.2f} tok/s  (chunks {n_chunks})",flush=True)
    return rate
rates=[run(i) for i in range(1,6)]
rates.sort(); print(f"\nn=5  median {rates[2]:.2f} tok/s  min {rates[0]:.2f}  max {rates[-1]:.2f}  -- boot 8, MTP OFF")
