"""715: the live session's turns (id, ts, role, source, speech_outcome,
superseded_by, text) for the offline grounding census. READ-ONLY."""
import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,session_id,role,source,speech_outcome,superseded_by,run_id,text from turns where session_id='reachy' order by id"):
    sys.stdout.write(json.dumps(r) + "\n")
