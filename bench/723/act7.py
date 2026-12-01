import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8031513 and 8031545"):
    try: d=json.loads(js)
    except Exception: d={}
    ev=d.get("event") if isinstance(d,dict) else None
    if ev in ("body.pose","object.re_mint"): continue
    print(lid,ts,src,wr,ev,js[:400])
