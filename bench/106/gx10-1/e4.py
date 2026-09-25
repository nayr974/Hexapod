import sqlite3
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
rids=[r[0] for r in c.execute("select run_id from runs where state='PENDING' and writer='brain.turn' and session_id='reachy' and gate='gates:not-voice' and ts>='2026-09-19T05:35:08Z'")]
print('not-voice runs:',len(rids))
qm=','.join('?'*len(rids))
print('--- ledger events carrying these run_ids ---')
for r in c.execute(f"select source,writer,json_extract(json,'$.event'),json_extract(json,'$.trigger'),count(*) from ledger where json_extract(json,'$.run_id') in ({qm}) group by 1,2,3,4 order by 5 desc",rids).fetchall()[:20]:
    print(r)
print('--- turns rows (no text) ---')
for r in c.execute(f"select role,source,speech_outcome,count(*) from turns where run_id in ({qm}) group by 1,2,3",rids):
    print(r)
