"""Freeze public inputs BEFORE generation. Tokenize-only; <=100 POSTs."""
import json
from pathlib import Path
import httpx
from suite import build,body,controls,BASE,sha
HERE=Path(__file__).parent
assert not (HERE/'fixture.json').exists(),'never overwrite a frozen fixture'
f=build(40,90);rows=[]
with httpx.Client(timeout=20,trust_env=False) as client:
 def count(b):
  assert len(rows)<100
  payload={k:b[k] for k in ('model','messages','chat_template_kwargs','tools','continue_final_message','add_generation_prompt') if k in b}
  r=client.post(BASE+'/tokenize',json=payload);r.raise_for_status();return r.json()['count']
 for label in ('engine0','engine1'):
  for case,_,_ in f['cases']:
   b=body(f,case,label+'-quality');rows.append(dict(label=label,case=case,kind='quality',sha256=sha(b),tokens=count(b)))
  for pos in (1,2):
   for repeat in range(6):
    pair=[]
    for arm in ('present','absent'):
     b=body(f,'reasoning',f'{label}-b{pos}-{repeat}-{0 if arm=="present" else 1}',budget=arm=='present',continuation=pos==2)
     r=dict(label=label,kind='budget',position=pos,repeat=repeat,arm=arm,sha256=sha(b),tokens=count(b));rows.append(r);pair.append(r)
    assert pair[0]['tokens']==pair[1]['tokens'],pair
  for repeat in range(6):
   pair=[]
   for passes in (1,3):
    b=body(f,'reasoning',f'{label}-w-{repeat}-{0 if passes==1 else 1}')
    r=dict(label=label,kind='warm',repeat=repeat,passes=passes,sha256=sha(b),tokens=count(b));rows.append(r);pair.append(r)
   assert pair[0]['tokens']==pair[1]['tokens'],pair
assert 16000<=rows[0]['tokens']<=20000
(HERE/'fixture.json').write_text(json.dumps(f,indent=2)+'\n')
(HERE/'freeze.json').write_text(json.dumps({'controls':controls(),'tokenize_posts':len(rows),'rows':rows,'fixture_sha256':f['sha256']},indent=2)+'\n')
print(json.dumps({'frozen':f['sha256'],'tokenize_posts':len(rows),'ordinary_tokens':rows[0]['tokens'],'long_tokens':next(r['tokens'] for r in rows if r['case']=='long_recall') if False else [r['tokens'] for r in rows if r.get('case')=='long_recall']}))
