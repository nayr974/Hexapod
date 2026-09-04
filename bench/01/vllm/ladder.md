# Task 01 Part D: Tier A vLLM flag ladder on gx10-1

Companion to `scoping.md` (what was chosen and why) and `serve.sh` / `check.sh` /
`probe.py` (how to reproduce). Results only; every failure is recorded as a result.

All timestamps UTC, 2026-09-04.

## Versions and identity

| Thing | Value | How obtained |
|---|---|---|
| Host | `gx10-1`, DGX Spark, Ubuntu 24.04 aarch64, kernel 6.17.0-1032-nvidia | `uname -a` |
| GPU | NVIDIA GB10, compute capability **12.1** (sm_121) | `nvidia-smi --query-gpu=name,compute_cap --format=csv` |
| Driver | 580.173.02 | same |
| CUDA toolkit | 13.0, `nvcc` V13.0.88 at `/usr/local/cuda/bin/nvcc` | `nvcc --version` |
| Unified memory | 121.63 GiB total as seen by vLLM; `free -h` total 121 GiB | vLLM `gpu_worker.py` line, `free -h` |
| vLLM | **0.28.0** (PyPI aarch64 wheel, no compilation) | `uv pip install vllm==0.28.0` |
| torch | **2.13.0+cu130**, `torch.cuda.get_device_capability() == (12, 1)`, name `NVIDIA GB10` | venv python |
| transformers | 5.16.1 | uv resolution |
| Python | **3.12.14, uv-managed** (`/home/ryan/.local/share/uv/python/cpython-3.12-linux-aarch64-gnu`) | see failure 1 below |
| venv | `/home/ryan/venvs/vllm` | `uv venv --python 3.12` |
| Model repo | `unsloth/Qwen3.8-27B-NVFP4` | brief |
| Revision | `57926baca9a82b4d6906b43f2750d55315f5b10f` (pinned on every launch with `--revision`) | brief / scoping.md 1.3 |
| Model on disk | 22 GB, `~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4` | `hf download`, 07:08-07:12 UTC, ungated, no token |
| Runtime | **NATIVE venv**. Docker unavailable (user not in `docker` group, no sudo). | decided in the brief |

Serving identity for the whole ladder: `--host 127.0.0.1 --port 8000
--served-model-name tier-a --max-model-len 65536 --max-num-seqs 8`,
`--tensor-parallel-size 1`, `--revision <pinned>`.

## Deviations from the brief's flag list

Three flags are present that Part D does not list. Each is justified here.

1. **`--gpu-memory-utilization 0.70`** — Part D says leave it at the default. The
   default *fails on this box*; see failure 2. 0.70 is the recorded replacement.
2. **`--reasoning-parser qwen3`** — from the model's own vLLM recipe (scoping.md
   1.6): the Qwen3.8 chat template opens every assistant turn with `<think>`, so
   without the parser the whole reasoning block lands in `message.content`.
   Carried from step 1 onward.
3. **`--enable-prompt-tokens-details`** — frontend-only, default `False` in vLLM
   0.28.0. Without it `usage.prompt_tokens_details` comes back `null`, and Part D
   step 2 asks specifically for `cached_tokens`. Added before the step-2
   measurement and kept; the first step-2 run (kept at
   `logs/vllm-step2-run1.log`) is the evidence that the field is null without it.

`VLLM_USE_DEEP_GEMM` is **not set**, per the brief. Nothing failed without it.
See "DeepGEMM" below — the scoping note's expectation was wrong in an
interesting way.

## Three bring-up failures before step 1 passed

These are results. All three are environment problems on the native path, not
model or flag problems.

### Failure 1 — `Python.h: No such file or directory` (07:12:58)

Log: `bench/01/logs/vllm-step1-attempt1-FAILED-pythonh.log`

```
ValidationError: Model architectures ['Qwen3_5ForConditionalGeneration'] failed to be inspected.
 ... /tmp/tmpd4rhjkax/cuda_utils.c:9:10: fatal error: Python.h: No such file or directory
 ... CalledProcessError: Command '['/usr/bin/gcc', '/tmp/.../cuda_utils.c', ... '-I/usr/include/python3.12']'
 (raised inside vllm/model_executor/layers/mamba/gdn/qwen_gdn_linear_attn.py, i.e. Triton JIT)
```

Cause: the venv was built on the **system** interpreter `/usr/bin/python3.12`
(3.12.3), and `python3.12-dev` is not installed. Triton compiles a small
`cuda_utils` shim at import time and needs `Python.h`. Installing the headers
needs `sudo apt`, which is out of bounds.

Fix, without touching system Python: `uv python install 3.12` (uv-managed
CPython 3.12.14 ships its own `include/python3.12/Python.h`), then recreate the
venv against that interpreter and reinstall. **Anyone reproducing this on a
Spark must use a uv-managed or otherwise header-complete interpreter.**

### Failure 2 — default `--gpu-memory-utilization` is too high for UMA (07:14:16)

Log: `bench/01/logs/vllm-step1-attempt2-FAILED-gpumemutil.log`

```
ValueError: Free memory on device cuda:0 (111.55/121.63 GiB) on startup is less than
desired GPU memory utilization (0.92, 111.9 GiB). Decrease GPU memory utilization or
reduce GPU memory used by other processes.
```

vLLM 0.28.0's default is **0.92**, and on a unified-memory part "GPU memory" is
host memory: ~10 GiB of the 121.63 GiB is always already in use, so any fraction
above roughly 0.90 fails on arrival, before any model work. This is the recorded
failure the brief asked for; `--gpu-memory-utilization 0.70` (85.14 GiB) is the
replacement and is used from step 1 onward. 0.70 leaves ~36 GiB for the host and
still yields a KV pool 3x larger than `8 x 65536` needs.

### Failure 3 — FlashInfer JIT cannot find `ninja` (07:19:21)

Log: `bench/01/logs/vllm-step1-attempt3-FAILED-ninja.log`

```
FileNotFoundError: [Errno 2] No such file or directory: 'ninja'
 ... gen_gemm_sm120_module_cutlass_fp4().build_and_load()
 ... torch.ops.vllm.flashinfer_mm_fp4.default(..., 'cutlass')   [during profile_run]
```

FlashInfer JIT-builds the **sm120-family** CUTLASS NVFP4 GEMM the first time the
profile run touches an NVFP4 matmul, and shells out to `ninja` and `nvcc` by
bare name. `ninja` is installed inside the venv (`$VENV/bin/ninja`), but
`serve.sh` invoked `$VENV/bin/vllm` without putting `$VENV/bin` on `PATH`.
Fix: `serve.sh` now exports `PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"`.
Not a model problem — and note it confirms the sm120 *family* module is what
GB10/sm_121 selects, exactly as scoping.md 2.3 inferred.

## The ladder

Flags are cumulative: step N runs with the flags of steps 1..N.
Reproduce any step with `STEP=N /home/ryan/Repos/Hexapod/bench/01/vllm/serve.sh`.

| Step | Flag added | Result | Time to ready | KV pool | Max concurrency @65536 | `free -h` used after load |
|---|---|---|---|---|---|---|
| 1 | (plain) `--max-model-len 65536 --max-num-seqs 8` | **PASS** (4th attempt) | 354 s | 62.13 GiB / 1,772,202 tok | 27.04x | 96 GiB |
| 2 | `--enable-prefix-caching` | **PASS** | 196 s | 57.99 GiB / 1,653,418 tok | 25.23x | 94 GiB |
| 3 | `--scheduling-policy priority` | **PASS** | 196 s | 58.46 GiB / 1,667,072 tok | 25.44x | 94 GiB |
| 4 | `--speculative-config '{"method":"mtp","num_speculative_tokens":3}'` | **PASS** | 332 s | 56.80 GiB / 1,280,292 tok | 19.54x | 94 GiB |
| 5 | `--kv-cache-dtype fp8` | see below | | | | |
| 6 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | see below | | | | |
| 7 | `--limit-mm-per-prompt '{"image":4}'` | see below | | | | |

Step 1's 354 s includes the one-off FlashInfer sm120 NVFP4 GEMM JIT build; once
that is in `~/.cache/flashinfer` the same configuration is ~196 s. Step 4 is
longer again because the MTP draft head is a second `torch.compile` target
(`.../torch_compile_cache/40378b1dfc/rank_0_0/eagle_head`).

---

### Step 1 — plain serve. PASS

Command (from `logs/vllm-step1.log`):

```
/home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
  --host 127.0.0.1 --port 8000 --served-model-name tier-a \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 --gpu-memory-utilization 0.70 \
  --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8
```

Started 07:27:31, `Application startup complete` 07:33:25 → **354 s to ready**.
8-token completion: `'Hello there, how are you?'`, `usage.completion_tokens 8`.

vLLM's own memory accounting, verbatim:

```
Available KV cache memory: 62.13 GiB
GPU KV cache size: 1,772,202 tokens, Maximum concurrency for 65,536 tokens per request: 27.04x
Free memory on device (111.08/121.63 GiB) on startup. Desired GPU memory utilization is
(0.7, 85.14 GiB). Actual usage is 20.14 GiB for consumed memory (weights + non-torch),
2.87 GiB for peak activation, and 0.11 GiB for CUDAGraph memory.
init engine (profile, create kv cache, warmup model) took 175.63 s (compilation: 9.43 s)
```

`free -h` after load:

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        96Gi        25Gi       594Mi       2.0Gi        25Gi
Swap:           15Gi       4.7Gi        11Gi
```

`nvidia-smi --query-gpu=memory.used,memory.total` returns `[N/A], [N/A]` — GB10
is a unified-memory part, exactly as the Spark playbook and `check.sh` warn.
Power at idle-after-load 12.60 W, GPU temp 51 C.

#### sm_121 kernel selection — the question the scoping note left open

Every kernel line from the log, verbatim:

```
Using backend AttentionBackendEnum.FLASH_ATTN for vit attention
Selected CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8
Using Triton/FLA GDN prefill kernel (requested=auto, head_k_dim=128).
GDN decode kernel: cuda
Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN']
FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16,
  decode_backend=xqa, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
```

- **`arch=sm121` is detected and used.** No "no kernel image is available for
  execution" and **no "not supported" warning of any kind** in the log.
- `FlashInferCutlassNvFp4LinearKernel` is selected — the CUTLASS tensor-core
  path, not an emulation fallback. This is the outcome the vLLM recipe reported
  on sm_120 and scoping.md 2.3 could only infer for sm_121. It is now measured.
- The FP4 module actually built is `gen_gemm_sm120_module_cutlass_fp4` (visible
  in failure 3's traceback): the **sm120 family** target covers GB10, which is
  the mechanism scoping.md 2.3 predicted.
- Only two non-fatal warnings, neither about kernels: a `transformers` note
  about Qwen3VL video pixel caps, and vLLM noting the model's
  `generation_config.json` overrides default sampling to
  `temperature 1.0, top_k 20, top_p 0.95`.

#### DeepGEMM — the scoping note's expectation was wrong, and it did not matter

scoping.md 1.6 quotes the vLLM recipe: "vLLM auto-disables DeepGemm for
`model_type=qwen3_5_text` on Blackwell and falls back to CUTLASS". **That is not
what happens on this box.** The log says:

```
deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
DeepGEMM E8M0 enabled on current platform.
```

DeepGEMM was **enabled**, not auto-disabled, from the vendored copy — and the
server loaded and served correctly anyway. Per the brief, `VLLM_USE_DEEP_GEMM`
was **not set** and nothing failed without it, so it stays unset. The RRRobot
workstation's `VLLM_USE_DEEP_GEMM=0` ("DeepGemm asserts 'Unknown SF
transformation' on sm_120") does **not** need to be carried to GB10 / vLLM
0.28.0.

#### The KV cache is already FP8 at step 1

`kv_cache_dtype=torch.float8_e4m3fn` appears in the FlashInfer line at **step 1**,
with `--kv-cache-dtype` left at `auto`. The checkpoint's own
`quantization_config` carries `kv_cache_scheme: 8-bit float, per-tensor, static`
(scoping.md 1.3), and vLLM honours it. This makes the step-5 result predictable;
see there.

---

### Step 2 — `--enable-prefix-caching`. PASS

Verification: two identical ~16k-token chat prompts, `probe.py prefix`.
Prompt is a deterministic filler (`alphaNNNN` words, same text every call), sized
by the server's own `/tokenize` endpoint.

```
built prompt: 16017 tokens (tokenizer count)
request 1: wall 9.16s prompt_tokens=16048 cached_tokens=0
   prompt_tokens_details: {"cached_tokens": 0,     "created_cache_tokens": 15680}
request 2: wall 1.74s prompt_tokens=16048 cached_tokens=15680
   prompt_tokens_details: {"cached_tokens": 15680, "created_cache_tokens": 0}

/metrics delta across the two requests:
  vllm:prefix_cache_queries_total  +32096
  vllm:prefix_cache_hits_total     +15680     (48.9% of queries; 97.7% of the second prompt)
```

Both required numbers agree: `usage.prompt_tokens_details.cached_tokens` = 15,680
and the `vllm:prefix_cache_hits_total` delta = 15,680. Wall time **9.16 s → 1.74 s**.

**`cached_tokens` needs `--enable-prompt-tokens-details`.** The first step-2 run
(`logs/vllm-step2-run1.log`) produced identical metrics but
`"prompt_tokens_details": null`, because that frontend flag defaults to `False`
in 0.28.0. The metrics endpoint told the same story either way.

#### The hybrid-attention block size is 1600 tokens, and it changes what caches

This model is 48 gated-DeltaNet (linear) layers + 16 full-attention layers, so
vLLM must make the attention page at least as large as the mamba page:

```
step 2:  Setting attention block size to 1568 tokens to ensure that attention page size is >= mamba page size.
step 4:  Setting attention block size to 1600 tokens ...
         Mamba cache mode is set to 'align' for Qwen3_5ForConditionalGeneration by default when prefix caching is enabled
```

So prefix caching operates at ~1600-token granularity, not the usual 16. Measured
on the step-4 configuration (`probe.py`, two identical prompts per size):

| Prompt tokens | complete 1600-blocks | created (run 1) | **cached (run 2)** |
|---|---|---|---|
| 2,054 | 1 | 1600 | **0** |
| 3,553 | 2 | 1600 | **1600** |
| 5,052 | 3 | 3200 | **3200** |
| 8,049 | 5 | 6400 | **6400** |
| 16,048 | 10 | 14400 | **14400** |

With MTP on the rule is `cached = (floor(prompt/1600) - 1) * 1600`: the last
complete block is never reused, because the drafter needs it live. Without MTP
(step 2) the 16,048-token prompt cached the full `10 * 1568 = 15,680`.

**Consequence for Part E, stated here so it is not rediscovered:** the
interactive turn's 16k stable prefix caches ~90% of its prompt. The ambient
appraiser's 4k stable prefix will cache only 1,600 of ~4,000 tokens, and the
floor classifier's 300-token prompt and the scene gist's 500-token prompt will
cache **nothing at all**. Prefix caching on this model is a large-prompt feature.

---

### Step 3 — `--scheduling-policy priority`. PASS

Loads and serves. `non-default args` in the log confirms `'scheduling_policy':
'priority'`. 8-token completion returned in 0.933 s wall. KV pool and memory
statistically identical to step 2 (58.46 GiB / 1,667,072 tokens, 25.44x).
Whether priority is actually *honoured* is Part E's job, not this step's.

---

### Step 4 — MTP speculative decoding. PASS

`--speculative-config '{"method":"mtp","num_speculative_tokens":3}'`

#### The `config.json` patch is NOT needed — verified on the downloaded checkpoint

Read directly from
`~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926.../config.json`:

- `quantization_config.ignore` has 303 entries and the **only** MTP-related one
  is `"re:^mtp.*"`, which excludes the entire draft head from quantization.
- `model.safetensors.index.json` lists **15 `mtp.*` tensors**
  (`mtp.fc.weight`, `mtp.layers.0.self_attn.{q,k,v,o}_proj.weight`,
  `mtp.layers.0.mlp.{gate,up,down}_proj.weight`, the norms), shipped in
  `model_mtp.safetensors` (0.849 GB). None of them has a `weight_scale`
  companion, i.e. they are unquantized — consistent with the `ignore` entry.

So the checkpoint is self-consistent: config says "do not quantize mtp", weights
are unquantized. The RRRobot workstation's failure was the *mismatch* (BF16
weights with an `ignore` list that omitted them, giving "not found in
params_dict" and 0% acceptance). **scoping.md 1.4 is confirmed; the patch is not
carried over.** The step-4 log contains no `not found in params_dict`, no
missing/unexpected key warnings, and acceptance is non-zero (below), which is the
only proof that distinguishes a working drafter from one that loaded and was ignored.

Load evidence from `logs/vllm-step4.log`:

```
Resolved architecture: Qwen3_5MTP
Overriding draft model max model len from 262144 to 65536
Loading drafter model...
Detected MTP model. Sharing target model embedding weights with the draft model.
Detected MTP model. Sharing target model lm_head weights with the draft model.
WARNING [speculative.py:971] Enabling num_speculative_tokens > 1 will run multiple times of
  forward on same MTP layer, which may result in lower acceptance rate
WARNING [vllm.py:1862] max_num_scheduled_tokens is set to 2048 based on the speculative
  decoding settings. ... Consider increasing max_num_batched_tokens ...
```

#### Acceptance rate — 10 requests x 150 tokens (`probe.py mtp`)

`/metrics` deltas:

| Counter | Delta |
|---|---|
| `vllm:spec_decode_num_drafts_total` | 604 |
| `vllm:spec_decode_num_draft_tokens_total` | 1,812 (= 604 x 3, as expected) |
| `vllm:spec_decode_num_accepted_tokens_total` | 895 |
| `..._per_pos_total{position="0"}` | 437 |
| `..._per_pos_total{position="1"}` | 294 |
| `..._per_pos_total{position="2"}` | 164 |

- **Overall acceptance rate = 895 / 1812 = 0.4939.**
- Per position: **pos0 437/604 = 0.724, pos1 294/604 = 0.487, pos2 164/604 = 0.272.**
- Mean accepted tokens per draft = 895/604 = **1.48**, so **2.48 tokens emitted
  per target-model forward pass** — that is the actual speedup multiplier.

The vLLM recipe's headline 0.788 for this checkpoint (scoping.md 1.6) is close to
this box's **position-0** rate (0.724), not to the all-positions rate. The
recipe's own warning that `num_speculative_tokens > 1` reuses the single MTP
layer and lowers acceptance is visible in the falling per-position curve.
`DESIGN-SUMMARY.md` section 6.3's 28-38 tok/s should be read as "with MTP",
and against a 2.48x multiplier, not a 2.3-2.8x one derived from 0.788.

---

### Step 5 — `--kv-cache-dtype fp8`. PASS, and it is a measurable no-op

It loads (221 s to ready, KV pool 56.95 GiB / 1,283,803 tokens, 19.59x). But it
changes nothing, because **the KV cache was already FP8 at step 1**: the
checkpoint's `quantization_config.kv_cache_scheme` is `8-bit float, per-tensor,
static`, and vLLM honours it with `--kv-cache-dtype auto`. Step 1's log already
said `kv_cache_dtype=torch.float8_e4m3fn`.

KV pool, step 4 vs step 5: **1,280,292 → 1,283,803 tokens** (+0.27%, i.e. noise).

#### TTFT and decode, same 5 requests on both steps (`probe.py perf`)

1 x 16k-token prompt + 4 x 2k-token prompts, all 150 completion tokens,
streaming, run after the identical 10-request warmup on both servers.

| Request | step 4 TTFT | step 5 TTFT | step 4 decode | step 5 decode |
|---|---|---|---|---|
| 16k prompt | 8.258 s | 8.172 s | 16.03 tok/s | 16.17 tok/s |
| 2k #0 | 1.015 s | 0.995 s | 16.84 tok/s | 17.00 tok/s |
| 2k #1 | 1.120 s | 1.111 s | 17.70 tok/s | 17.77 tok/s |
| 2k #2 | 1.008 s | 0.999 s | 18.28 tok/s | 18.32 tok/s |
| 2k #3 | 1.006 s | 1.008 s | 19.84 tok/s | 19.86 tok/s |

**Every pair is within 1%.** `--kv-cache-dtype fp8` neither helps nor hurts on
this checkpoint. It is kept in the final configuration only because it makes the
intent explicit and costs nothing; a future non-FP8-KV checkpoint would need it.

MTP acceptance was also unchanged: step 5 gave 895/1809 = **0.4947** against step
4's 895/1812 = **0.4939**.

Decode rate note: `decode tok/s` here is computed from
`usage.completion_tokens`, not from the count of SSE chunks. With MTP on, one
chunk can carry several accepted tokens, so the chunk-derived figure (~7.5
tok/s) understates the real rate by the acceptance multiplier. The
`completion_tokens` figures above are the real ones.

**Against `DESIGN-SUMMARY.md` 6.3** (decode 28-38 tok/s, warm TTFT ~0.5 s,
prefill ~4,000 tok/s), this box comes in low on all three:
decode **16-20 tok/s**, cold 2k TTFT **~1.0 s**, prefill **1,965 tok/s** at 16k
and **1,388 tok/s** at 63k. Part E measures the warm/cached case, which is where
the 0.5 s TTFT expectation belongs.

---

### Step 6 — tool calling. PASS

`--enable-auto-tool-choice --tool-call-parser qwen3_coder`

**Parser choice: `qwen3_coder`, and the reason is the chat template.** The model
card in this checkpoint says nothing about a parser, so the evidence is the
template itself (`chat_template.jinja` in the snapshot), which instructs:

```
If you choose to call a function ONLY reply in the following format with NO suffix:

<tool_call>
<function=example_function_name>
<parameter=example_parameter_1>
value_1
</parameter>
</function>
</tool_call>
```

That is the Qwen XML tool-call dialect, **not** the Hermes JSON-in-`<tool_call>`
dialect, so `hermes` would leave the call unparsed — the same result the RRRobot
workstation measured empirically on 2026-07-07 (scoping.md 1.7). In vLLM 0.28.0
`qwen3_coder` and `qwen3_xml` are **aliases for the same class**:

```
vllm/tool_parsers/__init__.py:
  "qwen3_coder": ("qwen3_engine_tool_parser", "Qwen3EngineToolParser"),
  "qwen3_xml":   ("qwen3_engine_tool_parser", "Qwen3EngineToolParser"),
```

`qwen3_coder` is used because it matches both the model's own vLLM recipe and the
name already in production on the workstation. Either name is identical here.

Result of one request with a `get_weather` tool definition (`probe.py tools`),
raw response trimmed to the parts that matter:

```json
"message": {
  "role": "assistant",
  "content": null,
  "tool_calls": [
    {
      "id": "chatcmpl-tool-92f3efacbd406137",
      "type": "function",
      "function": {
        "name": "get_weather",
        "arguments": "{\"city\": \"Calgary\", \"unit\": \"celsius\"}"
      }
    }
  ]
},
"finish_reason": "tool_calls",
"system_fingerprint": "vllm-0.28.0-67e5e4df",
"usage": {"prompt_tokens": 311, "completion_tokens": 40, "total_tokens": 351}
```

Parsed correctly: right function name, both parameters including the requested
`celsius`, `content` null, `finish_reason` `tool_calls`.

---

### Step 7 — vision. PASS

`--limit-mm-per-prompt '{"image":4}'`

Syntax verified against this build before use: `vllm serve
--help=limit-mm-per-prompt` in 0.28.0 documents the legacy count-only form
`{"image": 16, "video": 2}` as valid, alongside a newer per-modality options
form. `{"image":4}` is accepted and the server starts.

Images are generated in-process by `probe.py` with stdlib `zlib` + `struct`
only (a hand-rolled PNG encoder), 224x224, so the test needs no image library
and is byte-for-byte reproducible: a red square, a blue circle, a green
horizontal stripe, a yellow triangle, each on white.

**One image** (ground truth: red square on white). Response verbatim:

```
A red square.
```

`usage.prompt_tokens_details.multimodal_tokens: {"image": 64}`.

**Four images** (red square; blue circle; green stripe; yellow triangle).
Response verbatim:

```
The first image features a solid red square.
The second image displays a solid blue circle.
The third image shows a horizontal green rectangle.
The fourth image contains a solid yellow triangle.
```

`usage.prompt_tokens_details.multimodal_tokens: {"image": 256}` (64 per image,
so all four were really ingested).

**Are they sensible? Yes, 4/4 correct**, in the right order, with the right
colours and shapes. "Horizontal green rectangle" for the green stripe is a fair
description of a full-width band. Both requests returned HTTP 200.

---

## Final configuration

**Every step passed, so the final configuration is step 7 with all flags cumulative.**

```
/home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
  --host 127.0.0.1 \
  --port 8000 \
  --served-model-name tier-a \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.70 \
  --reasoning-parser qwen3 \
  --max-model-len 65536 \
  --max-num-seqs 8 \
  --enable-prefix-caching \
  --scheduling-policy priority \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
  --kv-cache-dtype fp8 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --limit-mm-per-prompt '{"image":4}'
```

with `PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"` and `HF_HUB_OFFLINE=1`, and
`VLLM_USE_DEEP_GEMM` deliberately unset. Reproduce with
`bench/01/vllm/serve.sh` (STEP defaults to 7).

### Memory

vLLM's accounting at load:

```
Available KV cache memory: 57.47 GiB
GPU KV cache size: 1,295,506 tokens, Maximum concurrency for 65,536 tokens per request: 19.77x
Free memory on device (111.92/121.63 GiB) on startup. Desired GPU memory utilization is
(0.7, 85.14 GiB). Actual usage is 25.33 GiB for consumed memory (weights + non-torch),
2.34 GiB for peak activation, and 0.17 GiB for CUDAGraph memory.
init engine (profile, create kv cache, warmup model) took 22.27 s (compilation: 9.67 s)
```

`free -h` **after load**:

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        94Gi       3.6Gi       610Mi        25Gi        26Gi
Swap:           15Gi       1.6Gi        14Gi
```

`free -h` **after one 64k-context request** (a 63,042-token prompt):

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        95Gi       3.0Gi       630Mi        25Gi        26Gi
Swap:           15Gi       1.6Gi        14Gi
```

**Unchanged within noise** — the KV pool is reserved up front, so a full-context
request costs no additional host memory. The 63k request was **accepted, not
rejected**: it returned `content: 'ACK'`, `usage.prompt_tokens: 63042`,
`created_cache_tokens: 62400`, in **45.41 s** (≈1,388 tok/s prefill). The
`--max-model-len 65536` ceiling was not reached and no error was raised.

`nvidia-smi` reports `[N/A]` for `memory.used` and `memory.total` on GB10
throughout — unified memory. `free -h` is the only real memory number on this box.

### Steady-state notes worth carrying into Part E

- ~94-96 GiB of the 121 GiB shows as `used` with the server up; **~26 GiB
  available**. 1.6 GiB of swap is in use, first touched during the very first
  model load; it has not grown since. There is no headroom here for a second
  large model, which matters when Tier B and the STT/TTS stacks arrive.
- `--gpu-memory-utilization 0.70` could be lowered: vLLM reports
  `--kv-cache-memory=61363888845` (57.15 GiB) would fit the same pool exactly.
  The current pool (1,295,506 tokens) is **19.77x** the `8 x 65536` the brief
  asks for, so 0.45-0.50 would still leave ample KV and free ~25 GiB. Not
  changed here because the brief fixes the ladder; flagged as the obvious lever.
- Prefix caching only helps prompts above ~3.2k tokens on this architecture
  (1600-token blocks). See step 2.
- MTP gives 2.48 emitted tokens per target forward at
  `num_speculative_tokens: 3`; vLLM warns that >1 reuses the single MTP layer.
  `num_speculative_tokens: 2` may trade fewer drafts for a higher rate and is
  worth one experiment in Part E if decode is the bottleneck.
- Two Triton kernels JIT-compile on the **first inference request**, not during
  warmup (`precopy_mamba_align_fused_kernel`, `postprocess_mamba_fused_kernel`,
  plus `eagle_prepare_*` for MTP), each logged as
  `Triton kernel JIT compilation during inference ... causes a latency spike`.
  The first request after a restart took 21.3 s for 8 tokens; the second took
  0.93 s. **Part E must discard the first request or warm the server first.**

## What is untested

- The Docker path. Docker is unusable by this user on this box (not in the
  `docker` group, no sudo), so `RUNTIME=docker` in `serve.sh` and the NGC
  container cross-check from scoping.md 2.1 are documentation only.
- The systemd unit `deploy/tier-a-vllm.service` is a **draft and has never been
  started**; it is marked so in its own comments.
- Only the `unsloth` NVFP4 checkpoint was tried. It loaded on the first
  non-environment attempt, so the `Qwen/Qwen3.8-27B-FP8` fallback named in the
  brief was never needed and was not downloaded.

## The server left running for Part E

> **Correction (task 02, Part F): PID 162738 below is stale** — it served only
> the first Part E run and was stopped at 10:04; the server actually left
> running is PID 273403, superseding this section — see "The server left
> running at the end of Part E" in `bench/01/runs/COMPARISON.md`.

Launched 08:13:29 UTC, ready 08:17:14 UTC.

| | |
|---|---|
| PID | **162738** (`/home/ryan/venvs/vllm/bin/vllm serve ...`; engine core child 162942) |
| Endpoint | `http://127.0.0.1:8000`, model id `tier-a` |
| Log | `bench/01/logs/vllm-final.log` |
| Started by | `STEP=7 DETACH=1 LOG=.../vllm-final.log HF_HUB_OFFLINE=1 bench/01/vllm/serve.sh` (setsid + nohup, survives this session) |
| KV pool | 57.62 GiB / **1,299,017 tokens**, max concurrency 19.82x at 65,536 |
| `free -h` | 121Gi total, 94Gi used, 26Gi available, 1.6Gi swap |
| Idle after load | 12.59 W, 50 C, SM clock 2411 MHz |
| Warm 8-token completion | **0.798 s** (`'Hello, how are you?'`) |

It is warm: the Triton and FlashInfer JIT caches are populated, so Part E will
not see the cold-start spike described above, as long as the server is not
restarted.

To stop it: `pkill -f '/home/ryan/venvs/vllm/bin/vllm'` (match on the venv binary
path, **not** on `vllm serve unsloth` — a `pkill -f` on that string also matches
the shell command that contains it and kills the caller; that happened once here).

## How to reproduce anything in this file

```
export PATH="$HOME/.local/bin:$PATH"          # uv
export HF_HUB_OFFLINE=1

# any ladder step (flags cumulative, 1..7)
STEP=3 bench/01/vllm/serve.sh                 # foreground
STEP=7 DETACH=1 bench/01/vllm/serve.sh        # background, prints the pgid
DRY_RUN=1 STEP=7 bench/01/vllm/serve.sh       # print the command only

# liveness + memory + kernel evidence
bench/01/vllm/check.sh

# the per-step verifications, in the order the ladder used them
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py smoke     # step 1
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py prefix    # step 2
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py mtp       # step 4
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py perf --tag stepN   # steps 4/5
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py tools     # step 6
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py vision    # step 7
/home/ryan/venvs/vllm/bin/python bench/01/vllm/probe.py bigctx --tokens 63000
```

Bootstrap from nothing (what was actually run, 07:06-07:14 UTC):

```
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12                        # REQUIRED: ships Python.h, see failure 1
uv venv --python "$HOME/.local/share/uv/python/cpython-3.12-linux-aarch64-gnu/bin/python3.12" \
        /home/ryan/venvs/vllm
uv pip install --python /home/ryan/venvs/vllm/bin/python vllm==0.28.0 huggingface_hub httpx openai
/home/ryan/venvs/vllm/bin/hf download unsloth/Qwen3.8-27B-NVFP4 \
    --revision 57926baca9a82b4d6906b43f2750d55315f5b10f
```

No compilation, no HF token, ~22 GB of model plus ~6 GB of wheels. `hf download`
ran 07:08:00 to 07:12:05 UTC.

## Files this task produced

| Path | What |
|---|---|
| `bench/01/vllm/ladder.md` | this file |
| `bench/01/vllm/serve.sh` | the ladder driver and the final launcher (`STEP` defaults to 7) |
| `bench/01/vllm/check.sh` | liveness, memory, kernel evidence, counters |
| `bench/01/vllm/probe.py` | the seven per-step verifications, stdlib + httpx only |
| `bench/01/logs/vllm-step{1..7}.log` | one server log per passing step |
| `bench/01/logs/vllm-step1-attempt{1,2,3}-FAILED-*.log` | the three bring-up failures |
| `bench/01/logs/vllm-step2-run1.log` | step 2 before `--enable-prompt-tokens-details` |
| `bench/01/logs/vllm-final.log` | the server left running for Part E |
| `bench/01/logs/hf-download.log` | model download |
| `deploy/tier-a-vllm.service` | draft systemd unit, **untested** |
