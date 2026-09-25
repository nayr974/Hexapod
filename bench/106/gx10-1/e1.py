import sqlite3
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
ts8=['2026-09-21T03:15:12.135','2026-09-22T00:32:51.825','2026-09-23T20:34:35.408',
     '2026-09-24T00:59:12.449','2026-09-24T01:11:52.815','2026-09-24T03:10:00.163',
     '2026-09-24T15:36:30.650','2026-09-25T01:43:33.672']
for t in ts8:
    r=c.execute("select id,ts,run_id,session_id,ttft_ms,gate,admission_priority from runs "
                "where state='PENDING' and writer='brain.turn' and ts like ?||'%'",(t,)).fetchall()
    for row in r:
        rid=row[2]
        # turns row for this run (no text)
        tr=c.execute("select role,source,speaker,ts from turns where run_id=? order by id",(rid,)).fetchall()
        print(row)
        print('   turns:',tr)
