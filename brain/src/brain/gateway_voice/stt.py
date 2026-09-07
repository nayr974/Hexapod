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
    "DEFAULT_STT_URL",
    "NemoSpeechWsEngine",
    "SttEngine",
    "SttEvent",
    "SttStream",
    "StubSttEngine",
    "StubSttStream",
]

SAMPLE_RATE = 16000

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
        """The URL and headers this session opens with (task 22 Part B).

        BOTH forms of the key, and the reason is in Part A. NeMo-Speech.cpp's
        help says `--api-key` means "Require Authorization: Bearer KEY", and its
        `docs/api.md` says "send `Authorization: Bearer <key>` to `/v1` routes
        (WebSocket clients may use `?api_key=<key>`)". Its own browser
        playground uses the QUERY PARAMETER on the websocket and the HEADER on
        HTTP -- a browser cannot set a header on a websocket, so the query
        parameter is the form the server certainly accepts on the upgrade, and
        whether the header is also honoured there is not stated anywhere.

        Sending one and guessing wrong fails the cutover on the robot's live
        speech path. Sending both cannot, costs one query parameter, and is
        the same secret over the same connection either way.

        The caution, recorded in `deploy/gx10-2/README.md`: the query parameter
        would reach an access log if anyone adds `--access-log` to the STT unit.
        It is not set today.
        """
        if not self.api_key:
            return self.url, {}
        from urllib.parse import quote

        joiner = "&" if "?" in self.url else "?"
        url = f"{self.url}{joiner}api_key={quote(self.api_key, safe='')}"
        return url, {"Authorization": f"Bearer {self.api_key}"}

    async def open(self) -> SttStream:
        import websockets

        url, headers = self.authorized()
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
        log.info("voice: STT session %d open on %s", self._sessions, self.url)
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
