import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for i in (5000000,6000000,6500000,7000000,7400000):
    print(i,c.execute("select ts from ledger where id>=? order by id limit 1",(i,)).fetchone())
