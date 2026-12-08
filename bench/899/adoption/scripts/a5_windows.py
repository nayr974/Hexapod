# 899 adoption, step 5 (local): kept/discarded by differing part per landing window.
# A landing's window opens at the first brain_started row after its commit time (its deploy).
import json, collections, sys, bisect
D = json.load(open(sys.argv[1])); rows = D['rows']; boots = sorted(D['boots'])
L = [('751b', '2026-12-04T17:37:30'), ('793', '2026-12-04T22:20:49'), ('798', '2026-12-05T01:52:06'),
     ('799', '2026-12-05T02:44:58'), ('799b', '2026-12-05T03:25:51'), ('799c', '2026-12-05T07:43:48'),
     ('842', '2026-12-06T07:33:32'), ('866', '2026-12-07T08:08:05'), ('876', '2026-12-07T17:32:15'), ('877', '2026-12-07T17:48:11'),
     ('888', '2026-12-08T03:45:17'), ('896', '2026-12-08T13:58:19'), ('897', '2026-12-08T16:53:00')]
def deploy(t):
    i = bisect.bisect_right(boots, t); return boots[i] if i < len(boots) else None
W = [('start', '2026-12-01T00:00:00')] + [(n, deploy(t)) for n, t in L]
for n, t in W: print(f'{n:6s} deploy {t}')
def part(r):
    if r['outcome'] == 'adopted': return 'KEPT'
    if r['cause'] != 'prompt_differs': return 'other'
    return r['differs']
print('\nwindow(after)\tturns\tKEPT\tlate_tail\tbase_not_taken\tspeaker_label\tother\t| tail non-empty\twarm memory in 1st req')
starts = [t for _, t in W]
for i, (n, t) in enumerate(W):
    end = W[i + 1][1] if i + 1 < len(W) else '9999'
    rs = [r for r in rows if t <= r['ts'] < end]
    c = collections.Counter(part(r) for r in rs)
    oth = sum(v for k, v in c.items() if k not in ('KEPT', 'late_tail', 'base_not_taken', 'speaker_label'))
    ne = sum(1 for r in rs if r['late'] and r['late']['tail_tokens'])
    wm = sum(1 for r in rs if r['late'] and r['late']['memory'] == 'in_first')
    print(f"{n}\t{len(rs)}\t{c['KEPT']}\t{c['late_tail']}\t{c['base_not_taken']}\t{c['speaker_label']}\t{oth}\t| {ne}\t{wm}")
first = min((r['ts'] for r in rows if r['late'] and r['late']['memory'] == 'in_first'), default=None)
print('\nfirst turn with warm memory in its first request:', first)
print('base_not_taken by hour on 12-04/05:', collections.Counter(r['ts'][:13] for r in rows if part(r) == 'base_not_taken' and r['ts'] < '2026-12-05T12'))
print('tail non-empty and KEPT, all days:', sum(1 for r in rows if r['outcome']=='adopted' and r['late'] and r['late']['tail_tokens']))
print('tail empty and discarded prompt_differs, by differs:', collections.Counter(f"{r['differs']}/{r['block']}" for r in rows if r['outcome']!='adopted' and r['cause']=='prompt_differs' and r['late'] and not r['late']['tail_tokens']))
print('no late row:', collections.Counter(part(r) for r in rows if r['late'] is None))
