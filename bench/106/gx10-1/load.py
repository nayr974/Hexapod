import sqlite3, json, sys
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
con=sqlite3.connect(DB, uri=True)
q="""select ts, json_extract(json,'$.window_s'),
 json_extract(json,'$.stage_counters.sev.described'),
 json_extract(json,'$.stage_counters.sev.events'),
 json_extract(json,'$.stage_counters.sev.emitted'),
 json_extract(json,'$.stage_counters.sev.filtered_non_event'),
 json_extract(json,'$.stage_counters.sev.filtered_camera_narration'),
 json_extract(json,'$.stage_counters.sev.filtered_ego_narration'),
 json_extract(json,'$.stage_counters.sev.filtered_static_onset'),
 json_extract(json,'$.stage_counters.sev.fires_motion'),
 json_extract(json,'$.stage_counters.sev.fires_lowmotion'),
 json_extract(json,'$.stage_counters.sev.skipped_cooldown'),
 json_extract(json,'$.stage_counters.sev.skipped_speech'),
 json_extract(json,'$.stage_counters.sev.skipped_inflight'),
 json_extract(json,'$.stage_counters.sev.skipped_lowmotion_absent'),
 json_extract(json,'$.stage_counters.sev.lowfire_failopen'),
 json_extract(json,'$.stage_counters.sev.calls_failed'),
 json_extract(json,'$.stage_counters.sev.clips_dropped'),
 json_extract(json,'$.stage_counters.sev.sev_held'),
 json_extract(json,'$.stage_counters.sev.sev_aborted'),
 json_extract(json,'$.stage_counters.sev.ticks')
 from ledger where source='perception' and writer='perception.tick'
 and json_extract(json,'$.event')='tick_summary' and ts>='2026-09-19'
 order by ts"""
rows=con.execute(q).fetchall()
print("n tick rows", len(rows), rows[0][0], rows[-1][0])
# detect resets: described decreasing
resets=[]
prev=None
for r in rows:
    if prev is not None and r[2] is not None and prev[2] is not None and r[2] < prev[2]:
        resets.append((prev[0], r[0], prev[2], r[2]))
    prev=r
print("resets (described decreased):")
for a in resets: print("  ", a)
