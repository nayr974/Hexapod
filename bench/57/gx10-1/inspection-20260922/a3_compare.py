"""Bounded Task 57 A.3: synthetic text-only request positions, budget21 vs absent.
No robot APIs, live-session requests, writes to production DB, or service changes.
Run --dry-run before --run. Maximum 6 valid budget pairs TOTAL (3 per position),
12 attempted pairs, 6 warming requests, 30 total POSTs, 180 seconds overall.
"""
import argparse
import asyncio
import copy
import hashlib
import json
import platform
import sqlite3
import statistics
import subprocess
import time
from pathlib import Path

import httpx
from brain.gateway.gateway import _body
from brain.gateway.types import GatewayConfig, TurnRequest
from a3_gate import CURRENT, DB, check, controls, engine_error, ERRORS, SERVE

OUT = Path(__file__).parent
BASE = 'http://127.0.0.1:18300'
ONSET = Path('/run/user/1000/hexapod/speech-onset.json')
EXPECTED = json.loads((OUT/'state.json').read_text())['engine']
COUNTERS = {
    'queue': 'vllm:request_queue_time_seconds_count',
    'prefill': 'vllm:request_prefill_time_seconds_count',
    'inference': 'vllm:request_inference_time_seconds_count',
    'success': 'vllm:request_success_total',
    'preemptions': 'vllm:num_preemptions_total',
    'running': 'vllm:num_requests_running', 'waiting': 'vllm:num_requests_waiting',
    'process_start': 'process_start_time_seconds',
}

def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def bodies():
    filler = ('alpha bravo charlie delta echo foxtrot golf hotel india juliett kilo lima ' * 667)
    messages = [dict(role='system', content='Task57 synthetic test data follows. '+filler),
                dict(role='user', content='Reply with only the exact sentence: The answer is seven.')]
    out = {}
    for position in (1, 2):
        msgs = copy.deepcopy(messages)
        if position == 2:
            msgs.append(dict(role='assistant', content='The answer is'))
        req = TurnRequest(tier='a', priority=0, deadline_s=20, thinking=False,
                          thinking_budget=None, messages=msgs, max_tokens=40 if position==1 else 472,
                          continue_final_message=position==2)
        body = _body(GatewayConfig.default().for_tier('a'), req, stream=True)
        body['model']='qwen3.8-flash-next'
        out[position] = body
    return out

def redacted(body):
    body=copy.deepcopy(body)
    for msg in body['messages']:
        value=msg['content']
        msg['content']={'withheld':True, 'chars':len(value), 'sha256':sha(value)}
    return body

def identity():
    value=json.loads(subprocess.check_output(['docker','inspect','--format',
        '{"Id":{{json .Id}},"Image":{{json .Image}},"StartedAt":{{json .State.StartedAt}},"Running":{{json .State.Running}},"RestartCount":{{json .RestartCount}}}',
        'qwen38-flash'], timeout=2, text=True))
    assert value['Running'] and value['Id']==EXPECTED['Id'] and value['Image']==EXPECTED['Image']
    assert value['StartedAt']==EXPECTED['State']['StartedAt'] and value['RestartCount']==0
    return value

def onset():
    value=json.loads(ONSET.read_text())
    return value['seq'], bool(value.get('busy') and value.get('deadline_wall',0)>time.time())

class Abort(RuntimeError):
    pass

class Bench:
    def __init__(self):
        self.posts=0
        self.rows=[]
        self.pairs=[]
        self.initial_seq=onset()[0]
        self.initial_row=0
        self.start=time.monotonic()
        self.identity=identity()
        self.client=None

    def guard(self):
        seq,busy=onset()
        if busy or seq!=self.initial_seq:
            raise Abort('speech onset changed or active')
        with sqlite3.connect(DB,uri=True,timeout=1) as db:
            if db.execute(CURRENT).fetchall():
                raise Abort('current nonterminal run')
            if db.execute('SELECT 1 FROM runs WHERE id>? LIMIT 1',(self.initial_row,)).fetchone():
                raise Abort('new run transition during experiment')
            if any(engine_error(x[0]) for x in db.execute(ERRORS,(SERVE,))):
                raise Abort('engine error since SERVE')
        memory=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
        if memory<4*1024*1024:
            raise Abort('available memory below 4 GiB')
        if time.monotonic()-self.start>180:
            raise Abort('180 second time ceiling')

    async def metrics(self):
        r=await self.client.get(BASE+'/metrics'); r.raise_for_status()
        vals={}
        for line in r.text.splitlines():
            if not line or line.startswith('#'): continue
            head,raw=line.rsplit(None,1)
            name=head.split('{',1)[0]
            for short,full in COUNTERS.items():
                if name==full: vals[short]=vals.get(short,0)+float(raw)
        for key in ('queue','prefill','inference','success','running','waiting'):
            if key not in vals: raise Abort('missing metric '+key)
        return vals

    async def stream(self,body,row):
        start=time.perf_counter(); usage=None; done=False; first=None
        async with self.client.stream('POST',BASE+'/v1/chat/completions',json=body) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith('data:'): continue
                data=line[5:].strip()
                if data=='[DONE]': done=True; break
                chunk=json.loads(data)
                if chunk.get('usage'): usage=chunk['usage']
                if first is None and any((x.get('delta') or {}).get('content') for x in chunk.get('choices',[])):
                    first=(time.perf_counter()-start)*1000
        row.update(ttft_ms=first,total_ms=(time.perf_counter()-start)*1000,usage=usage,stream_done=done)

    async def once(self,position,arm,kind,index):
        self.guard()
        if identity()!=self.identity: raise Abort('engine identity changed')
        before=await self.metrics()
        if before['running'] or before['waiting']: raise Abort('engine load at admission')
        if self.posts>=30: raise Abort('30 POST ceiling')
        body=copy.deepcopy(bodies()[position])
        if arm=='budget21': body['thinking_token_budget']=21
        row=dict(position=position,arm=arm,kind=kind,index=index,body_sha256=sha(body),
                 prompt_sha256=sha(body['messages']),engine=self.identity,before=before)
        self.rows.append(row); self.posts+=1
        task=asyncio.create_task(self.stream(body,row))
        try:
            while not task.done():
                await asyncio.wait({task},timeout=.1)
                self.guard()
                if time.monotonic()-self.start>180: raise Abort('time ceiling')
            await task
        except BaseException as exc:
            row['exclusion']=type(exc).__name__+': '+str(exc)[:160]
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
            raise
        after=await self.metrics()
        # The success counter can land just after terminal SSE; bound settling.
        for _ in range(5):
            if after['success']!=before['success']: break
            await asyncio.sleep(.1); self.guard(); after=await self.metrics()
        row['after']=after
        row['deltas']={k:after[k]-v for k,v in before.items() if k in after}
        reasons=[]
        for key in ('queue','prefill','inference','success'):
            if row['deltas'][key]!=1: reasons.append(key+' delta != 1')
        if after['running'] or after['waiting']: reasons.append('load at completion')
        if row['deltas'].get('preemptions',0): reasons.append('preemption')
        if row['deltas'].get('process_start',0): raise Abort('engine process changed')
        usage=row.get('usage') or {}
        cached=(usage.get('prompt_tokens_details') or {}).get('cached_tokens')
        prompt=usage.get('prompt_tokens')
        row.update(prompt_tokens=prompt,cached_tokens=cached,
                   uncached_tokens=prompt-cached if prompt is not None and cached is not None else None)
        if cached is None or prompt is None: reasons.append('missing terminal cache usage')
        if row.get('ttft_ms') is None or not row.get('stream_done'): reasons.append('incomplete stream')
        row['exclusion']='; '.join(reasons) or None
        (OUT/'A3-rows.json').write_text(json.dumps(self.rows,indent=2)+'\n')
        print(json.dumps({k:row[k] for k in ('position','arm','kind','index','ttft_ms','prompt_tokens','cached_tokens','uncached_tokens','exclusion')}),flush=True)
        return row

    async def run(self):
        gate=await asyncio.to_thread(check)
        (OUT/'A3-gate-at-run.json').write_text(json.dumps(gate,indent=2)+'\n')
        if not gate['passed']: raise Abort('three-clause gate closed')
        self.initial_row=gate['latest_run_row']
        async with httpx.AsyncClient(timeout=httpx.Timeout(20,connect=2),trust_env=False) as self.client:
            for position in (1,2):
                prev=None
                for i in range(3):
                    row=await self.once(position,'absent','warm',i)
                    if not row['exclusion'] and prev==row['cached_tokens']: break
                    prev=row['cached_tokens'] if not row['exclusion'] else None
                kept=0
                for attempt in range(6):
                    arms=['budget21','absent'] if attempt%2==0 else ['absent','budget21']
                    rows=[await self.once(position,arm,'measure',attempt) for arm in arms]
                    reason=next((r['exclusion'] for r in rows if r['exclusion']),None)
                    if any(rows[0][key]!=rows[1][key] for key in ('prompt_sha256','prompt_tokens','cached_tokens','uncached_tokens')):
                        reason='pair prompt/cache/uncached mismatch'
                    pair=dict(position=position,attempt=attempt,order=arms,exclusion=reason)
                    if not reason:
                        mapped={r['arm']:r for r in rows}
                        pair['absent_minus_budget_ms']=mapped['absent']['ttft_ms']-mapped['budget21']['ttft_ms']
                        kept+=1
                    self.pairs.append(pair)
                    if kept==3: break
        return 'completed'

async def main():
    bench=Bench(); status='not_started'
    try:
        status=await asyncio.wait_for(bench.run(),timeout=180)
    except Exception as exc:
        status=type(exc).__name__+': '+str(exc)[:180]
    finally:
        summary={}
        for position in (1,2):
            pairs=[p for p in bench.pairs if p['position']==position and not p['exclusion']]
            values=[p['absent_minus_budget_ms'] for p in pairs]
            summary[position]=dict(valid_pairs=len(pairs),median_absent_minus_budget_ms=statistics.median(values) if values else None)
        result=dict(status=status,posts=bench.posts,elapsed_s=time.monotonic()-bench.start,
                    engine=bench.identity,python=platform.python_version(),httpx=httpx.__version__,
                    pairs=bench.pairs,summary=summary)
        (OUT/'A3-result.json').write_text(json.dumps(result,indent=2)+'\n')
        (OUT/'A3-rows.json').write_text(json.dumps(bench.rows,indent=2)+'\n')
        print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--dry-run',action='store_true'); parser.add_argument('--run',action='store_true'); args=parser.parse_args()
    controls()
    if args.dry_run:
        plan=dict(limits=dict(valid_pairs_total=6,valid_pairs_per_position=3,attempted_pairs=12,warm_requests=6,total_posts=30,seconds=180),
                  caveats='Synthetic messages, no tools or live context. Request 2 uses fixed assistant prefix and cap472; streams finish for exact usage, not first-clause cancellation. No production before/after claim.',bodies=[])
        for pos,body in bodies().items():
            for arm in ('budget21','absent'):
                body=copy.deepcopy(body)
                if arm=='budget21': body['thinking_token_budget']=21
                else: body.pop('thinking_token_budget',None)
                plan['bodies'].append(dict(position=pos,arm=arm,sha256=sha(body),body=redacted(body)))
        (OUT/'A3-dry-run.json').write_text(json.dumps(plan,indent=2)+'\n')
        print(json.dumps(plan,indent=2))
    elif args.run: asyncio.run(main())
    else: parser.error('choose --dry-run or --run')
