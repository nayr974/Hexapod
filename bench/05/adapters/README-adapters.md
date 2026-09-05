# Writing an engine adapter for `bench/05/tts_feed.py`

Task 05, Part B. The harness (`bench/05/tts_feed.py`) knows nothing about
any TTS engine. It reads the Part A text manifest, splits each reply into
sentences, hands them over on the schedule an LLM decoding at 9 tok/s would
have produced them, and writes down every audio chunk that came back and
when. Everything engine-specific lives in one file here,
`adapters/<name>.py`, and `--engine <name>` is what loads it.

The executable contract is `adapters/base.py`; this file is the prose
version. `adapters/mock.py` is a complete, working example (it emits a tone
on a schedule of fake delays) and is the thing to read next.

Expected module names, one per Part C candidate:

| module | engine | streaming? | emotion control |
|---|---|---|---|
| `mock.py` | none — validates the harness itself | yes (and `batch=1`) | `tags` (or whatever `--adapter-opt emotion_control=` says) |
| `kokoro.py` | the floor: Kokoro. Small, no cloning. | to be measured | `none` beyond the voice choice |
| `fish_omni.py` | the baseline: Fish s2-pro on vLLM-Omni, the cloned voice and the inline tags | to be measured | `tags` |
| `<candidate1>.py` | the first open streaming TTS with voice cloning, named by `bench/05/scoping.md` | to be measured | to be recorded |
| `<candidate2>.py` | the second, same | to be measured | to be recorded |

`adapters/__init__.py` has an alias table (`fish` → `fish_omni`, …); add
yours there, and replace the `<candidate1>` / `<candidate2>` placeholders in
`EXPECTED` with the real module names, when the scoping picks them.

## The methods

```python
from .base import Adapter, now, strip_tags   # now() is time.monotonic()

class MyAdapter(Adapter):
    name = "my_engine"
    streaming = True             # False = one WAV per sentence
    native_rate = 24000          # the engine's own output rate, Hz
    emotion_control = "tags"     # tags | style_prompt | ref_per_emotion |
                                 # parameter | none
    version = None               # engine/model version, recorded in summary.json

    def load(self):                          # once per run, before the clock
    def open(self, item=None):               # once per manifest item
    def feed_text(self, text_piece, is_final):   # one sentence
    def events(self):                        # yield what has arrived; never block
    def close(self):                         # once per item, errors included
    def shutdown(self):                      # optional, once at end of run

    def map_text(self, text, item=None):     # the form this engine is handed
    def tag_map(self, tags):                 # what it did with the tags

def build(**opts) -> Adapter:                # the factory the harness calls
    return MyAdapter(**opts)
```

`build(**opts)` receives whatever `--adapter-opt k=v` gave, with `int`,
`float` and `true/false` already coerced. Put the model path, the voice, the
reference clip, the device and so on there, and record their defaults in the
module docstring — `summary.json` copies `opts` verbatim, so a run says what
it was configured with.

Rules the harness depends on:

- **Import the engine client lazily.** No `import torch` at module top
  level. Import inside `load()` (or a helper it calls). The harness imports
  exactly one adapter module per run, but `--dry-run` and `--help` must keep
  working on a box where nothing is installed, and a broken engine must
  break one `--engine`, not the harness.
- **`load()` is where the model load goes**, not `open()`. `load()` is timed
  once and reported as `load_s`; `open()` is inside the measured window and
  its cost lands in that item's time to first audio.
- **`feed_text()` must return fast.** It is called on the simulated decode
  schedule, and if it blocks the harness is late with the next sentence.
  That shows up as `send_late_s` in the record and quietly corrupts every
  number in the run. If the engine call is synchronous and slow, hand the
  sentence to a worker thread and return — `BatchAdapter` does exactly that
  and is there to be subclassed.
- **`events()` must not block.** It is polled every 5 ms. Drain a
  `queue.Queue` with `get_nowait()` and return immediately when empty.
- **Stamp `wall_s` yourself** with `time.monotonic()` in the thread that
  receives the engine's audio. If you leave it out, the harness stamps the
  chunk when `events()` handed it over, which adds up to one 5 ms poll to
  every number and marks the chunk `"wall_stamped_by": "harness"`.
- **Raise on failure.** The harness records the exception in that item's
  JSONL record, calls `close()`, and continues with the next item. Do not
  swallow an error and return silence: an item with no audio and no error
  reads as an engine that produced nothing, which is a different finding.

## The event

`events()` yields plain dicts. Two types, and nothing else:

```python
{"type": "audio",
 "pcm": b"\x00\x01...",   # PCM16 mono little-endian, no header
 "sample_rate": 24000,    # this chunk's rate; native_rate if omitted
 "wall_s": now()}         # time.monotonic() when it arrived

{"type": "done", "wall_s": now()}    # no more audio for this item
```

- A chunk's **duration is `len(pcm) / (sample_rate * 2)`** and nothing else.
  If the engine hands back a whole RIFF WAV, strip the header —
  `base.pcm_from_wav_bytes(data)` returns `(pcm, rate)` with the stdlib
  `wave` module — or the item is 44 bytes of noise long in every metric.
- Emit **every** chunk the engine gives you, when it gives it to you. The
  chunk granularity and the underrun count are the point of the
  measurement; buffering three chunks and handing them over together turns
  a real result into a harness artefact.
- `done` is what ends the item. Without it the item waits out
  `--done-timeout` (60 s) and is counted in `counts.timed_out`. Emit it when
  the engine says the utterance is finished, not when you have run out of
  text to send.
- Any extra key is copied into the JSONL record untouched
  (`sentence_index`, the engine's own timings, the raw payload). `pcm` never
  is: the record carries the byte count and the derived duration, and the
  bytes go into the assembled WAV.

## The tag-mapping duty

This is the part that is task 05's and not task 04's, and it is not
optional. The Part A text set carries 15 emotive items whose `text_tagged`
holds the inline emotion or pause tags the current Fish voice uses, with the
tag-stripped `text_plain` beside it. Part A settled what those tags actually
are (`docs/results/05-tts-bakeoff.md` A.1, `bench/05/text/README.md`):
**square-bracketed free text** — `[happy]`, `[very sad]`, `[whisper]`,
`[long pause]` — prepended to the clause or sitting mid-sentence, not a
closed enum and not parenthesised. An engine that takes an arbitrary
bracketed phrase is doing what Fish does; an engine with a fixed emotion
list is doing something narrower, and that difference belongs in
`tag_map()`. Every adapter has to say, in a form
that survives into the results table, **what its engine did with them**.

Two hooks, both on `base.Adapter`:

```python
def map_text(self, text, item=None):
    """The form of one sentence this engine is handed."""
    return text                      # tags inline, unchanged (Fish)
    # return strip_tags(text)        # no inline control: strip them
    # return "<prosody rate='slow'>%s</prosody>" % strip_tags(text)

def tag_map(self, tags):
    """What this engine did with this item's tags. Recorded per item."""
    return {"control": "style_prompt",
            "tags": ["super happy", "laughing"],
            "applied": "style prompt 'a cheerful, laughing voice'",
            "note": "[laughing] has no separate control; it is folded "
                    "into the style prompt"}
```

- The harness splits the **canonical `text_tagged`** into sentences once,
  before any adapter sees it, and only then calls `map_text()` on each
  sentence. Sentence boundaries and therefore the pacing schedule are
  identical for every engine whatever form it is handed. Do not re-split
  inside `map_text()`.
- `tag_map(tags)` is called once per item and its return value is copied
  into the record as `tag_mapping`. Part C's emotion-control column is built
  from those records, so write a sentence a reader can act on. **An engine
  that silently drops a `[whisper]` tag and one that maps it to a style
  prompt are the same audio file and a different result**, and only this
  hook tells them apart.
- If the engine has no control at all, say so — `emotion_control = "none"`,
  `map_text` returns `strip_tags(text)`, and `tag_map` records that the tag
  was stripped. That is the brief's answer for that case and it is a
  measurement, not a failure.
- If the engine takes a **reference clip per emotion**
  (`emotion_control = "ref_per_emotion"`), the clip it chose for this item
  belongs in `tag_map`'s return value, by path.
- Watch for the tag being **spoken aloud**. The Part A intelligibility
  instrument reads every item back and flags it, but if you can already hear
  it in a smoke run, put it in your engine's section of `bench/05/README.md`.

## Audio on this box: no ffmpeg, no sox, resample in process

Task 04 Part A established it and every adapter has to design around it
(`docs/results/04-stt-bakeoff.md`, Part A): **`ffmpeg`, `sox` and `flac` are
not installed**, there is no sudo, and `torchaudio.load` cannot decode
anything here — it routes through torchcodec, which wants `libavutil.so.*`,
and every FFmpeg version it tries fails to load. Only the shared libraries
(`libsndfile1`, `libflac12t64`) are present.

For a TTS engine that mostly means the output side:

- The harness writes the listening WAV **at the rate the chunks declare**,
  with the stdlib `wave` module, and **never resamples**. If the engine
  emits 22.05 kHz and you want 24 kHz, resample **in the adapter, in
  process** — `numpy` in your own venv, or the engine's own vocoder setting.
  Do not shell out.
- Declare the real rate in `native_rate` and on the chunks. The listening
  set is allowed to be at each engine's native rate (the brief says "24 kHz
  or the engine's native rate"); what is not allowed is a WAV whose header
  says one rate and whose samples are another, which is what a silent
  mismatch produces.
- If the engine's client insists on **reading the reference clip from a
  path**, check what it opens it with. A client that calls
  `torchaudio.load` or `librosa.load` on `bench/05/ref/*.wav` will fail on
  this box even though the file is a plain PCM16 WAV. `soundfile`'s aarch64
  wheel bundles libsndfile and is self-contained, and `numpy` in your own
  venv is fine. Nothing goes into the system Python.
- If the engine ships a CLI that shells out to `ffmpeg`, **record that** in
  its Part C entry with the error verbatim. It is a finding about the
  candidate, not a step to work around by installing system packages.

## Engines that return one WAV per sentence

Subclass `base.BatchAdapter` and implement
`synth(text, item) -> bytes | (bytes, rate)` (and `load()`). `feed_text()`
queues the sentence and returns immediately, one worker thread calls
`synth()`, and the result becomes **one** audio event stamped when the
synthesis returned; `done` follows the final sentence. Set
`streaming = False`, which is already the class default.

That is the honest shape: time to first audio then includes synthesising the
whole first sentence, and the run's chunk granularity *is* the sentence
length — the summary prints `[one WAV per sentence]` beside it so the number
is never read as a streaming granularity. **Do not slice the WAV into 120 ms
pieces before handing it over.** That fakes a streaming engine, and the
underrun count — which is the number that decides whether the speaker can
start early — becomes fiction.

## Checking your adapter

```bash
# the harness itself, no engine
python3 bench/05/tts_feed.py --dry-run --manifest bench/05/text/manifest.tsv \
    --limit 5 --out /tmp/dry

# your adapter, five items, verbose, listening WAVs into a scratch folder
python3 bench/05/tts_feed.py --engine my_engine \
    --manifest bench/05/text/manifest.tsv --limit 5 \
    --out bench/05/runs/my_engine-smoke \
    --listen-dir bench/05/runs/my_engine-smoke/listen \
    --adapter-opt model=/path/to/model --adapter-opt ref=bench/05/ref/ref-...wav

# then the full pass, with the sampler and the instruments
bash bench/05/run_pass.sh my_engine bench/05/runs/my_engine-full
```

What to look at in `summary.json` before believing a number:

- `metrics.pacing.send_late_s_max` — the harness's own error on the text
  schedule. It is under a millisecond with the mock on this box. Tens of
  milliseconds means your `feed_text()` is blocking, and the latencies are
  yours, not the engine's.
- `counts.timed_out` — no `done` within `--done-timeout`.
- `counts.error` — per-item exceptions; the message is in the record.
- `metrics.underruns.engine_gap_s` against `text_pace_gap_s` — the harness
  splits the gaps by cause. `engine_*` is the buffer running dry while the
  engine still had text it had not rendered; `text_pace_*` is the simulated
  9 tok/s decode not having produced the next sentence yet, which is not a
  fact about your engine. Only the first belongs in an engine's row.
- `chunks[*].wall_stamped_by` — `"harness"` everywhere means you did not
  stamp `wall_s`, and every arrival carries up to 5 ms of the harness's
  poll.
- the listening WAVs themselves. Open one. A silent file with plausible
  metrics is the failure mode this whole task exists to catch.

If the engine needs its own venv, run the harness with that venv's
interpreter (the harness is stdlib only, so it runs anywhere):
`/home/ryan/venvs/<engine>/bin/python bench/05/tts_feed.py …`, or
`PY=/home/ryan/venvs/<engine>/bin/python bash bench/05/run_pass.sh …`.
