"""The adapter contract for bench/04/stream_feed.py (task 04, Part B).

One adapter per STT engine. The harness knows nothing about any engine; it
only calls the five methods below and reads the events the adapter hands
back. Everything engine-specific — the client import, the model load, the
threads, the sockets — lives inside the adapter and is imported *lazily*,
inside `open()` or the module's own helper, never at module import time, so
that `stream_feed.py --dry-run` keeps working on a box where no engine is
installed.

The clock
---------
One clock for the whole run: `time.monotonic()`. `base.now()` is that call
and nothing else; adapters must use it (or `time.monotonic()` directly) so
that an event's `wall_s` is comparable with the harness's chunk send times.
Absolute values are meaningless; the harness subtracts feed start from every
one of them before it writes the record.

The event
---------
`events()` yields dicts. Required key: `type`, one of

  "partial"  an intermediate hypothesis
  "final"    the last hypothesis for this utterance (at most one; the
             harness stops draining once it sees one)
  "eou"      the engine's own end-of-utterance / endpoint signal, if it has
             one. Emit it when the engine says so, not when the harness
             stops feeding.

Optional keys, all filled in by the harness when the adapter leaves them out:

  "text"          str, the hypothesis. "" for an eou with no text.
  "audio_time_s"  float, the audio time *covered* by this event, i.e. how
                  many seconds of the utterance the engine had consumed
                  when it produced it. This is what makes partial latency
                  meaningful: the harness knows the wall time at which that
                  much audio had been fed, and the latency is the difference.
                  Leave it None only if the engine truly does not say; the
                  harness then charges the event against the last chunk it
                  had sent, which is the optimistic reading.
  "wall_s"        float, `time.monotonic()` at the moment the event arrived
                  from the engine. Stamp it yourself in the callback thread
                  if the engine is asynchronous — that is the honest number.
                  If it is missing the harness stamps it at the moment
                  `events()` handed the event over, which adds the harness's
                  own poll interval (5 ms) to the measurement.

Any other key is copied into the JSONL record untouched.

The methods
-----------
  open(utt=None)            start one utterance. `utt` is the manifest row as
                            a dict (`id`, `path`, `duration_s`, `reference`,
                            `sample_rate`, ...) or None. Load the model in
                            `__init__` / `load()`, not here: `open()` is
                            inside the measured window.
  feed(chunk, audio_time_end_s)
                            hand over one chunk of PCM16 mono little-endian
                            bytes. `audio_time_end_s` is the audio time at
                            the END of this chunk. Must not block for longer
                            than a chunk (80 ms) or the harness's real-time
                            pacing is what you are measuring, not the engine.
                            A batch-only adapter buffers here and returns.
  end_of_speech()           the last chunk has been sent. A streaming engine
                            flushes; a batch-only engine transcribes here.
  events()                  yield every event that has arrived since the last
                            call, then return. Never block, never wait for
                            more: the harness polls this every 5 ms and needs
                            it to return promptly even when nothing is ready.
  close()                   release the utterance. The harness calls it once
                            per utterance, including after an error.

`shutdown()` is optional and is called once at the end of the run, for
adapters that hold a process, a container or a socket for the whole pass.

Class attributes the harness reads
----------------------------------
  name          str, short engine name, copied into the summary.
  streaming     bool. False marks a batch-only engine: the harness writes
                "n/a" for every partial metric rather than a zero.
  emits_eou     bool. False means "this engine has no end-of-utterance
                signal of its own" and the EOU metrics read "n/a". Set it
                True only if the engine really emits one; the harness also
                reports whether any eou event was actually seen, and the two
                disagreeing is a finding.
  version       str or None, the engine/model version to record.

Errors
------
Raise. The harness catches per utterance, records `error` in that
utterance's JSONL record, calls `close()`, and moves to the next one. It
does not retry.
"""

import time

__all__ = ["Adapter", "now", "BatchAdapter"]


def now() -> float:
    """The one clock. Monotonic seconds; only differences mean anything."""
    return time.monotonic()


class Adapter:
    """Base class. Subclass it, override what the engine needs."""

    name = "base"
    streaming = True
    emits_eou = False
    version = None

    def __init__(self, **opts):
        # Free-form options from `--adapter-opt k=v`, already coerced to
        # int / float / bool where they look like one.
        self.opts = dict(opts)

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        """Optional: load the model. Called once, before the first utterance,
        outside the measured window. The harness times it and records it as
        `load_s` in the summary."""
        return None

    def open(self, utt=None):
        raise NotImplementedError

    def feed(self, chunk: bytes, audio_time_end_s: float):
        raise NotImplementedError

    def end_of_speech(self):
        raise NotImplementedError

    def events(self):
        """Yield dicts; return when the queue is empty. Default: nothing."""
        return iter(())

    def close(self):
        return None

    def shutdown(self):
        """Optional: called once at the end of the run."""
        return None

    # -- helpers -----------------------------------------------------------
    def info(self) -> dict:
        return {
            "name": self.name,
            "class": type(self).__name__,
            "module": type(self).__module__,
            "streaming": self.streaming,
            "emits_eou": self.emits_eou,
            "version": self.version,
            "opts": {k: v for k, v in self.opts.items()},
        }


class BatchAdapter(Adapter):
    """Convenience base for an engine with no streaming API.

    `feed` buffers, `end_of_speech` calls `transcribe(pcm_bytes)` and turns
    its return value into one final event. Partial metrics read "n/a".
    Subclasses implement `transcribe()` (and usually `load()`).
    """

    name = "batch"
    streaming = False
    emits_eou = False

    def __init__(self, **opts):
        super().__init__(**opts)
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0

    def open(self, utt=None):
        self._buf = bytearray()
        self._events = []
        self._audio_s = 0.0

    def feed(self, chunk: bytes, audio_time_end_s: float):
        self._buf.extend(chunk)
        self._audio_s = audio_time_end_s

    def transcribe(self, pcm: bytes) -> str:
        raise NotImplementedError

    def end_of_speech(self):
        text = self.transcribe(bytes(self._buf))
        self._events.append({
            "type": "final",
            "text": text or "",
            "audio_time_s": self._audio_s,
            "wall_s": now(),
        })

    def events(self):
        out, self._events = self._events, []
        return iter(out)

    def close(self):
        self._buf = bytearray()
        self._events = []
