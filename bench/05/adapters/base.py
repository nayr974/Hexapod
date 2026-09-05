"""The adapter contract for bench/05/tts_feed.py (task 05, Part B).

One adapter per TTS engine. The harness knows nothing about any engine; it
splits the reply into sentences, hands them over on the schedule an LLM
decoding at 9 tok/s would have produced them, and writes down every audio
chunk that came back and when. Everything engine-specific — the client
import, the model load, the threads, the sockets, the resampling — lives
inside the adapter and is imported *lazily*, inside `load()` or a helper it
calls, never at module import time, so that `tts_feed.py --dry-run` keeps
working on a box where no TTS engine is installed.

The clock
---------
One clock for the whole run: `time.monotonic()`. `base.now()` is that call
and nothing else; adapters must use it (or `time.monotonic()` directly) so
that an event's `wall_s` is comparable with the harness's text send times.
Absolute values are meaningless; the harness subtracts the first text send
from every one of them before it writes the record.

The event
---------
`events()` yields dicts. Two types:

  {"type": "audio",              one chunk of synthesised speech
   "pcm": b"...",                PCM16 mono little-endian, the engine's
                                 native rate, no header
   "sample_rate": 24000,         the rate of *this* chunk; the harness falls
                                 back to the class's `native_rate` if absent
   "wall_s": now()}              time.monotonic() when the chunk arrived
                                 from the engine

  {"type": "done", "wall_s": now()}    no more audio for this item

`wall_s` is the honest number only if you stamp it in the thread that
receives the engine's output. If it is missing the harness stamps it at the
moment `events()` handed the chunk over, which adds up to one poll interval
(5 ms) to the measurement and is marked `wall_stamped_by: "harness"` in the
record. Any other key on the event is copied into the JSONL untouched
(`sentence_index`, the engine's own timings, ...); `pcm` never is — the
record carries the chunk's byte count and its derived duration, and the
bytes themselves go into the assembled WAV.

A chunk's **duration** is `len(pcm) / (sample_rate * 2)`. That is the only
definition the harness uses: an adapter that hands back a WAV must strip the
44-byte header itself, or the item is 44 bytes of noise long in every
metric.

The methods
-----------
  load()                    once per run, before the clock starts. Load the
                            model / start the server client here; the
                            harness times it and records it as `load_s`.
  open(item)                start one manifest item. `item` is the row as a
                            dict: `id`, `slug`, `kind`, `tags`,
                            `text_tagged`, `text_plain`, `words`. Read
                            `tags` here if the engine needs a per-item
                            voice, style prompt or reference clip. `open()`
                            is inside the measured window — do not load
                            anything in it.
  feed_text(text_piece, is_final)
                            one sentence (or fragment) of the reply, in the
                            form `map_text()` returned. `is_final` marks the
                            last piece of the item. **The adapter decides
                            how to forward it** — most engines take a
                            sentence at a time and synthesise it; an engine
                            with a true text-streaming API can push the
                            fragment straight in. Must return promptly: it
                            is called on the LLM's simulated decode
                            schedule, and a `feed_text()` that blocks for a
                            second makes the harness late with the next
                            sentence, which corrupts every number in the
                            run. Synthesise on a worker thread (see
                            `BatchAdapter`).
  events()                  yield every event that has arrived since the
                            last call, then return. Never block: the harness
                            polls this every 5 ms and needs it to return
                            promptly even when nothing is ready.
  close()                   release the item. Called once per item,
                            including after an error.
  shutdown()                optional, once at the end of the run, for
                            adapters holding a process, a container or a
                            socket for the whole pass.

  map_text(text, item)      optional. The harness splits the canonical
                            `text_tagged` into sentences and passes each
                            through this before `feed_text()`. The default
                            returns the sentence unchanged (an engine that
                            eats the tags inline). An engine that controls
                            emotion another way strips them here —
                            `base.strip_tags(text)` is the helper — and says
                            so in `tag_map()`. **Sentence boundaries are
                            fixed before mapping**, so every engine is paced
                            on exactly the same schedule whatever form it is
                            handed.

  tag_map(tags)             what this engine did with this item's tags.
                            Returns a dict (or a string); the harness copies
                            it into the item's JSONL record as
                            `tag_mapping`, and Part C's emotion-control
                            column is built from it. The default says
                            "stripped, no control". Fill it in: an engine
                            that silently drops a `[whisper]` tag and one
                            that maps it to a style prompt are the same
                            audio file and a different result.

Class attributes the harness reads
----------------------------------
  name            str, short engine name, copied into the summary.
  streaming       bool. False marks an engine that returns one WAV per
                  sentence: its chunk granularity *is* the sentence, and the
                  summary says so rather than pretending the number is a
                  streaming granularity.
  native_rate     int, the engine's own output sample rate in Hz. The
                  listening WAV is written at this rate — the harness never
                  resamples, because there is no ffmpeg and no sox on this
                  box (see README-adapters.md). If the engine's rate is not
                  what you want, resample **in the adapter, in process**.
  emotion_control one of "tags", "style_prompt", "ref_per_emotion",
                  "parameter", "none". The Part C capability column.
  version         str or None, the engine/model version to record.

Errors
------
Raise. The harness catches per item, records `error` in that item's JSONL
record, calls `close()`, and moves to the next one. It does not retry. Do
not swallow an error and return silence: an item with no audio and no error
reads as an engine that produced nothing, which is a different finding.
"""

import re
import threading
import time

try:                                  # queue is stdlib; the import is here
    import queue                      # only so BatchAdapter can be lazy-free
except ImportError:                   # pragma: no cover
    queue = None

__all__ = ["Adapter", "BatchAdapter", "now", "strip_tags",
           "pcm_from_wav_bytes", "EMOTION_CONTROLS"]

EMOTION_CONTROLS = ("tags", "style_prompt", "ref_per_emotion", "parameter",
                    "none")

# Inline tag forms the Part A text set may use. The real vocabulary on this
# project is **square-bracketed free text** — `[happy]`, `[very sad]`,
# `[whisper]`, `[long pause]`: see docs/results/05-tts-bakeoff.md A.1 and
# bench/05/text/README.md. The other bracket shapes are covered so that a
# later manifest, or an engine whose mapped form is SSML, needs no new
# stripper. It is deliberately literal and dumb; an engine that needs
# something cleverer does it in its own map_text().
_TAG_RE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}|<[^<>]*>")


def now() -> float:
    """The one clock. Monotonic seconds; only differences mean anything."""
    return time.monotonic()


def strip_tags(text: str) -> str:
    """Remove inline emotion/pause tags and collapse the whitespace.

    `"[happy] I found it! [laughing] Right here."` -> `"I found it! Right
    here."`
    The manifest carries its own `text_plain` column for the whole item;
    this is the per-sentence equivalent, for adapters mapping one sentence
    at a time.
    """
    return " ".join(_TAG_RE.sub(" ", text or "").split())


class Adapter:
    """Base class. Subclass it, override what the engine needs."""

    name = "base"
    streaming = True
    native_rate = 24000
    emotion_control = "none"
    version = None

    def __init__(self, **opts):
        # Free-form options from `--adapter-opt k=v`, already coerced to
        # int / float / bool where they look like one.
        self.opts = dict(opts)

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        """Optional: load the model. Called once, before the first item,
        outside the measured window. Timed and recorded as `load_s`."""
        return None

    def open(self, item=None):
        raise NotImplementedError

    def feed_text(self, text_piece: str, is_final: bool):
        raise NotImplementedError

    def events(self):
        """Yield dicts; return when the queue is empty. Default: nothing."""
        return iter(())

    def close(self):
        return None

    def shutdown(self):
        """Optional: called once at the end of the run."""
        return None

    # -- text and tags -----------------------------------------------------
    def map_text(self, text: str, item=None) -> str:
        """The form of one sentence this engine is handed. Identity by
        default: the tags go in inline."""
        return text

    def tag_map(self, tags) -> dict:
        """What this engine does with an item's tags. Recorded per item."""
        return {
            "control": self.emotion_control,
            "tags": tags,
            "applied": None,
            "note": "base adapter: tags are passed through unchanged",
        }

    # -- helpers -----------------------------------------------------------
    def info(self) -> dict:
        return {
            "name": self.name,
            "class": type(self).__name__,
            "module": type(self).__module__,
            "streaming": self.streaming,
            "native_rate": self.native_rate,
            "emotion_control": self.emotion_control,
            "version": self.version,
            "opts": {k: v for k, v in self.opts.items()},
        }


class BatchAdapter(Adapter):
    """Convenience base for an engine that returns one WAV per sentence.

    `feed_text()` puts the sentence on a queue and returns immediately; one
    worker thread calls `synth(text, item) -> bytes | (bytes, rate)` and the
    result becomes **one** audio event, stamped when the synthesis returned.
    `done` is emitted once the final sentence's synthesis has finished.

    That is the honest shape for a batch engine: time to first audio
    includes synthesising the whole first sentence, and the chunk
    granularity of the run *is* the sentence length, which is what
    `streaming = False` in the summary means. Do not slice the WAV into
    80 ms pieces before handing it over — that fakes a streaming engine.

    Subclasses implement `synth()` (and usually `load()`), and return raw
    PCM16 mono little-endian at `native_rate`; if the engine hands back a
    RIFF WAV, strip the header in `synth()` (`base.pcm_from_wav_bytes()`).
    """

    name = "batch"
    streaming = False

    def __init__(self, **opts):
        super().__init__(**opts)
        self._q = None
        self._out = []
        self._lock = threading.Lock()
        self._worker = None
        self._item = None
        self._stop = False

    # -- the worker --------------------------------------------------------
    def _run(self):
        while True:
            job = self._q.get()
            if job is None:
                return
            text, is_final = job
            try:
                res = self.synth(text, self._item)
            except Exception as e:                    # surfaced on the next
                with self._lock:                      # events() call
                    self._out.append({"type": "error", "wall_s": now(),
                                      "error": "%s: %s" % (type(e).__name__, e)})
                res = None
            if res is not None:
                if isinstance(res, tuple):
                    pcm, rate = res
                else:
                    pcm, rate = res, self.native_rate
                if pcm:
                    with self._lock:
                        self._out.append({"type": "audio", "pcm": pcm,
                                          "sample_rate": int(rate),
                                          "wall_s": now(),
                                          "batch_sentence": text})
            if is_final:
                with self._lock:
                    self._out.append({"type": "done", "wall_s": now()})

    def _ensure_worker(self):
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="%s-synth" % self.name)
            self._worker.start()

    # -- the contract ------------------------------------------------------
    def open(self, item=None):
        self._item = item or {}
        with self._lock:
            self._out = []
        self._ensure_worker()

    def feed_text(self, text_piece: str, is_final: bool):
        self._ensure_worker()
        self._q.put((text_piece, bool(is_final)))

    def synth(self, text: str, item=None):
        """Synthesise one sentence. Return PCM16 mono bytes, or
        (bytes, sample_rate). Called on the worker thread."""
        raise NotImplementedError

    def events(self):
        with self._lock:
            out, self._out = self._out, []
        for e in out:
            if e.get("type") == "error":
                raise RuntimeError(e["error"])
        return iter(out)

    def close(self):
        with self._lock:
            self._out = []
        self._item = None

    def shutdown(self):
        if self._q is not None:
            self._q.put(None)
        if self._worker is not None:
            self._worker.join(timeout=5.0)
        self._worker = None


def pcm_from_wav_bytes(data: bytes) -> tuple:
    """(pcm16_bytes, sample_rate) from an in-memory RIFF WAV.

    For engines whose HTTP or Python API hands back a whole WAV file.
    Stdlib only — there is no ffmpeg, no sox and no working torchaudio on
    this box. Raises on anything that is not PCM16 mono.
    """
    import io
    import wave
    with wave.open(io.BytesIO(data), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("wav: sample width %d bytes, expected 2 (PCM16)"
                             % w.getsampwidth())
        if w.getnchannels() != 1:
            raise ValueError("wav: %d channels, expected mono"
                             % w.getnchannels())
        return w.readframes(w.getnframes()), w.getframerate()
