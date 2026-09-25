import sqlite3, os, json, statistics as st
from datetime import datetime, timezone
from collections import defaultdict, Counter
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
def iso(t): return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"

PR=[(r[0],ep(r[1]),r[2],r[3],r[4]) for r in c.execute("""
SELECT id, ts, json_extract(json,'$.event'), json_extract(json,'$.key'), json_extract(json,'$.pid')
FROM ledger WHERE source='perception'
 AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')
ORDER BY id""")]
BYPID=defaultdict(list); BYKEY=defaultdict(list)
for r in PR: BYPID[r[4]].append(r); BYKEY[r[3]].append(r)
STARTS=[ep(r[0]) for r in c.execute("SELECT ts FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='tick_started' ORDER BY id")]
def epoch_start(t):
    s=[x for x in STARTS if x<=t]
    return s[-1] if s else 0.0

D={}
for r in c.execute("""SELECT json_extract(json,'$.wake_id'), id, ts, json_extract(json,'$.spoke'),
   json_extract(json,'$.why'), json_extract(json,'$.run_id'), json_extract(json,'$.admission')
  FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake_delivered'"""):
    if r[0] is not None: D[r[0]]=r
M={}
for r in c.execute("""SELECT json_extract(json,'$.run_id'), json_extract(json,'$.anchor'),
   json_extract(json,'$.anchor_ts'), json_extract(json,'$.chain.attach_to_first_clause_ms'),
   json_extract(json,'$.chain.attach_to_first_audio_ms'), json_extract(json,'$.chain.eos_to_first_heard_ms'),
   json_extract(json,'$.chain.first_audio_to_first_heard_ms'), json_extract(json,'$.chain.audio_ms'),
   json_extract(json,'$.session_id')
  FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_marks'"""):
    if r[0]: M.setdefault(r[0], r)

W=c.execute("""SELECT id, ts, json_extract(json,'$.key'), json_extract(json,'$.away_s')
 FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id""").fetchall()
rows=[]
for wid,wts,key,away in W:
    T=ep(wts); es=epoch_start(T)
    cands=[r for r in BYKEY.get(key,[]) if T-11.0<=r[1]<=T+0.001 and r[2]!='person.leave']
    anc=cands[-1] if cands else None
    R=dict(wake_id=wid, day=wts[:10], t_mint=T, away_s=away,
           anchor=anc[2] if anc else None, epoch_start=es)
    opener=None
    if anc:
        seq=[r for r in BYPID.get(anc[4],[]) if r[1]<=anc[1]+0.001]
        for r in reversed(seq):
            if r[2]=='person.leave': break
            if r[2] in ('person.enter','person.reappear'): opener=r
    if opener:
        R['t_open']=opener[1]; R['opener']=opener[2]
        R['same_epoch']= opener[1]>=es
    d=D.get(wid)
    if d:
        R['t_del']=ep(d[2]); R['spoke']=d[3]; R['why']=d[4]; R['run']=d[5]; R['admission']=d[6]
    m=M.get(R.get('run'))
    if m:
        a=ep(m[2]); R['anchor_mark']=m[1]; R['sess']=m[8]; R['t_attach']=a
        if m[3] is not None: R['t_clause']=a+m[3]/1000
        if m[4] is not None: R['t_audio']=a+m[4]/1000
        if m[5] is not None: R['t_heard']=a+m[5]/1000
        R['fa_heard_ms']=m[6]
    rows.append(R)
json.dump(rows,open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/final_rows.json","w"))

def stats(v):
    v=sorted(v)
    if not v: return None
    def q(p): return v[min(len(v)-1,int(round((len(v)-1)*p)))]
    return dict(n=len(v),mean=st.mean(v),p50=q(.5),p90=q(.9),max=v[-1],min=v[0])
def show(name,v,raw=False):
    s=stats(v)
    if not s: print(f"{name}: n=0"); return
    print(f"{name}: n={s['n']} mean={s['mean']:.3f} p50={s['p50']:.3f} p90={s['p90']:.3f} max={s['max']:.3f} min={s['min']:.3f}")
    if raw: print("   raw:", [round(x,3) for x in sorted(v)])

print("== population ==")
print("arrival wakes:",len(rows))
print("with opener:",sum(1 for r in rows if 't_open' in r), "same epoch:",sum(1 for r in rows if r.get('same_epoch')))
print("delivered rows:",sum(1 for r in rows if 't_del' in r))
print("spoke=1:",sum(1 for r in rows if r.get('spoke')==1))
print("sessions:",Counter(r.get('sess') for r in rows if 'sess' in r))
print()
A=[r for r in rows if r.get('same_epoch')]
print("== LEG A: person.enter/reappear -> wake minted (same perception epoch) ==")
show("A",[r['t_mint']-r['t_open'] for r in A],raw=True)
print("opener kind:",Counter(r['opener'] for r in A), "mint anchor:",Counter(r['anchor'] for r in A))
sub=[r for r in A if r['anchor']=='person.enter']
show("  A|born-named (anchor=person.enter)",[r['t_mint']-r['t_open'] for r in sub],raw=True)
sub=[r for r in A if r['anchor']=='person.identity_resolved']
show("  A|named-later (anchor=identity_resolved)",[r['t_mint']-r['t_open'] for r in sub])
X=[r for r in rows if 't_open' in r and not r.get('same_epoch')]
print("EXCLUDED, opener in a previous perception epoch (rehydrated across a restart): n=%d"%len(X))
for r in X: print("   wake %d %s leg=%.1f s"%(r['wake_id'],r['day'],r['t_mint']-r['t_open']))
print("no opener at all: n=%d"%sum(1 for r in rows if 't_open' not in r))
print()
print("== LEG B: mint -> wake_delivered ==")
B=[r for r in rows if 't_del' in r]
show("B all",[r['t_del']-r['t_mint'] for r in B])
show("B spoke=1",[r['t_del']-r['t_mint'] for r in B if r.get('spoke')==1])
show("B spoke=0 (stale)",[r['t_del']-r['t_mint'] for r in B if r.get('spoke')!=1],raw=True)
print()
print("== LEG C: delivered -> first audio out (brain) ==")
C=[r for r in rows if 't_audio' in r and 't_del' in r]
show("C",[r['t_audio']-r['t_del'] for r in C])
show("  C1 delivered->attach",[r['t_attach']-r['t_del'] for r in C])
show("  C2 attach->first_clause",[r['t_clause']-r['t_attach'] for r in C])
show("  C3 first_clause->first_audio",[r['t_audio']-r['t_clause'] for r in C])
print()
print("== LEG D: first_audio -> first_heard (room) ==")
Dd=[r for r in rows if 't_heard' in r]
show("D",[r['fa_heard_ms']/1000 for r in Dd])
print("by day:")
byd=defaultdict(list)
for r in Dd: byd[r['day']].append(r['fa_heard_ms']/1000)
for k in sorted(byd): print("   ",k,[round(x,3) for x in sorted(byd[k])])
print()
print("== END TO END ==")
E=[r for r in rows if r.get('same_epoch') and 't_audio' in r]
show("enter->first_audio",[r['t_audio']-r['t_open'] for r in E])
E2=[r for r in rows if r.get('same_epoch') and 't_heard' in r]
show("enter->first_heard",[r['t_heard']-r['t_open'] for r in E2])
print()
print("== BY DAY ==")
for day in sorted({r['day'] for r in rows}):
    dr=[r for r in rows if r['day']==day]
    a=[r['t_mint']-r['t_open'] for r in dr if r.get('same_epoch')]
    b=[r['t_del']-r['t_mint'] for r in dr if 't_del' in r]
    cc=[r['t_audio']-r['t_del'] for r in dr if 't_audio' in r and 't_del' in r]
    e=[r['t_audio']-r['t_open'] for r in dr if r.get('same_epoch') and 't_audio' in r]
    print(day, "wakes=%d"%len(dr))
    for nm,v in (("A",a),("B",b),("C",cc),("E2E",e)):
        s=stats(v)
        print("    %-4s n=%-2d"%(nm,len(v)), "" if not s else "mean=%.2f p50=%.2f p90=%.2f max=%.2f raw=%s"%(s['mean'],s['p50'],s['p90'],s['max'],[round(x,2) for x in sorted(v)]))
