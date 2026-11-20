# 565: schema and clock, read-only.
import sqlite3, time, datetime
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.utcnow().isoformat() + "Z")
for (name, sql) in con.execute("select name, sql from sqlite_master where type='table'"):
    if name.startswith("vec") or "_vec" in name:
        print("TABLE", name, "(vec)"); continue
    print("TABLE", name, (sql or "")[:300].replace("\n", " "))
for (name, sql) in con.execute("select name, sql from sqlite_master where type='index'"):
    print("INDEX", name, (sql or "")[:200])
