"""Compare identical frozen schedules across engine boots; no extra requests."""
import argparse,json,statistics,random
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('current',type=Path);p.add_argument('baseline',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
current=json.loads((a.current/'rows.json').read_text());baseline=json.loads((a.baseline/'rows.json').read_text());bindex={r['number']:r for r in baseline};rows=[]
for c in current:
 if c['kind']=='warm':continue
 b=bindex.get(c['number'])
 if b is None:continue
 assert (c['case'],c['kind'],c['pair'],c['arm'])==(b['case'],b['kind'],b['pair'],b['arm'])
 reasons=c['exclusions']+b['exclusions']
 if c['prompt_tokens']!=b['prompt_tokens']:reasons.append('prompt token count mismatch')
 # Warm-policy effects use matched initial cache, not conditioned on treatment's
 # later cache outcomes. Preserve final cache differences explicitly.
 initial_c=c.get('initial_cached_tokens');initial_b=b.get('initial_cached_tokens')
 if c['kind']=='warm_probe':
  reasons+=c.get('warm_exclusions',[])+b.get('warm_exclusions',[])
  if initial_c!=initial_b:reasons.append('initial warm cache mismatch')
 elif c['kind']=='budget':
  reasons.append('within-engine warm-stability primary exclusions retained')
 elif c['cached_tokens']!=b['cached_tokens']:reasons.append('starting cached tokens differ')
 row={'number':c['number'],'kind':c['kind'],'case':c['case'],'arm':c['arm'],'exclusions':reasons,'baseline_cached':b['cached_tokens'],'current_cached':c['cached_tokens'],'initial_cached':[initial_b,initial_c],'objective_pass':[b['objective_pass'],c['objective_pass']]}
 for k in ('first_content_ms','total_ms','warm_cost_ms'):
  row[k]={'baseline':b.get(k),'current':c.get(k),'current_minus_baseline':c[k]-b[k] if c.get(k) is not None and b.get(k) is not None else None}
 rows.append(row)
rng=random.Random(601);estimates={}
for arm in ('1','3'):
 group=[r for r in rows if r['kind']=='warm_probe' and r['arm']==arm and not r['exclusions']]
 estimates[arm]={'pairs':len(group)}
 for metric in ('first_content_ms','total_ms','warm_cost_ms'):
  values=[r[metric]['current_minus_baseline'] for r in group]
  if values:
   samples=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(10000))
   estimates[arm][metric]={'deltas':values,'mean_delta':statistics.mean(values),'median_delta':statistics.median(values),'descriptive_pair_bootstrap95':[samples[250],samples[9749]],'baseline_median':statistics.median(r[metric]['baseline'] for r in group),'current_median':statistics.median(r[metric]['current'] for r in group)}
result={'definition':'current minus baseline; warm policy matched on initial cache, final cache is an outcome; other cache mismatches excluded; no stable p95; six namespace pairs within fixed ordered engine boots, so boot/order confounding remains','rows':rows,'warm_policy_estimates':estimates}
a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(estimates,indent=2))
