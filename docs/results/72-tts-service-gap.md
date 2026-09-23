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
