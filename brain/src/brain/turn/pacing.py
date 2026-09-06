"""Task 10 Part D: decode paced to speech, and the knobs that turn it on.

`REWRITE-PLAN.md` 6.1, last of the "re-derive differently" bullets: "The
reply's own decode yields to its speech ... Decode at 7 to 11 tok/s outruns
speech at about 3 tok/s, so the brain does not need the whole reply early.
Task 10 measures decode in sentence-sized bursts paced to playback against
continuous decode; if it holds first audio and removes the underruns, it
becomes the rule."

This module is the *mechanism*, not the decision. It holds three things and
no state machine:

1. **`PacingConfig`** -- the four knobs, read from the environment.
   `turn.decode_pacing` is `BRAIN_DECODE_PACING`, `off` (today) or `paced`,
   and it defaults to `off`, so nothing here runs unless it is asked for.
2. **`SpeechProgress`** -- the "unspoken text buffer" as a number the run
   engine can read. Task D's threshold is "6 s of speech at the measured
   15 chars/s", and the only honest way to know how much speech is still
   owed is to compare what has been *emitted* as reply text with what has
   had its *audio sent to the Pi*. The voice session owns both sides of
   that: it sees every `assistant_delta` on the hub and it is the thing
   that writes PCM frames down the socket. So the voice session updates
   this object and the engine only reads it.
3. **`cut_at_sentence_end`** -- the post-hoc truncation of a burst, using
   the *same* boundary rule the TTS adapter cuts clauses with
   (`gateway_voice/tts.py`, `ClauseCutter`). Imported, never re-spelled: a
   second copy of "what ends a sentence" is a bug waiting for a decimal
   point.

**Degrading to continuous.** A brain with no voice socket attached -- a
text-only `/robot` turn, the conformance client, the prefix warm -- has no
`SpeechProgress` for its session, so there is nothing to pace against.
`paced` in that case *is* `off`: the engine takes the continuous path. That
is deliberate. Pacing exists to stop the reply outrunning the speaker; with
no speaker there is nothing to outrun, and a turn that waited on a buffer
that never drains would simply hang.

**What the voice gateway calls** (task 10 Part C.2 / D; the hook ships here so
the wiring stays small):

    from ..turn.pacing import PROGRESS, SpeechProgress

    # once per SESSION, in `driven.RunObserver.start()` -- while any voice
    # socket on the session is open, not while one socket is speaking, because
    # the Pi opens one socket per reply and a hook that came and went with it
    # was never there when a run started:
    self.progress = PROGRESS.attach(self.session_id, SpeechProgress())
    #    ... and PROGRESS.detach(...) when the last socket closes

    # per turn, on the session's `user_message_ack`:
    self.progress.reset()

    # in _on_delta(), after parse_tags, on the speakable text:
    self._progress.note_emitted(speech)

    # in _speak(), once the clause's audio (and its pause) has gone out:
    self._progress.note_spoken(item.text)

`note_emitted` takes the text *after* the tag and cue strip, because
`[EMOTION:curious]` is never spoken and must not be counted as speech owed.
`note_spoken` is credited per clause, when the clause's frames have been
handed to `send_bytes`; that is the coarsest the accounting gets (a clause
is 1 to 4 s at 15 chars/s) and it is the point at which the bytes are the
Pi's problem, which is what "sent" means here.
"""

from __future__ import annotations

import dataclasses
import os
import threading
from collections.abc import Mapping

from ..gateway_voice.tts import SENTENCE_MARKS, ClauseCutter

__all__ = [
    "DEFAULT_BUFFER_S",
    "DEFAULT_BURST_TOKENS",
    "DEFAULT_CHARS_PER_S",
    "MODE_OFF",
    "MODE_PACED",
    "PROGRESS",
    "PacingConfig",
    "SpeechProgress",
    "SpeechProgressRegistry",
    "cut_at_sentence_end",
]

#: `turn.decode_pacing`. Two values and no third: the brief's experiment is
#: a comparison of two arms, not a spectrum.
MODE_OFF = "off"
MODE_PACED = "paced"

#: "about one sentence" (task 10 Part D). Qwen3 averages a little over two
#: characters a token in English prose, so 40 tokens is ~90 characters, which
#: is one sentence of the reply template plus its trailing space.
DEFAULT_BURST_TOKENS = 40
#: "6 s of speech" -- the unspoken buffer the next burst is issued under.
DEFAULT_BUFFER_S = 6.0
#: Task 09's measured speaking rate, `docs/results/09-...md` Part D.
DEFAULT_CHARS_PER_S = 15.0


def _flag_int(value: str | None, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _flag_float(value: str | None, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


@dataclasses.dataclass(frozen=True, slots=True)
class PacingConfig:
    """The four knobs. `off` is the default and the byte-identical path."""

    mode: str = MODE_OFF
    burst_tokens: int = DEFAULT_BURST_TOKENS
    buffer_s: float = DEFAULT_BUFFER_S
    chars_per_s: float = DEFAULT_CHARS_PER_S

    @property
    def paced(self) -> bool:
        return self.mode == MODE_PACED

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> PacingConfig:
        get = (os.environ if env is None else env).get
        mode = (get("BRAIN_DECODE_PACING") or MODE_OFF).strip().lower()
        if mode not in (MODE_OFF, MODE_PACED):
            # An unknown value is `off`: a typo in the env file must not turn
            # an experiment on in front of a person.
            mode = MODE_OFF
        return cls(
            mode=mode,
            burst_tokens=max(1, _flag_int(get("BRAIN_PACING_BURST_TOKENS"), DEFAULT_BURST_TOKENS)),
            buffer_s=max(0.0, _flag_float(get("BRAIN_PACING_BUFFER_S"), DEFAULT_BUFFER_S)),
            chars_per_s=max(
                1.0, _flag_float(get("BRAIN_PACING_CHARS_PER_S"), DEFAULT_CHARS_PER_S)
            ),
        )


class SpeechProgress:
    """The unspoken text buffer: chars emitted, chars whose audio has gone.

    Plain counters behind a lock, because the writer (the voice session's
    tasks) and the reader (the run engine's drive task) are different tasks
    on the same loop today and there is no reason to make the type depend on
    that staying true. Both counters are monotonic within a turn and are
    reset together by `reset()`.
    """

    __slots__ = ("_emitted", "_lock", "_spoken", "chars_per_s")

    def __init__(self, chars_per_s: float = DEFAULT_CHARS_PER_S) -> None:
        self.chars_per_s = float(chars_per_s)
        self._emitted = 0
        self._spoken = 0
        self._lock = threading.Lock()

    # -- the voice session's side ----------------------------------------

    def note_emitted(self, text: str | int) -> None:
        """Reply text that has left the brain, tags and cues already stripped."""
        n = text if isinstance(text, int) else len(text)
        with self._lock:
            self._emitted += max(0, n)

    def note_spoken(self, text: str | int) -> None:
        """Text whose audio has been handed to the socket."""
        n = text if isinstance(text, int) else len(text)
        with self._lock:
            self._spoken += max(0, n)

    def reset(self) -> None:
        """A new turn starts with an empty buffer."""
        with self._lock:
            self._emitted = 0
            self._spoken = 0

    # -- the engine's side -----------------------------------------------

    @property
    def emitted_chars(self) -> int:
        with self._lock:
            return self._emitted

    @property
    def spoken_chars(self) -> int:
        with self._lock:
            return self._spoken

    def unspoken_chars(self) -> int:
        with self._lock:
            return max(0, self._emitted - self._spoken)

    def unspoken_seconds(self, chars_per_s: float | None = None) -> float:
        """Seconds of speech the Pi still owes, at `chars_per_s`."""
        rate = self.chars_per_s if chars_per_s is None else float(chars_per_s)
        if rate <= 0:
            return 0.0
        return self.unspoken_chars() / rate

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"SpeechProgress(emitted={self.emitted_chars}, spoken={self.spoken_chars}, "
            f"unspoken={self.unspoken_seconds():.2f}s)"
        )


class SpeechProgressRegistry:
    """Session id to `SpeechProgress`, so the engine takes no new constructor.

    One process-wide instance (`PROGRESS`) is the wiring between the voice
    gateway and the run engine: the gateway attaches one per session while a
    voice socket that could lead to speech is open (`driven.RunObserver`) and
    detaches it when the last one closes, and the engine looks up by
    `session_id` -- at every burst boundary, so the socket that speaks a reply
    may attach after the run started. A session with nothing attached reads as
    `None`, which is how a text-only turn degrades to continuous decode.
    """

    __slots__ = ("_by_session", "_lock")

    def __init__(self) -> None:
        self._by_session: dict[str, SpeechProgress] = {}
        self._lock = threading.Lock()

    def attach(self, session_id: str, progress: SpeechProgress) -> SpeechProgress:
        with self._lock:
            self._by_session[session_id] = progress
        return progress

    def detach(self, session_id: str, progress: SpeechProgress | None = None) -> None:
        """Remove the session's hook; a stale detach (the socket that is no
        longer the attached one) is a no-op, so two overlapping sockets on one
        session cannot unhook each other."""
        with self._lock:
            current = self._by_session.get(session_id)
            if current is not None and (progress is None or current is progress):
                del self._by_session[session_id]

    def get(self, session_id: str) -> SpeechProgress | None:
        with self._lock:
            return self._by_session.get(session_id)

    __call__ = get

    def clear(self) -> None:
        with self._lock:
            self._by_session.clear()


#: The process-wide registry. `app.py` hands it to the engine; the voice
#: session attaches to it. Tests build their own rather than touching this.
PROGRESS = SpeechProgressRegistry()


# --------------------------------------------------------------------------
# the burst boundary
# --------------------------------------------------------------------------


def cut_at_sentence_end(text: str) -> tuple[str, str]:
    """Split a burst into (whole sentences, the partial tail after them).

    The boundary rule is `ClauseCutter`'s, imported rather than restated: a
    sentence mark counts only when the next character is whitespace, "'1.5'
    and 'e.g.' would cut mid-number/abbreviation". A mark at the very end of
    `text` is **not** taken as a boundary here, because a burst that stopped
    on `max_tokens` may have stopped inside "..." or "3." -- the tail is
    carried into the next burst's prefix instead, where the model finishes it.

    `head + tail == text` always, so a caller that accumulates `head` and
    keeps `tail` loses and duplicates nothing:

        head, tail = cut_at_sentence_end(tail + burst_text)
        prefix += head
        # the next request continues from `prefix + tail`
    """
    if not text:
        return "", ""
    cut = 0
    off = 0
    while off < len(text):
        index = ClauseCutter._first_mark(text[off:], SENTENCE_MARKS)
        if index is None:
            break
        off += index + 1
        if off >= len(text):
            # The mark is the last character: not a boundary yet (see above).
            break
        # Whitespace after the mark belongs to the completed sentence, so the
        # tail never opens with a space and `prefix + tail` reads as written.
        while off < len(text) and text[off].isspace():
            off += 1
        cut = off
    return text[:cut], text[cut:]
