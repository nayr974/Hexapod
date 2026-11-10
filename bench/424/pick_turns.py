"""424: the 40 most recent of his voice/web turns on the live session, read-only.
Population: turns.role='user' AND source IN ('voice','web') AND session_id='reachy'
(the live session; every bench/probe session is a different session_id, so excluded
first), non-empty text. Writes jsonl to argv[1]. Nothing is written to the store."""
import json, sqlite3, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
Q = ("SELECT id, ts, source, speaker, text FROM turns WHERE role='user' AND source IN ('voice','web') "
     "AND session_id='reachy' AND text IS NOT NULL AND length(trim(text))>0 ORDER BY ts DESC LIMIT 40")
rows = list(c.execute(Q))[::-1]
with open(sys.argv[1], "w") as f:
    for r in rows:
        f.write(json.dumps(dict(zip(["id", "ts", "source", "speaker", "text"], r))) + "\n")
print(len(rows), rows[0][1], rows[-1][1], Q)
