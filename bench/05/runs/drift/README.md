# Qwen3-TTS render-to-render drift, and whether `seed` fixes it

Task 05 Part D addendum (A), asked for by the planning session while the
engine was already up for Part D. **Observation only — nothing was tuned and
no Part C or Part D number was re-measured.** Box `gx10-1`, 2026-09-05
20:11 UTC, Tier A (`:8000`, PID 4086353) and Tier B (`:8004`, PID 1176880) up
and untouched, no ambient load running.

## 1. What the request schema actually exposes

`vllm_omni.entrypoints.openai.protocol.audio.OpenAICreateSpeechRequest`
(`/home/ryan/venvs/qwen3-tts/lib/python3.12/site-packages/vllm_omni/entrypoints/openai/protocol/audio.py:57`):

| field | line | type / default | note |
|---|---|---|---|
| `seed` | `audio.py:155` | `int \| None = None` | docstring: *"Random seed for reproducible generation. When set, ensures deterministic output for the same input text and seed value."* |
| `max_new_tokens` | `audio.py:148` | `int \| None = None` | |
| `initial_codec_chunk_frames` | `audio.py:162` | `int \| None = None` | per-request chunk override; inert under a ramp |
| `non_streaming_mode` | `audio.py:166` | `bool \| None = None` | prompt-construction mode, not HTTP streaming |
| `speed` | `audio.py:82` | `float = 1.0`, 0.25–4.0 | |
| **`temperature`** | — | **absent** | |
| **`top_p` / `top_k`** | — | **absent** | |
| **`repetition_penalty`** | — | **absent** | |

`grep -n "temperature\|top_p\|top_k\|repetition_penalty" audio.py` returns
**nothing**. Sampling is not per-request on this endpoint: it comes from the
deploy YAML's per-stage `default_sampling_params`
(`vllm_omni/deploy/qwen3_tts.yaml`) — stage 0 (talker) `temperature: 0.9`,
`top_k: 50`, `min_tokens: 2`, `repetition_penalty: 1.05`, and a
`subtalker_sampling_params` block with `temperature: 0.9`, `top_k: 50`,
`top_p: 1.0`; stage 1 (code2wav) `temperature: 0.0`. To change temperature you
must serve with a modified deploy config, which is a **server** change, not a
request one.

`seed` is consumed at `vllm_omni/entrypoints/openai/serving_speech.py:3102-3110`:
it sets `stage0_params.seed` **and** `extra_args["tts_local_seed"]`.

## 2. The renders

Manifest item **05** (`bench/05/text/manifest.tsv`, neutral, 21 words):

> The front left leg is reporting a slightly higher current than the others,
> but it is still inside the normal band.

Four renders through `POST /v1/audio/speech`, `task_type: "Base"`,
`ref_audio: file:///home/ryan/Repos/Hexapod/bench/05/ref/voice.wav`,
`ref_text` from `bench/05/ref/voice.txt`, `language: "English"`,
`response_format: "wav"`, non-streaming — two with **no** `seed` field, two
with `seed: 1234`. Server: `bench/05/engines/qwen3_tts/serve.sh` on `:8012`,
PID 311641, `FA3=1 GPU_MEM_UTIL=0.10`, shipped chunking (no `ADAPTIVE`), the
same server the Part D arms ran against. The exact bodies, byte counts and
hashes: `qwen3_tts/renders.json`; console: `bench/05/logs/partD/qwen3-drift.txt`.

| render | `seed` | bytes | audio | sha256 (whole file) |
|---|---|---|---|---|
| `noseed-1.wav` | — | 303 404 | **6.320 s** | `b0d4b89d989efbf8…` |
| `noseed-2.wav` | — | 376 364 | **7.840 s** | `de832e4819756a43…` |
| `seed-1.wav` | 1234 | 337 964 | **7.040 s** | `f0ad844dd03f4a3f…` |
| `seed-2.wav` | 1234 | 422 444 | **8.800 s** | `46b5b5bcd67ef863…` |

**The two fixed-seed renders are not byte-identical, and are not even the same
length** — 7.040 s against 8.800 s, a 25 % duration difference. Whole-file and
PCM-only (header stripped) sha256 both differ:

```
noseed-1 == noseed-2 (whole file): False
seed-1   == seed-2   (whole file): False
seed-1   == seed-2   (PCM only)  : False
```

So on this box, at this configuration, `seed` does **not** deliver the
determinism its docstring promises. Recorded as an observation; the cause was
not investigated and nothing was changed.

## 3. Speaker-embedding cosine, pairwise

`bench/05/fidelity.py` (TitaNet-L,
`nvidia/speakerverification_en_titanet_large@0dc382f40121`), the Part A
instrument, unmodified:

```bash
PY=/home/ryan/venvs/nemo/bin/python
$PY bench/05/fidelity.py --ref bench/05/ref/voice.wav \
    --items bench/05/runs/drift/qwen3_tts \
    --out bench/05/runs/drift/qwen3_tts/fidelity-vs-ref.csv
# pairwise: the other render is the --ref
$PY bench/05/fidelity.py --ref bench/05/runs/drift/qwen3_tts/noseed-1.wav \
    --items <dir holding only noseed-2.wav> \
    --out bench/05/runs/drift/qwen3_tts/fidelity-noseed-1-vs-noseed-2.csv
$PY bench/05/fidelity.py --ref bench/05/runs/drift/qwen3_tts/seed-1.wav \
    --items <dir holding only seed-2.wav> \
    --out bench/05/runs/drift/qwen3_tts/fidelity-seed-1-vs-seed-2.csv
```

| comparison | cosine |
|---|---|
| `noseed-1` vs `ref/voice.wav` | **0.8601** |
| `noseed-2` vs `ref/voice.wav` | **0.8849** |
| `seed-1` vs `ref/voice.wav` | **0.8182** |
| `seed-2` vs `ref/voice.wav` | **0.8631** |
| **`noseed-1` vs `noseed-2`** | **0.9150** |
| **`seed-1` vs `seed-2`** | **0.9115** |

n=4 against the reference: p50 0.8616, mean 0.8566, min 0.8182, max 0.8849 —
consistent with the Part C row (0.855 p50 over 40 items) and above the
different-speaker floor of +0.118.

Two renders of the same sentence resemble each other (0.915 / 0.912) more than
either resembles the reference (0.818–0.885), and the fixed-seed pair is **not
tighter** than the no-seed pair — 0.9115 against 0.9150. On this one pair each,
`seed` changes nothing measurable about render-to-render speaker consistency.

## 4. What this does and does not say

- One pair each. It is enough to show that `seed` is not producing identical
  output; it is **not** enough to put a number on the spread.
- The spread that matters for the robot's voice is between *consecutive
  sentences of one reply*, which Part D's turns already synthesise; this test
  is two independent renders of the same sentence.
- Nothing here changes any Part C or Part D number. No engine was restarted
  and no config was edited for it.
