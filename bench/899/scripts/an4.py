import json,collections
from datetime import datetime
T=json.load(open('tt.json')); d=json.load(open('q899_out.json'))
def q(xs,p):
    xs=sorted(x for x in xs if x is not None); k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
def ols(pts):
    n=len(pts); mx=sum(x for x,_ in pts)/n; my=sum(y for _,y in pts)/n
    b=sum((x-mx)*(y-my) for x,y in pts)/sum((x-mx)**2 for x,_ in pts); return my-b*mx,b
idle=[t for t in T if t['ttft'] is not None and t['unc'] is not None and not t['ov'] and t['err'] is None]
pts=[(t['unc'],t['ttft']) for t in idle]
a,b=ols(pts); print('idle turns n',len(pts),'OLS ttft = %.1f + %.4f*unc'%(a,b))
# robust: bin medians
bins=[0,400,600,800,1000,1400,2000,4000,8000,40000]
bm=[]
for lo,hi in zip(bins,bins[1:]):
    s=[y for x,y in pts if lo<=x<hi]; xs=[x for x,y in pts if lo<=x<hi]
    if s: print('unc %5d-%5d n %3d unc_med %6.0f ttft p50 %6.0f p90 %6.0f'%(lo,hi,len(s),q(xs,.5),q(s,.5),q(s,.9))); bm.append((q(xs,.5),q(s,.5)))
# Theil-Sen on idle pts with unc<=4000
import random
random.seed(899)
sl=[]
P2=[p for p in pts if p[0]<=4000]
for _ in range(20000):
    (x1,y1),(x2,y2)=random.sample(P2,2)
    if abs(x2-x1)>50: sl.append((y2-y1)/(x2-x1))
bs=q(sl,.5); ints=[y-bs*x for x,y in P2]; print('Theil-Sen (unc<=4000, n %d): ttft = %.1f + %.4f*unc'%(len(P2),q(ints,.5),bs))
# warm rows (idle) floor
gw=d['gw']; P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
warm=[g for g in gw if g['cons']=='warm' and g['ttft'] is not None and g['err'] is None and g['p'] and g['c'] is not None]
print('warm ok rows',len(warm),'unc dist',collections.Counter(min(g['p']-g['c'],99999)//100*100 for g in warm).most_common(6))
w17=[g['ttft'] for g in warm if g['p']-g['c']<=40]
print('warm unc<=40: n %d ttft p10 %.0f p50 %.0f p90 %.0f min %.0f'%(len(w17),q(w17,.1),q(w17,.5),q(w17,.9),min(w17)))
# idle warm: no other tier a in flight
for g in gw: g['end']=P(g['ts']); g['start']=g['end']-(g['tot'] or 0)/1000
gs=sorted(gw,key=lambda g:g['start'])
import bisect; st=[g['start'] for g in gs]
iw=[]
for g in warm:
    if g['p']-g['c']>40: continue
    we=g['start']+g['ttft']/1000; i=bisect.bisect_right(st,we)
    if not any(o is not g and o['end']>g['start'] and o['start']<we for o in gs[max(0,i-2000):i]): iw.append(g['ttft'])
print('IDLE warm unc<=40: n %d ttft p10 %.0f p50 %.0f p90 %.0f min %.0f'%(len(iw),q(iw,.1),q(iw,.5),q(iw,.9),min(iw)))
ft=[t['ttft'] for t in idle if t['unc']<=1700]
print('idle turns unc<=1700: n %d ttft p50 %.0f'%(len(ft),q(ft,.5)))
