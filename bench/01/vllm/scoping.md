# Task 01 Part D: scoping note for Tier A serving

Written on `gx10-1` (DGX Spark, GB10, arm64), 2026-09-04, before any model or
container was downloaded. Nothing here is a measurement on this box except the
`nvidia-smi` / `nvcc` / `free` output quoted in section 5. Everything else is
Hub metadata, registry metadata and upstream source read over the network.

Deliverables alongside this file: `serve.sh` (the Part D flag ladder, both
runtimes) and `check.sh` (health wait, memory, one 8-token completion).

**Blockers as of writing:** `docker` is installed (29.2.1) but user `ryan` is not
in the `docker` group and sudo needs a password, so no container can be pulled or
run yet. `uv` is not installed. An idle power baseline was sampling, so nothing
was downloaded, built or run on the GPU.

---

## 0. Summary and recommendation

| Question | Answer |
|---|---|
| Model | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`, 23.42 GB of weights |
| Alternate, identical size/quant-config | `RedHatAI/Qwen3.8-27B-NVFP4` @ `285eba88b22cc7664d2e120eca75ddb7c7dfd6b7` |
| Fallback if MTP acceptance matters more than KV pool | `Inferact/Qwen3.8-27B-NVFP4` @ `6128240ebaf4eaa7bad2b3d1c72c37d677c5f462`, 26.38 GB |
| Fallback if NVFP4 will not load at all | `Qwen/Qwen3.8-27B-FP8` @ `017b9c7af6b5689d5dd426a76e0bc077eb5ca20a`, 30.87 GB |
| MTP `config.json` patch needed? | **No.** Every candidate already excludes the MTP head from quantization, or ships it quantized consistently. Details in section 1.4. |
| Runtime, first choice | `nvcr.io/nvidia/vllm:26.08-py3` (arm64 manifest exists, vLLM 0.27.1), once Docker is usable |
| Runtime, available today | native `uv` venv with `vllm==0.28.0` from PyPI (aarch64 wheel exists) |
| HF_TOKEN | **absent** (section 4). Not needed for any of the four checkpoints above; all are ungated. |

**Recommendation.** Do Part D on the **native** path, and treat the NGC container
as the cross-check once Ryan fixes the docker group. Reasons:

1. It is the only path that can start today, and Part D is on the critical path
   for the whole task.
2. `vllm` ships a real `cp38-abi3-manylinux_2_28_aarch64` wheel for every recent
   release, and its pinned `torch==2.13.0` also has an aarch64 wheel that is a
   CUDA 13 build. There is **no compilation** on this path (section 2.3).
3. vLLM 0.28.0 on PyPI is newer than the 0.27.1 inside the NGC container, and the
   model's own vLLM recipe was verified on a 0.26.x build, so the newer engine is
   the safer one for a brand-new architecture.
4. The container is still worth doing afterwards: it is NVIDIA's validated Spark
   build, it is what the DGX Spark playbook tells you to run, and comparing the
   two on the same flags is a cheap way to attribute any failure to the build
   rather than to the flags.

Costs, so the choice is reversible:

| Path | Download | Build time | Notes |
|---|---|---|---|
| NGC container | 11.71 GB (arm64 layer set, compressed) + 23.44 GB model | none | no NGC key needed, see 2.1 |
| Upstream container | 9.70 GB (arm64) + 23.44 GB model | none | `vllm/vllm-openai` is multi-arch now, see 2.2 |
| Native venv | ~5-7 GB of wheels + 23.44 GB model | none (wheels only) | needs `uv`, ~15 MB |

---

## 1. Model

### 1.1 What exists on the Hub

```
curl -s -G 'https://huggingface.co/api/models' --data-urlencode 'search=qwen3.8 27b' --data 'limit=50'
curl -s -G 'https://huggingface.co/api/models' --data-urlencode 'search=Qwen3.8' --data 'limit=100'
curl -s -G 'https://huggingface.co/api/models' --data 'author=RedHatAI' --data-urlencode 'search=Qwen3.8'
curl -s -G 'https://huggingface.co/api/models' --data 'author=nvidia'   --data-urlencode 'search=Qwen3.8'
```

`Qwen/Qwen3.8-27B` is real: 5.25 M downloads, 13,854 likes, last modified
2026-08-14. The Part D target is not a placeholder. Over 100 derivatives exist.
There is **no `nvidia/Qwen3.8-27B-*` checkpoint** — NVIDIA has published
`nvidia/Qwen3.8-2.4T-A95B-NVFP4` for the MoE flagship only. The NVFP4 build the
vLLM recipe calls "NVFP4 build (NVIDIA)" is `Inferact/Qwen3.8-27B-NVFP4`.

### 1.2 The architecture, from the base `config.json`

```
curl -sL https://huggingface.co/Qwen/Qwen3.8-27B/resolve/main/config.json
```

```
architectures        : ["Qwen3_5ForConditionalGeneration"]     # multimodal
model_type           : qwen3_5   /  text_config.model_type: qwen3_5_text
num_hidden_layers    : 64        full_attention_interval: 4   (48 linear + 16 full)
hidden_size          : 5120      intermediate_size: 17408
head_dim             : 256       num_attention_heads: 24, num_key_value_heads: 4
max_position_embeddings : 262144
mtp_num_hidden_layers   : 1      <-- native MTP draft head, one layer
vision_config        : present (depth 27, out_hidden_size 5120)
transformers_version : 5.8.0.dev0
```

Three consequences for Part D: the model is natively vision-capable so step 7
needs no separate VLM; it has a built-in MTP head so step 4 needs no external
drafter; and 48 of 64 layers are linear (gated-DeltaNet) attention, so
`--mamba-*-cache-dtype` flags exist and matter, as they did on the workstation.

### 1.3 Per-checkpoint metadata

Collected with `https://huggingface.co/api/models/<id>?blobs=true` (for `sha`
and per-file `size`) plus `resolve/main/config.json` and
`resolve/main/model.safetensors.index.json`.

| Repo id | Revision (sha) | Weights | Total | quant_method | Scheme |
|---|---|---|---|---|---|
| `Qwen/Qwen3.8-27B` | `1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0` | 55.56 GB | 55.59 GB | — | bf16 |
| `Qwen/Qwen3.8-27B-FP8` | `017b9c7af6b5689d5dd426a76e0bc077eb5ca20a` | 30.87 GB | 30.89 GB | `fp8` | e4m3, dynamic act, block 128x128 |
| `unsloth/Qwen3.8-27B-NVFP4` | `57926baca9a82b4d6906b43f2750d55315f5b10f` | 23.42 GB | 23.44 GB | `compressed-tensors` 0.17.2 | mixed-precision |
| `RedHatAI/Qwen3.8-27B-NVFP4` | `285eba88b22cc7664d2e120eca75ddb7c7dfd6b7` | 23.42 GB | 23.44 GB | `compressed-tensors` 0.17.2 | mixed-precision (byte-identical sizes and quant config to unsloth's) |
| `Inferact/Qwen3.8-27B-NVFP4` | `6128240ebaf4eaa7bad2b3d1c72c37d677c5f462` | 26.38 GB | 26.40 GB | `modelopt` | uniform W4A4 NVFP4, group 16 |
| `RadixArk/Qwen3.8-27B-NVFP4` | `319f741cce68d7914884900c138a1fbb70a42f30` | 21.92 GB | 21.95 GB | `modelopt` | NVFP4 MLP + FP8 attention, fp8 KV scheme |
| `RedHatAI/Qwen3.8-27B-INT4` | `2fb0debc365fb6c1683d7d3ad7722470919627a8` | 19.45 GB | 19.47 GB | `compressed-tensors` 0.18.1 | INT4 W4A16 group 128, `pack-quantized` |
| `cyankiwi/Qwen3.8-27B-AWQ-INT4` | `63768c10df38c0395e12ef49edac1bd539eaeeea` | 21.02 GB | 21.04 GB | `compressed-tensors` | INT4 group 32, `pack-quantized` |
| `lued/Qwen3.8-27B-INT8-W8A16-MTP` | `7c12373712d1363e2b76655cb3332c9c124627d7` | 31.62 GB | 31.64 GB | `compressed-tensors` 0.17.1 | INT8 W8A16 group 128 |
| `Freaksterz/Qwen3.8-27B-SmoothQuant-W8A8-INT8` | `2df4e3b00d4b865d59a7de0dc286fb18fd455a1e` | 31.24 GB | 31.27 GB | `compressed-tensors` 0.18.0 | SmoothQuant W8A8 |

The `unsloth` / `RedHatAI` NVFP4 `quantization_config` in full:

```
format  : "mixed-precision"      version: 0.17.2.a20260716
group_0 : targets re:.*self_attn\.(q|k|v|o)_proj$, re:.*linear_attn\.(in_proj_qkv|in_proj_z|out_proj)$,
                  re:.*lm_head, re:.*layers\.(56..63)\.mlp\.(gate|up|down)_proj$
          W: 8-bit float, channel      A: 8-bit float, per-token, dynamic
group_1 : targets re:.*mlp\.(gate|up|down)_proj$
          W: 4-bit float, tensor_group, group_size 16   A: 4-bit float, tensor_group, local
kv_cache_scheme : 8-bit float, per-tensor, static
ignore  : 303 entries — 110 vision-tower modules, all linear_attn norm/in_proj_a/in_proj_b, and "re:^mtp.*"
```

That is: FP8 on attention, the LM head and the last eight MLP blocks; NVFP4
group-16 on the rest of the MLPs; MTP head untouched.

### 1.4 Does the checkpoint already exclude the MTP head from quantization?

**Yes, for every candidate.** This is the specific thing Part D asks about,
because the workstation needed a `config.json` patch.

| Repo | MTP exclusion in config | MTP weights present |
|---|---|---|
| `unsloth` / `RedHatAI` NVFP4 | `ignore` contains `"re:^mtp.*"` | yes, `model_mtp.safetensors` (0.849 GB), 15 tensors |
| `Inferact` NVFP4 | `ignore` contains `"mtp*"` | yes, `nvfp4_experts_mtp.safetensors` |
| `RadixArk` NVFP4 | `ignore` contains `"mtp*"`, `"mtp.layers.0*"` | yes, 15 `mtp.*` tensors in shard 3 of 3 |
| `RedHatAI` INT4 | `ignore` contains `"re:^mtp.*"` | yes, `model_mtp.safetensors` |
| `cyankiwi` AWQ-INT4 | `ignore` lists all 8 `mtp.*` Linears explicitly | in main shards |
| `lued` INT8-W8A16 | `ignore` contains `"re:^mtp.*"` and `"re:.*mtp.*"` | yes, `model_mtp.safetensors` |
| `Qwen/Qwen3.8-27B-FP8` | MTP Linears **are** quantized, and the shipped weights are FP8 (`mtp.layers.0.*.weight_scale_inv` present in the index) | yes, `mtp.safetensors` |

The workstation's failure mode was a *mismatch*: the repo shipped 15 BF16 `mtp.*`
tensors while its `ignore` list omitted them, so vLLM built INT8 modules and then
could not find the weights ("not found in params_dict"), giving 0 % acceptance.
None of the checkpoints above have that mismatch. The official FP8 build is
self-consistent the other way round (config quantizes MTP, weights are FP8).

**So: do not carry the patch over.** Verify by reading
`vllm:spec_decode_num_{accepted,draft}_tokens_total` from `/metrics` after step 4,
as `check.sh` does. Throughput alone cannot tell a working drafter from one that
loaded and was ignored.

### 1.5 Why NVFP4 and not INT8, on this box

`DESIGN-SUMMARY.md` line 218 gives GB10 memory bandwidth as 273 GB/s. Single-stream
decode is bandwidth-bound at roughly `bandwidth / weight bytes`:

| Checkpoint | Weights | Ceiling without MTP |
|---|---|---|
| bf16 | 55.6 GB | ~4.9 tok/s |
| FP8 | 30.9 GB | ~8.8 tok/s |
| INT8 W8A16 | 31.6 GB | ~8.6 tok/s |
| NVFP4 mixed (unsloth) | 23.4 GB | ~11.7 tok/s |
| INT4 (RedHatAI) | 19.5 GB | ~14.0 tok/s |

`DESIGN-SUMMARY.md` section 6.3 expects 28-38 tok/s for this model on one GB10.
That is only reachable with MTP on top of a 4-bit checkpoint: the recipe's measured
acceptance rates (0.771 FP8, 0.788 unsloth NVFP4, 0.897 Inferact NVFP4) at
`num_speculative_tokens: 3` give roughly a 2.3-2.8x multiplier. **Step 4 is
therefore load-bearing, not a nice-to-have**, and the expectation in the design
summary should be read as "with MTP". Say so in the results file.

INT4 is cheaper still, but it is W4A16 `pack-quantized` (a Marlin/GPTQ-style path),
not the NVFP4 tensor-core path Blackwell has hardware for; it is the fallback of
last resort, not the first choice.

### 1.6 Flags the model's own vLLM recipe verified

`curl -sL 'https://recipes.vllm.ai/Qwen/Qwen3.8-27B'` (page updated 2026-08-27).
Verified there on **2x RTX 5090, sm_120, vLLM 0.26.1rc1.dev608+g99a10304d** — the
nearest hardware to GB10 that anyone has published, but *not* GB10:

- `vllm serve unsloth/Qwen3.8-27B-NVFP4 --tensor-parallel-size 2 --max-model-len 262144 --kv-cache-dtype fp8 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder`
- "vLLM selects **FlashInferCutlassNvFp4LinearKernel** for NVFP4 GEMM on sm120 — a
  cutlass path, not an emulation fallback."
- **"vLLM auto-disables DeepGemm for `model_type=qwen3_5_text` on Blackwell and
  falls back to CUTLASS, so it loads unaided. Verified by running *without*
  `VLLM_USE_DEEP_GEMM=0`: identical 377,456-token KV pool."** This directly
  addresses the `CLAUDE.md` hypothesis. `serve.sh` does not set it.
- `--reasoning-parser qwen3` "is not optional in practice: the chat template opens
  every assistant turn with `<think>`, so without it the entire reasoning block
  lands in `message.content`".
- KV pool at 262,144 ctx, per GPU: FP8 377,456 tokens / 14.28 GiB weights /
  0.771 acceptance; Inferact NVFP4 445,875 / 12.02 GiB / 0.897; unsloth NVFP4
  920,517 / 10.64 GiB / 0.788.
- Sampling: thinking `temperature=1.0, top_p=0.95, top_k=20`; non-thinking
  `temperature=0.7, top_p=0.80, top_k=20, presence_penalty=1.5`.
- Thinking is controlled per request with `chat_template_kwargs`
  (`{"enable_thinking": false}`, or `{"reasoning_effort": "low"}`), or server-wide
  with `--default-chat-template-kwargs`.
- "MXFP4 does not load on Nvidia devices" — do not pick an MXFP4 build.
- DFlash2 speculation needs vLLM >= 0.28.0; out of scope for Part D.

### 1.7 What the RRRobot workstation actually runs

Authoritative file: `/home/ryan/Repos/RRRobot/cortex/scripts/run-cortex-unified.sh`
(no compose file, no systemd unit for the LLM). Hardware there is a single
**RTX PRO 6000 Blackwell 96 GB, sm_120**, on Windows via WSL2 — not this box.

- **Model:** `TheHouseOfTheDude/Qwen3.6-27B-INT8` — the *previous* model
  generation, INT8, not Qwen3.8.
- **Revision: not pinned.** `--model` points at a locally patched directory, and
  the snapshot is chosen by `REV="$(ls "$HUB/snapshots" | head -1)"`. A second
  snapshot in the cache would silently change the served model. Do not copy this.
- **Launch (verbatim, lines 74-99):**
  ```
  docker run -d --name cortex-unified --restart unless-stopped \
    --gpus all --ipc=host --shm-size=16g -p 8002:8002 \
    -v "$HOME/.cache/huggingface:/root/.cache/huggingface" \
    -e VLLM_USE_DEEP_GEMM=0 \
    vllm/vllm-openai:cu129-nightly \
    --model "$CMODEL" --quantization compressed-tensors \
    --served-model-name qwen3.6-27b --port 8002 --trust-remote-code \
    --tensor-parallel-size 1 --max-model-len 65536 --max-num-seqs 4 \
    --gpu-memory-utilization 0.55 --kv-cache-dtype fp8 \
    --enable-chunked-prefill --enable-prefix-caching \
    --mamba-ssm-cache-dtype float16 --mamba-cache-dtype float16 \
    --enable-auto-tool-choice --tool-call-parser qwen3_coder \
    --scheduling-policy priority \
    --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
    --limit-mm-per-prompt '{"image":8,"video":1}' \
    --media-io-kwargs '{"video":{"num_frames":-1}}'
  ```
- **Environment:** exactly one variable, `VLLM_USE_DEEP_GEMM=0`, with the comment
  "DeepGemm asserts 'Unknown SF transformation' on sm_120; Triton path works."
  The vLLM recipe (section 1.6) says this is no longer needed for `qwen3_5_text`.
  Treat it as a hypothesis here, per `CLAUDE.md`.
- **No `--reasoning-parser` and no `--chat-template`.** Thinking is suppressed
  client-side by the brain sending `"chat_template_kwargs": {"enable_thinking": False}`
  (`brain/reachyd/turn/engine.py:675`, comment: "the cortex trap: thinking strands
  the answer"). On this box, prefer the server-side parser — see 1.6.
- **Tool parser choice is evidence, not preference:** tested 2026-07-07, `hermes`
  left the call unparsed (`finish_reason=stop`), `qwen3_coder` parsed it.
- **`--scheduling-policy priority` is currently inert there** — the gateway never
  forwards a `priority` field. That is exactly the gap Part E is designed to close.
- **The `config.json` patch (lines 59-71)** builds a shadow model dir and appends
  8 names to `config["quantization_config"]["ignore"]`:
  `mtp.fc`, `mtp.layers.0.self_attn.{q,k,v,o}_proj`, `mtp.layers.0.mlp.{gate,up,down}_proj`.
  Result there: 0 % -> ~57 % acceptance, single-stream decode 52 -> 89 tok/s.
  **Not needed here** (section 1.4).
- Also on that host, and out of scope for task 01 but noted: sequential engine
  startup, ONNX Runtime kept on CPU because prebuilt ORT-CUDA has no sm_120
  kernels, and Fish TTS pinned with `--kv-cache-memory-bytes` because
  `--gpu-memory-utilization` on a shared GPU made the KV size depend on boot order.

---

## 2. Runtime

### 2.1 NGC container `nvcr.io/nvidia/vllm`

```
curl -s 'https://api.ngc.nvidia.com/v2/search/catalog/resources/CONTAINER?q={"query":"vllm","page":0,"pageSize":20}'
curl -s 'https://api.ngc.nvidia.com/v2/repos/nvidia/vllm?resolve-labels=true'
```

```
name: nvidia/vllm      latestTag: 26.08-py3      updated: 2026-08-28
isPublic: true   canGuestPull: true   isMultiArchitecture: true
tags: 26.08-py3 26.07-py3 26.06-py3 26.05.post1-py3 26.05-py3 26.04-py3 26.03.post1-py3
      26.03-py3 26.02-py3 26.01-py3 25.12.post1-py3 25.12-py3 25.11-py3 25.10-py3 25.09-py3
latestArchitectureVariants:
  amd64  linux  compressed 11.46 GB  digest sha256:601afa90b3eed5dd99...
  arm64  linux  compressed 11.71 GB  digest sha256:d049bead397430803a...
```

**An arm64 manifest exists.** Full image path: `nvcr.io/nvidia/vllm:26.08-py3`.

**Does the pull need an NGC key?** No. `isPublic: true` and `canGuestPull: true`
mean anonymous `docker pull` works. (The DGX Spark playbook's "container registry
access requires internal credentials" line in its risk block refers to NVIDIA's
internal builds, not to this catalog image; its own Step 3 pulls it with no login.)

Contents, from the NGC release notes
(`https://docs.nvidia.com/deeplearning/frameworks/vllm-release-notes/rel-26-08.html`):

| Tag | vLLM | Torch | CUDA base |
|---|---|---|---|
| `26.08-py3` | **0.27.1** | 2.14.0a0+4fdf77b940 | 13.4.1 |
| `26.07-py3` | 0.24.0 | 2.13.0a0+9186a08b2c | 13.3.1 |
| `26.06-py3` | 0.22.1 | — | 13.3.0 |
| `26.05-py3` | 0.20.1 | — | 13.2.1 |
| `26.03-py3` | 0.17.1 | — | 13.2.0 |
| `26.01-py3` | 0.11.1 | 2.10.0a0 | 13.1.1 |

Also in 26.08: flashinfer 0.6.17, transformers 5.14.1, xgrammar 0.2.3, Python 3.12.
The release notes carry a Spark-specific note: "On Jetson Thor and NVIDIA DGX
Spark, if you run into out-of-memory (OOM) issues when starting the server, you
might want to clean the memory cache before running the vLLM server:
`sync && echo 3 > /proc/sys/vm/drop_caches`."

**Risk to record:** every NGC tag is built on CUDA >= 13.1, and this box's driver
is 580.173.02 / CUDA 13.0. CUDA minor-version compatibility within the 13.x major
release should cover it, but it is unverified here. If 26.08 fails with a driver
version error, drop to 26.01-py3 (CUDA 13.1.1) and record the failure.

### 2.2 Upstream `vllm/vllm-openai` is no longer x86-only

The brief assumes it is. Docker Hub says otherwise:

```
curl -s 'https://hub.docker.com/v2/repositories/vllm/vllm-openai/tags/latest'
curl -s 'https://hub.docker.com/v2/repositories/vllm/vllm-openai/tags?page_size=25&ordering=last_updated'
```

```
latest        2026-08-26   linux/amd64 8.63 GB   linux/arm64 9.70 GB
cu129-nightly 2026-09-04   [amd64, arm64]
nightly       2026-09-04   [amd64, arm64]
nightly-aarch64 / cu129-nightly-aarch64        [arm64]
nightly-dev-arm64-cu13.0.1-75c2eef  2026-09-03 [arm64]
```

So the workstation's exact image (`vllm/vllm-openai:cu129-nightly`) does have an
arm64 manifest, and there are `cu13.0.x` arm64 dev tags that match this box's
toolkit exactly. `serve.sh` accepts any of these through `IMAGE=`; it only special-
cases the entrypoint (`nvcr.io/*` images need `vllm serve` spelled out, the
`vllm/vllm-openai` entrypoint already *is* `vllm serve`).

### 2.3 Native (non-container) path

**PyPI has aarch64 wheels.** `curl -s https://pypi.org/pypi/vllm/json`:

```
latest: 0.28.0   requires_python: <3.15,>=3.10
0.28.0  vllm-0.28.0-cp38-abi3-manylinux_2_28_aarch64.whl   309 MB
        vllm-0.28.0-cp38-abi3-manylinux_2_28_x86_64.whl    315 MB
0.27.1  vllm-0.27.1-cp38-abi3-manylinux_2_28_aarch64.whl   307 MB
0.26.0 / 0.25.1 / 0.25.0 ... aarch64 wheels back through the whole recent range
```

vLLM 0.28.0's pins: `torch==2.13.0`, `torchvision==0.28.0`, `torchaudio==2.11.0`,
`transformers>=5.5.3`, `compressed-tensors==0.17.0`, `flashinfer-python==0.6.16.post3`,
`nvidia-cutlass-dsl[cu13]==4.6.2`.

**Torch has aarch64 wheels, and PyPI's default torch is a CUDA 13 build.**
`curl -s https://pypi.org/pypi/torch/2.13.0/json`:

```
torch-2.13.0-cp312-cp312-manylinux_2_28_aarch64.whl   427 MB
deps: nvidia-cudnn-cu13==9.20.0.48, nvidia-nccl-cu13==2.29.7,
      nvidia-cusparselt-cu13==0.8.1, nvidia-nvshmem-cu13==3.4.5, triton==3.7.1
```

So `pip install vllm==0.28.0` on this box pulls a CUDA-13 torch with no index
gymnastics. For the record, `https://download.pytorch.org/whl/cu130/torch/` does
ship aarch64 wheels but only up to `torch-2.9.1+cu130`; the newer explicit index
is `cu132` (`torch-2.13.0+cu132` and `2.14.0+cu132`, aarch64, cp310-cp315).
`cu131` and `cu133` return HTTP 403 (no such index).

**Is GB10 / sm_121 covered by those wheels' compiled arches?**
`https://raw.githubusercontent.com/vllm-project/vllm/v0.28.0/CMakeLists.txt`:

```
elseif(CMAKE_CUDA_COMPILER_VERSION VERSION_GREATER_EQUAL 13.0)
   # starting from CUDA 12.9 and Blackwell (10.0), we use family-specific targets
   # (10.0f, 12.0f, etc) to support the whole generation without specifying all
   # sub-architectures
  set(CUDA_SUPPORTED_ARCHS "7.5;8.0;8.6;8.7;8.9;9.0;10.0;11.0;12.0")
```

and `docker/Dockerfile` (`ARG CUDA_VERSION=13.0.3`, matching this box's toolkit):

```
ARG torch_cuda_arch_list='7.5 8.0 8.6 8.9 9.0 10.0 11.0 12.0'
```

There is no literal `12.1` in the release build's arch list. The relevant fact is
that under CUDA >= 13.0 vLLM compiles `12.0f` **family** targets, and the SM120
family includes sm_121 (GB10) — that is the whole point of family-specific
targets. Under CUDA 12.8 the list is architecture-specific and does name `12.1`.
Individual kernels also carry `12.0a;12.1a` / `12.0f;12.1f` intersections
(Marlin, FP4 SM120, scaled_mm, cutlass MoE).

**This is an inference, not a measurement.** The first thing to check on this box
is whether vLLM starts without a "no kernel image is available for execution"
error and whether it picks `FlashInferCutlassNvFp4LinearKernel`; grep the step-1
log for the selected linear kernel and record it.

Bootstrap (nothing was installed; `uv` is absent):

```
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.12 "$HOME/.venvs/vllm"
uv pip install --python "$HOME/.venvs/vllm/bin/python" vllm==0.28.0
```

Expect ~5-7 GB of wheels (vllm 309 MB, torch 427 MB, the `nvidia-*-cu13` runtime
libraries being the bulk) and **no compilation**. `serve.sh` prints this block if
`RUNTIME=native` and the venv is missing.

### 2.4 The DGX Spark playbook

`https://build.nvidia.com/spark/vllm` renders
`https://github.com/NVIDIA/dgx-spark-playbooks` -> `nvidia/vllm/README.md`
(repo pushed 2026-09-02, 1325 stars). What it actually says:

- Prerequisites: "CUDA 13.0 toolkit installed", Docker + NVIDIA Container Toolkit,
  Python 3.12. This box matches on all three.
- Step 2 is literally the blocker Ryan has to clear:
  `sudo usermod -aG docker $USER && newgrp docker`.
- Step 3: "Find the latest container build from
  https://catalog.ngc.nvidia.com/orgs/nvidia/containers/vllm", then
  `docker pull nvcr.io/nvidia/vllm:${LATEST_VLLM_VERSION}`.
- Step 4: `docker run -it --gpus all -p 8000:8000 nvcr.io/nvidia/vllm:${TAG} vllm serve ${HF_MODEL_HANDLE}`
  and a readiness wait: `timeout 900 bash -c 'until curl -sf http://localhost:8000/health ...'`.
  `check.sh` follows this shape.
- The support matrix lists no Qwen3.8 checkpoint. The closest published recipe is
  "Agent Ready Qwen3.6 35B", which runs on **upstream** `vllm/vllm-openai:latest`
  with `nvidia/Qwen3.6-35B-A3B-NVFP4` and these flags:
  ```
  --tensor-parallel-size 1 --trust-remote-code --kv-cache-dtype fp8
  --attention-backend flashinfer --moe-backend marlin
  --gpu-memory-utilization 0.4 --max-model-len 262144 --max-num-seqs 4
  --max-num-batched-tokens 8192 --enable-chunked-prefill --async-scheduling
  --enable-prefix-caching --load-format fastsafetensors
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"moe_backend":"triton"}'
  --reasoning-parser qwen3 --tool-call-parser qwen3_xml --enable-auto-tool-choice
  ```
  Note `--gpu-memory-utilization 0.4` for a 35B NVFP4 MoE on this hardware class,
  and `--async-scheduling` / `--load-format fastsafetensors` as Spark-specific
  levers worth trying after the ladder, not during it. `--moe-backend` does not
  apply: Qwen3.8-27B is dense.
- The playbook overview claims a from-source ARM64 build with "custom LLVM/Triton"
  is covered; **there is no such section in the current README**. Only the two
  container paths exist. Its troubleshooting table still references it
  ("SM_121a architecture not recognized | Missing LLVM patches") and contradicts
  itself elsewhere ("Reinstall CUDA 12.9"). Treat the whole troubleshooting table
  as stale.
- The single genuinely load-bearing note: **"DGX Spark has unified memory, so the
  `--query-gpu` memory fields report N/A; use raw `nvidia-smi` instead"**, plus
  the UMA buffer-cache flush `sudo sh -c 'sync; echo 3 > /proc/sys/vm/drop_caches'`.
  See section 5.

---

## 3. The scripts

`serve.sh` and `check.sh` live next to this file.

```
STEP=1 RUNTIME=native ./serve.sh            # step 1 of the ladder, native venv
STEP=4 RUNTIME=docker ./serve.sh            # steps 1-4, NGC container
STEP=7 DRY_RUN=1 ./serve.sh                 # print the command, run nothing
STEP=1 ./check.sh                           # in a second shell
```

Steps are **cumulative** (step N = the flags of steps 1..N), matching "flags to
bring up, in this order". `STEP_MODE=only` isolates one step for bisecting.
Every invocation tees to `bench/01/logs/vllm-step$STEP.log` and prints the exact
command, the driver version and the timestamp into that log first.

The ladder, and where each flag name comes from:

| Step | Flags | Verified? |
|---|---|---|
| 1 | `--max-model-len 65536 --max-num-seqs 8` | **verified** in `vllm/engine/arg_utils.py` @ v0.27.1 |
| 2 | `--enable-prefix-caching` | **verified** (`enable_prefix_caching`, arg_utils L518) |
| 3 | `--scheduling-policy priority` | **verified**; `vllm/config/scheduler.py:22` `SchedulerPolicy = Literal["fcfs", "priority"]`, default `"fcfs"` |
| 4 | `--speculative-config '{"method":"mtp","num_speculative_tokens":3}'` | **verified** flag; the `mtp` method string is from the vLLM recipe for this exact model |
| 5 | `--kv-cache-dtype fp8` | **verified** (`kv_cache_dtype`, arg_utils L448) |
| 6 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | **verified**; `vllm/tool_parsers/__init__.py` @ v0.27.1 registers both `"qwen3_coder"` and `"qwen3_xml"`, and in this version **both map to the same `Qwen3EngineToolParser`**, so the workstation's choice and the playbook's choice are the same parser |
| 7 | `--limit-mm-per-prompt '{"image":8,"video":1}'` | flag name **verified**; the `8` / `1` values are **carried over from RRRobot**, not derived |

Always-on base flags: `--host --port --served-model-name --tensor-parallel-size
--revision` (all verified) and `--reasoning-parser qwen3` (flag verified;
`qwen3_engine_reasoning_parser.py` exists at v0.27.1; the *need* for it comes from
the recipe, section 1.6). Set `REASONING_PARSER=` to drop it.

Deliberately **not** set, with the reasoning recorded in the script:

- `VLLM_USE_DEEP_GEMM=0` — the recipe says vLLM auto-disables DeepGemm for
  `qwen3_5_text` on Blackwell. Record any DeepGemm assert before setting it.
- `--gpu-memory-utilization` — Part D step 1 says "plain serve". If step 1 OOMs or
  wedges the host, record the failure, then retry with `GPU_MEM_UTIL=0.55`
  (RRRobot) or `0.4` (the Spark playbook). This is the highest-risk unknown on a
  unified-memory box: 0.9 of 128 GB is 115 GB and the CPU shares that pool.
- `--enable-chunked-prefill`, `--mamba-cache-dtype float16`,
  `--mamba-ssm-cache-dtype float16`, `--async-scheduling`,
  `--load-format fastsafetensors`, `--media-io-kwargs` — all exist at v0.27.1
  (verified) and all are plausible wins here, but none are in Part D's ladder.
  Tuning comes after the baseline.
- Port defaults to **8002**, matching `REWRITE-PLAN.md` section 3 (`vllm-a :8002`),
  not the playbook's 8000.

`check.sh` waits for `/health` (default 1800 s, because the first run also
downloads 23.44 GB), prints `nvidia-smi --query-gpu=memory.used --format=csv` as
the brief asks, then prints the three things that actually carry information on
this box (`free -h`, vLLM's own KV/weights lines from the step log, and
`/v1/models`), then does one 8-token chat completion and pretty-prints
`content`, `reasoning_content`, `usage` and `usage.prompt_tokens_details.cached_tokens`
(the step-2 evidence), and finally greps `/metrics` for the spec-decode and
prefix-cache counters.

---

## 4. HF_TOKEN

```
$ [ -n "$HF_TOKEN" ] && echo YES || echo NO           -> NO
$ [ -n "$HUGGING_FACE_HUB_TOKEN" ] && echo YES || echo NO  -> NO
$ env | grep -ciE '^(HF_|HUGGING)'                    -> 0
$ ls ~/.cache/huggingface/                            -> No such file or directory
$ [ -f ~/.cache/huggingface/token ] && ...            -> ABSENT
$ ls ~/.huggingface                                   -> No such file or directory
```

**No Hugging Face token is present on this box, in the environment or on disk,
and there is no HF cache directory at all.** Nothing was printed or written.

This does not block Part D: the HF API reports `gated: false` for
`Qwen/Qwen3.8-27B`, `Qwen/Qwen3.8-27B-FP8`, `unsloth/Qwen3.8-27B-NVFP4`,
`RedHatAI/Qwen3.8-27B-NVFP4`, `Inferact/Qwen3.8-27B-NVFP4` and every other
checkpoint in the table in 1.3, and every `config.json` was fetched anonymously.
A token would be needed for gated NVIDIA checkpoints (several `nvidia/*` NVFP4
repos are gated) and would raise the anonymous download rate limit on a 23 GB
pull. If Ryan wants one, it goes in a gitignored `.env`, never in a file here.

---

## 5. Box facts this note depends on

```
$ nvidia-smi --query-gpu=name,compute_cap,driver_version,memory.total,memory.used --format=csv
name, compute_cap, driver_version, memory.total [MiB], memory.used [MiB]
NVIDIA GB10, 12.1, 580.173.02, [N/A], [N/A]

$ nvidia-smi -q -d MEMORY | head -20
    FB Memory Usage
        Total  : N/A     Reserved : N/A     Used : N/A     Free : N/A
    BAR1 Memory Usage
        Total  : N/A     Used     : N/A     Free : N/A

$ nvcc --version | tail -2
Cuda compilation tools, release 13.0, V13.0.88

$ python3 --version            -> Python 3.12.3   (/usr/bin/python3.12)
$ command -v uv                 -> not installed
$ docker --version              -> Docker version 29.2.1, build a5c7197
$ id -nG ryan                   -> ryan adm sudo audio dip video plugdev users render lpadmin   (no "docker")
$ df -h /home | tail -1         -> /dev/nvme0n1p2  916G  57G  812G  7% /
$ free -h | head -2             -> Mem: 121Gi total, 112Gi free, 114Gi available
```

**Compute capability is confirmed 12.1 (sm_121).**

**GB10 reports no GPU memory at all.** `memory.total` and `memory.used` are both
`[N/A]` from `--query-gpu`, `nvidia-smi -q -d MEMORY` is `N/A` for every FB and
BAR1 field, and the plain `nvidia-smi` table shows `Not Supported` in the memory
column. This is a direct problem for two of Part D's required measurements ("GPU
memory after load", "memory after one 64k-context request") and for Part E's
memory row. **Get those numbers from `free -h` / `/proc/meminfo` deltas around
the load, plus vLLM's own startup lines** ("model weights take X GiB", "GPU KV
cache size: N tokens", "Maximum concurrency for N tokens per request"). Say in
the results file that the `nvidia-smi` memory fields are unavailable on this part,
rather than leaving the row blank.

Disk is fine: 812 GB free against a 23.44 GB model plus an ~11.7 GB image.

---

## 6. Open questions for the results file

1. Does `nvcr.io/nvidia/vllm:26.08-py3` (CUDA 13.4.1) run on a CUDA 13.0 driver?
2. Does the native `vllm==0.28.0` aarch64 wheel produce working sm_121 kernels,
   and does it select `FlashInferCutlassNvFp4LinearKernel` rather than an
   emulation fallback? Grep the step-1 log for the chosen linear kernel.
3. What `--gpu-memory-utilization` is safe on a 128 GB unified-memory part where
   the CPU shares the pool and `nvidia-smi` reports nothing?
4. Is `VLLM_USE_DEEP_GEMM=0` still needed on sm_121? The recipe says no for
   `qwen3_5_text` on sm_120. Test it unset first, as `serve.sh` does.
5. What MTP acceptance does `unsloth/Qwen3.8-27B-NVFP4` reach here? The recipe
   measured 0.788 on 2x5090; `Inferact` reached 0.897 with 3 GB more weights.
   If acceptance here is much lower, try `Inferact` before blaming the flags.
6. Does prefix caching survive `--kv-cache-dtype fp8` plus MTP at 65k context?
