#!/usr/bin/env python3
"""Task 106 A.1/A.2 scratch reader. READ ONLY. No text column is selected."""
import sqlite3, json, bisect, statistics as st
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
def iso(s):
    if s is None: return None
    try: return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError: return datetime.strptime(s,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
def pct(xs,p):
    xs=sorted(xs)
    if not xs: return None
    k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)

EPOCH0, EPOCH1 = "2026-09-24T08:25:33", "2026-09-25T06:06:00"

print("== CONTROLS: a reader that returns zero is shown rows it must find ==")
for lab,q in [("ledger all-time","select count(*) from ledger"),
  ("sev_event all-time","select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event'"),
  ("sev_event in epoch","select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>=? and ts<?"),
  ("sev_aborted all-time","select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_aborted'"),
  ("sev_held all-time","select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_held'"),
  ("reachy PENDING in epoch","select count(*) from runs where session_id='reachy' and state='PENDING' and ts>=? and ts<?"),
  ]:
    args=(EPOCH0,EPOCH1) if q.count("?")==2 else ()
    print(f"  {lab:28s} {db.execute(q,args).fetchone()[0]}")
# window bound trap drive: a row known IN and one known OUT
r=db.execute("select ts from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>=? and ts<? order by ts limit 1",(EPOCH0,EPOCH1)).fetchone()
r2=db.execute("select ts from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts<? order by ts desc limit 1",(EPOCH0,)).fetchone()
print("  first row IN window :",r[0]," last row OUT (before):",r2[0])
print("  all-time control vs windowed (must differ):",
      db.execute("select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event'").fetchone()[0],
      db.execute("select count(*) from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>=? and ts<?",(EPOCH0,EPOCH1)).fetchone()[0])

# ---- sev_event rows -------------------------------------------------
FIELDS = ("at","started_at","call_ms","prompt_tokens","completion_tokens","form",
          "trigger","motion","novelty","vl_score","emitted","salience","confirmed",
          "passed_floor","novelty_mode")
sel=",".join(f"json_extract(json,'$.{f}')" for f in FIELDS)
sel+=",json_extract(json,'$.interval.fired_at'),json_extract(json,'$.clip.frames'),json_extract(json,'$.clip.duration_s')"
q=f"select ts,{sel} from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>='2026-09-19' order by ts"
EV=[]
for row in db.execute(q):
    d=dict(zip(("ts",)+FIELDS+("fired_at","frames","clip_s"), row))
    EV.append(d)
print(f"\nsev_event rows since 09-19: {len(EV)}")
def sub(t0,t1): return [e for e in EV if t0<=e["ts"]<t1]
E=sub(EPOCH0,EPOCH1)
print(f"epoch sev_event rows: {len(E)}  (tick counter said events=1300)")
pt=[e["prompt_tokens"] for e in E if e["prompt_tokens"]]
ct=[e["completion_tokens"] for e in E if e["completion_tokens"]]
cm=[e["call_ms"] for e in E if e["call_ms"]]
print(f"prompt_tokens: n={len(pt)} min={min(pt)} p50={pct(pt,50)} max={max(pt)} distinct={len(set(pt))}")
from collections import Counter
print("  prompt_tokens histogram (top 8):", Counter(pt).most_common(8))
print(f"completion_tokens: n={len(ct)} min={min(ct)} p50={pct(ct,50)} p90={pct(ct,90)} max={max(ct)} mean={st.mean(ct):.1f}")
print(f"call_ms: n={len(cm)} p50={pct(cm,50):.0f} p90={pct(cm,90):.0f} max={max(cm):.0f} mean={st.mean(cm):.0f} SUM={sum(cm)/1000:.0f}s")
# regression call_ms ~ a + b*completion_tokens
xs=[e["completion_tokens"] for e in E if e["call_ms"] and e["completion_tokens"] is not None]
ys=[e["call_ms"] for e in E if e["call_ms"] and e["completion_tokens"] is not None]
n=len(xs); mx=st.mean(xs); my=st.mean(ys)
b=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
a=my-b*mx
resid=[y-(a+b*x) for x,y in zip(xs,ys)]
ss_t=sum((y-my)**2 for y in ys); ss_r=sum(r*r for r in resid)
print(f"regression call_ms = {a:.0f} + {b:.1f}*completion_tokens   n={n} R2={1-ss_r/ss_t:.3f}  sd(resid)={st.pstdev(resid):.0f}ms")
