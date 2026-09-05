# Task 04 Part C candidate 2 — NVIDIA NeMo on arm64 / CUDA 13 / sm_121

**Result: PASS.** `nemo_toolkit[asr]` installs from PyPI wheels on this box
with no source build, no system package and no container. Both the
cache-aware streaming model and a Canary-class model load on the GPU and
transcribe. Total effort 25 minutes against a 2-hour box, of which 1m24s was
wheel download.

This also answers the `REWRITE-PLAN.md` section 9 row *"NeMo will not build
on arm64 for the diarizer"*: it does install, so the diarizer is not blocked
by the toolkit itself.

| | |
|---|---|
| Box | gx10-1, NVIDIA GB10, sm_121, Ubuntu 24.04.4, kernel 6.17.0-1032-nvidia, arm64 |
| Driver / toolkit | 580.173.02, CUDA 13.0 (`nvcc` V13.0.88) |
| Date | 2026-09-05 |
| Venv | `/home/ryan/venvs/nemo`, `uv venv --python 3.12` (CPython 3.12.14) |
| Under it | Tier A and Tier B vLLM both up; 77.5 GiB of the 121.6 GiB unified pool already held by them |

## 1. Install

```bash
uv venv --python 3.12 /home/ryan/venvs/nemo
VIRTUAL_ENV=/home/ryan/venvs/nemo uv pip install "nemo_toolkit[asr]"
```

Full log: `install.log`. Full pin list: `freeze.txt` (148 packages).

```
Using Python 3.12.14 environment at: venvs/nemo
Resolved 148 packages in 1.47s
   Building antlr4-python3-runtime==4.9.3
Downloading torch (433.0MiB)
Downloading nvidia-cudnn-cu13 (620.8MiB)
Downloading triton (216.0MiB)
Downloading nvidia-nccl-cu13 (206.0MiB)
      Built antlr4-python3-runtime==4.9.3
Prepared 73 packages in 1m 24s
Installed 148 packages in 133ms
```

**No failure to record.** The four risks the brief named did not
materialise:

| Risk in the brief | What happened |
|---|---|
| torch resolves without CUDA on aarch64 | It did not. `torch==2.14.0` came from PyPI as `2.14.0+cu130` — the default aarch64 wheel *is* a CUDA 13 build, exactly as task 01's `bench/01/vllm/scoping.md` §2.3 recorded. No `--index-url` needed. |
| `numba` has no arm64 wheel | `numba==0.67.0` + `llvmlite` installed as wheels. NeMo's RNN-T loss (`warprnnt_numba`) initialises. |
| `pynini` needs a source build | **`nemo_toolkit[asr]` 3.0.0 does not depend on pynini at all.** It is not in the 148 packages. |
| `texterrors` needs a source build | Also absent from the dependency set. |

The only thing built from source was `antlr4-python3-runtime==4.9.3`, a pure
-Python sdist; it built in seconds.

Versions that matter:

```
nemo-toolkit==3.0.0        torch==2.14.0 (+cu130)      triton==3.8.0
transformers==5.16.1       pytorch-lightning==2.6.5    numba==0.67.0
lhotse==1.33.0             librosa==1.0.0              numpy==2.5.2
sentencepiece==0.2.2       soundfile==0.14.0           soxr==1.1.0
nvidia-cudnn-cu13==9.24.0.43   nvidia-nccl-cu13==2.30.7
```

## 2. CUDA and sm_121

```bash
/home/ryan/venvs/nemo/bin/python bench/04/engines/nemo/run.py env
```

```
torch: 2.14.0+cu130 cuda build: 13.0
cuda available: True
device: NVIDIA GB10
capability: (12, 1)
compiled arch list: ['sm_80', 'sm_90', 'sm_100', 'sm_110', 'sm_120']
```

`sm_121` is **not** in the wheel's arch list, but GB10 runs the `sm_120`
cubins (same family, minor-compatible) and every kernel exercised here ran:
`torch.randn(...,device='cuda') @ ...` returns, the Conformer encoder steps,
Canary's transformer decodes. Nothing needed a PTX JIT fallback or a source
build. `import nemo.collections.asr` takes 25 s cold, ~5 s warm.

Benign warnings, recorded so nobody chases them:

```
OneLogger: Setting error_handling_strategy to DISABLE_QUIETLY_AND_REPORT_METRIC_ERROR ...
No exporters were provided. This means that no telemetry data will be collected.
Error getting class at nemo.collections.asr.modules.transformer.get_nemo_transformer:
  Located non-class of type 'function' while loading '...get_nemo_transformer'
```

The last one appears while restoring Canary and does not stop the restore.

## 3. The context-ordering trap (a real finding, not a NeMo bug)

The first Canary run failed, twice, with ~30 GiB of the unified pool free:

```
torch.AcceleratorError: CUDA error: out of memory
Search for `cudaErrorMemoryAllocation' in https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__TYPES.html for more information.
The CUDA driver logged these messages, which may provide useful details:
Returning 2 (CUDA_ERROR_OUT_OF_MEMORY) from cuDevicePrimaryCtxRetain
```

It is not the model size — `canary-1b-flash` is 3.29 GiB of parameters and
0.04 GiB of buffers, and once loaded it takes 4.8 GiB of GPU. The failure is
in **creating the CUDA primary context** in a process that has *already*
grown large. `ASRModel.restore_from()` untars a 3.4 GB `.nemo` and holds the
state dict, so by the time the first `.to("cuda")` runs the process is
~7 GiB of RSS, and `cuDevicePrimaryCtxRetain` returns OOM on GB10's unified
memory.

Reproduced from the other side with plain CUDA 13.0 C (`nvcc`, no torch, no
Python) while Tier A was warming up:

```
cudaGetDeviceCount -> 0 (no error), n=1
cudaSetDevice(0) -> 2 (out of memory)
cudaFree(0) -> 0 (no error)
cudaMemGetInfo -> 0 (no error) free=1.27 GiB total=121.63 GiB
dev0: NVIDIA GB10 sm_121
cudaMalloc 256MB -> 0 (no error)
```

Two things follow, and both belong in the gateway's design:

1. **`cudaMemGetInfo` "free" tracks `MemFree`, not `MemAvailable`.** With
   Tier A at `GPU_MEM_UTIL=0.50` and Tier B at `0.20`, 77.5 GiB of the
   121.6 GiB pool is held by the two vLLM engines, and CUDA's free figure
   dropped to 1.27 GiB while page cache was full. Page cache is *not*
   reclaimed on CUDA's behalf. The NGC vLLM release note's
   `sync && echo 3 > /proc/sys/vm/drop_caches` is the documented remedy and
   **needs sudo**, so it was not run; the cache drained on its own within a
   couple of minutes and CUDA free went back to 24-33 GiB.
2. **Touch CUDA first.** Creating the primary context while the process is
   still small (`torch.zeros(1, device="cuda")` as the first CUDA call) makes
   the load deterministic. `run.py` and `adapters/nemo_cache_aware.py` both do
   this in `_touch_cuda()` / `touch_cuda()`, and Canary is restored to CPU and
   then `.to(device)` rather than with `map_location="cuda"`.

Any third CUDA process on this box should do the same. This is a
contention finding about the layout, not about NeMo.

## 4. Models (pinned)

```bash
/home/ryan/venvs/nemo/bin/python - <<'EOF'
from huggingface_hub import hf_hub_download
hf_hub_download("nvidia/nemotron-speech-streaming-en-0.6b",
                revision="ebe59e5a817142986528bbbee5dba8db7b38ed50",
                filename="nemotron-speech-streaming-en-0.6b.nemo")
hf_hub_download("nvidia/canary-1b-flash",
                revision="2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e",
                filename="canary-1b-flash.nemo")
EOF
```

| Model | Revision | File | Size | Download |
|---|---|---|---|---|
| `nvidia/nemotron-speech-streaming-en-0.6b` | `ebe59e5a817142986528bbbee5dba8db7b38ed50` (2026-08-05) | `nemotron-speech-streaming-en-0.6b.nemo` | 2358.5 MiB | 30.0 s |
| `nvidia/canary-1b-flash` | `2b6e4d2dacb11cc1b1724de31bb48fe68c26c12e` (2026-06-29) | `canary-1b-flash.nemo` | 3376.7 MiB | 34.6 s |

Both are ungated and pull anonymously. This is the *same* streaming model
the parakeet.cpp baseline uses, so candidates 1, 2 and 3 are three runtimes
over one checkpoint — the comparison is a runtime comparison, not a model
comparison. `nvidia/canary-1b-v2` (2026-08-31) and `nvidia/parakeet-tdt-0.6b-v3`
(2026-08-05) also exist and are ungated if a newer Canary-class row is wanted
later.

## 5. What the streaming model actually is

`nemotron-speech-streaming-en-0.6b` restores as an **`EncDecRNNTBPEModel`**
with a `ConformerEncoder`, `att_context_style: chunked_limited`, 24 layers,
d_model 1024, `causal_downsampling: true`, subsampling factor 8.

`model.encoder.set_default_att_context_size([70, N])` is the latency dial;
the checkpoint ships four settings, and each gives a different encoder step:

| `att_context_size` | `streaming_cfg.chunk_size` / `shift_size` | audio per step | lookahead |
|---|---|---|---|
| `[70, 0]` | `[1, 8]` | 80 ms | 80 ms |
| `[70, 1]` | `[9, 16]` | 160 ms | 160 ms |
| `[70, 6]` | `[49, 56]` | 560 ms | 560 ms |
| `[70, 13]` (default) | `[105, 112]` | 1120 ms | 1120 ms |

`last_channel_cache_size=70`, `pre_encode_cache_size=[0, 9]`,
`drop_extra_pre_encoded=2`.

**The cache-aware streaming API exists and has partials.**
`model.conformer_stream_step(...)` is present on the model and returns
`(pred_out, transcribed_texts, cache_last_channel, cache_last_time,
cache_last_channel_len, previous_hypotheses)`; `return_transcription=True`
gives a growing hypothesis on every step, which is exactly a partial.
`nemo.collections.asr.parts.utils.streaming_utils.CacheAwareStreamingAudioBuffer`
is the chunker NeMo's own example uses, and it needs the whole file up front,
so `adapters/nemo_cache_aware.py` reimplements its chunk arithmetic
incrementally over arriving audio (same `chunk_size` / `shift_size` /
`pre_encode_cache_size` / `drop_extra_pre_encoded` logic, verified against
the source).

**There is no EOU.** `conformer_stream_step` returns hypotheses and cache
tensors and nothing else. The RNN-T decoder has no endpoint head, no
end-of-turn token, no silence rule. `emits_eou = False` for both NeMo
engines and the harness's EOU columns read `n/a`. If NeMo is chosen, the
gateway endpoints on its own rules.

## 6. Smoke measurements

One utterance, `~/corpora/librispeech/wav/1089-134686-0006.wav` (10.55 s),
fed at wall-clock pace, both vLLM servers up:

```bash
/home/ryan/venvs/nemo/bin/python bench/04/engines/nemo/run.py stream --att-context-size 70,1
/home/ryan/venvs/nemo/bin/python bench/04/engines/nemo/run.py canary
```

### Streaming — `nemotron-speech-streaming-en-0.6b`, CUDA

| `att_context_size` | steps | partials | partial lat p50 | p95 | final after EOS | load | RSS |
|---|---|---|---|---|---|---|---|
| `[70, 0]` (80 ms) | 132 | 31 | **0.021 s** | 0.026 s | -0.045 s | 4.1 s | 2113 MiB |
| `[70, 1]` (160 ms) | 66 | 28 | **0.023 s** | 0.025 s | -0.042 s | 4.5 s | 2232 MiB |
| `[70, 13]` (1120 ms) | 10 | 10 | 0.026 s | **0.210 s** | 0.025 s | 4.8 s | 2120 MiB |

A negative "final after end of speech" means the last encoder step finished
before wall-clock reached the end of the audio: the compute is not the
bottleneck at these settings, the lookahead is. Note the p95 jump at
`[70, 13]` — a 1120 ms step costs 210 ms to compute and only produces a
partial once per 1.12 s of audio.

`[70, 1]` is the adapter default: same partial latency as `[70, 0]` with
half the steps.

Transcript at every setting, reference-correct:

```
'The dull light fell more faintly upon the page whereon another equation
 began to unfold itself slowly and to spread abroad its widening tail'
```

Memory: `MemAvailable` delta over load+run **5.6-8.6 GiB** (it includes the
2.4 GB checkpoint's page cache); process RSS 2.1-2.2 GiB; CUDA free after
load 19.7-26.8 GiB of 121.6.

### Batch — `canary-1b-flash`, CUDA

```
restore_from: 41.22 s     model class: EncDecMultiTaskModel
wav 10.55 s -> transcribe 0.248 s (RTFx 42.6)
EOU / endpoint events: none (batch-only model, no streaming API)
final: ' The dull light fell more faintly upon the page whereon another equation
         began to unfold itself slowly and to spread abroad its widening tale.'
MemAvailable delta: 7005 MiB   process RSS 1095 -> 6396 MiB
```

Load is slow (41 s) because the restore goes CPU-first to dodge the
context-ordering trap in §3; GPU-direct restore is ~10 s when it works.
4.8 GiB of GPU after load. Note `tale` for `tail` — Canary punctuates and
normalises, which will cost it in WER against LibriSpeech references unless
`wer.py`'s normalisation strips it; the streaming model gets `tail` right.

## 7. Adapters

- `bench/04/adapters/nemo_cache_aware.py` — `--engine nemo`, streaming,
  `emits_eou = False`. Worker thread does mel + encoder step and stamps
  `wall_s` itself; `feed()` only enqueues.
- `bench/04/adapters/nemo_canary.py` — `--engine nemo_canary`, batch-only
  wrapper around `NemoCanary` in the same module.

Both must be run with the NeMo venv's interpreter, since the harness is
stdlib-only:

```bash
/home/ryan/venvs/nemo/bin/python bench/04/stream_feed.py --engine nemo \
    --manifest bench/04/corpus/manifest.tsv --limit 3
/home/ryan/venvs/nemo/bin/python bench/04/stream_feed.py --engine nemo_canary \
    --manifest bench/04/corpus/manifest.tsv --limit 3
```

Smoke results (3 utterances, 28.0 s of audio, both vLLM servers up):

```
nemo         ok 3, partial p50 0.024s p95 0.028s, final p50 0.046s, EOU n/a
             pacing: feed overrun p50/p95/max 0.000s; worst chunk late max 0.086s
nemo_canary  ok 3, partials n/a, final p50 0.282s p95 0.702s, EOU n/a
             pacing: feed overrun 0.000s; worst chunk late max 0.001s
```

`worst chunk late max 0.086s` on the streaming adapter is one chunk, at the
start, while the first encoder step and its CUDA autotune run; the p95 is
0.078 s and the feed overrun is zero, so the pacing held. Watch this on the
full pass — if it grows, the encoder thread is stealing the feeder's slot.

One adapter fix worth recording: handing Canary raw samples rather than a
manifest row raises

```
AssertionError: Missing key 'prompt_language' in slot_values -- cannot resolve
the correct sub-tokenizer in the aggregate tokenizer.
```

because it is a multi-task model. `transcribe(..., source_lang="en",
target_lang="en", task="asr", pnc="yes")` fixes it; those four are adapter
options.

## 8. Not done, and why

- No full-manifest pass, no `gpu_sample.sh` run, no WER. The brief for this
  agent was smoke-level only ("transcribe one WAV each", "no full passes").
- The NGC `nvcr.io/nvidia/nemo` container was not pulled: the venv resolved
  in 1.5 s and installed in 1m24s, so the container path was never needed.
  It remains the fallback if a future NeMo version stops resolving.
- Nothing needed sudo. The one thing that *would* have needed it —
  `echo 3 > /proc/sys/vm/drop_caches` to clear page cache for CUDA — was not
  run; §3 records the symptom and the no-sudo workaround.
