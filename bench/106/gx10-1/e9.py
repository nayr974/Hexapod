import sqlite3, datetime, statistics, bisect
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
def P(s): return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
# how many describes fall inside [wake_row, run FINAL] for the 72 submitted wakes?
rows=c.execute("select run_id,ts from runs where state='PENDING' and writer='brain.turn' and session_id='reachy' and gate='gates:not-voice' and ts>='2026-09-19T05:35:08Z'").fetchall()
des=sorted((P(a),P(a)+ms/1000.0) for a,ms in c.execute(
  "select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms') from ledger where source='perception' and json_extract(json,'$.event')='sev_event' and ts>='2026-09-19'") if a and ms)
starts=[d[0] for d in des]
tot=0; spans=[]
for rid,pts in rows:
    d=c.execute("select json_extract(json,'$.wake_id') from ledger where source='perception' and json_extract(json,'$.event')='wake_delivered' and json_extract(json,'$.run_id')=?",(rid,)).fetchone()
    if not d: continue
    w=c.execute("select ts from ledger where id=?",(d[0],)).fetchone()
    if not w: continue
    fin=c.execute("select ts from runs where run_id=? and state in ('FINAL','SILENT','ABORTED','ERROR') order by id limit 1",(rid,)).fetchone()
    if not fin: continue
    a,b=P(w[0]),P(fin[0]); spans.append(b-a)
    i=bisect.bisect_left(starts,a); j=bisect.bisect_right(starts,b)
    tot+= j-i
print('wakes matched:',len(spans))
print('hold span (wake row -> run terminal): p50=%.1fs p90=%.1fs max=%.1fs total=%.0fs'%(statistics.median(spans),sorted(spans)[int(len(spans)*.9)],max(spans),sum(spans)))
print('event-describes started inside those spans:',tot)
print('over 6.1 days -> per day: spans=%.1f  describes suppressed(event-only)=%.1f'%(len(spans)/6.1,tot/6.1))
