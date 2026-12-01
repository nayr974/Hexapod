import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8031500 and 8031560 and source='social'"):
    d=json.loads(js)
    if d.get("event") in ("social.act","social.initiate"):
        print(lid,ts,json.dumps(d,indent=0)[:6000]); print("-----")
