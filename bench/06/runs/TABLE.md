# Task 06 — the per-engine table

Written by the Part B agent on `gx10-1`, 2026-09-05. **The task 05 columns and
the task 05 reference columns are quoted from `bench/05/runs/TABLE.md`; nothing
in bench/05 was re-run, re-measured or edited.** **Part A added no column**: it
stopped at step 1 on the brief's RTF gate (2.09 against ~1.2), so there was no
40-item pass and there is no Fish row here — `bench/06/runs/partA/README.md`.

Pass command, identical in shape to the five task 05 passes:

```bash
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
bash bench/06/run_pass.sh qwen3_tts_fq2 bench/06/runs/qwen3_tts_fq2
```

`bench/06/run_pass.sh` is `bench/05/run_pass.sh` with four lines changed (the
listening folder defaults under `bench/06/listen/`, `tts_feed.py` comes from
`bench/06/`, `PYTHONDONTWRITEBYTECODE=1`, and the usage header). The manifest,
`gpu_sample.sh`, `fidelity.py` and `intelligibility.py` are bench/05's,
unmodified; `bench/06/tts_feed.py` is a byte-identical copy of
`bench/05/tts_feed.py` (sha256
`06ddf2d42abe9ee3f83f3351249fa5c8a8ffec606e008068494e544b3bc2409d`). Why a copy
was needed and not a flag: `tts_feed.py` puts its own directory at the front of
`sys.path` and imports `adapters.<name>`, so a task-06 adapter is unreachable
from `bench/05/tts_feed.py` without editing a task-05 file. There is no
`--adapters-dir` option. `bench/06/adapters/__init__.py` extends its package
`__path__` with `bench/05/adapters`, so `base.py`, `qwen3_tts.py` and the rest
are **read, not duplicated**.

Tier A (`:8000`, PID 4086353, `gmu 0.45`) and Tier B (`:8004`, PID 1176880,
`gmu 0.20`) were up and `/health` 200 before and after, and were never
signalled. One TTS engine resident at a time: Part A's Fish held `:8010` until
22:07:48Z and this container started at 22:08 (`bench/06/logs/gate.log`).

---

## Part B: faster-qwen3-tts built with `instruct` and `chunk_size: 4`

**Same weights, sixth time.** `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b254389122332181a7c3db7f27e918eec64e3`. Against task 05's fifth column
(`qwen3_tts_fq`, the *published* image) **exactly two things moved**: the
packaging patch is now v6.10 instead of v6.7-era, which is where the
per-request `instruct` field lives, and the voice's `chunk_size` is **4** codec
frames instead of the shipped 12. Upstream `faster-qwen3-tts` is **0.2.6 in
both**, deliberately — see `engines/qwen3_tts_fq2/BUILD.md` §3.2.

| | **qwen3_tts_fq2** (task 06 Part B) | *task 05 `qwen3_tts_fq`* (published image) | *task 05 `qwen3_tts`* (vLLM-Omni, PICK B) |
|---|---|---|---|
| **image / runtime** | `faster-qwen3-tts-dgx-spark:local-u026`, id `sha256:55acc9bebf7e…`, **built here** from packaging `4eafdc338bc4…` + `--build-arg FASTER_QWEN3_TTS_REF=0.2.6`; upstream `5ae964a39fad…` (0.2.6) | `martinb78/…:latest-streaming`, digest `sha256:0438723a00ff…`; upstream `7cdef7e40195…` (0.2.6) | vLLM-Omni 0.28.0 in `/home/ryan/venvs/qwen3-tts` |
| **emotion control** | **style_prompt** — per-request **`instruct`**, confirmed on the served schema; tags stripped from `input`, 14 of the 15 emotive items carried an instruct string (item 38's only tag is `long pause`, which is adapter-side silence) | **none** — no `instruct` on the published image; tags stripped, nothing substituted | style_prompt — `instructions` → the model's `instruct` |
| **chunk_size (per voice)** | **4 frames = 320 ms** (the repo's v2 changelog value) | 12 frames = 960 ms (shipped default) | n/a — `initial_codec_chunk_frames: 1` (80 ms), then 25 |
| **pause handling** | adapter-side 700 ms silence → **1.54 s / 1.58 s** on items 29 / 38 vs a **0.70 s** median | adapter-side 700 ms → 1.46 s / 1.38 s vs 0.75 s | adapter-side 700 ms → 1.74 s / 1.38 s vs 0.50 s |
| **TTFA p50 / p95** | **0.348 s / 0.362 s** (n=40, min 0.330, max 0.405) | 0.792 s / 0.800 s | **0.190 s / 0.197 s** |
| **RTF p50** (last audio − first *text*) | **0.864** (p95 0.966, max 1.015) | 0.764 | 0.456 |
| **RTF p50, generation-only** (`rtf_gen`) | **0.790** (p95 0.884) | 0.601 | 0.413 |
| **underruns, engine-charged** (items / events / gap) | **1 / 1 / 0.222 s** | 2 / 2 / 0.657 s | 31 / 31 / 18.82 s |
| *(text-pace gap, not the engine's)* | **0 / 0 / 0.000 s** | 0 / 0 / 0.000 s | 14 / 16 / 7.44 s |
| **chunk granularity p50** | **160.0 ms** (min 149.5, max 160.0) — *socket* reads; the server's own chunk is 4 frames = 320 ms | 220 ms (min 170.5, max 480); server chunk 960 ms | 317 ms (min 170.5, max 464) |
| **clone similarity p50** (vs `ref/voice.wav`) | **0.8597** (mean 0.8533, min 0.6597, max 0.9054) | 0.8590 (mean 0.846, min 0.699, max 0.905) | 0.855 |
| — floor, a different speaker | +0.1181 | +0.1181 | +0.1181 |
| **round-trip WER** (neutral / emotive) | **1.00 %** (0.81 / **1.45**) | 0.86 % (0.81 / 0.97) | 0.86 % (0.81 / 0.97) |
| **tags spoken aloud** | **0 of 40** | 0 of 40 | 0 of 40 |
| **level, rms p50** (not normalised) | **−25.55 dBFS** | −24.74 dBFS | −24.77 dBFS |
| **items clipping** | **0** (loudest peak −3.16 dBFS) | 0 (loudest −1.40 dBFS) | 0 |
| **neutral → emotive median** | −25.37 → −25.61 dBFS (**−0.24 dB**); full spread over the 40 items **7.47 dB**; whisper −23.48 (**+1.89 dB, still louder** than neutral), shocked +2.68, `super happy,laughing` +3.12, `thoughtful,long pause` −2.88 | −24.74 → −24.81 (−0.07 dB); spread 8.03 dB | −24.42 → −24.94 (−0.52 dB); spread 5.80 dB |
| **per-tag level-delta rank correlation vs Fish s2-pro** | **ρ = +0.357** (15 tags) | ρ = +0.093 | ρ = +0.186 |
| **GPU memory** (`nvidia-smi` aggregate is `Not Supported` on GB10; per-process) | **6.00 GiB** after the pass (6 139 MiB); **5.47 GiB** before the first request | 5.89 GiB / 5.55 GiB | 15.32 GiB (two vLLM stages) |
| **peak RSS** (`VmHWM`) | **4.57 GiB** (one process); `docker stats` 3.78 GiB | 4.56 GiB; `docker stats` 3.49 GiB | 1.07 / 5.81 / 2.58 GiB |
| **`MemFree` released on stop** | 10.45 → 19.42 GiB (**+8.97**) | 10.8 → 19.3 GiB (+8.5) | 25.7 → 45.3 GiB (+19.6) |
| **load / ready time** | **34 s** to `/health`, cold, on a just-built image (CUDA graphs captured during boot). Build **131 s**. Adapter `load_s` **3.6 s** | 33 s; image pull 118.5 s; `load_s` 2.8 s | 93 s warm / 209 s first boot; `load_s` 1.4 s |
| **same seed, three times** | **byte-identical, with `instruct` on** (3 for 3, whole HTTP response) | byte-identical, 3 for 3, no instruct field existed | **not** identical (7.04 s vs 8.80 s) |
| **Ryan's ranking** | *not ranked yet — `bench/06/listen/qwen3_tts_fq2/`* | not ranked (folder added after the ranking) | **2** — "Excellent quality, voice characteristics inconsistent from generation to generation." |

Box state: `MemFree` **29.34 GiB** before the start (`engines/qwen3_tts_fq2/logs/mem-before.txt`),
12.19 GiB after ready, 11.31 GiB after the pass. 1 Hz sampler over the pass
(229 samples): GPU util mean **84.6 %** / p90 96.0 %, power mean **27.5 W** /
max 31.6 W, `MemAvailable` flat 37.2–37.5 GiB. Pass 22:13:24 → 22:17:21Z,
`rc=0`, 40 ok / 0 errors, 1 500 chunks, 238.8 s of audio in 223.8 s of wall,
`send_late_s` max 0.000568 s.

### What the two settings did, in three lines

1. **`chunk_size` 12 → 4 more than halved first audio**: TTFA p50
   **0.792 s → 0.348 s**, and the socket granularity followed (220 → 160 ms).
   It is still 1.8× the vLLM-Omni path's 0.190 s, which decodes a single 80 ms
   frame first.
2. **It cost throughput, and the engine still stayed ahead.** `rtf_gen` p50
   0.601 → **0.790** — four times as many decode calls per second of audio —
   yet engine-charged underruns went *down*, 2 items / 0.657 s → **1 item /
   0.222 s**, because a 320 ms chunk refills the buffer sooner than a 960 ms
   one drains it. Worst item RTF is 1.015, so there is no headroom left at
   `chunk_size` 2.
3. **`instruct` is served and used, and it is a small effect on level.** The
   neutral→emotive median barely moves (−0.24 dB, against Fish's +1.42 dB) but
   the *per-tag ordering* now correlates with Fish's about four times as well
   as the no-instruct row (ρ +0.357 vs +0.093), and the two extremes go the
   right way (`super happy,laughing` +3.12 dB, `thoughtful,long pause`
   −2.88 dB). **`whisper` is the clear miss**: +1.89 dB, i.e. louder than
   neutral, where Fish rendered it −1.66 dB. Emotive WER rose 0.97 % → 1.45 %,
   which is what asking a model to perform costs in articulation. **Level is a
   proxy; whether the delivery is right is Ryan's ear on
   `bench/06/listen/qwen3_tts_fq2/`.**

Raw: `runs/qwen3_tts_fq2/` (`summary.json`, `items.jsonl`, `fidelity.csv`,
`intelligibility/`, `gpu.csv`, `pass-summary.txt`), `listen/levels.tsv`,
`runs/drift/qwen3_tts_fq2/`. Build and serve record:
`engines/qwen3_tts_fq2/BUILD.md`.
