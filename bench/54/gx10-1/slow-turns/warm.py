import sqlite3, json, datetime as dt
DB="/home/ryan/.local/share/hexapod/hexapod.db"
con=sqlite3.connect("file:%s?mode=ro"%DB,uri=True)
q="""select json_extract(json_extract(json,'$'),'$.ts'),
            json_extract(json_extract(json,'$'),'$.ttft_ms'),
            json_extract(json_extract(json,'$'),'$.prompt_tokens'),
            json_extract(json_extract(json,'$'),'$.cached_tokens'),
            json_extract(json_extract(json,'$'),'$.completion_tokens')
     from ledger where source='model_gateway' and ts>=? and ts<?
     and json_extract(json_extract(json,'$'),'$.method')='stream_turn'
     order by ts"""
def pct(v,p):
    v=sorted(v); k=(len(v)-1)*p; f=int(k); c=min(f+1,len(v)-1)
    return v[f]+(v[c]-v[f])*(k-f)
LOAD=[("2026-09-20T19:25:00Z","2026-09-20T20:13:00Z","B-build"),
      ("2026-09-20T20:45:45Z","2026-09-20T20:50:00Z","C-sweep4"),
      ("2026-09-20T20:51:04Z","2026-09-20T23:59:00Z","C-sweep5")]
def lab(t):
    for a,b,n in LOAD:
        if a<=t<b: return n
    return "-"
for lbl,a,b in (("TONIGHT  ","2026-09-20T19:21:28Z","2026-09-20T20:56:00Z"),
                ("YESTERDAY","2026-09-19T19:21:28Z","2026-09-19T20:56:00Z")):
    rows=[r for r in con.execute(q,(a,b)) if r[4] is not None and r[4]<=8 and r[1] is not None and r[3]]
    print("== %s warm-loop stream_turn (completion<=8, cached>0): n=%d"%(lbl,len(rows)))
    for r in rows:
        print("   %s ttft=%7.0f prompt=%6d cached=%6d uncached=%5d  load=%s"%(r[0][11:19],r[1],r[2],r[3],r[2]-r[3],lab(r[0][:19]+"Z")))
    v=[r[1] for r in rows]
    if v: print("   p50=%.0f p95=%.0f max=%.0f  uncached p50=%.0f"%(pct(v,.5),pct(v,.95),max(v),pct([r[2]-r[3] for r in rows],.5)))
    print()
