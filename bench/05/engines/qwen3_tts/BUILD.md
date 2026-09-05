# Qwen3-TTS on vLLM-Omni — build record (task 05 Part C, PICK B)

Box `gx10-1` (DGX Spark, GB10 **sm_121**, arm64, Ubuntu 24.04, kernel 6.17,
driver 580.173.02, CUDA 13.0.88). Build box opened **2026-09-05 17:49:49 UTC**.

Scope: `bench/05/scoping.md` §0, §4 (PICK B), §5.4, §2.4–2.5, §6.
Owned by this build: `bench/05/engines/qwen3_tts/` and
`bench/05/adapters/qwen3_tts.py`. Nothing else in the repo was modified.

**Headline: installed, downloaded, adapter written and exercised — but
`serve deferred`.** The box did not have the memory. Details in step 2.

| step | outcome | wall |
|---|---|---|
| 1. venv + vLLM-Omni install | **done** | 1.3 s (fully warm `uv` cache) |
| 1b. model + tokeniser download | **done**, 4.23 GiB + 651 MiB | 79 s |
| 2. `serve.sh` written | **done**, both switches dry-run verified | — |
| 2b. memory gate | **serve deferred** — CosyVoice (:8011) up, MemFree 22.8 GiB | — |
| 3. neutral + emotive measurement | **not done** — needs the server | — |
| 4. adapter `bench/05/adapters/qwen3_tts.py` | **done**, exercised against a test double | — |

Box time used to the end of this record: **~16 min of the 90-min box.** The box
did not stop on a build failure; it stopped on the memory gate, which is a
condition of the box and not of this engine.

---

## 0. Preconditions as found (record style: `bench/04/logs/preconditions.md`)

Read at 17:49:49–17:53, before anything was installed.

```
$ date -Is
2026-09-05T17:49:49+00:00
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        58Gi        42Gi       279Mi        21Gi        62Gi
Swap:           15Gi       6.4Gi       9.6Gi
$ nvidia-smi --query-gpu=memory.total,memory.used,memory.free --format=csv
memory.total [MiB], memory.used [MiB], memory.free [MiB]
[N/A], [N/A], [N/A]
```

`nvidia-smi` reports `[N/A]` for every memory field on GB10 — unified memory is
host memory and is not exposed through NVML here. **`free -h` / `/proc/meminfo`
`MemFree` is the only memory instrument on this box**, and it is what the gate
in step 2b uses. `torch.cuda.mem_get_info()` does work and agrees with it
(step 2a).

**Tier A and Tier B differ from the brief and were not touched.** The brief
named Tier A as PID 2167803 at `gmu 0.50`. What is actually running:

| tier | PID | port | `--gpu-memory-utilization` | note |
|---|---|---|---|---|
| A | **4086353** | 8000 | **0.45** | restarted ~97 s before this build began; `unsloth/Qwen3.8-27B-NVFP4` rev `57926ba…`, `--max-model-len 65536` |
| B | 1176880 | 8004 | 0.20 | as the brief says; `Qwen/Qwen3.5-4B` rev `851bf6e…` |

So Tier A was already on the brief's documented 0.45 fallback when this build
started — someone else had moved it. It was left exactly as found. Tier A +
Tier B therefore hold **0.65 of 121.63 GiB ≈ 79 GiB** before any TTS engine.

Other agents on the box, per the task framing, also untouched:

- **Fish s2-pro → :8010**, `/home/ryan/venvs/vllm-omni`
- **CosyVoice 3 → :8011**, `/home/ryan/venvs/cosyvoice`

---

## 1. Install

Own venv, `uv`, Python 3.12, never system Python, no sudo. **`vllm-omni` was
not installed into `/home/ryan/venvs/vllm-omni`** (the Fish agent's venv) nor
into `/home/ryan/venvs/vllm` (Tier A's — it requires `transformers<5.15` and
Tier A runs 5.16.1, so installing there would downgrade transformers under a
running Tier A: `scoping.md` §2.4).

```bash
uv venv --python 3.12 /home/ryan/venvs/qwen3-tts
uv pip install --python /home/ryan/venvs/qwen3-tts/bin/python \
    'vllm==0.28.0' 'vllm-omni==0.28.0'
```

Full transcript: `logs/install.log`.

```
### t0 2026-09-05T17:50:57+00:00
Resolved 239 packages in 1.05s
Installed 239 packages in 120ms
[exited with code 0]   2026-09-05T17:50:58+00:00
```

**1.3 s wall for 239 packages.** No compile step and no download: `uv`'s cache
was already fully warm from the pre-existing `/home/ryan/venvs/vllm-omni`, so
every wheel was hardlinked. `vllm_omni-0.28.0` is `py3-none-any` and the only
architecture-specific wheel in the set (`fa3-fwd`) has an aarch64 build. **No
`pynini`, no `fish-speech --no-deps` trap, no extras** — this really is the
cheapest engine in the task, as `scoping.md` §5.4 predicted.

Versions actually installed (`uv pip list`):

| package | version | | package | version |
|---|---|---|---|---|
| python | 3.12.14 (Clang 22.1.3) | | `torch` | **2.13.0+cu130** |
| `uv` | 0.12.9 aarch64 | | `torchaudio` | 2.11.0 |
| **`vllm`** | **0.28.0** | | `torchvision` | 0.28.0 |
| **`vllm-omni`** | **0.28.0** | | `torchcodec` | 0.16.0 |
| `transformers` | 5.14.1 | | `triton` | 3.7.1 |
| `numpy` | 2.3.5 | | `fa3-fwd` | 0.0.3 |
| `diffusers` | 0.40.0 | | `onnxruntime` | 1.29.0 |
| `accelerate` | 1.12.0 | | `soundfile` | 0.14.0 |
| `kernels` | 0.14.1 | | `x-transformers` | 2.28.4 |
| `cache-dit` | 1.5.0 | | `cosmos-guardrail` | 0.3.1 |

`cosmos-guardrail` is a required dependency and `scoping.md` §2.4 flags that it
may fetch weights on import. **Not yet observed** — it would only show on the
first server boot, which did not happen. Left as an open item.

### 1b. Download

```bash
/home/ryan/venvs/qwen3-tts/bin/hf download Qwen/Qwen3-TTS-12Hz-1.7B-Base \
    --revision fd4b254389122332181a7c3db7f27e918eec64e3
/home/ryan/venvs/qwen3-tts/bin/hf download Qwen/Qwen3-TTS-Tokenizer-12Hz \
    --revision 7dd38ad4e9bad454aae9cd937d0cd577604fe229
```

`logs/download.log`. **17:50:57 → 17:52:16, 79 s for both**, exit 0. Both
revision SHAs from `scoping.md` §5.4 resolved unchanged — neither had moved.
Neither repo is gated; the download was unauthenticated (`hf` warned about rate
limits, nothing else).

| repo | revision | on-disk | key file | sha256 |
|---|---|---|---|---|
| `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | `fd4b254389122332181a7c3db7f27e918eec64e3` | 4,544,229,700 B (4.23 GiB) | `model.safetensors` 3,857,413,744 B | `38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c` |
| `Qwen/Qwen3-TTS-Tokenizer-12Hz` | `7dd38ad4e9bad454aae9cd937d0cd577604fe229` | 682,300,739 B (651 MiB) | `model.safetensors` 682,293,092 B | `836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258` |

**Licence: `apache-2.0`**, declared in the model card front matter
(`license: apache-2.0`, nothing else — no `extra_gated_*`, no non-commercial
clause). That is the cleanest licence of any cloning engine in this bake-off
and, per `scoping.md` §7 risk 8, is the one that does not constrain what can
later go into `deploy/`.

**Model facts read out of the downloaded `config.json`** (not from any doc):

- `architectures: ["Qwen3TTSForConditionalGeneration"]`, `model_type: qwen3_tts`
- talker: 28 layers, hidden 2048, `num_code_groups: 16`, vocab 3072,
  `max_position_embeddings: 32768`
- code predictor: 5 layers, hidden 1024, vocab 2048, `max_position_embeddings: 65536`
  — which is why the shipped YAML needs `max_num_batched_tokens: 65536` on
  stage 1 *for correctness*, not for tuning
- `speaker_encoder_config.sample_rate: 24000`

### The codec is 12.5 Hz, so the first chunk is 80 ms, not 83 ms

`Qwen3-TTS-Tokenizer-12Hz/config.json` on disk:

```
{'model_type': 'qwen3_tts_tokenizer_12hz', 'encoder_valid_num_quantizers': 16,
 'input_sample_rate': 24000, 'output_sample_rate': 24000,
 'decode_upsample_rate': 1920, 'encode_downsample_rate': 1920, ...}
```

24000 / 1920 = **12.5 codec frames per second**, i.e. one frame is exactly
**1920 samples = 80.0 ms** at 24 kHz. `scoping.md` §5.4 estimated "≈ 83 ms" by
taking the repo name's "12Hz" literally. The corrected arithmetic for the
shipped `deploy/qwen3_tts.yaml`:

| setting | frames | audio |
|---|---|---|
| `initial_codec_chunk_frames: 1` (shipped) | 1 | **80 ms** |
| `codec_chunk_frames: 25` (shipped steady state) | 25 | **2.000 s** |
| `codec_chunk_ramp: [4, 4, 8, 16, 25]` (opt-in) | 4→25 | 320 ms → 2.000 s |
| `codec_chunk_min_frames: 2` (adaptive floor) | 2 | 160 ms |

**Native output rate is 24 000 Hz** (`output_sample_rate: 24000`, and
`configuration_qwen3_tts.py:59 sample_rate=24000`). The listening set therefore
needs no resampling, unlike Fish's 44.1 kHz.

---

## 2. `serve.sh`

`bench/05/engines/qwen3_tts/serve.sh`, port **8012**. Variables:
`PORT`, `GPU_MEM_UTIL`, `STAGE1_MEM`, `LOG`, `DETACH`, `DRY_RUN`, `ADAPTIVE`,
`FA3`, `MODEL`, `REVISION`, `READY_TIMEOUT`. `DETACH=1` waits on `/health` and
prints time-to-ready; `DRY_RUN=1` prints the resolved command, environment and
`MemFree`, and launches nothing.

Both switches were dry-run verified (nothing launched, no GPU touched):

```
$ DRY_RUN=1 ./serve.sh
# gmu        : stage0=0.10 stage1=0.10 (sum 0.2)
# adaptive   : 0   fa3(no-sdpa): 0
# env        : DIFFUSION_ATTENTION_BACKEND=sdpa VLLM_LOGGING_LEVEL=INFO
# cmd        : …/vllm serve Qwen/Qwen3-TTS-12Hz-1.7B-Base --revision fd4b2543… \
#              --omni --host 127.0.0.1 --port 8012 --trust-remote-code \
#              --stage-overrides {"0":{"gpu_memory_utilization":0.10},"1":{"gpu_memory_utilization":0.10}}
# MemFree    : 40343264 kB
```

```
$ DRY_RUN=1 ADAPTIVE=1 FA3=1 ./serve.sh
adaptive deploy config: …/logs/qwen3_tts-adaptive-20260905T175443.yaml
  (from /home/ryan/venvs/qwen3-tts/lib/python3.12/site-packages/vllm_omni/deploy/qwen3_tts.yaml)
# adaptive   : 1   fa3(no-sdpa): 1
# env        : VLLM_LOGGING_LEVEL=INFO          <- no sdpa override, as asked
# cmd        : … --deploy-config …/qwen3_tts-adaptive-20260905T175443.yaml …
$ diff <shipped> <generated>
39,40c39,40
< # codec_chunk_adaptive: true
< # codec_chunk_min_frames: 2
---
> codec_chunk_adaptive: true
> codec_chunk_min_frames: 2
```

`ADAPTIVE=1` copies the shipped YAML and uncomments exactly those two keys,
then serves with `--deploy-config` (`entrypoints/cli/serve.py:273`). It
**fails loudly** if it does not find exactly two keys to uncomment, so a wheel
upgrade that renames them cannot silently produce a run measured under the
default config and labelled adaptive.

One bug was found and fixed while testing this: the first version read the
shipped YAML's path with `python -c "import vllm_omni; …"`, and importing
`vllm_omni` prints three `INFO … patch.py …` lines on **stdout**, which landed
inside the captured path (`OSError: [Errno 36] File name too long: 'INFO 09-05
17:53:56 [patch.py:252] NVFP4 W4A4 weight_scale NaN-clamp: installed.\n…'`).
It now uses `importlib.util.find_spec`, which does not execute the package.

### The two documented knobs, and why the default is the default

`DIFFUSION_ATTENTION_BACKEND=sdpa` is set **by default**; `FA3=1` removes it.
`ADAPTIVE` is **off** by default: `initial_codec_chunk_frames: 1` is the shipped
value and is the thing worth measuring (`scoping.md` §5.4, "Do not enable the
chunk ramp on the first pass"). The YAML's own comment records the trap — when
a ramp is enabled it *"overrides `initial_codec_chunk_frames` (including the
per-request API field)"* — so under `ADAPTIVE=1` the harness's per-request
`initial_codec_chunk_frames` option is silently inert. `serve.sh` and the
adapter docstring both say so, and the two must be reported as separate rows.

### 2a. CUDA context, created first (task 04's finding)

Task 04 requires the context be created before weights load, and any
`cudaSetDevice` failure recorded verbatim with `free -h`. Done at 17:53:59,
`logs/cuda-context.log`:

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        93Gi        26Gi       567Mi       3.6Gi        28Gi
MemFree:        27770348 kB
MemAvailable:   29395292 kB
CUDA context OK in 0.27s
device: NVIDIA GB10 (12, 1)
torch: 2.13.0+cu130 cuda: 13.0
mem_get_info: free=25.78 GiB total=121.63 GiB
```

**No `cudaSetDevice` failure. Nothing to record verbatim — the third CUDA
context on this box was created without error at MemFree 27.8 GiB.** Compute
capability reads as `(12, 1)` = **sm_121**, and `torch.cuda.mem_get_info()`
returns a working total of **121.63 GiB**, so the `[N/A]` from `nvidia-smi` is
an NVML gap and not a driver one.

### 2b. MEMORY GATE — **serve deferred**

`GPU_MEM_UTIL=0.10` on both stages requests `2 × 0.10 × 121.63 GiB =
24.3 GiB`. vLLM-Omni checks `total × gpu_memory_utilization` per stage against
**free** memory and requires the stages' sum to stay under 1.0.

What memory did while this build was in progress (`logs/memwatch.log`, 15 s
samples; `8010` = Fish, `8011` = CosyVoice, 1 = listening):

```
2026-09-05T17:57:32  MemFree=36116132 kB  MemAvailable=39344256 kB  8010=0 8011=0
2026-09-05T17:58:32  MemFree=24515240 kB  MemAvailable=27978796 kB  8010=0 8011=0
2026-09-05T17:59:02  MemFree=24775084 kB  MemAvailable=28275760 kB  8010=0 8011=0
2026-09-05T18:02:03  MemFree= 5762256 kB  MemAvailable= 9604956 kB  8010=0 8011=1
2026-09-05T18:02:18  MemFree= 3756860 kB  MemAvailable= 7026332 kB  8010=0 8011=1
2026-09-05T18:02:33  MemFree=22739808 kB  MemAvailable=27100936 kB  8010=0 8011=1
2026-09-05T18:03:03  MemFree=22808232 kB  MemAvailable=27172744 kB  8010=0 8011=1
```

At the decision point, 18:03:16:

```
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        95Gi        21Gi       535Mi       5.6Gi        25Gi
MemFree:        22834148 kB      (21.8 GiB)
MemAvailable:   27199364 kB      (25.9 GiB)
$ ss -ltn | grep -E ':80(00|04|10|11|12)'
127.0.0.1:8004   (Tier B)
127.0.0.1:8000   (Tier A)
127.0.0.1:8011   (CosyVoice 3)      <- up
```

> **serve deferred: CosyVoice 3 (:8011) holds memory, MemFree 22 834 148 kB
> (21.8 GiB) against the 24.3 GiB that `GPU_MEM_UTIL=0.10` on two stages asks
> for. Fish s2-pro (:8010), the task's baseline, had also just failed to boot
> into the same pool and still has to retry. Nothing was killed.**

Supporting detail, because it is the more useful finding:

- Fish s2-pro was launched twice by its agent (PID 4103323 at ~17:56, then PID
  4119030 at ~17:58). **Neither ever reached `LISTEN` on :8010, and both
  processes are gone.** The `MemFree` trough of **3.76 GiB at 18:02:18** —
  while CosyVoice was completing its own load — is when it went.
- So on 2026-09-05 this box could not hold **two** of the three vLLM-Omni TTS
  engines at once beside Tier A (0.45) and Tier B (0.20), let alone three.
  Tier A + Tier B alone are ~79 GiB of 121.63 GiB, leaving ~42 GiB for all TTS
  work, and the shipped deploy YAMLs ask for 0.70 (Fish), 0.60 (CosyVoice) and
  0.60 (Qwen3-TTS) **each**.
- Starting a third engine at that moment would have taken ~24 GiB of the 21.8
  GiB that was free: it would have failed, and it would very likely have taken
  CosyVoice's freshly-loaded stages with it. The brief's instruction is
  explicit — do not kill anything, record, write the adapter blind, stop.

**Re-checked at 18:06:46, and the gate had got worse, not better** — so the
deferral was not a momentary dip:

```
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi       112Gi       4.9Gi       597Mi       6.1Gi       9.5Gi
MemFree:         5160900 kB      (4.9 GiB)
$ ss -ltn | grep -E ':80(00|04|10|11|12)'
127.0.0.1:8004  (Tier B)   127.0.0.1:8000  (Tier A)   127.0.0.1:8010  (Fish s2-pro)   <- up
```

Fish s2-pro had by then succeeded on its third attempt and was listening on
:8010, and CosyVoice had restarted (PID 4146390) and was loading again. With
Tier A, Tier B and Fish resident and CosyVoice mid-boot, **MemFree was 4.9 GiB
against the 24.3 GiB this engine asks for at `GPU_MEM_UTIL=0.10`** — and even
the reduced `0.06 + 0.05` ≈ 13.4 GiB would not have fitted. Had this build
grabbed memory at 18:03 instead of deferring, Fish — the task's baseline —
would in all likelihood still not have booted.

**No server was started by this build, so there is none to stop.** The brief's
end-of-task instruction ("stop your server at the end unless no other TTS
server is up") does not apply; no process on this box belongs to this build,
and nothing was killed at any point.

**What the pass agent should do.** `serve.sh` is ready and dry-run verified.
When Fish and CosyVoice are not both resident:

```bash
cd bench/05/engines/qwen3_tts
DETACH=1 ./serve.sh                      # sdpa default, shipped 80 ms first chunk
DETACH=1 FA3=1 ./serve.sh                # the fa3-fwd data point, boot once
DETACH=1 ADAPTIVE=1 ./serve.sh           # the codec_chunk_adaptive row
```

Weights are only 4.23 GiB + 651 MiB, so `GPU_MEM_UTIL` has a lot of room below
0.10 if memory is still tight — try `GPU_MEM_UTIL=0.06 STAGE1_MEM=0.05`
(≈13.4 GiB) before giving up, and record what it asked for against `MemFree`
either way. This engine is the smallest in the bake-off and is the one most
likely to fit.

---

## 3. Measurements — **not taken**

Time to first audio, RTF, chunk timing, native rate as served, default vs
`codec_chunk_adaptive`, style honoured vs tag spoken aloud, the neutral clone
item and the emotive item: **all require the server and none were taken.** No
number in this file is a measurement of Qwen3-TTS on this box. `native_rate =
24000` is read from the shipped config and the tokeniser config, not measured;
the adapter re-reads it from the engine's own WAV header in `load()` and will
correct itself if it is wrong.

`bench/05/intelligibility.py` is present and unused for the same reason.

### 3a. The fa3-fwd question, answered statically (not by a boot)

The brief asks for the fa3-fwd outcome verbatim from a boot without the sdpa
override. **That boot did not happen** (step 2b). What *can* be recorded is
static evidence from this venv, which sharpens `scoping.md` §2.5 and §5.4 —
`logs/fa3-static.log`:

```
$ cuobjdump --list-elf /home/ryan/venvs/qwen3-tts/lib/python3.12/site-packages/fa3_fwd/_C.abi3.so \
  | grep -oE "sm_[0-9]+[a-z]*" | sort | uniq -c
     12 sm_80
     86 sm_90a
$ cuobjdump --list-ptx  … | grep -oE "sm_[0-9]+[a-z]*" | sort | uniq -c
(empty)
```

The hazard is confirmed present in this venv exactly as scoped: **sm_80 and
sm_90a SASS, no PTX, no JIT fallback, on a sm_121 GPU.**

**But it very probably does not reach the 12 Hz Qwen3-TTS path.** `scoping.md`
§0 and §5.4 carry the caveat as "same FA3 caveat for its code2wav stage". The
wheel on disk says otherwise:

```
$ grep -rn "fa3_fwd" …/vllm_omni/model_executor/models/qwen3_tts/
(no hits)
$ grep -rn "diffusion" …/vllm_omni/model_executor/models/qwen3_tts/
…/qwen3_tts/tokenizer_25hz/vq/whisper_encoder.py:25:
    from vllm_omni.diffusion.attention.backends.utils.fa import HAS_FLASH_ATTN, flash_attn_varlen_func
```

The **only** import of the diffusion attention path anywhere under `qwen3_tts/`
is in **`tokenizer_25hz`** — the 25 Hz tokeniser, which this model does not
use. The talker and the code2wav stage both import `tokenizer_12hz`:

```
qwen3_tts_talker.py:36-37    from .tokenizer_12hz.… import Qwen3TTSTokenizerV2Config, …Encoder
qwen3_tts_code2wav.py:19-22  from .tokenizer_12hz.… import …
$ grep -rn "diffusion|HAS_FLASH_ATTN" …/qwen3_tts/tokenizer_12hz/
(no hits — only `_supports_flash_attn = True`, a transformers attribute)
```

This is consistent with the model card, which describes a *"lightweight
non-DiT architecture"* that *"completely bypasses the information bottlenecks
and cascading errors inherent in traditional LM+DiT schemes"*. Qwen3-TTS is
LM + codec, not LM + diffusion — which is precisely why CosyVoice 3 and
IndexTTS 2 sit on the hazard and this one may not.

Note also that `fa.py:60-90` catches `ImportError` around every candidate and
leaves `flash_attn_func = None`; **importing** `fa3_fwd_interface` succeeds
(the aarch64 wheel installs fine), so the failure mode is a kernel *launch*,
not an import. `tokenizer_25hz` being imported at module scope by
`qwen3_tts_tokenizer.py:34` is therefore harmless on its own.

**Prediction, to be confirmed or refuted by one boot:** `FA3=1 ./serve.sh`
boots and serves audio, because no fa3_fwd kernel is ever launched on the 12 Hz
path. If that holds, Qwen3-TTS is the one engine of the three that does not
need the sdpa escape hatch, and `scoping.md` §9 open question 1 gets a
qualified answer. **This is a prediction from reading the wheel, not a result.
Do not report it as one.** Boot it with `FA3=1` first, record the outcome
verbatim, then use the default.

---

## 4. The adapter — `bench/05/adapters/qwen3_tts.py`

Written against `adapters/base.py`, `adapters/README-adapters.md` and the
request format read out of the installed wheel. **`--engine qwen3_tts` works
with no change to `adapters/__init__.py`**, because `load_adapter` does
`ALIASES.get(name, name)` (`tts_feed.py:419`) and falls through to the module
name. The alias entries (`qwen3`, `qwen3-tts`) and the `<candidate2>`
placeholder in `EXPECTED` belong to whoever owns `__init__.py`; this build did
not touch it.

| property | value |
|---|---|
| `name` | `qwen3_tts` |
| `streaming` | `True` — one streaming POST per sentence |
| `native_rate` | `24000` (re-read from the engine's WAV header in `load()`) |
| `emotion_control` | **`style_prompt`** |
| `version` | `vllm-omni 0.28.0 / <model id> @ fd4b25438912` |

Request shape, all of it verified against the installed source, not guessed:

```json
{ "model": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
  "input": "<sentence, tags stripped>",
  "task_type": "Base",
  "ref_audio": "file:///…/bench/05/ref/voice.wav",
  "ref_text": "<bench/05/ref/voice.txt>",
  "language": "English",
  "instructions": "<style string, <=500 chars, omitted when neutral>",
  "stream": true, "stream_format": "audio", "response_format": "pcm" }
```

- `task_type` is **always explicit**. `Qwen3TTSAdapter.validate` infers it and
  `_build_tts_params` defaults to `"CustomVoice"` (`serving_speech.py:2484`),
  the built-in-speaker mode — which would silently stop cloning and invalidate
  the fidelity column without ever erroring (`scoping.md` §5.4).
- `ref_audio` takes `http/https/data/file` (`serving_speech.py:1332-1339`).
  `file://` keeps a ~465 KB base64 blob off every request; the server resolves
  and content-caches it (`_resolve_ref_audio`, `ref_audio_cache_key`), so only
  the first request pays, and `load()` spends that first request outside the
  measured window.
- `stream: true` **alone is not the raw-PCM path** — in 0.28.0 a bare `stream`
  selects SSE `speech.audio.*` events (`protocol/audio.py:88-100`).
  `stream_format` must be explicit. Same trap the Fish adapter documents.
- `language` is probed once in `load()`; if the server rejects `"English"` the
  adapter records the rejection and falls back to the server default `"Auto"`.

### The reference voice

**Ryan's clip, which arrived mid-build.** `bench/05/ref/voice.wav` +
`bench/05/ref/voice.txt` (`bench/05/ref/PROVENANCE.md`) are now the adapter's
default, replacing the LibriSpeech stand-in. Verified on disk:

```
sha256 3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab  voice.wav
voice.wav  ch=1 width=2 rate=24000 frames=232320 secs=9.680
```

sha256 matches `PROVENANCE.md`. `ref_text` is **read from `voice.txt` at build
time**, not pasted, so the transcript cannot drift from the file. The
LibriSpeech stand-in stays reachable for a repeat run:

```bash
--adapter-opt ref_wav=bench/05/ref/ref-librispeech-5105.wav \
--adapter-opt ref_text_file=…            # or LIBRISPEECH_REF_TEXT in the module
```

**Nothing was measured with the stand-in**, so there is no second column to
keep — the deferral in step 2b happened before any synthesis. The option names
(`ref_wav`, `ref_text`, `ref_text_file`) match `adapters/fish_omni.py`.

**No adapter-side resampling, deliberately.** `README-adapters.md` warns that
`torchaudio.load` / `librosa.load` cannot decode on this box and there is no
`ffmpeg` — but that warning is about a client that opens the clip itself. Here
the server does: `_resolve_ref_audio` returns `(waveform, sample_rate)`
(`serving_speech.py:1875`) and the Qwen3-TTS tokeniser resamples to the model's
own feature-extractor rate — *"List of float32 waveforms resampled to model
input SR"* (`qwen3_tts_tokenizer.py:170-200`). Ryan's clip is 24 kHz and the
model's `speaker_encoder_config.sample_rate` is 24000, so in practice **no
resample happens at all**. Pre-resampling in the adapter would add a conversion
the engine never asked for.

9.68 s is under the 10–30 s that Fish's card recommends; Qwen3-TTS documents no
minimum. The clip is the one Ryan chose, so it goes in unchanged and the length
is recorded here.

### Ordering, and the pause silence

One worker thread and one queue, strictly in order: `feed_text()` enqueues and
returns immediately (measured `send_late_s` max **0.000 s**), and sentence *k+1*
is not sent until sentence *k* has finished streaming. Audio cannot be played
out of order, so this is what a gateway must do and it keeps the assembled
listening WAV in the manifest's word order. (`fish_omni.py` starts one thread
per sentence instead; with the harness's ~seconds-apart pacing the difference
rarely shows, but this one cannot interleave by construction.)

Pause tags are **adapter-side silence**, per `scoping.md` §6, which makes them
free on every engine and says they must not count for or against any of them.
A sentence carrying `[long pause]` is split at the tag into two requests with
PCM16 silence emitted between them, as a normal audio chunk — so it feeds the
playback buffer and is *not* scored as an underrun, which is correct: a
deliberate pause is not a dropout. Defaults `pause_ms=400`,
`short_pause_ms=250`, `long_pause_ms=700`, all overridable.

### The tag map: Fish `[tag]` → Qwen3-TTS `instructions`

Qwen3-TTS has **no inline tag vocabulary**. An inline `[super happy]` left in
`input` would be read out loud. So `map_text()` strips every tag and the tag
becomes a natural-language style string on the same request's `instructions`
field, which vLLM-Omni maps to the model's `instruct`
(`serving_speech.py:2547-2550`), tokenises as
`<|im_start|>user\n{instruct}<|im_end|>\n` and concatenates in front of the
talker prompt (`prompt_embeds_builder.py:77-78, 972-979, 1435-1436`). Cap is
**500 characters** (`qwen3_tts/pipeline.py:54`).

One fixed string per (tag, register) pair, chosen once — per-item hand tuning
would give a nicer listening set and a worthless comparison (`scoping.md` §6
rule 5). The table is `TAG_INSTRUCTIONS` in the adapter and is reproduced here
in full. The eight rows `scoping.md` §6 specifies for this engine are marked ✓;
the rest are the same-voice extensions the manifest's actual vocabulary needs.

| Fish tag (manifest) | Qwen3-TTS `instructions` | source |
|---|---|---|
| `happy` | `speak happily, warm and bright` | §6 ✓ |
| `super happy` | `speak with bright, delighted happiness, energetic and warm` | register of §6 joy |
| `sad` | `speak sadly, subdued` | §6 ✓ |
| `very sad` | `speak with deep sadness, heavy and quiet` | register of §6 sadness |
| `surprised` | `sound surprised` | §6 ✓ |
| `shocked` | `sound shocked and startled, urgent` | register of §6 surprise |
| `whisper` / `whispers` | `whisper softly` | §6 ✓ |
| `laughing` | `laughing` | §6 ✓ |
| `chuckle` | `laughing lightly` | register |
| `sighs` / `sigh` / `exhale` | `sighing, weary` | §6 ✓ |
| `excited` / `excited tone` | `excited, energetic` | §6 ✓ |
| `angry` | `speak angrily, firm and clipped` | §6 ✓ (anger row) |
| `very angry` | `speak with sharp anger, hard and clipped` | register |
| `thoughtful` | `speak thoughtfully, considered and unhurried` | extension |
| `very affectionate` | `speak warmly and affectionately, gentle and close` | extension |
| `very curious` / `curious` | `sound curious and inquisitive` | extension |
| `pause` | 400 ms silence | adapter-side, §6 |
| `short pause` | 250 ms silence | adapter-side, §6 |
| `long pause` | **700 ms silence** | adapter-side, §6 |

Multiple tags on one sentence join with `; ` in manifest order — e.g. item 28
`[super happy] … [laughing]` becomes
`speak with bright, delighted happiness, energetic and warm; laughing`.
A tag **not** in the table is *derived*, not dropped: it goes in verbatim as
`sound <tag>` (Qwen3-TTS takes free-form natural language) and `tag_map()`
marks it `"source": "derived"` so the results table can tell the two apart.
**Across the manifest's 15 emotive items there are no derived tags — the table
covers the vocabulary completely.**

### 4a. Adapter exercised — against a test double, not the engine

The adapter could not be smoke-tested with `tts_feed.py --engine qwen3_tts
--limit 3` against a real server (step 2b). Rather than ship an adapter that
had never been run, `stub_server.py` (beside this file) implements the parts of
`/v1/audio/speech` the adapter uses, **validates every request field against
what vllm-omni 0.28.0 requires**, and returns silence-shaped PCM on the shipped
chunk schedule.

**Its timings are properties of the stub. They are not measurements of
Qwen3-TTS and must never be reported as one.** What it does establish is that
the adapter's HTTP shape is accepted, its streaming read loop, ordering, pause
silence, `wall_s` stamping and `done` emission all work, and the harness
records what Part C needs.

```bash
/home/ryan/venvs/qwen3-tts/bin/python bench/05/engines/qwen3_tts/stub_server.py --port 8112 &
/home/ryan/venvs/qwen3-tts/bin/python bench/05/tts_feed.py --engine qwen3_tts \
    --manifest bench/05/text/manifest.tsv --limit 3 \
    --out <dir> --listen-dir <dir>/listen --adapter-opt url=http://127.0.0.1:8112
```

```
capability   streaming=True  native_rate=24000 Hz  emotion_control=style_prompt
             version=vllm-omni 0.28.0 / Qwen/Qwen3-TTS-12Hz-1.7B-Base @ fd4b25438912
items        3 (ok 3, error 0, no done 0, with audio 3, chunks 15)
pacing       sentence send late p50 0.000s max 0.000s
```

The stub rejects, with the server's own 400 shape, any request that omits
`task_type: "Base"`, sends a non-URI `ref_audio`, omits `ref_text`, exceeds the
500-char `instructions` cap, or streams without
`stream_format="audio"` + `response_format="pcm"`. The adapter passes all of
them.

Second run over the emotive and pause items (28, 29, 38, 40), reading the
resulting `items.jsonl`:

```
item 28 tags='super happy,laughing'
   instructions : 'speak with bright, delighted happiness, energetic and warm; laughing'
   sent text    : ['The whole loop ran clean, which almost never happens on a Friday.']
item 29 tags='thoughtful,long pause'
   instructions : 'speak thoughtfully, considered and unhurried'
   pauses       : [{'tag': 'long pause', 'silence_ms': 700}]
   silence chunk: [{'adapter_silence_ms': 700, 'bytes': 33600, …}]
   sent text    : ['Give me a second, I think the answer is behind the door.']
item 38 tags='long pause'          instructions: None   silence: 33600 B
item 40 tags='whisper'             instructions: 'whisper softly'
   sent text    : ["Don't wake him.", "I'll fold the legs down and stay where I am."]
all items: stamped_by = ['adapter']
```

Checks that passed:

- every tag is **stripped** from `sent_text`, and the stripped form is
  byte-identical to the manifest's `text_plain` for **all 15** emotive items
  (checked separately, 0 mismatches)
- 700 ms of silence is **33 600 bytes** = 24000 × 0.7 × 2 ✓
- `wall_stamped_by` is `adapter` on every chunk — no chunk is carrying the
  harness's 5 ms poll
- `send_late_s` max **0.000 s** — `feed_text()` never blocks
- item 40 split into two sentences, both fed and rendered in order
- `tag_mapping` lands in the JSONL with the instruction string, the mapped
  tags, the derived list and the pause lengths, which is what Part C's
  emotion-control column is built from

---

## 5. Open items and anything needing sudo

- **Nothing in this build needed `sudo`, `apt`, or any system change.** No
  system package was missing: no `pynini`, no `espeak`, no PortAudio, no
  `ffmpeg` on the path for this engine. The install was one `uv pip install`
  with no compile step.
- **The serve, and therefore every measurement, is outstanding** — step 2b.
  It is a memory condition of the shared box, not a property of this engine.
- **The `FA3=1` boot** is outstanding and is the single most valuable thing to
  run next (§3a): it answers `scoping.md` §9 open question 1 for this engine,
  and the wheel says the answer may be "it boots fine", which would be a
  genuinely useful correction to the scoping.
- **`cosmos-guardrail` fetching weights on import** (`scoping.md` §9 q6) is
  still unobserved — it can only show on a first boot.
- **`codec_chunk_adaptive`** has never been run; `ADAPTIVE=1` is wired and
  dry-run verified but unmeasured.
- **The codec is 12.5 Hz, not 12 Hz** — first chunk 80 ms, steady 2.000 s.
  Worth correcting in the results table wherever "≈83 ms" appears.
- **The box could not hold two vLLM-Omni TTS engines at once today** beside
  Tier A at 0.45 and Tier B at 0.20. If all three candidates must be measured,
  they have to be serialised, or Tier A has to come down further — and the
  latter is outside this task's scope and the brief forbids it.

## Files this build owns

```
bench/05/engines/qwen3_tts/BUILD.md          this record
bench/05/engines/qwen3_tts/serve.sh          the server, port 8012
bench/05/engines/qwen3_tts/stub_server.py    test double (NOT the engine)
bench/05/engines/qwen3_tts/logs/install.log      uv transcript
bench/05/engines/qwen3_tts/logs/download.log     hf download transcript
bench/05/engines/qwen3_tts/logs/cuda-context.log CUDA context probe
bench/05/engines/qwen3_tts/logs/fa3-static.log   cuobjdump + import evidence
bench/05/engines/qwen3_tts/logs/memwatch.log     the memory gate's evidence
bench/05/adapters/qwen3_tts.py               the adapter
```

Nothing was committed. Nothing outside these paths was modified.
