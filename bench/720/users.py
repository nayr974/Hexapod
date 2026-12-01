import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print(json.dumps(list(c.execute("select id,ts,source,text from turns where ts >= '2026-11-28T00:00' and session_id='reachy' and role='user' order by ts"))))
