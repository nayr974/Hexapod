import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for src in ['social','intent','intentions','preoccupation','loom','reverie','belief','replay','becoming','appraiser','route','memory','episodic']:
    for r in c.execute("select id,ts,source,json from ledger where source=? and ts between '2026-11-30T22:12' and '2026-11-30T22:25' order by id",(src,)):
        print(r[0],r[1],r[2],r[3][:700]); print()
