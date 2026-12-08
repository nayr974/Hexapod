"""903 populations (D from Q rows of q903_gather.py + clip headers of q903_cliplen.py).
FINISHED  = his addressed capture (became admitted, or the last capture of a merged run), a reply row
            exists for its run, silence-path commit (512 ms), no onset by anyone within 2 s of the commit
            (no 4x>=0.5 VAD run in the turn_cut post window, next capture's onset >= 2 s after).
CONTINUED = a commit he continued from, same speaker:
            (m) a merged run's non-last captures (the next capture folded into the same run);
            (b) a barge (speech_cancelled barge/barge_in or run_aborted barge_in) on its run < 2 s after
                the commit, whose next capture is the same speaker and was admitted or merged.
            (x) extension, reported apart: next capture of the same speaker with onset < 2 s after the commit.
Onset of the NEXT capture (turn_started_utc is the buffer re-arm ~0.06 s after the previous commit, not
his onset, so it is not used as one): bound 'onset' -> the clip starts pre_roll (0.65 s) before the marked
onset and ends ~512 samples after its commit (median RMS fit), so onset = commit_wall - (n-512)/16000 + pre_roll
(lo = hi). Bound 'no_onset' -> lo = clip start (commit_wall - n/16000), hi = first_partial/speech_end wall.
CONTINUED (x) needs hi < 2 s after the commit; FINISHED needs lo >= 2 s (or no next capture).
Writes q903_pop.json: [{clip, pop, why, gap_s, commit_ms, n_frames}] -- no text, no labels."""
import json, sys, collections as C, datetime as dt
R = json.load(open(sys.argv[1])); L = json.load(open(sys.argv[2]))
T = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
M = [r for r in R['marks'] if r['anchor_ts'] and r['m'].get('commit') is not None]
for r in M:
    r['cw'] = T(r['anchor_ts']) + r['m']['commit'] / 1000
    n = L.get(r['clip_name'] or '', [None])[0]
    fp = [T(r['anchor_ts']) + r['m'][k] / 1000 for k in ('first_partial', 'speech_end') if k in r['m']]
    if n and r['bound'] == 'onset' and r['pre_roll'] is not None:
        r['on_lo'] = r['on_hi'] = r['cw'] - (n - 512) / 16000 + r['pre_roll']
    else:
        r['on_lo'] = r['cw'] - n / 16000 if n else None
        r['on_hi'] = min(fp) if fp else None
cut = {c['turn_marks_id']: c for c in R['cut'] if c.get('turn_marks_id')}
reply = set(x[0] for x in R['reply_runs'] if x[1] in ('audio_end', 'barge', 'closed', 'tts_cancel'))
bys = C.defaultdict(list)
for r in M: bys[r['socket']].append(r)
for s, Ls in bys.items():
    Ls.sort(key=lambda r: r['cw'])
    for a, b in zip(Ls, Ls + [None]): pass
    for i, a in enumerate(Ls): a['nxt'] = Ls[i + 1] if i + 1 < len(Ls) else None
def gap(r, w='on_hi'): return None if not r['nxt'] or r['nxt'][w] is None else r['nxt'][w] - r['cw']
def post_onset(r):
    c = cut.get(r['id'])
    if not c or len(c.get('prob') or []) < 48: return None
    run = 0
    for x in c['prob'][32:48]:
        run = run + 1 if x >= 0.5 else 0
        if run >= 4: return True
    return False
sil = lambda r: 500 < r['m']['commit'] < 525
onbox = lambda r: r['clip_name'] in L and L[r['clip_name']][1] == 16000
byrun = C.defaultdict(list)
for r in M:
    if r['run_id']: byrun[r['run_id']].append(r)
barge_t = C.defaultdict(list)
for c in R['cancelled']:
    if c.get('reason') in ('barge', 'barge_in') and c.get('run_id'): barge_t[c['run_id']].append(T(c['ts']))
for c in R['aborted']:
    if c.get('reason') == 'barge_in' and c.get('run_id'): barge_t[c['run_id']].append(T(c['ts']))
pop = {}; tally = C.Counter()
for run, caps in byrun.items():
    caps.sort(key=lambda r: r['cw'])
    if all(r['became'] == 'merged' for r in caps) and len(caps) > 1:
        for a in caps[:-1]:
            b = a['nxt']
            if b is None or b not in caps: tally['m: next capture not in the same run'] += 1; continue
            if a['spk'] == 0 or a['spk'] != b['spk']: tally['m: speaker differs/none'] += 1; continue
            pop[a['id']] = ('CONTINUED', 'merged')
for r in M:
    if r['id'] in pop or r['became'] not in ('admitted', 'merged'): continue
    bt = [t - r['cw'] for t in barge_t.get(r['run_id'], [])]
    if bt and min(bt) < 2.0 and r['nxt'] and r['nxt']['spk'] == r['spk'] and r['spk'] and r['nxt']['became'] in ('admitted', 'merged'):
        pop[r['id']] = ('CONTINUED', 'barge<2s')
for r in M:
    if r['id'] in pop: continue
    g = gap(r)
    if g is not None and g < 2.0 and r['nxt']['spk'] == r['spk'] and r['spk']:
        pop[r['id']] = ('CONTINUED_X', 'same-speaker onset<2s, ' + (r['became'] or 'none'))
for r in M:
    if r['id'] in pop or not r['run_id'] or r['run_id'] not in reply: continue
    caps = byrun[r['run_id']]
    if not (r['became'] == 'admitted' or (r['became'] == 'merged' and r is max(caps, key=lambda x: x['cw']))): continue
    g = gap(r, 'on_lo'); po = post_onset(r)
    if po is None: tally['f: no full turn_cut'] += 1; continue
    if po: tally['f: onset in 512 ms post window'] += 1; continue
    if r['nxt'] and g is None: tally['f: next onset unknown'] += 1; continue
    if g is not None and g < 2.0: tally['f: next onset < 2 s'] += 1; continue
    pop[r['id']] = ('FINISHED', r['became'])
rows = []
byid = {r['id']: r for r in M}
for i, (p, why) in pop.items():
    r = byid[i]
    if not sil(r): tally[f'{p}: not silence path (commit-anchored/fallback)'] += 1; continue
    if not onbox(r): tally[f'{p}: clip not in ring'] += 1; continue
    g = gap(r)
    rows.append({'id': i, 'clip': r['clip_name'], 'pop': p, 'why': why, 'gap_s': None if g is None else round(g, 3),
                 'commit_ms': r['m']['commit'], 'n': L[r['clip_name']][0], 'pre_roll': r['pre_roll'], 'bound': r['bound']})
print('candidates', C.Counter(p for p, _ in pop.values()))
print('kept (silence path, clip in ring)', C.Counter((x['pop'], x['why']) for x in rows))
print('excluded', dict(tally))
json.dump(rows, open(sys.argv[3], 'w'))
