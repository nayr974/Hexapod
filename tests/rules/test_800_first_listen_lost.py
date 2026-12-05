"""BRIEF 800 (a): a turn of his is never closed empty while a second listen is
coming.

The incident, gx10-1's brain.log, 2026-12-05:

    03:41:09.270  VAD speech_end ... 0.80 s voiced
    03:41:09.605  voice: STT socket ended (no close frame received or sent)
    03:41:09.605  STT commit failed (...); closing the turn from the partial
    03:41:09.606  turn ended (engine_send_failed): ''
    03:41:09.608  voice: STT push failed  (x many, one `stream_begin_failed`
                  error frame each; the body drops its session on that code)
    03:41:09.647  second pass replaced the final (0 -> 18 chars, 39 ms)
    03:41:09.660  socket closed on session reachy (close 1005)

The second listen had his words, and the socket they would have gone out on
was already being closed by the body. The turn_marks row said `closed`, no
text, pcm 0; no turn row was written.

Every arm here drives the REAL `VoiceSession` with a scripted VAD, the stub STT
engine and a body double that does what `body/shell/audio.py` does with an
error frame: a code in `FATAL_ERROR_CODES` closes the session.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from types import SimpleNamespace
from typing import Any

import brain.row_keys as rk
import pytest
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice import turn_end as te
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.stt import NemoSpeechWsEngine, NemoSpeechWsStream, SttError, StubSttEngine
from brain.gateway_voice.tts import StubTtsEngine
from brain.gateway_voice.vad import ScriptedVad
from brain.turn.clock import ManualClock

#: `body/shell/audio.py:FATAL_ERROR_CODES`, by value: the body's own module is
#: not importable from the brain's test path in every arm, and the set is the
#: contract the body double keeps.
FATAL_ERROR_CODES = frozenset({"engine_unavailable", "stream_begin_failed"})

FRAME_S = 0.032
SPEECH = b"\x01\x00" * 512  # 32 ms, before the socket dies
AFTER = b"\x02\x00" * 512  # 32 ms of his voice AFTER the socket died
WORDS = "Can you hear me now"
DEAD = "STT socket ended: no close frame received or sent"


class _Store:
    def get(self, table, key):
        return None


class _Quiet:
    """The process-wide onset and speaking writers' stand-in: these sockets'
    turns never reach a run's terminal, and the real writers would leave "he is
    speaking" set for every later test in the process (it holds the ambient
    summary)."""

    def __getattr__(self, name):
        return lambda *a, **k: None


class _Body:
    """The body's half: every frame in order, and a fatal error code closes
    the session, as `body/shell/audio.py:classify_error` decides."""

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []
        self.session: VoiceSession | None = None
        self.dropped = False

    async def send_json(self, frame: dict[str, Any]) -> None:
        if self.dropped:
            return  # a dropped session reads nothing more
        self.frames.append(frame)
        if frame.get("type") == "error" and frame.get("error") in FATAL_ERROR_CODES:
            self.dropped = True
            assert self.session is not None
            asyncio.get_running_loop().create_task(self.session.aclose())

    async def send_bytes(self, data: bytes) -> None:
        return None

    def first(self, kind: str) -> int | None:
        for i, frame in enumerate(self.frames):
            if frame.get("type") == kind:
                return i
        return None


@contextlib.contextmanager
def _second_listen(answer: str | BaseException, heard: list[bytes], delay_s: float = 0.15):
    """The second listen's engine: `answer`, after `delay_s` -- long enough
    for the microphone's next frames to arrive while it is out, as they did
    live -- with the clip it was sent kept in `heard`."""
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        def post(url, pcm, key, timeout, model):
            heard.append(pcm)
            time.sleep(delay_s)
            if isinstance(answer, BaseException):
                raise answer
            return answer
        kw["post"] = post
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def _session(body: _Body, rows: list, *, drive: bool) -> tuple[VoiceSession, ScriptedVad]:
    vad = ScriptedVad()
    vad.prob = 0.9  # the VAD heard him: the no-speech refusal must not fire
    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000"})
    s = VoiceSession(send_json=body.send_json, send_bytes=body.send_bytes, config=cfg,
                     stt_engine=StubSttEngine(), tts_engine=StubTtsEngine(),
                     ledger=rows.append, drive=drive, vad=vad,
                     session_id="bench-800", onset=_Quiet(), speaking=_Quiet(),
                     engine=SimpleNamespace(store=_Store()))
    body.session = s
    return s, vad


async def _settle(predicate, steps: int = 600) -> bool:
    for _ in range(steps):
        if predicate():
            return True
        await asyncio.sleep(0.005)
    return predicate()


async def _speak(s: VoiceSession, pcm: bytes, seconds: float) -> None:
    for _ in range(int(round(seconds / FRAME_S))):
        await s.on_binary(pcm)


def _kill(stream) -> None:
    """The streaming socket ends with no close frame either way."""
    stream.raise_on_push = SttError(DEAD)
    stream.raise_on_commit = SttError(DEAD)


async def _after_speech_end(answer, *, partial: str = "", drive: bool = False):
    """The incident's order: speech, its end, the commit in flight, the socket
    ends under the commit, and his microphone's frames keep arriving while the
    second listen is out."""
    body, rows, heard, submitted = _Body(), [], [], []
    s, vad = _session(body, rows, drive=drive)

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    vad.emit("speech_start")
    await _speak(s, SPEECH, 0.8)
    stream = s.stt
    if partial:
        s.endpointer.note_partial(partial)
    _kill(stream)
    with _second_listen(answer, heard):
        vad.emit("speech_end", silence_s=0.5)
        await s.on_binary(SPEECH)  # speech_end: the commit goes out and fails
        # his microphone keeps sending while the second listen is out
        for _ in range(10):
            await s.on_binary(b"\x00\x00" * 512)
            await asyncio.sleep(0.005)
        await _settle(lambda: body.first("final") is not None or s.closed)
        for _ in range(3):
            await s.on_binary(b"\x00\x00" * 512)
        await asyncio.sleep(0.05)
    if not s.closed:
        await s.aclose()
    return body, rows, heard, submitted


def _row(rows: list) -> dict[str, Any]:
    marks = [r for r in rows if r.get("event") == "turn_marks"]
    assert marks, "no turn_marks row at all"
    return marks[0]


# ----------------------------------------------------------- the endpointer


def test_800_a_commit_that_fails_after_speech_is_first_pass_lost() -> None:
    finals: list = []
    ep = te.TurnEndpointer(send_commit=lambda: (_ for _ in ()).throw(SttError(DEAD)),
                           emit_final=lambda *a: finals.append(a),
                           clock=ManualClock(), vad=ScriptedVad())
    ep.vad.emit("speech_start")
    ep.feed_audio(SPEECH)
    ep.feed_audio(SPEECH * 30)
    ep.vad.emit("speech_end", silence_s=0.5)
    ep.feed_audio(SPEECH)
    assert finals == [("", te.REASON_FIRST_PASS_LOST, False)]
    assert te.REASON_FIRST_PASS_LOST in te.REASONS


def test_800_a_commit_that_fails_with_nothing_heard_is_still_engine_send_failed() -> None:
    finals: list = []
    ep = te.TurnEndpointer(send_commit=lambda: (_ for _ in ()).throw(SttError(DEAD)),
                           emit_final=lambda *a: finals.append(a),
                           clock=ManualClock())
    ep.client_commit()
    assert finals == [("", "engine_send_failed", False)]


# ------------------------------------------------------- the incident's turn


def test_800_a_drop_after_speech_end_with_an_empty_partial_reaches_the_reply_with_its_words():
    body, rows, heard, _ = asyncio.run(_after_speech_end(WORDS, drive=False))
    final = body.first("final")
    assert final is not None, f"no final reached the body: {body.frames}"
    assert body.frames[final]["text"] == WORDS
    #: no fatal error frame reached the body before the turn's final and turn_end
    error = body.first("error")
    turn_end = body.first("turn_end")
    assert turn_end is not None
    assert error is None or error > turn_end, body.frames
    row = _row(rows)
    assert row["reason"] == "final", row["reason"]
    assert row[rk.MARKS_FIRST_PASS_LOST] == sp.LOST_SECOND_LISTEN
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_FIRST_LOST
    assert row[rk.MARKS_SECOND_TEXT] == WORDS
    assert rk.MARKS_FIRST_PASS_LOST in rk.TURN_MARKS_WRITES


def test_800_on_a_driving_socket_the_second_listens_words_are_submitted_as_his_turn():
    body, rows, _, submitted = asyncio.run(_after_speech_end(WORDS, drive=True))
    assert submitted == [WORDS], (submitted, body.frames)


def test_800_a_partial_the_first_listen_left_does_not_outvote_the_second_listen():
    """On a lost first listen there is no final to weigh: a two-word partial
    against a five-word second listen is not `first_pass_brief`'s choice."""
    body, rows, _, _ = asyncio.run(_after_speech_end(WORDS, partial="Can you", drive=False))
    final = body.first("final")
    assert final is not None and body.frames[final]["text"] == WORDS


def test_800_both_empty_closes_the_turn_as_now_and_the_row_says_the_second_was_empty():
    body, rows, heard, submitted = asyncio.run(_after_speech_end("", drive=True))
    assert heard, "the second listen was never asked"
    assert submitted == []
    final = body.first("final")
    assert final is not None and body.frames[final]["text"] == ""
    assert _row(rows)[rk.MARKS_FIRST_PASS_LOST] == sp.LOST_SECOND_EMPTY


def test_800_both_lost_closes_the_turn_and_the_row_says_the_second_errored():
    body, rows, heard, submitted = asyncio.run(
        _after_speech_end(OSError("second listen down"), drive=True))
    assert submitted == []
    assert _row(rows)[rk.MARKS_FIRST_PASS_LOST] == sp.LOST_SECOND_ERROR


def test_800_an_ordinary_turn_carries_no_lost_settle():
    async def go():
        body, rows, heard = _Body(), [], []
        s, vad = _session(body, rows, drive=False)
        vad.emit("speech_start")
        await _speak(s, SPEECH, 0.8)
        s.stt.final_text = WORDS
        with _second_listen(WORDS, heard, delay_s=0.0):
            vad.emit("speech_end", silence_s=0.5)
            await s.on_binary(SPEECH)
            await _settle(lambda: body.first("turn_end") is not None)
        await s.aclose()
        return rows
    row = _row(asyncio.run(go()))
    assert row[rk.MARKS_FIRST_PASS_LOST] is None


# --------------------------------------------------------- a drop mid-speech


def test_800_a_drop_mid_speech_the_buffer_keeps_his_words_after_the_drop_for_the_second_listen():
    """The socket ends while he is still talking. The second listen's buffer is
    fed BEFORE the push (`on_binary`), so every frame after the drop is still
    kept (bounded by `MAX_BUFFER_S`, 60 s, oldest dropped); the VAD still hears
    them, so his turn reaches its own speech end, the commit fails over to the
    second listen, and the clip it is sent holds the audio from before AND
    after the drop."""
    async def go():
        body, rows, heard, submitted = _Body(), [], [], []
        s, vad = _session(body, rows, drive=True)

        async def _submit(text, **kw):
            submitted.append(text)

        s.submit_turn = _submit  # type: ignore[assignment]
        vad.emit("speech_start")
        await _speak(s, SPEECH, 0.5)
        s.endpointer.note_partial("Can you")
        _kill(s.stt)
        await _speak(s, AFTER, 1.0)  # he goes on talking into a dead socket
        with _second_listen(WORDS, heard):
            vad.emit("speech_end", silence_s=0.5)
            await s.on_binary(AFTER)
            await _settle(lambda: body.first("final") is not None or s.closed)
            await asyncio.sleep(0.05)
        if not s.closed:
            await s.aclose()
        return body, rows, heard, submitted
    body, rows, heard, submitted = asyncio.run(go())
    assert body.first("error") is None or body.first("error") > (body.first("turn_end") or 0), \
        body.frames
    assert heard, f"the second listen was never asked: {body.frames}"
    clip = heard[0]
    assert SPEECH in clip and AFTER in clip
    assert clip.count(AFTER) >= int(1.0 / FRAME_S)
    assert submitted == [WORDS]
    assert _row(rows)[rk.MARKS_FIRST_PASS_LOST] == sp.LOST_SECOND_LISTEN


def test_800_with_no_turn_open_a_dead_socket_still_sends_the_error_at_once():
    """The hold is his turn's, not the socket's: between turns a failing push
    is `stream_begin_failed` on its first frame, as before (contract 5.8)."""
    async def go():
        body, rows = _Body(), []
        s, vad = _session(body, rows, drive=False)
        await s.on_binary(b"\x00\x00" * 512)
        _kill(s.stt)
        await s.on_binary(b"\x00\x00" * 512)
        await asyncio.sleep(0.01)
        return body
    body = asyncio.run(go())
    assert body.frames and body.frames[0]["type"] == "error"
    assert body.frames[0]["error"] == "stream_begin_failed"


# ---------------------------------------------- the socket's end, logged


class _DyingSocket:
    """Enough of a `websockets` connection: frames go out until `die` ends the
    reader with `exc` (None: a clean close)."""

    def __init__(self) -> None:
        self._inbox: asyncio.Queue = asyncio.Queue()
        self.close_code: int | None = None
        self.close_reason: str | None = None

    async def send(self, payload) -> None:
        return None

    async def close(self) -> None:
        await self._inbox.put(StopAsyncIteration())

    async def feed(self, text: str) -> None:
        await self._inbox.put(text)

    async def die(self, exc: BaseException | None) -> None:
        await self._inbox.put(exc if exc is not None else StopAsyncIteration())

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self._inbox.get()
        if isinstance(item, BaseException):
            raise item
        return item


def test_800_the_socket_end_is_logged_with_its_close_frames_and_the_quiet_each_way(caplog):
    from websockets.exceptions import ConnectionClosedError
    from websockets.frames import Close

    async def go():
        ws = _DyingSocket()
        stream = NemoSpeechWsStream(NemoSpeechWsEngine(), ws)
        stream.start()
        await stream.push(SPEECH)
        await ws.feed('{"type": "session.updated"}')
        await asyncio.sleep(0.01)
        await ws.die(ConnectionClosedError(Close(1011, "engine restart"), None))
        await asyncio.sleep(0.01)
        with pytest.raises(SttError):
            await stream.push(SPEECH)
        return stream
    with caplog.at_level(logging.INFO, logger="brain.gateway_voice.stt"):
        stream = asyncio.run(go())
    line = next(r.getMessage() for r in caplog.records if "STT socket ended" in r.getMessage())
    assert "close rcvd 1011 'engine restart', sent none" in line, line
    assert "s since the last frame received" in line and "s since the last frame sent" in line
    assert "None s since the last frame received" not in line
    assert stream.ended is not None


def test_800_a_clean_close_under_a_commit_fails_the_commit_at_once():
    """`async for` over a websocket ENDS without raising on a clean close; the
    reader used to return silently and the commit waited out its backstop."""
    async def go():
        ws = _DyingSocket()
        engine = NemoSpeechWsEngine(commit_timeout=5.0)
        stream = NemoSpeechWsStream(engine, ws)
        stream.start()
        await stream.push(SPEECH)
        ws.close_code, ws.close_reason = 1000, "bye"
        t0 = time.monotonic()
        commit = asyncio.get_running_loop().create_task(stream.commit())
        await asyncio.sleep(0.01)
        await ws.die(None)
        with pytest.raises(SttError):
            await commit
        return time.monotonic() - t0, stream
    took, stream = asyncio.run(go())
    assert took < 1.0, took
    assert "closed cleanly, close code 1000 'bye'" in (stream.ended or "")
