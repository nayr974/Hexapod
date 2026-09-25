import sqlite3
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
q=("select gate,admission_priority,count(*) from runs where state='PENDING' and writer='brain.turn' "
   "and session_id='reachy' and ts>='2026-09-19T05:35:08Z' group by 1,2 order by 3 desc")
for r in c.execute(q): print(r)
print('--- with a STREAMING ttft (the 384) ---')
q2=("select p.gate,p.admission_priority,count(*) from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
    "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' and p.ts>='2026-09-19T05:35:08Z' "
    "and s.ttft_ms is not null group by 1,2 order by 3 desc")
for r in c.execute(q2): print(r)
