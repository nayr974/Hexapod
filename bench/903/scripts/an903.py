"""903 analysis of run903.json (numbers only). Prints the tables for results."""
import json, sys, collections as C
D = json.load(open(sys.argv[1])); meta = D['meta']
# populations as finally defined (q903_pop2.json: next-onset from the next clip, not the buffer re-arm)
POP = {p['id']: p for p in json.load(open(sys.argv[2]))}
rows = []
for r in D['rows']:
    if r['id'] in POP: r.update({k: POP[r['id']][k] for k in ('pop', 'why', 'gap_s')}); rows.append(r)
print('pop2 rows', len(POP), 'scored', len(rows), 'not scored (not copied / rotated / RMS fit >= 0.05)', len(POP) - len(rows))
def grp(r):
    if r['pop'] == 'FINISHED': return 'FINISHED'
    if r['pop'] == 'CONTINUED': return 'CONTINUED'
    return 'CONT_X addressed' if ('admitted' in r['why'] or 'merged' in r['why']) else 'CONT_X overheard/none'
G = C.defaultdict(list)
for r in rows: G[grp(r)].append(r)
q = lambda L, f: None if not L else sorted(L)[min(len(L) - 1, int(f * len(L)))]
print('meta', json.dumps(meta))
sv = [r['silero_vs_recorded'] for r in rows if 'silero_vs_recorded' in r]
print(f"silero (fresh state, live grid) vs recorded 32 pre-commit probs: mean|diff| p50 {q(sv,.5)} p90 {q(sv,.9)} n {len(sv)}")
print('n per group', {k: len(v) for k, v in G.items()}, 'by why', dict(C.Counter((r['pop'], r['why']) for r in rows)))
for k in ('CONTINUED', 'CONT_X addressed'):
    g = [r['gap_s'] for r in G[k] if r['gap_s'] is not None]
    print(f"  {k}: next onset after commit s p10/p50/p90 {q(g,.1)} {q(g,.5)} {q(g,.9)}; <0.5 {sum(x<0.5 for x in g)} <1 {sum(x<1 for x in g)} <2 {sum(x<2 for x in g)} of {len(g)}")
print('\n## called finished (p > th) at each cut')
for th in (0.5, 0.7, 0.9):
    print(f"th {th}")
    for k in ('FINISHED', 'CONTINUED', 'CONT_X addressed', 'CONT_X overheard/none'):
        L = G[k]; out = []
        for c in ('p_200', 'p_300', 'p_commit'):
            v = [r[c] for r in L if r.get(c) is not None]
            out.append(f"{c[2:]:>6s} {sum(x > th for x in v):3d}/{len(v):3d} {100*sum(x > th for x in v)/max(1,len(v)):5.1f}%")
        print(f"  {k:22s}", ' | '.join(out))
for k in ('FINISHED', 'CONTINUED', 'CONT_X addressed'):
    print(f"  prob p10/p50/p90 {k}:", {c: (q([r[c] for r in G[k] if r.get(c) is not None], .1), q([r[c] for r in G[k] if r.get(c) is not None], .5), q([r[c] for r in G[k] if r.get(c) is not None], .9)) for c in ('p_200', 'p_300', 'p_commit')})
print('\n## internal pauses (Silero run 224..480 ms inside the turn, he resumed before 512) -- todays rule never commits there')
for k in ('FINISHED', 'CONTINUED', 'CONT_X addressed'):
    L = G[k]; ip = [d for r in L for d in r['internal']]
    print(f"  {k}: turns {len(L)}, with >=1 such pause {sum(bool(r['internal']) for r in L)}, pauses {len(ip)} (>=320 ms {sum('p_300' in d for d in ip)}); "
          f"called finished at 200: {sum(d['p_200']>0.5 for d in ip)}, at 300: {sum(d.get('p_300',0)>0.5 for d in ip)}")
print('\n## rule: commit at C ms of silence if model p > th, else hold to 512 (today). Addressed turns.')
def sim(L, cut, th, hold=None):
    saved = []; prem_rule = prem_today = 0; avoided = 0; extra = []
    for r in L:
        cont = r['pop'] != 'FINISHED'; prem_today += cont
        inner = any(d.get('p_%d' % cut, 0) > th for d in r['internal'] if ('p_%d' % cut) in d)
        if inner: prem_rule += 1; saved.append(None); continue
        p = r.get('p_%d' % cut)
        if p is not None and p > th:
            prem_rule += cont; saved.append(512 - (cut - 0) - 0 if False else (512 - cut)); continue
        # held to 512; optional longer hold when the model says unfinished at the commit point
        if hold and r['p_commit'] <= th:
            if cont and r['gap_s'] is not None and r['gap_s'] < (hold - 512) / 1000: avoided += 1; saved.append(0); continue
            extra.append(hold - 512); saved.append(-(hold - 512)); prem_rule += cont; continue
        prem_rule += cont; saved.append(0)
    s = [x for x in saved if x is not None]
    return len(L), prem_today, prem_rule, avoided, sum(s) / max(1, len(L)), sum(x > 0 for x in s), sum(saved.count(None) for _ in [0]), len(extra)
for k in (('FINISHED',), ('CONTINUED',), ('FINISHED', 'CONTINUED'), ('FINISHED', 'CONTINUED', 'CONT_X addressed')):
    L = [r for g in k for r in G[g]]
    for cut in (200, 300):
        for th in (0.5, 0.7, 0.9):
            n, pt, pr, av, ms, sooner, inner, _ = sim(L, cut, th)
            print(f"  {'+'.join(k):38s} C {cut} th {th}: n {n}; premature today {pt}, rule {pr} (of which new inside-pause {inner}); sooner on {sooner}, mean saved {ms:.0f} ms/turn")
print('\n## hold longer (to H after speech end) when the model says unfinished at the 512 commit point, th 0.5')
for H in (1000, 1500, 2000, 2512):
    for k in (('FINISHED', 'CONTINUED'), ('FINISHED', 'CONTINUED', 'CONT_X addressed')):
        L = [r for g in k for r in G[g]]
        n, pt, pr, av, ms, sooner, inner, nx = sim(L, 200, 0.5, hold=H)
        nf = sum(1 for r in L if r['pop'] == 'FINISHED' and r['p_commit'] <= 0.5)
        print(f"  H {H} {'+'.join(k):38s} (with C 200): premature today {pt}, rule {pr}, avoided by the hold {av}; finished turns held longer {nf}; mean saved {ms:.0f} ms/turn")
print('\n## separation (ROC AUC, FINISHED vs each continued group; 0.5 = chance)')
def auc(a, b):
    w = sum((x > y) + 0.5 * (x == y) for x in a for y in b); return round(w / (len(a) * len(b)), 3)
for k in ('CONTINUED', 'CONT_X addressed', 'CONT_X overheard/none'):
    print(f"  {k:22s}", {c: auc([r[c] for r in G['FINISHED'] if r.get(c) is not None], [r[c] for r in G[k] if r.get(c) is not None]) for c in ('p_200', 'p_300', 'p_commit')})
