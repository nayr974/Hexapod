#!/usr/bin/env python3
"""Why did 8 gist calls START inside a reply, when the SpeechProbe forbids it?
Replays the probe's own predicate against the rows as they stood. Reads only."""
import sqlite3, json
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
def iso(s): return None if s is None else datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
db=sqlite3.connect(DB,uri=True)

cases=[("2026-09-14T02:59:18.461Z","ra86f3bcc073c"),("2026-09-14T06:40:04.670Z","r218f83b7e048"),
 ("2026-09-14T08:10:27.224Z","r27c6c19315ac"),("2026-09-14T15:46:25.239Z","r2744f071bde9"),
 ("2026-09-16T03:24:16.147Z","rf0747dfd2bf2"),("2026-09-18T20:02:06.703Z","r6a6fd78a0a0d"),
 ("2026-09-20T20:46:30.895Z","r1165ecb351a6"),("2026-09-21T22:11:26.056Z","rb56a15040c46")]

# control: the probe's tables must have rows
print("control runs rows:", db.execute("select count(*) from runs").fetchone()[0],
      " turns assistant rows:", db.execute("select count(*) from turns where role='assistant'").fetchone()[0])

for start, run in cases:
    t=iso(start)
    print(f"\n-- gist start {start}  run {run}")
    for r in db.execute("select ts,state,error from runs where run_id=? order by id",(run,)):
        mark = "<= gist start here" if iso(r[0])<=t else ""
        print(f"     run {r[0]} {r[1]:9s} {mark}")
    for r in db.execute("select ts,speech_outcome,spoken_ms,run_id from turns where run_id=? and role='assistant'",(run,)):
        print(f"     turn ts={r[0]} speech_outcome={r[1]} spoken_ms={r[2]}")
    # any OTHER run PENDING/STREAMING at that instant?
    q="""select run_id, max(ts), state from runs where ts<=? group by run_id having max(ts)>=?"""
    live=[x for x in db.execute(q,(start, (datetime.fromtimestamp(t-180,timezone.utc)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"))]
    busy=[x for x in live if x[2] in ("PENDING","STREAMING")]
    print(f"     runs whose LATEST state at the gist start was PENDING/STREAMING: {busy}")
