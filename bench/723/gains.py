import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
r=c.execute("select updated_at,json from state where key='mind.motive_gains'").fetchone()
d=json.loads(r[1]); print(r[0], json.dumps({k:v for k,v in d.items() if k!='history'})[:1500])
r=c.execute("select updated_at,json from state where key='mind.recent_yield'").fetchone()
d=json.loads(r[1]); print(r[0], json.dumps((d.get("records") or {}).get("curiosity.loom-1a22ace9299")))
