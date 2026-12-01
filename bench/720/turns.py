import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,session_id,turn_seq,role,source,run_id,speech_outcome,superseded_by,substr(text,1,300) from turns where ts between '2026-12-01T01:30' and '2026-12-01T02:20' order by ts"):
    print(r)
