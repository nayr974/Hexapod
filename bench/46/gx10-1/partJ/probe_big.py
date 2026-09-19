import json, time, urllib.request, random, sys
B="http://localhost:18300"; M="qwen3.8-flash-next"
def post(p,d,t=300):
    r=urllib.request.Request(B+p,data=json.dumps(d).encode(),headers={"Content-Type":"application/json"})
    return urllib.request.urlopen(r,timeout=t)
def ntok(msgs):
    return json.load(post("/tokenize",{"model":M,"messages":msgs}))["count"]
# build a ~31k-token stable body (deterministic, seeded)
random.seed(4646)
words=[]
vocab=("session region block sealed fold summary turn robot camera presence latency prefix cache token "
       "engine deadline verbatim ledger appraiser ambient nightly window quiet speech reply arrival wake "
       "detection floor patch watchdog probe measure bench headroom pool evict concurrency decode prefill").split()
for i in range(26000):
    words.append(random.choice(vocab))
body=" ".join(words)
SYS="You are a log-condensation utility. Below is a transcript region.\n\n"+body
def ttft(sysmsg,usr,mx=1):
    msgs=[{"role":"system","content":sysmsg},{"role":"user","content":usr}]
    d={"model":M,"messages":msgs,"max_tokens":mx,"temperature":0,"stream":True,
       "stream_options":{"include_usage":True}}
    t0=time.perf_counter(); first=None; usage=None
    resp=post("/v1/chat/completions",d)
    for line in resp:
        line=line.decode().strip()
        if not line.startswith("data: "): continue
        p=line[6:]
        if p=="[DONE]": break
        o=json.loads(p)
        if o.get("usage"): usage=o["usage"]
        ch=o.get("choices") or []
        if first is None and ch and (ch[0].get("delta") or {}).get("content") is not None:
            first=time.perf_counter()-t0
    return (first*1000 if first else None), usage
sysn=ntok([{"role":"system","content":SYS},{"role":"user","content":"x"}])
print(json.dumps({"stage":"sizing","sys_plus_tiny_tokens":sysn}),flush=True)
out=[]
for i,label in enumerate(["cold","warm1","warm2","warm3"]):
    usr=f"Summarise in one word. probe id {i} {'q'*i}"
    ms,u=ttft(SYS,usr)
    rec={"call":label,"ttft_ms":round(ms,1) if ms else None,"usage":u,"t":time.time()}
    out.append(rec); print(json.dumps(rec),flush=True)
    time.sleep(2)
json.dump(out,open("bench/46/gx10-1/partJ/bigcache.json","w"),indent=1)
