# Candidate 1: parakeet.cpp on the GX10 (arm64, CUDA 13, sm_121)

Task 04 Part C candidate 1, the RRRobot baseline, rebuilt from source on
`gx10-1`. Nothing about the workstation build was inherited: the CUDA
architecture, the model files and the teardown behaviour were all re-tested
here (`CLAUDE.md`, "Rules for the GX10 session"). The scoping that chose this
source and these models is `bench/04/scoping.md` §1.

**Result: PASS.** Build 2 min 4 s, zero warnings. Streaming through the C-API
runs on CUDA and emits partials and the model's `<EOU>` event; the offline TDT
model runs on CUDA batch-only. Three defects found, all recorded below with
the verbatim error: the CLI's own `--stream` path segfaults on CUDA (the
C-API path used by the adapter does not), NVIDIA's GGUFs will not load, and
the process aborts at exit.

Everything below was run between 05:57 and 06:15 UTC on 2026-09-05 with both
vLLM tiers up and two other agents building on the same box, so wall times are
contended and are marked where it matters.

---

## 0. Versions on the box

```
$ nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv
name, driver_version, compute_cap
NVIDIA GB10, 580.173.02, 12.1
$ gcc --version | head -1
gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0
$ g++ --version | head -1
g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0
$ cmake --version | head -1
cmake version 3.28.3
$ /usr/local/cuda/bin/nvcc --version | tail -2
Cuda compilation tools, release 13.0, V13.0.88
Build cuda_13.0.r13.0/compiler.36424714_0
$ nproc
20
$ uname -r
6.17.0-1032-nvidia
```

`ninja` is not installed; the default Makefile generator was used. No sudo was
used and no system package was installed.

## 1. Source, pinned

```
$ mkdir -p /home/ryan/build && cd /home/ryan/build
$ git clone --recursive https://github.com/mudler/parakeet.cpp parakeet.cpp
Submodule path 'third_party/ggml': checked out 'e705c5fed490514458bdd2eaddc43bd098fcce9b'
CLONE_WALL 5.87 s
$ cd /home/ryan/build/parakeet.cpp
$ git checkout e75de9b6b9b688fd293aa22f7e27aa724ea286f8
HEAD is now at e75de9b mel: skip zero-weight filterbank entries in the mel projection (#64)
$ git submodule update --init --recursive
$ git -C third_party/ggml log -1 --format="%H %ci"
e705c5fed490514458bdd2eaddc43bd098fcce9b 2026-05-25 12:40:17 +0300
$ du -sh /home/ryan/build/parakeet.cpp
83M
```

| | |
|---|---|
| Repo | `https://github.com/mudler/parakeet.cpp` (MIT) |
| Pinned commit | `e75de9b6b9b688fd293aa22f7e27aa724ea286f8`, 2026-08-18 |
| Relation to a release | one commit after tag `v0.5.0` (`1bfbebfaaf493866f49597cd3b7901959d395c60`, 2026-08-01); the extra commit is a mel-filterbank change, which is on the accuracy path, so the tip was pinned rather than the tag |
| ggml submodule | `e705c5fed490514458bdd2eaddc43bd098fcce9b`, reported by the build as `ggml version 0.13.0`, `ggml commit e705c5fe-dirty` (the `-dirty` is parakeet.cpp's vendored state, not a local edit) |
| `parakeet-cli --version` | `parakeet-cli 0.0.1` (the CMake default; `PARAKEET_VERSION` was not set) |

The commit is written to `/home/ryan/build/parakeet.cpp/COMMIT` so the adapter
can report it in `summary.json`.

RRRobot cloned the same repo with **no pin at all**
(`cortex/engines/BUILD-parakeet-cpp.md:20`), so "the baseline" was never a
fixed artefact. This pin is.

## 2. The build

```
$ cd /home/ryan/build/parakeet.cpp
$ export PATH=/usr/local/cuda/bin:$PATH
$ export CUDACXX=/usr/local/cuda/bin/nvcc
$ cmake -B build \
    -DCMAKE_BUILD_TYPE=Release \
    -DPARAKEET_GGML_CUDA=ON \
    -DCMAKE_CUDA_ARCHITECTURES=121 \
    -DPARAKEET_BUILD_CLI=ON \
    -DPARAKEET_SHARED=ON
$ cmake --build build -j 16
```

Every flag, and why:

| Flag | Why |
|---|---|
| `-DCMAKE_BUILD_TYPE=Release` | the documented build type; without it CMake picks no optimisation |
| `-DPARAKEET_GGML_CUDA=ON` | forwards `GGML_CUDA` to the vendored ggml — this is the only switch that turns the CUDA backend on (README "CMake options") |
| `-DCMAKE_CUDA_ARCHITECTURES=121` | GB10 is **sm_121**, not the sm_120 RRRobot built for (`cortex/engines/BUILD-parakeet-cpp.md:23`) |
| `-DPARAKEET_BUILD_CLI=ON` | `parakeet-cli`, for `info` / `transcribe` / `bench` |
| `-DPARAKEET_SHARED=ON` | `libparakeet.so`, the C-API the adapter binds through ctypes |
| `-j 16` | not 20: two other agents were building at the same time |

`GGML_NATIVE` was left at its default (on), so `-mcpu=native` is used. Nothing
was passed to work around anything; this is the standard CUDA build the
project documents, which is what Part C's "out of scope" section requires.

### 2.1 The architecture flag, and what CMake did with it

`121` is accepted and ggml rewrites it to the CUDA 13 family form itself:

```
-- Found CUDAToolkit: /usr/local/cuda/targets/sbsa-linux/include (found version "13.0.88")
-- The CUDA compiler identification is NVIDIA 13.0.88
-- Replacing 121 in CMAKE_CUDA_ARCHITECTURES with 121a
-- Replacing 121-real in CMAKE_CUDA_ARCHITECTURES_NATIVE with 121a-real
-- Using CMAKE_CUDA_ARCHITECTURES=121a CMAKE_CUDA_ARCHITECTURES_NATIVE=121a-real
-- CUDA host compiler is GNU 13.3.0
-- Including CUDA backend
-- ggml version: 0.13.0
-- ggml commit:  e705c5fe-dirty
```

So the family form is `121a` and the build system produces it from plain
`121`; hand-writing `sm_121a` is not needed. Configure took **2.458 s**.

Two configure-time notes, neither fatal:

```
-- Could NOT find NCCL (missing: NCCL_LIBRARY NCCL_INCLUDE_DIR)
-- Warning: NCCL not found, performance for multiple CUDA GPUs will be suboptimal
```
Single GPU, so irrelevant.

```
-- Performing Test HAVE_DOTPROD - Failed
-- Performing Test HAVE_SVE - Failed
-- Performing Test HAVE_MATMUL_INT8 - Failed
-- Performing Test HAVE_FP16_VECTOR_ARITHMETIC - Failed
-- Performing Test HAVE_FMA - Success
-- Adding CPU backend variant ggml-cpu: -mcpu=native
```
ggml's ARM feature probes fail for everything except FMA under `-mcpu=native`
with gcc 13.3 on this part. That only shapes the **CPU** backend, and the CPU
backend is the fallback path here, but it is worth knowing before anyone
quotes a parakeet.cpp CPU number from this box: it is an un-vectorised build.

### 2.2 Build time and warnings

```
$ cmake --build build -j 16
real	2m4.038s
user	24m58.520s
sys	2m0.473s
```

**2 minutes 4 seconds wall**, 25 minutes of CPU, *while two other agents were
compiling on the same 20 cores*. On an idle box it would be faster, not
slower. Single-architecture (`121a`) codegen is most of why this is minutes
and not an hour.

```
$ grep -ci warning /home/ryan/build/parakeet-build.log
0
```

**Zero compiler warnings**, and in particular **no "unsupported architecture"
or PTX-version warning of any kind** — `grep -iE "unsupported|deprecat|sm_|architecture"` over
the full build log returns nothing. nvcc 13.0.88 accepts `121a` without
complaint. Full log: `/home/ryan/build/parakeet-build.log`.

Artefacts:

```
build/libparakeet.so                                        603,768 B
build/examples/cli/parakeet-cli                             152,512 B
build/examples/server/parakeet-server
build/third_party/ggml/src/ggml-cuda/libggml-cuda.so.0.13.0
build/third_party/ggml/src/libggml-{base,cpu}.so.0.13.0
```

## 3. Models

Downloaded to `/home/ryan/build/parakeet-models/` at pinned revisions with
plain `curl`, no `hf` client, no token (all repos ungated). Every file's
sha256 was recomputed locally and **matches the LFS oid the Hub API reports**,
so the download is verified end to end.

```
$ curl -sL -O "https://huggingface.co/mudler/parakeet-cpp-gguf/resolve/bf0af9f425fa01809cadec671b3cb672709d13e9/<file>"
$ curl -sL -O "https://huggingface.co/nvidia/nemotron-speech-streaming-en-0.6b/resolve/ebe59e5a817142986528bbbee5dba8db7b38ed50/nemotron-speech-streaming-en-0.6b.q8_0.gguf"
$ curl -sL -O "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/resolve/541d1f99c6b0c3cd0b11a95167540bb8edefd82b/parakeet-tdt-0.6b-v3.q8_0.gguf"
$ sha256sum *.gguf | tee SHA256SUMS
```

| File | Repo @ revision | Bytes | sha256 | Loads? |
|---|---|---|---|---|
| `realtime_eou_120m-v1-f16.gguf` | `mudler/parakeet-cpp-gguf` @ `bf0af9f425fa01809cadec671b3cb672709d13e9` | 266,517,952 | `d1a2b12f12b8a096a57499c9111ed13b442a2b786e17a292c168be45088f0edc` | **yes** |
| `nemotron-3.5-asr-streaming-0.6b-f16.gguf` | same | 1,484,324,992 | `b64413c3886edf2b45eb3e757f911f1bc8020b7cf157622cd0bd0452c6d84aac` | **yes** |
| `tdt-0.6b-v2-f16.gguf` | same | 1,404,218,656 | `f8df7f5dc7b9ceb5cd0637a81194aab5d93022ace555ce81c8969c7a694b8f3d` | **yes** |
| `nemotron-speech-streaming-en-0.6b.q8_0.gguf` | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` | 699,872,960 | `d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d` | **NO** — §5.2 |
| `parakeet-tdt-0.6b-v3.q8_0.gguf` | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` | 713,975,456 | `e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e` | **NO** — §5.2 |

Total download 4.57 GB, about 8 minutes on this link, run concurrently with
the build.

### 3.1 What the models say about themselves

```
$ build/examples/cli/parakeet-cli info <model>
```

| | `realtime_eou_120m-v1` | `nemotron-3.5-asr-streaming-0.6b` | `tdt-0.6b-v2` |
|---|---|---|---|
| arch | `rnnt` | `rnnt` | `hybrid_tdt_ctc` |
| d_model / layers / heads | 512 / 17 / 8 | 1024 / 24 / 8 | 1024 / 24 / 8 |
| conv norm | `layer_norm` | `layer_norm` | `batch_norm` |
| vocab / blank | 1026 / 1026 | 13087 / 13087 | 1024 / 1024 |
| att_context | `[70,1] chunked_limited` | `[56,3] chunked_limited` | `[-1,-1] regular` |
| causal ds / conv | true / true | true / true | false / false |
| streaming | **enabled** — chunk `[9,16]`, shift `[9,16]`, pre-enc cache `[0,9]`, last-channel cache 70, `valid_out_len` 2 | **enabled** — chunk `[25,32]`, shift `[25,32]`, pre-enc cache `[0,9]`, last-channel cache 56, `valid_out_len` 4 | *(absent)* |
| tdt durations | — | — | `[0,1,2,3,4]` |

Two things follow directly. The **EOU model's vocab is 1026** — it is the only
one of the three with room for `<EOU>`=1024 and `<EOB>`=1025, which is exactly
what `docs/parity.md:32,438` says, and it is why the 0.6B streaming model
cannot produce an end-of-utterance signal no matter how it is driven. And the
TDT model reports `att_context [-1,-1] regular` with no streaming block, which
is the machine-readable form of "offline only".

### 3.2 Load time and memory, per model

Measured in a fresh process per model, `free -m` before and after, and
`nvidia-smi --query-compute-apps` for the process's own device footprint.
Both vLLM tiers were up throughout (19,678 MiB and 57,865 MiB of other
agents' and tiers' allocations were resident).

| Model | `parakeet_capi_load` | host `used` delta | this process on the GPU |
|---|---|---|---|
| `realtime_eou_120m-v1-f16` | **0.354 s** | +242 MiB | **424 MiB** |
| `nemotron-3.5-asr-streaming-0.6b-f16` | **0.978 s** | +744 MiB | **1,585 MiB** |
| `tdt-0.6b-v2-f16` | **0.960 s** | +525 MiB | **1,509 MiB** |

GB10's memory is unified, so the `nvidia-smi` column and the `free` column are
two views of the same pool; the `nvidia-smi` figure is the honest one for
"what this engine costs". Running the streaming model and the TDT rescore
together, as RRRobot does, is about **3.1 GB** — a fraction of the ~27 GiB the
brief budgets.

## 4. Running it

### 4.1 Offline / batch, CUDA — works

```
$ build/examples/cli/parakeet-cli transcribe \
    --model /home/ryan/build/parakeet-models/tdt-0.6b-v2-f16.gguf \
    --input /home/ryan/corpora/librispeech/wav/1089-134686-0015.wav \
    --decoder tdt
ggml_cuda_init: found 1 CUDA devices (Total VRAM: 124545 MiB):
  Device 0: NVIDIA GB10, compute capability 12.1, VMM: yes, VRAM: 124545 MiB
[parakeet] pk::Backend using device: CUDA0
ggml_backend_cuda_graph_compute: CUDA graph warmup complete
but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.

real	0m1.392s
```

Through the C-API, on a 10.555 s clip, excluding load: **0.254 s, RTF 0.024**.
Punctuated and cased, as RRRobot's notes claim for the TDT family.

### 4.2 Cache-aware streaming, CUDA, through the C-API — works

The C-API streaming session (`parakeet_capi_stream_begin` / `_feed` /
`_finalize` / `_drain_events`) is what `bench/04/adapters/parakeet_cpp.py`
uses, and it is the same surface RRRobot's engine binds
(`cortex/engines/parakeet_cpp_stt.py:49,159-163`). Fed in 80 ms chunks on a
10.555 s clip:

| Model | partials | stream wall (excl. load) | RTF | EOU |
|---|---|---|---|---|
| `realtime_eou_120m-v1-f16` | 31 | 1.827 s | 0.173 | **yes**, one event, `kind=1024` (`<EOU>`) |
| `nemotron-3.5-asr-streaming-0.6b-f16` | 25 | 1.505 s | 0.143 | none |

Partials arrive at the model's own chunk cadence, not the feed cadence: the
120M model emits every ~2 frames (0.16 s) and the 0.6B every ~4 (0.32 s).
Transcript, 120M:

```
  [partial @0.80s] 'the'
  [partial @1.12s] 'the dull'
  [partial @1.44s] 'the dull light'
  ...
  [partial @10.08s] '... to spread abroad its widening tail'
FINAL: the dull light fell more faintly upon the page whereon another equation
       began to unfold itself slowly and to spread abroad its widening tail
```

The 0.6B model returns punctuated and cased text with an inline language tag,
exactly as `cortex/engines/BUILD-parakeet-cpp.md:80-81` describes:

```
FINAL: The dull light fell more faintly upon the page whereon another equation
       began to unfold itself slowly and to spread abroad its widening tail. <en-US>
```

The adapter strips `<en-US>` (`--adapter-opt strip_tags=0` keeps it).

### 4.3 The EOU signal: where it actually lands

This is the answer the gateway needs, and it is narrower than the README
suggests.

- Only `parakeet_realtime_eou_120m-v1` produces one. Confirmed by vocab size
  (1026 vs 13087 / 1024) and by measurement: 3/3 utterances on the 120M model,
  0/3 on the 0.6B.
- The event does **not** arrive through `parakeet_capi_stream_feed`'s
  `*eou_out` bitmask during the feed loop. It arrives on the typed queue,
  drained **after `parakeet_capi_stream_finalize`**. That is why the adapter
  drains `parakeet_capi_stream_drain_events` both per feed and again after
  finalize.
- Its `time_sec` and `frame` fields come back **zero** on the finalize path:
  `kind=1024 frame=0 t=0.00s`. So the engine says *that* an EOU happened, not
  *when*. The adapter records the raw fields as `eou_model_time_s` /
  `eou_frame` and falls back to the harness's audio clock for
  `audio_time_s`. Anyone using the EOU as a turn-end vote should know the
  model's own timestamp is not available on this path.
- Measured EOU latency after end of speech on three LibriSpeech clips:
  **0.008 / 0.008 / 0.038 s** — but that number is an artefact of the corpus,
  not a property of the model. LibriSpeech utterances end the instant speech
  ends, so there is no trailing silence in which an endpointer could fire
  early, and the EOU necessarily lands at finalize. On Ryan's Part F recordings,
  which have real trailing silence, the same measurement is the meaningful one.
  The CLI's CPU streaming path prints `[EOU @ 10.56s]` on the same clip, i.e.
  at the last chunk, which agrees.

## 5. Three defects, verbatim

### 5.1 `parakeet-cli --stream` segfaults on CUDA (the C-API does not)

```
$ build/examples/cli/parakeet-cli transcribe \
    --model /home/ryan/build/parakeet-models/realtime_eou_120m-v1-f16.gguf \
    --input /home/ryan/corpora/librispeech/wav/1089-134686-0006.wav --stream
[stream] ggml_cuda_init: found 1 CUDA devices (Total VRAM: 124545 MiB):
  Device 0: NVIDIA GB10, compute capability 12.1, VMM: yes, VRAM: 124545 MiB
[parakeet] pk::Backend using device: CUDA0
Segmentation fault (core dumped)
```

```
$ gdb -q -batch -ex run -ex bt --args build/examples/cli/parakeet-cli transcribe \
    --model .../realtime_eou_120m-v1-f16.gguf --input .../1089-134686-0006.wav --stream
Thread 1 "parakeet-cli" received signal SIGSEGV, Segmentation fault.
0x0000fffff7f50014 in pk::MelKernel::MelKernel(pk::ModelLoader const&) () from .../libparakeet.so
#0  pk::MelKernel::MelKernel(pk::ModelLoader const&)
#1  pk::run_stream_over_pcm(pk::StreamingSession&, pk::ModelLoader const&, ...)
#2  cmd_transcribe(int, char**)
#3  main
```

Scope, established by test:

| path | device | result |
|---|---|---|
| CLI `--stream`, 120M EOU model | CUDA | **SIGSEGV** |
| CLI `--stream`, 0.6B nemotron | CUDA | **SIGSEGV** |
| CLI `--stream`, both models | cpu (`PARAKEET_DEVICE=cpu`) | works, prints `[EOU @ 10.56s]` |
| CLI offline `transcribe` | CUDA | works |
| **C-API `parakeet_capi_stream_*`** | **CUDA** | **works** |

`run_stream_over_pcm` (`src/streaming.cpp:241`) builds its own `MelFrontend`
after the model is loaded; `MelKernel`'s constructor
(`src/mel.cpp:16,36,57`) pulls `preprocessor.featurizer.window` and `.fb`
back to the host through `pk::weight_to_host_f32`
(`src/backend.cpp:381`). The C-API's streaming session takes a different
route and does not crash. The commit pinned here is literally
"mel: skip zero-weight filterbank entries in the mel projection" (PR #64), the
newest change to that constructor, which makes it the first thing to bisect
against `v0.5.0` if anyone wants the CLI path.

**Impact on this task: none.** The adapter uses the C-API, which is also what
RRRobot's engine uses. The CLI is only needed for `info` and offline
`transcribe`, both of which work on CUDA. Recorded because a build that
"passes" while one of its documented entry points segfaults is not a pass to
report silently, and because it is a real upstream bug on this hardware.

### 5.2 NVIDIA's own GGUFs will not load: two incompatible GGUF dialects

```
$ build/examples/cli/parakeet-cli info \
    /home/ryan/build/parakeet-models/nemotron-speech-streaming-en-0.6b.q8_0.gguf
failed to load /home/ryan/build/parakeet-models/nemotron-speech-streaming-en-0.6b.q8_0.gguf
$ build/examples/cli/parakeet-cli info \
    /home/ryan/build/parakeet-models/parakeet-tdt-0.6b-v3.q8_0.gguf
failed to load /home/ryan/build/parakeet-models/parakeet-tdt-0.6b-v3.q8_0.gguf
```
and through the C-API, `parakeet_capi_load` returns NULL with an **empty**
`parakeet_capi_last_error` (itself a small upstream nit).

The reason, read straight out of the GGUF key-value header with a stdlib
parser:

```
nemotron-speech-streaming-en-0.6b.q8_0.gguf   gguf v3  tensors=653 kv=46
  general.architecture                asr
  asr.head_type                       rnnt
  asr.encoder.d_model                 1024
  asr.encoder.att_context_style       chunked_limited
  asr.rnnt.vocab_size                 1025
  asr.tokenizer.type                  sentencepiece_bpe
  ...
parakeet-tdt-0.6b-v3.q8_0.gguf                gguf v3  tensors=701 kv=47
  general.architecture                asr
  asr.head_type                       tdt
```

NVIDIA's files declare `general.architecture = "asr"` and namespace every key
under `asr.*`. mudler's converter writes `parakeet.arch` and namespaces under
`parakeet.*` (`scripts/convert_parakeet_to_gguf.py:180,216-277`). They are
**two different GGUF dialects that happen to share the container format.**
NVIDIA's GGUFs are published for **`NVIDIA/NeMo-Speech.cpp`**, which their
model cards name explicitly, not for mudler's runtime.

Consequences, and they are the load-bearing ones for Part E:

1. The English `nemotron-speech-streaming-en-0.6b` — the model RRRobot actually
   streams with — **cannot be used with mudler/parakeet.cpp from NVIDIA's
   published GGUF**. Getting it into this runtime requires the `.nemo` →
   `parakeet.*` GGUF conversion RRRobot did
   (`cortex/engines/convert-stt-model.sh`), which needs `nemo_toolkit[asr]`
   in a venv — i.e. it inherits candidate 2's whole dependency question. It is
   *not* in mudler's supported-model list either (`bench/04/scoping.md` §1.4).
2. The measurable "nemotron cache-aware streaming 0.6B" in this runtime is the
   **multilingual** `nemotron-3.5-asr-streaming-0.6b`, which is supported,
   published as GGUF, and validated at WER 0 vs NeMo. That is what the
   streaming numbers here are.
3. `NVIDIA/NeMo-Speech.cpp` (scoping §5, candidate 5) is the runtime that reads
   these files, and it ships a `linux-aarch64-cuda13` binary. That is now a
   sharper reason to run candidate 5 than "one more streaming engine": it is
   the only way to measure RRRobot's actual English streaming checkpoint on
   this box without building the NeMo Python stack.

### 5.3 The process aborts at exit (teardown only)

```
Thread 1 received signal SIGABRT
#2  ggml_abort ()                                  libggml-base.so.0
#3  ggml_cuda_error(char const*, ...)              libggml-cuda.so.0
#4  ggml_backend_cuda_buffer_free_buffer(...)      libggml-cuda.so.0
#5  ggml_backend_buffer_free ()                    libggml-base.so.0
#6  ggml_gallocr_free ()                           libggml-base.so.0
#7  pk::Backend::~Backend ()                       libparakeet.so
#8  std::unique_ptr<pk::Backend, ...>::~unique_ptr ()
#9  __run_exit_handlers (status=0, ...)            libc
```

Exit code 134, **after** all work is done and all output is written. This is
the same fault RRRobot documented on the workstation
(`cortex/engines/BUILD-parakeet-cpp.md:82-83`) and worked around the same way;
it reproduces here, so that workaround is confirmed rather than inherited. The
adapter registers an `atexit` handler at `load()` time — LIFO means it runs
last, after `stream_feed.py` has written `utterances.jsonl` and
`summary.json` — which flushes and calls `os._exit(0)`. `--adapter-opt
exit_hack=0` disables it and shows the abort. `shutdown()` deliberately does
not call `parakeet_capi_free`, because freeing the CUDA buffers is exactly what
aborts; the OS reclaims the device.

### 5.4 Not a defect, but recorded: CUDA init OOM under contention

```
CUDA error: out of memory
  current device: 0, in function ggml_cuda_init at
  .../third_party/ggml/src/ggml-cuda/ggml-cuda.cu:308
  cudaSetDevice(id)
.../ggml-cuda.cu:102: CUDA error
```

Seen **six times** across the smoke tests, always at `cudaSetDevice` — i.e.
before a single weight was allocated — and always cleared by retrying. The
device at the moment of one failure:

```
$ nvidia-smi --query-compute-apps=pid,used_memory --format=csv
pid, used_gpu_memory [MiB]
42621,   449 MiB   /usr/libexec/gnome-remote-desktop-daemon
1177096, 19678 MiB VLLM::EngineCore                       (Tier B)
2168105, 57865 MiB VLLM::EngineCore                       (Tier A)
2185242,  3620 MiB /home/ryan/venvs/nemo/bin/python bench/04/stream_feed.py --engine nemo_canary
$ free -h | sed -n 2p
Mem:  121Gi total  91Gi used  24Gi free  30Gi available
```

81.6 GB of the 124.5 GB device pool held by the two vLLM tiers, a fourth
context already open for candidate 2's Canary pass, **30 GiB of host memory
still reported as available** — and `cudaSetDevice` for a fifth context
returns `out of memory`. GB10's memory is unified, so context creation
competes with the vLLM tiers and with every other engine for one pool, and
**creating the context itself can fail, not just the allocation**; `free -h`
does not predict it.

That is a direct data point for Part D and for `REWRITE-PLAN.md` §9's "two
vLLM processes contend" row: on this box the failure mode of an extra CUDA
context is a hard `cudaSetDevice` OOM at start-up, not graceful degradation.
Two consequences:

- `run.sh smoke` now retries on exactly this signature
  (`in function ggml_cuda_init`), six times with a 45 s backoff, printing the
  device's occupancy each time. It is a scheduling problem between sessions,
  not a build failure, and it should not be reported as one.
- Any full pass must confirm the engine came up before it trusts a timing,
  and Part D's with-and-without-STT comparison has to be run when no other
  candidate session holds the device, or the "without STT" arm is not the
  control it claims to be.

## 6. Reproducing

`run.sh` in this directory does the build, the download-and-verify, and the
smoke runs. Everything it does is listed above; it exists so the sequence is
one command and so the environment variables are in exactly one place.

```
bench/04/engines/parakeet_cpp/run.sh build      # clone at the pin + cmake + make
bench/04/engines/parakeet_cpp/run.sh models     # download and verify sha256
bench/04/engines/parakeet_cpp/run.sh info       # parakeet-cli info on each model
bench/04/engines/parakeet_cpp/run.sh smoke      # 3 utterances, stream and tdt
bench/04/engines/parakeet_cpp/run.sh env        # print the exports for a full pass
```

The harness calls, verbatim:

```
$ cd bench/04
$ export PARAKEET_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
$ export PARAKEET_MODEL=/home/ryan/build/parakeet-models/nemotron-3.5-asr-streaming-0.6b-f16.gguf
$ export PARAKEET_LANG=en-US
$ python3 stream_feed.py --engine parakeet_stream --manifest corpus/manifest.tsv --limit 3

$ export PARAKEET_TDT_MODEL=/home/ryan/build/parakeet-models/tdt-0.6b-v2-f16.gguf
$ python3 stream_feed.py --engine parakeet_tdt --manifest corpus/manifest.tsv --limit 3
```

## 7. Smoke-test output

`--limit 3`, both vLLM tiers up, two other agents active. `stderr` filtered of
ggml's per-graph `CUDA graph warmup complete` chatter only.

### `parakeet_stream`, `nemotron-3.5-asr-streaming-0.6b-f16`

```
[2026-09-05T06:11:25+00:00] engine=parakeet_stream adapter=adapters/parakeet_stream.py
    streaming=True rows=3 subset=all gap=1.0s chunk=80ms
    1/3 1089-134686-0006       audio 10.55s feed 10.58s partials  25 final 0.072s eou -
    2/3 1089-134686-0012       audio 11.64s feed 11.64s partials  28 final 0.019s eou -
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials  13 final 0.019s eou -
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 66)
audio             28.0 s fed, run wall 30.3 s
partial latency   p50 -0.000s  p95 -0.000s  (n=66, mean -0.000s, max -0.000s)
final latency     p50 0.019s  p95 0.067s  (n=3, mean 0.037s, max 0.072s)
EOU latency       n/a
pacing            feed overrun p50 0.000s p95 0.026s max 0.029s; worst chunk late p95 0.325s max 0.352s
```

### `parakeet_stream`, `realtime_eou_120m-v1-f16`

```
[2026-09-05T06:12:33+00:00] engine=parakeet_stream ... rows=3
    1/3 1089-134686-0006       audio 10.55s feed 10.60s partials  31 final 0.038s eou 0.038s
    2/3 1089-134686-0012       audio 11.64s feed 11.65s partials  36 final 0.008s eou 0.008s
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials  19 final 0.008s eou 0.008s
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 86)
partial latency   p50 -0.000s  p95 -0.000s  (n=86)
final latency     p50 0.008s  p95 0.035s  (n=3, mean 0.018s, max 0.038s)
EOU latency       p50 0.008s  p95 0.035s  (n=3, mean 0.018s, max 0.038s)
pacing            feed overrun p50 0.006s p95 0.041s max 0.045s; worst chunk late p95 0.244s max 0.265s
```

### `parakeet_tdt`, `tdt-0.6b-v2-f16` (batch-only)

```
[2026-09-05T06:13:13+00:00] engine=parakeet_tdt adapter=adapters/parakeet_tdt.py
    streaming=False rows=3
    1/3 1089-134686-0006       audio 10.55s feed 10.56s partials   0 final 0.296s eou -
    2/3 1089-134686-0012       audio 11.64s feed 11.64s partials   0 final 0.059s eou -
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials   0 final 0.047s eou -
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 0)
partial latency   n/a
final latency     p50 0.059s  p95 0.272s  (n=3, mean 0.134s, max 0.296s)
EOU latency       n/a
hyps:
  1089-134686-0006  The dull light fell more faintly upon the page, whereon another equation
                    began to unfold itself slowly and to spread abroad its widening tail.
  1089-134686-0012  Her eyes seemed to regard him with mild pity her holiness, a strange light
                    glowing faintly upon her frail flesh, did not humiliate the sinner ...
  1089-134686-0015  but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.
```

`0.296 s` on the first utterance versus `0.047–0.059 s` after is the CUDA graph
warm-up, not a per-utterance cost; the first row of every full pass should be
read that way.

### 7.1 Read the partial-latency number carefully

`partial latency p50 -0.000s` is **not** a claim that the engine is
instantaneous. parakeet.cpp's C-API is *synchronous*: `stream_feed` computes
and returns the new text inside the call, so the wall time of a partial is the
wall time of the chunk that produced it, and the harness's definition
(partial wall time minus the wall time at which the audio it covers had been
fed) correctly reports ~0. What that metric does **not** contain is the
model's algorithmic lookahead — the transcript is behind the audio by the
right context: `[70,1]` = 1 frame = **0.08 s** for the 120M model, `[56,3]` =
3 frames = **0.24 s** for the 0.6B. Any engine whose client is asynchronous
will show a positive partial latency on the same metric for the same real
behaviour, so **partial latency is only comparable between engines with the
same client shape**; final latency and EOU latency are the numbers that
compare across all five candidates. This belongs in Part E.

## 8. What was not done

- No full 200-utterance pass and no WER: Part C's full pass and
  `bench/04/wer.py` are a separate step, and the brief for this session said
  smoke test only.
- No `.nemo` → GGUF conversion of `nemotron-speech-streaming-en-0.6b`. It needs
  `nemo_toolkit[asr]`, which is candidate 2's question; doing it here would
  have duplicated another session's work and spent the box on it. §5.2 records
  why it would be needed and what the alternative (candidate 5) is.
- No `ctest` run (`-DPARAKEET_BUILD_TESTS` was off) and no `bench-decode` /
  `bench-batch`. The batched-decode path upstream measures at 10–12x on GB10
  is not on the streaming critical path.
- Nothing was tuned. The build is the standard CUDA build the project
  documents, per Part C's "out of scope".

## 9. Anything that needed sudo

**Nothing.** No system package was installed and no `sudo` was attempted. The
only two packages that would have been convenient are `ninja-build` (the
Makefile generator worked fine) and `gdb`, which turned out to be **already
installed** and was used for the backtraces in §5.
