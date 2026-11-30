import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
r=c.execute("select run_id,text from turns where id=47407").fetchone(); print(r[0]); print(r[1])
print("=== 47406 prompt"); print(c.execute("select text from turns where id=47406").fetchone()[0])
print("=== 5107 (22:23 pass)"); print(c.execute("select text from turns where id=47717").fetchone()[0])
