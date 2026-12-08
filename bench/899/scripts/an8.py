import json,collections
T={t['run']:t for t in json.load(open('tt.json'))}; A=json.load(open('attr2.json')); S=json.load(open('spec.json'))['spec']
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
FLOOR=276.0; A0=345.4; B=0.5014
GROUP={'history_rows':'history rows past cached head','late':'late memory','page':'page section','ask_working':"888's block (ask_working)",
 'room':'room block','his_words':'his words','head_block_remainder':'head: partial last block','head_miss(>=1 block)':'head: miss >=1 block'}
def grp(k): return GROUP.get(k,'other tail slots (self, recall, thread, now, own_line, directive, ...)' if k!='template/separators' else 'other tail slots (self, recall, thread, now, own_line, directive, ...)')
rows=[]
for a in A:
    t=T[a['run']]
    if t['derived'] is None: continue
    s=S.get(a['run']); out=(s or {}).get('outcome','none') if isinstance(s,dict) else 'none'
    D=t['derived']; lead=t['gw_after_tr_ms']; hub=D-t['ttft']-lead; res=a['res']
    names={o['name'] for o in t['ov']}
    comp=collections.Counter()
    comp['engine floor (idle warm, cached head)']=FLOOR; comp['turn fixed above floor']=A0-FLOOR
    for k,v in a['attr'].items(): comp['prefill: '+grp(k)]+=B*v
    if t['ov']:
        key='wait: speculative (own aborted spec)' if 'speculative' in names else ('wait: inner turn (reachy-iv)' if 'inner_turn(reachy-iv)' in names else 'wait: warm')
        comp[key]+=res
    else: comp['engine jitter (idle residual)']+=res
    comp['lead before commit (adopted spec, negative)']+=lead; comp['hub: gateway first token -> first_delta']+=hub
    assert abs(sum(comp.values())-D)<1e-6
    rows.append(dict(run=a['run'],D=D,comp=comp,out=out,hist=a['attr'].get('history_rows',0),res=res,names=names,spec=s,self=a['attr'].get('self',0),late=a['attr'].get('late',0)))
Ds=[r['D'] for r in rows]; p50,p90=q(Ds,.5),q(Ds,.9)
print('n',len(rows),'D p50 %.0f p90 %.0f'%(p50,p90))
keys=sorted({k for r in rows for k in r['comp']})
out={}
for name,lo,hi in (('p50 band (p45-p55)',.45,.55),('p90 band (p85-p95)',.85,.95),('all',0,1)):
    L=[r for r in rows if q(Ds,lo)<=r['D']<=q(Ds,hi)]
    m={k:sum(r['comp'].get(k,0) for r in L)/len(L) for k in keys}
    out[name]={'n':len(L),'mean_D':sum(r['D'] for r in L)/len(L),'parts':m}
    print('==',name,'n',len(L),'mean D %.0f'%out[name]['mean_D'])
    for k in sorted(m,key=lambda k:-abs(m[k])): print('   %-58s %7.1f'%(k,m[k]))
    print('   share of turns: spec aborted %.0f%%, adopted %.0f%%, none %.0f%%; any Tier A overlap %.0f%%'%tuple(100*x for x in (sum(r['out']=='aborted' for r in L)/len(L),sum(r['out']=='adopted' for r in L)/len(L),sum(r['out']=='none' for r in L)/len(L),sum(bool(r['names']) for r in L)/len(L))))
json.dump(out,open('bands.json','w'),indent=1)
# counterfactuals
ad=[S[r]['lead_ms'] for r in S if isinstance(S[r],dict) and S[r].get('outcome')=='adopted']; LEAD=q(ad,.5)
def cf(f):
    X=[f(r) for r in rows]; return q(X,.5),q(X,.9)
def c1(r):
    if r['out']=='aborted' and (r['spec'].get('differs') in ('late_tail','base_not_taken')):
        return r['D']-max(0,r['res'] if 'speculative' in r['names'] else 0)-LEAD
    return r['D']
def c2(r): return r['D']-B*max(0,r['hist']-5)
def c3(r): return r['D']-(max(0,r['res']) if r['names'] and 'speculative' not in r['names'] else 0)
def c4(r): return r['D']-B*r['self']
def c5(r): return r['D']-B*r['late']
print('adopted lead p50',LEAD)
for n,f in (('C1 adopt spec across room/late-tail diff',c1),('C2 history rows cached (warm after reply lands)',c2),('C3 no wait behind inner turn/warm',c3),('C4 self block out of tail',c4),('C5 late memory out of tail',c5),('C1+C2',lambda r:c1(r)-(r['D']-c2(r)))):
    a,b=cf(f); print('%-50s p50 %.0f (%+.0f)  p90 %.0f (%+.0f)'%(n,a,a-p50,b,b-p90))
el=[r for r in rows if r['out']=='aborted' and r['spec'].get('differs') in ('late_tail','base_not_taken')]
print('C1 eligible n',len(el),'of',len(rows))
