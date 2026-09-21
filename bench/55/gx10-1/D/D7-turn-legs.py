#!/usr/bin/env python3
"""Per-turn legs for Ryan's voice turns, joined across the ledger's rows.
eos = mic row speech_end anchor; STT = eos->final; run = the prio-100 run whose
PENDING follows eos within 10 s; req1/req2 = model_gateway 'turn' rows between the
run's PENDING and FINAL (req1 = first, req2 = last completed); attach/first_heard
from the next driven 'attach' row."""
import sqlite3, json, sys, datetime as dt
DB="/home/ryan/.local/share/hexapod/hexapod.db"
lo, hi, label, limit = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
c=sqlite3.connect(DB)
P=lambda s: dt.datetime.fromisoformat(s.replace('Z','+00:00'))
marks=[(P(json.loads(j)['anchor_ts']), json.loads(j)) for (j,) in c.execute(
  "SELECT json FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='turn_marks' AND ts BETWEEN ? AND ? ORDER BY ts",(lo,hi))]
runs={}
for rid,st,ts,ttft,pr in c.execute("SELECT run_id,state,ts,ttft_ms,prompt_tokens FROM runs WHERE admission_priority=100 AND ts BETWEEN ? AND ? ORDER BY ts",(lo,hi)):
  r=runs.setdefault(rid,{}); r.setdefault(st,P(ts)); 
  if ttft: r['ttft']=ttft
  if pr: r['prompt']=pr
gw=[]
for ts,j in c.execute("SELECT ts,json FROM ledger WHERE source='model_gateway' AND ts BETWEEN ? AND ? ORDER BY ts",(lo,hi)):
  d=json.loads(json.loads(j)) if j.startswith('"') else json.loads(j)
  if (d.get('tags') or {}).get('consumer')=='turn': gw.append((P(ts),d))
rows=[]
for i,(a,m) in enumerate(marks):
  if m.get('anchor')!='speech_end': continue
  att=next((mm for aa,mm in marks[i+1:] if mm.get('anchor')=='attach'),None)
  run=next((r for r in runs.values() if 'PENDING' in r and 0<=(r['PENDING']-a).total_seconds()<=10),None)
  if not att or not run or 'FINAL' not in run: continue
  at=P(att['anchor_ts']); fh=(att.get('marks_ms') or {}).get('first_heard')
  if fh is None: continue
  req=[d for t,d in gw if run['PENDING']<=t<=run['FINAL']+dt.timedelta(seconds=2)]
  r1=req[0] if req else {}; r2=next((d for d in reversed(req) if not d.get('error')),{})
  unc=(r2.get('prompt_tokens')-r2['cached_tokens']) if r2.get('cached_tokens') is not None else None
  e2a=(at-a).total_seconds()*1000
  rows.append(dict(eos=a.strftime('%m-%d %H:%M:%S'),stt=(m.get('chain') or {}).get('eos_to_final_ms'),
    r1=r1.get('ttft_ms'),r2=r2.get('ttft_ms') if len(req)>1 else None,unc=unc,prompt=run.get('prompt'),
    e2a=e2a,a2h=fh,e2h=e2a+fh))
rows=rows[-limit:]
f=lambda v,w=8: (f"{v:{w}.0f}" if isinstance(v,(int,float)) else f"{'-':>{w}}")
print(f"== {label}: n={len(rows)}")
print(f"{'eos':15s}{'STT':>8s}{'req1':>8s}{'req2':>8s}{'unc2':>8s}{'prompt':>8s}{'eos>att':>9s}{'att>heard':>10s}{'eos>heard':>10s}")
for r in rows: print(f"{r['eos']:15s}{f(r['stt'])}{f(r['r1'])}{f(r['r2'])}{f(r['unc'])}{f(r['prompt'])}{f(r['e2a'],9)}{f(r['a2h'],10)}{f(r['e2h'],10)}")
import statistics as s
for k,n in [('stt','STT'),('r1','req1'),('e2a','eos>attach'),('a2h','attach>heard'),('e2h','eos>heard')]:
  v=[r[k] for r in rows if isinstance(r[k],(int,float))]
  if v: print(f"  median {n:13s} {s.median(v):8.1f}  (n={len(v)})")
