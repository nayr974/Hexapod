import sys, collections
rows=collections.defaultdict(dict)
for line in open("metrics_series.txt"):
    p=line.split()
    if len(p)!=3: continue
    rows[p[0]][p[1]]=float(p[2])
ts=sorted(rows)
print("samples:",len(ts), ts[0],"->",ts[-1])
a,b=rows[ts[0]],rows[ts[-1]]
from datetime import datetime,timezone
def iso(s): return datetime.strptime(s,"%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
dt=iso(ts[-1])-iso(ts[0])
keys=sorted(set(a)&set(b))
d={k:b[k]-a[k] for k in keys}
req=d.get("vllm:success_stop",0)+d.get("vllm:success_length",0)
print(f"window {dt:.0f}s  requests(stop+length)={req:.0f}  rate={req/dt*60:.2f}/min")
for k in ["vllm:request_prefill_time_seconds","vllm:request_decode_time_seconds",
          "vllm:request_inference_time_seconds","vllm:request_queue_time_seconds",
          "vllm:e2e_request_latency_seconds","vllm:time_to_first_token_seconds",
          "vllm:request_generation_tokens","vllm:request_prompt_tokens"]:
    c=d.get(k+"_count",0); s=d.get(k+"_sum",0)
    if c: print(f"  {k:46s} n={c:6.0f} sum={s:10.2f} mean={s/c:8.4f}")
for k in ["vllm:prompt_tokens_total","vllm:generation_tokens_total","vllm:prompt_tokens_cached_total","vllm:success_stop","vllm:success_length"]:
    print(f"  {k:46s} delta={d.get(k,0):12.0f}")
print(f"  generation tokens per request = {d.get('vllm:generation_tokens_total',0)/max(1,req):.1f}")
print(f"  prompt tokens per request     = {d.get('vllm:prompt_tokens_total',0)/max(1,req):.1f}")
print(f"  ENGINE BUSY FRACTION (inference_sum/window) = {d.get('vllm:request_inference_time_seconds_sum',0)/dt:.3f}")
