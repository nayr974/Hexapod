"""The STT adapter: the task 09 Part B unit, over its own WebSocket.

Task 04 Part E chose the runtime (NVIDIA NeMo-Speech.cpp) and task 09 Part B
chose how the gateway reaches it: **not** by `dlopen`-ing the C ABI inside the
brain, but over the server mode the same release ships, running as
`deploy/stt-nemo-speech.service` on `ws://127.0.0.1:18801/v1/realtime`. The
reason is in that unit's header and in `bench/09/partB/STT-GATEWAY-HANDOFF.md`:
the CUDA context belongs to systemd, with the page-cache drop in front of it,
and the brain process owns none.

The exchange, from that handoff:

1. connect; the server sends `session.created` at once;
2. one optional `session.update` **before the first audio frame** (rejected
   after audio has started), answered with `session.updated`;
3. audio as raw binary frames, LE PCM16 mono 16 kHz -- byte-identical to the
   Pi's up-path, so frames are relayed and never transcoded;
4. `{"type":"input_audio_buffer.commit"}` ends the turn, and the final comes
   back in reply to it **and only in reply to it** -- the same contract the
   old engine had (rules 1, "the engine emits `{final}` only in reply to
   `{commit}`");
5. one socket carries many turns, so it is opened once per gateway session.

**The one trap, and it is why this file has an accumulator.** The server's
`conversation.item.input_audio_transcription.delta` is **incremental and
sub-word** (`' wid'`, `'en'`, `'ing'`), and most deltas are empty: 122 events
on a 10.55 s clip, roughly 35 with text. The contract's `partial` is
**cumulative** (contract 5.1). So this adapter accumulates per turn and emits
a `partial` only when the accumulated string actually grew. That is not
tidiness: turn-end path 5 re-arms on word growth in the high-water count and
path 2's grace cancels on the same signal, so one `partial` per delta would
feed the endpointer 87 false "no growth" events and 35 true ones in the wrong
shape. An adapter ported from `bench/04/adapters/nemo_speech.py`, whose C ABI
returned the cumulative hypothesis on every interim, is wrong here in exactly
this way.

**No EOU vote.** `asr.endpointing.enable` is false in the unit and stays false
(task 04 Part E: the 800 ms token-silence rule fires 1.2 to 5.9 s *before* end
of speech and doubles WER). Nothing here ever emits an `eou_hint`;
`turn_end.NoLearnedEou` is the vote and it says "no signal".

Latency to budget with. **TASK 09 PART B'S TWO FIGURES ARE BOTH STRUCK
(2026-09-24).** They read: "measured in Part B under the full live load:
partial lag 0.136 s p50 behind the audio it covers, final **0.015 s** after
`commit`." Neither is the number to budget with any more.

* **`commit` -> final: 46.5 ms p50, 93.6 ms p90, n = 5,093.** Ryan's own
  turns, read off `turn_marks` on 2026-09-24 --  `session_id='reachy'`,
  `anchor='speech_end'`, `reason='final'`, `drive=0`
  (`bench/82/gx10-1/a1_distributions.txt:130-145`, task 82 Part A). gx10-2's
  bench measured the same span at **41.0 ms p50 / 41.5 p90** over twelve
  clean renders (`docs/results/82-stt-endpoint-latency.md:97`). The struck
  0.015 s is three times under both and was never reconciled with either.

* **The partial lag is UNMEASURED.** The 0.136 s has stale provenance, and
  the ~100 ms that was offered to replace it was RETRACTED: it measured the
  lag against the ASR's own word-end times, which run +90 to +300 ms late, so
  the instrument used the system under test as its own clock
  (`docs/results/82-stt-endpoint-latency.md:169-302`, B.5 -- "the partial lag
  is not measurable here", and the summary row "retracted"). No figure for it
  exists on either box.

**TWO QUESTIONS, AND THEY MUST NEVER BE DIFFERENCED.** The partial lag is an
**STT service latency** -- how far behind the audio the words arrive. The
silence wait (`turn_end.VAD_MIN_SILENCE_S`) is a **turn-boundary decision** --
how long a pause has to last before it is taken for the end of a turn. A
pause is not necessarily the end of a sentence, so the second is not the first
with slack in it and subtracting one from the other answers nothing. In
particular: the 9.8 % of turns on which Ryan was still speaking after the
commit (31 of 316, `bench/83/gx10-1/in-flight.md:296-318`) is **not** time
spent waiting for words that had already arrived.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, runtime_checkable

from .diarization import SpeakerWord, words_from_event

log = logging.getLogger(__name__)

__all__ = [
    "BYTES_PER_AUDIO_S",
    "CONNECT_BACKOFF_CEILING_S",
    "CONNECT_BACKOFF_FACTOR",
    "CONNECT_BACKOFF_START_S",
    "DEFAULT_STT_URL",
    "DIARIZATION_STATES",
    "DIAR_ACCEPTED",
    "DIAR_ASKED",
    "DIAR_EMPTY",
    "DIAR_NOT_ASKED",
    "DIAR_REFUSED",
    "STT_UPLOAD_LIMIT_BYTES",
    "ConnectBackoff",
    "NemoSpeechWsEngine",
    "SttEngine",
    "SttEvent",
    "SttSessionClock",
    "SttStream",
    "StubSttEngine",
    "StubSttStream",
]

SAMPLE_RATE = 16000

#: Task 30 Part A. The cap on ONE realtime WebSocket, read on gx10-2 from
#: `stt-nemo-speech.service`'s code and unit environment (results 30, at
#: c196677): 512 MiB of **cumulative** audio per socket, the service's
#: built-in default, with no override set anywhere.
STT_UPLOAD_LIMIT_BYTES = 512 * 1024 * 1024

#: 16 kHz mono PCM16 -- the Pi's up-path byte for byte (contract 2.1, and the
#: header above: frames are relayed and never transcoded), so the bytes
#: counted here are the bytes the service counts. 32,000 B/s.
BYTES_PER_AUDIO_S = SAMPLE_RATE * 2

#: `bench/09/partB/STT-GATEWAY-HANDOFF.md`: the unit's socket. The path is the
#: same string as the gateway's own, on a different port and a different
#: protocol; the handoff records the collision.
DEFAULT_STT_URL = "ws://127.0.0.1:18801/v1/realtime"

DELTA = "conversation.item.input_audio_transcription.delta"
COMPLETED = "conversation.item.input_audio_transcription.completed"


#: The three states the acceptance record has, plus the pending one that is
#: never written: task 34 D.2 asks for "asked and accepted", "asked and
#: refused" and "never asked", each recorded positively with its reason, so
#: that a diarizer that quietly stopped answering is one query rather than six
#: more days of NULL indistinguishable from the six before them.
DIAR_NOT_ASKED = "not_asked"
DIAR_ACCEPTED = "accepted"
DIAR_REFUSED = "refused"
#: **Task 34 Part C's third fix: an empty transcription is silence, not a
#: refusal.** The live record read 10 refused against 20 accepted, which says
#: a third of sessions lost diarization; all ten carried the same reason, "the
#: completed event carried no words at all, so nothing was tagged". That is
#: not evidence that diarization was refused -- it is evidence that **nobody
#: said anything**: a silent or noise-only utterance produces a completed
#: event with an empty `words[]` whether or not a diarizer is loaded, so the
#: engine's answer to "is diarization on" is not in it either way.
#:
#: So `empty` is BOTH a count and a state, and never a transition:
#:
#: * as a **count** (`NemoSpeechWsStream.diarization_empty`) it rides on every
#:   row, so an accepted socket that then heard three silences is still
#:   `accepted`, with `empty: 3`. It NEVER overwrites `accepted` or `refused`;
#: * as a **state** it is written in exactly one case -- the socket ended
#:   still pending and the only thing that ever happened on it was silence.
#:   That session has no word evidence either way and calling it `refused`
#:   was the false alarm.
#:
#: The three real refusals are untouched: an `error` answering
#: `session.update`, an echo saying `false`, and **a completed event that
#: carried words with none tagged**. The last is the one that matters and the
#: one easiest to lose while fixing this, so `_note_words` keeps it and a test
#: puts it beside the empty case.
DIAR_EMPTY = "empty"
#: Internal only: asked, no evidence yet. It resolves on the reply to
#: `session.update` or on the first completed transcription, both of which
#: arrive in milliseconds; a socket that closes still pending having heard
#: nothing at all is written as `refused` with "no evidence" as its reason,
#: because what the ledger answers is "did the turns on this socket get a
#: speaker", and the answer was no. A socket that closes still pending having
#: heard only SILENCE is written `empty` instead -- there were no turns on it
#: to lose.
DIAR_ASKED = "asked"
DIARIZATION_STATES = (DIAR_ACCEPTED, DIAR_REFUSED, DIAR_NOT_ASKED, DIAR_EMPTY)


@dataclasses.dataclass(frozen=True)
class SttEvent:
    """One result. `text` is cumulative for the open turn (contract 5.1)."""

    kind: str  # "partial" | "final"
    text: str
    audio_s: float | None = None
    #: Task 34 D.2: the completed event's per-word speaker tags, in the
    #: engine's own order. Empty on every partial, and on every final the
    #: diarizer did not tag. The reduction to one turn speaker is
    #: `diarization.reduce_words`, never done here.
    words: tuple[SpeakerWord, ...] = ()
    #: The socket that produced those tags. The ids are positional and
    #: session-local (results 34 D.1c), so a tag without its epoch is
    #: meaningless and the two travel together from the moment they are read.
    speaker_epoch: str | None = None


@runtime_checkable
class SttStream(Protocol):
    """One gateway session's recognition socket.

    `on_event` is how partials reach the gateway the moment they arrive: the
    reader task awaits it, so ordering is the socket's own. `push` also
    returns events, which is what the stub uses and what a synchronous engine
    would use.
    """

    on_event: Callable[[SttEvent], Awaitable[None]] | None

    async def push(self, pcm16: bytes) -> list[SttEvent]: ...

    async def commit(self) -> list[SttEvent]:
        """End the turn: exactly one `final` comes back."""
        ...

    async def aclose(self) -> None: ...


@runtime_checkable
class SttEngine(Protocol):
    """Something that can open one session per socket."""

    async def open(self) -> SttStream: ...

    async def aclose(self) -> None: ...

    @property
    def version(self) -> str: ...


class SttError(RuntimeError):
    """The engine socket refused, died, or answered with an `error` event."""


class SttSessionClock:
    """One STT socket's cumulative-audio clock, and when it must be replaced.

    **The arithmetic, and it is the whole of task 30 Part A.** The cap is 512
    MiB of cumulative audio per realtime WebSocket. The up-path is 16 kHz mono
    PCM16, which is 32,000 B/s exactly, so the cap is reached after:

        512 MiB = 536,870,912 B / 32,000 B/s = 16,777.2 s = 4 h 39 m 37 s
        512 MB  = 512,000,000 B / 32,000 B/s = 16,000.0 s = 4 h 26 m 40 s

    **The stricter reading, 4 h 26 m 40 s, is the one this module uses.** The
    two differ only in whether the service's constant is binary or decimal,
    and only the smaller number is safe under both readings: being early by
    13 minutes costs one extra socket open, being late costs the user's first
    word. Task 28's morning is what late looks like -- a session opened at
    06:35Z carried 30,734 s of audio (937.9 MiB, 1.83x the cap) when Ryan
    spoke at 15:16Z, and the commit came back "realtime audio exceeds the
    configured upload limit" with the utterance dropped.

    **The clock is audio, and audio is not turns.** Results 30 measured 955.3
    MiB over 31,303 s: 32,000 B/s to four decimals, i.e. the stream is
    continuous *through silence* -- the Pi sends 20 ms of zeros as a keepalive
    when it has nothing else (contract 2.1) -- so the cap fills at wall-clock
    rate whether or not anybody speaks. That is why a reset keyed on turn end
    cannot fix this fault: the fault is defined by the *absence* of turns
    (last turn end 06:44:33Z, next 15:16:47Z, none between), so a turn-keyed
    reset fires last at 06:44:33Z, the clock crosses the cap around 11:24Z
    unattended, and the first word of the morning fails exactly as it did.
    A turn-keyed reset helps only when it is not needed.

    **Nothing but a new socket resets it.** `input_audio_buffer.clear` and
    `response.cancel` discard the *buffered* audio, which is not the quantity
    the cap measures; they would look like a fix and do nothing (results 30,
    the named trap). Closing the socket and opening another is the only
    reset, and it is what the vendor's own playground client does.

    **Why the threshold sits well under the cap.** The value this box is
    meant to run, `BRAIN_VOICE_STT_MAX_SESSION_S=1800`, is 1800 s = 57,600,000
    B: 11.25% of the 512 MB reading, 10.7% of the 512 MiB one. The margin
    absorbs any difference between what the gateway counts and what the
    service counts -- framing overhead, a service counting samples rather
    than bytes, a resample on the way in -- by a factor of about nine, and it
    costs 48 socket opens a day on a path that already opens one per socket.

    **`max_audio_s <= 0` disables the mechanism entirely**: `due()` is never
    True, nothing is ever reopened, and the gateway pushes exactly the bytes
    it pushed before, on exactly the sockets it opened before. That is the
    default, because task 30's rule is that an unset knob is today's
    behaviour.

    Nothing here does I/O or knows what a socket is: it counts bytes and
    answers one question, so the policy is testable without an engine.
    """

    def __init__(self, max_audio_s: float = 0.0, *, retry_after_s: float = 30.0) -> None:
        #: Seconds of audio a single STT socket may carry. <= 0 is off.
        self.max_audio_s = float(max_audio_s or 0.0)
        #: After a failed reopen, this much further audio before trying again,
        #: measured on the same clock rather than a wall clock: the Pi's
        #: stream is the only thing that advances it, so a session that has
        #: gone quiet does not spin on a dead engine and a test needs no
        #: timers to reach the retry.
        self.retry_after_s = float(retry_after_s)
        self._bytes = 0
        self._retry_at_s = 0.0

    @property
    def enabled(self) -> bool:
        return self.max_audio_s > 0.0

    @property
    def audio_bytes(self) -> int:
        """Bytes pushed to the CURRENT socket: the quantity the cap measures."""
        return self._bytes

    @property
    def audio_s(self) -> float:
        return self._bytes / float(BYTES_PER_AUDIO_S)

    @property
    def fraction_of_cap(self) -> float:
        """Where the current socket stands against the 512 MiB cap, 0 to 1."""
        return self._bytes / float(STT_UPLOAD_LIMIT_BYTES)

    def note(self, n_bytes: int) -> None:
        """Count one up-path frame that reached the engine socket."""
        if n_bytes > 0:
            self._bytes += int(n_bytes)

    def due(self) -> bool:
        """Has this socket carried enough audio to be replaced?"""
        if not self.enabled:
            return False
        return self.audio_s >= self.max_audio_s and self.audio_s >= self._retry_at_s

    def note_failure(self) -> None:
        """A reopen was attempted and the engine refused: back off on audio."""
        self._retry_at_s = self.audio_s + self.retry_after_s

    def reset(self) -> float:
        """Start the clock for a fresh socket; return the clock it replaced.

        The return value is the log line's whole point: "reopened" asserts a
        condition, a number demonstrates one -- 30,000 s says it fired late,
        1,800 s says the cadence is right, and no line at all says it never
        fired.
        """
        was = self.audio_s
        self._bytes = 0
        self._retry_at_s = 0.0
        return was


#: Task 34 D.3. The gateway's own hold after a failed STT connect, in seconds:
#: first retry after 250 ms, doubling to a 5 s ceiling, reset by a connect that
#: works. Measured cause, 2026-09-12 22:17-22:19Z: while gx10-2 restarted the
#: STT unit, the Pi reopened ITS socket to this gateway every ~64 ms and the
#: gateway turned each reopen into an STT dial -- 47 connect attempts in two
#: bursts, about 15 a second, with no backoff of any kind. One Pi reopen must
#: not be one STT dial. The asymmetry is deliberate: the Pi's reopen cadence is
#: the body app's own problem and is on the Pi-side list; this constant is only
#: about what THIS process does with it.
CONNECT_BACKOFF_START_S = 0.25
CONNECT_BACKOFF_CEILING_S = 5.0
CONNECT_BACKOFF_FACTOR = 2.0


class ConnectBackoff:
    """Exponential hold on STT connect attempts, shared by every socket.

    **Process-wide, not per session, and that is the whole point.** The 47
    attempts were 47 *different* `VoiceSession` objects: the Pi dropped and
    reopened its microphone socket, and each new session opened its own
    recognizer on its first audio frame. A backoff held on the session would
    have been reset by the very event it was meant to damp. So the state lives
    on the engine, which `mount_voice` is given exactly one of.

    The Pi's reopen is still accepted -- the WebSocket handshake, the token
    check and the session are all unchanged, and a held attempt answers the
    contract's `engine_unavailable` + close 4502 the same way a failed dial
    does, only faster and without a socket. What is held is this process's
    dialling of the engine.

    The clock is injectable so the test needs no timers; `time.monotonic` is
    the default because the hold outlives any one event loop's lifetime.
    """

    def __init__(
        self,
        *,
        start_s: float = CONNECT_BACKOFF_START_S,
        ceiling_s: float = CONNECT_BACKOFF_CEILING_S,
        factor: float = CONNECT_BACKOFF_FACTOR,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.start_s = float(start_s)
        self.ceiling_s = float(ceiling_s)
        self.factor = float(factor)
        self._clock = clock or time.monotonic
        #: Consecutive failed dials. 0 means the last dial worked, or none has
        #: been made.
        self.failures = 0
        #: Attempts refused by the hold without touching the network. The
        #: number the 47-reopen test reads.
        self.suppressed = 0
        self._until = 0.0

    @property
    def hold_s(self) -> float:
        """The current hold: 250 ms doubling to the ceiling."""
        if self.failures <= 0:
            return 0.0
        return min(self.start_s * (self.factor ** (self.failures - 1)), self.ceiling_s)

    def held_for(self) -> float:
        """Seconds still to wait, 0.0 when a dial may be made now."""
        if self.failures <= 0:
            return 0.0
        return max(0.0, self._until - self._clock())

    def note_failure(self) -> None:
        """A dial was made and failed: extend the hold."""
        self.failures += 1
        self._until = self._clock() + self.hold_s

    def note_success(self) -> None:
        """A dial worked: the hold is over at once."""
        self.failures = 0
        self._until = 0.0

    def note_suppressed(self) -> None:
        """An attempt was refused by the hold. It does NOT extend the hold:
        the schedule belongs to the failures, not to how often the Pi asks."""
        self.suppressed += 1


class NemoSpeechWsStream:
    """One WebSocket to the STT unit, many turns."""

    def __init__(self, engine: NemoSpeechWsEngine, ws: Any) -> None:
        self._engine = engine
        self._ws = ws
        self.on_event: Callable[[SttEvent], Awaitable[None]] | None = None
        self._acc = ""  #: the turn's accumulated transcript
        self._final: asyncio.Future[str] | None = None
        self._reader: asyncio.Task[None] | None = None
        self._closed = False
        self.error: str | None = None
        #: Task 34 D.2, rules 216: `secrets.token_hex(4)` per diarizer
        #: connection, minted HERE because one STT socket IS one diarizer
        #: connection -- so the open mints it and every rotation mints a new
        #: one with no separate bookkeeping to forget. The engine has no such
        #: field (results 34 D.1) and its ids are positional and renumber from
        #: the first voice to speak on each socket (D.1c), which is precisely
        #: what this identifies. 8 lowercase hex: the contract's pattern.
        self.speaker_epoch = secrets.token_hex(4)
        #: The three-state acceptance record (see `DIAR_*`). `asked` until the
        #: engine answers; `not_asked` when this build did not ask.
        self.diarization = DIAR_ASKED if engine.diarization else DIAR_NOT_ASKED
        self.diarization_reason = (
            "session.update carried speaker_diarization: true before the first frame"
            if engine.diarization
            else "BRAIN_VOICE_STT_DIARIZATION is off: the field was not sent"
        )
        #: Awaited whenever the state resolves or changes, so the session can
        #: write its ledger row from the evidence rather than from a guess.
        self.on_diarization: Callable[[NemoSpeechWsStream], Awaitable[None]] | None = None
        #: How many completed events on this socket carried no words at all.
        #: Silence, counted rather than mistaken for a refusal (see
        #: `DIAR_EMPTY`). It rides on the ledger row beside the state.
        self.diarization_empty = 0
        self._audio_started = False
        self._words: tuple[SpeakerWord, ...] = ()
        #: BRIEF 800: the monotonic instant of the last frame each way, so the
        #: socket's end can say which side went quiet first.
        self._last_rx: float | None = None
        self._last_tx: float | None = None
        #: BRIEF 800: why the socket ended, once it has; a push or a commit on
        #: an ended socket raises at once instead of writing into a dead one.
        self.ended: str | None = None

    def start(self) -> None:
        self._reader = asyncio.get_running_loop().create_task(self._read(), name="stt:read")

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
                self._last_rx = time.monotonic()
                if isinstance(raw, bytes | bytearray):
                    continue  # the engine sends no binary; the contract ignores it
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                await self._on_message(message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a dead socket ends the session
            self._ended(exc)
            return
        if not self._closed:
            #: BRIEF 800: a CLEAN close ends the iteration without raising, and
            #: until this line it ended the reader silently with a commit still
            #: owed -- the turn then waited on the 3 s watchdog.
            self._ended(None)

    def end_detail(self, exc: BaseException | None) -> str:
        """BRIEF 800: what this code can know about the socket's end -- the
        close frames each way (code and reason) or the exception text, and the
        seconds since the last frame each way (`None`: none ever)."""
        now = time.monotonic()

        def _close(frame: Any) -> str:
            if frame is None:
                return "none"
            return f"{getattr(frame, 'code', '?')} {getattr(frame, 'reason', '') or ''!r}"

        rcvd = getattr(exc, "rcvd", None) if exc is not None else None
        sent = getattr(exc, "sent", None) if exc is not None else None
        if exc is None:
            code = getattr(self._ws, "close_code", None)
            reason = getattr(self._ws, "close_reason", None)
            what = f"closed cleanly, close code {code} {reason or ''!r}"
        else:
            what = f"{type(exc).__name__}: {exc}"
        since = [None if t is None else round(now - t, 3)
                 for t in (self._last_rx, self._last_tx)]
        return (f"{what}; close rcvd {_close(rcvd)}, sent {_close(sent)}; "
                f"{since[0]} s since the last frame received, "
                f"{since[1]} s since the last frame sent")

    def _ended(self, exc: BaseException | None) -> None:
        detail = self.end_detail(exc)
        self.ended = detail
        log.info("voice: STT socket ended (%s)", detail)
        self._fail(f"STT socket ended: {exc if exc is not None else 'closed cleanly'}")

    async def _on_message(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == DELTA:
            grew = self._append(str(message.get("delta") or ""))
            if grew and self.on_event is not None:
                await self.on_event(SttEvent("partial", self._acc))
        elif kind == COMPLETED:
            text = str(message.get("transcript") or self._acc)
            self._acc = ""
            # Task 34 D.2: the speaker ids ride on the words of THIS event and
            # nowhere else -- there is no transcript-level speaker field
            # (results 34 D.1c, read off the wire). They are carried with the
            # epoch of the socket that produced them and reduced to one turn
            # speaker by the session, never here.
            words = words_from_event(message)
            self._words = words
            await self._note_words(words)
            if self._final is not None and not self._final.done():
                self._final.set_result(text)
        elif kind == "session.updated":
            await self._note_session_updated(message)
        elif kind == "error":
            detail = message.get("error")
            self.error = (
                detail.get("message") if isinstance(detail, dict) else str(detail or "error")
            )
            # An `error` before the first audio frame is an answer to the only
            # thing sent before it, `session.update` -- and the documented
            # refusal is "requires a loaded diarizer". Recorded as a refusal
            # rather than inferred later from six days of NULL.
            if not self._audio_started:
                await self._resolve_diarization(
                    DIAR_REFUSED,
                    f"the engine answered session.update with an error: {self.error}",
                )
            self._fail(self.error or "STT engine error")

    async def _note_session_updated(self, message: dict[str, Any]) -> None:
        """The reply to `session.update`. It may or may not echo the field.

        The service's documented reply is `session.updated`; whether it echoes
        the session back is NOT in `api.md` and was not measured on gx10-2, so
        both shapes are handled: an echo decides the state outright, and a
        bare acknowledgement leaves it pending for the words to settle. What
        is never done is reading a bare acknowledgement as acceptance -- that
        is the assertion-without-evidence this whole record exists to avoid.
        """
        session = message.get("session")
        if isinstance(session, dict) and "speaker_diarization" in session:
            if bool(session.get("speaker_diarization")):
                await self._resolve_diarization(
                    DIAR_ACCEPTED, "session.updated echoed speaker_diarization: true"
                )
            else:
                await self._resolve_diarization(
                    DIAR_REFUSED, "session.updated echoed speaker_diarization: false"
                )
        elif self.diarization == DIAR_ASKED:
            self.diarization_reason = (
                "session.updated acknowledged the update without echoing "
                "speaker_diarization; waiting for the words"
            )

    async def _note_words(self, words: tuple[SpeakerWord, ...]) -> None:
        """The positive check: did the words this engine just sent carry tags?

        This is the evidence that matters, because it is the same fact the
        turn needs. It can also DOWNGRADE an accepted session: a diarizer that
        stops tagging mid-socket is exactly the silent failure the ledger row
        is for. **Words with none tagged is that downgrade and it stays.**

        **An empty `words[]` is not evidence and never moves the state.** It
        is silence -- nobody spoke into that utterance -- and it looks exactly
        the same whether a diarizer is loaded or not. It is counted
        (`diarization_empty`) so the row still says how much of this socket
        was silence, and the state stands where the last real evidence left
        it. See `DIAR_EMPTY`.
        """
        if self.diarization == DIAR_NOT_ASKED:
            return
        if not words:
            self.diarization_empty += 1
            return
        tagged = sum(1 for word in words if word.speaker is not None)
        if tagged:
            await self._resolve_diarization(
                DIAR_ACCEPTED,
                f"{tagged} of {len(words)} words on the completed event carried a speaker",
            )
        else:
            await self._resolve_diarization(
                DIAR_REFUSED,
                f"the completed event carried {len(words)} words and none had a speaker",
            )

    async def _resolve_diarization(self, state: str, reason: str) -> None:
        if self.diarization == state:
            self.diarization_reason = reason
            return
        self.diarization = state
        self.diarization_reason = reason
        if self.on_diarization is None:
            return
        try:
            await self.on_diarization(self)
        except Exception:  # noqa: BLE001 - a record must never cost the socket
            # This runs inside the reader task: an exception here ends the
            # reader, which ends the socket, which loses the turn. The whole
            # point of the callback is a ledger row, and no ledger row is
            # worth the microphone.
            log.exception("voice: the diarization callback failed")

    def _append(self, delta: str) -> bool:
        """Accumulate; True when the transcript actually grew."""
        if not delta:
            return False
        before = self._acc
        self._acc = (self._acc + delta) if self._acc else delta.lstrip()
        return self._acc != before

    def _fail(self, message: str) -> None:
        if self._final is not None and not self._final.done():
            self._final.set_exception(SttError(message))

    async def push(self, pcm16: bytes) -> list[SttEvent]:
        if self._closed or not pcm16:
            return []
        # The service rejects `session.update` once audio has started, so this
        # is the line after which the diarization decision for this socket can
        # no longer be changed. It is recorded because an `error` arriving
        # before it is an answer to the update and one after it is not.
        self._audio_started = True
        if self.ended is not None:
            raise SttError(f"STT socket ended: {self.ended}")
        await self._ws.send(pcm16)
        self._last_tx = time.monotonic()
        return []

    async def commit(self) -> list[SttEvent]:
        """`input_audio_buffer.commit`, then the one `completed` it answers."""
        if self._closed:
            return []
        if self.ended is not None:
            raise SttError(f"STT socket ended: {self.ended}")
        self._final = asyncio.get_running_loop().create_future()
        await self._ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        self._last_tx = time.monotonic()
        try:
            text = await asyncio.wait_for(self._final, timeout=self._engine.commit_timeout)
        finally:
            self._final = None
        words, self._words = self._words, ()
        return [SttEvent("final", text, words=words, speaker_epoch=self.speaker_epoch)]

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._reader is not None:
            self._reader.cancel()
        try:
            await self._ws.close()
        except Exception:  # noqa: BLE001 - teardown must not raise
            log.debug("voice: STT socket close failed", exc_info=True)


class NemoSpeechWsEngine:
    """The STT unit as the gateway sees it: a URL and one socket per session.

    Nothing is loaded, warmed or held here: the model, the CUDA context and
    the page-cache drop all belong to `stt-nemo-speech.service`. A failure to
    connect is what becomes `engine_unavailable` + close 4502 (contract 3.1).
    """

    def __init__(
        self,
        *,
        url: str = DEFAULT_STT_URL,
        sample_rate: int = SAMPLE_RATE,
        punctuation: bool = True,
        language: str = "",
        connect_timeout: float = 5.0,
        commit_timeout: float = 15.0,
        api_key: str = "",
        diarization: bool = True,
        backoff: ConnectBackoff | None = None,
    ) -> None:
        self.url = url
        #: Task 34 D.2: ask for speaker tags on EVERY session -- the first one
        #: and every rotation -- because the field is accepted only before the
        #: first audio frame and this box replaces its socket every 30 minutes.
        self.diarization = bool(diarization)
        #: Task 34 D.3: process-wide, so one Pi reopen is not one STT dial.
        self.backoff = backoff if backoff is not None else ConnectBackoff()
        #: Task 22. Empty means send nothing, so a keyless engine -- the local
        #: arm, and this box until Part D's cutover -- keeps working unchanged.
        self.api_key = str(api_key or "")
        self.sample_rate = sample_rate
        self.punctuation = punctuation
        self.language = language
        self.connect_timeout = connect_timeout
        #: A backstop only. The endpointer's own `COMMIT_TIMEOUT_S` (3.0 s)
        #: closes the turn from the latest partial long before this fires;
        #: this one exists so a wedged socket cannot leak a task.
        self.commit_timeout = commit_timeout
        self._sessions = 0

    @property
    def version(self) -> str:
        return f"NeMo-Speech.cpp serve @ {self.url}"

    def session_update(self) -> dict[str, Any]:
        """Part B's own `session.update`, minus `endpointing_ms` on purpose.

        **Task 34 D.2: `speaker_diarization: true`, on every session.** The
        service accepts the field only before the first audio frame and
        rejects it once audio has started (`api.md:67-68`, results 34 D.1), so
        this is a decision taken at open and again at every rotation --
        `BRAIN_VOICE_STT_MAX_SESSION_S=1800` on this box, which is about 48
        sockets a day, each of which must ask again or transcribe the next
        half hour untagged.

        **`word_timestamps` is NOT sent when diarization is on, deliberately.**
        D.1 inferred from two doc lines that it was required; D.1b withdrew
        that live -- `asr/customization.md:51` says word timestamps are enabled
        automatically for diarization, and the request that returned 75 of 75
        tagged words carried `speaker_diarization` and no `word_timestamps` at
        all. Sending `word_timestamps: false` beside `speaker_diarization:
        true` is the one shape nobody has tested, and it is the shape that
        would plausibly switch off the very array the tags ride on. So the key
        is omitted, which is byte-for-byte the request that was measured; with
        diarization off it stays explicitly false, which is what shipped.
        """
        session: dict[str, Any] = {
            "sample_rate": self.sample_rate,
            "automatic_punctuation": bool(self.punctuation),
        }
        if self.diarization:
            session["speaker_diarization"] = True
        else:
            session["word_timestamps"] = False
        if self.language:
            session["language"] = self.language
        return {"type": "session.update", "session": session}

    def authorized(self) -> tuple[str, dict[str, str]]:
        """The URL and headers this session opens with. Header only.

        MEASURED, not inferred. Task 22 Part D probed the upgrade four ways from
        this box and again across the LAN from `gx10-1`, agreeing: the header
        alone opens, the query parameter alone opens, neither is HTTP 401, and a
        wrong key either way is 401. So `Authorization: Bearer` is enough.

        This used to send BOTH. `docs/api.md` says only "WebSocket clients *may*
        use `?api_key=<key>`" and the vendor's own playground uses the query
        parameter on the socket, so before anyone had tested them apart, sending
        one and guessing wrong would have failed the cutover on the robot's live
        speech path. Both was right under uncertainty and wrong to keep once the
        uncertainty was gone.

        Dropping the query parameter is not only tidiness: it kept the key out
        of the URL, so the key can no longer reach an access log if anyone ever
        adds `--access-log` to the STT unit. The URL is returned unchanged, and
        the tuple shape stays so the caller does not care which form is used.
        """
        if not self.api_key:
            return self.url, {}
        return self.url, {"Authorization": f"Bearer {self.api_key}"}

    async def _connect(self) -> Any:
        """The dial itself. Separated so a test can fail it without a network."""
        import websockets

        url, headers = self.authorized()
        return await asyncio.wait_for(
            websockets.connect(self.url if not headers else url, max_size=None,
                               additional_headers=headers or None),
            timeout=self.connect_timeout,
        )

    async def open(self) -> SttStream:
        # Task 34 D.3: the hold is checked BEFORE the dial, so an engine that
        # is down is asked a few times a second at most no matter how often
        # the Pi reopens its own socket. The caller's answer is unchanged --
        # `SttError` becomes `engine_unavailable` + close 4502 (contract 3.1)
        # -- it simply arrives without a connect attempt behind it.
        held = self.backoff.held_for()
        if held > 0.0:
            self.backoff.note_suppressed()
            raise SttError(
                f"STT engine at {self.url} is held off for another {held * 1000.0:.0f} ms "
                f"after {self.backoff.failures} failed connect(s)"
            )
        started = asyncio.get_running_loop().time()
        try:
            ws = await self._connect()
        except Exception as exc:  # noqa: BLE001 - contract 3.1 wants one answer
            self.backoff.note_failure()
            raise SttError(f"STT engine at {self.url} is not reachable: {exc}") from exc
        self.backoff.note_success()
        stream = NemoSpeechWsStream(self, ws)
        stream.start()
        # Before any audio frame, on every session: the reader is already
        # running, so the `session.updated` that answers this is seen.
        await ws.send(json.dumps(self.session_update()))
        self._sessions += 1
        # Task 30 Part A: the open's own cost, appended to the line that was
        # already here. It is the number that decides between one socket per
        # utterance (which pays it on the first word) and a socket replaced
        # on a clock (which pays it in the silence), so it is measured on
        # every open rather than argued about.
        log.info(
            "voice: STT session %d open on %s in %.1f ms "
            "(epoch %s, speaker_diarization=%s)",
            self._sessions,
            self.url,
            (asyncio.get_running_loop().time() - started) * 1000.0,
            stream.speaker_epoch,
            self.diarization,
        )
        return stream

    async def aclose(self) -> None:
        """Nothing process-wide to release: every socket is a session's own."""
        return None


# --------------------------------------------------------------------------
# the test double
# --------------------------------------------------------------------------


class StubSttStream:
    """A scripted session. `script` decides what the next `push` returns."""

    def __init__(self, engine: StubSttEngine) -> None:
        self._engine = engine
        self.on_event: Callable[[SttEvent], Awaitable[None]] | None = None
        self.pushed = bytearray()
        self.commits = 0
        self.closed = False
        self.script: list[SttEvent] = []
        #: What `commit` answers. `None` means "answer nothing", which is how
        #: a test drives the commit watchdog.
        self.final_text: str | None = ""
        self.raise_on_commit: BaseException | None = None
        self.raise_on_push: BaseException | None = None
        #: The real stream's three fields, so a test drives the same code the
        #: socket does. `final_words` is the per-word tags the next `commit`
        #: answers with; empty is today's engine, which tags nothing.
        self.speaker_epoch = secrets.token_hex(4)
        self.diarization = DIAR_ASKED if engine.diarization else DIAR_NOT_ASKED
        self.diarization_reason = (
            "stub: asked" if engine.diarization else "stub: not asked"
        )
        self.on_diarization: Callable[[Any], Awaitable[None]] | None = None
        self.diarization_empty = 0
        self.final_words: tuple[SpeakerWord, ...] = ()

    async def push(self, pcm16: bytes) -> list[SttEvent]:
        if self.raise_on_push is not None:
            raise self.raise_on_push
        self.pushed += pcm16
        out, self.script = self.script, []
        return out

    async def commit(self) -> list[SttEvent]:
        self.commits += 1
        if self.raise_on_commit is not None:
            raise self.raise_on_commit
        if self.final_text is None:
            return []
        text, self.final_text = self.final_text, ""
        words, self.final_words = self.final_words, ()
        await self.resolve_diarization(words)
        return [SttEvent("final", text, words=words, speaker_epoch=self.speaker_epoch)]

    async def resolve_diarization(self, words: tuple[SpeakerWord, ...]) -> None:
        """The real stream's evidence rule, so the ledger row is exercised."""
        if self.diarization == DIAR_NOT_ASKED:
            return
        if not words:
            # The real stream's rule: silence is counted, never resolved.
            self.diarization_empty += 1
            return
        tagged = sum(1 for word in words if word.speaker is not None)
        state = DIAR_ACCEPTED if tagged else DIAR_REFUSED
        reason = f"stub: {tagged} of {len(words)} words carried a speaker"
        if state == self.diarization:
            self.diarization_reason = reason
            return
        self.diarization, self.diarization_reason = state, reason
        if self.on_diarization is not None:
            await self.on_diarization(self)

    async def aclose(self) -> None:
        self.closed = True


class StubSttEngine:
    """`SttEngine` with no socket, no model and no GPU."""

    def __init__(
        self, *, fail: BaseException | None = None, diarization: bool = True
    ) -> None:
        self.fail = fail
        self.diarization = bool(diarization)
        self.streams: list[StubSttStream] = []
        self.closed = False

    @property
    def version(self) -> str:
        return "stub"

    async def open(self) -> SttStream:
        if self.fail is not None:
            raise self.fail
        stream = StubSttStream(self)
        self.streams.append(stream)
        return stream

    async def aclose(self) -> None:
        self.closed = True
