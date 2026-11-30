import json, sys, statistics as st, re
rows = [json.loads(l) for l in open(sys.argv[1])]
def pct(v, p): v = sorted(v); return v[min(len(v)-1, int(round(p/100*(len(v)-1))))]
for tag in ('v2', 'v3'):
    ms = [r[f'{tag}_ms'] for r in rows if r[f'{tag}_err'] is None]
    err = sum(1 for r in rows if r[f'{tag}_err'])
    print(tag, 'n', len(ms), 'err', err, 'within250', sum(m <= 250 for m in ms), f'{sum(m<=250 for m in ms)/len(rows):.4f}',
          'p50', pct(ms,50), 'p95', pct(ms,95), 'p99', pct(ms,99), 'max', max(ms), 'empty', sum(1 for r in rows if r[f'{tag}_err'] is None and not (r[f'{tag}_text'] or '').strip()),
          'non_latin', sum(1 for r in rows if r[f'{tag}_non_latin']))
print('audio_s p50/p95/max', pct([r['audio_s'] for r in rows],50), pct([r['audio_s'] for r in rows],95), max(r['audio_s'] for r in rows))
over = [(r['clip'], r['audio_s'], r['v2_ms'], r['v3_ms']) for r in rows if r['v2_ms']>250 or r['v3_ms']>250]
print('over 250:', over)
norm = lambda s: re.sub(r'[^\w ]', '', (s or '').lower()).split()
has_fl = [r for r in rows if 'first_listen' in r]
print('joined first listen', len(has_fl), 'len ok', sum(r['first_listen_len_ok'] for r in has_fl))
print('joined stored', sum('stored_text' in r for r in rows), 'len ok', sum(r.get('stored_len_ok', False) for r in rows))
both = [r for r in rows if r['v2_err'] is None and r['v3_err'] is None]
print('v2==v3 exact', sum(r['v2_text']==r['v3_text'] for r in both), 'normalised', sum(norm(r['v2_text'])==norm(r['v3_text']) for r in both), 'of', len(both))
fl = [r for r in both if 'first_listen' in r]
for tag in ('v2','v3'):
    print(tag, 'differs from first listen (normalised, the gateway rule strip().lower())', sum((r[f'{tag}_text'] or '').strip().lower() != (r['first_listen'] or '').strip().lower() for r in fl), 'of', len(fl),
          '| word-normalised', sum(norm(r[f'{tag}_text']) != norm(r['first_listen']) for r in fl))
# bench v3 vs live stored v3
sp = [r for r in both if r.get('live_stt_source')=='second_pass' and 'stored_text' in r]
print('bench v3 == live stored v3', sum(r['v3_text']==r['stored_text'] for r in sp), 'of', len(sp))
