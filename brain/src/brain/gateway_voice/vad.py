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

import dataclasses
import logging
import os
import pathlib
from typing import Protocol, runtime_checkable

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

    def emit(self, kind: str, *, silence_s: float = 0.0, source: str = "") -> None:
        """Queue one event for the next `feed`."""
        self._queued.append(VadEvent(kind, self._t, silence_s, source))

    def feed(self, pcm16: bytes) -> list[VadEvent]:
        self._t += len(pcm16) / (2.0 * self.sample_rate)
        self.fed_s = self._t
        out, self._queued = self._queued, []
        out = [dataclasses.replace(e, at_s=self._t) for e in out]
        for event in out:
            self._speaking = event.kind == "speech_start"
        return out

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
    ) -> None:
        import numpy as np
        import onnxruntime as ort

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
        """PCM16LE mono in, events out. Odd trailing byte is the caller's."""
        np = self._np
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        events: list[VadEvent] = []
        self._buf = np.concatenate([self._buf, audio])
        while len(self._buf) >= WINDOW:
            window, self._buf = self._buf[:WINDOW], self._buf[WINDOW:]
            self._t += WINDOW
            now = self._t / self.sample_rate
            prob = self._prob(window)
            if prob >= self.threshold:
                self._silence_run = 0
                self._speech_run += WINDOW
                if not self._triggered and self._speech_run >= self.min_speech_samples:
                    self._triggered = True
                    self._weak_run = 0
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
