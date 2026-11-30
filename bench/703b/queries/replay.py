# 703 B: replay 700's 799 subconscious pushes (with its inner-life, exchange and
# arrival pushes) through this tree's mind.mood.push, OLD key against NEW.
# Usage: python3 replay.py <pull.json> <outdir>
#   (env: PYTHONPATH=brain/src:mind/src:body/src:perception/src, the live venv)
# OLD: cause "subconscious:<tag>", a filed duplicate pushes (700's 4a replay).
# NEW: cause subconscious.feel_cause + same_thing (703 (1)); a filed duplicate
#      refreshes its episode, no push (703 (2)).
import sys, json, re, collections, bisect, datetime
import mind.mood as M
import brain.mind_loop.subconscious as S
M.derive = lambda state, now, **k: state   # 700's replay: the lines are not read
src, out = sys.argv[1], sys.argv[2]
d = json.load(open(src))
T627 = '2026-11-25T12:25:23'; W1 = '2026-11-29T21:19:06'
def ep(ts): return datetime.datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp()
def day(t): return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%d')
DIR = M.EPISODE_DIRECTION
cited = {int(k): v for k, v in d['cited'].items()}
def whos(j):
    out = []
    for ci in j.get('cites') or []:
        if ci.get('table') != 'ledger': continue
        r = cited.get(ci['id'])
        if not r: continue
        b = r['j']; who = ''
        if b.get('event') == 'sev_event':
            a = b.get('actor') if isinstance(b.get('actor'), dict) else {}
            who = str(a.get('name') or '')
        elif str(b.get('event') or '').startswith('person.'):
            who = S._who_of(b)
        elif b.get('event') == 'social.opening':
            who = str(b.get('who') or '')
        out.append(S.Event('x', 'ledger', ci['id'], '', 0.0, 0.0, (), who))
    return out
base = []   # (at, source, tag-or-cause, dv, da, ref, extra)
TH = {}
for r in d['thoughts']:
    j = r['j']
    if (j.get('effect') or {}).get('feel') and j.get('feeling') in DIR:
        TH[r['id']] = r
        I = 0.2 + 0.04 * j['strength']; k = 0.15 * I; dd = DIR[j['feeling']]
        base.append((j['at'], 'subconscious', None, k * dd[0], k * dd[1], r['id']))
for x in d['mood_exchange']:
    j = x['j']
    if j.get('pushed'):
        s = int(j['strength']); u = M.DISLIKE if j['landed'] == 'disliked' else M.LIKE
        base.append((ep(x['ts']), 'exchange', j['cause'], u[0] * s, u[1] * s, x['id']))
FEEL = re.compile(r'^FEEL\s+(\w+)\s+([0-9.]+)', re.M)
RUNS = collections.defaultdict(list)
for t in d['feel_turns']: RUNS[t['run_id']].append(t)
for x in d['inner_life']:
    j = x['j']
    if not (j.get('effects') or {}).get('FEEL'): continue
    for t in RUNS.get(j.get('run_id'), []):
        for tag, v in FEEL.findall(t['text'] or ''):
            if tag in DIR:
                v = max(0.0, min(1.0, float(v))); k = 0.15 * v; dd = DIR[tag]
                base.append((j['at'], 'inner_life', 'inner_life:' + tag, k * dd[0], k * dd[1], x['id']))
last = {}
for x in sorted(d['person'], key=lambda x: x['ts']):
    j = x['j']
    if j['event'] not in ('person.enter', 'person.reappear'): continue
    ident = str(j.get('identity') or '').strip(); key = str(j.get('key') or '')
    who = ident if ident and ident.lower() != 'none' else (key[3:] if key.startswith('id:') else '')
    at = ep(x['ts'])
    if who and at - last.get(who, -1e9) < 1800: last[who] = at; continue
    last[who or 'anon'] = at
    tag, s = (('affectionate', 0.4) if who in ('Ryan', 'Allison') else ('happy', 0.3)) if who else ('surprised', 0.4)
    k = 0.15 * s; dd = DIR[tag]
    base.append((at, 'arrival', f"{(who or 'someone').lower()}:arrival", k * dd[0], k * dd[1], x['id']))
base = [p for p in base if ep(T627 + 'Z') <= p[0] < ep(W1 + 'Z')]
base.sort(key=lambda p: (p[0], p[5]))
MH = [(ep(x['ts']), x['j']) for x in d['mood_history'] if 'v_slow' in x['j']]
MHT = [m[0] for m in MH]
def kind_of(j): return j['kind'] + ('/filed:' + j['filed'] if j.get('filed') else '')
def run(arm):
    st = {'slow_valence': M.BASE_V, 'slow_arousal': 0.5, 'fast_valence': 0.0, 'fast_arousal': 0.0,
          'traces': {}, 'fast_at': base[0][0]}
    applied = []; refreshed = 0; maxtrace = (0.0, '', 0.0); subtrace = (0.0, '', 0.0)
    for at, src_, cause, dv, da, ref in base:
        k = bisect.bisect_right(MHT, at) - 1
        if k >= 0: st['slow_valence'] = MH[k][1]['v_slow']; st['slow_arousal'] = MH[k][1]['a_slow']
        M.decay_fast(st, at)
        kind = ''
        if src_ == 'subconscious':
            j = TH[ref]['j']; kind = kind_of(j)
            if arm == 'old':
                cause = 'subconscious:' + j['feeling']
            else:
                if j.get('filed') == S.FILED_DUPLICATE:
                    refreshed += 1
                    applied.append(dict(at=at, src=src_, kind=kind, cause='(refreshed)', dv0=dv, da0=da,
                                        dv=0.0, da=0.0, mult=0.0, ref=ref, fv=st['fast_valence'],
                                        sv=st['slow_valence']))
                    continue
                t = S.Thought(j['thought'], j['kind'], int(j['strength']), j.get('touches') or '',
                              j['feeling'], filed=j.get('filed') or '')
                key = S.feel_cause(t, whos(j))
                cause = S.same_thing(key, [c['cause'] for c in M.live_causes(st, at)])
        v0, a0 = st['fast_valence'], st['fast_arousal']
        got = M.push(st, dv, da, cause=cause, now=at)
        nom = M.strength(dv, da)
        mult = (M.strength(got['dv'], got['da']) / nom) if nom else 0.0
        if abs(got['trace']) > abs(maxtrace[0]): maxtrace = (got['trace'], cause, at)
        if src_ == 'subconscious' and abs(got['trace']) > abs(subtrace[0]): subtrace = (got['trace'], cause, at)
        applied.append(dict(at=at, src=src_, kind=kind, cause=cause, dv0=dv, da0=da,
                            dv=st['fast_valence'] - v0, da=st['fast_arousal'] - a0, mult=mult, ref=ref,
                            fv=st['fast_valence'], sv=st['slow_valence']))
    return applied, refreshed, (maxtrace, subtrace)
O = open(out + '/replay.txt', 'w')
def P(*a): print(*a, file=O)
P("703 B replay. pull read_at", d['read_at'], "| window", T627, "to", W1, "UTC | this tree's mind.mood.push, derive off (700's 4a)")
P("pushes in:", dict(collections.Counter(p[1] for p in base)))
res = {arm: run(arm) for arm in ('old', 'new')}
for arm in ('old', 'new'):
    applied, refreshed, maxtrace = res[arm]
    P(f"\n===== {arm.upper()} =====")
    if arm == 'new': P("filed duplicates refreshed (no push):", refreshed)
    tot = collections.defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0, 0.0])
    for a in applied:
        t = tot[a['src']]; t[0] += 1; t[1] += abs(a['dv']); t[2] += abs(a['da']); t[3] += abs(a['dv0'])
        t[4] = max(t[4], abs(a['dv'])); t[5] += abs(a['dv0']) * a['mult']
    allv = sum(t[1] for t in tot.values()); alla = sum(t[2] for t in tot.values())
    P("BY SOURCE: source n sum|dv| share_v sum|da| share_a sum|dv_nominal| momentum_x max|dv|")
    for s, t in sorted(tot.items(), key=lambda x: -x[1][1]):
        P(f"  {s:13s} {t[0]:4d} {t[1]:7.3f} {100*t[1]/allv:5.1f}% {t[2]:7.3f} {100*t[2]/alla:5.1f}% {t[3]:7.3f} x{(t[5]/t[3] if t[3] else 0):.2f} {t[4]:.3f}")
    P("  all          ", len(applied), "%.3f" % allv, "signed %+.3f" % sum(a['dv'] for a in applied))
    kd = collections.defaultdict(lambda: [0, 0.0])
    for a in applied:
        if a['src'] != 'subconscious': continue
        k = a['kind'].split(':')[0] if not a['kind'].startswith('nothing/filed:duplicate') else 'filed duplicate'
        if k == 'nothing/filed': k = 'filed other'
        kd[k][0] += 1; kd[k][1] += abs(a['dv'])
    P("BY KIND (subconscious): kind n sum|dv| share-of-all-valence share-of-subconscious")
    sub = tot['subconscious'][1]
    for k, (n, v) in sorted(kd.items(), key=lambda x: -x[1][1]):
        P(f"  {k:16s} {n:4d} {v:7.3f} {100*v/allv:5.1f}% {100*v/sub if sub else 0:5.1f}%")
    sm = [a for a in applied if a['src'] == 'subconscious' and a['mult'] > 0]
    for lab, mt in (("any source", maxtrace[0]), ("subconscious", maxtrace[1])):
        P("LARGEST MOMENTUM (%s): largest trace %.3f on %r at %s" % (lab, mt[0], mt[1],
          datetime.datetime.fromtimestamp(mt[2], datetime.timezone.utc).isoformat()[:19] if mt[2] else '-'))
    ms = sorted(sm, key=lambda a: -a['mult'])
    P("  largest subconscious push multiplier x%.2f (%s, %s); median x%.2f; p90 x%.2f" % (
        ms[0]['mult'], ms[0]['cause'], TH[ms[0]['ref']]['j']['thought'], ms[len(ms)//2]['mult'], ms[int(len(ms)*.1)]['mult']))
    keys = collections.Counter(a['cause'] for a in applied if a['src'] == 'subconscious')
    P("  subconscious cause keys: %d distinct; most used:" % len(keys), keys.most_common(6))
    P("MEAN VALENCE BY DAY: day pushes mean_fast min_fast max_fast range_fast mean_felt(slow+fast)")
    for dd in sorted({day(a['at']) for a in applied}):
        xs = [a for a in applied if day(a['at']) == dd]
        f = [a['fv'] for a in xs]
        P(f"  {dd} {len(xs):4d} {sum(f)/len(f):+.3f} {min(f):+.3f} {max(f):+.3f} {max(f)-min(f):.3f} {sum(a['fv']+a['sv'] for a in xs)/len(xs):+.3f}")
    P("  the ten largest subconscious pushes:")
    for a in sorted([a for a in applied if a['src'] == 'subconscious'], key=lambda a: -abs(a['dv']))[:10]:
        j = TH[a['ref']]['j']
        P("   %+.4f (nominal %+.4f, x%.2f) %s %s %s | %s" % (a['dv'], a['dv0'], a['mult'], TH[a['ref']]['ts'][:19], j['feeling'], a['cause'], j['thought']))
# FLAT, by the rule in flat-rule.txt
P("\n===== FLAT RULE (bench/703b/flat-rule.txt) =====")
def days(applied):
    o = {}
    for dd in sorted({day(a['at']) for a in applied}):
        f = [a['fv'] for a in applied if day(a['at']) == dd]
        o[dd] = (sum(f)/len(f), max(f)-min(f))
    return o
od, nd = days(res['old'][0]), days(res['new'][0])
a_hit = []
for dd in od:
    ratio = nd[dd][1] / od[dd][1] if od[dd][1] else 1.0
    P(f"  {dd} range old {od[dd][1]:.3f} new {nd[dd][1]:.3f} ratio {ratio:.2f} | mean old {od[dd][0]:+.3f} new {nd[dd][0]:+.3f} sign {'held' if (od[dd][0] >= 0) == (nd[dd][0] >= 0) else 'FLIPPED'}")
    if ratio < 0.25: a_hit.append(dd)
b_hit = all(abs(nd[dd][0]) <= 0.02 for dd in nd)
order_old = sorted(od, key=lambda x: od[x][0]); order_new = sorted(nd, key=lambda x: nd[x][0])
P("  (a) days under 25% of old range:", a_hit or "none")
P("  (b) every day's mean fast within +/-0.02:", b_hit)
P("  day order by mean fast, old:", order_old, " new:", order_new, " same" if order_old == order_new else " CHANGED")
P("  VERDICT:", "FLAT - STOP" if (a_hit or b_hit) else "not flat")
O.close()
with open(out + '/replay-pushes.jsonl', 'w') as f:
    for arm in ('old', 'new'):
        for a in res[arm][0]:
            f.write(json.dumps({"arm": arm, **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in a.items()}}) + "\n")
