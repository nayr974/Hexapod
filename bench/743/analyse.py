"""Brief 743: what yielding to the voice costs. Uncollected bench helper.

Reads the gx10-1 dumps named in QUERIES.sql (DUMP dir: ledger.json, turns.json,
speaker.json, engagement.json) and bench/743/gateway.tsv. Every stamp used is the
brain's (gx10-1) clock; no gx10-2 stamp is differenced against it. Writes
numbers.json and the per-exchange tables beside this file.
Run: DUMP=<dir> python3 -I bench/743/analyse.py
"""
import csv, json, os, statistics as st, collections, datetime as dt, bisect

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ['DUMP']
W0, W1 = '2026-11-29T20:39:37', '2026-12-02T20:39:37'


def ep(s):
    if s is None: return None
    if isinstance(s, (int, float)): return float(s)
    s = s.replace('Z', '+00:00')
    return dt.datetime.fromisoformat(s).timestamp()


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs: return None
    k = (len(xs) - 1) * p
    f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)


def med(xs): return pct(xs, 0.5)


L = json.load(open(D + '/ledger.json'))
for r in L: r['j'] = json.loads(r['json'])
EV = collections.defaultdict(list)
for r in L: EV[r['j'].get('event')].append(r)
T = json.load(open(D + '/turns.json'))
SPK = {}
for r in json.load(open(D + '/speaker.json')):
    j = json.loads(r['json']); SPK.setdefault(j.get('run_id'), j)
ENG = [json.loads(r['json']) for r in json.load(open(D + '/engagement.json'))]
G = list(csv.DictReader(open(HERE + '/gateway.tsv'), delimiter='\t'))
for g in G:
    g['end'] = ep(g['ts']); g['dur'] = float(g['total_ms'] or 0) / 1000
    g['start'] = g['end'] - g['dur']
    g['t'] = json.loads(g['tags']) if g['tags'] else {}
    if g['session']: g['t']['session'] = g['session']   # gateway.tsv keeps consumer/session as columns only
    g['ttft'] = float(g['ttft_ms']) / 1000 if g['ttft_ms'] else None

OUT = {}

# ---------------------------------------------------------------- population
his = [t for t in T if t['session_id'] == 'reachy' and t['role'] == 'user'
       and t['source'] in ('voice', 'web') and W0 <= t['ts'][:19] < W1]
OUT['population'] = {'his_turns': len(his),
                     'voice': sum(t['source'] == 'voice' for t in his),
                     'web': sum(t['source'] == 'web' for t in his),
                     'sessions_in_window': sorted({t['session_id'] for t in T})}

by_run = lambda ev: {r['j'].get('run_id'): r['j'] for r in EV[ev] if r['j'].get('run_id')}
ADM, C2S, LC, DP, AT = (by_run(e) for e in ('turn_admitted', 'commit_to_submit', 'late_context',
                                             'decode_pacing', 'afterthought'))
TTS = by_run('tts_trace')
AUD = {r['j']['run_id']: r['j'] for r in EV['turn_marks']
       if r['j'].get('reason') == 'audio_end' and r['j'].get('run_id')}
FIN = {r['j']['speech_end_key']: r['j'] for r in EV['turn_marks']
       if r['j'].get('reason') == 'final' and r['j'].get('speech_end_key')}
GA_RUN = collections.defaultdict(list); GB_FOR = collections.defaultdict(list)
for g in G:
    if g['tier'] == 'a' and g['consumer'] == 'turn' and g['t'].get('run_id'):
        GA_RUN[g['t']['run_id']].append(g)
    if g['tier'] == 'b' and g['t'].get('for_run'):
        GB_FOR[(g['consumer'], g['t']['for_run'])].append(g)
SPEC = sorted([g for g in G if g['consumer'] == 'speculative'], key=lambda g: g['start'])
CA = sorted([r['j'] for r in EV['curiosity.answered'] if r['j'].get('pass') == 'exchange'],
            key=lambda j: ep(j['at']))
CA_RUN = {}
for j in CA: CA_RUN.setdefault(j['run_id'], j)
MX_RUN = {}
for r in EV['mood.exchange']:
    for rid in r['j'].get('run_ids') or []: MX_RUN[rid] = r['j']
GB = sorted([g for g in G if g['tier'] == 'b'], key=lambda g: g['start'])
GBS = [g['start'] for g in GB]


def gb_near(consumer, end_s, tol=0.25):
    """the Tier B gateway row of `consumer` whose end is within tol s of end_s."""
    i = bisect.bisect_left(GBS, end_s - 30)
    best = None
    for g in GB[i:]:
        if g['start'] > end_s + 1: break
        if g['consumer'] == consumer and abs(g['end'] - end_s) <= tol:
            if best is None or abs(g['end'] - end_s) < abs(best['end'] - end_s): best = g
    return best


# ------------------------------------------------------- per-exchange timeline
ex = []
for t in sorted(his, key=lambda t: t['ts']):
    rid = t['run_id']; e = {'turn_id': t['id'], 'run_id': rid, 'source': t['source'],
                            'commit_ts': ep(t['ts'])}
    a = AUD.get(rid); f = FIN.get(a['speech_end_key']) if a else None
    if f:
        e['speech_start'] = ep(f['turn_started_utc']) if f.get('turn_started_utc') else None
        e['speech_end'] = ep(f['speech_end_key'])
        m = f['marks_ms']
        for k in ('first_partial', 'stt_final', 'commit'):
            e[k] = e['speech_end'] + m[k] / 1000 if m.get(k) is not None else None
        e['second_pass_ms'] = f.get('second_pass_ms')
    adm = ADM.get(rid)
    if adm: e['admitted'] = adm.get('admitted_ts')
    c = C2S.get(rid)
    if c:
        e['c2s_ms'] = c.get('ms'); e['recall_ms'] = c.get('recall_ms'); e['speculation'] = c.get('speculation')
    ga = sorted(GA_RUN.get(rid, []), key=lambda g: g['start'])
    if ga:
        e['a_start'] = ga[0]['start']; e['a_first'] = ga[0]['start'] + (ga[0]['ttft'] or 0)
        e['a_end'] = max(g['end'] for g in ga); e['a_requests'] = len(ga)
        e['a_prompt'] = int(ga[0]['prompt'] or 0); e['a_cached'] = int(ga[0]['cached'] or 0)
        e['a_ttft_ms'] = float(ga[0]['ttft_ms'] or 0)
        e['a_busy_s'] = sum(g['dur'] for g in ga)
    lc = GB_FOR.get(('late_context', rid))
    if lc: e['lc_start'] = min(g['start'] for g in lc); e['lc_end'] = max(g['end'] for g in lc); e['lc_n'] = len(lc)
    if 'speech_start' in e and e.get('admitted'):
        sp = [g for g in SPEC if e['speech_start'] - 1 <= g['start'] <= e['admitted'] + 0.5]
        e['spec_n'] = len(sp); e['spec_s'] = sum(g['dur'] for g in sp)
        e['spec_first'] = sp[0]['start'] if sp else None
    tr = TTS.get(rid)
    if tr and tr.get('clauses'):
        t0 = ep(tr['t0_ts']); cl = tr['clauses']
        e['syn_start'] = t0 + min(c['t_request_ms'] for c in cl if c.get('t_request_ms') is not None) / 1000
        e['syn_end'] = t0 + max((c.get('t_end_ms') or c.get('t_last_chunk_ms') or 0) for c in cl) / 1000
        e['syn_busy_s'] = sum(((c.get('t_end_ms') or 0) - (c.get('t_request_ms') or 0)) / 1000 for c in cl)
        e['audio_s'] = (tr.get('totals') or {}).get('audio_seconds')
    if a:
        anc = ep(a['anchor_ts']); m = a['marks_ms']
        if m.get('first_heard') is not None:
            e['audio_start'] = anc + m['first_heard'] / 1000
            sp = SPK.get(rid)
            dur = sp['played_s'] if sp and sp.get('played_s') else e.get('audio_s')
            if dur: e['audio_end'] = e['audio_start'] + dur
        e['sendable_end'] = anc + m['last_audio'] / 1000 if m.get('last_audio') is not None else None
    at = GB_FOR.get(('afterthought', rid))
    if at: e['at_start'] = min(g['start'] for g in at); e['at_end'] = max(g['end'] for g in at); e['at_tok'] = (int(at[0]['prompt'] or 0), int(at[0]['completion'] or 0)); e['at_err'] = at[0]['error']
    if rid in AT: e['at_outcome'] = AT[rid].get('outcome')
    cj = CA_RUN.get(rid)
    if cj:
        e['ca_end'] = ep(cj['at']); e['ca_ms'] = cj.get('ms'); e['ca_outcome'] = cj.get('outcome')
        g = gb_near('curiosity_answer', e['ca_end'], tol=max(0.25, (cj.get('ms') or 0) / 1000))
        if g and cj.get('outcome') != 'failed':
            e['ca_call_start'] = g['start']; e['ca_call_end'] = g['end']
            e['ca_tok'] = (int(g['prompt'] or 0), int(g['completion'] or 0)); e['ca_call_s'] = g['dur']
        e['ca_err'] = cj.get('error')
    mx = MX_RUN.get(rid)
    if mx:
        e['mx_end'] = ep(mx['ts']); e['mx_ms'] = mx.get('ms')
        g = gb_near('exchange_appraisal', e['mx_end'], tol=max(0.25, (mx.get('ms') or 0) / 1000))
        if g: e['mx_call_start'] = g['start']; e['mx_call_end'] = g['end']
    ex.append(e)

# next turn of his (same session), for the window after each exchange
for i, e in enumerate(ex):
    nxt = ex[i + 1] if i + 1 < len(ex) else None
    if nxt:
        e['next_onset'] = nxt.get('speech_start') if nxt.get('speech_start') else None
        e['next_commit'] = nxt['commit_ts']; e['next_source'] = nxt['source']
        e['next_turn_id'] = nxt['turn_id']
json.dump(ex, open(HERE + '/exchanges.json', 'w'), indent=0, default=str)

# ------------------------------------------------------------- (1) timeline
V = [e for e in ex if e['source'] == 'voice' and e.get('speech_end') and e.get('audio_start')]
OUT['timeline_n'] = len(V)
for e in V: e['eos_heard'] = e['audio_start'] - e['speech_end']
cut = pct([e['eos_heard'] for e in V], 0.9)
slow = [e for e in V if e['eos_heard'] >= cut]
LEGS = [('speech_start', 'his speech starts (STT streaming, gx10-2)'),
        ('spec_first', 'first speculative Tier A request (gx10-1)'),
        ('first_partial', 'first STT partial'), ('speech_end', 'his speech ends'),
        ('commit', 'commit (turn end decided)'), ('stt_final', 'STT final'),
        ('admitted', 'turn admitted'), ('lc_start', 'late_context judgement starts (Tier B)'),
        ('lc_end', 'late_context judgement ends'), ('a_start', 'reply request on Tier A'),
        ('a_first', 'reply first token'), ('syn_start', 'first clause to TTS (gx10-2)'),
        ('audio_start', 'audio first heard'), ('a_end', 'reply last token (Tier A free)'),
        ('syn_end', 'last clause synthesised (TTS free)'), ('audio_end', 'audio ends (Pi)'),
        ('at_start', 'afterthought starts (Tier B)'), ('at_end', 'afterthought ends'),
        ('mx_call_start', 'exchange appraisal starts (Tier B)'), ('mx_call_end', 'appraisal ends'),
        ('ca_call_start', '725 answer judgement starts (Tier B)'), ('ca_call_end', 'answer judgement ends')]


def legtab(pop):
    rows = []
    for k, name in LEGS:
        xs = [(e[k] - e['speech_end']) * 1000 for e in pop if e.get(k) is not None]
        rows.append({'mark': k, 'what': name, 'n': len(xs), 'median_ms_from_eos': med(xs),
                     'p10': pct(xs, .1), 'p90': pct(xs, .9)})
    return rows


OUT['timeline_all'] = legtab(V); OUT['timeline_slow10'] = legtab(slow)
OUT['slow_cut_eos_heard_ms'] = cut * 1000 if cut else None
OUT['durations'] = {k: {'median': med(xs), 'p90': pct(xs, .9), 'n': len(xs)} for k, xs in {
    'speech_s': [e['speech_end'] - e['speech_start'] for e in V if e.get('speech_start')],
    'tierA_reply_busy_s': [e['a_busy_s'] for e in V if e.get('a_busy_s')],
    'tierA_spec_s_per_turn': [e['spec_s'] for e in V if 'spec_s' in e],
    'spec_requests_per_turn': [e['spec_n'] for e in V if 'spec_n' in e],
    'tts_busy_s': [e['syn_busy_s'] for e in V if e.get('syn_busy_s')],
    'late_context_s': [e['lc_end'] - e['lc_start'] for e in V if e.get('lc_start')],
    'afterthought_s': [e['at_end'] - e['at_start'] for e in V if e.get('at_start')],
    'audio_s': [e['audio_end'] - e['audio_start'] for e in V if e.get('audio_end')],
    'reply_prompt_tok': [e['a_prompt'] for e in V if e.get('a_prompt')],
    'reply_uncached_tok': [e['a_prompt'] - e['a_cached'] for e in V if e.get('a_prompt')],
    'reply_ttft_ms': [e['a_ttft_ms'] for e in V if e.get('a_ttft_ms')],
}.items()}
OUT['slow_durations'] = {k: med(xs) for k, xs in {
    'reply_ttft_ms': [e['a_ttft_ms'] for e in slow if e.get('a_ttft_ms')],
    'reply_uncached_tok': [e['a_prompt'] - e['a_cached'] for e in slow if e.get('a_prompt')],
    'tts_first_ms': [(e['audio_start'] - e['syn_start']) * 1000 for e in slow if e.get('syn_start')],
    'eos_to_commit_ms': [(e['commit'] - e['speech_end']) * 1000 for e in slow if e.get('commit')],
    'commit_to_a_start_ms': [(e['a_start'] - e['commit']) * 1000 for e in slow if e.get('a_start') and e.get('commit')],
    'a_first_to_syn_ms': [(e['syn_start'] - e['a_first']) * 1000 for e in slow if e.get('syn_start') and e.get('a_first')],
    'syn_to_heard_ms': [(e['audio_start'] - e['syn_start']) * 1000 for e in slow if e.get('syn_start')],
}.items()}
OUT['speculation_adopted'] = collections.Counter(
    (e.get('speculation') or {}).get('outcome') if isinstance(e.get('speculation'), dict) else str(e.get('speculation'))
    for e in V).most_common()

# ------------------------------------------------------------- (2) idle shares
def union(iv):
    iv = sorted(i for i in iv if i[1] > i[0]); out = []
    for s, t in iv:
        if out and s <= out[-1][1]: out[-1][1] = max(out[-1][1], t)
        else: out.append([s, t])
    return out


def overlap(u, s, t):
    tot = 0.0
    i = bisect.bisect_left([x[1] for x in u], s)
    for a, b in u[i:]:
        if a >= t: break
        tot += max(0.0, min(b, t) - max(a, s))
    return tot


BUSY = {
    'tierA': union([[g['start'], g['end']] for g in G if g['tier'] == 'a']),
    'tierB': union([[g['start'], g['end']] for g in G if g['tier'] == 'b']),
}
tts_iv = []
for j in TTS.values():
    t0 = ep(j['t0_ts'])
    for c in j.get('clauses') or []:
        if c.get('t_request_ms') is not None and (c.get('t_end_ms') or c.get('t_last_chunk_ms')):
            tts_iv.append([t0 + c['t_request_ms'] / 1000, t0 + (c.get('t_end_ms') or c['t_last_chunk_ms']) / 1000])
BUSY['tts'] = union(tts_iv)
BUSY['gx10-2_gpu_any(tierB|tts)'] = union(BUSY['tierB'] + BUSY['tts'])
OUT['tts_clauses_brain_side'] = len(tts_iv)

# conversations: his exchanges chained while the gap from an audio end to his next commit is <= 120 s
VV = [e for e in ex if e.get('commit_ts')]
convs = []
for e in VV:
    end = e.get('audio_end') or e.get('a_end') or e['commit_ts']
    st0 = e.get('speech_start') or e['commit_ts']
    if convs and st0 - convs[-1]['end'] <= 120:
        convs[-1]['ex'].append(e); convs[-1]['end'] = max(convs[-1]['end'], end)
    else:
        convs.append({'start': st0, 'end': end, 'ex': [e]})
OUT['conversations'] = {'n': len(convs), 'exchanges': len(VV),
                        'wall_s': round(sum(c['end'] - c['start'] for c in convs)),
                        'single_exchange': sum(len(c['ex']) == 1 for c in convs)}
phases = collections.defaultdict(list)
for ci, c in enumerate(convs):
    xs = c['ex']
    for i, e in enumerate(xs):
        if e.get('speech_start') and e.get('speech_end'):
            phases['he speaks'].append((e['speech_start'], e['speech_end']))
        s1 = e.get('speech_end') or e['commit_ts']
        if e.get('audio_start'): phases['eos to first audio'].append((s1, e['audio_start']))
        if e.get('audio_start') and e.get('syn_end') and e.get('audio_end'):
            phases['audio while synthesising'].append((e['audio_start'], min(e['syn_end'], e['audio_end'])))
            phases['audio after synthesis ended'].append((e['syn_end'], e['audio_end']))
        if i + 1 < len(xs):
            nx = xs[i + 1]; a = e.get('audio_end') or e.get('a_end') or e['commit_ts']
            b = nx.get('speech_start') or nx['commit_ts']
            phases['between turns'].append((a, b))
    nxt = convs[ci + 1]['start'] if ci + 1 < len(convs) else c['end'] + 120
    phases['two minutes after a talk'].append((c['end'], min(c['end'] + 120, nxt)))
idle = {}
for ph, ivs in phases.items():
    wall = sum(max(0, b - a) for a, b in ivs)
    idle[ph] = {'wall_s': round(wall, 1), 'n': len(ivs)}
    for k, u in BUSY.items():
        busy = sum(overlap(u, a, b) for a, b in ivs if b > a)
        idle[ph][k + '_idle_pct'] = round(100 * (1 - busy / wall), 1) if wall else None
OUT['idle'] = idle

# who occupies Tier A / Tier B in each phase
occ = {}
for ph in ('he speaks', 'audio after synthesis ended', 'between turns', 'two minutes after a talk', 'eos to first audio'):
    ivs = phases[ph]; wall = sum(max(0, b - a) for a, b in ivs); cnt = collections.Counter()
    for g in G:
        if g['tier'] not in ('a', 'b'): continue
        for a, b in ivs:
            o = max(0.0, min(b, g['end']) - max(a, g['start']))
            if o: cnt[(g['tier'], (g['consumer'] or '?') + ('@' + g['t']['session'] if g['t'].get('session') else ''))] += o
    occ[ph] = [(k[0], k[1], round(100 * v / wall, 1)) for k, v in cnt.most_common(8)]
OUT['occupancy_pct_of_phase'] = occ

# ------------------------------------------------------------- (3) thrown away
BG_A = {'turn', 'pages.card', 'mind.taste_verdict', 'subconscious_look', 'pages.digest', 'briefing_summarize', 'warm'}
th = collections.defaultdict(lambda: {'n': 0, 's': 0.0, 'prompt_rec': 0, 'prompt_tok': 0, 'compl_tok': 0, 're_asked': 0, 're_cached_tok': []})
ok_by = collections.defaultdict(list)
for g in G:
    if not g['error']: ok_by[(g['tier'], g['consumer'], g['t'].get('session', ''))].append(g)
for k in ok_by: ok_by[k].sort(key=lambda g: g['start'])
for g in G:
    if g['error'] not in ('AmbientAborted', 'CancelledError', 'GeneratorExit'): continue
    if g['tier'] == 'embed': continue
    sess = g['t'].get('session', '')
    key = (g['tier'], g['consumer'] + ('@' + sess if sess else ''), g['error'])
    d = th[key]; d['n'] += 1; d['s'] += g['dur']
    if g['prompt']: d['prompt_rec'] += 1; d['prompt_tok'] += int(g['prompt']); d['compl_tok'] += int(g['completion'] or 0)
    nx = [h for h in ok_by[(g['tier'], g['consumer'], sess)] if g['end'] < h['start'] <= g['end'] + 900]
    if nx:
        d['re_asked'] += 1
        if nx[0]['cached']: d['re_cached_tok'].append((int(nx[0]['cached']), int(nx[0]['prompt'] or 0)))
OUT['thrown'] = [{'tier': k[0], 'consumer': k[1], 'error': k[2], 'n': v['n'], 'seconds': round(v['s'], 1),
                  'rows_with_tokens': v['prompt_rec'], 'prompt_tok': v['prompt_tok'], 'completion_tok': v['compl_tok'],
                  're_asked_15min': v['re_asked'],
                  'redo_cached_frac_median': med([c / p for c, p in v['re_cached_tok'] if p])}
                 for k, v in sorted(th.items(), key=lambda kv: -kv[1]['s'])]
mull = collections.Counter()
for r in EV['mind.inner_life.mull']:
    j = r['j']
    mull['ran' if j.get('ran') else ('busy' if j.get('detail') == 'busy' else
                                    'held_by_speaking' if j.get('held_by') else 'other_not_run')] += 1
OUT['mull_rows'] = dict(mull)
OUT['afterthought_outcomes'] = collections.Counter(r['j'].get('outcome') for r in EV['afterthought']).most_common()
OUT['afterthought_settled'] = collections.Counter((r['j'].get('outcome'), r['j'].get('reason')) for r in EV['afterthought.settled']).most_common()
OUT['answer_outcomes'] = collections.Counter(
    (j.get('outcome'), (j.get('error') or '')[:6]) for j in CA).most_common()
OUT['late_context_yield'] = collections.Counter((r['j'].get('yielded'), r['j'].get('reissued')) for r in EV['late_context']).most_common()
OUT['subconscious_look'] = collections.Counter((r['j'].get('tier'), r['j'].get('cancelled'), r['j'].get('ok')) for r in EV['subconscious.look']).most_common()
OUT['run_aborted'] = collections.Counter((r['j'].get('session_id'), r['j'].get('reason')) for r in EV['run_aborted']).most_common()
# mull Tier A drive: cancelled-by-voice rows on reachy-iv, and the run they killed
OUT['mull_drive_abort_age_s'] = {'median': med([g['dur'] for g in G if g['consumer'] == 'turn' and g['t'].get('session') == 'reachy-iv' and g['error'] == 'AmbientAborted']),
                                 'sum': round(sum(g['dur'] for g in G if g['consumer'] == 'turn' and g['t'].get('session') == 'reachy-iv' and g['error'] == 'AmbientAborted'), 1)}

# ------------------------------------------------------------- (4) the prefix
BGA = [g for g in G if g['tier'] == 'a' and (
    (g['consumer'] == 'turn' and g['t'].get('session') == 'reachy-iv') or g['consumer'] in
    ('pages.card', 'mind.taste_verdict', 'subconscious_look', 'pages.digest', 'briefing_summarize'))]
BGA.sort(key=lambda g: g['end']); BGE = [g['end'] for g in BGA]
rep = [g for g in G if g['tier'] == 'a' and g['consumer'] == 'turn' and g['t'].get('session') == 'reachy'
       and not g['error'] and g['t'].get('burst') == '1' and g['prompt'] and g['ttft_ms']]
grp = {'after_bg_60s': [], 'clear': []}
mull_after = []
for g in rep:
    i = bisect.bisect_left(BGE, g['start'] - 60)
    near = [b for b in BGA[i:] if b['start'] < g['start'] and b['end'] >= g['start'] - 60]
    grp['after_bg_60s' if near else 'clear'].append(g)
    if any(b['consumer'] == 'turn' for b in near): mull_after.append(g)
def summ(rs):
    return {'n': len(rs), 'prompt_med': med([int(g['prompt']) for g in rs]),
            'uncached_med': med([int(g['prompt']) - int(g['cached'] or 0) for g in rs]),
            'uncached_p90': pct([int(g['prompt']) - int(g['cached'] or 0) for g in rs], .9),
            'cached_frac_med': med([int(g['cached'] or 0) / int(g['prompt']) for g in rs]),
            'ttft_med_ms': med([float(g['ttft_ms']) for g in rs]), 'ttft_p90_ms': pct([float(g['ttft_ms']) for g in rs], .9),
            'over_5000_uncached': sum(int(g['prompt']) - int(g['cached'] or 0) > 5000 for g in rs)}
OUT['prefix'] = {k: summ(v) for k, v in grp.items()}
OUT['prefix']['after_mull_60s'] = summ(mull_after)
mp = [int(g['prompt']) for g in G if g['consumer'] == 'turn' and g['t'].get('session') == 'reachy-iv' and g['prompt']]
OUT['mull_prompt'] = {'n': len(mp), 'median': med(mp), 'sum': sum(mp),
                      'cached_frac_med': med([int(g['cached'] or 0) / int(g['prompt']) for g in G if g['consumer'] == 'turn' and g['t'].get('session') == 'reachy-iv' and g['prompt'] and not g['error']])}
# per-request Tier A token traffic between his turns (what an LRU sees)
OUT['tierA_tokens_per_day'] = collections.Counter()
for g in G:
    if g['tier'] == 'a' and g['prompt']:
        OUT['tierA_tokens_per_day'][g['consumer'] + ('@' + g['t'].get('session', '') if g['t'].get('session') else '')] += int(g['prompt']) - int(g['cached'] or 0)
OUT['tierA_uncached_tokens_3d_top'] = OUT.pop('tierA_tokens_per_day').most_common(8)

# ----------------------------------------------- (7) the window after an exchange
band = {}
for j in ENG:
    if j.get('run_id'): band[j['run_id']] = j.get('level')
def bandname(x):
    if x is None: return 'not recorded'
    return 'low <0.4' if x < 0.4 else 'mid 0.4-0.7' if x < 0.7 else 'high >=0.7'
W = []
for e in ex:
    if not e.get('next_commit') or not e.get('audio_end'): continue
    gap = (e.get('next_onset') or e['next_commit']) - e['audio_end']
    if e['next_commit'] - e['commit_ts'] > 300: continue
    e['back_s'] = gap; e['band'] = bandname(band.get(e['run_id']))
    W.append(e)
def fate(e, s, t, outcome):
    if s is None: return 'not run'
    on = e.get('next_onset'); cm = e['next_commit']
    return {'end_before_onset': on is not None and t <= on, 'end_before_commit': t <= cm,
            'start_after_syn_end': e.get('syn_end') is not None and s >= e['syn_end']}
def cohort(rows, sk, tk, ok):
    n = len(rows); have = [e for e in rows if e.get(sk) is not None]
    on = [e for e in have if e.get('next_onset')]
    return {'exchanges': n, 'with_call': len(have),
            'ended_before_next_onset_pct': round(100 * sum(e[tk] <= e['next_onset'] for e in on) / len(on), 1) if on else None,
            'onset_known': len(on),
            'ended_before_next_commit_pct': round(100 * sum(e[tk] <= e['next_commit'] for e in have) / len(have), 1) if have else None,
            'start_minus_syn_end_ms_med': med([(e[sk] - e['syn_end']) * 1000 for e in have if e.get('syn_end')]),
            'start_minus_audio_end_ms_med': med([(e[sk] - e['audio_end']) * 1000 for e in have]),
            'end_minus_audio_end_ms_med': med([(e[tk] - e['audio_end']) * 1000 for e in have]),
            'end_minus_next_onset_ms_med': med([(e[tk] - e['next_onset']) * 1000 for e in on]),
            'not_run_or_failed': n - len(have)}
def split(rows, sk, tk):
    out = {'all': cohort(rows, sk, tk, None)}
    for name, f in (('back <3 s', lambda e: e['back_s'] < 3), ('back 3-10 s', lambda e: 3 <= e['back_s'] < 10), ('back >=10 s', lambda e: e['back_s'] >= 10)):
        out[name] = cohort([e for e in rows if f(e)], sk, tk, None)
    for b in ('low <0.4', 'mid 0.4-0.7', 'high >=0.7', 'not recorded'):
        out['band ' + b] = cohort([e for e in rows if e['band'] == b], sk, tk, None)
    return out
OUT['after_window'] = {'exchanges_with_next_inside_5min': len(W),
                       'next_onset_recorded': sum(1 for e in W if e.get('next_onset')),
                       'judgement_725': split(W, 'ca_call_start', 'ca_call_end'),
                       'afterthought': split(W, 'at_start', 'at_end')}
OUT['after_window']['judgement_outcome_in_W'] = collections.Counter(e.get('ca_outcome') for e in W).most_common()
OUT['after_window']['afterthought_outcome_in_W'] = collections.Counter(e.get('at_outcome') for e in W).most_common()
ca_calls = [g for g in G if g['consumer'] == 'curiosity_answer' and g['pri'] == '1' and not g['error']]
at_calls = [g for g in G if g['consumer'] == 'afterthought' and not g['error']]
def size(cs):
    return {'n': len(cs), 'prompt_med': med([int(g['prompt'] or 0) for g in cs]), 'completion_med': med([int(g['completion'] or 0) for g in cs]),
            'completion_p90': pct([int(g['completion'] or 0) for g in cs], .9),
            'dur_med_s': med([g['dur'] for g in cs]), 'dur_p90_s': pct([g['dur'] for g in cs], .9)}
def clear(cs):
    out = []
    for g in cs:
        o = sum(max(0, min(h['end'], g['end']) - max(h['start'], g['start'])) for h in GB if h is not g and h['end'] > g['start'] and h['start'] < g['end'])
        o += overlap(BUSY['tts'], g['start'], g['end'])
        if o == 0: out.append(g)
    return out
for nm, cs in (('judgement_725', ca_calls), ('afterthought', at_calls)):
    cl = clear(cs)
    dec = [ (int(g['completion']) / (g['dur'] - (g['ttft'] or 0))) for g in cl if g['completion'] and g['ttft'] and g['dur'] - g['ttft'] > 0.05 ]
    OUT['after_window'][nm + '_size'] = size(cs)
    OUT['after_window'][nm + '_clear'] = dict(size(cl), decode_tok_s_med=med(dec))
# (a) gx10-2 GPU free between synthesis end and his next onset
fr = []
for e in W:
    if e.get('syn_end') and e.get('next_onset') and e['next_onset'] > e['syn_end']:
        a, b = e['syn_end'], e['next_onset']
        fr.append(((b - a) - overlap(BUSY['gx10-2_gpu_any(tierB|tts)'], a, b), b - a))
OUT['after_window']['free_gx10_2_syn_end_to_onset_s'] = {
    'n': len(fr), 'window_median': med([w for _, w in fr]), 'free_median': med([f for f, _ in fr]),
    'free_fastest_quarter_p25': pct([f for f, _ in fr], .25), 'window_p25': pct([w for _, w in fr], .25)}
q = pct([w for _, w in fr], .25)
OUT['after_window']['free_gx10_2_syn_end_to_onset_s']['fastest_quarter'] = {
    'n': sum(w <= q for _, w in fr), 'window_median': med([w for f, w in fr if w <= q]), 'free_median': med([f for f, w in fr if w <= q])}
# decode rate on Tier B: complete_json rows report ttft == total, so the rate is a fit of duration on
# output tokens over calls with no other Tier B call and no TTS clause overlapping them.
clr = []
for g in GB:
    if g['error'] or not g['completion'] or g['method'] != 'complete_json': continue
    o = sum(1 for h in GB if h is not g and h['end'] > g['start'] and h['start'] < g['end'])
    if o == 0 and overlap(BUSY['tts'], g['start'], g['end']) == 0:
        clr.append((int(g['prompt'] or 0), int(g['completion']), g['dur']))
def ols(rows):
    import itertools
    n = len(rows); X = [[1, p / 1000, c] for p, c, _ in rows]; y = [d for *_, d in rows]
    XT = list(zip(*X)); A = [[sum(a * b for a, b in zip(r1, r2)) for r2 in XT] for r1 in XT]
    bvec = [sum(a * b for a, b in zip(r, y)) for r in XT]
    # solve 3x3
    M = [A[i] + [bvec[i]] for i in range(3)]
    for i in range(3):
        piv = M[i][i]; M[i] = [v / piv for v in M[i]]
        for k in range(3):
            if k != i: M[k] = [vk - M[k][i] * vi for vk, vi in zip(M[k], M[i])]
    return [M[i][3] for i in range(3)]
b0, bp, bc = ols(clr)
OUT['after_window']['tierB_fit_clear_complete_json'] = {'n': len(clr), 'fixed_s': round(b0, 3), 's_per_1k_prompt': round(bp, 3),
    's_per_output_token': round(bc, 4), 'tok_s': round(1 / bc, 1), 'plus_60_tokens_s': round(60 * bc, 2)}
# answer judgement / afterthought calls aborted inside an exchange's after-window
ab = collections.Counter()
for e in W:
    a, b = e['audio_end'] - 10, e['next_commit']
    for g in GB:
        if g['consumer'] in ('curiosity_answer', 'afterthought', 'exchange_appraisal') and g['error'] and a <= g['end'] <= b + 2:
            ab[(g['consumer'], g['error'])] += 1
OUT['after_window']['aborted_inside_window'] = ab.most_common()
# mull 'busy': is a reachy-iv Tier A drive or his reply in flight at the row's stamp?
mb = collections.Counter()
A_iv = [g for g in G if g['tier'] == 'a' and g['consumer'] == 'turn']
for r in EV['mind.inner_life.mull']:
    j = r['j']
    if j.get('detail') != 'busy': continue
    t = ep(j['ts'])
    iv = any(g['start'] <= t <= g['end'] + 2 for g in A_iv if g['t'].get('session') == 'reachy-iv')
    hv = any(g['start'] - 1 <= t <= g['end'] + 10 for g in A_iv if g['t'].get('session') == 'reachy')
    mb[('iv_run_in_flight' if iv else 'no_iv_call') + ('+his_reply' if hv else '')] += 1
OUT['mull_busy_context'] = mb.most_common()
json.dump(OUT, open(HERE + '/numbers.json', 'w'), indent=1, default=str)
print(json.dumps(OUT, indent=1, default=str))
