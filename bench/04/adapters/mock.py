"""The no-engine adapter: `stream_feed.py --dry-run` / `--engine mock`.

It exists so the harness, the JSONL schema, the metric arithmetic and the
real-time pacing can be validated on a box with no STT engine installed. It
transcribes nothing: it echoes the manifest reference back on a schedule of
fake delays, so the latencies the harness reports are the delays configured
here, plus the harness's own overhead. That is the point — the numbers are
known in advance, so a wrong number is a harness bug.

Options (`--adapter-opt k=v`, or `--engine mock`'s defaults):

  partial_every_s   0.48   emit a partial once this much *audio* has been fed
                           (0.48 s = every 6 chunks of 80 ms)
  partial_delay_s   0.12   fake compute lag: a partial covering audio time t
                           becomes visible 0.12 s of wall time after the
                           chunk ending at t was fed
  eou_delay_s       0.25   fake end-of-utterance signal, this far after the
                           last chunk. Set eou=0 to emit none.
  final_delay_s     0.40   fake final transcript, this far after the last
                           chunk
  eou               1      whether to emit an eou event at all
  batch             0      1 makes it behave like a batch-only engine: no
                           partials, no eou, final only, `streaming=False`
  drop_audio_time   0      1 omits `audio_time_s` from partials, to exercise
                           the harness's fallback path
  fail_on           ""     comma-separated utterance ids to raise on, to
                           exercise the per-utterance error path

Partial text is the reference truncated to the fraction of the utterance
covered, so a partial looks like a growing hypothesis. The final is the
reference verbatim, which makes WER 0 by construction: `--dry-run` measures
the pipeline, never an engine.
"""

from .base import Adapter, now


class MockAdapter(Adapter):
    name = "mock"
    streaming = True
    emits_eou = True
    version = "mock/1"

    DEFAULTS = {
        "partial_every_s": 0.48,
        "partial_delay_s": 0.12,
        "eou_delay_s": 0.25,
        "final_delay_s": 0.40,
        "eou": 1,
        "batch": 0,
        "drop_audio_time": 0,
        "fail_on": "",
    }

    def __init__(self, **opts):
        super().__init__(**opts)
        o = dict(self.DEFAULTS)
        o.update(self.opts)
        self.opts = o
        self.batch = bool(int(o["batch"]))
        self.want_eou = bool(int(o["eou"])) and not self.batch
        self.streaming = not self.batch
        self.emits_eou = self.want_eou
        self.fail_on = {s.strip() for s in str(o["fail_on"]).split(",") if s.strip()}
        # (due_wall_s, event) pairs, released by events() once due.
        self._pending = []
        self._utt = None
        self._ref = ""
        self._next_partial_at = 0.0
        self._audio_s = 0.0

    # -- lifecycle ---------------------------------------------------------
    def open(self, utt=None):
        self._utt = utt or {}
        if str(self._utt.get("id", "")) in self.fail_on:
            raise RuntimeError("mock: fail_on matched id=%s" % self._utt.get("id"))
        self._ref = str(self._utt.get("reference", "") or "")
        self._pending = []
        self._audio_s = 0.0
        self._next_partial_at = float(self.opts["partial_every_s"])

    def feed(self, chunk: bytes, audio_time_end_s: float):
        self._audio_s = audio_time_end_s
        if self.batch:
            return
        every = float(self.opts["partial_every_s"])
        delay = float(self.opts["partial_delay_s"])
        while every > 0 and audio_time_end_s + 1e-9 >= self._next_partial_at:
            covered = self._next_partial_at
            ev = {
                "type": "partial",
                "text": self._prefix(covered),
                "audio_time_s": None if int(self.opts["drop_audio_time"])
                                else round(covered, 4),
            }
            # Due `delay` after the chunk that carried `covered` was fed,
            # which is now: the harness feeds in real time.
            self._pending.append((now() + delay, ev))
            self._next_partial_at += every

    def end_of_speech(self):
        t0 = now()
        if self.want_eou:
            self._pending.append((t0 + float(self.opts["eou_delay_s"]), {
                "type": "eou",
                "text": "",
                "audio_time_s": round(self._audio_s, 4),
            }))
        self._pending.append((t0 + float(self.opts["final_delay_s"]), {
            "type": "final",
            "text": self._ref,
            "audio_time_s": round(self._audio_s, 4),
        }))

    def events(self):
        t = now()
        due = [(d, e) for (d, e) in self._pending if d <= t]
        self._pending = [(d, e) for (d, e) in self._pending if d > t]
        due.sort(key=lambda p: p[0])
        out = []
        for _d, e in due:
            e = dict(e)
            e["wall_s"] = t          # stamped when it became visible
            out.append(e)
        return iter(out)

    def close(self):
        self._pending = []
        self._utt = None

    # -- helpers -----------------------------------------------------------
    def _prefix(self, covered_s: float) -> str:
        """The reference truncated to the fraction of the audio covered."""
        dur = float(self._utt.get("duration_s") or 0.0) if self._utt else 0.0
        words = self._ref.split()
        if not words:
            return ""
        frac = 1.0 if dur <= 0 else max(0.0, min(1.0, covered_s / dur))
        k = max(1, int(round(frac * len(words))))
        return " ".join(words[:k])


def build(**opts) -> Adapter:
    """Factory the harness calls. Every adapter module exposes one."""
    return MockAdapter(**opts)


USAGE = """\
mock adapter — the no-engine path, for validating the harness itself.

  python3 bench/04/stream_feed.py --dry-run --manifest bench/04/corpus/manifest.tsv \\
      --limit 5 --out bench/04/runs/dryrun

It echoes each manifest row's reference back on a fixed schedule of fake
delays, so every latency the harness reports is a known number:

  partial latency ~= partial_delay_s   (default 0.12 s)
  eou latency     ~= eou_delay_s       (default 0.25 s)
  final latency   ~= final_delay_s     (default 0.40 s)

and a 3 s WAV takes ~3 s to feed, because the feeder paces to wall clock.
Options, via --adapter-opt k=v (repeatable):

  partial_every_s=0.48  partial_delay_s=0.12  eou_delay_s=0.25
  final_delay_s=0.40    eou=1                 batch=0
  drop_audio_time=0     fail_on=<id,id>

  batch=1            behave like a batch-only engine: final only, partial
                     and EOU metrics read "n/a"
  drop_audio_time=1  omit audio_time_s from partials, exercising the
                     harness's fallback (charge the event to the last chunk)
  fail_on=id1,id2    raise on those utterances, exercising the error path

With no --manifest and --dry-run, the harness prints this text and exits 0.
"""
