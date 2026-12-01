import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8031400 and 8031560"):
    if "1a22ace9299" in js:
        d=json.loads(js)
        if d.get("event")=="social.initiate":
            d["welcome"]=d["welcome"][:3]
        print(lid,ts,src,wr,json.dumps(d)[:5000]); print("-----")
