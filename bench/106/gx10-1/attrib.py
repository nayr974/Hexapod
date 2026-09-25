import sqlite3, json, collections
from datetime import datetime, timezone
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
rows=collections.defaultdict(dict)
for line in open("metrics_series.txt"):
    p=line.split()
    if len(p)==3: rows[p[0]][p[1]]=float(p[2])
ts=sorted(rows); a,b=rows[ts[0]],rows[ts[-1]]
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ","%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s,f).replace(tzinfo=timezone.utc).timestamp()
        except ValueError: pass
dt=T(ts[-1])-T(ts[0])
d={k:b[k]-a[k] for k in set(a)&set(b)}
W0,W1=ts[0][:19],ts[-1][:19]
print(f"metrics window {W0}Z .. {W1}Z  ({dt:.0f}s)")
# SEV describes in the window from the tick rows that BRACKET it
tk=list(db.execute("""select ts,json_extract(json,'$.stage_counters.sev.described'),
  json_extract(json,'$.stage_counters.sev.events')
  from ledger where writer='perception.tick' and json_extract(json,'$.event')='tick_summary'
  and ts>=? and ts<? order by ts""",(W0,W1+"Z")))
print("bracketing tick rows:",tk[0],tk[-1])
sev=tk[-1][1]-tk[0][1]; sev_ev=tk[-1][2]-tk[0][2]
tick_span=T(tk[-1][0])-T(tk[0][0])
print(f"SEV describes between the two tick rows: {sev} over {tick_span:.0f}s = {sev/tick_span*60:.2f}/min (events {sev_ev})")
# gateway calls in the window: DOUBLE ENCODED -> json.loads twice
gw=[]
for t,j in db.execute("select ts,json from ledger where source='model_gateway' and ts>=? and ts<?",(W0,W1+"Z")):
    o=json.loads(j)
    if isinstance(o,str): o=json.loads(o)
    gw.append((t,o.get("tags",{}).get("consumer"),o.get("tier"),
               o.get("prompt_tokens"),o.get("completion_tokens"),o.get("cached_tokens"),o.get("latency_ms") or o.get("total_ms")))
print(f"gateway rows in window: {len(gw)}")
for g in gw: print("   ",g[0],g[1],"tier",g[2],"ptok",g[3],"ctok",g[4],"cached",g[5],"ms",g[6])
gwA=[g for g in gw if g[2]=='a']
req=d.get("vllm:success_stop",0)+d.get("vllm:success_length",0)
print(f"\nengine completions {req:.0f} = SEV {sev} + gateway tier-a {len(gwA)} + residual {req-sev-len(gwA):.0f}")
ptot=d.get("vllm:prompt_tokens_total",0); gtot=d.get("vllm:generation_tokens_total",0)
gw_p=sum(g[3] or 0 for g in gwA); gw_c=sum(g[4] or 0 for g in gwA)
print(f"prompt tokens: engine {ptot:.0f}  gateway tier-a {gw_p}  -> SEV share {ptot-gw_p:.0f} = {(ptot-gw_p)/max(1,sev):.0f}/describe")
print(f"generation tokens: engine {gtot:.0f}  gateway tier-a {gw_c}  -> SEV share {gtot-gw_c:.0f} = {(gtot-gw_c)/max(1,sev):.1f}/describe")
inf=d.get("vllm:request_inference_time_seconds_sum",0)
pre=d.get("vllm:request_prefill_time_seconds_sum",0)
dec=d.get("vllm:request_decode_time_seconds_sum",0)
print(f"\nengine inference seconds in window: prefill {pre:.1f} + decode {dec:.1f} = {inf:.1f}s of {dt:.0f}s = {inf/dt*100:.1f}% busy")
print(f"if every completion cost the mean: per request prefill {pre/req:.3f}s decode {dec/req:.3f}s inference {inf/req:.3f}s")
