"""Task 55 C.4 -- the two tables, from C4-raw.json. Dropped rows are printed
with the detector that dropped them; nothing is averaged over a dropped row."""
import json, statistics, sys

R = json.load(open('/home/ryan/Repos/Hexapod/bench/55/gx10-1/C/C4-raw.json'))
rows = R['rows']


def p(x):
    return '-' if x is None else x


print('run %s -> %s   engine %s  model %s' % (R['utc_start'], R.get('utc_end'), R['base'], R['model']))
print()
print('=== ARM 1: TTFT, results 49 Part D probe shape (priority 0, thinking off,')
print('    max_tokens 512, 9 tools, streamed).  COLD/WARM IS READ OFF THE ENGINE:')
print('    hit_frac = prefix_cache_hits delta / prefix_cache_queries delta.')
print()
h = ('slot att  prefix  ttft_ms  prompt_tok  pcq     pch     hit_frac  '
     'p_sum_ms  q_sum_ms  drafts  acc/draft  CLEAN  dropped_by')
print(h); print('-' * len(h))
for r in rows:
    if r['arm'] != 'ttft':
        continue
    d = r.get('delta', {})
    u = r.get('usage') or {}
    bad = [k for k, v in (r.get('detectors') or {}).items() if not v]
    print('%4s %3s  %-6s %8s  %10s  %-6.0f  %-6.0f  %-8s  %8s  %8s  %6s  %9s  %-5s  %s' % (
        r.get('slot'), r.get('attempt'), r['prefix'], p(r.get('ttft_ms')),
        p(u.get('prompt_tokens')), d.get('pcq', 0), d.get('pch', 0),
        p(r.get('prefix_hit_frac')),
        round(d.get('p_sum', 0) * 1000, 1), round(d.get('q_sum', 0) * 1000, 1),
        d.get('sd_drafts', 0),
        p((r.get('mtp') or {}).get('acceptance_rate_tokens')),
        r.get('CLEAN'), ','.join(bad) or '-'))
print()
for pref in ('WARM', 'COLD'):
    v = [r['ttft_ms'] for r in rows
         if r['arm'] == 'ttft' and r['prefix'] == pref and r.get('CLEAN')]
    if v:
        print('  %s prefix, n=%d clean:  median %.1f ms   min %.1f   max %.1f' % (
            pref, len(v), statistics.median(v), min(v), max(v)))
print()
print('=== ARM 2: decode tokens per second.  ONE fixed prompt, same text every')
print('    trial, temperature 0.  RATE IS OVER THE DECODE PHASE ONLY:')
print('    (completion_tokens - 1) / (last_delta - first_delta).')
print()
h2 = ('slot att  tokens  ttft_ms  decode_s  tok/s   naive_tok/s  wall_ms  finish   '
      'drafts  draft_tok  acc_tok  acc_rate  mean_len  CLEAN  dropped_by')
print(h2); print('-' * len(h2))
for r in rows:
    if r['arm'] != 'decode':
        continue
    m = r.get('mtp') or {}
    d = r.get('delta', {})
    bad = [k for k, v in (r.get('detectors') or {}).items() if not v]
    print('%4s %3s  %6s  %7s  %8s  %6s  %11s  %7s  %-7s  %6s  %9s  %7s  %8s  %8s  %-5s  %s' % (
        r.get('slot'), r.get('attempt'), p(r.get('completion_tokens')),
        p(r.get('ttft_ms')), p(r.get('decode_window_s')), p(r.get('decode_tok_per_s')),
        p(r.get('naive_tok_per_s_over_wall')), p(r.get('total_ms')),
        p(r.get('finish_reason')), d.get('sd_drafts', 0), d.get('sd_draft_tok', 0),
        d.get('sd_acc_tok', 0), p(m.get('acceptance_rate_tokens')),
        p(m.get('mean_accepted_len')), r.get('CLEAN'), ','.join(bad) or '-'))
print()
v = [r['decode_tok_per_s'] for r in rows if r['arm'] == 'decode' and r.get('CLEAN')]
if v:
    print('  decode, n=%d clean:  median %.2f tok/s   min %.2f   max %.2f' % (
        len(v), statistics.median(v), min(v), max(v)))
print()
print('=== MTP acceptance, pooled over CLEAN rows only ===')
for arm in ('ttft', 'decode'):
    dr = sum(r['delta']['sd_drafts'] for r in rows if r['arm'] == arm and r.get('CLEAN'))
    dt = sum(r['delta']['sd_draft_tok'] for r in rows if r['arm'] == arm and r.get('CLEAN'))
    ac = sum(r['delta']['sd_acc_tok'] for r in rows if r['arm'] == arm and r.get('CLEAN'))
    pos = {}
    for r in rows:
        if r['arm'] == arm and r.get('CLEAN'):
            for k, x in r['delta']['sd_pos'].items():
                pos[k] = pos.get(k, 0) + x
    if dr:
        print('  %-7s drafts %.0f  draft_tokens %.0f  accepted %.0f  '
              'acceptance %.1f%%  mean accepted length %.3f of %d' % (
                  arm, dr, dt, ac, 100 * ac / dt, 1 + ac / dr, 1 + dt / dr))
        for k in sorted(pos):
            print('          position %s: %.0f of %.0f drafts accepted = %.1f%%'
                  % (k, pos[k], dr, 100 * pos[k] / dr))
