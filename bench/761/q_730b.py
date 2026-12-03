# 761 / 730: the six resolved/detailed rows carrying a URL since FOUND (id>=8234220); feed/followup entry tallies. Read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
for r in c.execute("select id, ts, json from ledger where id>=8234220 and source='route' and (json like '{\"event\": \"inner_life.resolved\"%' or json like '{\"event\": \"inner_life.detailed\"%') and json like '%http%' order by id"):
    print(r[0], r[1], r[2][:420])
d = json.loads(c.execute("select json from state where key='mind.feed'").fetchone()[0])
e = d.get("entries", [])
print("feed entries", len(e), "told", sum(1 for x in e if x.get("told_at")), "given", sum(1 for x in e if x.get("given")), "with link", sum(1 for x in e if x.get("link")))
print("feed keys", [k for k in d if k != "seen"], "seen", len(d.get("seen", {})))
for x in e:
    if x.get("link"): print("  ", round(x.get("value"), 2), x.get("interest"), x.get("read") and x["read"].get("why"), "|", x.get("text")[:140])
