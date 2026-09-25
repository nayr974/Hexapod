#!/usr/bin/env python3
"""106 A.1.4b: what the aborted describes cost the turn that caused them."""
import sqlite3, bisect, statistics as st, math, random
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
def pct(xs,p):
    xs=sorted(xs)
    if not xs: return None
    k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)
AB=[(T(r[0]),r[1],r[2]) for r in db.execute(
 """select ts,json_extract(json,'$.regime'),json_extract(json,'$.elapsed_since_post_ms')
    from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_aborted' order by ts""")]
HD=[T(r[0]) for r in db.execute(
 """select ts from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_held' order by ts""")]
TU=[]
for ts,ttft,pt,ca in db.execute(
 """select p.ts,s.ttft_ms,f.prompt_tokens,f.cached_tokens from runs p
    join runs s on s.run_id=p.run_id and s.state='STREAMING'
    left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR')
    where p.session_id='reachy' and p.state='PENDING' and p.ts>='2026-09-20T21:44:45' order by p.ts"""):
    TU.append((T(ts),ttft,(pt-ca) if pt is not None and ca is not None else None,ts))
TT=[x[0] for x in TU]
print(f"turns since the first sev_aborted row (2026-09-20T21:44:45Z): {len(TU)}")
def next_turn(t, win=30.0):
    i=bisect.bisect_left(TT,t)
    return TU[i] if i<len(TU) and TU[i][0]-t<=win else None
matched=[]; unmatched=0
for t,reg,ms in AB:
    nt=next_turn(t)
    if nt: matched.append((t,reg,ms,nt))
    else: unmatched+=1
print(f"sev_aborted rows: {len(AB)}; matched to a turn beginning within 30 s: {len(matched)}, unmatched {unmatched}")
xs=[m[3][1] for m in matched]
# control: turns with no abort and no held within 30 s before
ABT=[a[0] for a in AB]
ctrl=[]
for t,ttft,unc,ts in TU:
    i=bisect.bisect_right(ABT,t)-1
    near = i>=0 and t-ABT[i]<=30
    j=bisect.bisect_right(HD,t)-1
    nearh = j>=0 and t-HD[j]<=30
    if not near and not nearh: ctrl.append(ttft)
print(f"  ABORT-CAUSING turns : n={len(xs):3d} ttft p50={pct(xs,50):.0f} p90={pct(xs,90):.0f} max={max(xs)}")
print(f"  control (no abort/hold within 30 s): n={len(ctrl):3d} ttft p50={pct(ctrl,50):.0f} p90={pct(ctrl,90):.0f}")
print(f"  delta p50 = {pct(xs,50)-pct(ctrl,50):+.0f} ms")
def mwu(a,b):
    xs=[(v,0) for v in a]+[(v,1) for v in b]; xs.sort(); n=len(xs); R=[0.0]*n; i=0
    while i<n:
        j=i
        while j+1<n and xs[j+1][0]==xs[i][0]: j+=1
        r=(i+j)/2.0+1
        for k in range(i,j+1): R[k]=r
        i=j+1
    r1=sum(R[k] for k in range(n) if xs[k][1]==0); n1,n2=len(a),len(b)
    U=r1-n1*(n1+1)/2.0; mu=n1*n2/2.0
    from collections import Counter
    c=Counter(v for v,_ in xs); tie=sum(t**3-t for t in c.values())
    sd=math.sqrt(n1*n2/12.0*((n+1)-tie/(n*(n-1)))); z=(U-mu)/sd
    return z, 2*(1-0.5*(1+math.erf(abs(z)/math.sqrt(2))))
z,p=mwu(xs,ctrl); print(f"  Mann-Whitney z={z:.2f} p={p:.3f}")
sd=st.pstdev(ctrl)
print(f"  POWER: sd(control)={sd:.0f} -> MDE in means = {2.8016*sd*math.sqrt(1/len(xs)+1/len(ctrl)):.0f} ms  (n={len(xs)} vs {len(ctrl)})")
print("\n  regimes of the matched aborts:", {r:sum(1 for m in matched if m[1]==r) for r in set(m[1] for m in matched)})
print(f"  elapsed_since_post_ms on matched aborts: p50={pct([m[2] for m in matched],50):.0f} max={max(m[2] for m in matched):.0f}")
