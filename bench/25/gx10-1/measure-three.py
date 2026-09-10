#!/usr/bin/env python3
import json,time,urllib.request,statistics
S="http://192.168.200.2:8000"
def metrics():
    t=urllib.request.urlopen(S+"/metrics",timeout=20).read().decode(); d={}
    for l in t.splitlines():
        for k in ("num_draft_tokens_total","num_accepted_tokens_total"):
            if l.startswith("vllm:spec_decode_"+k+"{"): d[k]=float(l.rsplit(" ",1)[1])
    return d
def one(prompt,maxtok):
    b0=metrics()
    body=json.dumps({"model":"deepseek-v4-flash-dspark","messages":[{"role":"user","content":prompt}],
        "temperature":0,"max_tokens":maxtok,"stream":False}).encode()
    r=urllib.request.Request(S+"/v1/chat/completions",data=body,headers={"Content-Type":"application/json"})
    t0=time.time(); resp=json.load(urllib.request.urlopen(r,timeout=900)); t1=time.time()
    b1=metrics(); ct=resp["usage"]["completion_tokens"]; el=t1-t0
    dd=b1.get("num_draft_tokens_total",0)-b0.get("num_draft_tokens_total",0)
    da=b1.get("num_accepted_tokens_total",0)-b0.get("num_accepted_tokens_total",0)
    return ct/el,(100.0*da/dd if dd else float('nan')),ct,el,resp["choices"][0]["message"]["content"]
CASES=[("count-to-100","Count from 1 to 100, separated by commas. Output only the numbers.",600),
       ("code","Write a Python function that merges two sorted lists into one sorted list, with a docstring and three doctests.",600),
       ("prose","Write three paragraphs about why hexapod robots are stable walkers.",600)]
print("== PART E.2: PATCH 4 PRESENT (6 refs, verified) ==")
print("== single stream, temperature 0, warm, three runs each ==")
for name,p,mt in CASES:
    rs=[]
    for i in range(3):
        tps,acc,ct,el,txt=one(p,mt); rs.append((tps,acc))
        print(f"  {name:14s} run{i+1}  {ct:4d} tok  {el:6.2f} s  {tps:6.2f} tok/s  acceptance {acc:5.1f}%")
    print(f"  {name:14s} MEDIAN {statistics.median(r[0] for r in rs):6.2f} tok/s   acceptance median {statistics.median(r[1] for r in rs):5.1f}%")
    print()
