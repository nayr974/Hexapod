import re,random
from load import *
TS=sorted([t for t in TURNS if t['session_id']=='reachy'], key=lambda t:t['id'])
TEP=[ep(t['ts']) for t in TS]
import bisect
UNASKED={'social','presence','iv_proposal_deliver'}
def strip(text):
    s=re.sub(r'\[[^\]]*\]','',str(text or '')); s=s.replace('SAY:','')
    w=s.split()
    if len(w)>30: w=w[:30]; w[-1]+='...'
    return ' '.join(w)
def trunc(s,n=160):
    s=str(s or ''); return s if len(s)<=n else s[:n-1]+'…'
def exchange(at, pre687):
    k=bisect.bisect_right(TEP,at)
    rows=TS[max(0,k-32):k]
    by_run={r['run_id']:r['source'] for r in rows if r['role']=='user' and r['run_id']}
    his=[];mine=[]
    for r in rows:
        a=ep(r['ts'])
        if at-a>1800: continue
        if r['role']=='user' and r['source'] in ('voice','web') and (pre687 or r['superseded_by'] is None):
            m=int(max(0,at-a)//60); ago='just now' if m<=0 else f'{m} min ago'
            tag=f" <<SUPERSEDED by t{r['superseded_by']}>>" if r['superseded_by'] is not None else ''
            his.append((r['id'],f"[t{r['id']}] {ago}: {trunc(r['text'])}{tag}"))
        elif r['role']=='assistant':
            t=strip(r['text']); src=by_run.get(r['run_id']) if r['run_id'] else None
            if not t: continue
            if src in UNASKED: mine.append((r['id'],'I said, unasked: '+t))
            elif src is None or src in ('voice','web'): mine.append((r['id'],'I said: '+t))
    kept=his[-8:]+mine[-8:]
    return [l for _,l in sorted(kept)]
def who_of(b):
    i=str(b.get('identity') or '').strip()
    if i and i.lower()!='none': return i
    k=str(b.get('key') or '')
    if k.startswith('id:') and k[3:]: return k[3:]
    return 'someone unfamiliar'
def event_text(ci):
    if ci['table']=='turns':
        t=TBYID.get(ci['id'])
        if not t: return f"(turn {ci['id']} missing)"
        sup=f" <<SUPERSEDED by t{t['superseded_by']}>>" if t['superseded_by'] is not None else ''
        if ci['kind']=='his_turn': return trunc(f'[t{t["id"]}] he said to you: "{t["text"]}"')+sup
        return trunc(f'overheard: "{t["text"]}"')+sup
    r=cited.get(ci['id'])
    if not r: return f"(ledger {ci['id']} missing)"
    b=r['j']; ev=b.get('event'); k=ci['kind']
    if ev=='sev_event':
        a=b.get('actor') or {}
        return f"[sev] {b.get('text')}  (doing: {b.get('doing')}; actor {a.get('name')} conf {a.get('confidence')}; salience {b.get('salience')}; novelty {b.get('novelty')} vs prior '{b.get('novelty_prior')}'; confirmed {b.get('confirmed')}; trigger {b.get('trigger')})"
    if ev in ('person.enter','person.reappear','person.leave'):
        return f"{who_of(b)} " + {'person.enter':'came in','person.reappear':'came back','person.leave':'left'}[ev]
    if ev=='social.opening':
        if b.get('kind')=='attentive_episode': return f"{b.get('who') or 'someone'} is looking at you"
        if b.get('kind')=='activity_change': return "what he is doing changed"
    if ev=='mind.inner_life': return "the inner life finished a thought" + (f": {b.get('gist')}" if b.get('gist') else '')
    if ev=='mind.inner_life.armed': return "the conversation ended"
    if ev=='deviation': return f"expected and not happening: {b.get('kind')}"
    if ev=='beat': return f"in its body: {b.get('text') or b.get('kind')}"
    if ev=='scrobble': return f"a track started: {b.get('title')}"
    if ev=='note_curiosity': return "something new to the room: "+str(b.get('key'))
    return f"({k}: {ev})"
LOOKS={}
for r in d1['looks']: LOOKS.setdefault(round(r['j'].get('at') or 0,3),r)
CUR={c['key']:c['j'] for c in d2['curiosities']}
THI={r['id']:i for i,r in enumerate(TH)}
def prior(r,n=5):
    i=THI[r['id']]; out=[]
    j=i-1
    while j>=0 and len(out)<n and r['j']['at']-TH[j]['j']['at']<1800:
        p=TH[j]['j']; out.append(f"  ({p['kind']}{'/filed:'+p['filed'] if p.get('filed') else ''} {p['strength'] if not p.get('filed') else p.get('was')}) {p.get('thought') or '(none)'}  [{TH[j]['ts'][11:19]}]")
        j-=1
    return out[::-1]
def next_his(at, within=180):
    k=bisect.bisect_right(TEP,at)
    for t in TS[k:k+12]:
        if ep(t['ts'])-at>within: break
        if t['role']=='user' and t['source'] in ('voice','web') and t['superseded_by'] is None:
            return f"[t{t['id']}] +{int(ep(t['ts'])-at)}s: {trunc(t['text'])}"
    return None
