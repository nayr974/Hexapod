# Our serving stack against tpurtell/sm12x-exl3-qwen3.8-flash-next

Read 2026-09-20 on gx10-1, read-only: no container touched, no request to the
engine, no network fetch. Everything about **their** repo is RELAY — forwarded
by the planning session — and is marked as such. Everything about **ours**
carries a file:line from this box.

## 1. The base image digest matches, and it is verified here

`~/Repos/qwen3.8-Flash-DGX/Dockerfile:22` pins
`vllm/vllm-openai:qwen38-flash-next@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`,
"Pinned by digest for reproducibility". That digest is present on this box as
image `sha256:d464f3b466fa…`, 20.6 GB (`docker images --no-trunc --digests -a`),
pulled for task 28 (`bench/28/gx10-1/B1-build.log:7,18`) with the registry
cross-check recorded at the time (`bench/28/gx10-1/B1-image.txt:12-17,58`).
It is the digest reported as their `VLLM_BASE_IMAGE`.

**This is the one fact in the comparison that is a digest rather than a
resemblance.** The env-name overlap (`HF_CACHE` is the only exact match; ours
are `CTX`, `GPU_MEM`, `MTP`, `MODE`, `scripts/serve.sh:45-65`) is not evidence
either way once the base is shared.

## 2. Nothing else connects the trees

A recursive grep of the whole clone, `.git` included, for `tpurtell`,
`sparkinfer`, `glmrt`, `54129`, `c6e19b3`, `50a061f7`, `wrldsuksgo2mars`:
**zero matches.** Remote is `blazux/qwen3.8-Flash-DGX`; the log credits eight
contributors and "MiaAI-Lab's recipe (independent reimplementation)".
PRs we DO cite: `vllm#55122`, `#51782`, `#50729`, `#52775`, `#54426`, `fla#953`,
`#53896`. **`vLLM PR #54129` appears nowhere in our tree.**

## 3. The 26 layers, and what of their reported four we lack

26 layers = build steps 2-27 (`bench/28/gx10-1/B1-build.log:18`), implementing
the ten patches at `Dockerfile:7-16`.

| their reported patch | ours |
|---|---|
| PLE mmap | we have one (`Dockerfile:29-33`, `src/vllm_ple_mmap.py`) but it **cites no vLLM PR**; motivation is "exactly what llama.cpp does with its GGUF mmap", contributor `@Saren-Arterius`. On our evidence an **independent implementation, not a backport of #54129**. |
| MTP mapping | **no counterpart.** Ours is a draft *vocabulary reduction* (`Dockerfile:137-149`); the MTP wiring is stock (`scripts/serve.sh:116-123`). |
| FP8 PLE storage | **no counterpart** — see §4. |
| structured output | **no counterpart, measured**: the engine's own banner carries the stock `structured_outputs_config=StructuredOutputsConfig(backend='auto', …)` (`bench/49/gx10-1/reads/engine-start-log-head.txt:48`). |

Our other nine patches (FLA shmem/warps, mamba race, prefix-cache block size,
exact QSA top-k, fp8 KV on QSA, deterministic top-k kernel, M%4 GEMM padding,
fp8 hybrid, draft vocab) have no reported counterpart. Six of them patch a base
defect and carry upstream PR numbers (`Dockerfile:39,49,68,99-103,125`).

**B12x: we have no counterpart, and it is measured rather than assumed.** This
base image has the kernel slot and it is NOT installed —
`docs/results/41-qad-checkpoint.md:135` reads
`B12xMxfp8LinearKernel is_supported=False  Install the B12X backend with
'pip install vllm[b12x]'`, and `:177` reads `| b12x | not installed |`. The
selected kernel here is `FlashInferCutlassMxfp8LinearKernel` (`41:137`).

## 4. `-fp8hybrid` is NOT their "PLE FP8"

The `-fp8hybrid` snapshot's `config.json` and `hf_quant_config.json` are
**byte-identical** to the base snapshot's, so the conversion is not declared in
metadata at all. `quant_algo NVFP4`, `group_size 16`, `quant_method modelopt`,
producer modelopt 0.46.0; `exclude_modules` includes `*.ple.*` and
**`model.visual.*`** — the vision tower is not 4-bit quantised.

`tools/fp8_convert.py:24-30`'s regex matches only dense side layers
(`linear_attn.{in_proj_qkv,in_proj_z,out_proj}`, `self_attn.{q,k,v,o}_proj`,
`mlp.shared_expert.{gate,up,down}_proj`), blockwise FP8-e4m3 128x128
(`:21-22,33-47`). **It matches no PLE, expert or vision tensor.**
`fp8_convert.log`: 300 tensors across 4 shards, worst per-tensor max rel err
0.0354.

**Our PLE is already FP8 in the checkpoint**: ten `model-plefp8-*.safetensors`
shards, **51,200,267,901 B = 47.68 GiB**, matching `docs/HOW-IT-WORKS.md:13` and
`src/vllm_ple_mmap.py:3`. Their reported "~48 GiB PLE FP8" most likely describes
that checkpoint property, not a conversion like ours.

Different repo and different org is already a difference: `RadixArk/…@7b71922`
against the reported `nvidia/…@2061e0b0`.

## 5. The argv, and the MTP history that belongs beside task 55

Live argv (`docker inspect qwen38-flash`), image `video-embeds-2`
`sha256:064c6c1eab08…`:

| item | theirs (relay) | ours |
|---|---|---|
| MTP | `MTP_TOKENS=2`, acceptance 52-64 % | **absent** — no `--speculative-config`; `speculative_config=None` in the banner (`bench/49/.../engine-start-log-head.txt:48`) |
| `--max-model-len` | 262144 | **131072** (`deploy/qwen38-flash-recreate.sh:45`) |
| `--max-num-seqs` | 16 | **8** — and `serve.sh:60` also defaults to 8, so **the reported Spark 16 is the outlier, not our 8** |
| GPU util | 0.7 | 0.70 (our deviation from `serve.sh:61`'s 0.80) |
| `PLE_MMAP` | 1 | 1, plus `MADVISE=random`, `WORKERS=32`, **`PREWARM=0`** |
| B12x | `B12X_VOCAB=1` | none — see §3 |

**MTP is off here for a measured reason, not a default.** Our own MTP=2 arm
**did not boot** at these settings: 4.05 GiB of KV needed and unavailable with
the drafter resident, then a silent twelve-minute restart loop under
`--restart unless-stopped` (`docs/results/28-qwen-single-box.md:1919-1930`).
**Task 55 plans "MTP 2 as shipped"; this history belongs in that plan.**

## 6. The numbers are not the same quantities

| theirs (relay) | ours | what ours measured |
|---|---|---|
| C1 decode 27.13 tok/s | 24.94/24.88/24.66 (`28:1971`) **then 21.16/21.24/21.30 a week later, same script, same prompts** (`41:920,870-872`) | results 41's verdict: *"results 28's 24.9 tok/s does not reproduce … 15 % lower"*; the **baseline of record is 21.2** (`41:996-997`) |
| C16 101 tok/s | **none** | we never ran 16 concurrency; our slots are 8 |
| prefill 1,719 tok/s @2,048 | `TTFT_ms = 220 + 0.586 x uncached`, r=0.957, n=35 (`46:514`) | a **slope with an intercept excluded**, 65-1,200 uncached. Its reciprocal ~1,706 tok/s lands within 1 % of theirs — **noted, and explicitly not claimed as agreement** |
| TTFT 1.191 s | 0.441 s engine-side (`41:1025`) / **1.463 s live through the gateway** (`46:268,309`) | different instruments at different points; results 46 says ~1.0 s of the live figure is not the engine's floor (`46:323`) |
| acceptance 52-64 % | **none from this box for this model** | the arm did not boot; `Dockerfile:142-143`'s 75→68 % is the recipe author's figure on his hardware |

`28:2224-2231` already warns: *"They are not a 2.2x speedup and must not be
quoted as one."*

## What rests on relay, and what could not be established

Relay: their three profiles and revisions, their Spark defaults, their env
names, their PROVENANCE citations, their `patches/` names, and every number in
the "theirs" column. **Not relay:** the base digest match, and every "ours".

Could not establish: whether our PLE mmap and theirs share code (ours cites no
PR; both "same backport" and "same idea, reimplemented" remain live); their
`quantization_config` and vision exclusion; whether their "PLE FP8" is a
checkpoint property or a step; any C16 or 2,048-token prefill from our side;
any MTP acceptance from this box; what their "MTP mapping" and "structured
output" contain; and which of our 26 layers the shared base forced on both.

**No recommendation. The reading is Ryan's.**
