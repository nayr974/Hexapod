# Task 05 Part C: scoping note for the TTS bake-off

Written on `gx10-1` (DGX Spark, GB10 **sm_121**, arm64, Ubuntu 24.04, kernel
6.17, driver 580.173.02, CUDA 13.0.88 at `/usr/local/cuda`) on 2026-09-05,
before any TTS engine was served. Everything here is one of three things and
each claim says which:

- **NET** — HF API, PyPI JSON, GitHub API or a docs page read over the network.
- **LOCAL** — read off this box's filesystem (installed wheels, package source,
  shipped deploy YAML, `cuobjdump` on a shipped `.so`). Not a run, not a
  measurement; nothing was served and no GPU work was done.
- **RRROBOT** — read out of `/home/ryan/Repos/RRRobot` at `file:line`. That is
  what the *workstation* does today (RTX PRO 6000, sm_120, WSL2). Per
  `CLAUDE.md`, nothing from it is inherited here without a re-test.

It is not a measurement of any engine on this box; those go to
`docs/results/05-tts-bakeoff.md`.

Ownership: this file scopes Part C only. It does not touch `bench/05/adapters/`,
`bench/05/engines/`, `bench/05/text/` or any other bench/05 file.

---

## 0. Summary and the two picks

| # | Engine | Role | Runtime | Streams chunks while generating? | Clones from ≤30 s ref? | Emotion control | arm64 + sm_121 risk |
|---|---|---|---|---|---|---|---|
| 1 | **Kokoro-82M** | floor | `kokoro-onnx` + ONNX Runtime GPU CUDA EP | yes, `create_stream` | **no** | none (voice choice only) | **low** — ORT 1.29.0 CUDA EP already proven on this box (task 04) |
| 2 | **Fish Speech S2 Pro** (`fishaudio/s2-pro`) | baseline | vLLM-Omni 0.28.0, `/v1/audio/speech` | **yes** — `async_chunk: true`, `codec_streaming: true`, `initial_codec_chunk_frames: 4` | yes, `POST /v1/audio/voices` or `ref_audio`+`ref_text` | **inline `[tags]`** in `input` | **medium** — AR + DAC path avoids the FA3 hazard in §2.5, but the shipped deploy YAML asks for 0.70 of the box |
| 3 | **CosyVoice 3** (`FunAudioLLM/Fun-CosyVoice3-0.5B-2512`) | **PICK A** | same vLLM-Omni server, same endpoint | **yes** — `async_chunk: true`, `codec_streaming: true`, `codec_chunk_frames: 15` | yes, zero-shot prompt audio + prompt text | natural-language instruct text + inline `[breath]`/`[laughter]` | **medium** — stage 1 is a flow-matching **DiT**, which enters the diffusion attention backend (§2.5 FA3 hazard) |
| 4 | **Qwen3-TTS** (`Qwen/Qwen3-TTS-12Hz-1.7B-Base`) | **PICK B** | same vLLM-Omni server, same endpoint | **yes, and the finest in the tree** — `async_chunk: true`, `codec_streaming: true`, **`initial_codec_chunk_frames: 1`** on a 12 Hz codec ≈ **83 ms** first chunk, plus an opt-in adaptive chunk ramp | yes, `task_type: "Base"` + `ref_audio` + `ref_text` | `instructions` → the model's `instruct` field | **low-medium** — same FA3 caveat for its code2wav stage, but **apache-2.0, 4.23 GiB, no pynini, no extra install** |

**The two picks: CosyVoice 3 and Qwen3-TTS, both on the vLLM-Omni server that is
already installed on this box.** One-line reasons:

- **CosyVoice 3** — the streaming pedigree of the field (upstream claims 150 ms,
  bidirectional text-in/audio-out) with a shipped, *already tuned* async-chunk
  vLLM-Omni config, apache-2.0 weights, and instruct-text emotion.
- **Qwen3-TTS** — the **finest streaming granularity of any model in the tree**
  (first chunk of 1 codec frame ≈ 83 ms, against Fish's 4 ≈ 190 ms) plus an
  adaptive chunk ramp explicitly written to self-tune on slower hardware, which
  is what GB10 is; apache-2.0, 4.23 GiB, and it needs no extra install.

Both satisfy all three of the brief's requirements — chunked audio out while
generating, cloning from a short reference, and an emotion/style control — and
both reuse the Fish request shape, so `bench/05/tts_feed.py` needs one adapter
family, not three. Both fit the 90-minute box because the runtime is already on
disk (§2.2) and neither pulls `pynini`.

**IndexTTS 2.5 was the obvious pick on emotion and lost on streaming** — see
§3.3. It is the emotion leader in open TTS by a distance, but it does not stream
on this runtime, which is the brief's primary requirement. Because it is the
same server and the same endpoint, §5.5 proposes rendering it as a **bonus
listening folder** rather than spending a candidate slot on it: Ryan gets the
emotive-range comparison he asked for, at near-zero build cost, without a
non-streaming engine occupying one of the two measured candidate rows.

**The single most load-bearing finding for the whole task is §2.5**: vLLM-Omni
0.28.0 hard-depends on `fa3-fwd==0.0.3`, whose shipped aarch64 `.so` contains
**only sm_80 and sm_90a SASS and no PTX**. That is the same class of failure
that stopped SGLang-Omni on the workstation (RRRobot
`cortex/engines/BUILD-tts.md:18`). It is confined to the *diffusion* attention
path, which is exactly where CosyVoice 3's and IndexTTS 2's second stages live.
`DIFFUSION_ATTENTION_BACKEND=sdpa` is the documented escape hatch and should be
set on the first boot of both picks, not discovered after a crash.

---

## 1. Kokoro — the floor

### 1.1 What is already on the box (LOCAL)

`/home/ryan/venvs/kokoro/lib/python3.12/site-packages/` contains:

```
kokoro_onnx-0.6.1.dist-info
onnxruntime_gpu-1.29.0.dist-info
numpy-2.5.2.dist-info
soundfile-0.14.0.dist-info
```

So the ONNX path — the one the brief prefers, and the one task 04 proved works
on sm_121 — is already installed in its own venv. **Note this venv was created
by another session; this note did not create it and did not run it.**

### 1.2 Why the ONNX path and not the PyTorch `kokoro` package

**Not** because of `espeak-ng` — I expected that to be the argument and it is
not. **NET:** `kokoro-onnx` 0.6.1 depends on `espeakng-loader>=0.2.4`, which
publishes `espeakng_loader-0.2.4-py3-none-manylinux_2_28_aarch64.whl`
(https://pypi.org/pypi/espeakng-loader/json) — **espeak-ng is bundled inside the
wheel, so no `apt` step is needed on either path.** The PyTorch package's
`misaki[en]` pulls the same loader. The LOCAL fact that this box has no
`espeak-ng` (`which espeak-ng espeak ffmpeg sox` → empty) therefore does not
decide it.

The real arguments for ONNX, in order:

1. **The PyTorch `kokoro` package is stale.** NET: latest is **0.9.4, uploaded
   2025-04-05** (https://pypi.org/pypi/kokoro/json) — ~17 months old. `kokoro-onnx`
   is **0.6.1, uploaded 2026-08-19** (https://pypi.org/pypi/kokoro-onnx/json).
2. **`kokoro` 0.9.4 declares `requires_python >=3.10,<3.13`** and drags in
   `spacy` + `spacy-curated-transformers` via `misaki[en]`. `kokoro-onnx` is
   `>=3.10,<3.14`, a 26 KB pure-Python wheel, and its whole dependency set is
   `espeakng-loader`, `numpy`, `onnxruntime`, `phonemizer`.
3. **ORT 1.29.0 CUDA EP is already proven on this box** (task 04) and the
   `kokoro` venv already has it (LOCAL §1.1). The PyTorch path would want a
   torch that does not exist in that venv.

### 1.3 Model, revision, voices (NET)

- **PyTorch weights:** `hexgrad/Kokoro-82M`, revision
  **`f3ff3571791e39611d31c381e3a41a3af07b4987`**, `apache-2.0`, 54 voice `.pt`
  files (https://huggingface.co/api/models/hexgrad/Kokoro-82M).
- **ONNX weights — get the repo id right.** The current one is
  **`onnx-community/Kokoro-82M-v1.0-ONNX`**, revision
  **`1939ad2a8e416c0acfeecc08a694d14ef25f2231`**, `apache-2.0`, **55 voices**.
  Two traps: `onnx-community/Kokoro-82M-ONNX` (no `-v1.0-`) is the older v0.19
  export with **only 11 voices** — do not use it; and **`hexgrad/Kokoro-82M-ONNX`
  does not exist** (HF API returns invalid).
- **Voice pack:** `kokoro-onnx` 0.6.1 wants `voices-v1.0.bin` (28.2 MB) from the
  `kokoro-onnx` GitHub release **`model-files-v1.1`** (2025-03-01), alongside
  `kokoro-v1.0.onnx` (325.5 MB)
  (https://api.github.com/repos/thewh1teagle/kokoro-onnx/releases). The older
  `model-files` release ships the superseded `voices.json`.
- **Take fp32** (`model.onnx`, 325.5 MB / `kokoro-v1.0.onnx`). fp16 is 163.2 MB
  and q8f16 86.0 MB, but 325 MB is noise against 38 GiB and the brief's Out of
  scope forbids tuning beyond the documented standard configuration.
- A newer **`hexgrad/Kokoro-82M-v1.1-zh`** exists (revision
  `01e7505bd6a7a2ac4975463114c3a7650a9f7218`, 103 voices, 100 of them Chinese)
  and `kokoro-onnx` can serve it via `kokoro-v1.1-zh.onnx`. **Not for this
  bake-off** — the manifest is English and the extra 100 Chinese voices buy
  nothing here.
- Expected GPU memory: **well under 1 GiB** (ESTIMATE — no vendor figure exists).
  82M parameters, no KV cache, no codec stage. If the Part B delta is larger
  than ~1.5 GiB, that is ORT's CUDA arena, not the model; record it as such.

### 1.4 Streaming, cloning, emotion

- **Streaming: yes.** NET: `kokoro_onnx.Kokoro.create_stream` is an async
  generator —
  `create_stream(text, voice, speed=1.0, lang="en-us", is_phonemes=False, trim=True, sentence_pause=0.25, clause_pause=0.1) -> AsyncGenerator[tuple[NDArray[float32], int]]`,
  docstring *"Stream audio creation asynchronously in the background, yielding
  chunks as they are processed."* It splits into phoneme batches, runs them on a
  thread executor and feeds an `asyncio.Queue(maxsize=1)` — one batch playing,
  one synthesised ahead
  (https://github.com/thewh1teagle/kokoro-onnx/blob/main/src/kokoro_onnx/__init__.py,
  worked example `examples/with_stream.py`). `create_timed()` also gives word
  timestamps, which may be useful to the gateway later.
- **Granularity is sentence/clause, not codec-frame.** Kokoro is
  non-autoregressive, so "first audio" is "first sentence fully synthesised",
  not "first 50 ms of the first sentence". Its first-audio number is a
  different *shape* from the AR engines'; record the granularity column
  honestly rather than comparing the numbers straight across.
- **Cloning: no.** Fixed voice pack. This is why it is the floor and not a
  candidate (`REWRITE-PLAN.md:403`).
- **Emotion: none.** Voice choice only. Every Fish tag is stripped for Kokoro
  and that fact goes in the emotion matrix as "none, strip" (§6).
- Native sample rate 24 kHz — matches the gateway's down-path exactly, so
  Kokoro is the one engine that needs no resample (`REWRITE-PLAN.md:372` ff.
  "24 kHz down-path with polyphase resample").

### 1.5 Verdict

Cheapest row in the table and it is already installed. Measure it first, as the
brief says, so there is always one complete row.

---

## 2. Baseline: Fish Speech S2 Pro on vLLM-Omni

### 2.1 What RRRobot does today (RRROBOT — for reference only, not inherited)

The workstation does **not** run stock vLLM-Omni. It runs a Docker image built
from a third-party fork that vendors the Fish DAC codec into the stock image:

- `cortex/engines/fish-s2/run-fish-s2.sh:19-20` — source is
  `github.com/Genesis1231/fish-audio-s2-vllm-rtx`, pinned at
  `PIN=f60dc45b2b95c8ae8d3529a100a7731dbcaf1830` (`:26`).
- `run-fish-s2.sh:53-54` — builds `vllm-omni-fish:local` from
  `$SRC/Dockerfile.vllm`, on top of stock `vllm/vllm-omni:v0.22.0`
  (`cortex/engines/fish-s2/README.md:20`).
- `run-fish-s2.sh:70-73` — the serve line:
  ```
  vllm serve fishaudio/s2-pro --omni --port 8091 \
    --gpu-memory-utilization 0.40 --max-model-len 4096 \
    --max-num-seqs 4 --kv-cache-memory-bytes 2147483648
  ```
- **The "Fish KV pin"** named in `CLAUDE.md:41`: `run-fish-s2.sh:27-39`. The
  comment is worth reading in full at source. The short version: on WSL2 there
  is no NVML per-process memory, so vLLM-Omni's KV profiler falls back to
  `available_kv = util*TOTAL - (model + activation + non_torch)` and `non_torch`
  absorbs *whatever else is on the GPU at profile time*. That made the KV size a
  function of **boot order** — Fish booting into a busy GPU got 0 KV and
  crash-looped ("No available memory for the cache blocks"); Fish booting into a
  free GPU grabbed 23 GiB of KV, ballooned to ~37 GB and starved the 27B. Both
  happened, 2026-07-09 and -10. The fix was `--kv-cache-memory-bytes 2147483648`
  (2 GiB, `FISH_S2_KV_BYTES`), making `--gpu-memory-utilization` a mere ceiling.
- Voice upload, `run-fish-s2.sh:102-107`:
  `POST /v1/audio/voices` multipart `audio_sample` + `name=sohee` + `ref_text` +
  `consent`. `README.md:60` records the reference limit as **≤ 30 s**.
- Voices live on the disposable container layer, so `run-fish-s2.sh:112-130`
  re-asserts every console-uploaded voice on each boot.
- Warm-up, `run-fish-s2.sh:132-136`: one throwaway request to eat a **~29 s
  one-time Triton JIT**, after which warm TTFA is ~250 ms
  (`README.md:22-24`).
- Client side: `cortex/engines/run-adapter.sh:9-14` —
  `TTS_BACKEND_URL=http://127.0.0.1:8091/v1`,
  `TTS_BACKEND_MODEL=fishaudio/s2-pro`, `TTS_BACKEND_STREAM=1`,
  `TTS_BACKEND_RATE=44100`, `TTS_BACKEND_VOICE=sohee`,
  `TTS_BACKEND_INITIAL_CODEC_FRAMES=8` ("pin Fish stream initial chunk —
  short-word onset fix").
- Request body, `cortex/engines/streaming_tts.py:195-203`:
  `{model, voice, input, response_format:"pcm", stream:true, initial_codec_chunk_frames:8}`,
  optional `language`.
- **The tags.** `streaming_tts.py:151-163` is the whole table; emotion is
  carried **inline in `input`**, prepended, not as a separate field
  (`streaming_tts.py:25-27`, `README.md:61-62`):

  | robot key | dramatic | subtle |
  |---|---|---|
  | excited | `[very excited]` | `[excited]` |
  | happy | `[super happy]` | `[happy]` |
  | surprised | `[shocked]` | `[surprised]` |
  | curious | `[very curious]` | `[curious]` |
  | affectionate | `[very affectionate]` | `[affectionate]` |
  | sad | `[very sad]` | `[sad]` |
  | sleepy | `[very sleepy]` | `[sleepy]` |
  | thinking | `[thoughtful]` | `[thoughtful]` |
  | focused | `[intensely focused]` | `[calm]` |
  | confused | `[very confused]` | `[confused]` |
  | angry | `[very angry]` | `[angry]` |

  `streaming_tts.py:174` — any other non-empty `instructions` string is wrapped
  as a free-form `[tag]`. **Upstream confirms this is correct, not a hack.** NET,
  https://huggingface.co/fishaudio/s2-pro/raw/main/README.md (identical text in
  the GitHub README):

  > "S2 Pro enables localized control over speech generation by embedding
  > natural-language instructions directly within the text using `[tag]` syntax.
  > Rather than relying on a fixed set of predefined tags, S2 Pro accepts
  > **free-form textual descriptions** — such as `[whisper in small voice]`,
  > `[professional broadcast tone]`, or `[pitch up]` — allowing open-ended
  > expression control at the word level."
  >
  > "Common tags (**15,000+ unique tags supported**):"

  The documented common set, verbatim, is 34 tags: `[pause]` `[emphasis]`
  `[laughing]` `[inhale]` `[chuckle]` `[tsk]` `[singing]` `[excited]`
  `[laughing tone]` `[interrupting]` `[chuckling]` `[excited tone]`
  `[volume up]` `[echo]` `[angry]` `[low volume]` `[sigh]` `[low voice]`
  `[whisper]` `[screaming]` `[shouting]` `[loud]` `[surprised]` `[short pause]`
  `[exhale]` `[delight]` `[panting]` `[audience laughter]` `[with strong accent]`
  `[volume down]` `[clearing throat]` `[sad]` `[moaning]` `[shocked]`.
  Control is at **sub-word level**. **Note the syntax is square brackets — the
  parenthesis form `(joy)` is the older S1 convention and is wrong for S2.**
- **Speaker tags are a separate, closed syntax:** `<|speaker:i|>`. vLLM-Omni's
  `normalize_fish_speech_text()` accepts a legacy `<speaker:N>` and rewrites it,
  and **rejects every other `<|...|>` control token** with *"Fish Speech input
  contains unsupported control token(s)"*
  (https://github.com/vllm-project/vllm-omni/blob/main/vllm_omni/model_executor/models/fish_speech/prompt_utils.py).
  The manifest generator must not emit angle-bracket tokens.
- **Pauses: two mechanisms, and RRRobot uses the wrong-looking one deliberately.**
  Fish *does* have `[pause]` and `[short pause]` tags (list above), but RRRobot
  does not use them. `streaming_tts.py:95-96,131-144` appends real silence
  frames after a clause instead: `TTS_PAUSE_SENTENCE_MS=200` after `. ! ? …`,
  `TTS_PAUSE_CLAUSE_MS=0` after `, ; :`, and em-dashes are rewritten to commas
  (`:117-119`) so the model gives a natural clause pause. That is a *deliberate*
  choice — adapter-side silence is deterministic and costs no tokens, whereas a
  `[pause]` tag is a generation the model may or may not honour. **For the
  manifest: render the pause item both ways on Fish** (the `[pause]` tag, and
  the adapter-side silence) and let Ryan hear the difference; for every other
  engine the adapter-side silence is the only option and is free.
- Licence, `README.md:64-65`: **Fish Audio Research License** — non-commercial
  free, commercial needs `business@fish.audio`. **Not** Apache. Record it.

### 2.2 What is on *this* box (LOCAL) — and it is not the same thing

`/home/ryan/venvs/vllm-omni/` already exists and already contains a **stock
PyPI vLLM-Omni**, not a fork and not a container:

```
vllm_omni-0.28.0.dist-info      Tag: py3-none-any          INSTALLER: uv
vllm-0.28.0.dist-info
torch-2.13.0        torchaudio-2.11.0     transformers-5.14.1
triton-3.7.1        flashinfer_python-0.6.16.post3
onnxruntime-1.29.0  soundfile-0.14.0      x_transformers-2.28.4
fa3_fwd-0.0.3.dist-info         Tag: cp39-abi3-manylinux_2_24_aarch64
```

**This is a much better starting point than the RRRobot path and it changes the
build plan.** vLLM-Omni 0.28.0 ships **native Fish Speech S2 Pro support** — the
Genesis1231 vendored-DAC fork is not needed:

- `vllm_omni/transformers_utils/configs/fish_speech.py:4-6` — registers
  `FishSpeechConfig` under `model_type="fish_qwen3_omni"` "so that
  `AutoConfig.from_pretrained("fishaudio/s2-pro")` returns the correct config
  class". **The model repo id is confirmed as `fishaudio/s2-pro` by the runtime
  itself.**
- `vllm_omni/model_executor/models/registry.py:287-296` — `## fish_speech (Fish
  Speech S2 Pro)`, arches `FishSpeechSlowARForConditionalGeneration` →
  `fish_speech_slow_ar` and `FishSpeechDACDecoder` → `fish_speech_dac_decoder`.
- `vllm_omni/entrypoints/openai/tts_adapters/fish_speech.py:20-22` —
  `FishSpeechAdapter(ARTTSAdapter)`, `stage_keys={"fish_speech_slow_ar"}`,
  `name="fish_tts"`. Its `validate()` (`:33-38`) confirms the cloning contract:
  `ref_audio` requires `ref_text` ("Voice cloning requires 'ref_text'
  (transcript of the reference audio)").
- `vllm_omni/entrypoints/openai/api_server.py:1336, 1469, 1522, 1610, 1665` —
  the routes: `POST /v1/audio/speech`, `POST|GET /v1/audio/voices`,
  `/v1/audio/voices/{name}`, and a **WebSocket `/v1/audio/speech/stream`**. The
  WS route is new relative to the 0.22 the workstation runs and is worth a look
  for the gateway, though the HTTP streaming path is the like-for-like
  comparison and is what Part B should measure.

### 2.3 The shipped Fish deploy config — read it before choosing memory flags

`vllm_omni/deploy/fish_qwen3_omni.yaml` (LOCAL, verbatim in the parts that
matter):

```yaml
# Fish Speech S2 Pro deploy: async-chunk streaming slow_ar → dac_decoder.
# Verified on 1× H20.
async_chunk: true
enable_chunked_prefill: false
connectors:
  connector_of_shared_memory:
    name: SharedMemoryConnector
    extra:
      codec_streaming: true
      connector_get_sleep_s: 0.01
      connector_get_max_wait_first_chunk: 3000
      connector_get_max_wait: 300
      # ~21 Hz codec; 25 frames ≈ 1.16s of audio.
      codec_chunk_frames: 25
      codec_left_context_frames: 25
      initial_codec_chunk_frames: 4
stages:
  - stage_id: 0   # slow AR
    max_num_seqs: 4
    gpu_memory_utilization: 0.6
    max_model_len: 16384
    max_num_batched_tokens: 16384   # required: chunked prefill is off
  - stage_id: 1   # DAC decoder
    max_num_seqs: 1
    gpu_memory_utilization: 0.1
    enforce_eager: true
```

Three things fall straight out of this:

1. **Streaming granularity is now a number, not a guess.** The codec is ~21 Hz.
   `initial_codec_chunk_frames: 4` ≈ **190 ms** of audio in the first chunk;
   steady-state `codec_chunk_frames: 25` ≈ **1.16 s** per chunk. RRRobot
   overrides the first chunk to 8 (`run-adapter.sh:14`) ≈ 380 ms, to fix
   "short-word onset mangling". **Test 4 first (the shipped default, best
   first-audio) and only raise it if Part B hears the onset artefact** — the
   250 ms first-audio target in `REWRITE-PLAN.md:403` is tighter than 380 ms
   allows once network and adapter framing are added.
2. **The default asks for 0.60 + 0.10 = 0.70 of the box across two stages.**
   Two vLLM servers already hold ~0.70 of 121.6 GiB and ~38 GiB is free
   (LOCAL: `free -g` → 121 total, 38 available). The shipped default cannot be
   used as-is. See §5.2 for the numbers to try.
3. `enable_chunked_prefill: false` is deliberate and load-bearing — the comment
   says "the SlowAR decode loop isn't chunked-prefill-safe", and that it forces
   `max_num_batched_tokens >= max_model_len`. Do not "fix" the resulting memory
   by turning chunked prefill on.

### 2.4 Does vLLM-Omni install beside vLLM 0.28.0? — **No, not in one venv**

This is the coexistence question the brief asks, and the answer is on disk.

**LOCAL**, `vllm_omni-0.28.0.dist-info/METADATA`:

```
Requires-Python: <3.14,>=3.10
Requires-Dist: transformers<5.15,>=5.10.1
Requires-Dist: diffusers==0.40.0
Requires-Dist: kernels==0.14.1
Requires-Dist: accelerate==1.12.0
Requires-Dist: cache-dit==1.5.0
Requires-Dist: cosmos-guardrail>=0.3.1
Requires-Dist: onnxruntime>=1.23.2
Requires-Dist: fa3-fwd==0.0.3
...
Provides-Extra: fa4     → flash-attn-4[cu13]==4.0.0b18
Provides-Extra: indextts2 → fugashi, unidic-lite, WeTextProcessing (Linux)
```

Findings, in order of importance:

- **It does not pin `vllm` at all.** There is no `Requires-Dist: vllm` line
  (LOCAL METADATA; NET confirms — filtering all 93 `requires_dist` entries on
  PyPI for "vllm" returns `[]`). `pyproject.toml` at v0.28.0 explains why:
  `dynamic = ["version", "dependencies"]`, *"Dependencies are now managed
  dynamically via setup.py based on detected hardware platform."* **So
  `pip install vllm-omni==0.28.0` will not upgrade, downgrade or touch an
  existing `vllm==0.28.0`.** The version alignment is documented convention, not
  an enforced constraint — `docs/getting_started/installation/gpu/cuda.inc.md`:
  *"vLLM-Omni depends on the matching major/minor release of vLLM. The
  vLLM-Omni 0.28.x release line uses vLLM 0.28.x."* **Do not rely on pip to
  catch a mismatch.**
- **The blocker is `transformers`.** vLLM-Omni requires `transformers<5.15`.
  The existing Tier A venv `/home/ryan/venvs/vllm` has **`transformers-5.16.1`**
  installed (LOCAL). Installing vllm-omni into `/home/ryan/venvs/vllm` would
  **downgrade transformers under a running Tier A**, which the brief's
  preconditions forbid ("no change to Tier A or Tier B"). The `vllm-omni` venv
  on the box correspondingly has `transformers-5.14.1`.
- **Answer for the results file: vLLM-Omni needs its own venv on this box.**
  Not because of an arm64 gap and not because of a vLLM pin, but because of a
  `transformers` upper bound that conflicts with the transformers Tier A is
  already running. It is a *Python-environment* separation, not a *GPU*
  separation — both processes still share the one unified memory pool, so the
  memory arithmetic in §5.2 still applies.
- **arm64 wheel: yes, and it is the easy kind.** `vllm_omni-0.28.0` is
  `Tag: py3-none-any` — a pure-Python wheel, architecture-independent, no
  source build, no compile step. NET confirms **every** vllm-omni release back
  to 0.11.0rc1 is `py3-none-any`; the latest is
  `vllm_omni-0.28.0-py3-none-any.whl`, 6,927,601 B, uploaded **2026-08-31**
  (https://pypi.org/pypi/vllm-omni/json). Sdists stopped after 0.20.0. **No
  source build is required.**
- **aarch64 is a first-class CI target**, even though no ARM documentation
  exists anywhere in the repo tree. NET, Docker Hub: `vllm/vllm-omni:v0.28.0`
  is a multi-arch manifest covering `linux/amd64` **and `linux/arm64`**, and
  there are dedicated `v0.28.0-aarch64`, `latest-aarch64` and
  `nightly-aarch64` tags built for every release and nightly. That is
  build-level evidence, not a doc claim.
- **Every binary dependency has an aarch64 wheel.** NET: `fa3-fwd==0.0.3` ships
  `fa3_fwd-0.0.3-cp39-abi3-manylinux_2_24_aarch64.whl` (LOCAL confirms it is
  installed, 102 MB); `onnxruntime` 1.29.0 ships manylinux aarch64 for
  cp311–cp314; `cosmos-guardrail`, `cache-dit`, `kernels` are `py3-none-any`.
  **There is no aarch64 wheel gap in the dependency set.** The problem with
  `fa3-fwd` is not that it will not install — it is that it installs and has no
  kernels for this GPU. See §2.5.
- **Python 3.12 is the tested target.** The wheel allows `>=3.10,<3.14`, but
  `gpu.md`'s Requirements section says "Python: 3.12" singular. Both existing
  venvs on the box are 3.12.14 (LOCAL).
- `cosmos-guardrail>=0.3.1` is a **required** dependency and is installed. It is
  an NVIDIA guardrail package that can try to fetch model weights on import.
  Watch the first boot for an unexpected Hub download; if it appears, record it
  (the brief caps downloads).

### 2.5 The FA3 / sm_121 hazard — the finding that shapes the rest of the task

RRRobot's whole reason for choosing vLLM-Omni over SGLang-Omni was a
FlashAttention-3 kernel gap on Blackwell
(`cortex/engines/BUILD-tts.md:18`, `cortex/engines/fish-s2/README.md:15-17`):
SGLang-Omni's s2-pro decode hard-called `flash_attn_with_kvcache`, whose
`is_fa3_supported()` is sm_8x/9x only, and it died with *"no kernel image is
available for execution on the device"*. **The same hazard is present inside
vLLM-Omni 0.28.0 on this box**, one layer over.

**LOCAL**, `cuobjdump` on the shipped `fa3_fwd` extension
(`/home/ryan/venvs/vllm-omni/lib/python3.12/site-packages/fa3_fwd/_C.abi3.so`,
102,808,480 bytes):

```
$ cuobjdump --list-elf _C.abi3.so | grep -oE "sm_[0-9]+[a-z]*" | sort | uniq -c
     12 sm_80
     86 sm_90a
$ cuobjdump --list-ptx _C.abi3.so | grep -oE "sm_[0-9]+[a-z]*" | sort | uniq -c
   (empty)
```

**sm_80 and sm_90a SASS only, and no PTX at all** — so there is not even a
JIT fallback. GB10 is sm_121. Any call into `fa3_fwd` on this box fails at
launch. vLLM-Omni's own source says as much:
`vllm_omni/diffusion/attention/backends/ring/ring_globals.py:19` — "Source 2:
fa3_fwd_interface (from fa3-fwd PyPI package, **supports Ampere/Ada/Hopper**)".

What saves the baseline, and what does not:

- **Scope.** `fa3_fwd` is imported only from
  `vllm_omni/diffusion/attention/backends/` — `utils/fa.py:78,139`,
  `ring/ring_kernels.py:15,187,190`, `ring/ring_globals.py:51-52`. It is the
  **diffusion** attention path. Fish s2-pro is `slow_ar → dac_decoder`: an
  autoregressive stage plus a DAC codec decoder, neither of which is a diffusion
  transformer. **The baseline should not touch it.**
- **CosyVoice 3 and IndexTTS 2 do touch it.** CosyVoice 3's stage 1 is a
  flow-matching DiT and its attention module is explicitly the diffusion one:
  `vllm_omni/diffusion/models/cosyvoice3_audio/cosyvoice3_dit.py:18` —
  `from vllm_omni.diffusion.attention.layer import Attention as DiffusionAttention`,
  used at `:102,136`, with the class docstring at `:72-75` saying it selects
  "Flash, SageAttention, or SDPA backends automatically". IndexTTS 2's stage 1
  is an s2mel DiT
  (`vllm_omni/model_executor/models/indextts2/indextts2_s2mel_decoder.py`,
  `dit_cuda_graph.py`). **Both picks sit on the hazard.**
- **Upstream knows, and the guard is incomplete.**
  `vllm_omni/diffusion/attention/backends/utils/fa.py:60-73`:

  ```python
  # CUDA: prefer the CuTe-based FA4 package when present.  This matters on
  # Blackwell, where an importable Hopper-only FA3 wheel may otherwise be
  # selected and fail at launch with "no kernel image is available".
  if _is_blackwell():
      try:
          from flash_attn.cute import flash_attn_func, flash_attn_varlen_func
          logger.info("Using CuTe FlashAttention-4 on Blackwell")
      except Exception as exc:
          logger.debug("CuTe FlashAttention-4 is unavailable: %s", exc)
  ```

  `_is_blackwell()` is `capability.major >= 10` (`fa.py:26-31`), so GB10
  (major 12) **is** detected. But FA4 comes from the optional `[fa4]` extra
  (`flash-attn-4[cu13]==4.0.0b18`), which is **not installed** in the box venv
  (LOCAL: no `flash_attn*` directory in site-packages, only `fa3_fwd`). When the
  FA4 import fails, control falls straight through to
  `from fa3_fwd_interface import flash_attn_func` at `fa.py:78` — **the
  Hopper-only wheel the comment warns about.** The comment describes the exact
  failure this box will hit.
- **The escape hatch, and set it up front.**
  `vllm_omni/diffusion/data.py:1984-1994` reads the environment variable
  **`DIFFUSION_ATTENTION_BACKEND`** and, when it is not `auto`, forces
  `AttentionSpec(backend=<value>)`. `DiffusionAttentionBackendEnum`
  (`diffusion/attention/backends/registry.py:59-60`) has `TORCH_SDPA =
  "...backends.sdpa.SDPABackend"`. A per-request/per-config
  `diffusion_attention_backend` key exists too (`data.py:79-85`), and
  `diffusion/attention/layer.py:478` has a message about falling back to
  `'sdpa'`.

  **Therefore: launch both picks with `DIFFUSION_ATTENTION_BACKEND=sdpa`.** It
  is a documented, in-tree switch, so it is inside the brief's "documented
  standard CUDA configuration" and is not tuning. Record whether the engine
  boots *without* it as a separate data point, because "does stock vLLM-Omni
  boot a DiT-decoder TTS model on sm_121" is exactly the sort of thing
  `docs/results/` should own. Expect SDPA to cost some throughput; that is a
  measurement, not a blocker.

### 2.6 Model repo, licence, size

- Repo id `fishaudio/s2-pro` — **confirmed twice**: by the runtime at
  `vllm_omni/transformers_utils/configs/fish_speech.py:4`, and by vLLM-Omni's
  supported-models table
  (https://github.com/vllm-project/vllm-omni/blob/main/docs/models/supported_models.md,
  line 98: `FishSpeechSlowARForConditionalGeneration | Fish Speech S2 Pro | fishaudio/s2-pro`,
  marked ✅ for NVIDIA / AMD / Intel).
- **Revision `1de9996b6be38b745688de084d87a5633f714e4e`**, lastModified
  2026-03-11 (https://huggingface.co/api/models/fishaudio/s2-pro). `gated: false`
  at the API level — **but the model card declares `extra_gated_prompt` and an
  `extra_gated_fields` checkbox "I agree to use this model for non-commercial use
  ONLY".** Those are currently not enforced as a gate. Do not assume that holds;
  if the download 403s, that is why.
- **Size: 10.26 GiB total** — `model-00001-of-00002.safetensors` 4,986,872,984 B
  + `model-00002-of-00002.safetensors` 4,136,876,104 B (**8.50 GiB of AR
  weights**) + `codec.pth` 1,871,099,728 B (**1.74 GiB DAC codec**) + tokenizer.
- **Architecture** (`config.json`): `model_type: fish_qwen3_omni`, bf16. Slow AR
  36 layers / dim 2560 / 32 heads (8 KV) / vocab 155776 / `max_seq_len` 32768.
  Fast AR ("audio_decoder") 4 layers / dim 2560 / **10 codebooks** / vocab 4096.
- **Licence: Fish Audio Research License, last updated 2026-03-07 — and it now
  covers the code AND the weights.** My prior that they differ is **wrong for
  this generation**: the repo LICENSE and the HF `LICENSE.md` are byte-identical
  in header, the README says *"This codebase **and its associated model weights**
  are released under FISH AUDIO RESEARCH LICENSE"*, and the v2.0.0-beta release
  notes list "License updated to Fish Audio Research License". HF cardData:
  `license: other`, `license_name: fish-audio-research-license`. It is neither
  Apache nor CC-BY-NC-SA. Key term, quoted:

  > "Any use of the Fish Audio Materials or Derivative Works for a Commercial
  > Purpose requires a separate written license agreement from Fish Audio."

  and "Commercial Purpose" explicitly includes *"(ii) **Your business's or
  organization's internal operations**"*. Commercial licensing:
  `business@fish.audio`. This is more restrictive than fish-speech 1.x.
- **Upstream version context:** `fishaudio/fish-speech` latest release is
  **`v2.0.0-beta`** ("Fish Audio S2 Beta", 2026-03-10, `prerelease: true`, tag
  SHA `3578e4e7099e`); the latest *stable* tag is still `v1.5.1` (2025-05-31).
  `main` is at `pyproject` version 2.0.0. **S2-Pro is the successor generation to
  OpenAudio S1, not a variant of it** — release notes: "New Dual-AR architecture
  with Qwen3 backbone, replacing Fish-Speech v1.5", "New `ModifiedDAC` audio
  codec (replaces Firefly/VQ-GAN)".
- Expected memory: RRRobot measured **~19 GB at `util 0.18, max-model-len
  8192`** on the workstation (`README.md:24`), and a deterministic ~16 GB with
  the KV pin (`run-fish-s2.sh:33-34`). Those are sm_120/WSL2 numbers on a
  discrete-VRAM box; on GB10 unified memory the profiler behaves differently
  (task 01 already found `--gpu-memory-utilization` must sit below ~0.90 because
  unified memory is host memory, `REWRITE-PLAN.md` §6.2 closing paragraph).
  **Treat 16–19 GB as the expectation to verify, per `CLAUDE.md:13-15`.**
- Native rate 44.1 kHz (RRROBOT `run-adapter.sh:13`), so the harness resamples
  to 24 kHz — same polyphase step the gateway already owns.

### 2.7 Verdict

The baseline is in better shape here than on the workstation: stock PyPI
vLLM-Omni 0.28.0 has first-class Fish S2 Pro support with a maintained recipe,
so the Docker image, the pinned third-party fork and the vendored DAC codec all
drop out — and the relationship is mutual, since fish-speech's own README now
points readers at the vLLM-Omni recipe. Four real risks remain: memory (§5.2),
the `fish-speech` PyPI metadata trap (§5.2, `--no-deps`), whether the Triton
kvcache fast path compiles on sm_121 (§5.2 item 7), and whether the KV-profiler
pathology that produced the Fish KV pin recurs on unified memory for a different
reason. Bring `--kv-cache-memory-bytes` with you as a **hypothesis**, per
`CLAUDE.md:39-42`, and record whether it was needed.

---

## 3. The candidate field

### 3.1 The decisive constraint: vLLM-Omni 0.28.0 is a TTS multi-tool

**LOCAL**, `vllm_omni/entrypoints/openai/tts_adapters/` — every model with a
first-class `/v1/audio/speech` adapter in the wheel that is already on disk:

```
audex.py  audex_tta.py  cosyvoice3.py  covo_audio.py  fish_speech.py
glm_tts.py  higgs_audio_v2.py  higgs_audio_v3.py  indextts2.py
ming_flash_omni_tts.py  ming_tts.py  minimax_music3.py  moss_tts.py
omnivoice.py  qwen3_tts.py  step_audio2.py  voxcpm2.py  voxtral.py
```

and `vllm_omni/deploy/*.yaml` ships tuned two-stage deploy configs for
`cosyvoice3`, `indextts2`, `indextts2_5`, `indextts2_low_latency`,
`higgs_audio_v2`, `higgs_multimodal_qwen3` (v3, with low-latency and
high-throughput variants), `qwen3_tts`, `voxcpm2`, `moss_tts_realtime`,
`gepard`, `dots_tts`, `voxtral_tts`, `glm_tts`, `ming_tts`, and the Fish
`fish_qwen3_omni*` set.

This reframes the whole selection. The brief's build box is **90 minutes per
engine**. An engine that is already served by an already-installed runtime,
behind the *same* `/v1/audio/speech` request shape the baseline uses, has an
install cost of "download the weights" and an adapter cost of near zero. An
engine that needs its own repo, its own venv, its own torch build and its own
HTTP shim starts the 90 minutes at zero. **On this box that difference is worth
more than a couple of MOS points**, and it is the single strongest reason both
picks are vLLM-Omni-native.

### 3.2 Engines evaluated

Streaming column below means **chunked audio out while still generating**, which
is what the brief asks for — not "the HTTP response is chunked" and not
"sentences are batched".

| Engine | Streams while generating? | Clone ≤30 s | Emotion/style control | Licence / size | Verdict |
|---|---|---|---|---|---|
| **CosyVoice 3** `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` sha `29e01c4e8d000f4bcd70751be16fa94bf3d85a18` | **yes** — LOCAL `deploy/cosyvoice3.yaml:26,31,36`: `async_chunk: true`, `codec_streaming: true`, `codec_chunk_frames: 15`. NET README: *"**Bi-Streaming**: … latency as low as 150ms"* | yes, `inference_zero_shot` prompt audio + prompt text | `inference_instruct2` natural-language instruct terminated by `<\|endofprompt\|>`; inline `[breath]`, `[laughter]`, `<strong>` | **apache-2.0**, 9.75 GB | **PICK A** |
| **Qwen3-TTS** `Qwen/Qwen3-TTS-12Hz-1.7B-Base` sha `fd4b254389122332181a7c3db7f27e918eec64e3` | **yes, finest in the tree** — LOCAL `deploy/qwen3_tts.yaml:14,20,25,28`: `async_chunk: true`, `codec_streaming: true`, `codec_chunk_frames: 25`, **`initial_codec_chunk_frames: 1`** on a 12 Hz codec ≈ **83 ms**; plus opt-in `codec_chunk_ramp` and `codec_chunk_adaptive` | yes, `task_type: "Base"` + `ref_audio` + `ref_text`; also `speaker_embedding` | `instructions` — LOCAL `protocol/audio.py:78-81`: *"Instructions for voice style/emotion (maps to 'instruct' for Qwen3-TTS)"* | **apache-2.0**, **4.23 GiB**, not gated | **PICK B** |
| **IndexTTS 2.5** `IndexTeam/IndexTTS-2.5` sha `c39ce5ba981572cb187443877ff559dfb246ce63` | **no** — LOCAL `deploy/indextts2.yaml:1,6`: `async_chunk: false`, `codec_streaming: false`. Upstream agrees: index-tts issue #408's answer is "implement sentence chunking", and a separate paper (arXiv 2607.21042) exists solely to add streaming | yes | **richest in the field — four controls** (§3.3) | bilibili Model Use License (`NOASSERTION`; commercial → indexspeech@bilibili.com), 5.49 GB | **passed over on the streaming requirement** — but see §5.5, it earns a free bonus listening folder |
| **Higgs Audio v2** `bosonai/higgs-tts-2-3b-base` | partial — LOCAL `deploy/higgs_audio_v2.yaml:14,20`: `async_chunk: false`, `codec_streaming: true` | yes | **none on this path** — LOCAL `tts_adapters/higgs_audio_v2.py:67-70` returns *"higgs_audio_v2 v1 does not support 'instructions' (voice style/emotion control); supply plain text instead"* | 11.58 GB | **passed over** — the adapter refuses the emotion field outright, and NET: v2 is superseded, its repo README now opens *"Higgs Audio v3 is here — you no longer need this repo!"* |
| **Higgs Audio v3** `bosonai/higgs-tts-3-4b` sha `239f63fb7b02b1aa085f98d9efae5e35cc5523e8` | **contested.** LOCAL `deploy/higgs_multimodal_qwen3_low_latency.yaml:18,25,35` says `async_chunk: true`, `codec_streaming: true`, `initial_codec_chunk_frames: 1`; but NET the vLLM-Omni v3 recipe says *"Async (chunk-based) streaming is not yet implemented; the pipeline is sync-only."* **Unresolved — the shipped YAML and the recipe disagree** | yes, `references[]` or `ref_audio`+`ref_text` | **best-in-class**: inline `<\|category:value\|>` — 21 emotions, 3 styles, 9 SFX, prosody | **Boson research / non-commercial**, 9.32 GB | **passed over on licence + size.** Its emotion surface is the only one that beats IndexTTS 2, but a non-commercial licence plus a 4B talker beside Tier A and Tier B is the wrong trade here |
| **MOSS-TTS-Realtime** `OpenMOSS-Team/MOSS-TTS-Realtime` | **yes** — LOCAL `deploy/moss_tts_realtime.yaml:5,14,18`: `async_chunk: true`, `codec_streaming: true`, `codec_chunk_frames: 15` (*"smaller chunks for lower TTFA"*) | yes, and NET says **no transcript needed** | **UNVERIFIED** | **apache-2.0**, 4.7 GB | **the closest miss.** Streams, clones, permissive, small, on the installed runtime — passed over only because its emotion control could not be verified inside the time box, and requirement (c) is not optional. **First substitute if a pick fails.** |
| **VoxCPM2** | **no** — LOCAL `deploy/voxcpm2.yaml:6`: `async_chunk: false` | yes | text-instruction emotion | apache-2.0, 5.0 GB | **passed over** — does not stream on this runtime; also needs FFmpeg via `torchcodec`, which the box lacks |
| **Gepard**, **dots.tts** | **no** — LOCAL `gepard.yaml:9`, `dots_tts.yaml:9`: `async_chunk: false` | — | — | — | **passed over** — fail the streaming requirement on this runtime |
| **Chatterbox-Flash** `ResembleAI/chatterbox-flash` sha `4385507288b8197e6dab8b4e6b1603328d549d9d` | **yes** — block-diffusion decoder that commits audio per block during generation (arXiv 2605.30748) | yes, ~10 s | **none documented on Flash** (base Chatterbox has `exaggeration`; Turbo/Nano have `[laugh]`/`[cough]` tags but *ignore* `exaggeration`) | **MIT**, 3.20 GB | **best non-vLLM-Omni reserve.** MIT and the cleanest dep tree surveyed, but needs its own venv, torch and HTTP shim inside 90 minutes, and Flash has no emotion knob |
| **Chatterbox** (base / Turbo / Nano) | **no upstream streaming** — NET: grepping `tts.py`, `tts_turbo.py`, `mtl_tts.py`, `t3.py` on `master` gives **zero** hits for `stream`/`yield`. The `generate_stream` people cite is a **community fork** | yes, ~10 s | base: `exaggeration` + `cfg_weight`; Turbo/Nano: `[cough] [laugh] [chuckle]` tags | MIT | **downgraded from reserve** — I had it as the fallback until this was checked. Base Chatterbox is not a streaming engine |
| **Orpheus TTS** | yes by design, ~200 ms | yes | **inline tags** `<laugh> <chuckle> <sigh> <cough> <sniffle> <groan> <yawn> <gasp>` — the closest structural analogue to Fish's tags in the whole field | apache-2.0 | **ruled out on aarch64, not on memory.** NET: it pins `vllm==0.7.3`, which ships **`manylinux1_x86_64` wheels only — no aarch64 wheel exists.** That means source-building an 18-month-old vLLM against CUDA 13 / sm_121. Repo last committed 2025-12-05 |
| **F5-TTS** | **no — its "streaming" is fake.** NET: `utils_infer.py:540` `infer_single_process_streaming()` calls `_infer_basic()` to produce the **complete** waveform, then `for j in range(0, len(generated_wave), chunk_size): yield ...`. Post-hoc slicing of finished audio | yes | reference clip per emotion | code MIT, **weights cc-by-nc-4.0** | **ruled out** — it is exactly the sentence-batch pattern the brief excludes; the flow-matching architecture is non-autoregressive, so this is structural, not a bug |
| **XTTS-v2** `coqui/XTTS-v2` sha `6c2b0d75eae4b7047358e3b6bd9325f857d43f77` | yes, real `inference_stream()` | yes, 3–6 s | **none** | **CPML, non-commercial**, 2.09 GB | **passed over** — no emotion control at all, non-commercial, and NET the maintained `idiap/coqui-ai-TTS` sets `required-environments = [... platform_machine == 'x86_64']`, so **`uv` refuses to resolve it on aarch64** |
| **Kyutai TTS / DSM** | yes, best-in-class per-frame `on_frame` | **no on the flagship** — NET, the `tts-1.6b-en_fr` card: *"we prefered to restrict the voice cloning ability to the use of pre-computed voice embeddings."* The newer `kyutai/pocket-tts` does clone but is **HF-gated** | none documented | — | **passed over** — cloning is the gate and it is the part they withhold |
| **Zonos v0.1** | **no** — NET: a single `generate()` at `zonos/model.py:219`, zero `yield` | yes, 10–30 s | **8-dim emotion vector**, confirmed at `conditioning.py:339` `# Happiness, Sadness, Disgust, Fear, Surprise, Anger, Other, Neutral` | apache-2.0, 3.25 GB | **passed over — and I was wrong about why.** I expected `mamba-ssm` to be the blocker; NET it is an **optional `[compile]` extra used only by the hybrid variant**, so the transformer variant is clean. The real reasons are: no streaming, repo stale since 2025-03-05, and the successor **ZONOS2's README says *"Platform Support: Linux only (x86_64)"*** |
| **GPT-SoVITS** | yes, `streaming_mode` in `api_v2.py` | yes, 5 s zero-shot | **none** — its own README TODO strikes through *"Enhanced TTS emotion control"* | MIT, 5.30 GB | **passed over** — no emotion control, plus `jieba_fast` and `pyopenjtalk` have no aarch64 wheels and its `onnxruntime-gpu` is x86-gated |
| **Spark-TTS** | **no** in the PyTorch path (issues #77, #219 open); streaming only via Triton + TensorRT-LLM | yes | **gender, pitch, rate — not emotion** | cc-by-nc-sa-4.0 | **ruled out** — fails streaming and emotion, 17 months stale |
| **MegaTTS 3** | no | **disqualifying** — NET README verbatim: *"For security issues, we do not upload the parameters of WaveVAE encoder… You can only use the pre-extracted latents… you may upload them to the voice request queue"* | accent intensity | apache-2.0 | **disqualified.** Offline arbitrary cloning is impossible; the documented workflow requires uploading Ryan's voice to ByteDance. Privacy grounds alone |
| **Dia** / **Dia2** | **no** — one-shot whole-utterance `generate()`; `dia2/engine.py` still returns a single `GenerationResult` and its README lists *"Real streaming support"* as upcoming | yes, 5–10 s, and you must prepend the reference transcript | nonverbal tags `(laughs)` etc. | apache-2.0, 4.4 GB bf16 | **passed over** — no streaming |
| **VibeVoice** `vibevoice/VibeVoice-7B-hf` sha `b7bada2f09129ec2731627e4bef789fa53a3270e` | **yes, genuine** — `AudioStreamer(BaseStreamer)` fed from inside `generate()`; now native in HF Transformers | yes, up to 4 speakers | **weakest axis — no explicit emotion API**; expression rides the reference clip and the podcast prompt format | **MIT**, 5.41 GB (1.5B) / 18.70 GB (7B) | **passed over on requirement (c).** Genuinely tempting — MIT, real streaming, clean deps — but it has no emotion control, which is the criterion Ryan ranked first. Note NET: Microsoft **removed the TTS code** from `microsoft/VibeVoice` on 2025-09-05; it lives on in `vibevoice-community/VibeVoice` and in Transformers. The `Realtime-0.5B` variant is single-speaker and **cannot clone** |
| **Breeze-TTS-2** | UNVERIFIED | yes | "voice direction" — clone identity + natural-language delivery instruction | research / non-commercial, ~7.7 GB | **passed over** — interesting (2026-08-25, claimed #1 open-weight on Artificial Analysis) but unverified and non-commercial |
| **Kokoro derivatives** | yes | **no** | no | — | **not candidates** — they inherit Kokoro's no-cloning limit, which is the floor's defining weakness |

### 3.2b The one thing that makes both picks cheap: we are not using their native repos

Both agents that surveyed the native upstream repos came back with the same
verdict — **CosyVoice 3 and IndexTTS 2 have among the worst arm64 dependency
stacks in the field.** NET, from `requirements.txt` / `pyproject.toml`:

- **CosyVoice 3 native:** `torch==2.3.1` + `torchaudio==2.3.1` (hard pin, ~2 years
  old, no sm_121, no CUDA 13), `--extra-index-url .../whl/cu121`,
  `onnxruntime-gpu==1.18.0` (**no aarch64 wheel at that version**),
  `deepspeed==0.15.1`, `tensorrt-cu12==10.13.3.9`, `numpy==1.26.4`,
  `transformers==4.51.3`. Essentially the whole file would need rewriting.
- **IndexTTS 2.5 native:** `torch==2.8.*` from the cu128 index,
  `requires-python >=3.10,<3.12`, `deepspeed==0.17.1`, `flash-attn==2.8.3.post1`,
  a JIT-compiled BigVGAN CUDA activation kernel, and
  `WeTextProcessing; sys_platform == 'linux'` → `pynini>=2.1.6`, which
  **publishes no aarch64 wheels at all** (https://pypi.org/pypi/pynini/json — every
  wheel is `manylinux_2_27/2_28_x86_64`).

**None of that applies to the picks**, because vLLM-Omni does not vendor those
repos — it reimplements the models against vLLM's own stack (LOCAL:
`vllm_omni/model_executor/models/cosyvoice3/`,
`vllm_omni/diffusion/models/cosyvoice3_audio/`, headers reading *"Adopted from
https://github.com/FunAudioLLM/CosyVoice/blob/main/cosyvoice/llm/llm.py"*). The
runtime is the `torch 2.13.0` already in the venv. **This is the single largest
reason the picks are what they are**: it converts two of the hardest arm64
builds in the field into a `serve` line and a weight download. It is also why
`pynini` only appears for IndexTTS 2 (via the optional `[indextts2]` extra) and
not for either pick.

### 3.3 IndexTTS 2 wins the emotion column outright — and still loses

**LOCAL**, `vllm_omni/entrypoints/openai/tts_adapters/indextts2.py`:

```python
_INDEXTTS2_EMOTION_KEYS = ("emo_audio", "emo_vector", "emo_alpha",
                           "emo_text", "use_emo_text", "use_random")   # :28
```

all six passed through `extra_params` on the ordinary `/v1/audio/speech` body,
with the validation rules spelled out in `validate()`:

- `emo_audio` (`:172-178`) — a **separate reference clip for the emotion**,
  distinct from the speaker reference. URL, base64 data URL, or `file://`.
  This is emotion transfer decoupled from timbre, and it is the mechanism no
  other candidate has.
- `emo_vector` (`:180-188`) — "must be a list of **8** numbers", each finite and
  **in `[0, 1.2]`**. A direct, continuous, 8-dimensional emotion space.
- `emo_alpha` (`:190-193`) — a finite scalar. Emotion **strength**, which maps
  cleanly onto RRRobot's `dramatic`/`subtle` register split
  (`streaming_tts.py:151-163`).
- `emo_text` (`:195-196`) + `use_emo_text` (`:198`) — a **natural-language
  emotion prompt**. This is the field the Fish free-form `[tag]` text maps into
  almost verbatim (§6).
- `use_random` (`:198`) — sampling variation.

`stage_keys = {"indextts2_talker"}`, `name = "indextts2"` (`:137-138`), and a
second adapter `name = "indextts2_5"`, `stage_keys = {"indextts2_5_talker"}`
(`:287-288`), so **IndexTTS 2.5 is also served by this wheel** — registry
comment `registry.py:401`: "IndexTTS 2.5 (shared implementations, versioned HF
config)". Prefer 2.5 if its weights are public and it does not cost more
memory; record which one was used.

**And yet it is not a pick, because it does not stream.** Three independent
lines of evidence agree:

1. **LOCAL** — `deploy/indextts2.yaml:1,6` is `async_chunk: false` /
   `codec_streaming: false`. Every other TTS deploy YAML in the tree that
   streams says `true` for both; this one says `false` for both. The s2mel
   diffusion decoder runs after the AR stage finishes.
2. **NET, upstream issue tracker** — index-tts issue #408 asks for streaming and
   the answer is "implement sentence chunking".
3. **NET** — a separate paper, arXiv 2607.21042, exists *solely* to add
   streaming to IndexTTS 2, and the resulting TensorRT backend
   (`backends/trt/pipeline/streaming.py`, `StreamingDecoder`, `chunk_size=100`,
   `overlap_size=20`, Hann crossfade) requires TensorRT 10.11 + TensorRT-LLM
   0.21 + torch 2.7.1+cu128 + host OpenMPI, verified on a single RTX 4090 /
   CUDA 12.4. **Not portable to sm_121 + CUDA 13 + aarch64 without a full port.**

The native PyTorch path has `infer(..., stream_return=True)` returning a
generator, but its granularity is **one text segment**
(`max_text_tokens_per_segment=120`), i.e. a full AR decode per segment — the
same sentence-batch shape the brief excludes, and not what vLLM-Omni exposes
anyway.

Against the 250 ms first-audio target in `REWRITE-PLAN.md:403`, that is a
predicted failure on the brief's primary requirement. Levers exist and are all
in-tree — `indextts2_low_latency.yaml`, `diffusion_steps` (default 12 via
`hf_overrides`, `indextts2.yaml:65`), and forcing `codec_streaming: true` — but
betting one of two candidate slots on them is the wrong risk. **§5.5 spends 20
minutes rendering its listening folder instead**, which captures the thing
IndexTTS 2 is actually best at without pretending it is a streaming engine.

Other reasons it would have been an awkward pick even if it streamed: the
licence is the bilibili Model Use License Agreement (`NOASSERTION` on GitHub,
commercial use requires contacting indexspeech@bilibili.com) — the least
permissive of any shortlisted engine; and the `[indextts2]` extra pulls
`WeTextProcessing` → `pynini`, which has **no aarch64 wheels**
(https://pypi.org/pypi/pynini/json), the single most likely time-box killer in
this whole task (§7).

---

## 4. The picks, stated plainly

**PICK A — CosyVoice 3, `FunAudioLLM/Fun-CosyVoice3-0.5B-2512`, revision
`29e01c4e8d000f4bcd70751be16fa94bf3d85a18`, apache-2.0, 9.75 GB.** The best
streaming pedigree in the field (upstream README: bi-streaming, *"latency as low
as 150ms"*, text-in **and** audio-out) meeting a shipped, already-tuned
async-chunk vLLM-Omni config whose steady-state chunk is **finer than the
baseline's** (`codec_chunk_frames: 15` vs Fish's 25). Zero-shot cloning,
instruct-text emotion plus inline `[breath]`/`[laughter]`, ~0.5B, apache-2.0,
and no new runtime.

**PICK B — Qwen3-TTS, `Qwen/Qwen3-TTS-12Hz-1.7B-Base`, revision
`fd4b254389122332181a7c3db7f27e918eec64e3`, apache-2.0, 4.23 GiB, not gated.**
Picked for first-audio latency, which is the numeric criterion in
`REWRITE-PLAN.md:403`. Its vLLM-Omni config emits a **first chunk of one codec
frame on a 12 Hz codec ≈ 83 ms** (`qwen3_tts.yaml:28`), against Fish's 4 frames
≈ 190 ms and RRRobot's 8 ≈ 380 ms — the finest granularity of any model in the
tree. It also ships two opt-in refinements aimed squarely at a box like this
one: a fixed `codec_chunk_ramp` to *"eliminate the IC→steady cliff (1→25)"*, and
`codec_chunk_adaptive`, which sizes chunks from *"live buffer-depth feedback"*
and *"self-tunes across hardware … and load conditions"* (`qwen3_tts.yaml:29-42`).
Cloning is `task_type: "Base"` + `ref_audio` + `ref_text`; emotion is
`instructions`, documented in-tree as mapping to the model's `instruct` field.
Smallest, most permissive, and no extra install.

**A note on the reason I nearly passed Qwen3-TTS over, and why it was wrong.**
RRRobot's adapter comment (`cortex/engines/streaming_tts.py:145-146`) records
that "Qwen3-TTS consumed a natural-language PROMPT; Fish s2-pro instead takes
inline [tags]", and I first read that as a verdict against the prompt mechanism.
It is not — it is a description of a model change. Separately, NET reports that
the *native* Qwen3-TTS repo never shipped streaming code despite marketing a
97 ms figure; that is true and irrelevant, because the streaming implementation
we would use is vLLM-Omni's, and it is on disk with a tuned config.

**Passed over, with the reason in one clause each.** In rough order of how close
they came:

- **IndexTTS 2.5** — the emotion leader by a distance, but it **does not stream**
  on this runtime (§3.3), and streaming is the brief's primary requirement.
  Recovered as a bonus listening folder in §5.5.
- **MOSS-TTS-Realtime** — the closest miss. Streams (`async_chunk: true`,
  `codec_chunk_frames: 15`), clones without even needing a transcript,
  apache-2.0, 4.7 GB, already on the runtime. Passed over **only** because its
  emotion control could not be verified inside the time box. **First substitute
  if a pick fails to boot.**
- **Higgs Audio v3** — the only emotion surface that beats IndexTTS 2 (21
  inline emotion tokens, 3 styles, 9 SFX), but a research/non-commercial licence
  and a 4B talker beside Tier A and Tier B; and its streaming status is
  genuinely contested (the shipped YAML and the upstream recipe disagree).
- **Higgs Audio v2** — its vLLM-Omni adapter *refuses* the `instructions` field
  outright (`higgs_audio_v2.py:67-70`), and upstream has superseded it.
- **VibeVoice** — MIT, real `AudioStreamer`, clean deps, and it hurt to drop:
  it simply has **no emotion control**, and that is Ryan's first criterion.
- **Orpheus** — its `<laugh>/<sigh>/<gasp>` tag model maps to Fish's 1:1 and
  would have made §6 trivial, but it pins `vllm==0.7.3`, which has **no aarch64
  wheel**, so it means source-building an 18-month-old vLLM against CUDA 13.
- **Chatterbox-Flash** — MIT, block-diffusion streaming, cleanest deps surveyed;
  the **designated non-vLLM-Omni reserve**, held back only because it needs its
  own venv, torch and HTTP shim inside 90 minutes, and Flash documents no
  emotion knob.
- **Chatterbox base/Turbo/Nano** — I had these as the reserve until the check
  came back: **there is no upstream streaming** (zero `stream`/`yield` hits in
  `tts.py`, `tts_turbo.py`, `mtl_tts.py`, `t3.py`); the `generate_stream`
  everyone cites is a community fork.
- **F5-TTS** — its "streaming" generates the complete waveform and then slices
  it; that is precisely the pattern the brief excludes.
- **XTTS-v2** — no emotion control, non-commercial CPML, and `uv` refuses to
  resolve the maintained fork on aarch64 (`required-environments` is x86_64).
- **Kyutai** — cloning is the part they deliberately withhold.
- **Zonos** — no streaming at all (single `generate()`, no `yield`), stale since
  2025-03-05, and its successor ZONOS2 is x86_64-only. **I had pre-judged this
  one on `mamba-ssm` build risk and that was wrong** — mamba is an optional
  extra used only by the hybrid variant.
- **GPT-SoVITS** — its own README strikes through "Enhanced TTS emotion
  control"; plus `jieba_fast`/`pyopenjtalk` have no aarch64 wheels.
- **Spark-TTS** — no streaming in the PyTorch path, and gender/pitch/rate is not
  emotion.
- **VoxCPM2, Gepard, dots.tts** — `async_chunk: false` on this runtime.
- **Dia / Dia2** — no streaming; Dia2 lists it as upcoming.
- **MegaTTS 3** — **disqualified.** Its documented cloning workflow requires
  uploading Ryan's voice to ByteDance's "voice request queue" to get latents
  back, because the WaveVAE encoder is deliberately unreleased.
- **Breeze-TTS-2** — promising and very new, but unverified and non-commercial.

---

## 5. Build plans

Common to all: `uv` venvs under `/home/ryan/venvs/`, never system Python, never
sudo (`CLAUDE.md:43-45`). Record every command, its wall time, and the exact
error text of anything that fails — a build that did not work is a result
(`CLAUDE.md:28-30`). Stop at 90 minutes and write down where it stopped.

### 5.1 Kokoro (floor) — box: 90 min, expect ≪ 10

Venv `/home/ryan/venvs/kokoro` **already exists** with `kokoro-onnx 0.6.1` and
`onnxruntime-gpu 1.29.0` (LOCAL, §1.1). If it is reused, record that it was
pre-existing and not created by this task. Otherwise:

```bash
uv venv --python 3.12 /home/ryan/venvs/kokoro
uv pip install --python /home/ryan/venvs/kokoro/bin/python 'kokoro-onnx==0.6.1'
# SEPARATE STEP, and it is not optional — see below
uv pip install --python /home/ryan/venvs/kokoro/bin/python 'onnxruntime-gpu==1.29.0'
```

**Do not write `kokoro-onnx[gpu]`.** NET: the `[gpu]` extra is declared as
`onnxruntime-gpu>=1.20.1; (platform_machine == "x86_64" and sys_platform != "darwin") and extra == "gpu"`
(https://pypi.org/pypi/kokoro-onnx/json) — **the marker gates it to x86_64**, so
on this box the extra silently installs nothing and you are left with CPU
`onnxruntime`. Install `onnxruntime-gpu` explicitly. The aarch64 wheel exists:
`onnxruntime_gpu-1.29.0-cp312-cp312-manylinux_2_34_aarch64.whl`
(https://pypi.org/pypi/onnxruntime-gpu/json), consistent with task 04.

Weights: `kokoro-v1.0.onnx` (325.5 MB) + `voices-v1.0.bin` (28.2 MB) from the
`kokoro-onnx` GitHub release `model-files-v1.1`, or the equivalent files from
`onnx-community/Kokoro-82M-v1.0-ONNX` at revision
`1939ad2a8e416c0acfeecc08a694d14ef25f2231`. ~354 MB, well inside the cap.

Watch for, on arm64 / CUDA 13:
- ORT CUDA EP must actually select CUDA, not silently fall back to CPU. Log
  `ort.get_available_providers()` and the session's *actual* provider before
  the first synth, and put both in the results file. Task 04's ORT-on-CPU pin
  was a *workstation* workaround (`CLAUDE.md:41`) and is explicitly not
  inherited — but a silent CPU fallback would produce a plausible-looking RTF
  and a wrong conclusion.
- ORT 1.29.0 links CUDA 13 / cuDNN 9. If the EP fails to load, the error names
  the missing `.so`; record it verbatim.
- No `espeak-ng` on the box (LOCAL). If `kokoro-onnx` ever asks for it, stop and
  record — do not `apt install`.

### 5.2 Fish s2-pro on vLLM-Omni (baseline) — box: 90 min

Venv `/home/ryan/venvs/vllm-omni` **already exists** with `vllm-omni 0.28.0`,
`vllm 0.28.0`, `torch 2.13.0`, `transformers 5.14.1` (LOCAL, §2.2). Record it as
pre-existing. To rebuild from scratch:

```bash
uv venv --python 3.12 /home/ryan/venvs/vllm-omni
uv pip install --python /home/ryan/venvs/vllm-omni/bin/python \
    'vllm==0.28.0' 'vllm-omni==0.28.0'
```

`vllm-omni` is `py3-none-any`, so there is no compile step; the only
architecture-specific wheel it drags in is `fa3-fwd==0.0.3`, which has an
aarch64 wheel and installs fine — it just has no kernels for this GPU (§2.5).

**Do not install this into `/home/ryan/venvs/vllm`.** It requires
`transformers<5.15` and Tier A's venv has 5.16.1; installing would downgrade
transformers under a running Tier A (§2.4).

**There is one more install step, and it is a trap.** NET: the vLLM-Omni recipe
(https://github.com/vllm-project/vllm-omni/blob/main/recipes/fishaudio/Fish-Speech-S2-Pro.md)
says *"Required package: `fish-speech` (for DAC codec)"*, and it is genuinely
needed — `dac_utils.py` does
`from fish_speech.models.dac.modded_dac import DAC, ModelArgs, WindowLimitedTransformer`.
But **PyPI `fish-speech` is version 0.1.0, uploaded 2025-07-07, never updated**,
and its metadata pins `numpy<=1.26.4`, `pydantic==2.9.2`, `datasets==2.18.0`,
`modelscope==1.17.1`. Meanwhile `pyproject.toml` on the repo's `main` says
`version = "2.0.0"` and pins `torch==2.8.0`. **A plain
`pip install fish-speech` will wreck this venv** — it fights numpy, pydantic and
torch simultaneously. The needed modules *are* present in the 0.1.0 sdist. So:

```bash
uv pip install --python /home/ryan/venvs/vllm-omni/bin/python --no-deps fish-speech
```

and then add only what `modded_dac`/`rvq` actually import, one at a time,
recording each. `fish-speech` also lists `pyaudio`, which needs system PortAudio
— **that needs `apt`, so if it is genuinely required, stop and ask**
(`CLAUDE.md:43-45`); `--no-deps` should avoid it.

Serve, adapting `deploy/fish_qwen3_omni.yaml` to the memory that is actually
free. **The memory rule matters and is documented:**
`requested = total_gpu_memory × gpu_memory_utilization`, checked against **free**
memory, and *"When multiple stages share the same GPU, you must ensure the sum
of their `gpu_memory_utilization` values doesn't exceed 1.0"*
(https://github.com/vllm-project/vllm-omni/blob/main/docs/configuration/gpu_memory_utilization.md).
The shipped default is 0.60 + 0.10 = **0.70 × 121.6 GiB ≈ 85 GiB** against
**~38 GiB free** (LOCAL `free -g`) — Stage 0 alone would ask for ~73 GiB and
refuse to initialise.

**Per-stage overrides are the documented mechanism — a single
`--gpu-memory-utilization` will not do it**, because this is a two-stage
pipeline:

```bash
DIFFUSION_ATTENTION_BACKEND=sdpa \
/home/ryan/venvs/vllm-omni/bin/vllm serve fishaudio/s2-pro --omni \
  --port 8091 \
  --stage-overrides '{"0":{"gpu_memory_utilization":0.14,"max_num_seqs":4,
                           "max_model_len":4096,"max_num_batched_tokens":4096},
                      "1":{"gpu_memory_utilization":0.05,"max_num_seqs":1}}'
```

Sizing rationale (arithmetic, not a citation): Stage 0 holds the Slow AR + Fast
AR safetensors (**8.50 GiB**, §2.6) plus KV, CUDA graphs and activations →
0.14 × 121.6 ≈ 17.0 GiB. Stage 1 holds `codec.pth` (**1.74 GiB**) plus decode
buffers → 0.05 ≈ 6.1 GiB. **Sum 0.19 ≈ 23 GiB, inside 38 GiB with headroom.**
Keep the sum ≤ ~0.30. `max_model_len` and `max_num_batched_tokens` must move
together (chunked prefill is off).

Do **not** be alarmed by the recipe's *"Model loads at ~48.3 GiB, peaks at
~48.9 GiB"* on an 80 GB A800 — that is 0.7 × 80 GB of *reserved* KV, not a floor
on what the model needs. Actual weights are 10.26 GiB.

Then, if the KV profiler misbehaves the way it did on the workstation, add the
Fish KV pin **as a hypothesis under test**, not as an inherited fact
(`CLAUDE.md:39-42`):

```
  "kv_cache_memory_bytes": 2147483648      # 2 GiB, RRRobot run-fish-s2.sh:38
```

Watch for, in this order:
1. **`cudaSetDevice` / CUDA context.** Task 04's finding applies: create the
   context first, load weights after. Record any failure verbatim with
   `free -h` and `MemFree` beside it (brief, Preconditions).
2. **"No available memory for the cache blocks."** This is the exact string the
   workstation's KV pathology produced (RRRobot `run-fish-s2.sh:31,89`). If it
   appears here it is a *different* underlying cause (unified memory, not WSL2
   NVML) with the same symptom — say so in the results file.
3. **`--gpu-memory-utilization` must stay well under 0.90** on GB10 because
   unified memory is host memory (task 01, `REWRITE-PLAN.md` §6.2). With two
   vLLM servers at 0.70 the real ceiling here is around 0.12–0.15 for the AR
   stage; try 0.12, and if it will not profile, record what it asked for and
   what was free before trying 0.15.
4. **`max_num_batched_tokens >= max_model_len`** is required because chunked
   prefill is off and must stay off (`fish_qwen3_omni.yaml:26-30`).
5. **A one-time Triton JIT.** The workstation saw ~29 s
   (`fish-s2/README.md:63`). Warm up before timing anything — one throwaway
   `POST /v1/audio/speech`, exactly as `run-fish-s2.sh:132-136` does. A cold
   first-audio number is not the number.
6. **`cosmos-guardrail`** may try to fetch weights on import (§2.4). If a
   surprise Hub download starts, record it.
7. **A second Blackwell kernel hazard, specific to Fish.** NET, the recipe:
   *"Fish Speech S2 Pro uses a **Triton decode-only kvcache attention fast path
   by default on CUDA builds.** Set `VLLM_OMNI_FISH_KVCACHE_ATTN=0` to disable
   it, or `=required` to fail fast if the fast path cannot be installed."* This
   is the same Triton "fish kvcache" path that saved the workstation on sm_120
   (RRROBOT `fish-s2/README.md:18-20`), so it is *likely* fine here — but it is
   Triton 3.7.1 JIT on sm_121, which is unproven. **Check it explicitly before
   timing anything:**
   ```python
   from vllm_omni.attention import fish_kvcache_attn
   print(fish_kvcache_attn.is_available(), fish_kvcache_attn.load_error())
   ```
   and record the result. `VLLM_OMNI_FISH_KVCACHE_ATTN=0` is the escape hatch;
   if it is needed, the RTF number must be labelled "Triton fast path off".
   NET also notes upstream's `run_server.sh` sets
   `FLASHINFER_DISABLE_VERSION_CHECK=1`.
8. **The Genesis1231 fork is not needed** and should not be cloned. If stock
   0.28.0 turns out to be missing something the fork had, that is a finding
   worth its own paragraph.

Then, before any measurement:

- Upload the reference voice: `POST /v1/audio/voices`, multipart
  `audio_sample` + `name` + `ref_text` + `consent` (RRROBOT
  `run-fish-s2.sh:102-107`). Reference length: upstream recommends
  **10–30 s** (*"typically 10-30 seconds"*, model card); RRRobot records ≤ 30 s
  (`fish-s2/README.md:60`). NET found **no enforced maximum anywhere** — the
  effective ceiling is `max_model_len` at the ~21 Hz codec rate.
- Alternatively pass `ref_audio` + `ref_text` inline per request. **`ref_text` is
  mandatory whenever `ref_audio` is set** (LOCAL `fish_speech.py:36-38`), and
  **`voice` must be `"default"`** on that path (NET, `docs/serving/speech_api.md`).
- Request `stream: true`, `stream_format: "audio"`, `response_format: "pcm"`, and
  **`initial_codec_chunk_frames: 4`** (the shipped default, ≈190 ms) rather than
  RRRobot's 8 (≈380 ms), per §2.3. Output is **44.1 kHz mono** — the harness
  resamples to 24 kHz. An `sse` stream format also exists
  (`speech.audio.delta` events with base64 chunks) if the raw byte stream proves
  awkward.

### 5.3 PICK A — CosyVoice 3 — box: 90 min

**Same venv, same server, different `serve` line.** Nothing to install.

```bash
DIFFUSION_ATTENTION_BACKEND=sdpa \
/home/ryan/venvs/vllm-omni/bin/vllm serve \
  FunAudioLLM/Fun-CosyVoice3-0.5B-2512 --revision 29e01c4e8d000f4bcd70751be16fa94bf3d85a18 \
  --omni --port 8092 --trust-remote-code \
  --stage-overrides '{"0":{"gpu_memory_utilization":0.10,"max_num_seqs":4},
                      "1":{"gpu_memory_utilization":0.06,"max_num_seqs":4}}'
```

Weights are **9.75 GB** across 20 files — the largest download in this task.
Note it ships *two* talkers (`llm.pt` and `llm.rl.pt`, 2024.7 MB each), an fp32
ONNX flow decoder (1326.2 MB) and a 969.5 MB speech tokeniser; budget the
download time inside the 90 minutes.

Watch for:
- **The FA3 crash (§2.5).** `DIFFUSION_ATTENTION_BACKEND=sdpa` is the guard.
  Boot once *without* it, capture whether it dies with "no kernel image is
  available for execution on the device", and record that as a result — then set
  it and continue. That single line is one of the more useful things this task
  can hand the next one.
- **The deploy YAML's own warning**, `deploy/cosyvoice3.yaml:19-25`, is directly
  about this box class: the defaults `max_num_seqs: 8, codec_chunk_frames: 15`
  are *"tuned for H100"*; on the slower H20-3e they regressed streaming
  continuity from ~86% to ~78% at concurrency 4 "because code2wav can't produce
  mel chunks fast enough to feed the streaming output → buffer underruns →
  audible gaps". **GB10 is slower than H100.** The file's own remedy: lower
  `max_num_seqs` to 4 and/or lower `codec_chunk_frames` first; raise
  `connector_get_sleep_s` only as a last resort because it trades against TTFP.
  Start at `max_num_seqs: 4`. This is following the shipped documentation, not
  tuning.
- Underruns here are the same failure mode RRRobot chased for a whole build note
  (`docs/build-notes/tts-gap-diagnosis-2026-07-11.md`) — audible mid-utterance
  gaps from a source that cannot stay ahead of real time. Part B's underrun
  column is the instrument; do not dismiss a low continuity number as noise.
- Stage 1 is `enforce_eager: true` in the shipped config
  (`cosyvoice3.yaml:66`, comment at `:12-14`: CUDA graphs do not work with
  dynamic conv shapes). Leave it.
- `--trust-remote-code` is set in the shipped stage config
  (`cosyvoice3.yaml:46,67`). Note it in the results file; it is a real
  supply-chain fact about the run.

### 5.4 PICK B — Qwen3-TTS — box: 90 min

**Same venv, same server, nothing to install** — no extras, no `pynini`, no
`--no-deps` gymnastics. This is the cheapest candidate in the task.

```bash
DIFFUSION_ATTENTION_BACKEND=sdpa \
/home/ryan/venvs/vllm-omni/bin/vllm serve \
  Qwen/Qwen3-TTS-12Hz-1.7B-Base --revision fd4b254389122332181a7c3db7f27e918eec64e3 \
  --omni --port 8093 \
  --stage-overrides '{"0":{"gpu_memory_utilization":0.08},
                      "1":{"gpu_memory_utilization":0.06}}'
```

The shipped default is 0.3 + 0.3 (`qwen3_tts.yaml:64,100`); weights are only
**4.23 GiB**, so 0.08 + 0.06 ≈ 17 GiB is generous. The **tokeniser is a separate
repo**, `Qwen/Qwen3-TTS-Tokenizer-12Hz` (revision
`7dd38ad4e9bad454aae9cd937d0cd577604fe229`, 0.64 GiB) — fetch it too.

**Pick the right variant.** The family maps onto the `task_type` field in
`protocol/audio.py:107-110` exactly:

| Repo | revision | size | `task_type` |
|---|---|---|---|
| **`Qwen/Qwen3-TTS-12Hz-1.7B-Base`** | `fd4b254389122332181a7c3db7f27e918eec64e3` | 4.23 GiB | **`Base` — voice clone. This one.** |
| `Qwen/Qwen3-TTS-12Hz-0.6B-Base` | `5d83992436eae1d760afd27aff78a71d676296fc` | 2.34 GiB | `Base`, smaller fallback if 1.7B will not fit |
| `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` | — | — | `CustomVoice` — built-in speakers, **not cloning** |
| `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` | — | — | `VoiceDesign` |

All apache-2.0, none gated.

Watch for:
- **Set `task_type: "Base"` explicitly** on every request, with `ref_audio` +
  `ref_text`. The adapter's `normalize()` infers a task type, and the default is
  not necessarily the cloning one — the `CustomVoice` variant exists precisely
  because built-in speakers (`vivian, ryan, aiden`, `audio.py:66`) are a
  different mode. A silent fall-back to a built-in voice would invalidate the
  clone-similarity column without erroring.
- **Do not enable the chunk ramp on the first pass.** `initial_codec_chunk_frames: 1`
  is the shipped default and it is what makes this engine interesting; measure
  it. The comment warns that when a ramp is enabled it *"overrides
  `initial_codec_chunk_frames` (including the per-request API field)"*, so
  turning it on silently disables the per-request knob the harness uses. If
  Part B shows an audible cliff at the 1→25 transition, *then* try
  `codec_chunk_ramp: [4, 4, 8, 16, 25]`, and record both.
- **`codec_chunk_adaptive: true` is the interesting second experiment** if there
  is time: it sizes chunks from live buffer-depth feedback and is explicitly
  written to self-tune across hardware and load — which is exactly the failure
  mode CosyVoice 3's YAML warns about on slower GPUs (§5.3). Record it as a
  separate row, not as the headline number.
- **Same FA3 caveat** for the code2wav stage — `DIFFUSION_ATTENTION_BACKEND=sdpa`.
- Stage 1 defaults to CUDA graphs for its inner Code2Wav path
  (`qwen3_tts.yaml:11-13`); `enforce_eager: true` on that stage is the documented
  way to disable it if capture fails on sm_121.
- Stage 0 sets `max_num_batched_tokens: 512` explicitly *"for async-chunk latency
  tuning (not correctness) — small per-step batches keep first-chunk latency
  low"*, and Stage 1 needs `65536` **for correctness** because codec prefill
  exceeds the 32k default (`qwen3_tts.yaml:6-10`). Do not "simplify" either.

### 5.5 IndexTTS 2.5 — the bonus listening folder, box: 20 min, not 90

Not a candidate (§3.3), but it is the emotion leader and it costs almost
nothing, because it is the same venv and the same endpoint. **Do this only after
both picks have their rows**, and stop at 20 minutes.

```bash
uv pip install --python /home/ryan/venvs/vllm-omni/bin/python \
    'vllm-omni[indextts2]==0.28.0'
```

**This is the step most likely to fail.** The extra adds `fugashi`,
`unidic-lite` and, on Linux, **`WeTextProcessing`** → `pynini`, which
**publishes no aarch64 wheels** (https://pypi.org/pypi/pynini/json — every wheel
is `manylinux_2_27/2_28_x86_64`) and must build against OpenFst from source. If
it fails:

- the metadata itself shows the intended escape — `wetext>=0.0.9` is the
  **`sys_platform != "linux"`** branch of the same dependency (LOCAL METADATA,
  §2.4) and is a pure-Python wheel. Installing `wetext` and skipping
  `WeTextProcessing` is the pragmatic move;
- or skip the extra entirely: `pynini` is there for **Chinese/Japanese text
  normalisation**, and this bake-off is English. "Installed without
  `[indextts2]` extras; CJK normalisation unavailable" is a perfectly good
  recorded result;
- record the verbatim compiler error either way. **Do not spend more than 20
  minutes here** — it is a bonus row, not a candidate.

```bash
DIFFUSION_ATTENTION_BACKEND=sdpa \
/home/ryan/venvs/vllm-omni/bin/vllm serve \
  IndexTeam/IndexTTS-2.5 --revision c39ce5ba981572cb187443877ff559dfb246ce63 \
  --omni --port 8094 --trust-remote-code \
  --stage-overrides '{"0":{"gpu_memory_utilization":0.10},
                      "1":{"gpu_memory_utilization":0.08}}'
```

(5.49 GB; `IndexTeam/IndexTTS-2` revision
`740dcaff396282ffb241903d150ac011cd4b1ede` is 5.90 GB if 2.5 misbehaves. The
shipped default is 0.4 + 0.4 = 0.8 of the box, four times what is free — both
must come down.)

Render the **15 emotive manifest items only**, using `emo_text` + `emo_alpha`,
and put them in `bench/05/listen/indextts2-bonus/` clearly labelled as a
non-streaming reference point. **Its first-audio number must not go in the
candidate table** — it is not competing on that axis and presenting it as if it
were would mislead.

One API gotcha: **for IndexTTS-2.5, `use_emo_text=True` requires the model to
have been constructed with `use_qwen_emo=True`, or it raises `RuntimeError`**
(this is a 2.5-only constraint; IndexTTS-2 has no such requirement). If the
vLLM-Omni adapter does not expose that, fall back to `emo_vector` (§6) and
record which mechanism was used.

Other things to watch if it does run: Stage 1 sets CUDA-graph `hf_overrides`
(`indextts2.yaml:64-71` — `s2mel_vocoder_cuda_graph`, `s2mel_dit_cuda_graph`,
capture and compile shapes); `enforce_eager` is the fallback. And
`bigvgan_cuda_graph.py` is in the model directory — the native BigVGAN JIT-builds
custom CUDA activation kernels, with `use_cuda_kernel=False` as the documented
torch fallback. If a JIT compile starts at load time, that is the time box
going; abandon and record.

---

## 6. Emotion control: mapping the Fish tag set to each engine

The source vocabulary is RRRobot's, and it is **free-form English text inside
square brackets prepended to the utterance** (`streaming_tts.py:151-174`), not a
closed enum. The brief's eight manifest tags are the row headings. "Pause" is
listed for completeness but note §2.1: RRRobot does not implement pause as a
Fish tag at all — it is adapter-side silence
(`streaming_tts.py:95-96,131-144`), so **it is free on every engine and should
not count against any of them**.

**The IndexTTS 2 `emo_vector` order is documented and is worth writing down
once**, because it is the only fully parametric emotion space in the task —
NET, the index-tts README: *"an 8-float list specifying the intensity of each
emotion, in the order `[happy, angry, sad, afraid, disgusted, melancholic,
surprised, calm]`"*. LOCAL, the vLLM-Omni validator constrains it further:
8 finite numbers, each **in `[0, 1.2]`** (`tts_adapters/indextts2.py:180-188`).
Note the upstream README documents `emo_alpha` as `0.0 – 1.0`; the vLLM-Omni
validator only requires "a finite number" (`:190-193`). Use the README range.

| Fish tag (manifest) | Fish s2-pro (baseline) | Kokoro (floor) | CosyVoice 3 (PICK A) | Qwen3-TTS (PICK B) | IndexTTS 2.5 (bonus, §5.5) |
|---|---|---|---|---|---|
| joy | `[happy]` / `[super happy]` | **none, strip** | instruct: "speak happily, warm and bright" | `instructions`: "speak happily, warm and bright" | `emo_vector[0]` (happy); or `emo_text="happy"` |
| sadness | `[sad]` / `[very sad]` | **none, strip** | instruct: "speak sadly, subdued" | same instruct text | `emo_vector[2]` (sad), or `[5]` melancholic for the subtle register |
| surprise | `[surprised]` / `[shocked]` | **none, strip** | instruct: "sound surprised" | same | `emo_vector[6]` (surprised) |
| whisper | `[whisper]` (documented tag) | **none, strip** | instruct: "whisper softly" | `instructions`: "whisper softly" | **not in the 8 dims** — whisper is a phonation mode, not an emotion. `emo_text="whispering"` or a whispered `emo_audio` clip are the only routes; expect this one to be weak and record it |
| laugh | `[laughing]` (also `[chuckle]`) | **none, strip** | inline **`[laughter]`** — a *native* CosyVoice marker, not an instruct string | `instructions`: "laughing" | `emo_text="laughing"`; a laughing `emo_audio` clip is stronger |
| sigh | `[sigh]` (also `[exhale]`) | **none, strip** | inline **`[breath]`**, the nearest native marker | `instructions`: "sighing, weary" | `emo_text="sighing"`; `emo_audio` |
| pause (mid-sentence) | `[pause]` / `[short pause]` **and** adapter-side silence — render both (§2.1) | adapter-side silence only | adapter-side silence | adapter-side silence | adapter-side silence |
| excited | `[excited]` / `[excited tone]` | **none, strip** | instruct: "excited, energetic" | same | `emo_text="excited"` + high `emo_alpha` |
| *register* (dramatic vs subtle) | two distinct tag strings per emotion (`streaming_tts.py:151-163`) | n/a | two instruct phrasings | two instruct phrasings | **`emo_alpha` — one scalar, the cleanest mechanism of the five** |
| **anger** (not in the manifest 8, but in RRRobot's 11) | `[angry]` / `[very angry]` | **none, strip** | instruct | instruct | `emo_vector[1]` |

Rules for the adapters, so the mapping is reproducible:

1. **Kokoro: strip every tag** and record "none, strip". The tag-stripped text is
   already in the manifest beside each emotive item, so Kokoro consumes that form
   directly. Kokoro's folder therefore measures *voice quality only* — say so in
   `INDEX.md` so Ryan is not ranking Kokoro on a criterion it was never offered.
2. **CosyVoice 3: use the native inline markers where they exist**
   (`[laughter]`, `[breath]`) and an instruct string otherwise. The instruct text
   goes in `inference_instruct2`-style form, terminated by `<|endofprompt|>` on
   the native API; through vLLM-Omni it goes in `instructions`. **The exhaustive
   native marker list is at `cosyvoice/tokenizer/tokenizer.py#L280` upstream and
   was NOT read** — check it before assuming a marker exists (UNVERIFIED).
3. **Qwen3-TTS: one `instructions` string per (tag, register) pair**, written
   once in the adapter and printed verbatim into `bench/05/listen/INDEX.md`. Do
   not paraphrase per item — that would make the comparison unreproducible.
4. **IndexTTS 2.5 (bonus): prefer `emo_vector`**, because it is the one
   mechanism no other engine has and it is fully specified above. Fall back to
   `emo_text` + `emo_alpha` if `use_qwen_emo` blocks it (§5.5).
5. **One string per (tag, register) pair, for every engine, chosen once.** The
   temptation is to hand-tune each of the 15 emotive items per engine; that
   produces a nicer listening set and a worthless comparison.
6. **Every engine that speaks a tag aloud is a failure to record**, not a bug to
   fix — Part A item 5 already asks for the "tags spoken aloud" column, and the
   round-trip WER instrument will surface it. Note the manifest generator must
   **not** emit angle-bracket tokens: vLLM-Omni's Fish validator rejects every
   `<|...|>` except `<|speaker:N|>` (§2.1).

---

## 7. Risks, ranked

1. **§2.5, the FA3 kernel gap on sm_121.** Highest-value finding in this note.
   `fa3-fwd==0.0.3` is a *required* dep of vllm-omni 0.28.0, ships aarch64, and
   contains sm_80/sm_90a SASS with **no PTX**. Both picks route their second
   stage through the diffusion attention path that imports it. Mitigation is
   in-tree and one environment variable: `DIFFUSION_ATTENTION_BACKEND=sdpa`.
   Boot once without it to get the failure on the record, then set it.
2. **Memory.** Every shipped deploy YAML in the tree assumes it owns the GPU:
   Fish 0.60+0.10, CosyVoice 3 0.40+0.20, IndexTTS 2 0.40+0.40. **~38 GiB of
   121.6 is free.** Every one of those numbers must come down before the first
   boot, and the brief's fallback (Tier A to 0.45, recorded both ways) is the
   last resort, not the first move.
3. **`pynini` is the engine most likely to blow a time box** — and the picks
   were chosen partly to avoid it. It has **no aarch64 wheels at all**
   (https://pypi.org/pypi/pynini/json) and must build against OpenFst from
   source. It reaches this task only through `vllm-omni[indextts2]`, which is
   why IndexTTS 2.5 is a **20-minute bonus (§5.5), not a 90-minute candidate**.
   Neither pick touches it. It is also, independently, the blocker on MegaTTS 3
   and on native IndexTTS 2.
4. **The `fish-speech` PyPI package will wreck the vLLM-Omni venv if installed
   normally** (§5.2): PyPI has only v0.1.0 from 2025-07-07 with
   `numpy<=1.26.4`, `pydantic==2.9.2`, and the repo's `main` pins
   `torch==2.8.0`. `--no-deps` is mandatory. This is on the **baseline**, so it
   is the highest-consequence install step in the task.
5. **A second kernel hazard on the baseline**: Fish's Triton decode-only kvcache
   fast path is on by default and is unproven on sm_121. Check
   `fish_kvcache_attn.is_available()` before timing; `VLLM_OMNI_FISH_KVCACHE_ATTN=0`
   is the escape hatch (§5.2 item 7).
6. **The Fish KV-profiler pathology** (§2.1) may recur for a different reason on
   unified memory. `--kv-cache-memory-bytes` is packed as a hypothesis.
7. **CosyVoice 3's own YAML warns this GPU class is the failure case** — its
   defaults are H100-tuned and regressed streaming continuity to ~78% on the
   slower H20-3e (§5.3). Start at `max_num_seqs: 4`, and treat the underrun
   column as the primary signal, not an afterthought.
8. **Licence.** Fish weights **and code** are both under the Fish Audio Research
   License (§2.6), whose definition of Commercial Purpose explicitly includes
   *"Your business's or organization's internal operations"*. Several
   passed-over engines are similar (Higgs v3 research licence, XTTS-v2 CPML,
   F5-TTS weights CC-BY-NC, Spark-TTS CC-BY-NC-SA, IndexTTS bilibili custom).
   **Both picks are apache-2.0**, which is a real point in their favour and was
   a tiebreaker. The bake-off is a measurement, not a deployment, so this does
   not block Part C — but the results table must carry the licence column,
   because it constrains what can ever go into `deploy/`.
9. **Corrections to my own priors, recorded so they are not re-inherited.** I
   expected Zonos to be the time-box killer (`mamba-ssm`); it is not — mamba is
   an optional extra for the hybrid variant only, and Zonos fails for the
   simpler reason that it does not stream. I expected Chatterbox to be the safe
   reserve; it has **no upstream streaming**. I expected Orpheus to fail on
   memory; it fails on `vllm==0.7.3` having no aarch64 wheel. I expected the
   PyTorch Kokoro path to need a system `espeak-ng`; `espeakng-loader` ships an
   aarch64 wheel with espeak bundled.

---

## 8. Box facts this note depends on (LOCAL, 2026-09-05)

| Fact | Command / path |
|---|---|
| 121 GiB total, **38 GiB available** | `free -g` |
| CUDA 13.0.88 | `nvcc --version`; `/usr/local/cuda-13.0` |
| `uv` 0.12.9 aarch64 | `uv --version` |
| system `python3` 3.12.3; venvs on 3.12.14 | `python3 --version` |
| **no `espeak-ng`, `espeak`, `ffmpeg` or `sox`** | `which espeak-ng espeak ffmpeg sox` → empty |
| Tier A venv has **transformers 5.16.1** | `/home/ryan/venvs/vllm/lib/python3.12/site-packages/transformers-5.16.1.dist-info` |
| vLLM-Omni venv has **transformers 5.14.1**, `vllm 0.28.0`, `vllm_omni 0.28.0`, `torch 2.13.0` | `/home/ryan/venvs/vllm-omni/lib/python3.12/site-packages/` |
| `vllm_omni` wheel is `py3-none-any`, installed by `uv` | `vllm_omni-0.28.0.dist-info/{WHEEL,INSTALLER}` |
| `fa3_fwd` wheel is `cp39-abi3-manylinux_2_24_aarch64`, 102,808,480 B | `fa3_fwd-0.0.3.dist-info/WHEEL`; `ls -la fa3_fwd/` |
| `fa3_fwd` SASS = **sm_80 ×12, sm_90a ×86; PTX = none** | `cuobjdump --list-elf` / `--list-ptx` on `fa3_fwd/_C.abi3.so` |
| Kokoro venv has `kokoro_onnx 0.6.1` + `onnxruntime_gpu 1.29.0` | `/home/ryan/venvs/kokoro/lib/python3.12/site-packages/` |

The `kokoro` and `vllm-omni` venvs **already existed** when this note was
written; they were created by another session, not by this scoping pass. No
engine was served, no GPU work was done, and nothing was downloaded.

---

## 9. Open questions for the results file

1. Does stock vLLM-Omni 0.28.0 boot a DiT-decoder TTS model on sm_121 **without**
   `DIFFUSION_ATTENTION_BACKEND=sdpa`? Expected: no, with "no kernel image is
   available for execution on the device". Worth one deliberate boot to confirm,
   because it settles the question for every future omni model on this box.
2. Does Fish's Triton kvcache fast path compile on sm_121?
   `fish_kvcache_attn.is_available()` answers it in one line and the answer is
   not in any document — LOCAL inspection found no compute-capability gating in
   `fish_kvcache_attn.py`, so it will either JIT or fail at first call.
3. What does SDPA cost CosyVoice 3's and Qwen3-TTS's real-time factor versus
   flash attention on a supported GPU? Unknowable here; label the RTF "SDPA".
4. Does the Fish KV pin turn out to be needed on unified memory, and if so for
   what reason? (`CLAUDE.md:39-42` requires this be answered, not assumed.)
5. Is `initial_codec_chunk_frames: 4` audibly worse than 8 on short words, as the
   workstation found? If 4 is clean here, the baseline gets ~190 ms of headroom
   against the 250 ms target that the workstation gave away. And does
   Qwen3-TTS's `1` (≈83 ms) hold up, or does the 1→25 cliff need the ramp?
6. Whether `cosmos-guardrail` fetches anything on first import.
7. Whether vLLM-Omni's Higgs Audio v3 path streams. The shipped
   `higgs_multimodal_qwen3_low_latency.yaml` says `async_chunk: true`; the
   upstream recipe says *"sync-only"*. **Unresolved**, and it matters because if
   the YAML is right, Higgs v3 has the best emotion surface in the field on a
   runtime we already have — worth ten minutes at the end of the task.
8. Whether MOSS-TTS-Realtime has any emotion control. It is the closest miss
   (§4) and this one unverified field is the only thing that kept it out.
9. The exhaustive CosyVoice 3 inline-marker list
   (`cosyvoice/tokenizer/tokenizer.py#L280` upstream, not read) — needed before
   §6's `[laughter]`/`[breath]` mapping can be called complete.

All revision SHAs quoted in this note were pinned from the HF API on 2026-09-05
and are listed with their engines in §1.3, §2.6, §3.2 and §5.4. Re-verify at
download time; if a SHA has moved, record both.

---

## Fifth engine: faster-qwen3-tts (GB10 image)

Appended 2026-09-05 by the fifth-engine agent, after Part C's four rows and
Part D were already recorded. Same convention as the rest of this file: every
claim is marked **NET** (read over the network today), **LOCAL** (read off this
box), or **RUN** (a thing that was actually executed here — new in this
section, because unlike §1–§7 this section does end in a measurement, which
goes to `docs/results/05-tts-bakeoff.md` Part C).

This is **not** a fifth *model*. It is the **same model** the Part C PICK B row
already measured — `Qwen/Qwen3-TTS-12Hz-1.7B-Base` — behind a **different
runtime**: `faster-qwen3-tts` in a prebuilt GB10 container, instead of
vLLM-Omni 0.28.0 in `/home/ryan/venvs/qwen3-tts`. So the row it produces is a
**runtime comparison at fixed weights**, which is the only clean one in this
task, and the reason it is worth a fifth slot at all.

### F.1 The repository (NET, GitHub API, 2026-09-05)

- **Repo**: `mARTin-B78/dgx-spark-faster-qwen3-tts`
  (https://github.com/mARTin-B78/dgx-spark-faster-qwen3-tts), id `1209882310`.
- **Description**: *"Run Faster-Qwen3-TTS on NVIDIA DGX Spark GB10
  (ARM64/SM121/CUDA13) - OpenAI-compatible TTS API with CUDA graph
  acceleration"*.
- **Licence**: **MIT** (`license.spdx_id = "MIT"`; `LICENSE` in the tree). The
  README's last line: *"MIT (same as upstream faster-qwen3-tts)."*
- **Default branch** `main`; created 2026-04-13, **pushed 2026-08-26**,
  22 stars, 2 forks, 0 open issues, language Python, not archived.
- **Topics**: `arm64`, `cuda`, `dgx-spark`, `nvidia`, `openwebui`, `qwen3-tts`,
  `tts`.
- **Latest changelog entry: `v6.10 — 2026-08-18`**, "Fix: Long Text No Longer
  Truncated Mid-Sentence".
- **Provenance the author gives**: the four-backend layout comes from an NVIDIA
  Developer Forum playbook thread, cited in the README's Credits and by the
  coordinator for this task:
  **https://forums.developer.nvidia.com/t/three-times-voiceclone-voicedesign-customvoice-faster-qwen3-tts-for-nvidia-dgx-spark-gb10/370530**
  (topic 370530, May 2026).
- The whole tree is 15 files: `README.md` (27 065 B), `Dockerfile`, `CLAUDE.md`,
  `DOCKERHUB_STREAMING.md`, `patches/openai_server.patch` (18 925 B),
  `docker/docker-compose{,.simple}.yml`, seven `config/*.py|json`, two sample
  speaker MP3s. **No model weights and no server source** — see F.4.

### F.2 The upstream runtime it wraps (NET)

- **Upstream**: `andimarafioti/faster-qwen3-tts`
  (https://github.com/andimarafioti/faster-qwen3-tts), *"Real-time
  text-to-speech with Qwen3-TTS"*, **MIT**, 1 339 stars, created 2026-02-16,
  pushed **2026-08-25**, `main` at
  **`e2a215f61984c0e72a242f8dd72333338e7672f4`** ("Merge pull request #137 from
  andimarafioti/release/0.4.0", 2026-08-25T13:44:09Z), i.e. **release 0.4.0**.
- The image does **not** pin it. `Dockerfile:22-25`:
  `ARG FASTER_QWEN3_TTS_REF=main` then
  `git clone --depth 1 --branch ${FASTER_QWEN3_TTS_REF} https://github.com/andimarafioti/faster-qwen3-tts.git /app`.
  **So the upstream commit inside any given image is whatever `main` was on the
  day that image was built, and is not recorded anywhere in the repo.** It is
  recoverable only from the image itself (`git -C /app rev-parse HEAD`), which
  is why this task reads it out of the container and records it — see the
  results file.
- What the packaging adds, per the README's "What this solves": torchaudio
  ARM64 wheels *"resolved by using PyTorch's `cu130` wheel index"*; Flash
  Attention on SM 121 *"avoided; faster-qwen3-tts uses CUDA graphs instead"*;
  *"CUDA graph capture — configured for low-latency Qwen3-TTS inference"*; and
  the OpenAI-compatible surface. Note this is the **opposite** trade to §2.5 of
  this file: vLLM-Omni's hazard was a missing FA3 kernel for sm_121, and this
  runtime's answer is to have no flash-attention path at all.
- `Dockerfile` base is `nvidia/cuda:13.0.2-base-ubuntu24.04`, Python 3.12 in a
  venv at `/opt/venv`, `pip install torch torchvision torchaudio --index-url
  https://download.pytorch.org/whl/cu130`, then `pip install -e ".[demo]"` and
  `pydub soundfile uvicorn fastapi qwen-asr`. `apt` brings `ffmpeg git curl sox
  libsox-fmt-all` **inside the container** — which is how this engine gets the
  `speed` parameter this box otherwise cannot do (§F.6); it does not put
  `ffmpeg` on the host.

### F.3 The image, its tags and their digests (NET, `docker manifest inspect`)

```bash
sg docker -c "docker manifest inspect --verbose martinb78/faster-qwen3-tts-dgx-spark:latest-streaming"
```

| tag | digest | platform | layers | compressed |
|---|---|---|---|---|
| **`:latest`** | `sha256:0438723a00ff1968c045446ac371b8de8285291c0f2baed659c56b2b3a1316ed` | **`linux/arm64`** | 15 | 3 874 929 111 B = **3.61 GiB** |
| **`:latest-streaming`** | **`sha256:0438723a…1316ed`** — *the same digest* | `linux/arm64` | 15 | 3.61 GiB |
| `:v6` / `:v6-streaming` | `sha256:d3418b628dd1023bda7f783a00b61b28a41aa125739887d7b3c3e7dd7846eaaf` | `linux/arm64` | 15 | 3.51 GiB |
| `:streaming` (pre-v6) | `sha256:c571685e622be2d235188c6a05b16f274a83441ecd891cd7baa7e939ecfbe6eb` | `linux/arm64` | 13 | 3.48 GiB |

Three facts worth having written down:

1. **`:latest` and `:latest-streaming` are byte-identical.** The README says so
   — *"Both tags point to the same image — the `-streaming` suffix is a
   semantic convention so compose files and version pins are unambiguous"* —
   and the digests confirm it. **There is no separate streaming build.** The
   streaming service is the *same binary started on the same port* with the
   same `run_server.py`; what differs in `docker-compose.yml` is only
   `--max-seq-len 4096` instead of `2048`. Whatever streaming behaviour exists
   is in the one image, and the VoiceClone port `8020` and the streaming port
   `8023` run the *same* `/v1/audio/speech` handler. (This settles the
   coordinator's question (2) at the level of the artefact: there is no
   variant that could carry the v5 fix on one port and not the other.)
2. **Single-platform manifest, `linux/arm64`.** Not a manifest list — there is
   no amd64 image. Correct for this box and it means a pull cannot silently
   land the wrong architecture.
3. **`:latest` is *not* v6.10.** Docker Hub's tag list (NET,
   `hub.docker.com/v2/repositories/martinb78/faster-qwen3-tts-dgx-spark/tags`,
   15 tags) has **`:latest` last pushed 2026-06-26T09:36:20Z** and it is the
   newest tag in the repository. The README's changelog runs to **v6.10,
   2026-08-18**. The published tags stop at `v6.6` plus `latest`; **`v6.7`
   (2026-06-26) is the newest version whose code can be inside `:latest`, and
   `v6.8`, `v6.9` and `v6.10` have never been published as an image.** The
   README's own table claiming *"`:latest` / `:v6`"* are aliases is also wrong
   on the digests (`0438723a…` vs `d3418b62…`).

   **This matters for emotion control.** Per-request `instruct` on the
   *VoiceClone* server is the **v6.9** feature (2026-07-29): *"The clone server
   previously read `instruct` only from `voices.json`, so a character could have
   one fixed delivery for an entire book. `SpeechRequest` now accepts
   `instruct`."* If `:latest` predates it, the streaming clone endpoint has
   **no per-request emotion control at all** and the tag map must be recorded
   as stripped. The repo's `patches/openai_server.patch` is applied at **image
   build time** into `/app/examples/openai_server.py`, so a current checkout
   does **not** update a pulled image. This is a hypothesis to settle by
   reading the file out of the pulled container, not by trusting the README —
   and the result is recorded in `docs/results/05-tts-bakeoff.md` Part C.

### F.4 Where the model comes from: mounted, not baked, not downloaded

**The image contains no Qwen3-TTS weights.** Every documented invocation binds
them from the host:

```
-v /path/to/Qwen3-TTS-12Hz-1.7B-Base:/models/Qwen3-TTS:ro
```

and the server is started with `--model /models/Qwen3-TTS`. The README's own
setup step is `huggingface-cli download Qwen/Qwen3-TTS-12Hz-1.7B-Base
--local-dir ...` — i.e. **the user fetches the weights; the container never
does.** `HF_TOKEN` is passed through in `docker-compose.yml` and `.env.example`
only *"if the model requires authentication"*; `Qwen/Qwen3-TTS-12Hz-1.7B-Base`
is not gated (§5.4), so nothing is fetched at start.

**The one exception**, and it is lazy: `Qwen/Qwen3-ForcedAligner-0.6B` is
downloaded on first use *only* for `response_format: "zip"` (word-level
timestamps, v6.7 — `patches/openai_server.patch`, `_get_aligner()`). This task
never asks for `zip`, so that path is never taken; if it were, it would be an
unpinned network fetch at request time and would be recorded as one.

**Revision.** The weights this box already has are the ones Part C pinned
(LOCAL, `bench/05/engines/qwen3_tts/BUILD.md` §, and on disk):

| repo | revision | on disk |
|---|---|---|
| `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | **`fd4b254389122332181a7c3db7f27e918eec64e3`** | `~/.cache/huggingface/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b2543…/`, 4.3 GiB |

So the fifth engine runs **the identical safetensors** the PICK B row ran
(`model.safetensors` blob `38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`).
No new download, no new revision, and the runtime is the only variable. The
HF cache is mounted **read-only** into the container; the snapshot directory's
entries are relative symlinks into `../../blobs`, so the whole
`~/.cache/huggingface` tree is bound at the same path for them to resolve.

Note the container does **not** want the separate `Qwen/Qwen3-TTS-Tokenizer-12Hz`
repo the vLLM-Omni path needed: the Base snapshot carries `speech_tokenizer/`
inside it, which is what `FasterQwen3TTS.from_pretrained()` reads.

### F.5 Ports and the API

Four backends, one image, distinguished only by which `config/run_*_server.py`
and which model directory the command line names (README, `docker/docker-compose.yml`):

| backend | container port | host port (author's compose) | voice source |
|---|---|---|---|
| VoiceClone | 8000 | 8020 | reference audio + transcript |
| VoiceDesign | 8000 | 8021 | text prompt describes the voice |
| CustomVoice | 8000 | 8022 | model's built-in speakers |
| **Streaming VoiceClone** | **8000** | **8023** | same voices as 8020, *"but streams WAV chunks while generating"* |

**Everything listens on container port 8000; the host port is the only
difference.** This task maps the streaming backend to **host `:8013`** (the
brief's port), leaving `:8010`–`:8012` for the Part C/D engines.

**The contract is OpenAI `/v1/audio/speech`.** Endpoints, from the README table
and confirmed against `config/run_server.py`:

| endpoint | method | source |
|---|---|---|
| `/health` | GET | upstream |
| `/v1/audio/speech` | POST | upstream + patch |
| `/v1/models`, `/v1/audio/voices`, `/v1/audio/models` | GET | `run_server.py` (OpenWebUI discovery) |
| `/speakers` | GET | `run_server.py` (SillyTavern) |
| **`POST /voice-seed`** | POST | `run_server.py` — writes `seed` into `voices.json` |
| **`GET /seed-samples/{voice}`**, `GET /seed-sample/{voice}/{seed}` | GET | `run_server.py` — audition helpers |

Request fields (README "Speech request fields", cross-checked against the
patch's `SpeechRequest`): `model` (default `tts-1`, ignored), `input`
(required), `voice`, `response_format` (`wav` | `pcm` | `mp3` | `zip`),
`speed` (float, *"Scales audio tempo via ffmpeg"*), `language`, `instruct`
(*"Per-line delivery direction. Appended to the voice's own `instruct`, never
replacing it"* — the v6.9 feature, see F.3), `max_new_tokens`.

**The streaming format is raw, not SSE, not chunked JSON.** The patch's
`create_speech` returns a `StreamingResponse`: for `wav` it yields
`_wav_header(SAMPLE_RATE)` *"stream with unknown data length"* and then raw
PCM16 bytes as each codec chunk is decoded; for `pcm` it yields the PCM with
no header at all. The README states it plainly: *"WAV and PCM are streamed as
audio is generated. MP3 is encoded after generation and returned as a complete
response."* **`response_format: "pcm"` is therefore the adapter's format** — a
continuous PCM16 mono 24 kHz octet stream over HTTP, exactly the shape
`adapters/qwen3_tts.py` already reads, and with the same odd-byte hazard
(a socket read is not a sample boundary; see `README-adapters.md` and the
carry-byte fix in `adapters/qwen3_tts.py:_stream_one`).

`SAMPLE_RATE = 24000` (patch, `# updated once the model loads`), the same
native rate as the vLLM-Omni path, so **no resampling anywhere** — which the
"no ffmpeg on this box" rule requires.

Chunk size is **`voice_cfg.get("chunk_size", 12)`** codec frames — a *per-voice*
field in `voices.json`, not a request field. At the 12.5 Hz codec this box
measured (`engines/qwen3_tts/BUILD.md`: the tokeniser's hop is 1920 samples at
24 kHz, so **80.0 ms per frame**, not 83), `chunk_size=12` is **960 ms of audio
per chunk** — an order of magnitude coarser than the vLLM-Omni path's
`initial_codec_chunk_frames: 1` (80 ms) and about three times its measured
317 ms p50. The v2 changelog says *"Reduce latency: CUDA warmup, chunk_size=4,
max-seq-len 2048"*, but the shipped default in the patched source is 12. **This
task uses the shipped default and records the granularity it produces.**

### F.6 How cloning is supplied

Not per request. **A voice is a named entry in `voices.json`**, and the request
names the voice. From `DOCKERHUB_STREAMING.md`:

```json
{ "william": { "ref_audio": "/voices/william.wav",
               "ref_text": "The quick brown fox jumps over the lazy dog.",
               "language": "English",
               "temperature": 0.75, "top_k": 40, "top_p": 0.85 } }
```

- `ref_audio` + `ref_text` are exactly the pair `adapters/qwen3_tts.py` sends
  per request; here they are configuration, and `/config` is mounted **rw**.
- The author's convention is `config/speakers/EN_F_Name.wav` plus
  `EN_F_Name.reference.txt`, and `config/generate_voices.py` (run in a 10 s
  loop by the compose command) rebuilds `voices.json` from that directory; the
  server hot-reloads it (`resolve_voice()` re-reads on mtime change). This task
  writes `voices.json` directly instead, because there is exactly one voice and
  the generator's job is only to discover files.
- **Reference length**: README, *"Reference audio should be **5-15 seconds**
  long. Longer files can slow inference and reduce cloning quality."* The
  coordinator's forum note narrows it to **8–12 s neutral**. `ref/voice.wav` is
  **9.68 s**, 24 kHz mono — inside both.
- **Sampling defaults**: `temperature` **0.8**, `top_k` **50**, `top_p` **0.9**
  (patch: `voice_cfg.get("temperature", 0.8)`, `("top_k", 50)`, `("top_p", 0.9)`;
  `DOCKERHUB_STREAMING.md` states the same triple). The coordinator adds
  `repetition_penalty` **1.05** and notes `top_p` 0.85 / `temperature` 0.65–0.75
  as the documented consistency settings. **This task uses the defaults
  unchanged and records them** — the brief puts tuning out of scope, and
  0.8/50/0.9 is also the fair comparison against the vLLM-Omni path, whose
  deploy YAML uses `temperature: 0.9`, `top_k: 50`, `repetition_penalty: 1.05`
  (`runs/drift/qwen3_tts/README.md` §1).
- **Cached speaker embeddings** — the README's claim, verbatim: *"the server
  will automatically do the heavy lifting to extract the voice's acoustic
  fingerprint (a "speaker embedding") and save it as a `.pt` file in the
  `config/speakers/` directory … when the server starts up, it automatically
  precomputes missing `.pt` files in the background, so your first API requests
  will be lightning fast. Future requests will instantly load this `.pt` file
  instead of re-analyzing the audio, which dramatically speeds up Time To First
  Audio (TTFA)."* And: *"**Note:** The generation of the `.pt` embedding is
  completely deterministic. Running the extraction process twice on the same
  reference `.wav` and `.txt` will yield the exact same fingerprint, so the
  resulting voice will not vary between regenerations."* The mechanism is
  `_load_voice_clone_prompt()` in the patch: `torch.load` the `.pt` if present,
  else `create_voice_clone_prompt(ref_audio, [ref_text])` →
  `_prompt_items_to_voice_clone_prompt()` → `torch.save` to
  `/config/speakers/<voice>.pt`. v6.9 notes the `.pt` is a **full ICL prompt**
  (reference codec tokens + transcript), not an x-vector — *"Qwen3-TTS follows
  instructions reliably only in ICL mode, not with x-vector-only cloning."*
  v6.8 records the failure mode: a stale `.pt` whose audio tokens no longer
  match its transcript makes *"generation ignore the requested text and emit
  unrelated filler"* — so the `.pt` for this task is generated fresh against
  `ref/voice.wav` + `ref/voice.txt` and never reused across a reference change.

### F.7 How the seed is set per voice — the point of the fifth row

This is the claim that makes the engine interesting here, because
`runs/drift/qwen3_tts/README.md` recorded that the vLLM-Omni path's per-request
`seed` field did **not** produce identical renders on this box.

The README's claim, verbatim: *"**VoiceClone is deterministic.** Every request
seeds the RNG — from `seed` in `voices.json`, or a stable hash of the voice name
when none is set — and the `.pt` prompt is a frozen recording of one specific
reference. The same text yields the same audio across restarts."* Against it,
in the same section: *"**VoiceDesign has no seed.** `generate_voice_design()`
accepts none, so a designed voice's identity is re-sampled from its prompt on
every call."*

The mechanism, from `patches/openai_server.patch`:

```python
def _voice_seed(voice_name: str) -> int:
    """Return a stable per-voice seed derived from the voice name."""
    return int(hashlib.md5(voice_name.encode()).hexdigest(), 16) % (2 ** 31)

def _seed_rng(seed: int) -> None:
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
```

called once per request, immediately before generation, in **both** the
streaming and the MP3 paths:

```python
_seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))
```

Three consequences that decide how the drift test in this task is run:

1. **The seed is per *voice*, not per request.** There is no `seed` field on
   `SpeechRequest`. To change the seed you change `voices.json` — by editing
   the file (the server hot-reloads on mtime) or by `POST /voice-seed`
   `{"voice": ..., "seed": N}`, which `run_server.py` implements by rewriting
   `voices.json` under a lock. **So "same seed three times" is three requests
   with the file unchanged, and "a different seed" is one `POST /voice-seed`
   between renders.** That is the mechanism this task exercises and records.
2. **There is no such thing as an unseeded request here.** With no `seed` key,
   the seed is `md5(voice_name) mod 2^31` — deterministic and stable across
   restarts. That is a real difference from the vLLM-Omni path, where omitting
   `seed` leaves the sampler free-running.
3. **It seeds the global torch RNG under `_model_lock`,** which is held for the
   whole generation, so concurrent requests cannot interleave and disturb each
   other's stream. It also means throughput is one request at a time — fine for
   this harness, which feeds sentences strictly in order anyway.

Two caveats that must not be lost when reading the result: `torch.manual_seed`
fixes the *sampler*, not the kernels — non-deterministic reductions, cuDNN
autotuning or CUDA-graph replay can still move bits — and, per F.3, **the
`_seed_rng` call may or may not be inside the pulled `:latest` image**; the
seed code arrived in the same patch file as the v5 `non_streaming_mode` fix
(2026-05-30, before the 2026-06-26 push), so it is expected present, but it is
read out of the container and confirmed rather than assumed.

### F.8 Memory, as documented

- README, "Performance and memory notes", verbatim: *"The 1.7B Qwen3-TTS models
  use about 6 GB of GPU memory each in bfloat16."* And: *"The forum playbook
  shows the four API containers running together on DGX Spark with low visible
  memory pressure, but exact usage depends on model size, sequence length, and
  warmup state."*
- The coordinator's forum figure is **~2.1 GiB for VoiceClone 1.7B** — which is
  a *third* of the README's own 6 GB and a *seventh* of the **15.32 GiB** the
  vLLM-Omni PICK B row measured on this box (`runs/TABLE.md`). Both are
  recorded; the measurement is the arbiter and goes in the results file.
- `--max-seq-len` is the other memory knob and it is **reserved VRAM for the
  life of the container**: v6.10, *"The CUDA graph static cache sized by
  `--max-seq-len` is reserved VRAM for the life of the container, whether or not
  any request needs it."* The author's compose gives the streaming backend
  **4096** (VoiceClone gets 2048). This task uses the author's streaming value,
  4096, unchanged.
- No `--memory` cap is suggested anywhere in the README, the compose files or
  `DOCKERHUB_STREAMING.md`; the only resource directive is the GPU reservation.
  So none is imposed here beyond recording `free -h` and the per-process
  footprint.
- CUDA-graph warmup is explicit and matters for the "time to ready" number:
  `run_server.py`'s `lifespan` runs `_do_warmup()` — *"Run one short generation
  to compile CUDA graphs before serving requests"* — synchronously before the
  app serves, then kicks `_precompute_all_embeddings()` into the background.
  README: *"The first request after container startup can be slower because
  CUDA graph capture runs once during warmup."* `run_server.py`'s own docstring
  puts the penalty at *"the 7-8s graph-compilation penalty"*.

### F.9 What this section does not claim

Nothing in F.1–F.8 is a measurement of this box. It is the README, the
Dockerfile, the compose files, the patch and the two config scripts, read on
2026-09-05, plus the digests the registry returned. **In particular the
per-request `instruct` support, the upstream commit inside the image, the seed
determinism and the memory footprint are all open questions at the end of this
section**, deliberately — they are settled by running it, and the answers are
in `docs/results/05-tts-bakeoff.md` Part C, "Fifth engine: faster-qwen3-tts".
