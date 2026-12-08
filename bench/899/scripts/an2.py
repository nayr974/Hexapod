import json,collections,statistics as st, bisect
from datetime import datetime
d=json.load(open('q899_out.json'))
P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
gw=d['gw']
for g in gw:
    g['end']=P(g['ts']); g['start']=g['end']-(g['tot'] or 0)/1000
    g['name']=('inner_turn(reachy-iv)' if g['cons']=='turn' and g['sess']=='reachy-iv' else (g['cons'] or 'none'))
runs=d['reqs']
byrun=collections.defaultdict(list)
for g in gw:
    if g['run'] in runs: byrun[g['run']].append(g)
def q(xs,p):
    xs=sorted(xs); 
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
T=[]
gws=sorted(gw,key=lambda g:g['start'])
for run,r in runs.items():
    L=sorted(byrun[run],key=lambda g:g['start']); g=L[0]
    m=d['marks'] if 'marks' in d else None
    t={'run':run,'ttft':g['ttft'],'p':g['p'],'c':g['c'],'pr':g['pr'],'err':g['err'],'start':g['start'],'tot':g['tot'],'sys':g['sys']}
    t['unc']=(g['p']-g['c']) if g['p'] is not None and g['c'] is not None else None
    T.append(t)
print('n',len(T),'ttft null',sum(t['ttft'] is None for t in T),'c null',sum(t['c'] is None for t in T), 'err',collections.Counter(t['err'] for t in T))
ok=[t for t in T if t['ttft'] is not None]
print('ttft p50 %.0f p90 %.0f'%(q([t['ttft'] for t in ok],.5),q([t['ttft'] for t in ok],.9)))
ok2=[t for t in ok if t['unc'] is not None]
print('n with unc',len(ok2),'unc p50',q([t['unc'] for t in ok2],.5),'p90',q([t['unc'] for t in ok2],.9),'prompt p50',q([t['p'] for t in ok2],.5))
json.dump(T,open('turns.json','w'))
