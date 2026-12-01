import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,key,ts,updated_at,writer,json from state where key like '%1a22ace9299%'"):
    print(r[:5]); print(r[5][:8000])
r=c.execute("select json from state where key='mind.ask_worth'").fetchone()
d=json.loads(r[0]) if r else {}
print("KINDS",json.dumps(d.get("kinds")))
for k,v in (d.get("joins") or {}).items():
    if "1a22ace9299" in k: print("JOIN",k,v)
