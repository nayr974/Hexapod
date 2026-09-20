#!/usr/bin/env python3
"""Task 53 F.3 step (3): every row, the keep rule applied, worst against worst.

The statistic that leads is the WORST, in each arm, against Ryan's one-second
bound.  A median collision is not what he feels.
"""
import json, statistics as st, sys

J = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'F3-raw.json'))
PROBE_CACHED = 19200


def med(v):
    return st.median(v)


# ---------------------------------------------------------------- baseline
print('=== BASELINE: the probe alone, clear air ===')
bkeep, bdrop = [], {}
print('%2s %10s %8s %8s %7s %9s %8s %8s %s'
      % ('i', 'delay_ms', 'prompt', 'cached', 'unc', 'prefill', 'queue', 'ptc', 'cnt'))
for r in J['baseline']:
    why = []
    cd = r['count_deltas']
    if any(cd[k] != 1 for k in cd):
        why.append('count delta != 1 (%s) -- another request finished in this window'
                   % {k: cd[k] for k in cd})
    if r['ttft_n_delta'] != 1:
        why.append('ttft_count delta %s != 1' % r['ttft_n_delta'])
    if r['ptc_counter_delta'] != (r['cached_tokens'] or 0):
        why.append('prompt_tokens_cached counter %d != own usage cached %s'
                   % (r['ptc_counter_delta'], r['cached_tokens']))
    if r['intruding_turn']:
        why.append('intruding turn: %s' % r['intruding_turn'])
    if r['err'] or r['status'] != 200:
        why.append('err %s status %s' % (r['err'], r['status']))
    r['KEEP'] = not why
    if why:
        bdrop[r['i']] = why
    print('%2d %10.1f %8s %8s %7s %9.1f %8.1f %8d %s %s'
          % (r['i'], r['probe_delay_ms'], r['prompt_tokens'], r['cached_tokens'],
             r['uncached'], r['prefill_ms'], r['queue_ms'], r['ptc_counter_delta'],
             tuple(cd[k] for k in ('q_cnt', 'i_cnt', 'p_cnt')),
             '' if r['KEEP'] else 'DROP'))
    if r['KEEP']:
        bkeep.append(r)
print('dropped:', {k: '; '.join(v) for k, v in bdrop.items()} or 'none')
B = [r['probe_delay_ms'] for r in bkeep]
print('CLEAR AIR n=%d  median %.1f ms  min %.1f  WORST %.1f ms'
      % (len(B), med(B), min(B), max(B)))

# ---------------------------------------------------------------- collision
rows = [r for r in J['rows'] if 'SKIPPED' not in r]
print('\n=== COLLISION: every row, every detector ===')
hdr = ('%2s %-6s %-12s %9s %9s %9s %9s %9s %5s %7s %7s %6s %5s %s'
       % ('i', 'arm', 'clip', 'probe_ms', 'load_ttft', 'send@', 'load1st@',
          'run>=1@', 'mmH/Q', 'ptc_exc', 'cachedL', 'cnt', 'wit', ''))
print(hdr)
print('-' * len(hdr))
drop, miss = {}, {}
for r in rows:
    why = []
    cd = r['count_deltas']
    if any(cd[k] != 2 for k in cd):
        why.append('count delta != 2 (%s) -- a third request finished in this window'
                   % {k: cd[k] for k in cd})
    if r['ttft_n_delta'] != 2:
        why.append('ttft_count delta %s != 2' % r['ttft_n_delta'])
    if r['ptc_excess'] not in (0, None) or r['ptc_excess'] is None:
        why.append('prompt_tokens_cached excess %s (counter %d, probe usage %s, '
                   'load is cold so excess must be 0)'
                   % (r['ptc_excess'], r['ptc_counter_delta'], r['probe_cached_tokens']))
    if r['load_cached_tokens']:
        why.append('load usage cached_tokens %s != 0 -- the describe was WARM'
                   % r['load_cached_tokens'])
    if r['arm'] == 'pixels' and r['mm_cache_queries'] != 1:
        why.append('mm_cache_queries %d != 1 (positive control: no video carried)'
                   % r['mm_cache_queries'])
    if r['mm_cache_hits'] != 0:
        why.append('mm_cache_hits %d != 0 -- the clip was WARM' % r['mm_cache_hits'])
    if r['arm'] == 'embeds' and r['mm_cache_queries'] != 0:
        why.append('mm_cache_queries %d != 0 on an embeds row' % r['mm_cache_queries'])
    if r['probe_cached_tokens'] != PROBE_CACHED:
        why.append('probe cached %s != %d -- not the registered probe shape'
                   % (r['probe_cached_tokens'], PROBE_CACHED))
    if r['intruding_turn']:
        why.append('intruding turn: %s' % r['intruding_turn'])
    if r['probe_err'] or r['load_err'] or r['probe_status'] != 200 or r['load_status'] != 200:
        why.append('err probe=%s load=%s status %s/%s'
                   % (r['probe_err'], r['load_err'], r['probe_status'], r['load_status']))
    r['KEEP'] = not why
    if why:
        drop[r['i']] = why
    if not r['collided_in_prefill']:
        miss[r['i']] = ('witness a (probe before load first token)=%s, '
                        'witness b (probe before running>=1)=%s'
                        % (r['witness_a_probe_before_load_first_token'],
                           r['witness_b_probe_before_running_ge_1']))
    print('%2d %-6s %-12s %9.1f %9s %9.3f %9s %9s %d/%d %7s %7s %6s %5s %s'
          % (r['i'], r['arm'], r['clip'], r['probe_delay_ms'], r['load_ttft_ms'],
             r['probe_send_off_s'], r['load_first_off_s'], r['first_running_off_s'],
             r['mm_cache_hits'], r['mm_cache_queries'], r['ptc_excess'],
             r['load_cached_tokens'],
             tuple(int(cd[k]) for k in ('q_cnt', 'i_cnt', 'p_cnt')),
             'ab'[:2] if r['collided_in_prefill'] else 'MISS',
             '' if r['KEEP'] else 'DROP'))

print('\n=== DROPPED (contaminated) ===')
for i, w in drop.items():
    print('  row %d: %s' % (i, '; '.join(w)))
if not drop:
    print('  none')
print('=== COLLISION WITNESSES FAILED (probe did not land in the prefill) ===')
for i, w in miss.items():
    print('  row %d: %s' % (i, w))
if not miss:
    print('  none -- all rows collided with the load prefill on both witnesses')

P = [r for r in rows if r['arm'] == 'pixels' and r['KEEP']]
E = [r for r in rows if r['arm'] == 'embeds' and r['KEEP']]
print('\nkept: pixels n=%d  embeds n=%d' % (len(P), len(E)))

pd = [r['probe_delay_ms'] for r in P]
ed = [r['probe_delay_ms'] for r in E]
base = med(B)

print('\n=== THE HEADLINE: PER-PROBE DELAY, WORST AGAINST WORST ===')
print('%-26s %12s %12s %12s' % ('', 'PIXELS', 'EMBEDS', 'P - E'))
print('%-26s %12d %12d %12s' % ('n kept', len(pd), len(ed), ''))
print('%-26s %12.1f %12.1f %12.1f' % ('WORST probe delay ms', max(pd), max(ed), max(pd) - max(ed)))
print('%-26s %12.1f %12.1f %12.1f' % ('median probe delay ms', med(pd), med(ed), med(pd) - med(ed)))
print('%-26s %12.1f %12.1f %12.1f' % ('best probe delay ms', min(pd), min(ed), min(pd) - min(ed)))
print('%-26s %12.1f %12.1f %12s' % ('clear-air median ms', base, base, ''))
print('%-26s %12.1f %12.1f %12.1f'
      % ('WORST over clear air ms', max(pd) - base, max(ed) - base,
         (max(pd) - base) - (max(ed) - base)))
print('\n=== MARGIN AGAINST RYAN ONE-SECOND BOUND (1000 ms) ===')
for nm, v in (('PIXELS', pd), ('EMBEDS', ed)):
    w = max(v)
    print('  %-7s worst %8.1f ms -> margin %+9.1f ms  (%s the bound); '
          'rows over 1000 ms: %d of %d'
          % (nm, w, 1000.0 - w, 'INSIDE' if w <= 1000 else 'OVER', sum(1 for x in v if x > 1000), len(v)))

print('\n=== SECOND LOOK: paired by clip, independent of the median ===')
pairs = []
for c in sorted(J['clips']):
    p = [r for r in P if r['clip'] == c]
    e = [r for r in E if r['clip'] == c]
    if p and e:
        d = p[0]['probe_delay_ms'] - e[0]['probe_delay_ms']
        pairs.append(d)
        print('  %-12s pixels %8.1f  embeds %8.1f  delta %+8.1f' % (c, p[0]['probe_delay_ms'], e[0]['probe_delay_ms'], d))
    else:
        print('  %-12s incomplete pair (a row was dropped)' % c)
if pairs:
    print('  paired probe-delay delta (P-E): median %+.1f  mean %+.1f  min %+.1f  max %+.1f (n=%d)'
          % (med(pairs), sum(pairs) / len(pairs), min(pairs), max(pairs), len(pairs)))

print('\n=== THE LOAD ITSELF (the describe, under collision) ===')
for nm, A in (('pixels', P), ('embeds', E)):
    lt = [r['load_ttft_ms'] for r in A]
    print('  %-7s load ttft: median %8.1f  worst %8.1f  n=%d' % (nm, med(lt), max(lt), len(lt)))
print('  (F.2 step (2), same bodies with NO collision: pixels ttft median 1703.7, '
      'embeds 1403.4; pixels prefill 1547.2 vs embeds 1347.7)')

print('\n=== THE REGISTERED PREDICTION ===')
print('  registered: WORST probe delay LARGER in PIXELS, gap of order 200 ms')
gap = max(pd) - max(ed)
print('  observed:   worst pixels %.1f ms, worst embeds %.1f ms, gap %+.1f ms' % (max(pd), max(ed), gap))
print('  direction:  %s' % ('HELD (worst is in PIXELS)' if gap > 0 else
                            'CONTRADICTED (worst landed in the EMBEDS arm)'))
print('  magnitude:  %.1f ms against a registered ~200 ms (%.2fx)' % (abs(gap), abs(gap) / 200.0))

print('\n=== PAYLOAD, for the limits section ===')
pb = med([r['load_req_bytes'] for r in P])
eb = med([r['load_req_bytes'] for r in E])
print('  load request bytes: pixels median %d, embeds median %d -> %.1fx' % (pb, eb, eb / pb))
print('  probe request bytes: %d' % rows[0]['probe_req_bytes'])
enc = [v['encode_seconds_serial'] for v in J['tower'].values()]
print('  tower forward (gx10-2, serial): median %.1f ms range %.1f-%.1f'
      % (med(enc) * 1000, min(enc) * 1000, max(enc) * 1000))

# ---------------------------------------------------------------------------
# SECOND LOOK II.  A decisive result on the first attempt is re-derived by a
# second route before it leaves the box.  The route here is not a statistic at
# all: it is the arrival TIME of the probe's first token against the load's.
print('\n=== SECOND LOOK II: WHERE the probe first token lands ===')
same = []
for r in rows:
    if not r['KEEP']:
        continue
    lhs = r['probe_send_off_s'] + r['probe_delay_ms'] / 1000.0
    d = (lhs - r['load_first_off_s']) * 1000.0
    same.append((r['i'], r['arm'], d))
    print('  %2d %-6s probe first token @%8.4f s, describe first token @%8.4f s, '
          'diff %+8.1f ms' % (r['i'], r['arm'], lhs, r['load_first_off_s'], d))
tight = [d for _, _, d in same if abs(d) < 5]
print('  %d of %d rows: the probe first token lands in the SAME output batch as the '
      'describe (|diff| < 5 ms; observed |diff| <= %.1f ms).'
      % (len(tight), len(same), max(abs(d) for d in tight)))
late = [(i, a, d) for i, a, d in same if abs(d) >= 5]
for i, a, d in late:
    print('  row %d (%s) is the exception: +%.1f ms, one extra scheduler step.' % (i, a, d))
print('  MECHANISM: the priority-0 probe is NOT co-scheduled with the describe prefill.')
print('  It waits for that prefill to finish and is prefilled in the step that emits')
print('  the describe first token.  So probe_delay == describe_TTFT - lead, and the')
print('  arms differ by exactly the amount the describe TTFT differs.')

print('\n=== SENSITIVITY: the worst row is the FIRST collision trial of the run ===')
pt = [(r['i'], r['probe_delay_ms']) for r in P]
et = [(r['i'], r['probe_delay_ms']) for r in E]
print('  pixels in time order:', ' '.join('r%d=%.0f' % t for t in pt))
print('  embeds in time order:', ' '.join('r%d=%.0f' % t for t in et))
p2 = [v for i, v in pt if i != pt[0][0]]
e2 = [v for i, v in et if i != et[0][0]]
print('  dropping each arm first trial: pixels worst %.1f, embeds worst %.1f, gap %+.1f ms'
      % (max(p2), max(e2), max(p2) - max(e2)))
print('  (reported for sensitivity only -- row %d is kept: every detector reads clean '
      'on it.)' % pt[0][0])
