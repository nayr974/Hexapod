import sqlite3, json
db = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
c = db.cursor()
# 1. sev_dropped rows: count, last ts, by reason
q1 = ("SELECT json_extract(json,'$.reason') AS r, COUNT(*), MIN(ts), MAX(ts) "
      "FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='sev_dropped' "
      "GROUP BY r ORDER BY 2 DESC")
print("Q1:", q1)
for row in c.execute(q1): print("   ", row)
# 2. all sev_* event counts + last ts
q2 = ("SELECT json_extract(json,'$.event') AS e, COUNT(*), MAX(ts) FROM ledger "
      "WHERE source='perception' AND json_extract(json,'$.event') LIKE 'sev\\_%' ESCAPE '\\' "
      "GROUP BY e ORDER BY 2 DESC")
print("Q2:", q2)
for row in c.execute(q2): print("   ", row)
# 3. the dropped_* counters on the newest tick_summary and on the epoch-start one
q3 = ("SELECT ts, json_extract(json,'$.stage_counters.sev.clips_dropped'),"
      "json_extract(json,'$.stage_counters.sev.dropped_too_few_frames'),"
      "json_extract(json,'$.stage_counters.sev.dropped_egomotion'),"
      "json_extract(json,'$.stage_counters.sev.dropped_no_cv2'),"
      "json_extract(json,'$.stage_counters.sev.dropped_mux_failed'),"
      "json_extract(json,'$.stage_counters.sev.dropped_speech_held'),"
      "json_extract(json,'$.stage_counters.sev.dropped_speech_abort'),"
      "json_extract(json,'$.stage_counters.sev.described'),"
      "json_extract(json,'$.stage_counters.sev.rows_lost') "
      "FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='tick_summary' "
      "AND ts >= '2026-09-24T08:25' ORDER BY ts LIMIT 1")
print("Q3 (first tick of epoch):", q3)
for row in c.execute(q3): print("   ", row)
q4 = q3.replace("ORDER BY ts LIMIT 1","ORDER BY ts DESC LIMIT 1")
print("Q4 (newest tick):")
for row in c.execute(q4): print("   ", row)
