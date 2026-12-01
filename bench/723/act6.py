import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for i in (8031609,8031612,8031603):
    js=c.execute("select json from ledger where id=?",(i,)).fetchone()[0]
    d=json.loads(js)
    if isinstance(d.get("welcome"),list): d["welcome"]=d["welcome"][:3]
    print(i,json.dumps(d)[:6000]);print('----')
