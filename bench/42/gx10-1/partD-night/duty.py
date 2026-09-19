import sqlite3,json,collections
from datetime import datetime
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
c=sqlite3.connect(DB,uri=True)
f=lambda s: datetime.strptime(s[:23],'%Y-%m-%dT%H:%M:%S.%f')
# counters per hour
rows=[]
for ts,j in c.execute("select ts,json from ledger where writer='perception.tick' "
                      "and json_extract(json,'$.event')='tick_summary' order by id"):
    d=json.loads(j); sc=d.get('stage_counters',{}).get('sev')
    if sc: rows.append((ts,sc))
buck=collections.OrderedDict()
for ts,sc in rows: buck[ts[:13]]=(ts,sc)
# rows for call_ms/tokens per hour
E=[json.loads(j) for (j,) in c.execute("select json from ledger where writer='perception.sev' "
   "and json_extract(json,'$.event')='sev_event' order by id")]
byh=collections.defaultdict(list)
for r in E: byh[r['at'][11:13]].append(r)
def q(v,p):
    v=sorted(v); k=(len(v)-1)*p; i=int(k); return v[i] if i+1>=len(v) else v[i]+(v[i+1]-v[i])*(k-i)
allms=[r['call_ms'] for r in E]; MED=q(allms,.5)
alltok=[r['prompt_tokens'] for r in E]; MEDTOK=q(alltok,.5); MEANTOK=sum(alltok)/len(alltok)
print("night median call_ms (rows, n=%d) = %.0f ms ; median prompt_tokens = %.0f ; mean = %.0f"%(len(E),MED,MEDTOK,MEANTOK))
prev_ts='2026-09-19T05:34:06.000Z'; prev={}
print("\nhour | span_s | described | d/h | med_call_ms(hr,rows) | engine_duty(hr) | duty@night_median")
tot_d=0
for h,(ts,sc) in buck.items():
    dt=(f(ts)-f(prev_ts)).total_seconds()
    dd=sc['described']-prev.get('described',0)
    hr_ms=q([r['call_ms'] for r in byh[h[11:13]]],.5) if byh[h[11:13]] else None
    duty_hr = dd*hr_ms/1000/dt*100 if hr_ms else None
    duty_nm = dd*MED/1000/dt*100
    print("%sZ | %6.0f | %9d | %5.1f | %s | %s | %6.1f%%"%(
        h[11:],dt,dd,dd*3600/dt,
        ("%20.0f"%hr_ms) if hr_ms else ("%20s"%"-- (no rows)"),
        ("%14.1f%%"%duty_hr) if duty_hr else ("%15s"%"--"),duty_nm))
    tot_d+=dd; prev=sc; prev_ts=ts
span=(f(rows[-1][0])-f(prev_ts.replace(prev_ts,'2026-09-19T05:34:06.000Z'))).total_seconds()
tot=(f(rows[-1][0])-f('2026-09-19T05:34:06.000Z')).total_seconds()
print("\nWHOLE STAGE UPTIME 05:34:06Z -> %s = %.0f s = %.2f h"%(rows[-1][0],tot,tot/3600))
D=rows[-1][1]['described']
print("  described %d -> %.1f/h ; engine duty = %d x %.0f ms / %.0f s = %.1f%%"%(D,D*3600/tot,D,MED,tot,D*MED/1000/tot*100))
print("  events %d -> %.1f/h ; emitted %d -> %.1f/h"%(rows[-1][1]['events'],rows[-1][1]['events']*3600/tot,
      rows[-1][1]['emitted'],rows[-1][1]['emitted']*3600/tot))
print("  filtered_non_event %d + filtered_camera_narration %d + events %d = %d  (described %d)"%(
  rows[-1][1]['filtered_non_event'],rows[-1][1]['filtered_camera_narration'],rows[-1][1]['events'],
  rows[-1][1]['filtered_non_event']+rows[-1][1]['filtered_camera_narration']+rows[-1][1]['events'],D))
fm,fl=rows[-1][1]['fires_motion'],rows[-1][1]['fires_lowmotion']
print("  fires_motion %d + fires_lowmotion %d = %d ; minus skipped_speech %d + skipped_inflight %d = %d ; described %d"%(
  fm,fl,fm+fl,rows[-1][1]['skipped_speech'],rows[-1][1]['skipped_inflight'],
  fm+fl-rows[-1][1]['skipped_speech']-rows[-1][1]['skipped_inflight'],D))
print("\nCOST, night total")
print("  rowed clips n=%d: prompt %d, completion %d, call_ms %.0f s"%(len(E),sum(alltok),sum(r['completion_tokens'] for r in E),sum(allms)/1000))
print("  INFERRED all %d describes at the rowed median %d prompt tok: %.2f M prompt tokens"%(D,MEDTOK,D*MEDTOK/1e6))
print("  INFERRED all %d describes at the rowed mean   %.0f prompt tok: %.2f M prompt tokens"%(D,MEANTOK,D*MEANTOK/1e6))
print("  INFERRED engine-seconds all describes at median %.0f ms: %.0f s = %.2f h of GPU"%(MED,D*MED/1000,D*MED/1000/3600))
