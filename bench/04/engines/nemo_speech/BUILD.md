# Candidate 5: NVIDIA NeMo-Speech.cpp on gx10-1 — install, models, measurements

Task 04 Part C candidate 5, scoped in `bench/04/scoping.md` §5. Everything
below was run on `gx10-1` on **2026-09-05, 06:23–06:40 UTC**, with **both vLLM
tiers up throughout** (Tier A PID 2167803 on :8000, Tier B PID 1176880 on
:8004, neither touched) and at least one other agent using the GPU. Times are
wall times from `time(1)` on this box under that load; they are not idle-box
numbers.

There is **no build**. NVIDIA publishes a prebuilt `linux-aarch64-cuda13`
release, so this candidate is a download, a `sha256sum -c`, and a `tar xzf`.
No sudo, no venv, no compiler, no cuDNN. `bench/04/engines/nemo_speech/run.sh`
reproduces every step (`install`, `models`, `cli`, `smoke`, `eou`, `pass`).

Local versions this was measured against
(`bench/04/logs/versions.txt` has the full set):
driver 580.173.02, CUDA 13.0.88, kernel 6.17, Ubuntu 24.04 arm64, GB10
compute capability **12.1**, 20 cores, no `ffmpeg`/`sox`/`flac`, no system
cuDNN, no `libsentencepiece-dev`.

**Headline: it runs on CUDA here, first try, with no retry and no failure of
any kind.** Not one `cudaSetDevice` OOM was seen across ~25 process starts —
the fourth-CUDA-context failure mode `scoping.md` §7 warns about
(six of candidate 1's smoke runs died on it) did not reproduce for this
engine in this window. Nothing here needs sudo.

---

## 1. The release archive

### 1.1 Download and verify

```
$ date -u +"%Y-%m-%dT%H:%M:%SZ"
2026-09-05T06:23:25Z
$ cd /home/ryan/build/nemo-speech
$ time curl -fL --retry 3 -o nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz \
    https://github.com/NVIDIA/NeMo-Speech.cpp/releases/download/v0.1.0/nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz
100 66.2M  100 66.2M    0     0  26.4M      0  0:00:02  0:00:02 --:--:-- 41.2M
real    0m2.516s
$ sha256sum nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz
53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3  nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz
$ time tar xzf nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz
real    0m0.388s
```

| | |
|---|---|
| URL | `https://github.com/NVIDIA/NeMo-Speech.cpp/releases/download/v0.1.0/nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz` |
| Release tag | `v0.1.0` = `4f9676226f667d14608487df744f375db87127f8` |
| Size | 69,485,227 bytes (66.2 MiB) |
| sha256 | `53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3` |
| **Matches `scoping.md` §5?** | **Yes**, byte for byte |
| Download | 2.5 s at 26.4 MB/s; extract 0.39 s |
| Install dir | `/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13` |
| Entries | 110 (1 binary, 26 libraries/symlinks, 4 headers, 24 doc files, 12 licence files, 6 config examples, `model-index.json`) |

Total install time from nothing to a working `nemo-speech --version`:
**under 4 seconds**. Candidate 1's source build was 2 min 4 s of compile
(`bench/04/engines/parakeet_cpp/BUILD.md`), on top of a clone.

### 1.2 What is in it

```
$ file bin/nemo-speech
ELF 64-bit LSB pie executable, ARM aarch64, version 1 (GNU/Linux),
dynamically linked, interpreter /lib/ld-linux-aarch64.so.1,
BuildID[sha1]=1b3af929e8f4f8e6a4f4549e93969d12250e8569, for GNU/Linux 3.7.0, stripped
```

| Path | Bytes | What |
|---|---:|---|
| `bin/nemo-speech` | 1,544,248 | the CLI: `transcribe diarize translate synthesize bench pull model doctor health serve` |
| `lib/libnemo_speech_asr.so` | 2,038,952 | the C++ ASR engine |
| `lib/libnemo_speech_asr_c.so.1` | 55,720 | **the stable C ABI the adapters bind to** |
| `lib/libnemo_speech_tts.so.1` | 806,496 | TTS (Magpie) |
| `lib/libnemo_speech_nmt.so` | 52,016 | translation |
| `lib/libnemo_speech_nmt_c.so.1` | 18,632 | NMT C ABI |
| `lib/libggml-cuda.so.0.12.0` | 76,971,360 | ggml CUDA backend — 92 % of the tree |
| `lib/libggml.so.0.12.0`, `libggml-base.so.0.12.0`, `libggml-cpu.so.0.12.0` | 35,336 / 694,832 / 763,880 | ggml 0.12.0 |
| `lib/libllama.so.0.0.0` | 2,649,840 | llama.cpp (used by the NMT/PnC heads) |
| `lib/libcudart.so.13` | 707,752 | bundled CUDA 13 runtime |
| `lib/libcublas.so.13` | 1,655,176 | **not real cuBLAS** — see below |
| `lib/libstdc++.so.6`, `libgcc_s.so.1`, `libgomp.so.1`, `libatomic.so.1` | 1,907,976 / 80,200 / 253,456 / 38,864 | bundled toolchain runtime |
| `include/nemo_speech/{asr,diar,nmt,tts}.h` | 12,653 / 7,498 / 4,425 / 8,144 | the v1 C ABI |
| `lib/cmake/NeMoSpeech/*.cmake` | 2,456 / 3,675 | `find_package(NeMoSpeech COMPONENTS ASR …)` |
| `share/nemo-speech/model-index.json` | 7,197 | pinned repos, revisions, filenames, sizes, SHA-256s |
| `share/doc/nemo-speech/**` | — | README + 24 docs, including `docs/cli.md`, `docs/sdk.md`, `docs/build.md` |
| `share/licenses/nemo-speech/**` | — | see §1.4 |

**The 1.6 MB `libcublas.so.13` is NVIDIA's own drop-in shim, not cuBLAS.**
`share/doc/nemo-speech/docs/development/cublas-shim.md`: *"The minimal runtime
image ships no NVIDIA cuBLAS … `kernels/cublas_shim.cu` is a drop-in cuBLAS
library: shape-specialized CUDA GEMM/GEMV kernels, including WMMA tensor-core
paths, but no cuBLASLt … Prebuilt releases include Turing (SM75) code"* with a
`compute_80` PTX fallback for everything else. **On sm_121 the shim's GEMMs are
therefore JIT-compiled from `compute_80` PTX at first use.** That is where this
build's ~0.5–0.7 s of warmup goes, and it is a thing to know before reading any
first-utterance latency here (§5.4). It also means no system cuBLAS, no cuDNN
and no CUDA toolkit are needed at run time — only the driver's `libcuda.so.1`.

### 1.3 `ldd`: nothing missing, and no cuDNN

```
$ ldd bin/nemo-speech
    linux-vdso.so.1
    libdl.so.2 => /lib/aarch64-linux-gnu/libdl.so.2
    libnemo_speech_asr.so => .../bin/../lib/libnemo_speech_asr.so
    libnemo_speech_tts.so.1 => .../bin/../lib/libnemo_speech_tts.so.1
    libnemo_speech_nmt.so => .../bin/../lib/libnemo_speech_nmt.so
    libggml.so.0 => .../bin/../lib/libggml.so.0
    libggml-base.so.0 => .../bin/../lib/libggml-base.so.0
    libpthread.so.0 => /lib/aarch64-linux-gnu/libpthread.so.0
    libanl.so.1 => /lib/aarch64-linux-gnu/libanl.so.1
    libstdc++.so.6 => .../bin/../lib/libstdc++.so.6
    libm.so.6 => /lib/aarch64-linux-gnu/libm.so.6
    libgcc_s.so.1 => .../bin/../lib/libgcc_s.so.1
    libc.so.6 => /lib/aarch64-linux-gnu/libc.so.6
    /lib/ld-linux-aarch64.so.1
    libcudart.so.13 => .../bin/../lib/libcudart.so.13
    libggml-cpu.so.0 => .../bin/../lib/libggml-cpu.so.0
    libggml-cuda.so.0 => .../bin/../lib/libggml-cuda.so.0
    libllama.so.0 => .../bin/../lib/libllama.so.0
    librt.so.1 => /lib/aarch64-linux-gnu/librt.so.1
    libgomp.so.1 => .../bin/../lib/libgomp.so.1
    libcublas.so.13 => .../bin/../lib/libcublas.so.13
    libcuda.so.1 => /lib/aarch64-linux-gnu/libcuda.so.1
```

**Zero `not found` lines.** Everything but glibc, libgomp's host pieces and the
driver's `libcuda.so.1` comes out of the tarball, resolved through
`RUNPATH=$ORIGIN:$ORIGIN/../lib` (same on `lib/libnemo_speech_asr_c.so.1`:
`NEEDED libnemo_speech_asr.so, libstdc++.so.6, libgcc_s.so.1, libc.so.6`).

**cuDNN is not required.** The `nvidia-cudnn-cu13` PyPI-wheel route that
`bench/04/engines/ct2/BUILD.md` §3b had to use for CTranslate2 (and the
`/home/ryan/build/cudnn` staging tree it built) is **not needed by this
candidate at all**: `libcudnn` appears in no `NEEDED` entry and in no
`dlopen` string in the tree. The engine is ggml + the cuBLAS shim.

### 1.4 Licence

- **Apache-2.0**, `share/licenses/nemo-speech/LICENSE`, 216 lines,
  header line `Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights
  reserved.` This is the permissive end of the licence question, and unlike
  the models it carries no field-of-use terms.
- `NOTICE` points at `THIRD_PARTY_NOTICES.md` (9,171 bytes), which covers
  **ggml** (MIT), **llama.cpp** (MIT), **sentencepiece** (Apache-2.0, with
  bundled absl / darts-clone / protobuf-lite notices), **cpp-httplib** (MIT),
  **miniaudio** (public-domain/MIT-0 dual), the **NVIDIA CUDA runtime**
  redistributable, and the **GCC runtime** libraries.
- The **models are separately licensed** and are the part that matters for
  deployment: `nemotron-speech-streaming-en-0.6b` and
  `nemotron-3.5-asr-streaming-0.6b` are **NVIDIA Open Model License**
  (OpenMDW-1.1 for the 3.5), `parakeet-tdt-0.6b-v3` is **CC-BY-4.0**.
  `nemo-speech pull` prints the licence and its URL before it downloads.

### 1.5 `--version`, `--help`, `doctor`

```
$ bin/nemo-speech --version
nemo-speech 0.1.0

$ bin/nemo-speech --help
NeMo-Speech.cpp 0.1.0

Usage: .../bin/nemo-speech <command> [options]

Commands:
  transcribe   Transcribe an audio file, directory, or microphone
  diarize      Identify speaker segments in an audio file
  translate    Translate text
  synthesize   Synthesize speech to a WAV file
  bench        Benchmark an end-to-end ASR workload
  pull         Download a pinned model from Hugging Face
  model        List, pull, or inspect models
  doctor       Inspect runtime and device availability
  health       Check a running local HTTP server
  serve        Start the local API and playground
  help         Show help for a command

Global options:
  -h, --help       Show help
  --version        Show version
  --json           Emit machine-readable results and errors
  --quiet          Suppress non-result progress messages
  --verbose        Emit additional diagnostics on stderr

$ time bin/nemo-speech doctor
NeMo-Speech.cpp 0.1.0
Features: asr backend_cuda diarization http integrated_vad model_pull punctuation realtime_websocket speech_translation translation tts
Devices:
  [0] gpu            NVIDIA GB10 (121.6 GiB)
  [1] cpu            CPU (121.6 GiB)
Model downloads: /usr/bin/curl
real    0m0.302s
```

`doctor` sees the GB10 and reports `backend_cuda` without loading anything, in
0.3 s. `transcribe --help` is in `logs/run-cli.txt`; the options that matter
here are `--stream`, `--endpointing`, `--stop-history-eou-ms N` (default 800),
`--device`, `--vad-model`, `--diarize`, `--pnc-model`, `--no-punctuation`,
`--config FILE` and `--asr.SECTION.KEY VALUE`.

---

## 2. The models

`nemo-speech pull` reads `share/nemo-speech/model-index.json`, which pins repo,
**revision**, filename, size and SHA-256 for every model, downloads with
`curl`, verifies size and SHA-256, and drops a `.verified` marker. It is
idempotent. Model dir here: `NEMO_SPEECH_MODEL_DIR=/home/ryan/build/nemo-speech/models`.

```
$ export NEMO_SPEECH_MODEL_DIR=/home/ryan/build/nemo-speech/models
$ time bin/nemo-speech pull nemotron-en        # 06:24:22Z
[model] downloading nvidia/nemotron-speech-streaming-en-0.6b@ebe59e5a8171 (asr, 667.5 MiB)
[model] license: NVIDIA Open Model License — https://huggingface.co/nvidia/nemotron-speech-streaming-en-0.6b
[model] verifying size and SHA-256...
[model] ready: .../nemotron-speech-streaming-en-0.6b.q8_0.gguf
real    0m16.862s
$ time bin/nemo-speech pull parakeet-tdt       # 06:24:39Z  -> real 1m10.486s
$ time bin/nemo-speech pull nemotron-3.5       # 06:25:49Z  -> real 0m52.426s
```

| Role | Repo @ revision | File | Bytes | sha256 (verified locally with `sha256sum`) | Licence | Pull |
|---|---|---|---:|---|---|---|
| **Cache-aware streaming, English** — RRRobot's model | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` | `nemotron-speech-streaming-en-0.6b.q8_0.gguf` | 699,872,960 | `d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d` | NVIDIA Open Model License | 16.9 s |
| **Batch TDT 0.6B v3** | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` | `parakeet-tdt-0.6b-v3.q8_0.gguf` | 713,975,456 | `e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e` | CC-BY-4.0 | 70.5 s |
| Cache-aware streaming, multilingual (what parakeet.cpp actually streams) | `nvidia/nemotron-3.5-asr-streaming-0.6b` @ `1c8deaecc64b91f034d73e08dd8b64625eb3395d` | `nemotron-3.5-asr-streaming-0.6b.q8_0.gguf` | 741,548,352 | `a5c435f294eea8f88ce68dd27b8c3bfea7f777cb2fbba04fcd30eaa555f429ae` | NVIDIA Open Model License (OpenMDW 1.1) | 52.4 s |

The first two sha256s **match `scoping.md` §1.4 exactly**; the third
(`nemotron-3.5` q8_0) was not in the scoping table and is recorded here for
the first time, together with its pinned revision.

`model-index.json` also pins, unfetched here:
`nvidia/parakeet-ctc-1.1b` @ `20e63a0fed6aedba145b74b826dbd41df0941730`
(`parakeet-ctc-1.1b.q8_0.gguf`, 1,178,100,960 B,
`6584fc0fdacf1c220401ea4c3a1d5b44454b655c141cb8672178072c203d92b8`);
`nvidia/diar_streaming_sortformer_4spk-v2` @ `5240a64075176943f677d30fa2171c780229f341`
(`diar_streaming_sortformer_4spk-v2.q8_0.gguf`, 147,075,776 B,
`0679cfeb1ce356d0dea9470b31274f4bfc7eb927497d82005483770666da998a`) —
the streaming 4-speaker diarizer `REWRITE-PLAN.md` §6.2 lists as a
nice-to-have; plus `magpie_tts_multilingual_357m` and
`nemo-nano-codec-22khz-1.89kbps-21.5fps` for TTS.

```
$ bin/nemo-speech model info .../nemotron-speech-streaming-en-0.6b.q8_0.gguf
{ "architecture": "asr", "errors": [], "file_type": 7, "role": "asr",
  "runtime_compatible": true, "size": 699872960, "tensor_count": 653,
  "tensor_types": { "f16": 30, "f32": 351, "q8_0": 272 }, "warnings": [] }
$ bin/nemo-speech transcribe … --verbose
[asr_model] arch=asr head=rnnt d_model=1024 n_layers=24 n_heads=8 d_ff=4096 k=9 feat_in=128 sr=16000 vocab=1024
[asr_model] rnnt vocab=1025 blank=1024 pred_hidden=640 joint_dim=640
```

### 2.1 The EOU model: **there is no NVIDIA GGUF of it**

The brief asked for "the EOU model if there is an NVIDIA GGUF". There is not.

```
$ curl -s "https://huggingface.co/api/models/nvidia/parakeet_realtime_eou_120m-v1?blobs=true" | …
sha: a7e2b4629593dce0ec19f600e00e9904353fda2d lastMod: 2025-12-03T22:28:49.000Z
  parakeet_realtime_eou_120m-v1.nemo 460062720
```

One artefact, the `.nemo` checkpoint. No `.gguf` of any quantisation, and the
model is **absent from `share/nemo-speech/model-index.json`** and from
`nemo-speech model list`, whose complete ASR set is `nemotron-3.5`,
`nemotron-en`, `parakeet-ctc`, `parakeet-tdt`. So NeMo-Speech.cpp v0.1.0
neither ships nor indexes the learned-`<EOU>` model.

The obvious workaround — feed it mudler's GGUF of that model — **fails, and
fails in the mirror image of `scoping.md` §1/§7.1**. That finding said NVIDIA's
`general.architecture=asr` GGUFs will not load in mudler's runtime. The
converse is now measured too:

```
$ bin/nemo-speech model info /home/ryan/build/parakeet-models/nemotron-3.5-asr-streaming-0.6b-f16.gguf
{
  "architecture": "parakeet",
  "errors": [ "the GGUF architecture is not recognized by this NeMo-Speech.cpp runtime" ],
  "name": "/home/mudler/_git/parakeet.cpp/models/nemotron/model.nemo",
  "runtime_compatible": false,
  "size": 1484324992, "tensor_count": 657,
  "tensor_types": { "f16": 219, "f32": 438 }
}
$ bin/nemo-speech transcribe … --model /home/ryan/build/parakeet-models/realtime_eou_120m-v1-f16.gguf --stream
[nemo-speech] transcribe session started
nemo-speech transcribe: Unknown general.architecture='parakeet'. Supported: 'asr' (preferred), 'parakeet-ctc'.
[nemo-speech] transcribe session failed (exit code 1)
```

(Those two files belong to another agent's candidate-1 tree and were read
only, never modified.) **The dialect split is symmetric and total: the two
runtimes share a container format and nothing else.** NVIDIA's runtime at
least names the problem and the supported values, which mudler's does not —
candidate 1 got a NULL handle and an *empty* last-error string.

`nvidia/parakeet-tdt-0.6b-v2` is in the same position: repo
`@ae9ad07059c7c739ffaf932226a8fe64ae2620b0` holds `parakeet-tdt-0.6b-v2.nemo`
(2,472,222,720 B) and **no GGUF**. Only **v3** has an NVIDIA GGUF, so the
v2/v3 pair the brief asked about reduces to v3 on this runtime.

**Consequence for Part E.** NeMo-Speech.cpp's end-of-utterance signal is
**rule-based, not learned**: the endpointer in
`nemo_speech_asr_endpointing_config` (`enable`, `vad_based`,
`stop_history_eou_ms`, default 800 ms), token-silence by default or riding a
Silero VAD timeline if a VAD GGUF is loaded. Measured in §5.5. Reaching the
learned `<EOU>`/`<EOB>` model from here would need a `.nemo` → `asr`-dialect
GGUF conversion, which is `NEMO_SPEECH`'s `docs/model-conversion.md` route
through `nemo_toolkit` — i.e. candidate 2's dependency tree — and was not
attempted inside this box.

---

## 3. Does it run on CUDA here?

**Yes.** Verbatim first-run output, no retry:

```
ggml_cuda_init: found 1 CUDA devices (Total VRAM: 124545 MiB):
  Device 0: NVIDIA GB10, compute capability 12.1, VMM: yes, VRAM: 124545 MiB
/work/src/runtime/ggml/backend.cpp:43:<init_backends> Found 2 devices.
/work/src/runtime/ggml/backend.cpp:50:<init_backends> Device 0: CUDA0
/work/src/runtime/ggml/backend.cpp:73:<init_backends> Using GPU backend: CUDA0
[asr] model=.nemotron-speech-streaming-en-0.6b.q8_0.gguf head=rnnt backend=CUDA0
[asr] mode=streaming head=rnnt left=70 center=1 right=1 attention=72 encoder-frames step=160ms
```

No `CMAKE_CUDA_ARCHITECTURES` question arises — the binary is prebuilt and it
recognises sm_121 as `compute capability 12.1` without complaint. **No errors
of any kind to record**: no missing library, no unsupported architecture, no
`cudaSetDevice` OOM, no teardown abort. In particular:

- **`scoping.md` §7's third-CUDA-context failure did not reproduce.** ~25
  process starts (CLI, `bench`, harness) over 17 minutes with both vLLM tiers
  resident (57.9 GB + 19.7 GB on the device) and other agents active; zero
  failures. Recorded as "not seen in this window", not as "cannot happen" —
  candidate 1 saw six.
- **No teardown hack is needed.** parakeet.cpp aborts in
  `ggml_backend_cuda_buffer_free_buffer` during `__run_exit_handlers` and its
  adapter has to `os._exit(0)` (`adapters/parakeet_cpp.py`, module docstring).
  NeMo-Speech.cpp's `nemo_speech_asr_destroy` returns cleanly and every process
  above exited 0. `adapters/nemo_speech.py` therefore calls `destroy()` in
  `shutdown()` and registers no `atexit` hook.

---

## 4. The tool's own CLI

`bash bench/04/engines/nemo_speech/run.sh cli` → `logs/run-cli.txt`;
the first pass is `logs/cli-3wav.txt`. Three corpus WAVs, rows 1–3 of
`bench/04/corpus/manifest.tsv`.

**It takes WAV directly. No ffmpeg is involved.** `docs/cli.md`: *"The file CLI
accepts mono or stereo PCM16 and float32 WAV input from 8-96 kHz. It downmixes
and resamples to the model rate."* The corpus files (16 kHz PCM16 mono) are
read straight off disk, which matters because this box has no `ffmpeg`, `sox`
or `flac` (Part A). The C ABI takes mono float32 buffers and resamples 8–96 kHz
itself, so the adapters hand it the harness's PCM16 with no decoder at all.

### 4.1 Wall times (whole process: start, model load, warmup, decode, exit)

| clip | audio | `--stream` EN | offline EN | offline TDT v3 |
|---|---:|---:|---:|---:|
| `1089-134686-0006` | 10.555 s | 1.022 s | 0.882 s | 0.655 s |
| `1089-134686-0012` | 11.640 s | 1.050 s | 0.886 s | 0.652 s |
| `1089-134686-0015` | 5.815 s | 0.877 s | 0.868 s | 0.592 s |

These are **process** times and are dominated by load + PTX warmup; the decode
itself is in §4.3. A cold `--stream` run on the 10.555 s clip breaks down, from
timestamped stderr, as: 0.23 s to the `[asr] model=… backend=CUDA0` line
(weights on the GPU), 0.34 s more to `mode=streaming` (warmup), 0.36 s of
streaming decode, then the transcript.

### 4.2 Transcripts

Streaming, English model, verbatim (reference in `manifest.tsv` is upper-case
and unpunctuated; this engine punctuates and cases by default):

```
The dull light fell more faintly upon the page whereon another equation began to unfold itself slowly and to spread abroad its widening tail.
Her eyes seemed to regard him with mild pity, her holiness a strange light glowing faintly upon her frail flesh did not humiliate the sinner who approached her?
But the dusk deepening in the schoolroom covered over his thoughts. The bell rang.
```

**Zero word errors on all three** after `wer.py` normalisation (§5.3). The
offline TDT v3 pass makes one substitution, `tail` → `tale`. The multilingual
`nemotron-3.5` streaming model, on the same third clip, gives
`But the dusk deepening in the schooling covered over his thoughts, the bell rang.`
— `schoolroom` → `schooling`, one error where the English model has none.
That is the first direct evidence on this box for what `scoping.md` §7 could
only note as a gap: **RRRobot's English checkpoint is reachable here, and it is
better than the multilingual one candidate 1 is forced to stream.**

### 4.3 `bench asr` — RTF with load and warmup excluded

`logs/bench-rtf.txt`, `nemo-speech bench asr <dir> -c 1 -n 3` over the same
three clips (28.0 s of audio, 3 repetitions, one warmup iteration discarded):

| model | mode | load | warmup | wall | **RTFx** | RTF | utt/s |
|---|---|---:|---:|---:|---:|---:|---:|
| `nemotron-speech-streaming-en-0.6b.q8_0` | stream | 232.1 ms | 670.7 ms | 2.668 s | **31.50** | 0.032 | 3.37 |
| `nemotron-speech-streaming-en-0.6b.q8_0` | offline | 244.7 ms | 485.4 ms | 0.265 s | **317.44** | 0.0032 | 34.00 |
| `parakeet-tdt-0.6b-v3.q8_0` | offline | 244.9 ms | 243.2 ms | 0.235 s | **357.87** | 0.0028 | 38.33 |
| `nemotron-3.5-asr-streaming-0.6b.q8_0` | stream | 237.3 ms | 738.3 ms | 2.935 s | 28.63 | 0.035 | 3.07 |

`MISMATCH 0` on every row (the bench checks the repetitions agree).

For scale against candidate 1 on the same box, same clip set, from
`scoping.md` §7 — different runtime, different quantisation, so this is a
runtime comparison and not a controlled one:

| | streaming RTF | batch RTF |
|---|---:|---:|
| parakeet.cpp, `nemotron-3.5…f16` / `tdt-0.6b-v2-f16` | 0.143 | 0.024 |
| **NeMo-Speech.cpp, `nemotron-3.5…q8_0` / `tdt-0.6b-v3.q8_0`** | **0.035** | **0.0028** |

### 4.4 Streaming prints no partials for a file, and TDT refuses to stream

**`--stream` on a file emits one final transcript and nothing else.** The 160 ms
chunking is real and internal — stderr says
`mode=streaming head=rnnt left=70 center=1 right=1 attention=72 encoder-frames step=160ms`
— but no interim hypothesis reaches stdout or stderr. `docs/cli.md` reserves
interim printing for `--live`: *"prints interim transcripts to stderr while you
speak."* **Interim results are available through the C ABI**
(`nemo_speech_asr_recognition_options.interim_results`), which is what the
adapter uses and where §5's partial numbers come from. Anyone reaching for the
CLI to reproduce a partial-latency number will get nothing, exactly as anyone
reaching for `parakeet-cli --stream` on CUDA gets a segfault
(`bench/04/engines/parakeet_cpp/BUILD.md` §5.1). Neither engine's CLI is the
streaming instrument; both C APIs are.

`--json` gives the final transcript with word times (`"tail." start 10.08 end
10.64`), which is a per-word audio clock, not a partial stream.

**TDT rejects streaming, verbatim, as the scoping predicted:**

```
$ bin/nemo-speech transcribe 1089-134686-0006.wav --model parakeet-tdt-0.6b-v3.q8_0.gguf --device cuda --stream
[nemo-speech] transcribe session started
[asr] model=parakeet-tdt-0.6b-v3.oss-align.q8_0 head=tdt backend=CUDA0
nemo-speech transcribe: /home/ryan/corpora/librispeech/wav/1089-134686-0006.wav: this transducer encoder is offline-only and cannot serve StreamingRecognize
[nemo-speech] transcribe session failed (exit code 1)
real    0m0.577s
```

Same offline/streaming split as candidate 1, so the two-engine adapter shape is
identical on both runtimes.

---

## 5. The adapters

`bench/04/adapters/nemo_speech.py` holds both engines and binds
`lib/libnemo_speech_asr_c.so.1` with `ctypes`; `nemo_speech_stream.py` and
`nemo_speech_tdt.py` are the one-line selector modules, the same shape
`parakeet_stream.py` / `parakeet_tdt.py` use. Nothing outside the stdlib is
imported at module import time, so `stream_feed.py --dry-run` is unaffected.
`adapters/__init__.py` was **not** modified (it belongs to another session);
`--engine nemo_speech_stream` and `--engine nemo_speech_tdt` resolve by module
name without an alias entry.

The C ABI (`include/nemo_speech/asr.h`, v1) is a clean one: opaque handles,
size-prefixed append-only POD config structs, thread-local
`nemo_speech_asr_last_error()`, explicit ownership. Streaming is
`streaming_recognize` → `stream_push_f32` / `stream_next` → `stream_finish` →
drain `stream_next` → `stream_close`, with `stream_force_endpoint` to latch an
immediate EOU. Results carry `is_final`, `audio_processed` (seconds of audio
this result covers), transcript, per-word times and confidences.

Event mapping the adapter uses:

| C ABI | harness event |
|---|---|
| `stream_next` result, `is_final == false` | `partial` |
| `stream_next` result, `is_final == true`, **before** `stream_finish` | `eou` — the endpointer cut the utterance here; the segment text is committed and feeding continues |
| `stream_next` result after `stream_finish` | `final` |
| `recognize_f32` (TDT) | one `final`, partials `n/a` |

### 5.1 Streaming smoke — `--engine nemo_speech_stream --limit 3`

```
$ bash bench/04/engines/nemo_speech/run.sh smoke 3     # logs/run-smoke.txt
    1/3 1089-134686-0006       audio 10.55s feed 10.56s partials 122 final 0.014s eou -
    2/3 1089-134686-0012       audio 11.64s feed 11.64s partials 134 final 0.014s eou -
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials  69 final 0.010s eou -
engine            nemo_speech_stream (adapters/nemo_speech_stream.py)
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 325)
audio             28.0 s fed, run wall 30.2 s
partial latency   p50 -0.000s  p95 -0.000s  (n=325, mean -0.000s, max -0.000s)
final latency     p50 0.014s  p95 0.015s  (n=3, mean 0.013s, max 0.015s)
EOU latency       n/a
pacing            feed overrun p50 0.001s p95 0.005s max 0.005s; worst chunk late p95 0.195s max 0.215s
```

- **Load: 0.249 s** (`summary.json` `load_s`; recognizer create, weights to
  GPU). Version string recorded:
  `NeMo-Speech.cpp nemo-speech-asr 0.1.0 | nemotron-speech-streaming-en-0.6b.q8_0.gguf | cuda:0`.
- **325 partials for 351 chunks** — the engine returns an interim on nearly
  every 80 ms push even though its own step is 160 ms, so the text updates on
  alternate pushes.
- **Partial latency is ≈ 0** (p50 −2 × 10⁻⁵ s, min −8 × 10⁻⁵ s): `stream_next`
  returns the interim covering the audio just pushed, synchronously, inside the
  same `feed()` call. The tiny negative sign is the adapter stamping `wall_s`
  microseconds before the harness's own "this much audio had been fed" instant,
  not the engine seeing the future.
- **Final latency 0.010–0.015 s** after end of speech.
- **Pacing is honest**: `feed_overrun_s` p50 0.001 s, max 0.005 s, so the
  synchronous `push`+`drain` inside `feed()` never made the harness late; the
  `chunk_late_s max 0.215 s` is the **first** chunk of the run only, where the
  cuBLAS-shim PTX JIT and the CUDA graph warmup happen lazily (§1.2). Every
  later chunk is inside 7 ms.

> One adapter detail worth stating because it changes a number: the engine's
> `audio_processed` tracks the pushed audio exactly, but its float value and
> the harness's running sum of 80 ms chunks disagree in the last bit, which
> made the harness charge one partial in three to the *next* chunk boundary and
> report −84 ms. The adapter now snaps `audio_time_s` to the harness's own
> boundary when the two agree to within half a chunk. Before the snap: p50
> −0.000 s but mean −0.036 s, min −0.086 s; after: mean −0.000 s, min
> −8 × 10⁻⁵ s. Both summaries are kept —
> `logs/summary-stream-presnap.json` and `logs/summary-stream-postsnap.json` —
> and the fix is in `adapters/nemo_speech.py`, `NemoSpeechStream._drain`.

### 5.2 Batch smoke — `--engine nemo_speech_tdt --limit 3`

```
    1/3 1089-134686-0006       audio 10.55s feed 10.56s partials   0 final 0.257s eou -
    2/3 1089-134686-0012       audio 11.64s feed 11.64s partials   0 final 0.055s eou -
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials   0 final 0.028s eou -
engine            nemo_speech_tdt (adapters/nemo_speech_tdt.py)
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 0)
partial latency   n/a
final latency     p50 0.042s  p95 0.260s  (n=3, mean 0.117s, max 0.285s)
```

Load 0.252 s. The 0.257 s first final is the same lazy JIT/graph warmup paid
once; utterances 2 and 3 finalise a 11.64 s and a 5.82 s clip in **55 ms and
28 ms** (RTF 0.005). For the gateway's rescore budget — RRRobot bounds it at
`PARAKEET_RESCORE_TIMEOUT_S=2.5` — that is two orders of margin, provided the
recognizer is warm.

### 5.3 WER on the smoke set

Three utterances is an indication, not a Part C row; the brief's full pass was
not run (§6). Scored with `bench/04/wer.py`, restricted to the rows that have a
hypothesis (the printed `SUMMARY` line counts all 200 manifest rows and is
therefore meaningless at `--limit 3`):

| run | scored | N | S | I | D | errors | WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| `nemo_speech_stream` (EN, no endpointing) | 3 | 66 | 0 | 0 | 0 | 0 | **0.00 %** |
| `nemo_speech_stream` + endpointing 800 ms | 3 | 66 | 0 | 0 | 0 | 0 | **0.00 %** |
| `nemo_speech_tdt` (TDT v3) | 3 | 66 | 1 | 0 | 0 | 1 | 1.52 % |
| `nemo_speech_stream` + endpointing **200 ms** | 3 | 66 | 2 | 0 | 9 | 11 | **16.67 %** |

### 5.4 GPU and host memory

`nvidia-smi --query-compute-apps=pid,process_name,used_memory` at 2 Hz
alongside each run (`logs/smi-*.txt`):

| process | peak this process |
|---|---:|
| streaming EN through the adapter (`python3`) | **1,096 MiB** |
| offline TDT v3 through the adapter (`python3`) | **978 MiB** |
| CLI `transcribe`, EN, offline | 1,094 MiB |

Weights are 667–681 MiB on disk, so the working set adds ~300–400 MiB.
`free -h` was **unchanged** across the `bench` block (available 39 Gi before
and after), i.e. host memory cost is below its resolution. Both tiers held
57,865 MiB + 19,678 MiB on the device throughout.

### 5.5 The end-of-utterance signal, measured

`bash bench/04/engines/nemo_speech/run.sh eou 3` → `logs/run-eou.txt`.
Threshold from `--adapter-opt eou_ms=N`; `eou_ms=0` means "library default",
and it produced output **identical to `eou_ms=800`**, which confirms the
default is 800 ms.

| threshold | EOUs per utterance | audio time of each EOU (s) | EOU latency vs end of speech | WER (3 utts) |
|---|---:|---|---:|---:|
| 800 ms (default) | 1, 1, 1 | 7.92 / 4.08 / 4.72 | **−2.621 / −7.546 / −1.087 s** | 0.00 % |
| 200 ms | 7, 8, 4 | 1.04 … 10.16 / 1.36 … 11.44 / 0.88 … 5.36 | −9.500 / −10.271 / −4.925 s | 16.67 % |

Read that carefully, because the sign is the finding:

1. **The endpointer fires inside the utterance, never at the end of it.** On
   read speech with no trailing silence, an 800 ms token-silence rule trips at
   the longest internal pause — 1.1 to 7.5 seconds **before** the speaker
   actually stops. For a turn-end vote that is a false positive, not a late
   one. `parakeet_realtime_eou_120m-v1`'s learned `<EOU>` exists precisely to
   tell "pause" from "finished", and this runtime cannot load it (§2.1).
2. **How far behind end of speech it lands is not measurable on this corpus**,
   for the same reason candidate 1 found (`scoping.md` §7.2): LibriSpeech
   clips end at the last word. Part F's recordings, which have real trailing
   silence, are the only thing that will answer it. Expect roughly the
   threshold itself plus a chunk, but that is a prediction, not a measurement.
3. **At 800 ms the cut is free; at 200 ms it costs words.** Same three
   utterances, 0 % → 16.67 % WER, 9 deletions: each cut restarts the RNNT
   state, and the word straddling the boundary is lost —
   `But the dusk deepening in the schoolroom covered over his thoughts. The bell rang.`
   becomes `But the dus Deepening in the schoolroom Over his thoughts The bell`.
   Any gateway that tightens this knob for latency pays in transcript.
4. At 800 ms the transcript is byte-identical to the no-endpointing run except
   for casing and punctuation at the cut (`… itself slowly. And to Spread
   abroad …`), which `wer.py` normalises away.

`emits_eou` is therefore declared **per configuration**, not per engine:
`False` by default, `True` when `--adapter-opt endpointing=1` is passed, so a
default run does not report a declared-vs-seen disagreement that is not a
finding. The other lever, `nemo_speech_asr_stream_force_endpoint`, is bound but
unused — it latches an EOU on the caller's command, which is what the gateway's
own Silero endpointer would drive, and it is not a signal from the model.

---

## 6. What was not done, and why

- **No full 200-utterance pass**, for either role: the brief for this session
  forbids one ("no full passes", two-hour box). `run.sh pass` is written and
  wired to `bench/04/run_pass.sh` with the 1 Hz sampler; it is the one command
  the next session needs. Expect ~30 min per role, dominated by real-time
  feeding, not by the engine (RTF 0.032).
- **No GPU-power sampling** and **no Part D contention run**: both need the
  full pass alongside `bench/04/gpu_sample.sh`.
- **No diarization measurement.** `diar_streaming_sortformer_4spk-v2` is
  indexed and pullable and `doctor` reports the `diarization` feature; it is
  outside task 04's scope, and the pin is recorded in §2 so the next task does
  not have to re-find it.
- **No `serve` / websocket path.** `doctor` lists `realtime_websocket` and
  `http`; the C ABI was the shorter route to a harness adapter and it is also
  what an on-device gateway would use.
- **No source build.** The prebuilt tarball works, so the
  `libsentencepiece-dev` / `ninja` question `scoping.md` §5 raised never came
  up. If a source build is ever needed, `docs/build.md` in the tarball is the
  reference and `scripts/build_sentencepiece_static.sh` is the sudo-free route.
- **Nothing needed sudo.** No system package was installed, no system Python
  was touched, no venv was needed at all — the adapters are stdlib `ctypes`.

## 7. Reproducing

```bash
bash bench/04/engines/nemo_speech/run.sh install   # curl + sha256sum -c + tar
bash bench/04/engines/nemo_speech/run.sh models    # nemo-speech pull x3, verified
bash bench/04/engines/nemo_speech/run.sh cli       # the CLI on 3 corpus WAVs
bash bench/04/engines/nemo_speech/run.sh smoke 3   # both adapters + wer.py
bash bench/04/engines/nemo_speech/run.sh eou 3     # endpointer at 800 and 200 ms
bash bench/04/engines/nemo_speech/run.sh pass      # the full manifest (not run here)
```

Logs from this session are in `logs/`: `cli-3wav.txt`, `run-install.txt`,
`run-models.txt`, `run-cli.txt`, `run-smoke.txt`, `run-eou.txt`,
`bench-rtf.txt`, `smi-*.txt`. Harness output from the `run.sh` verbs lands in
`runs/` under this directory, deliberately not in `bench/04/runs/`, which
other sessions are writing to.
