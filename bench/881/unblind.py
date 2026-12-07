"""881: unblind the judge's verdicts with the keys. Usage: python3 -I unblind.py <bench881-dir>
-> counts, ten worst per arm (verbatim), house words per arm."""
import json, os, sys, collections as C
D = sys.argv[1]
J = lambda *p: json.load(open(os.path.join(D, *p)))
items = {i['id']: i for i in J('judge', 'blind_items.json')}
key = J('keys', 'blind_key.json')
ver = {v['id']: v for v in J('judge', 'blind_verdicts.json')}
assert set(ver) == set(items), (len(ver), len(items))
cnt = C.Counter(); wrong = {'A': [], 'B': []}; rows = []
for iid, v in ver.items():
    k, it = key[iid], items[iid]
    t = {'A': it[k['X']=='A' and 'X' or 'Y'], 'B': it[k['X']=='B' and 'X' or 'Y']}
    lab = {'X': k['X'] + ' right', 'Y': k['Y'] + ' right'}.get(v['verdict'], v['verdict'])
    cnt[lab] += 1
    rows.append({'id': iid, 'file': k['file'], 'seconds': it['seconds'], 'A': t['A'], 'B': t['B'],
                 'verdict': lab, 'severity': v.get('severity'), 'reason': v.get('reason'),
                 'his_next_turn': it.get('his_next_turn'), 'robot_reply': it.get('robot_reply')})
    for arm, other in (('A', 'B'), ('B', 'A')):
        if lab in (other + ' right', 'both_wrong'):
            wrong[arm].append(rows[-1])
print('blind verdicts', dict(cnt), 'n', len(ver))
for arm in ('A', 'B'):
    w = sorted(wrong[arm], key=lambda r: (-(r['severity'] or 0), r['verdict'] == 'both_wrong', -r['seconds']))
    print(f"\n## ten worst, arm {arm} (wrong in {len(w)}: other right {sum(r['verdict'] != 'both_wrong' for r in w)}, both wrong {sum(r['verdict']=='both_wrong' for r in w)})")
    for r in w[:10]:
        print(f"{r['id']} sev{r['severity']} {r['seconds']}s [{r['verdict']}] A: {r['A']!r} | B: {r['B']!r} | next: {(r['his_next_turn'] or '')[:60]!r}")
json.dump(rows, open(os.path.join(D, 'analysis', 'blind_unblinded.json'), 'w'), indent=0)
hi = {i['id']: i for i in J('judge', 'house_items.json')}
hk = J('keys', 'house_key.json')
hv = {v['id']: v for v in J('judge', 'house_verdicts.json')}
assert set(hv) == set(hi)
hc = C.defaultdict(C.Counter); hrows = []
for iid, v in hv.items():
    k = hk[iid]
    for slot in ('X', 'Y'):
        hc[(k['word'], k[slot])][v[slot]] += 1
        hc[('ALL', k[slot])][v[slot]] += 1
    hrows.append({'id': iid, 'file': k['file'], 'word': k['word'], 'A': hi[iid][k['X']=='A' and 'X' or 'Y'],
                  'B': hi[iid][k['X']=='B' and 'X' or 'Y'], 'A_v': v[[s for s in 'XY' if k[s]=='A'][0]],
                  'B_v': v[[s for s in 'XY' if k[s]=='B'][0]], 'reason': v.get('reason')})
print('\n## house words (word, arm): right/wrong/cannot_tell')
for k in sorted(hc): print(k, dict(hc[k]))
json.dump(hrows, open(os.path.join(D, 'analysis', 'house_unblinded.json'), 'w'), indent=0)
