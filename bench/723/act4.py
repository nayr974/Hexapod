import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8030800 and 8032400"):
    if "loom-1a22ace9299" in js:
        d=json.loads(js)
        if not isinstance(d,dict): continue
        if isinstance(d.get("welcome"),list): d["welcome"]=d["welcome"][:3]
        print(lid,ts,src,wr,json.dumps(d,indent=0)[:9000]); print("-----")
