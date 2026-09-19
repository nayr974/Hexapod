#!/usr/bin/env python3
"""Consolidate the frontend arms.  Batch `_c` is EXCLUDED: mkclips50.py was
seeded deterministically, so its clips repeated batch 1's byte-for-byte and the
frontend's mm-processor cache answered them (ttft 0.456-0.485 s, no
preprocessing at all).  Those rows are kept in the raw file and reported
separately as the cache-hit floor, not mixed into any arm."""
import glob, json, statistics as st
rows = []
for p in sorted(glob.glob('/home/ryan/Repos/Hexapod/bench/50/gx10-1/frontend_*.json')):
    o = json.load(open(p))
    tag = o.get('tag', '')
    for arm, a in o['arms'].items():
        for r in a['rows']:
            r['batch'] = tag or '_a'; r['file'] = p.rsplit('/', 1)[1]
            rows.append(r)
repeat = [r for r in rows if r['batch'] == '_c']
rows = [r for r in rows if r['batch'] != '_c']
print('n rows %d (excluding %d repeat-content rows in batch _c)' % (len(rows), len(repeat)))
for name, f in (('STRICT (sole request: eng_n==1, maxrun==1, idle before)',
                 lambda r: r['engine_ttft_n_d'] == 1 and r['max_running'] == 1
                           and r['idle_before'] and r['admission_s'] is not None),
                ('LOOSE  (eng_n==1 only; a second request may have joined after admission)',
                 lambda r: r['engine_ttft_n_d'] == 1 and r['admission_s'] is not None)):
    print('\n--- %s' % name)
    print('%-9s %3s %10s %-22s %10s %10s %8s' %
          ('arm', 'n', 'admit p50', 'admit span', 'ttft p50', 'engine p50', 'prompt'))
    for arm in ('video', 'frames', 'frames_t'):
        k = [r for r in rows if r['arm'] == arm and f(r)]
        if not k:
            print('%-9s   0' % arm); continue
        a = sorted(r['admission_s'] for r in k)
        t = sorted(r['ttft_s'] for r in k if r['ttft_s'])
        e = sorted(r['engine_s'] for r in k if r['engine_s'] is not None)
        p = sorted(set(r['prompt_tokens'] for r in k))
        print('%-9s %3d %9.0f ms [%6.0f, %6.0f] ms %7.0f ms %7.0f ms %8s'
              % (arm, len(k), st.median(a)*1000, a[0]*1000, a[-1]*1000,
                 st.median(t)*1000 if t else -1, st.median(e)*1000 if e else -1, p))
print('\n--- repeat-content rows (frontend mm cache HIT, batch _c)')
for r in repeat:
    print('  %-9s clip%02d ttft=%.3f admit=%s prompt=%s'
          % (r['arm'], r['clip'], r['ttft_s'] or -1,
             ('%.3f' % r['admission_s']) if r['admission_s'] is not None else '-',
             r['prompt_tokens']))
