import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8031513 and 8032000 and source='social'"):
    d=json.loads(js)
    if not isinstance(d,dict): continue
    ev=d.get("event")
    print(lid,ts,wr,ev,(d.get("chosen") or {}).get("store_key") if ev=="social.initiate" else "", d.get("ts"))
