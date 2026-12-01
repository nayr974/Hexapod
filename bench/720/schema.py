import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for n,s in c.execute("select name, sql from sqlite_master where type='table' order by name"):
    print(n); 
