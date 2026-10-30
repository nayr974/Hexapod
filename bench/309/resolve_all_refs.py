import json, sqlite3
from mind import agenda
from mind.candidates import ref_for
assert agenda.__file__.startswith("/home/ryan/Repos/Hexapod/mind/src/")
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
keys = [r[0] for r in c.execute("SELECT key FROM state WHERE key LIKE 'curiosity.%'")]
table = {}
for k in keys:
    for origin in agenda.ORIGINS:
        it = agenda.Item(subject=k, origin=origin, target=None)
        table[ref_for(it.ident())] = (origin, k)
# the refs raised in the last 48h and the all-time top
refs = [r[0] for r in c.execute("""SELECT json_extract(json,'$.agenda_ref') FROM ledger
  WHERE source='social' AND json_extract(json,'$.event')='agenda.raised'
  GROUP BY 1 ORDER BY COUNT(*) DESC""")]
print("refs seen in agenda.raised:", len(refs), " resolved by rainbow:", sum(1 for r in refs if r in table))
def q(key):
    row = c.execute("SELECT json FROM state WHERE key=?", (key,)).fetchone()
    if not row: return None, None
    d = json.loads(row[0])
    return d.get("question"), {kk: type(vv).__name__ for kk, vv in d.items()}
seen = {}
for r in refs:
    if r not in table: continue
    origin, key = table[r]
    n = c.execute("""SELECT COUNT(*) FROM ledger WHERE source='social'
        AND json_extract(json,'$.event')='agenda.raised' AND json_extract(json,'$.agenda_ref')=?""",(r,)).fetchone()[0]
    quest, _ = q(key)
    seen[r] = (n, origin, key, quest)
for r,(n,origin,key,quest) in sorted(seen.items(), key=lambda kv:-kv[1][0])[:14]:
    print(f"\n{r} raises={n} origin={origin}\n  key={key}\n  question={quest!r}")
