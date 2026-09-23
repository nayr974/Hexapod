# Results 72: the inter-clause gap on the TTS service side (gx10-2)

Box gx10-2, 2026-09-23. Offline of Ryan's session throughout: the Part B window
was called by the planning session while Ryan was away, and every request in it
was a bench clause, never his.

## What the 560 ms is

Task 71 established that the service serialises on a global `_model_lock` held
across the whole synthesis, and that the gap between clauses was one first-chunk
latency after the previous clause's stream ended — about 560 ms on gx10-1's
clock, with no service-side record to split it. Part A gave the service a clock.
Part B measured what `chunk_size` buys.

**The split, warm, one request in flight** (A.3, `chunk_size` 8):

| component | ms | share |
|---|---|---|
| accept → lock acquired | 0.414 | — |
| setup before generation (seed, text split, voice-clone prompt) | ~91.5 | 16 % |
| prefill | 28.7 | 5 % |
| chunk-0 decode | 436.9 | **78 %** |
| accept → first chunk | 557.1 | |
| client first byte | 563.0 | + transport |

gx10-1 measured 559.3–595.2 ms from the other end. **`chunk_size` scales the
78 %. The lock contributes 0.05 ms when one request is in flight, so the lock arm
is about concurrency and not about this number at all.**

## Part B: what `chunk_size` buys under today's load

Twelve clauses per arm, drawn from the cutter's real length bands (four at 20–40
characters, four at 40–60, four at 60–70), one at a time with the previous fully
drained and 30 s between requests. Keep rule: Tier B idle for the whole request
on a 1 Hz record sampled during the window (`B-tierb-1hz.tsv`, 1,890 samples).
A request with no samples counts as not idle — absence of a reading is not
evidence of quiet.

| chunk_size | kept/excl | first byte p50 | p95 | engine first chunk p50 | prefill p50 | chunk-0 decode p50 | setup p50 | setup share | cadence p50 | cadence p95 | median slack | worst slack | underruns |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 12/0 | **360.9 ms** | 385.0 | 358.0 | 31.3 | 216.5 | 105.8 | 30 % | 0.6859 | 0.7 | 82.1 ms | -174.9 ms | **1/12** |
| 6 | 12/0 | **469.6 ms** | 504.7 | 467.0 | 30.7 | 326.0 | 107.7 | 23 % | 0.6896 | 0.8 | 127.8 ms | -102.6 ms | **1/12** |
| 8 | 11/1 | **585.6 ms** | 600.2 | 582.9 | 30.8 | 434.4 | 110.4 | 19 % | 0.6931 | 0.7 | 172.3 ms | 146.9 ms | **0/11** |

Cadence is the engine's own `decode_ms` against the `audio_ms` **in the same
chunk**, not a step rate. Slack is the margin between a chunk's decode and the
audio already delivered; negative slack is an underrun by the engine's own clock.

### The finding

**`chunk_size` 4 buys 225 ms of first-byte latency and spends the margin that
absorbs a slow chunk.**

First-byte scales almost exactly with the chunk: chunk-0 decode is 216 / 326 /
434 ms at 4 / 6 / 8. That reproduces results 06 Part C independently — it
measured 0.348 s at 4 standalone, this measures 0.361 s.

What Part C could not say, and this can, is **why** 4 was rejected under load.
It is not throughput: median cadence is the same at every size (≈0.69 s of wall
per second of audio), so the engine comfortably beats real time in aggregate at
all three. What differs is **slack** — median 82 ms at 4, 128 at 6, 172 at 8.

A single slow chunk is what breaks it. Both underruns were spikes against their
own arm's median, not general slowness:

    chunk_size 4, 66-char clause, 11 chunks of 320 ms
      idx 0-8   decode 213-254 ms   slack +66 to +107 ms
      idx 9     decode 330.6 ms     slack  -10.6 ms   UNDERRUN
      idx 10    decode 494.9 ms     slack -174.9 ms   UNDERRUN

    chunk_size 6, 50-char clause, 7 chunks of 480 ms
      idx 5     decode 582.6 ms     slack -102.6 ms   UNDERRUN

A 495 ms decode hides behind 640 ms of audio and does not hide behind 320 ms.
Both underruns landed late in long clauses. At 8, no kept request underran and
the tightest margin was +146.9 ms.

**Setup before generation is flat in absolute terms** — 106, 108, 110 ms at
4, 6, 8 — so it does not shrink with the chunk and its share grows as the chunk
falls: **30 % of first-chunk cost at 4**, 23 % at 6, 19 % at 8. If 4 is ever
chosen, that 106 ms is the next thing to attack, and it is not decode: it is the
seed, the text split and the voice-clone prompt load.

### An honest limit on the underrun counts

1/12 at 4 and 1/12 at 6 is **one request each**. That is enough to show the
failure mode exists and is size-dependent. It is not enough to rate how often it
happens, and no probability should be read off it. Twelve clauses per arm was the
brief's design and it answers "can this happen at this size", not "how often".

### B.3 seed stability

Same clause three times at the pinned seed 1234, per arm:

| chunk_size | result |
|---|---|
| 4 | byte-identical across all three |
| 6 | byte-identical across all three |
| 8 | byte-identical across all three |

The unit header (line 493) records that seed stability across `chunk_size` was
never tested. It has now been tested at three values and holds at all of them.

This also settles something about the excluded rows: contention changed their
latency and not their audio, so the listening files built from contended requests
are still the right sound.

### B.4 the listening set

`~/bench-archive/72/listening/`, 24 kHz mono WAV:

| file | seconds | sha256 |
| chunk4-single.wav | 3.52 | `bb082c52f58f8e31bd24e2ca7df5d204…` |
| chunk4-three-clause.wav | 13.762 | `332356d36d448fe3909f375b41ece5c0…` |
| chunk6-single.wav | 3.52 | `6de36526b46ca86b81a4129feddeac42…` |
| chunk6-three-clause.wav | 13.979 | `af46fea068b5b1a24b0ebbc5bdaa43b4…` |
| chunk8-single.wav | 3.52 | `ba1b773ac4acd39b244fe168cf684fd3…` |
| chunk8-three-clause.wav | 14.211 | `788ddd3e9b42adffe4a5489e1f5a7686…` |

The three-clause files are three requests back to back, spliced with that arm's
**p50 first byte** as silence: 360.9 ms at 4, 469.6 at 6, 585.6 at 8. Quality is
Ryan's judgement; the numbers above are not a substitute for it.

**These were rebuilt.** The first pass spliced each request's own first-byte
time, and two of those were Tier B contended — a 2,803 ms pause at 4 and 3,448 ms
at 8, against arm medians of 361 and 586 ms. Ryan would have been judging a pause
the service does not normally produce. The rebuild used the arm p50 and recorded
the idle check per request, which the first pass omitted; the superseded entries
are kept in `B4-listening-index.json` under `three_clause_superseded`. The
regeneration reproduced the contention (2,768 ms and 2,323 ms, both flagged not
idle), which is what confirms the outliers were Tier B and not the TTS.

## B.5: how often, at n=60 per size — and the answer is not about `chunk_size`

Sixty requests each at `chunk_size` 4 and 8, the twelve clauses five times each,
30 s apart (B.1's spacing kept deliberately: B.5 compares a distribution against
B.1's, and changing the spacing would change the thermal and cache conditions
under which decode happens). Same keep rule. Six rows excluded per arm for Tier B
contention.

### Underrun rate, kept rows (Tier B idle for the whole request)

| chunk_size | per-chunk underruns | cumulative underruns | cumulative min p50 | p10 | min |
|---|---|---|---|---|---|
| 4 | **0/54** | **19/54** | +8.8 ms | −10.0 | **−26.5** |
| 8 | **0/54** | **0/54** | +112.8 ms | +83.5 | +75.9 |

**The two definitions disagree in the opposite direction from B.1, and that is
the finding.** In B.1 the per-chunk definition flagged two underruns and the
cumulative one confirmed only a single one — it overstated. In B.5 the per-chunk
definition flagged **none** and the cumulative one found **nineteen** at
`chunk_size` 4 — it understated, badly.

The reason is the shallow buffer. At size 4 the cumulative level sits at +8.8 ms
p50, so it hovers at the line; deficits far too small to trip the per-chunk test
(no single chunk exceeds the previous chunk's 320 ms of audio) still accumulate
past zero. **The per-chunk test can only see spikes. Slow accumulation is
invisible to it, and slow accumulation is what a shallow buffer dies of.**

### But the magnitudes are small, and a prebuffer clears them

A cumulative minimum below zero means the engine fell behind a **zero-prebuffer**
playback model. How many requests actually drain a buffer, against prebuffer
depth:

| prebuffer held before playback | size 4 drains | size 8 drains |
|---|---|---|
| 0 ms | 19/54 | 0/54 |
| 10 ms | 6/54 | 0/54 |
| 25 ms | 2/54 | 0/54 |
| 50 ms | **0/54** | 0/54 |
| 200 ms (the sentence pause) | **0/54** | 0/54 |

Worst cumulative minimum over the whole run is **−26.5 ms** at size 4, so 26 ms
of prebuffer clears every request in it. With the 200 ms sentence pause that
gx10-1's model already counts, **neither size underruns at all with Tier B idle.**

### What does drain the buffer: Tier B

The twelve excluded rows are not a footnote. Their cumulative minima:

| chunk_size | contended rows | cumulative minimum range |
|---|---|---|
| 4 | 6 | **−2886.7** to −7.1 ms |
| 8 | 6 | **−1706.3** to +120.1 ms |

**Tier B contention drains the buffer by seconds, at both sizes.** That is two
orders of magnitude larger than anything `chunk_size` does, and it is not a
`chunk_size` problem — it is two models sharing one GB10. Every per-chunk
underrun B.5 saw, at either size, was in a contended row: 5 of 5 at size 4 and
5 of 5 at size 8, none with Tier B idle.

### First byte, both clocks

| chunk_size | client p50 | p90 | p99 | max | service p50 | p90 | max |
|---|---|---|---|---|---|---|---|
| 4 | 354.6 | 373.7 | 444.4 | 495.0 | 351.7 | 371.4 | 492.3 |
| 8 | 580.5 | 607.4 | 619.2 | 623.0 | 577.1 | 605.2 | 620.6 |

Client minus service is ~3 ms on loopback, consistent with A.3's ~6 ms. **The
rates gx10-1 computes must add its fabric link on top of the service figure; my
client column does not contain that link.**

The spread is tight at both sizes — p99 within 90 ms of p50 at size 4 and within
39 ms at size 8 — which is why the first-byte tail was never the thing that made
the gap audible.

### What this means for the pick

- With Tier B idle and the 200 ms pause, **neither size underruns in 54
  requests**. The rate to state beside Ryan's ear is **0/54 at both**.
- `chunk_size` 4 buys **226 ms** of first byte (354.6 vs 580.5 p50).
- It costs cushion: minimum margin −26.5 ms at 4 against +75.9 ms at 8. Size 4
  has no room for any jitter the Pi's link adds on top; size 8 has ~76 ms of it.
  That is the trade, and it is a real one even though neither underruns here.
- **The dominant risk at either size is Tier B contention**, which is worth more
  attention than the choice between 4 and 8.

An honest limit: n=54 per arm says nothing about events rarer than about 2 %.

## Where the inter-chunk time actually goes — and why the cushion differs

**`decode_ms` is not the wall time between chunks.** B.2's cadence column
(≈0.69 at every size) is `decode_ms / audio_ms` and must be read as
**decode-only**; it is not the rate at which the playback buffer fills. The real
inter-chunk wall over audio is **0.962 / 0.869 / 0.827** at `chunk_size`
4 / 6 / 8, so the buffer accrues **0.038 / 0.131 / 0.173** of each chunk's audio,
not a constant 0.31.

The difference is a per-chunk overhead of ~90 ms that sits outside `decode_ms`,
and it is **engine-side**, not the queue and not `_to_pcm16`.

### The code

`streaming.py` contains no waveform decode at all — no `speech_tokenizer`, no
vocoder, no reference to audio. Its timed region is purely talker and
code-predictor token generation:

    :104   chunk_start = time.time()
    :158   torch.cuda.synchronize()
    :159   chunk_decode_time = time.time() - chunk_start
    :162   yield torch.stack(chunk_buffer), { ... 'decode_ms': chunk_decode_time*1000 ... }
    :173   chunk_start = time.time()        <- reset AFTER the yield returns

So `decode_ms` measures codec-**token** generation and excludes everything that
happens between yields. The consumer is `model.py`'s loop, which calls
`speech_tokenizer.decode(...)` at **`:994`** (phase 1) and **`:1023`** (phase 2)
and only then re-yields at **`:1038`**. The timing dict is created before the
waveform decode and handed on after it.

### The proof, from B.1's own chunk lines

Per-chunk overhead (inter-chunk wall minus `decode_ms`), by chunk index:

| chunk_size | phase 1 | phase 2 | collapses at |
|---|---|---|---|
| 4 | 88–101 ms (k=1–6) | ~22 ms | k=7 |
| 6 | 90–102 ms (k=1–4) | ~22 ms | k=5 |
| 8 | 88–102 ms (k=1–3) | ~24 ms | k=4 |

The collapse lands exactly where `model.py:953-954` predicts:
`context_frames = 25`, `min_calibration_frames = max(25, chunk_size)`, so phase 1
lasts `ceil(25 / chunk_size)` chunks — **7, 5, 4**. Phase 1 re-decodes **all
codes so far** on every chunk (`:990-996`); phase 2 decodes a 25-frame sliding
window at constant cost (`:1019-1025`). The ~90 ms is the growing re-decode; the
~22 ms is the windowed one.

Nothing in the wrapper knows what frame the decoder is on, so the phase
transition alone rules out a consumer-side cause. No bench timing of `_to_pcm16`
or the queue handoff was needed.

### Why the buffer cannot get deep at `chunk_size` 4

Accrual per chunk, by phase (**arithmetic on each arm's medians, not measured
per-request accruals** — B.5's per-request cumulative minimum supersedes it):

| | phase 1 (first ~25 frames) | phase 2 |
|---|---|---|
| size 4 | 320 − (215+90) = **+15 ms/chunk** | 320 − (215+22) = +83 ms/chunk |
| size 8 | 640 − (434+90) = **+116 ms/chunk** | 640 − (434+22) = +184 ms/chunk |

Over phase 1 that is **+105 ms total at size 4** (7 chunks) against **+464 ms at
size 8** (4 chunks), for about the same 2.2–2.6 s of audio. Per second of audio
the two are close in phase 2 (0.26 vs 0.29). **The whole cushion difference lives
in the first two and a half seconds of a clause.**

That is the mechanism behind B.1's re-read under the cumulative definition: at
size 4 the buffer level crawled 12, 36, 48, 58, 33, 38, 115, 196, 137 and then
went to **−77 ms** when a 495 ms chunk landed; at size 6 the same class of spike
left **+56 ms** and never drained the buffer.

### Two definitions of underrun, and how much the per-chunk one overstates

* **per-chunk**: a chunk whose wall exceeds the audio of the chunk before it.
* **cumulative**: the minimum over chunks k of (audio delivered before k) minus
  (wall from first byte to k) — what the playback FIFO actually holds.

B.1's two per-chunk underruns re-read cumulatively: size 6 clause 8 **never
drained** (+56.0 ms), size 4 clause 9 **is a genuine underrun** (−76.7 ms at
chunk 10). So the per-chunk definition overstated one of two. B.5 counts both.

## What Part C would be, if it is ever called

Not started, per the brief. The arm would be two concurrent requests with the
lock scoped to the model call per chunk, or removed. What could go wrong:

- **Thread safety of the engine.** `_model_lock`'s own comment is "prevent
  concurrent GPU inference". Nothing establishes that the talker and codec
  decoder are safe to drive from two threads; the lock is the only thing that has
  ever guaranteed it.
- **GPU memory at two graphs.** The service captures CUDA graphs for predictor
  and talker at start-up. Two concurrent streams may need two sets of activations
  on a device already holding Tier B's 21.4 GiB and STT's 1.3 GiB.
- **Seed stability under interleaving.** B.3 holds for sequential requests. The
  seed is set inside the lock (`_seed_rng` immediately after acquisition); with
  the lock scoped per chunk, two requests would interleave their seeding and
  neither would be reproducible. B.3 would have to be repeated and would probably
  fail by construction.
- **It does not address this 560 ms.** The lock costs 0.05 ms with one request in
  flight. Part C is worth doing only if the gap remains audible after a
  `chunk_size` choice, and then only for concurrency.

### A second candidate, beside the lock: reach the sliding window sooner

`context_frames` is a hardcoded **25** at `model.py:953`, and
`min_calibration_frames = max(25, chunk_size)` with it. Phase 1's re-decode is
what costs ~90 ms per chunk and what keeps the buffer shallow through the first
~2.4 s of every clause. If the decoder reached its constant-cost window sooner,
`chunk_size` 4 would accrue at phase 2's rate from early on and the cushion
problem largely goes away **without giving up the 225 ms of first byte**.

NOT STARTED, and it needs B.5 first: it is only worth a brief if B.5's real
per-request cumulative minimum shows the pick would otherwise be 8 for buffer
depth alone. What could go wrong:

- **The audio may change at the phase boundary.** The comment at `model.py:949-952`
  says the hybrid exists to avoid "boundary artifacts (pops)" while keeping decode
  cost bounded, and 25 frames of left context is the amount chosen to do it.
  Less context is exactly the thing that comment warns about. This is a listening
  question for Ryan, not a number.
- **Seed stability.** B.3 holds at three `chunk_size` values with the decode path
  unchanged. Changing where phase 1 ends changes which decode produced which
  samples, so B.3 would have to be repeated rather than assumed to carry over.
- **The sliding window's memory.** Phase 2 decodes `n_new + context_frames` each
  time. A smaller context lowers per-chunk cost but also shortens the acoustic
  history the codec decoder sees, which is the same knob as the artifact risk
  above seen from the other side.
- **It is third-party code.** It would be a patch under `deploy/`, never an edit
  in a clone or a running container, and the image pin would move with it.

## Provenance

Image `faster-qwen3-tts-dgx-spark:local-u026`,
id `sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16`,
upstream faster-qwen3-tts 0.2.6 at commit
`5ae964a39fadec39141db779f5c5e4768ddd2b22` (2026-04-17). Not rebuilt: the
Dockerfile clones upstream `main` unpinned (`:19-21`) and installs torch unpinned
(`:35-40`), so a rebuild would have replaced the engine under measurement. The
instrument is `deploy/tts-qwen3-vc/run_server.py`, which rebinds
`openai_server._stream_chunks`; the equivalent in-image diff is
`deploy/tts-qwen3-vc/openai_server-timing.patch`.

Driver and CUDA: NVIDIA GB10, one device, shared with Tier B
(`--gpu-memory-utilization 0.20`) and STT throughout.

`voices.json` was restored to `chunk_size` 8 and confirmed byte-identical to its
pre-window state, sha256
`2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef`, after both
the main run and the listening rebuild.

Raw rows `bench/72/gx10-2/B1-raw-rows.json` (36), summary `B2-summary.json`,
stability `B3-seed-stability.json`, listening index `B4-listening-index.json`,
1 Hz records `B-tierb-1hz.tsv` and `B4-tierb-1hz.tsv`, clauses
`bench/72/clauses.txt`, script `bench/72/gx10-2/bench_chunk_size.py`.
