"""One `/v1/realtime` socket: the whole protocol, on one object.

`docs/contracts/voice-protocol-v1.md` sections 2 to 7. The session holds one
STT stream, one lazily opened TTS path, the endpointer, and -- when it is
driving turns -- one hub subscription for the run engine's deltas.

**The two sockets.** Contract 2.3: the server treats one WebSocket as one
session, and the Pi does not use it that way -- "it opens one long-lived
socket for STT and a separate socket for each TTS run, so each TTS socket is
its own server session". Nothing here needs to know which role a socket is
playing: a session that receives binary audio behaves as the STT socket, a
session that receives `tts` frames behaves as a TTS socket, and a session that
does both (the Part C smoke, and body protocol v2 later) works because the
roles do not overlap. That is exactly what the deployed relay did.

**Where the turn goes.** Task 09 Part C.5: a `final` becomes a `chat.send`
into the run engine. The engine already takes a turn from a non-WebSocket
source -- `await engine.submit(Turn(...))` is what `body/server.py`'s
dispatcher calls -- so no new entry point was added; this module calls the
same method with `trigger="voice"`, `via="voice"` and `speaker` /
`speaker_epoch` null (no diarizer). Deltas come back through the hub as a
client of kind `"voice"`, which `Hub.broadcast` serves like any other and
`broadcast_web` skips, and whose overflow is drop-and-count rather than an
abort, because only a `"robot"` client may end a run that way
(`body/hub.py:137-143`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ..context.emotion_tags import EmotionSpan, parse_tags
from ..turn.clock import Clock
from . import protocol
from .config import VoiceConfig
from .stt import SttEngine, SttEvent, SttStream
from .tts import (
    ClauseCutter,
    TtsEngine,
    TtsError,
    pause_ms_for,
    safe_release,
    shape_text,
)
from .turn_end import EouVote, HallucinationFilter, TurnEndpointer
from .vad import VadVote

log = logging.getLogger(__name__)

__all__ = ["VoiceSession", "has_speech"]

SendJson = Callable[[dict[str, Any]], Awaitable[None]]
SendBytes = Callable[[bytes], Awaitable[None]]


def has_speech(text: str) -> bool:
    """`audio_subprocess.py:3643-3655`, carried as the pre-gate.

    "a '...' final after a Scribe reconnect was sent to the brain and clobbered
    a turn" -- a final with no alphanumeric character is not a turn. The
    `final` frame is still sent, because the contract promises exactly one per
    turn and says it may be empty (5.2, ambiguity 3); only the `chat.send` is
    withheld.
    """
    return any(ch.isalnum() for ch in text or "")


class _TtsItem:
    """One accepted `tts` clause on its way through the sequential queue."""

    __slots__ = ("text", "instruct", "pause_ms")

    def __init__(self, text: str, instruct: str | None, pause_ms: int) -> None:
        self.text = text
        self.instruct = instruct
        self.pause_ms = pause_ms


class VoiceSession:
    """Everything one socket owns. One instance per connection."""

    def __init__(
        self,
        *,
        send_json: SendJson,
        send_bytes: SendBytes,
        config: VoiceConfig,
        stt_engine: SttEngine,
        tts_engine: TtsEngine,
        engine: Any = None,
        hub: Any = None,
        session_id: str = "reachy",
        drive: bool | None = None,
        clock: Clock | None = None,
        vad: VadVote | None = None,
        eou: EouVote | None = None,
        hallucination_filter: HallucinationFilter | None = None,
    ) -> None:
        self.config = config
        self._send_json = send_json
        self._send_bytes = send_bytes
        self.stt_engine = stt_engine
        self.tts_engine = tts_engine
        self.engine = engine
        self.hub = hub
        self.session_id = session_id
        self.drive = config.drive_turns if drive is None else bool(drive)

        self.stt: SttStream | None = None
        self.endpointer = TurnEndpointer(
            send_commit=self._request_commit,
            emit_final=self._on_final,
            clock=clock,
            vad=vad,
            eou=eou,
            hallucination_filter=hallucination_filter,
            min_silence_s=config.min_silence_s,
            min_turn_s=config.min_turn_s,
            max_silence_s=config.max_silence_s,
            max_speech_s=config.max_speech_s,
            partial_stall_s=config.partial_stall_s,
            eou_grace_s=config.eou_grace_s,
            commit_timeout_s=config.commit_timeout_s,
        )

        # -- TTS state (contract 4.2, 4.3, 5.4-5.6)
        self._queue: asyncio.Queue[_TtsItem | None] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._hold = ""  #: the word-boundary hold across `tts` frames
        self._speaking = False  #: `audio.start` seen and not yet terminated
        self._drop = False  #: discard in-flight PCM until the next audio.start
        self._current: asyncio.Task[None] | None = None
        self._tts_failed = False  #: contract ambiguity 8: sticky after one error
        self._cancel_epoch = 0

        # -- drive-mode state
        self._hub_client: Any = None
        self._pump: asyncio.Task[None] | None = None
        self._client_msg_id: str | None = None
        self._run_id: str | None = None
        self._cutter = ClauseCutter(
            first_max_chars=config.tts_first_cut_chars,
            later_max_chars=config.tts_later_cut_chars,
        )
        self._span = EmotionSpan()
        #: True until the first non-blank delta of the run has been seen. The
        #: `SAY:` prefix is stripped only at the head of a reply.
        self._at_head = True

        self._tasks: set[asyncio.Task[Any]] = set()
        self.closed = False
        #: Task 09 Part C.7 wants these on the record, so they are counted
        #: here rather than reconstructed from a log.
        self.marks: dict[str, float] = {}

    # ------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        """Open the STT session. Raising is `engine_unavailable` + close 4502.

        Contract 3.1: the engine is opened at connect, before any audio, and
        its failure ends the socket. A TTS-only socket pays for a stream it
        will not use, which is what the deployed relay did too
        (`realtime.py:599-608`); a stream is a few hundred microseconds on
        this runtime, the recognizer behind it is shared and loaded once.
        """
        self.stt = await self.stt_engine.open()
        # Part B: the engine's deltas arrive asynchronously on its own socket,
        # so partials reach the client the moment they land rather than on the
        # next up-path frame. The reader awaits this, so ordering is the
        # engine socket's own.
        self.stt.on_event = self._on_stt_event
        if self.drive and self.hub is not None:
            self._hub_client = self.hub.register(self.session_id, "voice")
            self._pump = self._spawn(self._pump_brain(), "voice:pump")

    async def aclose(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.endpointer.close()
        await self._cancel_tts(notify=False)
        if self._worker is not None:
            self._queue.put_nowait(None)
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(self._worker, timeout=2.0)
        if self._pump is not None:
            self._pump.cancel()
        if self._hub_client is not None and self.hub is not None:
            self.hub.unregister(self._hub_client)
        for task in list(self._tasks):
            task.cancel()
        if self.stt is not None:
            await self.stt.aclose()
            self.stt = None

    def _spawn(self, coro, name: str) -> asyncio.Task[Any]:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # ------------------------------------------------------------- sending

    async def send(self, frame: dict[str, Any]) -> None:
        if self.config.debug_frames:
            protocol.validate_out(frame)
        try:
            await self._send_json(frame)
        except Exception:  # noqa: BLE001 - a dead socket ends the session anyway
            log.debug("voice: send of a %s frame failed", frame.get("type"), exc_info=True)

    async def send_error(self, code: str, message: str, status: int | None = None) -> None:
        await self.send(protocol.error(code, message, status))

    # --------------------------------------------------------- the up-path

    async def on_binary(self, data: bytes) -> None:
        """Contract 2.1: PCM16LE 16 kHz mono; odd trailing byte dropped, empty
        frame ignored; then the three consumers in the contract's order."""
        if self.closed or not data:
            return
        if len(data) % 2:
            data = data[:-1]
            if not data:
                return
        if self.stt is not None:
            try:
                for event in await self.stt.push(data):
                    await self._on_stt_event(event)
            except Exception as exc:  # noqa: BLE001
                log.exception("voice: STT push failed")
                await self.send_error(
                    protocol.ERROR_STREAM_BEGIN_FAILED, f"STT stream failed: {exc}"
                )
                return
        events = self.endpointer.feed_audio(data)
        if self.config.barge_in and self._speaking:
            for event in events:
                if event.kind == "speech_start":
                    await self._barge_in()
                    break

    async def _on_stt_event(self, event: SttEvent) -> None:
        if event.kind == "partial":
            if not self.endpointer.committing:
                self.marks.setdefault("first_partial", time.monotonic())
            self.endpointer.note_partial(event.text)
            await self.send(protocol.partial(event.text))
        elif event.kind == "final":
            self.endpointer.note_engine_final(event.text)

    # ------------------------------------------------------ client control

    async def on_json(self, frame: Any) -> None:
        """Contract 4: dispatch on `type`; anything else is ignored silently."""
        if self.closed or not isinstance(frame, dict):
            return
        kind = frame.get("type")
        if kind == "commit":
            self.endpointer.client_commit()
        elif kind == "tts":
            await self.on_tts(frame)
        elif kind == "tts_cancel":
            await self._cancel_tts(notify=True)
        # `configure` and `cancel` (contract 4.4) are accepted and dropped:
        # the relay forwarded them to the STT engine and no engine in the repo
        # handled them; this runtime has no such control channel at all.

    async def on_tts(self, frame: dict[str, Any]) -> None:
        """Contract 4.2, plus the word-boundary hold of rules 7."""
        if self._tts_failed:
            return  # ambiguity 8: sticky and silent after the first error
        text = str(frame.get("text") or "")
        flush = bool(frame.get("flush", False))
        instruct = frame.get("instructions") or None
        release, self._hold = safe_release(self._hold + text, flush)
        if not release.strip():
            return
        await self._enqueue(release, instruct)

    async def _enqueue(self, text: str, instruct: str | None) -> None:
        pause = pause_ms_for(text)
        shaped = shape_text(text)
        if not shaped:
            # Contract ambiguity 10: a clause that synthesises to nothing
            # emits no `audio.*` at all.
            return
        if self._worker is None:
            if not await self._open_tts():
                return
            self._worker = self._spawn(self._run_queue(), "voice:tts")
        self._queue.put_nowait(_TtsItem(shaped, instruct, pause))

    async def _open_tts(self) -> bool:
        """The lazy first use. One failure is sticky (contract ambiguity 8)."""
        health = getattr(self.tts_engine, "health", None)
        if health is None:
            return True
        try:
            await health()
        except Exception as exc:  # noqa: BLE001
            self._tts_failed = True
            log.warning("voice: TTS engine not reachable (%s)", exc)
            await self.send_error(protocol.ERROR_TTS_UNAVAILABLE, "TTS engine not reachable")
            return False
        return True

    # ----------------------------------------------------------- the queue

    async def _run_queue(self) -> None:
        """One clause at a time, in order. Only `tts_cancel` drains it."""
        while not self.closed:
            item = await self._queue.get()
            if item is None:
                return
            self._current = self._spawn(self._speak(item), "voice:clause")
            with contextlib.suppress(asyncio.CancelledError):
                await self._current
            self._current = None

    async def _speak(self, item: _TtsItem) -> None:
        started = False
        epoch = self._cancel_epoch
        try:
            stream = self.tts_engine.stream(item.text, item.instruct)
            async for pcm in stream:
                if self._cancel_epoch != epoch or self.closed:
                    return
                if not started:
                    started = True
                    self._speaking = True
                    self._drop = False
                    self.marks.setdefault("first_audio", time.monotonic())
                    await self.send(protocol.audio_start(self.tts_engine.sample_rate))
                await self._send_frames(pcm)
            if item.pause_ms and started and self._cancel_epoch == epoch:
                await self._send_frames(self._silence(item.pause_ms))
        except asyncio.CancelledError:
            raise
        except TtsError as exc:
            await self.send_error(protocol.ERROR_TTS_BACKEND, str(exc), exc.status)
            if not started:
                # The backend refused the clause before any PCM: no
                # `audio.start` was sent, so no `audio.end` is owed.
                return
        except Exception as exc:  # noqa: BLE001
            await self.send_error(protocol.ERROR_TTS_BACKEND, f"TTS failed: {exc}")
            if not started:
                return
        finally:
            self.marks["last_audio"] = time.monotonic()
        if started and self._cancel_epoch == epoch:
            # Rules 7: a TTS error must still emit `audio.end`, "without an
            # audio.end the relay's `speaking` flag stays stuck True".
            self._speaking = False
            await self.send(protocol.audio_end())

    async def _send_frames(self, pcm: bytes) -> None:
        """Contract 2.2: 20 ms frames; the last one may be shorter."""
        if self._drop or not pcm:
            return
        size = self.tts_engine.sample_rate * 2 * protocol.TTS_FRAME_MS // 1000
        for start in range(0, len(pcm), size):
            if self._drop or self.closed:
                return
            try:
                await self._send_bytes(pcm[start : start + size])
            except Exception:  # noqa: BLE001
                return

    def _silence(self, ms: int) -> bytes:
        return b"\x00\x00" * int(self.tts_engine.sample_rate * ms / 1000)

    async def _cancel_tts(self, *, notify: bool) -> None:
        """Contract 4.3: drop in-flight PCM, drain the queue, cancel the clause.

        `audio.cancelled` goes out only if the interrupted clause had already
        sent `audio.start`; queued clauses vanish with no message (ambiguity 9).
        """
        self._cancel_epoch += 1
        self._drop = True
        self._hold = ""
        while not self._queue.empty():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
        was_speaking = self._speaking
        self._speaking = False
        current = self._current
        if current is not None and not current.done():
            current.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await current
        if notify and was_speaking:
            await self.send(protocol.audio_cancelled())

    async def _barge_in(self) -> None:
        """Contract 5.7 / rules 4: Silero onset while this session is speaking."""
        log.info("voice: barge-in on speech onset during playback")
        await self.send(protocol.barge_in())
        await self._cancel_tts(notify=True)

    # -------------------------------------------------------- the turn end

    def _request_commit(self) -> None:
        """The endpointer's `send_commit`. Async underneath, so a failure comes
        back through `commit_failed` and a hang through the watchdog."""
        self.marks["commit"] = time.monotonic()
        self._spawn(self._commit(), "voice:commit")

    async def _commit(self) -> None:
        if self.stt is None:
            self.endpointer.commit_failed(RuntimeError("no STT stream"))
            return
        try:
            events = await self.stt.commit()
        except Exception as exc:  # noqa: BLE001 - rules 1, degraded path
            self.endpointer.commit_failed(exc)
            return
        for event in events:
            if event.kind == "partial":
                await self.send(protocol.partial(event.text))
            else:
                self.endpointer.note_engine_final(event.text)

    def _on_final(self, text: str, reason: str, rejected: bool) -> None:
        """The endpointer's single `emit_final`, once per turn."""
        self.marks["final"] = time.monotonic()
        self._spawn(self._emit_final(text, reason, rejected), "voice:final")

    async def _emit_final(self, text: str, reason: str, rejected: bool) -> None:
        log.info("voice: turn ended (%s): %r", reason, text)
        await self.send(protocol.final(text))
        await self.send(protocol.turn_end())
        if not self.drive or rejected or not has_speech(text):
            return
        await self.submit_turn(text)

    async def submit_turn(self, text: str) -> None:
        """Task 09 Part C.5: the `final` as a `chat.send` on the bound session."""
        if self.engine is None:
            return
        from ..turn import Turn

        self._client_msg_id = secrets.token_hex(16)
        self._cutter = ClauseCutter(
            first_max_chars=self.config.tts_first_cut_chars,
            later_max_chars=self.config.tts_later_cut_chars,
        )
        self._span = EmotionSpan()
        self._at_head = True
        self.marks["submit"] = time.monotonic()
        await self.engine.submit(
            Turn(
                text=text,
                session_id=self.session_id,
                speaker=None,
                speaker_epoch=None,
                client_msg_id=self._client_msg_id,
                trigger="voice",
                via="voice",
            )
        )

    # ----------------------------------------------------- the brain's side

    async def _pump_brain(self) -> None:
        """Read this session's broadcast frames and turn deltas into speech."""
        client = self._hub_client
        while not self.closed:
            frame = await client.get()
            if not isinstance(frame, dict):
                return  # the hub's close sentinel
            try:
                await self._on_brain_frame(frame)
            except Exception:  # noqa: BLE001
                log.exception("voice: handling a %s frame failed", frame.get("type"))

    async def _on_brain_frame(self, frame: dict[str, Any]) -> None:
        kind = frame.get("type")
        if kind == "user_message_ack":
            if frame.get("client_msg_id") == self._client_msg_id:
                self._run_id = frame.get("run_id")
            return
        if frame.get("run_id") != self._run_id or self._run_id is None:
            return
        if kind == "assistant_delta":
            self.marks.setdefault("first_delta", time.monotonic())
            await self._on_delta(str(frame.get("text") or ""))
        elif kind == "run_state":
            await self._on_terminal(str(frame.get("state") or ""))

    async def _on_delta(self, text: str) -> None:
        """Strip the tags and the cues, arm the emotion span, cut, and speak.

        `head` is the reply's head, not the delta's: it survives until the
        first delta with anything in it, because a `SAY:` prefix on a reply
        that opens with whitespace is still a prefix. A `SAY:` that arrives
        split across two deltas is not caught -- neither is a split
        `[EMOTION:x]`, which is the same limitation the carried strip has
        always had, and the real fix for both is prompt-side.
        """
        speech, tags = parse_tags(text, head=self._at_head)
        if text.strip():
            self._at_head = False
        for tag in tags:
            if tag.is_emotion:
                self._span.arm(tag.param)
        for clause in self._cutter.feed(speech):
            await self._speak_clause(clause)

    async def _on_terminal(self, state: str) -> None:
        """The run's one terminal frame ends the TTS stream (Part C.5)."""
        for clause in self._cutter.flush():
            await self._speak_clause(clause)
        self._run_id = None
        if state in ("aborted", "error"):
            await self._cancel_tts(notify=True)

    async def _speak_clause(self, clause: str) -> None:
        instruct = self._span.instruct()
        self._span.advance(clause)
        self.marks.setdefault("first_clause", time.monotonic())
        await self._enqueue(clause, instruct)
