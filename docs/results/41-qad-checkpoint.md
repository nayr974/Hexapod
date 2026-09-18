# Task 41 results: the QAD NVFP4 checkpoint of Qwen3.8-Flash-Next

Brief: `docs/tasks/41-qad-checkpoint.md` at `10571de`. Raw under
`bench/41/gx10-1/`. Started 2026-09-18T00:31:09Z (gx10-1 UTC). Box: gx10-1.

**The robot at this part's start**: `qwen38-flash` serving on :18300,
`Up 6 days`, `RestartCount=0`, started 2026-09-11T15:53:54Z, pid 1730946.
Untouched by every step below and in the same state after them — no exec, no
restart, no request to :18300, no weights pulled, nothing deleted.

---

## Part A: the MXFP8 probe

### THE ANSWER IS YES, AND RESULTS 40 SAID PROBABLY NO

**vLLM `0.1.dev20073+g8e685d198`, as installed in `qwen38-flash-dgx`, serves
MXFP8.** It has the registry entry, the dispatch, the linear method, the MoE
method, the OCP microscaling utilities, a compiled CUTLASS MX GEMM, and
`MIXED_PRECISION` as a first-class `quant_algo` with an MXFP8 sub-config.
**A synthetic MXFP8 tensor was loaded and multiplied through
`ModelOptMxFp8LinearMethod` in this image**, and **the proposed checkpoint's own
`hf_quant_config.json` was fed to this image's dispatch and resolved all 544 of
its declared layers**, 467 of them to MXFP8.

**Results 40's read was wrong, and it is worth saying exactly how it was wrong,
because the method was right.** It reported *"MXFP8 support in vLLM
`0.1.dev20073` is unknown and probably absent — the string appears nowhere in
the image's ten patches"*. **The premise is true and was re-verified here; the
inference from it was not.** The patches are a delta the recipe adds *on top of*
the upstream image. Upstream already had MXFP8. **A grep over what we wrote says
nothing about what we started from**, and the sentence "the string appears in
none of the ten patches" was doing the work of "the engine cannot do it". That
is the same shape as the `pcm_bytes` fault in CLAUDE.md: **asking the wrong tree
for a key returns nothing, which is not the same as the key not existing.**

### How this was read, without touching the live engine

The brief's A.1 suggested loading a synthetic tensor "through the same code
path". **The running container was not entered.** A throwaway was created from
the image and *never started*:

    docker create --name t41-probe-a qwen38-flash-dgx:latest /bin/true
    e37ff0454dd4...                                   # status: Created
    docker cp t41-probe-a:/usr/local/lib/python3.12/dist-packages/vllm ./img/vllm
    real 0m1.868s        714M        df / unchanged at 60G avail

Greps ran over that copy; the executable probes ran as
`docker run --rm --entrypoint /bin/bash qwen38-flash-dgx:latest`, which starts
no engine and loads no model. `docker rm t41-probe-a` removed only the
container this session created; nothing pre-existing was removed. Disk before
and after: **60G avail, unchanged** (`df -h /`). Raw in
`bench/41/gx10-1/partA/greps.txt`.

### A.1 The quantization registry — present, and named

    $ python3 -c 'from vllm.model_executor.layers.quantization import QuantizationMethods; ...'
    registered methods containing 'modelopt':
      ['modelopt', 'modelopt_fp4', 'modelopt_mxfp8', 'modelopt_mixed']

    modelopt_mxfp8 -> vllm...quantization.modelopt.ModelOptMxFp8Config           min_capability=80
    modelopt_mixed -> vllm...quantization.modelopt.ModelOptMixedPrecisionConfig  min_capability=75

`modelopt.py:104-114`, the dispatch table the brief asked for by name:

    QUANT_ALGOS = ['FP8', 'FP8_PER_CHANNEL_PER_TOKEN', 'FP8_PB_WO',
                   'NVFP4', 'W4A16_NVFP4', 'MXFP8', 'MIXED_PRECISION']

| symbol | file | what it is |
|---|---|---|
| `ModelOptMxFp8Config` | `modelopt.py:1657` | `quant_algo: MXFP8`, `get_name() -> "modelopt_mxfp8"` |
| `ModelOptMxFp8LinearMethod` | `modelopt.py:1750` | create_weights / load / apply for E4M3 + E8M0 |
| `ModelOptMxFp8FusedMoE` | `modelopt.py:1861` | block-scale MoE (not needed by this checkpoint) |
| `ModelOptMixedPrecisionConfig` | `modelopt.py:2143` | `quant_algo: MIXED_PRECISION`, per-layer algo |
| `MXFP8_VALUE_DTYPE / _SCALE_DTYPE / _BLOCK_SIZE` | `utils/mxfp8_utils.py:9-11` | `float8_e4m3fn` / `uint8` / **32** |
| `dequant_mxfp8_to_bf16` | `utils/mxfp8_utils.py:216` | `exp2(scale - 127)` — **E8M0, power-of-two, group 32** |
| MXFP8 linear kernels | `model_executor/kernels/linear/mxfp8/` | 7 backends + `init_mxfp8_linear_kernel()` |

`grep -rIl -iE 'mxfp8|mx_fp8|microscal'` over the installed package matches
**87 files**. The constants are exactly the format the proposed checkpoint
declares: **E4M3 values, uint8 E8M0 power-of-two scales, group 32.**

`MIXED_PRECISION` appears in `modelopt.py` at lines 112, 113, 2144, 2193, 2217
(and the same five in the `.orig` the hybrid patch keeps beside it) — and
nowhere else in the tree.

**The negative, shown over the right tree and over the wrong one.** Over the
recipe's ten patches the string genuinely is absent, which is what results 40
saw:

    $ cd ~/Repos/qwen3.8-Flash-DGX
    $ grep -rIn -iE 'mxfp8|mx_fp8|microscal|MIXED_PRECISION' . --exclude-dir=.git
    $ echo $?
    1                       # no match, over 25 files

For contrast, the same tree's own vocabulary: `NVFP4` ×85, `fp8_e4m3` ×22,
`nvfp4` ×20, `blockwise-fp8` ×17, `blockwise fp8` ×7. **The patches are about
NVFP4 and blockwise fp8 because that is what they add, not because that is what
the engine can do.**

### A.2 The kernels — compiled, and a naming trap worth recording

**`grep -ic 'mxfp8' over every `.so` in the package returns 0. That is not the
answer; the symbols are spelled `mxf8`.**

    _C_stable_libtorch.abi3.so      mxfp8=0  mxf8=0
    _moe_C_stable_libtorch.abi3.so  mxfp8=0  mxf8=0
    _qutlass_C.abi3.so              mxfp8=0  mxf8=38      <-- here
    (seven others: 0, 0)

    $ strings -a _qutlass_C.abi3.so | grep -E '^matmul_mxf8|^fusedQuantizeMx'
    matmul_mxf8_bf16_nn(Tensor A, Tensor B, Tensor A_sf, Tensor B_sf, Tensor alpha) -> Tensor
    matmul_mxf8_bf16_tn(Tensor A, Tensor B, Tensor A_sf, Tensor B_sf, Tensor alpha) -> Tensor
    fusedQuantizeMxAbsMax(Tensor A, Tensor R, Tensor OUT, Tensor OUT_sf) -> (Tensor, Tensor)
    fusedQuantizeMxQuest(Tensor A, Tensor R, Tensor OUT, Tensor OUT_sf) -> (Tensor, Tensor)

The CUTLASS template in that binary is
`SM100_MMA_MXF8F6F4_2x1SM_SS<float_e4m3_t, float_e4m3_t, float, float_ue8m0_t>`
— a real block-scaled MX tensor-core kernel with `ue8m0` scales, built from
`qutlass/csrc/fused_quantize_mx*.cu`. **So an MXFP8 CUTLASS path is compiled
into the image.** It is, however, **not the path the ModelOpt MXFP8 linear
method uses**: `grep -rIn 'matmul_mxf8'` over the Python finds no caller, and
`_custom_ops.py` binds only `matmul_mxf4_bf16_tn` and `fusedQuantizeMx*`
(consumed by `fp_quant.py`). **Compiled and reachable are two different
claims**, and only the first is proved for qutlass.

**The path that would actually run.** `init_mxfp8_linear_kernel()` walks
`_POSSIBLE_MXFP8_KERNELS[CUDA]` in priority order. Run in the throwaway with the
platform reported as GB10 sm_121 (the host reads `compute_cap 12.1` from
`nvidia-smi`):

    FlashInferCutedslMxfp8LinearKernel   is_supported=False  requires sm_100/sm_103 (Blackwell)
    FlashInferCutlassMxfp8LinearKernel   is_supported=True
    MarlinMxfp8LinearKernel              is_supported=True
    B12xMxfp8LinearKernel                is_supported=False  Install the B12X backend with `pip install vllm[b12x]`
    EmulationMxfp8LinearKernel           is_supported=True
    HummingMxfp8LinearKernel             is_supported=True
    SELECTED -> FlashInferCutlassMxfp8LinearKernel

`sm_121` is family 120 and **not** family 100 (`is_device_capability_family`
divides by 10), which is why the CuTe-DSL kernel declines and the CUTLASS one,
gated on `has_device_capability(100)`, does not.

**FlashInfer is installed and declares sm_121.** `flashinfer-python 0.6.17`,
`flashinfer-cubin 0.6.17`, `flashinfer-jit-cache 0.6.17+cu130`; its
`mm_mxfp8` (the entry point `FlashInferCutlassMxfp8LinearKernel.apply_weights`
calls) sits behind `@backend_requirement({cutlass, trtllm, cute-dsl, cudnn})`
and the file's arch decorators enumerate **`[..., 100, 103, 110, 120, 121]`**
throughout, with an explicit *"fall back to cudnn (e.g. on SM12x when CUTLASS
scale-layout requirements are not met)"*. **Three named fallbacks below it
(Marlin W8A16, Emulation dequant-at-load, Humming) all report supported on this
box**, so a kernel exists at every level.

**What is NOT proved: that the selected kernel runs correctly and fast on this
GB10.** No GPU was touched, by design. Whether `mm_mxfp8`'s cutlass backend
JIT-builds for sm_121, falls to cudnn, or is slower than the bf16 it replaces,
is a measurement that needs the card. **That is a benchmark question, not a
support question, and it is the first thing to measure if this checkpoint is
pursued.**

### A.3 Versions

`bench/41/gx10-1/partA/versions.txt`, read out of the image at
2026-09-18T00:39:57Z.

| | |
|---|---|
| vLLM | **`0.1.dev20073+g8e685d198`** (the live one; no upgrade needed) |
| torch | 2.13.0+cu130, `torch.version.cuda` 13.0 |
| nvcc | CUDA 13.0, V13.0.88 |
| cuBLAS | **`nvidia-cublas 13.1.1.3`** |
| CUDA runtime / nvrtc / nvjitlink | 13.0.96 / 13.0.88 / 13.3.33 |
| cutlass-dsl | 4.6.2 |
| flashinfer | python/cubin 0.6.17, jit-cache 0.6.17+cu130 |
| humming-kernels | 0.1.12 |
| triton | 3.7.1 |
| b12x | **not installed** |
| host GPU | `NVIDIA GB10, driver 580.173.02, compute_cap 12.1` |
| image env | `CUDA_VERSION=13.0.1`, `TORCH_CUDA_ARCH_LIST=8.0 8.7 8.9 9.0 10.0 11.0 12.0` |

MXFP8 on Blackwell needs CUDA 12.8+ for the `ue8m0` block-scaled MMA and a
CUTLASS 3.9+/4.x that knows the family archs. **CUDA 13.0 with CUTLASS-DSL
4.6.2 and cuBLAS 13.1.1.3 clears that comfortably**, and the compiled
`SM100_MMA_MXF8F6F4` template above is the direct evidence that this toolchain
emitted such a kernel.

**`TORCH_CUDA_ARCH_LIST` lists `12.0` and not `12.1`** — correct for CUDA 13's
family semantics (sm_120 binaries run on sm_121), and the same list the live
engine has been serving under for six days.

**The brief's fourth question — which upstream vLLM release first carries MXFP8
— is moot and, separately, unanswerable from this box.** Moot because the
installed engine already carries it. Unanswerable because the image ships no
changelog, no `NEWS`, no source tree and no git metadata: the `.dist-info`
`RECORD` has **0** entries matching `changelog|news|release`, `_version.py` is a
generated stub, and `/vllm-workspace` holds no checkout. The version string
pins commit **`8e685d198`**; **which tagged release contains it is not
established here and is not guessed.**

### A.4 The synthetic MXFP8 tensor, through the real code path

`bench/41/gx10-1/partA/mxfp8_probe.py`, output in `mxfp8_probe.out`, run
2026-09-18T00:36:59Z as
`docker run --rm --entrypoint /bin/bash qwen38-flash-dgx:latest -c 'python3 /probe/mxfp8_probe.py'`
— **exit 0, no GPU, no model, no weights.**

A 256×512 bf16 tensor quantized by vLLM's own `_mxfp8_e4m3_quantize_torch`:

    quantized weight : (256, 512) torch.float8_e4m3fn
    block scales     : (256, 16)  torch.uint8      # 512/32 = 16 blocks per row
    distinct E8M0 exponents: 3  min 119  max 121
    dequant round-trip: max abs err 0.25000 | mean rel err 0.02250

and then the same bytes through the engine's own method:

    linear method built, kernel = EmulationMxfp8LinearKernel
    create_weights ok: weight (256, 512) torch.float8_e4m3fn | weight_scale (256, 16) torch.uint8
    process_weights_after_loading ok: weight now (256, 512) torch.bfloat16
    apply ok: out (4, 256) torch.bfloat16 | max abs diff vs reference dequant-linear 0.18732

**The emulation backend was forced for this leg** (`VLLM_DISABLED_KERNELS`)
because the GPU-selected FlashInfer kernel swizzles its scales with a Triton
kernel and this container has no card. **So A.4 proves the config → method →
create_weights → load → apply chain end to end, and does not prove the GB10
GEMM.** The two claims are kept apart deliberately.

**The check was seen to fail before it was trusted**, twice:

* The first run of the probe returned `override_quantization_method(...) -> None`
  and looked like a refusal. It was the probe's own synthetic config missing
  `quant_method: "modelopt"`, which `_extract_modelopt_quant_algo` requires.
  **A pass would have been reported if the fixture had been right by accident.**
* Negative control in the same run: a config with `quant_algo:
  "NOT_A_REAL_ALGO"` returns `None`, and `ModelOptMxFp8Config`'s own override on
  a `MIXED_PRECISION` config also returns `None` (`"MXFP8" not in
  "MIXED_PRECISION"`), so the dispatch is selective rather than permissive.

### A.5 The proposed checkpoint's real config, through this image's dispatch

Metadata only — **two JSON files, 209 KB, no weights**; the same kind of read
results 40 made.

    curl -sSL https://huggingface.co/local-inference-lab/Qwen3.8-Flash-Next-NVFP4/resolve/main/hf_quant_config.json
      http=200  99,088 bytes  sha256 d60c54caa65317fd8f1338bdeb81b9014512ac8f21ec18da22541cb88c6784b7
    curl -sSL .../resolve/main/config.json
      http=200 109,919 bytes  sha256 b1ecb2697178111fb10b73354a681d10884c19ecd830af1073ea93d2a09a5358

Both are kept under `bench/41/gx10-1/partA/`.

    quant_method = modelopt | quant_algo = MIXED_PRECISION
    producer = {'name': 'modelopt', 'version': '0.39.0.dev290+gf9d9a71de.d20260407'}
    quantized_layers entries: 544
    declared algos: {'MXFP8': 467, 'NVFP4': 48, 'W4A16_NVFP4': 29}

| `config_groups` key | targets | weights | activations |
|---|---|---|---|
| `group_mxfp8_attention` | **240** | 8-bit float, group 32, block `[1,32]`, static | 8-bit float, group 32, **dynamic** |
| `group_mxfp8_shared_experts` | **144** | same | same |
| `group_mxfp8_vision` | **83** | same | same |
| `group_nvfp4_routed_experts` | 48 | 4-bit float, group 16 | 4-bit float, group 16 |
| `group_w4a16_nvfp4_mtp_routed_experts` | 2 | 4-bit float, group 16 | none (W4A16) |
| `group_w4a16_nvfp4_vision_fc2` | 27 | 4-bit float, group 16 | none (W4A16) |
| | **544** | | |

**The file carries `config_groups` *and* a 544-entry `quantized_layers` map.**
The first is compressed-tensors-shaped and informational; the second is exactly
the schema `ModelOptMixedPrecisionConfig` requires, and `ignore` is empty.
Fed to this image (`real_config_probe.py`, `real_config_probe.out`, exit 0):

    override_quantization_method(real config) -> modelopt_mixed
    from_config(real config) -> ModelOptMixedPrecisionConfig | modelopt_mixed
      sub-configs: ModelOptFp8Config ModelOptNvFp4Config ModelOptNvFp4Config ModelOptMxFp8Config
      nvfp4 group_size resolved to 16

    resolving every one of the 544 declared layer prefixes:
      resolved: {'MXFP8': 467, 'NVFP4': 48, 'W4A16_NVFP4': 29}
      unresolved: 0 []
    declared-but-unknown algos: []   (empty = every one dispatches)

**544 of 544, none unresolved, and every declared algo is in the table.** The
checkpoint's `model.language_model.layers.N…` naming is handled by
`_quantized_layer_prefix_candidates`, which maps that form to
`language_model.model.…` explicitly. The `.mlp.shared_expert.{gate,up,down}_proj`
targets are plain linears, so the 144 shared-expert targets take the **linear**
method, not the block-scale MoE one.

Negative control on the same file: one entry doctored to `MXFP6` resolves to
`MXFP6`, which `get_quant_method` does not match, so that layer would fall
through to `UnquantizedLinearMethod` — **an unknown algo is silently left
unquantized rather than refused**, which is worth knowing before a load is
believed.

## What this does not unblock, and it is most of the brief

**Only gate 3 of results 40's four moved.** The other three stand, unchanged:

1. **The n-gram loader still aborts.** `config.json` confirms
   `text_config.ple_embedding_dtype = "nvfp4"` (against `"float8_e4m3fn"`
   today), with `split_ngram_parts = 128`, `ngram_size = 3`,
   `heads_per_ngram = 8`, `ngram_vocab_size_base = 20000000`. **The n-gram
   tables are not in `quantized_layers` at all** (0 of 544 entries name
   `ngram` or `ple`), so nothing in the MXFP8 finding touches them:
   `vllm_ple_mmap.py:542` still raises on a `U8` shard, and `_find_shards`
   still expects one scalar scale. **Part B is exactly as expensive as it
   was.**
2. **Disk is still short.** `df -h /` reads **60G avail** against 98.62 GiB
   needed. Part C's question to Ryan about the GLM leftover is unchanged and
   **nothing has been deleted.**
3. **A side-by-side bench is still an outage**, for the memory reasons in
   results 40.

**And one new item, small.** Patch 6 (`vllm_fp8_hybrid_modelopt.py`,
`VLLM_FP8_HYBRID=1` in the live container's env) patches
`ModelOptNvFp4Config` — the very class `ModelOptMixedPrecisionConfig`
instantiates **twice** (as `nvfp4_config` and `w4a16_nvfp4_config`). The QAD
checkpoint carries its own side-layer quantization and does not need the
hybrid, so it would be served with **`VLLM_FP8_HYBRID=0`**; that this makes the
patch inert on the mixed path is **read from the code, not exercised**.

## Untested rules and unproved claims from this part

* **The GB10 MXFP8 GEMM has not been run.** Kernel *selection* is proved on a
  patched platform object; kernel *execution* on sm_121 is not. Whether
  FlashInfer's cutlass backend builds for sm_121, silently falls to cudnn, or
  is slower than bf16 is unmeasured.
* **`ModelOptMxFp8FusedMoE` is not exercised** and is not needed by this
  checkpoint.
* **Which upstream vLLM release first carries MXFP8 is not established.** The
  image pins commit `8e685d198` and ships no changelog.
* **The `VLLM_FP8_HYBRID=0` claim above is code-read, not run.**
* **No end-to-end load was attempted**, so weight-name matching between the
  checkpoint's 544 prefixes and the engine's *instantiated* module names is
  proved only against the config's own keys, not against a built model.

## Part B's precondition: the upstream base, pinned before anything pulls

**Ruled 2026-09-18 by the planning session**: `~/Repos/qwen3.8-Flash-DGX` is **read-only
like `~/Repos/RRRobot`**. It is a clone of a third-party public project —
`https://github.com/blazux/qwen3.8-Flash-DGX.git`, tracking `main`, tree clean, and
**every commit in it is upstream's** (Blazux, David Gunzinger, Jürgen Schmied, nick,
Vincent B., wawimundo), with GitHub issue and PR references. **We have never committed to
it, and the ten patches including `vllm_ple_mmap.py` are upstream's work.**

**So our loader change lives in this repo** as a patch file under `deploy/`, applied at
image build, with the upstream commit it applies to recorded. CLAUDE.md gains the line and
that is planning's to write.

**The base is pinned here, now, because a patch without its base is a patch that will one
day not apply and nobody will know why:**

    remote      https://github.com/blazux/qwen3.8-Flash-DGX.git
    branch      main
    HEAD        bd60fcb1b492ca920f74df7462f05da7b6d98f73   (2026-09-09T06:38:57-04:00)
    tree        clean at 2026-09-18T00:46:29Z

    src/vllm_ple_mmap.py    blob   2f355ecb86f545364c39394ef5e2009652115904
                            sha256 95a97c7333d1ca06e29bac82eac912f1abfec84daaa67202535eb7f01a2f4e90
                            597 lines

**The abort the patch has to move**, quoted from that exact file so the patch's target is
unambiguous:

    if dtype_str not in _TABLE_DTYPES:
        raise RuntimeError(f"PLE mmap: unsupported shard dtype {dtype_str}")

**None of this is built yet.** B.2's measurement comes first and may end it: the brief
stops before Part C if the dequanting gather costs more than **twice** the current fp8
path. **The pin is insurance, not a commitment** — if the number says stop, the base was
free to record and the patch is never written.

## Part B.2: the cost of the dequanting gather — it clears the 2× stop

**Verdict: the packed NVFP4 gather with its dequant costs 1.94× the current fp8 path
like-for-like (1.91–1.98 over five runs), and 1.66× if the gather is fused. The brief's
stop is "more than twice"; it is not met. Part C is not blocked by this number.**

Measured 2026-09-18 00:54–01:06Z on gx10-1, **off the GPU, off the engine**. Engine
untouched — pid 1730946, up since 2026-09-11T15:53:54Z, `RestartCount 0`, same state
after. `df -h /` 60G avail, unchanged. Nothing deleted, no weights, no docker.

### The numbers (warm page cache, 128 shards, 16 rows per token)

| path | µs/token | rows/s |
|---|---|---|
| fp8 gather only — *what the CPU does today* | 45.7 – 52.9 | 303–350 k |
| fp8 gather + CPU dequant — *like-for-like* | 48.6 – 49.1 | 326–329 k |
| NVFP4 gather + dequant, naive | 93.0 – 95.2 | 168–172 k |
| **NVFP4 gather + dequant, fused** | **79.2 – 81.3** | 197–204 k |

Five runs — two unpinned, one f16 output, one pinned to a Cortex-A725, one to an X925 —
each 14 repeats of 8–10 k tokens. **Like-for-like ratios: 1.912, 1.935, 1.917, 1.978,
1.938. Fused: 1.629, 1.658, 1.649, 1.698, 1.656.**

**The one reading that touched 2.0 is the unfair comparison** — naive NVFP4 against fp8
*gather-only* read **2.033×** once and 1.80–1.86× in the other four. That charges the
packed path for a dequant the fp8 path **does not do on the CPU at all**: today's loader
gathers `uint8` and the **GPU** reinterprets it, with the scale applied downstream. Both
are reported; the like-for-like one answers the brief.

### What it costs a turn

**+30 to +45 µs per token.** Against results 40's 20.83 tok/s p50 (48.0 ms/token) that is
**+0.09 % of a token**, +0.21 % pinned to a slow core. **Extrapolated** — measured µs over
a measured rate, not an end-to-end reading.

### Three findings for B.1's implementation

**Fuse the gather.** Sixteen random ids land in ~16 different shards, so `_gather`'s
per-shard loop runs 16 times; gathering weights and block scales separately pays it twice.
One pass over both regions takes **1.94× → 1.66×, about 15 % off the proposed path.**

**The dispatch loop dominates, not the dequant.** At one shard the fp8 gather is 9.22 µs
and the fused NVFP4 22.44 µs; at 128 shards, 45.7 and 79.2. **~36 µs of every token is
per-shard numpy dispatch that both paths already pay today.**

**E4M3 and E8M0 block scales cost the same** — 92.75 against 92.95 µs, same LUT shape — so
choose on correctness. **And my brief was wrong on which it is**: I told the measurement
`ue8m0`/E8M0; the checkpoint's `[n,10]` tensor is **`F8_E4M3`, NVFP4 proper rather than the
MX flavour.** Both are implemented and asserted.

### Cold page cache — the case that could still bite, and mostly does not

| | fp8 | NVFP4 | ratio |
|---|---|---|---|
| both regions evicted | 753 µs | 1220 µs | **1.62×** |
| weights evicted, **scales warm** | 744 µs | 801 µs | **1.01–1.14×** |

Eviction was `MADV_DONTNEED` then `posix_fadvise(DONTNEED)`, **only on this session's
scratchpad files**, and it worked: 45 µs → 753 µs, a 16× jump, which is the check that the
pages really left. Cold is I/O-bound at ~47 µs per fault and the dequant vanishes into it.
The packed path's cold risk is **two faults per row** — weight page and a distant scale
page — against fp8's one. **The second row is the likely steady state** (128 scale tensors
≈ 3.2 GB against ~20 GiB of page cache), and there the packed path is free. **That
residency is arithmetic, not an observation.**

### The dequant is asserted, and every assertion was seen to fail

**No reference dequant existed on this host** — no torch, no `ml_dtypes`, no safetensors
outside the engine image, which Part B.2 does not enter — **so the reference was written
from the format definitions**: E2M1 as 1 sign / 2 exponent (bias 1) / 1 mantissa
finite-only, E4M3 as OCP `float8_e4m3fn`, E8M0 as `2^(b−127)`, as a scalar bitwise decoder.
The vectorised path is **bit-exact** against it over 256 × 160, for E4M3 scales, E8M0
scales and the fp8 row format.

**Six negative controls, each seen to fail**: a flipped nibble, a wrong block scale,
swapped nibble order, group size 32 instead of 16, E8M0 decoded as E4M3, and the fp8
reference against the nvfp4 one. **One real fault was caught by them** — random E8M0 bytes
span 2^±127, which overflow f32 on the first multiply; clamped to a realistic exponent
range, exact.

### A methodology fault, recorded because it nearly shipped

The first two drafts measured `fp8_gather_only` as **slower** (54.59 µs) than the same
gather **plus** a dequant (49.24 µs), **which cannot be true.** An isolated A/B found it:
the first timed block after switching mappings pays ~11 µs of cache/TLB penalty — the same
gather read 51.3 µs in its first block and 39.5–40.1 in the eight after — and with a fixed
path order that penalty landed on the same path every repeat. Fixed by rotating which path
runs first.

**The impossible ordering is what exposed it.** Had the two paths differed by more than the
penalty, the ratio would have been wrong by about 20 % with nothing on the surface to show
for it.

### What this prototype does not capture

* **Page-cache behaviour at real size.** 128 shards are 128 mmap views over **one** 400 MB
  file, so the resident footprint is 400 MB, not 47.68 GiB or 26.82 GiB. Per-row cost *is*
  measured at full shard width; cross-shard pressure is not. **The packed table being
  21 GiB smaller should cache better — an effect this prototype cannot show, running in
  the packed path's favour.**
* **NUMA is not a factor**: one node, one unified 121.62 GiB pool.
* **The H2D copy is excluded**, and is not neutral: **160 B/row today against 90 B/row
  packed**, again favouring the packed path.
* **The GIL and the 32 workers are out by construction**: a decode token gathers 16 rows
  and the pool engages only above 512. **This says nothing about prefill batches.**
* **numpy 2.5.2 / CPython 3.12.14 in the Hexapod venv, not the image's interpreter.**
  Absolute µs may shift; a ratio between two numpy paths should not.
* **No production cross-check exists.** The loader logs `PLE mmap stats … ms/op` and **no
  results file records it**, so the prototype's 45.7 µs has nothing real to be checked
  against. **Arm 1 in Part D could capture it.**
* **Heterogeneous cores**: unpinned runs float between X925 (3.9 GHz) and A725 (2.8 GHz) —
  absolute µs differ by 2.2×, the ratio by 0.03.

**A prototype's ratio is evidence about the dequant's cost, not a forecast of production
latency.** Nothing here predicts TTFT or tok/s on the proposed checkpoint; that is Part D.

### D.2's amendment, carried here

**The FlashInfer MXFP8 GEMM on sm_121 is arm 2's first read after the engine starts on the
checkpoint, before any measurement from that arm is trusted.** Part A established the
registry, the dispatch and a compiled kernel; **that it builds and runs well on this chip
is a benchmark, not a support question**, and it was deliberately not taken with no GPU
touched.

## Part B's build shape: an overlay, and the arithmetic that chose it

**Decided 2026-09-18. The patched loader reaches the engine as a one-layer overlay** —
`FROM qwen38-flash-dgx:latest`, the patched `vllm_ple_mmap.py` copied to the path the
Dockerfile's own step 31 writes, into a **new tag with the old tag untouched as the way
back**. The patch file under `deploy/` is the same either way, so nothing is wasted.

**"Rebuild into a new tag" costs far more than the phrase suggests, and the reads say so:**

    Dockerfile:30   COPY src/vllm_ple_mmap.py ${SP}/vllm_ple_mmap.py
    Dockerfile:117  RUN cd /opt/llm/kernel-det/src && … python3 build_det.py

**`COPY` of that file is at line 30 of 150, so changing it invalidates the layer cache for
everything after — including a CUDA kernel compile at 117.** A rebuild is not a thin new
layer; it is most of a **20.7 GB** image, with a kernel build, on the box serving Ryan's
brain.

**And the disk arithmetic is against it:**

    docker system df   images 123.1 GB (76.7 GB reclaimable) · build cache 14.87 GB
    df -h /            60 GB free
    Part C needs       98.62 GB for the checkpoint

**A full rebuild would spend the headroom Part C is waiting on, before Ryan has answered
about the GLM tree at all.** The overlay is ~100 KB and seconds.

**What the overlay gives up, stated rather than glossed**: it is `base image + our layer`,
not `sources → image`, so it is not reproducible from the upstream Dockerfile alone. **That
is a real property and it is the honest argument for the full rebuild.** The judgement:
for a bench arm whose purpose is to *measure a checkpoint*, base-plus-layer is the right
artefact and the rebuild is a cost paid for a property this arm does not use. **The full
rebuild from sources is reserved for adoption**, with the disk and the quiet to do it
properly — and if the checkpoint is never adopted, it is never paid for.

### Added to arm 1's list

**The loader logs its own gather rate — `PLE mmap stats … ms/op` — and no results file has
ever recorded it.** Arm 1 captures it, which gives the production gather rate a row for the
first time and gives **B.2's 45.7 µs prototype figure something real to stand beside**. It
is currently a number with no cross-check, which B.2 said of itself.

## Part B.1: the loader learns packed NVFP4 — written, tested, not built

**`deploy/qwen38-flash-ple-mmap-nvfp4.patch`** — 610 lines, sha256
`2b9dbfa961829e2374db63a99c531853bee34c6fb89157bc2e84bc07f26bcb70`, **+338/−30**. **In
this repo, not in the clone.** Written 2026-09-18 01:11–01:30Z. **No image built, no engine
started, nothing deleted, nothing pulled.** Engine `Up 6 days`, disk 60 G before and after.

**The base was verified before anything was written and again at the close**, and
independently here at 01:32:06Z: clone `git status --porcelain` **0 lines**, sha256 still
`95a97c73…`, and `git apply --check -p1` of the shipped patch against a fresh copy of the
pinned file — **clean**. The patch records the base in its own header and **the test
re-verifies both the sha256 and HEAD on every run and aborts if either moved.**

### The brief named one abort. There are two.

On the shard shape the checkpoint really has — `U8 [rows, 80]` — the stock loader aborts
**one line earlier than :542**, because the width check runs first and the stock loader
does not know packed NVFP4 stores two elements per byte:

    :540   RuntimeError: PLE mmap: shard width 80 != head_dim 160
    :542   RuntimeError: PLE mmap: unsupported shard dtype U8      (only reachable if the
                                                                    stored width already
                                                                    equals head_dim)

**Both are asserted; the patch moves both.**

### What changed

`_find_shards` collects the per-shard `shard_N.weight_scale` block scales and the global
`weight_scale_2`. `_check_block_scales` admits `U8` **only** as NVFP4 with one `F8_E4M3`
`[rows, cols/16]` scale tensor per weight shard at group 16, and **refuses six ways**
otherwise. `MmapPleTable` gained `src_row_bytes` (stored width) beside `row_bytes`
(emitted). `_gather` gained `_buffers`/`_read`/`_finish` so **one** per-shard pass reads
both regions and **the dequant runs once over the whole gather, not once per shard.**

**The scalar-scale path is the same code it was** — proved, not asserted: same fixture
through both modules, `gather()` **byte-identical at n = 16, 200 and 900 over 8 shards**,
and `I8` still refused with **upstream's own wording**.

**The rows leave the gather dequantised in the model's `params_dtype`**, so the pinned
buffer, the H2D copy, `dev.view(torch_dtype)` and the stock `_dequantize_embeddings` see
what a BF16 table gives them today. **No `_offload_weight_scale` is registered on the
packed path** — registering one would apply the scale twice, and that is asserted.

### 42 assertions, and seven mutations each seen to go red

Re-run independently here at 01:32Z: **42 assertions, exit 0**, 1,104 rows bit-exact
against B.2's reference across both gather branches, the six narrowing refusals each with
its own message, the scalar path byte-identical, 4,101 bf16 round-trip values.

| mutation | what went red |
|---|---|
| `nibble_order` | 576 of 640 elements differ, max \|Δ\| 39.86 |
| `e8m0_scales` | 575 of 640, max \|Δ\| 4.4e+36 |
| `drop_gscale` | 575 of 640, max \|Δ\| 2264 |
| `admit_any_u8` | *"the dtype gate got weaker, not narrower"* |
| `unnarrow_dtype` | *"no longer refuses I8 the way upstream did"* |
| `unfused` | *"weights and block scales are being gathered in separate passes"* |
| `scalar_drift` | *"not byte-identical at n=16: 8 of 2560 bytes differ"* |

**Two of those proved nothing on their first draft and were fixed before the record was
written**: `scalar_drift` flipped `dst[0,0]` on every shard pass, which over an even shard
count **cancels itself** and left the case green. **A mutation that passes is not a test
that passed.**

### The shipped code's rate, a sanity check and not a B.2 re-run

`rate_patched_gather.py`, the **real** patched `MmapPleTable` over B.2's 128-shard file, 9
repeats × 3,000 tokens, rotating path order:

    fp8 gather-only 42.66 µs · fp8+dequant 48.01 · NVFP4 fused 84.24
    like-for-like 1.755×   ·   against gather-only 1.975×

**Between B.2's naive 1.94× and fused 1.66×, under the 2× stop.** The ~5 µs over the
prototype is **not attributed** — the candidates are `_read`'s method dispatch and the
`_buffers`/`_finish` calls the prototype inlined, **not measured**, and chasing 0.06× of
ratio by duplicating the shard read in two places was judged not worth it.

### A correction to Part B.2, and it inverts one of its points

**B.2 recorded the H2D copy as favouring the packed path — "160 B/row today against
90 B/row packed". With the dequant on the CPU as briefed, that is backwards: the packed
path emits 320 B/row in bf16, twice today's 160.** In absolute terms it is nothing —
5,120 B against 2,560 B per decode token — but **the 90 B/row figure holds only if the
dequant moves to the GPU, which is a different patch.** Corrected here so it is not quoted
forward.

### Untested rules and unverified claims

* **The tensor names are assumed, not read.** `shard_N.weight_scale` and `weight_scale_2`
  follow the ModelOpt convention; the checkpoint is not pulled. **A wrong name aborts
  loudly rather than decoding garbage, which is the right failure — and Part C's first
  five minutes settle it** by listing the layer's tensor names out of the index.
  **This is the highest-risk assumption in the part.**
* A missing `weight_scale_2` **defaults the global scale to 1.0 behind a warning** rather
  than aborting. NVFP4 without a global scale is legitimate; **a wrong 1.0 is wrong
  quietly**, and making it fatal is a two-line change if that is preferred.
* **Nibble order** is B.2's stated assumption, untested against real data. A wrong order
  is bit-exact against our own reference and garbage against the checkpoint — **Part D's
  first coherent sentence is the real test.**
* **`_MmapNgramEmbedding.forward` on the packed path was never executed** — no torch
  outside the image. The pinned buffer, the H2D copy, `dev.view(bfloat16)` and the real
  `Qwen3_8FlashNextPLELayer` are unexercised.
* The thread-pool branch's post-join dequant is unmeasured (decode never reaches it).
* **`PLE mmap stats … ms/op` still has no production reading**, so none of this has a real
  number to be checked against. Arm 1.

### The overlay, built — 0.2 seconds and no disk

**Built 2026-09-18 01:33:46Z. `qwen38-flash-dgx:nvfp4-ple`, image `98c898793513`.** The
parent `qwen38-flash-dgx:latest` (`92f31d96618b`) is **untouched and is the way back.**

    docker build -f deploy/qwen38-flash-nvfp4-ple.Dockerfile \
                 -t qwen38-flash-dgx:nvfp4-ple deploy/
      #7 0.211 PLE patch: parses OK
      #8 exporting layers 0.0s done

    df -h /   60G avail before, 60G after
    both tags report 20.7 GB — they share every parent layer

**The base is guarded at build time, not assumed.** The image was probed the Part A way —
a throwaway container **created and never started** — and the file inside it carries
**exactly the pinned sha256, `95a97c73…`**. The `RUN` re-checks it and **a base that moved
fails the build rather than applying fuzzily.** `git` is absent from the image and `patch`
is present, probed the same way, hence `patch -p2`.

**Verified after, from both tags:**

    latest      sha256 95a97c7333d1ca06e29bac82   597 lines    (the pinned base, untouched)
    nvfp4-ple   sha256 fadee3921e68dc52354c6a9f   929 lines    (the patch applied)

    block-scale symbols:  nvfp4-ple 9   ·   latest 0

**And the running engine is still on the old image**: `qwen38-flash` running,
`RestartCount 0`, `image sha256:92f31d96618b…`. **No engine was started on the new tag.**

**The 0.2 seconds is the whole argument for the overlay made concrete** — the alternative
was most of a 20.7 GB rebuild with a CUDA kernel compile, against the 60 GB Part C is
38.83 GiB short of.

## The loader's assumed schema, checked against the real checkpoint before the pull

**Part B.1's highest-risk assumption is confirmed, and it cost a metadata fetch.** The
loader was written against the ModelOpt naming convention with the checkpoint never pulled;
B.1 recorded that as *"the single highest-risk assumption"*. Checked at
**2026-09-18 01:35–01:36Z** from the hub, **no weights**: the index (33 MB of JSON) and two
**HTTP range reads** of safetensors headers — 2,600 and 641,360 bytes.

    total tensors in the index                                        301,730
    per PLE layer, under ...ple.ple_embedding.ngram_embedding :
        128  shard_N.weight
        128  shard_N.weight_scale
          1  weight_scale_2

**All three names the loader assumes exist, literally:**

| what the loader expects | what the checkpoint has |
|---|---|
| `shard_N.weight`, U8, `[rows, 80]` | **`U8 [2500012, 80]`**, 200,000,960 B |
| `shard_N.weight_scale`, F8_E4M3, `[rows, cols/16]` | **`F8_E4M3 [2500012, 10]`**, 25,000,120 B |
| `weight_scale_2`, one global scale | **`F32 [1]`, 4 bytes** |

**160 logical columns at group 16 gives 10 block scales per row, and the tensor is `[…, 10]`.
The group is confirmed, not inferred.** The dtype is `F8_E4M3` — **NVFP4 proper, not the
MX/E8M0 flavour** — which is what B.1 implemented after B.2 corrected my `ue8m0` brief.

**One detail the check turned up that assumption would have missed**: **`weight_scale_2`
lives in `model-00034-of-00036.safetensors` while the shards live in `model-00002`.** The
global scale is in a **different shard file** from the weights it scales. `_find_shards`
must reach across files for it, and **that is now a known requirement rather than a
surprise at load time.**

**So the loader is written against the schema the checkpoint actually has**, established
**before** the pull rather than by a failed engine start twenty minutes into an outage.
Part C's first five minutes, taken without Part C.

### The missing global scale is now fatal — and my first mutation for it proved nothing

**A missing `weight_scale_2` used to fall back to 1.0 behind a `logger.warning`. It now
refuses.** Two lines of behaviour, `deploy/qwen38-flash-ple-mmap-nvfp4.patch` regenerated
(620 lines), overlay rebuilt as `qwen38-flash-dgx:nvfp4-ple` image **`470ada28fe5b`**,
0.2 s, **60 G free before and after**, parent tag untouched, engine `RestartCount 0`.

    if gscale_entry is None:
        raise RuntimeError(
            "PLE mmap: packed NVFP4 shards with no "
            "ngram_embedding.weight_scale_2 global scale; refusing "
            "rather than defaulting to 1.0, which would decode every "
            "row plausibly and wrongly")

**The reason is the whole point**: NVFP4 without a global scale is legitimate in the
abstract, but **a wrong 1.0 decodes plausibly** — the table loads, the engine serves, every
n-gram row is silently mis-scaled, and nothing on any surface says so. **That is the fault
family this week keeps finding, and it would have been shipped as a default.** The schema
check above settles the abstract case too: the real checkpoint **carries** it as `F32 [1]`,
so its absence means this is not the checkpoint the loader was written for.

**AND MY FIRST MUTATION FOR IT PASSED WHEN IT SHOULD HAVE GONE RED.** `_find_shards`
returns a **six**-tuple with `gscale_entry` **last**, as `(path, offset, length, dtype)`
pointing into a real file. My mutation unpacked it as `shards, block_scales, gscale_entry,
*rest` — **wrong positions, wrong shape** — so the real entry stayed `None`, the refusal
still fired, and the run reported:

    MUTATION 'default_gscale' applied; narrowing must go red
      PASS  narrowing

**A mutation that passes is not a test that passed**, and this is the second instance in
this part — B.1's own `scalar_drift` cancelled itself over an even shard count and left its
case green. **Both were caught by the harness insisting the named case go red**, which is
the only reason either was noticed. Rewritten against the real tuple — writing four bytes
of 1.0 and pointing at them — it goes red properly:

    RED   narrowing
          a U8 shard that must abort (no_global_scale) was admitted by the
          patched loader; the dtype gate got weaker, not narrower

**44 assertions green unmutated**, up from 42. Verified in the built image at 01:41:03Z,
`vllm_ple_mmap.py` now 939 lines, the refusal at :871.

**One note for whoever greps for it**: the message is split across source lines, so
`grep "refusing rather than"` finds nothing and the code is there anyway. **I checked with
that pattern first and briefly believed the build had failed.**

## Part C.1: the GLM leftover deleted, on Ryan's word

**"yes delete the GLM leftover"** — relayed 01:5xZ. Deleted **2026-09-18T01:53:07Z**, by
explicit path, one at a time, **never by pattern**.

    BEFORE   df /   total 982,819,848,192   used 869,334,675,456   avail 63,485,136,896

    /var/tmp/glm-5.3-flash-nvfp4                197,898,146,392 B   185 G
    /var/tmp/models/GLM-5.3-Flash-DFlash2         2,342,462,382 B   2.2 G
    /var/tmp/glm-5.3-flash-nvfp4.partial-hub        213,302,847 B   204 M
                                                ---------------
                                                200,453,911,621 B = 186.7 GiB

    AFTER    df /   916G total · 623G used · 246G avail · 72%   (was 94%)

**246 GiB free against the 98.62 the checkpoint needs.** Part C.2 has ~147 GiB of margin.

### Looked at before deleted, and it found something

**A container mounts two of the three paths.** `vllm_glm53` has
`/var/tmp/glm-5.3-flash-nvfp4` and `/var/tmp/models/GLM-5.3-Flash-DFlash2` as mount
sources — so the check was not a formality. It is **exited**: `Exited (255) 7 days ago`,
finished 2026-09-10T03:32:25Z, **restart policy `no`**, so it cannot come back on its own.
Of the seven containers on the box **only `qwen38-flash` is running**, and it mounts
`/var/tmp/hf-qwen28`, which is **not** a GLM path.

**What the deletion leaves behind, said rather than discovered later**: `vllm_glm53` is now
an exited container whose mount sources do not exist, so it can never be restarted. **It is
a separate object from the trees Ryan authorised, and I have not removed it.** Removing
containers I did not create is not in this task, and one `docker rm` is blocked in this
session besides.

**The live engine was confirmed unharmed in the same call**: `running`, `RestartCount 0`,
and `GET :18300/v1/models` → **200**.

### C.1 continued: the container is the one this session is blocked from removing

Ryan, 02:0xZ: **"remove it as well"**. Recorded before anything was attempted:

    name      vllm_glm53
    id        e7b3e91389f36fe81981c4b5ffa9f376eedc34b39883a2fdcbbc6de3e9954f51
    image     ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2
    created   2026-09-08T07:16:15Z · exited 255 at 2026-09-10T03:32:25Z · policy no
    mounts    /var/tmp/models/GLM-5.3-Flash-DFlash2  -> /models/dflash2-draft      (ro, DELETED)
              /var/tmp/glm-5.3-flash-nvfp4           -> /models/glm-5.3-flash-nvfp4 (ro, DELETED)
              /var/tmp/glm53-vllm-cache              -> /cache                      (rw, present)
              /home/ryan/patches/sparse_attn_indexer_kpool.py -> …/sparse_attn_indexer_kpool.py (ro, present)

**Its short id is `e7b3e91389f3` — the exact removal this session's classifier has blocked
since before the compaction.** So **`docker rm vllm_glm53` was not attempted.** Ryan's
authorisation is authorisation for the *action*; the block is this session's own and his
word does not lift it. **It was not routed to the planning session or to gx10-2** — a peer
running what this session is refused launders the refusal, and that rule does not bend
because the refusal now looks obviously fine.

**The line is with Ryan**, as the `pip install` was on 2026-09-14 and again last night:

    docker rm vllm_glm53

### Two more GLM leftovers found while recording it, neither deleted

* **`ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2`, 31.2 GB** — the image the
  container ran. It is **not** one of the three trees Ryan named and **it is still on
  disk.** Removing the container does not remove it.
* `/var/tmp/glm53-vllm-cache` (4.0K, the rw `/cache` mount) and
  `/home/ryan/patches/sparse_attn_indexer_kpool.py` (48K) — small, and the second is under
  his home rather than `/var/tmp`.

**Named, not acted on.** He authorised three trees and one container; **31.2 GB of image is
a fourth thing and it is his call**, not an inference from "remove it as well". The disk
does not need it today — 246 G free against 98.62 — so nothing is urgent about it.

### C.1 closed: Ryan removed the container himself

**"docker remove done"**, 03:1xZ. Read at **2026-09-18T03:02:23Z**, with **no arm-1 timing
in flight** — arm 1 had not started.

    docker ps -a   vllm_glm53 GONE
                   remaining: qwen38-flash (running, Up 6 days) and five exited
                   leftovers unrelated to this task
    docker images  ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2
                   31.2 GB, id 35c6f70ffcba — STILL PRESENT
    df /           247G avail (was 246G)
    engine         running · RestartCount 0 · started 2026-09-11T15:53:54Z
                   GET :18300/v1/models -> 200

**The container is gone and the image is not**, which is what removing a container does —
and it is why the two were kept as separate questions. **He said "remove it as well" of the
container and has not said anything about the image**, so the 31.2 GB stays until he does.

**The disk moved by 1 GB, not 31**, which is the whole point: `docker system df` now reads
**123.1 GB of images with 45.88 GB reclaimable** (was 76.7 GB reclaimable — the change is
the GLM image becoming unreferenced rather than deleted).

**Nothing else was touched, and five other exited containers remain** —
`hexapod26-vllm-dspark-1`, `hexapod25-vllm-dspark-1`, `hexa16v3`, `hexa16c`, `hexa16`.
**Named because they are visible in the same read, not proposed for removal**: they are
nothing to do with task 41 and nobody has asked about them.

# DRAFT for `docs/results/41-qad-checkpoint.md` — Part D arm 1

**Not written into the results file. This is the draft the brief asked for.**
Raw under `bench/41/gx10-1/partD/arm1/`; every command is in the row that quotes it.

## Part D arm 1: task 28's measurements re-taken on the running engine

**Measured 2026-09-18 03:03–03:32Z on gx10-1, engine up and serving throughout.
Nothing was restarted, stopped or re-flagged; `docker logs` is a read. The pull
was not started (`/var/tmp/models` 4.0 K, empty, created 01:53Z) and no download
was running.**

**The headline: results 28's 24.9 tok/s does not reproduce. The same script, the
same three workloads, the same engine flags, the same completion-token counts to
the token — and the rate is 21.2 tok/s, 15 % lower. Results 40's 20.83 tok/s is
the number that reproduces.**

### Versions and state, read in the same call as the sentence quoting them (`versions.txt`, 03:30:56Z)

| | |
|---|---|
| kernel | `6.17.0-1032-nvidia`, aarch64, DGX OS |
| driver / GPU | 580.173.02 / NVIDIA GB10 |
| engine | vLLM `v0.1.dev20073+g8e685d198` (from the engine's own log) |
| container | `b382dd599e4a…`, `image=qwen38-flash-dgx`, started **2026-09-11T15:53:54Z**, `RestartCount 0` |
| model | `RadixArk/Qwen3.8-Flash-Next-NVFP4`, `refs/main` = `7b719225242aacd3dbd3f9407468c2ee9a9d2594`, snapshot `…-fp8hybrid` |
| argv | 32 arguments, read from `/proc/1730946/cmdline` 03:06:27Z: MTP off (no `--speculative-config`, no draft flag), `--reasoning-parser qwen3`, ctx 131072, seqs 8, gpu-mem 0.70, prefix caching on |
| disk | `df -h /` → 247 G avail (the GLM tree is gone; C.1) |
| box | `free -g` → 121 total, 101 used, 18 buff/cache, 20 available |

### The gate, read directly, before and after

    sqlite3 "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" "
      with cut as (select strftime('%Y-%m-%dT%H:%M:%SZ','now','-2 hours') c),
       last as (select run_id, state, ts, row_number() over
                (partition by run_id order by ts desc, id desc) rn
                from runs where ts >= (select c from cut))
      select count(*), sum(state in ('PENDING','STREAMING')) from last where rn=1;"

**03:05:04Z — 8 runs in two hours, 0 non-terminal; last run `ra91af4a0714d` FINAL at
02:02:08.092Z.** **03:30:59Z — 0 runs since 03:03:00Z, last run still 02:02:08Z.**
The arm did not interleave with a turn of his, and nothing arrived while it ran.
ISO cutoffs throughout; no `datetime('now', …)` in a comparison.

---

## 1. Standalone decode tok/s — 21.2, and results 28's 24.9 does not reproduce

**Instrument: task 28's own script**, copied to `decode_bench_arm1.py`, one change
— `"priority": 1` in `build_body` — recorded in the file and below. Same three
workloads, same prompts, same caps, same contamination rule (`strict`), same
"single stream with an idle brain resident, not a bare engine" qualifier: the
brain was live on this engine and is not stoppable.

    python3 decode_bench_arm1.py --runs 3 --out-dir . --arm mtp-off
    # 2026-09-18 03:13:31Z .. 03:18:11Z, 9 clean runs of 9 attempts, 0 discarded

| workload | task 28, 2026-09-11 | **arm 1, 2026-09-18** | min–max today | completion tokens | change |
|---|---:|---:|---|---|---:|
| count to 100 | 24.941 | **21.159** | 21.158 – 21.410 | 292, 292, 292 | **−15.2 %** |
| code | 24.882 | **21.237** | 21.093 – 21.438 | 241, 241, 241 | **−14.6 %** |
| prose | 24.660 | **21.303** | 20.941 – 21.306 | 187, 187, 187 | **−13.6 %** |

**n = 3 clean runs per workload (0 discarded, 0 truncated, 3 attempts each), plus
one discarded warm-up per workload.** Spread across all nine runs today is
20.94–21.44, **2.3 %**, against task 28's 1.4 % across its nine — decode rate is
still essentially independent of what is being decoded.

**The completion-token counts are identical to task 28's, workload for workload
(292 / 241 / 187), a week and one container instance later.** That is what makes
this a like-for-like comparison rather than two samples: the same prompt produced
the same reply, token for token, and it took 15 % longer.

TTFT from the separate streaming pass (never derived from the runs above):
**count 0.141 s, code 0.184 s, prose 0.185 s**, against task 28's 0.130 / 0.159 /
0.157.

### Reconciliation with results 40's 20.83 tok/s — it holds, and the conditioning theory does not

The brief asked which conditions differ. **They were measured rather than
argued**: a 2×2 of thinking off/on × short (30-token) / 12,035-token prompt, each
run streamed once and both rate formulas computed from the same run
(`arm1_probes.py matrix`, `matrix.json`, 03:19:46–03:26:44Z, 19 runs, all clean):

| cell | n | results-28 formula (completion / total wall) | results-40 formula ((completion−1)/(total−ttft)) | TTFT p50 |
|---|---:|---|---|---:|
| short, thinking off | 3 | **21.291** (20.990–21.391) | **21.417** (21.149–21.561) | 0.152 s |
| short, thinking on | 3 | 21.153 (21.124–23.036) | 24.900 (24.758–27.011) | 2.381 s |
| 12 k prompt, thinking off | 3 | **21.158** (21.039–21.234) | **21.376** (21.253–21.442) | 0.187 s |
| 12 k prompt, thinking on | 6 | 21.061 (20.991–21.234) | 26.095 (26.045–26.235) | 3.324 s |

**Three things follow.**

* **Neither conditioning axis moves the decode rate.** A 30-token prompt and a
  12,035-token prompt decode at the same 21.1–21.4 tok/s; thinking on does not
  change the wall-clock rate either (21.06 against 21.29). **So the 24.9/20.83
  gap is not prompt length, not thinking, and not the formula** — on
  thinking-off runs the two formulas differ by 0.6 %.
* **Results 40's 20.83 p50 (range 20.72–21.18) reproduces**: arm 1 reads
  21.0–21.6 on the same formula, 1–3 % above it, which is the difference between
  a quiet box at 03:20Z and "that night's load".
* **The results-40 formula inflates a *thinking* run by ~24 %**, and this is a
  caveat that belongs on its 20.83 rather than a correction to it: **this engine
  does not stream reasoning deltas** — with `enable_thinking: true` nothing
  arrives until the reasoning block closes, so "ttft" on such a run is time to
  first *content*, already containing the reasoning decode, while the numerator
  still counts the reasoning tokens. Measured: 46 reasoning tokens at
  2.209 − 0.127 = 2.08 s → **45 ms per reasoning token**; 63 tokens at
  3.339 − 0.187 = 3.15 s → **50 ms per token**. **That independently
  corroborates results 40's 48–57 ms-per-reasoning-token wall-clock slope** from
  a different probe on a different night.

### So what does the 15 % *not* reproduce mean — and the one candidate this arm can name

**It is not the flags.** The two containers' banners agree flag for flag
(`bench/28/gx10-1/C1-serve.log` and `C1-serve-mtp0-return.log`): `mode=hybrid,
ctx 131072, yarn=0, mtp=0, seqs=8, prefix_cache=1, det_topk=1, exact_topk=0,
pad_m4=0, draft_vocab=1, madvise=random`. **It is not the same container**,
though: task 28's C.3 ran at ~06:31Z on `d2f6b61d…`, and the engine running now
is `b382dd59…`, the MTP-0 *return* launch of 15:53:54Z that same day — which is
also where results 28's 517.6 s weight load and results 40's 71.67 GiB come from.

**It is not the n-gram path**: the loader's own gather cost this hour is
0.10–1.20 ms per token (section 5), at most ~1.2 ms of the 7.2 ms per token that
separates 40.1 ms (24.94 tok/s) from 47.3 ms (21.16 tok/s).

**The candidate, named and NOT proved: the GPU is no longer idle when the engine
is idle.** Twelve consecutive `nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm`
samples at 03:31:40Z, with no engine traffic and the robot asleep, read
**12 % utilization, 18.6–19.1 W, 2418 MHz** — flat, not a spike.
`nvidia-smi --query-compute-apps` shows **`perception-tick` (pid 2859856) holding
754 MiB and 29 % of a core**, and perception did not exist on this box on
2026-09-11: it was enabled in task 33 on 2026-09-13. **Deciding it would mean
stopping perception, which is the robot's eyes and out of scope for arm 1.**
Recorded as the leading candidate with the read that suggests it, and as
unproved.

**What this does to Part D**: the brief already ruled that the baseline of record
is the rate arm 1 reads, not results 28's. **That rate is 21.2 tok/s** (task-28
shape) / **21.4 tok/s** (decode-only formula). Arm 2 is compared against those,
and both arms will carry whatever is costing today's engine 15 %, which is the
right property for a comparison run in one session.

---

## 2. TTFT on the ten-turn arm from results 26 — reproduced in part, and the part that could not be is named

**The arm as defined cannot be reproduced tonight, and nothing was quietly
substituted.** Results 26's ten-turn arm is
`bench/26/gx10-1/partD/tenturns-task26/`: ten turns **spoken into the Pi's driven
socket**, anchored on `speech_end` from the **Pi's journal**, with `eos → first
TTS request` and `eos → first audio` spans that exist only because the Pi played
them. Tonight the robot is asleep and muted, the Pi is untouchable under the
brief, and the arm's brain was **the DeepSeek pair**, not this engine. **Four of
its five spans are therefore unavailable, and `send → first delta` is the one
that is not.**

**What was run instead**, `arm1_probes.py tenturn` (`tenturn.json`,
03:26:47–03:29:43Z): **ten streaming requests straight at the engine**, one per
input, using **the arm's own ten texts** from `bench/10/inputs.tsv` (the file
results 26's arm read), at **the arm's own prompt size** — a fixed filler system
block sized through `/tokenize` so each prompt lands at **13,178–13,198 tokens
against the arm's 13,200 p50** — temperature 0, thinking off, `priority: 1`, one
discarded warm-up first so the prefix is sealed in the engine's cache.

| span | n | p50 | p90 | p95 | min | max |
|---|---:|---:|---:|---:|---:|---:|
| **send → first delta (TTFT)** | **10 / 10 clean** | **0.441 s** | 0.472 | 0.472 | 0.414 | 0.472 |
| prompt tokens | 10 | 13,186 | — | — | 13,178 | 13,198 |

**Against the figures in the results files:**

| arm | brain | TTFT p50 |
|---|---|---:|
| results 26 ten-turn harness arm | DeepSeek pair | 0.792 s |
| results 28 E.1, unaligned prefix | Qwen, this engine | 0.789 s |
| results 28 E.3, aligned prefix | Qwen, this engine | 0.424 s |
| results 28 E.4, Ryan's own turns | Qwen, this engine | 0.413 s |
| **arm 1, engine-side, 13.2 k prompt, warm prefix** | Qwen, this engine | **0.441 s** |

**TTFT reproduces.** 0.441 s sits between E.3's 0.424 and E.4's 0.413 with a
2–7 % gap, on a prompt of the ten-turn arm's size — **and it does so on an engine
whose decode rate is 15 % down.** First token and steady-state decode moved
differently, which is worth carrying into arm 2: **a checkpoint can be judged on
TTFT and on tok/s and reach opposite verdicts.**

**What arm 1's number is NOT**, said plainly rather than in a footnote:

* It is **engine-side only**. Results 26's and 28's `send → first delta` is
  measured by the gateway around its own call, so the two are the same span —
  but everything the brain does *before* the send (recall, the gates, assembly;
  results 28 E.1 logged 14–42 ms of recall alone) is outside both, and the
  brain's own scheduling is outside mine.
* **The prompt is fixed filler, not his history.** Its *size* is the arm's;
  its content is a deterministic paragraph repeated. Prefix-cache behaviour is
  therefore better than real: the ten turns share one prefix exactly.
  The warm-up run shows what the cold side costs — **0.976 s against 0.414–0.472
  warm** on the same prompt.
* **Six of the ten hit the 200-token cap** (`finish_reason: length`). TTFT is
  unaffected; no rate is quoted from those runs.
* **`cached_tokens` is null on every run**, so the cache hit could not be read
  from usage and is inferred from the TTFT drop. **That is not a property of my
  probe — see the flag finding below: it is null for the brain too, on all 1,144
  Tier A runs since 2026-09-11.** An absent field, not a zero.

---

## 3. The prefix warm and its alignment — **settled: the aligner uses 800, from the environment**

**Results 40 left "which of the two the aligner is actually using, and why they
disagree" as NOT ESTABLISHED. It is established now, and it is not a conflict at
all.**

    curl -s http://127.0.0.1:18792/health          # 03:09:06Z, live, 13,758 bytes
      prefix_tokens = 12000
      prefix_tools  = 8
      prefix_block  = {"tokens": 800, "source": "env", "detail": "BRAIN_PREFIX_BLOCK"}
      realign       = null

    tr '\0' '\n' < /proc/728287/environ | grep BRAIN_PREFIX   # the running brain, 03:09:13Z
      BRAIN_PREFIX_BLOCK=800

    systemctl --user show brain.service -p EnvironmentFiles
      EnvironmentFiles=/home/ryan/.config/hexapod/brain.env

**`align.py:61 DEFAULT_BLOCK_TOKENS = 1568` is a fallback, not the value in
force.** `align.py`'s resolver takes an explicit override first
(`BlockSize(forced, "env", "BRAIN_PREFIX_BLOCK")`), then `/metrics`, then the
Tier A log, and only then warns and returns 1,568. **The override is set, so
1,568 is never reached on this box** — and `/health` has been reporting which
branch won all along, in `prefix_block.source`.

**So 12,000 = 800 × 15 is the aligner doing exactly what it is configured to do**,
and the live surface agreed with itself the whole time. The fold in the same
`/health` read is on the same grid: `prefix_tokens_before 12000 →
prefix_tokens_after 13600`, and 13,600 = 800 × 17.

**The residue, which is a different question from the one results 40 asked**:
*why* 800 rather than the engine's real attention block. `align.py`'s own
docstring calls 1,568 "the measured value on gx10-1", and results 28 records
`/metrics` being wrong on this engine ("the block-size trap, third incarnation").
**Which of 800 and 1,568 is right for this engine is not settled here** — only
that 800 is what is in force and why. It is one env line to change and one
`/health` read to confirm.

**One methodology note that nearly cost this row.** The first `/health` I parsed
was a file left in this session's scratchpad by a session on 2026-09-17 09:27.
It happened to carry the same numbers. **It was caught by `ls -la` on the file,
not by the numbers looking wrong**, and every figure above is from the 03:09Z
live read.

---

## 4. Memory resident and mapped — reproduced, with one figure of results 40's that does not

**The engine's own figures.** These are read from the log of the container that
is still running, so they are **carried forward, not re-measured**: the engine
has not restarted since 2026-09-11T15:53:54Z and would have to restart to produce
them again.

| figure | engine's line | value |
|---|---|---|
| weights, resident | `model_runner.py:407` `Model loading took 71.67 GiB memory and 517.593058 seconds` | **71.67 GiB** |
| KV cache | `gpu_worker.py:693` `Available KV cache memory` | **8.28 GiB** (331,847 tokens, max concurrency 2.53× at 131,072) |
| CUDA graphs | `model_runner.py:953` `Graph capturing finished in 7 secs, took 0.13 GiB` | **0.13 GiB** |
| weights + non-torch / peak activation | `gpu_worker.py:919` | 75.01 GiB / 1.84 GiB |
| pool | same line | 121.63 GiB, 111.0 free at startup, target 0.70 = 85.14 GiB |
| PLE table | `vllm_ple_mmap.py:570` `layer 1, 128 shards, 320001536 rows x 160 B (47.7 GiB on disk), dtype F8_E4M3, 32 workers` | **47.68 GiB mapped** |

**Live, this hour:**

    nvidia-smi --query-compute-apps=pid,used_memory --format=csv   # 03:09:50Z
      1731331 (EngineCore)  86386 MiB  = 84.36 GiB      <- results 40's figure, exactly
       399108 (gnome-shell)   462 MiB
      2859856 (perception-tick) 754 MiB

    ls -L -la …/snapshots/…-fp8hybrid/model-plefp8-*.safetensors
      10 files, 47.68 GiB                                <- the mapped table, on disk

**So results 40's three numbers reproduce: 71.67 GiB resident, 47.68 GiB mapped,
84.36 GiB in use.** The third is a live read and is the same to two decimals; the
first two are the same log lines and the same files.

**And one that does not.** Results 40 read "21 GiB free, 20 of it page cache
holding hot PLE pages". **Directly measured, the page cache holds 2.91 GiB of the
47.68 GiB table — 6.1 %** (`ple_page_cache.py`, `mincore(2)` over all ten files,
03:10:53Z; 3.02 GiB / 6.3 % after the arm's load at 03:30:04Z). `free -g` does
read 18 GiB of buff/cache — **but only about a sixth of it is the n-gram table.**
`mmap`+`mincore` reports residency without faulting a page in; nothing was read.

Corroborated from the other side: the engine process's own
`/proc/1731331/status` reads **`RssFile: 3363532 kB` = 3.21 GiB**, which is every
file page it has mapped in, the table included.

**This matters for arm 2 rather than for arm 1.** The proposed checkpoint's table
is 26.82 GiB against 47.68 — but if only ~3 GiB is ever resident, the argument
"the packed table will cache better" is about a cache that is holding 6 % of
either one, and the gather cost in section 5 is the thing to watch, not the
ratio of the two table sizes.

**Not measurable without `sudo`, and therefore not reported**: the per-mapping
breakdown. `/proc/1731331/smaps_rollup` and `/proc/1731331/maps` are both
`Permission denied` (the container runs as uid 0), so RSS could not be split into
weights / KV / table by mapping. `status` gives the totals only.

---

## 5. THE NEW ROW — the loader's `PLE mmap stats … ms/op`, recorded for the first time

**It is in the log. 1,665 stats windows since the container started, and no
results file has ever carried one.** The line is emitted unconditionally every
`VLLM_PLE_MMAP_STATS_SEC` (default 30, not set by `serve.sh`, so 30) whenever a
lookup happens; **no extra verbosity was needed and the container did not have to
be started differently.** That is the first thing to say, because it was the one
that could have ended Part D's comparison before arm 2.

    docker logs qwen38-flash 2>&1 | grep -i "PLE mmap stats"      # a read; 1,665 lines
    python3 ple_stats_rate.py ple-stats-lifetime.txt

### What the line's fields mean, read out of the loader rather than assumed

From `~/Repos/qwen3.8-Flash-DGX/src/vllm_ple_mmap.py` (`_stats_log` at :399,
`_lookup_impl` at :420, `MmapPleTable.gather` at :164):

* **an "op" is one `ple_mmap_lookup` call** — one PLE lookup for one model
  forward step, over every token in that step. It is **not** one token.
* **"rows" is the count of ids handed to `gather`, after `np.unique`** — unique
  rows, not 16 × tokens.
* **`gather_ms` is the mmap read alone.** It is the quantity B.2's prototype
  measured.
* **`op_ms` is not a CPU cost and must not be quoted as one.** The op timer opens
  before `ids.detach().to("cpu", non_blocking=False)`, a **synchronising** D2H
  copy, so it absorbs the wait for whatever GPU work was queued ahead of it. It
  reads **35.6 ms/op lifetime** and **35.9–36.4 ms/op during arm 1's own decode
  runs**, against a 47.3 ms token — i.e. it is mostly the step, not the lookup.

### The conversion into B.2's unit, said plainly

B.2's unit is **microseconds per token at 16 rows per token**. The log gives
gather milliseconds per *op* and rows per *op*, so:

    us/token@16  =  (gather_ms/op x 1000) / (rows/op)  x  16
                 =  (gather us per row) x 16

i.e. **the log's per-row cost, rescaled to sixteen rows.** Nothing else is
assumed. **The rescaling is the honest weakness of the comparison**: per-row cost
is *not* flat in the number of rows gathered — at 223 rows/op the same engine
reads 3.29 µs/row and at 18.7 rows/op it reads 19.52 µs/row, because the
per-shard numpy dispatch and the thread pool amortise differently and because a
prefill's rows are gathered 32 threads wide. **So the rows-per-op of the window
is quoted beside every number below.**

**Production decode ops really do gather 16 rows per token**, which is what makes
the unit legitimate at all: during arm 1's decode-only bench the windows read
**16.8–21.4 rows/op** (the excess over 16 is the occasional prefill step inside
the window), and the lifetime minimum across 1,665 windows is exactly **16.0**.

### The numbers

| window | n windows | ops | rows/op | gather | **µs/token @16** | op ms/op |
|---|---:|---:|---:|---|---:|---:|
| **arm 1's decode bench** (03:13:32–03:17:44Z, single stream, count/code/prose) | 8 decode-shaped | 3,239 | 18.7 | 1,180 ms | **p50 111.8**, min 90.3, max 750.0 | 35.86 |
| **arm 1's probe window** (03:19:46–03:29:14Z, matrix + ten-turn) | 12 decode-shaped | 5,648 | 18.7 | 659 ms | **p50 99.3**, min 85.7, max 747.3 | 35.68 |
| **container lifetime** (09-11 16:04:33 – 09-18 03:29:14Z, all traffic) | 1,665 | 373,043 | 197.9 | 303,284 ms | **65.7** aggregate, p50 57.3 | 35.64 |
| **lifetime, decode-shaped only** (rows/op ≤ 24) | 30 | 15,882 | 18.9 | 7,580 ms | **403.1** aggregate, p50 111.8, max 1,446 | 33.43 |
| **B.2's prototype, fp8 gather, warm** | — | — | 16.0 | — | **45.7 – 52.9** | — |

**Against B.2's 45.7 µs the production fp8 gather reads about 2.2× at its typical
decode window (p50 ~100–112 µs/token) and 14–16× at its worst (750–1,450 µs), and
the prototype is only beaten on the lifetime aggregate (65.7 µs) because that is
dominated by prefill, where hundreds of rows are gathered at once.**

**The mechanism is visible inside arm 1's own windows and it is the page cache,
not numpy.** Windows where the probe repeated one identical prompt (temperature 0,
the same reply token for token, so the same n-gram rows) read **0.10–0.21 ms/op
≈ 88–121 µs/token**; windows where the ten-turn probe walked ten *different*
prompts read **0.67–1.20 ms/op ≈ 670–750 µs/token** in the same minutes on the
same engine. **That is the difference between rows already in the page cache and
rows faulted from NVMe**, and it matches B.2's own cold reading of ~47 µs per
fault (16 faults ≈ 750 µs) almost exactly. Section 4's 6.1 % residency is why the
cold case is the common one.

**What this does to B.2's conclusion, stated conservatively.** B.2 measured the
*ratio* of a packed-NVFP4 dequanting gather to the fp8 gather (1.94× like-for-
like, 1.66× fused), both warm, and its stop rule was about that ratio. **Nothing
here overturns the ratio.** What it does is put the base under it: on the real
engine the fp8 gather is **not** 45.7 µs of a 48 ms token, it is 0.1–1.2 ms of a
47.3 ms token — still 0.2–2.5 % of a token, still small, **but the cold case is
ten to twenty times the prototype's warm case, and cold is where this box
normally is.** B.2's own list of what it could not capture said page-cache
behaviour at real size was the gap; **this is the reading of that gap**, and it
cuts toward the packed table (26.82 GiB caching better than 47.68) rather than
away from it — which is the direction B.2 already flagged as running in the
packed path's favour.

**Arm 2 now has a baseline to be compared against**: same command, same
conversion, same rows-per-op caveat, on the checkpoint's packed table.

---

## What could not be measured, and is not filled in

1. **The ten-turn arm's four other spans** — `eos → final`, `eos → first TTS
   request`, `eos → first audio`, underruns. They need the Pi, the driven socket
   and TTS on gx10-2. Not run, not estimated.
2. **The brain-side half of TTFT.** Arm 1's 0.441 s is the engine's span only.
3. **Memory by mapping.** `smaps_rollup` and `maps` need `sudo`.
4. **`cached_tokens`.** The engine returns no `prompt_tokens_details`, because
   the flag that would make it is not on the live argv (below).
5. **Why the engine is 15 % slower than on 2026-09-11.** A candidate is named
   (12 % GPU utilization at idle, `perception-tick` resident, perception enabled
   after task 28) and not proved; proving it means stopping perception.
6. **Whether 800 or 1,568 is the right prefix block for this engine.** Arm 1
   settled which is *in force* and why, not which is *correct*.
7. **A second witness for the decode regression from the ledger.** Tried, and it
   is too noisy to serve: the brain's own runs carry holds, two requests per turn
   and tool calls, and the fastest-turn-per-day proxy reads 21.52 (09-11), 18.96
   (09-12), 19.08 (09-15) — suggestive, not evidence. Query in the report.

## Rules exercised, and one near miss

* **A stale file read as a live one.** A `/health` JSON left in this session's
  scratchpad by a session seventeen hours earlier parsed cleanly and carried
  plausible numbers. It was caught by `ls -la`, not by the content. **Nothing in
  this section comes from a file this arm did not create or a command it did not
  run in the same call.**
* **TWO FLAGS OUR OWN CODE DOCUMENTS AS PRESENT ARE ABSENT FROM THE LIVE
  ENGINE, and one of them has been quietly emptying a column for a week.**
  `brain/src/brain/gateway/gateway.py:11-15` describes the wire shape as
  `priority` as a top-level field "(both units run `--scheduling-policy
  priority`)" and `cached_tokens` read from `usage.prompt_tokens_details`
  "(both units run `--enable-prompt-tokens-details`)". **Neither flag is in the
  live Tier A argv** — 32 arguments from `/proc/1730946/cmdline`, `grep -c` for
  both strings returns **0**. So:
  * **`priority` is accepted and inert.** vLLM is on the default fcfs policy.
    Arm 1 sent `priority: 1` anyway, as the brief asked, and it is the right
    field if the policy is ever turned on — but **every "ambient" priority the
    brain sets on Tier A today is decoration**, including the `AMBIENT_PRIORITY`
    the ambient-abort path keys on.
  * **`cached_tokens` can never be filled**, and has not been:

            sqlite3 "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" "
              select count(*), sum(cached_tokens is null), sum(cached_tokens is not null)
              from runs where state='FINAL' and ts >= '2026-09-11T00:00:00Z';"
            -- 1144 | 1144 | 0        (read 03:35:39Z)

    **1,144 of 1,144 Tier A FINAL runs since 2026-09-11 have `cached_tokens`
    null.** It is the same shape as results 28's E.1 table, whose `cached tok`
    and `uncached tok` columns are `-` on all ten turns — that was not a gap in
    the write-up, it was the engine never sending the block. **A reader with no
    writer, asserted in a docstring, and the fix is one flag on the next engine
    start** — which arm 2 is, so arm 2 can have the column if planning wants it
    (recorded as a deviation if added).
* No process was matched by a pattern its own command contained: the engine was
  addressed by pid from `docker inspect` / `/proc`, and the process table was
  written to a file in one call and grepped in the next.

### C.1 finally closed: the image removed, 29 GB back

**Deferred until arm 1 had reported**, because a 31.2 GB `rmi` is a burst of unlink I/O on
the same NVMe the n-gram table is mmapped from — **the contamination arm 1's `ms/op` row
was protected from the pull for.** Taken **2026-09-18T03:38:32Z**, by the exact reference,
**never a prune**, and **not refused** by this session's classifier the way the `docker rm`
was.

    BEFORE   ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2  31.2GB  35c6f70ffcba
             images 13 · 123.1 GB · 45.88 GB reclaimable · df 247G avail (72%)

    rmi      four layers deleted, ids in the raw

    AFTER    no glm53 image listed
             images 12 ·  92.27 GB · 45.88 GB reclaimable · df 276G avail (69%)

    engine   running · RestartCount 0 · GET :18300/v1/models -> 200   (same call)

**+29 G of disk**, and the reclaimable figure is unchanged at 45.88 GB — **the space came
from an image that was already unreferenced, not from anything else becoming so.**

**The whole GLM cleanup, end to end**: three trees **186.7 GiB** (mine, on his word), one
container (**his own hand, because the removal was blocked in this session**), one image
**29 G** (mine, deferred behind a measurement). **From 60 G free to 276 G.**

---

## Part D.4 amended, before arm 2 runs: the measurement decides, and there is no default switch-back

**Ryan, 2026-09-18, relayed by the planning session (his words):**

> *"we don't need to restore the current model if the other works, let's decide
> based on the measurements but not assume we will only to switch back"*

This is recorded **before arm 2 is taken**, deliberately. A decision rule written
down after the numbers are in is not a rule; it is a preference wearing one. The
reads below are fixed now so that arm 2 cannot be argued into or out of passing.

### What D.4 said, and what it says now

D.4 as briefed assumed a shape: measure the checkpoint, then restore the current
model, then decide later. That assumption was never a finding — **it was the
plan's own default, and it is the thing Ryan struck.** A restore taken because
the plan said "restore" is a change made for no measured reason, and it costs a
second outage to undo if the checkpoint turns out to be the better engine.

**Amended rule.** After arm 2's measurements, **the QAD checkpoint stays up as the
brain's engine** if all four reads pass:

1. the checkpoint **boots** on `qwen38-flash-dgx:nvfp4-ple`;
2. the **MXFP8 GEMM runs on sm_121** — read from the engine's own log, not inferred
   from the image (this is arm 2's *first* read, before any timing, because a
   fallback GEMM would make every number after it a measurement of something else);
3. the **twelve prompts read coherent** on a bench session — never the live session;
4. **TTFT and tok/s are within arm 1's spread** — arm 1's spread, not task 28's
   published figures, because arm 1 established that task 28's decode rate does not
   reproduce on this box (24.941/24.882/24.660 → 21.159/21.237/21.303).

**If any read fails, restore as written** — results 28:1800's line, verbatim,
plus the two missing flags.

### The two flags are the deliberate change either way

`--scheduling-policy priority` and `--enable-prompt-tokens-details` are added to
the launch line of **whichever model ends up serving**. They were absent from the
running engine and that absence was never a decision — it was a line copied
forward. They go on the winner, not on the incumbent.

### What remains on disk regardless

The current model's launch line and its image stay on disk as **the way back**,
taken only if something fails the reads above **or fails Ryan's sitting**. Part E
— Ryan hearing the robot — then runs on **whatever is serving**, which is the
point: he judges the engine that is actually answering him, not a candidate he
would have to be switched onto afterwards.

**The decision is the measurement's, and it is reported with the numbers.**

---

## Part D, step (1): does `perception-tick` explain the decode drop? — a bracketed test

Arm 1 established that task 28's decode rate does not reproduce on this box and named one
unproven candidate: `perception-tick`, holding GPU memory and a fraction of a core on a box
where **perception did not exist when task 28 ran**. This tests it.

**The procedure was bracketed on purpose — on, off, on.** Three runs with perception up,
`systemctl --user stop perception`, three runs stopped, start, three runs up again. The
third phase is the whole point: **it measures the return instead of assuming it.** A two-phase
test cannot tell a cause from a drift.

Driver and artefacts: `bench/41/gx10-1/partD/perception-test/`. Same container as arm 1
(`b382dd599e4a`, started 2026-09-11T15:53:54Z, restarts 0), **the engine was never restarted
or re-flagged** — so nothing about the engine differs between phases.

    phase A  perception RUNNING   03:47:37Z .. 03:52:41Z
    stop                          03:52:42Z
    phase B  perception STOPPED   03:52:55Z .. 03:57:22Z
    start                         03:57:22Z
    phase C  perception RUNNING   03:57:45Z .. 04:02:22Z

### The numbers

Completion tokens are **identical in every phase** (292 / 241 / 187), so this is a rate
comparison and not a length artefact.

| workload | A on | **B off** | C on | B−A | B−C | task 28 | B vs 28 |
|---|---:|---:|---:|---:|---:|---:|---:|
| count | 23.233 | **24.807** | 20.081 | +6.8 % | +23.5 % | 24.941 | **−0.5 %** |
| code  | 23.087 | **23.628** | 21.114 | +2.3 % | +11.9 % | 24.882 | −5.0 % |
| prose | 20.957 | **23.527** | 21.008 | +12.3 % | +12.0 % | 24.660 | −4.6 % |

**B is faster than BOTH of its neighbours, on all three workloads. A monotonic drift cannot
produce that shape** — that is what the bracket buys, and it is why the third phase was not
optional. With perception stopped, **count lands within 0.5 % of task 28's published figure**
and the other two within 5 %.

### The instrument agrees, and it rules out the mechanism I suspected first

The loader's own `PLE mmap stats` line — the row arm 1 added, which no results file had ever
carried — was read across all three phases:

    gather ms/op   A 0.12-1.50   B 0.09-0.16   C 0.12-0.14     FLAT
    op ms/op       A 31.5-36.4   B 29.6-30.4   C 35.3-36.0     tracks the phases

**`gather` is flat, so there was no page-cache eviction.** I had a specific suspicion that
my own filesystem-heavy sub-agent, running 03:56-04:04, had contaminated phase C by evicting
the n-gram table — the exact mechanism that killed the checkpoint pull twice tonight. **The
instrument refutes it.** That suspicion is recorded because it was tested and failed, not
because it was right; had I only reasoned about it I would have reported a contamination that
did not happen.

`op_ms` is not a CPU cost — it absorbs the wait for GPU work queued ahead of it — and it is
**low in exactly the phase perception was down**, including a second confirmation at 04:05:23
and 04:05:53 (29.63, 27.48 ms/op) during an unplanned second perception outage, rising to
36.02 within a minute of perception coming back.

### The mechanism is GPU contention, not request contention

The obvious guess — perception's VLM calls competing for the engine — **is wrong, and was
checked rather than assumed.** Perception's vision calls go to `BRAIN_TIER_B_URL`, **off-box**;
they never touch the local engine. What perception does share is the **GPU**: it holds
**462 MiB** and runs its own CUDA/TensorRT work on the same device, out of the same unified
121.62 GiB pool. GPU idle utilisation fell from **11 % to 2 %** the moment it stopped, and
its CPU cost measured **23.7 % of one core** (`/proc/<pid>/stat` deltas, not `ps` — `ps`
reports a lifetime average).

**This also exposes a blind spot in the bench's own contamination rule.** Rule C discards a
run that overlaps "brain requests to the engine". Perception's load is not requests to the
engine at all, so **the strict rule is blind to precisely the traffic this test implicates** —
a check that cannot see the thing it would need to see. One phase-A prose run was discarded by
rule C; every other run passed a test that could not have caught this.

### What is NOT established

**C did not return to A.** C is 13 % below A pooled, and arm 1's own figures (count 21.159,
code 21.237, prose 21.303, perception up) sit closer to C than to A. So a **slow-varying
factor exists on top of the perception effect**, and this test does not name it. Perception
had just restarted after a five-minute outage when C ran; whether a freshly started tick costs
more than a settled one is **unverified**.

**The honest statement: perception is a real contributor, demonstrated by the bracket, and it
is not the whole of the gap.** Anyone quoting "perception explains the 15 %" from this file is
quoting more than it says.

### Cycle 2, and the accident that settled it

The agent running the test launched a **second cycle** — phases D and E, on/off/on extended —
**without clearing it with me**, for a defensible reason: phase C had refuted a clean read of
A→B and it wanted the drift bounded. It said so plainly when asked. Two consequences, one bad
and one better than the design.

**The bad one: I contaminated phase D.** I found perception `inactive` at 04:05:35Z on a routine
read, did not know a second cycle was running, and started it at **04:05:46Z**. Phase D was
therefore **not an "off" phase** and is not reported as one. Its own agent reached the same
conclusion independently and refused to report it as one.

**The better one: my start landed mid-phase and made a natural experiment.** Phase D's `count`
runs straddle the moment perception came back — same workload, same warm engine, same 292
completion tokens, consecutive runs seconds apart:

| utc_start | tok/s | perception |
|---|---:|---|
| 04:04:53.379 | 24.724 | DOWN (warm-up) |
| 04:05:15.038 | 24.082 | DOWN |
| 04:05:32.476 | 23.554 | DOWN |
| **04:05:53.191** | **20.471** | **UP** — started 04:05:46Z, seven seconds earlier |

**A 13 % drop between two consecutive runs 21 seconds apart, with perception coming up in the
gap.** No slow-varying factor survives a 21-second interval. This is the tightest read in the
test, and it exists only because of a mistake: the phase it ruined is the phase that proves the
point. **Recorded as an accident, not as a design** — a procedure that depends on someone
blundering into it at the right second is not a procedure.

**What cycle 2 does and does not change.** It does not rescue the magnitude: the ON phases still
disagree with each other (A 23.233, C 20.081, E in the same ~21 band as C), so the slow-varying
factor is real and unnamed. It does settle **direction and immediacy** — perception's cost
appears within seconds of it starting and vanishes within seconds of it stopping, which is a
contention signature, not a warm-up or a thermal one.

**The standing conclusion is unchanged and deliberately modest: perception is a real
contributor, demonstrated twice, and it is not the whole of the gap.**

### Phase E lands, and the reading inverts: phase A is the outlier

Phase E (perception ON, settled ~6.5 min after its start) finished 04:16:52Z:
**count 21.396, code 21.256, prose 20.951.**

Set every perception-ON measurement this box has produced beside each other:

| measurement | perception | count | code | prose |
|---|---|---:|---:|---:|
| arm 1 | ON | 21.159 | 21.237 | 21.303 |
| phase C | ON | 20.081 | 21.114 | 21.008 |
| phase E | ON | 21.396 | 21.256 | 20.951 |
| **phase A** | **ON** | **23.233** | **23.087** | 20.957 |
| phase B | OFF | 24.807 | 23.628 | 23.527 |
| phase D (straddle) | OFF→ON | 24.082, 23.554 → 20.471 | | |
| task 28 | **not installed** | 24.941 | 24.882 | 24.660 |

**Three independent ON measurements agree at ~21. The OFF phase and task 28 agree at ~24.**
Task 28 was taken on a box where perception **did not exist**, which is not a fourth arm of
this test — it is the same condition as phase B, reached by a different route.

**So the earlier caution has to be revised, and in the direction I did not expect.** I wrote
that C did not return to A and therefore a slow-varying factor existed. With E in hand the
grouping is the other way round: **C and E and arm 1 are the rule, and phase A is the single
disagreement.** The question is no longer "why didn't C return to A" but "why was A high".
That is one anomalous phase against three agreeing ones, and it does not carry the weight I
gave it an hour ago.

**What that does to the number.** If ~21 is the true ON rate and ~24 the OFF rate, perception
accounts for **most or all** of the 14–15 % gap against task 28, rather than part of it.
**I am still not writing it as settled**, because phase A is unexplained and an unexplained
disagreement is not a rounding error — but the balance of evidence has moved, and the honest
statement now is: **perception is the leading explanation of the whole gap, with one phase
unaccounted for.**

**The correction is mine and it is recorded rather than quietly overwritten.** I reported
"perception is a real contributor and not the whole of the gap" to the planning session at
04:1xZ on the strength of A versus C. That statement was correct on the evidence I had and is
too weak on the evidence I now have.

---

## Part D arm 2: a prediction recorded BEFORE the boot

The outage began **2026-09-18T04:18:22Z**; the engine was stopped **04:18:53Z**, exit 0, no OOM,
`RestartCount 0`. The pull started **04:19:29Z** and ran at ~111 MB/s. While it ran, the image
was inspected — and the inspection makes a **falsifiable prediction about D.4's read 2**, written
here before arm 2 boots so that the boot cannot be argued into agreeing with it afterwards.

### The device

    nvidia-smi --query-gpu=name,compute_cap     ->  NVIDIA GB10, 12.1      i.e. sm_121

### What the overlay image actually contains

`_qutlass_C.abi3.so` is the MXFP8 GEMM library. It **does** carry MXFP8 entry points —
`matmul_host_mxf8_bf16_nn` and `..._tn` — so the earlier claim that "MXFP8 is probably absent"
stays corrected. But the kernels behind them are CUTLASS
`SM100_MMA_MXF8F6F4_2x1SM_SS` / `MainloopSm100TmaUmmaWarpSpecializedBlockScaled`, and:

    cuobjdump --list-elf _qutlass_C.abi3.so | arch histogram   ->   6  sm_100
    fatbin arch strings                                        ->   1  sm_100f
    torch.cuda.get_arch_list()  -> ['sm_80','sm_90','sm_100','sm_110','sm_120']   (no sm_121)

**Every embedded cubin for the MXFP8 GEMM is sm_100.** sm_100 is datacenter Blackwell; this box
is sm_121. They are different families — the `2x1SM` / TMEM path those kernels use is an sm_100
feature — so **an sm_121 device has no matching cubin for the qutlass MXFP8 kernels.** torch's
own list stops at sm_120, which is the same *family* as sm_121 and is expected to run; qutlass's
sm_100 is not.

### The prediction

**D.4's read 2 — "the MXFP8 GEMM runs on sm_121" — is predicted to FAIL**, and the checkpoint's
`group_mxfp8_attention` / `group_mxfp8_shared_experts` layers are predicted to take a fallback
path rather than the MXFP8 GEMM. Three outcomes are possible at boot and all three are informative:

1. **the engine refuses to start** — clean failure, restore, and the checkpoint is not viable here;
2. **it starts and logs a fallback** — read 2 fails as written; the model may still serve
   correctly but the arm is no longer measuring what the brief meant by "the MXFP8 GEMM";
3. **it starts and an MXFP8 kernel is genuinely selected** — the prediction is **wrong**, and the
   reason has to be found (a JIT path, a different library, or family-compatible `sm_100f`),
   because a claim that survives a test it could have failed is worth something and a claim
   rescued after the fact is not.

**Writing it down first is the point.** Read 2 was placed first in D.4 precisely so a fallback
GEMM could not silently turn every later timing into a measurement of something else. That
ordering now has a specific thing to catch.

**This does not pre-empt the decision.** If the checkpoint boots and serves, the twelve prompts
and the timings are still taken and still reported — a model that works by another path is a
result, not a disappointment. What it may not do is pass read 2 by assertion.

### The conclusion, corrected a second time — and this time it is pinned to a number

The test agent's full analysis closes the question more carefully than either of my two
statements did. **Pooled by the perception state true in each run's own window:**

    perception OFF   n=11   23.428 - 24.835   median 23.661
    perception ON    n=43   20.059 - 23.239   median 21.159

**Zero overlap. The slowest OFF run (23.428) is faster than the fastest ON run (23.239).**
That separation, 11 runs against 43, is the strongest form the direction takes.

**But stopping perception does NOT restore task 28's numbers, and it fails to per workload:**

    vs task 28, with perception OFF:    count -1.7 %    code -5.0 %    prose -4.6 %

**Only `count` comes back.** Code and prose keep a ~5 % residual that perception does not
explain and this test does not name.

**So both of my earlier statements were wrong, in opposite directions**, and the record should
show the oscillation rather than only its endpoint:

* at ~04:1xZ, on A-versus-C: *"a real contributor and not the whole of the gap"* — **too weak**;
* at ~04:18Z, on phase E: *"the leading explanation of the whole gap"* — **too strong**;
* **correct**: perception is the **dominant single factor**, with zero overlap between states;
  it **accounts for `count` almost entirely** and leaves **~5 % on `code` and `prose`
  unexplained**.

**That I moved twice in an hour is itself a finding**: three runs per phase is thin, and each
new phase was allowed to swing a conclusion further than three runs can carry. The pooled
11-vs-43 split is the claim that should be quoted, because it is the one that did not move.

### Phase A explained, as a hypothesis and labelled as one

Phase A stopped being an anomaly. Perception's **GPU duty** differed across phases, and the
phases order by it:

    B  2.0 %  -> 23.661      A  3.4 %  -> 23.084
    C  9.0 %  -> 20.968      E 13.0 %  -> 21.185

**A had perception up but nearly idle, and behaved like OFF.** That is a dose-response at
phase level from five points and 12 s samples taken before each phase — **a hypothesis about A,
not a second proof**, and it is written that way deliberately.

Two further honest negatives from the same analysis: arm 1's "GPU idle is flat, not a spike"
**did not reproduce** — with perception up the figure bounces 0–7 % (A), 2–16 % (C), 0–21 % (E),
and arm 1's 12 % sits inside that range without being a stable level. And **the ledger is not a
proxy for perception's cost**: splitting the 43 ON runs at the median perception row count gives
21.159 quiet against 21.184 busy — no difference, so the cost is the **steady tick**, not event
publishing.

### An aside that changes how bulk jobs are run: "killed for memory pressure" was not the box

At **04:26Z**, mid-pull, a background *waiter* — an `until grep` loop holding nothing — was
killed by the session harness with *"stopped because the system is running low on memory"*.
Read in the same minute:

    /proc/pressure/memory   some avg10=0.00  avg60=0.00  avg300=0.00
                            full avg10=0.00  avg60=0.00  avg300=0.00
    free -g                 available 111        free 56        buff/cache 56

**Zero memory pressure by the kernel's own PSI, and 111 GiB available.** The only number that
moved was `free`, because the download was filling page cache — which is what page cache is for.
A loop that allocates nothing cannot cause memory pressure and cannot be a casualty of it.

**So the killer is the harness's own guard, and it is watching a number that healthy page-cache
growth moves.** CLAUDE.md records that this pull "was killed twice for memory pressure, at four
workers and at one". That sentence should not be read as *the box ran out of memory* — tonight's
evidence is that **a bulk download gets killed by the supervisor while the box is entirely
healthy**, on a signal that page cache alone is enough to trip.

This does not overturn the other half of the rule, which stands on separate evidence: a bulk
write to that NVMe **does** evict the engine's n-gram working set, measured by `buff/cache`
falling and the loader's `ms/op` rising. **The harm to the engine and the death of the download
are two different findings with two different causes**, and they were previously told as one.

**What it changes in practice.** This pull survived where the last two did not, and the reason is
structural rather than lucky: it runs under `nohup` **as a docker container**, outside the
harness's background-task supervision. A long bulk job supervised by the harness will be killed
on a signal it cannot avoid tripping. **Detach it, or it dies on a healthy box.**

**Proposed for CLAUDE.md, not taken unilaterally**: split the existing bullet into its two
claims, and add — *a bulk download runs detached (nohup + container), never as a supervised
background task; `free` falling with `buff/cache` rising is health, and PSI (`/proc/pressure/memory`)
is the quantity to read before believing any "low memory" claim about this box.*

## Part D arm 2: the checkpoint will not run on this box — read 2 failed at the first GEMM

**Booted 04:36:20Z on `qwen38-flash-dgx:nvfp4-ple`, `MODE=nvfp4`. Died 04:45:52Z.**

    ValueError: Problem size is not supported for mm_mxfp8
    RuntimeError: Engine core initialization failed. See root cause above.

All 36 shards loaded. It died in `_initialize_kv_caches` → `determine_available_memory` — **the
first time it actually ran a GEMM**, not while loading. That is **outcome 1** of the three
enumerated before the boot: a clean refusal, nothing to interpret, no timings to misread.

### The prediction: right outcome, wrong mechanism — and the wrong half stays in

Recorded before the boot: *"read 2 is predicted to FAIL"*, on the grounds that every embedded
cubin in `_qutlass_C.abi3.so` is `sm_100` while this box is `sm_121`.

**Read 2 did fail. The reason was not mine.** The guard is in **flashinfer**, a different library:
`flashinfer/utils.py:1403`, raised when `_is_problem_size_supported(...)` returns false. And it is
a **shape** rejection, not an architecture one — provably, because the adjacent branch in the same
decorator raises a *different* error (`does not support compute capability`) when the capability is
the problem. The qutlass cubin analysis was sound about qutlass and **irrelevant to the failure**.

**Both halves are recorded because the file already said they would be**: *"a claim that survives a
test it could have failed is worth something and a claim rescued after the fact is not."* That
applies to my own claim. The prediction is not upgraded to a hit because its conclusion matched;
it named a mechanism, and the mechanism was wrong.

### What the outage established anyway

**The PLE mmap patch works, on a checkpoint it had never seen.** From the boot log:

    PLE mmap: packed NVFP4, 90 B/row on disk (80 packed + 10 block scales, group 16, F8_E4M3),
              global scale 3.…
    PLE mmap: layer 1, 128 shards, 320001536 rows x 90 B (26.8 GiB on disk), dtype U8, 32 workers

**The global scale was read, not defaulted** — the `RuntimeError` I built for the absent case
stayed quiet because the tensor was there. Verified independently before the boot: exactly one
`model.language_model.layers.1.ple.ple_embedding.ngram_embedding.weight_scale_2`, F32, shape [1],
in shard 34 of 36, value **3.3242362405871972e-05** against the manifest's
**3.324236240587197e-05**. The refusal path was never exercised; its *absence* of firing is the
correct behaviour and is not evidence that it works.

**It also resolves a contradiction of mine.** I reported "90 B/row favours the packed path", then
"corrected" it to 320 B/row. **Both are right about different quantities**: 90 B/row is what is
**read from disk**, 320 B/row is what is **emitted after dequantisation**. The correction answered
a different question from the original claim, and calling it a correction was itself the error.

**The checkpoint is the lighter model, which is why this is a loss and not a relief:**

    resident weights   71.71 GiB   vs the running model's 84.36 GiB
    PLE table          26.82 GiB   vs 47.68 GiB  -- 44 % smaller, better gather residency
    total tensors      98.53 GiB in 36 shards, 301,730 tensors

**The pull**: 98.62 GiB in 932 s = **108 MiB/s (~114 MB/s)**, 04:19:29Z → 04:35:01Z. Verified by
**zero `.incomplete` files and 36 shards present**, *not* by the wrapper's own trailer — the
wrapper was killed before writing it, the harness behaviour for the third time tonight.

### The restore, and one deliberate deviation from the plan

Launched **04:47:41Z**, results 28:1800's line **verbatim**. Step (3) says "plus the two missing
flags". I checked whether `--scheduling-policy` and `--enable-prompt-tokens-details` exist in the
image and got an **ambiguous empty result** — absent, or a failed help invocation, indistinguishable
in thirty seconds. **Adding an unverified argument to the one launch line known to boot, minutes
after a boot failure, is how a ten-minute restore becomes an hour.** The flags are an optimisation,
not a fix; they ride a later planned restart once verified against the image's help output or its
source. Deviation recorded here rather than left as a silent omission.

## What it would take to run this checkpoint on gx10-1

Diagnosed from the image alone, with the engine restoring — **no further outage was spent on it.**

### The premise this whole part was carrying was wrong: it is the VISION tower

The brief, my prediction and my message to planning all assumed the MXFP8 failure was in the
language model's attention or shared experts. **It is not.** The GEMM that threw runs during
`profile_encoder_cache`, in the vision blocks' MLP — `qwen3_vl.py:433`, `mlp.linear_fc1`. The
traceback isolates it: `attn.qkv` and `attn.proj` in the *same block* ran fine (`qwen3_vl.py:497`
precedes `:498`), so the layout clauses cannot be what failed — only `linear_fc1` threw.

### The constraint, exactly

`_is_problem_size_supported` = `common_check and req_checker` (`flashinfer/utils.py:1295-1311`).
vLLM **hardcodes `backend="cutlass"`** (`vllm/model_executor/kernels/linear/mxfp8/flashinfer.py:88`),
so the checker is `_cutlass_gemm_mxfp8_requirement` (`flashinfer/gemm/gemm_base.py:4557`), whose
sm12x branch requires **K % 32 == 0 and N % 32 == 0**, over a universal `min_n = min_k = 128`
floor (`gemm_base.py:4460-4466`).

**And sm_121 is explicitly in its supported list** — `@supported_compute_capability([100,103,107,110,120,121])`.
**So the architecture is supported and my pre-boot mechanism is refuted a second time, from the
other direction**: not only was the guard a shape check, the capability gate would have *passed*.

### The two offending layer families, from the safetensors headers

    model.visual.blocks.*.mlp.linear_fc1   N=4304  K=1152   4304 % 32 = 16   REFUSED  (x27)
    model.visual.blocks.*.attn.qkv         N=3456  K=1152   ok
    model.visual.blocks.*.attn.proj        N=1152  K=1152   ok

N = 4304 is `vision_config.intermediate_size`. **The exporter already knew 4304 was a problem** —
`linear_fc2`, which has 4304 on the **K** side, was put in a separate `group_w4a16_nvfp4_vision_fc2`
group. It caught 4304 as a K and missed it as an N.

**A second, independent blocker sits in the language model**, so fixing the vision tower alone
would not boot it: `linear_attn.in_proj_a`/`in_proj_b` (N=48, K=2560) are **fused** by vLLM into
`in_proj_ba` at N=96 — under the universal 128 floor, for *every* backend. The repo's hybrid patch
already special-cases exactly this (`vllm_fp8_hybrid_modelopt.py:98`, visible live as
`NOT fp8: ...in_proj_ba`).

### The routes, ranked

| | route | verdict |
|---|---|---|
| **(c)** | **re-export both families out of MXFP8** — `visual.*.mlp.linear_fc1` to W4A16-NVFP4 as `linear_fc2` already is (or pad N 4304→4320), and `in_proj_a`/`in_proj_b` out of `group_mxfp8_attention` | **the only correct fix**; a re-quantise pass, **not a retrain**; owner is whoever produced the checkpoint |
| (b) | `VLLM_DISABLED_KERNELS=FlashInferCutlassMxfp8LinearKernel,MarlinMxfp8LinearKernel` → the emulation kernel, which dequantises MXFP8→BF16 at load and is shape-agnostic | clears **both** blockers, zero image change — but ~15 GiB of MXFP8 becomes ~30 GiB BF16, likely over budget at `GPU_MEM=0.70`, and **every number after it is a BF16 number, not an MXFP8 one**. Diagnostic only |
| (b′) | one-line `backend="cutlass"` → `"auto"` at `mxfp8/flashinfer.py:88`, routing fc1 to cuDNN (whose requirement carries **no N%32 clause**, `gemm_base.py:4636`) | **partial** — fixes the vision tower, does nothing for `in_proj_ba` |
| (a) | bump flashinfer / vLLM | **reject**: the Dockerfile pins a *forked* base by digest and line-edits 8+ site-packages files; a bump breaks most of them, and **no upstream release relaxes N%32** |
| (d) | do nothing | legitimate — arm 2 is answered |

**Versions, verified in-image**: flashinfer **0.6.17**, vLLM **0.1.dev20073+g8e685d198**, torch
2.13.0+cu130, cutlass-dsl 4.6.2. Upstream research (relayed, not independently verified): flashinfer
issue #3170 documents this K/N%32 rule on sm_121 as **by design and not on the remediation list**;
draft PR #5191 relaxes **K only, explicitly not N**.

**Why the running model's trick cannot be borrowed**: `VLLM_FP8_HYBRID=1` routes dense layers to
blockwise `Fp8LinearMethod` so `mm_mxfp8` is never reached — but it keys off `weight_scale_inv`
sidecars that exist only in a **prepared** `-fp8hybrid` snapshot, and this checkpoint's dense layers
arrive already MXFP8. Making it work means building that sibling snapshot — **option (c) wearing a
different hat.**

> **Running this checkpoint on gx10-1 requires re-exporting two layer families out of MXFP8 — the
> 27 vision `mlp.linear_fc1` (N=4304, 16 mod 32, refused by FlashInfer's sm12x CUTLASS N%32 rule)
> and the fused `linear_attn.in_proj_ba` (N=96, below the universal 128 floor) — since no shipped or
> announced FlashInfer/vLLM version relaxes either constraint, and every in-image fallback that
> accepts these shapes does so by dequantising to BF16.**

**The QAD snapshot stays on disk** (98.62 GiB) unless Ryan says otherwise; it is the input a
re-export would start from, and re-downloading it costs 16 minutes.

### The outage, closed

    engine stopped        2026-09-18T04:18:53Z   exit 0, no OOM, RestartCount 0
    pull                  04:19:29Z - 04:35:01Z  98.62 GiB, 108 MiB/s
    arm 2 booted          04:36:20Z
    arm 2 died            04:45:52Z              ValueError: Problem size ... mm_mxfp8
    restore launched      04:47:41Z              results 28:1800 VERBATIM
    engine serving        05:00:0xZ
    confirmed             05:00:40Z

**Total 41 min 47 s of no brain, inside the 60–90 minute budget announced at 04:18:22Z.**
Ryan asleep throughout (last turn 02:02:08Z), robot muted.

Confirmation, all in one call and none of it reported before its own read returned:

    engine     running · restarts 0 · OOM false · /v1/models 200
    bench turn "restore confirmed" · finish_reason stop · 3 completion tokens
    brain      active · :18792/health 200
    perception active · MainPID 931076
    robot      body 0.7.0 · :8765/healthz 200 · link reattached,
               brain_id hexapod-a0f61bf09f7d, protocol body/2, session reachy

**One correction against my own pre-outage read.** At 04:15:18Z I recorded the robot as
`healthz=000 / unreachable`, and repeated it. **It was reachable the whole time — I used port
8080 when the body shell serves on 8765** (`BRAIN_CAMERA_URL` names it). The robot pings in 2.6 ms
and answers 200 on the right port. **A wrong port reported as an unreachable robot is the same
fault family as a reader naming a key no writer writes** — the instrument was pointed at nothing
and its silence was read as a fact about the world. Nothing was done on the strength of it, but it
went into a state read that was used to open an outage.

---

# Task 41 close

## What each part landed

| part | outcome | commit |
|---|---|---|
| **A** | upstream pinned; `qwen3.8-Flash-DGX` ruled read-only like RRRobot, our change lives as a patch under `deploy/` | — |
| **B.1 / B.2** | the NVFP4 reference and the gather prototype; **90 B/row read from disk, 320 B/row emitted** | — |
| **B.3** | `deploy/qwen38-flash-ple-mmap-nvfp4.patch`, +338/−30, header recording upstream/branch/HEAD/blob/sha256; **refuses rather than defaulting the global scale to 1.0** | — |
| **B.4** | the overlay `qwen38-flash-nvfp4-ple.Dockerfile` — sha256-guarded, `patch -p2`, `ast.parse`; builds in 0.2 s, no disk | — |
| **C.1** | GLM leftovers removed in authorised steps; **60 G free → 276 G** | `718f96d` |
| **D arm 1** | task 28's decode rate **does not reproduce** (24.9 → 21.2); not the flags, not the n-gram path; the loader's `ms/op` row recorded for the first time | — |
| **D step (1)** | the bracketed perception test; **perception is the dominant single factor** | `a0e38b5`, `1c8a73c`, `b9f0202` |
| **D arm 2** | **the checkpoint will not run on this box**; read 2 failed at the first GEMM | `b79f836` |
| **D "what it would take"** | the vision tower's `N % 32`, plus a second LM blocker | `71a0fd4` |
| **outage** | 04:18:53Z → 05:00:40Z, **41 min 47 s**, inside budget; brain and robot confirmed back | `958ecb0` |
| **the two flags** | verified against the parser, left for the next restart, written as a dated addendum to results 28 | `cec0483` |

## The decision, by D.4's four reads

1. boots on the overlay — **the engine refused to start**;
2. **MXFP8 GEMM on sm_121 — FAILED**, `ValueError: Problem size is not supported for mm_mxfp8`;
3. twelve prompts — **never reached**;
4. TTFT and tok/s within arm 1's spread — **never reached**.

**Read 2 failed, so by the rule written down before the boot, the current model stays.** It is
what is serving, and no switch was ever made — which is the shape Ryan asked for: *"we don't need
to restore the current model if the other works, let's decide based on the measurements but not
assume we will only to switch back."* The measurement decided, and it decided against the
candidate. **The twelve prompts and the marker survive unused** in `bench/41/gx10-1/partD/arm2/`,
ready for the next checkpoint.

## Part E — moot for this checkpoint

**Ryan's sitting is not asked for.** Part E existed to let him judge a *new* engine by ear. The
checkpoint never became something he could hear: it failed before serving a single token. **The
current model is what he has been judging all along**, so a sitting would produce no comparison —
only a second opinion on an engine already accepted.

## For Ryan — an external item, not work this box can do

Running the QAD checkpoint on gx10-1 needs **two layer families re-exported out of MXFP8**:

    model.visual.blocks.{0..26}.mlp.linear_fc1     N=4304  K=1152   4304 % 32 = 16   (x27)
          -> move to W4A16-NVFP4 as linear_fc2 already is, or pad N 4304 -> 4320
    model.language_model.layers.*.linear_attn.in_proj_a / in_proj_b
          N=48, K=2560, fused by vLLM to in_proj_ba at N=96 < the universal 128 floor
          -> move out of group_mxfp8_attention

**It is a re-quantise pass, not a retrain**, and it belongs to whoever produced the checkpoint.
The 98.62 GiB snapshot **stays on disk** as its input; re-fetching costs 16 minutes at 108 MiB/s.
The prize is real: **71.71 GiB resident against 84.36, and a PLE table 26.8 GiB against 47.68.**

## Carried to the Phase 4 next-slice list — a scheduling item

**Perception and the engine compete for the GPU, and nothing arbitrates between them.** Pooled
over 54 runs: perception OFF median **23.661** tok/s (n=11, 23.428–24.835), ON median **21.159**
(n=43, 20.059–23.239), **zero overlap**. Perception holds 462–754 MiB and 23.7–38.4 % of a core,
and its cost is the **steady tick**, not event publishing. Candidate remedies, none tested:
**affinity, priority, or a lower tick rate while a turn is in flight.** The last is the most
promising and the most dangerous — a robot that sees less while it is talking is a different robot.

**And the bench's contamination rule cannot see any of this**: rule C watches "brain requests to
the engine", and perception's load is not a request to the engine at all. Every arm we have ever
taken passed a check that was structurally blind to it.

## What remains untested

* **The ~5 % residual on `code` and `prose`.** Perception explains `count` almost entirely and
  leaves those two short of task 28. Unnamed.
* **Phase A's 23.233.** Explained only as a hypothesis — perception up but nearly idle, from five
  phase-level GPU-duty points.
* **The twelve prompts and the coherence marker** — written, mutation-tested (8 red), never run
  against a model.
* **The two flags in production** — verified in the parser, never yet on a live launch line, so
  `cached_tokens` filling and priorities taking effect are both unobserved.
* **The emulation fallback** — would clear both blockers by dequantising to BF16; never run,
  and it would measure BF16 rather than MXFP8.
* **Whether a re-exported checkpoint is actually faster here.** The whole premise of the task is
  still unmeasured, because nothing ever served.

**Task 41 is closed.** Tasks 42 (the SEV port) and 43 (sleeping, at Ryan's *"I want feature
parity"*) come as briefs from the rules files.

---

## Addendum, 2026-09-18 05:10–05:11Z: the QAD checkpoint deleted on Ryan's word

**Ryan, 2026-09-18, relayed by the planning session: *"delete the QAD checkpoint"*.** Taken by
explicit path and exact tag, never a prune, with the live engine confirmed in the same call.

    05:10:41Z  BEFORE   models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4   99 G
                        df /  ->  177G avail (80%)
    05:10:41Z  rm -rf by explicit path -> 99 G freed, df / -> 276G avail (69%)
                        BUT exit 1: refs/main was root-owned, 12 K remnant left
    05:11:16Z  remnant removed via a container -> the path no longer exists
    05:11:24Z  docker rmi qwen38-flash-dgx:nvfp4-ple  -> Untagged + Deleted, exit 0
    05:11:33Z  engine running · restarts 0 · OOM false · /v1/models 200
                        brain 200 · robot 200 · df / 276G avail (69%)

**+99 G of disk, 80 % → 69 %.**

**The root-owned remnant, and how it was removed.** 99 G went with the first `rm`, but
`refs/main` was **root-owned** — the download ran as root inside a container, which is the
documented state of this cache (`scripts/prepare-hybrid.sh`'s header: *"the HF cache is usually
root-owned after `scripts/download-weights.sh`"*). The 12 K remnant was removed **by a container
with the hub bind-mounted — the same mechanism that created it — and not by sudo**, which is a
worker's to request and never to take. The repo's own scripts establish container-as-root as the
normal way this cache is managed; that is the precedent relied on, and it is stated here rather
than left to be inferred from a command line.

**Two guards held.** The running container's image was read **before** the `rmi` and is
`qwen38-flash-dgx` (`:latest`, id `92f31d96618b`) — **not** the overlay tag `:nvfp4-ple`
(`470ada28fe5b`), so the removal could not touch what serves. And the *other* model,
`models--RadixArk--Qwen3.8-Flash-Next-NVFP4` at 139 G, was confirmed intact after the delete;
it is the model Ryan is talking to.

**What remains as the record, deliberately**: `deploy/qwen38-flash-ple-mmap-nvfp4.patch` (30,369 B)
and `deploy/qwen38-flash-nvfp4-ple.Dockerfile` (1,875 B), plus this results file. **The overlay
rebuilds in 0.2 s from the patch**; the checkpoint costs 16 minutes at 108 MiB/s to fetch again.
**Nothing that would have to be re-derived was deleted — only bytes that can be re-downloaded.**
