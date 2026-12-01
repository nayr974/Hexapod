import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
srcs=[r[0] for r in c.execute("select distinct source from ledger where ts > '2026-11-30T20:00' and id>0 ")] if False else None
for r in c.execute("select id,ts,source,writer,substr(json,1,400) from ledger where ts between '2026-12-01T01:40' and '2026-12-01T01:59' order by ts"):
    print(r)
