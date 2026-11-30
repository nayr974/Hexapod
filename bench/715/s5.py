import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for i in (8006277,8006379,8006300):
    r=c.execute("select id,ts,source,json from ledger where id=?",(i,)).fetchone(); print(r[:3]); print(r[3][:5000]); print()
for r in c.execute("select key,ts,updated_at,writer,json from state where key like 'curiosity.i-asked-you-that-one-straight%'"):
    print(r[:4]); print(r[4][:6000])
