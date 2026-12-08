# 899 adoption, step 7: for each run that met a speculation, does its request-1 prompt carry 779's
# other-reading line? Booleans only; no prompt text leaves this script.
import sqlite3, json, sys
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
runs = set(json.load(open(sys.argv[1])))
out = {}
for ts, j in db.execute("select ts,json from ledger where ts>=? and ts<? and source='gateway' and writer='brain.turn' and json like '%\"turn_request\"%'", ('2026-12-01T00:00:00', '2026-12-09T00:00:00')):
    d = json.loads(j)
    if d.get('event') != 'turn_request' or d.get('run_id') not in runs or d.get('request_index') != 1: continue
    # messages are stored as chars/sha only; the line is looked for anywhere in the row (tail/directive)
    out[d['run_id']] = {'other_reading': 'My other listen heard' in j}
json.dump(out, open(sys.argv[2], 'w')); print(len(out))
