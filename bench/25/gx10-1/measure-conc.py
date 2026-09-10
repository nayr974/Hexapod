#!/usr/bin/env python3
"""Part E.3: concurrency 6 for ten minutes against the head. Reports aggregate
tok/s, per-request latency, failures, and the spec-decode acceptance delta."""
import json,time,threading,urllib.request,statistics,sys
S="http://192.168.200.2:8000"; CONC=6; DUR=600
PROMPTS=["Explain in detail how a hexapod robot maintains static stability while walking.",
         "Write a Python class implementing a priority queue with a heap, fully documented.",
         "Summarise the tradeoffs between tensor parallelism and pipeline parallelism.",
         "Describe the difference between speculative decoding and beam search.",
         "Write a short technical note on RoCE v2 GID selection on multi-NIC hosts.",
         "Explain KV cache quantisation and when it costs accuracy."]
def metrics():
    t=urllib.request.urlopen(S+"/metrics",timeout=20).read().decode(); d={}
    for l in t.splitlines():
        for k in ("num_draft_tokens_total","num_accepted_tokens_total"):
            if l.startswith("vllm:spec_decode_"+k+"{"): d[k]=float(l.rsplit(" ",1)[1])
    return d
stop=threading.Event(); lock=threading.Lock(); toks=[0]; reqs=[0]; fails=[0]; lat=[]
def worker(i):
    n=0
    while not stop.is_set():
        body=json.dumps({"model":"deepseek-v4-flash-dspark","messages":[{"role":"user","content":PROMPTS[(i+n)%len(PROMPTS)]}],
            "temperature":0,"max_tokens":256}).encode()
        r=urllib.request.Request(S+"/v1/chat/completions",data=body,headers={"Content-Type":"application/json"})
        t0=time.time()
        try:
            resp=json.load(urllib.request.urlopen(r,timeout=300)); dt=time.time()-t0
            with lock: toks[0]+=resp["usage"]["completion_tokens"]; reqs[0]+=1; lat.append(dt)
        except Exception:
            with lock: fails[0]+=1
        n+=1
b0=metrics(); T0=time.time()
print(f"  start {time.strftime('%H:%M:%SZ',time.gmtime())}  concurrency {CONC}, {DUR}s")
ths=[threading.Thread(target=worker,args=(i,),daemon=True) for i in range(CONC)]
[t.start() for t in ths]
while time.time()-T0 < DUR:
    time.sleep(30)
    with lock: print(f"    +{int(time.time()-T0):4d}s  reqs={reqs[0]:4d} toks={toks[0]:7d} agg={toks[0]/(time.time()-T0):7.1f} tok/s fails={fails[0]}",flush=True)
stop.set(); [t.join(timeout=310) for t in ths]
EL=time.time()-T0; b1=metrics()
dd=b1.get("num_draft_tokens_total",0)-b0.get("num_draft_tokens_total",0)
da=b1.get("num_accepted_tokens_total",0)-b0.get("num_accepted_tokens_total",0)
print(f"  end   {time.strftime('%H:%M:%SZ',time.gmtime())}")
print()
print(f"  elapsed        : {EL:.1f} s")
print(f"  requests       : {reqs[0]} completed, {fails[0]} failed")
print(f"  output tokens  : {toks[0]}")
print(f"  AGGREGATE      : {toks[0]/EL:.1f} tok/s   (guide's reference: 197 tok/s)")
if lat: print(f"  latency        : median {statistics.median(lat):.2f} s, min {min(lat):.2f}, max {max(lat):.2f}")
print(f"  draft {dd:.0f} accepted {da:.0f} = {100.0*da/dd if dd else float('nan'):.1f}% acceptance")
