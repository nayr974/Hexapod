#!/usr/bin/env python3
"""Third route: the probe's own behaviour, a 2x2 on the tail, and a matched pairing."""
import sqlite3, json, bisect, math, statistics as st
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
def iso(s): return None if s is None else datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
db=sqlite3.connect(DB,uri=True)

G=[]
for (j,) in db.execute("""SELECT json FROM ledger WHERE writer='perception.gist'
      AND json_extract(json,'$.event')='gist_call' ORDER BY ts"""):
    d=json.loads(j); s=iso(d.get("started_at"))
    if s and d.get("call_ms"): G.append((s,s+d["call_ms"]/1000.0))
G.sort(); GS=[g[0] for g in G]

T=[]
for (j,) in db.execute("""SELECT json FROM ledger WHERE json_extract(json,'$.event')='tts_trace'
      AND json_extract(json,'$.reason')='audio_end' AND json_extract(json,'$.session_id')='reachy'
      ORDER BY ts"""):
    d=json.loads(j); t0=iso(d.get("t0_ts"))
    cl=sorted(d.get("clauses",[]),key=lambda c:c["index"]); c0=next((c for c in cl if c["index"]==0),None)
    tot=d.get("totals") or {}
    end=tot.get("t_last_sent_ms") or tot.get("t_last_chunk_ms")
    if not (t0 and c0 and end): continue
    if c0.get("t_request_ms") is None or c0.get("t_engine_first_byte_ms") is None: continue
    T.append(dict(t0=t0,t_req=t0+c0["t_request_ms"]/1000.0,t_end=t0+end/1000.0,
                  fb=c0["t_engine_first_byte_ms"]-c0["t_request_ms"]))
T.sort(key=lambda r:r["t_req"])
pe=None
for r in T:
    r["sil"]=None if pe is None else r["t_req"]-pe
    pe=max(pe or 0,r["t_end"])

GS_MIN,GE_MAX=GS[0],max(e for s,e in G)
def near(t):
    i=bisect.bisect_left(GS,t); b=1e9
    for k in (i-1,i):
        if 0<=k<len(GS): b=min(b,abs(GS[k]-t))
    return b
pop=[r for r in T if GS_MIN<=r["t_req"]<=GE_MAX and near(r["t_req"])<=180.0]
def inf(t):
    i=bisect.bisect_right(GS,t)-1
    return i>=0 and G[i][1]>=t
for r in pop: r["inf"]=inf(r["t_req"])
print(f"population {len(pop)}  in-flight {sum(r['inf'] for r in pop)}")

# --- the probe's shape: gist start relative to the nearest reply's AUDIO END
ends=sorted(r["t_end"] for r in T)
rel=[]
for s in GS:
    i=bisect.bisect_right(ends,s)-1
    if i>=0 and s-ends[i]<=120: rel.append(s-ends[i])
buckets={}
for v in rel:
    b=int(v//5)*5; buckets[b]=buckets.get(b,0)+1
print("\nPROBE SHAPE: gist starts in the 120 s after a reply's audio end, 5 s buckets")
print("  ", sorted(buckets.items())[:8], "...")
print(f"  gist starts 0-5 s after audio end: {buckets.get(0,0)};  "
      f"gist starts BEFORE an audio end but after its t0 (the 8): see A.3")

# --- 2x2 Fisher on the tail
def fisher(a,b,c,d):
    def lf(n): return math.lgamma(n+1)
    def p(a,b,c,d):
        return math.exp(lf(a+b)+lf(c+d)+lf(a+c)+lf(b+d)-lf(a+b+c+d)-lf(a)-lf(b)-lf(c)-lf(d))
    p0=p(a,b,c,d); tot=0.0
    for i in range(0,min(a+b,a+c)+1):
        j,k,l=a+b-i,a+c-i,d-(a-i)
        if j<0 or k<0 or l<0: continue
        q=p(i,j,k,l)
        if q<=p0*1.0000001: tot+=q
    return tot
for thr in (800,1000,1500):
    a=sum(1 for r in pop if r["inf"] and r["fb"]>thr)
    b=sum(1 for r in pop if r["inf"] and r["fb"]<=thr)
    c=sum(1 for r in pop if not r["inf"] and r["fb"]>thr)
    d=sum(1 for r in pop if not r["inf"] and r["fb"]<=thr)
    print(f"\n2x2 first byte > {thr} ms : in-flight {a}/{a+b}  clear {c}/{c+d}  "
          f"Fisher two-sided p={fisher(a,b,c,d):.3g}")

# --- matched pairing on silence_before (nearest neighbour, 3 controls each)
A=[r for r in pop if r["inf"] and r["sil"] is not None]
B=[r for r in pop if not r["inf"] and r["sil"] is not None]
B.sort(key=lambda r:r["sil"]); bs=[r["sil"] for r in B]
print(f"\nMATCHED PAIRING on silence_before (3 nearest clear controls per in-flight reply)")
diffs=[]
for r in A:
    i=bisect.bisect_left(bs,r["sil"])
    cand=sorted(B[max(0,i-5):i+5], key=lambda x:abs(x["sil"]-r["sil"]))[:3]
    if not cand: continue
    m=st.median([x["fb"] for x in cand])
    diffs.append(r["fb"]-m)
    print(f"   sil {r['sil']:8.1f}s  fb {r['fb']:8.1f}  vs controls sil "
          f"{[round(x['sil'],1) for x in cand]} fb {[round(x['fb'],1) for x in cand]}  diff {r['fb']-m:+8.1f}")
print(f"  paired diffs n={len(diffs)}  median {st.median(diffs):+.1f} ms  "
      f"positive {sum(1 for d in diffs if d>0)}/{len(diffs)}")
# sign test
n=len(diffs); k=sum(1 for d in diffs if d>0)
p=sum(math.comb(n,i) for i in range(k,n+1))/2**n*2
print(f"  sign test two-sided p={min(1.0,p):.4g}")
