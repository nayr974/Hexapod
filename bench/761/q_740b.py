# 761 / 740: what social.initiate's chosen/passed_over carry since 740 (id>=8375029), and any '"cold_ask"' row since. Read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
print("cold_ask rows since 740:", c.execute("select count(*) from ledger where id>=8375029 and json like '%cold_ask%'").fetchone())
print("terms rows since 740:", c.execute("select count(*) from ledger where id>=8375029 and source='social' and json like '%\"terms\"%'").fetchone())
for i, ts, j in c.execute("select id, ts, json from ledger where id>=8375029 and source='social' and json like '{\"event\": \"social.initiate\"%' order by id desc limit 1"):
    d = json.loads(j); print(i, ts, "chosen:", json.dumps(d.get("chosen"))[:700]); print("passed_over:", json.dumps(d.get("passed_over"))[:700])
