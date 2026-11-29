import sys,re,math
sys.path.insert(0,'/home/ryan/build/wt-700/mind/src')
from load import *
from intent import intent
import mind.mood as M
M.derive=lambda state,now,**k: state
T627='2026-11-25T12:25:23'
DIR=M.EPISODE_DIRECTION
pushes=[]  # (at, source, cause, dv, da, ref)
for r in TH:
    j=r['j']
    if (j.get('effect') or {}).get('feel') and j.get('feeling') in DIR:
        I=0.2+0.04*j['strength']; k=0.15*I; d=DIR[j['feeling']]
        pushes.append((j['at'],'subconscious','subconscious:'+j['feeling'],k*d[0],k*d[1],r['id']))
for x in d2['mood_exchange']:
    j=x['j']
    if j.get('pushed'):
        s=int(j['strength']); u=M.DISLIKE if j['landed']=='disliked' else M.LIKE
        pushes.append((j['ts'],'exchange',j['cause'],u[0]*s,u[1]*s,x['id']))
FEEL=re.compile(r'^FEEL\s+(\w+)\s+([0-9.]+)',re.M)
RUNS=collections.defaultdict(list)
for t in TURNS:
    if t['run_id'] and t['role']=='assistant': RUNS[t['run_id']].append(t)
nil=0
for x in d2['inner_life']:
    j=x['j']
    if not (j.get('effects') or {}).get('FEEL'): continue
    for t in RUNS.get(j.get('run_id'),[]):
        for tag,v in FEEL.findall(t['text'] or ''):
            if tag in DIR:
                v=max(0.0,min(1.0,float(v))); k=0.15*v; d=DIR[tag]
                pushes.append((j['at'],'inner_life','inner_life:'+tag,k*d[0],k*d[1],x['id'])); nil+=1
last={}
for x in sorted(d2['person'],key=lambda x:x['ts']):
    j=x['j']
    if j['event'] not in ('person.enter','person.reappear'): continue
    ident=str(j.get('identity') or '').strip(); key=str(j.get('key') or '')
    who=ident if ident and ident.lower()!='none' else (key[3:] if key.startswith('id:') else '')
    at=ep(x['ts'])
    if who and at-last.get(who,-1e9)<1800: last[who]=at; continue
    last[who or 'anon']=at
    tag,s=(('affectionate',0.4) if who in ('Ryan','Allison') else ('happy',0.3)) if who else ('surprised',0.4)
    k=0.15*s; d=DIR[tag]
    pushes.append((at,'arrival',f"{(who or 'someone').lower()}:arrival",k*d[0],k*d[1],x['id']))
pushes=[p for p in pushes if p[0]>=ep(T627+'Z') and p[0]<ep(W1+'Z')]
pushes.sort()
state={'slow_valence':M.BASE_V,'slow_arousal':0.5,'fast_valence':0.0,'fast_arousal':0.0,'traces':{},'fast_at':pushes[0][0]}
import bisect
MH=[(ep(x['ts']),x['j']) for x in d2['mood_history'] if 'v_slow' in x['j']]
MHT=[m[0] for m in MH]
applied=[]
for at,src,cause,dv,da,ref in pushes:
    k=bisect.bisect_right(MHT,at)-1
    if k>=0: state['slow_valence']=MH[k][1]['v_slow']; state['slow_arousal']=MH[k][1]['a_slow']
    M.decay_fast(state,at)
    v0,a0=state['fast_valence'],state['fast_arousal']
    got=M.push(state,dv,da,cause=cause,now=at)
    applied.append(dict(at=at,src=src,cause=cause,dv0=dv,da0=da,dvm=got['dv'],dv=state['fast_valence']-v0,da=state['fast_arousal']-a0,ref=ref))
