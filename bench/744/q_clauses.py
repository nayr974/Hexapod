# Brief 744 E (from 704): the last 20 tts_trace rows of session reachy, read-only.
# ssh ryan@192.168.88.1 'timeout 120 python3 -' < q_clauses.py.txt > clauses.json
import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
rows = c.execute("select id, ts, json from ledger where source='gateway' and "
                 "json_extract(json,'$.event')='tts_trace' and "
                 "json_extract(json,'$.session_id')='reachy' order by id desc limit 20").fetchall()
out = []
KEEP = ("index", "chars", "text", "text_truncated", "style", "pause_ms", "pause_applied_ms",
        "head_trim_ms", "onset_ms", "t_request_ms", "t_engine_first_byte_ms",
        "t_last_chunk_ms", "chunks", "bytes", "audio_seconds", "emit_reason")
for i, ts, j in reversed(rows):
    j = json.loads(j)
    out.append(dict(id=i, ts=ts, run_id=j.get("run_id"),
                    clauses=[{k: cl.get(k) for k in KEEP} for cl in j.get("clauses", [])]))
json.dump(out, sys.stdout)
