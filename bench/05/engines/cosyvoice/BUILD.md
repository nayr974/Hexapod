# CosyVoice 3 on vLLM-Omni — build log, gx10-1

Task 05 Part C, **PICK A** (`bench/05/scoping.md` §0, §4, §5.3).
Box: `gx10-1`, DGX Spark, NVIDIA GB10 **sm_121**, arm64, Ubuntu 24.04,
kernel 6.17.0-1032-nvidia, driver 580.173.02, CUDA 13.0.88.
Date: 2026-09-05. All timestamps are the box's clock (UTC).

Build box opened **17:50:36**, closed **18:20** (see §9). No `sudo`, no
system Python, nothing installed into `/home/ryan/venvs/vllm`,
`/home/ryan/venvs/vllm-omni` (the other agent's Fish venv) or
`/home/ryan/venvs/kokoro`. Ports touched: **8011 only**. Tier A (:8000) and
Tier B (:8004) were not signalled.

Files in this directory:

| file | what |
|---|---|
| `install-00-venv.txt` | `uv venv` + `huggingface_hub`, verbatim |
| `install-01-vllm-omni.txt` | `vllm==0.28.0` + `vllm-omni==0.28.0`, verbatim |
| `install-02-s3tokenizer.txt` | the one missing dependency, verbatim |
| `freeze.txt` | `uv pip freeze` of the finished venv |
| `download.log` | `hf download`, sizes, sha256 of key files |
| `serve.sh` | the launcher (§4) |
| `cosyvoice3.packaged.yaml` | the deploy config vllm-omni ships, unmodified |
| `cosyvoice3.gx10.yaml` | that file with three numbers changed (§4) |
| `probe.py` | one-request probe through the real adapter |
| `boot1-fa3.txt`, `boot3-sdpa.txt` | the boot commands and the box state at each |
| `fa3-request.txt` | the **no-override** run: backend selection and two requests |
| `sdpa-request.txt` | the same two requests with `DIFFUSION_ATTENTION_BACKEND=sdpa` |
| `memory-cudnn.txt`, `memory-sdpa.txt` | serving footprint |
| `smoke-limit3.txt` | `tts_feed.py --engine cosyvoice --limit 3`, the emotive runs, and the level check |
| `intelligibility-smoke.txt` | `intelligibility.py` over the six smoke items |
| `out/*.wav` | the probe audio |

---

## 0. Summary

- **It builds, it serves, it streams, it clones and it takes instruct text.**
  Install was 23 s (everything was in the `uv` cache) plus one missing
  dependency; the 9.75 GB download was 2 m 03 s; first boot to
  `Application startup complete` was 3 m 40 s.
- **The headline finding is that `bench/05/scoping.md` §2.5 — the fa3-fwd /
  sm_121 hazard, the note's "single most load-bearing finding" — DID NOT
  FIRE.** Booted with `DIFFUSION_ATTENTION_BACKEND` unset, vLLM-Omni 0.28.0
  does not reach `fa3_fwd` at all on this GPU. It logs

  ```
  INFO 09-05 17:59:41 [platform.py:221] Defaulting to diffusion attention backend CUDNN_ATTN (Blackwell sm_121, cuDNN 92000)
  INFO 09-05 17:59:41 [selector.py:89] Resolved diffusion attention backend 'CUDNN_ATTN' for role='self' via platform default
  ```

  and synthesises correctly. There is a **platform default selector ahead of
  the `fa.py` FA4→FA3 fallback the scoping note read**, and on Blackwell
  sm_121 with cuDNN 9.20 it picks cuDNN attention. `scoping.md` §9 open
  question 1 is answered: **yes**, stock vLLM-Omni 0.28.0 boots and serves a
  DiT-decoder TTS model on sm_121 without the override. See §5.
- The **emotion mechanism is not what the scoping note expected either**: the
  OpenAI `instructions` field is never read on the CosyVoice 3 path. Instruct
  text goes in `ref_text`, terminated by `<|endofprompt|>`. See §7.
- `s3tokenizer` is a **required, undeclared** dependency of the CosyVoice 3
  path. See §2.

---

## 1. Install

Own venv, `uv`, Python 3.12, per the brief. `vllm-omni` needs its own venv on
this box (`scoping.md` §2.4: `transformers<5.15` vs Tier A's 5.16.1), and it
could not share the `vllm-omni` venv either, because that one is the other
agent's Fish server.

```
# 17:50:36
$ uv --version                                   uv 0.12.9 (aarch64-unknown-linux-gnu)
$ uv venv --python 3.12 /home/ryan/venvs/cosyvoice
Using CPython 3.12.14
Creating virtual environment at: /home/ryan/venvs/cosyvoice
$ VIRTUAL_ENV=/home/ryan/venvs/cosyvoice uv pip install 'huggingface_hub[cli]'
Resolved 15 packages in 139ms
Installed 15 packages in 7ms   (huggingface-hub==1.30.0, hf-xet==1.6.0, ...)
warning: The package `huggingface-hub==1.30.0` does not have an extra named `cli`
```

`huggingface_hub` 1.30.0 no longer has a `cli` extra; the `hf` entry point
ships in the base wheel, so the warning is cosmetic.

```
# 17:50:36 -> 17:50:59, real 23 s
$ VIRTUAL_ENV=/home/ryan/venvs/cosyvoice uv pip install 'vllm==0.28.0' 'vllm-omni==0.28.0'
Resolved 239 packages in 26ms
Installed 224 packages in 130ms
```

23 seconds, because every wheel was already in the `uv` cache from the other
venvs on this box. **Nothing was compiled and nothing was built from source**
— `vllm_omni-0.28.0` is `py3-none-any` and every binary dependency has an
aarch64 wheel, exactly as `scoping.md` §2.4 predicted. Full list in
`install-01-vllm-omni.txt`; `uv pip freeze` in `freeze.txt`.

Versions, from the venv itself:

```
$ /home/ryan/venvs/cosyvoice/bin/python -c 'import vllm_omni,vllm,torch,transformers; ...'
vllm-omni 0.28.0
vllm      0.28.0
torch     2.13.0+cu130
transformers 5.14.1
```

### The pin is *not* enforced, so it was written out

`vllm-omni` 0.28.0 declares no dependency on `vllm` at all
(`scoping.md` §2.4). `uv pip install 'vllm==0.28.0' 'vllm-omni==0.28.0'`
therefore states the pairing explicitly rather than trusting the resolver to
notice; that is the whole reason both are named on the command line.

## 2. `s3tokenizer` — a required dependency vllm-omni does not declare

The first boot got as far as stage-0 multimodal profiling and died. Verbatim,
from `cosyvoice3.py:210` via `logs/cosyvoice-gmu0.10-fa3.log`:

```
  File ".../vllm_omni/model_executor/models/cosyvoice3/cosyvoice3.py", line 329, in _call_hf_processor
    speech_token, speech_token_len = self._extract_speech_token_via_s3(audio, device)
  File ".../vllm_omni/model_executor/models/cosyvoice3/cosyvoice3.py", line 227, in _extract_speech_token_via_s3
    model, _s3, dev = self._ensure_s3_model()
  File ".../vllm_omni/model_executor/models/cosyvoice3/cosyvoice3.py", line 210, in _ensure_s3_model
    raise ImportError(
ImportError: CosyVoice3 speech-token extraction requires the 's3tokenizer' package; install it with `pip install s3tokenizer`.
```

It is an optional import by design (`cosyvoice3.py:204-206`: "s3tokenizer is
imported lazily (kept off the module top level) so callers that don't use the
CosyVoice3 talker need not install it"), and there is **no `[cosyvoice3]`
extra** on the `vllm-omni` wheel to pull it — `vllm_omni-0.28.0` declares
`fa4` and `indextts2` only. So on a fresh venv, CosyVoice 3 cannot boot out
of the box. This is a finding about the runtime, not about this box.

```
# 17:56:14 -> 17:56:15, real ~1 s
$ VIRTUAL_ENV=/home/ryan/venvs/cosyvoice uv pip install s3tokenizer
Resolved 46 packages in 356ms
Installed 11 packages in 384ms
 + s3tokenizer==0.3.0
 + onnx==1.22.0
 + cfgv, distlib, identify, nodeenv, platformdirs, pre-commit,
   python-discovery, virtualenv
 ~ nvidia-cusparselt-cu13==0.8.1
```

`s3tokenizer` 0.3.0 is pure Python over torch + onnx; no aarch64 gap, no
build step. It pulls `pre-commit` and `virtualenv` as *runtime* dependencies,
which is upstream sloppiness rather than anything this box cares about. Note
it downloads its own tokeniser checkpoint on first use rather than reading
the model repo's bundled `speech_tokenizer_v3.onnx`.

## 3. Model

```
# 17:50:42 -> 17:52:45, real 2m03s, unauthenticated, no token needed
$ /home/ryan/venvs/cosyvoice/bin/hf download FunAudioLLM/Fun-CosyVoice3-0.5B-2512 \
      --revision 29e01c4e8d000f4bcd70751be16fa94bf3d85a18
```

Revision **`29e01c4e8d000f4bcd70751be16fa94bf3d85a18`**, the SHA the scoping
note pinned on 2026-09-05; it had not moved. Not gated, no HF token.

**Size: 9,747,516,745 B (9.08 GiB on disk) across 14 entries.**

| bytes | file |
|---:|---|
| 2,024,682,701 | `llm.rl.pt` |
| 2,024,669,519 | `llm.pt` |
| 1,329,116,148 | `flow.pt` |
| 1,326,216,933 | `flow.decoder.estimator.fp32.onnx` |
| 969,451,579 | `speech_tokenizer_v3.batch.onnx` |
| 969,451,503 | `speech_tokenizer_v3.onnx` |
| 988,097,824 | `CosyVoice-BlankEN/model.safetensors` (the Qwen text tower) |
| 83,202,622 | `hift.pt` |
| 28,303,423 | `campplus.onnx` |
| 11,982 | `README.md` |
| 6,934 | `cosyvoice3.yaml` |
| 47 | `configuration.json` |
| 2 | `config.json` |

sha256 of the load-bearing files:

```
69f43bd545131c30e98947fb360ea8b4dc9916d8e83dded7757c7ea4f5a24970  llm.pt
a6fab32a7825e5b0bc855ddd948f8db9370b0a786fbc249caa4595e95b608e4b  flow.pt
b279d7641eb97ae55b3b540cfba4f953c26492a2df758328a89a4d007ab87a65  hift.pt
f5a6b2c6f05139d0f18861a1fe506f751e787026b77c05f7e8fef9f8a4405965  cosyvoice3.yaml
44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a  config.json
```

That last hash is the sha256 of the two bytes `{}` — **the repo's
`config.json` is literally empty**. vLLM-Omni handles it by matching the model
*basename* against its own `deploy/*.yaml` stems
(`entrypoints/utils.py:212 _try_resolve_omni_model_type`) and patching a
config in: `INFO [arg_utils.py:299] Patched empty HF config with
model_type=cosyvoice3 at /tmp/omni_hf_config_1pdvnxkm`. No `--hf-overrides`
is needed. It also means the boot logs two harmless errors,

```
ERROR [repo_utils.py:104] Error retrieving safetensors: 'FunAudioLLM/Fun-CosyVoice3-0.5B-2512' is not a safetensors repo. Couldn't find 'model.safetensors.index.json' or 'model.safetensors' files.
```

which are expected — the weights are `.pt`, not safetensors — and

```
WARNING [model.py:2373] The model's config.json does not contain any of the keys to determine the original maximum length of the model. Assuming the model's maximum length is 2048.
```

which is why stage 0 runs at `max_seq_len=2048`.

**Licence: apache-2.0.** The repo ships **no `LICENSE` file**; the licence is
the HF card metadata only. That is weaker provenance than a file in the tree,
and it should be re-checked before anything goes into `deploy/`. It is still
the most permissive licence of any candidate in this task — the Fish baseline
is a non-commercial research licence (`scoping.md` §2.6).

Two talkers ship (`llm.pt` and `llm.rl.pt`); vLLM-Omni loads `llm.pt`. The
`flow.decoder.estimator.fp32.onnx` is only used by the optional TensorRT
code2wav path; `configs/cosyvoice3.py:50-52` would otherwise fetch an fp16
export from `yuekai/Fun-CosyVoice3-0.5B-2512-FP16-ONNX`. **No such fetch
happened on any boot here** — nothing outside the pinned repo and
`s3tokenizer`'s own checkpoint was downloaded.

## 4. Serve

`serve.sh` (port **8011**, `DETACH` / `DRY_RUN` / `GPU_MEM_UTIL` / `LOG` /
`PORT`, task 01 style) plus `FA3=1`, `MAX_NUM_SEQS` and
`CODEC_CHUNK_FRAMES`. The command it builds:

```
DIFFUSION_ATTENTION_BACKEND=sdpa /home/ryan/venvs/cosyvoice/bin/vllm-omni serve \
  FunAudioLLM/Fun-CosyVoice3-0.5B-2512 --omni \
  --revision 29e01c4e8d000f4bcd70751be16fa94bf3d85a18 \
  --host 127.0.0.1 --port 8011 \
  --deploy-config bench/05/logs/cosyvoice-deploy-gmu0.10-seqs4-ccf15.yaml \
  --trust-remote-code
```

`--trust-remote-code` is not a choice here: the shipped stage config sets it
on both stages (`cosyvoice3.yaml:46,67`). Recorded as a supply-chain fact
about the run, per `scoping.md` §5.3.

### The deploy config, and the three numbers that changed

vLLM-Omni's per-stage knobs are not CLI flags. `cosyvoice3.packaged.yaml` is
the file the wheel ships, byte-for-byte; `cosyvoice3.gx10.yaml` is that file
with three values turned into `serve.sh` variables and **nothing else**:

| knob | packaged | here | why |
|---|---|---|---|
| stage 0 `gpu_memory_utilization` | 0.4 | 0.0667 | the packaged 0.4 + 0.2 = 0.6 assumes it owns the device; Tier A and Tier B hold most of the 121.63 GiB unified pool |
| stage 1 `gpu_memory_utilization` | 0.2 | 0.0333 | same, keeping the packaged 2:1 split |
| `max_num_seqs` (both stages) | 8 | 4 | the packaged file's **own** remedy for a GPU slower than an H100 |
| `codec_chunk_frames` | 15 | 15 | left at the packaged value; the knob exists so the file's second remedy can be tried |

The `max_num_seqs` change is following the shipped documentation, not tuning
past it: the packaged comment says the 8/15 defaults are H100-tuned and that
on the slower H20-3e they regressed streaming continuity from ~86% to ~78% at
concurrency 4, "because code2wav can't produce mel chunks fast enough … →
buffer underruns → audible gaps", and prescribes lowering `max_num_seqs` to 4
first. GB10 is slower than an H100. The rendered config every run used is
written beside its log.

`enforce_eager: true` on stage 1 is the packaged value and was left alone
(CUDA graphs do not work with the code2wav dynamic conv shapes).

## 5. The fa3-fwd / sm_121 hazard — the deliberate boot without the override

`scoping.md` §2.5 and §7 risk 1 predicted that CosyVoice 3's flow-matching
DiT would route through `vllm_omni/diffusion/attention/backends/utils/fa.py`,
find no CuTe FA4 installed, fall through to the Hopper-only `fa3_fwd` wheel
and die with "no kernel image is available for execution on the device". The
prediction was tested directly (`FA3=1 ./serve.sh`, `boot1-fa3.txt`,
`fa3-request.txt`).

**It did not happen.** With `DIFFUSION_ATTENTION_BACKEND` unset, stage 1 logs,
verbatim:

```
(StageEngineCoreProc_stage1_replica0 pid=4126793) INFO 09-05 17:59:41 [platform.py:221] Defaulting to diffusion attention backend CUDNN_ATTN (Blackwell sm_121, cuDNN 92000)
(StageEngineCoreProc_stage1_replica0 pid=4126793) INFO 09-05 17:59:41 [selector.py:89] Resolved diffusion attention backend 'CUDNN_ATTN' for role='self' via platform default
```

and the server reached `INFO: Application startup complete.` at 18:00:10, and
then synthesised correctly on both a neutral and an emotive request (§6).
There is no `fa3` string anywhere in the boot log and no kernel-image error.

Two things follow, and both belong in `docs/results/`:

1. **The scoping note read a real code path but not the one that runs.**
   `fa.py:60-73`'s FA4-then-FA3 fallback is downstream of a **platform default
   selector** (`platform.py:221`) that vLLM-Omni 0.28.0 consults first, and on
   Blackwell sm_121 with cuDNN 9.20 that selector returns `CUDNN_ATTN`. The
   `fa3_fwd` wheel is installed, is Hopper-only (`scoping.md` §8 confirms
   sm_80/sm_90a SASS, no PTX) and is simply never called.
2. **`DIFFUSION_ATTENTION_BACKEND=sdpa` is therefore insurance, not a
   requirement.** It stays the `serve.sh` default because it is the documented
   in-tree switch and it makes the run reproducible independent of which cuDNN
   is on the box; `FA3=1` reproduces the platform default. Both were measured
   (§6), so the cost of the insurance is on the record rather than assumed.

Stage 0's own (non-diffusion) attention picked `FLASH_ATTN` / "FlashAttention
version 2" and gave no trouble.

The third-CUDA-context hazard from task 04 did not fire either: no
`cudaSetDevice` failure on any of the three boots. `MemFree` at each boot is
in `boot1-fa3.txt` / `boot3-sdpa.txt`.

## 6. Serve result and numbers

**Served.** Three boots, all at `GPU_MEM_UTIL=0.10`, `max_num_seqs 4`,
`codec_chunk_frames 15`, port 8011.

| boot | when | override | outcome |
|---|---|---|---|
| 1 | 17:55:16 | `FA3=1` (none) | died at stage-0 profiling: `ImportError: ... 's3tokenizer' ...` (§2) |
| 2 | 17:56:30 | `FA3=1` (none) | **ready 18:00:10, 3 m 40 s**, backend `CUDNN_ATTN` |
| 3 | 18:04:16 | `DIFFUSION_ATTENTION_BACKEND=sdpa` | **ready 18:08:1x, ~3 m 55 s**, backend `CUDNN_ATTN` again |

Boot 3 was slower in wall-clock despite a warm `torch.compile` cache
(`torch.compile took 0.47 s in total` against 7.35 s cold) because by then the
Fish server on :8010 had come up beside it and the box was into swap.

### Memory

`memory-cudnn.txt` (boot 2, three servers resident) and `memory-sdpa.txt`
(boot 3, four servers resident). `nvidia-smi --query-compute-apps`, ours only:

| process | boot 2 | boot 3 |
|---|---:|---:|
| API server | 1,426 MiB | 1,426 MiB |
| stage 0 (talker) | 8,526 MiB | 8,552 MiB |
| stage 1 (code2wav) | 2,364 MiB | 2,370 MiB |
| **total** | **12,316 MiB = 12.03 GiB** | **12,348 MiB = 12.06 GiB** |

which is the 0.10 fraction of 121.63 GiB, as asked. The profiler's own line,
verbatim (boot 2):

```
INFO 09-05 17:59:29 [gpu_worker.py:804] Free memory on device (38.46/121.63 GiB) on startup. Desired GPU memory utilization is (0.0667, 8.11 GiB). Actual usage is 5.64 GiB for consumed memory (weights + non-torch), 1.06 GiB for peak activation, and 0.07 GiB for CUDAGraph memory. Replace gpu_memory_utilization config with `--kv-cache-memory=1285655621` (1.2 GiB) to fit into requested memory, or `--kv-cache-memory=33871144448` (31.54 GiB) to fully utilize gpu memory. Current kv cache memory in use is 5.8 GiB.
INFO 09-05 17:58:25 [base.py:147] Available KV cache memory: 5.8 GiB (process-scoped)
INFO 09-05 17:58:25 [kv_cache_utils.py:1869] GPU KV cache size: 506,960 tokens, Maximum concurrency for 2,048 tokens per request: 247.54x
Model loading took 0.95 GiB memory and 1.708735 seconds      (stage 0)
Model loading took 0.83 GiB memory and 1.387652 seconds      (stage 1)
```

Two things worth carrying forward. First, **the profiler is process-scoped
here, not device-scoped** ("Available KV cache memory: 5.8 GiB
(process-scoped)"), so the RRRobot Fish KV pathology — where `non_torch`
absorbed whatever else was on the GPU and the footprint became a function of
boot order — did **not** reproduce for this engine. `--kv-cache-memory-bytes`
was not needed and was not used. Second, **5.8 GiB of the 12 GiB is KV cache
for a model that only ever sees 2,048 tokens** ("Maximum concurrency … 247.54x"
for a 4-sequence server). The engine would fit in roughly 7 GiB with
`--kv-cache-memory=1285655621`, and the pass agent should take that if memory
is tight; it was left alone here because the brief says baseline first,
tuning after.

The third-CUDA-context hazard from task 04 did not fire on any of the three
boots — no `cudaSetDevice` failure. `MemFree` at each boot: 10,104,588 kB
(boot 1), 30,668,352 kB (boot 2), 40,046,744 kB (boot 3).

### Two non-fatal fallbacks worth recording

```
WARNING 09-05 18:07:29 [cosyvoice3.py:163] CosyVoice3: TensorRT campplus build failed (No module named 'tensorrt'); falling back to ONNX-Runtime speaker embedding
WARNING 09-05 18:02:33 [serving_speech.py:711] Usage: could not load a text tokenizer (Couldn't instantiate the backend tokenizer from one of: ...
```

`tensorrt` is not installed and was not installed: the ONNX-Runtime speaker
embedding is the documented fallback and installing TensorRT would be tuning
beyond the standard configuration. The second only affects the `usage` field
of the response.

### Latency, real-time factor, chunking

`probe.py` is one request through the real adapter. `smoke-limit3.txt` is the
harness. Native rate **24,000 Hz**, read from the engine's own WAV header, not
assumed.

**Quiet box** (boot 2, only Tier A + Tier B beside it), one neutral sentence,
"Yes, I can see the workbench from here.":

```
TTFA        : 0.731 s        audio 3.480 s   wall 2.019 s   RTF 0.580
chunks      : 6 (3 pairs)
  [ 0] t=  0.731 s     8186 B   0.171 s audio
  [ 1] t=  0.731 s    37894 B   0.789 s audio
  [ 2] t=  1.427 s     8186 B   0.171 s audio
  [ 3] t=  1.427 s    49414 B   1.029 s audio
  [ 4] t=  2.011 s     8186 B   0.171 s audio
  [ 5] t=  2.011 s    55174 B   1.149 s audio
```

**The chunk shape is a pair, every time**: an 8,186-byte piece (0.171 s = 4
codec frames at 25 Hz÷... i.e. 4,093 samples) arriving in the same
millisecond as a larger one. The steady-state pair is 0.96–1.32 s of audio,
consistent with `codec_chunk_frames: 15` at the model's 25 Hz token rate
(15/25 = 0.6 s of tokens, 2× mel ratio) plus the connector's framing. So the
**first audio out is 171 ms of speech at ~0.73 s**, and the granularity the
harness measures is 360–800 ms.

**Harness, three neutral items** (`--limit 3`), four servers resident:

```
TTFA        p50 0.738s  p95 0.748s  (n=3, min 0.738s, max 0.749s)
RTF         p50 0.562   p95 0.585   generation-only p50 0.325
underruns   0 of 3 items, 0 events, 0.000 s total gap
granularity p50 480.0 ms  (min 360.0, max 480.0)
pacing      sentence send late p50 0.000s max 0.000s
```

**Harness, three emotive items** (28 `super happy,laughing`; 29
`thoughtful,long pause`; 40 `whisper`):

```
TTFA        p50 0.641s  p95 0.735s   /   p50 0.746s  p95 0.756s (repeat run)
RTF         p50 0.477 / 0.449        generation-only p50 0.377 / 0.375
underruns   0 of 3 items, 0 events, 0.000 s
granularity p50 389.7 ms / 709.5 ms
```

**Zero underruns in every run**, which is the number `scoping.md` §5.3 and
risk 7 said to watch: the packaged config's H100-tuned defaults were expected
to starve code2wav on a slower GPU. At `max_num_seqs 4` and concurrency 1 they
do not. That is not a claim about concurrency 4; the paced 40-item pass is
where that gets tested.

**Contention dominates the spread, not the engine.** The same neutral sentence
repeated on the same server while Fish was loading beside it and the box was
15 GiB into swap:

| repeat | MemFree | TTFA | RTF |
|---|---:|---:|---:|
| first (Fish booting) | 3.19 GiB | 2.748 s | 1.688 |
| 1 | 3.45 GiB | 3.766 s | 2.081 |
| 2 | 3.35 GiB | 2.170 s | 0.821 |
| 3 | 3.39 GiB | 0.748 s | 0.626 |

so the honest numbers are **TTFA ≈ 0.73 s and RTF ≈ 0.45–0.59 with the box
quiet, degrading to 3.8 s / 2.08 with four model servers resident and swap
exhausted**. Whoever runs the paced 40-item pass must record `free -h` and
which servers were up beside it, or the row means nothing.

TTFA of ~730 ms is **not** the 250 ms first-audio target in
`REWRITE-PLAN.md:403`, and the first chunk is only 171 ms of audio, so it does
not buy the gap back. Where it goes is not measured here.

## 7. Endpoint, request shape, and the emotion mechanism

`POST /v1/audio/speech`, OpenAI-compatible, the same endpoint the Fish
baseline uses. The measured streaming shape:

```json
{"model": "FunAudioLLM/Fun-CosyVoice3-0.5B-2512",
 "input": "Yes, I can see the workbench from here.",
 "voice": "hexapod-ref",
 "stream": true, "stream_format": "audio", "response_format": "pcm"}
```

`stream: true` alone selects SSE `speech.audio.*` events in 0.28.0;
`stream_format: "audio"` is what gives raw PCM16. Voice cloning is mandatory
(`tts_adapters/cosyvoice3.py:22-40` rejects a request with no `ref_audio` and
no `ref_text`); the adapter uploads the reference once to
`POST /v1/audio/voices` and then sends only `voice`, which keeps the server's
speaker cache hot — see the adapter docstring for why that is not
interchangeable with inline `ref_audio`.

### The emotion mechanism, and two corrections to `scoping.md` §6

**(a) `instructions` is dead on this path.** `scoping.md` §6 rule 2 says the
instruct text "through vLLM-Omni … goes in `instructions`". It does not.
`_build_cosyvoice3_prompt()` (`serving_speech.py:2718-2757`) reads
`request.input` and `request.ref_text` and nothing else;
`request.instructions` is never looked at for `cosyvoice3`. Sending it is
silently a no-op — the item would render neutral and the emotion column would
be a lie.

What does work is `ref_text`. `serving_speech.py:2737-2739` prepends
`"You are a helpful assistant.<|endofprompt|>"` **only when the caller's
`ref_text` does not already contain `<|endofprompt|>`**, and
`cosyvoice3.py:277-290` concatenates the prompt-text tokens in front of the
target text. So a `ref_text` of the form
`"<instruct><|endofprompt|><reference transcript>"` puts the instruct in the
prompt-text slot, which is where upstream's `inference_instruct2` puts it.

**(b) `[sigh]` exists, so `sighs` does not have to become `[breath]`.**
`scoping.md` §6 flagged the native marker list as UNVERIFIED and mapped the
manifest's `sighs` to `[breath]` as "the nearest native marker". The list was
read this time — `model_executor/models/cosyvoice3/tokenizer.py:53-100`,
`CosyVoice3Tokenizer`'s `additional_special_tokens` — and it contains
`[sigh]`. The non-phoneme markers, in full, are

```
[breath] [noise] [laughter] [cough] [clucking] [accent] [quick_breath]
[hissing] [sigh] [vocalized-noise] [lipsmack] [mn]
<strong>...</strong>   <laughter>...</laughter>
```

plus `<|im_start|>`, `<|im_end|>`, `<|endofprompt|>`, `<|endofsystem|>`; the
rest of the list is ARPAbet phoneme tokens (`[AA]`…`[Z]`).
`configs/cosyvoice3.py:31` sets `allowed_special = "all"`, so they all survive
tokenisation. **`scoping.md` §9 open question 9 is closed.**

Anything bracketed that is *not* in that set is ordinary text and would be
read out loud, which is why the adapter strips every unmatched tag.

### The mapping table actually used

One string per manifest tag, chosen once (`README-adapters.md` rule 5). It is
`TAG_MAP` in `bench/05/adapters/cosyvoice.py` and `tag_map()` returns the whole
table into every item's JSONL record, so the Part C column is built from the
run and not from this file.

| manifest tag | mechanism | value sent |
|---|---|---|
| `happy` | instruct | "Speak happily, warm and bright." |
| `super happy` | instruct | "Speak with bright, delighted joy." |
| `excited` | instruct | "Speak excitedly, energetic and quick." |
| `very curious` | instruct | "Speak with strong curiosity, questioning and interested." |
| `thoughtful` | instruct | "Speak thoughtfully, considered and unhurried." |
| `very affectionate` | instruct | "Speak with warm affection, gentle and fond." |
| `sad` | instruct | "Speak sadly, subdued." |
| `very sad` | instruct | "Speak with deep sadness, quiet and heavy." |
| `shocked` | instruct | "Sound shocked and startled." |
| `angry` | instruct | "Speak angrily, firm and sharp." |
| `whisper` | instruct | "Whisper softly." |
| `laughing` | **native marker** | `[laughter]`, in place, in `input` |
| `sighs` | **native marker** | `[sigh]`, in place, in `input` |
| `long pause` | **adapter-side silence** | 350 ms; the sentence is split there, the halves are separate requests, nothing is sent to the engine |

Dramatic vs subtle is carried by the tag itself (`sad` / `very sad`), so each
register has its own row — two instruct phrasings, as `scoping.md` §6
prescribes. `TAG_MAP` also carries aliases for the RRRobot tags the manifest
does not currently use (`surprised`, `sleepy`, `calm`, `confused`,
`very angry`, `chuckle`, `sigh`, `pause`, `short pause`, `clearing throat`).
Multiple instruct tags in one sentence join with a space in order of
appearance.

Worked example, from the run:

```
tags        : 'super happy,laughing'
applied     : ["super happy -> instruct 'Speak with bright, delighted joy.'",
               'laughing -> [laughter]']
ref_text    : "Speak with bright, delighted joy.<|endofprompt|>Hello there. I'm your robot assistant, ..."
input       : 'The whole loop ran clean, [laughter] which almost never happens on a Friday.'
```

### The instruct truncation, and why `instruct_mode` defaults to `prefix`

Upstream's `frontend_instruct2` does two things: it puts
`instruct_text + "<|endofprompt|>"` in the prompt-text slot **and it deletes
`llm_prompt_speech_token`**, so the LM sees a prompt text with no prompt
speech beside it. vLLM-Omni does the first and not the second. Sending the
instruct *instead of* the transcript therefore hands the talker a prompt text
that does not describe the prompt speech tokens it is also given, and the
utterance ends early. Measured, same sentence, same server, `sdpa-request.txt`:

| `ref_text` | audio produced (3 runs) |
|---|---|
| `instruct + <\|endofprompt\|>` only (upstream's literal shape) | 1.52 s, 1.32 s, 1.68 s — **truncated** |
| no instruct at all (zero-shot, transcript) | 5.40 s, 5.60 s |
| `instruct + <\|endofprompt\|> + transcript` | 5.84 s, 6.88 s, 6.84 s |

The reference sentence is ~5.5 s of speech. So the adapter's default is
`instruct_mode="prefix"` — instruct **in front of** the transcript, keeping
the prompt text aligned with the prompt speech. `--adapter-opt
instruct_mode=replace` reproduces the truncating shape if anyone wants to hear
it. This is a bug-shaped interaction between vLLM-Omni's port and upstream's
recipe and it is worth reporting upstream; it is not a property of this box.

### Was the style applied, and were the tags spoken?

**No tag was spoken aloud.** `bench/05/intelligibility.py` over the six smoke
items (task 04's NeMo-Speech.cpp parakeet-tdt-0.6b-v3 q8_0):
`tags spoken aloud: 0 item(s)`. Neither `[laughter]`, `[sigh]` nor any
instruct text appears in a hypothesis.

Round-trip WER, per item:

| id | kind | ref words | WER | hypothesis |
|---|---|---:|---:|---|
| 01 | neutral | 6 | **0.000** | "got it im on my way" |
| 02 | neutral | 8 | **0.000** | "yes i can see the workbench from here" |
| 03 | neutral | 9 | **0.000** | "which of those two is the one you meant" |
| 28 | emotive | 12 | 0.250 | "the whole loop ran clean **[3 del]** happens on a friday" |
| 29 | emotive | 12 | 0.250 | "give me a second i think the answer is **[3 del]**" |
| 40 | emotive | 13 | 0.769 | "dont wake him oh **[9 del]**" |

Neutral is **perfect**. Every emotive error is a **deletion**, never a
substitution — the recogniser is dropping words, not hearing different ones.

The cause is visible in the levels and it is a finding, not an artefact:

| file | duration | RMS | peak | samples at full scale |
|---|---:|---:|---:|---:|
| 01/02/03 neutral | 2.9–3.2 s | −22.2 … −22.8 dBFS | 0.57–0.99 | 0.00 % |
| 28 emotive, run 1 / run 2 | 5.9 / 6.9 s | **−10.0 / −8.3 dBFS** | **1.000** | 0.10 / 0.17 % |
| 29 emotive, run 1 / run 2 | 6.4 / 9.4 s | **−12.4 / −9.8 dBFS** | **1.000** | 0.06 / 0.11 % |
| 40 emotive, run 1 / run 2 | 6.6 / 5.8 s | **−10.3** / −22.7 dBFS | **1.000** / 0.703 | 0.10 / 0.00 % |

> **RETRACTED 2026-09-05 by the Part C pass, and kept here as the record of
> what was seen.** The hot, clipping renders below were **not** the engine.
> They were an adapter bug: `resp.read1()` split a PCM16 sample across two
> socket reads and `tts_feed.py` dropped the trailing odd byte, desynchronising
> the rest of the utterance into full-scale noise. Emotive items are longer, so
> they had more reads and more chances of an odd one, which is why the effect
> appeared to track the instruct path. With the odd-byte carry in place
> CosyVoice 3 clips on **zero** of forty items and its neutral and emotive
> medians are 0.12 dB apart (`bench/05/listen/levels.tsv`,
> `bench/05/runs/TABLE.md`, `docs/results/05-tts-bakeoff.md` §C.0). The twelve
> probe WAVs in `engines/cosyvoice/out/`, which never went through the drop,
> do not clip either. **Nothing below is a fact about CosyVoice 3.**

**The instruct path renders about 12 dB hotter than the neutral path and
clips**, in 5 of the 6 emotive renders across two runs, while the neutral
items are consistently −22 dBFS and clean. Clipped speech is exactly what
produces deletion-only ASR errors. Note item 40 is the `whisper` instruct and
came back at −10.3 dBFS in one run and −22.7 dBFS in the other, so *whether
the style was applied at all cannot be settled from here* — that is Ryan's
listening call, and it is the reason the brief makes listening the primary
criterion.

Independently, the engine's output level is not normalised at all: the same
sentence, same instruct, three consecutive generations, came back at −22.2,
−37.7 and −20.2 dBFS. ~~**Anyone building the listening set from this engine
should level-normalise per item, or Ryan will be ranking gain, not voice.**~~
**Withdrawn with the retraction above**: over the full forty-item pass the
levels are flat (neutral median −22.23 dBFS, emotive −22.11) and nothing was
normalised.

## 8. The adapter

`bench/05/adapters/cosyvoice.py`, `--engine cosyvoice`. It resolves without an
alias (`tts_feed.py:419` falls back to the module name), so
`adapters/__init__.py` was left alone — that file belongs to whoever owns the
harness; the aliases `cosyvoice3` and `cosy` would be reasonable additions,
and `EXPECTED`'s `<candidate1>` placeholder is now `cosyvoice`.

| contract field | value |
|---|---|
| `name` | `cosyvoice` |
| `streaming` | `True` — real chunked audio out while the talker is still decoding |
| `native_rate` | `24000` (read from the engine's WAV header in `load()`) |
| `emotion_control` | **`style_prompt`** — instruct text in `ref_text`, not `tags` and not `parameter` |
| `version` | `vllm-omni 0.28.0 / FunAudioLLM/Fun-CosyVoice3-0.5B-2512 (SDPA diffusion attn)` |

- `load()` uploads the reference voice, reads the native rate off a
  non-streaming WAV, and warms **both** prompt shapes (zero-shot and
  instruct). All outside the measured window. Measured `load_s` 4.8–5.2 s warm,
  31 s on the first ever call (the speaker cache and the flow warm-up).
- `feed_text()` returns immediately; one worker thread per sentence.
  `send_late_s p50 0.000 max 0.000` in every run, so the harness was never late
  and the latencies are the engine's.
- `wall_s` is stamped in the receiving thread, so no chunk is marked
  `wall_stamped_by: harness`.
- The `[long pause]` tag becomes a real split: the sentence is cut at the
  marker, each half is its own streaming request, and 350 ms of digital
  silence is emitted between them as its own event, tagged
  `adapter_silence_ms` in the JSONL so it can be told apart from engine audio.
  `--adapter-opt pause_ms=0` drops the tag instead.
- Cloning reference: **`bench/05/ref/voice.wav`** + `bench/05/ref/voice.txt`
  (Ryan's own clip, 24 kHz mono, 9.68 s, arrived 2026-09-05 —
  `bench/05/ref/PROVENANCE.md`). Every number in §6 and §7 was measured with
  it. The LibriSpeech stand-in was **never** used for a measurement here; it
  is kept in `LIBRISPEECH_REF_WAV` / `LIBRISPEECH_REF_TEXT` and is one
  `--adapter-opt ref_wav=… --adapter-opt ref_text=…` away. The one place the
  stand-in still shows is the `consent` string stored with the uploaded voice,
  which still names LibriSpeech; harmless, and fixed on the next upload.
- No audio decoding happens in this process: the server resolves and resamples
  the reference itself, which is what makes this adapter safe on a box with no
  `ffmpeg` and no working `torchaudio` loader.

Smoke, as the brief asks:

```
$ /home/ryan/venvs/cosyvoice/bin/python bench/05/tts_feed.py --engine cosyvoice \
      --manifest bench/05/text/manifest.tsv --limit 3 \
      --out bench/05/runs/cosyvoice-smoke --listen-dir bench/05/runs/cosyvoice-smoke/listen
    1/3 01   sent 1  chunks 6  audio 3.20s  ttfa 0.738s  rtf 0.551  under 0/0.00s
    2/3 02   sent 1  chunks 6  audio 3.16s  ttfa 0.749s  rtf 0.562  under 0/0.00s
    3/3 03   sent 1  chunks 6  audio 2.88s  ttfa 0.738s  rtf 0.588  under 0/0.00s
items 3 (ok 3, error 0, no done 0, with audio 3, chunks 18)
```

The harness is stdlib-only, so it runs under the engine's own interpreter.

## 9. Box time, and what is left

Build box opened **17:50:36**, work finished **18:15**, **≈ 25 minutes of the
90-minute box**. Nothing was stopped by the cap. Nothing needed `sudo`.

Left running / left undone, for whoever takes the next step:

1. **The paced 40-item pass** was not run — the brief's Part B pass, the
   listening folder `bench/05/listen/cosyvoice/`, `fidelity.py` and the full
   `intelligibility.py` column are the pass agent's, and this build box only
   owed a 3-item smoke.
2. ~~**Level-normalise the listening set** (§7). Emotive renders clip; the same
   sentence varies 17 dB between generations.~~ **Withdrawn** — see the
   retraction at the head of §7's level table: the clipping was the adapter's
   odd-byte bug, the full pass clips on 0 of 40 items, and nothing in the
   listening set was normalised.
3. **Consider `--kv-cache-memory=1285655621`** (§6): 5.8 of the engine's 12 GiB
   is KV cache sized for 247× the concurrency this server will ever see. That
   would take CosyVoice 3 to roughly 7 GiB and is the cheapest memory this task
   has found. It is tuning, so it is not done here.
4. **`DIFFUSION_ATTENTION_BACKEND` does nothing on this pipeline** (§5), and
   the value the scoping note gives (`sdpa`) is not even the enum spelling —
   `DiffusionAttentionBackendEnum.TORCH_SDPA`, and vLLM-Omni's own error
   messages say `DIFFUSION_ATTENTION_BACKEND=TORCH_SDPA`. The variable is read
   only by `build_attention_config()` in `diffusion/data.py:1984`, which the
   *diffusion* pipeline config calls; the CosyVoice 3 TTS stage never
   constructs one, so the platform default wins either way. `serve.sh` now
   defaults to `TORCH_SDPA` with `DIFF_ATTN` to override and `FA3=1` to unset,
   and none of the three change the resolved backend for this engine. Qwen3-TTS
   (PICK B) should expect the same.
5. **The `instruct_mode=replace` truncation** (§7) is worth an upstream issue
   against vllm-omni: its CosyVoice 3 port keeps `llm_prompt_speech_token` on
   the instruct path where upstream deletes it.
6. **Nothing needed root**, and nothing in `deploy/` was touched.

### Reproducing it

```bash
# serve (port 8011)
DETACH=1 bash bench/05/engines/cosyvoice/serve.sh
# the deliberate no-override boot
DETACH=1 FA3=1 bash bench/05/engines/cosyvoice/serve.sh
# one request, through the real adapter
/home/ryan/venvs/cosyvoice/bin/python bench/05/engines/cosyvoice/probe.py \
    --text "[super happy] The whole loop ran clean, [laughing] which almost never happens." \
    --tags "super happy,laughing" --out /tmp/x.wav
# the harness
/home/ryan/venvs/cosyvoice/bin/python bench/05/tts_feed.py --engine cosyvoice \
    --manifest bench/05/text/manifest.tsv --limit 3 --out bench/05/runs/cosyvoice-smoke
```
