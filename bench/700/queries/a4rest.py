import sys; sys.path.insert(0,sys.argv[1])
from recon import *
from words import used, cw
o=open(D+'out/4b-wonder-mull-gate-noticed.txt','w')
def P(*a): print(*a,file=o)
C=collections.Counter
# ---- wonder
W=[r for r in TH if r['j']['kind']=='wonder']
P("## wonder -> curiosities: %d wonders"%len(W), dict(C(r['j']['effect']['wonder']['action'] for r in W)))
fate=C(); ex=[]
for r in W:
    k=r['j']['effect']['wonder'].get('key')
    c=CUR.get(k)
    if not k: fate['no key (dropped)']+=1; continue
    if not c: fate['row gone/merged']+=1; continue
    st=c.get('status') or 'open'; why=c.get('archived_why') or c.get('resolved_why') or ''
    f=st+(': '+why if why else '')
    fate[re.sub(r'\d+(\.\d+)? ?h','N h',f)]+=1
    ex.append((r['ts'][:19],r['j']['thought'],st,why,c.get('times'),bool(c.get('resolved_at')),c.get('findings') and len(c.get('findings'))))
P("fate of the curiosity row now", dict(fate.most_common()))
P("all subconscious-origin curiosity rows in state:", sum(1 for c in CUR.values() if c.get('origin')=='subconscious'), dict(C((c.get('status') or 'open') for c in CUR.values() if c.get('origin')=='subconscious')))
for e in ex[:12]: P("  ",e)
# ---- mull
Mu=[r for r in TH if r['j']['kind']=='mull']
IL=[x for x in d2['inner_life'] if x['ts']>=W0 and x['j'].get('trigger')=='subconscious']
P("\n## mull -> inner-life passes: %d mull thoughts; %d inner_life passes with trigger subconscious"%(len(Mu),len(IL)))
P("mull passes states", dict(C(x['j'].get('state') for x in IL)), "spoke_instead", sum(1 for x in IL if x['j'].get('spoke_instead')), "research", sum(1 for x in IL if x['j'].get('research')))
eff=C()
for x in IL: eff.update({k:v for k,v in (x['j'].get('effects') or {}).items() if isinstance(v,int)})
P("their effects (summed counts)", dict(eff.most_common()))
mt=[r['j']['at'] for r in Mu]
lag=[]; unmatched=0
for x in IL:
    a=x['j']['at']; prev=[m for m in mt if m<=a]
    if prev: lag.append(a-max(prev))
P("time from the newest mull thought to the pass end: p50 %.0f s, max %.0f s"%(sorted(lag)[len(lag)//2],max(lag)))
P("mull thoughts with no pass within 30 min after:", sum(1 for m in mt if not any(0<=x['j']['at']-m<=1800+600 for x in IL)))
ILM=[x for x in d2['inner_life_mull'] if x['ts']>=W0]
P("social mull rows naming armed:subconscious in wants:", sum(1 for x in ILM if 'armed:subconscious' in (x['j'].get('wants') or [])), "of", len(ILM), "; ran", sum(1 for x in ILM if 'armed:subconscious' in (x['j'].get('wants') or []) and x['j'].get('ran')))
P("examples (thought -> pass gist):")
for x in IL[:34]:
    a=x['j']['at']; prev=[r for r in Mu if r['j']['at']<=a]
    m=prev[-1]['j']['thought'] if prev else '?'
    P("  %s | %s -> %s | effects %s | spoke %s"%(x['ts'][:16],m,trunc(x['j'].get('gist') or '(no gist)',150),x['j'].get('effects'),x['j'].get('spoke_instead')))
# ---- gate
P("\n## notice/connect -> attention and gate openings")
NC=[r for r in TH if r['j']['kind'] in ('notice','connect')]
P("notice %d, connect %d; attention ok %d"%(sum(1 for r in NC if r['j']['kind']=='notice'),sum(1 for r in NC if r['j']['kind']=='connect'),sum(1 for r in NC if (r['j']['effect'].get('attention') or {}).get('ok'))))
P("attention refusals", dict(C((r['j']['effect'].get('attention') or {}).get('why') for r in NC if not (r['j']['effect'].get('attention') or {}).get('ok'))))
P("connect touched", dict(C((r['j']['effect'].get('attention') or {}).get('touched') for r in NC if r['j']['kind']=='connect')))
OPN=[r for r in TH if (r['j']['effect'].get('attention') or {}).get('opening')]
INI={x['j']['occasion']:x for x in d1['initiate']}
P("openings written: %d (notice %d at strength 7; connect %d)"%(len(OPN),sum(1 for r in OPN if r['j']['kind']=='notice'),sum(1 for r in OPN if r['j']['kind']=='connect')))
out=C(); acts=[]
UNA={'social','presence','iv_proposal_deliver'}
for r in OPN:
    oid=r['j']['effect']['attention']['opening']; x=INI.get('op%d'%oid)
    if not x: out['no occasion row']+=1; continue
    j=x['j']; ch=j.get('chosen')
    if ch and ch.get('why')=='act':
        out['act: rung %s %s'%(ch.get('rung'),ch.get('source'))]+=1; acts.append((r,x))
    else:
        top=max((j.get('refused') or {'none':0}).items(),key=lambda kv:kv[1])[0]
        out['no act (top refusal: %s)'%top]+=1
P("the gate at each opening", dict(out.most_common()))
P("acts and what followed (robot line within 120 s of the occasion; his next words within 120 s of that):")
for r,x in acts:
    at=ep(x['ts']); k=bisect.bisect_right(TEP,at); line=None; nxt=None
    for t in TS[k:k+15]:
        if ep(t['ts'])-at>120: break
        if t['role']=='assistant' and line is None: line=(t, ep(t['ts']))
        elif t['role']=='user' and line and t['source'] in ('voice','web'): nxt=t; break
    P("  %s %s %d | %s || robot: %s || he: %s"%(r['ts'][:19],r['j']['kind'],r['j']['strength'],r['j']['thought'],trunc(strip(line[0]['text']),120) if line else '-',trunc(nxt['text'],100) if nxt else '-'))
# ---- noticed line
P("\n## the 'Just noticed:' line in his replies (turn_request.noticed, session reachy)")
tr=[r for r in d3 if r[1]>=W0 and r[3]=='reachy']
runs={}
for r in sorted(tr,key=lambda r:r[0]):
    runs.setdefault(r[2],[]).append(r)
car={run:[json.loads(x[5]) for x in rr if x[5]] for run,rr in runs.items()}
withl=[run for run,v in car.items() if v]
P("reply runs %d; runs whose request carried a line %d (%.0f%%)"%(len(runs),len(withl),100*len(withl)/len(runs)))
TH_ID={r['id']:r for r in TH}
RUNS_A=collections.defaultdict(list)
for t in TURNS: 
    if t['run_id']: RUNS_A[t['run_id']].append(t)
kinds=C(); rule=C(); usedk=C(); rows=[]; nxtc=C()
for run in withl:
    nl=car[run][-1]; th=TH_ID.get(nl.get('ledger_id'))
    k=th['j']['kind'] if th else '?'; kinds[k]+=1
    ts=RUNS_A.get(run,[]); rep=' '.join(strip(t['text']) for t in ts if t['role']=='assistant')
    q=[t for t in ts if t['role']=='user']
    u,n=used(nl['text'],rep)
    usedk[(k,u)]+=1
    last=max([ep(t['ts']) for t in ts] or [0])
    kk=bisect.bisect_right(TEP,last); nx=None
    for t in TS[kk:kk+10]:
        if ep(t['ts'])-last>180: break
        if t['role']=='user' and t['source'] in ('voice','web') and t['superseded_by'] is None: nx=t; break
    rows.append(dict(run=run,line=nl['text'],strength=nl.get('strength'),kind=k,used=u,shared=n,his=(q[0]['text'] if q else ''),src=(q[0]['source'] if q else ''),reply=rep,next=(nx['text'] if nx else None),ledger_id=nl.get('ledger_id')))
P("line's kind", dict(kinds))
P("line's strength", dict(sorted(C(r['strength'] for r in rows).items())))
nu=sum(1 for r in rows if r['used'])
P("reply USED the line (>=2 shared content stems, or 1 of a 1-2 stem line): %d of %d (%.0f%%)"%(nu,len(rows),100*nu/len(rows)))
P("used by kind", {k:"%d/%d"%(usedk[(k,True)],usedk[(k,True)]+usedk[(k,False)]) for k in kinds})
P("his next words within 180 s: after a used line %d/%d; after an unused line %d/%d"%(sum(1 for r in rows if r['used'] and r['next']),nu,sum(1 for r in rows if not r['used'] and r['next']),len(rows)-nu))
Q=re.compile(r"\b(what|huh|why would|what do you mean|no[,.]? i|not|wasn't|didn't|i'm not|that's not|wrong)\b",re.I)
P("his next words that push back or question ('what', 'huh', 'not', 'wrong'...): after used %d, after unused %d"%(sum(1 for r in rows if r['used'] and r['next'] and Q.search(r['next'])),sum(1 for r in rows if not r['used'] and r['next'] and Q.search(r['next']))))
json.dump(rows,open(D+'noticed_rows.json','w'))
o.close()
