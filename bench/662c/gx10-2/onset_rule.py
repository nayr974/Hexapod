#!/usr/bin/env python3
"""Brief 662c: re-derive the clip-0 head-trim onset rule from stored PCM.

Run on gx10-2:  python3 bench/662c/gx10-2/onset_rule.py > bench/662c/gx10-2/onset-rule.txt

STORED PCM: ~/bench-archive/{80,72/b7b,72/b7c,72/b7d,78/listening,
72/listening/*single,92/listen/c*-[ABC]-*}.wav -- 103 clips, 62 distinct
clauses, all task 78's stand-in (bench/80/gx10-2/PROVENANCE.md). The live
brain stores NO TTS output PCM (tts_trace rows carry levels and timings only).

LIVE ROWS: live-clause0-rows.json, clause 0 of every gx10-1 tts_trace row with
ts >= 2026-11-28T00:00:18 (no text), read on gx10-1 with
  sqlite3 file:~/.local/share/hexapod/hexapod.db?mode=ro, source='gateway',
  json_extract(json,'$.event')='tts_trace', order by id.
"""
import array, glob, json, math, os, pathlib, wave
A = os.path.expanduser("~/bench-archive")
HERE = pathlib.Path(__file__).resolve().parent
SETS = ["80", "72/b7b", "72/b7c", "72/b7d", "78/listening"]

def clips():
    for d in SETS:
        yield from sorted(glob.glob(f"{A}/{d}/*.wav"))
    yield from sorted(glob.glob(f"{A}/72/listening/*single.wav"))
    yield from sorted(glob.glob(f"{A}/92/listen/c*-[ABC]-*.wav"))

def levels(f):
    w = wave.open(f); s = array.array("h"); s.frombytes(w.readframes(w.getnframes()))
    n = w.getframerate() // 100; out = []
    for i in range(0, len(s) - n + 1, n):
        t = sum(x * x for x in s[i:i + n]) / n
        out.append(-120.0 if t <= 0 else 10 * math.log10(t / 32768 ** 2))
    return out

def first(l, T, bound=120):
    return next((i for i, v in enumerate(l[:bound]) if v > T), None)

def q(v):
    v = sorted(v); n = len(v)
    return f"n={n} min={v[0]} p50={v[n//2]} p90={v[int(.9*n)]} max={v[-1]} mean={sum(v)/n:.1f}"

R = {os.path.relpath(f, A): levels(f) for f in clips()}
print(f"clips {len(R)}")
for label, T in (("OLD  -50 crossing - 40 ms", -50), ("NEW  -70 rise - 40 ms", -70)):
    trims, v40, v50, worst, dec = [], [], [], -200, []
    for k, l in R.items():
        o = first(l, T); cut = 0 if o is None else max(0, o - 4)
        pk = max(l); dropped = l[:cut]; trims.append(cut * 10)
        if cut == 0: dec.append(k)
        if dropped:
            m = max(dropped); worst = max(worst, m)
            if m >= pk - 40: v40.append(k)
            if m >= pk - 50: v50.append(k)
        assert cut <= next(i for i, v in enumerate(l) if v >= pk - 20)
    print(f"{label}: trims {q(trims)}; loudest dropped frame {worst:.1f} dBFS; "
          f"clips dropping a frame within 40 dB of own peak {len(v40)}, within 50 dB {len(v50)}; "
          f"zero-cut {dec}")
    if v50: print("   within 50 dB:", v50)
lead = [(first(l, -50) - first(l, -70)) * 10 for l in R.values()]
print("rise(-70) -> onset(-50):", q(lead))
ramp = []
for l in R.values():
    s = first(l, -70); r = s
    while r > 0 and -90 < l[r - 1] <= -70: r -= 1
    ramp.append((s - r) * 10)
print("sub-floor lead-in (-90..-70) before the rise:", q(ramp))

L = json.load(open(HERE / "live-clause0-rows.json"))["live"]
D = sorted(lead)[len(lead) // 2]
print(f"\nlive clause-0 rows {len(L)}; onset_ms {q([r['onset_ms'] for r in L])}")
print(f"live cut ESTIMATE = onset_ms - {D} (stored p50 rise->onset) - 40; onset > 1200 -> whole")
cuts, gains, smooth = [], [], []
for r in L:
    on = r["onset_ms"]; cut = 0.0 if on is None or on > 1200 else max(0.0, on - D - 40)
    cuts.append(round(cut))
    if cut == 0: gains.append(0); smooth.append(0); continue
    ch = r["chunks"]; bpm = r["sr"] * 2 / 1000; p = cut + 40
    starts, acc = [], 0
    for c in ch: starts.append(acc / bpm); acc += c[1]
    k = max(i for i, st in enumerate(starts) if st <= p)
    untrimmed = max(ch[j][2] + (p - starts[j]) for j in range(k + 1))
    trimmed = ch[k][2] + 40
    gains.append(round(untrimmed - trimmed)); smooth.append(round(cut * (1 - 1 / 1.18)))
print("live est cut ms:", q(cuts))
print("gain, smooth 1.18x model X*(1-1/1.18):", q(smooth))
print("gain, from the live piece arrival stamps:", q(gains),
      f"= {sum(gains)/sum(cuts):.3f} of the silence cut")
