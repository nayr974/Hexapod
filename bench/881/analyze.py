"""881: join both arms' texts to 880's population, find content-word disagreements on his
turns, build the BLIND items (texts as X/Y by a seeded coin; key kept apart), time and group
tallies. Usage: python3 -I analyze.py <work> <runs/aN> <runs/bN> <outdir>"""
import json, os, random, re, sys, collections as C, difflib
from datetime import datetime as D
W, RA, RB, OUT = sys.argv[1:5]
P = lambda s: D.fromisoformat(s.replace('Z', '+00:00')).timestamp()
pop = {r['file']: r for r in json.load(open(os.path.join(W, 'pop2.json')))}
d = json.load(open(os.path.join(W, 'dump.json')))
A = {j['file']: j for j in map(json.loads, open(os.path.join(RA, 'out.jsonl')))}
B = {j['file']: j for j in map(json.loads, open(os.path.join(RB, 'out.jsonl')))}
SONG = ('20261206T171452.445Z', '20261206T171500.2', '20261206T171509.5', '20261206T171517.4', '20261206T171543.3', '20261206T171559.5')
def group(r):
    if r['file'].startswith(SONG): return 'media_song'
    # 12-06 17:14-19:00Z: an hour and a half of overheard song lyrics (read by eye from the texts:
    # "Fix You", "Winter Song", ...); 880's scrobble window ended 17:19:50Z. Not his speech.
    if MUSIC[0] <= r['file'] < MUSIC[1] and r.get('source') != 'voice': return 'music_stretch_overheard'
    if r.get('echo'): return 'robot_echo'
    if r.get('stt') == 'second_pass_no_speech': return 'no_speech_live'
    if r.get('stt') == 'second_pass_error' and not (r.get('text') or '').strip(): return 'live_error_no_text'
    if r.get('cls') == 'nojoin': return 'nojoin'
    if r.get('cls') == 'HIS': return 'his_addressed_face'
    if r.get('source') == 'voice' and (r.get('n_present') or 0) >= 1: return 'his_addressed_unbound'
    if r.get('source') == 'overheard' and r.get('bound_by') == 'face' and r.get('n_present') == 1: return 'his_overheard_face'
    return 'other_unlabelled'
MUSIC = ('20261206T171400', '20261206T190000')
HIS = {'his_addressed_face', 'his_addressed_unbound', 'his_overheard_face'}
NONSPEECH = {'media_song', 'robot_echo', 'no_speech_live', 'live_error_no_text'}
STOP = set("""a an the and or but so of to in on at for with from by as is are was were be been being am i you he she it we
they me him her us them my your his its our their this that these those there here what which who whom whose
do does did done have has had having not no yes yeah yep okay ok oh uh um uhm hmm mm mhm ah eh er like just
can could would should will shall may might must if then than too very really well also all any some
i'm i've i'd i'll you're you've you'd you'll he's she's it's we're we've they're they've that's there's what's
let's don't doesn't didn't can't won't isn't aren't wasn't weren't hey hi right now how when where why get got
s t d ll re ve m alright gonna wanna gotta cause kinda sorta why'd how'd where'd who'd""".split())
NUM = {str(i): w for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve'.split())}
def toks(s):
    s = (s or '').lower().replace('-', ' ').replace('’', "'")
    return [NUM.get(t, t) for t in re.findall(r"[a-z0-9']+", s) if t.strip("'")]
def content_diff(a, b):
    ta, tb = toks(a), toks(b)
    sm = difflib.SequenceMatcher(a=ta, b=tb, autojunk=False)
    da, db = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != 'equal':
            da += ta[i1:i2]; db += tb[j1:j2]
    ca = [t for t in da if t not in STOP]; cb = [t for t in db if t not in STOP]
    return (bool(ca or cb), ca, cb)
turns = sorted([t for t in d['turns'] if t['session_id'] == 'reachy'], key=lambda t: t['ts'])
def ctx(r):
    if not r.get('tts'): return {}
    t0 = P(r['tts']); out = {}
    prev = [t for t in turns if t['role'] == 'assistant' and 0 < t0 - P(t['ts']) < 120]
    nxt = [t for t in turns if t['role'] == 'assistant' and 0 <= P(t['ts']) - t0 < 60]
    usr = [t for t in turns if t['role'] == 'user' and 0 < P(t['ts']) - t0 < 300 and t['id'] != r.get('turn_id')]
    if prev: out['robot_before'] = prev[-1]['text']
    if nxt: out['robot_reply'] = nxt[0]['text']
    if usr: out['his_next_turn'] = usr[0]['text']
    return out
rows = []
for f in sorted(pop):
    r = pop[f]; g = group(r)
    a, b = A.get(f, {}), B.get(f, {})
    rows.append(dict(file=f, dur=r['dur'], group=g, source=r.get('source'), live_text=r.get('text'),
                     a=a.get('text', ''), b=b.get('text', ''), a_ms=a.get('ms'), b_ms=b.get('ms'),
                     a_err=a.get('err'), b_err=b.get('err'), turn_id=r.get('turn_id'), tts=r.get('tts')))
os.makedirs(OUT, exist_ok=True)
json.dump(rows, open(os.path.join(OUT, 'texts.json'), 'w'), indent=0)
his = [x for x in rows if x['group'] in HIS]
rng = random.Random(881)
items, key = [], {}
for x in his:
    dif, ca, cb = content_diff(x['a'], x['b'])
    x['content_diff'] = dif
    if not dif: continue
    iid = f"i{len(items)+1:03d}"
    flip = rng.random() < 0.5
    X, Y = (x['b'], x['a']) if flip else (x['a'], x['b'])
    key[iid] = {'file': x['file'], 'X': 'B' if flip else 'A', 'Y': 'A' if flip else 'B'}
    items.append({'id': iid, 'heard_how': 'spoken to the robot' if x['source'] == 'voice' else 'overheard (not addressed to the robot)',
                  'seconds': x['dur'], 'X': X, 'Y': Y, **ctx(pop[x['file']])})
json.dump(items, open(os.path.join(OUT, 'blind_items.json'), 'w'), indent=1)
json.dump(key, open(os.path.join(os.path.dirname(OUT), 'keys', 'blind_key.json'), 'w'), indent=0)
print('groups', dict(C.Counter(x['group'] for x in rows)))
print('his clips', len(his), 'content-word disagreements', len(items))
