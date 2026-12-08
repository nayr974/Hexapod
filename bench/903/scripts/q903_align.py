"""903: where the commit falls in each listed clip, by matching the clip's own 512-sample frame RMS
against the turn_cut row's recorded RMS (passed in as q903_cutrms.json) (32 frames before the commit, 16 after). Reads clips in place on
gx10-1; writes only offsets and fit errors keyed by clip name. No audio leaves this process.
k = samples from the commit to the clip's end (positive: clip ends after the commit)."""
import sys, json, wave, array, math
P = json.load(open(sys.argv[1])); CUT = json.load(open(sys.argv[3]))   # turn_marks_id -> recorded rms (48)
out = {}; CLIPS = sys.argv[4] if len(sys.argv) > 4 else '/home/ryan/voice-clips'
def fit(cs, n, rec, E):
    err = 0.0; m = 0
    for f in range(48):
        s = E - (32 - f) * 512; e = s + 512
        if e <= n:
            if s < 0: continue
            err += abs(math.log(math.sqrt(max(cs[e] - cs[s], 0.0) / 512) + 1e-6) - rec[f]); m += 1
    return err / m, m
for row in P:
    import os
    if not os.path.exists(CLIPS + '/' + row['clip']): out[row['clip']] = {'skip': 'rotated out'}; continue
    r = CUT.get(str(row['id']))
    if not r or len(r) < 48: out[row['clip']] = {'skip': 'no cut'}; continue
    rec = [math.log(v + 1e-6) for v in r[:48]]
    with wave.open(CLIPS + '/' + row['clip'], 'rb') as w:
        x = array.array('h', w.readframes(w.getnframes()))
    n = len(x); cs = [0.0] * (n + 1); acc = 0.0
    for i, v in enumerate(x):
        acc += (v / 32768.0) ** 2; cs[i + 1] = acc
    best = None
    for E in range(8 * 512, n + 1, 64):
        err, m = fit(cs, n, rec, E)
        if best is None or err < best[0]: best = (err, E, m)
    if best is None: out[row['clip']] = {'skip': 'short'}; continue
    for E in range(max(8 * 512, best[1] - 64), min(n, best[1] + 64) + 1, 4):
        err, m = fit(cs, n, rec, E)
        if err < best[0]: best = (err, E, m)
    out[row['clip']] = {'k': n - best[1], 'err': round(best[0], 4), 'nf': best[2], 'n': n}
    del x, cs
json.dump(out, open(sys.argv[2], 'w'))
e = sorted(v['err'] for v in out.values() if 'err' in v); k = sorted(v['k'] for v in out.values() if 'k' in v)
print(len(out), 'err p10/p50/p90', e[len(e)//10], e[len(e)//2], e[9*len(e)//10], 'k p10/p50/p90', k[len(k)//10], k[len(k)//2], k[9*len(k)//10])
