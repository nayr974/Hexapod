# 744: the voice generates faster, and beside Tier B (a measurement)
no-row-moved: a bench measurement on gx10-2; serves `personality.md` section 9 (the voice turn: text to voice); nothing live changed.

Brief: `docs/tasks/744` (planning, 2026-12-02/03), narrowed by planning's two messages: arm D (the 0.6B model) withdrawn, nothing downloaded; arm E added. Box: gx10-2, 2026-12-03, times are the box clock (UTC).

**Nothing live was changed.** tts-qwen3-vc (MainPID 2580374, NRestarts 0), stt-nemo-speech, stt-second-pass and tier-b were not stopped, restarted, exec'd or reconfigured.
- Bench requests to the live Tier B went one at a time, user `bench-744`, priority 10. Nothing went to session reachy.
- **His voice turns.** He spoke at 00:57:51-01:07:36Z, read from the turns table on gx10-1 with mode=ro.
  - From planning's hold, every arm was gated on 10 quiet minutes (`quiet.sh`). Synthesis resumed at 01:18:33Z.
  - The bench synthesis before the hold (00:58:18-01:02:00Z) overlapped no live synthesis. The live TTS log has no `tts.accepted` between 00:56:45 and 01:02:43Z.
- **The live voice's timing while the bench ran.** It took one live request in the whole session window after the first bench start, at 01:14:07Z. It came while the bench was idle (01:02-01:18Z). So no live clause was synthesised beside a bench arm: as a fact, the bench did nothing to the live voice's timing.
  - Live first chunk p50 was 466 ms at 00:50-00:58Z and 457 ms at 01:02-01:12Z, with mid-clause steps p50 45.2 and 44.7 ms. Source: tts-qwen3-vc.log, `tts.chunk` lines.
- **Land gates.** `pytest` was seen running at 00:57:19Z (tests/contract) and at 01:18:33Z (tests/body/motion plus seams) as the arms began. Both are CPU-only. Step times at those starts match the quiet arms (43.3 and 43.1 ms).
- Memory: MemAvailable minimum 36.07 GiB across all bench starts (`raw/memwatch.log`). The 24 GiB guard never fired. The Tier B watchdog floor is 16.

## Setup
- **Bench copy.** `bench744-tts`, started by `bench/744/start.sh`: 704's driver route, the live image by id `sha256:85d459f3...44d16`, `--network none`, KV 1024, the reference's last 50 frames as phase-1 codec context. The driver is `bench/744/bench744.py`, which is 704's driver plus the arms below.
- **Today's live output.** The live server's own code (`deploy/tts-qwen3-vc/run_server.py` from this worktree, `TTS_REF_CONTEXT_FRAMES=50`, `--max-seq-len 1024`) was run as `bench744-srv` on 127.0.0.1:8015 (`bench/744/start_server.sh`, `render_srv.py`), with a copy of today's voice store.
  - The driver's baseline is byte-identical to it on all four sentences (`cmp`).
  - The voice's `ref_voice.pt` changed at 11-30 18:26 MST, after 704's clips, so 704's r50.wav is not today's voice.
- **Sentences.** s0-s2 are 704's three; s3 is "I will back you up." (`texts4.json`).
- Versions: torch 2.14.0+cu130, CUDA 13.0, transformers 4.57.6, faster-qwen3-tts 0.2.6 (5ae964a39), triton 3.8.0. GPU GB10, driver 580.173.02.
- Commands are in `bench/744/runseq.sh`, `block.sh` and `overlap.py`. Raw data: `bench/744/raw/res/*.json` (each carries its spec and epochs) and `raw/E/`.

## E. The voice beside Tier B (first, as planning asked)

**(1) Why, measured.**
- Method: one render of s0 (5.84 s of audio) on the bench copy, beside one bench call to the live Tier B, with step timers stamped in epochs (`overlap.py`).
- "pre": a 5.9k-token prompt sent 0.2 s before the voice request. "dec": a 250-token prompt decoding 600 tokens, voice request at 1.5 s.
- Tier B alone: a 5.9k-token prefill takes 943 ms (TTFT), then decodes at 71 tok/s (`raw/E/base_tb6k.json`).

| voice | beside | TTS first byte ms | xRT | step ms | mask build ms | Tier B TTFT ms | Tier B tok/s |
|---|---|---|---|---|---|---|---|
| today | alone | 423, 459 | 1.66 | 42.5 | 6 | - | - |
| today | pre x3 | 2608-2647 | 0.85-0.87 | 45 (83 in Tier B's decode) | 1783 | 1022-1050 | 36-37 |
| today | dec x2 | 2392-2464 | 0.69 | 83.5 | 1624 | 138-142 | 45-47 |
| fast mask (bf16) | pre x3 | 931-957 | 0.84-0.85 | 83 | 2 | 1720-1792 | 28-33 |
| fast mask (bf16) | dec x2 | 845-846 | 0.86 | 83.4 | 2 | 119-141 | 48 |
| int8 + fast mask | alone | 277 | 2.75 | 23.1 | 0.03 | - | - |
| int8 + fast mask | pre x3 | 644-670 | 1.30 | 49.2 | 2 | 1635-1661 | 40.5 |
| int8 + fast mask | dec x2 | 575-590 | 1.35 | 48.5 | 2 | 108-142 | 56.3 |
| int8, today's mask | pre / dec | 2342-2375 / 2210-2225 | 1.00 / 0.95 | 47 / 48.8 | - | 1024-1031 | 37-38 / 55 |

- **What the GPU does: time-slicing between the two processes.** The compute policy is `Timeslice Default` and there is no MPS.
  - Beside Tier B every voice step takes exactly 2x: talker 21 -> 41 ms, predictor 21 -> 40 (`raw/E/base_dec1.json`).
  - Tier B's decode drops 71 -> 45-48 tok/s beside the voice.
  - The two alternate on the GPU rather than run concurrently. Memory bandwidth is not split between concurrent kernels; each process has the GPU for its slice.
- **Where today's 2.4-2.6 s first byte goes: the suppress mask, not the model.** Each request builds the codec's suppress mask with 1,023 single-element writes, `suppress_mask[i] = True` (faster-qwen3-tts `streaming.py:49-52`, inside `fast_generate_streaming`, the live call).
  - Each write is a pageable host-to-device copy that blocks the host.
  - Alone the loop costs 6 ms. Beside Tier B each write waits for the voice's next time slice, about 1.7 ms each: 1,623-1,783 ms per request.
  - The model's own work in that window is small: preparing the prompt is 1.1 ms alone and 22 ms beside Tier B (`raw/res/50_prep_alone.json`, `51_prep_beside_dec.json`). 704 and 673 did not see this, because the live `prefill_ms` starts after the mask.
  - While the voice sits in that loop it barely uses the GPU. That is why Tier B's TTFT is near its alone figure in today's arm (1.02-1.05 s) and rises to 1.6-1.8 s once the voice really runs beside it.
- **Tier B's prefill.** It is already chunked: live argv `--enable-chunked-prefill --max-num-batched-tokens 2048`, so 5.9k tokens run as three chunks in 943 ms.
  - The voice's step is 83 ms whether it overlaps Tier B's prefill or its decode. Under time-slicing, the chunk length does not show in the voice's step.

**Replay, his last 20 replies (47 clauses, `raw/clauses20.json`, read with mode=ro on gx10-1).**
- Each clause was rendered on the bench copy. Under "Tier B busy", the live Tier B was kept in one bench call at a time (5.9k-token prompt, 150 tokens) for the whole block (`block.sh`, `tierb_loop.py`).
- Dries were counted through the brain's own trim and cushion (`replay.py`, 704's, at this tree): `raw/replay.txt`.

| voice | Tier B | dries (replies with) | total dry | median dry | clause-0 first byte p50 | first audible p50 / p90 | Tier B TTFT p50 / tok/s |
|---|---|---|---|---|---|---|---|
| today | idle | 0 (0) | 0 | - | 422 | 525 / 864 | - |
| today | busy (01:39-01:43Z) | 32 (16) | 22.39 s | 838 ms | 2484 | 2594 / 3367 | 1731 / 42.2 (42 calls) |
| fast mask (bf16) | busy (01:36-01:39Z) | 29 (16) | 20.26 s | 791 ms | 828 | 935 / 1907 | 2081 / 31.5 (25) |
| int8 + fast mask | idle | 0 (0) | 0 | - | 276 | 379 / 681 | - |
| int8 + fast mask | busy (01:34-01:36Z) | **0 (0)** | 0 | - | 589 | 705 / 1196 | 1752 / 32.2 (17) |

**(3) THE TARGET** (with a Tier B call in flight: first byte within 150 ms of clear, and no dry over 60 ms on the replay):
- Today: **no**. First byte +2,062 ms; 32 dries, median 838 ms.
- Fast mask: **no**. First byte +406 ms; 29 dries, because the bf16 voice is at 0.86x beside Tier B.
- int8 + fast mask: **dries yes** (0 over 20 replies), **first byte no**. 589 against its own clear 276 (+313), or against today's live clear 422 (+167).

**(2) What could let them share.**
- **Smaller prefill chunks: not tested.** A bench Tier B would hold about 40 GiB (live: 39,870 MiB). With MemAvailable at 47 GiB and the watchdog floor at 16, it does not fit beside the live one.
  - The build's knobs: chunked prefill is on at 2048 tokens; `long_prefill_token_threshold` defaults to 0, i.e. off (`vllm/config/scheduler.py:70`).
  - Expected from the measurement above: little. Under time-slicing the voice's step is 2x for prefill and decode alike, and smaller chunks would lengthen Tier B's prefill.
- **Time-slice setting: not tested, needs root.** `nvidia-smi compute-policy --set-timeslice 0..3` (DEFAULT, SHORT, MEDIUM, LONG) exists on driver 580.173.02; current: Default.
  - Expected: a SHORT slice cuts each host-blocking wait (the about 1.7 ms per mask write and per sync). It does not change the 50% share.
  - This is a root command, for planning to put to Ryan.
- **CUDA MPS: not tested, needs root and both live units restarted.** `nvidia-cuda-mps-control` is installed.
  - MPS runs the two processes' kernels concurrently instead of alternating them.
  - `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE` per client is the only true cap on Tier B's share of the GPU.
  - It needs a control daemon; with Tier B's container as root and the voice's as 1000, that means a root daemon. Both containers must also be started on its pipe directory, so both live units are restarted. Ryan's hand.
- **A cap in place of a full stop: read, not run.** This vLLM build has `POST /pause?mode=keep` ("Freeze requests in queue; they resume on /resume") and `POST /resume` (`vllm/entrypoints/serve/dev/rlhf/api_router.py:29,74`).
  - It is registered only with `VLLM_SERVER_DEV_MODE=1` (`entrypoints/openai/api_server.py:225`), a change to the live unit.
  - The API-key middleware guards one path prefix (`entrypoints/serve/utils/server_utils.py`, `GUARDED_PREFIX`). The dev routes would sit outside it, open on 192.168.88.3 with `/sleep`, `/collective_rpc` and the weight-update routes.
  - It is a pause, not a share. It would replace 673's abort-and-reissue (`brain/gateway_voice/tier_b_yield.py`) with freeze-and-continue, so no Tier B prefill is thrown away.
- **Each again with arm A's voice:** done (the int8 rows). It is the only arm that holds real time beside Tier B (1.30-1.36x), and the only one with no dries.

## A. Lower precision (leads)
- **Route.** Weight-only 8-bit, per output channel (absmax), on every Linear of the talker's 28 layers (196), and of the predictor's 5 layers, its 15 heads and its input projection (51).
  - Each is dequantised inside a Triton GEMV fused by `torch.compile` (inductor, `dynamic=False`, coordinate-descent tuning) and captured in the existing CUDA graphs. A prefill (M > 2) dequantises eagerly.
  - Nothing is installed: torch 2.14 in the live image, no torchao.
  - torch's own `_weight_int8pack_mm` and `_scaled_mm` (FP8 W8A8) were slower than bf16 at one token (`raw/res/12_qbench2.json`, eight weights cycled so none sits in L2). There, 2048x6144: bf16 150.8 us, compiled bf16 96.5, int8 50.0, fp8 48.6, int8pack 283, scaled_mm 72.7.
- **The floor.** The talker reads about 2.8 GB of bf16 weights a step (about 10 ms at 273 GB/s); 8-bit halves that to about 5 ms. Measured: talker 21.7 -> 10.6 ms.
  - cuBLAS reaches about 167 GB/s on these one-token matmuls; the Triton GEMV reaches about 260.
- "Weight-only first" (A1) changes the talker only. "Then with the predictor's graph rebuilt" is A2/A3.
- Steps: events-timed, 3 sentences, 150+ steps, quiet GPU, 01:23-01:25Z (`raw/res/31_steps_*.json`).

| arm | talker ms | predictor ms | step ms | xRT | first byte ms | peak CUDA reserved GiB | sentences s0-s3, s | byte-identical |
|---|---|---|---|---|---|---|---|---|
| today (bf16) | 21.7 | 21.0 | 43.3 | 1.43 | 490 | 5.07 | 5.84 3.76 3.36 1.20 | (reference) |
| A0: same bf16 weights, compiled GEMV, both | 16.7 | 19.1 | 36.3 | 1.77 | 423 | 8.15* | 6.24 3.76 3.44 1.20 | no |
| A1: int8 talker | 10.6 | 21.4 | 32.6 | 1.81 | 403 | 6.72* | 5.84 3.76 3.36 1.12 | no |
| A2: int8 talker + predictor | 11.2 | 13.0 | **25.2** | **2.28** | **328** | 6.90* | 5.20 3.68 3.36 1.12 | no |
| A3: fp8 talker + predictor | 11.7 | 14.6 | 27.2 | 2.15 | 367 | 6.92* | 6.64 4.08 4.24 1.04 | no |

- \* These include the bf16 originals, kept so the bench could switch back. Deployed, 8-bit holds about 1.4 GB less than today.
- Rebuilding a graph is not what changes the audio: a bf16 predictor graph rebuilt (`pred15`) and the full restore to bf16 (`R_restore_bf16`) are byte-identical to today.
- No 8-bit or compiled arm is byte-identical. The sampled codes diverge, and the sentence lengths differ.
- **For his ear:** `bench/744/clips/A2_int8_both.wav` (and A1, A3, A0) against `clips/live_today.wav`: the four sentences, 400 ms apart.

## B. The predictor's 20.9 ms
- **Passes.** Per frame, 15 passes run in sequence: a 2-token prefill, then 14 single-token passes. Each pass is the 5-layer stack, one of the 15 heads, then top-k sampling (`predictor_graph.py:115-167`).
  - They are autoregressive across codebooks, so they do not batch.
  - The StaticCache already keeps K/V across the 15 passes.
  - The whole loop is already one CUDA graph.
- **Slope** (`raw/res/21_steps_ncb*.json`, `31_steps_ncb3/ncb1.json`): codebooks 15 / 11 / 7 / 3 / 1 give predictor 20.9 / 15.2 / 10.6 / 4.2 / 1.45 ms. That is **1.39 ms a pass**.
  - A pass's bf16 weights are about 157 MB (0.58 ms at bandwidth), so a pass runs at about 2.4x its floor. The rest is the small kernels.
  - vLLM-Omni's design note counts about 60 kernels per predictor pass, and cuts them with torch.compile; it gives no number.
  - At 8-bit (A2) a pass is about 0.87 ms.
- Steps: 11 codebooks 36.7 ms (1.71x), 7 32.8 ms (1.86x), 3 26.3 ms (2.25x), 1 23.3 ms (2.94x).
- At 3 and 1 codebooks the talker never ends: s0 ran to 66 s, and at 1 codebook every sentence did.
- Clips: `clips/ncb11.wav`, `ncb7.wav`, `ncb3.wav` (cut at 8 s a sentence). These are a slope, not a candidate.

## C. Another engine (a read; none run)
- **vLLM-Omni.** It supports Qwen3-TTS including the Base (voice-clone) model: `vllm serve Qwen/Qwen3-TTS-12Hz-1.7B-Base --omni`, needs vLLM >= 0.20 (recipes.vllm.ai).
  - Its design note measured on an H200 at concurrency 1: RTF 0.230 -> 0.124 with talker CUDA graphs, and first packet 733 -> 64 ms with async chunking. It uses torch.compile and re-prefill on the code predictor (docs.vllm.ai, vllm-omni, qwen3_omni_tts_performance_optimization).
  - No aarch64 or GB10 claim was found.
- **SGLang-Omni.** No Qwen3-TTS support found.
- **TensorRT-Edge-LLM.** It has a "Qwen3 Omni TTS runtime" page with no model or platform detail.
- No runtime claims this model on aarch64 CUDA, so none was run. Running one would be a new install, i.e. a new engine.

## Ranked
1. **The fast mask: LANDING CANDIDATE, byte-identical.**
   - The live call's suppress mask built in two writes instead of 1,023. The four sentences are byte-identical (`M1_fastmask`).
   - Alone: first byte 460 against 468 (noise); the mask itself goes 6 -> 0.04 ms.
   - Beside Tier B: first byte 2,606 -> 931 ms (prefill) and 2,464 -> 845 ms (decode). Replay clause-0 first byte p50 2,484 -> 828 ms.
   - It does not remove dries: the bf16 voice is 0.86x beside Tier B.
   - Where: `fast_generate_streaming` is imported at call time (`model.py:928`), so `deploy/tts-qwen3-vc/run_server.py` can rebind `faster_qwen3_tts.streaming.fast_generate_streaming` to a copy with the two-line mask, as it already rebinds `_stream_chunks`. The way back is that one rebind removed. It needs one voice restart.
   - It also covers any GPU neighbour (STT, the decision engine), not only Tier B.
2. **int8 weights (A2): for his ear.**
   - Alone: 43.3 -> 25.2 ms a step, 1.43 -> 2.28x, first byte 490 -> 328.
   - With 1, beside a busy Tier B: 0 dries over 20 replies at 1.30-1.36x real time. This is the arm that would let the voice run without stopping Tier B. Tier B pays: TTFT 0.94 -> 1.75 s, decode 71 -> 32-56 tok/s.
   - Not byte-identical.
3. **Compiled bf16 GEMV (A0).** 43.3 -> 36.3 ms, but not byte-identical, so it goes to his ear like 2, for less.
4. **MPS with a share cap, or a SHORT time slice.** Both are root and Ryan's hand; untested. MPS is the only true cap.
5. **vLLM's pause-keep.** It needs dev mode on the live unit, which opens unguarded routes. It is a freeze, not a share.
