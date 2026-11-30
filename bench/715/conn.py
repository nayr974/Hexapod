import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,json from ledger where source='social' and ts>='2026-11-27T22:24' and json_extract(json,'$.event')='social.act' order by id"):
    j=json.loads(r[2]); print(r[0],r[1][:19],j.get('origin'),j.get('kind'),j.get('outcome'),'|',(j.get('want') or '')[:120],'|why:',(j.get('why') or '')[:90])
