# faster-qwen3-tts, built locally — task 06 Part B build and serve record

Box `gx10-1` (DGX Spark, GB10 **sm_121**, arm64, Ubuntu 24.04, kernel 6.17,
driver 580.173.02, CUDA 13.0.88), **2026-09-05**. Brief:
`docs/tasks/06-tts-two-experiments.md` Part B. Scoping for the engine:
`bench/05/scoping.md` §"Fifth engine: faster-qwen3-tts (GB10 image)". Task 05's
row on the *published* image: `bench/05/engines/qwen3_tts_fq/BUILD.md` and
`bench/05/runs/TABLE.md` column 5.

**No sudo, no system Python for anything but the stdlib-only harness, no
`nvidia-ctk runtime configure`.** GPU comes in over CDI
(`--device nvidia.com/gpu=all`). Tier A (`:8000`, PID 4086353, `gmu 0.45`) and
Tier B (`:8004`, PID 1176880, `gmu 0.20`) were up, `/health` 200, and were
never signalled. Nothing under `bench/05/` was modified.

**This is the same weights again.** `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b254389122332181a7c3db7f27e918eec64e3`, the snapshot already in
`~/.cache/huggingface`, blob
`38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`. **Nothing
was downloaded from Hugging Face for this engine.** What changed against task
05's fifth column is the *packaging build* and two settings.

---

## 1. The packaging repo, at the commit that was built

```bash
git clone https://github.com/mARTin-B78/dgx-spark-faster-qwen3-tts \
    /home/ryan/build/dgx-spark-faster-qwen3-tts
```

| | |
|---|---|
| commit (HEAD of `main` at clone time) | **`4eafdc338bc4b5f9115d87edddc79060862bf5ef`** |
| date | **2026-08-26T13:33:35+02:00** |
| subject | `docs: add agent instructions (CLAUDE.md)` |
| newest changelog entry in that tree | **v6.10 — 2026-08-18**, "Fix: Long Text No Longer Truncated Mid-Sentence" |
| licence | MIT |

**≥ v6.9, which is the point of building at all.** The changelog entry the
brief depends on, verbatim from `README.md` §Changelog:

> ### v6.9 — 2026-07-29
> **Feature: Per-Line Emotional Direction on Cloned Voices**
> - **Request-Level `instruct` for VoiceClone:** The clone server previously
>   read `instruct` only from `voices.json`, so a character could have one
>   fixed delivery for an entire book. `SpeechRequest` now accepts `instruct`,
>   applied to both the streaming and non-streaming paths.
> - **Identity-First Merging:** A per-request `instruct` is appended to the
>   voice's own description rather than replacing it, so directing one line's
>   emotion cannot re-roll the character.

And the changelog line the `chunk_size` setting cites, verbatim:

> ### v2 — earlier
> - Reduce latency: CUDA warmup, chunk_size=4, max-seq-len 2048.

**`patches/openai_server.patch` in this checkout is byte-identical to the copy
task 05 kept** (`bench/05/engines/qwen3_tts_fq/upstream/openai_server.patch`,
sha256 `32b76f29554fd8c1ca257bee8b3cd62887634b0f4cb11f96296aa17be3ba4971`), and
so is `config/run_server.py` (sha256
`16a6c710481ab1bd4daefe2f194fcaee0ee839b72ea6740fed98e87f2c497610`). **The repo
already had the v6.9 `instruct` field when task 05 ran; what task 05 lacked was
an image built from it.** The patch is applied at image build time, so a
current checkout does not update a pulled image — which is exactly the gap this
task closes. `upstream/` beside this file keeps the Dockerfile, README,
compose file, patch and CLAUDE.md as read.

## 2. The Dockerfile, and what an unpinned clone landed on

The Dockerfile does **not** pin upstream (`Dockerfile:22-25`):

```dockerfile
ARG FASTER_QWEN3_TTS_REF=main
RUN git clone --depth 1 --branch ${FASTER_QWEN3_TTS_REF} \
    https://github.com/andimarafioti/faster-qwen3-tts.git /app
```

so the upstream commit in the image is whatever `main` was at build time and is
recorded nowhere in the repo. Read back out of the image
(`logs/image-inspect.log`):

| | task 05, published `:latest-streaming` | **here, built 2026-09-05** |
|---|---|---|
| `git -C /app rev-parse HEAD` | `7cdef7e40195108b51a808f2ce5c7d5f3e235a79` (2026-04-22) | **`e2a215f61984c0e72a242f8dd72333338e7672f4`** ("Merge pull request #137 from andimarafioti/release/0.4.0", **2026-08-25T15:44:09+02:00**) |
| `faster-qwen3-tts` version | 0.2.6 | **0.4.0** |
| `/app/examples/openai_server.py` | sha256 `92a0decb5804…`, 538 lines | sha256 **`92f9208138d47950578a6435a8edd4c97f1586c763bb23122e1b12b68cf9a8ae`**, **622 lines** |
| torch / torchaudio / torchvision | 2.12.1 / 2.11.0 / 0.27.1 (+cu130) | **2.14.0 / 2.11.0 / 0.29.0** (+cu130) |
| transformers / tokenizers | 4.57.6 / — | 4.57.6 / 0.22.2 |
| fastapi / uvicorn / numpy / soundfile | 0.138.1 / 0.49.0 / 2.4.4 / 0.14.0 | 0.141.1 / 0.52.4 / 2.5.2 / 0.14.0 |
| python | 3.12.3 | 3.12.3 |

**What the build fetched over the network**, all of it unpinned by the
Dockerfile: the base image `nvidia/cuda:13.0.2-base-ubuntu24.04` @
`sha256:2ab6381d970b211fb93853796dc6707eb8a72575a375c422b17cf4d8b2641701`
(already in the local store, `DONE 0.0s`); 417 Ubuntu `noble` packages
(308 MB) for python3.12, ffmpeg, git, curl, sox; the PyTorch `cu130` wheel
index; `faster-qwen3-tts` `main` (the clone above) and its `[demo]` extras;
and `pydub soundfile uvicorn fastapi qwen-asr` from PyPI. **The `instruct`
field is confirmed in the baked file, not inferred** — see §4.

## 3. The build

```bash
cd /home/ryan/build/dgx-spark-faster-qwen3-tts
sg docker -c "docker build --progress=plain -t faster-qwen3-tts-dgx-spark:local ."
```

| | |
|---|---|
| started / image written | 2026-09-05T21:53:28Z → **21:56:55Z** |
| **wall time** | **207 s** (the eleven steps sum to 216.6 s of reported step time incl. the 11.1 s export) |
| **image id** | **`sha256:a3bb090c7d54828a67c8d470123838a4ff73b27048a3acd64372397072d11456`** |
| tag | `faster-qwen3-tts-dgx-spark:local` |
| **size** | **8 433 016 129 B = 7.85 GiB** (`docker images` prints 8.43 GB; task 05's pulled image was 7.15 GiB on disk) |
| platform | `arm64/linux` |
| full log | `bench/06/logs/build.log` (3 087 lines) |

Per-step: apt 50.2 s, upstream clone 3.6 s, `git apply` 0.1 s, venv 1.5 s,
`pip install torch torchvision torchaudio --index-url .../cu130` **111.0 s**,
`pip install -e ".[demo]"` 24.1 s, `pip install pydub soundfile uvicorn fastapi
qwen-asr` 13.8 s, export 11.1 s.

**The build succeeded. Two non-fatal messages are on the record verbatim.**

`git apply` of the packaging patch, step 6/11 — whitespace only, exit 0:

```
/tmp/openai_server.patch:41: trailing whitespace.
            "Qwen/Qwen3-ForcedAligner-0.6B", 
/tmp/openai_server.patch:42: trailing whitespace.
            dtype=torch.bfloat16, 
/tmp/openai_server.patch:156: trailing whitespace.
    
warning: squelched 11 whitespace errors
warning: 16 lines add whitespace errors.
```

The last pip step, 11/11 — **a real dependency conflict, and it is the one
thing in this build that could have broken the server**:

```
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
qwen-tts-hf 0.1.1.post1 requires transformers<6,>=5.15.1, but you have transformers 4.57.6 which is incompatible.
faster-qwen3-tts 0.4.0 requires huggingface-hub<2.0,>=1.5.0, but you have huggingface-hub 0.36.2 which is incompatible.
faster-qwen3-tts 0.4.0 requires transformers<6,>=5.15.1, but you have transformers 4.57.6 which is incompatible.
Successfully installed DyNet38-2.2 av-18.1.0 blinker-1.9.0 cython-3.3.0 flask-3.1.3 gradio-6.17.3 gradio-client-2.5.0 huggingface_hub-0.36.2 nagisa-0.2.11 qwen-asr-0.0.6 qwen-omni-utils-0.0.9 soynlp-0.0.493 tokenizers-0.22.2 transformers-4.57.6 werkzeug-3.1.8
```

`qwen-asr`, the last package the Dockerfile installs and one the server never
imports, **downgrades `transformers` from 5.16.1 to 4.57.6 and
`huggingface-hub` to 0.36.2**, below what `faster-qwen3-tts` 0.4.0 declares.
This is a latent fault in the Dockerfile's install order, not something this
task introduced, and it is the same `transformers` 4.57.6 the published image
shipped — where it worked, against upstream 0.2.6. Whether it works against
0.4.0 is settled by the boot in §5, not by pip.

### 3.1 A CPU-only import check before anything was served

The dependency conflict above made this worth doing before taking the box's
one TTS slot. No GPU, no model load, no port:

```bash
sg docker -c "docker run --rm --entrypoint /bin/bash faster-qwen3-tts-dgx-spark:local -c '
  cd /app && python -c \"import sys; sys.path.append(/app/examples); import openai_server as s; ...\"'"
```

`logs/import-smoke.log`, verbatim:

```
import OK, no GPU, no model load
SpeechRequest fields: ['model', 'input', 'voice', 'response_format', 'speed', 'instruct']
faster-qwen3-tts 0.4.0 transformers 4.57.6 torch 2.14.0+cu130
```

**`instruct` is on the request model in the built binary.** `transformers`
4.57.6 imports the 0.4.0 package without complaint despite the declared
`>=5.15.1`; the conflict is a metadata constraint, not a broken import.

### 3.2 The image that built but would not boot, and the one that was measured

**The `main`-tracking build boots for four seconds and dies.** Verbatim tail of
`logs/server-boot-fail-upstream0.4.0.log` (container `qwen3-tts-fq2`, image
`sha256:a3bb090c7d54…`, started 22:08:07Z, exit 1):

```
INFO:openai_server:Loaded 1 voice(s) from /config/voices.json
INFO:openai_server:Loading model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b2543… on cuda …
INFO:faster_qwen3_tts.model:Loading Qwen3-TTS model: /hf/hub/…/snapshots/fd4b2543…
`torch_dtype` is deprecated! Use `dtype` instead!
Traceback (most recent call last):
  File "/config/run_server.py", line 212, in <module>
    openai_server.main()
  File "/app/examples/openai_server.py", line 608, in main
    tts_model = FasterQwen3TTS.from_pretrained(
  File "/app/examples/../faster_qwen3_tts/model.py", line 192, in from_pretrained
    base_model = Qwen3TTSModel.from_pretrained(
  File "/opt/venv/lib/python3.12/site-packages/qwen_tts/inference/qwen3_tts_model.py", line 112, in from_pretrained
    model = AutoModel.from_pretrained(pretrained_model_name_or_path, **kwargs)
  File "/opt/venv/lib/python3.12/site-packages/transformers/models/auto/auto_factory.py", line 549, in from_pretrained
    config, kwargs = AutoConfig.from_pretrained(
  File "/opt/venv/lib/python3.12/site-packages/transformers/models/auto/configuration_auto.py", line 1372, in from_pretrained
    return config_class.from_dict(config_dict, **unused_kwargs)
  File "/opt/venv/lib/python3.12/site-packages/transformers/configuration_utils.py", line 808, in from_dict
    config = cls(**config_dict)
  File "/opt/venv/lib/python3.12/site-packages/qwen_tts/core/models/configuration_qwen3_tts.py", line 494, in __init__
    self.talker_config = Qwen3TTSTalkerConfig(**talker_config)
  File "/opt/venv/lib/python3.12/site-packages/qwen_tts/core/models/configuration_qwen3_tts.py", line 445, in __init__
    self.code_predictor_config = Qwen3TTSTalkerCodePredictorConfig(**code_predictor_config)
  File "/opt/venv/lib/python3.12/site-packages/qwen_tts/core/models/configuration_qwen3_tts.py", line 247, in __init__
    self.standardize_rope_params()
  File "/opt/venv/lib/python3.12/site-packages/transformers/configuration_utils.py", line 207, in __getattribute__
    return super().__getattribute__(key)
AttributeError: 'Qwen3TTSTalkerCodePredictorConfig' object has no attribute 'standardize_rope_params'
```

**This is exactly the pip conflict of §3, arriving at run time.** `qwen-asr`,
installed by the Dockerfile's *last* line, pulls `transformers` down to 4.57.6;
`standardize_rope_params()` is a **transformers 5.x** API that the
`qwen-tts-hf` build shipped with upstream 0.4.0 calls unconditionally. The
Dockerfile's install order and its unpinned `--branch main` clone are
incompatible with each other today. **The repo cannot currently build a
working image on its defaults**, and that is a finding about the repo, not
about this box.

**The fix used no file edit — only the Dockerfile's own documented build arg.**
`ARG FASTER_QWEN3_TTS_REF=main` exists precisely to pin upstream, so it was
pinned to the tag whose runtime this box has already proved:

```bash
sg docker -c "docker build --progress=plain \
    --build-arg FASTER_QWEN3_TTS_REF=0.2.6 \
    -t faster-qwen3-tts-dgx-spark:local-u026 ."
```

| | |
|---|---|
| started / image written | 2026-09-05T22:09:03Z → **22:11:06Z**, **131 s** wall, rc 0 |
| **image id** | **`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`** |
| tag | `faster-qwen3-tts-dgx-spark:local-u026` |
| size | 8 325 377 311 B = **7.75 GiB**, `arm64` |
| upstream in `/app` | **`5ae964a39fadec39141db779f5c5e4768ddd2b22`** = tag **`0.2.6`**, 2026-04-17 (the published image ran `7cdef7e4…`, 2026-04-22, also 0.2.6) |
| `qwen-tts` / `transformers` / `torch` | 0.1.1 / 4.57.6 / **2.14.0+cu130** |
| remaining pip warning | `qwen-tts 0.1.1 requires transformers==4.57.3, but you have transformers 4.57.6 which is incompatible.` — the same pairing the published image shipped, and it boots |
| log | `bench/06/logs/build2.log` |

**`/app/examples/openai_server.py` is byte-identical in both images** — sha256
`92f9208138d47950578a6435a8edd4c97f1586c763bb23122e1b12b68cf9a8ae`, 622 lines
— because the packaging patch rewrites the whole served surface. So pinning
upstream **cost nothing on the feature under test**: the server code is the
v6.10 packaging patch either way.

**And it makes the comparison cleaner rather than dirtier.** The measured image
runs *the same upstream runtime task 05's published image ran* (0.2.6), with
the same weights and the same reference clip. Against task 05's fifth column,
**exactly two things moved: the packaging patch (v6.7-era → v6.10, which is
where `instruct` lives) and `chunk_size` 12 → 4.** That is the experiment the
brief asked for, with the upstream version bump removed as a confound.

The `main` image is kept in the local Docker store, unused, as the record of
what the repo's defaults produce today.

---

## 4. What is bound in, and the two settings

Identical to task 05's mounts (`bench/05/engines/qwen3_tts_fq/BUILD.md` §2),
with `/config` moved to this directory:

| mount | mode | why |
|---|---|---|
| `/home/ryan/.cache/huggingface` → `/hf` | **ro** | the model. The snapshot's entries are relative symlinks into `../../blobs`, so the whole hub tree is bound and `--model` points at the snapshot path inside it. |
| `bench/05/ref` → `/voices` | **ro** | Ryan's reference clip, unchanged. `voices.json` says `ref_audio: /voices/voice.wav`. **The same clip all six rows cloned from.** |
| `bench/06/engines/qwen3_tts_fq2/config` → `/config` | rw | `run_server.py` (the repo's file verbatim, sha256 `16a6c710481a…`, identical to task 05's copy), `voices.json`, `speakers/` for the `.pt` the server writes itself. |

`HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` are set so a network fetch
would fail loudly. `response_format: "zip"` — the one lazy download this image
can do — was never requested.

`config/voices.json`, the whole clone configuration:

```json
{
  "ref_voice": {
    "ref_audio": "/voices/voice.wav",
    "ref_text": "Hello there. I'm your robot assistant, and I'm glad to be here with you today. Let me know what you'd like to do, and I'll do my best to help.",
    "language": "English",
    "chunk_size": 4,
    "speaker_embeddings": "/config/speakers/ref_voice.pt"
  }
}
```

- **`chunk_size: 4`** is the one voice-config change against task 05, and it is
  the repo's own v2 changelog value quoted in §1. At the 12.5 Hz codec that is
  **320 ms** of audio decoded before the first byte leaves, against the patched
  default of 12 frames = **960 ms**. The adapter records both
  (`load_info.chunk_size_frames` / `chunk_size_ms`).
- **Sampling defaults are unchanged and unset**, exactly as task 05 left them:
  no `temperature`, `top_k`, `top_p` key, so the patched server's own
  `voice_cfg.get(...)` defaults apply — **temperature 0.8, top_k 50,
  top_p 0.9**. **`repetition_penalty` is not a key this server reads at all**:
  grepping `patches/openai_server.patch` finds only `temperature` / `top_k` /
  `top_p` reaching `generate_voice_clone_streaming`. The 1.05 in the brief is
  the vLLM-Omni deploy YAML's value (`bench/05/runs/drift/qwen3_tts/README.md`
  §1); it is recorded for the comparison and is not applied here, because there
  is nothing to apply it to.
- **No `seed` key**, so the effective seed for the pass is the server's own
  `md5("ref_voice") mod 2**31 = 780975343` — the same value task 05's pass ran
  at. §7 changes it deliberately and puts it back.
- `ref_text` is whitespace-identical to `bench/05/ref/voice.txt`; the adapter
  asserts it at `load()` and records
  `ref_text_matches_bench05_ref: true`.
- `--max-seq-len 4096`, the author's own value for the streaming backend. Not
  tuned.

The `.pt` the server wrote is **37 045 B** — the same size as task 05's, a
different sha256 (`00fa8b552d54…` here vs `392ad87387ce…` there), which is
`torch.save` under a different torch build over the same reference; ownership
was returned to `ryan` with a throwaway `alpine:3` container afterwards.

## 5. Serving it

`serve.sh` beside this file — a copy of task 05's with the local image, the
bench/06 config directory, and nothing else changed. Host port **8013**,
container port 8000, GPU over CDI, no `--memory` cap, no `--runtime nvidia`.

**Gate.** The brief allows one TTS engine resident at a time. `bench/06/logs/gate.log`
polled `:8010`–`:8013` and `vllm_omni` / `serve.sh` every 60 s from 21:58:48Z;
Part A's Fish server held `:8010` until poll 7. **Gate passed at 22:07:48Z**
after three consecutive clean polls. `MemFree` **29.34 GiB** immediately before
the first start (`logs/mem-before.txt`).

**Time to ready: 34 s**, cold, `docker run` to `/health` 200
(`logs/start.log`). `logs/server-boot.log`:

```
INFO:openai_server:Loaded 1 voice(s) from /config/voices.json
INFO:faster_qwen3_tts.model:Building CUDA graphs...
INFO:faster_qwen3_tts.model:CUDA graphs initialized (will capture on first run)
WARNING:faster_qwen3_tts.model:Could not infer sample rate from base model; defaulting to 24000 Hz.
INFO:openai_server:Model ready. Sample rate: 24000 Hz
INFO:__main__:Warming up CUDA graphs (first request will be fast)...
Capturing CUDA graph for predictor... CUDA graph captured!
Warming up talker graph (3 runs)... Capturing CUDA graph for talker decode...
Talker CUDA graph captured!
INFO:__main__:CUDA warmup complete — server ready.
INFO:__main__:Background precomputing embedding for 'ref_voice'...
INFO:openai_server:Saved speaker embedding to /config/speakers/ref_voice.pt
```

CUDA graphs captured on sm_121 with no error and no fallback, as in task 05.

### 5.1 The openapi confirmation — `instruct` is served

`GET /openapi.json` (`logs/openapi.json`, `logs/openapi-confirm.txt`):

```
paths: ['/health', '/seed-sample/{voice_name}/{seed}', '/seed-samples/{voice_name}',
        '/speakers', '/v1/audio/models', '/v1/audio/speech', '/v1/audio/voices',
        '/v1/models', '/voice-seed', '/{path}']
schemas: ['HTTPValidationError', 'SpeechRequest', 'ValidationError']

SpeechRequest.properties = ['input', 'instruct', 'model', 'response_format', 'speed', 'voice']
```

and the field itself, verbatim from the served schema:

```json
    "speed": {
      "type": "number",
      "title": "Speed",
      "default": 1.0
    },
    "instruct": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "title": "Instruct"
    }
```

**Task 05's published image published `['input', 'model', 'response_format',
'speed', 'voice']` and nothing else.** `instruct` is the whole difference, and
it is the v6.9 feature. `adapters/qwen3_tts_fq2.py` detected it at `load()` and
set `emotion_control = "style_prompt"`; the harness banner says so:
`emotion=style_prompt`.

## 6. Footprint

`nvidia-smi`'s aggregate column is `Not Supported` on GB10; the container's
process is visible in the per-process table.

| | task 05, published image | **here** |
|---|---|---|
| GPU, after boot + warmup | 5 681 MiB = 5.55 GiB | PID 507792 `python3` — **5 605 MiB = 5.47 GiB** |
| GPU, after the 40-item pass | 6 029 MiB = 5.89 GiB | **6 139 MiB = 6.00 GiB** |
| host RSS / peak (`VmRSS` / `VmHWM`) | 3.03 / 4.56 GiB | 2.71 / **4.57 GiB** (3.08 GiB RSS after the pass) |
| `docker stats` MEM USAGE | 3.31 → 3.49 GiB | **3.38 → 3.78 GiB** |
| `MemFree` before start → after ready | 24.78 → 12.39 GiB | **29.34 → 12.19 GiB** |
| `MemFree` before stop → after stop | 10.79 → 19.26 GiB (+8.5) | **10.45 → 19.42 GiB (+8.97)** |

Within noise of task 05's figures: `chunk_size` is a decode-batching setting,
not a memory one, and `instruct` adds a few prompt tokens. The README's own
claim of *"about 6 GB … in bfloat16"* holds again; the forum's ~2.1 GiB does
not.

## 7. The pass, the drift renders, and cleanup

```bash
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
bash bench/06/run_pass.sh qwen3_tts_fq2 bench/06/runs/qwen3_tts_fq2
```

22:13:24 → 22:17:21Z, `rc=0`, **40 ok / 0 errors / 0 timeouts**, 1 500 chunks,
238.8 s of audio in 223.8 s of wall. Adapter `load_s` 3.6 s. `send_late_s` max
**0.000568 s**, so the pacing is the harness's. 1 Hz sampler: GPU util mean
84.6 % / p90 96.0 %, power mean 27.5 W / max 31.6 W, `MemAvailable` flat at
37.2–37.5 GiB. Full row: `bench/06/runs/TABLE.md`.

`bench/06/runs/drift/qwen3_tts_fq2/` holds the seeded item-31 renders (with
`instruct` on — item 31 is `kind=emotive`, tag `very affectionate`) and its own
README. `voices.json` was returned to its no-seed state afterwards and is in
that state on disk.

**Stopped and removed at 2026-09-05T22:19:35Z** (`logs/mem-stop.txt`).
`:8010`–`:8013` free, Tier A and Tier B `/health` 200 throughout and never
signalled. Both images are still in the local Docker store; nothing was pushed
and nothing went into `deploy/`.

> Note (pre-commit review): the packaging repo's `CLAUDE.md` is kept as `upstream/CLAUDE.upstream.md` — renamed so it is not auto-loaded as directory-scoped instructions inside this repo; content unchanged.
