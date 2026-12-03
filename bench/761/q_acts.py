# 761: every social.act with an origin since 12-01T11:27:00Z (ledger id >= 8062067), read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
for i, ts, j in c.execute("select id, ts, json from ledger where id>=? and source='social' and json like '{\"event\": \"social.act\"%'", (M,)):
    d = json.loads(j)
    if not d.get("origin"): continue
    keys = [k for k in d if k not in ("event","ts","cause","clients","openness","f","parts","look","look_bearing_deg")]
    print(i, ts, json.dumps({k: d[k] for k in keys}, ensure_ascii=False)[:700])
