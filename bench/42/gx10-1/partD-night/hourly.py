import sqlite3,json
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
c=sqlite3.connect(DB,uri=True)
Q=("select id,ts,json from ledger where writer='perception.tick' "
   "and json_extract(json,'$.event')='tick_summary' "
   "and ts>='2026-09-19T05:34:00Z' order by id")
rows=[]
for i,ts,j in c.execute(Q):
    d=json.loads(j); sc=d.get('stage_counters',{}).get('sev')
    if sc is None: continue
    rows.append((ts,sc,d.get('stage_counters',{})))
print("tick_summary rows with sev counters:",len(rows),rows[0][0],"->",rows[-1][0])
KEYS=['described','emitted','events','fires_motion','fires_lowmotion','filtered_non_event',
      'filtered_camera_narration','calls_failed','clips_dropped','dropped_egomotion',
      'skipped_cooldown','skipped_stale','skipped_speech','skipped_inflight','silences','filtered']
# hourly snapshots: last row in each wall-clock hour
import collections
buckets=collections.OrderedDict()
for ts,sc,_ in rows:
    h=ts[:13]
    buckets[h]=(ts,sc)
prev=None
print()
hdr=["hour","descr","d/h","events","e/h","emit","em/h","fires_m","fires_lm","filt_ne","filt_cam"]
print(" | ".join(hdr))
first=rows[0][1]
for h,(ts,sc) in buckets.items():
    if prev is None:
        base_ts,base=ts,sc
        # zero baseline: stage started 05:34:06, counters begin at 0
        prev=(ts,{k:0 for k in KEYS}); prev_ts='2026-09-19T05:34:06Z'
    dt=None
    from datetime import datetime
    f=lambda s: datetime.strptime(s[:23],'%Y-%m-%dT%H:%M:%S.%f') if '.' in s else datetime.strptime(s[:19],'%Y-%m-%dT%H:%M:%S')
    dt=(f(ts)-f(prev_ts)).total_seconds()
    d={k:sc.get(k,0)-prev[1].get(k,0) for k in KEYS}
    print("%s | %5d | %6.1f | %5d | %5.1f | %4d | %5.1f | %6d | %6d | %6d | %5d  (span %.0fs)"%(
        h[11:]+"Z", d['described'], d['described']*3600/dt, d['events'], d['events']*3600/dt,
        d['emitted'], d['emitted']*3600/dt, d['fires_motion'], d['fires_lowmotion'],
        d['filtered_non_event'], d['filtered_camera_narration'], dt))
    prev=(ts,sc); prev_ts=ts
print()
print("CUMULATIVE at",rows[-1][0])
for k in KEYS: print("  %-26s %d"%(k,rows[-1][1].get(k,'MISSING')))
for k in ('describe_per_min','emit_per_min','grays','ticks','rows_written','rows_lost','dropped_too_few_frames','dropped_no_cv2','dropped_mux_failed','filtered_ego_narration','filtered_static_onset'):
    print("  %-26s %s"%(k,rows[-1][1].get(k,'MISSING')))
print(" sev.novelty:",rows[-1][2].get('sev.novelty'))
print(" sev.confirm:",rows[-1][2].get('sev.confirm'))
print(" sev.buffer:",rows[-1][2].get('sev.buffer'))
