"""Real Brain/RunEngine/MindLoop/ModelGateway in own store; never Brain.start()."""
import argparse,asyncio,json,os,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--real',action='store_true');p.add_argument('--out',type=Path,required=True);args=p.parse_args()
args.out.mkdir(parents=True,exist_ok=False)
os.environ['BRAIN_SPEECH_ONSET_PATH']=str(args.out/'onset.json')
os.environ['XDG_RUNTIME_DIR']=str(args.out/'runtime')
from brain.app import Brain,Config
from brain.context import ContextAssembler
from brain.gateway import ModelGateway
from brain.gateway.types import GatewayConfig,TierConfig
from brain.mind_loop.loop import MindLoop,MindConfig
from brain.speech_onset import OnsetWriter,set_writer
from brain.store import Store
from brain.turn import RunEngine,Turn
from mind.common import iso
import httpx
from suite import ROOT,BASE,MODEL
from run import identity,gate,serve,onset,memory_snapshot,memory_margin
from window import state,UNITS

class Transport(httpx.AsyncBaseTransport):
    def __init__(self):
        self.inner=httpx.AsyncHTTPTransport();self.count=0;self.entered=asyncio.Event();self.block_next=False;self.inflight=0;self.peak=0
    async def handle_async_request(self,request):
        assert request.url.host=='127.0.0.1' and request.url.port==18300
        self.count+=1;assert self.count<=10,'10 request ceiling'
        if args.real:
            assert identity()==self.identity,'engine changed'
            assert all(state(u)=='inactive' for u in UNITS),'producer hold required'
            assert onset()==self.onset,'production onset changed'
        b=json.loads(request.content);assert not b.get('tools'),'no external tools'
        self.inflight+=1;self.peak=max(self.peak,self.inflight)
        try:
            if self.block_next:
                self.block_next=False;self.entered.set()
                if args.real:return await self.inner.handle_async_request(request)
                await asyncio.Event().wait()
            if args.real:return await self.inner.handle_async_request(request)
            await asyncio.sleep(.06)
            if b.get('stream'):
                chunks=[{'choices':[{'delta':{'content':'Cedar uses locker 23. '},'finish_reason':None}]},{'choices':[{'delta':{},'finish_reason':'stop'}],'usage':{'prompt_tokens':1617,'completion_tokens':7,'prompt_tokens_details':{'cached_tokens':1600}}}]
                return httpx.Response(200,content=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n')
            return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'salience':5,'drive':'curiosity','impulse':'the map changed','suggest':'note','addressed':False})},'finish_reason':'stop'}],'usage':{'prompt_tokens':1617,'completion_tokens':30,'prompt_tokens_details':{'cached_tokens':1600}}})
        finally:self.inflight-=1
    async def aclose(self):await self.inner.aclose()

async def run():
    now=[time.time()];writer=OnsetWriter(str(args.out/'onset.json'),clock=lambda:now[0]);old=set_writer(writer);writer.start()
    transport=Transport()
    if args.real:
        transport.identity=identity();assert gate(serve(transport.identity))['passed']
        assert all(state(u)=='inactive' for u in UNITS),'announced producer hold required'
        transport.onset=onset();assert not transport.onset[1]
    tier=TierConfig(base_url=BASE,served_model_name=MODEL)
    gateway=ModelGateway(GatewayConfig(a=tier,b=tier),transport=transport)
    obj=Brain(Config(prompts_root=str(ROOT/'prompts'),session_id='task60',thinking=False,tier_a_url='',prefix_warm_max_tokens=1))
    obj.assembler=ContextAssembler(ROOT/'prompts',clock=lambda:now[0],block=1600)
    obj.assembler._prelude='Synthetic isolated Task60; Cedar uses locker 23. No external actions.'
    obj.gateway=gateway;events=[]
    with Store.open(args.out/'isolated.db') as store:
        obj.store=store
        obj.engine=RunEngine(store=store,gateway=gateway,assembler=obj.assembler,thinking=False,max_tokens=96,deadline_s=60)
        loop=MindLoop(store=store,gateway=gateway,config=MindConfig(enabled=True,prompts_root=str(ROOT/'prompts')),clock=lambda:now[0])
        loop._hold.admission=obj.voice_admission.busy
        gateway.ambient_hold=loop._hold
        store.set('state','room_now',{'json':{'ts':iso(now[0]),'camera_ok':True,'people':1,'unknowns':0,'names':['Synthetic Mira']}},writer='task60')
        try:
            # Onset BEFORE warm: held without a request; expiry resumes automatically.
            writer.note_onset(first_voiced_wall=now[0],open_wall=now[0],session_id='task60')
            before=transport.count;r=await obj.warm_prefix();assert r.get('deferred') and transport.count==before
            events.append({'sequence':'onset_before_warm','result':r,'requests_while_held':0})
            now[0]+=31
            for _ in range(1200):
                await asyncio.sleep(.05)
                if obj.warm.get('ok'):break
            assert obj.warm.get('ok'),obj.warm
            assert transport.count==before+1
            events.append({'sequence':'expiry_resumes_once','result':obj.warm})
            # Onset DURING warm, then real RunEngine foreground and appraiser hold.
            transport.block_next=True;task=asyncio.create_task(obj.warm_prefix())
            await asyncio.wait_for(transport.entered.wait(),5)
            writer.note_onset(first_voiced_wall=now[0],open_wall=now[0],session_id='task60')
            r=await asyncio.wait_for(task,5);assert r.get('aborted'),r
            events.append({'sequence':'onset_during_warm','result':r})
            run_id,admission=await obj.engine.submit(Turn(text='State Cedar’s locker in one short sentence.',session_id='task60',trigger='voice'))
            held=await loop.tick_appraise();assert held.get('skipped')=='held',held
            events.append({'sequence':'appraiser_during_foreground','result':held,'run_id':run_id,'admission':str(admission)})
            for _ in range(1300):
                await asyncio.sleep(.05)
                if obj.engine.active_run_id('task60') is None:break
            assert obj.engine.active_run_id('task60') is None, 'foreground timeout'
            now[0]+=31
            # Real foreground submission drops obsolete deferred warm by production design.
            # Explicit new reseal/warm after the completed turn must finish.
            r=await obj.warm_prefix(repeat=True);assert r.get('ok'),r
            events.append({'sequence':'post_turn_rewarm','result':r,'deferred_dropped':gateway.ambient_dropped})
            store.set('state','room_now',{'json':{'ts':iso(now[0]),'camera_ok':True,'people':1,'unknowns':0,'names':['Synthetic Mira']}},writer='task60')
            r=await loop.tick_appraise();assert r.get('skipped') not in ('held','aborted'),r
            assert loop.counters.appraised==1,repr(loop.counters)
            events.append({'sequence':'appraiser_resumes_once','result':r})
            assert not obj.engine.voice_in_flight()
            result={'status':'passed','real_engine':args.real,'requests':transport.count,'events':events,'ledger':gateway.ledger.rows,'isolation':{'store':str(args.out/'isolated.db'),'onset':str(args.out/'onset.json'),'brain_lifespan_started':False,'tools':False,'external_effects':False,'inflight_claim':'transport event before send; cancellation observed locally, engine prefill acceptance not established'}}
        finally:
            (args.out/'attempt.json').write_text(json.dumps({'requests':transport.count,'events':events,'ledger':gateway.ledger.rows,'real_engine':args.real},indent=2,default=str))
            obj._stopped=True
            for task in (obj._warm_voice_waiter,obj._warm_resume):
                if task:task.cancel();await asyncio.gather(task,return_exceptions=True)
            await obj.engine.aclose();await gateway.aclose();set_writer(old)
    (args.out/'result.json').write_text(json.dumps(result,indent=2,default=str));print(json.dumps({k:result[k] for k in ('status','real_engine','requests')}))
async def supervised():
    task=asyncio.create_task(run());load=[];last=0
    try:
        while not task.done():
            await asyncio.wait({task},timeout=.1)
            if args.real:
                memory=memory_snapshot();memory_margin(memory)
                if time.monotonic()-last>=1:load.append(memory);last=time.monotonic()
        await task
    finally:
        if not task.done():task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        (args.out/'load.json').write_text(json.dumps(load,indent=2))
asyncio.run(asyncio.wait_for(supervised(),240))
