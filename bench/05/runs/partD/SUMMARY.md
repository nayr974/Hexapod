# Task 05 Part D — the turn, end to end: Fish s2-pro and Qwen3-TTS side by side

Box `gx10-1` (DGX OS / Ubuntu 24.04 arm64, NVIDIA GB10 sm_121, driver
580.173.02), **2026-09-05 19:26 – 20:20 UTC**. Written by the Part D agent from
the runs in this directory; the per-engine `SUMMARY.md` files below it are the
ones `run_part_d.sh` generated.

The two engines are the brief's pair: **Fish s2-pro** is the baseline (rule
6.2), **Qwen3-TTS** is the candidate with the best time to first audio in
Part C (TTFA p50 0.190 s against CosyVoice's 0.752 s). Qwen3-TTS ran with its
**shipped chunking** — `ADAPTIVE` unset, `initial_codec_chunk_frames: 1` then
`codec_chunk_frames: 25` — which is the row the Part C table calls the headline.

**60 turns, 0 errors, 0 timed-out waits for `done`, every tier `/health` 200
before and after every arm.** Neither vLLM tier was signalled, restarted or
reconfigured at any point.

---

## Method

### The servers, and what was up beside them

| | port | PID | state |
|---|---|---|---|
| Tier A `unsloth/Qwen3.8-27B-NVFP4` | 8000 | **4086353** | `gmu 0.45`, no speculator. Up throughout, `/health` 200, never signalled. |
| Tier B `Qwen/Qwen3.5-4B` | 8004 | **1176880** | `gmu 0.20`. Up throughout, `/health` 200, never signalled. |
| Fish s2-pro on vLLM-Omni | 8010 | 217450 (arms), 363878 (addendum B) | started and stopped by this agent |
| Qwen3-TTS on vLLM-Omni | 8012 | 311641 | started and stopped by this agent |

**One TTS engine resident at a time.** Nobody else was building on the box for
the whole window.

### Commands, verbatim

```bash
# --- Fish s2-pro -----------------------------------------------------------
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
  LOG=bench/05/logs/partD/fish-omni-partD.log \
  bench/05/engines/fish_omni/serve.sh
#   launched 19:26:27, /health 200 at 19:28:58 -- ready in 151 s, PID 217450
#   MemFree before 43.9 GiB -> after ready 11.3 GiB.  No page-cache drop was
#   needed: MemFree at launch was 43.9 GiB, far above the 18.0 GiB that
#   started cleanly for the build agent.  NO cudaSetDevice OOM occurred.
python3 <warm one sentence>          # TTFA 0.498 s, 12 chunks, adapter load 7.9 s
TURNS=10 PERIOD=30 SLACK=420 bash bench/05/run_part_d.sh \
    fish_omni bench/05/runs/partD/fish_omni
kill 217450                          # 19:50:30, MemFree 10.1 -> 31.8 GiB

# --- Qwen3-TTS -------------------------------------------------------------
PATH=/home/ryan/venvs/qwen3-tts/bin:/usr/local/cuda/bin:$PATH \
  FA3=1 GPU_MEM_UTIL=0.10 DETACH=1 \
  LOG=bench/05/logs/partD/qwen3-tts-partD.log \
  bench/05/engines/qwen3_tts/serve.sh
#   launched 19:50:56, ready in 132 s (19:53:22), PID 311641
#   the venv bin MUST be on PATH -- FlashInfer JIT shells out to `ninja` by
#   bare name and serve.sh does not export it (Part C, qwen3-fa3-boot1).
#   FA3=1 (DIFFUSION_ATTENTION_BACKEND unset) booted fine, as in Part C.
python3 <warm one sentence>          # TTFA 0.191 s, 4 chunks, adapter load 3.9 s
TURNS=10 PERIOD=30 SLACK=420 bash bench/05/run_part_d.sh \
    qwen3_tts bench/05/runs/partD/qwen3_tts
kill 311641                          # 20:12:29, MemFree 24.5 -> 44.0 GiB
```

Both `serve.sh` invocations are the configuration Part C recorded as the one
that serves on this box; nothing was tuned for Part D.

### The three arms and their ISO times

| engine | arm | started | ended | turns | rc |
|---|---|---|---|---|---|
| `fish_omni` | `with-load` | 2026-09-05T19:32:40 | 19:38:31 | 10 | 0 |
| `fish_omni` | `idle` | 19:39:32 | 19:44:27 | 10 | 0 |
| `fish_omni` | `no-tts-with-load` | 19:44:28 | 19:49:44 | 10 | 0 |
| `qwen3_tts` | `with-load` | 19:53:37 | 19:59:16 | 10 | 0 |
| `qwen3_tts` | `idle` | 20:00:05 | 20:04:44 | 10 | 0 |
| `qwen3_tts` | `no-tts-with-load` | 20:04:45 | 20:10:02 | 10 | 0 |

Each turn is the **task 03 r6 interactive request** to Tier A, streamed
(`priority: 0`, thinking off, `max_tokens 150`, 16k stable prefix padded to a
multiple of 1600 → **13 630 → 14 400 tokens, 736 filler words**, 500-token
volatile tail seeded clear of the load's own fires). The clock is zeroed at the
moment the request is sent — the brief's "end of prompt".

`bench/05/gpu_sample.sh` ran at 1 Hz across every arm.
`box-before.txt` / `box-after.txt` / `times.txt` were written for all six arms
and are present; `/health` was 200 for both tiers in all twelve box records.

### The load caveat

`bench/03/loadgen.py` was run **as is** on the r6 flags:

```
--route ambient=a --route scene=a --route floor=b
--interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send
--floor-deadline 30 --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
```

loadgen has no option to turn its own interactive stream off (`--route` takes
`ambient|scene|floor` only; the interactive period is a constant, not a flag).
**So every loaded arm carries r6's own 30 s interactive fire — priority 0,
150 tokens, on Tier A — on top of ambient, scene and floor**, i.e. the turns
being measured are competing with a second interactive stream as well as the
ambient one. Both loaded arms carry it identically, so the with-TTS /
without-TTS pair is still like for like; the `with-load` / `idle` comparison is
against a slightly heavier load than "ambient only" would be.

The loads were near-identical across arms, 0 errors everywhere:

| engine | arm | load requests | of which `interactive` | errors |
|---|---|---|---|---|
| `fish_omni` | `with-load` | 76 | 12 | 0 |
| `fish_omni` | `no-tts-with-load` | 70 | 11 | 0 |
| `qwen3_tts` | `with-load` | 71 | 11 | 0 |
| `qwen3_tts` | `no-tts-with-load` | 70 | 11 | 0 |

### One deviation, and one minimal fix

- **The Fish `with-load` arm was started once and abandoned after turn 0.**
  That turn took ~50 s of wall, so ten turns looked likely to outrun the
  default `SLACK=90` (a 420 s load window), which would have left the last
  turns running with the load already finished and broken the like-for-like
  pair. It was stopped at 19:32:02 (`bench/05/logs/partD/fish-restart-note.txt`),
  the partial output deleted, and the whole run relaunched at 19:32:39 with
  `SLACK=420`. The load is killed as soon as an arm's turns finish, so this
  cost no extra box time. In the event the arms came in at 300 / 291 / 273 s
  and the larger slack was never needed. **Every number here is from the
  relaunched run; nothing is mixed.**
- **`run_part_d.sh` had Tier A's *old* PID hard-coded** in the `box()` record
  (2167803, the pre-Part-C process), so `box-*.txt` would have shown no Tier A
  line. One line changed, the only edit to any script in this task:

  ```diff
  -    echo "-- tier pids --"; ps -p 2167803,1176880 -o pid,etime,cmd --no-headers 2>/dev/null
  +    echo "-- tier pids --"; ps -p "${TIER_A_PID:-4086353}","${TIER_B_PID:-1176880}" -o pid,etime,cmd --no-headers 2>/dev/null
  ```

  `turn.py`, both adapters and both `serve.sh` files are **unmodified**.

---

## The table

p50 / p95 unless stated. Ten scored turns per cell.

| | **Fish s2-pro** with load | **Fish s2-pro** idle | **Fish** no-TTS, with load | **Qwen3-TTS** with load | **Qwen3-TTS** idle | **Qwen3-TTS** no-TTS, with load |
|---|---|---|---|---|---|---|
| **LLM TTFT** | 0.646 s / 0.714 s | 0.504 s / 0.519 s | 0.700 s / 0.884 s | 0.695 s / 0.717 s | 0.506 s / 0.517 s | 0.697 s / 0.884 s |
| **end of prompt → first sentence complete** (p50) | 2.001 s | 2.235 s | 2.339 s | 2.563 s | 2.283 s | 2.445 s |
| **end of prompt → first audio** | **3.099 s / 4.809 s** | **3.321 s / 3.764 s** | — | **2.939 s / 3.755 s** | **2.657 s / 3.249 s** | — |
| **decode tok/s** (to SSE close) | 6.264 / 7.382 | 6.804 / 9.995 | **10.391 / 10.833** | 7.180 / 8.335 | 8.205 / 9.126 | **10.199 / 11.718** |
| **decode tok/s, content window** | 6.759 / 7.724 | 7.098 / 10.471 | 10.606 / 11.297 | 7.440 / 8.996 | 8.654 / 9.708 | 10.493 / 13.158 |
| **last token → last audio (tail)** (p50) | 21.566 s | 13.610 s | — | **5.001 s** | **2.540 s** | — |
| **engine TTFA within the turn** (first audio − sentence 1 fed, p50 / p95) | 1.099 s / 1.137 s | 1.081 s / 1.093 s | — | **0.368 s / 0.378 s** | **0.370 s / 0.374 s** | — |
| **chunk granularity** (p50) | 92.9 ms | 92.9 ms | — | 183.9 ms | 223.9 ms | — |
| **audio per turn** (p50) | 5.48 s | 6.92 s | — | 8.28 s | 6.40 s | — |
| **underruns** (turns / events / gap; engine-charged) | 10/10, 158 ev, 195.26 s (engine 131 / **173.50 s**) | 10/10, 136 ev, 93.94 s (engine 107 / **75.46 s**) | — | 10/10, 18 ev, 18.24 s (engine 6 / **1.10 s**) | 10/10, 13 ev, 16.41 s (engine 1 / **0.13 s**) | — |
| **GPU power, 1 Hz sampler** (mean / p90 W) | 31.98 / 45.85 | 24.36 / 30.95 | 24.65 / 35.72 | 26.63 / 36.39 | 15.88 / 27.98 | 23.40 / 36.52 |
| **GPU util p50** | 96 % | 95 % | 96 % | 96 % | **0 %** | 96 % |
| **MemAvailable min** | 22.96 GiB | 23.01 GiB | 23.00 GiB | 25.95 GiB | 25.93 GiB | 25.88 GiB |
| **turns scored / errors / no `done`** | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 |
| prompt / cached tokens (p50) | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 |

`throttle_reasons` was `0x0000000000000000` on **all 1 893** samples of all six
`gpu.csv` files: nothing throttled at any point.

---

## The four sentences the brief asks for

### Fish s2-pro (baseline)

> **End of prompt to first audio, Fish s2-pro: p50 3.099 s with the r6 ambient
> load and 3.321 s with the box idle** (p95 4.809 s and 3.764 s; ten scored
> turns each, no errors).

> **What synthesis costs Tier A, Fish s2-pro:** under the identical r6 load,
> TTFT p50 is 0.646 s with synthesis against 0.700 s without — **−0.054 s,
> −7.8 %**, i.e. no measurable cost — while decode falls from 10.391 tok/s to
> 6.264 tok/s, **−4.128 tok/s, −39.7 %**.

### Qwen3-TTS (best TTFA, shipped chunking)

> **End of prompt to first audio, Qwen3-TTS: p50 2.939 s with the r6 ambient
> load and 2.657 s with the box idle** (p95 3.755 s and 3.249 s; ten scored
> turns each, no errors).

> **What synthesis costs Tier A, Qwen3-TTS:** under the identical r6 load,
> TTFT p50 is 0.695 s with synthesis against 0.697 s without — **−0.003 s,
> −0.4 %**, i.e. nothing — while decode falls from 10.199 tok/s to
> 7.180 tok/s, **−3.019 tok/s, −29.6 %**.

---

## What the numbers say that the sentences do not

**End of prompt to first audio is dominated by the LLM, not by the engine.**
Of Fish's 3.099 s, 2.001 s is Tier A finishing sentence 1 and 1.099 s is Fish;
of Qwen3-TTS's 2.939 s, 2.563 s is Tier A and 0.368 s is the engine. The
engines differ by 0.73 s of first audio while their in-turn TTFA differs by the
same 0.73 s — everything else is the language model. **Nothing in this task
gets first audio near the brief's 250 ms**, because a sentence of Tier A's
reply does not exist until about 2.3 s after the prompt ends.

**Both engines take roughly twice as long to start speaking inside a turn as
they did standing alone in Part C.** Fish: 1.10 s here against 0.496 s in
Part C; Qwen3-TTS: 0.368 s against 0.190 s. In Part C the engine had the GPU to
itself apart from the two idle tiers; here Tier A is actively decoding the rest
of the same reply while the engine synthesises sentence 1. That factor of ~2 is
the cost of running the brain and the voice on one GB10, and it appears in the
`idle` arm too — "idle" means no ambient load, not an idle GPU.

**Synthesis costs Tier A's decode about a third, and costs its TTFT nothing.**
Both engines show the same shape: TTFT unchanged inside noise (−7.8 % and
−0.4 %, both *faster* with TTS, which is variation not a benefit), decode down
30–40 %. That is what you would expect if the TTS engine competes for SM time
during the decode loop but is not running during the prefill that sets TTFT —
and, on Tier A's `priority: 0` scheduling, a decode step that has to share the
GPU simply takes longer. Fish costs more decode than Qwen3-TTS (−39.7 % against
−29.6 %), consistent with it being the heavier engine per second of audio.

**The tail is where the two engines really separate.** After Tier A emits its
last token, Fish is still speaking for **21.6 s** under load (13.6 s idle);
Qwen3-TTS for **5.0 s** (2.5 s idle). Fish's `rtf_gen` of ~2.1 (addendum B
below) means it cannot keep up with its own output, so every turn's audio
finishes long after the reply does and every turn underruns — 173.5 s of
engine-charged gap over ten turns under load. Qwen3-TTS's engine-charged gap
over the same ten turns is **1.10 s**.

**GPU power is modest and nothing throttles.** The busiest arm (Fish under
load) averages 32.0 W with a p90 of 45.9 W and a max of 54.1 W, at a flat
2411 MHz SM clock. `MemAvailable` never fell below 22.96 GiB in any arm.

**The `idle` arm's GPU util p50 tells the two engines apart on its own:** 95 %
for Fish (it is busy essentially the whole arm), 0 % for Qwen3-TTS (it finishes
each turn's audio and the box goes quiet until the next one 30 s later).

---

## Addendum, at the planning session's request

Both were run while the engines were already up for Part D. **Observations
only; nothing was tuned and no Part C or Part D number was re-measured.**

- **(A) Qwen3-TTS render drift and `seed`** — `bench/05/runs/drift/README.md`.
  The speech endpoint exposes `seed` (and `max_new_tokens`,
  `initial_codec_chunk_frames`, `speed`) but **no** `temperature` / `top_p` /
  `top_k` / `repetition_penalty`; sampling lives in the deploy YAML.
  **Two renders of one sentence at `seed: 1234` are not identical and not even
  the same length** (7.040 s against 8.800 s). Cosine between the fixed-seed
  pair is 0.9115, between the no-seed pair 0.9150 — the seed makes no
  measurable difference to render-to-render consistency.
- **(B) What bounds Fish's RTF ≈ 2.1** — `bench/05/runs/fish-util/README.md`.
  During one synthesis the GPU sits at **95 % utilisation, 2411 MHz, 28–29 W**,
  identically at 1 Hz and 200 ms sampling: compute-bound, not stalled, not
  throttled, not power-capped. It runs **bf16 unquantised** AR with a
  **float32 DAC codec** and a **fully eager** stage 1 (`max_num_seqs: 1`,
  25 frames of left context re-decoded per 25-frame chunk). vLLM-Omni ships a
  second Fish recipe that turns on `fish_speech_dac_dtype: fp16`, tensor codes,
  batched/padded DAC and a 1 ms connector poll — **none of it enabled here**,
  and untested. There is **no smaller s2**: `fishaudio/s1-mini` is a third the
  size but `model_type: dual_ar`, which vLLM-Omni's registry cannot serve.

---

## Files

```
bench/05/runs/partD/
  SUMMARY.md                       this file
  fish_omni/SUMMARY.md             run_part_d.sh's own, Fish
  qwen3_tts/SUMMARY.md             run_part_d.sh's own, Qwen3-TTS
  <engine>/<arm>/turns.jsonl       one record per turn: every sentence with the
                                   wall it completed and the wall it was fed,
                                   every audio chunk, the reply text
  <engine>/<arm>/summary.{json,txt}
  <engine>/<arm>/audio/turn-NN.wav the assembled reply audio
  <engine>/<arm>/gpu.csv           1 Hz sampler
  <engine>/<arm>/box-{before,after}.txt, times.txt
  <engine>/<arm>/load/             the r6 loadgen output for the loaded arms
bench/05/runs/drift/               addendum (A)
bench/05/runs/fish-util/           addendum (B)
bench/05/logs/partD/               serve, warm and stop records for both engines
```

Reproduce one engine: `TURNS=10 PERIOD=30 bash bench/05/run_part_d.sh <engine>
bench/05/runs/partD/<engine>`, with that engine's server already up.
