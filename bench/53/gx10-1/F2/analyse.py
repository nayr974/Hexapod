#!/usr/bin/env python3
"""Task 53 F.2: the table, the keep rule applied, and the headline."""
import json, statistics as st
j = json.load(open('F2-raw.json'))
rows = [r for r in j['rows'] if 'SKIPPED' not in r]

def med(v): return st.median(v)

print('=== EVERY ROW, EVERY COLUMN ===')
hdr = ('i  arm    clip      prefill   decode  infer     ttft   adm    queue  mmH/Q '
       'ptc_ctr cached mmtok ct  cnt(q,i,p)')
print(hdr); print('-' * len(hdr))
drop = {}
for r in rows:
    cd = r['count_deltas']
    keep = True; why = []
    if r['admission_ms'] < 0:
        keep = False; why.append('negative admission (per-request delta caught another request)')
    if r['arm'] == 'pixels' and r['mm_cache_queries'] != 1:
        keep = False; why.append('mm_cache_queries != 1 (positive control: no video carried)')
    if r['arm'] == 'pixels' and r['mm_cache_hits'] != 0:
        keep = False; why.append('mm_cache_hits != 0 (warm)')
    if r['usage_cached_tokens']:
        keep = False; why.append('usage cached_tokens != 0 (prefix warm)')
    if r['prompt_tokens_cached_counter']:
        keep = False; why.append('prompt_tokens_cached counter moved (prefix warm)')
    if any(cd[k] != 1 for k in cd):
        keep = False; why.append('count delta != 1 (%s)' % cd)
    if r['intruding_turn']:
        keep = False; why.append('intruding turn: %s' % r['intruding_turn'])
    r['KEEP'] = keep
    if not keep: drop[r['i']] = why
    print('%2d %-6s %-9s %8.1f %8.1f %8.1f %8.1f %6.1f %7.4f %d/%d %6d %5s %5d %3d %s %s'
          % (r['i'], r['arm'], r['clip'], r['prefill_ms'], r['decode_ms'],
             r['inference_ms'], r['ttft_ms'], r['admission_ms'], r['queue_ms'],
             r['mm_cache_hits'], r['mm_cache_queries'], r['prompt_tokens_cached_counter'],
             r['usage_cached_tokens'], (r['multimodal_tokens'] or {}).get('video'),
             r['completion_tokens'], tuple(cd[k] for k in ('q_cnt','i_cnt','p_cnt')),
             '' if keep else 'DROP'))

print('\n=== DROPPED ===')
for i, why in drop.items(): print('  row %d: %s' % (i, '; '.join(why)))
if not drop: print('  none')

P = [r for r in rows if r['arm'] == 'pixels' and r['KEEP']]
E = [r for r in rows if r['arm'] == 'embeds' and r['KEEP']]
print('\nkept: pixels n=%d  embeds n=%d' % (len(P), len(E)))

print('\n=== MEDIANS (kept rows) ===')
print('%-22s %10s %10s %10s' % ('column', 'pixels', 'embeds', 'delta(P-E)'))
for lab, k in [('prefill_ms  HEADLINE','prefill_ms'), ('decode_ms  (separate)','decode_ms'),
               ('inference_ms','inference_ms'), ('ttft_ms','ttft_ms'),
               ('admission_ms','admission_ms'), ('queue_ms','queue_ms'),
               ('client_total_ms','client_total_ms'), ('completion_tokens','completion_tokens')]:
    a, b = med([r[k] for r in P]), med([r[k] for r in E])
    print('%-22s %10.2f %10.2f %10.2f' % (lab, a, b, a - b))

print('\n=== SECOND LOOK: paired by clip, independent of the median ===')
pairs = []
for c in sorted(j['clips']):
    p = [r for r in P if r['clip'] == c]; e = [r for r in E if r['clip'] == c]
    if p and e:
        d = p[0]['prefill_ms'] - e[0]['prefill_ms']; pairs.append(d)
        print('  %-9s pixels %8.1f  embeds %8.1f  delta %7.1f' % (c, p[0]['prefill_ms'], e[0]['prefill_ms'], d))
    else:
        print('  %-9s incomplete pair (dropped row)' % c)
print('  paired prefill delta: median %.1f  mean %.1f  min %.1f  max %.1f (n=%d)'
      % (med(pairs), sum(pairs)/len(pairs), min(pairs), max(pairs), len(pairs)))

print('\n=== IS THE DECODE DIFFERENCE A TRANSPORT EFFECT OR A TOKEN-COUNT EFFECT? ===')
for r in sorted(rows, key=lambda x: x['completion_tokens']):
    if r['KEEP']:
        print('  %-6s ct=%2d decode %8.1f  -> %5.2f ms/token'
              % (r['arm'], r['completion_tokens'], r['decode_ms'],
                 r['decode_ms'] / r['completion_tokens']))
pm = [r['decode_ms']/r['completion_tokens'] for r in P]
em = [r['decode_ms']/r['completion_tokens'] for r in E]
print('  ms/token  pixels median %.2f   embeds median %.2f   delta %.2f'
      % (med(pm), med(em), med(pm) - med(em)))

print('\n=== CORROBORATION ===')
enc = [v['encode_seconds_serial'] for v in j['tower'].values()]
print('  tower forward (Tier A tower, serial, gx10-2 GPU): median %.1f ms  range %.1f-%.1f'
      % (med(enc)*1000, min(enc)*1000, max(enc)*1000))
print('  measured prefill delta (this box):                median %.1f ms' % med(pairs))
print('  difference: %.1f ms' % (med(pairs) - med(enc)*1000))
