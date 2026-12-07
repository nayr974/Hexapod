"""881 (3)(4): timing per clip by his lengths, outputs on the non-speech / robot group, empties,
arm A against the live second-pass text. Usage: python3 -I stats.py <analysis-dir>"""
import json, os, sys, statistics as S, collections as C
rows = json.load(open(os.path.join(sys.argv[1], 'texts.json')))
HIS = {'his_addressed_face', 'his_addressed_unbound', 'his_overheard_face'}
his = [x for x in rows if x['group'] in HIS]
def pct(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]
def bucket(s): return '<2s' if s < 2 else ('2-4s' if s <= 4 else '>4s')
print('his clips', len(his), 'by length', dict(C.Counter(bucket(x['dur']) for x in his)))
for arm in ('a', 'b'):
    for b in ('<2s', '2-4s', '>4s', 'all'):
        v = [x[arm + '_ms'] for x in his if b == 'all' or bucket(x['dur']) == b]
        print(f"time {arm} {b:5} n={len(v)} p50={pct(v,50):.1f} p95={pct(v,95):.1f} max={max(v):.1f} over400={sum(t>400 for t in v)}")
    allv = [x[arm + '_ms'] for x in rows]
    print(f"time {arm} all1000 p50={pct(allv,50):.1f} p95={pct(allv,95):.1f} max={max(allv):.1f} over400={sum(t>400 for t in allv)}")
    print(f"empty {arm} his={sum(not x[arm].strip() for x in his)} errors={sum(bool(x[arm+'_err']) for x in rows)}")
print('A == live text (his, exact)', sum(x['a'].strip() == (x['live_text'] or '').strip() for x in his), 'of', len(his))
for g in ('no_speech_live', 'live_error_no_text', 'robot_echo', 'media_song', 'music_stretch_overheard'):
    gx = [x for x in rows if x['group'] == g]
    print(f"group {g} n={len(gx)} A_output={sum(bool(x['a'].strip()) for x in gx)} B_output={sum(bool(x['b'].strip()) for x in gx)}")
    if len(gx) <= 12:
        for x in gx: print('   ', x['file'][:20], x['dur'], 'A:', repr(x['a'][:60]), 'B:', repr(x['b'][:60]))
print('his clips where one arm is empty and the other is not:')
for x in his:
    if bool(x['a'].strip()) != bool(x['b'].strip()):
        print('   ', x['file'][:20], x['dur'], 'A:', repr(x['a'][:70]), 'B:', repr(x['b'][:70]))
import re
t = [x for x in rows if x['dur'] >= 9.99]
print('10.0s clips', len(t), 'A empty', sum(not x['a'].strip() for x in t), 'B empty', sum(not x['b'].strip() for x in t))
be = [x for x in rows if not x['b'].strip() and x['a'].strip()]
print('B empty where A has text', len(be), 'of which 10.0s', sum(x['dur'] >= 9.99 for x in be))
for arm in 'ab':
    print('spellings', arm, dict(C.Counter(m.lower() for x in rows for m in re.findall(
        r'\b(Reachy|Richie|Ritchie|Ricci|Ricie|Reggie|Michi|Allison|Alison|Rosa|Rosar|robot)\b', x[arm], re.I))))
