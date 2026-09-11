"""What the microphone had just heard, and whether the robot was audible.

Task 30 Part B.3's follow-up, and the whole of it. The `run_aborted` row
shipped that morning had its first live day that evening: Ryan's session,
`reachy`, 20:16:13Z-20:42:23Z, **187 turns and 143 aborts (76 %)**, every one
`why=body_abort reason=user`, against **210 STT `speech_end` finals** -- eight
detected utterances a minute, sustained.

`why` worked. It gave one answer to every one of the 143 and that is the limit
of what one answer can do, because three readings fit those rows equally well
(`docs/results/30-voice-gateway-morning-faults.md`, Part B.3):

1. **Deliberate testing** -- Ryan exercising barge-in, which is the behaviour
   he specified at 16:10Z.
2. **Non-directed speech** -- the mic picking up talk not aimed at the robot.
   Ryan raised it himself: *"it's probably picking up speech with me in the
   room."*
3. **The robot hearing itself** -- ruled out as the *whole* story, because 55
   of the 143 aborts happened before any audio existed, but not as a part.

Part C is "overlapping replies queue, but a barge clears the queue", and that
design assumes a barge is deliberate. Under reading 2 the same queue discards
the robot's reply whenever the room is noisy, so **Part C cannot be designed
until the three separate**, and nothing in the ledger separates them.

WHAT THIS MODULE IS. The two facts that separate them, taken where they are
known and read where the abort is recorded:

* **What was heard** -- the STT final or partial nearest before the abort, on
  that session: its text, whether it was a final or a partial, the socket it
  came off, and how long before the abort it landed.
* **Whether the robot was audible** -- twice, deliberately: at the instant the
  microphone heard the utterance (`heard_while_speaking`, which is reading 3's
  own field) and at the instant the abort landed (`speaking`). They are not
  the same fact and they can honestly disagree, because the gateway's own
  barge-in (`gateway_voice/session.py:_barge_in`) may cancel the audio on the
  speech onset a moment before the Pi's `chat.abort` arrives to end the run.
  Recording only the second would have made every locally-barged self-echo
  look like silence.

WHERE IT LIVES AND WHY HERE. The microphone socket, the speaking socket and
the run engine are three different objects and, on the deployed topology, the
first two are different *sockets*: the Pi opens one per reply (contract 2.3)
while the mic socket runs for the session's life. So this is a process-wide
registry keyed by session id, exactly as `pacing.SpeechProgressRegistry` is
for the unspoken-text buffer -- the gateway writes, `turn/engine.py` reads,
and neither takes a new constructor argument for it.

The speaking side is a **callable the speaker registers**, not a value it
pushes: `Speaking` is asked for at the abort, so `speaking_audio_ms` is the
audio that had really gone out by then rather than whatever the last push
happened to catch. This is `SpeechProgress.set_flush`'s arrangement and its
rule holds here too -- the probe is called from the engine's own finalize and
must not block.

NOTHING HERE IS ALLOWED TO COST A TURN. Every read swallows what the probe
raises and answers with the empty snapshot, the same bargain
`why.write_row` makes: a record is never worth a turn.
"""

from __future__ import annotations

import dataclasses
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

#: **How much of the heard utterance the row carries.** The precedent is
#: `gateway_voice/tts.py`'s `CLAUSE_TEXT_MAX_CHARS`, and so is the property
#: that makes it safe: `heard_chars` is the FULL length and is taken from the
#: same string the bounded text is sliced from, so the two cannot disagree by
#: construction. That property is the reason tonight's speaker-side question
#: was answerable at all, and it is carried over here deliberately.
#:
#: 200 rather than 120 because this is a person's utterance and not a clause
#: the cutter sized: `max_speech_s` is 15 s, which is far more speech than 120
#: characters, and the whole point of the field is that a reader can tell "hey
#: reachy, stop" from a sentence of room conversation. A partial longer than
#: this is still counted whole by `heard_chars` and says so with
#: `heard_text_truncated`.
HEARD_TEXT_MAX_CHARS = 200

#: `heard_kind`: the STT event this was. A closed set of two.
KIND_FINAL = "final"
KIND_PARTIAL = "partial"


@dataclasses.dataclass(frozen=True, slots=True)
class Heard:
    """One STT observation, as the microphone socket saw it.

    `text` is kept WHOLE. The bound is applied when the row is built, so the
    length that goes on the row is the length of this string and not of the
    slice -- see `HEARD_TEXT_MAX_CHARS`.

    `at` is `time.monotonic()`, which means nothing outside this process; it
    is never stored and exists only so `HeardRegistry.snapshot` can subtract
    it from the abort's own reading of the same clock.
    """

    text: str = ""
    final: bool = False
    socket_id: str = ""
    #: Was the robot's own audio playing when THIS utterance was heard? The
    #: field reading 3 is counted from.
    while_speaking: bool = False
    at: float = 0.0


@dataclasses.dataclass(frozen=True, slots=True)
class Speaking:
    """The robot's own audio, as the speaking socket sees it right now.

    `audio_ms` is PCM handed to the socket (`VoiceSession._audio_ms`, ruling
    4: "what the Pi could have played"), `elapsed_ms` is wall clock since
    `audio.start`. They are both here because they are different quantities --
    the gateway can run ahead of real time -- and "how far into the reply" is
    only trustworthy when the two agree.
    """

    playing: bool = False
    audio_ms: int | None = None
    elapsed_ms: int | None = None
    clause_index: int | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class Listening:
    """One abort's room: what was heard, how long ago, and who was talking.

    The flattened form goes on the `run_aborted` row beside `why`, through
    `why.build_aborted_row`, which does nothing to it but `update`. The empty
    instance is a legitimate answer and is what a session with no voice socket
    gets: every field is present on every aborted row, null when unknown, so
    "no `heard_text`" and "the column does not apply here" are never confused.
    """

    heard: Heard | None = None
    #: Milliseconds between the heard utterance and the abort.
    heard_ms: float | None = None
    speaking: Speaking = dataclasses.field(default_factory=Speaking)

    def as_json(self) -> dict[str, Any]:
        heard = self.heard
        # ONE string, read once: the slice, the truncation flag and the two
        # counts all come from `text`, so a row cannot say 200 characters and
        # count 512. This is the `ClauseMark.as_row` property, restated.
        text = "" if heard is None else heard.text
        speaking = self.speaking
        playing = bool(speaking.playing)
        return {
            "heard_text": None if heard is None else text[:HEARD_TEXT_MAX_CHARS],
            "heard_text_truncated": heard is not None and len(text) > HEARD_TEXT_MAX_CHARS,
            "heard_chars": None if heard is None else len(text),
            "heard_words": None if heard is None else len(text.split()),
            "heard_kind": (
                None if heard is None else (KIND_FINAL if heard.final else KIND_PARTIAL)
            ),
            "heard_socket_id": None if heard is None else (heard.socket_id or None),
            "heard_ms_before_abort": (
                None if self.heard_ms is None else round(float(self.heard_ms), 1)
            ),
            "heard_while_speaking": None if heard is None else bool(heard.while_speaking),
            # The abort's own instant. Always a boolean -- "the robot was not
            # speaking" is an answer and `null` would not be.
            "speaking": playing,
            # "IF SO, how far into the reply": null when it was not speaking,
            # because the numbers a silent socket still holds describe the
            # reply it finished, not this abort.
            "speaking_audio_ms": speaking.audio_ms if playing else None,
            "speaking_elapsed_ms": speaking.elapsed_ms if playing else None,
            "speaking_clause_index": speaking.clause_index if playing else None,
        }


#: The empty room: no socket, nothing heard, nothing playing. A module-level
#: constant because `build_aborted_row` takes it on every row that has no
#: `Listening` of its own, and it is immutable.
NOTHING = Listening()


class HeardRegistry:
    """Session id -> the last utterance, and the session's speaking probe.

    One process-wide instance (`HEARD`). The microphone socket calls
    `note_heard` on every STT partial and final; the speaking socket registers
    `attach_speaker` when its first PCM frame goes out and drops it when the
    socket closes; `turn/engine.py` calls `snapshot` once per aborted run.

    Locked, for the same reason `SpeechProgress` is: the writers are the voice
    gateway's tasks and the reader is the engine's, they are on one loop
    today, and there is no reason for the type to depend on that staying true.
    The probe is taken under the lock and CALLED outside it, so a slow speaker
    cannot hold the mic socket's next partial.
    """

    __slots__ = ("_heard", "_lock", "_speakers")

    def __init__(self) -> None:
        self._heard: dict[str, Heard] = {}
        self._speakers: dict[str, Callable[[], Speaking | None]] = {}
        self._lock = threading.Lock()

    # -- the microphone socket's side -------------------------------------

    def note_heard(
        self,
        session_id: str,
        *,
        text: str,
        final: bool,
        socket_id: str = "",
        while_speaking: bool | None = None,
        at: float | None = None,
    ) -> None:
        """One STT partial or final. The newest wins; only one is kept.

        **Empty text is not an utterance** and is dropped: a partial that
        transcribed to nothing would otherwise become "the thing heard nearest
        the abort" and hide the words that were actually said.

        `while_speaking` defaults to asking this registry, which is the right
        answer in every caller: the microphone socket is not the socket that
        holds the audio and cannot see its state directly.
        """
        body = (text or "").strip()
        if not body:
            return
        if while_speaking is None:
            audible = self.speaking(session_id).playing
        else:
            audible = bool(while_speaking)
        mark = Heard(
            text=text or "",
            final=bool(final),
            socket_id=socket_id or "",
            while_speaking=audible,
            at=time.monotonic() if at is None else float(at),
        )
        with self._lock:
            self._heard[session_id] = mark

    # -- the speaking socket's side ---------------------------------------

    def attach_speaker(self, session_id: str, probe: Callable[[], Speaking | None]) -> None:
        """Register "ask me whether I am playing, and how far in".

        The newest registration wins: the Pi opens one socket per reply, so
        the socket that is speaking now is the one that registered last.
        """
        with self._lock:
            self._speakers[session_id] = probe

    def detach_speaker(
        self, session_id: str, probe: Callable[[], Speaking | None] | None = None
    ) -> None:
        """Drop the session's probe. A stale detach is a no-op, so a closing
        socket cannot unhook the one that replaced it -- `SpeechProgress`'s
        rule, and the Pi's socket-per-reply is why both need it."""
        with self._lock:
            current = self._speakers.get(session_id)
            if current is not None and (probe is None or current == probe):
                del self._speakers[session_id]

    def speaking(self, session_id: str) -> Speaking:
        """Is the robot audible on this session, and how far into the reply?

        Never raises and never blocks the caller's own accounting: a probe
        that fails answers "not speaking", which is the same bargain the rest
        of this record makes.
        """
        with self._lock:
            probe = self._speakers.get(session_id)
        if probe is None:
            return Speaking()
        try:
            state = probe()
        except Exception:  # noqa: BLE001 - a record is never worth a turn
            log.debug("the speaking probe for %s failed", session_id, exc_info=True)
            return Speaking()
        return state if isinstance(state, Speaking) else Speaking()

    # -- the engine's side -------------------------------------------------

    def snapshot(self, session_id: str, *, now: float | None = None) -> Listening:
        """The room at this instant. One `time.monotonic()` read, so the age
        of the utterance and the state of the audio are the same moment."""
        instant = time.monotonic() if now is None else float(now)
        with self._lock:
            mark = self._heard.get(session_id)
        ms = None if mark is None else max(0.0, (instant - mark.at) * 1000.0)
        return Listening(heard=mark, heard_ms=ms, speaking=self.speaking(session_id))

    # -- lifecycle ---------------------------------------------------------

    def forget(self, session_id: str) -> None:
        """Drop everything for one session."""
        with self._lock:
            self._heard.pop(session_id, None)
            self._speakers.pop(session_id, None)

    def clear(self) -> None:
        """Empty the whole registry. Tests, and nothing else."""
        with self._lock:
            self._heard.clear()
            self._speakers.clear()


#: The process-wide registry. `gateway_voice/session.py` writes it and
#: `turn/engine.py` reads it; nothing constructs a second one but a test.
HEARD = HeardRegistry()


__all__ = [
    "HEARD",
    "HEARD_TEXT_MAX_CHARS",
    "KIND_FINAL",
    "KIND_PARTIAL",
    "NOTHING",
    "Heard",
    "HeardRegistry",
    "Listening",
    "Speaking",
]
