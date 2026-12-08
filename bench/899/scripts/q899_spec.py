import sqlite3, json, sys, collections
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0 = sys.argv[1]; runs = set(json.load(open(sys.argv[2])))
shape = collections.Counter(); out = {}
for ts, j in db.execute("select ts,json from ledger where source='gateway' and ts>=? and writer='brain.turn' and json like '%\"commit_to_submit\"%'", (T0,)):
    d = json.loads(j)
    if d.get("event") != "commit_to_submit" or d.get("run_id") not in runs: continue
    s = d.get("speculation")
    if isinstance(s, dict):
        shape[tuple(sorted(s))] += 1
        out[d["run_id"]] = {k: v for k, v in s.items() if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 24)}
    else:
        out[d["run_id"]] = s
print(json.dumps({"shape": [[list(k), v] for k, v in shape.most_common(5)], "spec": out}))
