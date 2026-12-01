import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for k in ("mind.subconscious.surface","mind.subconscious.carried"):
    r=c.execute("select updated_at,json from state where key=?",(k,)).fetchone(); print(k,r[0]); print(r[1][:2500])
