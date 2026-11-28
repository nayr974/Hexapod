import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for ev in ("tts_trace","decode_pacing","turn_cut","speech_outcome_set"):
    for (i, ts, j) in c.execute("select id, ts, json from ledger where source='gateway' and json_extract(json,'$.event')=? and ts >= '2026-11-28T18:29:00Z' order by id", (ev,)):
        print(json.dumps({"_id": i, "_ts": ts, "_ev": ev, **json.loads(j)}))
