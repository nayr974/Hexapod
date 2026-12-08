import json,collections,bisect
from datetime import datetime
d=json.load(open('q899_out.json')); M=json.load(open('marks.json'))
P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
gw=d['gw']
for g in gw:
    g['end']=P(g['ts']); g['start']=g['end']-(g['tot'] or 0)/1000
    g['name']=('inner_turn(reachy-iv)' if g['cons']=='turn' and g['sess']=='reachy-iv' else (g['cons'] or 'uncons:'+str(g['m'])))
gw.sort(key=lambda g:g['start'])
starts=[g['start'] for g in gw]
runs=d['reqs']; by=collections.defaultdict(list)
for g in gw:
    if g['run'] in runs: by[g['run']].append(g)
print('sess of warm',collections.Counter(g['sess'] for g in gw if g['cons']=='warm').most_common(4))
TT=[]
for run,r in runs.items():
    L=by[run]; G=L[0]
    if G['err']=='TierUnavailable': continue
    m=M[run]; tr=P(r['ts'])
    t=dict(run=run,ts=r['ts'],ttft=G['ttft'],p=G['p'],c=G['c'],err=G['err'],start=G['start'],sys=G['sys'],pr=G['pr'],
           tools_sha=r['tools_sha'],tool_count=r['tool_count'],rsys=r['system_sha'])
    t['unc']=G['p']-G['c'] if G['p'] is not None and G['c'] is not None else None
    fd=m['m'].get('first_delta')
    t['derived']=(P(m['anchor_ts'])+fd/1000-tr)*1000 if fd is not None else None
    t['gw_after_tr_ms']=(G['start']-tr)*1000
    t['tail_tok']=sum(x or 0 for x in r.get('hist_tok',[]))+r.get('last_total',0)+r.get('gen',0)
    t['hist_tok']=r.get('hist_tok',[]); t['parts']=r.get('parts',{}); t['last_total']=r.get('last_total',0)
    # contention: other tier a rows in flight at G.start or starting before first token
    w_end=G['start']+(G['ttft'] or 0)/1000
    i=bisect.bisect_right(starts,w_end)
    ov=[]
    for o in gw[max(0,i-3000):i]:
        if o['run']==run: continue
        if o['end']>G['start'] and o['start']<w_end:
            ov.append({'name':o['name'],'pr':o['pr'],'at_start':o['start']<=G['start'],'ab':o['ab_by'],'err':o['err'],
                       'unc':(o['p']-o['c']) if o['p'] is not None and o['c'] is not None else (o['p'] if o['c'] is None else None),
                       'overlap_ms':(min(o['end'],w_end)-max(o['start'],G['start']))*1000,'m':o['m']})
    t['ov']=ov
    TT.append(t)
json.dump(TT,open('tt.json','w'))
ok=[t for t in TT if t['ttft'] is not None]
print('Tier A turns',len(TT),'with ttft',len(ok))
print('gateway ttft p50 %.0f p90 %.0f'%(q([t['ttft'] for t in ok],.5),q([t['ttft'] for t in ok],.9)))
print('derived tr->fd p50 %.0f p90 %.0f n %d'%(q([t['derived'] for t in ok],.5),q([t['derived'] for t in ok],.9),sum(t['derived'] is not None for t in ok)))
print('gw start after tr row p50 %.0f p90 %.0f'%(q([t['gw_after_tr_ms'] for t in ok],.5),q([t['gw_after_tr_ms'] for t in ok],.9)))
idle=[t for t in ok if not t['ov']]
print('idle (no other Tier A in flight) n',len(idle),'busy',len(ok)-len(idle))
print('idle ttft p50 %.0f p90 %.0f; busy p50 %.0f p90 %.0f'%(q([t['ttft'] for t in idle],.5),q([t['ttft'] for t in idle],.9),q([t['ttft'] for t in ok if t['ov']],.5),q([t['ttft'] for t in ok if t['ov']],.9)))
