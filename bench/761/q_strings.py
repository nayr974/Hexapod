# 761: which events carry each key string, since 12-01T11:27:00Z (ledger id >= 8062067), read-only.
import sqlite3, json, collections
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
M = 8062067
S = ['"door"', 'camera_only', 'unfounded_premise', 'unplaced', '"cites"', 'cold_ask', '"about": "itself"', 'first_person',
     'own_line', 'phrase', '"reason": "', 'retold', 'asked_again', 'rest_refused', 'refused_rest', '"stand"', 'machinery']
hits = {s: collections.Counter() for s in S}
first = {}
for i, ts, src, j in c.execute("select id, ts, source, json from ledger where id>=? and source not in ('model_gateway','perception')", (M,)):
    for s in S:
        if s in j:
            try: e = json.loads(j).get("event")
            except Exception: e = "?"
            hits[s][(src, e)] += 1
            first.setdefault((s, e), (i, ts))
for s in S:
    print("==", s)
    for (src, e), n in hits[s].most_common(12):
        print("   ", n, src, e, "first", first[(s, e)])
