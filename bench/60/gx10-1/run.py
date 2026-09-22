"""Bounded single-completion benchmark. Run only in independent systemd service."""
import argparse, asyncio, copy, datetime, json, re, sqlite3, subprocess, time
from pathlib import Path
import httpx
from suite import BASE, body, objective, sha, valid
from brain.turn.pacing import cut_at_first_clause

HERE=Path(__file__).parent
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
ONSET=Path('/run/user/1000/hexapod/speech-onset.json')
CURRENT="WITH latest AS (SELECT run_id,max(id) id FROM runs GROUP BY run_id) SELECT r.id,r.state FROM runs r JOIN latest l ON r.id=l.id WHERE r.state IN ('PENDING','STREAMING')"
COUNTERS={k:'vllm:'+v for k,v in {'queue':'request_queue_time_seconds_count','prefill':'request_prefill_time_seconds_count','inference':'request_inference_time_seconds_count','success':'request_success_total','preemptions':'num_preemptions_total','running':'num_requests_running','waiting':'num_requests_waiting','prompt':'prompt_tokens_total','generated':'generation_tokens_total'}.items()}

class Abort(RuntimeError): pass

def utc(): return datetime.datetime.now(datetime.UTC).isoformat()
def identity():
    raw=json.loads(subprocess.check_output(['docker','inspect','qwen38-flash'],text=True,timeout=3))[0]
    return {k:raw[k] for k in ('Id','Image','Path','Args','RestartCount')}|{'StartedAt':raw['State']['StartedAt'],'Running':raw['State']['Running']}
def serve(ident):
    start=datetime.datetime.fromisoformat(ident['StartedAt'].replace('Z','+00:00'))
    until=(start+datetime.timedelta(minutes=15)).isoformat()
    p=subprocess.run(['docker','logs','--timestamps','--since',ident['StartedAt'],'--until',until,ident['Id']],capture_output=True,text=True,timeout=5)
    lines=(p.stdout+'\n'+p.stderr).splitlines()
    matches=[x for x in lines if 'Application startup complete.' in x]
    if not matches: raise Abort('no exact SERVE line in bounded boot log')
    return matches[-1].split()[0]
def error(e):
    return bool(e and not e.startswith('AmbientAborted') and re.search(r'TierUnavailable|ConnectError|ConnectTimeout|RemoteProtocolError|ConnectionError|HTTP[^\n]{0,25}\b5\d\d\b',e))
def gate(since):
    with sqlite3.connect(DB,uri=True,timeout=1) as db:
        current=db.execute(CURRENT).fetchall()
        errors=sum(error(r[0]) for r in db.execute("SELECT error FROM runs WHERE state='ERROR' AND ts>=?",(since,)))
        latest=db.execute('SELECT coalesce(max(id),0) FROM runs').fetchone()[0]
    status=httpx.get(BASE+'/v1/models',timeout=3,trust_env=False).status_code
    return dict(at=utc(),current=current,errors=errors,models_status=status,latest=latest,serve=since,current_query=CURRENT,error_query="SELECT error FROM runs WHERE state='ERROR' AND ts>=?",passed=not current and not errors and status==200)
def memory_snapshot():
    fields={x.split(':')[0]:int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines()}
    return dict(utc=utc(),free_kib=fields['MemFree'],available_kib=fields['MemAvailable'],cached_kib=fields['Cached'],shmem_kib=fields['Shmem'],psi=Path('/proc/pressure/memory').read_text())
def memory_margin(m):
    # Deployed watch: free<2GiB AND available<10GiB for five samples.
    # Abort our requests one GiB/half GiB before those thresholds can coincide.
    if m['available_kib']<4*1024**2 or (m['free_kib']<2.5*1024**2 and m['available_kib']<11*1024**2):
        raise Abort('insufficient margin to unchanged deployed memwatch')
def onset():
    try:
        v=json.loads(ONSET.read_text()); return v['seq'],bool(v.get('busy') and v.get('deadline_wall',0)>time.time())
    except FileNotFoundError: return None,False

class Bench:
    def __init__(self,out,label,quality_only=False):
        self.out=out; out.mkdir(parents=True,exist_ok=False)
        self.label=label; self.quality_only=quality_only; self.rows=[]; self.pairs=[]; self.posts=0; self.start=time.monotonic(); self.load=[]; self.last_load=0
        self.fixture=json.loads((HERE/'fixture.json').read_text())
        assert sha({k:v for k,v in self.fixture.items() if k!='sha256'})==self.fixture['sha256'], 'fixture integrity'
        self.identity=identity()
        memory_margin(memory_snapshot())
        self.since=serve(self.identity); self.initial=gate(self.since); self.seq=onset()[0]
        (out/'identity.json').write_text(json.dumps(self.identity|{'serve':self.since,'gate':self.initial,'fixture_sha256':self.fixture['sha256'],'harness_hashes':{p.name:__import__('hashlib').sha256(p.read_bytes()).hexdigest() for p in HERE.glob('*.py')},'source':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()},indent=2))
        if not self.initial['passed']: raise Abort('initial gate closed')
    def guard(self):
        seq,busy=onset()
        if busy or seq!=self.seq: raise Abort('production onset changed/active')
        with sqlite3.connect(DB,uri=True,timeout=1) as db:
            if db.execute(CURRENT).fetchall(): raise Abort('production run active')
            if db.execute('SELECT 1 FROM runs WHERE id>? LIMIT 1',(self.initial['latest'],)).fetchone(): raise Abort('production run transition')
        if time.monotonic()-self.start>1800: raise Abort('1800 second ceiling')
        memory=memory_snapshot()
        if time.monotonic()-self.last_load>=1:
            self.load.append(memory);self.last_load=time.monotonic()
        memory_margin(memory)
    async def metrics(self):
        r=await self.client.get(BASE+'/metrics');r.raise_for_status(); v={}
        for line in r.text.splitlines():
            if not line or line.startswith('#'): continue
            head,value=line.rsplit(None,1); name=head.split('{')[0]
            for short,full in COUNTERS.items():
                if name==full:v[short]=v.get(short,0)+float(value)
        for k in ('queue','prefill','inference','success','running','waiting','preemptions'):
            if k not in v: raise Abort('missing metric '+k)
        return v
    def save(self):
        (self.out/'load.json').write_text(json.dumps(self.load,indent=2))
        (self.out/'rows.json').write_text(json.dumps(self.rows,indent=2))
        (self.out/'pairs.json').write_text(json.dumps(self.pairs,indent=2))
    async def stream(self,b,r):
        t=time.monotonic(); pieces=[]; calls={}; usage=None
        async with self.client.stream('POST',BASE+'/v1/chat/completions',json=b) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith('data:'):continue
                data=line[5:].strip(); ms=(time.monotonic()-t)*1000
                if data=='[DONE]':r['done']=True;break
                chunk=json.loads(data)
                if chunk.get('usage'):usage=chunk['usage']
                for c in chunk.get('choices',[]):
                    d=c.get('delta') or {}
                    if c.get('finish_reason'):r['finish']=c['finish_reason']
                    meaningful=bool(d.get('content') or d.get('reasoning_content') or d.get('tool_calls'))
                    if meaningful:r.setdefault('first_any_ms',ms)
                    if d.get('content'):
                        r.setdefault('first_content_ms',ms); pieces.append(d['content'])
                        r['chunks'].append([ms,d['content']])
                        if cut_at_first_clause(''.join(pieces))[0]:r.setdefault('first_clause_ms',ms)
                    for tool in d.get('tool_calls',[]):
                        r.setdefault('first_tool_ms',ms)
                        obj=calls.setdefault(tool['index'],{'id':'','type':'function','function':{'name':'','arguments':''}})
                        if tool.get('id'):obj['id']=tool['id']
                        for k in ('name','arguments'):obj['function'][k]+=tool.get('function',{}).get(k,'')
        r.update(total_ms=(time.monotonic()-t)*1000,text=''.join(pieces),tools=list(calls.values()),usage=usage)
        u=usage or {};r.update(prompt_tokens=u.get('prompt_tokens'),cached_tokens=(u.get('prompt_tokens_details') or {}).get('cached_tokens'),completion_tokens=u.get('completion_tokens'))
        # A whole-request throughput, not a claimed token-aligned decode rate.
        interval=r['total_ms']-r.get('first_any_ms',r['total_ms'])
        r['decode_tokens_per_second_estimate']=(r['completion_tokens']-1)/(interval/1000) if r.get('completion_tokens',0) and r['completion_tokens']>1 and interval>0 else None
        r['output_tokens_per_request_second']=r['completion_tokens']/(r['total_ms']/1000) if r['completion_tokens'] else None
    async def once(self,b,case,kind,pair=None,arm=None,continuation=False):
        self.guard()
        if identity()!=self.identity:raise Abort('boot identity changed')
        before=await self.metrics()
        if before['running'] or before['waiting']:raise Abort('ambient load at admission; no retry')
        if self.posts>=144:raise Abort('144 generation POST ceiling')
        self.posts+=1
        row=dict(number=self.posts,utc=utc(),case=case,kind=kind,pair=pair,arm=arm,body_sha256=sha(b),prompt_sha256=sha(b['messages']),before=before,chunks=[],done=False,continuation=continuation)
        self.rows.append(row);task=asyncio.create_task(self.stream(b,row))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=.1);self.guard()
            await task
            after=await self.metrics()
            for _ in range(5):
                if after['success']!=before['success']:break
                await asyncio.sleep(.1);after=await self.metrics()
            row['after']=after;row['deltas']={k:after[k]-v for k,v in before.items() if k in after}
            row['exclusions']=valid(row if kind!='warm' else row|{'finish':'stop'})
            if kind=='warm':row['expected_probe_cap']=row.get('finish')=='length'
            if after['running'] or after['waiting']:row['exclusions'].append('load at completion')
            if row['deltas']['preemptions']:row['exclusions'].append('preemption')
            row['token_metric_crosscheck']={k:row['deltas'].get(k) for k in ('prompt','generated')}
            if 'generated' in row['deltas'] and row['deltas']['generated']!=row['completion_tokens']:row['exclusions'].append('generated token metric mismatch')
            if 'prompt' in row['deltas'] and row['deltas']['prompt']!=row['prompt_tokens']:row['exclusions'].append('prompt token metric mismatch')
            row['objective_pass']=objective(case,row['text'],row['tools'],continuation) if kind not in ('warm','generated') else None
        except BaseException as exc:
            row['exclusions']=[type(exc).__name__+': '+str(exc)[:180]];task.cancel();await asyncio.gather(task,return_exceptions=True);raise
        finally:
            self.save();print(json.dumps({k:row.get(k) for k in ('number','case','kind','arm','first_content_ms','total_ms','cached_tokens','objective_pass','exclusions')}),flush=True)
        return row
    async def run(self):
        async with httpx.AsyncClient(timeout=httpx.Timeout(60,connect=3),trust_env=False) as self.client:
            # Quality first; one public shared history, plus separate long case.
            for case,_,_ in self.fixture['cases']:
                await self.once(body(self.fixture,case,self.label+'-quality'),case,'quality')
            if self.quality_only:return
            # Each arm's independent namespace is stable-warmed three times.
            for position in (1,2):
                for repeat in range(6):
                    pair=f'budget-p{position}-{repeat}'; measured=[]
                    for arm in (['present','absent'] if repeat%2==0 else ['absent','present']):
                        ns=f'{self.label}-b{position}-{repeat}-{0 if arm=="present" else 1}'
                        b=body(self.fixture,'reasoning',ns,budget=arm=='present',continuation=position==2)
                        warms=[]
                        for _ in range(3):
                            w=copy.deepcopy(b);w['max_tokens']=1
                            warms.append(await self.once(w,'reasoning','warm',pair,arm,position==2))
                        r=await self.once(b,'reasoning','budget',pair,arm,position==2)
                        self.warm_evidence(r,warms); measured.append(r)
                    self.pair(pair,measured)
            for repeat in range(6):
                pair=f'warm-{repeat}';measured=[]
                for passes in ([1,3] if repeat%2==0 else [3,1]):
                    b=body(self.fixture,'reasoning',f'{self.label}-w-{repeat}-{0 if passes==1 else 1}')
                    warms=[]
                    for _ in range(passes):
                        w=copy.deepcopy(b);w['max_tokens']=1
                        warms.append(await self.once(w,'reasoning','warm',pair,str(passes)))
                    r=await self.once(b,'reasoning','warm_probe',pair,str(passes))
                    self.warm_evidence(r,warms);r['initial_cached_tokens']=warms[0]['cached_tokens'];measured.append(r)
                self.pair(pair,measured,cache_match=False)
            # Generated answers become actual subsequent history only here.
            b=body(self.fixture,'reference',self.label+'-generated')
            for prompt in ['Tell me Cedar’s current locker and owner in one natural sentence.','Why should I no longer use its earlier locker?','Please restate its orientation time and what I must bring.']:
                b['messages'][-1]={'role':'user','content':prompt}
                r=await self.once(b,'generated','generated')
                b['messages'].append({'role':'assistant','content':r['text']});b['messages'].append({'role':'user','content':''})
    def warm_evidence(self,r,warms):
        r['warm_cost_ms']=sum(w['total_ms'] for w in warms)
        r['warm_rows']=[w['number'] for w in warms]
        r['cache_trajectory']=[w.get('cached_tokens') for w in warms]
        r['warm_state']='stable' if len(warms)>1 and not any(w['exclusions'] for w in warms) and warms[-1]['cached_tokens']==warms[-2]['cached_tokens'] else 'single_pass' if len(warms)==1 else 'capped_or_invalid'
        r['warm_exclusions']=[e for w in warms for e in w['exclusions']]
    def pair(self,pair,rows,cache_match=True):
        reasons=[x for r in rows for x in r['exclusions']+r.get('warm_exclusions',[])]
        if cache_match and any(r.get('warm_state')!='stable' for r in rows):reasons.append('warm did not demonstrate stability')
        if rows[0]['prompt_tokens']!=rows[1]['prompt_tokens']:reasons.append('prompt token mismatch')
        key='cached_tokens' if cache_match else 'initial_cached_tokens'
        if rows[0][key]!=rows[1][key]:reasons.append(key+' mismatch')
        self.pairs.append(dict(pair=pair,rows=[r['number'] for r in rows],exclusions=reasons));self.save()

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--label',required=True);p.add_argument('--quality-only',action='store_true');a=p.parse_args()
    b=None
    try:
        b=Bench(a.out,a.label,a.quality_only);asyncio.run(b.run());status='completed'
    except Exception as e:status=type(e).__name__+': '+str(e)
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'status.json').write_text(json.dumps(dict(status=status,utc=utc(),posts=b.posts if b else 0),indent=2))
    print(status,flush=True)
if __name__=='__main__':main()
