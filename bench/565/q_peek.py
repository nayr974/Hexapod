# 565: shape peek, a few social.initiate / social.l4 / agenda.created rows. Read-only.
import sqlite3, json, datetime, collections
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
A, B = "2026-11-17T08:00:00Z", "2026-11-20T00:40:00Z"
seen = collections.Counter()
for i, ts, js in con.execute("""select id, ts, json from ledger where source='social'
        and json_extract(json,'$.event') in ('social.initiate','social.l4','agenda.created') and ts>=? and ts<? order by id""", (A, B)):
    d = json.loads(js)
    key = (d["event"], d.get("kind"), bool(d.get("chosen")), bool(d.get("passed_over")), sum((d.get("drained") or {}).values()) > 0 if d["event"]=="social.initiate" else d.get("origin") or d.get("admitted"))
    seen[key] += 1
    if seen[key] <= 1:
        print(i, ts, js[:1500]); print()
print(seen)
