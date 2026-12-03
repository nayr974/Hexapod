# 761: social.l4 reasons and unspeakables since 12-01T11:27:00Z (ledger id >= 8062067), read-only.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
cnt = collections.Counter(); first = {}
for i, ts, j in c.execute("select id, ts, json from ledger where id>=? and source='social' and json like '{\"event\": \"social.l4\"%'", (M,)):
    d = json.loads(j)
    k = (d.get("job"), d.get("admitted"), d.get("reason"), d.get("outcome"), d.get("unspeakable"), d.get("origin"))
    cnt[k] += 1; first.setdefault(k, (i, ts))
for k, n in cnt.most_common(): print(n, k, first[k])
