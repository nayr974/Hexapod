import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
d=json.loads(c.execute("select json from ledger where id=8022154").fetchone()[0])
ids=d['history_row_ids']
q="select id,ts,session_id,role,source,speech_outcome,text from turns where id in (%s) order by id"%",".join("?"*len(ids))
for r in c.execute(q,ids):
    print(r[:6]); print("   ",(r[6] or "")[:700].replace("\n"," | "))
print("NOTICED"); print(c.execute("select id,ts,source,writer,json from ledger where id=8019948").fetchone())
