#!/usr/bin/env python3
"""Part D (1): ten 960x540 eight-frame clips, Tier B then Tier A, same clip.

SEQUENTIAL, ONE CLIP AT A TIME, NEVER CONCURRENT.  Gated before every call.
"""
import json, sys, time
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
STARTS = [0.0 + 8.0*i for i in range(N)]

out = {'started': utc(), 'edge': EDGE, 'frames': NF, 'sequence': SEQ,
       'tier_b': {'url': B_URL, 'model': B_MODEL, 'keyed': bool(B_KEY)},
       'tier_a': {'url': A_BASE, 'model': A_MODEL},
       'rows': [], 'stopped': None}

print('# tier B %s model=%s keyed=%s' % (B_URL, B_MODEL, bool(B_KEY)), flush=True)

clips = []
for s in STARTS:
    c = clip_at(s)
    if c is None: raise SystemExit('no clip at %.1f' % s)
    clips.append((s, c))
print('# built %d clips, mp4 bytes %s' % (len(clips), [len(c[1][0].mp4) for c in clips]), flush=True)

def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}
    json.dump(out, open(OUT + 'p1_clips.json', 'w'), indent=1)
    print('!! STOPPED at %s: %s' % (where, why), flush=True)
    raise SystemExit(3)

for i, (s, (clip, b64, t0)) in enumerate(clips):
    row = {'i': i, 'window_start_s': s, 'mp4_bytes': len(clip.mp4)}
    # ---- Tier B -------------------------------------------------------
    marks = wait_gate(tag='B%d' % i)
    r = stream(B_URL, clip_body(B_MODEL, b64), key=B_KEY)
    row['tier_b'] = {'utc_send': r['utc_send'], 'utc_end': r['utc_end'],
                     'call_ms': round(r['call_ms'], 1),
                     'ttft_s': None if r['ttft_s'] is None else round(r['ttft_s'], 3),
                     'usage': r['usage'], 'text': r['text'].strip(), 'err': r['err']}
    print('B%-2d %s..%s call=%.0fms ttft=%s prompt=%s %r'
          % (i, r['utc_send'][11:23], r['utc_end'][11:23], r['call_ms'],
             r['ttft_s'], (r['usage'] or {}).get('prompt_tokens'),
             r['text'].strip()[:70]), flush=True)
    why = turn_started_since(marks)
    if why: row['note'] = 'turn during/after tier B'; out['rows'].append(row); stop(why, 'after tier B #%d' % i)

    # ---- Tier A, same clip --------------------------------------------
    marks = wait_gate(tag='A%d' % i)
    ok, m0 = wait_idle_A()
    t_ref = time.monotonic(); p = Poller(t_ref); p.start()
    ra = stream(A_BASE, clip_body(A_MODEL, b64))
    time.sleep(0.15); p.stop.set(); p.join(2.0)
    m1 = mget()
    adm = p.first_running()
    row['tier_a'] = {'utc_send': ra['utc_send'], 'utc_end': ra['utc_end'],
                     'call_ms': round(ra['call_ms'], 1),
                     'ttft_s': None if ra['ttft_s'] is None else round(ra['ttft_s'], 3),
                     'admission_ms': None if adm is None else round(adm*1000, 1),
                     'idle_before': ok, 'mm_hit_delta': m1.get('mmh', 0)-m0.get('mmh', 0),
                     'ttft_n_delta': m1.get('ttft_n', 0)-m0.get('ttft_n', 0),
                     'usage': ra['usage'], 'text': ra['text'].strip(), 'err': ra['err']}
    print('A%-2d %s..%s adm=%s call=%.0fms prompt=%s mmhit=%s ttftn=%s %r'
          % (i, ra['utc_send'][11:23], ra['utc_end'][11:23], row['tier_a']['admission_ms'],
             ra['call_ms'], (ra['usage'] or {}).get('prompt_tokens'),
             row['tier_a']['mm_hit_delta'], row['tier_a']['ttft_n_delta'],
             ra['text'].strip()[:70]), flush=True)
    out['rows'].append(row)
    json.dump(out, open(OUT + 'p1_clips.json', 'w'), indent=1)
    why = turn_started_since(marks)
    if why: stop(why, 'after tier A #%d' % i)

out['finished'] = utc()
json.dump(out, open(OUT + 'p1_clips.json', 'w'), indent=1)
print('# done', utc(), flush=True)
