"""Brief 737: links each robot-initiated line (turns.source=social) to its agenda item (social.submit), faculty and his next voice/web turn within 120 s. DUMP=<dir> python3 chains.py writes chains.json via the caller."""
from load import *
import bisect,datetime
def t2s(ts): return datetime.datetime.fromisoformat(ts.replace('Z','+00:00')).timestamp()
sa=[r for r in ev('social.act','brain.social.bid') if r['j']['kind'] in ('composed','remark')]
ar=ev('agenda.raised')
gt=ev('goals.told')
rq=sorted([t for t in T if t['session_id']=='reachy'], key=lambda t:t['id'])
his=[t for t in rq if t['source'] in ('voice','web')]
hts=[t2s(t['ts']) for t in his]
byrun=collections.defaultdict(list)
for t in rq: byrun[t['run_id']].append(t)
otu={r['j']['line_turn']:r for r in ev('social.own_line.taken_up')}
nh={}
for r in ev('curiosity.not_his'): nh.setdefault(r['j']['key'],r)
sub={r['j']['run_id']:r['j'] for r in ev('social.submit')}
chains=[]
for u in [t for t in rq if t['source']=='social']:
    us=t2s(u['ts'])
    a=[t for t in byrun[u['run_id']] if t['role']=='assistant']
    a=a[0] if a else None
    act=sorted([r for r in sa if -60<=us-t2s(r["ts"])<=15],key=lambda r:abs(us-t2s(r["ts"])))[:1]
    rai=sorted([r for r in ar if -60<=us-t2s(r["ts"])<=15],key=lambda r:abs(us-t2s(r["ts"])))[:1]
    g=[r for r in gt if a and r['j'].get('turn')==a['id']]
    sj=sub.get(u['run_id'],{})
    agid=sj.get('agenda_id')
    cause=(act[-1]['j']['cause'] or {}).get('source') if act else None
    origin=rai[-1]['j']['origin'] if rai else ('curiosity' if cause else None)
    reply=None
    if a and a['speech_outcome']=='spoken':
        i=bisect.bisect_right(hts,t2s(a['ts']))
        if i<len(his) and hts[i]-t2s(a['ts'])<=120: reply=his[i]
    chains.append(dict(agenda_id=agid,social_turn=u['id'],ts=u['ts'],reply_turn=a and a['id'],outcome=a and a['speech_outcome'],said=a and a['text'],
        cause=cause,agenda_origin=origin,goal=g[0]['j']['goal'] if g else None,
        his_turn=reply and reply['id'],his_words=reply and reply['text'],
        taken_up=(a and a['id'] in otu), not_his=bool(cause and cause in nh)))
import re as _re
def slug(s): return _re.sub(r'[^a-z0-9]+',' ',(s or '').lower()).strip()
CKEYS={slug(k):k for k in ST if k.startswith('curiosity.')}
def key_for(agid):
    if not agid: return None
    parts=agid.split(':')
    body=slug(parts[-1])
    if not body.startswith('curiosity'): return None
    hits=[v for s,v in CKEYS.items() if s.startswith(body) or body.startswith(s)]
    return hits[0] if len(hits)>=1 else None
subw={}
for r in ev('subconscious.thought'):
    w=(r['j'].get('effect') or {}).get('wonder')
    if w and w.get('key'): subw[w['key']]=r['id']
ivtool={r['j']['key'] for r in ev('note_curiosity','brain.tools.memory') if r['j'].get('session_id')=='reachy-iv'}
mlmint={r['j']['key'] for r in ev('note_curiosity','brain.mind_loop')}
def faculty_of_key(k):
    if not k or k not in ST: return 'unknown'
    o=ST[k]['j'].get('origin')
    if o in ('loom','reverie','preoccupation'): return o
    if k in subw: return 'subconscious'
    if k in mlmint or k in ivtool or o=='live': return 'mull'
    if o=='view': return 'scene'
    return 'other:'+str(o)
def faculty_of_agenda(agid):
    if not agid: return 'unknown'
    kind=agid.split(':')[0]
    if kind=='connect': return 'subconscious'
    if kind=='goal': return 'research'
    if kind in ('topic','curiosity'):
        k=key_for(agid)
        return faculty_of_key(k) if k else ('mull' if kind=='topic' else 'unknown')
    return kind
for c in chains:
    c['key']=key_for(c['agenda_id']); c['faculty']=faculty_of_agenda(c['agenda_id'])
