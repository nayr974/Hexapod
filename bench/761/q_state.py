# 761: the three producers' own state rows (mind.found, mind.followups, mind.feed), read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
print([r[0] for r in c.execute("select name from sqlite_master where type='table'")])
cols = [r[1] for r in c.execute("pragma table_info(state)")]
print("state cols", cols)
for k in ("mind.found", "mind.followups", "mind.feed"):
    r = c.execute("select * from state where key=?", (k,)).fetchone()
    print("==", k)
    print(json.dumps(dict(zip(cols, r)), default=str)[:12000] if r else None)
