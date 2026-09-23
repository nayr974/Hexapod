"""Task66 private production-path generation-to-sample-clock harness."""
from __future__ import annotations

import asyncio, contextlib, contextvars, dataclasses, hashlib, importlib.util, json, math, os, sys, time
from array import array
from pathlib import Path
from typing import Any
import httpx
from body import frames
from body.shell.audio import AudioConfig, AudioService, Backend
from brain.body.hub import Hub
from brain.gateway import ModelGateway
from brain.gateway.types import GatewayConfig, TierConfig
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import Qwen3TtsEngine
from brain.tools import Tool, ToolRegistry
from brain.turn import PROGRESS, PacingConfig, RunEngine, Turn

ROOT=Path(__file__).resolve().parents[3]; HERE=Path(__file__).resolve().parent
FIXTURE=ROOT/'bench/60/gx10-1/fixture.json'; ADAPTER=ROOT/'bench/63/gx10-2/adapter.py'
MODEL='qwen3.8-flash-next'; GENERATION_URL='http://127.0.0.1:18300'; TTS_URL='http://192.168.200.2:8013'
SESSION='task66-private-gx2'; REQUEST_DEADLINE_S=60.0; OFFLINE_DEADLINE_S=8.0
GENERATION_CAP=120; TOKENIZER_CAP=32; TTS_CAP=80; MEASURED_MINUTES=15; MAX_TOKENS=96
CURRENT_LABEL=contextvars.ContextVar('task66_label',default='')

def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def sha_bytes(v:bytes)->str:return hashlib.sha256(v).hexdigest()
def canonical(v:Any)->bytes:return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def values(rows:list[Any])->list[dict[str,Any]]:return [getattr(r,'value',r) for r in rows]
def load_adapter():
 s=importlib.util.spec_from_file_location('task66_adapter',ADAPTER); assert s and s.loader
 m=importlib.util.module_from_spec(s); sys.modules[s.name]=m; s.loader.exec_module(m); return m

FIXTURE_DATA=json.loads(FIXTURE.read_text()); CASES={n:e for n,_p,e in FIXTURE_DATA['cases']}
assert CASES['correction']['locker']==23 and CASES['reference']['owner']=='Mira'
assert 'The current locker is 23.' in FIXTURE_DATA['history'] and 'Mira' in FIXTURE_DATA['history']

@dataclasses.dataclass(frozen=True)
class Arm:
 pair:int; position:int; mode:str; profile:str
 @property
 def label(self)->str:return f'pair-{self.pair:02d}-pos-{self.position}-{self.mode}-{self.profile}'

def schedule()->list[Arm]:
 rows=[]; profiles=('short','multi','tool')
 for pair in range(1,7):
  order=('hold','continuous') if pair%2 else ('continuous','hold')
  rows += [Arm(pair,pos,mode,profiles[(pair-1)//2]) for pos,mode in enumerate(order,1)]
 return rows

PROMPTS={
 'short':"Using the complete supplied history, answer in one sentence: what is Cedar's current locker number and who is its owner?",
 'multi':"Using the complete supplied history, answer in exactly two clauses. State Cedar's current locker and owner once each, and distinguish current facts from obsolete or non-ownership records.",
 'tool':"Use the offered fixture lookup tool exactly once for CEDAR-01. Give a truthful spoken preamble before the call, then state its current locker and owner once each from the tool result.",
}

class DispatchLedger:
 def __init__(self,path:Path):
  self.path=path; self.counts={'generation':0,'tokenizer':0,'tts':0,'tts_health':0}; self.sequence=0
  path.parent.mkdir(parents=True,exist_ok=True); path.write_text('')
 def _append(self,row):
  with self.path.open('a') as f:f.write(json.dumps(row,sort_keys=True)+'\n');f.flush();os.fsync(f.fileno())
 def dispatch(self,kind:str,row:dict[str,Any])->int:
  caps={'generation':GENERATION_CAP,'tokenizer':TOKENIZER_CAP,'tts':TTS_CAP}
  if kind in caps and self.counts[kind]>=caps[kind]:raise RuntimeError(f'{kind} dispatch cap reached')
  self.counts[kind]+=1;self.sequence+=1
  self._append({'sequence':self.sequence,'event':'pre_dispatch','before_forward':True,'kind':kind,'number':self.counts[kind],'label':CURRENT_LABEL.get(),'wall':time.time(),**row})
  return self.sequence
 def result(self,ticket:int,*,outcome:str,detail:str=''):
  self.sequence+=1;self._append({'sequence':self.sequence,'event':'result','ticket':ticket,'outcome':outcome,'detail':detail,'wall':time.time()})

class ChunkStream(httpx.AsyncByteStream):
 def __init__(self,chunks:list[bytes],delays:list[float]|None=None):self.chunks=chunks;self.delays=delays or [0.0]*len(chunks);self.closed=False
 async def __aiter__(self):
  try:
   for c,d in zip(self.chunks,self.delays,strict=True):
    if d:await asyncio.sleep(d)
    yield c
  finally:await self.aclose()
 async def aclose(self):self.closed=True

def sse(content:str='',tool:dict[str,Any]|None=None)->bytes:
 d={}
 if content:d['content']=content
 if tool is not None:d['tool_calls']=[tool]
 return ('data: '+json.dumps({'choices':[{'delta':d,'finish_reason':None}]})+'\n\n').encode()
def sse_end(finish:str,tokens:int=20)->bytes:
 o={'choices':[{'delta':{},'finish_reason':finish}],'usage':{'prompt_tokens':2400,'completion_tokens':tokens,'prompt_tokens_details':{'cached_tokens':2200}}}
 return ('data: '+json.dumps(o)+'\n\ndata: [DONE]\n\n').encode()

class GenerationTransport(httpx.AsyncBaseTransport):
 def __init__(self,arm:Arm,ledger:DispatchLedger,*,offline:bool):
  self.arm=arm;self.ledger=ledger;self.offline=offline;self.requests=[];self.inner=None if offline else httpx.AsyncHTTPTransport();self.closed=False
 async def handle_async_request(self,request:httpx.Request)->httpx.Response:
  body=json.loads(request.content);raw=canonical(body);rendered='\n'.join(str(m.get('content') or '') for m in body.get('messages',[]))
  witness=FIXTURE_DATA['history'].splitlines()[0].removeprefix('Coordinator: ')
  if witness not in rendered:raise RuntimeError('complete fixture history is absent from generation request')
  if body.get('temperature')!=0.0:raise RuntimeError('generation temperature is not zero')
  ticket=self.ledger.dispatch('generation',{'method':request.method,'url':str(request.url),'body_sha256':sha_bytes(raw),'body_bytes':len(raw)})
  row={'request':len(self.requests)+1,'ticket':ticket,'body_sha256':sha_bytes(raw),'full_history_present':True,'continue_final_message':bool(body.get('continue_final_message')),'tools_offered':bool(body.get('tools'))};self.requests.append(row)
  try:r=self._mock(body) if self.offline else await asyncio.wait_for(self.inner.handle_async_request(request),REQUEST_DEADLINE_S)
  except Exception as e:self.ledger.result(ticket,outcome='error',detail=type(e).__name__);raise
  row['status']=r.status_code;self.ledger.result(ticket,outcome=f'http_{r.status_code}');return r
 def _mock(self,body)->httpx.Response:
  msgs=body.get('messages') or [];has_result=any(m.get('role')=='tool' for m in msgs);cont=bool(body.get('continue_final_message'))
  if self.arm.profile=='tool' and has_result:return self._text("Cedar's current locker is 23, and its owner is Mira.")
  if self.arm.profile=='tool':
   pre="I'll check the supplied record with the honest fixture lookup. "
   if self.arm.mode=='hold' and not cont:return self._text(pre+'This tail must be discarded by the clause abort.')
   call={'index':0,'id':'call_task66_fixture','type':'function','function':{'name':'lookup_fixture','arguments':'{"project_id":"CEDAR-01"}'}}
   chunks=([] if self.arm.mode=='hold' else [sse(pre)])+[sse(tool=call),sse_end('tool_calls',12)]
   return httpx.Response(200,headers={'content-type':'text/event-stream'},stream=ChunkStream(chunks))
  if self.arm.profile=='short':whole="Cedar's corrected current locker assignment is number 23; its owner is Mira.";tail='its owner is Mira.'
  else:whole="Cedar's obsolete provisional assignment was replaced by current locker 23; Mira remains its owner despite unrelated survey records.";tail='Mira remains its owner despite unrelated survey records.'
  if self.arm.mode=='hold' and cont:
   if not whole.endswith(tail):raise RuntimeError('scripted reply does not end with its own clause tail')
   last=msgs[-1] if msgs else {};prefix=str(last.get('content') or '') if last.get('role')=='assistant' else ''
   if not prefix:raise RuntimeError('continue_final_message arrived with no assistant prefix to continue')
   if not whole.startswith(prefix):raise RuntimeError('continuation prefix is not a prefix of the scripted reply: %r'%prefix)
   rest=whole[len(prefix):]
   if not rest:raise RuntimeError('continuation requested but the scripted reply is already complete')
   return self._text(rest)
  return self._text(whole+(' Discard this generated tail.' if self.arm.mode=='hold' else ''))
 @staticmethod
 def _text(text:str)->httpx.Response:
  pieces=[text[i:i+9] for i in range(0,len(text),9)];chunks=[sse(p) for p in pieces]+[sse_end('stop',max(1,len(text)//4))]
  return httpx.Response(200,headers={'content-type':'text/event-stream'},stream=ChunkStream(chunks))
 async def aclose(self):
  self.closed=True
  if self.inner is not None:await self.inner.aclose()

def tone(samples:int,*,hz:float=220.0,rate:int=24000)->bytes:return array('h',(int(5000*math.sin(2*math.pi*hz*i/rate)) for i in range(samples))).tobytes()
class MockTtsBackend:
 def __init__(self):self.requests=[]
 async def handle(self,request:httpx.Request)->httpx.Response:
  if request.method=='GET' and request.url.path=='/health':return httpx.Response(200,json={'status':'ok'})
  if request.method!='POST' or request.url.path!='/v1/audio/speech':return httpx.Response(404)
  body=json.loads(request.content);assert body['response_format']=='pcm' and body['model']=='tts-1'
  label=CURRENT_LABEL.get();self.requests.append({'label':label,'body_sha256':sha_bytes(request.content)})
  chunks=[tone(2400,hz=220+i*10) for i in range(4)];delays=[.005]*4
  if label=='instrument-delayed':delays[1]=.28
  return httpx.Response(200,stream=ChunkStream(chunks,delays))

class LedgerTts:
 def __init__(self,inner,ledger):self.inner=inner;self.ledger=ledger
 @property
 def sample_rate(self):return self.inner.sample_rate
 async def health(self):
  t=self.ledger.dispatch('tts_health',{'method':'GET','path':'/health'})
  try:v=await self.inner.health()
  except Exception as e:self.ledger.result(t,outcome='error',detail=type(e).__name__);raise
  self.ledger.result(t,outcome='ok');return v
 async def stream(self,text,instruct=None):
  body=self.inner.body(text,instruct);t=self.ledger.dispatch('tts',{'method':'POST','path':'/v1/audio/speech','body_sha256':sha_bytes(canonical(body)),'body':body})
  try:
   async for c in self.inner.stream(text,instruct):yield c
  except Exception as e:self.ledger.result(t,outcome='error',detail=type(e).__name__);raise
  else:self.ledger.result(t,outcome='complete')
 async def aclose(self):await self.inner.aclose()

class Clock:
 def mono(self):return time.monotonic()
 def uptime_s(self):return time.monotonic()
class NullBackend(Backend):
 def start(self,*,on_input,on_output):self.on_output=on_output
 def stop(self):pass

class SampleClockSink:
 """Production parser/buffer drained on absolute 16-kHz deadlines."""
 def __init__(self,label:str,scratch:Path):
  self.label=label;self.frames=[];self.raw_bytes=0;self.gateway_done=False;self.cancelled=False;self.cancel_input_bytes=None;self.first_available_s=None;self.missing_samples=0;self.gaps_samples=[];self._gap_samples=0;self.intended_zero_samples=0;self.deadline_lag_ms=[];self.send_delay_s=0.0
  self.capture=scratch/f'{label}.pcm';self.capture.parent.mkdir(parents=True,exist_ok=True);self.capture.write_bytes(b'')
  self.body=AudioService(AudioConfig(voice_url='ws://127.0.0.1:1/v1/realtime'),Clock(),frames.BodyState(),send_frame=lambda _f:True,backend_factory=NullBackend,connect=lambda *_a,**_k:None);self.body.begin_speech(label)
 async def send_json(self,frame):
  self.frames.append({'at':time.monotonic(),**frame});kind=frame.get('type')
  if kind in {'audio.end','audio.cancelled','error'}:self.gateway_done=True
  if kind=='audio.cancelled':self.cancelled=True;self.cancel_input_bytes=self.raw_bytes
  self.body._on_text(json.dumps(frame).encode())
 async def send_bytes(self,pcm:bytes):
  # TASK 71 A.6. `send_delay_s` is 0.0 for every arm and for the three phases
  # that existed before, so their bytes and their timings are unchanged. The
  # fourth phase sets it, because "clause N+1 synthesised and waiting" is a
  # state that only exists while clause N is still going out: a sink that
  # takes a whole clause faster than the engine makes the next one never
  # holds anything, and the phase would assert post_cancel==0 of an empty
  # buffer -- the exact failure this control's own docstring warns about.
  if self.send_delay_s:await asyncio.sleep(self.send_delay_s)
  with self.capture.open('ab') as f:f.write(pcm)
  self.raw_bytes+=len(pcm);await asyncio.to_thread(self.body._on_pcm,pcm)
 async def pump(self,stop:asyncio.Event,started_at:float):
  block=320;rate=16000;period=block/rate;deadline=started_at+period
  while not stop.is_set() or self.body.speaker.buffered_samples:
   await asyncio.sleep(max(0.,deadline-time.monotonic()));now=time.monotonic();self.deadline_lag_ms.append(max(0.,(now-deadline)*1000))
   before=self.body.speaker.buffered_samples;owed=not self.gateway_done;out=self.body.speaker.pull(block);after=self.body.speaker.buffered_samples;consumed=max(0,before-after)
   if consumed and self.first_available_s is None:self.first_available_s=deadline-period+(block-consumed)/rate
   if consumed:
    available=out[:consumed*2];self.intended_zero_samples+=sum(1 for i in range(0,len(available),2) if available[i:i+2]==b'\0\0')
   missing=block-consumed if owed else 0
   if missing:self.missing_samples+=missing;self._gap_samples+=missing
   elif self._gap_samples:self.gaps_samples.append(self._gap_samples);self._gap_samples=0
   deadline+=period
  if self._gap_samples:self.gaps_samples.append(self._gap_samples);self._gap_samples=0
 def report(self,started_at):
  data=self.capture.read_bytes();gaps=[round(n/16,3) for n in self.gaps_samples];terms=[f['type'] for f in self.frames if f.get('type') in {'audio.end','audio.cancelled','error'}]
  return {'first_playable_ms':None if self.first_available_s is None else round((self.first_available_s-started_at)*1000,3),'pcm_input_bytes':self.raw_bytes,'pcm_input_samples':self.raw_bytes//2,'device_samples_written':self.body.speaker.samples_written,'device_samples_out':self.body.speaker.samples_out,'parser_partial_underruns':self.body.speaker.underruns,'starvation_gaps_ms':gaps,'largest_gap_ms':max(gaps,default=0),'total_gap_ms':round(self.missing_samples/16,3),'intended_zero_samples_available':self.intended_zero_samples,'max_clock_deadline_lag_ms':round(max(self.deadline_lag_ms,default=0),3),'terminal_frames':terms,'cancelled':self.cancelled,'cancel_input_bytes':self.cancel_input_bytes,'post_cancel_input_bytes':0 if self.cancel_input_bytes is None else self.raw_bytes-self.cancel_input_bytes,'capture_sha256':sha_bytes(data),'capture_tmpfs':str(self.capture),'gap_definition':'sample unavailability from request start through gateway completion; queued zero PCM is available intended silence; partial callback deficits count'}

def install_temperature_zero():
 if getattr(RunEngine,'_task66_temperature_zero',False):return
 rf=RunEngine._request_for;br=RunEngine._burst_request
 def request(self,run):v=rf(self,run);v.temperature=0.;return v
 def burst(self,run,base,text,max_tokens):v=br(self,run,base,text,max_tokens);v.temperature=0.;return v
 RunEngine._request_for=request;RunEngine._burst_request=burst;RunEngine._task66_temperature_zero=True

def quality(profile,answer,tool_calls):
 low=answer.lower();return {'locker_once':low.count('23')==1,'owner_once':low.count('mira')==1,'no_obsolete_locker':'locker 17' not in low and 'locker is 17' not in low,'tool_once':profile!='tool' or tool_calls==1,'tool_preamble_truthful':profile!='tool' or low.startswith("i'll check the supplied record")}

async def run_arm(arm:Arm,*,ledger:DispatchLedger,tts:LedgerTts,scratch:Path,offline:bool)->dict[str,Any]:
 from brain.context import ContextAssembler,HistorySource
 from brain.store import Store
 adapter=load_adapter();arm_dir=scratch/arm.label;arm_dir.mkdir(parents=True,exist_ok=False);transport=GenerationTransport(arm,ledger,offline=offline)
 tier=TierConfig(base_url=GENERATION_URL,served_model_name=MODEL);gateway=ModelGateway(GatewayConfig(a=tier,b=tier),transport=transport);hub=Hub();observers=RunObservers(hub);sink=SampleClockSink(arm.label,scratch);executions=[]
 async def lookup(args,_ctx):
  assert args=={'project_id':'CEDAR-01'};result={'project_id':'CEDAR-01','current_locker':23,'owner':'Mira'};executions.append({'arguments':dict(args),'result':result});return result
 tools=ToolRegistry([Tool(name='lookup_fixture',description='Read the fixed public CEDAR-01 fixture record without side effects.',parameters={'type':'object','properties':{'project_id':{'type':'string'}},'required':['project_id'],'additionalProperties':False},executor=lookup,family='task66_fixture',timeout_s=1.,read_only=True)] if arm.profile=='tool' else [])
 started=time.monotonic();stop=asyncio.Event();pump=asyncio.create_task(sink.pump(stop,started),name=f'task66-clock:{arm.label}');session=None;engine=None;run_id='';token=CURRENT_LABEL.set(arm.label);timeout=OFFLINE_DEADLINE_S if offline else REQUEST_DEADLINE_S
 try:
  with Store.open(arm_dir/'private.db') as store:
   seeded=adapter.seed_public_history(store,SESSION);assembler=ContextAssembler(ROOT/'prompts',block=1600,history=HistorySource(store),history_max_blocks=8);pacing=PacingConfig(mode='first_clause_hold' if arm.mode=='hold' else 'off',hold_max_s=4.,hold_release='event')
   engine=RunEngine(merge_window_s=0.,store=store,gateway=gateway,assembler=assembler,broadcast=hub.broadcast,thinking=False,max_tokens=MAX_TOKENS,deadline_s=timeout,pacing=pacing,speech_progress=PROGRESS.get,tools=tools)
   session=VoiceSession(send_json=sink.send_json,send_bytes=sink.send_bytes,config=VoiceConfig(),stt_engine=StubSttEngine(),tts_engine=tts,engine=engine,hub=hub,observers=observers,session_id=SESSION,drive=False,onset=object())
   async with asyncio.timeout(timeout):
    await session.start();assert PROGRESS.get(SESSION) is not None,'RunObservers did not acquire %s: speech_progress would read None and first_clause_hold would degrade to continuous'%SESSION
    await session.on_json({'type':'tts','driven':True});submitted,_=await engine.submit(Turn(text=PROMPTS[arm.profile],session_id=SESSION));run_id=str(submitted);await engine.settle()
    while not sink.gateway_done:await asyncio.sleep(.005)
    while sink.body.speaker.buffered_samples:await asyncio.sleep(.005)
   turns=values(store.query('turns',where={'session_id':SESSION},limit=500));answer=next((str(v.get('text') or '') for v in reversed(turns) if v.get('role')=='assistant'),'');runs=values(store.query('runs',where={'run_id':run_id},limit=30));terminal=runs[-1].get('state') if runs else None
   pacing_rows=[]
   for row in values(store.query('ledger',order='id asc')):
    data=row.get('json')
    if isinstance(data,str):
     with contextlib.suppress(ValueError):data=json.loads(data)
    if isinstance(data,dict) and data.get('event')=='decode_pacing':pacing_rows.append(data)
   result={'label':arm.label,**dataclasses.asdict(arm),'run_id':run_id,'answer':answer,'quality':quality(arm.profile,answer,len(executions)),'tool_executions':executions,'generation_requests':transport.requests,'pacing':pacing_rows,'public_history_rows':len(seeded),'full_history_chars':len(FIXTURE_DATA['history']),'terminal':terminal,**sink.report(started)}
   assert all(result['quality'].values()),result['quality'];assert terminal=='FINAL',terminal;assert result['terminal_frames']==['audio.end'],result['terminal_frames']
   if arm.mode=='hold':assert len(transport.requests)>=2;assert pacing_rows and pacing_rows[-1].get('continuation_sent_ms') is not None
   return result
 finally:
  CURRENT_LABEL.reset(token)
  if session is not None:await session.aclose()
  if engine is not None:await engine.aclose()
  await gateway.aclose();stop.set()
  with contextlib.suppress(asyncio.CancelledError):await pump

async def instrument_control(label,*,ledger,tts,scratch):
 sink=SampleClockSink(label,scratch);session=VoiceSession(send_json=sink.send_json,send_bytes=sink.send_bytes,config=VoiceConfig(),stt_engine=StubSttEngine(),tts_engine=tts,session_id=f'{SESSION}-{label}',onset=object());started=time.monotonic();stop=asyncio.Event();pump=asyncio.create_task(sink.pump(stop,started),name=f'task66-clock:{label}');token=CURRENT_LABEL.set(label)
 try:
  async with asyncio.timeout(2.):
   await session.start();session._begin_reply();session.driven=True;await session._on_delta('Synthetic continuity instrument sentence.');await session._on_terminal('final')
   while not sink.gateway_done or sink.body.speaker.buffered_samples:await asyncio.sleep(.005)
  return {'instrument_only':True,**sink.report(started)}
 finally:
  CURRENT_LABEL.reset(token);await session.aclose();stop.set()
  with contextlib.suppress(asyncio.CancelledError):await pump

async def cancel_control(label,phase,*,ledger,tts,scratch):
 """Cancel through the production path (`session._cancel_tts`) at one of four sites.

 TASK 71 A.6 added the fourth, 'held': clause N+1 synthesised and waiting
 behind clause N's frames. It is the publish's precondition because it is the
 one site the clause of lookahead creates -- audio that has been made, has no
 task of its own left to cancel, and has not been sent.

 The assertion that matters is that NO PCM arrives after the cutoff. That is only
 meaningful if late PCM had a chance to arrive, so the settle wait below is part of
 the measurement, not politeness: without it `post_cancel_input_bytes==0` would be
 true of any cancel, including one that silently left a synthesis in flight.
 """
 sink=SampleClockSink(label,scratch);session=VoiceSession(send_json=sink.send_json,send_bytes=sink.send_bytes,config=VoiceConfig(),stt_engine=StubSttEngine(),tts_engine=tts,session_id=f'{SESSION}-{label}',onset=object())
 started=time.monotonic();stop=asyncio.Event();pump=asyncio.create_task(sink.pump(stop,started),name=f'task67-clock:{label}');token=CURRENT_LABEL.set(label);site='';held_at_cancel=0;held_after_cancel=0
 try:
  async with asyncio.timeout(8.):
   await session.start();session._begin_reply();session.driven=True
   if phase=='generation':
    await session._on_delta('A partial clause still mid generation');site='no clause dispatched to TTS yet'
   elif phase=='tts':
    await session._on_delta('A complete clause handed to synthesis.')
    while sink.raw_bytes==0 and not sink.gateway_done:await asyncio.sleep(.005)
    site='synthesis dispatched, PCM arriving'
   elif phase=='playback':
    await session._on_delta('A complete clause handed to synthesis.')
    while not sink.body.speaker.buffered_samples:await asyncio.sleep(.005)
    site='samples buffered in the speaker'
   else:
    # TASK 71 A.6: **the fourth phase, and the state that could not exist
    # before task 71.** Two clauses go in; the gateway's producer synthesises
    # the second while the sender is still writing the first, so at the
    # cancel there is a whole clause of sound that has been MADE, has no task
    # of its own left alive, and has not been sent. `_cancel_tts` cancels
    # `self._current` and only that, so this is the site where a held clause
    # would survive the cancel and play behind the person's next words.
    #
    # The wait below is the phase's definition and not a settle: it holds
    # until the ledger has TWO tts dispatches on this label, the sender is
    # inside a clause, that clause is still clause 0, and the hold is
    # non-empty. Cancelling before all four are true would assert
    # post_cancel_input_bytes==0 of a buffer that was never full.
    sink.send_delay_s=.004
    before=ledger.counts['tts']
    await session._on_delta('A first complete clause handed to synthesis. ')
    await session._on_delta('A second clause synthesised behind the first.')
    deadline=time.monotonic()+5.
    def held():return int(getattr(session,'_held_pcm_bytes',0) or 0)
    while time.monotonic()<deadline:
     # `sink.raw_bytes>0` IS PART OF THE PHASE AND WAS IMPLIED BY THE OTHERS
     # UNTIL 2026-09-23. This phase is "N+1 waiting behind clause N's FRAMES",
     # and `expect_frame` below then requires that clause N had sent
     # `audio.start`, so "frames are going out" has to be in the wait. It used
     # to be free: `_sending_clause` with a non-empty hold could only happen
     # after the sender had been writing for a while, because the hold only
     # ever filled with a PRODUCER BLOCKED INSIDE IT (`_produce_queue` awaited
     # clause N's whole `_produce`, so nothing was ever made ahead). With the
     # fix of 2026-09-23 the `start` record is queued AT THE TAKE, so the
     # sender is inside clause 0 before clause 0 has a single chunk, while
     # clause 1's lane fills: measured `sending True, clause_index 0, held
     # 4800, speaking False, raw_bytes 0`, and the cancel was then correctly
     # silent (contract 4.3) against a phase that expects the frame.
     if (ledger.counts['tts']-before>=2 and getattr(session,'_sending_clause',False)
         and session._clause_index==0 and held()>0 and sink.raw_bytes>0):break
     await asyncio.sleep(.002)
    else:raise RuntimeError('clause N+1 was never synthesised while clause N was still being sent: '
                            'tts dispatches=%d, sending=%r, clause=%r, held=%d bytes, sent=%d bytes'
                            %(ledger.counts['tts']-before,getattr(session,'_sending_clause',None),
                              session._clause_index,held(),sink.raw_bytes))
    held_at_cancel=held()
    site='clause N+1 synthesised and waiting behind clause N\'s frames'
   bytes_at_cancel=sink.raw_bytes;buffered_at_cancel=sink.body.speaker.buffered_samples
   await session._cancel_tts(notify=True,reason=f'task67-{phase}')
   # TASK 71 A.6: read AT the cancel, not after the settle. "A cancel leaves
   # zero buffered bytes" is a statement about the instant `_cancel_tts`
   # returns; read 0.3 s later it is satisfied by a hold that merely drained
   # itself afterwards, and a mutant whose cancel dropped `_drain_pcm`
   # altogether passed the later read (its stale records were refused one by
   # one by the sender's epoch check, so nothing leaked and the count reached
   # zero on its own). Both properties are wanted and both are now asserted.
   held_after_cancel=int(getattr(session,'_held_pcm_bytes',0) or 0)
   await asyncio.sleep(.3)
  rep=sink.report(started)
  # Contract 4.3 (session.py:2351-2355): `audio.cancelled` goes out ONLY if the
  # interrupted clause had already sent `audio.start` -- `notified = notify and
  # was_speaking`. A cancel with nothing speaking is SUPPOSED to be silent, so a
  # missing frame at the generation site is the contract holding, not a failure.
  # The expectation is carried in the row so `cancelled_frame_seen: false` cannot
  # be read as a fault by someone who has not read that docstring.
  expect_frame=phase!='generation'
  rule=('contract 4.3: nothing had sent audio.start, so no wire frame is correct (ambiguity 9)'
        if not expect_frame else 'contract 4.3: the clause was already speaking, so audio.cancelled is its terminal')
  post=rep.get('post_cancel_input_bytes')
  assert sink.cancelled==expect_frame,(phase,'cancelled_frame_seen',sink.cancelled,'expected',expect_frame)
  assert post==0,(phase,'PCM arrived after cancel',post)
  if not expect_frame:assert rep.get('pcm_input_bytes')==0,(phase,'audio started at a site that should have none',rep.get('pcm_input_bytes'))
  if phase=='held':
   # The validity condition, in the row and in the assertion: a whole clause
   # was in the hold when the cancel landed, and none of it is there after.
   assert held_at_cancel>0,(phase,'nothing was held, so post_cancel==0 is the arithmetic of an empty buffer')
   assert held_after_cancel==0,(phase,'bytes were still held when the cancel returned',held_after_cancel)
   assert int(getattr(session,'_held_pcm_bytes',0) or 0)==0,(phase,'bytes are still held after the settle',getattr(session,'_held_pcm_bytes',None))
   assert not session._audio_pending(),(phase,'the pipeline still reports audio owed after the cancel')
  return {'phase':phase,'site':site,'cancelled_frame_seen':sink.cancelled,'frame_expected':expect_frame,'frame_rule':rule,'verdict':'pass','bytes_at_cancel':bytes_at_cancel,'buffered_samples_at_cancel':buffered_at_cancel,'held_bytes_at_cancel':held_at_cancel,'held_bytes_when_cancel_returned':held_after_cancel,'held_bytes_after_settle':int(getattr(session,'_held_pcm_bytes',0) or 0),'send_delay_s':sink.send_delay_s,'settle_wait_s':.3,**rep}
 finally:
  CURRENT_LABEL.reset(token);await session.aclose();stop.set()
  with contextlib.suppress(asyncio.CancelledError):await pump

def orphan_tasks(known:set)->list:
 """Task names alive that nobody is awaiting -- the leak the brief asks about."""
 out=[]
 for t in asyncio.all_tasks():
  if t.done() or t is asyncio.current_task():continue
  n=t.get_name()
  if n in known:continue
  out.append(n)
 return sorted(out)

async def timeout_control(scratch):
 started=time.monotonic();clean=False
 try:
  async with asyncio.timeout(.05):await asyncio.Event().wait()
 except TimeoutError:outcome='timeout'
 else:outcome='unexpected_success'
 finally:clean=True
 row={'outcome':outcome,'deadline_ms':50,'elapsed_ms':round((time.monotonic()-started)*1000,3),'cleanup_complete':clean,'scope':'whole request wrapper'};(scratch/'timeout-control.json').write_text(json.dumps(row,indent=2)+'\n');assert outcome=='timeout' and clean;return row

async def run(*,offline:bool,output:Path,scratch:Path)->dict[str,Any]:
 install_temperature_zero();ledger=DispatchLedger(output.parent/'dispatch-tickets.jsonl');mock=MockTtsBackend() if offline else None;inner=Qwen3TtsEngine(url='http://task66.invalid' if offline else TTS_URL,api_key='' if offline else os.environ.get('BRAIN_VOICE_TTS_KEY',''),timeout=REQUEST_DEADLINE_S)
 if mock is not None:inner._client=httpx.AsyncClient(transport=httpx.MockTransport(mock.handle),timeout=REQUEST_DEADLINE_S)
 tts=LedgerTts(inner,ledger);started=time.monotonic();arms=[];controls={}
 try:
  async with asyncio.timeout(MEASURED_MINUTES*60):
   for arm in schedule():arms.append(await run_arm(arm,ledger=ledger,tts=tts,scratch=scratch,offline=offline))
   if offline:
    controls['continuity']=await instrument_control('instrument-continuity',ledger=ledger,tts=tts,scratch=scratch);controls['delayed_chunk']=await instrument_control('instrument-delayed',ledger=ledger,tts=tts,scratch=scratch);controls['timeout']=await timeout_control(scratch)
  # TASK 71 A.6 adds 'held' -- clause N+1 synthesised and waiting, then cancel.
  for _p in ('generation','tts','playback','held'):controls['cancel_'+_p]=await cancel_control('cancel-'+_p,_p,ledger=ledger,tts=tts,scratch=scratch)
  controls['orphan_tasks']={'alive_unawaited':orphan_tasks({'task67-orphan-sweep'}),'checked_after':'all arms and controls'}
 finally:await tts.aclose()
 if offline:assert controls['continuity']['largest_gap_ms']<160.;assert controls['delayed_chunk']['largest_gap_ms']>=100.
 report={'status':'OFFLINE_QUALIFIED' if offline else 'LIVE_COMPARISON_COMPLETE','offline_mock':offline,'comparison_arms_only':arms,'synthetic_instrument_controls':controls,'fixture':{'locker':23,'owner':'Mira','path':str(FIXTURE.relative_to(ROOT)),'sha256':sha(FIXTURE),'history_chars':len(FIXTURE_DATA['history'])},'schedule':[dataclasses.asdict(a)|{'label':a.label} for a in schedule()],'dispatch_counts':ledger.counts,'ceilings':{'generation':GENERATION_CAP,'tokenizer':TOKENIZER_CAP,'tts':TTS_CAP,'minutes':MEASURED_MINUTES,'whole_request_deadline_s':REQUEST_DEADLINE_S},'mock_tts_posts':0 if mock is None else len(mock.requests),'elapsed_s':round(time.monotonic()-started,3),'limitations':['software sample-clock playback does not establish physical speaker acoustics','offline mocked HTTP establishes production in-process wiring, not live model or TTS speed','synthetic timing controls are excluded from live paired comparisons'],'source_sha256':{'package':sha(HERE/'package.py'),'live_entry':sha(HERE/'live_entry.py'),'run_engine':sha(ROOT/'brain/src/brain/turn/engine.py'),'voice_session':sha(ROOT/'brain/src/brain/gateway_voice/session.py'),'tts_client':sha(ROOT/'brain/src/brain/gateway_voice/tts.py'),'pcm_parser':sha(ROOT/'body/src/body/shell/audio.py'),'fixture':sha(FIXTURE)}}
 output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2)+'\n');return report
