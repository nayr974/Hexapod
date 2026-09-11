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

Latency to budget with, measured in Part B under the full live load: partial
lag 0.136 s p50 behind the audio it covers, final **0.015 s** after `commit`.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, runtime_checkable

log = logging.getLogger(__name__)

__all__ = [
    "BYTES_PER_AUDIO_S",
    "DEFAULT_STT_URL",
    "STT_UPLOAD_LIMIT_BYTES",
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


@dataclasses.dataclass(frozen=True)
class SttEvent:
    """One result. `text` is cumulative for the open turn (contract 5.1)."""

    kind: str  # "partial" | "final"
    text: str
    audio_s: float | None = None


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

    def start(self) -> None:
        self._reader = asyncio.get_running_loop().create_task(self._read(), name="stt:read")

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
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
            log.info("voice: STT socket ended (%s)", exc)
            self._fail(f"STT socket ended: {exc}")

    async def _on_message(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == DELTA:
            grew = self._append(str(message.get("delta") or ""))
            if grew and self.on_event is not None:
                await self.on_event(SttEvent("partial", self._acc))
        elif kind == COMPLETED:
            text = str(message.get("transcript") or self._acc)
            self._acc = ""
            if self._final is not None and not self._final.done():
                self._final.set_result(text)
        elif kind == "error":
            detail = message.get("error")
            self.error = (
                detail.get("message") if isinstance(detail, dict) else str(detail or "error")
            )
            self._fail(self.error or "STT engine error")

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
        await self._ws.send(pcm16)
        return []

    async def commit(self) -> list[SttEvent]:
        """`input_audio_buffer.commit`, then the one `completed` it answers."""
        if self._closed:
            return []
        self._final = asyncio.get_running_loop().create_future()
        await self._ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        try:
            text = await asyncio.wait_for(self._final, timeout=self._engine.commit_timeout)
        finally:
            self._final = None
        return [SttEvent("final", text)]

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
    ) -> None:
        self.url = url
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
        """Part B's own `session.update`, minus `endpointing_ms` on purpose."""
        session: dict[str, Any] = {
            "sample_rate": self.sample_rate,
            "automatic_punctuation": bool(self.punctuation),
            "word_timestamps": False,
        }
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

    async def open(self) -> SttStream:
        import websockets

        url, headers = self.authorized()
        started = asyncio.get_running_loop().time()
        try:
            ws = await asyncio.wait_for(
                websockets.connect(self.url if not headers else url, max_size=None,
                                   additional_headers=headers or None),
                timeout=self.connect_timeout,
            )
        except Exception as exc:  # noqa: BLE001 - contract 3.1 wants one answer
            raise SttError(f"STT engine at {self.url} is not reachable: {exc}") from exc
        stream = NemoSpeechWsStream(self, ws)
        stream.start()
        await ws.send(json.dumps(self.session_update()))
        self._sessions += 1
        # Task 30 Part A: the open's own cost, appended to the line that was
        # already here. It is the number that decides between one socket per
        # utterance (which pays it on the first word) and a socket replaced
        # on a clock (which pays it in the silence), so it is measured on
        # every open rather than argued about.
        log.info(
            "voice: STT session %d open on %s in %.1f ms",
            self._sessions,
            self.url,
            (asyncio.get_running_loop().time() - started) * 1000.0,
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
        return [SttEvent("final", text)]

    async def aclose(self) -> None:
        self.closed = True


class StubSttEngine:
    """`SttEngine` with no socket, no model and no GPU."""

    def __init__(self, *, fail: BaseException | None = None) -> None:
        self.fail = fail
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
