import sqlite3
DB="/home/ryan/.local/share/hexapod/hexapod.db"
con=sqlite3.connect("file:%s?mode=ro"%DB,uri=True)
q="""select json_extract(json_extract(json,'$'),'$.ttft_ms'),
            json_extract(json_extract(json,'$'),'$.prompt_tokens'),
            json_extract(json_extract(json,'$'),'$.cached_tokens')
     from ledger where source='model_gateway' and ts>=? and ts<?
     and json_extract(json_extract(json,'$'),'$.method')='stream_turn'
     and json_extract(json_extract(json,'$'),'$.ttft_ms') is not null
     and json_extract(json_extract(json,'$'),'$.cached_tokens') is not null"""
def pct(v,p):
    v=sorted(v); k=(len(v)-1)*p; f=int(k); c=min(f+1,len(v)-1); return v[f]+(v[c]-v[f])*(k-f)
B=[(0,100,"<=100"),(101,700,"101-700"),(701,900,"701-900"),(901,99999,">900")]
print("TTFT by uncached-token bucket, stream_turn, 19:21:28Z-20:56Z")
print("%-10s %-22s %-22s"%("uncached","TONIGHT n/p50/p95/max","YESTERDAY n/p50/p95/max"))
for lo,hi,lbl in B:
    out=[]
    for a,b in (("2026-09-20T19:21:28Z","2026-09-20T20:56:00Z"),("2026-09-19T19:21:28Z","2026-09-19T20:56:00Z")):
        v=[r[0] for r in con.execute(q,(a,b)) if lo<=(r[1]-r[2])<=hi]
        out.append("%d / %s / %s / %s"%(len(v),
            "%.0f"%pct(v,.5) if v else "-", "%.0f"%pct(v,.95) if v else "-", "%.0f"%max(v) if v else "-"))
    print("%-10s %-22s %-22s"%(lbl,out[0],out[1]))
