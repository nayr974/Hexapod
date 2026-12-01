import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
r=c.execute("select updated_at,json_extract(json,'$.last_thought') from state where key='mind.inner_life'").fetchone(); print(r)
for r in c.execute("select id,ts,role,substr(text,1,1200) from turns where session_id='reachy-iv' and ts between '2026-12-01T01:10' and '2026-12-01T01:59' order by id"): print(r,"\n")
