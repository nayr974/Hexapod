"""The ambient warm loop as a controlled A/B across the engine swap.

Same brain process (pid 215897, started 21:20:34.168Z), same consumer,
same prompt shape, one call per ~2 min, completion<=8 tokens.  It straddles
the swap, so it separates ENGINE from BRAIN in a way Ryan's own turns cannot
(his old-engine turns were served by the earlier brain, commit 16c84fd).
model_gateway surface, double-decoded.
"""
import sqlite3, json, datetime as dt
con=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
Q="""select ts,
      json_extract(json_extract(json,'$'),'$.ttft_ms'),
      json_extract(json_extract(json,'$'),'$.total_ms'),
      json_extract(json_extract(json,'$'),'$.prompt_tokens'),
      json_extract(json_extract(json,'$'),'$.cached_tokens'),
      json_extract(json_extract(json,'$'),'$.completion_tokens'),
      json_extract(json_extract(json,'$'),'$.error'),
      json_extract(json_extract(json,'$'),'$.tags')
     from ledger where source='model_gateway'
      and json_extract(json_extract(json,'$'),'$.method')='stream_turn'
      and ts>=? and ts<? order by ts"""
def pct(v,p):
    v=sorted(v)
    if not v: return None
    if len(v)==1: return v[0]
    k=(len(v)-1)*p; f=int(k); c=min(f+1,len(v)-1)
    return v[f]+(v[c]-v[f])*(k-f)
def warm(a,b):
    out=[]
    for r in con.execute(Q,(a,b)):
        t=json.loads(r[7]) if r[7] else {}
        if t.get("consumer")!="warm": continue
        out.append(dict(ts=r[0],ttft=r[1],tot=r[2],pt=r[3],ct=r[4],cpl=r[5],err=r[6]))
    return out
for lbl,a,b in (("OLD engine, brain 215897  21:20:34 .. 22:15:07Z","2026-09-20T21:20:34Z","2026-09-20T22:15:07.196Z"),
                ("NEW engine, brain 215897  23:38:47 .. now      ","2026-09-20T23:38:47.149Z","2026-09-21T00:00:00Z")):
    rs=warm(a,b)
    ok=[r for r in rs if r["err"] is None and r["ttft"] is not None]
    print("== %s"%lbl)
    print("   calls=%d  ok(with ttft)=%d  errors=%d"%(len(rs),len(ok),sum(1 for r in rs if r["err"])))
    for r in rs:
        dec = (r["cpl"]/((r["tot"]-r["ttft"])/1000.0)) if (r["ttft"] and r["tot"] and r["cpl"] and r["tot"]>r["ttft"]) else None
        print("   %s ttft=%9s total=%9s prompt=%6s cached=%6s uncached=%7s dec=%6s %s"%(
            r["ts"][11:19],
            "%.0f"%r["ttft"] if r["ttft"] is not None else "-",
            "%.0f"%r["tot"] if r["tot"] is not None else "-",
            r["pt"] if r["pt"] is not None else "-",
            r["ct"] if r["ct"] is not None else "null",
            (r["pt"]-r["ct"]) if (r["pt"] is not None and r["ct"] is not None) else "-",
            "%.1f"%dec if dec else "-", r["err"] or ""))
    v=[r["ttft"] for r in ok]
    if v: print("   TTFT n=%d p50=%.0f p95=%.0f max=%.0f"%(len(v),pct(v,.5),pct(v,.95),max(v)))
    d=[r["cpl"]/((r["tot"]-r["ttft"])/1000.0) for r in ok if r["cpl"] and r["tot"]>r["ttft"]]
    if d: print("   decode tok/s n=%d p50=%.1f p95=%.1f"%(len(d),pct(d,.5),pct(d,.95)))
    print()
