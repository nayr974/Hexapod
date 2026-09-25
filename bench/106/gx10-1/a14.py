#!/usr/bin/env python3
"""106 A.1.4: Ryan's turns that began while a describe was in flight."""
import sqlite3, json, bisect, statistics as st
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
def iso(s):
    if s is None: return None
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except ValueError: pass
    raise ValueError(s)
def pct(xs,p):
    xs=sorted(xs)
    if not xs: return None
    k=(len(xs)-1)*p/100.0; f=int(k)
    return xs[f] if f+1>=len(xs) else xs[f]+(xs[f+1]-xs[f])*(k-f)

print("== sev_aborted, all-time, by regime ==")
q="""select ts, json_extract(json,'$.regime'), json_extract(json,'$.elapsed_since_send_ms'),
 json_extract(json,'$.elapsed_since_post_ms'), json_extract(json,'$.trigger'),
 json_extract(json,'$.onset.onset_to_read_ms'), json_extract(json,'$.onset.reason'),
 json_extract(json,'$.onset.busy'), json_extract(json,'$.frames')
 from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_aborted' order by ts"""
AB=[dict(zip(("ts","regime","since_send_ms","since_post_ms","trigger","onset_to_read_ms","reason","busy","frames"),r)) for r in db.execute(q)]
from collections import Counter
print("  n =",len(AB), " span",AB[0]["ts"],"..",AB[-1]["ts"])
print("  by regime:",Counter(a["regime"] for a in AB))
for reg in ("pre_send","admission","post_admission"):
    xs=[a["since_send_ms"] for a in AB if a["regime"]==reg and a["since_send_ms"] is not None]
    ys=[a["since_post_ms"] for a in AB if a["regime"]==reg and a["since_post_ms"] is not None]
    if ys: print(f"  {reg:15s} n={len([a for a in AB if a['regime']==reg]):3d} since_send p50={pct(xs,50) if xs else None} since_post p50={pct(ys,50):.0f} max={max(ys):.0f}")
otr=[a["onset_to_read_ms"] for a in AB if a["onset_to_read_ms"] is not None]
print(f"  onset_to_read_ms: n={len(otr)} p50={pct(otr,50):.0f} p90={pct(otr,90):.0f} max={max(otr):.0f}")

print("\n== sev_held, all-time ==")
q2="""select ts, json_extract(json,'$.where'), json_extract(json,'$.onset.onset_to_read_ms')
 from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_held' order by ts"""
HD=[r for r in db.execute(q2)]
print("  n =",len(HD),"by where:",Counter(h[1] for h in HD))

# ---- Ryan's turns: PENDING ts and ttft ------------------------------
q3="""select p.ts, p.run_id, s.ttft_ms, s.ts, f.state, f.total_ms, f.prompt_tokens, f.cached_tokens, f.completion_tokens
 from runs p left join runs s on s.run_id=p.run_id and s.state='STREAMING'
 left join runs f on f.run_id=p.run_id and f.state in ('FINAL','SILENT','ABORTED','ERROR')
 where p.session_id='reachy' and p.state='PENDING' and p.ts>='2026-09-19' order by p.ts"""
TURNS=[dict(zip(("pend_ts","run_id","ttft_ms","stream_ts","final_state","total_ms","ptok","ctok_cached","ctok"),r)) for r in db.execute(q3)]
print(f"\nRyan turns (session reachy, PENDING) since 09-19: {len(TURNS)}  with ttft: {sum(1 for t in TURNS if t['ttft_ms'] is not None)}")

# ---- describe in-flight windows known to us (events + aborts) -------
qe="""select json_extract(json,'$.started_at'), json_extract(json,'$.at'), json_extract(json,'$.call_ms')
 from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' and ts>='2026-09-19'"""
WIN=[]
for s,a,c in db.execute(qe):
    if s and c: WIN.append((iso(s), iso(s)+c/1000.0, "event"))
qa="""select json_extract(json,'$.posted_at'), json_extract(json,'$.elapsed_since_post_ms'), ts
 from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_aborted' and ts>='2026-09-19'"""
for p,e,ts in db.execute(qa):
    if p and e is not None: WIN.append((iso(p), iso(p)+e/1000.0, "abort"))
WIN.sort()
S=[w[0] for w in WIN]
print(f"known describe in-flight windows since 09-19: {len(WIN)} (events+aborts only; filtered describes leave NO row)")

def inflight(t):
    i=bisect.bisect_right(S,t)-1
    out=[]
    while i>=0 and S[i]>t-30:
        if WIN[i][1]>=t: out.append(WIN[i])
        i-=1
    return out

hits=[]
for t in TURNS:
    tt=iso(t["pend_ts"])
    ov=inflight(tt)
    if ov: hits.append((t,ov))
print(f"\nRyan turns whose PENDING falls inside a KNOWN describe window: {len(hits)} of {len(TURNS)}")
for t,ov in hits:
    print(f"   {t['pend_ts']} {t['run_id']} ttft={t['ttft_ms']} kinds={[o[2] for o in ov]}")
