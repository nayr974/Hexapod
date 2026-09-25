#!/usr/bin/env python3
"""106 A.2: TTFT on Ryan's turns vs SEV describe proximity. READ ONLY."""
import sqlite3, json, bisect, statistics as st, math
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
def iso(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
    return None
def pct(xs,p):
    xs=sorted(xs)
    if not xs: return None
    k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)

ERA="2026-09-19T05:35:08"   # first sev.described on the tick row (results 100 F.4)

# describe windows we can see at all
W=[]
for s,a,c in db.execute("""select json_extract(json,'$.started_at'),json_extract(json,'$.at'),
        json_extract(json,'$.call_ms') from ledger where writer='perception.sev'
        and json_extract(json,'$.event')='sev_event' and ts>=?""",(ERA,)):
    t=iso(s)
    if t and c: W.append((t,t+c/1000.0))
W.sort(); S=[w[0] for w in W]; E=sorted(w[1] for w in W)
print(f"known (event) describe windows in era: {len(W)}")

q="""select p.ts, p.run_id, s.ttft_ms, f.prompt_tokens, f.cached_tokens, f.completion_tokens, f.state, f.total_ms
 from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING'
 left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR')
 where p.session_id='reachy' and p.state='PENDING' and p.ts>=? order by p.ts"""
T=[dict(zip(("ts","run_id","ttft","ptok","cach","ctok","fstate","total"),r)) for r in db.execute(q,(ERA,))]
print(f"Ryan turns with TTFT in era: {len(T)}")

def overlaps(t):
    i=bisect.bisect_right(S,t)-1
    while i>=0 and S[i]>t-30:
        if W[i][1]>=t: return True
        i-=1
    return False
def last_end_before(t):
    i=bisect.bisect_right(E,t)-1
    return (t-E[i]) if i>=0 else None
def next_start_after(t):
    i=bisect.bisect_left(S,t)
    return (S[i]-t) if i<len(S) else None

for r in T:
    t=iso(r["ts"]); r["t"]=t
    r["inflight"]=overlaps(t)
    r["since_end"]=last_end_before(t)
    r["to_next"]=next_start_after(t)
    r["unc"]=(r["ptok"]-r["cach"]) if (r["ptok"] is not None and r["cach"] is not None) else None

def arm(name, sel):
    xs=[r["ttft"] for r in sel]
    u=[r["unc"] for r in sel if r["unc"] is not None]
    print(f"  {name:46s} n={len(sel):4d} ttft p50={pct(xs,50):7.1f} p90={pct(xs,90):8.1f} mean={st.mean(xs):7.1f} max={max(xs):7.0f} | uncached p50={pct(u,50) if u else None}")
    return xs

print("\n== A.2 arms, whole SEV era (09-19 05:35Z .. now), session=reachy only ==")
a_in = arm("A  in flight at PENDING (event describe)", [r for r in T if r["inflight"]])
a_1s = arm("B  event describe ENDED <=1.0 s before",  [r for r in T if not r["inflight"] and r["since_end"] is not None and r["since_end"]<=1.0])
a_2s = arm("B' event describe ENDED <=2.0 s before",  [r for r in T if not r["inflight"] and r["since_end"] is not None and r["since_end"]<=2.0])
a_cl = arm("C  no event describe within +-10 s",      [r for r in T if not r["inflight"] and (r["since_end"] is None or r["since_end"]>10) and (r["to_next"] is None or r["to_next"]>10)])
a_all= arm("D  all turns",                            T)

# power line, written before reading the deltas
sd=st.pstdev(a_cl)
for nm,arr in (("A",a_in),("B",a_1s)):
    if arr:
        mde=2.8016*sd*math.sqrt(1/len(arr)+1/len(a_cl))
        print(f"  POWER: arm {nm} n={len(arr)} vs C n={len(a_cl)} sd(C)={sd:.0f} -> MDE in means = {mde:.0f} ms")
print(f"  delta A-C: p50 {pct(a_in,50)-pct(a_cl,50):+.1f} ms  p90 {pct(a_in,90)-pct(a_cl,90):+.1f} ms  mean {st.mean(a_in)-st.mean(a_cl):+.1f}")
if a_1s: print(f"  delta B-C: p50 {pct(a_1s,50)-pct(a_cl,50):+.1f} ms  p90 {pct(a_1s,90)-pct(a_cl,90):+.1f} ms  mean {st.mean(a_1s)-st.mean(a_cl):+.1f}")

# confounder: uncached tokens
print("\n== confounder check: TTFT vs uncached prefix tokens (all turns) ==")
band=[(0,0),(1,400),(401,1000),(1001,100000)]
for lo,hi in band:
    sel=[r for r in T if r["unc"] is not None and lo<=r["unc"]<=hi]
    if sel:
        xs=[r["ttft"] for r in sel]
        print(f"  uncached {lo}-{hi}: n={len(sel):4d} ttft p50={pct(xs,50):7.1f} p90={pct(xs,90):8.1f}")
# restricted comparison inside the dominant band
print("\n== A vs C restricted to the dominant uncached band ==")
from collections import Counter
c=Counter()
for r in T:
    if r["unc"] is not None: c[(r["unc"]//200)*200]+=1
print("  uncached histogram (bucket of 200):", c.most_common(6))
