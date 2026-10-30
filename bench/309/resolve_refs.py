import json, sqlite3, sys
from mind import agenda
from mind.candidates import ref_for
assert agenda.__file__.startswith("/home/ryan/Repos/Hexapod/mind/src/"), agenda.__file__
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
keys = [r[0] for r in c.execute("SELECT key FROM state WHERE key LIKE 'curiosity.%'")]
tbl = {}
for k in keys:
    for o in agenda.ORIGINS:
        tbl[ref_for(agenda.Item(subject=k, origin=o, target=None).ident())] = (o, k)
def question(key):
    r = c.execute("SELECT json FROM state WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]).get("question") if r else None
W = "strftime('%Y-%m-%dT%H:%M:%SZ','now','-48 hours')"
rows = c.execute(f"""SELECT ts, json_extract(json,'$.agenda_ref'), json_extract(json,'$.origin')
  FROM ledger WHERE source='social' AND json_extract(json,'$.event')='agenda.raised'
  AND ts >= {W} ORDER BY ts""").fetchall()
print(f"48h agenda.raised rows: {len(rows)}\n")
print("ts                        ref              origin      store_key                      question[:90]")
for ts, ref, origin in rows:
    o, k = tbl.get(ref, ("?", ""))
    q = (question(k) or "")[:90] if k else ""
    print(f"{ts} {ref} {origin:10s} {k:30s} {q}")
print("\n--- distinct refs in 48h with counts and full question")
seen = {}
for ts, ref, origin in rows:
    seen.setdefault(ref, [0, origin]); seen[ref][0] += 1
for ref, (n, origin) in sorted(seen.items(), key=lambda kv: -kv[1][0]):
    o, k = tbl.get(ref, ("?", ""))
    print(f"\n{ref} n={n} origin={origin} key={k}\n  {question(k) if k else '(unresolved)'}")
