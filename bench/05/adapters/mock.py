"""The no-engine adapter: `tts_feed.py --dry-run` / `--engine mock`.

It exists so the harness, the JSONL schema, the metric arithmetic, the
sentence pacing and the assembled WAV can be validated on a box with no TTS
engine installed. It synthesises nothing: it emits a sine tone on a schedule
of fake delays whose length is proportional to the word count, so every
number the harness reports is known in advance and a wrong number is a
harness bug.

The schedule, per sentence handed to `feed_text()`:

  audio seconds     words * s_per_word          (default 0.4 s/word, ~150 wpm)
  chunk duration    chunk_ms of audio           (default 120 ms)
  first chunk due   first_chunk_delay_s after the sentence arrived, for the
                    first sentence of the item; for a later sentence, that
                    same delay after whichever is later of its arrival and
                    the end of the previous sentence's generation
  later chunks due  gen_rtf * chunk_ms after the previous chunk of that
                    sentence — so gen_rtf is *synthesis seconds per second
                    of audio*. gen_rtf = 0.3 generates at 3.3x real time and
                    never underruns; gen_rtf = 1.5 generates slower than the
                    audio plays and underruns by construction.
  done              when the last chunk of the `is_final` sentence is due

Options (`--adapter-opt k=v`):

  first_chunk_delay_s  0.25   time to first audio, by construction
  gen_rtf              0.30   synthesis seconds per second of audio
  chunk_ms             120    audio ms per emitted chunk
  s_per_word           0.40   audio seconds per word of the sentence
  rate                 24000  native_rate, the WAV's sample rate
  hz                   220.0  the tone; +40 Hz per sentence so the sentence
                              boundaries are audible in the listening WAV
  amp                  0.20   tone amplitude, 0..1
  batch                0      1 makes it a BatchAdapter: one chunk per
                              sentence, `streaming = False`
  emotion_control      tags   what to claim in the capability column
  drop_rate            0      1 omits `sample_rate` from the events, to
                              exercise the harness's native_rate fallback
  no_done              0      1 never emits `done`, to exercise the
                              done-timeout path
  fail_on              ""     comma-separated manifest ids to raise on, to
                              exercise the per-item error path

The tone is not speech and the listening WAV is not a listening item:
`--dry-run` measures the pipeline, never an engine.
"""

import math
import struct

from .base import Adapter, BatchAdapter, now, strip_tags

_SINE_CACHE = {}


def tone_pcm(seconds: float, rate: int, hz: float, amp: float) -> bytes:
    """PCM16 mono sine, with a 5 ms fade in and out so chunk joins do not
    click in the assembled WAV."""
    n = max(0, int(round(seconds * rate)))
    if n == 0:
        return b""
    key = (n, rate, round(hz, 3), round(amp, 4))
    hit = _SINE_CACHE.get(key)
    if hit is not None:
        return hit
    fade = max(1, int(0.005 * rate))
    out = bytearray()
    two_pi_f = 2.0 * math.pi * hz / float(rate)
    for i in range(n):
        v = amp * math.sin(two_pi_f * i)
        if i < fade:
            v *= i / float(fade)
        elif i >= n - fade:
            v *= (n - i) / float(fade)
        out += struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767))
    b = bytes(out)
    if len(_SINE_CACHE) < 64:
        _SINE_CACHE[key] = b
    return b


class MockAdapter(Adapter):
    name = "mock"
    streaming = True
    native_rate = 24000
    emotion_control = "tags"
    version = "mock/1"

    DEFAULTS = {
        "first_chunk_delay_s": 0.25,
        "gen_rtf": 0.30,
        "chunk_ms": 120,
        "s_per_word": 0.40,
        "rate": 24000,
        "hz": 220.0,
        "amp": 0.20,
        "batch": 0,
        "emotion_control": "tags",
        "drop_rate": 0,
        "no_done": 0,
        "fail_on": "",
    }

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.native_rate = int(o["rate"])
        self.emotion_control = str(o["emotion_control"])
        self.fail_on = {s.strip() for s in str(o["fail_on"]).split(",")
                        if s.strip()}
        self.want_done = not int(o["no_done"])
        self.drop_rate = bool(int(o["drop_rate"]))
        # (due_wall_s, event) pairs, released by events() once due.
        self._pending = []
        self._item = None
        self._sent = 0
        self._gen_free_at = 0.0        # when the "engine" is idle again

    # -- lifecycle ---------------------------------------------------------
    def open(self, item=None):
        self._item = item or {}
        if str(self._item.get("id", "")) in self.fail_on:
            raise RuntimeError("mock: fail_on matched id=%s"
                               % self._item.get("id"))
        self._pending = []
        self._sent = 0
        self._gen_free_at = 0.0

    def feed_text(self, text_piece: str, is_final: bool):
        t = now()
        o = self.opts
        words = len(strip_tags(text_piece).split()) or 1
        audio_s = words * float(o["s_per_word"])
        chunk_s = max(0.001, float(o["chunk_ms"]) / 1000.0)
        gen_rtf = float(o["gen_rtf"])
        rate = self.native_rate
        hz = float(o["hz"]) + 40.0 * self._sent
        amp = float(o["amp"])

        # The engine picks the sentence up when it is free, then the first
        # chunk of it lands first_chunk_delay_s later.
        start = max(t, self._gen_free_at)
        due = start + float(o["first_chunk_delay_s"])
        left = audio_s
        idx = 0
        while left > 1e-9:
            d = min(chunk_s, left)
            ev = {
                "type": "audio",
                "pcm": tone_pcm(d, rate, hz, amp),
                "sentence_index": self._sent,
                "chunk_index": idx,
            }
            if not self.drop_rate:
                ev["sample_rate"] = rate
            self._pending.append((due, ev))
            left -= d
            idx += 1
            if left > 1e-9:
                due += d * gen_rtf
        self._gen_free_at = due
        self._sent += 1
        if is_final and self.want_done:
            self._pending.append((due, {"type": "done"}))

    def events(self):
        t = now()
        due = [(d, e) for (d, e) in self._pending if d <= t]
        self._pending = [(d, e) for (d, e) in self._pending if d > t]
        due.sort(key=lambda p: p[0])
        out = []
        for _d, e in due:
            e = dict(e)
            e["wall_s"] = t              # stamped when it became visible
            out.append(e)
        return iter(out)

    def close(self):
        self._pending = []
        self._item = None

    # -- text and tags -----------------------------------------------------
    def map_text(self, text: str, item=None) -> str:
        """`emotion_control=tags` keeps them inline; anything else strips."""
        if self.emotion_control == "tags":
            return text
        return strip_tags(text)

    def tag_map(self, tags) -> dict:
        t = [s.strip() for s in str(tags or "").replace(";", ",").split(",")
             if s.strip()]
        if self.emotion_control == "tags":
            applied = "inline, unchanged"
        elif self.emotion_control == "none":
            applied = "stripped; this engine has no emotion control"
        else:
            applied = "mapped to %s: %s" % (self.emotion_control,
                                            ", ".join(t) or "(neutral)")
        return {"control": self.emotion_control, "tags": t,
                "applied": applied,
                "note": "mock adapter: nothing is actually synthesised"}


class MockBatchAdapter(BatchAdapter):
    """`--adapter-opt batch=1`: one WAV per sentence, no streaming."""

    name = "mock-batch"
    streaming = False
    native_rate = 24000
    emotion_control = "tags"
    version = "mock/1"

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(MockAdapter.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.native_rate = int(o["rate"])
        self.emotion_control = str(o["emotion_control"])
        self.fail_on = {s.strip() for s in str(o["fail_on"]).split(",")
                        if s.strip()}
        self._n = 0

    def open(self, item=None):
        if str((item or {}).get("id", "")) in self.fail_on:
            raise RuntimeError("mock: fail_on matched id=%s"
                               % (item or {}).get("id"))
        self._n = 0
        super().open(item)

    def synth(self, text: str, item=None):
        """One whole sentence at once, after a synthesis wall proportional
        to its length. Runs on BatchAdapter's worker thread, so the sleep
        here is the engine's synthesis time, not the harness blocking."""
        import time as _t
        o = self.opts
        words = len(strip_tags(text).split()) or 1
        audio_s = words * float(o["s_per_word"])
        _t.sleep(float(o["first_chunk_delay_s"]) + audio_s * float(o["gen_rtf"]))
        hz = float(o["hz"]) + 40.0 * self._n
        self._n += 1
        return tone_pcm(audio_s, self.native_rate, hz, float(o["amp"]))

    map_text = MockAdapter.map_text
    tag_map = MockAdapter.tag_map


def build(**opts) -> Adapter:
    """Factory the harness calls. Every adapter module exposes one."""
    if int(opts.get("batch", 0) or 0):
        return MockBatchAdapter(**opts)
    return MockAdapter(**opts)


USAGE = """\
mock adapter — the no-engine path, for validating the harness itself.

  python3 bench/05/tts_feed.py --dry-run --manifest bench/05/text/manifest.tsv \\
      --limit 5 --out bench/05/runs/dryrun

It emits a sine tone on a schedule of fake delays, proportional to each
sentence's word count, so every number the harness reports is known in
advance:

  time to first audio  ~= first_chunk_delay_s   (default 0.25 s)
  chunk granularity    == chunk_ms              (default 120 ms)
  audio seconds        == words * s_per_word    (default 0.40 s/word)
  underruns            none while gen_rtf < 1; guaranteed while gen_rtf > 1

Options, via --adapter-opt k=v (repeatable):

  first_chunk_delay_s=0.25  gen_rtf=0.30   chunk_ms=120   s_per_word=0.40
  rate=24000                hz=220         amp=0.20       batch=0
  emotion_control=tags      drop_rate=0    no_done=0      fail_on=<id,id>

  gen_rtf=1.5           generate slower than real time: the playback clock
                        catches the buffer and underruns are counted
  batch=1               behave like an engine that returns one WAV per
                        sentence: one chunk per sentence, streaming=False
  emotion_control=none  strip the tags in map_text() and say so in tag_map()
  drop_rate=1           omit sample_rate from the events (native_rate is used)
  no_done=1             never emit `done`, so the item hits --done-timeout
  fail_on=id1,id2       raise on those items, exercising the error path

With no --manifest and --dry-run, the harness prints this text and exits 0.
"""
