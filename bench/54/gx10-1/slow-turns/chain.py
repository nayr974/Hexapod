import sqlite3, json, datetime as dt, statistics as st, sys

DB="/home/ryan/.local/share/hexapod/hexapod.db"
con=sqlite3.connect("file:%s?mode=ro"%DB, uri=True)

def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z","+00:00"))

def rows(a,b):
    q="""select json from ledger where source='gateway'
         and json_extract(json,'$.event')='turn_marks'
         and json_extract(json,'$.session_id')='reachy'
         and json_extract(json,'$.anchor_ts')>=? and json_extract(json,'$.anchor_ts')<?
         order by json_extract(json,'$.anchor_ts')"""
    out=[]
    for (j,) in con.execute(q,(a,b)):
        d=json.loads(j); out.append(d)
    return out

def stitch(rs):
    turns=[]
    stt=[r for r in rs if r.get("anchor")=="speech_end"]
    drv=[r for r in rs if r.get("anchor")=="attach"]
    for s in stt:
        t_eos=ts(s["anchor_ts"])
        m=s["marks_ms"]
        if "final" not in m: continue
        t_final=t_eos+dt.timedelta(milliseconds=m["final"])
        # first driven row whose attach is after final and within 30s
        cand=[d for d in drv if 0 <= (ts(d["anchor_ts"])-t_final).total_seconds() <= 30]
        d=cand[0] if cand else None
        t={"eos_ts":s["anchor_ts"],"words":s.get("transcript_words"),
           "eos_to_final":m["final"],"eos_to_commit":m.get("commit")}
        if d:
            dm=d["marks_ms"]; ch=d["chain"]
            t_attach=ts(d["anchor_ts"])
            t["final_to_first_token"]=(t_attach-t_final).total_seconds()*1000.0
            t["first_token_to_first_clause"]=ch.get("attach_to_first_clause_ms")
            t["first_clause_to_first_audio"]=ch.get("first_clause_to_first_audio_ms")
            if dm.get("first_heard") is not None:
                t["eos_to_first_heard"]=(t_attach+dt.timedelta(milliseconds=dm["first_heard"])-t_eos).total_seconds()*1000.0
            t["attach_ts"]=d["anchor_ts"]
        turns.append(t)
    return turns

LEGS=["eos_to_final","final_to_first_token","first_token_to_first_clause",
      "first_clause_to_first_audio","eos_to_first_heard"]

def pct(v,p):
    v=sorted(v)
    if not v: return None
    if len(v)==1: return v[0]
    k=(len(v)-1)*p
    f=int(k); c=min(f+1,len(v)-1)
    return v[f]+(v[c]-v[f])*(k-f)

def table(name,turns):
    print("=== %s  (turns with eos: %d) ==="%(name,len(turns)))
    print("%-30s %4s %9s %9s %9s"%("leg","n","p50","p95","max"))
    for leg in LEGS:
        v=[t[leg] for t in turns if t.get(leg) is not None]
        if not v:
            print("%-30s %4d %9s %9s %9s"%(leg,0,"-","-","-")); continue
        print("%-30s %4d %9.1f %9.1f %9.1f"%(leg,len(v),pct(v,.5),pct(v,.95),max(v)))
    print()

W={
 "TONIGHT 2026-09-20 19:21:28Z-20:55Z (since brain restart)":("2026-09-20T19:21:28Z","2026-09-20T20:55:00Z"),
 "YESTERDAY 2026-09-19 19:21:28Z-20:55Z (same wall hours)":("2026-09-19T19:21:28Z","2026-09-19T20:55:00Z"),
}
allt={}
for k,(a,b) in W.items():
    t=stitch(rows(a,b)); allt[k]=t; table(k,t)

print("--- TONIGHT per-turn ---")
for t in allt[list(W)[0]]:
    print(t["eos_ts"], "w=%s"%t["words"], " ".join("%s=%.0f"%(l.split("_to_")[0][:3]+">"+l.split("_to_")[-1][:5], t[l]) for l in LEGS if t.get(l) is not None))
print()
print("--- YESTERDAY per-turn ---")
for t in allt[list(W)[1]]:
    print(t["eos_ts"], "w=%s"%t["words"], " ".join("%s=%.0f"%(l.split("_to_")[0][:3]+">"+l.split("_to_")[-1][:5], t[l]) for l in LEGS if t.get(l) is not None))
