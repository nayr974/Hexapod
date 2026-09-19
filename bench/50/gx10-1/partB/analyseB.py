#!/usr/bin/env python3
"""Task 50 Part B item (1): pool the cost-arm rows and report two filters.

STRICT is Part A's own keep rule, so the 720p arm is comparable with Part A's
3,011 ms / 4,664 tokens row: idle before the send, mm-cache hits == 0, and
EXACTLY ONE engine TTFT over the whole call -- i.e. no other request produced a
first token while ours was in flight at all.

WIDE keeps a row whose ADMISSION was uncontended even though another request
produced a first token later in the call: idle before the send, mm hits == 0,
and (our own ttft - admission) <= 1.0 s.  That gap is the engine-side time Part
D measured at 0.18 s for a clip, so a small gap is proof the admission sample
the poller caught was OURS and not a neighbour's -- which is the exact failure
mode a bare `num_requests_running >= 1` has when the live brain is busy (rows
with admit=0.24 s and ttft=2.3 s are that failure, and both filters drop them).
Ryan is awake and the live brain shares this engine, so STRICT starves.
"""
import glob, json, statistics as st

rows = []
for p in sorted(glob.glob('/home/ryan/Repos/Hexapod/bench/50/gx10-1/partB/frontendB*.json')):
    d = json.load(open(p))
    for r in d['rows']:
        r['src'] = p.rsplit('/', 1)[1]
        rows.append(r)

def strict(r):
    return (r['admission_s'] is not None and r['idle_before']
            and r['mm_h_d'] == 0 and r['engine_ttft_n_d'] == 1)

def wide(r):
    return (r['admission_s'] is not None and r['idle_before'] and r['mm_h_d'] == 0
            and r['ttft_s'] is not None and (r['ttft_s'] - r['admission_s']) <= 1.0)

PX = {'720p': 1280*720, '540p': 960*540, '360p': 640*360}
print('pooled rows n=%d  span %s .. %s' % (len(rows), rows[0]['t'], rows[-1]['t']))
for name, f in (('STRICT', strict), ('WIDE', wide)):
    print('\n--- %s ---' % name)
    base = None
    for arm in ('720p', '540p', '360p'):
        k = [r for r in rows if r['arm'] == arm and f(r)]
        a = sorted(r['admission_s'] for r in k)
        t = sorted(r['prompt_tokens'] for r in k if r['prompt_tokens'])
        if not a:
            print('%-5s n=0/%d  (no row survived)' % (arm, sum(1 for r in rows if r['arm']==arm)))
            continue
        p50 = st.median(a)
        if base is None: base = p50; bt = st.median(t)
        print('%-5s n=%2d/%2d  admission p50=%5.0f ms span=[%.0f,%.0f]  x%.2f of 720p   '
              'prompt_tokens=%d (span %d..%d) x%.3f   pixels x%.4f'
              % (arm, len(k), sum(1 for r in rows if r['arm']==arm), p50*1000,
                 a[0]*1000, a[-1]*1000, p50/base, st.median(t), t[0], t[-1],
                 st.median(t)/bt, PX[arm]/PX['720p']))
print('\nvisual-token model check (tokens = 5 temporal groups x (W/32)x(smart_resize(H)/32) + 264):')
for arm, (w, h) in (('720p', (1280, 704)), ('540p', (960, 544)), ('360p', (640, 352))):
    print('  %-5s %4dx%3d -> 5 x %2d x %2d = %4d + 264 = %d'
          % (arm, w, h, w//32, h//32, 5*(w//32)*(h//32), 5*(w//32)*(h//32)+264))
