import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
T="2026-11-28T22:08"
out = {}
for ev in ("tts_trace","body.speaker","late_context","turn_marks","decode_pacing"):
    out[ev] = [dict(id=i, ts=ts, j=json.loads(j)) for i, ts, j in c.execute(
        "select id, ts, json from ledger where source='gateway' and json_extract(json,'$.event')=? and ts >= ? order by id", (ev, T))]
json.dump(out, sys.stdout)
