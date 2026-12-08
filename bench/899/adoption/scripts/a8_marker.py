import sqlite3, json
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
n = hit = 0; shapes = set()
for (j,) in db.execute("select json from ledger where ts>=? and ts<? and source='gateway' and writer='brain.turn' and json like '%\"turn_request\"%'", ('2026-12-04T00:00:00', '2026-12-09T00:00:00')):
    d = json.loads(j)
    if d.get('event') != 'turn_request': continue
    n += 1; m = d.get('messages')
    shapes.add((type(m).__name__, type(m[0]).__name__ if isinstance(m, list) and m else None, tuple(sorted(m[0])) if isinstance(m, list) and m and isinstance(m[0], dict) else None))
    if 'My other listen heard' in j: hit += 1
print(n, hit, list(shapes)[:5])
