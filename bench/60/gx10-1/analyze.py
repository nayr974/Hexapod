"""Descriptive paired estimates, fixed-seed pair bootstrap; no p95 claim."""
import argparse,hashlib,json,random,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
rows=json.loads((a.root/'rows.json').read_text());pairs=json.loads((a.root/'pairs.json').read_text());index={r['number']:r for r in rows}
summary={'requests':len(rows),'quality':[{k:r.get(k) for k in ('number','case','objective_pass','exclusions','finish','completion_tokens')} for r in rows if r['kind'] in ('quality','generated')],'pairs':[],'estimates':{}}
for pair in pairs:
 rs=[index[n] for n in pair['rows']];rs.sort(key=lambda r:r['arm'])
 # absent,present or1,3: positive means budget present / three warms slower.
 result=pair|{'arm_order':[r['arm'] for r in rs],'objective_passes':[r['objective_pass'] for r in rs],'first_content_ms':[r.get('first_content_ms') for r in rs],'total_ms':[r['total_ms'] for r in rs],'warm_cost_ms':[r['warm_cost_ms'] for r in rs]}
 if not pair['exclusions']:
  for metric in ('first_content_ms','total_ms','warm_cost_ms'):
   result[metric+'_delta']=rs[1][metric]-rs[0][metric]
 summary['pairs'].append(result)
rng=random.Random(60)
for kind in ('budget-p1','budget-p2','warm'):
 group=[p for p in summary['pairs'] if p['pair'].startswith(kind) and not p['exclusions']]
 out={'kept_pairs':len(group),'attempted_pairs':sum(p['pair'].startswith(kind) for p in pairs)}
 for metric in ('first_content_ms','total_ms','warm_cost_ms'):
  values=[p[metric+'_delta'] for p in group]
  if values:
   boot=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(10000))
   out[metric]={'individual_deltas':values,'mean_delta':statistics.mean(values),'median_delta':statistics.median(values),'descriptive_pair_bootstrap95':[boot[250],boot[9749]],'arm_medians':[statistics.median(p[metric][j] for p in group) for j in (0,1)]}
 summary['estimates'][kind]=out
(a.out/'summary.json').write_text(json.dumps(summary,indent=2))
blind=[];key=[]
for r in rows:
 if r['kind'] not in ('quality','generated','budget','warm_probe'):continue
 identity=hashlib.sha256((r.get('text','')+str(r['number'])).encode()).hexdigest()[:12]
 blind.append({'id':identity,'scenario':r['case'],'answer':r.get('text'),'tools':r.get('tools'),'continuation':r.get('continuation')})
 key.append({'id':identity,'number':r['number'],'arm':r['arm'],'kind':r['kind']})
blind.sort(key=lambda r:r['id']);(a.out/'blind.json').write_text(json.dumps(blind,indent=2));(a.out/'blind-key.json').write_text(json.dumps(key,indent=2))
print(json.dumps(summary['estimates'],indent=2))
