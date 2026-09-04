#!/usr/bin/env python3
"""Why is the floor stream at 100% timeout? Measure floor-shaped TTFT and total
time on an OTHERWISE IDLE server, with NO 1 s deadline."""
import sys, time, json, statistics
sys.path.insert(0,"/home/ryan/Repos/Hexapod/bench/01")
import httpx, loadgen as L
B="http://127.0.0.1:8000/v1"
ttfts=[]; tots=[]; cts=[]
with httpx.Client(timeout=60.0) as c:
    for k in range(10):
        rng=L.Rng(L.stream_seed("floor",k))
        msgs,mt,prio,_=None,None,None,None
        m=L.build_floor_messages(rng)
        msgs=m[0] if isinstance(m,tuple) else m
        body={"model":"tier-a","messages":msgs,"max_tokens":L.MAXTOK_FLOOR,
              "temperature":0.0,"stream":True,"stream_options":{"include_usage":True},
              "chat_template_kwargs":{"enable_thinking":False},"priority":1}
        t0=time.monotonic(); ttft=None; ct=None
        with c.stream("POST",f"{B}/chat/completions",json=body) as r:
            for line in r.iter_lines():
                if not line.startswith("data: "): continue
                d=line[6:]
                if d.strip()=="[DONE]": break
                o=json.loads(d)
                if o.get("usage"): ct=o["usage"].get("completion_tokens")
                ch=o.get("choices") or []
                if ch and (ch[0].get("delta") or {}).get("content") and ttft is None:
                    ttft=time.monotonic()-t0
        tot=time.monotonic()-t0
        ttfts.append(ttft); tots.append(tot); cts.append(ct)
        print(f"floor k={k} ttft={ttft:.3f}s total={tot:.3f}s completion_tokens={ct}")
good=[t for t in ttfts if t]
print(f"\nIDLE server, no deadline: floor TTFT mean {statistics.mean(good):.3f}s "
      f"median {statistics.median(good):.3f}s min {min(good):.3f}s max {max(good):.3f}s")
print(f"floor total  mean {statistics.mean(tots):.3f}s median {statistics.median(tots):.3f}s")
print(f"completion_tokens {cts}")
