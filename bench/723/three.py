import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for i in (47286,47287,47288,47359,47360,47361,47795,47796,47797):
    r=c.execute("select id,ts,role,source,run_id,speech_outcome,text from turns where id=?",(i,)).fetchone()
    print(r[:6]); print("   ",(r[6] or "")[:600])
