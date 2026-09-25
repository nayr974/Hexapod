import sqlite3, json, datetime as dt
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
con=sqlite3.connect(DB, uri=True)
KEYS=["described","events","emitted","filtered_non_event","filtered_camera_narration",
 "filtered_ego_narration","filtered_static_onset","fires_motion","fires_lowmotion",
 "skipped_cooldown","skipped_speech","skipped_inflight","skipped_lowmotion_absent",
 "lowfire_failopen","calls_failed","clips_dropped","sev_held","sev_aborted","ticks","grays"]
sel=",".join(f"json_extract(json,'$.stage_counters.sev.{k}')" for k in KEYS)
q=f"""select ts,{sel} from ledger where source='perception' and writer='perception.tick'
 and json_extract(json,'$.event')='tick_summary' and ts>='2026-09-19' order by ts"""
rows=con.execute(q).fetchall()
recs=[]
for r in rows:
    d={"ts":r[0]}
    for i,k in enumerate(KEYS): d[k]=r[i+1]
    recs.append(d)

def deltas(a,b):
    """delta between two consecutive tick rows; None if reset."""
    if a["described"] is None or b["described"] is None: return None
    if b["described"] < a["described"]: return None
    return {k:(b[k]-a[k]) if (a[k] is not None and b[k] is not None) else None for k in KEYS}

import collections
def window(t0,t1):
    sel=[r for r in recs if t0<=r["ts"]<t1]
    tot=collections.Counter()
    covered=0.0
    for a,b in zip(sel,sel[1:]):
        d=deltas(a,b)
        if d is None: continue
        for k in KEYS:
            if d[k] is not None: tot[k]+=d[k]
        ta=dt.datetime.fromisoformat(a["ts"].replace("Z","+00:00"))
        tb=dt.datetime.fromisoformat(b["ts"].replace("Z","+00:00"))
        covered+=(tb-ta).total_seconds()
    return tot, covered, (sel[0]["ts"] if sel else None), (sel[-1]["ts"] if sel else None)

print(f"{'day':12} {'cov_h':>6} {'desc':>6} {'/h':>7} {'events':>7} {'nonev':>7} {'nonev%':>7} {'cam':>5} {'ego':>4} {'static':>6} {'emit':>5} {'fireM':>7} {'fireL':>6} {'held':>5} {'abort':>5} {'failed':>6}")
for day in ["2026-09-19","2026-09-20","2026-09-21","2026-09-22","2026-09-23","2026-09-24","2026-09-25"]:
    t,cov,a,b=window(day, day[:8]+f"{int(day[8:])+1:02d}")
    h=cov/3600
    if not h: continue
    dsc=t["described"]
    print(f"{day:12} {h:6.2f} {dsc:6d} {dsc/h:7.2f} {t['events']:7d} {t['filtered_non_event']:7d} "
          f"{100*t['filtered_non_event']/max(1,dsc):6.1f}% {t['filtered_camera_narration']:5d} {t['filtered_ego_narration']:4d} "
          f"{t['filtered_static_onset']:6d} {t['emitted']:5d} {t['fires_motion']:7d} {t['fires_lowmotion']:6d} "
          f"{t['sev_held']:5d} {t['sev_aborted']:5d} {t['calls_failed']:6d}")
print()
# the chosen epoch
for label,t0,t1 in [("epoch 09-24 08:25:33 -> now","2026-09-24T08:25:33","2026-09-25T06:06:00"),
                    ("cal day 09-21","2026-09-21T00:00:00","2026-09-22T00:00:00"),
                    ("09-24 day part (08:25-15:40)","2026-09-24T08:25:33","2026-09-24T15:40:00"),
                    ("09-24 outage (15:40-17:23)","2026-09-24T15:40:00","2026-09-24T17:23:00"),
                    ("09-24 eve (17:23-24:00)","2026-09-24T17:23:00","2026-09-25T00:00:00"),
                    ("09-25 night (00:00-06:06)","2026-09-25T00:00:00","2026-09-25T06:06:00")]:
    t,cov,a,b=window(t0,t1); h=cov/3600
    print(f"{label:32} cov={h:6.3f}h first={a} last={b}")
    print("   ", dict(t))
