import sqlite3, json, statistics as st, sys
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True, timeout=60)
try: c.execute("pragma query_only=1")
except Exception as e: print("pragma", e)
days = sys.argv[1] if len(sys.argv)>1 else "2"
now=c.execute("select strftime('%Y-%m-%dT%H:%M:%SZ','now')").fetchone()[0]
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now',?)", (f"-{days} days",)).fetchone()[0]
print("now", now, "since", since)
by={}; busy=0.0; n=0
for (j,) in c.execute("select json from ledger where source='model_gateway' and ts > ?", (since,)):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    if d.get("tier")!="b": continue
    n+=1
    if d.get("total_ms"): busy+=d["total_ms"]/1000
    k=(d.get("method"), (d.get("tags") or {}).get("consumer"))
    by.setdefault(k,[]).append(d)
def q(xs,p): xs=sorted(xs); return xs[min(len(xs)-1,int(p*len(xs)))]
print("tier b calls", n, "summed call-seconds", round(busy,1), "over", days, "days")
for k,v in sorted(by.items(), key=lambda kv:-len(kv[1]))[:14]:
    t=[x["total_ms"] for x in v if x.get("total_ms") and not x.get("error")]
    p=[x.get("prompt_tokens") or 0 for x in v]
    err=sum(1 for x in v if x.get("error"))
    if t: print(k, f"n={len(v)} err={err} total_ms median={st.median(t):.0f} p90={q(t,.9):.0f} prompt median={st.median(p):.0f}")
ex=c.execute("select count(distinct run_id) from runs where session_id='reachy' and state='FINAL' and ts > ?", (since,)).fetchone()[0]
print("reachy FINAL runs (all sources, bench excluded by session)", ex)
