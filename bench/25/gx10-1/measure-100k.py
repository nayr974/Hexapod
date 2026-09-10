#!/usr/bin/env python3
"""Part E.4: one ~100k-token prompt, streamed, measuring TTFT and decode rate,
with a verifiable answer buried mid-prompt so a fast wrong answer cannot pass."""
import json,time,urllib.request,sys
S="http://192.168.200.2:8000"
q=open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/longprompt.txt').read()
def ntok(t):
    r=urllib.request.Request(S+"/tokenize",data=json.dumps({"model":"deepseek-v4-flash-dspark","prompt":t}).encode(),headers={"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(r,timeout=180)).get("count")
n=ntok(q)
body=json.dumps({"model":"deepseek-v4-flash-dspark","messages":[{"role":"user","content":q}],
    "temperature":0,"max_tokens":64,"stream":True}).encode()
req=urllib.request.Request(S+"/v1/chat/completions",data=body,headers={"Content-Type":"application/json"})
print(f"  prompt tokens : {n}")
print(f"  START (UTC)   : {time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}",flush=True)
t0=time.time(); ttft=None; out=[]; ntokens=0
with urllib.request.urlopen(req,timeout=1200) as r:
    for raw in r:
        line=raw.decode('utf-8','replace').strip()
        if not line.startswith('data: '): continue
        d=line[6:]
        if d=='[DONE]': break
        try: j=json.loads(d)
        except: continue
        delta=j.get('choices',[{}])[0].get('delta',{}).get('content')
        if delta:
            if ttft is None: ttft=time.time()-t0
            out.append(delta); ntokens+=1
t1=time.time()
print(f"  END   (UTC)   : {time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}")
print(f"  TTFT          : {ttft:.2f} s   -> prefill {n/ttft:,.0f} tok/s   (guide's reference: 2,639 tok/s)")
print(f"  decode        : {ntokens} tok in {t1-t0-ttft:.2f} s = {ntokens/(t1-t0-ttft):.2f} tok/s")
print(f"  total         : {t1-t0:.2f} s")
ans="".join(out)
print(f"  answer        : {ans.strip()[:120]!r}")
print(f"  CORRECT?      : {'YES -- 48273 found' if '48273' in ans else 'NO -- expected 48273'}")
