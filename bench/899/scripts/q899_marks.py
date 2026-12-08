import sqlite3, json, sys
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0 = sys.argv[1]; out = {}
for ts, j in db.execute("select ts,json from ledger where source='gateway' and ts>=? and writer='brain.gateway_voice' and json like '%\"turn_marks\"%'", (T0,)):
    d = json.loads(j)
    if d.get("event") != "turn_marks" or d.get("session_id") != "reachy": continue
    v = d.get("speech_end_to_first_heard_ms")
    if not v or v <= 0 or not d.get("run_id"): continue
    m = d.get("marks_ms") or {}
    out[d["run_id"]] = {"ts": ts, "anchor_ts": d.get("anchor_ts"), "anchor": d.get("anchor"), "m": {k: v2 for k, v2 in m.items() if isinstance(v2, (int, float))}, "se2h": v}
json.dump(out, sys.stdout)
