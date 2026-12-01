import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print(c.execute("select json from ledger where id=8022084").fetchone()[0])
r=c.execute("select key,ts,updated_at,substr(json,1,3000) from state where key='room_now'").fetchone(); print(r)
