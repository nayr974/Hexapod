# 899 adoption, step 2: key shape (no values) of the speculative gateway rows, and of turn_request.room_block / tail.
import sqlite3, json, collections
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0, T1 = '2026-12-04T00:00:00', '2026-12-09T00:00:00'
shape = collections.Counter(); rb = collections.Counter(); tl = collections.Counter()
for (j,) in db.execute("select json from ledger where ts>=? and ts<? and source='gateway' and json like '%speculative%' limit 3000", (T0, T1)):
    d = json.loads(j)
    if d.get('event'): continue
    shape[tuple(sorted(d))] += 1
    for k in ('tags', 'speculation', 'usage'):
        if isinstance(d.get(k), dict): shape[(k, tuple(sorted(d[k])))] += 1
for (j,) in db.execute("select json from ledger where ts>=? and ts<? and source='gateway' and writer='brain.turn' and json like '%\"turn_request\"%' limit 400", (T0, T1)):
    d = json.loads(j)
    if d.get('event') != 'turn_request': continue
    if isinstance(d.get('room_block'), dict): rb[tuple(sorted(d['room_block']))] += 1
    t = d.get('tail'); tl[type(t).__name__ + ':' + (','.join(sorted(t)) if isinstance(t, dict) else str(len(t) if isinstance(t, list) else ''))[:200]] += 1
    if isinstance(t, list) and t and isinstance(t[0], dict): tl[('tail0', tuple(sorted(t[0])))] += 1
for k, v in shape.most_common(12): print(v, k)
print(rb.most_common(4)); print(tl.most_common(8))
