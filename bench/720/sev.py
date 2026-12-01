import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,json from ledger where source='perception' and json_extract(json,'$.event')='sev_event' and id>8015000 order by id desc limit 80"):
    d=json.loads(r[2])
    if d['ts']<'2026-12-01T01:00': break
    print(r[0],d['ts'][11:19],d.get('kind'),'|',d.get('text'),'| doing=',d.get('doing'),'| emitted=',d.get('emitted'),'conf=',d.get('confirmed'))
