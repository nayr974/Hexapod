import sqlite3,json,statistics as st
from collections import Counter
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
c=sqlite3.connect(DB,uri=True)
Q=("select id,json from ledger where writer='perception.sev' "
   "and json_extract(json,'$.event')='sev_event' order by id")
R=[json.loads(j) for _,j in c.execute(Q)]
print("n=%d  span %s -> %s"%(len(R),R[0]['at'],R[-1]['at']))
def q(v,p):
    v=sorted(v); 
    if not v: return float('nan')
    k=(len(v)-1)*p; f=int(k); return v[f] if f+1>=len(v) else v[f]+(v[f+1]-v[f])*(k-f)
def d(name,v,fmt="%.4f"):
    print(("  %-14s n=%-4d min "+fmt+"  p10 "+fmt+"  p25 "+fmt+"  med "+fmt+"  p75 "+fmt+"  p90 "+fmt+"  max "+fmt+"  mean "+fmt)%(
        name,len(v),min(v),q(v,.10),q(v,.25),q(v,.50),q(v,.75),q(v,.90),max(v),sum(v)/len(v)))
print("\n-- trigger split ON ROWS --", Counter(r['trigger'] for r in R))
print("-- compose --",Counter(r['compose'] for r in R))
print("-- emitted --",Counter(r['emitted'] for r in R))
print("-- confirmed --",Counter(r['confirmed'] for r in R),"confirm_via",Counter(r['confirm_via'] for r in R))
print("-- novelty_mode --",Counter(r['novelty_mode'] for r in R))
print("-- kind --",Counter(r.get('kind') for r in R))
print("\n== DISTRIBUTIONS (all %d rows) =="%len(R))
d("salience",[r['salience'] for r in R])
d("novelty",[r['novelty'] for r in R])
d("novelty_sim",[r['novelty_sim'] for r in R])
d("motion_norm",[r['motion_norm'] for r in R])
d("motion raw",[r['motion'] for r in R],"%.2f")
d("vl_score",[r['vl_score'] for r in R],"%.2f")
d("call_ms",[r['call_ms'] for r in R],"%.0f")
d("prompt_tok",[r['prompt_tokens'] for r in R],"%.0f")
d("completion",[r['completion_tokens'] for r in R],"%.0f")
d("clip_s",[r['clip']['duration_s'] for r in R],"%.2f")
d("frames",[r['clip']['frames'] for r in R],"%.0f")
d("billed_fr",[r['clip']['billed_frames'] for r in R],"%.0f")
d("clip_bytes",[r['clip']['bytes'] for r in R],"%.0f")
d("shift_px",[r['egomotion']['shift_px'] for r in R],"%.2f")
d("shift_px_raw",[r['egomotion']['shift_px_raw'] for r in R],"%.2f")
d("shift_conf",[r['egomotion']['shift_conf'] for r in R],"%.4f")
d("pose_shift_px",[r['egomotion']['pose_shift_px'] for r in R],"%.2f")
d("ego pairs",[r['egomotion']['pairs'] for r in R],"%.0f")
print("  guard_px values:",Counter(r['egomotion']['guard_px'] for r in R),"min_conf",Counter(r['egomotion']['min_conf'] for r in R))
print("\n== NOVELTY ==")
nv=[r['novelty'] for r in R]
print("  novelty==1.0 exactly: %d / %d = %.1f%%"%(sum(1 for v in nv if v==1.0),len(nv),100*sum(1 for v in nv if v==1.0)/len(nv)))
print("  novelty >=0.99: %d ; >=0.9: %d ; <=0.1: %d ; <=0.01: %d"%(
    sum(1 for v in nv if v>=0.99),sum(1 for v in nv if v>=0.9),sum(1 for v in nv if v<=0.1),sum(1 for v in nv if v<=0.01)))
print("  novelty_prior non-null:",sum(1 for r in R if r['novelty_prior'] is not None))
# histogram
bins=[0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.0001]
h=[0]*10
for v in nv:
    for i in range(10):
        if bins[i]<=v<bins[i+1]: h[i]+=1;break
print("  novelty hist 0.0-1.0 by 0.1:",h)
# novelty vs time (decay): first 20 rows vs last 20
print("  first 10 novelty:",[round(r['novelty'],3) for r in R[:10]])
print("  last 10 novelty :",[round(r['novelty'],3) for r in R[-10:]])
# per-hour median novelty
import collections
byh=collections.OrderedDict()
for r in R: byh.setdefault(r['at'][11:13],[]).append(r)
print("\n== PER HOUR, ROWS ONLY ==")
print("  hr  n   emit  med_sal  med_nov  med_vl  med_call_ms  sum_prompt_tok  med_shift_px  trig(m/lm)")
for hh,rr in byh.items():
    print("  %sZ %3d  %3d   %.4f   %.4f   %.2f   %6.0f      %9d     %.2f      %d/%d"%(
        hh,len(rr),sum(1 for r in rr if r['emitted']),
        q([r['salience'] for r in rr],.5),q([r['novelty'] for r in rr],.5),
        q([r['vl_score'] for r in rr],.5),q([r['call_ms'] for r in rr],.5),
        sum(r['prompt_tokens'] for r in rr),q([r['egomotion']['shift_px'] for r in rr],.5),
        sum(1 for r in rr if r['trigger']=='motion'),sum(1 for r in rr if r['trigger']=='lowmotion')))
print("\n== TOKENS / COST, ROWS ONLY ==")
print("  prompt total %d  completion total %d  call_ms total %.0f s"%(
    sum(r['prompt_tokens'] for r in R),sum(r['completion_tokens'] for r in R),sum(r['call_ms'] for r in R)/1000))
print("  distinct prompt_tokens:",Counter(r['prompt_tokens'] for r in R).most_common(8))
print("\n== SHIFT_PX AGAINST GUARD ==")
sp=sorted(r['egomotion']['shift_px'] for r in R)
for g in (2,3,4,5,6,8,10,12,15,20,25,50):
    n=sum(1 for v in sp if v>=g)
    print("  guard %5.1f px -> would drop %3d / %d = %5.2f%%"%(g,n,len(sp),100*n/len(sp)))
print("  top 15 shift_px:",[round(v,2) for v in sp[-15:]])
print("\n== THRESHOLD SWEEP (rows only; emission only) ==")
sal=[r['salience'] for r in R]
from datetime import datetime
f=lambda s: datetime.strptime(s[:23],'%Y-%m-%dT%H:%M:%S.%f')
span=(f(R[-1]['at'])-f(R[0]['at'])).total_seconds()
print("  row span %.0f s = %.2f h"%(span,span/3600))
for t in (0.20,0.25,0.30,0.35,0.40,0.45,0.50):
    n=sum(1 for v in sal if v>=t)
    print("  thresh %.2f -> %3d emits of %d (%.1f%%), %.1f/h over the row span"%(t,n,len(sal),100*n/len(sal),n*3600/span))
print("\n  vl_score values:",sorted(Counter(r['vl_score'] for r in R).items()))
