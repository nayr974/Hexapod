#!/usr/bin/env python3
"""Task 54 D.3: the consolidated table, from the three runs' artefacts.

The first run's rows are parsed from `D3-run.log` (its JSON was overwritten --
see FIRST-RUN-READBACK.md); the two re-runs are read from their JSON. Every
row is printed with the detector that keeps or drops it, and the keep rule is
the one registered in `collide54.py`:

  count deltas (queue, inference, prefill) exactly 1 -- the probe. The aborted
  describe finishes nothing (bench/54/gx10-1/D-abort/counters.txt), so a 2 is
  somebody else's request finishing in the window.
  mm_cache_queries: 1 on an abort row (positive control, the clip reached
  multimodal preprocessing) and 0 on a hold row (the witness that nothing was
  sent). Anything else is a SECOND clip request inside the window.
  mm_cache_hits 0 and ptc_excess 0 on every row: the cold check, both halves.
  no intruding turn, and the live gateway did not overwrite our state file.
"""
import json, re, statistics as st, sys

LOG = re.compile(r'^\s*(\d+) (abort|hold)\s+off(\d+) probe=([\d.]+)\s+post@(\S+) sent@(\S+) '
                 r'onset@(\S+) call=(\S+) ms abort=(\w+) held=(\w+) mm (\d+)/(\d+) '
                 r'ptc_exc=(\S+) cnt=\(([\d., ]+)\) ttft_n=(\S+) gap (\S+)->(\S+) intr=(\S+)')
BASE = re.compile(r'^\s*base\[(\d)\] delay=([\d.]+) prompt=(\d+) cached=(\d+) '
                  r'cnt=\(([\d., ]+)\) ptc_exc=(\S+) mm=(\d+)/(\d+) intr=(\S+)')

rows, bases = [], []


def keep(r):
    why = []
    if r['cnt'] != [1.0, 1.0, 1.0]:
        why.append('count deltas %s' % r['cnt'])
    want_mmq = 1 if r['arm'] == 'abort' else 0
    if r['mmq'] != want_mmq:
        why.append('mm_cache_queries %d (want %d)' % (r['mmq'], want_mmq))
    if r['mmh'] != 0:
        why.append('mm_cache_hits %d' % r['mmh'])
    if r['ptc_exc'] not in (0, '0'):
        why.append('ptc_excess %s' % r['ptc_exc'])
    if r['intr'] not in ('None', None):
        why.append('intruding turn %s' % r['intr'])
    return (not why), '; '.join(why)


for line in open('D3-run.log'):
    m = LOG.match(line)
    if m:
        g = m.groups()
        rows.append(dict(run='run1', i=int(g[0]), arm=g[1], clip='off%s' % g[2],
                         delay=float(g[3]), post=g[4], sent=g[5], onset=g[6],
                         call=g[7], aborted=g[8] == 'True', held=g[9] == 'True',
                         mmh=int(g[10]), mmq=int(g[11]), ptc_exc=int(float(g[12])),
                         cnt=[float(x) for x in g[13].split(',')], ttft_n=float(g[14]),
                         gap0=g[15], gap1=g[16], intr=g[17]))
    b = BASE.match(line)
    if b:
        g = b.groups()
        bases.append(dict(run='run1', i=int(g[0]), delay=float(g[1]),
                          prompt=int(g[2]), cached=int(g[3]),
                          cnt=[float(x) for x in g[4].split(',')],
                          ptc_exc=int(float(g[5])), mmh=int(g[6]), mmq=int(g[7]),
                          intr=g[8], arm='baseline'))

for tag, path in (('rerun', 'D3-rerun.json'), ('rerun76', 'D3-rerun-76.json')):
    d = json.load(open(path))
    for r in d['rows']:
        rows.append(dict(run=tag, i=r['i'], arm=r['arm'],
                         clip=r['clip_file'].split('-')[0], delay=r['probe_delay_ms'],
                         post=r['describe_post_off_s'],
                         sent=r['describe_send_complete_off_s'],
                         onset=r['onset_write_off_s'], call=r['describe_call_ms'],
                         aborted=r['describe_aborted'], held=r['describe_held'],
                         mmh=r['mm_cache_hits'], mmq=r['mm_cache_queries'],
                         ptc_exc=r['ptc_excess'],
                         cnt=[float(x) for x in r['count_deltas'].values()],
                         ttft_n=r['ttft_n_delta'], gap0=r['free_gap_before'],
                         gap1=r['free_gap_after'], intr=str(r['intruding_turn']),
                         row=r))
    for b in d['baseline']:
        bases.append(dict(run=tag, i=b['i'], delay=b['probe_delay_ms'],
                          prompt=b['prompt_tokens'], cached=b['cached_tokens'],
                          cnt=[float(x) for x in b['count_deltas'].values()],
                          ptc_exc=b['ptc_excess'], mmh=b['mm_cache_hits'],
                          mmq=b['mm_cache_queries'], intr=str(b['intruding_turn']),
                          arm='baseline'))

print('CLEAR-AIR BASELINE (no clip, no onset)')
kept_base = []
for b in bases:
    ok, why = keep(b)
    print('  %-8s base[%d] %7.1f ms  cnt=%s mmq=%d ptc_exc=%s  %s%s'
          % (b['run'], b['i'], b['delay'], [int(x) for x in b['cnt']], b['mmq'],
             b['ptc_exc'], 'KEEP' if ok else 'DROP', '' if ok else ' -- ' + why))
    if ok:
        kept_base.append(b['delay'])
print('  kept n=%d  median %.1f  min %.1f  max %.1f   (F.3 clear air p50 511.5)'
      % (len(kept_base), st.median(kept_base), min(kept_base), max(kept_base)))

print('\nTRIALS')
kept = {'abort': [], 'hold': []}
for r in rows:
    ok, why = keep(r)
    print('  %-8s %2d %-5s %-7s %7.1f ms  post@%s sent@%s onset@%s call=%s  '
          'abort=%s held=%s mm %d/%d ptc_exc=%s cnt=%s gap %s->%s  %s%s'
          % (r['run'], r['i'], r['arm'], r['clip'], r['delay'], r['post'], r['sent'],
             r['onset'], r['call'], r['aborted'], r['held'], r['mmh'], r['mmq'],
             r['ptc_exc'], [int(x) for x in r['cnt']], r['gap0'], r['gap1'],
             'KEEP' if ok else 'DROP', '' if ok else ' -- ' + why))
    if ok:
        kept[r['arm']].append(r)

print()
for arm in ('abort', 'hold'):
    xs = [r['delay'] for r in kept[arm]]
    print('%-6s kept n=%d  WORST %.1f  median %.1f  best %.1f   clips %s'
          % (arm, len(xs), max(xs), st.median(xs), min(xs),
             ','.join(r['clip'] for r in kept[arm])))
    if len(xs) > 6:
        first6 = xs[:6]
        print('       first six in run order: n=6 worst %.1f median %.1f best %.1f'
              % (max(first6), st.median(first6), min(first6)))

ab = [r['delay'] for r in kept['abort']]
ho = [r['delay'] for r in kept['hold']]
ca = st.median(kept_base)
print('\nAGAINST F.3 AND THE BOUND')
print('  F.3 pixel worst 2539.8 -> abort worst %.1f   saved %.1f ms' % (max(ab), 2539.8 - max(ab)))
print('  F.3 pixel p50   1767.0 -> abort p50   %.1f   saved %.1f ms' % (st.median(ab), 1767.0 - st.median(ab)))
print('  bound 1000 ms: abort worst is %+.1f ms over; every abort row over? %s'
      % (max(ab) - 1000.0, all(x > 1000 for x in ab)))
print('  bound 1000 ms: hold worst %.1f is %+.1f ms UNDER; every hold row under? %s'
      % (max(ho), 1000.0 - max(ho), all(x < 1000 for x in ho)))
print('  hold arm vs clear air (this box, today, kept baselines): %.1f vs %.1f = %+.1f ms'
      % (st.median(ho), ca, st.median(ho) - ca))
print('  hold arm vs F.3 clear air 511.5: %+.1f ms' % (st.median(ho) - 511.5))

print('\nTHE FIRST CHUNK, WHICH IS WHAT THIS ARM PRICES')
print('  probe_delay = (chunk-1 end) - 0.30 s + (the probe\'s own post-chunk cost)')
print('  lower bracket  T1 >= delay + 300 - clear_air   (probe pays its whole')
print('                 clear-air path after the chunk)')
print('  upper bracket  T1 <= delay + 300               (probe pays nothing after)')
for name, v in (('worst', max(ab)), ('median', st.median(ab)), ('best', min(ab))):
    print('    %-6s delay %7.1f -> T1 in [%.0f, %.0f] ms' % (name, v, v + 300 - ca, v + 300))
print('  F.2 total pixel prefill 1547.2 ms; chunk 1 is 1600 of 2296 tokens = 69.7 %%')
print('  1547.2 x 0.697 = %.1f ms of arithmetic, for comparison only' % (1547.2 * 0.697))
