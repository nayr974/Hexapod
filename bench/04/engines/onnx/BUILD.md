# Task 04 Part C candidate 3 — ONNX Runtime CUDA EP and sherpa-onnx on sm_121

**Two results, and they disagree with each other.**

1. **ONNX Runtime's CUDA execution provider works on sm_121.**
   `onnxruntime-gpu==1.29.0` has a manylinux aarch64 wheel on PyPI, it is a
   **CUDA 13** build, and `CUDAExecutionProvider` loads and runs. This closes
   the `REWRITE-PLAN.md` section 9 row *"ONNX Runtime CUDA EP unusable on
   sm_121"* — it is usable, so the TensorRT-export fallback for the vision
   models is not forced. Perception should take this answer.
2. **sherpa-onnx cannot use it.** Both published sherpa-onnx builds are dead
   ends here: the PyPI wheel bundles a CPU-only ONNX Runtime, and k2-fsa's
   `+cuda` aarch64 wheel is a JetPack 4 artefact (ORT 1.11.0, CUDA 10.2,
   cubins for sm_53/62/72 only, no PTX). sherpa-onnx therefore runs **on
   CPU** on this box, and does so well enough that it may not matter.

Effort: 20 minutes against a 2-hour box. Nothing needed sudo.

| | |
|---|---|
| Box | gx10-1, NVIDIA GB10, sm_121, Ubuntu 24.04.4, kernel 6.17.0-1032-nvidia, arm64 |
| Driver / toolkit | 580.173.02, CUDA 13.0 (`nvcc` V13.0.88) |
| Date | 2026-09-05 |
| Venv | `/home/ryan/venvs/onnx`, `uv venv --python 3.12` (CPython 3.12.14) |
| Under it | Tier A and Tier B vLLM both up |

---

## 1. ONNX Runtime CUDA EP

### Install

```bash
uv venv --python 3.12 /home/ryan/venvs/onnx
VIRTUAL_ENV=/home/ryan/venvs/onnx uv pip install "onnxruntime-gpu[cuda,cudnn]" onnx numpy
```

```
Resolved 15 packages in 146ms
Prepared 8 packages in 1m 20s
Installed 15 packages in 102ms
 + onnxruntime-gpu==1.29.0        + onnx==1.22.0            + numpy==2.5.2
 + nvidia-cublas==13.6.1.10       + nvidia-cuda-nvrtc==13.3.33
 + nvidia-cuda-runtime==13.3.29   + nvidia-cudnn-cu13==9.25.1.1
 + nvidia-cufft==12.3.0.29        + nvidia-curand==10.4.3.29
 + nvidia-nvjitlink==13.3.33      + ml-dtypes==0.6.0 + flatbuffers + protobuf
```

Full pins: `freeze.txt`.

### Does an aarch64 wheel exist, and for which CUDA?

**1.29.0 is the first version with one.** From `pypi.org/pypi/onnxruntime-gpu/json`,
every release from 1.11.0 through 1.28.0 — 31 of them — ships **no** aarch64
wheel at all; 1.29.0 ships six:

```
onnxruntime_gpu-1.29.0-cp311-cp311-manylinux_2_34_aarch64.whl
onnxruntime_gpu-1.29.0-cp312-cp312-manylinux_2_34_aarch64.whl   162,121,384 B
    sha256 545d2966dd11208bbc98e67be4d92e54ecd793acc45c0532cc7bfd36f50692fa
onnxruntime_gpu-1.29.0-cp313-cp313{,t}-manylinux_2_34_aarch64.whl
onnxruntime_gpu-1.29.0-cp314-cp314{,t}-manylinux_2_34_aarch64.whl
```

Its own metadata says **CUDA 13**, so the brief's worry ("if it targets CUDA
12 it may need cuda 12 runtime libs") does not apply:

```
nvidia-cuda-nvrtc~=13.0;   extra == "cuda"
nvidia-cuda-runtime~=13.0; extra == "cuda"
nvidia-cufft~=12.0;        extra == "cuda"
nvidia-curand~=10.0;       extra == "cuda"
nvidia-cudnn-cu13~=9.0;    extra == "cudnn"
```

The `[cuda,cudnn]` extras pull those wheels into the venv, and
`ort.preload_dlls()` finds them; no `LD_LIBRARY_PATH`, no system CUDA, no
Jetson wheel. NVIDIA's own index was checked as the brief asked and is not
needed: `https://pypi.nvidia.com/onnxruntime-gpu/` returns **404** — NVIDIA
does not republish this package.

### Does the CUDA EP load on sm_121?

```bash
/home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py ep
```

builds a two-node `MatMul`+`Add` graph in-process with the `onnx` package and
opens a session on it. **Verbatim, on the run that succeeded:**

```
onnxruntime: 1.29.0
onnx       : 1.22.0
ort.get_device(): GPU
available providers: ['CUDAExecutionProvider', 'CPUExecutionProvider']
ort.preload_dlls(): ok

=== providers=['CUDAExecutionProvider'] ===
session created in 0.341 s
session.get_providers() -> ['CUDAExecutionProvider', 'CPUExecutionProvider']
run ok, shape (1, 64)
```

**Yes.** The provider loads, stays selected, and executes. No "no kernel
image is available for execution on the device", no PTX JIT, no sm_121
complaint of any kind.

### The one failure seen, and what it actually was

The *first* attempt failed, and the error is worth recording because it looks
like an architecture problem and is not:

```
*************** EP Error ***************
EP Error /onnxruntime_src/onnxruntime/core/providers/cuda/cuda_call.cc:154 std::conditional_t<THRW, void, onnxruntime::common::Status> onnxruntime::CudaCall(ERRTYPE, const char*, const char*, SUCCTYPE, const char*, const char*, int) [with ERRTYPE = cudaError; bool THRW = true; SUCCTYPE = cudaError; std::conditional_t<THRW, void, common::Status> = void] /onnxruntime_src/onnxruntime/core/providers/cuda/cuda_call.cc:146 ... CUDA failure 2: out of memory ; GPU=0 ; hostname=gx10-1 ; file=/onnxruntime_src/onnxruntime/core/providers/cuda/cuda_execution_provider.cc ; line=345 ; expr=cudaSetDevice(info_.device_id);

 when using ['CUDAExecutionProvider']
Falling back to ['CPUExecutionProvider'] and retrying.
****************************************
```

That is `cudaSetDevice` returning `cudaErrorMemoryAllocation`, i.e. the CUDA
**primary context** could not be created. Reproduced from plain CUDA 13.0 C
with `nvcc` and no Python at all, at the same moment:

```
cudaGetDeviceCount -> 0 (no error), n=1
cudaSetDevice(0) -> 2 (out of memory)
cudaFree(0) -> 0 (no error)
cudaMemGetInfo -> 0 (no error) free=1.27 GiB total=121.63 GiB
dev0: NVIDIA GB10 sm_121
cudaMalloc 256MB -> 0 (no error)
```

So it is the box, not the wheel: with Tier A at `GPU_MEM_UTIL=0.50` and Tier
B at `0.20`, 77.5 GiB of the 121.6 GiB unified pool is held by the two vLLM
engines, and CUDA's free figure tracks `MemFree`, not `MemAvailable` — page
cache is not reclaimed on CUDA's behalf. When page cache drained the same
call returned 24-33 GiB free and the CUDA EP loaded first try. The
documented remedy (`sync && echo 3 > /proc/sys/vm/drop_caches`, from the NGC
vLLM release note) **needs sudo and was not run**. The no-sudo workaround is
to create the CUDA context before the process grows; see
`bench/04/engines/nemo/BUILD.md` §3, which hit the same wall from torch.

**Any third CUDA process on this layout must expect intermittent
`CUDA_ERROR_OUT_OF_MEMORY` at context creation.** That is a Part D finding as
much as a Part C one.

---

## 2. sherpa-onnx

### Install

```bash
VIRTUAL_ENV=/home/ryan/venvs/onnx uv pip install sherpa-onnx
# Installed sherpa-onnx==1.13.7 + sherpa-onnx-core==1.13.7  (aarch64 wheels, 16.5 MiB)
```

PyPI has aarch64 wheels for cp38-cp314 at 1.13.7
(`sherpa_onnx-1.13.7-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl`).
No source build needed to get it running.

### Is there a CUDA build?

k2-fsa publishes CUDA wheels at `https://k2-fsa.github.io/sherpa/onnx/cuda.html`,
and there *are* aarch64 ones for 1.13.7:

```
https://huggingface.co/csukuangfj2/sherpa-onnx-wheels/resolve/main/cuda/1.13.7/
    sherpa_onnx-1.13.7+cuda-cp312-cp312-linux_aarch64.whl      48,181,648 B
    sha256 dbaa9d4d75102a2605f8ce240a962fe72be6355150c289681d8b6fab7a40373a
```

**It is unusable here.** Note the tag: the x86_64 wheels are named
`+cuda12.cudnn9.onnxruntime1.27.1` / `+cuda13.cudnn9...`, the aarch64 one is
just `+cuda` — it is the JetPack build. Inspected without installing it:

```
$ objdump -p sherpa_onnx/lib/libonnxruntime_providers_cuda.so | grep NEEDED
  NEEDED               libcublas.so.10
  NEEDED               libcudnn.so.8
  NEEDED               libcufft.so.10
  NEEDED               libcudart.so.10.2
$ cuobjdump --list-elf  libonnxruntime_providers_cuda.so   # cubin arches
  sm_53 sm_62 sm_72
$ cuobjdump --list-ptx  libonnxruntime_providers_cuda.so   # PTX arches
  (none)
```

CUDA **10.2**, cuDNN 8, and the bundled runtime is `libonnxruntime.so.1.11.0`.
Cubins for Jetson Nano / TX2 / Xavier only, and **no PTX**, so there is not
even a JIT path to sm_121. This wheel cannot run on GB10 under any
configuration.

### What the PyPI wheel does when asked for CUDA

`--adapter-opt provider=cuda`, verbatim on stderr:

```
/project/sherpa-onnx/csrc/session.cc:GetSessionOptionsImpl:348 Please compile with -DSHERPA_ONNX_ENABLE_GPU=ON. Available providers: CPUExecutionProvider, . Fallback to cpu!
```

The PyPI wheel bundles its own `libonnxruntime.so` compiled without GPU
support, so it never sees the working `onnxruntime-gpu` 1.29.0 sitting in the
same venv. `_provider_actual()` in the adapter detects this by looking for
`libonnxruntime_providers_cuda.so` next to the bundled runtime, and the
summary records `provider_actual` so a run cannot silently claim CUDA.

**To get sherpa-onnx on CUDA here, it must be built from source** with
`-DSHERPA_ONNX_ENABLE_GPU=ON` against onnxruntime-gpu 1.29.0 aarch64 (which
§1 proves works). That was **not attempted** — it is a from-source ONNX
Runtime/sherpa build competing for CPU with two other agents' builds, and the
CPU numbers below make the case for it weak. Estimate it at a half-day, and
only spend it if Part D shows CPU decoding costs the interactive turn.

### Models (pinned)

From sherpa-onnx's `asr-models` release:

| File | sha256 | size | fetched |
|---|---|---|---|
| `sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25.tar.bz2` | `0ae73a41cd51599dc7cac9ac083d9d35de53d762ca45923505fde47a3751814b` | 463,945,198 B | 22.1 s |
| `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2` | `5793d0fd397c5778d2cf2126994d58e9d56b1be7c04d13c7a15bb1b4eafb16bf` | 487,170,055 B | 5.7 s |

```bash
mkdir -p /home/ryan/build/sherpa-models && cd /home/ryan/build/sherpa-models
curl -sL -O https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25.tar.bz2
curl -sL -O https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
tar xjf sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25.tar.bz2
tar xjf sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
```

The streaming one is the **ONNX export of the same
`nvidia/nemotron-speech-streaming-en-0.6b`** the baseline and candidate 2
use (its own `README.md` says so), int8, 160 ms encoder chunk. So candidates
1, 2 and 3 are three runtimes over one checkpoint. The release also carries
80/160/560/1120 ms exports of it, a newer
`sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-*-2026-06-11` family, and
`sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-streaming-*`, if a second row
is wanted.

### Which provider actually ran, and how fast

```bash
/home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py sherpa --provider cpu
/home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py sherpa --provider cuda
```

One 10.55 s LibriSpeech utterance, fed at wall-clock pace in 80 ms chunks,
`num_threads=4`, both vLLM servers up:

| requested provider | provider that ran | load | partials | partial p50 | p95 | final after EOS |
|---|---|---|---|---|---|---|
| `cpu` | CPU | 1.58 s | 29 | 0.050 s | 0.051 s | 0.000 s |
| `cuda` | **CPU** (fallback, message above) | 1.48 s | 29 | 0.041 s | 0.041 s | 0.000 s |

The two rows are the same run; the difference is noise. Transcript is
reference-correct both times:

```
'The dull light fell more faintly upon the page whereon another equation
 began to unfold itself slowly and to spread abroad its widening tail'
```

**41-50 ms partial latency on CPU alone**, on a box whose GPU is fully
committed to two vLLM engines. Final latency is ~0 because the streaming
decode has already consumed the last chunk by the time end of speech
arrives. Load is 1.5 s against NeMo's 4.5 s and Canary's 41 s. This is the
argument for not spending the half-day on a CUDA source build.

### End of utterance

`emits_eou = True`, with a caveat that must survive into Part E.

`OnlineRecognizer.from_transducer(..., enable_endpoint_detection=True)` plus
`recognizer.is_endpoint(stream)` is a **trailing-silence rule set**, not a
learned end-of-turn head:

- rule 1: `rule1_min_trailing_silence` (2.4 s) of silence with nothing decoded
- rule 2: `rule2_min_trailing_silence` (1.2 s) of silence after something was decoded
- rule 3: `rule3_min_utterance_length` (20.0 s)

On a raw LibriSpeech utterance, which is trimmed, **it never fires** —
0 endpoint events on the 10.55 s file. Append 2 s of digital silence and it
fires at audio time 11.36 s, i.e. 0.81 s after the file's end and 1.2 s after
the last speech frame:

```
$ run.py sherpa --provider cpu --pad-silence 2.0
endpoint events: 16 [{'t_rel': 11.41, 'audio_s': 11.36}, ...]
```

So it is a vote about silence, on a fixed timer, and it lands *after* end of
speech by construction. It is not the "learned end-of-utterance hint"
`REWRITE-PLAN.md` 6.2 says matters more than raw WER. Recorded as present,
not as equivalent.

In the harness's smoke run it fired once in three utterances, at
**-0.648 s** — *before* end of speech — because that utterance has a long
internal pause. That is exactly the failure mode the gateway's turn-end rules
have to arbitrate, and it is a finding, not a bug.

---

## 3. Adapters

- `bench/04/adapters/onnx_sherpa.py` — `--engine onnx` / `sherpa`, streaming,
  `emits_eou = True`, nemotron 160 ms int8. Worker thread decodes and stamps
  `wall_s`; `feed()` only enqueues. Records `provider_actual` in the summary.
- `bench/04/adapters/onnx_parakeet_tdt.py` — `--engine onnx_parakeet_tdt` /
  `sherpa_tdt`, batch-only, parakeet TDT 0.6B v3 int8 through
  `OfflineRecognizer`, as the offline rescore path.

Run with the ONNX venv's interpreter (the harness is stdlib-only):

```bash
/home/ryan/venvs/onnx/bin/python bench/04/stream_feed.py --engine onnx \
    --manifest bench/04/corpus/manifest.tsv --limit 3
/home/ryan/venvs/onnx/bin/python bench/04/stream_feed.py --engine onnx_parakeet_tdt \
    --manifest bench/04/corpus/manifest.tsv --limit 3
```

Smoke results (3 utterances, 28.0 s of audio, both vLLM servers up):

```
onnx               ok 3, partial p50 0.042s p95 0.048s, final p50 0.032s p95 0.041s
                   EOU p50 -0.648s (n=1 of 3), pacing overrun 0.000s, chunk late max 0.001s
onnx_parakeet_tdt  ok 3, partials n/a, final p50 0.230s p95 0.279s, EOU n/a
                   pacing overrun 0.000s, chunk late max 0.001s
```

Both on CPU. Pacing is clean — `feed()` never blocks, so the latencies are
the engine's.

## 4. Not done, and why

- No full-manifest pass, no `gpu_sample.sh`, no WER: smoke-level only per
  this agent's brief.
- **sherpa-onnx from source with `-DSHERPA_ONNX_ENABLE_GPU=ON`** is the one
  open item. §1 proves the runtime it would need works on sm_121; §2 shows
  neither published wheel gets there. Half a day, and only worth it if CPU
  decoding turns out to cost the interactive turn in Part D.
- Running the nemotron ONNX encoder *directly* through `onnxruntime-gpu`'s
  CUDA EP, bypassing sherpa-onnx, is possible (§1) but means reimplementing
  TDT/RNN-T decoding. Not attempted.
- Nothing needed sudo. The only sudo-shaped thing was `drop_caches`; §1
  records it and the no-sudo workaround.
