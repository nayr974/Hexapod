import sqlite3, json, datetime as dt
DB="/home/ryan/.local/share/hexapod/hexapod.db"
con=sqlite3.connect("file:%s?mode=ro"%DB, uri=True)
def ts(s): return dt.datetime.fromisoformat(s.replace("Z","+00:00"))

def mg(a,b):
    q="""select json_extract(json_extract(json,'$'),'$.ts'),
                json_extract(json_extract(json,'$'),'$.method'),
                json_extract(json_extract(json,'$'),'$.ttft_ms'),
                json_extract(json_extract(json,'$'),'$.prompt_tokens'),
                json_extract(json_extract(json,'$'),'$.cached_tokens'),
                json_extract(json_extract(json,'$'),'$.completion_tokens')
         from ledger where source='model_gateway' and ts>=? and ts<? order by ts"""
    return [(ts(r[0]),)+tuple(r[1:]) for r in con.execute(q,(a,b))]

def turns(a,b):
    q="""select json from ledger where source='gateway'
         and json_extract(json,'$.event')='turn_marks'
         and json_extract(json,'$.session_id')='reachy'
         and json_extract(json,'$.anchor_ts')>=? and json_extract(json,'$.anchor_ts')<?
         order by json_extract(json,'$.anchor_ts')"""
    return [json.loads(j) for (j,) in con.execute(q,(a,b))]

def report(name,a,b):
    rs=turns(a,b); calls=mg(a,b)
    stt=[r for r in rs if r.get("anchor")=="speech_end" and "final" in r["marks_ms"]]
    drv=[r for r in rs if r.get("anchor")=="attach"]
    print("### %s"%name)
    print("%-24s %3s %8s %8s | %-9s %8s %7s %7s %7s"%("eos_ts","wds","eos>fin","fin>tok","method","ttft_ms","prompt","cached","uncach"))
    for s in stt:
        t_eos=ts(s["anchor_ts"]); t_final=t_eos+dt.timedelta(milliseconds=s["marks_ms"]["final"])
        cand=[d for d in drv if 0<=(ts(d["anchor_ts"])-t_final).total_seconds()<=30]
        d=cand[0] if cand else None
        ftt = (ts(d["anchor_ts"])-t_final).total_seconds()*1000 if d else None
        lim = ts(d["anchor_ts"])+dt.timedelta(seconds=1) if d else t_final+dt.timedelta(seconds=20)
        win=[c for c in calls if t_final-dt.timedelta(seconds=1)<=c[0]<=lim and c[1]!='embed']
        head="%-24s %3s %8s %8s"%(s["anchor_ts"][11:23], s.get("transcript_words"),
            "%.0f"%s["marks_ms"]["final"], "%.0f"%ftt if ftt is not None else "-")
        if not win: print(head+" | (no model_gateway call in window)")
        for i,c in enumerate(win):
            unc = (c[3]-c[4]) if (c[3] is not None and c[4] is not None) else None
            print(("%s"%head if i==0 else " "*46)+" | %-9s %8s %7s %7s %7s"%(
                c[1], "%.0f"%c[2] if c[2] is not None else "ERR",
                c[3] if c[3] is not None else "-", c[4] if c[4] is not None else "-",
                unc if unc is not None else "-"))
    print()

report("TONIGHT since brain restart 19:21:28Z","2026-09-20T19:21:28Z","2026-09-20T20:56:00Z")
report("YESTERDAY same wall hours","2026-09-19T19:21:28Z","2026-09-19T20:56:00Z")

# warm-loop prefix state either side
print("### warm loop (stream_turn, completion<=8) prompt/cached")
for lbl,a,b in (("tonight","2026-09-20T19:21:28Z","2026-09-20T20:56:00Z"),
                ("yesterday","2026-09-19T19:21:28Z","2026-09-19T20:56:00Z")):
    seen={}
    for c in mg(a,b):
        if c[1]=='stream_turn' and c[5] is not None and c[5]<=8:
            seen[(c[3],c[4])]=seen.get((c[3],c[4]),0)+1
    print(lbl, sorted(seen.items(), key=lambda kv:-kv[1])[:6])
