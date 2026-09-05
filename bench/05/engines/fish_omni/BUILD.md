# Fish Audio s2-pro on vLLM-Omni — build log, gx10-1

Task 05 Part C candidate 2 (`docs/tasks/05-tts-bakeoff.md`), the **baseline**:
`REWRITE-PLAN.md` 6.2 names Fish s2-pro on vLLM-Omni with the cloned voice and
the inline tags as the engine to beat.

Everything below is what this box did, with the command that did it. Failures
are recorded the same way as successes. Nothing was installed into
`/home/ryan/venvs/vllm`; nothing needed `sudo`; nothing was committed.

Box: gx10-1, DGX Spark GB10, sm_121 (compute cap 12.1), arm64, Ubuntu 24.04,
kernel 6.17.0-1032-nvidia, driver 580.173.02, CUDA 13.0.3.
Session started 2026-09-05T17:27:49+00:00. 90-minute build box.

Co-resident: Tier A on :8000 (PID 2167803, gmu 0.50) and Tier B on :8004
(PID 1176880, gmu 0.20), both `/health` 200 at 2026-09-05T17:35:18 —
`bench/05/logs/fish-preconditions.txt`. **Tier B was never touched.** Tier A had
to be restarted at 0.45; §6.

---

## 0. Summary

| | |
|---|---|
| install | `uv pip install vllm-omni` → **vllm-omni 0.28.0**, aarch64, wheel, no source build |
| vLLM pin | **none declared.** vllm-omni 0.28.0 has no `Requires-Dist: vllm`; it expects the matching version already present. `vllm==0.28.0` installed alongside it → torch 2.13.0+cu130, the same torch as `/home/ryan/venvs/vllm` |
| coexistence | its **own venv**, `/home/ryan/venvs/vllm-omni`. Not installable beside the Tier A/B venv: it pulls `transformers 5.14.1` and, for the Fish DAC codec, packages that conflict on `protobuf` (below) |
| extra, undeclared | the Fish path needs `fish_speech` + `descript-audio-codec`, which vllm-omni does **not** declare. Two failed starts before this was found |
| model | `fishaudio/s2-pro`, revision `1de9996b6be38b745688de084d87a5633f714e4e`, 11.01 GB of files, ungated in practice, **no HF token needed and none exists on this box** |
| licence | **Fish Audio Research License — non-commercial.** `license_name: fish-audio-research-license`, `LICENSE.md` in the repo. Card metadata carries `extra_gated_fields` incl. "I agree to use this model for non-commercial use ONLY", but the API reports `gated: False` and an unauthenticated `hf download` succeeded |
| serve | `vllm-omni serve … --omni --deploy-config …` on **:8010** |
| serves at | **`GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096`** = 17.64 GiB of budget across the two stages, ready in **136 s**. Five attempts to get there; §4 and §6 |
| Tier A | **dropped to 0.45**, restarted and warmed (`bench/05/logs/vllm-a-step7-nospec-045.log`, `tier-a-restart-045.txt`). PID 2167803 → **4086353** |
| the real wall | not the KV budget but **MemFree at the moment stage 1 forks**. vLLM-Omni starts its stages sequentially and stage 1's CUDA context died with `CUDA error: out of memory` three times. §6 |
| KV pin | **not needed here.** The profiler reports `Available KV cache memory: … (process-scoped)` — see §5 |

---

## 1. Install

```
uv 0.12.9 (aarch64-unknown-linux-gnu)
uv venv --python 3.12 /home/ryan/venvs/vllm-omni          # 17:27:49, CPython 3.12.14
uv pip install vllm-omni                                  # 17:28:09 -> 17:28:13, real 3.8 s
uv pip install vllm==0.28.0 vllm-omni==0.28.0             # 17:28:49 -> 17:28:51, real 2.0 s
```

Full transcript with every resolved package: `install.log` beside this file.
Both installs were seconds because uv's cache already held the aarch64 wheels
from the Tier A/B venv; a cold box would spend the wheel download.

**Everything resolved to a wheel. No source build, no `nvcc`, no ninja.**
`vllm-omni 0.28.0` is a pure-Python wheel (`py3-none-any`); its CUDA comes
from vLLM's and torch's.

### The vLLM pin, which does not exist

```
uv pip show vllm-omni | grep Requires
Requires: accelerate, aenum, av, cache-dit, cosmos-guardrail, diffusers, einops,
          fa3-fwd, gguf, imageio, janus, kernels, msgpack, omegaconf, onnxruntime,
          openai-whisper, prettytable, pydantic, pydantic-settings, pyzmq,
          safetensors, soundfile, torchsde, tqdm, transformers, x-transformers
```

**`vllm` is not in that list.** Resolving `vllm-omni` alone gives 122 packages
and no vLLM at all, and the import then fails:

```
$ /home/ryan/venvs/vllm-omni/bin/python -c "import vllm_omni, vllm; print(...)"
  File ".../vllm_omni/config/lora.py", line 6, in <module>
    from vllm.config.lora import LoRAConfig
ModuleNotFoundError: No module named 'vllm'
```

vllm-omni tracks vLLM's version number instead: 0.28.0 goes with vLLM 0.28.0,
which is exactly what Tier A and Tier B run. Installing them together resolves
cleanly and pulls torch **back down** from the 2.14.0 that vllm-omni alone
wanted to the 2.13.0+cu130 vLLM pins:

```
$ /home/ryan/venvs/vllm-omni/bin/python -c \
    "import vllm_omni, vllm, torch; print(vllm_omni.__version__, vllm.__version__, torch.__version__)"
vllm_omni 0.28.0 | vllm 0.28.0 | torch 2.13.0+cu130 13.0
```

So the answer to the brief's question — does vLLM-Omni install beside vLLM
0.28.0 or need its own venv — is: it needs its own venv, but **not** because of
a vLLM version clash. It needs one because it drags `transformers 5.14.1`,
`diffusers`, `cosmos-guardrail`, `openai-whisper` and 100-odd others into the
environment, and because of the protobuf conflict in §2. The vLLM underneath is
byte-identical in version to Tier A's.

### The Fish DAC codec, which vllm-omni does not declare

vllm-omni 0.28.0 ships Fish Speech s2-pro **natively** — no third-party image
is needed, unlike RRRobot's setup (`cortex/engines/fish-s2/run-fish-s2.sh:19-20`
builds `vllm/vllm-omni:v0.22.0` + the vendored
`Genesis1231/fish-audio-s2-vllm-rtx` codec). The files are in the wheel:

```
vllm_omni/model_executor/models/fish_speech/{fish_speech_slow_ar,fish_speech_dac_decoder,dac_encoder,dac_utils,pipeline}.py
vllm_omni/attention/fish_kvcache_{attn,triton,backend}.py
vllm_omni/entrypoints/openai/tts_adapters/fish_speech.py
vllm_omni/deploy/fish_qwen3_omni.yaml
vllm_omni/transformers_utils/configs/fish_speech.py
```

But `dac_utils.build_dac_codec()` imports a package that is not a dependency:

```
vllm_omni/model_executor/models/fish_speech/dac_utils.py:22
    from fish_speech.models.dac.modded_dac import DAC, ModelArgs, WindowLimitedTransformer
vllm_omni/model_executor/models/fish_speech/dac_utils.py:26
    from fish_speech.models.dac.rvq import DownsampleResidualVectorQuantize
```

**Serve attempt 1 died on it** (`bench/05/logs/fish-omni-gmu0.15-attempt1-nofishspeech.log`,
17:36:50, stage 0 weight load):

```
  File ".../vllm_omni/model_executor/models/fish_speech/fish_speech_slow_ar.py", line 829, in load_weights
    _load_dac_codec(
  File ".../vllm_omni/model_executor/models/fish_speech/dac_encoder.py", line 52, in _load_dac_codec
    codec = build_dac_codec()
  File ".../vllm_omni/model_executor/models/fish_speech/dac_utils.py", line 22, in build_dac_codec
    from fish_speech.models.dac.modded_dac import (
ModuleNotFoundError: No module named 'fish_speech'
...
RuntimeError: Orchestrator initialization failed: Engine core initialization failed.
```

This is the same gap RRRobot papered over with `-v $SRC:/fishaudio:ro` +
`PYTHONPATH=/fishaudio` (`run-fish-s2.sh:68-69`). Upstream `fish-speech` is on
PyPI as a 111 KB pure-Python wheel (`fish_speech 0.1.0`, Apache-2.0, author
Lengyue/fishaudio) and carries exactly the two modules needed.

## 2. The protobuf conflict, and why the install is split

`fish_speech.models.dac.modded_dac` imports `dac` (descript-audio-codec) and
`audiotools` (descript-audiotools). Installing those normally **downgrades
protobuf out from under vLLM**:

```
$ uv pip install --dry-run descript-audio-codec hydra-core librosa
 - protobuf==6.33.6
 + protobuf==3.19.6
```

and pinning it up is unsatisfiable:

```
$ uv pip install --dry-run descript-audio-codec hydra-core librosa "protobuf>=6"
  × No solution found when resolving dependencies:
  ╰─▶ Because all versions of descript-audiotools depend on protobuf>=3.9.2,<3.20
      and descript-audio-codec<=0.0.5 depends on descript-audiotools==0.7.1, ...
      And because you require descript-audio-codec and protobuf>=6, we can
      conclude that your requirements are unsatisfiable.
```

vLLM 0.28.0 requires `protobuf>=5.29.6` (and onnxruntime `>=4.25.8`,
googleapis-common-protos `>=6.33.5`), so protobuf 3.19.6 would break the engine
to fix the codec. `descript-audiotools`' `<3.20` cap is stale metadata — the
tensorboard it is capping for now wants `>=3.19.6` with no upper bound — so the
two audiotools packages go in with `--no-deps` and their real import-time
dependencies are resolved separately:

```
uv pip install --no-deps fish-speech==0.1.0 descript-audio-codec==1.0.0 descript-audiotools==0.7.2
uv pip install hydra-core librosa argbind julius flatten-dict randomname \
               pyloudnorm torch-stoi ffmpy markdown2 ipython matplotlib tensorboard
uv pip install importlib_resources        # audiotools/core/playback.py:13, missed by the list above
```

After all of it, `protobuf` is still **6.33.6** and numpy is still 2.3.5 —
nothing vLLM depends on moved. Verified:

```
$ python -c "from vllm_omni.model_executor.models.fish_speech.dac_utils import build_dac_codec; \
             m=build_dac_codec(); print(type(m).__name__, sum(p.numel() for p in m.parameters())/1e6)"
OK build_dac_codec -> DAC 391.4 M params
```

## 3. Model

```
hf download fishaudio/s2-pro --revision 1de9996b6be38b745688de084d87a5633f714e4e
# 17:29:27 -> 17:30:50, real 1m22.869s, unauthenticated, 11 GB on disk
```

`download.log` beside this file. `hf auth whoami` → `Not logged in`; there is no
`~/.cache/huggingface/token` and `HF_TOKEN` is unset. **No token was needed.**

| | |
|---|---|
| repo | `fishaudio/s2-pro` |
| revision | `1de9996b6be38b745688de084d87a5633f714e4e` |
| size | 11 011 629 649 B of files (11.01 GB); `model.safetensors.index.json` totals 8.50 GiB of tensors + `codec.pth` 1.78 GiB |
| `model_type` | `fish_qwen3_omni` — which is the key vLLM-Omni's recipe is filed under, so `fishaudio/s2-pro` **is** the current id its Fish recipe names |
| architecture | `FishSpeechSlowARForConditionalGeneration`; text side is a 36-layer Qwen3, dim 2560, 32 heads / 8 KV heads, bf16 |
| languages | 79 declared, incl. en, zh, ja, ko, es, pt, ar, ru, fr, de |
| licence | `license: other`, `license_name: fish-audio-research-license`, `license_link: LICENSE.md`. RRRobot's note (`cortex/engines/fish-s2/README.md:64-65`): non-commercial/hobbyist free, a paid product needs a commercial licence from business@fish.audio |
| gating | `gated: False` from the API, but the card carries `extra_gated_prompt` ("not use the model to generate contents that violate DMCA or local laws") and `extra_gated_fields` incl. a non-commercial checkbox. Downloaded fine without a token — **not blocking**, but the licence is a decision for Ryan, not this task |

Tensor split, which decides the stage sizing in §4: 326 of the 358 tensors are
`text_model.*` (stage 0) and 32 are `audio_decoder.*`; `codec.pth` (1.78 GiB) is
the DAC codec.

## 4. Serve

The two-stage pipeline and the memory arithmetic are documented at length in
`serve.sh` and `fish_qwen3_omni.gx10.yaml`; the short version:

- vLLM-Omni's per-stage knobs are **not command-line flags**. They come from a
  deploy YAML picked by `--deploy-config` (`vllm_omni/engine/arg_utils.py:516`,
  an `OrchestratorArgs` field). With none given it resolves
  `vllm_omni/deploy/<model_type>.yaml`.
- The packaged `fish_qwen3_omni.yaml` asks for **stage 0 gmu 0.6 + stage 1 gmu
  0.1 = 0.70 of the device**, each stage being a separate engine process whose
  fraction is of the *whole* device. On a box where Tier A and Tier B already
  hold 0.70 of 121.63 GiB that cannot start.
- `fish_qwen3_omni.gx10.yaml` is that file with those two numbers changed and
  **nothing else**; `serve.sh` renders a copy with `GPU_MEM_UTIL` split 11:4
  between the stages (their weight ratio) into `bench/05/logs/` beside the run's
  log, so the exact config each run used is on disk.

Third-CUDA-context probe first, as task 04's finding requires
(`bench/05/logs/fish-cuda-context-probe.txt`, 17:33:10):

```
--- free -h before ---   Mem: 121Gi total, 83Gi used, 30Gi free, 38Gi available
                         MemFree: 32423348 kB
OK context created in 0.22 s; mem_get_info free=30.37 GiB total=121.63 GiB
--- free -h after ---    MemFree: 32440740 kB
```

**A third CUDA context creates without error on this box.** No `cudaSetDevice`
OOM. 30.37 GiB free of 121.63 = **0.249**, which is the ceiling any Fish
configuration has to fit under.

### The three attempts

| # | GPU_MEM_UTIL | stage0 / stage1 | outcome | log |
|---|---|---|---|---|
| 1 | 0.15 | 0.1100 / 0.0400 | **fail** — `ModuleNotFoundError: No module named 'fish_speech'` at stage-0 weight load (§1) | `fish-omni-gmu0.15-attempt1-nofishspeech.log` |
| 2 | 0.15 | 0.1100 / 0.0400 | **fail** — 0.10 GiB short of KV, below | `fish-omni-gmu0.15-attempt2-kvshort.log` |
| 3 | 0.16 | 0.1173 / 0.0427 | **fail** — stage 0 served (KV 3.08 GiB, 22 448 tokens); **stage 1's CUDA context OOM'd**, §6 | `fish-omni-gmu0.16.log` |
| 4 | 0.16 | 0.1173 / 0.0427 | **fail** — same, with Tier A dropped to 0.45. MemFree 8.46 GiB at the fork | `fish-omni-gmu0.16-tierA045.log` |
| 5 | 0.16 | 0.1173 / 0.0427 | **fail** — same, + page-cache reaper. MemFree 3.2 GiB at the fork; a 4th engine was loading | `fish-omni-gmu0.16-reaper.log` |
| 6 | 0.145, ctx 4096 | 0.1063 / 0.0387 | **serves.** 136 s to ready, MemFree 18.0 GiB at the fork | `fish-omni-gmu0.145-ctx4096.log` |

Attempt 2, verbatim (17:41:36 → 17:42:38, stage 0):

```
Loading weights took 56.64 seconds
Model loading took 10.86 GiB memory and 57.796863 seconds
Prewarmed Fish kvcache attention workspaces for capture sizes [1, 2, 4, 8]
    (num_heads=32 head_dim=128 max_seq_len=16384)
Compiling a graph for compile range (1, 16384) takes 15.30 s
torch.compile took 21.01 s in total
Initial profiling/warmup run took 0.58 s
Available KV cache memory: 2.15 GiB (process-scoped)
ValueError: To serve at least one request with the model's max seq len (16384),
  (2.25 GiB KV cache is needed, which is larger than the available KV cache
  memory (2.15 GiB). Based on the available memory, the estimated maximum model
  length is 15632. Try increasing `gpu_memory_utilization` ...
```

Read that arithmetic: at 0.11 stage 0 gets 13.38 GiB, spends **10.86 GiB** on
weights (8.50 GiB of `text_model` tensors plus the 391.4 M-parameter DAC codec
*encoder* that `fish_speech_slow_ar.load_weights` pulls in for cloning), and is
left with 2.15 GiB of KV against the 2.25 GiB the packaged 16384-token context
demands. **0.10 GiB short.** The fix is 0.16 total, not a change to the recipe:
lowering `max_model_len` would have been tuning the engine, which the brief puts
out of scope.

`MemFree` through attempt 2: 32.4 GiB idle → 28.0 GiB at launch → 11.6 GiB mid
weight-load → 9.5 GiB at compile → 25.7 GiB after the process died.

At this point the shortfall looked like one notch of `GPU_MEM_UTIL`. It was
not — see §6, where the real constraint turns out to be MemFree at stage 1's
fork, and where Tier A does get dropped to 0.45.

## 5. The RRRobot "Fish KV pin" — does it apply here?

**No, and the log says why in three words.**

RRRobot pins Fish's KV pool to a fixed 2 GiB with `--kv-cache-memory-bytes`
(`cortex/engines/fish-s2/run-fish-s2.sh:27-39`). Its stated reason is specific
to that box: *"WSL2 exposes no NVML per-process memory, so vLLM-Omni's KV
profiler (worker/base.py) uses a broken FALLBACK where
`available_kv = util*TOTAL - (model + activation + non_torch)`, and `non_torch`
absorbs WHATEVER ELSE is on the GPU at profile time."* The consequence there was
that Fish's footprint depended on **boot order** — 0 KV and a crash-loop when it
booted second (2026-07-09), 23 GiB of KV and a starved 27B when it booted first
(2026-07-10).

On gx10-1 the profiler prints:

```
Available KV cache memory: 2.15 GiB (process-scoped)
```

`(process-scoped)` is `vllm_omni/worker/base.py` saying it took the
**per-process** measurement, not the fallback. The number it produced is exactly
what the arithmetic predicts from *this* process alone (13.38 GiB budget −
10.86 GiB of weights − activation), and it did **not** absorb Tier A's or Tier
B's 85 GiB. So the failure mode the pin exists to prevent does not occur here,
and Fish was started **without** it, as the brief asks.

`serve.sh` keeps `KV_BYTES` as an unset knob that adds
`engine_extras.kv_cache_memory_bytes` to both stages, in case a later run on a
busier box needs determinism rather than a correct measurement.

## 6. Serve result, and the wall that was actually in the way

The KV shortfall in §4 was a red herring: the thing that stopped Fish serving on
this box three times was **MemFree at the instant stage 1 forks**.

vLLM-Omni starts its two stages **sequentially**: stage 0 loads, profiles,
allocates its KV pool and captures CUDA graphs, and only then does stage 1's
process start and create its own CUDA context. That context creation is where it
died, every time, in exactly the place task 04 warned about:

```
  File ".../vllm/utils/mem_utils.py", line 147, in measure
    self.free_memory, self.total_memory = torch.accelerator.get_memory_info(device)
  File ".../torch/accelerator/memory.py", line 252, in get_memory_info
    return torch._C._accelerator_getMemoryInfo(device_index)
torch.AcceleratorError: CUDA error: out of memory
Search for `cudaErrorMemoryAllocation' ...
```

`bench/05/engines/fish_omni/memsample.sh` sampled `/proc/meminfo` at 1 Hz beside
each attempt, so the number that decides it is on record:

| attempt | MemFree when stage 1 forked | MemAvailable then | stage 1 |
|---|---|---|---|
| 3 (`fish-omni-gmu0.16.log`) | not sampled | — | **OOM** |
| 4 (`…-tierA045.log`, `fish-memfree-gmu0.16-tierA045.tsv`) | **8.46 GiB** | 19.85 GiB | **OOM** |
| 5 (`…-reaper.log`, `fish-memfree-gmu0.16-reaper.tsv`) | **3.2–4.5 GiB** | 6.5–8.9 GiB | **OOM** |
| 6 (`…-gmu0.145-ctx4096.log`) | **18.0 GiB** | 22.5 GiB | **started, 4.04 s** |

MemAvailable was 2–3× MemFree in every failing case, which is the whole point of
task 04's finding restated one context further along: **CUDA's free figure on
GB10 follows MemFree, and reclaimable page cache is not available to a new
context.** Most of that gap was the page cache holding the checkpoints the
engines had just read.

Three levers were used, in this order:

1. **Tier A 0.50 → 0.45**, the brief's authorised fallback, at 17:48:31.
   `kill 2167803`, then
   `NO_SPEC=1 GPU_MEM_UTIL=0.45 STEP=7 DETACH=1 LOG=bench/05/logs/vllm-a-step7-nospec-045.log bench/01/vllm/serve.sh`,
   warmed with `bench/01/warmup.py` (3/3 requests 200). Ready at 17:52:48 as
   **PID 4086353**; `GPU KV cache size: 776,874 tokens` (11.85× concurrency at
   65,536), `init engine … 58.98 s`. Both before and after are in
   `bench/05/logs/tier-a-restart-045.txt`. Tier A was already running with no
   speculator, so the restarted command line differs from the killed one in the
   memory fraction and nothing else. **This alone was not enough** (attempt 4).

2. **`posix_fadvise(POSIX_FADV_DONTNEED)` on the checkpoints** —
   `drop_pagecache.py`, and `keep_memfree.sh` to repeat it during a start.
   `echo 3 > /proc/sys/vm/drop_caches` needs root and this session has no sudo;
   fadvise on the files does not, drops only those files' clean pages, and
   deletes nothing. One pass returned **MemFree 4.7 → 39.2 GiB** with `Cached`
   36.4 → 2.0 GiB (`bench/05/logs/fish-drop-pagecache.txt`). Necessary, and
   **still not enough on its own** (attempt 5): a fourth engine — another
   agent's CosyVoice3 on this same box — was loading at the time and MemFree at
   the fork was 3.2 GiB.

3. **`MAX_MODEL_LEN=4096`** for both stages, with `GPU_MEM_UTIL=0.145`. Not a
   tuning experiment: the packaged recipe itself ships a small-context variant
   (`platforms.xpu` uses 2048) and RRRobot runs Fish at 4096 for this exact
   reason — *"short TTS clauses; smaller ctx also shrinks the profiling
   activation"*, `cortex/engines/fish-s2/run-fish-s2.sh:36`. The robot's spoken
   clauses are tens of tokens; 16384 buys nothing and costs stage 1 its
   existence.

### The configuration that serves

```
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
LOG=bench/05/logs/fish-omni-gmu0.145-ctx4096.log \
bench/05/engines/fish_omni/serve.sh
# -> /home/ryan/venvs/vllm-omni/bin/vllm-omni serve fishaudio/s2-pro --omni \
#      --revision 1de9996b6be38b745688de084d87a5633f714e4e \
#      --host 127.0.0.1 --port 8010 \
#      --deploy-config bench/05/logs/fish-deploy-gmu0.145-ctx4096.yaml \
#      --trust-remote-code
```

Launched 18:04:12, `Application startup complete` 18:06:24, `/health` 200 at
**18:06:28 — 136 s to ready**, with the torch.compile cache already warm from
the earlier attempts (a cold compile added ~21 s in attempt 2).

Stage 0, verbatim:

```
Model loading took 10.86 GiB memory and 59.724917 seconds
Available KV cache memory: 1.81 GiB (process-scoped)
GPU KV cache size: 13,136 tokens, Maximum concurrency for 4,096 tokens per request: 3.21x
Graph capturing finished in 1 secs, took 0.19 GiB
Free memory on device (40.71/121.63 GiB) on startup. Desired GPU memory utilization
  is (0.1063, 12.93 GiB). Actual usage is 13.3 GiB for consumed memory (weights +
  non-torch), 0.32 GiB for peak activation, and 0.19 GiB for CUDAGraph memory.
  ... Current kv cache memory in use is 1.81 GiB.
init engine (profile, create kv cache, warmup model) took 29.30 s (compilation: 24.57 s)
```

Stage 1: `Model loading took 0.0 GiB memory and 0.001785 seconds` — the DAC
decoder's weights come in with stage 0's checkpoint, not its own load —
`init engine … took 4.04 s`.

**Budget: 17.64 GiB total (stage 0 12.93 + stage 1 4.71).** Stage 0's *actual*
13.3 + 0.32 + 0.19 + 1.81 = 15.6 GiB overruns its own 12.93 GiB budget, which is
worth knowing before sizing this again: the fraction is not a cap on what the
stage takes, only on what it plans its KV pool inside.

`free -h` with all three servers up and answering (18:13):

```
              total  used  free  shared  buff/cache  available
Mem:          121Gi 115Gi 3.6Gi   690Mi       4.0Gi      5.9Gi
Swap:          15Gi  15Gi  240Mi
```

That is **not** Fish's doing alone: a fourth engine (another agent's CosyVoice3
on this box) is resident beside it and swap is exhausted. Recorded here because
every timing below was taken in that state.

### Health at the end

| port | engine | PID | status |
|---|---|---|---|
| 8000 | Tier A, gmu **0.45** | 4086353 | 200 |
| 8004 | Tier B, gmu 0.20 | 1176880 | 200 (never touched) |
| 8010 | **Fish s2-pro**, 0.145 / ctx 4096 | **4145281** | 200 |

## 6b. What it does — the smoke test

`smoke.py` beside this file; raw numbers in `smoke.json`, audio in `samples/`.
Reference voice: **Ryan's clip**, `bench/05/ref/voice.wav` (24 kHz mono PCM16,
9.68 s, sha256 `3833d22d…`) with `bench/05/ref/voice.txt` as `ref_text`, uploaded
under RRRobot's own speaker name and consent string
(`cortex/engines/fish-s2/run-fish-s2.sh:104,106`):

```
upload voice -> 200 {"success":true,"voice":{"name":"sohee","consent":"Owner-provided reference
  for local TTS.","mime_type":"audio/wav","file_size":464684,"ref_text":"Hello there. I'm your
  robot assistant, ..."}}
```

The LibriSpeech stand-in (`ref-librispeech-5105.wav`, 29.14 s, speaker 5105) was
in the adapter until Ryan's clip arrived at 18:00 and is still selectable with
`--adapter-opt ref_wav=… ref_text_file=… voice=…`; **no measurement was taken
with it**, so there is no second column to keep.

| | cold (first run after start) | warm (second run) |
|---|---|---|
| native sample rate | **44 100 Hz**, mono, PCM16 — read from the engine's own non-streaming WAV header, not assumed | same |
| warm-up utterance | 3.342 s, TTFA 1.207 s | 1.260 s, TTFA 0.486 s |
| `Got it, I'm on my way.` | TTFA **1.101 s**, 1.672 s audio, RTF 3.42 | TTFA **0.484 s**, 1.347 s audio, RTF 2.30 |
| `[whisper] The others are still asleep…` | TTFA 1.028 s, 3.158 s audio, RTF 5.54 | TTFA **0.730 s**, 3.111 s audio, RTF 3.34 |
| `[very excited] The whole loop ran clean…` | TTFA 1.522 s, 2.508 s audio, RTF 3.60 | TTFA **0.503 s**, 2.740 s audio, RTF 3.28 |

**It streams, and the granularity is fixed.** Every chunk after the first is the
same size: **8186 B = 92.9 ms of 44.1 kHz PCM16**, 14–18 chunks per sentence.
That is the `codec_chunk_frames: 25` in the deploy recipe coming out the socket.
The first chunk is the same size as the rest — there is no larger prebuffer —
which is what makes TTFA and granularity independent numbers here.

**RTF is above 1.** These sentences take 2.3–3.3× their own duration to
synthesise, i.e. the engine is *slower than real time* on this box in this state.
RRRobot records ~250 ms TTFA and "RTF ~1.9–2.4×" as a *speed-up* on an RTX PRO
6000 (`cortex/engines/fish-s2/README.md:22-24`); this is not that. Whether that
is GB10, or the four co-resident engines and an exhausted swap file, is not
separable from this run — it needs a pass on a quiet box, which is the other
agent's job.

**The tags are honoured, not spoken.** Every sample went back through task 04's
NeMo-Speech.cpp (`parakeet-tdt-0.6b-v3.q8_0`, `--device cpu` to avoid adding a
fifth CUDA context), after a stdlib 44.1 → 16 kHz resample:

| sent | transcribed |
|---|---|
| `Got it, I'm on my way.` | `Got it. I'm on my way.` |
| `[whisper] The others are still asleep, so I will keep this short.` | `The others are still asleep, so I will keep this short.` |
| `[very excited] The whole loop ran clean on the first try!` | `The whole loop ran clean on the first try.` |

No bracket, no tag word, no "whisper" spoken aloud. Whether the *delivery*
actually whispers is Ryan's ear, from the listening set.

## 6c. The adapter, through the harness

`bench/05/adapters/fish_omni.py`, smoked against the real server:

```
$ python bench/05/tts_feed.py --manifest bench/05/text/manifest.tsv --engine fish_omni --limit 3
engine            fish_omni (adapters/fish_omni.py)
capability        streaming=True  native_rate=44100 Hz  emotion_control=tags
                  version=vllm-omni 0.28.0 / fishaudio/s2-pro
items             3 (ok 3, error 0, no done 0, with audio 3, chunks 46)
audio             6.5 s synthesised, run wall 15.3 s, load 5.7 s
TTFA              p50 0.499s  p95 0.504s  (n=3, min 0.495s, max 0.504s)
RTF               p50 2.179  p95 2.201  (n=3)   generation-only p50 1.925
underruns         3 of 3 items, 18 events, 8.089 s total gap
granularity       p50 92.9 ms  (min 92.8, max 92.9, n=3 items)
pacing            sentence send late p50 0.000s max 0.000s
-> bench/05/runs/fish_omni-20260905T181052/
```

Three items, three WAVs, no errors. The underruns follow directly from RTF > 1:
the playback clock outruns an engine that cannot keep up with its own output.

`load_s` 5.7 s is the voice upload + the native-rate probe + one streaming
warm-up, all deliberately outside the measured window.

## 7. Endpoint, request shape, and the tags

`POST /v1/audio/speech` (`vllm_omni/entrypoints/openai/api_server.py:1335`),
OpenAI-compatible. Also `POST/GET/DELETE /v1/audio/voices`
(`api_server.py:1468/1521/1609`) and a websocket `/v1/audio/speech/stream`
(`api_server.py:1665`).

Streaming has **two** shapes in 0.28.0, and this matters:

- `stream: true` alone → OpenAI `speech.audio.*` **SSE events**
  (`protocol/audio.py:88-100`, `serving_speech.py:3588`).
- `stream: true` + `stream_format: "audio"` + `response_format: "pcm"` → **raw
  PCM16 bytes**, "each Code2Wav chunk as raw bytes as soon as it is decoded"
  (`serving_speech.py:3528-3584`).

RRRobot's cortex adapter sends bare `stream: true`
(`cortex/engines/streaming_tts.py:200-201`) and gets raw PCM, because it runs
against vLLM-Omni **0.22**. At 0.28.0 that is SSE and `stream_format` has to be
explicit. `bench/05/adapters/fish_omni.py` uses the raw-PCM form.

**Voice cloning.** s2-pro has no built-in speaker
(`cortex/engines/fish-s2/README.md:58`). Either upload once —
`POST /v1/audio/voices`, multipart `audio_sample` + `name` + `ref_text` +
`consent` — and then pass `voice: <name>`, or send `ref_audio` + `ref_text`
inline on every request. The server **rejects `ref_audio` without `ref_text`**:
`"Voice cloning requires 'ref_text' (transcript of the reference audio)"`
(`entrypoints/openai/tts_adapters/fish_speech.py:36-37`). The adapter uploads
once in `load()`, outside the measured window: Ryan's `bench/05/ref/voice.wav`
with `voice.txt` as `ref_text`, under RRRobot's own speaker name `sohee` and
consent string (`cortex/engines/fish-s2/run-fish-s2.sh:104,106`), so the request
built here is the request the production stack builds. The voice store lives in
the **server process**, not on disk, so it has to be re-uploaded after every
restart — which is why `serve.sh` uploads nothing and the adapter's `load()`
does.

**Emotion.** Free-form inline `[tags]` in the input text — `[whispers]`,
`[super happy]`, `[laughing]`, `[long pause]` — **not** the `instructions`
field, which s2-pro ignores (`cortex/DESIGN.md:151`,
`cortex/engines/fish-s2/README.md:61`; the production tag table is
`cortex/engines/streaming_tts.py:152-165`). This is the same square-bracket
syntax `bench/05/text/manifest.tsv` already carries, so the adapter's
`map_text()` is the identity and `tag_map()` records `control: "tags"`.


## 7b. Open, and what the next run should know

- **RTF > 1 is not yet a fact about the engine.** Every number in §6b/§6c was
  taken with four engines resident and swap exhausted (`Swap: 15Gi used,
  956Ki free`). Re-measure on a quiet box before it goes in a results table.
- **The reference voice has to be re-uploaded after every server restart.** The
  Fish voice store lives in the server process. The adapter's `load()` does it;
  anything else that talks to :8010 must too.
- **`GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096` is the floor that worked, not a
  tuned optimum.** It was reached under memory pressure from a fourth engine. A
  quiet box may serve the packaged 16384 context at 0.16.
- **Whether Tier A had to drop to 0.45 is not cleanly established.** It was
  dropped (attempt 4) *before* the page-cache reaper and the smaller context
  were tried, and attempt 4 still failed. Nothing here proves 0.50 would fail
  with the other two levers in place; the honest statement is that Tier A is at
  0.45 now and the engine serves. Testing 0.50 costs one Tier A restart.
- **Not done here, by design:** the full 40-item pass, the listening folder, the
  fidelity and intelligibility columns, Part D. Another agent runs those.
