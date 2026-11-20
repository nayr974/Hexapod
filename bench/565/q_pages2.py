# 565 (d): every ledger row 2026-11-19T08:40Z..2026-11-20T00:40Z whose json names one of the 18 asked
# curiosity keys (prefix 'curiosity.to-ask-him-about-'), by source/event; plus the 18 rows' archive fields. Read-only.
import sqlite3, json, collections
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
c = collections.Counter(); ex = {}
for i, ts, src, js in con.execute("select id, ts, source, json from ledger where ts >= '2026-11-19T08:40:00Z' and ts < '2026-11-20T00:40:00Z' and instr(json, 'to-ask-him-about-') > 0"):
    d = json.loads(js); k = (src, d.get("event")); c[k] += 1
    if k not in ex: ex[k] = (i, ts, js[:700])
for k, v in c.most_common(): print(k, v); print("   ", ex[k])
for key, js in con.execute("select key, json from state where key like 'curiosity.to-ask-him-about-%'"):
    d = json.loads(js)
    print(key[:70], {k: d.get(k) for k in ("status", "origin", "resolve_via", "budget", "archived_at", "archived_why", "why_archived", "closed_why", "reason", "updated", "created_at") if k in d}, sorted(d.keys())[:40])
