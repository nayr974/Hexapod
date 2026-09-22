"""Actual reseal/re-warm state path, offline counter and gateway only."""
import asyncio,json,os,tempfile
from pathlib import Path
os.environ['BRAIN_SPEECH_ONSET_PATH']='/dev/shm/hexapod-task60/reseal-onset.json'
from brain.app import Brain,Config
from brain.context import ContextAssembler
from brain.context.history import HistorySource
from brain.gateway import UsageDelta
from brain.store import Store
ROOT=Path('/home/ryan/Repos/Hexapod')
def counter(text):return int(round(len(text.split())/.75))
class Gateway:
 def __init__(self):self.requests=[]
 async def stream_turn(self,req):
  self.requests.append(req)
  yield UsageDelta(prompt_tokens=17617,cached_tokens=17600,completion_tokens=1)
async def run():
 with tempfile.TemporaryDirectory(dir='/dev/shm/hexapod-task60') as d,Store.open(Path(d)/'reseal.db') as store:
  obj=Brain(Config(prompts_root=str(ROOT/'prompts'),session_id='task60-reseal',thinking=False,tier_a_url='',history_reseal_min_s=0))
  obj.store=store;obj.gateway=Gateway();obj.assembler=ContextAssembler(ROOT/'prompts',block=1600,count_tokens=counter,history=HistorySource(store),on_history_reseed=lambda region:None)
  obj.aligned=obj.assembler.align(counter);obj.prefix_token_counter=lambda specs=None:counter
  for role,text in [('user','Cedar locker17 was provisional; current locker23.'),('assistant','I will use23 for Cedar.')]:
   store.append('turns',{'session_id':'task60-reseal','role':role,'text':text,'run_id':'synthetic-r1'},writer='task60')
  obj.assembler.build('What is current?',session_id='task60-reseal')
  result=await obj.reseal_history('task60-reseal',throttle=False)
  assert result['ran'] and result['ok'] and result['warm']['ok'],result
  assert result['reseed']['dropped']==0 and result['reseed']['blocks_after']>0
  assert all('current locker23' in req.messages[0]['content'] for req in obj.gateway.requests)
  no_op=await obj.reseal_history('task60-reseal',throttle=False);assert not no_op['ran']
  return {'status':'passed','result':result,'no_op':no_op,'mocked_generations':len(obj.gateway.requests),'counter':'offline words/.75; no real-engine alignment or speed claim'}
print(json.dumps(asyncio.run(run()),indent=2))
