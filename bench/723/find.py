import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,role,source,run_id,speech_outcome,text from turns where ts >= '2026-12-01T01:30' and session_id='reachy' and role='assistant' and text like '%standing up at the desk%' order by ts"):
    print(r)
print(c.execute("select max(ts) from turns").fetchone())
