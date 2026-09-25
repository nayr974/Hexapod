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
    xs=sorted(xs); k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)
ERA="2026-09-19T05:35:08"
W=[]
for s,c in db.execute("""select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms')
   from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>=?""",(ERA,)):
    t=iso(s)
    if t and c: W.append((t,t+c/1000.0,c/1000.0))
W.sort(); S=[w[0] for w in W]; E=sorted(w[1] for w in W)
q="""select p.ts,s.ttft_ms,f.prompt_tokens,f.cached_tokens
 from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING'
 left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR')
 where p.session_id='reachy' and p.state='PENDING' and p.ts>=? order by p.ts"""
A=[];C=[];POST=[]
for ts,ttft,ptok,cach in db.execute(q,(ERA,)):
    t=iso(ts); inf=None
    i=bisect.bisect_right(S,t)-1
    while i>=0 and S[i]>t-30:
        if W[i][1]>=t: inf=W[i]; break
        i-=1
    j=bisect.bisect_right(E,t)-1; se=(t-E[j]) if j>=0 else None
    k=bisect.bisect_left(S,t); nx=(S[k]-t) if k<len(S) else None
    rec=dict(ts=ts,ttft=ttft,unc=(ptok-cach) if ptok is not None and cach is not None else None)
    if inf: rec.update(rem=inf[1]-t, dur=inf[2]); A.append(rec)
    elif (se is None or se>10) and (nx is None or nx>10): C.append(rec)
    elif se is not None and se<=2.0: rec.update(se=se); POST.append(rec)
print("== does REMAINING beat TOTAL DURATION as a predictor? (arm A, n=%d) =="%len(A))
def reg(xs,ys):
    mx=st.mean(xs);my=st.mean(ys)
    b=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
    r=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/math.sqrt(sum((x-mx)**2 for x in xs)*sum((y-my)**2 for y in ys))
    return b,r
b1,r1=reg([a["rem"] for a in A],[a["ttft"] for a in A])
b2,r2=reg([a["dur"] for a in A],[a["ttft"] for a in A])
print(f"  TTFT ~ remaining : slope {b1:7.0f} ms/s  r={r1:.3f}")
print(f"  TTFT ~ total dur : slope {b2:7.0f} ms/s  r={r2:.3f}")
print(f"  (remaining/total ratio p50 = {pct([a['rem']/a['dur'] for a in A],50):.2f})")
print("\n== arm A split at the SEV abort's first row (2026-09-20T21:44:45Z) ==")
for lab,sel in (("before",[a for a in A if a['ts']<'2026-09-20T21:44:45']),
                ("after", [a for a in A if a['ts']>='2026-09-20T21:44:45'])):
    n=len(sel)
    tot=sum(1 for r in db.execute("select p.ts from runs p where p.session_id='reachy' and p.state='PENDING' and p.ts>=? and p.ts"+("<" if lab=="before" else ">=")+"?",(ERA,'2026-09-20T21:44:45')))
    print(f"  {lab:7s} arm A n={n:3d} of {tot:3d} turns = {100*n/max(1,tot):.1f}%   ttft p50={pct([x['ttft'] for x in sel],50):.0f}")
print("\n== arm 'just after' (event describe ended <=2 s before), n=%d =="%len(POST))
if POST:
    xs=[p["ttft"] for p in POST]; cc=[c["ttft"] for c in C]
    print(f"  p50={pct(xs,50):.0f} vs clear {pct(cc,50):.0f} -> {pct(xs,50)-pct(cc,50):+.0f} ms")
