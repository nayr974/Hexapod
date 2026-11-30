import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for n in ['runs','tool_calls','jobs','state','ledger','turns','entities']:
    print(c.execute("select sql from sqlite_master where name=?", (n,)).fetchone()[0])
    for r in c.execute("select sql from sqlite_master where type='index' and tbl_name=?", (n,)): print('  ',r[0])
