import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
d=json.loads(c.execute("select json from ledger where id=8022154").fetchone()[0])
h=d.pop('history_row_ids'); d.pop('tools')
print(json.dumps(d,indent=0)); print(len(h), h[-8:])
