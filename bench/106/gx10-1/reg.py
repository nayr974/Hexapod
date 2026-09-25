#!/usr/bin/env python3
"""Per-interval least squares: engine inference seconds ~ SEV describes + gateway tier-A calls."""
import sqlite3, collections, json, bisect
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
rows=collections.defaultdict(dict)
for line in open("metrics_series.txt"):
    p=line.split()
    if len(p)==3: rows[p[0]][p[1]]=float(p[2])
ts=sorted(rows)
# describe count as a step function of time from the tick rows (cumulative)
tk=[(T(r[0]),r[1]) for r in db.execute(
 """select ts,json_extract(json,'$.stage_counters.sev.described') from ledger
    where writer='perception.tick' and json_extract(json,'$.event')='tick_summary'
    and ts>='2026-09-25T06:00' order by ts""")]
TK=[x[0] for x in tk]
def desc_at(t):
    i=bisect.bisect_right(TK,t)-1
    return tk[i][1] if i>=0 else None
gw=[(T(r[0]),) for r in db.execute(
 """select ts from ledger where source='model_gateway' and ts>='2026-09-25T06:00' order by ts""")]
GWA=[]
for t,j in db.execute("select ts,json from ledger where source='model_gateway' and ts>='2026-09-25T06:00' order by ts"):
    o=json.loads(j)
    if isinstance(o,str): o=json.loads(o)
    if o.get("tier")=="a": GWA.append(T(t))
GWA.sort()
X=[]
for a,b in zip(ts,ts[1:]):
    ta,tb=T(a),T(b)
    da,dbv=desc_at(ta),desc_at(tb)
    if da is None or dbv is None: continue
    ns=dbv-da
    ng=sum(1 for g in GWA if ta<=g<tb)
    dy=rows[b].get("vllm:request_inference_time_seconds_sum",0)-rows[a].get("vllm:request_inference_time_seconds_sum",0)
    dn=(rows[b].get("vllm:success_stop",0)+rows[b].get("vllm:success_length",0))-(rows[a].get("vllm:success_stop",0)+rows[a].get("vllm:success_length",0))
    X.append((ns,ng,dy,dn,tb-ta))
print(f"intervals: {len(X)}  total SEV(step) {sum(x[0] for x in X)}  gwA {sum(x[1] for x in X)}  completions {sum(x[3] for x in X):.0f}  inference {sum(x[2] for x in X):.1f}s")
# 2-var least squares without intercept: y = b1*ns + b2*ng
import itertools
S11=sum(x[0]*x[0] for x in X); S12=sum(x[0]*x[1] for x in X); S22=sum(x[1]*x[1] for x in X)
Sy1=sum(x[0]*x[2] for x in X); Sy2=sum(x[1]*x[2] for x in X)
det=S11*S22-S12*S12
if det:
    b1=(S22*Sy1-S12*Sy2)/det; b2=(S11*Sy2-S12*Sy1)/det
    print(f"  fit: inference_s = {b1:.3f} * SEV_describes + {b2:.3f} * gateway_tierA_calls")
# simple subtraction using a warm cost estimate
tot_inf=sum(x[2] for x in X); nsev=sum(x[0] for x in X); ngw=sum(x[1] for x in X)
for warm_s in (0.3,0.5,0.8):
    print(f"  if a warm costs {warm_s}s of inference: SEV per describe = {(tot_inf-ngw*warm_s)/nsev:.3f}s")
