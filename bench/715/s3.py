import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,session_id,turn_seq,role,source,speech_outcome,run_id,source_proposal_run,substr(text,1,400) from turns where ts between '2026-11-30T21:40' and '2026-11-30T22:50' order by ts"):
    print(r)
