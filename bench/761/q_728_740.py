# 761: 728's form field on spoken words rows (since 728 live, id>=min at 01:40:40Z), and 740's price fields on social.initiate since 740 (id>=8375029). Read-only.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
r = c.execute("select id, ts, json from ledger where id>=8172000 and source='social' and json like '{\"event\": \"social.l4\"%' and json like '%\"outcome\": \"spoken\"%' order by id limit 1").fetchone()
print("first spoken l4 row since id 8172000:", r[0], r[1], sorted(json.loads(r[2]).keys()))
keys = collections.Counter(); ex = None
for i, ts, j in c.execute("select id, ts, json from ledger where id>=8375029 and source='social' and json like '{\"event\": \"social.initiate\"%' order by id"):
    d = json.loads(j); keys.update(d.keys())
    s = json.dumps(d)
    if ("cold" in s or "price" in s) and ex is None: ex = (i, ts, s)
print("social.initiate keys since 740:", dict(keys))
if ex:
    k = ex[2].find("cold"); print("first with cold/price:", ex[0], ex[1], ex[2][max(0, k-600):k+400])
