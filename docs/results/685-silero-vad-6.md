# 685: Silero VAD 6 against 5 -- not swapped, at any threshold

Brief 685 (Ryan: "why are we using silero vad 5, not 6?"; on the offer of a
comparison with a swap only if 6 is clearly better, "Yes please"). A
measurement with a conditional swap. Box gx10-2, worktree `wt-685` from
origin/main f701e67e, 2026-11-28T23:29:06Z..23:30:22Z (`date -u` around the
run). Raw: `bench/685/raw/`. No audio and no transcript text is committed.

**Verdict: the bar is NOT met, nothing is swapped.** The failing line is
**"no more false opens"**: on the robot's own voice at mic levels v5 does not
or barely opens at, v6 opens more -- **-40 dB: 30 opens (v5) against 46 (v6);
-50 dB: 0 against 5**; 142 against 169 over every own-voice and no-speech
clip. A second line fails on its paired reading (v6-minus-v5 close p95 is
**+0.096 s**, three windows later). Everything else favours v6: 8 fewer
misses, opens earlier, 14 % less CPU per window. **A threshold arm (section
6a, v6 at 0.55/0.60/0.65/0.70) does not rescue it**: no setting gets false
opens down to 142 (best 155 at 0.70, which then misses 61), and every one
fails the paired close p95.

## 1. The v6 file, taken as v5's was

v5's route (`deploy/models.md` row 5 and its note; `vad.py`'s header): the
`silero_vad.onnx` out of PyPI's `silero_vad-5.1.2` wheel, downloaded and
unpacked, never installed (the package hard-depends on torch). v6 the same way,
into a new empty scratch dir; unpacked with `unzip -j`; read only through
onnxruntime under `python -I` (`bench/685/raw/provenance.txt`):

| | v5 (live) | v6 |
|---|---|---|
| wheel | silero_vad-5.1.2 (`deploy/models.md`) | **silero_vad-6.3**, newest 6.x on PyPI (`curl https://pypi.org/pypi/silero-vad/json`; uploaded 2026-11-23T09:19:47) |
| URL | `.../py3/s/silero-vad/silero_vad-5.1.2-py3-none-any.whl` | `https://files.pythonhosted.org/packages/45/e4/5b8e7edbd7dd64c56a5f2b6794cef3479a9cf6953cd369386a94e5a45f21/silero_vad-6.3-py3-none-any.whl` |
| wheel sha256 | `93b41953...cdfdf661` | `4ac390372ab796e13051684f3f61bb87e2ee49ed947626285f4d55a19e6a3b90` (= PyPI's digest), 7,169,709 B |
| `silero_vad.onnx` sha256 | `2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f`, 2,327,524 B | `f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31`, 2,204,103 B (= the wheel's RECORD) |

**Signature** (`python -I bench/685/signature.py <v5> <v6>`, onnxruntime
1.29.0, `bench/685/raw/signature.txt`): both take `input` float [None,None],
`state` float [2,None,128], `sr` int64 [] and give `output` float [*,1] and
`stateN`; v6 names its symbolic dims (`['batch',1]`, `[2,'batch',128]`) where
v5 (producer spox) leaves them unnamed. 6.3's own `OnnxWrapper` (read as
text) still feeds 64 context + 512 window and a `(2,batch,128)` state, so the
gateway's `[1,576]`/`[2,1,128]`/int64 feed is v6's contract unchanged. **No
difference; not a STOP.** (`silero_vad.onnx` is what `load_silero_vad(onnx=True)`
loads; the wheel's opset-15 and `h`/`c` sequence exports are not like-for-like.)

## 2. Clips

Copied read-only from gx10-1 to gx10-2 scratch (`sh bench/685/pull.sh <scratch>`: `scp`, store mode=ro), removed at the end.

| kind | n | what |
|---|---|---|
| speech | **981** | clip ring `~/voice-clips` (1,000 files, 92 MB), whose `turn_marks` row (`ledger` source `gateway`, joined on `clip_path`, store mode=ro under `timeout 120`) has `second_pass_chars` or `streaming_chars` > 0 |
| no_speech (kept) | **2** | ring clips with `stt_source='second_pass_no_speech'` |
| unknown | 17 | 14 with `second_pass_error` and no streaming text, 3 with no row; excluded from both false opens and misses |
| own_voice_297 | 20 | results 297's own-voice spans rebuilt with 297's own `room`/`attenuate` and seeds: the robot reply `~/bench-archive/103/len-p90-108c.wav` at -20 dB (10) and -50 dB (10) in 62 s of room; the robot part only |
| own_voice_head | 200 | "any since": the live voice's own audio, brief 662d's clause-head ring (`~/.local/state/hexapod/clause-heads`, 50 slots), resampled 24->16 kHz, at -20/-30/-40/-50 dB between 2 s of 297's room |
| no_speech_297 | 20 | 297's room44/room60 heads (43.7 s, 62 s of room) |

No ring clip is the robot's voice by text (`join.py`: 1 of 997 has >= 50 %
of its trigrams in the preceding reply, and it is him quoting it). The onset
file (`speech-onset.json`) is a stamp, no audio. **Caveat**: 894 ring clips
start at v5's live onset minus 0.5 s pre-roll (`bound='onset'`); 103 are whole.

## 3. The run

`OMP_NUM_THREADS=1 nice -n 10 .venv/bin/python -I bench/685/compare.py --v5
/home/ryan/build/silero-vad/silero_vad.onnx --v6 <scratch>/model6/silero_vad.onnx
--clips ... --joined ... --heads ... --archive103 ~/bench-archive/103 --out ...`
then `python3 -I bench/685/analyse.py raw/per-clip.jsonl raw/cpu.json >
raw/analyse.txt`. The gateway's own `brain.gateway_voice.vad.SileroVad` from
this worktree (asserted), fed in 1,024-byte (32 ms) frames, a fresh instance
per clip per model, order alternating clip by clip, 1.0 s of zeros after each
clip so a close can resolve. Knobs are the live ones (gx10-1's `brain.env`
overrides only `BRAIN_VOICE_MIN_SILENCE_S=0.5`): threshold 0.5, strong 0.70,
min speech 0.10 s, min silence 0.5 s, max silence 2.0 s, max turn 12.0 s, one
intra-op thread. 75.3 s user, max RSS 718 MB (`raw/compare-time.txt`).

**Per clip, every open and close instant**: `bench/685/raw/per-clip.jsonl`.

## 4. Results (`bench/685/raw/analyse.txt`)

**v6 minus v5, seconds**, the 923 speech clips both opened:

| | min | p05 | p50 | mean | p95 | max | v6 earlier / same / later |
|---|---|---|---|---|---|---|---|
| first open | -6.144 | -0.192 | 0.000 | -0.029 | **0.000** | +2.528 | 272 / 617 / 34 |
| last close | -3.488 | -0.221 | **0.000** | -0.030 | **+0.096** | +3.488 | 426 / 328 / 169 |

Absolute: open p50/p95 0.448/1.830 (v5), 0.416/1.498 (v6); close 2.016/8.032, 1.984/8.000.

**False opens** (any open on a clip with no speech of his):

| set | n | v5 opens (clips) | v6 opens (clips) |
|---|---|---|---|
| kept no-speech 2, 297 room 20, 297 robot -50 dB 10 | 32 | 0 | 0 |
| 297 robot -20 dB | 10 | 10 (10) | 10 (10) |
| clause heads -50 dB | 50 | **0** | **5 (5)** |
| clause heads -40 dB | 50 | **30 (30)** | **46 (44)** |
| clause heads -30 dB | 50 | 49 (45) | 57 (50) |
| clause heads -20 dB | 50 | 53 (49) | 51 (50) |
| **total** | 242 | **142** | **169** |

**Misses** (speech clip, zero opens), n = 981: **v5 47, v6 39**; v5 alone
misses 19, v6 alone 11. By live bound: v5 18 onset + 29 no_onset; v6 14 + 25.

**Pauses >= 0.128 s inside an open utterance** (>= 4 sub-threshold windows
that resume before the close), speech clips: v5 **377** in 242 clips, v6
**430** in 274 clips; length p50 7 windows (0.224 s) both, max 15; 90.2 s
against 104.8 s in all. v6 reports more of the pauses 672's speculation keys
on. Opens per speech clip: 978 (v5) against 995; clips with more than one
open 35 against 42.

**CPU per window** (`time.thread_time_ns` around each 1,024-byte `feed` =
one window and the rules half, 236,550 feeds each): v5 mean 82.34 us, p50
75.63, p95 81.58, p99 106.26; v6 mean **70.75**, p50 63.94, p95 68.64, p99
81.40. **v6/v5 = 0.859.**

**Disagreements > 3 windows** (0.096 s) on first open or last close: 215 of
981 speech clips (30 one model never opens, 85 open, 127 close); ten were named
in this section's first version (git history), trimmed for 685b's room.

## 5. The bar, line by line

| line | measured | |
|---|---|---|
| no more false opens | v5 142, v6 **169**; heads at -40 dB 30 -> 46, -50 dB 0 -> 5; real kept no-speech 0 / 0 (n = 2) | **FAIL** |
| no more misses | v5 47, v6 39 (but 11 clips v6 alone misses) | pass |
| closes no later at median and p95 | paired v6-v5: p50 0.000, **p95 +0.096**; absolute p50 1.984 vs 2.016, p95 8.000 vs 8.032 | **FAIL** paired, pass absolute |
| opens no later by > 1 window at p95 | paired p95 0.000 | pass |
| CPU within a fifth | 0.859 | pass |

## 6. Swap or not

**Not swapped.** At 0.5 v6 hears more of him (8 fewer misses, earlier opens)
and more of the robot (+16 opens at -40 dB, +5 at -50 dB, where 297 put v5's
floor between -40 and -45). Nothing in `deploy/`, `vad.py`, `models.lock` or
the live brain changed; v5 stays.

Limits: two real no-speech clips, so false opens rest on the robot's own audio
at fixed levels; 894 ring clips were cut at v5's onset (misses biased to v5).
No personality.md audit row covers the up-path detector; none moved.

## 6a. The threshold arm (coordinator, after the first report)

**The gateway has one threshold**: `SileroVad.decide` counts `prob >=
threshold` as voiced and anything below toward the close (no `threshold -
0.15`), so open and close move 1:1; `strong_threshold` stays 0.70 in every arm.

Same clips re-pulled (`pull.sh`; 1,000 of 1,000 ring ids as before; the
head ring's newest slot 22:20:38Z predates both pulls), v6 re-downloaded
(same sha256s), six arms in one run rotating order, 23:35:07Z..23:37:48Z:
`compare.py ... --arm v5@0.5 --arm v6@0.5 --arm v6@0.55 ... --arm v6@0.70`,
then `python3 -I bench/685/analyse_arms.py raw/arms/per-clip.jsonl
raw/arms/cpu.json` (160 s user, max RSS 1.09 GB). v5@0.5 reproduces the first
run exactly (142 / 47 / 377). Deltas paired against v5@0.5, seconds:

| arm | false opens (<=142) | at -40 / -50 dB | misses (<=47) | open d p95 (<=+0.032) | close d p50 / p95 (<=0) | pauses (>=377) | CPU ratio (<=1.2) | bar |
|---|---|---|---|---|---|---|---|---|
| v5 @ 0.50 | 142 | 30 / 0 | 47 | -- | -- | 377 | 1.000 | base |
| v6 @ 0.50 | 169 | 46 / 5 | 39 | +0.000 | +0.000 / **+0.096** | 430 | 0.850 | fails FO, close |
| v6 @ 0.55 | 164 | 43 / 2 | 43 | +0.032 | -0.032 / **+0.064** | 449 | 0.849 | fails FO, close |
| v6 @ 0.60 | 162 | 41 / 2 | **48** | +0.032 | -0.032 / **+0.032** | 449 | 0.841 | fails FO, misses, close |
| v6 @ 0.65 | 160 | 39 / 2 | **54** | **+0.064** | -0.032 / **+0.032** | 452 | 0.851 | fails FO, misses, close, open |
| v6 @ 0.70 | **155** | 36 / 0 | **61** | **+0.128** | -0.032 / **+0.032** | 467 | 0.848 | fails FO, misses, close, open |

**No setting meets the whole bar; nothing is swapped.** Raising v6's threshold
trades misses for false opens before it reaches v5's count (0.60: 48 misses,
162 opens; 0.70: 61 misses, 155). False opens bind at every threshold.

## 7. Deviations: one `scp` to gx10-1's `/dev/stdin` named a device, created no file.

## 8. 685b: v5 and v6 fused (2026-12-04) -- no arm meets the bar, nothing built

v6 = **silero_vad-6.3**, still PyPI's newest 6.x (same sha256s). 685's clips are
gone, so one `pull.sh` took today's by its rule: speech 980 (685: 981), no-speech
2 (2), unknown 18 (17), 297 sets 40 (40), heads 200 x 4 levels (50 x 4). Each arm
against THIS run's v5; CPU-fifth waived (planning). `compare.py`'s `FusedVad`
feeds the fused probability to the unchanged `decide` window by window (`v6min`:
v6 while closed, MIN while open); `max@0.6` is 0.6 open and close. `OMP_NUM_THREADS=1
nice -n 10 python -I bench/685/compare.py ... --arm v5@0.5 --arm v6@0.5 --arm
mean@0.5 --arm min@0.5 --arm v6min@0.5 --arm max@0.5 --arm max@0.6`,
21:43:59Z..21:53:56Z, 0 pytest before/after, 601 s user, RSS 2.76 GB; `python3
-I bench/685/analyse_b.py raw/b/per-clip.jsonl raw/b/cpu.json` (`raw/b/analyse.txt`).

| arm | false opens / 842 | -40 / -50 dB | misses / 980 | open d p50/p95 | close d p50/p95 | pauses | CPU us mean (ratio) | bar |
|---|---|---|---|---|---|---|---|---|
| v5 | 547 | 137 / 1 | 34 | -- | -- | 535 | 86.97 (1.00) | base |
| v6 | **609** | 173 / 12 | 29 | 0 / +0.064 | -0.032 / **+0.096** | 702 | 71.08 (0.82) | fails FO, close |
| MEAN | **574** | 156 / 0 | 30 | 0 / 0 | 0 / **+0.032** | 571 | 147.93 (1.70) | fails FO, close |
| MIN | 542 | 128 / 0 | **47** | 0 / +0.096 | -0.032 / 0 | 667 | 147.45 (1.70) | fails misses |
| v6-opens-MIN-stays | **629** | 183 / 13 | 29 | 0 / +0.064 | -0.032 / 0 | 704 | 148.47 (1.71) | fails FO |
| MAX @0.5 | **606** | 176 / 12 | 17 | 0 / 0 | 0 / **+0.128** | 548 | 147.73 (1.70) | fails FO, close |
| MAX @0.6 | **591** | 159 / 11 | 28 | 0 / +0.032 | 0 / **+0.032** | 579 | 147.93 (1.70) | fails FO, close |

MIN alone holds false opens and the close, and misses 47 against 34. **Planning's
MAX expectation is disproved on the count, upheld on the line**: MAX@0.5 opens
606 times to v6's 609 (one MAX open spans two v6 opens on 8 clips), never shut
where v6 opens (588 clips to 583), and both MAX arms fail false opens. Both
models cost ~148 us/window, 1.70x v5. v5's 547 is not 142: 4x the heads, new ones.
