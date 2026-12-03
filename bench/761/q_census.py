# 761: census of ledger kinds since 725's live (12-01 11:27:00Z), read-only.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
def min_id(ts):
    lo, hi = 1, c.execute("select max(id) from ledger").fetchone()[0]
    while lo < hi:
        mid = (lo + hi) // 2
        r = c.execute("select ts from ledger where id>=? order by id limit 1", (mid,)).fetchone()
        if r[0] < ts: lo = mid + 1
        else: hi = mid
    return lo
m = min_id("2026-12-01T11:27:00Z")
print("min ledger id at 2026-12-01T11:27:00Z:", m)
print(c.execute("select id, ts, writer, source, substr(json,1,300) from ledger where id=?", (m,)).fetchone())
cnt = collections.Counter()
for src, j in c.execute("select source, json from ledger where id>=?", (m,)):
    try: d = json.loads(j)
    except Exception: cnt[(src, "?bad")] += 1; continue
    k = (d.get("event") or d.get("kind") or d.get("type") or "?") if isinstance(d, dict) else "?" + type(d).__name__
    cnt[(src, k)] += 1
for (s, k), n in sorted(cnt.items()):
    print(f"{n:8d}  {s:14s} {k}")
