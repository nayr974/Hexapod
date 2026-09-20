import sqlite3, json, datetime as dt
DB="/home/ryan/.local/share/hexapod/hexapod.db"
con=sqlite3.connect("file:%s?mode=ro"%DB,uri=True)
def ts(s): return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
LOAD=[("2026-09-20T19:25:00Z","2026-09-20T20:13:00Z","B-build(+5715 tests)"),
      ("2026-09-20T20:45:45Z","2026-09-20T20:50:00Z","C-sweep4"),
      ("2026-09-20T20:51:04Z","2026-09-20T23:59:59Z","C-sweep5")]
def lab(t):
    for a,b,n in LOAD:
        if a<=t<b: return n
    return "none-recorded"
def turns(a,b):
    q="""select json from ledger where source='gateway'
         and json_extract(json,'$.event')='turn_marks'
         and json_extract(json,'$.session_id')='reachy'
         and json_extract(json,'$.anchor_ts')>=? and json_extract(json,'$.anchor_ts')<?
         order by json_extract(json,'$.anchor_ts')"""
    return [json.loads(j) for (j,) in con.execute(q,(a,b))]
for name,a,b,mark in (("TONIGHT 2026-09-20 19:21:28Z-20:56Z","2026-09-20T19:21:28Z","2026-09-20T20:56:00Z",True),
                      ("YESTERDAY 2026-09-19 19:21:28Z-20:56Z","2026-09-19T19:21:28Z","2026-09-19T20:56:00Z",False)):
    rs=turns(a,b)
    stt=[r for r in rs if r.get("anchor")=="speech_end" and "final" in r["marks_ms"]]
    drv=[r for r in rs if r.get("anchor")=="attach"]
    print("### %s   (n=%d turns with an eos anchor)"%(name,len(stt)))
    print("%-13s %3s %8s %9s %9s %9s %10s  %s"%("eos","wds","eos>fin","fin>tok","tok>claus","claus>aud","eos>heard","our load"))
    for s in stt:
        t_eos=ts(s["anchor_ts"]); t_final=t_eos+dt.timedelta(milliseconds=s["marks_ms"]["final"])
        cand=[d for d in drv if 0<=(ts(d["anchor_ts"])-t_final).total_seconds()<=30]
        d=cand[0] if cand else None
        f=lambda x: "%.0f"%x if x is not None else "-"
        if d:
            ta=ts(d["anchor_ts"]); ch=d["chain"]; dm=d["marks_ms"]
            ftt=(ta-t_final).total_seconds()*1000
            heard=(ta+dt.timedelta(milliseconds=dm["first_heard"])-t_eos).total_seconds()*1000 if dm.get("first_heard") is not None else None
            row=(f(ftt),f(ch.get("attach_to_first_clause_ms")),f(ch.get("first_clause_to_first_audio_ms")),f(heard))
        else:
            row=("-","-","-","-")
        print("%-13s %3s %8s %9s %9s %9s %10s  %s"%(s["anchor_ts"][11:23],s.get("transcript_words"),
            f(s["marks_ms"]["final"]),row[0],row[1],row[2],row[3], lab(s["anchor_ts"]) if mark else "(not marked)"))
    print()
