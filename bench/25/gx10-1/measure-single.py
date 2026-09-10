#!/usr/bin/env python3
"""One warm single-stream run at temperature 0; reports decode tok/s and the
spec-decode acceptance delta across the request. Not a Part E number when run
against an unpatched draft -- the caller labels it."""
import json,sys,time,urllib.request
S="http://192.168.200.2:8000"
def metrics():
    t=urllib.request.urlopen(S+"/metrics",timeout=20).read().decode()
    d={}
    for l in t.splitlines():
        for k in ("num_draft_tokens_total","num_accepted_tokens_total"):
            if l.startswith("vllm:spec_decode_"+k+"{"):
                d[k]=float(l.rsplit(" ",1)[1])
    return d
def run(name,prompt,maxtok):
    b0=metrics()
    body=json.dumps({"model":"deepseek-v4-flash-dspark",
        "messages":[{"role":"user","content":prompt}],
        "temperature":0,"max_tokens":maxtok,"stream":False}).encode()
    r=urllib.request.Request(S+"/v1/chat/completions",data=body,headers={"Content-Type":"application/json"})
    t0=time.time(); resp=json.load(urllib.request.urlopen(r,timeout=600)); t1=time.time()
    b1=metrics()
    u=resp["usage"]; ct=u["completion_tokens"]; el=t1-t0
    dd=b1.get("num_draft_tokens_total",0)-b0.get("num_draft_tokens_total",0)
    da=b1.get("num_accepted_tokens_total",0)-b0.get("num_accepted_tokens_total",0)
    acc=(100.0*da/dd) if dd else float("nan")
    print(f"  {name:16s} {ct:5d} tok in {el:7.2f} s = {ct/el:6.2f} tok/s | draft {dd:6.0f} accepted {da:6.0f} = {acc:5.1f}% acceptance")
    return ct/el,acc,resp["choices"][0]["message"]["content"]
if __name__=="__main__":
    print("== single stream, temperature 0, warm ==")
    a=run("count-to-100","Count from 1 to 100, separated by commas. Output only the numbers.",600)
    b=run("code","Write a Python function that merges two sorted lists into one sorted list, with a docstring and three doctests.",600)
    print()
    print(f"  count-to-100 answer starts: {a[2][:60]!r}")
    print(f"  code answer starts        : {b[2][:60]!r}")
