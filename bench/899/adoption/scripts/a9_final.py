# 899 adoption, step 9 (local): the per-day table planning asked for.
import json, collections, sys
R = json.load(open(sys.argv[1]))['rows']; O = json.load(open(sys.argv[2]))
def g(r):
    if r['outcome'] == 'adopted': return 'kept'
    if r['differs'] == 'base_not_taken': return 'other_listen'
    if r['differs'] == 'late_tail':
        return 'tail_memory' if r['late']['memory'] == 'in_first' else 'tail_riding'
    return 'rest'
cols = ['kept', 'tail_memory', 'tail_riding', 'other_listen', 'rest']
print('day\tturns\t' + '\t'.join(cols) + '\tkept%\t| other_listen also with non-empty tail\tany non-empty tail kept')
for d in sorted({r['ts'][:10] for r in R}):
    rs = [r for r in R if r['ts'][:10] == d]; c = collections.Counter(g(r) for r in rs)
    ol_tail = sum(1 for r in rs if g(r) == 'other_listen' and r['late']['tail_tokens'])
    kt = sum(1 for r in rs if g(r) == 'kept' and r['late']['tail_tokens'])
    print(f"{d}\t{len(rs)}\t" + '\t'.join(str(c[k]) for k in cols) + f"\t{100*c['kept']//len(rs)}\t| {ol_tail}\t{kt}")
print('rest:', collections.Counter(f"{r['differs'] or r['cause']}" for r in R if g(r) == 'rest'))
