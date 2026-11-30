import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select key,updated_at,substr(json,1,400) from state where json like '%wobble%' order by updated_at desc limit 15"): print(r);print()
print('--- turns wobble 3 days')
for r in c.execute("select t.id,t.ts,t.session_id,t.role,t.source,substr(t.text,1,250) from turns_fts f join turns t on t.id=f.rowid where turns_fts match 'wobble OR wobbles' and t.ts>'2026-11-27' order by t.ts"): print(r)
