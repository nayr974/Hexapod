import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
out=[]
for r in c.execute("select id,ts,json from ledger where source='perception' and json_extract(json,'$.event')='sev_event' and id between 8021800 and 8022154 order by id desc"):
    out.append({"id":r[0],"ts":r[1],"json":json.loads(r[2])})
print(json.dumps(out))
