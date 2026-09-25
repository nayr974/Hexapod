import sqlite3, datetime, bisect
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
des=sorted((P(a),P(a)+ms/1000.0) for a,ms in c.execute(
  "select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms') from ledger where source='perception' and json_extract(json,'$.event')='sev_event' and ts>='2026-09-19'") if a and ms)
starts=[d[0] for d in des]
def inflight(t):
    i=bisect.bisect_right(starts,t)
    for j in range(max(0,i-8),i):
        if des[j][1]>t: return des[j]
rows=c.execute("select run_id,ts from runs where state='PENDING' and writer='brain.turn' and session_id='reachy' and gate='gates:not-voice' and ts>='2026-09-20T21:44:45Z' order by ts").fetchall()
print('post-abort not-voice runs with a describe in flight at PENDING:')
for rid,pts in rows:
    d=inflight(P(pts))
    if not d: continue
    wd=c.execute("select ts,json_extract(json,'$.wake_id') from ledger where source='perception' and json_extract(json,'$.event')='wake_delivered' and json_extract(json,'$.run_id')=?",(rid,)).fetchone()
    wrow=c.execute("select ts from ledger where id=?",(wd[1],)).fetchone() if wd else None
    wake=P(wrow[0]) if wrow else None
    pt=P(pts)
    print(f"  {pts}  describe start {pt-d[0]:+.2f}s rel PENDING, end {d[1]-pt:+.2f}s;  wake row {('%+.2f s rel PENDING'%(wake-pt)) if wake else 'NONE'}"
          f"{'   -> PRE-HOLD WOULD HAVE BLOCKED' if wake is not None and wake < d[0] else '   -> describe already running when the wake row landed'}")
