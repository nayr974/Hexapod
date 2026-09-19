#!/usr/bin/env python3
"""Task 50 Part E -- READ ONLY. The residual, sized three ways.

(1) row-derived collision rate   -- a LOWER BOUND (filtered describes have no row)
(2) row-only duty cycle          -- what random timing would give, same population
(3) all-describe duty cycle      -- from the stage's `described` counter, no rows
Enrichment = (1)/(2), measured on the SAME rowed population, so it is apples to
apples. Corrected estimate = (3) x enrichment.  All INFERRED where marked.
"""
import json, os, sqlite3
from datetime import datetime, timezone
DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
C = sqlite3.connect('file:%s?mode=ro' % DB, uri=True); C.row_factory = sqlite3.Row
def t(s): return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def hb(s): return s[:13]
END='2026-09-19T20:40:00Z'
SPANS=[('A detector live','2026-09-19T05:34:06Z'),('B 960 change','2026-09-19T20:07:57Z')]
WIN={'8f fit (835+108*8)':1.699,'flat 1.9 s (task)':1.900,'5f fit (835+108*5)':1.375}

# --- describes with rows
SEV=[]
for (j,) in C.execute("select json from ledger where source='perception' and "
        "json_extract(json,'$.event')='sev_event' order by id"):
    d=json.loads(j)
    if not d.get('started_at'): continue
    SEV.append((t(d['started_at']), d['started_at'], (d.get('clip') or {}).get('frames'),
                tuple((d.get('clip') or {}).get('wh') or ())))
# --- first calls of voice turns
GW={}
for (j,) in C.execute("select json from ledger where source='model_gateway' order by id"):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    tg=d.get('tags') or {}
    if tg.get('consumer')!='turn' or tg.get('burst')!='1': continue
    GW.setdefault(tg.get('run_id'),[]).append(
        {'submit': t(d['ts'])-(d.get('total_ms') or 0)/1000.0,'ttft':d.get('ttft_ms'),'ts':d['ts']})
TURNS=[]
for r in C.execute("select ts,run_id,substr(coalesce(text,''),1,36) tx from turns "
                   "where source='voice' and role='user' order by id"):
    g=GW.get(r['run_id'])
    if not g: continue
    TURNS.append({'ts':r['ts'],'run':r['run_id'],'tx':r['tx'],
                  'submit':min(x['submit'] for x in g),'ttft':sorted(g,key=lambda x:x['submit'])[0]['ttft']})
# --- described per hour from the stage counter
PH, TS, prev = {}, {}, None
for ts,j in C.execute("select ts,json from ledger where source='perception' and "
        "json_extract(json,'$.event')='tick_summary' order by id"):
    v=((json.loads(j).get('stage_counters') or {}).get('sev') or {}).get('described')
    if v is None: continue
    if prev and v>=prev[1]:
        PH[hb(ts)]=PH.get(hb(ts),0)+(v-prev[1]); TS[hb(ts)]=TS.get(hb(ts),0.0)+(t(ts)-t(prev[0]))
    prev=(ts,v)

def qs(v,p):
    v=sorted(v);  return None if not v else v[min(len(v)-1,int(round(p*(len(v)-1))))]

for name,cut in SPANS:
    c0,c1=t(cut),t(END)
    turns=[x for x in TURNS if c0<=x['submit']<=c1]
    hours=sorted(h for h in PH if hb(cut)<=h<=hb(END))
    active=[h for h in hours if any(hb(x['ts'])==h for x in turns)]
    cov=sum(TS.get(h,0.0) for h in active)
    D=sum(PH.get(h,0) for h in active)
    sev=[s for s in SEV if c0<=s[0]<=c1 and hb(s[1]) in active]
    ta=[x for x in turns if hb(x['ts']) in active]
    print('='*78)
    print('SPAN %s   since %s   ACTIVE HOURS = %s' % (name,cut,active))
    print('  coverage in active hours %.2f h ; described (stage counter) %d (%.1f/h) ;'
          ' sev_event rows %d (%.1f/h) ; voice first-calls %d (%.1f/h)'
          % (cov/3600,D,D/(cov/3600),len(sev),len(sev)/(cov/3600),len(ta),len(ta)/(cov/3600)))
    print('  ROW BLINDNESS: multiplier described/rows = %d/%d = %.2f x' % (D,len(sev),D/len(sev)))
    for wl,w in WIN.items():
        hit=[x for x in ta if any(s[0]<=x['submit']<=s[0]+w for s in sev)]
        n=len(ta); r_obs=len(hit)/n if n else 0
        duty_row=len(sev)*w/cov; duty_all=D*w/cov
        enr=r_obs/duty_row if duty_row else 0
        corr=min(1.0,duty_all*enr)
        print('  -- window %-22s' % wl)
        print('     (1) row-derived collisions          %d/%d = %5.2f %%   LOWER BOUND'%(len(hit),n,100*r_obs))
        print('     (2) row-only duty (random timing)   %5.2f %%   -> enrichment (1)/(2) = %.2f x'%(100*duty_row,enr))
        print('     (3) all-describe duty (no rows)     %5.2f %%   <- floor under random timing'%(100*duty_all))
        print('     (4) corrected = (3) x enrichment    %5.2f %%   INFERRED'%(100*corr))
        tph=len(ta)/(cov/3600)
        print('     turns affected / h : lower bound %.2f  |  random-timing floor %.2f  |  corrected %.2f'
              %(r_obs*tph, duty_all*tph, corr*tph))
        if wl.startswith('8f'):
            th=[x['ttft'] for x in hit if x['ttft'] is not None]
            to=[x['ttft'] for x in ta if x not in hit and x['ttft'] is not None]
            for lbl,v in (('colliding',th),('other',to)):
                print('     TTFT %-10s n=%2d p50=%s p90=%s max=%s'%(lbl,len(v),
                    '%7.0f'%qs(v,.5) if v else '-','%7.0f'%qs(v,.9) if v else '-','%7.0f'%max(v) if v else '-'))
    # nearest describe start, for every active-hour first call
    off=[]
    for x in ta:
        d=[x['submit']-s[0] for s in sev if abs(x['submit']-s[0])<60]
        pos=[v for v in d if v>=0]
        if pos: off.append(min(pos))
    print('  offset submit-minus-nearest-preceding-describe-start (rowed describes only), n=%d:'%len(off))
    print('     p10=%.2fs p25=%.2fs p50=%.2fs p75=%.2fs'%tuple(qs(off,p) for p in (.1,.25,.5,.75)) if off else '     -')
