import sqlite3, os, json, math
from datetime import datetime, timezone
from collections import defaultdict, Counter
DB=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
def ep(s):
    if s is None: return None
    return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()

W=c.execute("""SELECT id, ts, json_extract(json,'$.at_ts'), json_extract(json,'$.at'),
  json_extract(json,'$.key'), json_extract(json,'$.away_s')
 FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id""").fetchall()
print("# arrival wakes (all-time, no window):", len(W))
print("# all-time control, all ledger rows:", c.execute("SELECT COUNT(*) FROM ledger").fetchone()[0])

D={}
for r in c.execute("""SELECT json_extract(json,'$.wake_id'), id, ts, json_extract(json,'$.at'),
   json_extract(json,'$.spoke'), json_extract(json,'$.why'), json_extract(json,'$.run_id')
  FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake_delivered'"""):
    if r[0] is not None: D[r[0]]=r

# turn_marks by run
M={}
for r in c.execute("""SELECT json_extract(json,'$.run_id'), ts, json_extract(json,'$.anchor'),
   json_extract(json,'$.anchor_ts'),
   json_extract(json,'$.chain.attach_to_first_audio_ms'),
   json_extract(json,'$.chain.attach_to_first_clause_ms'),
   json_extract(json,'$.chain.eos_to_first_heard_ms'),
   json_extract(json,'$.chain.first_audio_to_first_heard_ms'),
   json_extract(json,'$.chain.audio_ms'), json_extract(json,'$.reason')
  FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_marks'"""):
    if r[0]: M.setdefault(r[0],[]).append(r)

# person rows, per key, ordered
P=defaultdict(list)
for r in c.execute("""SELECT ts, json_extract(json,'$.event'), json_extract(json,'$.key'),
   json_extract(json,'$.identity') IS NOT NULL, id
  FROM ledger WHERE source='perception'
   AND json_extract(json,'$.event') IN ('person.enter','person.reappear','person.leave','person.identity_resolved')
  ORDER BY id"""):
    P[r[2]].append(r)

rows=[]
for wid, wts, at_ts, at_f, key, away in W:
    d=D.get(wid)
    t_mint=ep(wts); t_mint_tick=ep(at_ts)
    # the visit-opening person row: latest enter/reappear for this key at or before the mint
    opener=None; idres=None
    for ts,ev,k,named,pid in P.get(key,[]):
        if ep(ts) > t_mint+0.001: break
        if ev in ('person.enter','person.reappear'): opener=(ts,ev)
        if ev=='person.identity_resolved': idres=(ts,ev)
        if ev=='person.leave': pass
    # identity_resolved only counts if it is at/after the opener
    if opener and idres and ep(idres[0])<ep(opener[0]): idres=None
    rec=dict(wake_id=wid, day=wts[:10], key=key, t_mint=t_mint, t_mint_tick=t_mint_tick,
             away=away, opener_ev=opener[1] if opener else None,
             t_open=ep(opener[0]) if opener else None,
             t_idres=ep(idres[0]) if idres else None,
             spoke=None, why=None, run=None, t_del=None)
    if d:
        rec['t_del']=ep(d[2]); rec['spoke']=d[4]; rec['why']=d[5]; rec['run']=d[6]
    if rec['run'] and rec['run'] in M:
        m=M[rec['run']][0]
        a=ep(m[3])
        rec['t_attach']=a; rec['reason']=m[9]
        rec['t_clause']= a+m[5]/1000 if m[5] is not None else None
        rec['t_audio']= a+m[4]/1000 if m[4] is not None else None
        rec['t_heard']= a+m[6]/1000 if m[6] is not None else None
        rec['fa_to_heard']=m[7]
    rows.append(rec)
json.dump(rows, open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/rows.json","w"))

# instrument check: ledger ts vs tick at_ts on the wake row
dd=[(r['t_mint']-r['t_mint_tick'])*1000 for r in rows]
dd.sort(); print("# wake ledger ts - tick at_ts (ms): n=%d min=%.1f p50=%.1f p90=%.1f max=%.1f"%(len(dd),dd[0],dd[len(dd)//2],dd[int(len(dd)*0.9)],dd[-1]))
print("# opener event:", Counter(r['opener_ev'] for r in rows))
print("# wake minted at opener tick (|t_mint-t_open|<1.5s):", sum(1 for r in rows if r['t_open'] and abs(r['t_mint']-r['t_open'])<1.5))
print("# wake minted at idres tick (|t_mint-t_idres|<1.5s):", sum(1 for r in rows if r['t_idres'] and abs(r['t_mint']-r['t_idres'])<1.5))
print("# no opener found:", sum(1 for r in rows if r['t_open'] is None))
