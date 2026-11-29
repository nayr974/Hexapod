import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
T="2026-11-28T22:08"
rows=[dict(id=i, ts=ts, j=json.loads(j)) for i, ts, j in c.execute(
 "select id, ts, json from ledger where source='model_gateway' and ts >= ? and json like '%late_context%' order by id", (T,))]
json.dump(rows, sys.stdout)
