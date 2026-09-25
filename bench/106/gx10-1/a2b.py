#!/usr/bin/env python3
import sqlite3, json, bisect, statistics as st, math, random
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
def iso(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError,TypeError): pass
    return None
def pct(xs,p):
    xs=sorted(xs); k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)
ERA="2026-09-19T05:35:08"
W=[]
for s,c in db.execute("""select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms')
   from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>=?""",(ERA,)):
    t=iso(s)
    if t and c: W.append((t,t+c/1000.0))
W.sort(); S=[w[0] for w in W]; E=sorted(w[1] for w in W)
q="""select p.ts,p.run_id,s.ttft_ms,f.prompt_tokens,f.cached_tokens
 from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING'
 left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR')
 where p.session_id='reachy' and p.state='PENDING' and p.ts>=? order by p.ts"""
T=[]
for ts,rid,ttft,ptok,cach in db.execute(q,(ERA,)):
    t=iso(ts); rem=None; inf=False
    i=bisect.bisect_right(S,t)-1
    while i>=0 and S[i]>t-30:
        if W[i][1]>=t: inf=True; rem=W[i][1]-t; break
        i-=1
    j=bisect.bisect_right(E,t)-1
    se=(t-E[j]) if j>=0 else None
    k=bisect.bisect_left(S,t); nx=(S[k]-t) if k<len(S) else None
    T.append(dict(ts=ts,rid=rid,ttft=ttft,unc=(ptok-cach) if ptok is not None and cach is not None else None,
                  inf=inf,rem=rem,se=se,nx=nx,day=ts[:10]))
A=[r for r in T if r["inf"]]
C=[r for r in T if not r["inf"] and (r["se"] is None or r["se"]>10) and (r["nx"] is None or r["nx"]>10)]
def mwu(a,b):
    """Mann-Whitney U, normal approx with tie correction. returns (U, z, p two-sided)"""
    xs=[(v,0) for v in a]+[(v,1) for v in b]; xs.sort()
    ranks={}; i=0; n=len(xs)
    R=[0.0]*n
    while i<n:
        j=i
        while j+1<n and xs[j+1][0]==xs[i][0]: j+=1
        r=(i+j)/2.0+1
        for k in range(i,j+1): R[k]=r
        i=j+1
    r1=sum(R[k] for k in range(n) if xs[k][1]==0)
    n1,n2=len(a),len(b)
    U=r1-n1*(n1+1)/2.0
    mu=n1*n2/2.0
    # tie correction
    from collections import Counter
    cnt=Counter(v for v,_ in xs)
    tie=sum(t**3-t for t in cnt.values())
    sd=math.sqrt(n1*n2/12.0*((n+1)-tie/(n*(n-1))))
    z=(U-mu)/sd
    p=2*(1-0.5*(1+math.erf(abs(z)/math.sqrt(2))))
    return U,z,p
def boot_med_diff(a,b,B=20000):
    random.seed(20260925)
    d=[]
    for _ in range(B):
        d.append(pct([random.choice(a) for _ in a],50)-pct([random.choice(b) for _ in b],50))
    d.sort()
    return d[int(.025*B)], d[int(.975*B)]
aa=[r["ttft"] for r in A]; cc=[r["ttft"] for r in C]
print(f"A n={len(aa)} p50={pct(aa,50):.0f}  C n={len(cc)} p50={pct(cc,50):.0f}  median diff={pct(aa,50)-pct(cc,50):+.0f} ms")
U,z,p=mwu(aa,cc); print(f"  Mann-Whitney U={U:.0f} z={z:.2f} p={p:.2e}")
lo,hi=boot_med_diff(aa,cc); print(f"  bootstrap 95% CI on median diff: [{lo:+.0f}, {hi:+.0f}] ms")
# band-matched
for lo_,hi_ in [(200,800)]:
    a2=[r["ttft"] for r in A if r["unc"] is not None and lo_<=r["unc"]<=hi_]
    c2=[r["ttft"] for r in C if r["unc"] is not None and lo_<=r["unc"]<=hi_]
    U,z,p=mwu(a2,c2)
    l,h=boot_med_diff(a2,c2)
    print(f"  matched uncached {lo_}-{hi_}: A n={len(a2)} p50={pct(a2,50):.0f} | C n={len(c2)} p50={pct(c2,50):.0f} | diff {pct(a2,50)-pct(c2,50):+.0f} ms  MWU p={p:.2e}  CI[{l:+.0f},{h:+.0f}]")
# mechanism: ttft vs remaining describe time
print("\n== mechanism: TTFT against the describe's REMAINING time at PENDING ==")
pairs=[(r["rem"],r["ttft"]) for r in A if r["rem"] is not None]
pairs.sort()
for lo_,hi_ in [(0,0.5),(0.5,1.5),(1.5,2.5),(2.5,10)]:
    sel=[y for x,y in pairs if lo_<=x<hi_]
    if sel: print(f"  remaining {lo_}-{hi_}s: n={len(sel):3d} ttft p50={pct(sel,50):7.0f}")
mx=st.mean([x for x,_ in pairs]); my=st.mean([y for _,y in pairs])
b=sum((x-mx)*(y-my) for x,y in pairs)/sum((x-mx)**2 for x,_ in pairs)
print(f"  slope dTTFT/dRemaining = {b:.0f} ms per second remaining (n={len(pairs)})")
r=sum((x-mx)*(y-my) for x,y in pairs)/math.sqrt(sum((x-mx)**2 for x,_ in pairs)*sum((y-my)**2 for _,y in pairs))
print(f"  pearson r = {r:.3f}")
print("\n== arm A by day (grouping by identity) ==")
from collections import Counter
print("  ", Counter(r["day"] for r in A))
