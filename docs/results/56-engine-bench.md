# Task 56: one bench across the engine options

> Current gx10-1 state correction, 2026-09-22 07:17Z: the historical arms/boots
> below are unchanged evidence. Task59 now serves the retained task58 model/
> revision with seqs8, batch8192, captures1..8, MTPoff, context262144, block1600;
> KV13.15GiB/1,022,816 tokens/3.90x. See `59-prefill-and-sequence-budget.md`.
> The prior task58 boot3 is retained stopped for rollback.

Brief: `docs/tasks/56-engine-bench.md`. Box: gx10-1, every arm. Raw under
`bench/56/gx10-1/`. Every number below comes from
`bench/56/gx10-1/summary-all-arms.md` (rebuilt by `engine_bench.py --summarize`
from the raw files), the per-arm `meta.json`/`summary.json`, the engine's own
boot logs, and `identity/`. **No recommendation.** This file gives the numbers
and nothing else. The choice is Ryan's.

## What was run

There were four arms, all on 2026-09-21, run in the order **D, B, A, C**.
The table below shows them in the order A, B, C, D.

| arm | image (ref, id) | checkpoint @ revision | argv (identity file) | util | outage → served (docker's `Application startup complete`) | engine boot lines | bench run |
|---|---|---|---|---|---|---|---|
| D | recipe `spark-exl3-qwen3.8-flash-next:local`, `sha256:22579bd7…` | nvidia NVFP4 @`2061e0b0` | `identity/arm-D.json` (task 55's arm 2, already live) | 0.75 | 06:21:04.851 → **06:37:23.033Z** (16 min 18 s; this was task 55's arm-2 outage) | block 800; KV 11.47 GiB, 459,888 tokens, 3.51x at 131,072 (`bench/55/gx10-1/B2-first-boot-20260921T062544Z.log`) | 07:18:29–07:28:37Z |
| B | vendor `qwen38-flash-dgx:video-embeds-2`, `sha256:064c6c1e…` | nvidia NVFP4 @`2061e0b0` | `identity/arm-B.json` | 0.70 | 07:30:21.824 → **07:41:44.488Z** (11 min 23 s) | block 800; KV 6.49 GiB, 259,871 tokens, 1.98x (`boot-armB-container.log`) | 07:42:15–07:51:59Z |
| A | vendor, `sha256:064c6c1e…` | RadixArk NVFP4 fp8hybrid @`7b719225` | `identity/arm-A.json` | 0.70 | 07:53:17.068 → **08:05:07.666Z** (11 min 51 s) | block 800; KV 8.51 GiB, 340,938 tokens, 2.60x (`boot-armA-container.log`) | 08:05:45–08:14:03Z |
| C | recipe, `sha256:22579bd7…` | EXL3 K4.25 @`73a050c2` | `identity/arm-C.json` | 0.75 | 08:15:06.679 → **08:24:02.334Z** (8 min 56 s) | block 800; KV 13.27 GiB, 531,864 tokens, 4.06x (`boot-armC-container.log`) | 08:46:08–08:57:25Z |

The brain's `BRAIN_PREFIX_BLOCK` pin was **800 on every arm**. Every engine
printed block 800, so no brain restart was needed after arm D.

**Arm A is the baseline.** Its argv (`Args`) and image id are **identical**
to the old engine's own identity, which was captured before the task-55 swap
(`bench/55/gx10-1/B2-engine-identity-before-stop.json`).

These are the argv diffs between consecutive arms, quoted from `identity/argv-diff-*.txt`:

- **D → B** (`argv-diff-D-to-B.txt`):
  - The model path moves from `/root/.cache/huggingface/hub/…` to `/hf/hub/…`. It is the same nvidia snapshot `2061e0b0`.
  - Removed: `--tensor-parallel-size 1`, `--distributed-executor-backend mp`, `--enable-log-requests`.
  - Added: `--load-format safetensors`, `--enable-prefix-caching`, `--enable-chunked-prefill`, `-cc.cudagraph_mode=PIECEWISE`, `-cc.splitting_ops=[…12 ops…]`, `--no-enable-flashinfer-autotune`, `--enable-mm-embeds`.
  - Changed: `--max-num-seqs` 16 → 8, `--gpu-memory-utilization` 0.75 → 0.70.
  - `--scheduling-policy priority` and `--enable-prompt-tokens-details` only move position.
- **B → A** (`argv-diff-B-to-A.txt`): one line, the model path, from
  `models--nvidia--…/2061e0b0…` to
  `models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225…-fp8hybrid`.
- **A → C** (`argv-diff-A-to-C.txt`): this is the D → B diff reversed, with the
  model path changed to `models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c2…`.
  - C and D have the same argv and the same env except for the model path.
    This was checked element by element from `identity/arm-{C,D}.json`.

## The table

Each cell reads **p50 (worst; n)**. For latencies the worst is the maximum;
for rates it is the minimum.

The rows come from two tables, as planning ruled:

- **The strict keep-rule table** covers the short-window rows. A row is kept
  only if its per-request counter delta is exactly 1.
- **The load-annotated table** is the measure for decode and the brain path on
  all four arms. Production perception never pauses, and every 17–22 s decode
  window absorbs at least one describe.

The rows marked **[load-annotated]** come from the second table. Each of those
rows reports the other requests that completed in its window.

| row | A | B | C | D |
|---|---|---|---|---|
| prefill tok/s @500 uncached, quiet [strict] | 1509 (612; 6/6) | 1445 (568; 6/6) | 1266 (770; 6/6) | 1472 (1411; 5/6) |
| prefill tok/s @2,000, quiet [strict] | 1983 (1583; 6/6) | 1904 (1510; 5/6) | 1717 (810; 6/6) | 2094 (1588; 6/6) |
| prefill tok/s @8,000, quiet [strict] | 2346 (2334; 6/6) | 2388 (2335; 6/6) | **940** (634; 6/6) | 2066 (1850; 6/6) |
| prefill tok/s @2,000, under the flood [strict] | 1453 (733; 6/6) | 1895 (839; 6/6) | 1573 (838; 5/6) | 2023 (1654; 6/6) |
| request 1 TTFT ms, turn shape, 500 uncached [strict] | 375 (381; 6/6) | 388 (398; 6/6) | 424 (553; 6/6) | 370 (373; 6/6) |
| request 2 TTFT ms, continuation [strict] | 404 (418; 5/6) | 406 (419; 6/6) | 495 (511; 6/6) | 451 (476; 5/6) |
| decode tok/s, production describes only (item 3) [load-annotated] | 23.43 (22.67; 6); others 0,0,0,0,0,0 | 15.95 (15.03; 6); others 0,0,0,0,0,1 | 15.79 (15.21; 6); others 0,0,0,0,0,0 | 14.88 (14.18; 6); others 1,1,2,2,2,1 |
| decode tok/s, under the bench's flood (item 4) [load-annotated] | 17.46 (15.82; 6); others 4,2,2,3,2,3 | 12.34 (12.26; 6); others 3,3,4,5,5,3 | 12.23 (10.61; 6); others 4,4,3,3,3,5 | 11.55 (10.46; 6); others 6,7,5,7,5,6 |
| in-window describe p50 ms, flood decode rows | 3266 (n 15) | 3517 (n 23) | 2998 (n 21) | 3928 (n 22) |
| brain TEXT send → first delta ms, turns 2–10 (not eos-anchored) [load-annotated] | 676.4 (760.1; 9); cold turn 1 3,381.7 | 508.8 (884.1; 9); cold 6,599.0 | 1,127.9 (1,403.8; 9); cold 10,719.4 | 1,387.1 (1,510.6; 9); cold 14,200.4 |
| brain TEXT send → first clause ms, turns 2–10 (not eos-anchored) [load-annotated] | 1,287.3 (1,459.4; 8); cold 3,640.5 | 1,358.3 (2,367.1; 9); cold 7,346.3 | 1,887.2 (2,512.1; 9); cold 11,874.3 | 2,205.2 (2,569.3; 9); cold 15,224.2 |
| brain-side gap ms = send → first delta − the turn's engine TTFT (model_gateway row) [load-annotated] | 300.5 (390.3; 9); cold 370.4 | 80.2 (460.7; 9); cold 127.1 | 81.4 (413.0; 9); cold 144.2 | 407.0 (558.4; 9); cold 529.9 |
| KV pool tokens / concurrency at 131,072 (boot line) | 340,938 / 2.60x | 259,871 / 1.98x | 531,864 / 4.06x | 459,888 / 3.51x |
| block (boot line; brain pin) | 800; 800 | 800; 800 | 800; 800 | 800; 800 |
| MemAvailable MiB, "at serve" (sampled at the bench's gate pass; see below) | 25,590.5 | 25,400.9 | 14,135.5 | 9,343.4 |
| P seal: `cached_tokens` by pass, item 1 | [0, 16000, 16000] | [0, 16000, 16000] | [0, 8800, 16000, 16000] | [0, 8800, 16000, 16000] |
| bench flood (item 4): describes ok, latency p50 / worst ms, 2,296 tokens each | 22/22, 3270 / 4016 | 26/26, 3567 / 5668 | 27/27, 3067 / 6548 | 28/28, 3582 / 4741 |
| rows excluded by the keep rule (strict table) | turn_req2 1, decode_flood 2 | prefill_2000 1, decode 1, decode_flood 2 | decode_flood 1, prefill_flood_2000 1 | prefill_500 1, turn_req2 1, decode 6, decode_flood 6, brain_text_turn 10 |

About the P seal row: in items 2–4, P was cached at [16000, 16000] on every
arm. The last pass in each list is the confirmation pass, so the vendor image
fills in one pass after the cold one, and the recipe image needs two.

About the MemAvailable row: the harness labels it "at serve", but `box_at_serve`
is sampled after the bench's gate passes (`engine_bench.py:926`), not at
docker's serve stamp. That is 38 s after serve on A, 31 s on B, 22 min on C and
41 min on D.

In the strict table, **arm D's decode rows read n 0/6 (quiet) and n 0/6 (flood),
and its brain row reads n 0/10.**

- The decode rows are empty because each of D's decode windows absorbed 1–2
  ambient requests.
- The brain rows are empty because all ten failed a voice-mark check. The
  check counted every gateway row that named the bench session: gate,
  turn_admitted, tool_loop, recall, body.emotion and history_reseed. It was
  found too broad and was narrowed before arms B, A and C (commit 81feb07d,
  "task 56: the load-annotated table … a voice-mark check narrowed").

## Comparability

- **The ambient load was not constant across arms.** The room went dark
  between arms D and B: from about 07:45Z, perception's gist reads "a dimly lit
  room". Production SEV fires on motion, so the "production describes only"
  decode row carries whatever the room did: D's windows absorbed 1–2 other
  requests, and A's, B's and C's absorbed 0–1.
- **Item 4's flood is the controlled load.** Each describe is the production
  shape (2,296 tokens, 8 frames) sent at SEV's 7 s cadence, 22–28 describes per
  arm, all distinct clips that had never been sent before.
- **The brain-side gap is not engine-independent.** It is the brain's time
  outside the engine's TTFT, but prompt assembly calls the engine's
  `/tokenize`.
- **The samples are small.** Each engine cell has n=6, each brain cell n=9 turns
  after the cold one, and every arm had a single boot.

## What each arm could not measure

- **Every arm:** the results 46 chain's eos, attach and first-audio legs. A
  text session has no speech and no voice socket, and it takes the continuous
  path as one engine request. So no eos → first clause row exists, and the
  brain rows above are send-anchored.
- **A:** its first-clause row has n 8, not 9. Turn 10 replied "bench check",
  and that reply produced no first clause.
- **B:** no row was lost beyond the keep-rule exclusions listed in the table.
- **C:** no row was lost beyond the keep-rule exclusions listed in the table.
- **D:** it has no strict-table decode or brain row (reasons above). Its decode
  is measured only under 1–2 ambient requests per window.

## Facts that fall out of the table

These are measurements, not a ranking.

- **A vs B isolates the checkpoint.** The two arms share the image and the
  argv, and the model path is their only difference.
  - Decode: 23.43 vs 15.95 tok/s. A is 7.48 tok/s higher, ×1.47.
  - Decode under the flood: 17.46 vs 12.34. A is 5.12 higher, ×1.41.
- **C vs D also isolates the checkpoint**, EXL3 K4.25 against nvidia NVFP4.
  The two arms share the image, the argv and the env, and differ only in the
  model path.
  - Decode: 15.79 vs 14.88. D's windows carried 1–2 other requests and C's
    carried 0.
  - Decode under the flood: 12.23 vs 11.55.
  - Prefill at 8,000: 940 vs 2,066.
- **B vs D share the checkpoint** (nvidia NVFP4 @`2061e0b0`) and differ in the
  image and the argv.
- **C's prefill at 8,000 uncached is 940 tok/s.** The other three arms reach
  2,066–2,388, which is 2.2–2.5× C's rate.
- **Sealing the 16,000-token P prefix takes a different number of passes per image.**
  - The recipe-image arms (C, D) need three passes to seal it: [0, 8800, 16000].
  - The vendor-image arms (A, B) need two: [0, 16000].
- **Request-1 TTFT on the turn shape is 370–424 ms on all four arms**, a spread
  of 54 ms.

## Where the raw data lives

Each arm's files are under `bench/56/gx10-1/arm-{A,B,C,D}-<UTC>/`:

- `raw.jsonl` has every request with every field.
- `flood.jsonl` has the describes.
- `load.tsv` has the box and the engine sampled at 1 Hz.
- `meta.json`, `summary.json` and `summary.md`.
- `answers/` has the ten brain turns' replies and the decode answers verbatim.
  They are for Ryan's reading and carry no metric.

**103 clips were spent:** D 28, B 26, A 22, C 27, one line each in
`bench/56/gx10-1/clip-spend-56.jsonl`. All 103 are transcribed into
`bench/53/clip-ledger.md`.

## State left

The engine is on **arm C**: the recipe image with EXL3 K4.25 @`73a050c2`, util
0.75, MTP off, kv auto, `--scheduling-policy priority`. It serves from
08:24:02.334Z. The detached policy service's read-back at 08:24:10Z proved the
`unless-stopped` restart policy. The engine stays on arm C until Ryan chooses
from the table.
