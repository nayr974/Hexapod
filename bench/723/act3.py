import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between 8031300 and 8031700"):
    if "curiosity loom" in js or "topic_turn" in js or "standing up" in js:
        d=json.loads(js)
        if isinstance(d,dict) and isinstance(d.get("welcome"),list): d["welcome"]=d["welcome"][:3]
        print(lid,ts,src,wr,json.dumps(d)[:7000]); print("-----")
