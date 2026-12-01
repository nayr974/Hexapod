import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
out=[]
for i,ts,js in c.execute("select id,ts,json from ledger where source='perception' and json_extract(json,'$.event')='sev_event' and id>7600000 order by id"):
    d=json.loads(js)
    if d.get("ts","")<"2026-11-28T01:58": continue
    out.append({k:d.get(k) for k in ("ts","text","doing","salience","novelty","vl_score","motion_norm","novelty_term","emitted","confirmed","confirm_via","compose","doing_class")}|{"id":i})
print(json.dumps(out))
