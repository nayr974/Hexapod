# 395 stage (i): Gemma 4 26B-A4B NVFP4 on stock vLLM 0.33 (run on gx10-1)

Brief `docs/tasks/395-gemma4-nvfp4a16-as-the-live-model.md`, decisions 152 and 153, stage (i) only.
Worktree `wt-395b` on origin/main be6fb17a. Raw data in `bench/395/` (gx10-1 run: `bench/395/gx10-1/`).
Times are UTC, read from each box's clock, 2026-11-07/08.
Serves `docs/architecture/personality.md` section 3.7. **No audit row changed**: nothing was swapped,
and the live engine, its argv and the model of record are unchanged.

## Verdict: PASSES on every stage (i) invariant it can measure; stage (ii) may proceed

`nvidia/Gemma-4-26B-A4B-NVFP4` loads and serves on the publisher's stock `vllm/vllm-openai:v0.33.0`
with **no patch**. Against the robot's real 21,062-token prompt and 20 of Ryan's past turns:

| figure | Gemma, no drafter | Gemma + DFlash 5 | live Qwen3.8 (recorded, not re-measured) |
|---|---|---|---|
| TTFT on a cache hit p50 / p90 / max | **134 / 152 / 170 ms** (uncached p50 5) | 152 / 179 / 244 ms | healthy warm minimum 179.9-230.1 ms at uncached 17 (inv. 3) |
| TTFT cold (21.1k uncached) p50 / p90 | **3,722 / 4,078 ms** | 4,094 / 4,149 ms | model: 237.9 + 0.4715 x 21,105 = 10,189 ms |
| decode tok/s on prose p50 / min | 27.5 / 24.2 | **45.6 / 31.3** | 25.5 (baseline 2026-09-23) |
| requests, errors | 356, 0 | 451, 0 | |
| tool call through `ModelGateway.stream_turn` | `roon_now_playing {"zone":"Office"}`, 1 ToolCallDelta | same | |
| load (container start to startup complete) | 212 s | 241 s | 588 s (11-05), 566 s (this restore) |

So the cold prefill is about 2.7x faster than the live model's. The cache hit is faster than the
live healthy minimum, and decode without the drafter matches the live rate. With DFlash, decode is
1.8x the live rate, but TTFT on a hit is 18 ms worse. Rikkarth's reference (decode p50 66 tok/s,
TTFT 107 ms) was on the AEON-7 image and was not reached here.

**Recommendation: PASS for stage (ii)**, with the DFlash drafter optional, for two reasons:
- Its 28.7 % acceptance gives +66 % decode, but costs a hit-TTFT regression. It also needs 0.94 GiB more weights.
- Its own log: `Draft model DFlashQwen3ForCausalLM does not support external multimodal embeddings`, so drafts on camera turns are text-only.

The open risk is invariant 3 (tools render after the system text, below). Planning should price it
before the swap.

## Versions

| item | value |
|---|---|
| image | `vllm/vllm-openai:v0.33.0`, gx10-2 id `sha256:d825baf9ce4b…`; moved to gx10-1 by `docker save`/`load` (tar sha256 ee093bf2… both ends; RootFS layer list identical; gx10-1 id a0dfdeea under overlay2) |
| in image | vLLM 0.33.0, torch 2.14.0+cu130, transformers 5.20.2, flashinfer 0.7.2.post1 (`image-v0.33.0-versions.txt`) |
| checkpoint | `nvidia/Gemma-4-26B-A4B-NVFP4` @ `a19cfe00be84568a6867111c9a68c9c44fdcffe6`, 18,825,679,760 B, 2 shards (`nvfp4/checkpoint-hashes.txt`); every file sha256-matched on gx10-1 |
| drafter | `z-lab/gemma-4-26B-A4B-it-DFlash` @ `77d42027…`, 0.86 GB; loaded as `DFlashQwen3ForCausalLM` |
| live engine (gx10-1) | `qwen38-flash`, `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @ `7c4f1bc1`, image d464f3b466fa, RestartCount 0, `unless-stopped` |

## Checklist items 1, 2 and 10 (static, before any boot)

- **Layout (item 1).** ModelOpt 0.43 `quant_algo NVFP4`, group 16, **W4A4** (11,520 `input_scale`),
  experts only. Attention, dense MLP, routers, vision tower and `lm_head` (tied) are bf16. Experts are
  unfused as `layers.N.experts.M.{gate,up,down}_proj.*`, the native name, so the A16's `layers.0.moe`
  refusal does not apply. No PLE table.
- **Loader (item 10).** I read the stock `gemma4.py` (e3922b93), `routed_experts.py` and `modelopt.py`
  out of the image with `docker create`/`cp`/`rm`; every suffix maps (`nvfp4/loader-static-check.txt`).
  The boot confirmed it: `quantization=modelopt_fp4`, the `FLASHINFER_CUTLASS` NvFp4 MoE backend,
  TRITON_ATTN, "Loading weights took 110.49 seconds", 18.13 GiB.
- **Hashes (item 2).** `tokenizer.json` cc8d3a0c… is identical to Google's. `tokenizer_config.json` is
  90c3a3ba…. The checkpoint's own **`chat_template.jinja` is 94899c0f…**, which is neither the
  canonical ae53464b… nor the A16's 2dfbfc7d…; the diff is `nvfp4/chat-template-diff-nvidia-vs-canonical.txt`.
  The canonical template is the one served (`--chat-template`). Every hash differs from the live engine's.
- **KV at 262,144 tokens, fp8:** about **2.6 GiB per sequence**. That is the 5 full layers x 2 KV heads x
  512 x K and V, plus the 25 sliding layers' 1,024-window. This is arithmetic, and the engine agrees: 15.62 GiB
  holds 1,326,577 tokens, 5.06x concurrency at 262,144.

## Why gx10-1, and the window

gx10-2 could not hold it. The static load estimate was about 24.6 GiB before KV, against the 22 GiB
cap and (MemFree after a drop minus tier-b's 16 GiB floor). Planning moved stage (i) to gx10-1 in an
outage window:
- Tier A was stopped and started with `docker stop -t 30` / `docker start`, never recreated or removed.
- The restore guard was armed before the stop. It was drive-tested as a no-op at 00:34:56Z.

`gx10-1/window.log.txt` (gx10-1 clock):

| UTC | milestone |
|---|---|
| 00:35:10.775 | T0: guard `hexapod-tier-a-restore-395` armed, 90 min (fires 02:05:10) |
| 00:35:27.532 | **STOP_TS**, `hexapod-memwatch-qwen38-flash` stopped first |
| 00:46:00.475 | copy done: checkpoint + drafter over 1 GbE by `ssh … 'cat >'` in 178 s; image tar in 100 s, then `docker load` |
| 00:49:53 / 01:00:27 | Gemma up (no drafter) / arm A done |
| 01:04:45 / 01:15:18 | Gemma up (DFlash 5) / arm B done |
| 01:15:20.006 | `bench395-gemma4` stopped and removed; the restore service started by hand |
| 01:24:46.200 | **QWEN_200**, 566 s after `docker start` (`gx10-1/restore.log`); a real completion: `finish_reason stop`, 'ready' |
| 01:24:48.249 | memwatch relaunched in boot_actor's exact form (`qwen38-flash 6 5`, 2/10/30), **active**; guard timer then disarmed unfired |
| 01:27:04 | first warm at the seal (below) |

**Tier A was down 00:35:27.532Z to 01:24:46.200Z, 49 min 18.7 s.** The quiet gate was OPEN (exit 0)
at 00:33Z and again just before the arm (`gx10-1/quiet-gate-pre.txt`). His last turn before the
window was at 16:25Z.

**The window's cost:**
- **Two of Ryan's voice turns fell inside it**, at 00:59:56Z and 01:00:03Z. Both ended `ERROR
  TierUnavailable` and got no answer, as did two other runs (00:55:45Z, 01:10:30Z).
- His next turns, at 01:26:40-43Z, were answered (priority-0 row at 01:26:44Z, cached 20,800).

**Warm after the restore.**
- Before the window, from 00:22Z: prompt 20,817, cached 20,800, uncached 17, TTFT 239-259 ms.
- After: the first warm at 01:25:02Z was cold (20,952 uncached, 14.3 s). The seal was cached again
  by 01:27:04Z.
- From then on: **cached 20,800** (the same seal, 13 x 1,600), prompt 21,064, **uncached 264**,
  steady over five warms. TTFT 337-353 ms from 01:31Z.
- The +247 tail tokens arrived with the turns since the window. That reading is an inference, not
  proven: the warm is at the seal floor, but its uncached figure is not yet back to 17, and the
  next reseal should be watched.

## Memory (gx10-1, 1 s, `gx10-1/memwatch.tsv`, kill floor 20 GiB MemAvailable on `bench395-gemma4` only)

- Before the Gemma start, MemAvailable was 116.12 GiB with Tier A stopped.
- **Minimum MemAvailable: 72.98 GiB** (arm A, 00:49:29Z) and **72.63 GiB** (arm B, 01:04:25Z).
  Minimum MemFree was 5.78 GiB. There were 0 kills.
- Footprint, by the same minus-minimum measure as before: about 43.1-43.5 GiB under gmu 0.30.
- The engine's own account (`gx10-1/a1-none.engine.log`): weights plus non-torch 20.03 GiB, peak
  activation 0.83 GiB, CUDA graphs 0.07 GiB, KV 15.62 GiB. With DFlash: 20.93, 1.69, 0.10 and 13.87 GiB.
- The engine also says `--kv-cache-memory` of 15.41 GiB fits the request; gmu 0.30 is the reservation, not the need.
- gx10-1's own memwatch was off while its container was down, and was relaunched after.

## Argv against the live engine (invariant 5; `gx10-1/a1-none.start.txt`)

- **Kept:** `--enable-prompt-tokens-details`, `--max-num-seqs 4`, `--kv-cache-dtype fp8`, `--max-model-len 262144`,
  `--enable-chunked-prefill`, `--scheduling-policy priority`, `--mm-processor-cache-gb 0`,
  `--load-format safetensors --safetensors-load-strategy lazy`, `--distributed-executor-backend mp`,
  `--tensor-parallel-size 1`, `--enable-auto-tool-choice`, `--host 127.0.0.1`.
- **Changed:**
  - `--reasoning-parser qwen3` -> `gemma4`; `--tool-call-parser qwen3_coder` -> `gemma4`.
  - `--max-num-batched-tokens 2048` -> `2560` (the image item is 2,496 tokens).
  - `--gpu-memory-utilization 0.700` -> `0.30` (bench).
  - `--port 18300` -> `18395` (bench, so the brain never reached it).
  - `--served-model-name qwen3.8-flash-next` -> `gemma-4-26b-a4b-nvfp4`.
- **Dropped:**
  - `--mamba-ssm-cache-dtype bfloat16` (no mamba).
  - `--compilation-config` (Qwen's mode 0, FULL_DECODE_ONLY 1-4; Gemma ran vLLM's default compile with PIECEWISE plus FULL graphs).
  - `--enable-log-requests`.
  - the six `qwen38-mia-runtime` bind-mount patches and the `VLLM_PLE_*` / `VLLM_MTP_*` / `VLLM_USE_V2_MODEL_RUNNER` env.
- **Added:** `--quantization modelopt_fp4`, `--revision`, `--enable-prefix-caching`, `--async-scheduling`,
  `--chat-template` (canonical); in arm B, `--speculative-config` DFlash 5. Docker `--memory 48g`.
- **Loopback:** `VLLM_HOST_IP=127.0.0.1` and `GLOO_SOCKET_IFNAME=lo` were set. `ss -ltnup` found no Gemma listener off loopback.

## Per invariant

| # | verdict | reading |
|---|---|---|
| 1 block pin | **passes**, re-pin needed | KV groups 16 and 32, "kv lcm block sizes 32"; every hit's `cached_tokens` is 21,024 / 21,056 / 21,088, GCD 32. `BRAIN_PREFIX_BLOCK` becomes **32** (live 1,600) |
| 2 withheld block under spec | **passes** | arm B's hit `cached_tokens` set is identical to arm A's (21,024 / 21,056 / 21,088; uncached p50 5 both), so no block is withheld under DFlash |
| 3 seal on boundary | passes as measured; **risk named** | the hit path re-uses 21,024+ of 21,062. But Gemma renders the 23 tools AFTER the system text (system-only 16,296 tokens without tools, 20,512 with), so every history reseal re-prefills about 4,216 tool tokens. `align.py`/`assembly.py` count tools at the head and must be re-derived |
| 4 mamba align | n/a | no mamba; one-pass seal |
| 5 argv diff | done | above |
| 6 mm cache | carried | `--mm-processor-cache-gb 0` |
| 7 thinking-budget field | passes | `enable_thinking: false` through `_body`; 807 of 807 replies `finish stop`, every head an `[EMOTION:…]` tag, no thought prefix in content |
| 8 clause refit | stage (ii) | |
| 14 align head | stage (ii) | the tokenizer glob gains the Gemma case |
| 15 no-words turn | **passes** | 0 replies with empty content of 809 (minimum 8 chars) |
| 9-13, 16-22 | n/a to stage (i) | |

Streaming: the brain's own `ModelGateway.stream_turn` produced 21 text deltas, 1 `ToolCallDelta` and
1 `UsageDelta` on the tool probe, and 40 text deltas plus usage on the prose probe. That is the shape
the gateway expects. `reasoning_or_tool_leaks_in_prose` was 0 in both arms.

## What stage (ii) inherits

- Re-pins from the new serve line: `BRAIN_PREFIX_BLOCK` 32; `BRAIN_HISTORY_MAX_BLOCKS` at the same
  token span; the model lock to `nvidia/Gemma-4-26B-A4B-NVFP4@a19cfe00`.
- gx10-1 now holds the checkpoint and drafter under `~/bench-archive/395/hf/` (19.7 GB) and the image
  `vllm/vllm-openai:v0.33.0`. Its NVMe has 182 GB free.
- Sizing: at gmu 0.30 the 15.6 GiB KV is 5x the live context. Stage (ii) can size gmu from the
  engine's own line, not the bench's 0.30.

## Earlier attempt (a9f10fab), kept short

`bg-digitalservices/Gemma-4-26B-A4B-it-NVFP4A16` @ 92b6b7a3 was refused by stock 0.33 (`no module or parameter named 'layers.0.moe'`; its card's patch fails `ImportError: FusedMoE`), and broke gx10-2's 22 GiB cap at load. Logs: `bench/395/attempts/`; the 21:20Z balloon is in incidents.md.

## Clean-up

- gx10-1:
  - Removed: `bench395-gemma4` (0 left), `bench395-memwatch` (inactive), the restore timer (0 listed).
  - `qwen38-flash` is running and `unless-stopped`, StartedAt 01:15:20Z.
  - memwatch is active.
  - Kept: `~/bench-archive/395/` (weights, scripts, logs) and the v0.33.0 image. Nothing entered `/home/ryan/Repos/Hexapod`.
- gx10-2: tier-b, its watchdog, TTS, both STT units and decision-d3 are active. The A16 weights and the
  image tar `~/build/395-xfer/` stay. No hexapod.db on gx10-2.

## Stage (ii): the swap on gx10-1, 2026-11-08 (code c64397ac; raw `bench/395/gx10-1/stage2/`)

Route: `live_plan.py capture-successor --spec gemma4` / `create-stopped` / `check-stopped` with Qwen up (real Docker round trip passed: candidate `gemma4-a4b` 4bacf1e8, stopped, restart `no`), then `boot_actor.py --successor`. Quiet gate OPEN (exit 0, 03:02:06.962Z, his last turn 02:54:27Z).

| UTC (gx10-1 clock, `window-stage2.log`) | milestone |
|---|---|
| 03:02:15.557 | T0: guard `hexapod-tier-a-restore-395b` armed (40 min, `restore-stage2.sh`) |
| 03:02:29.540 | **STOP_TS** (`docker stop -t 30 qwen38-flash`; its memwatch stopped first) |
| 03:06:50.370 | **gemma 200** (start 03:02:29.653, weights 123.38 s + drafter 5.60 s, startup complete 03:06:47.152) |
| 03:07:43.942 | six pins moved by `brain_env_set.py`; 03:07:53 brain restarted once (`restart_ordered.py` rc 0, socket 1.334 s) |
| 03:10:04.843 | **settled warm: prompt 19,404, cached 19,392 (the seal), uncached 12, 280 ms** (boot passes before it: cold 0/19,417 under a 14 -> 22 tool realign, then 12,640/19,404) |
| 03:11:24.985 | guard disarmed unfired; `hexapod-memwatch-gemma4-a4b` active (`gemma4-a4b 6 5`, 2/10/30) |

- **Outage:** Tier A down **4 min 20.8 s** (STOP_TS to 200); the old brain then asked for `qwen3.8-flash-next` (two 404s) until its restart, so the turn path was out **5 min 25 s** (to 03:07:54.5). His turns in it: 0 (`turns`, `role='user' AND source IN ('voice','web')`, 03:02:29.540Z..03:10:30Z); ERROR runs 0.
- **Start lines:** `kv lcm block sizes 32`; KV 17.4 GiB, **1,252,538 tokens, 4.78x at 262,144** (gmu 0.33 predicted 1.25M / 4.78x); 0 engine-side ERROR; the 10 WARNINGs are stage (i)'s (fp8 scales, w1/w3 scale, DFlash text-only); `:18300` on 127.0.0.1 only; `unless-stopped` read back by the actor.
- **Argv diff from the live 41 tokens:** kept the 14 listed above; changed model, `--served-model-name gemma-4-26b-a4b-nvfp4`, gmu 0.700 -> 0.33, batched 2048 -> 2560, both parsers -> `gemma4`; **dropped `--mamba-ssm-cache-dtype`, `--compilation-config`, `--enable-log-requests`**; added `--revision a19cfe00`, `--quantization modelopt_fp4`, `--enable-prefix-caching`, `--async-scheduling`, the canonical `--chat-template` (ae53464b), DFlash 5 @ 77d42027. Image d464f3b4 -> a0dfdeea; mounts 12 -> 2; `--memory` 96g -> 48g. MTP off.
- **Pins:** `BRAIN_PREFIX_BLOCK` 1600 -> 32, `BRAIN_HISTORY_MAX_BLOCKS` 8 -> 400, `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS` (unset, 4) -> 200, `BRAIN_TIER_A_MODEL` -> `gemma-4-26b-a4b-nvfp4`, `BRAIN_ENGINE_CONTAINER` -> `gemma4-a4b`, `BRAIN_TIER_A_LOCK_LABEL` -> `tier-a-gemma4`. Thinking stays off; `thinking_token_budget` under gemma4 is **unverified and unused**.
- **After:** `/health.prefix_block` 32 (env); `engine_verification` verified, block 32, `block_agrees` and `lock_agrees` true, no warnings; `prefix_tools_differ` false (22/22). MemAvailable 71.1 GiB (27.4 under Qwen); container cgroup 10.7 GiB, driver 42.3 GiB. `qwen38-flash` exited, its behaviour digest equal to the capture's; the three other `qwen38-flash*` exited, same Ids.
- **First-minute boot count:** 3 ERROR at 03:07:53.045 (`views: RITUALS/STORY/INTENTIONS.md could not be rendered`, `Cannot operate on a closed database`) are the OLD brain's shutdown render on its closed store (inferred from the exception; first seen this restart); 1 WARNING, the start row: `/v1/models` names the HF id with no snapshot path, so that check reads `agrees=None` (the boot-log check agrees). Alignment lines are INFO `structural` (header 33 >= block 32 - 1), as built.
- **SSE capture** (bench system prompt, priority 1, not the robot's session): through `ModelGateway`'s parser the tool stream assembles `roon_now_playing {"zone": "Office"}` and the prose stream reads clean, agreeing with the rebuilt fixture on every field the gateway reads; the real stream splits the arguments over 2 fragments, puts `finish_reason` on the last fragment's chunk, and adds `created_cache_tokens` / `kv_transfer_params`.
- **After a reboot** docker restarts `gemma4-a4b` and not `qwen38-flash` (stopped by hand); no memwatch returns (transient, as before). **No FULL receipt on gx10-1 until brief 399.** **Way back:** `REC=/home/ryan/bench-archive/model-performance-d9d10/395b-20261108T030146Z; touch $REC/.pins-moved $REC/.brain-restarted; RESTORE_REC=$REC bash /home/ryan/Repos/Hexapod/bench/395/scripts/restore-stage2.sh`
