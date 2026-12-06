# 839: Qwen4-35B-A3B at FP8 against the NVFP4 build (gx10-2)

A MEASUREMENT for Ryan's question (forum thread: "this model does not quantize well").
Every earlier Qwen4 read (783, 787, 802) used `primitive-ai/Qwen4-35B-A3B-NVFP4` @5e97d19.
This run puts the official FP8 build beside that NVFP4 build: same day, same image, same prompts, sampling and seed.
It chooses nothing and changes nothing the robot runs. Raw rows are under `bench/839/raw/` (ids and text only). No row of `docs/architecture/personality.md` moved: a model read, not a build.
Times are UTC from gx10-2's clock. The forum author's patched recipe is out of scope.

## The two arms

| arm | checkpoint @ revision | quantised | the rest |
|---|---|---|---|
| F8 | `Qwen/Qwen4-35B-A3B-FP8` @4d35041 (official HEAD) | routed experts: FP8 W8A8, 128x128 weight blocks, dynamic activations; n-gram table FP8 | BF16 |
| N4 | `primitive-ai/Qwen4-35B-A3B-NVFP4` @5e97d19 (783/787's) | routed experts: NVFP4 W4A4, group 16; n-gram table FP8 | BF16 |

- **Live Qwen3.6, from its unit** (`tier-b-qwen36-a3b.service`): `unsloth/Qwen3.6-35B-A3B-NVFP4` @739af1e7, mixed compressed-tensors.
  - NVFP4 W4A4 on routed and shared experts in layers 0-31.
  - FP8 W8A8 (per channel, per token) on attention, the DeltaNet projections, lm_head and the experts in layers 32-39.
  - KV cache fp8, on vLLM 8e685d198.
- **F8 provenance** (`bench/839/step0/README.txt`):
  - Download: public, no token (`token=False`, `HF_HUB_DISABLE_IMPLICIT_TOKEN=1`, `env -u HF_TOKEN`).
  - 55 files, 60,201,793,333 B, 0 sha256 mismatches against the Hub listing (`step0/sha256_files_fp8.txt`).
  - Remote code: the tokenizer, encoder, processor and detector `.py` files and both templates are sha256-equal to official `Qwen/Qwen4-35B-A3B` @849378c, and byte-equal to the files 783 read (`step0/fp8_vs_official_sha256.txt`, `snapshot_vs_official.txt`).
  - `tiktoken.model` has a different sha256 but holds the same 248,044-line vocabulary. The official file uses CRLF line endings and FP8's uses LF; after CRLF->LF they are byte-equal (`step0/tiktoken_cmp.txt`).
- **Engine:** both arms ran on 783's image, `vllm/vllm-openai@sha256:d835af2c…` (vLLM 0.1.dev26393+gf247de72b). Reading its code showed no newer vLLM was needed for F8.
  - Routed-expert kernels from the start lines: F8 `TritonOrDeepGemmExperts [w=float8_e4m3fn, a=float8_e4m3fn]`, N4 `FlashInferExperts [w=nvfp4, a=nvfp4]`.
  - Attention: `QWEN4_EXP_QSA_TRITON [kv_cache=fp8]` on both.
- **Argv:** 783's `run_bench.sh`, the same for both arms (`bench/839/engine.sh`), with these changes:
  - `--network none`; the engine serves a Unix socket in a mode-700 dir, and `bench/839/uds_proxy.py` is the only listener, on 127.0.0.1:18404.
  - GPU share 0.45 for F8; N4 kept 783's 0.35.
  - `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1` were added before N4 (brief 844). F8 ran without them; see Network.

## Windows (`bench/839/raw/window.txt`)

Each window followed 783's steps:
1. A hard night check (a window may not run past 08:40Z unless today's `nightly_window` job has ended success).
2. The start check under benchguard.
3. The restore timer armed first, +3,600 s.
4. memguard (stops the engine below 20 GiB).
5. Live Tier B stopped with `--job-mode=ignore-dependencies`.

TTS and STT stayed active throughout. Each window: MTP 1 load, its arms, then MTP 0 load, its arms, then the live unit restarted.
Back means active, `/v1/models` answering, NRestarts 0 and watchdog active.

| arm | Tier B down | back | side of the robot's nightly window | MemAvailable low |
|---|---|---|---|---|
| F8 | 06:26:05.711Z-06:58:04.912Z (31 min 59 s) | 06:58:04.912Z | before (night check: span 3,600 s ends before 08:40Z) | 34.8 GiB |
| N4 | 13:16:42.404Z-13:40:52.528Z (24 min 10 s) | 13:40:52.528Z (`/health` 200) | after (12-06's nightly ended success) | 44.8 GiB |

- The live Qwen3.6 arms ran beside the robot from 13:41:01Z to 13:43:12Z, outside any window.
- Bench guard (`raw/guards.jsonl`): his last voice turn was 10,214-18,881 s old at each arm's start. No onset came, no arm was stopped, and none is marked "run beside his turns".
- The no-argument wait script read 0 test processes before every arm.
- Commands:
  - `python -I bench/839/window.py open 3600 2700 [--arm-only]`, `stop-live`, `engine f8|n4 MTP UTIL [IMAGES]`, `close`.
  - `python -I bench/839/arms839.py frozen|decode|voice <base> <label> [--key]`.
  - `python -I bench/839/vision839.py run f8|n4 off|low` and `gestures f8|n4`.
  - Tables: `python3 -I bench/839/report839.py` (`raw/analysis.json`).
  - Interpreter for arms and vision: `/home/ryan/venvs/vllm/bin/python`.

## (1) 783's frozen request set and the answer pairs

- The requests: 48 unchanged from `bench/783/frozen_requests.json` (four families x 12), JUDGING sampling, strict json_schema, thinking off, priority 10, and `seed: 839` on every engine.
- 0 parse errors and 48/48 `finish: stop` on all five runs.

Agreement on 783's key fields, then the exact answer (n=12 per family; MTP 0 as in 783):

| family | F8 vs N4 | F8 vs live | N4 vs live | F8 MTP 0 vs MTP 1 | N4 MTP 0 vs MTP 1 |
|---|---|---|---|---|---|
| afterthought (kind, agenda_item) | 12 / 12 | 9 / 9 | 9 / 9 | 12 / 12 | 12 / 12 |
| late_context (web, memory present) | 9 / 8 | 9 / 9 | 7 / 7 | 11 / 11 | 9 / 6 |
| late_context_partial (+ react) | 11 / 5 | 10 / 1 | 9 / 1 | 10 / 8 | 11 / 4 |
| thread_note (to_me, role, move) | 7 / 1 | 0 / 0 | 1 / 0 | 9 / 7 | 6 / 2 |

- **afterthought:** F8 and N4 both say `none` 12/12.
  - Live says none 9, correction 1, addition 1, question 1.
  - 783's afterthought gap against live (the corrections) is the same on both builds, so it is not the 4-bit quantisation.
- **late_context:** N4 asks the web on 4 of 12, F8 on 1, live on 1. F8 asks memory on 2, N4 on 1, live on 1.
- **thread_note:**
  - F8 vs N4 differ 5/12 on the key, about as much as one build against itself (MTP 0 vs MTP 1: 3/12 for F8, 6/12 for N4).
  - Neither build matches live on the key: live's moves are rest 7 and ask 5; F8's are rest 8 and follow 4; N4's are rest 8, follow 3 and one other.
- The noise line (same build, MTP 0 vs MTP 1, same seed) is as large as the F8-N4 gap on late_context and thread_note.
- **Blind pairs** (`raw/pairs.jsonl`): 144 = 48 requests x 3 pairings (F8-N4, F8-live, N4-live), sides shuffled by `Random(839)`, no build name in the file. The key is in `raw/pairs_key.json`.
- The F8-N4 key disagreements in full: `raw/disagreements-f8-n4.md`. No quality verdict is given.

## (2) 787's A4 arms on his 120 yardstick labels

- The labels were read again `mode=ro` (`bench/839/dump_rows_gx10_1.py`: `tools/bakeoff.py`'s SAMPLE_SQL and LABELS_SQL). Sample version 2, frozen 2026-12-05T22:24:01.341Z, 120/120 labelled.
- The label counts equal 787's: people 0: 59, 1: 61; interruptible free 82, occupied 31, partly 7.
- The prompts are 787's gist read (one middle frame, 640 px q85), seed 839.
  - Thinking off: `enable_thinking:false`, 81 tokens.
  - Low: `reasoning_effort:"low"`, 2048 tokens.
- Both ran at MTP 1, as 787 did. 787's own rows are rescored on the same labels for reference.

| arm | people=0 (59) | people=1 (61) | doing=desk (50) | doing non-other (58) | free (82) | partly (7) | occupied (31) | people / interr. total |
|---|---|---|---|---|---|---|---|---|
| F8off | 56/59 (95%) | 59/61 (97%) | 40/50 (80%) | 42/58 (72%) | 75/82 (91%) | 1/7 (14%) | 5/31 (16%) | 115 / 81 |
| N4off | 56/59 (95%) | 59/61 (97%) | 41/50 (82%) | 43/58 (74%) | 72/82 (88%) | 4/7 (57%) | 5/31 (16%) | 115 / 81 |
| F8low | 57/59 (97%) | 59/61 (97%) | 42/50 (84%) | 44/58 (76%) | 39/82 (48%) | 4/7 (57%) | 10/31 (32%) | 116 / 53 |
| N4low | 58/59 (98%) | 59/61 (97%) | 43/50 (86%) | 47/58 (81%) | 54/82 (66%) | 6/7 (86%) | 8/31 (26%) | 117 / 68 |
| 787 A4off (N4, 12-05) | 55/59 (93%) | 59/61 (97%) | 41/50 (82%) | 43/58 (74%) | 71/82 (87%) | 3/7 (43%) | 4/31 (13%) | 114 / 78 |
| 787 A4low (N4, 12-05) | 58/59 (98%) | 59/61 (97%) | 44/50 (88%) | 46/58 (79%) | 51/82 (62%) | 6/7 (86%) | 9/31 (29%) | 117 / 66 |
| 787 A0 (live gist path) | 58/59 (98%) | 58/61 (95%) | 47/50 (94%) | 50/58 (86%) | 60/82 (73%) | 3/7 (43%) | 23/31 (74%) | 116 / 86 |

- `partly` has n=7 in every row, so each figure rests on 7 items.
- people=2+ (n=0) and doing idle/eating/talking/moving (n=3, 3, 1, 1) are too few to score.

Interruptible confusion: his label (rows) against the arm's answer (free / partly / occupied):

| his label | F8off | N4off | F8low | N4low | 787 A0 |
|---|---|---|---|---|---|
| free (82) | 75 / 4 / 3 | 72 / 9 / 1 | 39 / 13 / 29 (+1 none) | 54 / 18 / 10 | 60 / 6 / 16 |
| partly (7) | 5 / 1 / 1 | 3 / 4 / 0 | 1 / 4 / 2 | 0 / 6 / 1 | 0 / 3 / 4 |
| occupied (31) | 17 / 9 / 5 | 15 / 11 / 5 | 3 / 18 / 10 | 3 / 20 / 8 | 1 / 7 / 23 |

- **Thinking off:** F8 and N4 score the same totals (81/120 interruptible, 115/120 people). Both read occupied as free about half the time (17 and 15 of 31). They give the same answer on 98/120 interruptible, 108/120 doing and 116/120 people.
- **Low:** F8 calls 29 of his 82 free items occupied (N4: 10), so its interruptible total is lower (53 against 68).
- On his `other` (62), both say `unknown`: F8off 58, N4off 57.
- Wall per item, median: F8off 1.1 s, N4off 1.0 s; F8low 5.6 s (240.5 out tokens), N4low 4.2 s (196).

## (3) 802's G1 on the 22 gesture holds (S2 `g-20261205T222055Z`; S1 excluded)

**NEAR only, one hold per gesture: every per-gesture cell is ONE sample (n=1).**

| arm | gestures right (n=16) | lookalikes called a gesture (n=6) | wall median / max |
|---|---|---|---|
| G1-f8 | 10/16 | 2/6 (scratch_head, chin_on_hand -> cupped_ear) | 1.6 / 1.74 s |
| G1-n4 | 9/16 | 1/6 (scratch_head -> cupped_ear) | 1.2 / 1.34 s |
| 802 G1 (N4, 12-05) | 9/16 | 2/6 | 1.2 / 1.25 s |

- The builds differ on three holds, each n=1:
  - stop: F8 says stop, N4 says wave.
  - beckon: F8 says wave, N4 says none.
  - chin_on_hand: F8 says cupped_ear, N4 says none.
- Both miss nod, head_shake and shrug (`none`), and both read phone_to_ear as cupped_ear and point_object as point_robot.
- A 1-hold difference is not a measured difference. Per-prompt table: `report839.py` section (3).

## (4) Speed and cost

Frozen set, medians of 12 per family: TTFT ms / decode tok/s (`raw/frozen-*.json`).

| family | live Qwen3.6 | F8 MTP 0 | F8 MTP 1 | N4 MTP 0 | N4 MTP 1 |
|---|---|---|---|---|---|
| afterthought | 152 / 64.2 | 283 / 30.0 | 307 / 46.8 | 178 / 31.4 | 200 / 50.7 |
| late_context | 128 / 64.9 | 256 / 29.9 | 281 / 43.7 | 156 / 31.5 | 177 / 51.1 |
| late_context_partial | 141 / 64.0 | 275 / 30.1 | 297 / 46.0 | 166 / 31.5 | 189 / 50.2 |
| thread_note | 177 / 65.1 | 324 / 29.9 | 342 / 46.4 | 202 / 31.3 | 229 / 51.5 |

**Decode arm** (256 tokens, `ignore_eos`, 5 runs; median, min-max):
- live: 67.0 (66.7-67.5) tok/s.
- F8: 30.2 (30.0-30.2) at MTP 0, 40.4 (40.2-40.5) at MTP 1.
- N4: 31.3 (31.3-31.4) at MTP 0, 43.5 (41.6-44.7) at MTP 1.
- MTP draft tokens accepted over each MTP 1 run (`raw/mtp1-metrics-*.txt`): F8 22,508/27,389 (82%), N4 16,938/20,731 (82%).

**Voice first byte** (783's arm, medians of 6, ms; alone / with a Tier B call in flight):
- live: 296.7 / 604.0
- F8 MTP 1: 305.5 / 651.2
- N4 MTP 1: 306.1 / 653.1

**Load and memory** (start lines `raw/startlines-*.log`; `raw/mem.jsonl`):

| | F8 MTP 0 | F8 MTP 1 | N4 MTP 0 | N4 MTP 1 |
|---|---|---|---|---|
| unit start to `/v1/models` | 98.3 s | 118.3 s | 88.3 s | 118.4 s |
| weights (GPU) | 36.5 GiB | 37.39 GiB | 23.18 GiB | 24.81 GiB |
| KV cache | 15.53 GiB, 546,133 tok | 16.12 GiB, 429,916 tok | 17.16 GiB, 588,263 tok | 16.52 GiB, 422,051 tok |
| MemAvailable drop at ready | 58.1 GiB | 58.0 GiB | 45.4 GiB | 45.1 GiB |
| container cgroup | 4.48 GiB | 4.84 GiB | 4.36 GiB | 4.90 GiB |

- GPU memory sits outside the cgroup on GB10. The n-gram table stays on disk (`disk_offload`) on both builds.
- **Beside TTS and STT (Tier B down):** both fit.
  - F8 left 34.8-37.6 GiB MemAvailable. A `llama-server` process (9.3 GiB GPU) was also up during the F8 window and absent in N4's.
  - N4 left 44.8-47.3 GiB.
- **Beside the live Tier B as well:** neither fits. With live Tier B up, MemAvailable was 43.6-46.4 GiB at each window's start check, under F8's 58 GiB. N4's 45 GiB would leave about 0, below the 16 GiB floor.

## Network

- Both engines ran in `--network none`. Their namespace's own counters (`bench/839/netcount.py`, `raw/netcount.jsonl`; container PID read by one inspect field) showed `lo` only, 0 bytes rx/tx, Tcp ActiveOpens 0, Udp OutDatagrams 0, at every ready and stop.
- **N4: no connect** (every counter 0).
- **F8: no connect, and no packet left.** `Ip.OutNoRoutes` was 4 at each ready and 12 by the end of the 22-minute MTP 1 run: attempts to reach an off-box address, refused because there is no route.
  - By code read, these are vLLM's usage-stats report (`vllm/usage/usage_lib.py`: on unless `VLLM_NO_USAGE_STATS`/`DO_NOT_TRACK`, it posts to stats.vllm.ai at start and every 600 s). The destination was not observed.
  - With both switches set (brief 844), N4 shows 0.
  - The live units ran `--network host` without those switches until 844's restart at 13:08:49Z.

## What stays on disk

- The FP8 checkpoint: 60,201,793,333 B at `~/.cache/huggingface/hub/models--Qwen--Qwen4-35B-A3B-FP8/snapshots/4d35041fcd017a5608bd83bb65388757919d029c`.
- The frame copies (120 yardstick middle frames, 131 gesture frames, frames.jsonl) and the store dump were removed by exact path from the manifest (`bench/839/fetch839.py clean`). So were the scratch read-outs of the image. Nothing was written on gx10-1.

## Read (no verdict; his choice)

- **Quality:**
  - On every measured read, F8 and N4 differ by about as much as one build differs from itself across MTP 0 and MTP 1.
  - The only gap above that noise is F8low calling free items occupied (29/82 against N4low's 10/82).
  - At 8 bits the model keeps the same habits found at 4 bits: no afterthought corrections, `unknown` for his `other`, occupied read as free. These come from the model, not from NVFP4.
- **Speed:** on this image F8 is slower than N4 at both MTP settings (decode 30.2 against 31.3 tok/s at MTP 0; 40.4 against 43.5 at MTP 1) and has about 100 ms more TTFT. Both are under half of live Qwen3.6's 67 tok/s.
  - The forum's 30 tok/s stock FP8 matches F8 MTP 0 here (30.2).
- **Cost:** F8 takes 13 GiB more memory than N4.
- The patched recipe is a second brief only if F8 is clearly better than N4. On these counts it is not.
