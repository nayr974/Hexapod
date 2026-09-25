import sqlite3, os, json
from datetime import datetime, timezone
from collections import defaultdict, Counter
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()

# all person rows in id order
PR=[(r[0],ep(r[1]),r[2],r[3],r[4]) for r in c.execute("""
SELECT id, ts, json_extract(json,'$.event'), json_extract(json,'$.key'), json_extract(json,'$.was_key')
FROM ledger WHERE source='perception'
 AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')
ORDER BY id""")]
BYKEY=defaultdict(list)
for r in PR: BYKEY[r[3]].append(r)

def trace_open(key, t_mint):
    """Walk back from the wake's key to the person.enter/reappear that opened the visit."""
    hops=0
    seen=set()
    while hops<10:
        hops+=1
        rows=[r for r in BYKEY.get(key,[]) if r[1]<=t_mint+0.001]
        if not rows: return None,None,hops
        # last enter/reappear under this key, and any identity_resolved that created this key
        opener=None; idres=None
        for r in rows:
            if r[2] in ('person.enter','person.reappear'): opener=r
            if r[2]=='person.identity_resolved' and r[3]==key: idres=r
        if idres and (opener is None or idres[1]>opener[1]):
            wk=idres[4]
            if wk and wk not in seen:
                seen.add(key); key=wk; continue
            return idres,'id_only',hops
        if opener: return opener,opener[2],hops
        return None,None,hops
    return None,None,hops

W=c.execute("""SELECT id, ts, json_extract(json,'$.key') FROM ledger
 WHERE source='perception' AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id""").fetchall()
res=[]
for wid,wts,key in W:
    t=ep(wts); o,kind,hops=trace_open(key,t)
    res.append((wid,wts[:10],t,(o[1] if o else None),kind,hops,o[0] if o else None))
print("opener kind:",Counter(r[4] for r in res))
print("hops:",Counter(r[5] for r in res))
legs=sorted((r[2]-r[3]) for r in res if r[3] is not None)
import statistics as st
def q(v,p): 
    if not v: return None
    i=min(len(v)-1,int(round((len(v)-1)*p))); return v[i]
print("enter->mint (s): n=%d mean=%.2f p50=%.2f p90=%.2f max=%.2f min=%.2f"%(len(legs),st.mean(legs),q(legs,.5),q(legs,.9),legs[-1],legs[0]))
print("distribution:", [round(x,1) for x in legs])
json.dump([{"wake_id":r[0],"day":r[1],"t_mint":r[2],"t_open":r[3],"opener":r[4],"hops":r[5],"open_id":r[6]} for r in res],
          open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/openers.json","w"))
