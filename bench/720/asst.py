import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
rows=[]
prev=None
for r in c.execute("select id,ts,role,source,run_id,speech_outcome,text from turns where ts >= '2026-11-28T01:58' and session_id='reachy' order by ts"):
    if r[2]=='assistant':
        rows.append({"id":r[0],"ts":r[1],"run":r[4],"out":r[5],"text":r[6],"prev_src":prev and prev[3],"prev_text":prev and (prev[6] or "")[:200]})
    prev=r
print(json.dumps(rows))
