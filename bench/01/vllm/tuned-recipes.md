# Tuned GB10 recipes from the Spark forums, read against our Part D baseline

Companion to `ladder.md` (what this box measured) and `scoping.md` (what was chosen).
Nothing in this file was run on gx10-1. It is a **desk study of other people's
published numbers**, written so the Part D result can be compared against them
honestly. Every claim carries the URL it came from and the sentence it came from.
Anything I could not verify from a primary source is marked **unverified**.

Two recipes are covered:

- **§1–§4: veloGB10** (forum thread 381027), the "75 tok/s" claim Ryan first
  pointed at. Kept because the analysis stands, but it is **not** a like-for-like
  comparison — see §2.
- **§5: SGLang + NVFP4 + DSpark/DFlash2** (`hasso5703/dgx-spark-qwen38`, forum
  thread 380257), which is where `DESIGN-SUMMARY.md` 6.3's 28–38 tok/s actually
  comes from and **is** like-for-like with our setup.
- **§6** compares all three side by side; **§7** is the follow-up work; **§8** is
  the conclusion.

Compiled 2026-09-04 UTC. Sources fetched that day: both NVIDIA forum threads in
full via the Discourse JSON API (381027, 83 posts; 380257, 101 posts), the
`sf-stav/veloGB10` and `hasso5703/dgx-spark-qwen38` repos at `main` (README,
BENCHMARKS.md, QWEN_27B_SETUP.md, ENDURANCE_REPORT.md, `bench.sh`,
`bench-matrix.sh`), the GitHub releases and pulls APIs, the Hugging Face model
API for file sizes and configs, and the vLLM 0.28.0 wheel installed at
`/home/ryan/venvs/vllm` (read-only source inspection; nothing was run on the GPU).

---

## 1. What VeloGB10 actually is

**Not a vLLM fork, not llama.cpp, not TensorRT-LLM, not SGLang.** It is a
from-scratch Rust + CUDA inference engine that talks an OpenAI-compatible HTTP
API, shipped as one static-ish binary plus a directory of PTX kernels.

> "veloGB10 (`gb10_inference`) is a from-scratch Rust + CUDA inference engine for a hand-selected set of large language models"
> — https://github.com/sf-stav/veloGB10 (README.md)

> "This is supposed to be a LOW LEVEL, GB10 specific binary super fact execution inference engine"
> — stav_kats, post #74, https://forums.developer.nvidia.com/t/velogb10-v0-4-0-release-qwen-3-8-27b-code-sustained-tok-s-4x-125-tok-s-2x-85-tok-s-1x-75tok-s/381027

> "The kernels and cuda logic are sm_121a specific (essentially exclusively for GB10)."
> — stav_kats, post #20, same thread

> "The final binaries/source for binaries are dependent on nothing but OS drivers, Rust and CUDA."
> — stav_kats, post #74, same thread

Licence Apache-2.0. Author: `stav_kats` on the forum, `sf-stav` on GitHub. It is
a one-person project with one regular contributor (`kedric`):

> "this is single thread by me and some help from Kedric, so it's going to take some time."
> — stav_kats, post #75, same thread

### 1.1 Version / commit

The thread announces **v0.4.0** (2026-08-23) and by the end of the thread the
current release is **v0.5.2** (2026-09-02). Releases ship a **prebuilt binary**,
so no build is required. From the GitHub releases API
(https://api.github.com/repos/sf-stav/veloGB10/releases):

| Release | Date | Public commitish | Dev-repo source ref quoted in notes | Binary sha256 (prefix) |
|---|---|---|---|---|
| v0.4.0 | 2026-08-23 | `5f79af98fb979947ec3d1872d456d324c7979ea4` | (not quoted) | `ef0007a533ee5f47…` |
| v0.4.1 | 2026-08-23 | `0d45702cf42f73624baf09a1dc404f949302b61a` | `65a9c01` | `353f9a38f0dc3b1d…` |
| v0.4.2 | 2026-08-24 | `d4d8767333fab1ae4e735cb5dfe144bfea4c9318` | `72e20be` | `d7f0ae3a7eb49ad5…` |
| v0.5.0 | 2026-08-25 | `89242407e799930e9f4e51559bffc186033d90a7` | `9b60021` | `6d6aa435704d2843…` |
| v0.5.1 | 2026-08-31 | `d564cfabbfa50cbfcdc2151d264d6aa2a30c274b` | `704688f` | `fb5f173b745de85c…` |
| v0.5.2 | 2026-09-02 | `7c7a51f0e1ae5586d51e474f1176fbbfba24b561` | `5f6b77c` | `dbaf23dc88c61363…` |

Note the release notes cite a **private dev repo** commit ("Source: dev repo @
5f6b77c"), and the author confirms the public tree is not the whole project:

> "Suffice it to say that the project is much bigger locally; it has a an absolute TON of markdown files as well as git ignored tests etc. … This is stuff that should not and cannot be shared publicly."
> — stav_kats, post #72, same thread

**Stability caveat from the thread itself:** v0.5.0 regressed for at least one user.
> "0.5.0 was hanging every couple of messages. Reverting to 0.4.2 fixes the hangs.."
> — JW2026, post #35, same thread

### 1.2 Model checkpoint and quantization

- Target: **`doth4580/Qwen3.8-27B-NVFP4-FULL`** — https://huggingface.co/doth4580/Qwen3.8-27B-NVFP4-FULL
- Drafter: **`doth4580/Qwen3.8-27B-DFlash2`** — https://huggingface.co/doth4580/Qwen3.8-27B-DFlash2 (a mirror of `z-lab/Qwen3.8-27B-DFlash2`, identical 3.85 GB; the author is finetuning a replacement, post #56)

> "**Target model:** `doth4580/Qwen3.8-27B-NVFP4-FULL` … **Drafter (requires download):** `doth4580/Qwen3.8-27B-DFlash2` … **Full context:** launch with `--max-seq-len 262144` (the model's full 256K)."
> — https://github.com/sf-stav/veloGB10/blob/main/QWEN_27B_SETUP.md

> "**Use only our quantized models.** Our NVFP4 artifacts are built and tuned specifically for the veloGB10 engine. An alternative is to run `--quantize all` on the original Qwen bf16 model and use that output — the result is identical to our NVFP4 artifact."
> — same file

**This is a different checkpoint from ours, and materially smaller.** From the HF
API (`?blobs=true`, safetensors only):

| Checkpoint | Files | Weight bytes |
|---|---|---|
| `doth4580/Qwen3.8-27B-NVFP4-FULL` (theirs) | `model-00001` 12.918 GB + `model-00002` 3.376 GB | **16.294 GB** |
| `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba` (ours) | `model.safetensors` 22.568 GB + `model_mtp.safetensors` 0.849 GB | **23.417 GB** |

The reason is in our own checkpoint's `quantization_config` (read from
`~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926.../config.json`):
`"format": "mixed-precision"`, with **group_0 = FP8 (num_bits 8)** targeting

```
"re:.*self_attn\.(q|k|v|o)_proj$", "re:.*linear_attn\.(in_proj_qkv|in_proj_z|out_proj)$",
"re:.*lm_head", "re:.*layers\.(56|57|58|59|60|61|62|63)\.mlp\.(gate|up|down)_proj$"
```

and **group_1 = NVFP4 (num_bits 4)** targeting only `re:.*mlp\.(gate|up|down)_proj$`.
So on our checkpoint every attention/linear-attention projection, the LM head, and
the last eight layers' MLPs are **8-bit, not 4-bit**. veloGB10's artifact is named
`nvfp4-full` precisely in contrast to their own `nvfp4-mixed` variants (README
model table), i.e. everything is 4-bit. **1.44x more weight bytes per token on our
side** — see §6.

### 1.3 Hardware, driver and firmware requirements

> "NVIDIA DGX Spark and compatible GB10 OEM systems (Grace Blackwell, sm_121) · 128 GB unified LPDDR5x memory, ~255 GB/s measured sustained bandwidth · ConnectX-7 networking for two-node inference"
> — README.md

> "**One GB10 machine** — single-node inference · **Two or four GB10 machines** — tensor-parallel inference (TP=2 / TP=4)"
> — README.md

**No driver or firmware version is stated anywhere** in the README, the setup
guide, the release notes or the thread. Requirements are only:

> "**NVIDIA DGX Spark (GB10, sm_121)** with the CUDA toolkit — `nvcc` available (`CUDA_HOME` is honored) … **Rust stable toolchain** (`rustup`). **libibverbs + rdma-core dev headers** (for the TP=2 transport shim): `sudo apt install libibverbs-dev rdma-core`"
> — README.md, "Building from source"

Driver/firmware floor: **unverified**. Only the prebuilt binary path avoids the
`sudo apt` above; the TP transport still uses RDMA/RoCE devices at runtime.

### 1.4 Launch flags — the exact single-node recipe

Verbatim from https://github.com/sf-stav/veloGB10/blob/main/QWEN_27B_SETUP.md,
section 3, "Single node":

```bash
./gb10_inference --server \
  --model-dir ~/veloGB10/3.8-27b-nvfp4-full-all \
  --port 9000 \
  --max-seq-len 262144 \
  --max-batch 1 \
  --max-tokens 65536 \
  --prefix-cache on \
  --default-presence-penalty 1.5 \
  --mtp=auto \
  --spec-source dflash2-auto \
  --draft-dir ~/veloGB10/Qwen3.8-27B-DFlash2
```

TP=2 adds `--tp 2 --nodes <ip>:29500`; TP=4 adds `--tp 4 --nodes <ip1>,<ip2>,<ip3>`,
with `./gb10_inference --node --port 29500` on each peer first. Same file.

> "All three examples above use `--max-batch 1` (one request handled at a time — maximum per-request speed)."
> — QWEN_27B_SETUP.md

Sampling defaults are **not** OpenAI-ish and are per-request only:
> "`temperature` / `top_p` / `top_k` / `seed` are **per-request** only (defaults 0.7 / 0.8 / 20)"
> — README.md

Reasoning effort matters a great deal for measured tok/s (see §3.3):
> "`--reasoning-effort <e>` | template default | Reasoning level in the chat template (`no_think`/`low`/`medium`/`high`/`xhigh`); per-request `reasoning_effort` overrides"
> — README.md

### 1.5 Kernel choice and env vars

The engine is **PTX-file based**, not a JIT-compiled framework. Fourteen PTX files
in v0.4.x (`fused_decode.ptx`, `gemm_nvfp4.ptx`, `gpu_batch.ptx`, `gpu_batch_b3.ptx`,
`gpu_dflash.ptx`, `gpu_dsv4.ptx`, `gpu_dsv4_attn.ptx`, `gpu_dsv4_comp.ptx`,
`gpu_kernels.ptx`, `gpu_mxfp4.ptx`, `gpu_mxfp4_moe.ptx`, `mxfp4_bench.ptx`,
`rms_norm.ptx`, `silu_gate.ptx`), fifteen from v0.5.0 with `gpu_vision.ptx`
(QWEN_27B_SETUP.md §1; v0.5.0 release notes).

> "**The binary is not self-contained — it loads `src/ptx/*.ptx` relative to its working directory**, so run it from a directory that has both (a build-fingerprint handshake refuses to run mismatched binary/PTX pairs…)"
> — README.md

Environment variables (README.md, TP section). **None of these are set in the
published recipe** — they are benchmarking / opt-in levers, default off:

| Env var | Effect (README wording) |
|---|---|
| `GB10_TP_SHARD_MIXERS=1` | shard attention/GDN mixers + MoE experts (~half weight bytes per rank) |
| `GB10_TP_GRAPH=1` | CUDA-graph TP decode (bench path) |
| `GB10_TP_FP32_PARTIALS=1` | "FP32 all-reduce partials (~2× barrier payload; kills the bf16-partial acceptance dip on small models)" |
| `GB10_TP_MTP=1`, `GB10_TP_MTP_DEPTH=N` | bench TP with MTP |
| `GB10_TP_CACHE=<dir>`, `GB10_RDMA_DEV` | node blob cache, RDMA device override |
| `RUST_INFER_ZERO_KV=1`, `RUST_INFER_PREFILL_SCALAR=1`, `RUST_INFER_CPU_SAMPLE=1`, `GB10_NO_DECODE_GRAPHS=1` | diagnostic fallbacks |
| `GB10_FA_PREFILL=1`, `GB10_MXFP4_PREFILL=1`, `GB10_GDN_CHUNK=1`, `GB10_GDN_CHUNK2=1` | "prefill lever opts" |

> "New opt-in prefill levers (tensor-core flash-attention prefill, v2 W4A4 prefill GEMM, GDN tensor-core chunked scan), all env-gated default off, so the default serving path is unchanged."
> — v0.5.0 release notes, https://github.com/sf-stav/veloGB10/releases

### 1.6 KV cache

**bf16, per-lane, allocated to the full `--max-seq-len`.** From a user's startup
log pasted in post #22 of the thread:

```
[mem-budget] Qwen3.8-27B-NVFP4-FULL (single node), max-seq-len 262144, batch 1, kv-cache bf16:
  KV cache (~2 slots)  ~32.0 GB
```

> "KV ≈ 64 KB/token/lane on 27B (hybrid GDN keeps this small); above ~12K, CUDA graphs are skipped (measured zero cost)"
> — README.md, flag table for `--max-seq-len`

> "Memory scales with the batch: the KV cache is allocated per-lane, so `--max-batch 8` costs roughly 8× the KV memory of `--max-batch 1` at the same `--max-seq-len`."
> — QWEN_27B_SETUP.md

There is **no FP8 KV option** documented. FP8 weights are asked for in post #77
and are not currently a tested path:

> jetspark: "Any plans for FP8 support?" / stav_kats: "maybe if demand is high." … "Actually It have support in it for FP8 and BF16 but I have not tested them for a while."
> — posts #77, #78, #81, same thread

### 1.7 Speculative decoding

Two mechanisms, and for Qwen3.8-27B the recipe uses **DFlash 2**, not MTP:

> "[df2] DFlash2 round RESIDENT (spec-source=dflash2-auto) — serving via the S4F integrated round (b==1 lanes); MTP remains the fallback (standing directive)"
> — QWEN_27B_SETUP.md, "Checking DFlash 2 is enabled"

> "**MTP speculative decoding** — native multi-token prediction heads with an auto-depth policy that measures its own cost/acceptance trade-off live and re-picks depth (or disables itself) per workload. No configuration required."
> — README.md

> "MTP acceptance is workload-dependent (~35–85% across the family; prose accepts higher than code)"
> — README.md, benchmarks note

Acceptance for the DFlash2 path is only quantified in the endurance report, and
as *tokens per speculative step*, not as a fraction:

> "The drafter's per-verify acceptance (tokens produced per speculative step) rose from ~2.9 to a stable ~3.5 during roughly the first half-hour, then held flat."
> — https://github.com/sf-stav/veloGB10/blob/main/ENDURANCE_REPORT.md (TP=4 run)

---

## 2. What "75 / 85 / 125 tok/s" actually measures

**This is the single most important section for our purposes.** The thread title
is the author's own summary of the README's *best-case column*, and the numbers
mean three different machine counts.

### 2.1 The 4x / 2x / 1x in the title are machine counts, not concurrency

> "**Two or four GB10 machines** — tensor-parallel inference (TP=2 / TP=4) **for performance**, not just capacity: multiple machines decode a single request measurably faster than one can"
> — README.md

> "TP=4 requires four GB10 machines" (README notes; four `Asus Ascent GX10` boxes on a MikroTik switch per the "Benchmark network" note)

So **125 tok/s is four DGX Sparks**, 85 is two, and only the "1x: 75 tok/s" is
comparable to our box at all.

### 2.2 The headline table and the author's own reconciliation

Verbatim from README.md, "Qwen 3.8 27B NVFP4 performance":

> "Single-stream decode, greedy, NVFP4 with DFlash 2. Figures are representative; real numbers vary with content type. **Highest performance is on code generation.**"

| Mode | Average | Bottoms | Peaks | Max sustained (code) |
|---|---:|---:|---:|---:|
| Single node | > 40 tok/s | ~11 tok/s | ~100 tok/s | **~70 tok/s** |
| TP=2 | ~56 tok/s | ~18 tok/s | ~105 tok/s | ~85 tok/s |
| TP=4 | ~85 tok/s | ~32 tok/s | ~150 tok/s | ~125 tok/s |

And the note directly under it:

> "**Averages span a wide range by content type.** On a mixed-content run (the `min_max` traces below) the session average is ~25 / ~38 / ~51 tok/s for single / TP=2 / TP=4, whereas on a code-heavy sustained run (the `max` traces) it is ~70 / ~85 / ~125 tok/s. The 'Average' column above is a representative figure across that spread; **Peaks** are the top reached on code-generation content; **Max sustained (code)** is the steady-state rate held during a code-heavy run (read from the `max` traces)."
> — README.md

> "**Single node** — mixed-content average ~26 tok/s, code-heavy sustained ~70 tok/s, some content types dip as low as ~11, and peaks reach ~100 on code."
> — README.md

So **"sustained" here means "the flattest, fastest stretch of a code-generation
trace", not "the steady-state decode rate of a typical request".** It is read off
a screenshot of the engine's live stats panel. It is neither an average nor a
p50; it is closer to a sustained *peak*. The author says so: "a **sustained peak**
trace (a segment holding its best rate)" (README.md).

### 2.3 The same author's release notes give a different single-node number

The v0.4.0 release published the same day as the thread, at
https://github.com/sf-stav/veloGB10/releases (tag v0.4.0), states:

> "## Performance (Qwen3.8 27B NVFP4 + DFlash 2, greedy, full 256K ctx)"

| Mode | Average | Bottoms | Peaks |
|---|---:|---:|---:|
| Single node | > 30 tok/s | ~18 tok/s | 45-50 tok/s |
| TP=2 | 56 tok/s | ~30 tok/s | 75 tok/s |
| TP=4 | 75 tok/s | ~45 tok/s | 125 tok/s |

> "Peak rates are typically on code content generation."

**On this table the single-node *peak* is 45-50 tok/s and the average is >30.**
The title's "1x: 75tok/s" does not appear in this table at all; 75 is TP=4's
average here. The README's later "~70 max sustained (code)" for single node is a
different, larger claim than this release's own "peaks 45-50".

### 2.4 Measurement conditions behind the claims: mostly not stated

| Condition | What the source says |
|---|---|
| Prompt length | **Not stated** for the 75/85/125 traces. The repo's separate benchmark tables use `pp2048`. |
| Output length | **Not stated** for the traces. |
| Concurrency | Single-stream, `--max-batch 1` ("Single-stream decode, greedy, NVFP4 with DFlash 2", README) |
| Speculation | DFlash 2 on, `--spec-source dflash2-auto`; MTP auto as fallback |
| Context length | Server launched at `--max-seq-len 262144`; actual context used during the trace **not stated** |
| KV dtype | bf16 (mem-budget line, post #22) |
| "Sustained" | Steady-state rate held during a **code-heavy** run, read off the `max` trace image (README, quoted in §2.2) |
| Source data | Screenshots of the engine's own live stats panel; the underlying request logs are not published |

> "These are `TOKENS/SECOND` traces pulled straight from the engine's live stats panel while serving the Qwen3.8 27B NVFP4 + DFlash 2 config."
> — README.md

The thread's post #1 attaches "Basic performance data" as two screenshots
(`Screenshot 2026-08-23 at 10.53.58 PM`, `10.46.13 PM`) and three demo videos
("TP=4 CODE Sustained Demo", "TP=2 CODE Sustained Demo", "SINGLE CODE Sustained
Demo"). **I could not read the images or videos** — those specific figures are
**unverified**.

The repo's *other* benchmark table is measured under a stated protocol and gives
a much lower single-node number for the same 27B family:

> "All throughput and TTFT numbers below were measured with **[`tool-eval-bench --perf`](https://github.com/SeraphimSerapis/tool-eval-bench/)** (OpenAI server path, pp2048 + tg128, 3 runs per cell)"
> — README.md, Benchmarks

and the headline line of the README says:

> "Qwen3.8 27B at **~40 tok/s on one GB10 and ~56 tok/s on two** (and **~85 tok/s on four** with DFlash 2)"
> — README.md

i.e. the README's own headline for one GB10 is **~40 tok/s**, not 75.

### 2.5 Power and thermals

Nothing in the README. Two sources:

**The 8-hour TP=4 endurance run** (https://github.com/sf-stav/veloGB10/blob/main/ENDURANCE_REPORT.md),
per-node mean GPU temperature over the run:

| Node | Min | Max | Mean |
|---|---:|---:|---:|
| 1 (head) | 64 | 77 | 73.7 |
| 2 | 58 | 69 | 65.4 |
| 3 | 59 | 70 | 68.8 |
| 4 | 60 | 72 | 71.4 |

> "SM clocks and power draw were stable throughout. The thermal profile is a sustained GB10 load without a thermal runaway or a throttling cliff."
> — ENDURANCE_REPORT.md

**Absolute power is never given** in that report. Also note its own caveat, which
is exactly the GB10 unified-memory behaviour `check.sh` warns about:

> "`nvidia-smi` reported *N/A* for the 'memory used' field on these nodes in the sampling path. This is a GB10 unified-memory reporting behavior."
> — ENDURANCE_REPORT.md

**A user on a single Spark** (post #31, jbourny, 2026-08-26) posted the only
absolute power number in the thread:

> "But the main issue bothering me is that it makes the case run really hot; as soon as I start a benchmark, the temperature shoots up to 85°C—I've never experienced that before :
> `nvidia-smi --query-gpu=power.draw,temperature.gpu,utilization.gpu,clocks.sm --format=csv,noheader`
> `89.67 W, 84, 96 %, 2392 MHz`"

For contrast, our Part D box idles after load at **12.59 W, 50 C, SM 2411 MHz**
(`ladder.md`, "The server left running for Part E").

---

## 3. Independent measurements of the same recipe, from the same thread

This is the part that matters most for calibrating our number. **Three separate
people ran veloGB10 on a single DGX Spark and none of them saw 75 tok/s.**
All quotes from https://forums.developer.nvidia.com/t/velogb10-v0-4-0-release-qwen-3-8-27b-code-sustained-tok-s-4x-125-tok-s-2x-85-tok-s-1x-75tok-s/381027

### 3.1 jbourny, single Spark, post #31 (2026-08-26)

llama-benchy, veloGB10, single node:

| Test | t/s | peak t/s |
|---|---:|---:|
| tg32 | 33.48 ± 7.83 | 34.33 |
| tg128 | 29.08 ± 3.20 | 29.33 |
| tg32 @ d4096 | 29.37 ± 7.50 | 29.96 |
| tg128 @ d4096 | 23.54 ± 1.12 | 24.00 |

and his own content-typed matrix, verbatim:

> "Workload matrix v1 — endpoint http://127.0.0.1:8002 (model id: Acantic) / greedy, fresh single-turn prompts, decode net of prefill (two-call delta)
> code (EN) : 23.5 tok/s / code (DE) : 28.9 tok/s / technical explain (FR) : 23.3 tok/s / reasoning (FR) : 32.0 tok/s / free prose (EN) : 18.6 tok/s / free prose (FR) : 20.1 tok/s / free prose (DE) : 19.8 tok/s"

Note "decode net of prefill" — this is exactly our `probe.py perf` definition.
**18.6–32.0 tok/s.** Our 16–20 is in the same family.

### 3.2 Nysso, single DGX, post #42 (2026-08-27)

`tool-eval-bench --perf --concurrency 1,2`, pp2048 + tg128, veloGB10:

| Test | c | tg t/s |
|---|---|---:|
| pp2048 tg128 @ d0 | c1 | 22.1 |
| pp2048 tg128 @ d0 | c2 | 23.9 |
| pp2048 tg128 @ d4096 | c1 | 26.7 |
| pp2048 tg128 @ d8192 | c1 | 26.4 |

Confirmed clocks were not the cause:
> "My DGX Spark GPU/SM clock is currently 2411 MHz, with the application/default clock set to 2418 MHz. It is not set to 2000 or 2200 MHz."
> — Nysso, post #44

### 3.3 The author's own "typical results", post #43 (2026-08-27)

stav_kats replied with what he calls the expected numbers, from his own box
`doth@gx10-c9c4`, same `tool-eval-bench --perf` protocol:

| Test | c | tg t/s |
|---|---|---:|
| pp2048 tg128 @ d0 | c1 | **29.8** |
| pp2048 tg128 @ d0 | c2 | 23.9 |
| pp2048 tg128 @ d4096 | c1 | 29.1 |
| pp2048 tg128 @ d8192 | c1 | 27.6 |

**The author's own single-node tg128 number, under a stated protocol, is 29.8 tok/s.**
He also disputes the benchmark script the community uses:

> "I just wanted to report that this script that everyone is using: bench-matrix.sh is not appropriate for benchmarking the Qwen3.8 27b model. The reason is that it caps the max output to 680 tokens AND making the call with no reasoning effort which defaults it to: xhigh. The end result is that you are testing mostly the initial reasoning output which is the majority of the output."
> — stav_kats, post #55

### 3.4 JW2026, post #36 (2026-08-27)

> "I finally did a bench, and was hitting 25 token/s , much closer to the vllm numbers and also what the math would support."

### 3.5 john608, post #84 (2026-09-04) — the clearest description of "sustained"

> "On a single spark… I'm noticing issues where my first few runs are fast upwards of 70+tk/s but then later on even with a new context speeds drop down to 30 tk/s even on short prompt tasks."

That is the 70 and the 30 in the same sentence, from the same box. The 70 is a
transient; the 30 is the steady state.

### 3.6 brewskybeer, post #64 (2026-09-02) — the one favourable single-Spark report

> "I tried it out with Qwen 3.8 27B and was getting a sustained ~ 40tp/s and higher on a single DGX Spark with a single stream"

(Screenshot of llama-swap history; **the screenshot is unverified.**)

---

## 4. Other recipes named in the same thread

### 4.1 SGLang on a single DGX Spark, the *exact* unsloth checkpoint we use

Post #48, AliBaba_97, 2026-08-30 — **the closest like-for-like comparison to our
box that exists in the thread**:

> "For comparison, we are running a single DGX Spark / GB10 with the exact Unsloth Qwen3.8-27B NVFP4 checkpoint, served through SGLang:
> - SGLang DGX Spark build based on the Qwen3.8 Flash-Next support branch
> - FlashInfer attention backend
> - BF16 Mamba state
> - `--mamba-full-memory-ratio 0.90`
> - `--mamba-radix-cache-strategy extra_buffer_lazy`
> - chunked prefill: 2048
> - FP8 KV cache where supported
> - DFlash2 draft model
> - 16 speculative draft tokens
> - reasoning parser: qwen3
> - tool parser: qwen3_coder
> - context limited to 64K for the current comparison
>
> Our latest text-only measurements are approximately:
> - 40 tok/s at concurrency 1
> - 85 tok/s aggregate at concurrency 2
> - 177 tok/s aggregate at concurrency 4"

and their own caveat list, which is worth reading in full because it is the same
caveat list this document is making:

> "We have also observed that the apparent throughput depends heavily on: whether the reported number is per-request or aggregate throughput; prompt length and context reuse; the DFlash acceptance rate; the reasoning-token budget; the answer extraction protocol; whether the model is running with the official BF16 lm_head; the exact NVFP4 checkpoint and SGLang build."

**40 tok/s at concurrency 1, same checkpoint as ours, on one Spark.** The
mechanism they differ on versus us: `DFlash2 draft model` with **16 speculative
draft tokens** instead of our MTP head at 3, plus a 64K context and FP8 KV. That
is a 2–2.5x gap from our 16–20, not a 4x gap.

### 4.2 SGLang + DFlash on one Spark, post #44 (Nysso)

Same llama-benchy protocol, SGLang instead of veloGB10, on the same box that got
22.1 from veloGB10:

| Test | c | pp t/s | tg t/s | TTFT |
|---|---|---:|---:|---:|
| pp2048 tg128 @ d0 | c1 | 3,531 | **37.0** | 811 ms |
| pp2048 tg128 @ d0 | c2 | 2,017 | 56.1 | 1,951 ms |
| pp2048 tg128 @ d4096 | c1 | 2,388 | 21.9 | 2,613 ms |
| pp2048 tg128 @ d8192 | c1 | 2,150 | 35.2 | 4,570 ms |

**On this user's box SGLang beat veloGB10 by ~1.7x at c1** (37.0 vs 22.1).
Prefill 3,531 tok/s at d0 versus our 1,965 at 16k.

### 4.3 jomark, post #41 — SGLang baseline

> "For reference, right now on that benchmark with sglang I get around 2000-2100 tks for pp2048 and around 32-38tks for tg128."

This is almost exactly `DESIGN-SUMMARY.md` 6.3's "28 to 38 tok/s" expectation and
is the same family of number as the thread cited in DESIGN-SUMMARY's source list
(https://forums.developer.nvidia.com/t/qwen3-8-27b-at-34-38-tok-s-on-dgx-spark-open-source-one-command-setup-sglang-nvfp4-dspark/380257).
**Our design expectation traces to SGLang recipes, not to veloGB10.**

### 4.4 Recipes referenced but not on a Spark

- **clawDRude, post #37** — `Qwen3.8-27B NVFP4 + DFlash2 via SGLang` on a **single RTX PRO 6000**, "pp2048 + tg128": 1x 167.5, 2x 159.3, 4x 142.7 sustained decode tok/s; code variant 1x peak 189.7 / sustained 168.8. His own framing: "roughly 2× veloGB10's single-node code-sustained figure (~75 tok/s) on DGX Spark". **Different GPU, ~1.8 TB/s class memory — not a GB10 number.**
- **jetspark, post #85** — FP8 `Qwen/Qwen3.8-27B-FP8` on **vLLM 0.28.0, TP=2**, `--max-model-len 524288`, GPU capped at 1500 MHz, label `qwen38-27b-fp8-mtp3-perf-1500mhz`, temperature 0.0, thinking enabled, sequential. **Throughput table not yet posted when fetched** — unverified.
- **kedric fork** — https://github.com/kedric/veloGB10/tree/qwen3.8-next-flash, adds MR-GPTQ quantization and Qwen3.8-Flash-Next; weights at https://huggingface.co/kedric/Qwen3.8-27B-MR-GPTQ-NVFP4-GB10. No tok/s published in-thread.
- **Mia AI Lab** — https://github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark, and **Hasso** — https://github.com/hasso5703/dgx-spark-qwen38. Both are SGLang recipes; veloGB10's README compares against them (single node: Mia ~27–42 avg / ~42 max sustained; Hasso ~27–35 avg / ~35 max sustained), explicitly labelling the comparison "informational comparison only, not a controlled benchmark". **Neither repo was fetched for this note** — unverified beyond the veloGB10 README's summary of them.

**No sibling NVIDIA forum thread is linked from anywhere in the 83 posts.** The
only outbound links are the GitHub repo/releases/issue, the four HF model pages,
the kedric fork, a QSFP56 cable vendor, `eugr/llama-benchy` and
`SeraphimSerapis/tool-eval-bench`.

---

## 5. The like-for-like recipe: SGLang + NVFP4 + DSpark/DFlash2 (hasso5703/dgx-spark-qwen38)

**This is the recipe `DESIGN-SUMMARY.md` 6.3's numbers came from**, per Ryan.
Thread: https://forums.developer.nvidia.com/t/qwen3-8-27b-at-34-38-tok-s-on-dgx-spark-open-source-one-command-setup-sglang-nvfp4-dspark/380257
(title: "Qwen3.8-27B at 34–38 tok/s on DGX Spark — open-source one-command setup
(SGLang + NVFP4 + DSpark)"; 101 posts, 2026-08-15 to 2026-09-02, all fetched via
the Discourse JSON). Repo: https://github.com/hasso5703/dgx-spark-qwen38 (MIT).
Author `basbunarhasan` / `hasso5703`, on an **ASUS Ascent GX10** — the same OEM
GB10 box family as gx10-1.

Unlike veloGB10 this is not a new engine. It is **a pinned configuration of an
upstream engine**, which is exactly why it is the right comparison for us.

### 5.1 Engine, version, container image

| Thing | Value |
|---|---|
| Engine | **SGLang** (upstream), launched as `python3 -m sglang.launch_server` |
| Distribution | **Docker only.** Base image `lmsysorg/sglang:qwen38-27b`, pinned by digest `sha256:febfb971c7352570fc445c466ebd6ffc9d896024958e544a60f2137fd85856b1`; local image ID `sha256:0076dffa60b76b7bf033c04d05e0cc69d46f2b8cd60aa2468827782afe9bc38f` |
| Image size | "arm64: 81 layers, 17.8 GB compressed, ~39 GB unpacked" (comment in the launch script, post #10) |
| From v1.2 | the installer **builds a derived image locally** (`qwen38-dflash2:v1.2.2`) because "No official image ships DFLASH2 yet, so the installer builds it locally from the pinned base plus five sha256-verified files" (post #52) |
| Repo version history | v1.0/v1.1 = DSpark (2026-08-15), **v1.2 = DFlash2 default** (2026-08-20), v1.2.1 losslessness study, v1.2.6 `--sleep-on-idle`, v1.3 (2026-08-27), v1.5 flash target (2026-08-28) |
| Host requirement | "DGX Spark or other GB10 machine (128 GB unified), stock DGX OS (Docker + NVIDIA container toolkit)" — README Quickstart |
| Disk | "Free disk: **~84 GB** for a 27B target (~39 under `$HOME` for checkpoints and caches, ~45 on the Docker partition for the 39 GB image…)" — README Quickstart |
| Driver / firmware | **no version stated anywhere** — unverified |

**Docker is not optional for this recipe, and the author says running SGLang
natively is dangerous on GB10:**

> "One hard-won warning for fellow GB10 owners: do NOT run SGLang natively on this machine. Its memory accounting doesn't see 25-40 GB of transient allocations (flashinfer autotuner, CUDA graph capture) on unified memory — I froze my box hard enough to need a power cycle before moving everything into a memory-capped container with `--mem-fraction-static 0.50`."
> — basbunarhasan, post #1

> "SGLang's memory accounting **does not see 25-40 GB** of transient allocations on GB10 unified memory (the flashinfer fp8 autotuner and CUDA graph capture allocate outside the tracked pool). Running `--mem-fraction-static` above **0.50**, or running SGLang natively (outside Docker), can drive host available memory to **zero**: on a machine where SSH often rides on the same memory, that means a hard freeze only a power cycle fixes. We learned this the hard way."
> — README.md, "⚠️ The GB10 unified-memory trap"

`sudo` is needed only for the systemd unit; there is a no-sudo path
(`./install.sh --no-service && ./run.sh`), but **it still needs Docker**.

### 5.2 Checkpoints, revisions, sizes

| Role | Repo | Revision pinned | Weight bytes (HF API) | Architecture |
|---|---|---|---|---|
| Target (v1.0–v1.5 `stock`) | `RadixArk/Qwen3.8-27B-NVFP4` | `52d1adc5f38aa5ebf099c29ed7025ba34cfbb854` (README table shows `52d1adc`) | **21.92 GB** | `Qwen3_5ForConditionalGeneration` |
| Drafter v1.0–v1.1 | `RadixArk/Qwen3.8-27B-DSpark` | `923ed3a8572615643f0137e424e4ce4edd7f1cda` | **3.71 GB** (1.36B params) | `DSparkDraftModel`, 5 layers, `draft_vocab_size` 248320 |
| Drafter v1.2+ | `z-lab/Qwen3.8-27B-DFlash2` | (repo current sha `50307d4c4cde6860d4eee73e2547cd786fe8e8a4`) | **3.85 GB** | `DFlash2DraftModel`, 5 layers |
| Later variant | `RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead` | — | not measured | see §5.9 |

> "hf download RadixArk/Qwen3.8-27B-NVFP4  --revision 52d1adc5f38aa5ebf099c29ed7025ba34cfbb854 / hf download RadixArk/Qwen3.8-27B-DSpark --revision 923ed3a8572615643f0137e424e4ce4edd7f1cda"
> — helge, post #10 (the standalone launch script's setup block)

**The quantization is nearly the same shape as ours, and this matters.** From
`https://huggingface.co/RadixArk/Qwen3.8-27B-NVFP4/raw/main/config.json`
(`quant_method: modelopt`):

- `group_0` = **8-bit float** (FP8) weights *and* input activations, 208 targets: every `linear_attn.{in_proj_qkv,in_proj_z,out_proj}` and every `self_attn.{q,k,v,o}_proj`.
- `group_1` = **4-bit float, group_size 16** (NVFP4 W4A4), 193 targets: `lm_head` plus every layer's `mlp.{gate,up,down}_proj`.
- `ignore: ["mtp*", "mtp.layers.0*"]` — the MTP head is left unquantized, same as ours.

Ours (`unsloth/Qwen3.8-27B-NVFP4`, `config.json` in the local snapshot) is the
same mixed scheme with two differences: **`lm_head` is in the FP8 group, not the
NVFP4 group**, and **layers 56–63's MLPs are FP8 too**. Net effect:

| | RadixArk (their target) | unsloth (ours) |
|---|---:|---:|
| safetensors bytes | 21.92 GB | 22.57 GB (+ 0.849 GB MTP head) |
| lm_head | NVFP4 | FP8 |
| MLPs | all 64 layers NVFP4 | layers 0–55 NVFP4, 56–63 FP8 |

**A 3% difference in weight bytes.** Unlike veloGB10's 16.29 GB `nvfp4-full`
artifact, the checkpoint is *not* a meaningful lever between us and this recipe.
The forum's own physics note uses the same ~20 GB/step figure we would:

> "NVFP4 weights ~16.5 GB + DSpark draft ~2.7 GB + GDN states ≈ ~20 GB per step / 225 GB/s ÷ 20 GB ≈ 10-11 steps/s / × 3.3-4.7 accepted tokens per step (DSpark block speculation) / = 34-47 tok/s ← this config runs at ~92 % of the physical ceiling"
> — https://github.com/hasso5703/dgx-spark-qwen38/blob/main/BENCHMARKS.md, "Why this config wins (the physics)"

> "The GB10 advertises 273 GB/s; real measurable bandwidth is ~225 GB/s (DRAM refresh, bank conflicts: unrecoverable on any hardware)."
> — same file

> "The two levers that matter are **bytes per step** (NVFP4 = the quality floor, don't go lower) and **accepted tokens per step**… A 'better engine' can only recover the last ~8 % of overhead; the rest is physics."
> — same file

### 5.3 Every server flag, verbatim

The canonical form is the standalone `docker run` posted by `helge` in post #10,
which he states is flag-identical to the repo's systemd unit ("Nothing about the
inference config — the flags are lifted verbatim, so you get the same
performance"):

```bash
docker run -d --name "$NAME" \
  --gpus all \
  --memory "$MEM_CAP" --memory-swap "$MEM_CAP" \        # 100g
  --shm-size 16g --network host --ipc host \
  --user $(id -u):$(id -g) \
  -v /etc/passwd:/etc/passwd:ro -v /etc/group:/etc/group:ro \
  -e HOME=/tmp \
  -e TORCHINDUCTOR_CACHE_DIR=/cache/inductor \
  -e HF_HOME=/cache/huggingface \
  -e HF_HUB_CACHE=/cache/huggingface/hub \
  -v "$COMPILE_CACHE":/cache/inductor \
  -v "$HF_CACHE":/cache/huggingface \
  -v "$CHAT_TEMPLATE":/tpl/chat-template.jinja:ro \
  "$RUN_IMAGE" \
  python3 -m sglang.launch_server \
    --trust-remote-code \
    --model-path RadixArk/Qwen3.8-27B-NVFP4 \
    --tp-size 1 \
    --served-model-name qwen3.8-27b \
    --mem-fraction-static 0.50 \
    --attention-backend flashinfer \
    --chunked-prefill-size 8192 \
    --disable-prefill-cuda-graph \
    --cuda-graph-max-bs 4 \
    --speculative-algorithm DSPARK \
    --speculative-draft-model-path RadixArk/Qwen3.8-27B-DSpark \
    --speculative-dspark-block-size 7 \
    --speculative-draft-model-quantization unquant \
    --mamba-scheduler-strategy extra_buffer \
    --enable-torch-compile --torch-compile-max-bs 4 \
    --num-continuous-decode-steps 2 \
    --reasoning-parser qwen3 \
    --tool-call-parser qwen3_coder \
    --chat-template /tpl/chat-template.jinja \
    --host 0.0.0.0 --port "$PORT"
```

Flags added later by the repo, each with its own measured justification:

| Flag | Why, and the quoted evidence |
|---|---|
| `--sleep-on-idle` (v1.2.6) | "scheduler CPU at idle: 101 % of a core → 1.7 %; module power (nvidia-smi, median over 60 s of idle): 12.1 W → 10.5 W… wake-up TTFT… No wake penalty at all." (post #61) |
| `--disable-flashinfer-autotune` (v1.2) | "FlashInfer re-autotunes kernels at every startup: the same config measured 92 to 111 tok/s at c8 depending on the boot. Every GB10 number in this thread contained that noise, mine included." (post #52) |
| `--cuda-graph-max-bs 8` (v1.2) | "CUDA graphs captured to batch 8 (batches 5-8 ran eager before): +6.5 percent aggregate." (post #52) |
| `--mamba-radix-cache-strategy extra_buffer_lazy --mamba-ssm-dtype bfloat16 --max-mamba-cache-size 96 --max-running-requests 8` | "the GDN state pool no longer silently clamps concurrency at ~6, and bf16 SSM states halve the per-slot memory" (BENCHMARKS.md) |
| `--speculative-algorithm DFLASH2 --speculative-draft-model-path z-lab/Qwen3.8-27B-DFlash2` (v1.2) | replaced DSpark as default: "Every battery cell improves except math (parity), prose included." (post #52) |
| `--kv-cache-dtype fp8_e4m3` | **only for the FP8 targets.** "the NVFP4 checkpoints carry their own KV scales so SGLang picks it up on its own" (README) |

Tuning-sweep results the repo publishes (BENCHMARKS.md):
- `--enable-torch-compile --torch-compile-max-bs 4` → **+1 tok/s**
- `--num-continuous-decode-steps 2` → "less scheduler overhead per token"
- `--speculative-draft-model-quantization unquant`: "bf16 draft; an fp8 draft measures *slower*: acceptance drops more than the bandwidth saved"
- Rejected: DSpark `compact` ragged-verify (−8 %), draft block 9 ("out-of-training-distribution"), single-batch-overlap (neutral)

### 5.4 Env vars

Only four, all Docker plumbing (`HOME`, `TORCHINDUCTOR_CACHE_DIR`, `HF_HOME`,
`HF_HUB_CACHE`), plus `SGLANG_ALLOW_OVERWRITE_LONGER_CONTEXT_LEN=1` in the
optional 1M-context mode. **One env var is explicitly a trap:**

> "One trap worth repeating: do not add `HF_HUB_OFFLINE=1`. SGLang probes for a LongCat config (srt/utils/hf_transformers/config.py, `_try_load_longcat_config`) that doesn't exist in this repo, and offline mode turns the harmless miss into a hard `LocalEntryNotFoundError`. I lost twenty minutes to that."
> — helge, post #10

(Note: our `serve.sh` sets `HF_HUB_OFFLINE=1` and it is fine under vLLM — this is
an SGLang-specific trap, recorded so nobody copies the wrong lesson either way.)

### 5.5 Spec decode, KV dtype, context, attention backend

| Knob | Value | Evidence |
|---|---|---|
| Spec method (v1.0–v1.1) | **DSpark**, block size 7, 1.36B separate drafter, bf16 | launch script; "the MTP head drafts one token at a time, DSpark drafts a 7-token block in one pass of a small 1.4B drafter" (post #3) |
| Spec method (v1.2+) | **DFlash2**, `z-lab/Qwen3.8-27B-DFlash2` | post #52 |
| Measured acceptance | DSpark **1.25–5.42 accepted tokens/step**, content-dependent; MTP (vLLM) **4.35–4.77 accept length**, stable | helge, post #7 |
| KV dtype | **fp8_e4m3**, automatic — the checkpoint declares it | "Both NVFP4 checkpoints declare `kv_cache_quant_algo: FP8`; SGLang's default `--kv-cache-dtype auto` honors it" (SGLang cookbook, quoted in README) |
| KV pool | "**386K tokens shared pool** (fp8 KV), 262K max per request, 96 GDN state slots" | BENCHMARKS.md |
| Context | native **262,144**; optional YaRN 1M mode | README |
| Attention backend | **FlashInfer** (`--attention-backend flashinfer`) | launch script |
| Prefix caching | SGLang radix cache, on by default | BENCHMARKS.md |

**Both KV dtype and attention backend are already identical to ours.** Our
Part D box runs FlashInfer with `kv_cache_dtype=torch.float8_e4m3fn` from the
same class of checkpoint declaration (`ladder.md` step 1 and step 5).

### 5.6 The exact measurement conditions behind 34–38 tok/s

There are **two** instruments in the repo, and the headline moved between them.

**`bench-matrix.sh` — the "frozen battery", the one that is comparable across
engines.** Read from
https://raw.githubusercontent.com/hasso5703/dgx-spark-qwen38/main/bench-matrix.sh:

- **Method**: "two-call delta (80 vs 680 max_tokens, same prompt), which cancels TTFT and needs no streaming support"; `tps = (c2 - c1) / (d2 - d1)` from `usage.completion_tokens`.
- **Sampling**: `"temperature": 0.0` (greedy), non-streaming.
- **Concurrency**: **1** (sequential loop, one probe at a time).
- **Prompts**: 8 fixed single-turn prompts, each ~20–60 tokens, no system prompt, no few-shot. Content types: math (EN), code (EN), code (DE), technical explain (FR), reasoning (FR), free prose (EN/FR/DE).
- **Output length**: the *delta* between an 80-token and a 680-token completion, so ~600 decoded tokens per measurement.
- **Warm-up**: one discarded `"Say OK."` call.
- **Guard**: a cell is refused if `c2-c1 < 50` or `d2-d1 < 2.0 s`.
- **Dependencies**: `bash`, `curl`, `python3` stdlib only. **It runs against any OpenAI-compatible endpoint** (`BASE_URL=` override documented in the header).

**`bench.sh` — the headline instrument.** Streaming, decode net of TTFT, four
probes (code greedy 1200 tok, reasoning greedy 1200 tok, math temp 0.6 2048 tok,
free prose greedy 800 tok), and **the prose probe is excluded from the median**:

> "(Deliberate worst case, NOT in the median: free prose collapses draft acceptance (~1.5-2.2 vs 3.3-5.6)…)"
> — comment in `bench.sh`

So the "50 tok/s greedy median" headline of v1.2 is a **median of three
structured probes with the worst content type removed by design.** The README
says so:

> "The headline **50 tok/s greedy median** is `./bench.sh` (streaming decode rate net of TTFT, the repo's historical headline instrument: v1.0-v1.1 measured ~36-40 on it, v1.2 measures 41-57 per probe). The table below is the harsher one: the frozen battery `./bench-matrix.sh` (two-call wall-clock delta, comparable across engines and boxes)"
> — README.md, "What speed to expect"

**Where 34–38 comes from**, verbatim from the original post:

> "llama.cpp UD-Q4_K_XL + MTP n=3 (tuned): ~27 tok/s real-world, 24-30 on eval-style workloads / vLLM 0.27 NVFP4 + MTP (official recipe): ~24.5 tok/s / SGLang + NVFP4 + DSpark (this setup): ~34 tok/s real-world, 38.0 average on eval-style workloads, 46.7 peak (GSM8K-style)"
> — basbunarhasan, post #1

and the author's own later correction of his headline:

> "The honest confession: my '34 tok/s French' was measured on code and math-reasoning probes only; pure prose was never in my probe set until your comment. Both numbers are real, they just measure different workloads."
> — basbunarhasan, post #11

> "The headline 34-38 tok/s holds for what coding agents actually generate: code, diffs, tool calls, structured reasoning; free-form prose sits at 12-17 tok/s in any language."
> — BENCHMARKS.md

**"Sustained" is not the word this recipe uses.** These are steady-state
decode rates net of prefill, medians of repeats, at concurrency 1. That makes
them directly comparable to our `probe.py perf` numbers — unlike veloGB10's
screenshot-derived "max sustained (code)".

Content dependence, measured on the reference box (BENCHMARKS.md, "greedy, fresh
prompts, decode net of prefill via a two-call delta, accept length read from the
server logs"):

| Content | tok/s | mean accept length |
|---|---:|---:|
| Math word problems, eval-style (temp 0.6) | 43–47 | ~4.9 |
| Code, English prompt | 32.9–40.5 | 3.3 |
| Code, German prompt | 22.9 | 2.6 |
| Technical explanation, French | 18.4 | 2.2 |
| Free prose, English | 16.6 | 2.1 |
| Free prose, French | 13.7 | 1.9 |
| Free prose, German | 12.2 | 1.5–1.7 |
| Real 56K-context agentic session (mixed FR) | 18–23 | 2.2–2.8 |

> "So there are two axes, and **content type dominates**: English free prose is 2× slower than English code on the same setup. Language is the second axis (EN > FR > DE at equal content)."
> — BENCHMARKS.md

### 5.7 Prefill and TTFT

| Metric | Value | Source |
|---|---|---|
| Prefill, SGLang vs vLLM | "vLLM still wins prefill (2.6x, ~1570 vs ~600 tok/s on 14k)" — **at v1.0, before the DFlash2/prefill work** | basbunarhasan, post #3 |
| Prefill, later | "prefill (~3×)" in SGLang's favour on the DSpark config | BENCHMARKS.md, three-way pattern paragraph |
| TTFT, text | **0.22–0.28 s** (SGLang) vs **0.33–0.34 s** (vLLM 0.26.1 + MTP), same box | helge, post #7 |
| Vision TTFT / total per image | 2.185 s / 6.90 s (SGLang) vs 2.646 s / 9.06 s (vLLM), 1920×1200, 2352 prompt tokens, ~147 output tokens | helge, post #7 |
| Cold boot | "First start ~9 min (torch.compile + CUDA graph capture)"; helge measured `load_weight=138.5s, scheduler_e2e=534.3s, target-verify graph capture 308.3s` | post #10, post #7 |

The two prefill claims (vLLM 2.6× faster at v1.0; SGLang ~3× faster later) are
**contradictory across versions and I did not resolve which applies to the
current build** — unverified.

### 5.8 Power and thermals

The only power data in this thread, and it is about **idle**, not load:

> "Watts in idle (no API calls) are 47W (sglang) in comparison with vllm 35W (I tried two diff vllm dockers/quants - speed & tool calls are worse than sglang), it means plus 12W (full idle headless (when no llm model is running) is 25W on DGX ASUS)"
> — alef204, post #56

> "I see similar power draw increase when idle from 37W to 47W on Gigabyte Top Atom"
> — emX0r, post #57

Root cause and fix, both measured:

> "scheduler CPU at idle: 101 % of a core → 1.7 %; module power (nvidia-smi, median over 60 s of idle): 12.1 W → 10.5 W. Your +10-12 W wall readings are consistent with that: a spinning core costs more at the wall than what module telemetry shows."
> — basbunarhasan, post #61, on adding `--sleep-on-idle`

**No under-load power or temperature figure appears anywhere in this thread or
repo** — unverified. (The only single-Spark load figure I have from either
thread is veloGB10's 89.67 W / 84 °C, §2.5.) For reference our box idles
after load at 12.59 W / 50 C with vLLM (`ladder.md`), which is in family with
the 12.1 W module figure above — **our vLLM path does not have the busy-spin
problem.**

### 5.9 Independent replications in the thread

Every one of these is a single DGX Spark / GX10.

| # | Who | Config | Result |
|---|---|---|---|
| #4/#5 | phrogzy | SGLang cookbook flags, `--mem-fraction-static 0.95` | **~22 t/s**; diagnosed as CUDA-graph capture failing at 0.95 on unified memory |
| #7 | helge | this recipe (pinned digest), vs **vLLM 0.26.1rc1 + MTP n=5 on `unsloth/Qwen3.8-27B-NVFP4`** | SGLang: code 32.8, reasoning 28.4, math 30.7, mixed-6 19.5. **vLLM+MTP: code 25.1, reasoning 29.6, math 29.8, mixed-6 24.7** |
| #12 | clawDRude | this recipe, `bench-matrix.sh` | math 42.1, code EN 26.2, code DE 22.5, tech FR 20.6, reasoning FR 32.5, prose EN/FR/DE 18.0/14.2/12.2 |
| #20 | pontostroy | this recipe + `--chunked-prefill-size 4096` | code 40.0, reasoning 41.5, math 50.6, prose 18.5, **greedy median 40.8** |
| #22 | Schnabulator | this recipe, idle box | math 43.0, code EN 35.2, code DE 34.0, tech FR 26.4, reasoning FR 30.6, prose 17.1/14.4/15.0 |
| #51 | **Ama5u** | **vLLM + `unsloth/Qwen3.8-27B-NVFP4` + MTP**, `bench-matrix.sh` | math 34.2, **code EN 22.8**, code DE 21.1, tech FR 17.0, reasoning FR 29.3, **prose EN 16.0**, prose FR 15.8, prose DE 14.8, **average ~21.4** |
| #69 | jeffutter | vLLM nightly, `unsloth` NVFP4 | "I was getting ~23t/s with MTP=3. With dspark I'm getting ~32t/s" |
| #94 | emretoktas_openzeka | RadixArk NVFP4 + DFlash2, sparkrun recipe, CordatusAI tool (128 in / 128 out, 10 rounds/level) | **47.9 TPS at c1**, 27.6 TPS with 389 ms TTFT at c8 |
| #99 | Schnabulator | flash-next target (different model) | greedy median 33.6 |
| BENCHMARKS.md | erikvullings, **vLLM 0.27-dev + RadixArk NVFP4 + RadixArk DSpark** (via `eugr/spark-vllm-docker` mod), idle box | code EN 38.1, code DE 25.3, tech FR 36.8, reasoning FR 39.2, prose EN/FR/DE 16.9/13.1/12.8 |

**Post #51 is the single most important row in this whole document.** It is
`bench-matrix.sh` — the same frozen battery, temperature 0, two-call delta,
concurrency 1 — run against **vLLM serving our exact checkpoint with MTP
speculation on a GB10**. Its answer is **~21.4 tok/s average, 16.0 on English
prose, 22.8 on English code.** Our 16–20 tok/s is inside that distribution.

And the repo's own conclusion about engines, having collected all of it:

> "The honest conclusion: **on identical hardware, quant and drafter, eugr's vLLM path and SGLang land in the same band; engine choice is not the lever, box load and content are.**"
> — BENCHMARKS.md, "vLLM + DSpark, same battery"

> "Independent reproducers on the NVIDIA forum thread (pontostroy, Schnabulator) report the same +8-30 % offset on quiet boxes with this exact config."
> — same

### 5.10 Quality notes (relevant to any switch)

- GSM8K 200: **94.0%** (188/200), "exact parity with the DSpark profile"; IFEval 200: 81.4% prompt-level / 87.4% instruction-level; tool-eval-bench 91/100 (README, "Quality, measured (not claimed)").
- Independent tool-eval-bench scores on this config: 92–94/100 (pontostroy post #6, alef204 post #56).
- Speculative decoding is **not** bit-identical in practice: "At temperature 0 a lossless drafter should reproduce the pure autoregressive model token for token. Measured on 10 prompts: DSpark diverges from the AR ground truth on 10/10, and DFlash2 on 10/10, equally early. Speculative decoding is lossless in exact arithmetic, not in floating point" (post #59).
- Two users abandoned DSpark/DFlash2 for MTP on quality/behaviour grounds: "That's exactly why I favour the MTP flavour instead of SGLang + dspark. I noticed losing a bit of tps (from 31tps to 25 tps) but I get better accuracy and more acceptable output from my agent" (Ama5u, post #49); "I switched back to slower but more reliable vllm + unsloth's NVFP4 + MTP because sglang + radixark's NVFP4 + dflash2 was not delivering specified output clearly defined as instruction" (sword_fish, post #64).
- lm_head precision is a live quality question: SGLang published `RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead` because "pairing FP8 KV cache with a BF16 lm_head gave a significant accuracy improvement" (SGLang on X, quoted in post #92). **Our `unsloth` checkpoint already keeps `lm_head` at FP8, i.e. above NVFP4** — a point in its favour, at the cost of ~0.6 GB/step.

---

## 6. Delta from our Part D baseline — three columns

Ours = `bench/01/vllm/ladder.md` final configuration (step 7).
veloGB10 = QWEN_27B_SETUP.md single-node command (§1.4).
SGLang recipe = `hasso5703/dgx-spark-qwen38` v1.2+ (§5.3).

| Knob | **Ours (Part D)** | veloGB10 single node | SGLang recipe |
|---|---|---|---|
| Engine | vLLM **0.28.0** PyPI aarch64 wheel, Python 3.12.14, torch 2.13.0+cu130 | `gb10_inference` v0.4.0–v0.5.2, Rust+CUDA binary + PTX | **SGLang** in `lmsysorg/sglang:qwen38-27b` @ `sha256:febfb97…`, later a locally built `qwen38-dflash2:v1.2.2` |
| Runtime | **native venv, no Docker, no sudo** | native binary, no Docker | **Docker required**; native explicitly warned against |
| Checkpoint | `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba` | `doth4580/Qwen3.8-27B-NVFP4-FULL` | `RadixArk/Qwen3.8-27B-NVFP4` @ `52d1adc` |
| Weight bytes/step | **22.57 GB** (+0.849 MTP) | 16.29 GB | **21.92 GB** (+3.7–3.9 GB drafter) |
| Quantization | mixed: NVFP4 MLP (layers 0–55), **FP8** attention + `lm_head` + layers 56–63 MLP | `nvfp4-full` (all 4-bit) | mixed: **NVFP4 MLP (all 64) + NVFP4 `lm_head`**, FP8 attention |
| Attention backend | **FlashInfer**, `decode_backend=xqa`, `arch=sm121`, CUTLASS NVFP4 GEMM | hand-written sm_121a PTX | **FlashInfer** (`--attention-backend flashinfer`) |
| Spec decode | **MTP head, n=3**, measured 0.494 acceptance, **2.48 emitted tokens/forward** | DFlash 2 block speculator (`dflash2-auto`), ~2.9→3.5 tok/step | **DSpark block 7 (1.36B, bf16)** → **DFlash2** from v1.2; 1.25–5.42 accepted/step |
| Draft model bytes | 0.849 GB (in-checkpoint) | 3.85 GB | 3.71 GB (DSpark) / 3.85 GB (DFlash2) |
| KV dtype | **FP8** (`float8_e4m3fn`, from checkpoint) | bf16 | **FP8** (`fp8_e4m3`, from checkpoint) |
| max-model-len / context | **65,536** | 262,144 | **262,144** (optional 1,010,000 via YaRN) |
| KV pool | 1,299,017 tokens @ 65k | ~32 GB @ 262k, batch 1 | 386K tokens shared |
| Memory sizing | `--gpu-memory-utilization 0.70` (0.92 default fails) | engine-managed, ~35 GB steady | `--mem-fraction-static 0.50` + docker `--memory 100g`; **>0.50 documented as a freeze risk** |
| Concurrency slots | `--max-num-seqs 8` | `--max-batch 1` | `--max-running-requests 8`, `--cuda-graph-max-bs 4→8` |
| Chunked prefill | on (vLLM default in 0.28.0) | n/a | `--chunked-prefill-size 8192` (4096 measured better by one user), `--disable-prefill-cuda-graph` |
| Compile | vLLM `torch.compile`, 9.4–9.7 s | none (AOT PTX) | `--enable-torch-compile --torch-compile-max-bs 4` (+1 tok/s measured) |
| Scheduler | `--scheduling-policy priority` | continuous batching | `--num-continuous-decode-steps 2`, `--mamba-scheduler-strategy extra_buffer` |
| Determinism | not addressed | soak-tested | **`--disable-flashinfer-autotune`** — "92 to 111 tok/s at c8 depending on the boot" without it |
| Idle power flag | n/a (12.59 W measured) | n/a | **`--sleep-on-idle`** (+10–12 W at the wall without it) |
| Env vars | `PATH`, **`HF_HUB_OFFLINE=1`**, `VLLM_USE_DEEP_GEMM` unset | none | `HOME`, `TORCHINDUCTOR_CACHE_DIR`, `HF_HOME`, `HF_HUB_CACHE`; **`HF_HUB_OFFLINE=1` is a documented trap** |
| Parsers | `--reasoning-parser qwen3`, `--tool-call-parser qwen3_coder` | built-in | **identical**: `--reasoning-parser qwen3 --tool-call-parser qwen3_coder` |
| Chat template | checkpoint's own | built-in | **patched** (`patch-template.py`): `reasoning_effort` high/max→xhigh, minimal→low; mid-conversation system messages |
| Kernel patches | none | whole engine | five sha256-verified overlay files for DFlash2, built into a local image |
| Driver / firmware | 580.173.02, CUDA 13.0, kernel 6.17.0-1032-nvidia | not stated | not stated |
| Hardware | 1× GB10 | 1× GB10 (4× for 125 tok/s) | **1× GB10** |

**Nine of these knobs are already identical between us and the SGLang recipe**:
FlashInfer attention, FP8 KV, the reasoning and tool parsers, prefix caching,
chunked prefill, single GB10, concurrency-1 measurement, greedy sampling, and a
mixed NVFP4/FP8 checkpoint of nearly the same size. That is what makes this the
like-for-like comparison and veloGB10 not.

### 6.1 The arithmetic, redone against this recipe

Their own model (BENCHMARKS.md): 225 GB/s effective ÷ ~20 GB per step ≈ 10–11
steps/s, × accepted tokens/step.

Ours, same model, our numbers: 22.57 GB weights + 0.849 GB MTP head ≈ 23.4 GB
per step → **9.6 steps/s at 225 GB/s** (10.4 at 245, 12.1 at 273 theoretical).
Our measured 16.03–19.86 tok/s ÷ 2.48 emitted-per-forward = **6.46–8.01
forwards/s**, i.e. **67–83 % of the 225 GB/s-derived ceiling.** We are not
leaving a factor of two on the floor in engine efficiency; we are leaving
roughly 20–30 %.

The gap to their 34–38 is therefore almost entirely **accepted tokens per step**:

| Path | steps/s (225 GB/s) | accepted tok/step | → tok/s |
|---|---:|---:|---:|
| Ours, MTP n=3, filler prompts | 6.5–8.0 (measured) | **2.48** (measured) | **16–20** (measured) |
| Ours at roofline, MTP n=3 | 9.6 | 2.48 | ~24 |
| helge's vLLM 0.26.1 + MTP **n=5**, real content | — | **4.35–4.77** (measured) | 25.1–29.8 (measured) |
| This recipe, DSpark/DFlash2, code | 10–11 | 3.3 | 32.9–40.5 |
| This recipe, DSpark/DFlash2, prose | 10–11 | 1.5–2.1 | 12.2–16.6 |

### 6.2 Ranked explanations for our 16–20 tok/s, against THIS recipe

**1. Content type of the probe prompts (largest factor, ~1.4–2.0×).**
Our `probe.py perf` decodes 150 tokens after a deterministic `alphaNNNN` filler
prompt. On this recipe's own axis that is *worse than free prose* — maximally
unpredictable, so acceptance collapses toward 1. Every engine in this thread
lands at 12–20 tok/s on prose and 23–41 on code, on the same box, same day.
Our 16–20 is a prose-or-worse number being compared against code numbers.
**Evidence:** the BENCHMARKS.md content table (§5.6); Ama5u's vLLM+unsloth+MTP
run (post #51) reading 16.0 on prose EN and 22.8 on code EN — a 1.43× spread
inside our own exact stack.

**2. Speculative-decode strength (1.3–1.8×), and it is the one real lever.**
Three separate, quantified opportunities, in order of confidence:
   - **DFlash2 in vLLM.** "dflash2 landed in vllm main yesterday" (jeffutter, post #69, linking https://github.com/vllm-project/vllm/pull/52816). The PR ("[Spec Decode] DFlash2: local convolution + candidate selector") merged **2026-08-21**; **vLLM 0.28.0 was released 2026-08-26** (PyPI upload time), so it is in the wheel we already have — and I confirmed it on disk: `vllm/model_executor/models/qwen3_dflash2.py`, `vllm/v1/worker/gpu/spec_decode/dflash2/`, and `registry.py` line 628 `"DFlash2DraftModel": ("qwen3_dflash2", "DFlash2Qwen3ForCausalLM")`. `z-lab/Qwen3.8-27B-DFlash2` declares exactly that architecture. **Measured gain on our exact checkpoint, by jeffutter on a Spark: "~23t/s with MTP=3 … with dspark I'm getting ~32t/s" (post #69) — 1.39×.**
   - **`num_speculative_tokens` on the MTP head.** helge measured vLLM MTP **accept length 4.35–4.77 at n=5** (post #7) against our 2.48 emitted-per-forward at n=3. Our own step-4 per-position curve (0.724 / 0.487 / 0.272) says position 3 and 4 would still contribute. Counter-evidence: the repo measured `MTP=2` optimal on the *flash* model ("MTP=3 lowers mean acceptance (2.2 -> 1.9)", BENCHMARKS.md) — so this needs an A/B, not an assumption.
   - **DSpark.** `RadixArk/Qwen3.8-27B-DSpark` declares `DSparkDraftModel`, which our vLLM's registry maps to `vllm.models.deepseek_v4:DSparkDeepseekV4ForCausalLM` — a DeepSeek class, not a Qwen one. The forum's working vLLM+DSpark path used `eugr/spark-vllm-docker`'s `radixark-dspark` **mod**, not stock vLLM. **Treat stock-vLLM DSpark as unverified/unlikely.**

**3. Box load and boot variance (1.08–1.30×).**
   > "the repo's published numbers are what a loaded GX10 does; yours are what a quiet one does" (basbunarhasan, post #26); "Independent reproducers … report the same +8-30 % offset on quiet boxes" (BENCHMARKS.md).
   And the boot lottery: "the same config measured 92 to 111 tok/s at c8 depending on the boot" (post #52). Our Part D numbers were taken on a box that had been running loads all morning, from a server whose FlashInfer autotune state we never pinned. **This is free variance we are not currently controlling.**

**4. Engine efficiency (≤1.3×, and smaller than it looks).**
We are at 67–83 % of the 225 GB/s-derived roofline. The recipe's own verdict is
that the engine is not the lever: "on identical hardware, quant and drafter,
eugr's vLLM path and SGLang land in the same band" (BENCHMARKS.md). helge's
head-to-head has vLLM **winning** two of four probes (reasoning 29.6 vs 28.4,
math 29.8 vs 30.7 within noise, mixed-content 24.7 vs 19.5) and losing only
code (25.1 vs 32.8).

**5. Checkpoint weight bytes (1.03×) — negligible here.**
22.57 GB vs 21.92 GB. This was a real factor against veloGB10's 16.29 GB
`nvfp4-full` artifact (§6 table); it is **not** a factor against this recipe.
The only difference that matters is that our `lm_head` is FP8, which SGLang now
argues is the *better* choice for quality (§5.10).

**6. Sampling and reasoning budget — not a throughput factor, but a token-count factor.**
`bench-matrix.sh` runs at `temperature 0.0` with no `reasoning_effort` set;
our checkpoint's `generation_config` pushes temp 1.0 / top_k 20 / top_p 0.95.
"Greedy vs the official temp-1.0 sampling changes almost nothing" (BENCHMARKS.md),
so this affects comparability of *what* is generated, not tok/s.

**Not explanations:** KV dtype (both FP8), attention backend (both FlashInfer),
parsers (identical), max-model-len (KV pool sizing only), `--gpu-memory-utilization`
(and note their equivalent knob has the opposite sign of danger: 0.95 froze a
box, 0.50 is their ceiling — our 0.70 with vLLM's own accounting is fine),
Docker (their constraint, not a performance feature), and hardware.

### 6.3 Transferable to our native vLLM 0.28.0, without Docker or sudo

Ranked by expected gain × confidence. **None of these has been run**; the
estimates are stated with their evidence so they can be falsified cheaply.

| # | Change | Docker/sudo needed? | Expected gain | Evidence |
|---|---|---|---|---|
| 1 | **Measure with `bench-matrix.sh` instead of `probe.py perf` filler prompts** | **No.** bash + curl + python3 stdlib, `BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= ./bench-matrix.sh` | Not a speedup — but expect the *reported* number to move from 16–20 to roughly **16 (prose) – 23 (code), ~21 average** | Ama5u, post #51, same battery, same checkpoint, vLLM+MTP on a GB10: average **21.4** |
| 2 | **Swap MTP for DFlash2**: `--speculative-config '{"method":"dflash","model":"z-lab/Qwen3.8-27B-DFlash2","num_speculative_tokens":7}'` | **No.** Already in the installed wheel (verified on disk); needs a **3.85 GB** download | **+30–40 %** on structured/code content; possibly **negative** on prose | jeffutter, post #69: 23 → 32 t/s on `unsloth/Qwen3.8-27B-NVFP4`. Counter: helge post #7, MTP beats block drafters on mixed prose (24.7 vs 19.5) |
| 3 | **A/B `num_speculative_tokens` 2 / 3 / 4 / 5 on the existing MTP head** | **No.** Restart only | **+0–25 %**, sign unknown | helge measured accept length 4.35–4.77 at n=5 (post #7) vs our 2.48 at n=3; but BENCHMARKS.md found n=2 optimal on a different model |
| 4 | **Control box load and warm state**; re-measure on an otherwise idle box after a fresh server start plus warm-up | **No** | **+8–30 %** | basbunarhasan post #26 and BENCHMARKS.md, quantified above |
| 5 | **Try `RadixArk/Qwen3.8-27B-NVFP4` under vLLM** (21.92 GB download) | **No** — but it is `modelopt`-format `compressed-tensors`; vLLM may or may not load it | **+3 %** at best from bytes; the real reason to try is that it is the checkpoint every number in §5 was measured on | Config comparison in §5.2 |
| 6 | **`--max-num-seqs 1`** for a pure single-stream number, matching their `--max-batch 1` / `--cuda-graph-max-bs 4` intent | **No** | **0–5 %**, unmeasured | veloGB10 QWEN_27B_SETUP.md ("maximum per-request speed"); no vLLM-side evidence |
| 7 | **Raise `--max-model-len` toward 262,144** to match their context envelope | **No**, but costs KV pool | **0 %** on decode; changes what is comparable | Their context is 262K; ours is 64K. Long-prefix ladder shows −13 % at 32K, −28 % at 100K (BENCHMARKS.md, spark-arena data) |

**Needs Docker (blocked until Ryan adds the `docker` group):**

| Change | Why blocked | Expected gain |
|---|---|---|
| The SGLang recipe itself (`lmsysorg/sglang:qwen38-27b` or the locally built `qwen38-dflash2` image) | The whole recipe is a `docker run`; the author explicitly warns that running SGLang natively on GB10 can hard-freeze the box (§5.1). `install.sh --no-service` avoids **sudo**, not Docker | **+60–100 %** on code/math content vs our current number; **~0 %** on prose |
| `--disable-flashinfer-autotune` determinism | SGLang flag; the vLLM equivalent (if any) is unidentified | removes ±8–20 % boot-to-boot noise |
| `--sleep-on-idle` | SGLang flag; vLLM does not busy-spin (our idle is 12.59 W) | n/a for us |
| eugr `radixark-dspark` vLLM mod | it is a Docker image mod | code EN 38.1 measured (erikvullings, BENCHMARKS.md) |

**Needs sudo:** only the systemd unit and the optional cockpit dashboard.
Nothing performance-relevant.

---

## 7. What a follow-up task would need

Nothing below was done. Items needing privileges we do not have on gx10-1 are
flagged **BLOCKED** or **ASK**.

**Disk correction.** An earlier draft of this file said "~25 GiB free disk";
that was wrong — it came from the `available` column of `free -h` (RAM), not
from disk. `df -h /` on 2026-09-04 reports **`/dev/nvme0n1p2  916G  87G  782G
11% /`** (Part A's `bench/01/sysinfo.txt` recorded 812 G available at 57 G used;
the 30 G delta is this task's model and wheel downloads). **Disk is not a
constraint for any download in this file.** The binding constraint is *host RAM*:
94–96 GiB of 121 GiB is in use with the Tier A server up, ~26 GiB available.

### 7.1 Do first — no downloads, no Docker, no sudo (est. 1–2 h)

1. **Run the frozen battery against the existing warm server.**
   ```
   curl -fsSLO https://raw.githubusercontent.com/hasso5703/dgx-spark-qwen38/main/bench-matrix.sh
   chmod +x bench-matrix.sh
   BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=partd ./bench-matrix.sh
   ```
   Bash + curl + `python3` stdlib only; ~10 min for 8 probes × 2 calls. It writes
   `bench-matrix-partd.json`, which is directly comparable to every number in
   §5.9. **This is the single highest-value action in this document** — it turns
   "our 16–20 vs their 34–38" into an apples-to-apples row.
   **Blocked only by the brief's constraint that a benchmark is in progress on
   this box. Do not run it until that server is free.**
2. **A/B `num_speculative_tokens` 2 / 3 / 4 / 5.** Four restarts (~4 min each
   warm), the battery after each. No downloads.
3. **Record box state with each run**: `uptime`, load average, whether anything
   else is running, and time since server start — because §6.2 item 3 says that
   is worth 8–30 %.

### 7.2 DFlash2 under our native vLLM (est. 1 h + 3.85 GB)

4. `hf download z-lab/Qwen3.8-27B-DFlash2 --revision 50307d4c4cde6860d4eee73e2547cd786fe8e8a4`
   (3.85 GB, one `model.safetensors` + `config.json`; ungated, no token — same
   as the target checkpoint was).
5. Restart the Tier A server with
   `--speculative-config '{"method":"dflash","model":"z-lab/Qwen3.8-27B-DFlash2","num_speculative_tokens":7}'`
   replacing the MTP block, then run the battery.
   - Verified present in our wheel: `qwen3_dflash2.py`, the `dflash2` speculator,
     and `registry.py`'s `DFlash2DraftModel` mapping. **Not verified: that it
     loads against an NVFP4 target on sm_121.** A failure is a result.
   - Record `vllm:spec_decode_num_*` counters the same way `probe.py mtp` does,
     so acceptance is comparable to our 0.494 / 2.48.
   - Keep the MTP configuration reproducible: if DFlash2 wins on code and loses
     on prose (which the thread predicts), the answer for Hexapod may be
     workload-dependent, and that decision belongs to Part E.

### 7.3 The RadixArk checkpoint (est. 1 h + 21.9 GB)

6. `hf download RadixArk/Qwen3.8-27B-NVFP4 --revision 52d1adc5f38aa5ebf099c29ed7025ba34cfbb854`.
   Disk is fine (782 G free). Serve it under vLLM with our flag set and run the
   battery. Expected gain from bytes alone is ~3 %; the value is that it removes
   the checkpoint as a variable against every number in §5.
   **Risk:** it is `quant_method: modelopt`, not `compressed-tensors`; vLLM
   0.28.0 may reject it. A failed load is a result.

### 7.4 BLOCKED items

7. **Docker.** The SGLang recipe cannot be run at all without it (`ryan` is not
   in the `docker` group and has no sudo — `ladder.md`, "What is untested").
   **ASK Ryan** whether to add the group. If he does, the no-sudo path is
   `./install.sh --no-service && ./run.sh` and needs **~84 GB free disk** per the
   README (~39 GB under `$HOME`, ~45 GB on the Docker partition) — available.
   Budget ~9 min for the first boot (torch.compile + graph capture) and expect
   the whole 121 GiB box to be committed to it, so **the Tier A vLLM server must
   be stopped first**: "GB10 shares memory with the host. Two inference servers
   do not fit, even when their ports differ" (helge, post #10).
8. **ASK / supply chain.** Both recipes involve third-party artifacts: a pinned
   public Docker image plus five sha256-verified overlay files (SGLang path), or
   an unsigned single-developer binary (veloGB10 path). Both should get Ryan's
   sign-off before running, and neither should run as root.
9. **`sudo`** is needed only for the systemd unit and the cockpit dashboard —
   nothing performance-relevant. Not worth asking for.
10. **TP=2 / TP=4** (veloGB10 §6.3 item 8) remains blocked and, per this thread,
    pointless for latency anyway: "Two Sparks at TP=2 land in the same 34-40
    tok/s band as one Spark. Batch-1 decode is latency-bound… Don't cluster for
    latency." (BENCHMARKS.md).

### 7.5 What to record either way

- Content-typed decode (the 8-probe battery), never a single number.
- Acceptance: `vllm:spec_decode_num_accepted_tokens_total / num_draft_tokens_total`
  and emitted-per-forward, per content type. Acceptance is the whole story in
  both threads.
- Box state and time-since-start, per §6.2 item 3.
- Power and temperature under load. Neither thread has a single-Spark
  *under-load* power figure for the SGLang recipe; ours would be the first, and
  it matters more to the robot than tok/s does.
- Host `free -h` floor during a long prefill — the SGLang side measured
  "~0.27 GiB per 1k tokens beyond ~90K" of growth on their flash lane
  (BENCHMARKS.md); our 64K envelope has not been probed that way.

---

## 8. Bottom line for the design

- `DESIGN-SUMMARY.md` 6.3's "28 to 38 tok/s" for Qwen3.8-27B on one GB10 is
  **the `hasso5703/dgx-spark-qwen38` headline, and it is a code/math/structured
  number**: "The headline 34-38 tok/s holds for what coding agents actually
  generate… free-form prose sits at 12-17 tok/s in any language" (BENCHMARKS.md).
  The expectation is sound but must be read with its content type attached.
- The like-for-like row for our stack already exists in that thread: **vLLM +
  `unsloth/Qwen3.8-27B-NVFP4` + MTP on a GB10, on the frozen battery, averages
  ~21.4 tok/s** — 16.0 on English prose, 22.8 on English code (Ama5u, post #51).
  Our 16–20 on filler prompts sits inside that. **We are not broken; we are
  measuring the slowest content type with the weakest speculator.**
- The recipe's own conclusion is that the engine is not the lever: "on identical
  hardware, quant and drafter, eugr's vLLM path and SGLang land in the same
  band; engine choice is not the lever, box load and content are."
- The three changes worth trying, in order, all **native, no Docker, no sudo**:
  the frozen battery as the instrument; **DFlash2 spec decode, which is already
  in our installed vLLM 0.28.0** and was measured at 23 → 32 tok/s on our exact
  checkpoint; and an idle-box, warm-server re-measurement worth 8–30 %.
- Docker remains the one blocked door, and it is worth roughly +60–100 % on
  code-shaped content — but only after the three free changes above are
  measured, because two of them may close most of that gap on their own.
- The veloGB10 sections (§1–§4) stand, with one correction folded in: against
  **this** recipe the checkpoint weight-bytes argument is worth 3 %, not 44 %.
  It was only large against veloGB10's leaner `nvfp4-full` artifact.
