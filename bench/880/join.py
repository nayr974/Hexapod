import json, os, sys, collections as C, wave
from datetime import datetime as D
d=json.load(open('dump.json'))
P=lambda s: D.fromisoformat(s.replace('Z','+00:00')).timestamp()
CL='/home/ryan/bench-archive/880/clips'
files=sorted(os.listdir(CL))
mk={os.path.basename(m['clip_path']):m for m in d['marks'] if m['clip_path']}
users=[t for t in d['turns'] if t['role']=='user' and t['session_id']=='reachy']
for t in users: t['_t']=P(t['ts'])
adm={a['turn_id']:a for a in d['admitted']}
bind={b['key']:b for b in d['bindings']}
norm=lambda s:(s or '').strip().lower()
rows=[];loss=C.Counter()
for f in files:
    with wave.open(os.path.join(CL,f)) as w: dur=w.getnframes()/w.getframerate()
    r=dict(file=f, dur=round(dur,3))
    m=mk.get(f)
    if not m: loss['no_marks_row']+=1; r['cls']='nojoin'; rows.append(r); continue
    r.update(mark_id=m['id'], mts=m['ts'], stt=m['stt_source'], reason=m['reason'], sp=(m['speaker'] or {}).get('majority') if isinstance(m['speaker'],dict) else None)
    mt=P(m['ts']); texts={norm(m['second_text']),norm(m['first_text'])}-{''}
    cand=[t for t in users if -3<mt-t['_t']<3]
    hit=[t for t in cand if norm(t['text']) in texts] or [t for t in cand if any(x and x in norm(t['text']) for x in texts)]
    if m['run_id']: hit=[t for t in users if t['run_id']==m['run_id']] or hit
    if not hit:
        loss['no_turn_row:'+str(m['stt_source'])]+=1; r['cls']='nojoin'; rows.append(r); continue
    t=min(hit,key=lambda t:abs(mt-t['_t']))
    a=adm.get(t['id']) or {}
    b=bind.get(f"{t['speaker_epoch']}:{t['turn_seq']}:{t['speaker']}") if t['speaker'] else None
    r.update(turn_id=t['id'], tts=t['ts'], source=t['source'], speaker=t['speaker'], n_present=a.get('n_present'), name=(b or {}).get('name'), face_id=(b or {}).get('face_id'), bound_by=(b or {}).get('bound_by'), multi=len(hit))
    rows.append(r)
json.dump(rows, open('pop.json','w'))
print(dict(loss))
print(C.Counter((r.get('source'),r.get('name'),r.get('bound_by'),r.get('n_present')) for r in rows).most_common())
