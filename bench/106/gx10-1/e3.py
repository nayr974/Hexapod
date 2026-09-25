import sqlite3, datetime, statistics
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s):
    return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
ERA='2026-09-19T05:35:08Z'
# describes with a row
des=[(P(a),P(a)+ms/1000.0) for a,ms in c.execute(
    "select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms') from ledger "
    "where source='perception' and json_extract(json,'$.event')='sev_event' and ts>=?",(ERA,)) if a and ms]
des.sort()
turns=c.execute(
 "select p.ts,p.gate,p.admission_priority,s.ttft_ms,p.run_id from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
 "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' and p.ts>=? and s.ttft_ms is not null order by p.ts",(ERA,)).fetchall()
import bisect
starts=[d[0] for d in des]
def inflight(t):
    i=bisect.bisect_right(starts,t)
    for j in range(max(0,i-6),i):
        if des[j][1]>t: return des[j]
    return None
def near(t,w=10.0):
    i=bisect.bisect_right(starts,t+w)
    for j in range(max(0,i-30),i):
        if des[j][1]>t-w: return True
    return False
ABORT='2026-09-20T21:44:45Z'
def med(x): return statistics.median(x) if x else None
for label,pred in (('ALL',lambda g:True),('voice-ish (priority 100)',lambda g:g[2]==100),('gates:not-voice',lambda g:g[1]=='gates:not-voice')):
    rows=[r for r in turns if pred(r)]
    post=[r for r in rows if r[0]>=ABORT]
    A=[r for r in rows if inflight(P(r[0]))]
    Apost=[r for r in post if inflight(P(r[0]))]
    C=[r for r in rows if not near(P(r[0]))]
    print(f"{label}: n={len(rows)} post-abort={len(post)}  in-flight all={len(A)} ({100*len(A)/max(1,len(rows)):.1f}%)  in-flight post-abort={len(Apost)} ({100*len(Apost)/max(1,len(post)):.1f}%)")
    print(f"    A ttft p50={med([r[3] for r in A])}  C(n={len(C)}) p50={med([r[3] for r in C])}")
