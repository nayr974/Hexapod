#!/usr/bin/env python3
"""106 B.1: why 76% find nothing, from the per-minute tick counters."""
import sqlite3, json, statistics as st
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB, uri=True)
KEYS=["described","events","emitted","filtered_non_event","filtered_camera_narration",
      "filtered_static_onset","fires_motion","fires_lowmotion","skipped_cooldown",
      "skipped_speech","skipped_inflight","skipped_lowmotion_absent","calls_failed","clips_dropped"]
sel=",".join(f"json_extract(json,'$.stage_counters.sev.{k}')" for k in KEYS)
q=f"""select ts,{sel} from ledger where writer='perception.tick'
 and json_extract(json,'$.event')='tick_summary' and ts>='2026-09-24T08:25:33' and ts<'2026-09-25T06:06:00' order by ts"""
rows=[dict(zip(["ts"]+KEYS,r)) for r in db.execute(q)]
mins=[]
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except ValueError: pass
for a,b in zip(rows,rows[1:]):
    if b["described"]<a["described"]: continue
    d={k:b[k]-a[k] for k in KEYS}
    d["t0"],d["t1"]=a["ts"],b["ts"]; d["dt"]=T(b["ts"])-T(a["ts"])
    mins.append(d)
print(f"minute buckets: {len(mins)}  total described={sum(m['described'] for m in mins)}")
print("\n== non-event fraction against the minute's describe rate (full population) ==")
import collections
bands=[(0,0),(1,2),(3,4),(5,6),(7,8),(9,20)]
print(f"{'describes/min':>14} {'buckets':>8} {'describes':>10} {'events':>8} {'nonev':>8} {'nonev%':>8} {'emitted':>8} {'emit%':>7}")
for lo,hi in bands:
    sel=[m for m in mins if lo<=m["described"]<=hi]
    dsc=sum(m["described"] for m in sel); ev=sum(m["events"] for m in sel)
    ne=sum(m["filtered_non_event"] for m in sel); em=sum(m["emitted"] for m in sel)
    if dsc==0 and lo>0: continue
    print(f"{lo}-{hi:<12} {len(sel):8d} {dsc:10d} {ev:8d} {ne:8d} {100*ne/max(1,dsc):7.1f}% {em:8d} {100*em/max(1,dsc):6.1f}%")
print("\n== the trigger -> call reconciliation for the epoch (must be exact) ==")
tot={k:sum(m[k] for m in mins) for k in KEYS}
fires=tot["fires_motion"]+tot["fires_lowmotion"]
consumed=tot["described"]+tot["calls_failed"]+tot["clips_dropped"]+tot["skipped_speech"]+tot["skipped_inflight"]
print(f"  fires = {tot['fires_motion']} motion + {tot['fires_lowmotion']} lowmotion = {fires}")
print(f"  described {tot['described']} + failed {tot['calls_failed']} + clips_dropped {tot['clips_dropped']}"
      f" + skipped_speech {tot['skipped_speech']} + skipped_inflight {tot['skipped_inflight']} = {consumed}")
print(f"  residual = {fires-consumed}")
print(f"  motion fires are {100*tot['fires_motion']/fires:.1f}% of all fires")
print(f"  skipped_cooldown ticks = {tot['skipped_cooldown']} (ticks, not fires)")
print(f"  skipped_lowmotion_absent = {tot['skipped_lowmotion_absent']} (low-fires the presence gate refused)")
