# 395 stage (i): Gemma 4 26B-A4B NVFP4A16 on stock vLLM, gx10-2

Brief `docs/tasks/395-gemma4-nvfp4a16-as-the-live-model.md`, decision 152, stage (i) only.
Box gx10-2, worktree `wt-395` on origin/main 790b7f02. Raw data is under `bench/395/`.
Times are from gx10-2's clock, 2026-11-07.
Serves `docs/architecture/personality.md` section 3.7; **no audit row changed**: nothing was swapped, so
the live engine and the model of record are unchanged.

## Verdict: BLOCKED, so stage (ii) is not recommended as briefed

1. **Stock vLLM 0.33.0 refuses the checkpoint.** The error is
   `ValueError: There is no module or parameter named 'layers.0.moe' in Gemma4Model`
   (`attempts/a4-modelopt-textonly.log:113`). The checkpoint stores the experts
   unfused, as `moe.experts.N.{gate,up,down}_proj`. The gemma4 loaders in the v0.33.0 image,
   the v0.33.0 tag and upstream `main` (2026-11-07) have no mapping for those keys
   (`attempts/a6-upstream-loader-check.txt`: 0 hits for `moe.experts` in each). So a
   nightly is expected to refuse it too. That is a static reading; no nightly was launched.
2. **The card's `gemma4_patched.py` does not import on 0.33.**
   It fails with `ImportError: cannot import name 'FusedMoE' from 'vllm.model_executor.layers.fused_moe'`
   (`attempts/a5-patch-import-check.txt`). It was written against an April vLLM.
   Planning allowed the patch, but it would first have to be ported to 0.33, which is PR 157's
   `fix-gemma4-nvfp4-moe` territory. Whether a patched image may go under the live robot
   is Ryan's call.
3. **The 22 GiB cap is broken before the KV cache exists.** Footprint (pre-start
   MemAvailable minus the load's minimum) was **23.66 GiB** with multimodal on (my watch
   killed it at 22:46:34Z) and **22.45 GiB** text-only, at the refusal, with no KV cache,
   CUDA graphs or drafter yet. No `--max-model-len`/`--max-num-seqs` fits it in 22 GiB.

With no load completed, there are no TTFT, decode, tool-call, streaming or drafter numbers.
Every latency invariant is **blocked**; the table is at the end.

## Versions

| item | value |
|---|---|
| image | `vllm/vllm-openai:v0.33.0`, id/digest `sha256:d825baf9ce4b…`, arm64, pulled 21:06–21:14Z (`pull-v0.33.0.log`) |
| in image | vLLM 0.33.0, torch 2.14.0+cu130, transformers 5.20.2, flashinfer 0.7.2.post1, cubin and jit-cache present (`image-v0.33.0-versions.txt`) |
| checkpoint | `bg-digitalservices/Gemma-4-26B-A4B-it-NVFP4A16` @ `92b6b7a332bd27e2356321b13473daaa494c5c26`, 16.42 GB in 3 shards (`gemma-checkpoint-hashes.txt`) |
| drafter | `z-lab/gemma-4-26B-A4B-it-DFlash` @ `77d4202772dfe50b2396ec7bac9cfffc7b9e7057`, 0.86 GB; architecture `DFlashDraftModel`, model_type qwen3 |
| live engine (read on gx10-1) | container `qwen38-flash`, `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @ `7c4f1bc1`, `--max-model-len 262144` |

## Checklist item 10: the runtime's provenance

The runtime is the publisher's stock image, with no mods and no patches. The image contains
`gemma4.py` (sha e3922b93, identical to the v0.33.0 tag), the `gemma4` tool parser and
reasoning parser, and `v1/spec_decode/dflash.py`. So on paper DFlash is in the runtime.
The drafter card nevertheless names vLLM PR #41703 for Gemma4 DFlash, and the drafter was
never loaded. **Whether the drafter works is unknown.**

## Checklist item 1: the checkpoint's layout

Source: `config.json`, `hf_quant_config.json` and `model.safetensors.index.json`, read in
`/home/ryan/build/dl-395-meta/`.

- **Quantization.** `quant_method: modelopt`, NVFP4, group 16, weight-only (11,725
  `weight_scale` and `weight_scale_2` tensors, no `input_scale`). The config's extra
  compressed-tensors-style `config_groups` block reads 4-bit activations, wrong for W4A16.
  **The brief's `--quantization compressed-tensors` does not apply**: the engine resolved
  `modelopt_fp4` (`a2`, `a4` logs), which planning ruled is the flag.
- **Not quantized:** `lm_head`, the vision tower and embedder, all 30 routers.
- **Layout.** 35,923 tensors; 128 experts, 8 active, stored **unfused** per expert. **No
  PLE table** (`hidden_size_per_layer_input 0`), so the PLE hazard of results 58/194 is absent.
- **Attention.** 25 sliding layers (window 1024, 8 KV heads, dim 256) and 5 full layers (2 KV
  heads, dim 512, `attention_k_eq_v`); the engine forces TRITON_ATTN for the mixed dims
  (`a4` line 18). Softcap 30, context 262,144. At load (`a4`): FlashInferCutlassNvFp4Linear
  and the `FLASHINFER_CUTLASS` MoE backend; the card's `--moe-backend marlin` was not reached.

## Checklist item 2: the tokenizer and chat template, by sha256

| file | live Qwen3.8 (gx10-1) | Gemma checkpoint | Google `gemma-4-26B-A4B-it` main @ 4d7ae498 |
|---|---|---|---|
| tokenizer.json | 0997f410… | **cc8d3a0c…** | **cc8d3a0c…** (identical) |
| tokenizer_config.json | b11349aa… | 820ad481… | 9f4fec4b… |
| chat_template.jinja | c3cf9e34… | 2dfbfc7d… (April) | **ae53464b…** ("Canonical", published 2026-07-09) |

Sources: `live-tokenizer-hashes-gx10-1.txt`, `gemma-checkpoint-hashes.txt` and
`google-upstream-tokenizer-hashes.txt`. The diff between the two Gemma templates is
`chat-template-diff-vs-google-main.txt` (317 lines). The canonical template is
`templates/gemma4-google-canonical-2026-07-09.jinja`, as ruled, passed via `--chat-template`.

Findings:

- **Every hash differs from the live engine's.** As item 2 warns, the seal, every count,
  `BRAIN_PREFIX_BLOCK` and `BRAIN_HISTORY_MAX_BLOCKS` all re-derive at a swap.
- **Gemma's template renders the tool definitions after the system text**, at the end of the
  system turn: `messages[0].content`, then one `<|tool>…<tool|>` per tool, then `<turn|>`.
  Qwen renders them at the head. The brain's prompt carries the sealed history inside the
  system message (the ring's `session history` block). So under Gemma every history reseal
  also recomputes all 23 tool definitions after it. This is a cost per reseal, and a new
  shape for invariant 3's arithmetic, which counts tools at the head (`align.py`,
  `assembly.py`).
- **Thinking off still emits a token prefix.** With `enable_thinking` false, the template
  appends `<|channel>thought\n<channel|>` after `<|turn>model\n`.

## The inputs that are ready (not run)

- **`live-prompt-gx10-1.json`**: the robot's real assembled context, read-only at 21:09:15Z
  from gx10-1's prompt ring (`/api/prompt`, session reachy) by `scripts/fetch_prompt_gx10-1.py`
  piped as `ssh ryan@192.168.88.1 'python3 -'`, token parsed and never printed. System 63,472
  chars (sealed 20,800 Qwen tokens, block 1,600), tail 1,737 chars (452 tokens), 23 tools,
  plus his last 20 turns (`session_id='reachy'`, `source IN ('voice','web')`, query in file).
- **`tool-specs.json`**: the 23 live specs rebuilt from the worktree by
  `scripts/build_tool_specs.py` ("built 23 of 23, missing []"); the ring captures names only.
- **`scripts/bench395.py`**: the ten-minute arm (TTFT cold via a nonce-first system and on a
  hit via his turns in the `user` block, decode tok/s, `/tokenize` spans, a tool call and a
  prose stream through the brain's own `ModelGateway.stream_turn`; bodies by
  `brain.gateway.gateway._body`, sampler 0.2/0.95/20 from gx10-1's request log).
- **`scripts/serve.sh`**: the launcher, 127.0.0.1:18395, `VLLM_HOST_IP`/`GLOO_SOCKET_IFNAME` loopback.

## Attempts, in order (logs in `attempts/`)

| # | UTC | config (beyond `serve.sh`) | outcome |
|---|---|---|---|
| a1 | 21:15 | brief's flags, `compressed-tensors`, mnbt 2048, gmu 0.20 | refused in API startup: `max_tokens_per_mm_item (2496) is larger than max_num_batched_tokens (2048)` |
| a2 | 21:16 | mnbt 2560 | resolved `modelopt_fp4`; `CUDA error: out of memory` at `gpu_worker.py:526` device init, with MemFree 1.1–1.3 GiB and MemAvailable 33 GB |
| — | 21:19–21:20 | **INCIDENT**, not an engine attempt | an anonymous-memory balloon, to reclaim cache for CUDA (`balloon.log`), took MemAvailable to 14.35 GiB. tier-b's watchdog (floor 16 GiB) docker-killed tier-b at 21:20:22Z, and TTS stopped with it. Recorded in incidents.md (b910afd4); the services were restored by others; the balloon is ruled out for good |
| a3 | 22:45:52 | modelopt, gmu 0.16, `--memory 22g`, canonical template | weights allocated in 4 s at "Initializing model". **My watch killed it at 22:46:34Z**: MemAvailable 19.88 GiB < 20, footprint 23.66 GiB, still loading |
| a4 | 22:47:32 | as a3 plus `--limit-mm-per-prompt '{"image":0,"video":0,"audio":0}'` | footprint peak 22.45 GiB; **refused**: `no module or parameter named 'layers.0.moe'` at 22:48:07Z |
| a5 | 22:48 | static import of the card's `gemma4_patched.py` over the image's `gemma4.py` (no GPU) | `ImportError: FusedMoE` |
| a6 | 22:48 | the upstream loader source at v0.33.0 and at main | no `moe.experts` mapping in either |

The command for a3 and a4 is
`bench/395/scripts/serve.sh modelopt none [--limit-mm-per-prompt …]`.
`attempts/a*.start.txt` carries the full `docker run` line. The resolved engine for both was
v0.33.0 with `quantization=modelopt_fp4`, `kv_cache_dtype=fp8` and
`enable_prefix_caching=True`.

## Argv against the live engine (invariant 5)

- **Kept:** `--enable-prompt-tokens-details`, `--max-num-seqs 4`, `--kv-cache-dtype fp8`,
  `--enable-chunked-prefill`, `--scheduling-policy priority`, `--mm-processor-cache-gb 0`,
  `--load-format safetensors --safetensors-load-strategy lazy`, `--distributed-executor-backend mp`,
  `--tensor-parallel-size 1`, `--max-model-len 262144`, `--host 127.0.0.1`.
- **Changed:** reasoning parser `qwen3` -> `gemma4`; tool parser `qwen3_coder` -> `gemma4`;
  **`--max-num-batched-tokens` 2048 -> 2560** (the image item is 2,496 tokens; accepted by
  planning); `--gpu-memory-utilization` 0.700 -> 0.16 (the gx10-2 bench cap, not a stage (ii) value).
- **Dropped:** `--mamba-ssm-cache-dtype bfloat16` (no mamba), `--compilation-config` (Qwen's
  `FULL_DECODE_ONLY` 1–4; default used), `--enable-log-requests`, the six `qwen38-mia-runtime`
  bind-mount patches.
- **Added:** `--enable-prefix-caching`, `--async-scheduling`, `--enable-auto-tool-choice`,
  `--chat-template` (canonical); a4 only, `--limit-mm-per-prompt` zeros (text-only, so the
  camera tool could not use it).

## Memory (`memwatch.tsv`, 1 s, `scripts/memwatch.sh`)

- **Resumed run** (22:45–22:48Z, 174 samples, kill floor 20 GiB on MemAvailable): minimum
  **MemAvailable 19.88 GiB** at 22:46:34.145Z (the kill sample), minimum **MemFree 16.49 GiB**
  at 22:48:06.540Z. **First run** (floor 8 GiB, before the ruling): minimum MemAvailable
  14.67 GiB at 21:20:20.655Z, from the balloon, not an engine.
- The only watchdog floor running was tier-b's: `--mem-floor-gib 16`, which reads
  MemAvailable (`bench/99/gx10-2/watchdog.py:176`), re-checked with `ps -eo args` at 22:45Z.
- a3's footprint: +4.2 GiB of processes before the weights (API server, EngineCore, worker,
  CUDA context), +15.3 GiB at "Initializing model" (22:46:27–29Z), +4.2 GiB during the read;
  page cache +1.8 GiB.

**What stage (ii) on gx10-1 would need.** First a loader (a patch ported to 0.33, or a vLLM
that maps unfused modelopt experts). Then at least 22.5–23.7 GiB at load, plus KV (at 262,144
tokens and fp8 the 5 full layers are about 2.5 GiB per sequence, arithmetic from the config,
not measured), plus CUDA graphs: roughly 27–30 GiB, 0.22–0.25 of gx10-1's pool, inside the
live 0.70. Load time not measured. A full stage (i) on gx10-2 needs more than 22 GiB, so a
window in which tier-b's 16 GiB floor does not bind.

## The live engine's recorded numbers (from the invariants file, not re-measured)

| figure | value |
|---|---|
| TTFT model | 237.9 ms + 0.4715 ms per uncached token; decode 25.5 tok/s (baseline 2026-09-23) |
| healthy warm | minimum 179.9–230.1 ms at uncached 17 (invariant 3) |
| his voice turns | ttft mean 812.0 ms, max 3,817 ms, uncached 552 (invariant 17, 2026-10-14) |

The Gemma column is empty: blocked.

## Per invariant

| # | verdict | why |
|---|---|---|
| 1 block pin | blocked | no serve line printed |
| 2 withheld block under spec | blocked | drafter never loaded |
| 3 seal on boundary | blocked; risk named | tools render after the system text (above) |
| 4 mamba align | n/a | no mamba; sliding window instead |
| 5 argv diff | done | above |
| 6 mm cache | carried | `--mm-processor-cache-gb 0` |
| 7 thinking-budget field | blocked | |
| 8 clause refit | stage (ii) | |
| 14 align head | blocked | |
| 15 no-words turn | blocked | |
| 9–13, 16–22 | n/a to stage (i) | |

## Clean-up (22:48:49Z)

`bench395*` containers: 0; memwatch stopped; tier-b, its watchdog, TTS, both STT units and
decision-d3 active. Left in place: image `vllm/vllm-openai:v0.33.0` (10.9 GB),
`~/.cache/huggingface/hub/models--bg-digitalservices--Gemma-4-26B-A4B-it-NVFP4A16` (16.4 GB),
`…/models--z-lab--gemma-4-26B-A4B-it-DFlash` (0.86 GB). No hexapod.db on gx10-2.
