import json, re, collections as C
from datetime import datetime as D
P=lambda s: D.fromisoformat(s.replace('Z','+00:00')).timestamp()
d=json.load(open('dump.json')); d2=json.load(open('dump2.json')); rows=json.load(open('pop.json'))
turns={t['id']:t for t in d['turns']}
drop={x['run_id']:x for x in d2 if x['event']=='turn_dropped' and x['run_id']}
nulls=[x for x in d2 if x['event']=='turn_null_run']
asst=[(P(t['ts']),t['text'] or '') for t in d['turns'] if t['role']=='assistant' and t['session_id']=='reachy']
mk={m['id']:m for m in d['marks']}
W=lambda s:set(re.findall(r"[a-z']+",(s or '').lower()))
MEDIA=(P('2026-12-06T16:37:27Z')-60, P('2026-12-06T17:12:50Z')+420)  # first scrobble -60 s .. last scrobble +7 min
for r in rows:
    m=mk.get(r.get('mark_id')) or {}
    r['text']=m.get('second_text') or m.get('first_text') or ''
    if r.get('source')=='overheard':
        t=turns[r['turn_id']]; tt=P(t['ts'])
        n=[x for x in nulls if x['session_id']=='reachy' and 0<=tt-P(x['_ts'])<0.5]
        if n:
            n=max(n,key=lambda x:x['_ts']); r['n_present']=n['n_present']; r['gate']=n['gate']
    t0=P(r['mts']) if r.get('mts') else None
    w=W(r['text']); r['echo']=False
    if t0 and len(w)>=3:
        for ta,tx in asst:
            if 0< t0-ta <60 and len(w & W(tx))/len(w)>=0.8: r['echo']=True;break
    r['media']=bool(t0 and MEDIA[0]<=t0<=MEDIA[1])
    if r.get('source')=='voice' and r.get('bound_by')=='face' and r.get('name')=='Ryan' and r.get('n_present')==1: r['cls']='HIS'
    elif r.get('cls')=='nojoin': pass
    else: r['cls']='other'
json.dump(rows,open('pop2.json','w'))
o=[r for r in rows if r['cls']!='HIS']
print('HIS',sum(r['cls']=='HIS' for r in rows),'HIS echo',sum(r['echo'] for r in rows if r['cls']=='HIS'))
def kind(r):
    if r.get('stt')=='second_pass_no_speech' or (r.get('mark_id') and not r['text'].strip()): return 'no_speech'
    if r['media']: return 'media_window'
    if r['echo']: return 'robot_echo'
    if r.get('source')=='overheard' and r.get('n_present')==0: return 'overheard_n0'
    if r['cls']=='nojoin': return 'nojoin'
    return 'his_unbound_or_other:'+str(r.get('source'))+'/'+str(r.get('bound_by'))+'/n'+str(r.get('n_present'))
print(C.Counter(kind(r) for r in o).most_common())
print('media window clips all', [ (r['mts'][11:19], r.get('source'), r.get('name'), r.get('bound_by'), r.get('n_present'), r['dur']) for r in rows if r['media']])
