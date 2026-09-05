# Writing an engine adapter for `bench/04/stream_feed.py`

Task 04, Part B. The harness (`bench/04/stream_feed.py`) knows nothing about
any STT engine. It reads a WAV, hands it over in 80 ms PCM16 chunks at
wall-clock pace, and writes down what came back and when. Everything
engine-specific lives in one file here, `adapters/<name>.py`, and
`--engine <name>` is what loads it.

The executable contract is `adapters/base.py`; this file is the prose
version. `adapters/mock.py` is a complete, working example (it echoes the
reference on a schedule of fake delays) and is the thing to read next.

Expected module names, one per Part C candidate:

| module | engine | streaming? |
|---|---|---|
| `mock.py` | none — validates the harness itself | yes (and `batch=1`) |
| `parakeet_cpp.py` | the baseline: parakeet.cpp, nemotron cache-aware 0.6B streaming; the TDT 0.6B rescore as a second, batch-only adapter or an option | yes |
| `nemo_cache_aware.py` | NVIDIA NeMo cache-aware streaming; a Canary-class model batch-only | yes |
| `onnx_sherpa.py` | the same models through ONNX Runtime CUDA / sherpa-onnx | yes |
| `ctranslate2_whisper.py` | Whisper large-turbo through CTranslate2 | no, batch-only |

`adapters/__init__.py` has an alias table (`parakeet` → `parakeet_cpp`,
`whisper` → `ctranslate2_whisper`, …); add yours there if the natural
command-line name differs from the file name.

## The five methods

```python
from .base import Adapter, now          # now() is time.monotonic()

class MyAdapter(Adapter):
    name = "my_engine"
    streaming = True        # False for a batch-only engine
    emits_eou = False       # True only if the engine has its own endpoint signal
    version = None          # engine/model version string, recorded in summary.json

    def load(self):                      # once per run, before the clock starts
    def open(self, utt=None):            # once per utterance
    def feed(self, chunk, audio_time_end_s):   # 80 ms of PCM16 mono LE
    def end_of_speech(self):             # the last chunk has been sent
    def events(self):                    # yield what has arrived; never block
    def close(self):                     # once per utterance, errors included
    def shutdown(self):                  # optional, once at the end of the run

def build(**opts) -> Adapter:            # the factory the harness calls
    return MyAdapter(**opts)
```

`build(**opts)` receives whatever `--adapter-opt k=v` gave, with `int`,
`float` and `true/false` already coerced. Put the model path, the beam size,
the device and so on there, and record their defaults in the module
docstring — the summary.json copies `opts` verbatim, so a run says what it
was configured with.

Rules the harness depends on:

- **Import the engine client lazily.** No `import nemo` at module top level.
  Import inside `load()` (or a helper it calls). The harness imports exactly
  one adapter module per run, but `--dry-run` and `--help` must keep working
  on a box where nothing is installed, and a broken engine must break one
  `--engine`, not the harness.
- **`load()` is where the model load goes**, not `open()`. `load()` is timed
  once and reported as `load_s`; `open()` is inside the measured window.
- **`feed()` must return fast** — well under one chunk, 80 ms. If the engine
  call is synchronous and slow, hand the chunk to a worker thread and return.
  A blocking `feed()` makes the harness late with the next chunk, which
  shows up as `chunk_late_s` in the record and quietly corrupts every
  latency in the run.
- **`events()` must not block.** It is polled every 5 ms. Return an iterator
  over whatever has arrived since the last call — typically drain a
  `queue.Queue` with `get_nowait()` — and return immediately when empty.
- **Stamp `wall_s` yourself** with `time.monotonic()` in the callback that
  receives the engine's output. If you leave it out, the harness stamps the
  event when `events()` handed it over, which adds up to one 5 ms poll to
  every number.
- **Raise on failure.** The harness records the exception in that
  utterance's JSONL record, calls `close()`, and continues with the next
  utterance. Do not swallow errors and return an empty final: that scores as
  a perfect deletion in WER and hides the failure.

## `--no-pace`: your adapter must not care

Part F added `stream_feed.py --no-pace`, which feeds the same 80 ms chunks
with the same `audio_time_end_s` values but with no wall-clock sleep between
them, for WER-only passes over long corpora. A correct adapter needs no
change: `feed()` is called back to back instead of every 80 ms, and
`events()` is polled after each `feed()` rather than every 5 ms in between.
An adapter that *does* behave differently is telling you something real about
itself — it is timing-dependent, and its paced numbers depend on the feeder's
schedule rather than on the audio. (`adapters/mock.py` is deliberately such a
thing: it emits on a schedule of fake wall-clock delays, so unpaced it drops
partials. Real engines' finals were checked, engine by engine, against a
paced run on the same utterances.) Every latency the harness reports in an
unpaced run is meaningless and is labelled `"pacing": "unpaced"` in
`summary.json`; do not quote one.

## The event

`events()` yields plain dicts:

```python
{"type": "partial",        # "partial" | "final" | "eou"
 "text": "turn to your",   # the hypothesis ("" for an eou)
 "audio_time_s": 0.96,     # audio seconds this event covers (None if unknown)
 "wall_s": now()}          # time.monotonic() when the engine produced it
```

- `partial` — an intermediate hypothesis. Emit every one the engine gives;
  the harness pools them all for the partial-latency percentiles.
- `final` — the last hypothesis. At most one; the harness stops waiting for
  the utterance when it sees one (and gives a 50 ms grace for a trailing
  `eou`). It is the text that goes into `hyps.tsv` and therefore into WER.
- `eou` — the engine's own end-of-utterance / endpoint decision, if it makes
  one. Emit it when the engine says so, never when the harness stops
  feeding: the point of the measurement is how far behind end of speech the
  engine's own signal lands, because the gateway's turn-end rules take it as
  a vote.

`audio_time_s` is what makes partial latency mean anything: it is how much
of the utterance the engine had consumed when it produced the event, and the
harness knows the wall time at which that much audio had been fed. If the
engine does not report it, leave it `None` — the harness then charges the
event to the last chunk it had sent and marks
`"audio_time_source": "harness"`, which is the optimistic reading, and the
run says so. Any extra key you add is copied into the JSONL record
untouched (`confidence`, `is_endpoint`, the raw engine payload, …).

## Audio on this box: no ffmpeg, no sox, no working torchaudio

Part A established it and every adapter has to design around it
(`docs/results/04-stt-bakeoff.md`, Part A): **`ffmpeg`, `sox` and `flac` are
not installed**, `soundfile` is absent from the vLLM venv, and
`torchaudio.load` **cannot decode anything** here — it routes through
torchcodec, which wants `libavutil.so.*`, and every FFmpeg version it tries
fails to load. Only the shared libraries (`libsndfile1`, `libflac12t64`) are
present.

The harness therefore decodes nothing: it reads 16 kHz PCM16 mono WAV with
the stdlib `wave` module and hands your adapter raw little-endian PCM16
bytes. Inside an adapter:

- take the bytes you are given. `array.array("h", chunk)` or
  `numpy.frombuffer(chunk, dtype="<i2")` (then `/ 32768.0` for float32) is
  the whole conversion; no decoder is involved.
- if the engine's client insists on a *path* rather than samples, point it at
  the manifest's WAV path — but check what it opens it with. An engine whose
  Python API calls `torchaudio.load` or `librosa.load` on that path will fail
  on this box even though the file is a plain WAV.
- if the engine ships a CLI that shells out to `ffmpeg`, **record that** in
  its Part C entry with the error verbatim; it is a finding about the
  candidate, not a step to work around by installing system packages (no
  sudo).
- if you need `soundfile` in your own venv, its aarch64 wheel bundles
  libsndfile and is self-contained; `numpy` in your venv is fine too. Nothing
  goes into the system Python.

## Batch-only engines

Subclass `base.BatchAdapter` and implement `transcribe(pcm_bytes) -> str`
(and `load()`). It buffers in `feed()`, calls `transcribe()` in
`end_of_speech()`, and emits one `final`. Set `streaming = False`, which is
already the class default — that is the flag that makes every partial metric
read `"n/a"` in the summary rather than a zero. Sending the whole utterance
at end of speech and reporting final latency only is a result, not a
failure.

## Checking your adapter

```bash
# the harness itself, no engine
python3 bench/04/stream_feed.py --dry-run --manifest bench/04/corpus/manifest.tsv --limit 5 --out /tmp/dry

# your adapter, five utterances, verbose
python3 bench/04/stream_feed.py --engine my_engine --manifest bench/04/corpus/manifest.tsv \
    --limit 5 --out bench/04/runs/my_engine-smoke --adapter-opt model=/path/to/model

# then twenty, then the full pass with the sampler and WER
bash bench/04/run_pass.sh my_engine bench/04/runs/my_engine-smoke --limit 20
bash bench/04/run_pass.sh my_engine bench/04/runs/my_engine-full
```

What to look at in `summary.json` before believing a number:

- `metrics.pacing.feed_overrun_s` — the harness's own error. It is under a
  millisecond with the mock on this box. Tens of milliseconds means your
  `feed()` is blocking and the latencies are yours, not the engine's.
- `counts.timed_out` — no final within `--final-timeout` (30 s default).
- `counts.error` — per-utterance exceptions; the message is in the record.
- `eou_seen` against `emits_eou_declared` — if you declared an EOU signal
  and none arrived, one of the two is wrong, and that is a finding either
  way.
- `events[*].audio_time_source` — `"harness"` everywhere means the engine
  never told you what a partial covers, and the partial latency is the
  optimistic bound.

If the engine needs its own venv, run the harness with that venv's
interpreter (the harness is stdlib only, so it runs anywhere):
`/home/ryan/venvs/<engine>/bin/python bench/04/stream_feed.py …`, or
`PY=/home/ryan/venvs/<engine>/bin/python bash bench/04/run_pass.sh …`.
