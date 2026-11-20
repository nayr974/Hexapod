# 565: person.enter / person.leave rows since 2026-11-01, Ryan's presence intervals. Read-only.
import sqlite3, json, datetime, collections
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
cnt = collections.Counter()
q = """select id, ts, source, json from ledger
       where source='perception' and json_extract(json,'$.event') in ('person.enter','person.leave')
       and ts >= '2026-11-01' order by id"""
first = None
for i, ts, src, js in con.execute(q):
    d = json.loads(js)
    k = (d.get("event"), d.get("key") or d.get("who") or d.get("person"))
    cnt[k] += 1
    if first is None:
        first = 1; print("SAMPLE", i, ts, js[:600])
for k, v in cnt.most_common(30):
    print(k, v)
