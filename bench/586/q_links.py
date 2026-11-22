import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
rows=c.execute("""select id,ts,json from ledger where source='becoming' and json_extract(json,'$.event') like 'page.link%' order by id""").fetchall()
out=[{"id":i,"ts":t,**json.loads(j)} for i,t,j in rows]
pr=c.execute("""select id,ts,json_extract(json,'$.event') from ledger where source='becoming' and json_extract(json,'$.event') in ('page_cards.pass','pages.pass','page.revised') and ts>='2026-11-21T00' order by id""").fetchall()
print(json.dumps({"links":out,"passes":pr}))
