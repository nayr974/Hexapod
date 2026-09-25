import sqlite3, os, json
from datetime import datetime, timezone
from collections import defaultdict, Counter
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
PR=[(r[0],ep(r[1]),r[2],r[3],r[4]) for r in c.execute("""
SELECT id, ts, json_extract(json,'$.event'), json_extract(json,'$.key'), json_extract(json,'$.pid')
FROM ledger WHERE source='perception'
 AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')
ORDER BY id""")]
BYPID=defaultdict(list)
for r in PR: BYPID[r[4]].append(r)
W=c.execute("""SELECT id, ts, json_extract(json,'$.key') FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id""").fetchall()
out=[]; anchor_kind=Counter(); nopid=0
for wid,wts,key in W:
    T=ep(wts)
    cands=[r for r in PR if r[3]==key and T-2.0<=r[1]<=T+0.001 and r[2]!='person.leave']
    if not cands:
        cands=[r for r in PR if r[3]==key and T-11.0<=r[1]<=T+0.001 and r[2]!='person.leave']
    if not cands:
        nopid+=1; out.append(dict(wake_id=wid,day=wts[:10],t_mint=T,anchor=None,t_open=None,opener=None)); continue
    anc=cands[-1]; anchor_kind[anc[2]]+=1
    pid=anc[4]
    # walk back over same-pid rows to the visit opener
    seq=[r for r in BYPID.get(pid,[]) if r[1]<=anc[1]+0.001]
    opener=None
    for r in reversed(seq):
        if r[2]=='person.leave': break
        if r[2] in ('person.enter','person.reappear'): opener=r
    out.append(dict(wake_id=wid,day=wts[:10],t_mint=T,anchor=anc[2],t_anchor=anc[1],
                    t_open=(opener[1] if opener else None), opener=(opener[2] if opener else None),
                    open_id=(opener[0] if opener else None), anchor_id=anc[0]))
print("anchor row kind at mint tick:",dict(anchor_kind),"no anchor:",nopid)
print("opener:",Counter(r['opener'] for r in out))
legs=sorted(r['t_mint']-r['t_open'] for r in out if r.get('t_open') is not None)
print("enter->mint n=%d"%len(legs), [round(x,2) for x in legs])
json.dump(out,open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/openers.json","w"))
