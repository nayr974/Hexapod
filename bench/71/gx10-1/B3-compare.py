"""Task 71 B.3 vs task 69's retained rows. Recomputed from artefacts; sends nothing."""
import json, statistics, sys
from pathlib import Path
A=Path('/home/ryan/Repos/Hexapod/bench/69/gx10-1/suite/rows.json')
B=Path(sys.argv[1])
a=json.loads(A.read_text()); b=json.loads(B.read_text())
N=max(r['number'] for r in b)
a=[r for r in a if r['number']<=N]   # restrict task 69 to the rows this run reached
print(f"task69 rows {len(a)}   task71-B.3 rows {len(b)}")

def keep(r):
    return not r.get('exclusions')

def band(rows,pred,field):
    v=[r[field] for r in rows if pred(r) and keep(r) and isinstance(r.get(field),(int,float))]
    att=sum(1 for r in rows if pred(r))
    return (statistics.median(v) if v else None, max(v) if v else None, len(v), att)

def show(name,pred,field='first_any_ms'):
    ma=band(a,pred,field); mb=band(b,pred,field)
    def f(x): return f"{x[0]:.1f} ({x[1]:.1f}; {x[2]}/{x[3]})" if x[0] is not None else f"— (—; {x[2]}/{x[3]})"
    d = (mb[0]-ma[0]) if (ma[0] is not None and mb[0] is not None) else None
    print(f"{name:58s} | 69: {f(ma):28s} | 71B3: {f(mb):28s} | dp50 {'' if d is None else f'{d:+.1f} ms ({d/ma[0]*100:+.1f}%)'}")

# uncached = prompt_tokens - cached_tokens
def unc(r): return (r.get('prompt_tokens') or 0)-(r.get('cached_tokens') or 0)
print()
print("=== pending->first token, the 96 one-token warm rows, by uncached band [strict] ===")
for lo,hi,lab in ((1300,1500,'1,375 uncached'),(2900,3100,'2,975 uncached'),(9300,9500,'9,375 uncached')):
    show(f"pending->first token, {lab}", lambda r,lo=lo,hi=hi: r['kind']=='warm' and lo<=unc(r)<=hi)
print()
print("=== a single completion's TTFT, by row kind [strict] ===")
for k in ('quality','budget','warm_probe','generated'):
    show(f"single completion TTFT, {k} rows", lambda r,k=k: r['kind']==k)
print()
print("=== total_ms by row kind [strict] ===")
for k in ('quality','budget','warm_probe','generated'):
    show(f"total_ms, {k} rows", lambda r,k=k: r['kind']==k, 'total_ms')
print()
print("=== decode tok/s, completions >= 8 tokens [strict] (worst = min) ===")
for lab,rows in (('69',a),('71B3',b)):
    v=[r['decode_tokens_per_second_estimate'] for r in rows if keep(r) and (r.get('completion_tokens') or 0)>=8 and r.get('decode_tokens_per_second_estimate')]
    att=sum(1 for r in rows if (r.get('completion_tokens') or 0)>=8)
    print(f"  {lab}: p50 {statistics.median(v):.2f} (min {min(v):.2f}; {len(v)}/{att})")
print()
print("=== the cold rows (cached_tokens == 0) ===")
for lab,rows in (('69',a),('71B3',b)):
    print(f"  {lab}: "+", ".join(f"row{r['number']} unc={unc(r)} ttft={r.get('first_any_ms') and round(r['first_any_ms'],1)} excl={r['exclusions']}" for r in rows if r.get('cached_tokens')==0))
print()
print("=== cached_tokens alphabet (block corroboration) ===")
for lab,rows in (('69',a),('71B3',b)):
    vals=sorted({r.get('cached_tokens') for r in rows if r.get('cached_tokens') is not None})
    print(f"  {lab}: {vals}  -> blocks of 1600: {[v/1600 for v in vals]}")
print()
print("=== keep rule ===")
for lab,rows in (('69',a),('71B3',b)):
    d4=sum(1 for r in rows if all(r.get('deltas',{}).get(k)==1 for k in ('queue','prefill','inference','success')))
    print(f"  {lab}: deltas all exactly 1 on {d4}/{len(rows)}; rows with non-empty exclusions {sum(1 for r in rows if r['exclusions'])}; "
          f"before.running|waiting nonzero {sum(1 for r in rows if r['before']['running'] or r['before']['waiting'])}; "
          f"after.running|waiting nonzero {sum(1 for r in rows if r.get('after') and (r['after']['running'] or r['after']['waiting']))}; "
          f"preemption deltas {sum(1 for r in rows if r.get('deltas',{}).get('preemptions'))}")
    for r in rows:
        if r['exclusions']: print(f"      row {r['number']} kind={r['kind']} case={r['case']} exclusions={r['exclusions']}")
print()
print("=== objective verdicts ===")
from collections import Counter
for lab,rows in (('69',a),('71B3',b)):
    print(f"  {lab}: {dict(Counter((r['kind'],r['objective_pass']) for r in rows))}")
print()
print("=== TOOL LOOP: the tool-call rows, argument-for-argument ===")
for lab,rows in (('69',a),('71B3',b)):
    for r in rows:
        if r['case'] in ('tool','tool_result'):
            print(f"  {lab} row{r['number']} case={r['case']} finish={r.get('finish')} first_tool_ms={r.get('first_tool_ms') and round(r['first_tool_ms'],1)} "
                  f"pass={r['objective_pass']} tools={json.dumps(r.get('tools'))} text={json.dumps((r.get('text') or '')[:120])}")
print()
print("=== TERMINAL DELIVERY: stream termination on every row ===")
for lab,rows in (('69',a),('71B3',b)):
    print(f"  {lab}: done=True on {sum(1 for r in rows if r.get('done'))}/{len(rows)}; "
          f"finish reasons {dict(Counter(r.get('finish') for r in rows))}; "
          f"usage present on {sum(1 for r in rows if r.get('usage'))}/{len(rows)}; "
          f"'incomplete completion' exclusions {sum(1 for r in rows if 'incomplete completion' in r['exclusions'])}; "
          f"'empty stream' exclusions {sum(1 for r in rows if 'empty stream' in r['exclusions'])}")
print()
print("=== pair-level ===")
for lab,p in (('69',Path('/home/ryan/Repos/Hexapod/bench/69/gx10-1/suite/pairs.json')),('71B3',B.parent/'pairs.json')):
    pr=json.loads(p.read_text())
    print(f"  {lab}: {len(pr)} pairs, {sum(1 for x in pr if x['exclusions'])} excluded")
    print("      reasons: "+json.dumps(dict(Counter(r for x in pr for r in x['exclusions']))))
print()
print("=== generated-track text equality between the two runs ===")
ga=[r for r in a if r['kind']=='generated']; gb=[r for r in b if r['kind']=='generated']
import hashlib
for x,y in zip(ga,gb):
    da=hashlib.sha256((x.get('text','')+str(x['number'])).encode()).hexdigest()[:12]
    db=hashlib.sha256((y.get('text','')+str(y['number'])).encode()).hexdigest()[:12]
    print(f"  row {x['number']}/{y['number']}: identical_text={x['text']==y['text']} digest69={da} digest71={db}")
