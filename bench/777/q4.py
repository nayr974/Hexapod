import sqlite3, json, os
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
rows = c.execute("""select ts, text, source, superseded_by from turns where session_id='reachy' and role='user'
  and ts >= '2026-11-27' order by ts""").fetchall()
exist = set(os.listdir("/home/ryan/voice-clips"))
print("JSON" + json.dumps({"turns": rows, "clips": sorted(x for x in exist if x >= "20261127")}))
