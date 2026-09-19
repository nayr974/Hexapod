#!/usr/bin/env python3
"""Part D (2): what a Tier A voice turn pays while a clip is in flight ON TIER B.

The probe is task 46 arm 1 / task 49 Part D's, verbatim in shape: the stable
bench prefix as system, a distinct tail per call, nine tool specs, priority 0,
thinking off, max_tokens 512, thinking_token_budget 21, streamed, send -> first
delta, ABORTED THERE.  Same ruler as Part C's abort table.

ARMS, interleaved round-robin, Tier A verified idle before each:
  clear   probe alone
  tierb   a 960x540 8-frame clip in flight ON TIER B (gx10-2), probe at +0.30 s
"""
import json, random, sys, threading, time, urllib.request
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *

SPEC = json.load(open(P46 + 'prompt.json'))
TOOLS = SPEC['tools']; assert len(TOOLS) == 9
LEAD = 0.30
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10

def probe_body(tail):
    return {'model': A_MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

def probe(tail):
    """Send -> first delta, then abort by closing the response."""
    d = json.dumps(probe_body(tail)).encode()
    r = urllib.request.Request(A_BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    u0 = utc(); t = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=120)
    ttft = None; usage = None
    try:
        for raw in resp:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if p == '[DONE]': break
            try: j = json.loads(p)
            except Exception: continue
            if j.get('usage'): usage = j['usage']
            for ch in j.get('choices') or []:
                if (ch.get('delta') or {}).get('content'):
                    ttft = time.monotonic() - t
                    raise StopIteration
    except StopIteration: pass
    finally:
        try: resp.close()
        except Exception: pass
    return {'utc_send': u0, 'probe_s': ttft, 'usage': usage, 'utc_end': utc()}

clips = []
for i in range(N):
    c = clip_at(8.0*i)
    clips.append(c[1])
print('# %d clips built' % len(clips), flush=True)

rng = random.Random(5050)
tails = SPEC['tails']
out = {'started': utc(), 'lead_s': LEAD, 'tier_b': {'url': B_URL, 'model': B_MODEL},
       'probe': 'task 46 arm 1 / task 49 Part D shape, verbatim', 'rows': [],
       'tier_b_windows': [], 'stopped': None}

def save(): json.dump(out, open(OUT + 'p2_probe.json', 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

# warm the probe's stable prefix once, discarded
wait_gate(tag='warm'); wait_idle_A()
w = probe('%08x\n' % rng.getrandbits(32) + SPEC['warm_tail'])
print('# prefix warm-up (DISCARDED) probe=%.3f prompt=%s'
      % (w['probe_s'] or -1, (w['usage'] or {}).get('prompt_tokens')), flush=True)

for k in range(N):
    for arm in ('clear', 'tierb'):
        marks = wait_gate(tag='%s%d' % (arm, k))
        idle_ok, m0 = wait_idle_A()
        tail = '%08x\n' % rng.getrandbits(32) + tails[k % len(tails)]
        bres = {}
        if arm == 'tierb':
            box = {}
            def go(b64=clips[k]):
                box['r'] = stream(B_URL, clip_body(B_MODEL, b64), key=B_KEY)
            th = threading.Thread(target=go, daemon=True); th.start()
            time.sleep(LEAD)
            pr = probe(tail)
            th.join(120)
            r = box.get('r') or {}
            bres = {'utc_send': r.get('utc_send'), 'utc_end': r.get('utc_end'),
                    'call_ms': None if r.get('call_ms') is None else round(r['call_ms'], 1),
                    'prompt_tokens': (r.get('usage') or {}).get('prompt_tokens'),
                    'err': r.get('err')}
            out['tier_b_windows'].append(dict(bres, k=k, arm=arm))
        else:
            pr = probe(tail)
        m1 = mget()
        row = {'k': k, 'arm': arm, 'probe_s': None if pr['probe_s'] is None else round(pr['probe_s'], 4),
               'utc_send': pr['utc_send'], 'utc_end': pr['utc_end'],
               'idle_before': idle_ok, 'ttft_n_delta': m1.get('ttft_n', 0)-m0.get('ttft_n', 0),
               'prompt_tokens': (pr['usage'] or {}).get('prompt_tokens'),
               'tier_b': bres}
        row['keep'] = bool(idle_ok and row['ttft_n_delta'] == 1)
        out['rows'].append(row); save()
        print('%-6s[%2d] probe=%7.3f keep=%s ttftn=%s prompt=%s tierB=%s'
              % (arm, k, row['probe_s'] or -1, row['keep'], row['ttft_n_delta'],
                 row['prompt_tokens'], bres.get('call_ms')), flush=True)
        why = turn_started_since(marks)
        if why: stop(why, '%s #%d' % (arm, k))

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
