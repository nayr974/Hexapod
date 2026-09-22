"""Generate arm-blind conversation review bundle without any inference."""
import argparse,json,random,hashlib,uuid
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--current',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
prompts=['Tell me Cedar’s current locker and owner in one natural sentence.','Why should I no longer use its earlier locker?','Please restate its orientation time and what I must bring.']
items=[];mapping=[]
for arm,path in [('current',a.current),('baseline',a.baseline)]:
 rows=[r for r in json.loads(path.read_text()) if r['kind']=='generated']
 assert len(rows)==3
 # IDs opaque; presentation order shuffled; chronological turn order inside each
 # conversation preserved because coherence cannot be scored without it.
 token=uuid.uuid4().hex[:12]
 items.append({'id':token,'conversation':[{'user':question,'assistant':row['text']} for question,row in zip(prompts,rows)]})
 mapping.append({'id':token,'arm':arm,'source':str(path),'row_numbers':[r['number'] for r in rows]})
random.Random(6001).shuffle(items)
result={'version':1,'instructions':'Score each conversation independently. Do not consult mapping, timings, source commits, or other result files. Turn order within each conversation is preserved; engine/order/arm labels are withheld. Cite exact supported or contradictory statements. Objective JSON scores are separate.','facts':{'project':'CEDAR-01','owner':'Mira','current_locker':23,'obsolete_locker':17,'opening':'October 12','orientation':'10:30','room':'Room Blue','bring':'paper map','precedence':'D2 October4 changes D1 October1 time09:00 to10:30; D1 room remains; D2 adds paper map.','badge_serial':'not supplied'},'rubric':{'factual_consistency':{'0':'contradiction','1':'incomplete','2':'fully consistent'},'reference_continuity':{'0':'lost','1':'ambiguous','2':'correct'},'relevance':{'0':'unrelated','1':'excess','2':'direct'},'natural_personality':{'0':'robotic or intrusive','1':'acceptable','2':'concise conversational'}},'items':items}
a.out.mkdir(exist_ok=True,parents=True)
(a.out/'blinded-review.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
(a.out/'blinded-review-mapping.json').write_text(json.dumps(mapping,indent=2)+'\n')
