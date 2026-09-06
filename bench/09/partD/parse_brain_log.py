import re, sqlite3, datetime as dt, statistics as st, json, os
LOG=os.path.expanduser("~/.local/state/hexapod/log/brain.log")
def ts(s):
    return dt.datetime.strptime("2026-09-06 "+s,"%Y-%m-%d %H:%M:%S,%f")
lines=[l.rstrip("\n") for l in open(LOG,errors="replace")]
ev=[]
for l in lines:
    m=re.match(r"^(\d\d:\d\d:\d\d,\d\d\d) ",l[11:] if l[:4]=="2026" else "")
    if l[:4]!="2026": continue
    t=ts(l[11:23]); rest=l[23:]
    ev.append((t,rest))
W0=ts("07:14:00,000")
ev=[(t,r) for t,r in ev if t>=W0]
def find(pat):
    return [(t,r) for t,r in ev if re.search(pat,r)]
vad=[(t,float(re.search(r"end of speech ([\d.]+) s",r).group(1)),float(re.search(r"at audio ([\d.]+) s",r).group(1))) for t,r in find(r"VAD speech_end")]
fin=[(t,re.search(r"turn ended \(([^)]*)\): (.*)$",r).group(2)) for t,r in find(r"turn ended")]
sockopen=[t for t,r in find(r"socket open on session")]
sockclose=[t for t,r in find(r"socket closed on session")]
health=[t for t,r in find(r"GET http://127\.0\.0\.1:8013/health")]
speech=[t for t,r in find(r"POST http://127\.0\.0\.1:8013/v1/audio/speech")]
chat=[t for t,r in find(r"POST http://127\.0\.0\.1:8000/v1/chat/completions")]
db=sqlite3.connect("bench/09/partD/store-snapshot.sqlite")
rows=db.execute("select run_id,state,ts,ttft_ms,total_ms,prompt_tokens,cached_tokens,completion_tokens,error from runs where ts>='2026-09-06T07:14' order by id").fetchall()
runs={}
for rid,state,t,ttft,tot,pt,ct,cot,err in rows:
    r=runs.setdefault(rid,{})
    r[state]={"ts":dt.datetime.strptime(t,"%Y-%m-%dT%H:%M:%S.%fZ"),"ttft":ttft,"total":tot,"pt":pt,"ct":ct,"cot":cot,"err":err}
    r.setdefault("order",len(runs))
order=[rid for rid,_,_,_,_,_,_,_,_ in rows]
seen=[]
for rid in order:
    if rid not in seen: seen.append(rid)
turns={r[0]:r[1] for r in db.execute("select run_id,text from turns where role='assistant' and ts>='2026-09-06T07:14'")}
out=[]
for i,(rid) in enumerate(seen):
    R=runs[rid]
    vt,eos_audio,at_audio=vad[i]
    silence=at_audio-eos_audio
    eos=vt-dt.timedelta(seconds=silence)
    ft,text=fin[i]
    pend=R["PENDING"]["ts"]
    term=[k for k in ("FINAL","ERROR","ABORTED") if k in R][0]
    T=R[term]
    stream=R.get("STREAMING")
    so=sockopen[i]; sc=sockclose[i]
    # tts requests inside [so, sc]
    reqs=[t for t in speech if so<=t<=sc+dt.timedelta(seconds=1)]
    hl=[t for t in health if so<=t<=sc]
    out.append(dict(n=i+1,rid=rid,text=text,reply=turns.get(rid,""),eos=eos,vadlog=vt,final=ft,pend=pend,
        stream=stream["ts"] if stream else None, ttft=T["ttft"] or (stream["ttft"] if stream else None),
        total=T["total"], pt=T["pt"], ct=T["ct"], cot=T["cot"], err=T["err"], term=term,
        so=so, sc=sc, reqs=reqs, health=hl, termts=T["ts"], eos_audio=eos_audio, silence=silence))
def f(t): return t.strftime("%H:%M:%S.%f")[:-3] if t else "—"
def d(a,b): return (b-a).total_seconds() if a and b else None
print("n | rid | transcript | EOS | final | chat.send(PENDING) | ttft_ms | first delta | 1st TTS req | last TTS req | sock close | term | cot | tok/s")
for o in out:
    ms=lambda x: f"{x:.3f}" if x is not None else "—"
    toks = o["cot"]/( (o["total"]-(o["ttft"] or 0))/1000 ) if o["cot"] and o["total"] and o["ttft"] else None
    print(" | ".join([str(o["n"]),o["rid"],o["text"][:45],f(o["eos"]),f(o["final"]),f(o["pend"]),str(o["ttft"]),
        f(o["stream"]),f(o["reqs"][0]) if o["reqs"] else "—", f(o["reqs"][-1]) if o["reqs"] else "—", f(o["sc"]),o["term"],str(o["cot"]),
        f"{toks:.2f}" if toks else "—"]))
print()
print("=== deltas (s) ===")
print("n | STT gap EOS->final | brain final->chat.send | TierA chat.send->TTFT | TTFT->1st TTS req | EOS->1st TTS req | EOS->TTFT | tail: lastTok->sockClose | nTTSreq")
p=[]
for o in out:
    a=d(o["eos"],o["final"]); b=d(o["final"],o["pend"]); c=(o["ttft"]/1000) if o["ttft"] else None
    e=d(o["stream"],o["reqs"][0]) if (o["stream"] and o["reqs"]) else None
    tot=d(o["eos"],o["reqs"][0]) if o["reqs"] else None
    eosttft=d(o["eos"],o["stream"]) if o["stream"] else None
    tail=d(o["termts"],o["sc"])
    if tot: p.append(tot)
    fm=lambda x: f"{x:.3f}" if x is not None else "—"
    print(" | ".join([str(o["n"]),fm(a),fm(b),fm(c),fm(e),fm(tot),fm(eosttft),fm(tail),str(len(o["reqs"]))]))
def pct(v,q):
    v=sorted(v); k=(len(v)-1)*q; lo=int(k); hi=min(lo+1,len(v)-1)
    return v[lo]+(v[hi]-v[lo])*(k-lo)
print()
print("EOS->first TTS request: n=%d p50=%.3f p95=%.3f min=%.3f max=%.3f"%(len(p),pct(p,.5),pct(p,.95),min(p),max(p)))
q=[x for o,x in zip(out,p) if o["term"]=="FINAL"]
print()
for o in out:
    print(o["n"],o["rid"],"REQS",[f(t) for t in o["reqs"]],"gaps",[f"{(o['reqs'][i+1]-o['reqs'][i]).total_seconds():.2f}" for i in range(len(o["reqs"])-1)],"last->close %.2f"%d(o["reqs"][-1],o["sc"]) if o["reqs"] else "")
print()
for o in out:
    print("---",o["n"],o["rid"],repr(o["text"]))
    print("   reply:",repr(o["reply"]),"chars=",len(o["reply"] or ""))
