# bench/05 — the TTS bake-off

Scripts, raw output, logs and the listening set for
`docs/tasks/05-tts-bakeoff.md`. Results go to
`docs/results/05-tts-bakeoff.md`; every row there is reproduced by a command
in this file.

> This README is shared. Part A owns the text-set, reference-voice and
> instrument sections, Part B owns the harness sections, and each engine
> appends its own section under "Per-engine notes". Append; do not rewrite
> someone else's section.

| file | part | what it is |
|---|---|---|
| `text/` | A | the 40-item text manifest, its generator and its README. `text/manifest.tsv` is the one input every pass reads. |
| `ref/` | A | the reference voice clip, the same-speaker control and the different-speaker floor. |
| `fidelity.py` | A | speaker-embedding cosine similarity: the clone-fidelity instrument. |
| `intelligibility.py` | A | every item back through the task 04 NeMo-Speech.cpp adapter, scored by `bench/04/wer.py`. |
| `tts_feed.py` | B | the streaming harness: feeds one engine on a simulated 9 tok/s decode schedule and records time to first audio, RTF, underruns, granularity, and the assembled WAV. |
| `adapters/` | B | one adapter per engine behind a common interface. `base.py` is the contract, `README-adapters.md` the prose version, `mock.py` a working example that needs no engine. |
| `gpu_sample.sh` | B | task 02's 1 Hz sampler, byte-identical (`diff bench/02/gpu_sample.sh bench/05/gpu_sample.sh` is empty). Run alongside every full pass. |
| `run_pass.sh` | B | one full pass: `free -h`, the sampler, the harness, both instruments, a `pass-summary.txt`. |
| `scoping.md` | C | each candidate scoped before it is built. |
| `scoping-fish-sglang.md` | C | scoping only, for Fish S2 on the `sglang-omni` path. Nothing was pulled, built, run or changed on this box for it. |
| `engines/` | C | build logs and per-engine working directories. |
| `listen/<engine>/` | A–C | the listening set Ryan ranks: `NN-<slug>.wav`, identical names across engines, plus `listen/INDEX.md`. |
| `listen/RANKING.md` | C | **Ryan's ranking of the listening set, his words verbatim.** It is the source of record for the "Ryan's ranking" row of `runs/TABLE.md`. |
| `runs/` | B–D | one directory per pass. |
| `logs/` | all | box state, versions, and anything that is not a run. |

## Part A — the manifest, the reference and the two instruments

```bash
# regenerate the 40-item manifest and diff it against the committed file
python3 bench/05/text/make_text.py --check          # -> identical

# rebuild the reference, same-speaker control and different-speaker floor
python3 bench/05/ref/make_ref.py

# the fidelity instrument's self-test (ref vs itself, same speaker, the floor)
/home/ryan/venvs/nemo/bin/python bench/05/fidelity.py --self-test

# the intelligibility instrument's self-test (three LibriSpeech clips)
python3 bench/05/intelligibility.py --self-test

# either instrument over one finished listening folder
/home/ryan/venvs/nemo/bin/python bench/05/fidelity.py \
    --ref bench/05/ref/voice.wav --floor bench/05/ref/other-7021.wav \
    --items bench/05/listen/<engine> --out bench/05/runs/<engine>/fidelity.csv
python3 bench/05/intelligibility.py --items bench/05/listen/<engine> \
    --manifest bench/05/text/manifest.tsv \
    --out bench/05/runs/<engine>/intelligibility
```

**The reference every engine cloned is `ref/voice.wav`** (Ryan's clip, arrived
after Part A was written — `ref/PROVENANCE.md`). `ref/ref-librispeech-5105.wav`
is the Part A stand-in and survives only as Kokoro's second fidelity column;
`ref/README.md` was written before the clip arrived and still describes the
stand-in.

## The harness

```bash
# validate the harness itself, with no engine installed
python3 bench/05/tts_feed.py --dry-run --manifest bench/05/text/manifest.tsv \
    --limit 5 --out bench/05/runs/dryrun

# usage of the no-engine mock, no manifest needed
python3 bench/05/tts_feed.py --dry-run

# a smoke pass while bringing an engine up
python3 bench/05/tts_feed.py --engine kokoro \
    --manifest bench/05/text/manifest.tsv --limit 5 \
    --out bench/05/runs/kokoro-smoke --listen-dir bench/05/runs/kokoro-smoke/listen

# the full pass: sampler, harness, listening folder, both instruments
bash bench/05/run_pass.sh kokoro bench/05/runs/kokoro-full

# recompute the metrics of a finished pass without rerunning it
python3 bench/05/tts_feed.py --metrics-only bench/05/runs/kokoro-full
```

Options: `--engine NAME` (an adapter under `adapters/`), `--manifest TSV`,
`--limit N`, `--limit-ids FILE`, `--out DIR`, `--listen-dir DIR`,
`--metrics-only PATH`, `--no-wav`, `--tok-per-s 9`, `--words-per-token
0.75`, `--pace-count plain|tagged`, `--no-pace`, `--prebuffer-ms 100`,
`--underrun-eps 0`, `--gap 0.5`, `--poll-ms 5`, `--done-timeout 60`,
`--adapter-opt K=V` (repeatable), `--note TEXT`, `--dry-run`, `--quiet`.
Stdlib only; an engine client is imported lazily, inside its adapter, so
`--dry-run` works on a box with no TTS installed.

**How the text is fed.** `text_tagged` is split into sentences once,
bracket-aware, so an inline `[happy]` tag or a `[long pause]` never
splits a sentence and never becomes one. The first sentence is sent
immediately and starts the clock; sentence *k* is sent at the time its last
token would have been decoded by an LLM at **9 tok/s** with **tokens =
words / 0.75** — so a 30-word second sentence is sent 4.44 s after the
first. Words are counted on the tag-stripped sentence (`--pace-count
tagged` counts the tags too), and the split happens on the canonical tagged
text before any adapter sees it, so **every engine is paced on exactly the
same schedule** whatever form `adapter.map_text()` hands it. One clock
throughout, `time.monotonic()`; every wall time in the JSONL is seconds
since that item's first text send. Between sentences the harness drains the
adapter's events every 5 ms.

**What it derives, per item.**

- **time to first audio** — the first audio chunk's arrival minus the first
  text send. Measured against text, not against an engine call.
- **real-time factor** — total synthesis wall (last audio arrival minus
  first text send) over total audio seconds. It *includes* the simulated
  decode wait, which is what the gateway lives with; `rtf_gen` beside it
  (last audio minus first audio) is the engine-only reading.
- **underruns** — against a playback clock started at the first chunk plus
  100 ms. The player consumes the buffer in real time and stalls when it is
  empty; a chunk that arrives after the buffer emptied is one underrun and
  the gap is the silence the speaker would have emitted. Each gap is given a
  cause: **`engine`** if the engine still held unrendered text when the
  buffer ran dry, **`text_pace`** if the harness had simply not reached the
  next sentence's scheduled send. Both are counted, both are reported, and
  only `engine_gap_s` is a fact about the engine.
- **chunk granularity** — the median chunk duration in ms. For an engine
  that returns one WAV per sentence (`streaming = False`) this is the
  sentence length and the summary prints `[one WAV per sentence]`.
- **the listening WAV** — every chunk's PCM concatenated to
  `<listen-dir>/<NN>-<slug>.wav`, PCM16 mono at the rate the chunks declare.
  The harness never resamples; there is no ffmpeg and no sox on this box.

Per-engine summary: TTFA p50/p95, RTF p50, underruns (items, events, gap
seconds, split by cause), granularity, errors, `load_s`. p50 and p95 are
linear-interpolated percentiles, the same `pct()` as `bench/03/loadgen.py`
and `bench/04/stream_feed.py`, so task 05's percentiles are the same
statistic as the earlier tasks'.

Outputs in `--out DIR`: `items.jsonl` (one record per item),
`summary.json`, `summary.txt`. `--metrics-only PATH` recomputes both
summaries from an existing `items.jsonl` with no engine loaded, so a metric
definition can be corrected after a pass without rerunning it.

## `run_pass.sh`

```bash
bash bench/05/run_pass.sh <engine> <outdir> [extra tts_feed args...]
```

`free -h` before → `gpu_sample.sh` at 1 Hz → `tts_feed.py` → sampler off →
`free -h` after → `fidelity.py` → `intelligibility.py` → `pass-summary.txt`.
The listening set goes to `bench/05/listen/<engine>/` by default, so the
file names are identical across engines. Environment: `MANIFEST`,
`LISTEN_DIR`, `REF`, `FLOOR`, `PY` (the harness's interpreter — set it to an
engine's venv if the client needs one), `TOOL_PY`, `SAMPLE_S`, `NO_GPU`,
`SKIP_TOOLS`, `FIDELITY_CMD`, `INTEL_CMD`. It reads each instrument's
`--help` once and uses the flag names it advertises; if an instrument is not
there yet the pass records that it was skipped and carries on. It never
touches Tier A or Tier B.

## Writing an adapter

`adapters/README-adapters.md` is the contract. In short: one module,
`adapters/<name>.py`, defining `build(**opts) -> Adapter` with `load()` (the
model load, timed once as `load_s`), `open(item)`, `feed_text(piece,
is_final)`, `events()`, `close()`, optionally `shutdown()`, plus
`map_text()` and `tag_map()` for the emotion tags; class attributes `name`,
`streaming`, `native_rate`, `emotion_control`, `version`. Events are
`{"type": "audio", "pcm", "sample_rate", "wall_s"}` and `{"type": "done",
"wall_s"}`, with `wall_s` stamped with `time.monotonic()` in whatever thread
the engine calls back on. `feed_text()` and `events()` must return promptly
or the harness's schedule, not the engine's latency, is what the run
measures. Engines that return one WAV per sentence subclass `BatchAdapter`
and implement `synth()`. Engine clients are imported inside `load()`, never
at module import time. Expected file names: `kokoro.py`, `fish_omni.py`, and
the two the scoping names.

## Artefacts that are not in the repo, and how to get them back

Two Kokoro model files are deliberately **not committed**; the adapter needs
both and both come from the pinned revision
`onnx-community/Kokoro-82M-v1.0-ONNX@1939ad2a8e416c0acfeecc08a694d14ef25f2231`
(`engines/kokoro/BUILD.md` §4).

| file | why not committed | how to get it |
|---|---|---|
| `engines/kokoro/model/kokoro-v1.0.onnx` | a symlink into this box's HF cache; the 325 MB graph itself is never in the repo | recreated by `dl.py` below |
| `engines/kokoro/model/voices-v1.0.npz` | 27 MB of derived binary, regenerated exactly from the pinned revision | the two commands below |

```bash
# 1. fetch the 58 pinned files (model.onnx, config.json, tokenizer.json and the
#    55 raw voice vectors) into the HF cache and write engines/kokoro/model/
python3 bench/05/engines/kokoro/dl.py

# 2. repack the 55 raw voice files into the one npz kokoro-onnx wants.
#    Each voices/<name>.bin is 522,240 B = 510 x 1 x 256 float32.
python3 - <<'EOF'
import glob, os, numpy as np
src = sorted(glob.glob(os.path.expanduser(
    "~/.cache/huggingface/hub/models--onnx-community--Kokoro-82M-v1.0-ONNX/"
    "snapshots/1939ad2a8e416c0acfeecc08a694d14ef25f2231/voices/*.bin")))
voices = {os.path.basename(f)[:-4]:
          np.fromfile(f, dtype=np.float32).reshape(-1, 1, 256) for f in src}
np.savez("bench/05/engines/kokoro/model/voices-v1.0.npz", **voices)
print(len(voices), "voices")   # 55; sha256 of the archive:
                               # c3bf79648d4d8b7874b992e1cc6275688e7881f0818ec6ed8e7255c32d05ba11
EOF
```

**The adapter's default paths** are in `adapters/kokoro.py`:
`DEFAULT_MODEL = engines/kokoro/model/kokoro-v1.0.onnx` and
`DEFAULT_VOICES = engines/kokoro/model/voices-v1.0.npz` (lines 42-43). Both are
overridable per run without editing anything:

```bash
python3 bench/05/tts_feed.py --engine kokoro \
    --adapter-opt model=/path/to/kokoro-v1.0.onnx \
    --adapter-opt voices=/path/to/voices-v1.0.npz
```

`bench/05/.gitignore` is what keeps the two out of the commit; delete the
entries if a future task decides to carry them.

**A note on paths in the raw records.** Where a captured log or a JSON field
pointed at the working session's temporary directory, the path was rewritten to
the literal `$SCRATCH` before commit. Nothing measured depends on it; the
directory is gone.

## Per-engine notes

<!-- Each engine agent appends its own section here: the venv or container,
     the model repo and revision, the --adapter-opt values its pass used,
     the build result, and anything heard in the listening set that the
     numbers do not show. Append; do not rewrite someone else's. -->


### Part C passes — the four listening folders (pass agent, 2026-09-05)

> Appended by the Part C pass agent. It ran the paced 40-item pass for
> `fish_omni`, `cosyvoice` and `qwen3_tts`, re-ran Kokoro's fidelity column
> against the new reference, and built `listen/levels.tsv`. It did not rerun
> Kokoro's pass and it did not modify `tts_feed.py`, `base.py`, `kokoro.py` or
> any `engines/*/serve.sh`.

| file | what it is |
|---|---|
| `listen/levels.py` | per-item RMS dBFS, peak, peak dBFS and full-scale sample count for every WAV in every `listen/<engine>/`, written to `listen/levels.tsv`. Stdlib `wave` + `math` only. **It measures; it never normalises** — the brief requires Ryan to hear each engine's actual output level, and level is part of what an engine does with an emotive tag. |
| `listen/levels.tsv` | its output: `engine, id, file, rate, seconds, rms_dbfs, peak, peak_dbfs, clipped_samples, clipped_pct, clipping`. |
| `logs/partC/adapter-fixes.diff` | the only changes this pass made to files it did not create: the odd-byte carry and the ordered single worker in `fish_omni.py` / `cosyvoice.py` / `qwen3_tts.py`. Both are explained in `docs/results/05-tts-bakeoff.md` Part C. |
| `logs/partC/box-*.txt` | `free -h`, `MemFree`, `MemAvailable`, swap and `/health` for all servers, before and after every serve and every pass. |
| `runs/TABLE.md` | the per-engine table. |
| `runs/fish_omni-oddbyte-invalid/`, `runs/fish_omni-interleaved-invalid/` | the two Fish passes that were thrown away, each with a `WHY-INVALID.txt` naming the bug it found. Their timing columns are reproduced by the valid pass. |

```bash
# one engine's pass, as it was actually run
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python PY=python3 \
    bash bench/05/run_pass.sh fish_omni bench/05/runs/fish_omni

# the levels report over every listening folder
python3 bench/05/listen/levels.py

# refresh the item table in listen/INDEX.md (engine notes are preserved)
python3 bench/05/listen/make_index.py
```

**`REF` and `FLOOR` must be set.** `run_pass.sh` defaults `REF` to the newest
`ref/ref-*.wav`, which is the LibriSpeech stand-in; every engine in this task
clones `ref/voice.wav`, so the fidelity column has to be pointed at it or it
scores each engine against a speaker it was never asked to imitate.

## Part D — the turn, end to end

> Part D owns this section and the two files it names. It is appended rather
> than folded into the shared table at the top of this README; append below
> it, do not rewrite it.

| file | what it is |
|---|---|
| `turn.py` | one turn: the task 03 r6 interactive request to Tier A, streamed, split into sentences as the tokens arrive, each sentence fed to the TTS adapter the moment it is complete. Ten turns 30 s apart. |
| `run_part_d.sh` | the three arms for one engine — with the r6 ambient load, idle, and `--no-tts` with the load — plus the 1 Hz sampler and `SUMMARY.md`. |

```bash
# one engine, the whole of Part D (~17 min: 3 x 5 min of turns, 60 s idle,
# 30 s of load settling per loaded arm). The engine's server must be up.
bash bench/05/run_part_d.sh kokoro bench/05/runs/partD/kokoro

# an engine whose client needs its own interpreter
PY=/home/ryan/venvs/fish/bin/python ADAPTER_OPT="url=http://127.0.0.1:8010" \
    bash bench/05/run_part_d.sh fish bench/05/runs/partD/fish

# one arm on its own
python3 bench/05/turn.py --engine kokoro --turns 10 --period 30 \
    --out bench/05/runs/partD/kokoro/idle

# the LLM-only pair, no synthesis at all
python3 bench/05/turn.py --no-tts --turns 10 --period 30 \
    --out bench/05/runs/partD/no-tts

# validate the whole path with no engine and no load (2 real Tier A requests)
python3 bench/05/turn.py --engine mock --turns 2 --period 5 \
    --out bench/05/runs/partD/smoke
```

**The request** is task 03's r6 interactive fire, built by importing
`bench/03/loadgen.py` rather than by copying it:
`build_interactive_messages(rng, 500)` for the 16k stable system prefix and
the volatile room / self / recall / user tail, and `align_filler()` /
`set_interactive_prefix()` for `--align-prefix 1600`. The padding is
deterministic, so the prefix `turn.py` sends is byte-identical to the one the
r6 load's own interactive stream sends and both hit the same prefix-cache
block. On the wire: `priority: 0`, `chat_template_kwargs {"enable_thinking":
false}`, `max_tokens 150`, `stream: true`, `stream_options
{"include_usage": true}` — `loadgen.LoadGen.fire` exactly. Turn *k*'s tail is
seeded `stream_seed("interactive", k + --seed-offset)`, the loadgen seeding
with an offset (default 1,000,000), so the tail varies per turn **and** is
never a tail a concurrently running load has already sent; a repeated tail
would be served from cache and would not be a turn.

**The TTS side** is the Part B harness's, by import: `load_adapter()` resolves
`--engine NAME` to `adapters/NAME.py` lazily, `split_sentences()` is the same
bracket-aware splitter, `Feeder._drain()` the same chunk bookkeeping and
`derive()` the same audio seconds, granularity and underruns. Only the pacing
differs, and that is the point — `tts_feed.py` sends sentence *k* when a
**simulated** 9 tok/s decoder would have finished it, `turn.py` sends it when
Tier A **actually** finished it. A sentence counts as complete when the
splitter, run over everything received so far, yields more than one piece:
the trailing piece is always held back, so `3.` is never mistaken for the end
of a sentence before the `5` arrives.

**The clock** is `time.monotonic()` zeroed at the wall time the request was
sent — the brief's "end of prompt". Every `*_s` in `turns.jsonl`, every audio
chunk's arrival included, is seconds after it, so `ttfa_s` *is* end of prompt
to first audio with no second subtraction anywhere.

Per turn: `llm_ttft_s` (send → first content token, loadgen's definition),
`first_sentence_s`, `first_audio_s`, `last_token_s`, `last_audio_s`,
`tail_latency_s` (last token → last audio), `decode_tok_s`, the prompt /
cached / uncached / completion token counts, every sentence with the wall it
completed and the wall it was fed, every chunk, and the reply text.
`summary.json` / `summary.txt` carry p50/p95/mean/min/max of each.

**`decode_tok_s` is `completion_tokens / (llm_total_s - llm_ttft_s)`**, where
`llm_total_s` is measured to the moment the SSE stream closed, not to the end
of the turn. With an engine attached the turn runs on past the last token
while the engine finishes the last sentence; charging that to the decoder
would invent a synthesis cost Tier A never paid. `decode_tok_s_content`
(last token − first token) sits beside it.

`--no-tts` runs the identical turn with no adapter loaded at all — the reply
is still split into sentences, so `first_sentence_s` is still recorded. The
`with-load` and `no-tts-with-load` arms are therefore a like-for-like pair
and are what the "what synthesis costs Tier A" sentence is computed from.

Options: `--engine NAME`, `--no-tts`, `--adapter-opt K=V` (repeatable),
`--turns 10`, `--period 30`, `--warmup-turns 0`, `--out DIR`,
`--base-url http://127.0.0.1:8000/v1`, `--model tier-a`, `--api-key`,
`--tail-tokens 500`, `--align-prefix 1600` (0 turns it off),
`--max-tokens 150`, `--thinking`, `--seed-offset`, `--no-wav`,
`--prebuffer-ms 100`, `--underrun-eps 0`, `--poll-ms 5`,
`--done-timeout 60`, `--timeout 120`, `--note TEXT`, `--quiet`. Stdlib only:
`bench/03/loadgen.py` imports `httpx` lazily inside its own runner, and the
chat stream here is `http.client`, so `turn.py` runs on whatever interpreter
the engine's adapter needs.

`run_part_d.sh <engine> <outdir>` writes `with-load/`, `idle/`,
`no-tts-with-load/` (each with `turns.jsonl`, `summary.json`, `summary.txt`,
`turn.log`, `gpu.csv`, `box-before.txt`, `box-after.txt`, `times.txt`,
`audio/`), `engine-check.txt`, `run-meta.txt` and `SUMMARY.md` — the three
arms side by side plus the brief's two sentences with their inputs. It
refuses to start unless both tiers answer `/health` and, for an engine whose
adapter declares a server URL, unless something is listening on that URL's
port (an in-process adapter such as Kokoro has no port and says so). It never
starts, stops or configures an engine or a tier. Environment: `PY` (the
interpreter for `turn.py`), `PY_LOAD`, `TURNS`, `PERIOD`, `IDLE`, `SETTLE`,
`SLACK`, `ENGINE_URL`, `ADAPTER_OPT`, `NO_GPU=1`, `SKIP_LOAD=1`.

**The ambient load is r6 run as is.** `bench/03/loadgen.py` has no option to
turn its interactive stream off — `--route` takes `ambient|scene|floor` only
(`interactive=a` is accepted and ignored, `interactive=b` is refused) and the
interactive period is the constant `PERIOD_INTERACTIVE`, not a flag. Patching
a task 03 script that task 03's published results depend on was not worth it,
so the load carries its own 30 s interactive fire (priority 0, 150 tokens) on
Tier A **in addition to** ambient + scene on A and floor on B. Both loaded
arms carry the identical load, so the synthesis-cost pair is unaffected; the
`with-load` vs `idle` comparison is against a load slightly heavier than
"ambient only". Each arm records this verbatim in `load-note.txt` and
`SUMMARY.md` repeats it.

**Validation, 2026-09-05 ~18:05Z, Tier A PID 2167803, no ambient load**
(`--engine mock`, so the TTS side is the mock adapter's known schedule and
only the Tier A numbers are real). The box was not empty: a Part C agent had
vLLM-Omni engines resident and was starting more, so these are "quiet box,
somebody else building" and not an idle baseline:

```
python3 bench/05/turn.py --engine mock --turns 2 --period 5
  LLM TTFT p50 0.740 s (0.610 / 0.870)   decode 10.21 tok/s
  first sentence complete p50 2.937 s    first audio p50 3.194 s
  sentences split live: 2 and 3 per turn, each fed 2-3 ms after it completed
  first audio 254 ms after sentence 1 was fed = the mock's first_chunk_delay_s

python3 bench/05/turn.py --no-tts --turns 2
  LLM TTFT p50 0.482 s (0.468 / 0.496)   decode 10.83 tok/s
```

An earlier `--no-tts` pair the same evening read TTFT p50 **0.749 s**, which
is task 04 Part D's idle 0.74 s to the millisecond.

`run_part_d.sh` itself was exercised end to end with `--engine mock` and
`SKIP_LOAD=1 NO_GPU=1 TURNS=2 PERIOD=5 IDLE=2`: all three arms ran, and
`engine-check.txt` (which took the in-process branch, Kokoro-style, since
`mock.py` declares no server URL), `times.txt`, `box-*.txt`, `run-meta.txt`
and `SUMMARY.md` were all produced. Its Tier A numbers are **not** a
baseline — a Part C agent was starting vLLM-Omni engines on the box during
it, and TTFT and decode degrade across its three arms accordingly. That is
itself the reason Part D's three arms must be run back to back on a box
nobody else is building on. **No engine pass and no ambient load were run.**

### Part D was run for real on 2026-09-05

The paragraph above describes the mock validation only. The measured Part D is
now in the repo: **Fish s2-pro** (baseline) and **Qwen3-TTS** (best TTFA,
shipped chunking), three arms each, `TURNS=10 PERIOD=30`, one engine resident
at a time, on a box nobody else was building on between 19:26 and 20:20 UTC.
60 turns, 0 errors. Both tiers `/health` 200 before and after every arm and
never signalled.

- `bench/05/runs/partD/SUMMARY.md` — both engines side by side, the method,
  the load caveat, the four required sentences.
- `bench/05/runs/partD/<engine>/SUMMARY.md` — as `run_part_d.sh` wrote them.
- `bench/05/logs/partD/` — serve, warm and stop records for both engines.
- `docs/results/05-tts-bakeoff.md` `## Part D`.

Two addenda taken while the engines were already up, observation only:
`bench/05/runs/drift/README.md` (Qwen3-TTS render drift and `seed`) and
`bench/05/runs/fish-util/README.md` (what bounds Fish's RTF ≈ 2.1).

`run_part_d.sh` was changed by one line for that run: its `box()` had Tier A's
pre-Part-C PID hard-coded, and now reads `${TIER_A_PID:-4086353}` /
`${TIER_B_PID:-1176880}`. `turn.py` and both adapters are unmodified.

### The fifth engine: `qwen3_tts_fq` (faster-qwen3-tts container)

> Appended by the fifth-engine agent, 2026-09-05 20:24–20:37 UTC, after Part D
> was finished and `:8010`–`:8012` were clear. It is the **same weights** as
> PICK B (`Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b2543…`) behind a different
> runtime, so columns 4 and 5 of `runs/TABLE.md` are a runtime comparison at
> fixed weights. Nothing in columns 1–4 was re-measured or edited for it.

| file | what it is |
|---|---|
| `engines/qwen3_tts_fq/serve.sh` | `start` / `wait` / `stop` / `status` / `logs` / `exec` for the container on host `:8013`. GPU over CDI (`--device nvidia.com/gpu=all`), no `nvidia-ctk runtime configure`, no sudo. Weights, `bench/05/ref` and `config/` are bind mounts; nothing is baked and nothing is downloaded at start. |
| `engines/qwen3_tts_fq/BUILD.md` | the image digest, what was read out of the container, the three findings and the one start failure (a `..` too few in `serve.sh`, since fixed). |
| `engines/qwen3_tts_fq/config/` | `run_server.py` verbatim from the packaging repo, `voices.json`, and `speakers/` where the server writes its own cached ICL `.pt`. |
| `adapters/qwen3_tts_fq.py` | the adapter. It reads `GET /openapi.json` at load time, finds no `instruct` field, sets `emotion_control = "none"` and records each tag's `would_have_been` string. |
| `runs/qwen3_tts_fq/`, `listen/qwen3_tts_fq/` | the pass and its forty WAVs. |
| `scoping.md` § "Fifth engine: faster-qwen3-tts (GB10 image)" | the scoping, including the image-tag / changelog gap that removes the emotion control. |

```bash
# serve, then wait for /health
bash bench/05/engines/qwen3_tts_fq/serve.sh start
bash bench/05/engines/qwen3_tts_fq/serve.sh wait

# the pass, exactly as it was run
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
    bash bench/05/run_pass.sh qwen3_tts_fq bench/05/runs/qwen3_tts_fq

bash bench/05/engines/qwen3_tts_fq/serve.sh stop
```

### The `ADAPTIVE=1` Qwen3-TTS variant

`runs/qwen3_tts-adaptive/` — the same server restarted with
`codec_chunk_adaptive`, one extra paced pass, **numbers only** (`--no-wav`), so
there is no fifth-and-a-half listening folder. The ranked folder is
`listen/qwen3_tts/`, from the shipped chunking.

```bash
ADAPTIVE=1 PATH=/home/ryan/venvs/qwen3-tts/bin:/usr/local/cuda/bin:$PATH \
  FA3=1 GPU_MEM_UTIL=0.10 DETACH=1 bench/05/engines/qwen3_tts/serve.sh
REF=bench/05/ref/voice.wav FLOOR=bench/05/ref/other-7021.wav \
TOOL_PY=/home/ryan/venvs/nemo/bin/python \
    bash bench/05/run_pass.sh qwen3_tts bench/05/runs/qwen3_tts-adaptive --no-wav
```

### The two Part D addenda, and the ranking

| file | what it is |
|---|---|
| `runs/drift/README.md` + `runs/drift/qwen3_tts/` | addendum (A): four renders of manifest item 05 on vLLM-Omni, two unseeded and two at `seed: 1234`, with the pairwise TitaNet-L cosines. `seed` does not make it deterministic here. |
| `runs/drift/qwen3_tts_fq/README.md` + its renders | the same question on the container runtime: manifest item 31, three renders at one per-voice seed and one at another. Byte-identical three for three. Read the two together. |
| `runs/fish-util/README.md` | addendum (B): what bounds Fish's RTF ≈ 2.1 — the 1 Hz and 200 ms utilisation samples, the precision the two stages run at, and the in-tree high-concurrency recipe that was **not** enabled. |
| `listen/RANKING.md` | Ryan's ranking, verbatim, folded into `runs/TABLE.md`. |

Both addenda and the fifth engine are **amendments the planning session added
after the brief was written**; all three are observation or scoping, nothing
was tuned for them, and no Part C or Part D number was re-measured.
