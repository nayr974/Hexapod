# Task 05 Part C candidate 1 — Kokoro, the floor

**It builds and it runs on the GPU.** `kokoro-onnx` on `onnxruntime-gpu`
1.29.0's `CUDAExecutionProvider` works on sm_121, at **RTF 0.022** for a
sentence — about **10× faster than the same graph on this box's CPU** — with a
**0.55 s** graph load and a **~3.0 GiB** process footprint. No `sudo`, no
system Python, no `espeak-ng` package, no PyTorch, no fallback route needed.

| | |
|---|---|
| Box | gx10-1, NVIDIA GB10, sm_121, Ubuntu 24.04.4 arm64, kernel 6.17.0-1032-nvidia |
| Driver / toolkit | 580.173.02, CUDA 13.0 (`nvcc` V13.0.88) |
| Date | 2026-09-05, 17:27:42 → 17:47:29 UTC |
| Venv | `/home/ryan/venvs/kokoro`, `uv venv --python 3.12` (CPython 3.12.14) |
| Under it | Tier A (PID 2167803, 0.50) and Tier B (PID 1176880, 0.20) both up and healthy throughout |
| **Wall time** | **19 min 47 s** of a 90-minute box, build and full pass together. Install 1 s (uv cache-warm), model download 1 m 07 s, smoke and self-test ~3 min, the 40-item pass 52 s; the rest is writing the record. Nothing was cut for time. |
| Route | **ONNX / CUDA EP.** The PyTorch fallback was never needed. |
| Blocked on `sudo` | nothing |

Files beside this one, each the verbatim capture of the commands it quotes:

| file | what |
|---|---|
| `install-01-onnx.txt` | `uv venv` and the first `uv pip install` |
| `install-02-conflict.txt` | the CPU/GPU onnxruntime clash and `kokoro-onnx`'s own pins |
| `install-03-gpu-fix.txt` | replacing CPU `onnxruntime` with `onnxruntime-gpu[cuda,cudnn]` |
| `install-04-model.txt` | the pinned model + voices download with sha256 |
| `install-05-voices.txt` | building the voices `.npz` the client expects |
| `smoke-01-cuda.txt` | the cuDNN failure, verbatim |
| `smoke-02-cuda.txt` | the run that worked, on CUDA |
| `smoke-03-cpu.txt` | the same script on the CPU EP, for comparison |
| `misaki-check.txt` | the `misaki` phonemizer check |
| `adapter-selftest.txt` | `bench/05/adapters/kokoro.py` against the `base.py` contract |
| `harness-smoke-limit3.txt` | `tts_feed.py --engine kokoro --limit 3` |
| `full-pass.txt` | the full 40-item `run_pass.sh` pass |
| `memory.txt` | the per-process memory measurement |
| `render-notes.txt` | per-item level and silence measurements |
| `freeze.txt` | the full venv pins |
| `smoke.py`, `adapter_selftest.py` | the two scripts |

---

## 1. Install

```bash
$ uv venv --python 3.12 /home/ryan/venvs/kokoro           # 0.040 s
Using CPython 3.12.14

$ VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip install kokoro-onnx onnxruntime-gpu==1.29.0
Resolved 14 packages in 367ms ... Installed 14 packages in 30ms      # 0.830 s
 + kokoro-onnx==0.6.1      + onnxruntime==1.29.0     + onnxruntime-gpu==1.29.0
 + espeakng-loader==0.2.4  + phonemizer==3.4.0       + numpy==2.5.2
 + attrs cloudpickle dlinfo flatbuffers joblib packaging protobuf typing-extensions
```

### `kokoro-onnx` pins the **CPU** onnxruntime, and the CPU wheel wins

The brief asked to check this, and it is real. From
`kokoro_onnx-0.6.1.dist-info/METADATA`:

```
Requires-Dist: onnxruntime>=1.20.1
Requires-Dist: onnxruntime-gpu>=1.20.1; (platform_machine == 'x86_64' and sys_platform != 'darwin') and extra == 'gpu'
```

`onnxruntime` (CPU) is an unconditional dependency, and the accelerated build
is offered only under the `gpu` extra **and only for `x86_64`** — so
`kokoro-onnx[gpu]` is a no-op on aarch64. Worse, both distributions install the
**same** `onnxruntime/` package directory, so installing them together is a
file-level overwrite and the last writer wins. It was the CPU one:

```
$ uv pip list | grep -i onnx
kokoro-onnx  0.6.1     onnxruntime  1.29.0     onnxruntime-gpu  1.29.0

$ python -c "import onnxruntime as ort; print(ort.get_available_providers())"
['AzureExecutionProvider', 'CPUExecutionProvider']
```

**The GPU wheel was installed and the CUDA provider was still absent.** The fix
is to remove the CPU distribution outright and reinstall the GPU one with the
CUDA/cuDNN extras (`bench/04/engines/onnx/BUILD.md` §1 established that
`onnxruntime-gpu==1.29.0` is the first release with an aarch64 wheel and that it
is a CUDA 13 build):

```
$ VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip uninstall onnxruntime onnxruntime-gpu
Uninstalled 2 packages in 3ms
 - onnxruntime==1.29.0
 - onnxruntime-gpu==1.29.0

$ VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip install "onnxruntime-gpu[cuda,cudnn]==1.29.0"
Installed 8 packages in 5ms                          # 0.013 s, all from uv's cache
 + onnxruntime-gpu==1.29.0        + nvidia-cudnn-cu13==9.25.1.1
 + nvidia-cublas==13.6.1.10       + nvidia-cuda-nvrtc==13.3.33
 + nvidia-cuda-runtime==13.3.29   + nvidia-cufft==12.3.0.29
 + nvidia-curand==10.4.3.29       + nvidia-nvjitlink==13.3.33

$ python -c "import onnxruntime as ort; print(ort.get_available_providers()); print(ort.get_device())"
['CUDAExecutionProvider', 'CPUExecutionProvider']
GPU
```

`kokoro-onnx` never imports the distribution by name — it imports the module
`onnxruntime` and, in `session.py`, looks for an *accelerated distribution* by
metadata name to decide whether to offer the GPU providers:

```python
_ACCELERATED_DISTRIBUTIONS = ("onnxruntime-gpu", "onnxruntime-directml", ...)
def resolve_providers():
    env_provider = os.getenv("ONNX_PROVIDER")
    if env_provider: return [env_provider]
    ...
```

so removing the CPU distribution costs nothing, and `ONNX_PROVIDER` is the
supported way to pin the provider. The adapter sets it explicitly.

Full pins: `freeze.txt`. The whole venv is 38 packages; no torch, no
transformers, no spacy.

## 2. The one failure, verbatim: cuDNN

The first run with the real graph failed. It is not an architecture problem and
it is **not** task 04's `cudaSetDevice` memory problem — the CUDA primary
context was created successfully 0.1 s earlier on the one-node graph. Verbatim,
from `smoke-01-cuda.txt`:

```
CUDA primary context created on a 1-node graph in 0.554s; providers=['CUDAExecutionProvider', 'CPUExecutionProvider']
2026-09-05 17:31:14.623167370 [E:onnxruntime:, inference_session.cc:2879 operator()] Exception during initialization: /onnxruntime_src/onnxruntime/core/providers/cuda/cuda_kernel.h:272 static cudnnContext* onnxruntime::cuda::CudaKernel::RequireCudnnHandle(cudnnHandle_t) [ONNXRuntimeError] : 9 : NOT_IMPLEMENTED : cuDNN is unavailable or disabled for CUDA Execution Provider: dlopen failed for libcudnn.so: libcudnn.so: cannot open shared object file: No such file or directory

Traceback (most recent call last):
  File "/home/ryan/Repos/Hexapod/bench/05/engines/kokoro/smoke.py", line 62, in <module>
    k = Kokoro(MODEL, VOICES)
        ^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryan/venvs/kokoro/lib/python3.12/site-packages/kokoro_onnx/__init__.py", line 37, in __init__
    session=create_session(model_path),
  File "/home/ryan/venvs/kokoro/lib/python3.12/site-packages/kokoro_onnx/session.py", line 73, in create_session
    return rt.InferenceSession(model_path, providers=providers)
  ...
onnxruntime.capi.onnxruntime_pybind11_state.NotImplemented: [ONNXRuntimeError] : 9 : NOT_IMPLEMENTED : Exception during initialization: ... cuDNN is unavailable or disabled for CUDA Execution Provider: dlopen failed for libcudnn.so: libcudnn.so: cannot open shared object file: No such file or directory
```

`free -h` at the failure was `121Gi total / 83Gi used / 31Gi free / 7.9Gi
buff/cache`, i.e. **not** a memory event.

**Cause and fix.** There is no system cuDNN on this box; cuDNN comes from the
`nvidia-cudnn-cu13` wheel inside the venv, and ONNX Runtime only adds those
wheel directories to its search path when `onnxruntime.preload_dlls()` is
called. Task 04 recorded `ort.preload_dlls(): ok` in its own transcript but the
call is easy to miss; **for Kokoro it is not optional**, because the graph uses
cuDNN kernels while task 04's two-node `MatMul`+`Add` probe did not. One line:

```python
import onnxruntime as rt
rt.preload_dlls()          # before any CUDA session
```

Nothing else was changed. `bench/05/adapters/kokoro.py` calls it in `load()`
and records the result as `load_detail.preload_dlls`.

## 3. Phonemizer: no `espeak-ng` on the box, and none needed

```
$ which espeak-ng      (nothing)
$ which espeak         (nothing)
```

`espeak-ng` is not installed and installing it would need `sudo`. It was not
needed: `kokoro-onnx` depends on **`espeakng-loader`**, which ships a prebuilt
`libespeak-ng.so` **and** the espeak-ng data directory as a pip wheel, and an
aarch64 wheel exists:

```
$ python -c "import espeakng_loader; print(espeakng_loader.get_library_path())"
/home/ryan/venvs/kokoro/lib/python3.12/site-packages/espeakng_loader/libespeak-ng.so
$ python -c "import espeakng_loader, os; print(os.path.exists(espeakng_loader.get_library_path()))"
True
$ python -c "import espeakng_loader; print(espeakng_loader.get_data_path())"
/home/ryan/venvs/kokoro/lib/python3.12/site-packages/espeakng_loader/espeak-ng-data
$ python -c "import phonemizer; print(phonemizer.__version__)"
3.4.0
```

`espeakng-loader==0.2.4` (9.6 MiB) + `phonemizer==3.4.0` are the whole G2P
chain. **Nothing in this task needs `sudo`.**

### `misaki`, checked as the brief asks

`misaki` is the G2P the *PyTorch* `kokoro` package uses. It was checked in a
**throwaway venv** so that `/home/ryan/venvs/kokoro` stays the minimal ONNX
environment (`misaki-check.txt`):

```
$ uv venv --python 3.12 <scratch>/misaki-venv
$ uv pip install "misaki[en]"                                     # 7.4 s
 + misaki==0.9.4  + spacy==3.8.16  + spacy-curated-transformers==0.3.1
 + torch==2.14.0  + triton==3.8.0  + numpy scipy ... (48 packages)
 + en-core-web-sm==3.8.0

$ python -c "from misaki import en; print(en.G2P(trf=False, british=False, fallback=None)('The robot turned its head and looked straight at me.')[0])"
ðə ɹˈObˌɑt tˈɜɹnd ɪts hˈɛd ænd lˈʊkt stɹˈAt æt mˌi.
```

**`misaki` works on arm64** and pulls `torch==2.14.0` + `spacy` (about 48
packages against the ONNX route's 38, and roughly 2 GB more on disk). It is
recorded as available; it is **not** used, because the espeak-ng route already
produces the phonemes the v1.0 export was trained on and costs nothing. If the
PyTorch `kokoro` package is ever wanted here, this is the evidence its G2P
installs.

## 4. Model, revision, hashes, licence

`hexgrad/Kokoro-82M` (sha `f3ff3571791e39611d31c381e3a41a3af07b4987`,
`apache-2.0`) is the **PyTorch** home of the model and **carries no ONNX
export** — its 56 siblings are `config.json`, `VOICES.md` and 55 `voices/*.pt`
tensors. The ONNX weights the brief asks for live in the community export:

| | |
|---|---|
| Repo | **`onnx-community/Kokoro-82M-v1.0-ONNX`** (Kokoro-82M **v1.0**, ONNX export) |
| Revision (pinned) | **`1939ad2a8e416c0acfeecc08a694d14ef25f2231`** |
| Licence | **Apache-2.0** (`cardData.license`, matching upstream `hexgrad/Kokoro-82M`) |
| Upstream | `hexgrad/Kokoro-82M` @ `f3ff3571791e39611d31c381e3a41a3af07b4987`, Apache-2.0 |
| Quantisation | **none — fp32.** The repo also ships fp16/q8f16/q4/uint8 variants; the brief forbids tuning beyond the documented standard configuration, so the full-precision `onnx/model.onnx` is what was measured. |

Downloaded with `huggingface_hub` at that revision (`install-04-model.txt`;
the first attempt hit an unauthenticated **`429 Too Many Requests ... maximum
queue size reached`** on `list_repo_tree` and was retried with the file list
taken from the models API — recorded in the same file):

```
downloaded 58 files                                               # 1 m 07 s
sha256 8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb  325532232  onnx/model.onnx
sha256 df34b4f930b23447cd4dc410fabfb42eb3f24e803e6c3f97d618fb359380a36f         44  config.json
sha256 77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34       3497  tokenizer.json
sha256 d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b     522240  voices/af_heart.bin
```

Cache: `~/.cache/huggingface/hub/models--onnx-community--Kokoro-82M-v1.0-ONNX`,
339 MB. `bench/05/engines/kokoro/model/kokoro-v1.0.onnx` is a **symlink** into
that snapshot; the 325 MB graph is not copied into the repo.

### The voices had to be repacked

`kokoro-onnx` loads its voice pack with a single `np.load(voices_path)`, i.e. it
wants the one `voices-v1.0.bin` **npz archive** published on the client's own
GitHub releases. The HF repo instead ships **55 separate raw-float files**,
`voices/<name>.bin`, 522,240 bytes each = 510 × 1 × 256 float32 — one 256-float
style vector per phoneme count, which is exactly what `Kokoro._style_for()`
indexes. Rather than pull an unpinnable GitHub release asset, the npz was built
from the pinned HF files (`install-05-voices.txt`):

```python
a = np.fromfile(path, dtype=np.float32).reshape(-1, 1, 256)   # (510, 1, 256)
np.savez("bench/05/engines/kokoro/model/voices-v1.0.npz", **voices)
```

```
voices: 55   shape example af_heart: (510, 1, 256) float32
wrote bench/05/engines/kokoro/model/voices-v1.0.npz 28738922 bytes
  sha256 c3bf79648d4d8b7874b992e1cc6275688e7881f0818ec6ed8e7255c32d05ba11
```

That 27 MB file is a derived artefact of the pinned revision and the two lines
above reproduce it exactly. **It is 27 MB of binary in a git repo and it
does not have to be:** it is fully regenerated by `dl.py` + the snippet above
from the pinned revision, so if the planning session would rather not carry it,
delete it and add the two commands to `bench/05/README.md`. The adapter's
`voices=` option takes any path.

> **Decided at review, 2026-09-05: it is not committed.** `bench/05/.gitignore`
> excludes `model/voices-v1.0.npz`, the `model/kokoro-v1.0.onnx` symlink (which
> points into this box's HF cache and would dangle anywhere else) and
> `model/paths.json`. The two regeneration commands, and the adapter's default
> paths (`adapters/kokoro.py:42-43`, both overridable with `--adapter-opt
> model=` / `voices=`), are written out in **`bench/05/README.md`**, section
> "Artefacts that are not in the repo, and how to get them back".

## 5. What the graph accepts — the whole capability surface

From the loaded session (`smoke-02-cuda.txt`):

```
model inputs : {'input_ids': ('tensor(int64)', [1, 'sequence_length']),
                'style':     ('tensor(float)', [1, 256]),
                'speed':     ('tensor(float)', [1])}
model outputs: ['waveform']
has_timings  : False
```

**Three inputs, one output.** There is no reference-audio input, no style-prompt
input, no emotion parameter, and no duration output. So, for the Part C table:

| | |
|---|---|
| Emotion control | **none** |
| Voice cloning | **none** — the voice is a lookup in a fixed pack of 55 |
| Streaming | **no** — one `session.run()` per utterance, no partial output |
| Chunk granularity | **one sentence** |
| Native rate | **24 000 Hz**, mono |
| Languages | 9 by voice prefix, 55 voices in the pack: `a` en-US (21, includes the blended `af`), `b` en-GB (8), `z` zh (8), `j` ja (5), `h` hi (4), `e` es (3), `p` pt-BR (3), `i` it (2), `f` fr-FR (1). Full list in `smoke-02-cuda.txt`. |
| Voice used | **`af_heart`**, the v1.0 default and the brief's first choice |

**The manifest's inline tags are therefore stripped, not mapped.** The adapter's
`map_text()` calls `base.strip_tags()` and `tag_map()` returns
`"applied": "none — stripped"` for every item, with the reason above in its
`note`. Left in, `[very sad]` would be phonemized and **spoken aloud**, which
would ruin both the listening item and the round-trip WER. A `[whisper]` item
comes out in the ordinary `af_heart` voice: that is the floor's honest
rendering, and it is the point of measuring the floor.

## 6. Numbers — one 10-word sentence

`smoke.py`: *"The robot turned its head and looked straight at me."* (10 words),
`af_heart`, `speed=1.0`, `lang=en-us`, 6 consecutive `create()` calls. The CUDA
primary context is created on a one-node graph **before** the 325 MB graph is
read, per task 04's finding — it succeeded every time, in 0.36–0.55 s.

### CUDA EP (`smoke-02-cuda.txt`, 17:32:39)

```
ort.preload_dlls(): ok
CUDA primary context created on a 1-node graph in 0.360s
LOAD_S 0.547
session providers: ['CUDAExecutionProvider', 'CPUExecutionProvider']
run 0: wall=464.8ms audio=2.453s rtf=0.1895 sr=24000
run 1: wall= 88.4ms audio=2.453s rtf=0.0360 sr=24000
run 2: wall= 54.9ms audio=2.453s rtf=0.0224 sr=24000
run 3: wall= 53.2ms audio=2.453s rtf=0.0217 sr=24000
run 4: wall= 54.0ms audio=2.453s rtf=0.0220 sr=24000
run 5: wall= 54.5ms audio=2.453s rtf=0.0222 sr=24000
COLD_FIRST_AUDIO_MS 464.8
WARM_FIRST_AUDIO_MS_MEDIAN 54.5   min 53.2  max 88.4
WARM_RTF_MEDIAN 0.0222
SAMPLE_RATE 24000
```

| | |
|---|---|
| Load (graph only) | **0.547 s** |
| Load (CUDA context + graph) | **0.907 s** |
| First-audio latency, cold call | **465 ms** (first `session.run()` warms the CUDA kernels) |
| First-audio latency, warm, 10-word sentence | **54.5 ms** median (53.2 / 88.4 min / max) |
| RTF, warm | **0.0222** — 2.45 s of speech in 54 ms |
| Granularity | one sentence (whole utterance in a single `run()`) |
| Native rate | 24 000 Hz |

**Sentence-level first-audio latency is the *whole* synthesis time** for this
engine: it emits nothing until the utterance is finished. 54 ms for a 10-word
sentence is comfortably inside the brief's 250 ms bar, and the cold 465 ms is
paid once per process, before the first manifest item.

### CPU EP, same script (`smoke-03-cpu.txt`)

```
COLD_FIRST_AUDIO_MS 601.3
WARM_FIRST_AUDIO_MS_MEDIAN 571.3   min 561.0  max 579.8
WARM_RTF_MEDIAN 0.2329
real 0m4.771s   user 1m8.119s        # ~14 cores saturated
```

**CUDA is 10.5× faster than CPU on this box** (54.5 ms vs 571.3 ms per
sentence, RTF 0.0222 vs 0.2329), and the CPU route burns 68 s of CPU time to do
it — which on a robot sharing the box with two vLLM engines is the reason to
take the GPU route even though the CPU one would technically meet 250 ms.

### Memory

`nvidia-smi` reports the GB10's aggregate memory as `Not Supported`, so this is
a `/proc/meminfo` delta of the whole process, measured inside `smoke.py`:

```
[mem start]               MemFree=31950MiB  MemAvailable=38833MiB  Cached=7270MiB  SwapFree=4961/16383MiB
[mem after-cuda-context]  MemFree=31031MiB  MemAvailable=38065MiB  Cached=7466MiB  SwapFree=4961/16383MiB
[mem after-load]          MemFree=29988MiB  MemAvailable=37026MiB  Cached=7469MiB  SwapFree=4961/16383MiB
[mem after-synth]         MemFree=28958MiB  MemAvailable=36051MiB  Cached=7526MiB  SwapFree=4961/16383MiB
MEM_DELTA_MiB load=1043 total_process=2992
MAX_RSS_MiB 1357
```

| | MiB | GiB |
|---|---|---|
| CUDA context | 919 | 0.90 |
| Graph load | 1,043 | 1.02 |
| Six syntheses | 1,030 | 1.01 |
| **Whole process, start → after synthesis** | **2,992** | **2.92** |
| Peak RSS | 1,357 | 1.33 |

**~3.0 GiB of the ~38 GiB `MemAvailable`.** Swap did not move (`SwapFree`
4,961 MiB before and after). Tier A's `--gpu-memory-utilization 0.50` was never
at risk, and **no `cudaSetDevice` / `CUDA_ERROR_OUT_OF_MEMORY` occurred in any
run of this task** — the only failure was the cuDNN `dlopen` in §2. The CPU run
for comparison used 1,186 MiB total.

## 7. The adapter

`bench/05/adapters/kokoro.py`, a `base.BatchAdapter` (`streaming = False`,
`native_rate = 24000`, `emotion_control = "none"`). `load()` does
`preload_dlls()` → CUDA context on a one-node graph → `Kokoro(model, voices)`,
and records all of it in `info()["load_detail"]`. `synth()` returns one
sentence's PCM16 mono at 24 kHz, clipped rather than normalised so loudness does
not jump between the sentences of one item.

`adapter_selftest.py` drives it through the `base.py` contract without the
harness (`adapter-selftest.txt`), on manifest items 01, 26, 28 and 29:

```
LOAD_S 1.084
load_detail: preload_dlls ok / session_providers ['CUDAExecutionProvider', 'CPUExecutionProvider']
             cuda_context_s 0.371 / graph_load_s 0.504 / voices_available 55 / voice af_heart
info: streaming false, native_rate 24000, emotion_control "none",
      version "kokoro-onnx 0.6.1 / onnxruntime-gpu 1.29.0 / Kokoro-82M v1.0"

item 26  tags='very sad'
  tagged : [very sad] I dropped it. I had it balanced and then the leg gave out, and I am sorry.
  mapped : I dropped it. I had it balanced and then the leg gave out, and I am sorry.
  map_text == text_plain ? True
  tag_map: {"control": "none", "applied": "none — stripped", ...}
  TTFA 98.1 ms  audio 3.989 s  rate 24000  rtf 0.0246

item 01  TTFA 442.6 ms (cold)  audio 1.472 s
item 28  TTFA  89.6 ms  audio 3.605 s  rtf 0.0249
item 29  TTFA  83.3 ms  audio 3.115 s  rtf 0.0267
```

`map_text()` output equals the manifest's own `text_plain` column on every item
tried, which is what the intelligibility instrument scores against.

## 8. Reproducing it

```bash
uv venv --python 3.12 /home/ryan/venvs/kokoro
VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip install kokoro-onnx onnxruntime-gpu==1.29.0
VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip uninstall onnxruntime onnxruntime-gpu
VIRTUAL_ENV=/home/ryan/venvs/kokoro uv pip install "onnxruntime-gpu[cuda,cudnn]==1.29.0" \
                                                   huggingface_hub soundfile onnx
/home/ryan/venvs/kokoro/bin/python bench/05/engines/kokoro/dl.py     # pinned download
/home/ryan/venvs/kokoro/bin/python bench/05/engines/kokoro/smoke.py  # numbers in §6
/home/ryan/venvs/kokoro/bin/python bench/05/engines/kokoro/adapter_selftest.py
```

## 9. The full 40-item paced pass

```bash
PY=/home/ryan/venvs/kokoro/bin/python TOOL_PY=/home/ryan/venvs/nemo/bin/python \
  bash bench/05/run_pass.sh kokoro bench/05/runs/kokoro
```

`full-pass.txt` here; the pass's own record is `bench/05/runs/kokoro/`
(`pass-summary.txt`, `summary.json`, `items.jsonl`, `tts_feed.log`, `gpu.csv`,
`fidelity.csv`, `intelligibility/`). Started 17:44:48, ended 17:45:40 UTC —
**52 s of box time for 40 items**, 184.3 s of speech.

A 3-item smoke through the harness (`harness-smoke-limit3.txt`) ran first and
passed; the adapter needed no change between it and the full pass.

**One aborted attempt is recorded and was not the engine.** The first
`run_pass.sh` invocation at 17:43:05 completed `tts_feed` cleanly — 40/40 items,
40 WAV written — and then bash died reading the rest of the script:

```
bench/05/run_pass.sh: line 103: syntax error near unexpected token `('
bench/05/run_pass.sh: line 103: `say "tts_feed exited rc=$RC (log $OUT/tts_feed.log)"'
```

`bench/05/run_pass.sh` was being edited on disk by the Part B agent while bash
was reading it (9,422 → 9,855 bytes, both stamped 17:43), and bash reads a
script incrementally, so the offsets moved under it. `bash -n` on the settled
file is clean. The run above is a full re-run from scratch against the settled
file (sha256 `2f516fe9e42672c84599b274f3d43ae2de49bf669203f39961848815848688ac`);
the aborted attempt's output was deleted before it, so nothing here is a mix of
the two.

### The row

| | |
|---|---|
| Items | **40 of 40 ok**, 0 errors, 0 timeouts, 40 with audio, 54 chunks |
| **TTFA p50** | **0.085 s** |
| **TTFA p95** | **0.162 s** |
| TTFA min / max | 0.048 s / **0.428 s** (the max is item 01, the one cold `session.run()` per process) |
| **RTF p50** | **0.030** (p95 0.472 — see below) |
| Underruns | **5 of 40 items, 5 events, 2.569 s total — all of them attributed to the text pace, none to the engine** (`engine 0 items / 0 events / 0.000 s`) |
| **Chunk granularity** | **one sentence**, p50 **3 040 ms** (min 981, max 6 741) |
| **Load** | **1.0 s** (CUDA context 0.37 s + graph 0.50 s + voices) |
| Native rate | 24 000 Hz |
| Emotion control | **none** — tags stripped on all 40 items |
| Round-trip WER | **0.43 %** (2 S, 0 I, 1 D in 701 words); neutral 0.61 %, emotive 0.00 % |
| **Tags spoken aloud** | **0 items** |
| Clone similarity p50 | **−0.098** vs a different-speaker floor of **+0.142** — Kokoro cannot clone; the column is filled for completeness only |
| Sampler | 118 samples at 1 Hz: GPU power mean 12.5 W / max 15.4 W, util mean 6.8 % / max 78 % |

Two of those numbers need a sentence each so they are not misread:

- **RTF p95 0.472 is not a synthesis cost.** The harness's `rtf` is the whole
  item's wall time over its audio length, and a multi-sentence item is *paced*:
  the second sentence is not sent until the simulated 9 tok/s decoder would have
  finished it, so the wait for text is inside the number. Every one of the five
  high-RTF items has 2 sentences. The engine-only figure is the smoke test's
  **0.0222** and the p50 here, **0.030**.
- **The five underruns are the same effect** and the harness attributes them
  itself: `text pace 5 / 5 / 2.537 s`, `engine 0 / 0 / 0.000 s`. A playback clock
  started 100 ms after the first chunk runs out of audio while waiting for the
  *LLM* to finish sentence two, not while waiting for Kokoro. **Kokoro caused no
  underrun in the pass.**

### Memory, measured on the process rather than on `free -h`

`run_pass.sh`'s `free -h` before/after brackets show a 14 GiB swing, and it is
**not usable**: `gpu.csv` shows `MemAvailable` falling steadily at roughly
0.15 GiB/s *before this process started and for minutes after it exited* (37.1
GiB at 17:44:47 → 18.9 GiB at 17:46:03, still falling with the run over), and a
control measurement minutes later saw `MemFree` **rise** from 5.9 to 26.3 GiB
across an identical Kokoro run. Other agents were building and downloading on
the same box throughout. The honest figures are the per-process ones
(`memory.txt`):

```
$ /usr/bin/time -v python bench/05/tts_feed.py --engine kokoro --manifest ... --no-wav
        Maximum resident set size (kbytes): 1647660        # 1.57 GiB
        Major (requiring I/O) page faults: 0
        Swaps: 0
        Elapsed (wall clock) time: 0:51.86
        User time 7.04 s   System time 1.26 s
```

| | |
|---|---|
| **Peak RSS over all 40 items** | **1.57 GiB** |
| In-process `/proc/meminfo` delta, isolated smoke (§6) | **2.92 GiB** including CUDA context and the page cache for the 325 MB graph |
| Swaps / major faults during the pass | **0 / 0** |

Take **~1.6 GiB resident, ~3 GiB of headroom** as Kokoro's cost. Against the
~38 GiB `MemAvailable` the preconditions recorded, it is negligible; **Tier A
was never asked to give up any of its 0.50**, and no `cudaSetDevice` /
`CUDA_ERROR_OUT_OF_MEMORY` occurred in any run.

### What the forty files sound like

Measured, not heard — `render-notes.txt` and the engine's section of
`bench/05/listen/INDEX.md`. Median level is **−22.40 dBFS** over the 25 neutral
items and **−22.28 dBFS** over the 15 emotive ones, a 0.12 dB difference: there
is **no dynamic range between registers at all**. The `[whisper]` item (40) is
**+0.1 dB above the neutral median**, in full voice. The two `[long pause]`
items have longest internal silences of 0.31 s and 0.34 s against a 0.31 s
median over all forty — the ordinary comma pause, no more. That is the floor
doing exactly what a floor is for.
