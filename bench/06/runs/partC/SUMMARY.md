# Task 06 Part C — the turn, end to end: `qwen3_tts_fq2`, beside task 05's `qwen3_tts`

Box `gx10-1` (DGX OS / Ubuntu 24.04 arm64, NVIDIA GB10 sm_121, driver
580.173.02, CUDA 13.0), **2026-09-05 22:29 – 22:49 UTC**. Written by the Part C
agent from the run in this directory; `qwen3_tts_fq2/SUMMARY.md` below it is the
one `bench/06/run_part_d.sh` generated.

**One engine, not two.** The brief says Part C runs "for whichever of A and B
changed" — for each experiment that produced a listening folder. **Part A
produced no folder**: it stopped at step 1 on the brief's own RTF gate (2.09
against ~1.2), there is no `bench/06/listen/fish_fp16/`, and **no Fish turn was
run**. Part C is Part B's engine alone.

**30 turns, 0 errors, 0 timed-out waits for `done`, every tier `/health` 200
before and after every arm.** Neither vLLM tier was signalled, restarted or
reconfigured at any point.

---

## Method

### The servers, and what was up beside them

| | port | PID | state |
|---|---|---|---|
| Tier A `unsloth/Qwen3.8-27B-NVFP4` | 8000 | **4086353** | `gmu 0.45`, no speculator. Up throughout, `/health` 200 in all six `box-*.txt`, never signalled. |
| Tier B `Qwen/Qwen3.5-4B` | 8004 | **1176880** | `gmu 0.20`. Up throughout, `/health` 200 in all six `box-*.txt`, never signalled. |
| `faster-qwen3-tts-dgx-spark:local-u026` | 8013 | container `dae724c1f4e4` (`qwen3-tts-fq2`) | started and stopped by this agent |

**One TTS engine resident at a time**, and nothing else was on the box:
`:8010`–`:8013` were all free before the start and `docker ps -a` was empty.
Both are recorded in `bench/06/logs/partC/mem-before.txt`.

### Commands, verbatim

```bash
# MemFree and the ports, before anything          -> bench/06/logs/partC/mem-before.txt
#   MemFree 20 430 872 kB = 19.48 GiB, MemAvailable 45.13 GiB, swap 12 GiB used
#   ss -ltn :8010-8013 -> nothing;  docker ps -a -> empty

bash bench/06/engines/qwen3_tts_fq2/serve.sh start   # 22:29:07, container dae724c1f4e4
bash bench/06/engines/qwen3_tts_fq2/serve.sh wait    # ready after 33 s
#   -> bench/06/logs/partC/start.log
#   MemFree after ready + warm: 11 088 640 kB = 10.58 GiB  (mem-after.txt)

curl -s http://127.0.0.1:8013/openapi.json | ...     # -> bench/06/logs/partC/openapi-confirm.txt
#   SpeechRequest properties: ['input', 'instruct', 'model', 'response_format',
#                              'speed', 'voice']        <- instruct served
#   voices.json as mounted: "chunk_size": 4

python3 <warm one sentence through the adapter>      # -> bench/06/logs/partC/warm.log
#   adapter load() 3.7 s;  TTFA 0.343 s, 40 chunks, 6.32 s of audio in 5.23 s wall
#   emotion_control style_prompt, instruct_supported "detected from /openapi.json: True"

TURNS=10 PERIOD=30 SLACK=420 \
  bash bench/06/run_part_d.sh qwen3_tts_fq2 bench/06/runs/partC/qwen3_tts_fq2

bash bench/06/engines/qwen3_tts_fq2/serve.sh stop    # 22:48:40, stop + rm
#   MemFree 19 695 144 kB = 18.78 GiB, ports free, both tiers 200 (mem-stop.txt)
```

`serve.sh` is Part B's, unchanged; this is the same image, the same
`voices.json` (`chunk_size: 4`) and the same `--max-seq-len 4096` Part B
measured. Nothing was tuned for Part C.

**`SLACK=420`, not the default 90.** Task 05 Part D learned that ten 30 s turns
can outrun a 90 s slack window and leave the last turns running with the load
already finished, which would break the like-for-like pair. At 420 s the load
window is 750 s and the arms came in at 340 / 281 / 317 s, so the larger slack
was never needed — but it was set before the run, not after.

### The three arms and their ISO times

| arm | started | ended | turns | rc |
|---|---|---|---|---|
| `with-load` | 2026-09-05T22:31:32 | 22:37:12 | 10 | 0 |
| `idle` | 22:38:14 | 22:42:55 | 10 | 0 |
| `no-tts-with-load` | 22:42:56 | 22:48:13 | 10 | 0 |

Each turn is the **task 03 r6 interactive request** to Tier A, streamed
(`priority: 0`, thinking off, `max_tokens 150`, 16k stable prefix padded to a
multiple of 1600 → **13 630 → 14 400 tokens, 736 filler words**, 500-token
volatile tail seeded clear of the load's own fires). The clock is zeroed at the
moment the request is sent — the brief's "end of prompt". Identical to task 05
Part D: prompt tokens 15 023 p50, cached 14 112 p50, in every arm.

`bench/05/gpu_sample.sh` ran at 1 Hz across every arm (944 samples total).
`box-before.txt` / `box-after.txt` / `times.txt` exist for all three arms;
**both tier PIDs (4086353 and 1176880) and both `/health` 200 lines are present
in all six box records** plus `box-start.txt`.

### The harness, and how it reached a task 06 adapter without touching task 05

- `bench/06/turn.py` is a **byte-identical copy** of `bench/05/turn.py`
  (sha256 `5f51cf8145fda93f9d7eb900254e1bc33a912c8b6e9bd66589366d920be5c3d0`,
  `cmp` clean). `turn.py` puts its *own* directory at the front of `sys.path`
  and does `import tts_feed`, so run out of `bench/06/` it picks up
  `bench/06/tts_feed.py` (itself a byte-identical copy of `bench/05`'s) and
  hence `bench/06/adapters/`, where `adapters.qwen3_tts_fq2` lives. There is no
  `--adapters-dir` flag on either script.
- `bench/06/run_part_d.sh` is `bench/05/run_part_d.sh` with **three functional
  lines changed** — the adapter-resolution `sys.path` and the `turn.py` path
  point at `bench/06/`, and `PYTHONDONTWRITEBYTECODE=1` is exported — plus five
  label strings that say task 06 instead of task 05. The change list is in the
  file's own header. `bench/05/gpu_sample.sh` and `bench/03/loadgen.py` are used
  **as is**.
- The `box()` Tier A PID was already the `${TIER_A_PID:-4086353}` form task 05
  Part D fixed it to, so no edit was needed and both PIDs land in every box file.
- `bench/05/adapters/__pycache__` was not written to: its newest `.pyc` is
  20:29, from task 05.

### The load caveat, unchanged from task 05 Part D

`bench/03/loadgen.py` was run **as is** on the r6 flags:

```
--route ambient=a --route scene=a --route floor=b
--interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send
--floor-deadline 30 --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
```

loadgen has no option to turn its own interactive stream off (`--route` takes
`ambient|scene|floor` only; the interactive period is a constant, not a flag).
**So every loaded arm carries r6's own 30 s interactive fire — priority 0,
150 tokens, on Tier A — on top of ambient, scene and floor.** Both loaded arms
carry it identically, so the with-TTS / without-TTS pair is still like for like;
the `with-load` / `idle` comparison is against a slightly heavier load than
"ambient only" would be.

| arm | load requests | ambient | scene | floor | `interactive` | errors |
|---|---|---|---|---|---|---|
| `with-load` | 75 | 34 | 17 | 12 | 12 | **0** |
| `no-tts-with-load` | 70 | 32 | 16 | 11 | 11 | **0** |

### One thing the brief did not expect: the turn *does* carry tags

The brief's Part C step said the turn's sentences carry no tags, so `instruct`
would not be exercised. **That is not what Tier A did.** The task 03 r6 request
makes Tier A open its reply with an emotion tag, and it did so in **30 of 30
turns**:

```
[EMOTION:confused] I'm not sure I follow, Tomas. My sensors are a little fuzzy right now.
```

The adapter strips the tag out of `input` (so nothing is read aloud — `sent_text`
is the bare prose) and, because `instruct` is served, turns it into a style
string. But Tier A's vocabulary is **not** the manifest's Fish vocabulary:
`emotion:confused` is not a key in `TAG_INSTRUCTIONS`, so every one fell to the
adapter's *derived* branch and the first sentence of all 20 TTS turns was sent
with `instruct: "sound emotion:<x>"` — `confused` ×13, `curious` ×5,
`thinking` ×1, `happy` ×1. Offline reconstruction from the recorded reply text,
no server involved: `bench/06/logs/partC/instruct-in-turn.txt`.

So **`instruct` was exercised in Part C, but only with derived nonsense
strings**, never with a table entry. Part B remains the measurement of what
`instruct` does when the tags are the manifest's; Part C's numbers are what the
engine does inside a real turn while carrying one.

---

## The table

p50 / p95 unless stated. Ten scored turns per cell. **Task 05's `qwen3_tts`
columns are quoted from `bench/05/runs/partD/qwen3_tts/SUMMARY.md`; nothing in
`bench/05/` was re-run, re-measured or edited.**

| | **`fq2`** with load | **`fq2`** idle | **`fq2`** no-TTS, with load | *t05 `qwen3_tts`* with load | *t05* idle | *t05* no-TTS, with load |
|---|---|---|---|---|---|---|
| **LLM TTFT** | 0.543 s / 0.673 s | 0.527 s / 0.544 s | 0.703 s / 0.896 s | 0.695 / 0.717 s | 0.506 / 0.517 s | 0.697 / 0.884 s |
| **end of prompt → first sentence complete** (p50) | 2.708 s | 2.345 s | 2.797 s | 2.563 s | 2.283 s | 2.445 s |
| **end of prompt → first audio** | **5.678 s / 6.251 s** | **3.882 s / 5.316 s** | — | **2.939 / 3.755 s** | **2.657 / 3.249 s** | — |
| **decode tok/s** (to SSE close) | 8.359 / 10.323 | 10.515 / 10.765 | **10.222 / 11.064** | 7.180 / 8.335 | 8.205 / 9.126 | **10.199 / 11.718** |
| **decode tok/s, content window** | 8.640 / 10.847 | 10.959 / 11.449 | 10.489 / 11.744 | 7.440 / 8.996 | 8.654 / 9.708 | 10.493 / 13.158 |
| **last token → last audio (tail)** (p50) | **15.206 s** | **6.166 s** | — | **5.001 s** | **2.540 s** | — |
| **engine TTFA within the turn** (first audio − sentence 1 fed, p50 / p95) | **3.001 s / 3.018 s** | **1.508 s / 2.877 s** | — | 0.368 / 0.378 s | 0.370 / 0.374 s | — |
| **`rtf_gen`** (p50 / p95 / max) | **1.719 / 2.451 / 2.458** | **0.843 / 0.895 / 0.905** | — | — | — | — |
| **server chunk cadence** (p50 per 320 ms chunk) | **0.518 s** → RTF **1.62** | **0.299 s** → RTF **0.93** | — | — | — | — |
| **chunk granularity** (p50, socket reads) | 160.0 ms | 157.4 ms | — | 183.9 ms | 223.9 ms | — |
| **audio per turn** (p50) | 6.48 s | 6.64 s | — | 8.28 s | 6.40 s | — |
| **underruns** (turns / events / gap; engine-charged) | **9/10, 116 ev, 53.76 s (engine 113 / 52.93 s)** | **0/10, 0 ev, 0.00 s (engine 0 / 0.00 s)** | 0/10 | 10/10, 18 ev, 18.24 s (engine 6 / 1.10 s) | 10/10, 13 ev, 16.41 s (engine 1 / 0.13 s) | 0/10 |
| **GPU power, 1 Hz sampler** (mean / p90 / max W) | 26.47 / 35.30 / 57.85 | 17.53 / 29.07 / 45.93 | 23.25 / 35.60 / 51.57 | 26.63 / 36.39 / — | 15.88 / 27.98 / — | 23.40 / 36.52 / — |
| **GPU util p50 / p90** | 96 % / 96 % | **0 %** / 96 % | 96 % / 96 % | 96 % | **0 %** | 96 % |
| **MemAvailable min** | 36.62 GiB | 36.47 GiB | 36.42 GiB | 25.95 GiB | 25.93 GiB | 25.88 GiB |
| **turns scored / errors / no `done`** | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / 0 / 0 | 10 / 0 / 0 | 10 / 0 / 0 |
| turns that produced audio | **9 of 10** (see below) | 10 of 10 | n/a | 10 of 10 | 10 of 10 | n/a |
| prompt / cached tokens (p50) | 15 023 / 14 112 | 15 023 / 14 112 | 15 023 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 |

`throttle_reasons` was `0x0000000000000000` on **all 944** samples of all three
`gpu.csv` files: nothing throttled at any point. SM clock sat at 2372–2411 MHz.

**The one turn with no audio is Tier A's doing, not the engine's.**
`with-load` turn 5: Tier A's entire reply was the string `[EMOTION:curious]`,
8 completion tokens, HTTP 200, `done` stamped normally. The adapter strips the
tag, leaving `sent_text: ""`, so there was nothing to synthesise and no request
was made. `error: null`, `timed_out: false`. It is counted as a scored turn with
`audio_s 0.0` and is excluded from the audio-side percentiles (n = 9 for first
audio, tail, `rtf`), which is why that column's `n` differs.

---

## The three sentences the brief asks for

> **End of prompt to first audio, `qwen3_tts_fq2`: p50 5.678 s with the r6
> ambient load and 3.882 s with the box idle** (p95 6.251 s and 5.316 s; nine
> and ten turns with audio, no errors) — **1.9× and 1.5× worse than task 05's
> Qwen3-TTS on vLLM-Omni** (2.939 s and 2.657 s), even though this engine's
> standing-alone TTFA is 0.348 s against that engine's 0.190 s.

> **What synthesis costs Tier A, `qwen3_tts_fq2`:** under the identical r6 load,
> TTFT p50 is **0.543 s** with synthesis against **0.703 s** without —
> **−0.159 s, −22.7 %**, i.e. no cost, the arm with synthesis was the faster one
> — while decode falls from **10.222 tok/s** to **8.359 tok/s**, **−1.863
> tok/s, −18.2 %** (task 05's Qwen3-TTS: −0.4 % TTFT, **−29.6 %** decode).

> **The tail after the last token: p50 15.206 s under load and 6.166 s idle**
> (p95 19.470 s and 9.529 s) — **3.0× and 2.4× task 05's Qwen3-TTS** (5.001 s
> and 2.540 s), because under load the server returns one 320 ms chunk every
> 0.518 s (RTF 1.62) and cannot keep up with its own output.

---

## What the numbers say that the sentences do not

**`chunk_size: 4` is a standing-alone win that becomes a turn-time loss.**
Part B measured this image alone on the box at TTFA 0.348 s and `rtf_gen` 0.790
p50 — better first audio than the published image and comfortably under real
time. Inside a turn the picture inverts. Idle, the server returns a 320 ms chunk
every 0.299 s (RTF 0.93) — 7 % of headroom. Under the r6 load the same chunk
takes 0.518 s (RTF 1.62), `rtf_gen` p50 goes to 1.719 and max to 2.458, and the
engine falls behind on every turn: **9 of 10 turns underrun, 113 engine-charged
events, 52.9 s of gap**, against task 05's Qwen3-TTS at 6 events and 1.10 s over
the same ten turns. A 320 ms chunk has 320 ms of slack to absorb a scheduling
hiccup; a 2 s chunk has 2 s. Small chunks buy first audio and spend robustness,
and this box has no headroom to spend.

**Engine TTFA inside the turn is 8.6× what the engine does alone.** 3.001 s
under load and 1.508 s idle, against 0.348 s in Part B's standalone pass. Task
05 saw the same effect at a factor of ~2 (0.190 s → 0.368 s); here it is 4.3×
idle and 8.6× loaded. The `with-load` value is also strikingly *constant* —
2.987, 2.998, 3.001, 3.001, 3.001, 3.005, 3.016 and 3.019 s, eight of the nine
turns inside a 32 ms band, the ninth at 2.230 s — which looks like a saturated
pipeline reaching a steady state rather than random contention. It was not chased further: the container had already
been stopped when the pattern was noticed, and `docker rm` took its logs with
it, so the next step would need a re-run with the server's own log kept.

**End of prompt to first audio is still mostly the LLM — but no longer only.**
Of the 5.678 s under load, 2.708 s is Tier A finishing sentence 1 and 3.001 s is
the engine; idle, 2.345 s and 1.508 s. In task 05 the engine was 0.37 s of a
2.9 s total, so "first audio is dominated by the LLM" held; here the engine is
more than half of it under load. Nothing in this task gets first audio near the
brief's 250 ms — a sentence of Tier A's reply does not exist until ~2.3 s after
the prompt ends — but this is the first configuration in which the *engine* is
the larger half.

**Synthesis costs Tier A less than task 05's engine did, and costs TTFT
nothing.** Decode −18.2 % here against −29.6 % for task 05's vLLM-Omni
Qwen3-TTS, consistent with a lighter engine per second of audio (6.00 GiB of GPU
against 15.32 GiB, and 67.0 s of audio in this arm against 89.2 s). TTFT is
−22.7 %, i.e. *faster* with synthesis, which is variation and not a benefit: the
three arms ran in sequence with the `no-tts` arm last, and the `idle` arm's TTFT
(0.527 s, no load at all) sits between the two loaded arms. Read the TTFT row as
"unchanged inside noise", as task 05 did.

**The `idle` arm's GPU util p50 is 0 %** — the engine finishes each turn's audio
and the box goes quiet until the next one 30 s later — while its p90 is 96 %.
Power never exceeded 57.9 W and `MemAvailable` never fell below 36.4 GiB in any
arm.

**Against task 05's Qwen3-TTS row, this engine is worse in the turn on every
latency the brief names**, despite winning the standalone pass on first audio.
That is the finding Part C exists to produce, and it is the opposite of what
Part B's row alone would suggest.

---

## Files

```
bench/06/runs/partC/
  SUMMARY.md                          this file
  qwen3_tts_fq2/SUMMARY.md            run_part_d.sh's own
  qwen3_tts_fq2/run-meta.txt          engine, knobs, the load command
  qwen3_tts_fq2/engine-check.txt      :8013 reachable before any arm
  qwen3_tts_fq2/box-start.txt         free -h, /health, tier PIDs, nvidia-smi
  qwen3_tts_fq2/<arm>/turns.jsonl     one record per turn: every sentence with
                                      the wall it completed and the wall it was
                                      fed, every audio chunk, the reply text
  qwen3_tts_fq2/<arm>/summary.{json,txt}
  qwen3_tts_fq2/<arm>/audio/turn-NN.wav   the assembled reply audio
  qwen3_tts_fq2/<arm>/gpu.csv         1 Hz sampler
  qwen3_tts_fq2/<arm>/box-{before,after}.txt, times.txt, turn.log
  qwen3_tts_fq2/<arm>/load/           the r6 loadgen output for the loaded arms
bench/06/logs/partC/
  mem-before.txt         MemFree, ports, docker ps -a, tiers, before the start
  start.log              serve.sh start + wait
  mem-after.txt          the box with the container up and warmed
  openapi-confirm.txt, openapi.json   instruct on the served schema, voices.json
  warm.log               adapter load() and one warm sentence
  run_part_d.log         the driver's own log for the three arms
  instruct-in-turn.txt   offline: what instruct the turn's tags produced
  stop.log, mem-stop.txt the stop, and the box afterwards
bench/06/turn.py, bench/06/run_part_d.sh   the harness copies
```

Reproduce: `TURNS=10 PERIOD=30 SLACK=420 bash bench/06/run_part_d.sh
qwen3_tts_fq2 bench/06/runs/partC/qwen3_tts_fq2`, with the container already up
(`bench/06/engines/qwen3_tts_fq2/serve.sh start`).
