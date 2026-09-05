# bench/04 — the STT bake-off

Scripts, raw output and logs for `docs/tasks/04-stt-bakeoff.md`. Results go
to `docs/results/04-stt-bakeoff.md`; every row there is reproduced by a
command in this file.

> This README is shared. Part A owns the corpus and `wer.py` sections, Part B
> owns the harness sections, and each engine appends its own section under
> "Per-engine notes". Append; do not rewrite someone else's section.

| file | part | what it is |
|---|---|---|
| `corpus/` | A | the manifest, the selection script and the FLAC→WAV converter. See `corpus/CORPUS.md`. |
| `wer.py` | A | the one WER scorer. Every engine's WER goes through it. |
| `stream_feed.py` | B | the streaming harness: feeds a manifest to one engine in real time and records the latencies. |
| `adapters/` | B | one adapter per engine behind a common interface. `base.py` is the contract, `README-adapters.md` the prose version, `mock.py` a working example that needs no engine. |
| `gpu_sample.sh` | B | task 02's 1 Hz sampler, byte-identical (`diff bench/02/gpu_sample.sh bench/04/gpu_sample.sh` is empty). Run alongside every full pass. |
| `run_pass.sh` | B | one full pass: `free -h`, the sampler, the harness, `wer.py` on both sets, and a `pass-summary.txt`. |
| `scoping.md` | C | each candidate scoped before it is built. |
| `engines/` | C | build logs and per-engine working directories. |
| `corpus-far/` | F | the two far-field manifests (VOiCES, SLURP), their selection and conversion scripts, and `wer_by_group.py`. See `corpus-far/README.md` and `corpus-far/CORPUS.md`. |
| `runs/` | B–F | one directory per pass; `runs/partD/` the contention runs, `runs/partF/` the far-field passes. |
| `logs/` | all | box state, versions, and anything that is not a run. |

## The harness

```bash
# validate the harness itself, with no engine installed
python3 bench/04/stream_feed.py --dry-run --manifest bench/04/corpus/manifest.tsv \
    --limit 5 --out bench/04/runs/dryrun

# usage of the no-engine mock, no manifest needed
python3 bench/04/stream_feed.py --dry-run

# a smoke pass while bringing an engine up
python3 bench/04/stream_feed.py --engine parakeet_cpp \
    --manifest bench/04/corpus/manifest.tsv --limit 20 \
    --out bench/04/runs/parakeet-smoke

# recompute the metrics of a finished pass without rerunning it
python3 bench/04/stream_feed.py --metrics-only bench/04/runs/parakeet-full
```

Options: `--engine NAME` (an adapter under `adapters/`), `--manifest TSV`,
`--limit N`, `--subset under_8s`, `--limit-ids FILE` (alias
`--subset-file`), `--gap S` (default 1.0), `--no-pace`, `--out DIR`,
`--hyp-out TSV` (default `<out>/hyps.tsv`), `--hyp-no-header`,
`--chunk-ms 80`, `--poll-ms 5`, `--final-timeout 30`, `--adapter-opt K=V`
(repeatable), `--wav-root DIR`, `--note TEXT`, `--metrics-only PATH`,
`--dry-run`, `--quiet`. Stdlib only; an engine client is imported lazily,
inside its adapter, so `--dry-run` works on a box with no STT installed.

**`--no-pace`, for WER-only passes** (added for Part F, whose two far-field
corpora are 52 and 10 minutes of audio across seven engines and which carries
its latency columns over from Part C). It drops the wall-clock sleep and
hands the adapter the next chunk the moment the previous call returns.
Chunking and the `audio_time_end_s` bookkeeping are **unchanged** — the
adapter sees the same 80 ms chunks with the same audio times, so the
transcript is the same and WER is valid — but every latency in the run stops
meaning anything, because "the wall time at which the audio a partial covers
had been fed" no longer corresponds to anything real and `chunk_late_s` goes
far negative by construction. The run therefore labels itself: `"paced":
false` in every JSONL record, `"paced": false` / `"pacing_mode":
"unpaced"` / a `pacing_warning` string in `summary.json`, `"pacing":
"unpaced"` inside each latency stat block, and an `UNPACED` banner on the
printed metrics. Metric *keys* are untouched so `run_pass.sh` and
`mktable.py` still work. A paced run is unchanged in every byte except the
timings — no `paced` key is written at all, so its absence means the Part C
default. `--limit-ids FILE` takes a file of ids (one per line, `#` comments
and blanks ignored, first tab-separated field used) and runs only those
manifest rows, in manifest order; it errors if an id is not in the manifest.
Part F used the two together to confirm that an unpaced transcript equals the
paced one on the same 20 utterances.

**What it does.** Reads each manifest row's WAV with `wave`, and hands it to
the adapter in 80 ms PCM16 chunks *at wall-clock pace* — the chunk whose last
sample is at audio time `t` is sent at feed start + `t`, so a 5 s utterance
takes 5 s to feed, the way the gateway will feed microphone audio. One clock
throughout: `time.monotonic()`. Utterances run one at a time with a 1 s gap,
so a 200-row pass is about 25 to 35 minutes.

**What it writes**, into `--out DIR`:

| file | what |
|---|---|
| `utterances.jsonl` | one record per utterance: every event with the audio time it covers and its wall arrival, end of speech, the final, the per-utterance latencies, any error |
| `summary.json` | the run: adapter info, counts, the derived metrics, the pacing check, versions, argv |
| `hyps.tsv` | `id<TAB>hyp` with a header line, the input to `wer.py` |

**The metric definitions**, verbatim from the brief and as implemented:

- **partial latency** = the wall time of a partial minus the wall time at
  which the audio it covers had been fed; p50 and p95 across all partials.
  The audio a partial covers is the adapter's `audio_time_s`; when the
  engine does not report one, the harness charges the partial to the last
  chunk it had sent, which is the optimistic reading, and marks the event
  `audio_time_source: "harness"`.
- **final latency** = final transcript wall time minus end of speech
  (p50, p95), where end of speech is the wall time the last audio chunk was
  sent.
- **EOU latency** = the engine's own end-of-utterance event minus end of
  speech, if the engine has one.
- **the final transcript** goes to `hyps.tsv` for WER.

p50 and p95 are linear-interpolated percentiles, the same `pct()` as
`bench/03/loadgen.py`. Partial-latency percentiles pool every partial of
every utterance; final and EOU percentiles are one sample per utterance. A
batch-only engine's partial metrics read `"n/a"`, never zero, and so do the
EOU metrics of an engine with no endpoint signal.

**Audio on this box.** Part A found no `ffmpeg`, no `sox`, no `flac` and a
`torchaudio` that cannot decode anything (torchcodec wants `libavutil`, which
is absent). The harness decodes nothing: it reads 16 kHz PCM16 mono WAV with
the stdlib `wave` module and hands adapters raw PCM16 bytes. An engine whose
client calls `torchaudio.load`/`librosa.load`, or whose CLI shells out to
`ffmpeg`, will hit that wall — record it as a finding for that candidate.

## A full pass

```bash
bash bench/04/run_pass.sh <engine> <outdir> [extra stream_feed args...]

bash bench/04/run_pass.sh parakeet_cpp bench/04/runs/parakeet-smoke --limit 20
bash bench/04/run_pass.sh parakeet_cpp bench/04/runs/parakeet-full
PY=/home/ryan/venvs/nemo/bin/python bash bench/04/run_pass.sh nemo_cache_aware \
    bench/04/runs/nemo-full
```

In order: `free -h` and `nvidia-smi` into `free-before.txt`; start
`gpu_sample.sh` at 1 Hz into `gpu.csv`; run `stream_feed.py`; stop the
sampler; `free -h` into `free-after.txt`; run `wer.py` against the full
manifest and against the under-8 s subset; write `pass-summary.txt` with the
metrics, the memory delta, GPU power mean/p90 from `gpu.csv`, and both WER
lines. It never touches Tier A or Tier B.

Environment: `MANIFEST` (default `bench/04/corpus/manifest.tsv`), `PY` (the
interpreter for the harness — set it to the engine's venv when the client
needs one), `WER_PY`, `SAMPLE_S` (sampler cap, default 3600 s; it is killed
when the pass ends), `NO_GPU=1` to skip the sampler, `WER_CMD` to override
the `wer.py` invocation entirely.

## The adapter contract

Full version: `adapters/README-adapters.md`; the executable one:
`adapters/base.py`. In short, `adapters/<name>.py` defines
`build(**opts) -> Adapter` and the adapter implements:

```
load()                          once per run, model load, timed as load_s
open(utt=None)                  once per utterance; utt is the manifest row
feed(chunk, audio_time_end_s)   80 ms of PCM16 mono LE; must return fast
end_of_speech()                 the last chunk has been sent
events()                        yield what has arrived; never block
close()                         once per utterance, errors included
shutdown()                      optional, once at the end of the run
```

and yields events `{"type": "partial"|"final"|"eou", "text",
"audio_time_s", "wall_s"}`, where `wall_s` is `time.monotonic()` stamped
when the engine produced the event. Class attributes `name`, `streaming`,
`emits_eou`, `version` describe the engine; `streaming = False` marks a
batch-only engine (subclass `base.BatchAdapter`, implement `transcribe()`)
and turns every partial metric into `"n/a"`. Engine clients are imported
inside `load()`, never at module import time. Expected module names:
`mock.py`, `parakeet_cpp.py`, `nemo_cache_aware.py`, `onnx_sherpa.py`,
`ctranslate2_whisper.py`.

## Per-engine notes

Each engine agent appends its own section here: the build (source, commit or
wheel, CMake or pip command, build time), the model repo and revision with
file hashes, the exact `run_pass.sh` invocation, the run directory, and
anything the adapter does that is not obvious from the contract.

### parakeet.cpp (baseline)

Full record with commands, the pin, model hashes, the three defects verbatim
and the EOU measurement: `bench/04/engines/parakeet_cpp/BUILD.md`. One script
reproduces it: `bench/04/engines/parakeet_cpp/run.sh {build|models|info|smoke|env}`
(source build at `e75de9b6`, `-DPARAKEET_GGML_CUDA=ON
-DCMAKE_CUDA_ARCHITECTURES=121`, which ggml rewrites to `121a`). The three Part C
rows it produced are passes 1–3 of the sequence below (`parakeet_stream`,
`parakeet_stream-eou120m`, `parakeet_tdt`); `run.sh env` prints the exports
(`PARAKEET_LIB`, `PARAKEET_MODEL`, `PARAKEET_TDT_MODEL`, `PARAKEET_DEVICE`,
`PARAKEET_LANG`) a full pass needs.

### NeMo cache-aware streaming / Canary

Full record — install, the sm_121 answer, the context-ordering trap, model pins,
adapters: `bench/04/engines/nemo/BUILD.md`. Probe:
`/home/ryan/venvs/nemo/bin/python bench/04/engines/nemo/run.py`. Install from
nothing: `uv venv --python 3.12 /home/ryan/venvs/nemo` then
`VIRTUAL_ENV=/home/ryan/venvs/nemo uv pip install "nemo_toolkit[asr]"`
(pins in `engines/nemo/freeze.txt`, log in `install.log`). Both adapters need
that venv's interpreter — `PY=/home/ryan/venvs/nemo/bin/python` — and Canary
needs `--adapter-opt source_lang=en target_lang=en task=asr pnc=yes`. Part C
rows 4–6 below.

### ONNX Runtime CUDA / sherpa-onnx

Full record: `bench/04/engines/onnx/BUILD.md`. The CUDA-EP question the plan's
section 9 asks is answered by
`/home/ryan/venvs/onnx/bin/python bench/04/engines/onnx/run.py ep` (ONNX Runtime
1.29.0's `CUDAExecutionProvider` loads and runs on sm_121); sherpa-onnx itself
runs on the CPU here and both its adapters need
`PY=/home/ryan/venvs/onnx/bin/python`. Part C rows 7–8 below.

### CTranslate2 Whisper large-turbo

Full record, including the whole from-nothing build recipe:
`bench/04/engines/ct2/BUILD.md` ("Reproducing from nothing"). The source build
needs `bench/04/engines/ct2/cmake-sm121.patch` (nine lines; CT2's legacy
`FindCUDA` otherwise ignores the sm_121 flags) and cuDNN out of the
`nvidia-cudnn-cu13` wheel. Probe:
`/home/ryan/venvs/ct2/bin/python bench/04/engines/ct2/run.py`. The adapter needs
`PY=/home/ryan/venvs/ct2/bin/python` plus the two files in
`engines/ct2/venv-preload/`. Part C row 9 below.

### NVIDIA NeMo-Speech.cpp (candidate 5)

Full record with commands, times, hashes and verbatim errors:
`bench/04/engines/nemo_speech/BUILD.md`. One script reproduces all of it:
`bash bench/04/engines/nemo_speech/run.sh {install|models|cli|smoke|eou|pass}`.

**No build.** NVIDIA ships a prebuilt aarch64 + CUDA 13 release, so the whole
install is a download, a checksum and an untar — under 4 s, no sudo, no venv,
no compiler, and **no cuDNN** (the tarball bundles `libcudart.so.13` and a
1.6 MB cuBLAS *shim*, so only the driver's `libcuda.so.1` comes from the box).

| | |
|---|---|
| Release | `NVIDIA/NeMo-Speech.cpp` v0.1.0 = `4f9676226f667d14608487df744f375db87127f8`, Apache-2.0 |
| Archive | `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz`, 69,485,227 B, sha256 `53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3` |
| Install dir | `/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13` |
| Models dir | `NEMO_SPEECH_MODEL_DIR=/home/ryan/build/nemo-speech/models` |
| Adapters | `adapters/nemo_speech.py` (both engines, `ctypes` on `libnemo_speech_asr_c.so.1`), `adapters/nemo_speech_stream.py`, `adapters/nemo_speech_tdt.py` |

Models, at the revisions `share/nemo-speech/model-index.json` pins;
`nemo-speech pull` verifies each SHA-256 itself and they were re-checked with
`sha256sum`:

| role | repo @ revision | file | bytes | sha256 |
|---|---|---|---:|---|
| streaming, EN (RRRobot's model) | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` | `…-en-0.6b.q8_0.gguf` | 699,872,960 | `d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d` |
| batch TDT v3 | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` | `parakeet-tdt-0.6b-v3.q8_0.gguf` | 713,975,456 | `e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e` |
| streaming, multilingual | `nvidia/nemotron-3.5-asr-streaming-0.6b` @ `1c8deaecc64b91f034d73e08dd8b64625eb3395d` | `nemotron-3.5-…q8_0.gguf` | 741,548,352 | `a5c435f294eea8f88ce68dd27b8c3bfea7f777cb2fbba04fcd30eaa555f429ae` |

Smoke (`--limit 3`, both vLLM tiers up; **no full pass yet** — run
`run.sh pass`, ~30 min per role):

| engine | load | GPU (this process) | partial p50 | final p50 / p95 | RTF (`bench asr`) | WER, 3 utts |
|---|---:|---:|---:|---:|---:|---:|
| `nemo_speech_stream` (EN q8_0) | 0.249 s | 1,096 MiB | ~0 s | 0.014 / 0.015 s | 0.032 | 0 / 66 words |
| `nemo_speech_tdt` (TDT v3 q8_0) | 0.252 s | 978 MiB | n/a | 0.042 / 0.260 s | 0.0028 | 1 / 66 words |

Three things that are not obvious from the contract:

1. **The CLI is not the streaming instrument.** `transcribe --stream` really
   does chunk at 160 ms internally but prints **no partials** for a file input
   — only the final. Interim results exist solely on the C ABI
   (`recognition_options.interim_results`), which is what the adapter uses.
   `--live` is the only CLI path that prints them.
2. **The EOU signal is rule-based, not learned.** There is **no NVIDIA GGUF of
   `parakeet_realtime_eou_120m-v1`** (that repo ships `.nemo` only and the
   model is not in `model-index.json`), and mudler's GGUF of it is rejected by
   name: `Unknown general.architecture='parakeet'. Supported: 'asr'
   (preferred), 'parakeet-ctc'.` — the mirror image of the dialect finding in
   `scoping.md` §1/§7.1. What this engine has is a silence endpointer
   (`--adapter-opt endpointing=1 eou_ms=N`, default 800 ms). On LibriSpeech it
   fires at internal pauses, **1.1–7.5 s before** end of speech, never after
   it; tightening it to 200 ms fires 4–8 times per utterance and costs 0 % →
   16.7 % WER. Part F's recordings are the only way to measure how far behind
   end of speech it lands.
3. **It takes WAV directly and needs no teardown hack.** No ffmpeg is involved
   at any layer, and `nemo_speech_asr_destroy` returns cleanly — unlike
   parakeet.cpp, whose adapter must `os._exit(0)` to dodge a CUDA static
   destructor abort. No `cudaSetDevice` OOM was seen in ~25 process starts in
   this window.

## The Part C measurement sequence (the twelve full passes)

Added by the measurement session, 2026-09-05 06:45–13:20 UTC. It ran every
Part C row as one full 200-utterance pass, sequential, one engine at a time,
60 s idle between passes, with both vLLM tiers up and untouched. Results:
`docs/results/04-stt-bakeoff.md` Part C and `bench/04/runs/TABLE.md`.

| file | what |
|---|---|
| `runs/drive.sh` | one pass with the pre/post checks the brief asks for: `free -h`, `/health` on :8000 and :8004 (it aborts if either is not 200), the tier PIDs and `nvidia-smi` into `<out>/pre-pass.txt`; then `run_pass.sh`; then the wall time and the per-utterance error count out of `utterances.jsonl` into `<out>/post-pass.txt` |
| `runs/orchestrate.sh` | the twelve passes in order, with the env each one needs, 60 s idle between them, and a rerun-once rule if a pass exceeds 5 % failed utterances (it never fired: every pass was 200/200, 0 errors) |
| `runs/mktable.py` | builds `runs/TABLE.md` from the pass directories: latencies from `summary.json`, WER from the `wer-*.txt` SUMMARY lines, memory from `free-before/after.txt` and `gpu.csv`, GPU power from the `gpu.csv` rows between `started_iso` and `ended_iso` |
| `runs/<engine>[-<variant>]/` | one directory per pass: `pre-pass.txt`, `free-before.txt`, `gpu.csv`, `stream_feed.log`, `utterances.jsonl`, `summary.json`, `hyps.tsv`, `wer-full.*`, `wer-under8s.*`, `free-after.txt`, `pass-summary.txt`, `post-pass.txt` |
| `runs/orchestrate.log` | the sequence's own log: start and end of each pass, its env, its rc and its error count |

```bash
# the whole sequence, from pass 1
bash bench/04/runs/orchestrate.sh 1
# or resume at pass N (1-indexed, in the order of the PASSES table in the script)
bash bench/04/runs/orchestrate.sh 7

# one pass on its own (identical to what orchestrate.sh does for that row)
export PARAKEET_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
export PARAKEET_MODEL=/home/ryan/build/parakeet-models/nemotron-3.5-asr-streaming-0.6b-f16.gguf
export PARAKEET_DEVICE=CUDA0 PARAKEET_LANG=en-US
bash bench/04/runs/drive.sh parakeet_stream parakeet_stream

PY=/home/ryan/venvs/nemo/bin/python \
  bash bench/04/runs/drive.sh nemo nemo --adapter-opt att_context=70,13

# regenerate the table after any pass
python3 bench/04/runs/mktable.py
```

The twelve rows, in the order they were run, with the interpreter and the
options each needs:

| # | outdir | `--engine` | `PY` | env / `--adapter-opt` |
|---|---|---|---|---|
| 1 | `runs/parakeet_stream` | `parakeet_stream` | `python3` | `PARAKEET_MODEL=…/nemotron-3.5-asr-streaming-0.6b-f16.gguf`, `PARAKEET_LANG=en-US` |
| 2 | `runs/parakeet_stream-eou120m` | `parakeet_stream` | `python3` | `PARAKEET_MODEL=…/realtime_eou_120m-v1-f16.gguf`, `PARAKEET_LANG=` (empty: English-only checkpoint) |
| 3 | `runs/parakeet_tdt` | `parakeet_tdt` | `python3` | `PARAKEET_TDT_MODEL=…/tdt-0.6b-v2-f16.gguf` |
| 4 | `runs/nemo` | `nemo` | `/home/ryan/venvs/nemo/bin/python` | `--adapter-opt att_context=70,13` (the checkpoint default) |
| 5 | `runs/nemo-att70x1` | `nemo` | `/home/ryan/venvs/nemo/bin/python` | `--adapter-opt att_context=70,1` (the latency dial) |
| 6 | `runs/nemo_canary` | `nemo_canary` | `/home/ryan/venvs/nemo/bin/python` | `--adapter-opt source_lang=en target_lang=en task=asr pnc=yes` (each as its own `--adapter-opt`) |
| 7 | `runs/onnx` | `onnx` | `/home/ryan/venvs/onnx/bin/python` | defaults (provider `cpu`; `summary.json` records `provider_actual`) |
| 8 | `runs/onnx_parakeet_tdt` | `onnx_parakeet_tdt` | `/home/ryan/venvs/onnx/bin/python` | defaults |
| 9 | `runs/ct2` | `ct2` | `/home/ryan/venvs/ct2/bin/python` | defaults (float16, `beam_size=1`, `language=en`, no VAD) |
| 10 | `runs/nemo_speech_stream` | `nemo_speech_stream` | `python3` | defaults (endpointing off) |
| 11 | `runs/nemo_speech_stream-eou` | `nemo_speech_stream` | `python3` | `--adapter-opt endpointing=1` (800 ms, the library default) |
| 12 | `runs/nemo_speech_tdt` | `nemo_speech_tdt` | `python3` | defaults |

`python3` is the system interpreter and is correct for the three ctypes-based
engines: `parakeet_cpp.py` and `nemo_speech.py` import nothing outside the
stdlib. Nothing was installed into it.

No adapter or engine was modified to complete any pass, so there is no diff to
record. Every pass finished 200/200 with zero errors and zero timeouts, so the
brief's ">5 % failures, rerun once" rule never fired.
## Part D — the contention runs

Added by the Part D session, 2026-09-05 13:28–14:37 UTC. Results:
`docs/results/04-stt-bakeoff.md` Part D and `bench/04/runs/partD/SUMMARY.md`,
which lists every file and derives every number in it.

```bash
# warm both tiers once, first
/home/ryan/venvs/vllm/bin/python bench/01/warmup.py
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py

# one engine, both arms (with-STT and no-STT), about 23 minutes
bash bench/04/runs/partD/run_part_d.sh <engine> [label]

# re-derive the table from the raw output without rerunning anything.
# Name all three labels: analyze.py's default list is the two engines only,
# so without them the parakeet_stream-run1 rows in analysis.json are not regenerated.
python3 bench/04/runs/partD/analyze.py parakeet_stream nemo_speech_stream parakeet_stream-run1
```

`run_part_d.sh` runs the task 03 r6 load twice per engine — once with
`stream_feed.py` looping the Part A manifest beside it, once with no STT
process alive — with `gpu_sample.sh` and box state either side of each arm, and
retries once on the `ggml_cuda_init` / `cudaSetDevice` OOM signature (it never
fired). It never restarts or reconfigures either tier.

## Part F — the far-field passes

Added by the Part F session, 2026-09-05 06:11–15:26 UTC. Corpus preparation and
how to redo it: `bench/04/corpus-far/README.md` (the run record, with every
command and checksum, is `corpus-far/CORPUS.md`). Results:
`docs/results/04-stt-bakeoff.md` Part F and `bench/04/runs/partF/TABLE.md`.

```bash
# the two manifests from nothing (downloads 33.5 GB; see corpus-far/README.md)
python3 bench/04/corpus-far/select_voices.py
python3 bench/04/corpus-far/select_slurp.py
python3 bench/04/corpus-far/to_wav.py --corpus voices   # then --verify
python3 bench/04/corpus-far/to_wav.py --corpus slurp    # then --verify

# the seven engines over both manifests, unpaced (WER only), sequential
bash bench/04/runs/partF/orchestrate.sh          # resume at pass N: orchestrate.sh N

# the paced 20-file check and the transcript comparison
bash bench/04/runs/partF/paced_check.sh

# the table
python3 bench/04/runs/partF/mktable.py

# one pass on its own (identical to what orchestrate.sh does for that row)
MANIFEST=bench/04/corpus-far/voices/manifest.tsv \
  bash bench/04/runs/drive.sh nemo partF/voices/nemo \
  --adapter-opt att_context=70,13 --no-pace --gap 0

# one per-group table (room, distractor, mic) on its own
python3 bench/04/corpus-far/wer_by_group.py \
  --per-utt bench/04/runs/partF/voices/nemo/per_utt.csv \
  --manifest bench/04/corpus-far/voices/manifest.tsv \
  --group room --group distractor --group mic
```

Part F reports **WER only**: its passes are `--no-pace`, so their latency fields
are meaningless by construction and are labelled `unpaced` in `summary.json`.
The latency columns in `runs/partF/TABLE.md` are Part C's, carried over.
