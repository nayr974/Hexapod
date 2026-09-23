"""Replay SpeechProbe.busy() literally against the rows as they stood."""
import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True); db.row_factory=sqlite3.Row
def iso(s): return dt.datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc).timestamp()
def s_iso(t): return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
RUN_LIVE={"PENDING","STREAMING"}; LOOKBACK=900.0; RUNLIM=400; GRACE=120.0; TURNLIM=20
cases=["2026-09-14T02:59:18.461Z","2026-09-14T06:40:04.670Z","2026-09-14T08:10:27.224Z",
 "2026-09-14T15:46:25.239Z","2026-09-16T03:24:16.147Z","2026-09-18T20:02:06.703Z",
 "2026-09-20T20:46:30.895Z","2026-09-21T22:11:26.056Z"]
for s in cases:
    now=iso(s)-0.005   # the probe ran just before started_at (encode_ms 1-5 ms)
    # leg 1/2 : rows are those VISIBLE at the probe instant -> id/ts <= now
    rows=db.execute("""select * from runs where ts>=? and ts<=? order by id desc limit ?""",
                    (s_iso(now-LOOKBACK), s_iso(now), RUNLIM)).fetchall()
    seen=set(); verdict=None
    for r in rows:
        rid=r["run_id"]
        if rid in seen: continue
        seen.add(rid)
        if r["state"] in RUN_LIVE:
            verdict=("busy","run_"+r["state"].lower(),rid,r["ts"]); break
    if verdict is None:
        turns=db.execute("""select * from turns where role='assistant' and ts>=? and ts<=?
                            order by id desc limit ?""",(s_iso(now-GRACE),s_iso(now),TURNLIM)).fetchall()
        nulls=[t for t in turns if t["speech_outcome"] is None]
        print(f"{s}: legs1/2 clear; turns in grace={len(turns)} null_outcome_now={len(nulls)}")
        for t in turns[:3]:
            print(f"     id={t['id']} ts={t['ts']} run={t['run_id']} outcome={t['speech_outcome']} spoken_ms={t['spoken_ms']} session={t['session_id']}")
    else:
        print(f"{s}: {verdict}")
