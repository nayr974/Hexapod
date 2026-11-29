import json,gzip,collections,sys,re
from mind.common import slug
from mind.candidates import ref_for
from mind import cooling
D=json.loads(gzip.decompress(open(sys.argv[1],'rb').read()))
SUBJ=48
def ident(o,t,s): return f"{o}:{t if t else '-'}:{slug(s)[:SUBJ]}"
names={}  # ref -> dict(ident, subject, origin, store_key, via)
def put(o,t,s,via,**kw):
    i=ident(o,t,s); r=ref_for(i)
    if r not in names: names[r]=dict(ident=i,subject=slug(s)[:SUBJ],raw_subject=s,origin=o,target=t,via=via,**kw)
    return r
# current state
for it in D['state']['mind.agenda']['json']['items']:
    r=ref_for(it['id']); names.setdefault(r,dict(ident=it['id'],subject=it['subject'],raw_subject=it['subject'],origin=it['origin'],target=it.get('target'),via='state',store_key=it.get('store_key',''),row=it))
targets=['id:Ryan',None]
for k,v in D['curiosity'].items():
    p=v['json'].get('person'); 
    for o in ('topic','curiosity'):
        for t in set(targets+([p] if isinstance(p,str) else [])):
            put(o,t,k,'curiosity-key',store_key=k)
g=D['state']['mind.goals']['json']
for goal in list(g.get('goals',[]))+list(g.get('archived',[])):
    t=goal.get('title',''); gid=goal.get('id','')
    put('goal',None,gid,'goal-id',store_key=gid,title=t)
    put('goal',None,f"finished {t}",'goal-finished',title=t)
    for n in range(1,30): put('goal',None,f"found {n} {t}",'goal-found',title=t)
put('night',None,'overnight note','const')
for rr in D['state']['mind.rituals']['json'].get('rituals',[]):
    for t in targets+['id:ryan']: put('ritual',t,rr.get('id',''),'ritual-id')
for e in D['ledger']:
    j=e['j']
    if e['source']=='social' and j.get('event')=='social.submit' and j.get('agenda_id'):
        r=ref_for(j['agenda_id']); names.setdefault(r,dict(ident=j['agenda_id'],subject=j['agenda_id'].split(':',2)[-1] if not j['agenda_id'].startswith(('curiosity:id:','topic:id:')) else j['agenda_id'].split(':',3)[-1],origin=j['agenda_id'].split(':')[0],via='submit'))
    if e['source'] in ('appraiser','route') and j.get('agenda_ref'):
        names.setdefault(j['agenda_ref'],dict(ident='',subject=str(j.get('thought') or j.get('text') or '')[:200],raw_subject=str(j.get('thought') or j.get('text') or ''),origin='connect' if e['source']=='appraiser' else 'notice',via=j.get('event'),row_id=e['id']))
for c in D['initiate_chosen']:
    ch=c['chosen']
    if ch.get('subject') and ch.get('origin'):
        for t in targets+[c.get('who')]:
            put(ch['origin'],t,ch['subject'],'initiate',store_key=ch.get('store_key',''))
# expectation: ripened kinds unknown; try common subjects from initiate
created=[e for e in D['ledger'] if e['j'].get('event')=='agenda.created']
refs=collections.defaultdict(list)
for e in created: refs[e['j']['agenda_ref']].append(e)
un=collections.Counter(); res=collections.Counter()
for r,es in refs.items():
    o=es[0]['j'].get('origin')
    if r in names: res[o]+=1
    else:
        un[o]+=1
        if es[0]['j'].get('topic'): pass
print("resolved",res); print("unresolved",un)
unl=[(r,es[0]['j']) for r,es in refs.items() if r not in names]
for r,j in unl[:40]: print(r,j)
json.dump(names,open('names.json','w'))
