# Task 06 Part C addendum — `chunk_size` 8 and 12 under the r6 load

Box `gx10-1` (DGX OS / Ubuntu 24.04 arm64, NVIDIA GB10 sm_121, driver
580.173.02, CUDA 13.0), **2026-09-05 23:16 – 23:31 UTC**. One question: Part C
found `chunk_size: 4` cannot keep up inside a turn under load (0.518 s per
320 ms chunk, RTF 1.62, 9/10 turns underrunning). **Does a bigger chunk fix
it?** Two `with-load` arms, `chunk_size` 8 and 12, against Part C's
`chunk_size` 4 row.

**Only the `with-load` arm was rerun.** The `idle` and `no-tts-with-load` arms
are Part C's and were **not** re-measured; the no-TTS baseline quoted throughout
is Part C's `no-tts-with-load` arm (decode **10.222 tok/s** p50, TTFT
**0.703 s** p50). Nothing under `bench/06/runs/partC/` was modified.

**20 turns, 0 errors, 0 timed-out waits for `done`, every tier `/health` 200
before and after both arms.** Tier A PID 4086353 and Tier B PID 1176880 were
never signalled, restarted or reconfigured, and appear in every `box-*.txt`.

---

## Method

### What changed, and what did not

Two config directories, each a `cp -a` of the Part C `config/` with **one line
of `voices.json` changed and nothing else**:

```diff
--- bench/06/engines/qwen3_tts_fq2/config/voices.json
+++ bench/06/engines/qwen3_tts_fq2/config-chunk8/voices.json
@@ -3,7 +3,7 @@
     "ref_text": "Hello there. I'm your robot assistant, ...",
     "language": "English",
-    "chunk_size": 4,
+    "chunk_size": 8,
     "speaker_embeddings": "/config/speakers/ref_voice.pt"
```

(`config-chunk12/` is the same diff with `12`.) `run_server.py` is byte-identical
in all three (`sha256 16a6c710481a…`), `speakers/ref_voice.pt` is byte-identical
in all three (`sha256 00fa8b552d54…`), the image is the same
`faster-qwen3-tts-dgx-spark:local-u026` (`sha256:55acc9bebf7e…`), the ref clip is
still `bench/05/ref/voice.wav` read-only, and `--max-seq-len 4096` is unchanged.

**Seed state identical to Part C.** No `seed` key in any of the three
`voices.json` files, so the server's derived default applies in all three:
`md5("ref_voice") mod 2**31` = **780975343**, confirmed by the adapter's
`load_info.seed_effective` / `seed_source` in both `warm.log`s. **Sampling
defaults identical**: `sampling_set_in_voices_json` is `{}` in all three, so
the server's `temperature 0.8 / top_k 50 / top_p 0.9` apply; `instruct` is on
the served schema in both arms exactly as in Part C.

### The two knobs added, both minimal and backward compatible

- `bench/06/engines/qwen3_tts_fq2/serve.sh` gained **`CONFIG_DIR`** (default
  `config`), the host directory bind-mounted at `/config`. Every earlier
  invocation is unchanged; the `start` line now also prints the mounted
  `chunk_size`. `start` aborts if the chosen directory has no `voices.json`.
- `bench/06/run_part_d.sh` gained **`ARMS`** (default
  `with-load idle no-tts-with-load`), a space-separated subset of arms to run.
  The default is the previous behaviour exactly. Its `SUMMARY.md` writer already
  tolerated a missing arm (`load()` returns `None`, cells print `-`).

Nothing else in either file changed. `bench/05` was not touched;
`bench/05/gpu_sample.sh` and `bench/03/loadgen.py` were used as is.

### Commands, verbatim

```bash
# per chunk size N in 8, 12 -- one engine resident at a time
#   -> bench/06/logs/partC-chunk/chunkN/mem-before.txt   (MemFree, ports, tiers)
CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh start
CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh wait
curl -s http://127.0.0.1:8013/health          # {"status":"ok","model_loaded":true}

# warm one sentence through the adapter + a raw-socket cadence probe
#   -> bench/06/logs/partC-chunk/chunkN/warm.log

ARMS="with-load" TURNS=10 PERIOD=30 SLACK=420 \
  ADAPTER_OPT="voices_json=.../config-chunkN/voices.json" \
  bash bench/06/run_part_d.sh qwen3_tts_fq2 bench/06/runs/partC-chunk/chunkN

CONFIG_DIR=config-chunkN bash bench/06/engines/qwen3_tts_fq2/serve.sh stop
#   -> bench/06/logs/partC-chunk/chunkN/{stop.log,mem-stop.txt}
```

`TURNS=10 PERIOD=30 SLACK=420` and `SETTLE=30` are Part C's values, so the load
window is the same 750 s and the arms came in at 338 s and 342 s, well inside it.

### `chunk_size` confirmed on the wire, not just in the file

The server logs only `Loaded 1 voice(s) from /config/voices.json`; it does not
print the chunk size. So each arm was confirmed by a raw-socket probe
(`read1(4096)`, reads grouped into server chunks by a 30 ms gap) on one sentence
before the run — the **first server chunk is exactly `chunk_size` × 80 ms** of
PCM at 12.5 codec frames/s:

| mounted `chunk_size` | first burst | = ms of audio | expected `n × 80 ms` |
|---|---|---|---|
| 4 (Part C) | 15 360 B | 320 ms | 320 ms |
| **8** | **30 720 B** | **640 ms** | 640 ms |
| **12** | **46 080 B** | **960 ms** | 960 ms |

(chunk 4's 320 ms is Part C's own `chunk_audio_s_p50` = 0.320 s, recomputed from
`turns.jsonl`.) The adapter's `load_info.chunk_size_frames` / `chunk_size_ms`
read the same mounted file and agree: 8 → 640.0 ms, 12 → 960.0 ms.

### The load, identical in all three arms

`bench/03/loadgen.py` on the r6 flags, run as is, with its own 30 s interactive
fire that cannot be disabled (the Part C caveat, unchanged). All three
`with-load` arms drew the **same 75 requests, 0 errors**:

| arm | total | ambient | scene | floor | `interactive` | errors |
|---|---|---|---|---|---|---|
| chunk 4 (Part C) | 75 | 34 | 17 | 12 | 12 | 0 |
| chunk 8 | 75 | 34 | 17 | 12 | 12 | 0 |
| chunk 12 | 75 | 34 | 17 | 12 | 12 | 0 |

Prompt / cached tokens are 15 023 / 14 112 p50 in all three.

### The box, before and after

| | MemFree before | MemFree with container up + warm | MemFree after stop | ports 8010-13 | tiers |
|---|---|---|---|---|---|
| chunk 8 | 19 688 592 kB (18.78 GiB) | 10 848 444 kB (10.35 GiB) | 19 693 380 kB (18.78 GiB) | free | 200 / 200 |
| chunk 12 | 19 696 076 kB (18.78 GiB) | 10 812 916 kB (10.31 GiB) | 19 492 368 kB (18.59 GiB) | free | 200 / 200 |

`docker ps -a` was empty before each start and after each stop.

---

## The table

p50 / p95 unless stated, ten scored turns per arm, all three with the identical
r6 load. **The chunk-4 column is Part C's `with-load` arm, recomputed from its
`turns.jsonl` by the same script — it reproduces every published Part C number
exactly** (5.678 s, 3.001 s, 1.719, 0.518 s → RTF 1.62, 15.206 s, 9/10, 8.359).
The no-TTS reference is Part C's `no-tts-with-load` arm, **not rerun**.

| | **chunk 4** (Part C) | **chunk 8** | **chunk 12** |
|---|---|---|---|
| server chunk | 320 ms | 640 ms | 960 ms |
| **end of prompt → first audio** | **5.678 s / 6.251 s** | **6.159 s / 6.541 s** | **6.393 s / 6.893 s** |
| end of prompt → first sentence complete (p50) | 2.708 s | 2.691 s | 2.425 s |
| **engine TTFA in-turn** (first audio − sentence 1 fed) | **3.001 s / 3.019 s** | **3.478 s / 3.589 s** | **3.968 s / 4.013 s** |
| **in-turn `rtf_gen`** (p50 / max) | **1.719 / 2.458** | **1.371 / 2.211** | **1.376 / 2.210** |
| **server chunk cadence** (median inter-chunk gap → RTF) | **0.517 s / 320 ms → RTF 1.62** | **0.558 s / 640 ms → RTF 0.87** | **1.140 s / 960 ms → RTF 1.19** |
| **tail after last token** (p50 / p95) | **15.206 s / 19.470 s** | **12.226 s / 15.893 s** | **13.260 s / 18.647 s** |
| **underrun turns** | **9 / 10** | **9 / 10** | **9 / 10** |
| underrun events / total gap | 116 ev / 53.76 s | 48 ev / 34.06 s | 39 ev / 42.51 s |
| **engine-charged** (events / seconds) | **113 / 52.93 s** | **48 / 34.06 s** | **39 / 42.51 s** |
| audio per turn (p50) | 6.48 s | 7.48 s | 6.84 s |
| chunk granularity, socket reads (p50) | 160.0 ms | 170.5 ms | 170.5 ms |
| **Tier A decode tok/s, with TTS** | **8.359 / 10.323** | **9.094 / 10.096** | **8.198 / 10.302** |
| *vs Part C no-TTS 10.222 tok/s* | **−1.863, −18.2 %** | **−1.128, −11.0 %** | **−2.024, −19.8 %** |
| decode tok/s, content window (p50) | 8.640 | 9.341 | 8.512 |
| **Tier A TTFT** | **0.543 s / 0.673 s** | **0.511 s / 0.593 s** | **0.517 s / 0.586 s** |
| *vs Part C no-TTS 0.703 s* | −0.159 s, −22.7 % | −0.192 s, −27.3 % | −0.186 s, −26.4 % |
| **GPU util, whole arm** (mean / p50 / p90) | **78.6 % / 96 / 96** | **81.7 % / 96 / 96** | **80.2 % / 96 / 96** |
| GPU util, in Tier A's decode windows (mean / p90) | 80.8 % / 96 | 95.9 % / 96 | 93.6 % / 96 |
| GPU power (mean / p90 W) | 26.47 / 35.31 | 26.57 / 37.14 | 26.88 / 35.94 |
| turns scored / errors / no `done` | 10 / 0 / 0 | 10 / 0 / 0 | 10 / 0 / 0 |
| turns that produced audio | 9 of 10 † | 10 of 10 | 10 of 10 |
| 1 Hz GPU samples | 342 | 339 | 344 |

† Part C's `with-load` turn 5: Tier A's whole reply was the string
`[EMOTION:curious]`, so after the adapter stripped the tag there was nothing to
synthesise. It is a scored turn with `audio_s 0.0`, excluded from the audio-side
percentiles (n = 9 there). Both new arms had a full reply in all ten turns
(n = 10 everywhere).

### The headroom Tier A's decode leaves — from Part C's no-TTS arm, no new run

Computed from `bench/06/runs/partC/qwen3_tts_fq2/no-tts-with-load/gpu.csv`
(1 Hz `utilization.gpu`) over each turn's decode window in that arm's
`turns.jsonl` — the window between the turn's first token
(`sent_iso + llm_ttft_s`) and its last (`sent_iso + last_token_s`); a sample
counts if its second falls in `[floor(start), ceil(end)]`.

| `no-tts-with-load` (Part C, the r6 load + Tier A, **no TTS engine at all**) | mean | p50 | p90 | min | max | n |
|---|---|---|---|---|---|---|
| **inside Tier A's decode windows** | **96.0 %** | **96 %** | **96 %** | **96 %** | 96 % | 49 |
| whole arm | 65.0 % | 96 % | 96 % | 0 % | 96 % | 319 |

**Every one of the 49 one-second samples that lands inside a decode window reads
96 %** — the sampler's ceiling on this box in every arm of Part C. The idle
headroom a TTS engine could be given while Tier A decodes is therefore **about
4 points of a coarse 1 Hz occupancy metric, i.e. none that this instrument can
resolve.** For scale, decode windows total 30.0 s across the ten no-TTS turns
(3.00 s per turn) and 33.7 / 36.1 s in the chunk-8 / chunk-12 arms.

Caveat on the instrument: `utilization.gpu` is the fraction of the sample
interval in which *any* kernel was resident, not SM occupancy, so 96 % means
"never idle", not "no spare FLOPs". It bounds the *scheduling* headroom, which
is what an interleaved TTS decode needs, not the arithmetic headroom.

---

## What the numbers say

**No chunk size keeps up under this load.** All three underrun 9 of 10 turns.
`chunk_size` moves the deficit around, it does not remove it.

**Chunk 8 is the least-bad, and it is the only one whose per-chunk cadence beats
real time.** 0.558 s to produce a 640 ms chunk is **RTF 0.87** — 13 % of
headroom per chunk, against chunk 4's RTF 1.62 (a 62 % deficit) and chunk 12's
1.19. Engine-charged underrun falls from **52.93 s to 34.06 s** (−36 %), the
tail from 15.206 s to 12.226 s (−20 %), and Tier A's decode cost from
**−18.2 % to −11.0 %**. It still underruns every turn it has audio for, because
the *first* chunk is where the deficit is: engine TTFA inside the turn rises
0.48 s (3.001 → 3.478 s), the engine starts later and never gets that back.

**Chunk 12 is worse than chunk 8 on every axis except event count.** Cadence
RTF back above 1 (1.19), first audio 6.393 s, engine TTFA 3.968 s, decode cost
back to −19.8 % — worse than chunk 4's −18.2 %. The 39 underrun events are
*fewer* than chunk 8's 48 but total **more** gap (42.51 s vs 34.06 s): a longer
chunk means fewer, longer stalls. The event count is not the metric; the
seconds are.

**First audio is monotonic in `chunk_size`, and it is the price.** 5.678 →
6.159 → 6.393 s, +0.48 s and +0.72 s against chunk 4, and the whole of it is
engine TTFA (3.001 → 3.478 → 3.968 s, +0.48 / +0.97 s): the LLM half is flat
(2.708 / 2.691 / 2.425 s, the last one lower, i.e. noise in Tier A's sentence
boundary, not an effect of a TTS setting). **You buy robustness with first
audio, exactly as Part C predicted, and the exchange rate is bad**: 0.48 s of
first audio for 19 s less engine-charged gap at chunk 8, and nothing at all at
chunk 12.

**All three arms are TTFT-neutral and all three are faster than the no-TTS
arm's TTFT** (0.511–0.543 s against 0.703 s). As in Part C, read that as
"unchanged inside noise" — the no-TTS arm ran last in Part C's sequence and its
own TTFT is the outlier.

**GPU utilisation says why.** In the arm with **no TTS engine at all**, the load
plus Tier A already hold the GPU at 96 % through every decode window. Adding
synthesis does not find spare capacity, it queues behind the same scheduler:
the with-TTS arms sit at the same 96 % p50 / p90 and 78.6–81.7 % mean over the
whole arm, and the engine's per-chunk deficit is what has to give. Power is
flat across all three arms (26.5–26.9 W mean), which is the same story — the
box is not doing more work, it is time-slicing the same work more ways.

---

## Files

```
bench/06/runs/partC-chunk/
  SUMMARY.md                        this file
  chunk8/SUMMARY.md                 run_part_d.sh's own (with-load arm only)
  chunk8/run-meta.txt               engine, knobs, arms=with-load, the load command
  chunk8/engine-check.txt           :8013 reachable before the arm
  chunk8/box-start.txt              free -h, /health, tier PIDs, nvidia-smi
  chunk8/with-load/turns.jsonl      one record per turn (sentences, chunks, reply)
  chunk8/with-load/summary.{json,txt}
  chunk8/with-load/audio/turn-NN.wav
  chunk8/with-load/gpu.csv          1 Hz sampler
  chunk8/with-load/box-{before,after}.txt, times.txt, turn.log, load-note.txt
  chunk8/with-load/load/            the r6 loadgen output
  chunk12/…                         the same, chunk_size 12
bench/06/logs/partC-chunk/
  chunk8/mem-before.txt             MemFree, ports, docker ps -a, tiers, before start
  chunk8/start.log                  serve.sh start + wait (CONFIG_DIR echoed)
  chunk8/warm.log                   adapter load(), one warm sentence, the raw
                                    chunk-cadence probe
  chunk8/server-chunk-line.txt      what the server itself logs about the voice
  chunk8/mem-after.txt              the box with the container up and warmed
  chunk8/run_part_d.log             the driver's own log
  chunk8/stop.log, chunk8/mem-stop.txt
  chunk12/…                         the same
bench/06/engines/qwen3_tts_fq2/config-chunk8/    voices.json chunk_size 8
bench/06/engines/qwen3_tts_fq2/config-chunk12/   voices.json chunk_size 12
```

Not touched: `bench/06/runs/partC/`, `bench/05/`, `deploy/`,
`bench/06/engines/qwen3_tts_fq2/config/`.
