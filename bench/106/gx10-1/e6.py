import sqlite3, datetime, statistics
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
# wake rows in perception
for r in c.execute("select writer,json_extract(json,'$.event'),count(*) from ledger where source='perception' and json_extract(json,'$.event') in ('wake','wake_delivered','enrolment_wake') and ts>='2026-09-19' group by 1,2"): print(r)
print('--- lead: wake row ts -> run PENDING ts, for not-voice runs ---')
rows=c.execute("select run_id,ts from runs where state='PENDING' and writer='brain.turn' and session_id='reachy' and gate='gates:not-voice' and ts>='2026-09-19T05:35:08Z'").fetchall()
leads=[]
for rid,pts in rows:
    d=c.execute("select ts,json_extract(json,'$.wake_id') from ledger where source='perception' and json_extract(json,'$.event')='wake_delivered' and json_extract(json,'$.run_id')=?",(rid,)).fetchone()
    if not d: continue
    wid=d[1]
    w=c.execute("select ts from ledger where id=?",(wid,)).fetchone()
    if not w: continue
    leads.append((P(pts)-P(w[0]), P(pts)-P(d[0])))
print('n',len(leads))
if leads:
    a=sorted(x[0] for x in leads); b=sorted(x[1] for x in leads)
    print('wake_row -> PENDING  p10/p50/p90 = %.2f / %.2f / %.2f s'%(a[len(a)//10],statistics.median(a),a[int(len(a)*.9)]))
    print('wake_delivered -> PENDING p10/p50/p90 = %.3f / %.3f / %.3f s'%(b[len(b)//10],statistics.median(b),b[int(len(b)*.9)]))
