import json,gzip,collections,sys,datetime,hashlib
SC=sys.argv[1]
A=json.loads(gzip.decompress(open(SC+'/pull.json.gz','rb').read()))
R={x['ref']:x for x in json.load(open(SC+'/items.json'))}
def ep(ts): return datetime.datetime.fromisoformat(ts.replace('Z','+00:00')).timestamp()
def ref(i): return hashlib.sha256(i.encode()).hexdigest()[:16]
L=A['ledger']
raised=sorted([e for e in L if e['j'].get('event')=='agenda.raised'],key=lambda e:e['id'])
subs=[e for e in L if e['j'].get('event')=='social.submit']
cool=[e for e in L if e['writer']=='mind.cooling']
tk=[e for e in L if e['j'].get('event')=='agenda.taken_up']
own=[e for e in L if e['j'].get('event')=='social.own_line.taken_up']
turns=sorted(A['turns'],key=lambda t:t['id'])
byrun=collections.defaultdict(list)
for t in turns:
    if t['run_id']: byrun[t['run_id']].append(t)
his=[t for t in turns if t['role']=='user' and t['source'] in ('voice','web')]
out=[]
for e in raised:
    j=e['j']; r=j['agenda_ref']; at=j.get('at') or ep(j['ts'])
    it=R.get(r,{})
    s=[x for x in subs if x['j'].get('agenda_id') and ref(x['j']['agenda_id'])==r and abs(ep(x['ts'])-at)<120]
    run=s[0]['j'].get('run_id') if s else None
    said=[t for t in byrun.get(run,[]) if t['role']=='assistant'] if run else []
    words=' '.join((t['text'] or '') for t in said).strip()
    said_ts=ep(said[-1]['ts']) if said else at
    rep=[t for t in his if said_ts-1<=ep(t['ts'])<=said_ts+180]
    later=[t for t in his if said_ts<ep(t['ts'])<=said_ts+600]
    c=[x for x in cool if x['j'].get('origin')==j.get('origin') and at<=x['j'].get('at',0)<=at+1200]
    outcome=c[0]['j']['event'].replace('agenda.','') if c else 'no settle row'
    fam=it.get('record') or ''
    took=[x for x in tk if x['j'].get('family')==fam and at<=x['j'].get('at',0)<=at+1200] if fam else []
    ol=[x for x in own if x['j'].get('agenda')==r]
    out.append(dict(ts=j['ts'],ref=r,origin=j.get('origin'),kind=it.get('kind'),faculty=it.get('faculty'),name=it.get('name'),
        run_id=run,robot_words=words,speech_outcome=[t['speech_outcome'] for t in said],his_reply=[{'turn':t['id'],'ts':t['ts'],'text':t['text']} for t in rep],
        his_turns_10min=len(later),store_outcome=outcome,taken_up=bool(took),own_line_taken_up=[{'turn':x['j'].get('turn'),'assent':x['j'].get('assent'),'said_answered':x['j'].get('said_answered')} for x in ol]))
json.dump(out,open(SC+'/raises.json','w'),indent=1)
print(len(out)); print(collections.Counter(x['store_outcome'] for x in out)); print(sum(1 for x in out if x['taken_up'])); print(sum(1 for x in out if not x['robot_words']))
print(collections.Counter(x['origin'] for x in out))
