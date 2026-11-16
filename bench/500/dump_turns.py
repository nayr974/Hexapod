# Brief 500 step 0: the live session's robot lines and his turns since
# 2026-11-15T00:00Z, read-only, as JSON on stdout.
# scp bench/500/dump_turns.py ryan@192.168.88.1:/tmp/x.py && ssh ryan@192.168.88.1 'python3 /tmp/x.py' > turns.json
import json, os, sqlite3
p = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c = sqlite3.connect("file:" + p + "?mode=ro", uri=True)
rows = c.execute(
    "SELECT id, ts, role, source, run_id, text FROM turns WHERE session_id='reachy' "
    "AND ts >= '2026-11-15T00:00:00' AND (role='assistant' OR source IN ('voice','web','presence','social')) "
    "ORDER BY id").fetchall()
print(json.dumps([dict(zip(("id", "ts", "role", "source", "run_id", "text"), r)) for r in rows]))
