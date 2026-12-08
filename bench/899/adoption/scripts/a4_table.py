# 899 adoption, step 4 (local): per-day table, discard by differing part, late-tail content, memory field.
import json, collections, sys
D = json.load(open(sys.argv[1])); rows = D['rows']
def part(r):
    if r['outcome'] == 'adopted': return 'KEPT'
    if r['cause'] != 'prompt_differs': return 'other:' + str(r['cause'])
    return f"{r['differs']}/{r['block']}"
day = collections.defaultdict(collections.Counter)
for r in rows: day[r['ts'][:10]][part(r)] += 1
cols = sorted({k for c in day.values() for k in c}, key=lambda k: (k != 'KEPT', -sum(c[k] for c in day.values())))
print('day\t' + '\t'.join(cols))
for d in sorted(day): print(d + '\t' + '\t'.join(str(day[d][k]) for k in cols))
print()
# late tail content on each outcome
def tailkind(r):
    l = r['late']
    if l is None: return 'no_late_row'
    if not l['tail_tokens']: return 'tail_empty'
    k = []
    if l['memory'] == 'in_first': k.append('warm_memory')
    if l['riding']: k.append('riding')
    if l['in_flight_line']: k.append('inflight_line')
    k += [x for x in l['in_tail'] if not x.startswith('memory/warm')]
    return '+'.join(sorted(set(k))) or 'tail_other'
for grp in ('KEPT', 'late_tail/room', 'late_tail/late_context', 'base_not_taken/room'):
    c = collections.Counter(tailkind(r) for r in rows if part(r) == grp)
    print(grp, sum(c.values()), c.most_common(8))
print()
c = collections.Counter((r['ts'][:10], part(r).split('/')[0], tailkind(r) == 'tail_empty') for r in rows)
print('per day: late_tail discards whose tail had warm memory in the first request')
for d in sorted(day):
    lt = [r for r in rows if r['ts'][:10] == d and part(r).startswith('late_tail')]
    wm = sum(1 for r in lt if r['late'] and r['late']['memory'] == 'in_first')
    kept_tail = sum(1 for r in rows if r['ts'][:10] == d and r['outcome'] == 'adopted' and r['late'] and r['late']['tail_tokens'])
    allm = sum(1 for r in rows if r['ts'][:10] == d and r['late'] and r['late']['memory'] == 'in_first')
    print(d, 'late_tail discards', len(lt), 'with warm memory in first request', wm, '| kept with non-empty tail', kept_tail, '| turns with memory in first request', allm)
print(collections.Counter(tuple(r['legs'] or ()) for r in rows if part(r).startswith('base_not')).most_common(3))
print('recall_reused on kept:', collections.Counter(r['recall_reused'] for r in rows if r['outcome']=='adopted'))
print('sessions:', collections.Counter(r['session'] for r in rows))
