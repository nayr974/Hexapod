"""Brief 395 stage (i): one configuration, ten minutes, against the bench engine.

Run on gx10-2 with the four worktree src dirs on PYTHONPATH:

    PYTHONPATH=brain/src:body/src:mind/src:perception/src \
      /home/ryan/repos/Hexapod/.venv/bin/python -I bench/395/scripts/bench395.py \
      --base http://127.0.0.1:18395 --label <arm> --minutes 10

Inputs (bench/395/): live-prompt-gx10-1.json (the robot's real assembled
context, read from gx10-1's prompt ring, and the last 20 of Ryan's turns,
source IN voice/web), tool-specs.json (the 23 live tools rebuilt from the
worktree). The request body is built by the brain's own
`brain.gateway.gateway._body`, so it is the wire shape the robot sends
(priority, enable_thinking false, the live sampler, include_usage +
continuous_usage_stats, tools). The tool-call and streaming probes go through
the brain's own `ModelGateway.stream_turn` with an in-memory ledger.

Cold = a unique nonce line prepended to the system message, so nothing of the
prompt is in the prefix cache. Hit = the real system message unchanged (sealed
prefix + 23 tools) and the tail's `user` block replaced by one of his past
turns. Every request carries `user: bench395-<label>`; nothing reaches the
robot's session or the brain.

Writes bench/395/<label>/requests.jsonl (one row per request) and summary.json.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
import uuid

import httpx

from brain.gateway.gateway import ModelGateway, _body
from brain.gateway.types import (GatewayConfig, TextDelta, TierConfig, ToolCallDelta,
                                 TurnRequest, UsageDelta)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The live sampler, read off the engine's request log on gx10-1 (2026-11-07
# 21:07:48, request_logger.py:63): temperature 0.2, top_p 0.95, top_k 20.
SAMPLER = dict(temperature=0.2, top_p=0.95, top_k=20)


def load_inputs():
    live = json.load(open(os.path.join(HERE, 'live-prompt-gx10-1.json')))
    tools = json.load(open(os.path.join(HERE, 'tool-specs.json')))
    p = live['prompt']
    system = next(m for m in p['messages'] if m['role'] == 'system')['text']
    umsg = next(m for m in p['messages'] if m['role'] == 'user')
    user_block = next(b for b in umsg['blocks'] if b['name'] == 'user')
    turns = [t['text'] for t in live['turns'] if t['role'] == 'user' and t['text']]
    # The ring's blocks carry text, not offsets: the user block is the tail's last
    # occurrence of its own text (it ends the message).
    start = umsg['text'].rfind(user_block['text'])
    assert start >= 0, 'user block text not found in the tail'
    return system, umsg['text'], (start, start + len(user_block['text'])), turns, tools


def tail_with(user_text_full: str, span, utterance: str) -> str:
    s, e = span
    return user_text_full[:s] + utterance + user_text_full[e:]


def req_of(system, tail, tools, *, max_tokens, model):
    return TurnRequest(tier='a', priority=0, deadline_s=60.0, thinking=False,
                       messages=[{'role': 'system', 'content': system},
                                 {'role': 'user', 'content': tail}],
                       tools=tools, max_tokens=max_tokens, **SAMPLER)


async def timed_stream(client, base, model, req, label, kind, note=''):
    cfg = TierConfig(base_url=base + '/v1', served_model_name=model)
    body = _body(cfg, req, stream=True)
    body['user'] = f'bench395-{label}'
    t0 = time.perf_counter()
    first = None
    times = []
    usage = {}
    content = []
    tool_frag = 0
    finish = None
    async with client.stream('POST', base + '/v1/chat/completions', json=body, timeout=120) as r:
        status = r.status_code
        async for line in r.aiter_lines():
            if not line.startswith('data: '):
                continue
            data = line[6:]
            if data == '[DONE]':
                break
            ch = json.loads(data)
            now = time.perf_counter()
            if ch.get('usage'):
                usage = ch['usage']
            for c in ch.get('choices') or ():
                d = c.get('delta') or {}
                got = bool(d.get('content') or d.get('reasoning') or d.get('reasoning_content')
                           or d.get('tool_calls'))
                if d.get('content'):
                    content.append(d['content'])
                if d.get('tool_calls'):
                    tool_frag += 1
                if got:
                    if first is None:
                        first = now
                    times.append(now)
                if c.get('finish_reason'):
                    finish = c['finish_reason']
    t_end = time.perf_counter()
    comp = usage.get('completion_tokens')
    dec = None
    if first is not None and comp and comp > 1 and times[-1] > first:
        dec = (comp - 1) / (times[-1] - first)
    details = usage.get('prompt_tokens_details') or {}
    return {
        'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'kind': kind, 'note': note,
        'status': status, 'ttft_ms': None if first is None else round((first - t0) * 1e3, 1),
        'total_ms': round((t_end - t0) * 1e3, 1), 'prompt_tokens': usage.get('prompt_tokens'),
        'cached_tokens': details.get('cached_tokens'), 'completion_tokens': comp,
        'decode_tok_s': None if dec is None else round(dec, 2), 'finish': finish,
        'tool_fragments': tool_frag, 'content_chars': len(''.join(content)),
        'content_head': ''.join(content)[:160],
    }


async def gateway_probe(base, model, req):
    """The brain's own client: which delta kinds come back, and the tool call."""
    gw = ModelGateway(GatewayConfig(a=TierConfig(base_url=base + '/v1', served_model_name=model),
                                    b=TierConfig(base_url=base + '/v1', served_model_name=model)))
    kinds, tools, usage, text = [], [], None, []
    async for d in gw.stream_turn(req):
        kinds.append(d.kind)
        if isinstance(d, ToolCallDelta):
            tools.append({'id': d.id, 'name': d.name, 'arguments_json': d.arguments_json})
        if isinstance(d, UsageDelta):
            usage = {'prompt': d.prompt_tokens, 'cached': d.cached_tokens,
                     'completion': d.completion_tokens}
        if isinstance(d, TextDelta):
            text.append(d.text)
    rows = list(getattr(gw.ledger, 'rows', []) or [])
    with_ = {k: kinds.count(k) for k in sorted(set(kinds))}
    return {'delta_kinds': with_, 'tool_calls': tools, 'usage': usage,
            'text_head': ''.join(text)[:200], 'ledger_rows': len(rows)}


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 1)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--label', required=True)
    ap.add_argument('--minutes', type=float, default=10.0)
    ap.add_argument('--max-tokens', type=int, default=200)
    a = ap.parse_args()
    out = os.path.join(HERE, a.label)
    os.makedirs(out, exist_ok=True)
    system, tail_full, span, turns, tools = load_inputs()
    async with httpx.AsyncClient() as client:
        model = (await client.get(a.base + '/v1/models')).json()['data'][0]['id']
        # Token spans, from the engine's own tokenizer and template.
        tk = {}
        for name, tl in (('with_tools', tools), ('no_tools', None)):
            body = {'model': model, 'messages': [{'role': 'system', 'content': system},
                                                 {'role': 'user', 'content': tail_full}]}
            if tl:
                body['tools'] = tl
            tk[name] = (await client.post(a.base + '/tokenize', json=body)).json().get('count')
        sysonly = {'model': model, 'messages': [{'role': 'system', 'content': system}]}
        tk['system_only_with_tools'] = (await client.post(a.base + '/tokenize', json={**sysonly, 'tools': tools})).json().get('count')
        tk['system_only_no_tools'] = (await client.post(a.base + '/tokenize', json=sysonly)).json().get('count')
        rows = []
        f = open(os.path.join(out, 'requests.jsonl'), 'a')

        async def run(system_text, utt, kind, note=''):
            r = await timed_stream(client, a.base, model,
                                   req_of(system_text, tail_with(tail_full, span, utt), tools,
                                          max_tokens=a.max_tokens, model=model),
                                   a.label, kind, note)
            rows.append(r)
            f.write(json.dumps(r) + '\n')
            f.flush()
            return r

        # Warm-up: one short request on a throwaway system so compile/graph
        # capture is not charged to the first cold row.
        await run('You are a test.', 'Say hi.', 'warmup')
        # Gateway probes (the brain's own client), once each, before the loop.
        tool_req = req_of(system, tail_with(tail_full, span,
                          'Hey, what song is playing right now?'), tools, max_tokens=200, model=model)
        probe_tool = await gateway_probe(a.base, model, tool_req)
        prose_req = req_of(system, tail_with(tail_full, span, turns[-1]), tools,
                           max_tokens=120, model=model)
        probe_prose = await gateway_probe(a.base, model, prose_req)
        t_start = time.monotonic()
        cycle = 0
        while time.monotonic() - t_start < a.minutes * 60:
            cycle += 1
            for _ in range(2):
                nonce = f'[bench395 {uuid.uuid4().hex}]\n'
                await run(nonce + system, turns[cycle % len(turns)], 'cold', f'cycle {cycle}')
            for i, utt in enumerate(turns):
                if time.monotonic() - t_start >= a.minutes * 60:
                    break
                await run(system, utt, 'hit', f'cycle {cycle} turn {i}')
        f.close()
        wall = round(time.monotonic() - t_start, 1)
    by = lambda k: [r for r in rows if r['kind'] == k and r['status'] == 200]
    cold, hit = by('cold'), by('hit')
    summ = {
        'label': a.label, 'model': model, 'wall_s': wall, 'cycles': cycle,
        'tokenize': tk, 'n': {k: len(by(k)) for k in ('warmup', 'cold', 'hit')},
        'errors': [r for r in rows if r['status'] != 200][:5],
        'ttft_cold_ms': {'p50': pct([r['ttft_ms'] for r in cold], .5),
                         'p90': pct([r['ttft_ms'] for r in cold], .9),
                         'max': pct([r['ttft_ms'] for r in cold], 1)},
        'ttft_hit_ms': {'p50': pct([r['ttft_ms'] for r in hit], .5),
                        'p90': pct([r['ttft_ms'] for r in hit], .9),
                        'max': pct([r['ttft_ms'] for r in hit], 1)},
        'decode_tok_s': {'p50': pct([r['decode_tok_s'] for r in cold + hit], .5),
                         'min': pct([r['decode_tok_s'] for r in cold + hit], 0),
                         'p10': pct([r['decode_tok_s'] for r in cold + hit], .1)},
        'prompt_tokens_hit': sorted({r['prompt_tokens'] for r in hit}),
        'cached_tokens_hit': sorted({r['cached_tokens'] for r in hit}),
        'cached_tokens_cold': sorted({r['cached_tokens'] for r in cold}),
        'uncached_hit': {'p50': pct([r['prompt_tokens'] - (r['cached_tokens'] or 0) for r in hit], .5),
                         'max': pct([r['prompt_tokens'] - (r['cached_tokens'] or 0) for r in hit], 1)},
        'finish': {k: sum(1 for r in cold + hit if r['finish'] == k)
                   for k in {r['finish'] for r in cold + hit}},
        'reasoning_or_tool_leaks_in_prose': sum(1 for r in hit if r['tool_fragments']),
        'probe_tool_call': probe_tool, 'probe_prose_stream': probe_prose,
    }
    json.dump(summ, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    print(json.dumps(summ, indent=1)[:4000])


if __name__ == '__main__':
    asyncio.run(main())
