import sqlite3, json, statistics as st
from datetime import datetime
db=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
P=lambda s: datetime.fromisoformat(s.replace("Z","+00:00"))
mic=[];drv=[]
for ts,j in db.execute("select ts,json from ledger where writer='brain.gateway_voice' and ts>='2026-09-18T21:43:00' and ts<='2026-09-18T21:57:00'"):
    d=json.loads(j)
    if d.get("event")!="turn_marks": continue
    (mic if d.get("anchor")=="speech_end" else drv).append((P(ts),d))
mg={}
for ts,j in db.execute("select ts,json from ledger where source='model_gateway' and ts>='2026-09-18T21:40:00' and ts<='2026-09-18T21:58:00'"):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    t=d.get("tags") or {}
    if t.get("consumer")=="turn" and t.get("session")=="reachy":
        mg.setdefault(t.get("run_id"),[]).append((P(ts),d))
gates=[(P(ts),json.loads(j)) for ts,j in db.execute("select ts,json from ledger where writer='brain.turn.gates' and ts>='2026-09-18T21:43:00' and ts<='2026-09-18T21:57:00'")]
print("gate ms values:", sorted(g[1].get("ms") for g in gates))
rows=[]
for mts,m in mic:
    eos=P(m["anchor_ts"]); mm=m["marks_ms"]
    fin=eos.timestamp()*1000+mm["final"]
    cand=[(dts,d) for dts,d in drv if P(d["anchor_ts"]).timestamp()*1000>fin]
    if not cand: continue
    dts,d=min(cand,key=lambda x:P(x[1]["anchor_ts"]))
    att=P(d["anchor_ts"]).timestamp()*1000
    dm=d["marks_ms"]; rid=d.get("run_id")
    calls=sorted(mg.get(rid,[]),key=lambda x:x[0])
    first=calls[0] if calls else None
    ttft=first[1].get("ttft_ms") if first else None
    tot=first[1].get("total_ms") if first else None
    start=first[0].timestamp()*1000-tot if first else None
    rows.append(dict(eos=eos.isoformat(),run=rid,
      eos_final=mm["final"], final_att=att-fin,
      final_start=(start-fin) if start else None,
      ttft=ttft, start_tok=(start+ttft-att) if start and ttft else None,
      fd_fc=dm.get("first_clause",0)-dm.get("first_delta",0),
      fc_fa=dm.get("first_audio",0)-dm.get("first_clause",0),
      fa_fh=(dm.get("first_heard")-dm.get("first_audio")) if dm.get("first_heard") is not None else None,
      total=(att+dm.get("first_heard",0))-eos.timestamp()*1000 if dm.get("first_heard") is not None else None,
      ncalls=len(calls), prompt=first[1].get("prompt_tokens") if first else None,
      cached=first[1].get("cached_tokens") if first else None))
def med(k):
    v=[r[k] for r in rows if r[k] is not None]
    return (round(st.median(v),1), len(v)) if v else (None,0)
for r in rows:
    print(r["eos"][11:23], r["run"], "eos>fin %6.0f final>att %7.1f final>start %7.1f ttft %7.1f start+ttft-att %7.1f fd>fc %6.1f fc>fa %6.1f fa>fh %6.1f tot %7.1f n=%d p=%s c=%s"%(
      r["eos_final"], r["final_att"], r["final_start"] or -1, r["ttft"] or -1, r["start_tok"] if r["start_tok"] is not None else -999,
      r["fd_fc"], r["fc_fa"], r["fa_fh"] if r["fa_fh"] is not None else -1, r["total"] if r["total"] else -1, r["ncalls"], r["prompt"], r["cached"]))
print()
for k in ["eos_final","final_att","final_start","ttft","start_tok","fd_fc","fc_fa","fa_fh","total"]:
    print("%-12s median %s (n=%d)"%(k,*med(k)))
