"""Silero VAD v5 on the up-path: the vote, not the decision.

`REWRITE-PLAN.md` 6.2's bake-off row: "VAD is a vote, not the decision." This
module produces the three events `turn_end.py` votes on -- `speech_start`,
`speech_end`, `turn_timeout` -- and owns none of the turn logic.

Every rule and constant here is `docs/rules/voice-gateway.md` section 3 and
the two backstops in section 1 (paths 3b and 4), re-implemented from that
table against the same model file:

* window 512 samples = 32 ms at 16 kHz, "fixed by the model";
* ONNX v5 I/O `{input:[1,576] (64 context + 512 window), state:[2,1,128],
  sr:int64}`, CPU `onnxruntime`, one intra-op thread, "matching silero-vad's
  OnnxWrapper";
* `speech_start` after `VAD_MIN_SPEECH_S` of consecutive speech, `speech_end`
  after `VAD_MIN_SILENCE_S` of sub-threshold audio;
* the weak-run backstop (path 3b): while triggered, frames below
  `VAD_STRONG_THRESHOLD` accumulate and `TURN_MAX_SILENCE_S` of them emits
  `turn_timeout`, because "near-threshold breath/noise can't make a turn
  hang";
* the absolute cap (path 4): `TURN_MAX_SPEECH_S` of an open turn emits
  `turn_timeout`, because otherwise "the session goes permanently deaf after
  one turn";
* VAD state is **not** reset per turn: "Silero state is stream-continuous,
  not turn-scoped; zeroing it each turn would degrade onset detection"
  (`realtime.py:134-135`).

**Why not the `silero-vad` package.** Task 09's brief prefers `silero-vad`
with `onnxruntime` on CPU over torch. `silero-vad` 6.2.1 declares
`torch>=1.12.0` and `torchaudio>=0.12.0` as *hard* dependencies (its `onnx-cpu`
extra only *adds* onnxruntime), so depending on it installs torch into the
brain process -- the thing the brief asks to avoid, and the thing
`docs/rules/voice-gateway.md` section 11 has a whole arena-fragmentation rule
about. So the dependency added is `onnxruntime` alone, and the model file is
the `silero_vad.onnx` out of the `silero_vad-5.1.2-py3-none-any.whl`, which is
the v5 model the rules describe. Path, wheel and sha256 are in
`docs/results/09-voice-gateway-and-robot-deploy.md` Part C.

The engine is only ever asked for a vote, so a missing model or a missing
`onnxruntime` degrades to `None` and the turn rules fall back to their other
paths -- `realtime.py:59-61`, "degrade to engine-EOU-driven turns", carried.
"""

from __future__ import annotations

import array
import dataclasses
import logging
import math
import os
import pathlib
import sys
import time
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

log = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_MODEL_PATH",
    "WINDOW",
    "ScriptedVad",
    "SileroVad",
    "VadEvent",
    "VadVote",
    "load_vad",
]

#: `vad.py:21`, verbatim: "512 samples @ 16 kHz (fixed by the model)".
WINDOW = 512

#: Where task 09 put the file. Overridden by `BRAIN_VOICE_VAD_MODEL`.
DEFAULT_MODEL_PATH = "/home/ryan/build/silero-vad/silero_vad.onnx"


@dataclasses.dataclass(frozen=True)
class VadEvent:
    """`vad.py:25-29`, verbatim shape."""

    kind: str  # "speech_start" | "speech_end" | "turn_timeout"
    at_s: float
    silence_s: float = 0.0
    #: Which backstop produced a `turn_timeout`. Rules discrepancy 5: the
    #: original emitted one event for both and "logs cannot tell them apart";
    #: they are told apart here and the finalize reason still says
    #: `max_silence` for 3b and `max_speech` for 4.
    source: str = ""


@runtime_checkable
class VadVote(Protocol):
    """What `turn_end.py` needs from a voice-activity detector."""

    def feed(self, pcm16: bytes) -> list[VadEvent]:
        """Consume PCM16LE mono at 16 kHz; return the events it produced."""
        ...

    @property
    def speaking(self) -> bool:
        """True while a turn is open by the detector's own reckoning."""
        ...


class ScriptedVad:
    """A `VadVote` a test drives. No model, no onnxruntime, no audio.

    `feed` advances the stream clock by the audio's own duration and returns
    whatever `emit` queued, so a table-driven test can place a `speech_end`
    at an exact audio time without synthesising speech.
    """

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._t = 0.0
        self._queued: list[VadEvent] = []
        self._speaking = False
        self.fed_s = 0.0
        #: TASK 47: the test double's half of the cut tap. `SileroVad` calls
        #: `on_frame(at_s, prob, rms)` once per 512-sample window from inside
        #: its own loop; this does the same so `tests/rules/test_turn_cut.py`
        #: can drive `cut.CutTap` through the REAL wiring
        #: (`session.__init__` sets `vad.on_frame`) without onnxruntime, a
        #: model file, or synthesised speech. `prob` is whatever the test set
        #: last -- there is no model here to ask -- and `rms` is the real
        #: root-mean-square of the bytes fed, so the column that settles the
        #: shell question is never a value the double invented.
        self.on_frame: Callable[[float, float, float], None] | None = None
        #: TASK 54's half of the same double. `SileroVad` fires
        #: `on_onset(first_voiced_wall, open_wall)` once per VAD open; this
        #: fires it on every `speech_start` the test queued, so
        #: `session.__init__`'s real wiring can be driven without onnxruntime,
        #: a model file or synthesised speech.
        #:
        #: THE STAMPS HERE ARE NOT A MEASUREMENT. There is no audio and no
        #: model, so the double cannot know when a first voiced frame arrived:
        #: both stamps are `time.time()` unless a test sets `onset_walls`, and
        #: the 96 ms floor is therefore NOT exercised by this class. A test
        #: that asserts anything about the gap between the two stamps must use
        #: the real `SileroVad` -- the rule CLAUDE.md states as "a rule that
        #: cannot be exercised yet is recorded as untested".
        self.on_onset: Callable[[float, float], None] | None = None
        self.onset_walls: tuple[float, float] | None = None
        self.prob = 0.0
        self._samples = 0
        self._pcm = bytearray()

    def emit(self, kind: str, *, silence_s: float = 0.0, source: str = "") -> None:
        """Queue one event for the next `feed`."""
        self._queued.append(VadEvent(kind, self._t, silence_s, source))

    def feed(self, pcm16: bytes) -> list[VadEvent]:
        self._t += len(pcm16) / (2.0 * self.sample_rate)
        self.fed_s = self._t
        self._tap(pcm16)
        out, self._queued = self._queued, []
        out = [dataclasses.replace(e, at_s=self._t) for e in out]
        for event in out:
            self._speaking = event.kind == "speech_start"
            if event.kind == "speech_start" and self.on_onset is not None:
                first, opened = self.onset_walls or (time.time(), time.time())
                self.on_onset(first, opened)
        return out

    def _tap(self, pcm16: bytes) -> None:
        """One `on_frame` per whole 512-sample window, as the model would.

        The windowing is the real one -- a partial window is carried to the
        next `feed` -- so a test that pushes the contract's 32 ms frames gets
        one tap frame per socket frame, and one that pushes a long buffer gets
        the same series it would have got from the model.
        """
        tap = self.on_frame
        if tap is None:
            return
        self._pcm += pcm16
        step = WINDOW * 2
        while len(self._pcm) >= step:
            chunk, self._pcm = self._pcm[:step], self._pcm[step:]
            self._samples += WINDOW
            samples = array.array("h")
            samples.frombytes(bytes(chunk))
            if sys.byteorder == "big":  # pragma: no cover - contract 2.1 is LE
                samples.byteswap()
            total = 0
            for value in samples:
                total += value * value
            rms = math.sqrt(total / len(samples)) / 32768.0
            tap(self._samples / self.sample_rate, float(self.prob), rms)

    @property
    def speaking(self) -> bool:
        return self._speaking


class SileroVad:
    """Stateful streaming Silero v5, CPU onnxruntime. Rules section 3."""

    def __init__(
        self,
        model_path: str,
        *,
        sample_rate: int = 16000,
        threshold: float = 0.5,
        min_silence_s: float = 0.35,
        min_speech_s: float = 0.10,
        max_silence_s: float = 2.0,
        strong_threshold: float = 0.70,
        max_turn_s: float = 12.0,
        num_threads: int = 1,
        on_frame: Callable[[float, float, float], None] | None = None,
        on_onset: Callable[[float, float], None] | None = None,
    ) -> None:
        import numpy as np

        from brain.ort_quiet import load_onnxruntime

        ort = load_onnxruntime()  # 857: its telemetry off, set before the import

        self._np = np
        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = num_threads
        self._sess = ort.InferenceSession(
            model_path, sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.model_path = model_path
        self.sample_rate = sample_rate
        self.threshold = threshold
        self.strong_threshold = strong_threshold
        self.min_silence_samples = int(min_silence_s * sample_rate)
        self.min_speech_samples = int(min_speech_s * sample_rate)
        #: 0 turns the backstop off, as in the original.
        self.max_silence_samples = int(max_silence_s * sample_rate)
        self.max_turn_samples = int(max_turn_s * sample_rate)
        self._sr = np.array(sample_rate, dtype=np.int64)
        #: TASK 47's tap, and the ONLY thing this module gained for it.
        #: `None` -- the default, and every build that is not the voice
        #: session's -- makes the whole instrument one attribute load and one
        #: `is not None` per frame. `cut.CutTap.note` is what
        #: `session.__init__` puts here; see `cut.py`'s header for why the
        #: tap is inside this loop and not around it (the probability exists
        #: only here, and the RMS must be the SAME 512 samples the
        #: probability was computed from or the two series are not aligned).
        self.on_frame = on_frame
        #: TASK 54 PART B.1'S TAP, AND IT IS THE ONLY THING THIS MODULE GAINED
        #: FOR IT. `on_onset(first_voiced_wall, open_wall)` fires exactly once
        #: per VAD open, on the line that sets `_triggered`, with two WALL
        #: CLOCK stamps taken at the moment.
        #:
        #: WHY HERE AND NOT AT `turn_end._on_vad`. Results 54 A.1: this line
        #: is the onset's birthplace and `_on_vad` is the same synchronous
        #: call stack microseconds later -- `feed` returns a list,
        #: `session.py:1292` iterates it, `_on_vad` is a plain callback, no
        #: await between them. The later tap buys nothing and loses the
        #: distinction the task rests on.
        #:
        #: WHY TWO STAMPS. Everything downstream of here is on the AUDIO
        #: clock (`now = self._t / self.sample_rate`, line 262), which means
        #: nothing off-process; results 54 A.1's headline is that NEITHER
        #: wall stamp exists today, and that the 96 ms between them is
        #: ARITHMETIC from `min_speech_samples = 1600` against a 512-sample
        #: window, not a measurement. Part D measures the wall gap for the
        #: first time, so the first-voiced-frame stamp is captured when the
        #: run begins and carried here; it is never reconstructed by
        #: subtracting the arithmetic floor.
        self.on_onset = on_onset
        self.reset()

    def reset(self) -> None:
        """Zero the model state. Called once, at construction: `_reset_turn`
        deliberately leaves it alone (rules 1, "Silero state is not reset per
        turn")."""
        np = self._np
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(64, dtype=np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self._t = 0
        self._triggered = False
        self._silence_run = 0
        self._weak_run = 0
        self._speech_run = 0
        self._trigger_run = 0
        #: TASK 54 B.1: wall clock at the first voiced frame of the CURRENT
        #: consecutive run. Stamped when a run begins (`_speech_run` is 0 and
        #: this frame cleared the threshold) and read once, at the open. It is
        #: the stamp line 274 has always discarded.
        self._run_started_wall = 0.0
        self.last_prob = 0.0

    @property
    def speaking(self) -> bool:
        return self._triggered

    def _prob(self, window) -> float:
        np = self._np
        inp = np.concatenate([self._context, window]).reshape(1, 64 + WINDOW).astype(np.float32)
        feeds = {"input": inp, "state": self._state, "sr": self._sr}
        out, self._state = self._sess.run(None, feeds)
        self._context = window[-64:]
        self.last_prob = float(np.asarray(out[0]).flatten()[0])
        return self.last_prob

    def feed(self, pcm16: bytes) -> list[VadEvent]:
        """PCM16LE mono in, events out. Odd trailing byte is the caller's.

        `decide(score(pcm16))`: the one synchronous form, for every caller
        that is not the voice session's loop."""
        return self.decide(self.score(pcm16))

    def score(self, pcm16: bytes) -> list[tuple[Any, float]]:
        """BRIEF 612: THE MODEL HALF, `(window, probability)` per whole window.

        Touches only the model's own state (the frame buffer, the 64-sample
        context, Silero's recurrent state), so the voice session runs it on a
        worker thread and awaits it (`TurnEndpointer.feed_audio_awaited`):
        the inference no longer holds the loop. One frame's calls are made in
        order and one frame at a time -- the socket's frames are awaited in
        turn -- so the stream-continuous state is advanced exactly as before.
        """
        np = self._np
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        self._buf = np.concatenate([self._buf, audio])
        scored: list[tuple[Any, float]] = []
        while len(self._buf) >= WINDOW:
            window, self._buf = self._buf[:WINDOW], self._buf[WINDOW:]
            scored.append((window, self._prob(window)))
        return scored

    def decide(self, scored: list[tuple[Any, float]]) -> list[VadEvent]:
        """BRIEF 612: THE RULES HALF, on the caller's thread (the loop): the
        audio clock, the runs, the backstops, and both taps (`on_frame`,
        `on_onset`), which reach the session's own state."""
        np = self._np
        events: list[VadEvent] = []
        for window, prob in scored:
            self._t += WINDOW
            now = self._t / self.sample_rate
            tap = self.on_frame
            if tap is not None:
                # TASK 47. The frame's own root-mean-square, in the full-scale
                # units `window` is already in -- no second copy of the audio
                # and no second conversion. It is ~1 us of numpy over 512
                # float32 against the tens of microseconds `self._prob` has
                # just spent on the same 512, and it is the column that tells
                # "Silero called silence early" from "the shell stopped
                # sending voiced audio early", which nothing else can.
                tap(now, prob, float(np.sqrt(np.mean(window * window))))
            if prob >= self.threshold:
                self._silence_run = 0
                if self._speech_run == 0:
                    # TASK 54 B.1. The first voiced frame of this run. The run
                    # that opens the VAD must be CONSECUTIVE -- the `else`
                    # branch below zeroes `_speech_run` on any sub-threshold
                    # frame -- so the run that is standing when the fourth
                    # window clears 1,600 samples is the one that began here.
                    #
                    # WHAT THIS STOPWATCH STOPS ON, because a stopwatch is
                    # named by what it stops on: it is the wall clock at the
                    # moment the VAD SCORED this window, not the moment the
                    # frame arrived off the socket. Results 54 A.1: PCM
                    # reaches the gateway at `session.py:1244` and the VAD is
                    # not fed until `session.py:1291`, with `await
                    # self.stt.push(data)` and a network await in between. The
                    # OPEN stamp is taken at the same point of the same loop,
                    # so the GAP between the two is measured consistently and
                    # the ingest latency cancels out of it; what neither stamp
                    # contains is that socket-to-VAD latency itself, which is
                    # a span nothing on this box has ever measured. BRIEF 612:
                    # both are now taken as `decide` reads the window, just
                    # after the worker thread scored it (one thread hop).
                    self._run_started_wall = time.time()
                self._speech_run += WINDOW
                if not self._triggered and self._speech_run >= self.min_speech_samples:
                    self._triggered = True
                    self._weak_run = 0
                    # TASK 54 B.1: the onset, published before `speech_start`
                    # is even queued. `brain.speech_onset.OnsetWriter` swallows
                    # its own failures, so this cannot raise into the VAD; the
                    # measured cost of the write is 22.6 us p50 on tmpfs
                    # (`bench/54/gx10-1/B/read-cost.txt`), against a 96 ms
                    # floor it sits inside.
                    onset = self.on_onset
                    if onset is not None:
                        onset(self._run_started_wall, time.time())
                    events.append(VadEvent("speech_start", now))
            else:
                self._speech_run = 0
                if self._triggered:
                    self._silence_run += WINDOW
                    if self._silence_run >= self.min_silence_samples:
                        self._triggered = False
                        events.append(
                            VadEvent("speech_end", now, self._silence_run / self.sample_rate)
                        )
            # Path 3b, the weak-run backstop.
            if self._triggered and self.max_silence_samples:
                if prob >= self.strong_threshold:
                    self._weak_run = 0
                else:
                    self._weak_run += WINDOW
                    if self._weak_run >= self.max_silence_samples:
                        self._triggered = False
                        self._silence_run = self._weak_run = 0
                        events.append(
                            VadEvent(
                                "turn_timeout",
                                now,
                                self.max_silence_samples / self.sample_rate,
                                "max_silence",
                            )
                        )
            # Path 4, the absolute cap.
            if self._triggered:
                self._trigger_run += WINDOW
                if self.max_turn_samples and self._trigger_run >= self.max_turn_samples:
                    self._triggered = False
                    self._silence_run = self._weak_run = self._trigger_run = 0
                    events.append(
                        VadEvent(
                            "turn_timeout",
                            now,
                            self.max_turn_samples / self.sample_rate,
                            "max_speech",
                        )
                    )
            else:
                self._trigger_run = 0
        return events


def load_vad(model_path: str | None = None, **kwargs) -> VadVote | None:
    """Build a `SileroVad`, or `None` when it cannot be built.

    `config.py:81`, carried: "If the model/onnxruntime is missing, VAD
    degrades off." The caller keeps serving with the remaining turn-end paths.
    """
    path = model_path or os.environ.get("BRAIN_VOICE_VAD_MODEL") or DEFAULT_MODEL_PATH
    if not pathlib.Path(path).expanduser().is_file():
        log.warning("voice: no Silero model at %s; VAD degrades off", path)
        return None
    try:
        return SileroVad(str(pathlib.Path(path).expanduser()), **kwargs)
    except Exception as exc:  # noqa: BLE001 - any load failure degrades off
        log.warning("voice: Silero VAD could not be loaded (%s); VAD degrades off", exc)
        return None
