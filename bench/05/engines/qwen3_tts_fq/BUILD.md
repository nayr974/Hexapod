# faster-qwen3-tts (GB10 image) — build and serve record

Task 05, the **fifth engine**. Box `gx10-1` (DGX Spark, GB10 **sm_121**, arm64,
Ubuntu 24.04, kernel 6.17, driver 580.173.02, CUDA 13.0.88), **2026-09-05
20:24–20:37 UTC**. Scoping: `bench/05/scoping.md`
§"Fifth engine: faster-qwen3-tts (GB10 image)". Numbers: `bench/05/runs/TABLE.md`
and `docs/results/05-tts-bakeoff.md` Part C.

**No sudo, no system Python, no `nvidia-ctk runtime configure`.** GPU came in
over CDI (`--device nvidia.com/gpu=all`), which bench/02 Part G established
works on this box. Tier A (`:8000`, PID 4086353, `gmu 0.45`) and Tier B
(`:8004`, PID 1176880) were up and `/health` 200 before and after, and were
never signalled. The run was gated on Part D finishing:
`bench/05/runs/partD/SUMMARY.md` appeared at 20:22 and `:8010`–`:8012` were
clear from 20:20; the first thing this agent did on the box was at 20:24.

**This is a runtime swap, not a new model.** The weights are the ones Part C's
PICK B row already measured — `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b254389122332181a7c3db7f27e918eec64e3`, the snapshot already in
`~/.cache/huggingface`, blob
`38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`. **Nothing
was downloaded from Hugging Face for this engine.**

---

## 1. The image

```bash
sg docker -c "docker pull martinb78/faster-qwen3-tts-dgx-spark:latest-streaming"
```

| | |
|---|---|
| pull wall time | **118.5 s** (`logs/pull.log`, 2026-09-05 20:24:26 → 20:26:24) |
| digest pulled | **`sha256:0438723a00ff1968c045446ac371b8de8285291c0f2baed659c56b2b3a1316ed`** |
| compressed, 15 layers | 3 874 929 111 B = **3.61 GiB** |
| uncompressed on disk | 7 680 026 985 B = **7.15 GiB** |
| platform | single-platform manifest, **`linux/arm64`** (no manifest list, no amd64) |
| image created | **2026-06-26T11:18:05+02:00** |
| config id | `sha256:ceb486ed63165dac7d7557344a6e5cc839586d2aafcd19ea12e8fdaf2e747c66` |
| base | `nvidia/cuda:13.0.2-base-ubuntu24.04`, `NVARCH=sbsa`, `CUDA_VERSION=13.0.2` |
| image `Cmd` | `python examples/openai_server.py --model /models/Qwen3-TTS --voices /config/voices.json --port 8000` (overridden — §3) |
| licence | MIT, both this packaging and upstream |

`:latest` and `:latest-streaming` returned **the same digest**, as the README
says they do. `:v6`/`:v6-streaming` are a *different, older* image
(`sha256:d3418b62…`), so the README's "`:latest` / `:v6`" alias claim is wrong
on the registry.

### 1.1 What is actually inside it — the version it really is

Read out of the pulled image (`logs/image-inspect.log`, `logs/baked-server.log`,
`logs/versions.log`), because the Dockerfile pins nothing:

```
ARG FASTER_QWEN3_TTS_REF=main
RUN git clone --depth 1 --branch ${FASTER_QWEN3_TTS_REF} \
    https://github.com/andimarafioti/faster-qwen3-tts.git /app
```

| | |
|---|---|
| `git -C /app rev-parse HEAD` | **`7cdef7e40195108b51a808f2ce5c7d5f3e235a79`** ("Merge pull request #104 from andimarafioti/fix-main-test-failures", **2026-04-22**) |
| `faster-qwen3-tts` version | **0.2.6** |
| upstream `main` on 2026-09-05 (NET) | `e2a215f61984c0e72a242f8dd72333338e7672f4`, **release 0.4.0**, 2026-08-25 |
| `/app/examples/openai_server.py` | sha256 `92a0decb58045c41168fc49719a6cae39662cba9352111788bb0584c020aa002`, 538 lines |
| python / torch | 3.12.3 / **2.12.1+cu130**, `torch.cuda.get_device_capability() = (12, 1)` |
| torchaudio / torchvision | 2.11.0+cu130 / 0.27.1+cu130 |
| transformers / qwen-tts / qwen-asr | 4.57.6 / 0.1.1 / 0.0.6 |
| numpy / soundfile / fastapi / uvicorn | 2.4.4 / 0.14.0 / 0.138.1 / 0.49.0 |

**Two version gaps, both worth having on the record.** The image is four months
and two minor versions behind upstream (0.2.6 vs 0.4.0), because the clone is
unpinned *and* its layer was cached — the `/app` checkout is dated 2026-04-22
although the image was built 2026-06-26. And the packaging itself is behind its
own README: Docker Hub's newest tag is `:latest`, pushed **2026-06-26**, while
the repo's changelog runs to **v6.10, 2026-08-18**. **v6.8, v6.9 and v6.10 have
never been published as an image.**

### 1.2 Which patched features are and are not in the served binary

`patches/openai_server.patch` is applied at **image build time**, so a current
checkout does not update a pulled image. Grepped out of the baked file:

| feature | changelog | in `:latest`? | evidence |
|---|---|---|---|
| `non_streaming_mode=True` — the **v5 voice-drift fix** | v5, 2026-05-30 | **YES** | lines 309 and 392 |
| `_voice_seed` / `_seed_rng` per-voice seeding | v5 patch | **YES** | lines 95–108, called at 300 and 384 |
| per-voice `temperature` / `top_k` / `top_p` | v5 | **YES** | lines 310–312, 393–395, defaults **0.8 / 50 / 0.9** |
| `chunk_size` per voice | — | **YES** | line 306, default **12** codec frames |
| `--max-seq-len` | v6 | **YES** | line 486, default 4096 |
| `.pt` speaker-embedding cache | v6.3–v6.6 | **YES** | `run_server.py` precompute ran and wrote the file |
| `speed` via ffmpeg, `zip` timestamps | v6.7 | present in the request model | line 276–280 |
| **per-request `instruct` on the clone server** | **v6.9, 2026-07-29** | **NO** | `class SpeechRequest` is `model, input, voice, response_format, speed` and nothing else; `instruct` appears only as `instruct=voice_cfg.get("instruct")` at 307 and 390 |
| **long-text segmentation** | **v6.10, 2026-08-18** | **NO** | no `_split_text_for_generation` in the file |

The served OpenAPI agrees, which is what the adapter checks at load time:

```
$ curl -s http://127.0.0.1:8013/openapi.json | ...
SpeechRequest properties: ['input', 'model', 'response_format', 'speed', 'voice']
paths: ['/health', '/seed-sample/{voice_name}/{seed}', '/seed-samples/{voice_name}',
        '/speakers', '/v1/audio/models', '/v1/audio/speech', '/v1/audio/voices',
        '/v1/models', '/voice-seed', '/{path}']
```

**Consequences, and they are the two headline findings of this engine.**

1. **This engine has no emotion control.** There is no per-request `instruct`
   field, and `language` and `max_new_tokens` are not request fields either
   (the README documents all three; the published image predates them). The
   only `instruct` the server reads is the voice's own, from `voices.json` —
   one fixed delivery for the whole run, which is the thing v6.9 exists to fix.
   `adapters/qwen3_tts_fq.py` detects this from `/openapi.json`, sets
   `emotion_control = "none"`, still strips every tag out of `input` (Qwen3-TTS
   has no inline tag vocabulary and would read `[super happy]` aloud) and
   records `"applied": "none -- stripped"` on all forty items, with the string
   the tag *would* have mapped to under `would_have_been`. It is measured as a
   floor-like row on emotion and a full row on everything else.
2. **The v5 voice-drift fix is in, on the streaming path.** The coordinator
   asked whether the streaming port carries it. It does, and there is no
   ambiguity to resolve: `:latest` and `:latest-streaming` are the same image,
   the streaming and non-streaming handlers are in the same file, and both call
   `generate_voice_clone_streaming(..., non_streaming_mode=True)`. The compose
   file's only difference between ports 8020 and 8023 is `--max-seq-len`.
   So the item-31 renders were **not** repeated on a VoiceClone port: there is
   no second binary to compare against.

---

## 2. What is bound in, and what is not

Nothing is baked and nothing is fetched at start.

| mount | mode | why |
|---|---|---|
| `/home/ryan/.cache/huggingface` → `/hf` | **ro** | the model. The snapshot's entries are relative symlinks (`model.safetensors -> ../../blobs/38fc…`), so the whole hub tree is bound and `--model` points at the snapshot path *inside* it. Binding only the snapshot directory would leave every symlink dangling. |
| `bench/05/ref` → `/voices` | **ro** | Ryan's reference clip, unchanged: `voices.json` says `ref_audio: /voices/voice.wav`. |
| `engines/qwen3_tts_fq/config` → `/config` | rw | `run_server.py`, `voices.json`, and `speakers/` for the `.pt` the server writes itself. |

`HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` are set so that a network fetch
would fail loudly rather than happen silently. The one lazy download this image
can do — `Qwen/Qwen3-ForcedAligner-0.6B` for `response_format: "zip"` — was
never triggered; no `zip` request was made.

**`config/run_server.py` is the repo's file verbatim**, sha256
`16a6c710481ab1bd4daefe2f194fcaee0ee839b72ea6740fed98e87f2c497610`, fetched from
`main` on 2026-09-05. `config/generate_voices.py` was *not* used: it exists to
discover `speakers/*.wav` + `*.reference.txt` pairs and rebuild `voices.json`,
and there is exactly one voice here, written directly. `upstream/` beside this
file keeps the README, Dockerfile, compose file and the patch as read.

`config/voices.json`, the whole clone configuration:

```json
{ "ref_voice": {
    "ref_audio": "/voices/voice.wav",
    "ref_text": "Hello there. I'm your robot assistant, ...",
    "language": "English",
    "speaker_embeddings": "/config/speakers/ref_voice.pt" } }
```

`ref_text` is byte-identical to `bench/05/ref/voice.txt` (the adapter asserts
this at `load()` and records `ref_text_matches_bench05_ref: true`), so this
engine clones from exactly what the other four cloned from. No `temperature` /
`top_k` / `top_p` / `chunk_size` / `seed` keys: **the shipped defaults are used
unchanged** — 0.8 / 50 / 0.9, `chunk_size` 12, seed `md5("ref_voice") mod 2**31
= 780975343`. Per the brief, tuning is out of scope.

The clip is 9.68 s, inside the README's *"5-15 seconds"* and inside the
author's forum guidance of 8–12 s neutral. The harness sends 15–25-word
sentences at sentence boundaries, which is the other thing the forum thread
recommends.

---

## 3. Serving it

`serve.sh` beside this file. `start` / `wait` / `stop` / `status` / `logs` /
`exec`.

```bash
sg docker -c "docker run -d --name qwen3-tts-fq \
    --device nvidia.com/gpu=all \
    -p 127.0.0.1:8013:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v <repo>/bench/05/ref:/voices:ro \
    -v <repo>/bench/05/engines/qwen3_tts_fq/config:/config:rw \
    martinb78/faster-qwen3-tts-dgx-spark:latest-streaming \
    python3 /config/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 4096"
```

- **Container port is 8000 for every one of the author's four backends**; only
  the host port differs. Host **8013** here, per the brief, leaving 8010–8012
  to the Part C/D engines.
- `--max-seq-len 4096` is the author's own value for the streaming backend
  (`docker/docker-compose.yml`); VoiceClone gets 2048. Not tuned.
- **No `--memory` cap.** Nothing in the README, the compose files or
  `DOCKERHUB_STREAMING.md` suggests one; the only resource directive upstream
  is the GPU reservation. `free -h` and the per-process footprint are recorded
  instead.
- **No `--runtime nvidia`**, deliberately: CDI works and
  `nvidia-ctk runtime configure` needs sudo. It was not attempted.

### 3.1 One start failure, and what it was

The first `docker run` exited immediately, rc 2:

```
python3: can't open file '/config/run_server.py': [Errno 2] No such file or directory
```

**A bug in `serve.sh`, not in the image.** `REPO` was computed with three `..`
from `engines/qwen3_tts_fq/` instead of four, so the bind sources resolved to
`…/Hexapod/bench/bench/05/…`; Docker created those empty directories and bound
them. Fixed in `serve.sh` (`REPO` is now `../../../..`), the stray
`bench/bench/` tree was removed, and the container was rerun. Nothing outside
`bench/05/engines/qwen3_tts_fq/` was touched by it.

### 3.2 Time to ready, and the boot sequence

**33 s from `docker run` to `/health` 200**, cold, on an image that had just
been pulled. `logs/server-boot.log`:

```
INFO:openai_server:Loaded 1 voice(s) from /config/voices.json
INFO:faster_qwen3_tts.model:Loading Qwen3-TTS model: /hf/hub/…/snapshots/fd4b2543…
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

- **CUDA graphs captured on sm_121 with no error and no fallback.** This is the
  other half of `scoping.md` §2.5: vLLM-Omni needed
  `DIFFUSION_ATTENTION_BACKEND=sdpa` to route round a missing FA3 kernel; this
  runtime has no flash-attention path at all and uses manual CUDA-graph capture
  instead, which worked first time.
- The `.pt` cache is real: **37 045 B** at `config/speakers/ref_voice.pt`,
  written in the background after the port opened. Written by root inside the
  container; ownership was returned to `ryan` afterwards with a throwaway
  `alpine:3` container (`chown -R 1000:1000`), the only other image this task
  pulled.
- One benign warning at boot: ONNX Runtime's device discovery could not read
  `/sys/class/drm/card0/device/vendor` inside the container. Nothing in this
  path uses ORT and the model loaded normally.
- `Could not infer sample rate from base model; defaulting to 24000 Hz` — the
  default is correct for this model (`scoping.md`/`engines/qwen3_tts/BUILD.md`:
  the tokeniser is 24 kHz with a 1920-sample hop, i.e. a **12.5 Hz** codec,
  80.0 ms per frame). Confirmed against a real render: `/v1/audio/speech`
  returned 126 720 PCM bytes for a 2.64 s utterance = 24 000 Hz mono PCM16.

---

## 4. Memory

`nvidia-smi`'s aggregate column is `Not Supported` on GB10, but the container's
process **is** visible in the per-process table, which is what makes this
number directly comparable with the four Part C rows.

| | |
|---|---|
| GPU, after boot + warmup | PID 372814 `python3` — **5 681 MiB = 5.55 GiB** |
| GPU, after the 40-item pass | **6 029 MiB = 5.89 GiB** |
| host RSS / peak (`VmRSS` / `VmHWM`, container root pid) | 3.03 GiB / **4.56 GiB** |
| `docker stats` MEM USAGE | 3.31 GiB at boot, 3.49 GiB after the pass |
| `MemFree` before start → after ready | 24.78 GiB → **12.39 GiB** |
| `MemFree` before stop → after stop | 10.79 GiB → **19.26 GiB** (**+8.5 GiB** released) |

**Against the other numbers on record:** the vLLM-Omni PICK B row on the *same
weights* measured **15.32 GiB** of GPU (stage0 12 834 + stage1 2 853 MiB). This
runtime holds **5.89 GiB** — about **2.6× less** for the same model. The
README's own claim, *"The 1.7B Qwen3-TTS models use about 6 GB of GPU memory
each in bfloat16"*, is accurate to within 2 %. The forum figure relayed with
this task, **~2.1 GiB for VoiceClone 1.7B**, is **not** reproduced here: the
process held 5.55 GiB before it had served a single request, and 4.23 GiB of
that is the weights alone.

---

## 5. The pass

```bash
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
bash bench/05/run_pass.sh qwen3_tts_fq bench/05/runs/qwen3_tts_fq
```

One paced 40-item pass, 20:30:13 → 20:33:39, `rc=0`, 40 ok / 0 errors / 0
timeouts, 540 chunks, 239.9 s of audio in 202.8 s of wall. `MemFree` 12.4 GiB
before and 11.4 GiB after; the 1 Hz sampler saw GPU util mean 84.1 % / p90
96.0 %, power mean 25.7 W / max 29.3 W, `MemAvailable` flat at 36.4–36.7 GiB.
Adapter `load_s` **2.8 s**. `send_late_s` max **0.000363 s**, so the pacing is
the harness's and the latencies are the engine's.

Full numbers are in `bench/05/runs/TABLE.md`. The three that need a note here:

- **TTFA p50 0.792 s / p95 0.800 s** — remarkably tight (min 0.770, max 0.818
  over 40 items) and **4.2× slower than the vLLM-Omni path's 0.190 s**. The
  cause is architectural, not load: vLLM-Omni ships
  `initial_codec_chunk_frames: 1` (one 80 ms codec frame) whereas this server's
  `chunk_size` default is **12 frames = 960 ms of audio** decoded before the
  first byte leaves. It is a per-voice field and could be lowered — the repo's
  own v2 changelog says *"chunk_size=4"* — but that is tuning, which the brief
  puts out of scope, so the shipped default is what is measured.
- **RTF p50 0.764, generation-only 0.601** — slower per second of audio than
  vLLM-Omni (0.456 / 0.413) but comfortably real-time, and with **2 underrun
  items / 2 events / 0.657 s** against vLLM-Omni's 31 items / 18.82 s. The
  coarse chunking that costs first audio buys continuity: once it starts, it
  stays ahead.
- **Granularity p50 220 ms** is a *socket-read* granularity, not the codec
  chunk — `read1(65536)` on a continuous PCM stream, the same measurement the
  `qwen3_tts` adapter makes, so the two are comparable with each other but
  neither is the engine's internal chunk size.

`runs/drift/qwen3_tts_fq/` holds the seeded item-31 renders and its own README.

## 6. Reproducing, and cleaning up

Everything is in `serve.sh`, `config/`, `upstream/` and `logs/` here. The
container was **stopped and removed at 20:36:55** (`logs/mem-stop.txt`); the
image is still in the local Docker store. Nothing was left listening. `:8013`
is free, `voices.json` is back in its no-seed state, and Tier A and Tier B were
`/health` 200 throughout.
