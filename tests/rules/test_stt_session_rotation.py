"""Task 30 Part A: the STT socket's cumulative-audio clock, and its reset.

Results 28, gx10-1's "Fault 1": a realtime audio session opened 06:35Z had an
audio clock of 31,302 s when Ryan spoke at 15:16Z, the commit came back
"realtime audio exceeds the configured upload limit", the utterance was
dropped and the turn closed from a partial. Once in the log, on the first word
after 8.7 hours of quiet.

gx10-2 read the service (results 30, at c196677) and the cap is **512 MiB of
cumulative audio per realtime WebSocket**, the built-in default with no
override set. `brain/gateway_voice/stt.py`'s `SttSessionClock` docstring holds
the arithmetic; the three facts these tests exist to hold down are:

1. **The clock is audio, not turns.** The stream is continuous through
   silence -- 955.3 MiB over 31,303 s is 32,000 B/s to four decimals -- so a
   reset keyed on turn end resets last at 06:44:33Z and the next turn is not
   until 15:16:47Z. A turn-keyed reset fires only when it is not needed. The
   counter here advances on every frame, silence included.
2. **Only a new socket resets it.** `input_audio_buffer.clear` and
   `response.cancel` discard the *buffered* audio, which is not the quantity
   the cap measures: they would look like a fix and do nothing.
   `test_the_reset_is_a_socket_close_and_never_clear_or_cancel` is that trap,
   nailed down against the real adapter.
3. **Unset is today.** `BRAIN_VOICE_STT_MAX_SESSION_S` defaults to 0.0 and a
   build that does not set it opens one STT socket per gateway session and
   pushes every byte to it, exactly as it did before this task.
   `test_the_unset_default_is_todays_behaviour` is the proof, by behaviour and
   not by reading the constant.
"""

from __future__ import annotations

import asyncio
import json
import logging

import pytest
from brain.gateway_voice import (
    STT_UPLOAD_LIMIT_BYTES,
    SttSessionClock,
    StubSttEngine,
    StubTtsEngine,
    VoiceConfig,
    VoiceSession,
)
from brain.gateway_voice.stt import (
    BYTES_PER_AUDIO_S,
    COMPLETED,
    NemoSpeechWsEngine,
    NemoSpeechWsStream,
    SttEvent,
    StubSttStream,
)

#: One second of 16 kHz mono PCM16. The gateway is frame-size agnostic -- the
#: clock counts bytes -- and the Pi's own 32 ms block would make the idle
#: tests push 112,500 frames to say the same thing.
PCM_SECOND = b"\x00\x00" * 16000

#: 32 ms, the block the Pi actually sends (contract 2.1), for the utterances.
PCM_FRAME = b"\x00\x00" * 512

#: The value this box is meant to run: 1800 s = 57.6 MB = 11% of the cap.
THRESHOLD_S = 1800.0


# --------------------------------------------------------------------------
# doubles
# --------------------------------------------------------------------------


class QuietSttStream(StubSttStream):
    """`StubSttStream` that counts its audio instead of keeping it.

    An hour of idle is 115 MB of PCM. The stub's `pushed` bytearray is the
    right thing for the small turns the contract tests drive and the wrong
    thing for these; everything else about the stub is unchanged.
    """

    def __init__(self, engine) -> None:
        super().__init__(engine)
        self.n_bytes = 0

    async def push(self, pcm16: bytes):
        if self.raise_on_push is not None:
            raise self.raise_on_push
        self.n_bytes += len(pcm16)
        out, self.script = self.script, []
        return out

    @property
    def audio_s(self) -> float:
        return self.n_bytes / float(BYTES_PER_AUDIO_S)


class QuietSttEngine(StubSttEngine):
    async def open(self):
        if self.fail is not None:
            raise self.fail
        stream = QuietSttStream(self)
        self.streams.append(stream)
        return stream


class FakeSttSocket:
    """Enough of a `websockets` connection for the real adapter to run on.

    It records every JSON frame the adapter sends -- which is what proves the
    gateway never reaches for `input_audio_buffer.clear` or `response.cancel`
    -- counts the audio, answers a `commit` with the next scripted transcript,
    and remembers that it was closed.
    """

    def __init__(self, transcripts: list[str]) -> None:
        self.sent_json: list[dict] = []
        self.n_bytes = 0
        self.closed = False
        self._transcripts = transcripts
        self._inbox: asyncio.Queue = asyncio.Queue()

    async def send(self, payload) -> None:
        if isinstance(payload, bytes | bytearray):
            self.n_bytes += len(payload)
            return
        frame = json.loads(payload)
        self.sent_json.append(frame)
        if frame.get("type") == "input_audio_buffer.commit":
            text = self._transcripts.pop(0) if self._transcripts else ""
            await self._inbox.put(json.dumps({"type": COMPLETED, "transcript": text}))

    async def close(self) -> None:
        self.closed = True
        await self._inbox.put(None)

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        item = await self._inbox.get()
        if item is None:
            raise StopAsyncIteration
        return item


class FakeWsEngine(NemoSpeechWsEngine):
    """`NemoSpeechWsEngine` with `websockets.connect` replaced by a double.

    Everything else is the shipped adapter: the same `session.update`, the
    same reader task, the same `commit`, the same `aclose`.
    """

    def __init__(self, transcripts=()) -> None:
        super().__init__()
        self.sockets: list[FakeSttSocket] = []
        self.transcripts = list(transcripts)

    async def open(self):
        socket = FakeSttSocket(self.transcripts)
        self.sockets.append(socket)
        stream = NemoSpeechWsStream(self, socket)
        stream.start()
        await socket.send(json.dumps(self.session_update()))
        return stream


def make_session(stt_engine, **config_kwargs):
    """One `VoiceSession` off the socket, with its frames collected.

    `debug_frames=True`, so every frame this session emits is validated
    against the protocol schema on its way out, exactly as the contract tests
    do it. VAD is `None`: a build with no Silero is the one the rotation has
    to be right on too, and the turn then ends by the client's `commit`.
    """
    frames: list[dict] = []
    audio: list[bytes] = []

    async def send_json(frame):
        frames.append(frame)

    async def send_bytes(data):
        audio.append(data)

    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig(debug_frames=True, **config_kwargs),
        stt_engine=stt_engine,
        tts_engine=StubTtsEngine(),
        vad=None,
    )
    return session, frames, audio


async def settle(predicate, *, steps: int = 400) -> bool:
    """Let the session's spawned tasks run until `predicate` holds."""
    for _ in range(steps):
        if predicate():
            return True
        await asyncio.sleep(0.001)
    return predicate()


async def idle(session, seconds: float) -> None:
    """Push `seconds` of the Pi's keepalive silence, one second at a time."""
    for _ in range(int(seconds)):
        await session.on_binary(PCM_SECOND)


async def utterance(session, frames, text: str, *, blocks: int = 10) -> str:
    """Speak, commit the way the client's `commit` frame does, take the final."""
    for _ in range(blocks):
        await session.on_binary(PCM_FRAME)
    stream = session.stt
    if isinstance(stream, StubSttStream):
        stream.final_text = text
    before = len(frames)
    session.endpointer.client_commit()
    got = await settle(
        lambda: any(f.get("type") == "final" for f in frames[before:])
    )
    assert got, f"no final frame after committing {text!r}"
    return next(f["text"] for f in frames[before:] if f["type"] == "final")


# --------------------------------------------------------------------------
# 1. the policy object: the arithmetic, and the off switch
# --------------------------------------------------------------------------


def test_the_cap_and_the_two_readings_of_it() -> None:
    """512 MiB / 32,000 B/s, both readings, and the stricter one is smaller.

    The docstring of `SttSessionClock` records these; this asserts them, so a
    later edit to the prose cannot quietly disagree with the constants.
    """
    assert STT_UPLOAD_LIMIT_BYTES == 536_870_912  # 512 MiB
    assert BYTES_PER_AUDIO_S == 32_000  # 16 kHz mono PCM16

    mib_s = STT_UPLOAD_LIMIT_BYTES / BYTES_PER_AUDIO_S
    mb_s = 512_000_000 / BYTES_PER_AUDIO_S
    assert round(mib_s, 1) == 16_777.2  # 4 h 39 m 37 s
    assert mb_s == 16_000.0  # 4 h 26 m 40 s
    assert divmod(int(mb_s), 3600)[0] == 4
    assert divmod(int(mb_s) % 3600, 60) == (26, 40)
    # The stricter reading is the smaller one, and it is the one to use.
    assert mb_s < mib_s

    # The threshold this box runs sits an order of magnitude under both.
    assert THRESHOLD_S * BYTES_PER_AUDIO_S == 57_600_000
    assert THRESHOLD_S / mb_s < 0.12
    assert THRESHOLD_S / mib_s < 0.11


def test_the_clock_counts_audio_and_only_a_reset_clears_it() -> None:
    clock = SttSessionClock(THRESHOLD_S)
    clock.note(BYTES_PER_AUDIO_S * 1799)
    assert clock.due() is False
    clock.note(BYTES_PER_AUDIO_S)
    assert clock.due() is True
    assert clock.audio_s == pytest.approx(1800.0)
    assert clock.audio_bytes == 57_600_000
    assert clock.reset() == pytest.approx(1800.0)
    assert clock.audio_s == 0.0
    assert clock.due() is False


def test_a_failed_reopen_backs_off_on_the_same_clock() -> None:
    """A reopen the engine refused must not be retried on the next 32 ms
    frame: the cap is minutes away, and the session that is already open is
    better than a storm of connects. The backoff is measured in audio, so it
    advances only while the Pi is actually streaming."""
    clock = SttSessionClock(10.0, retry_after_s=30.0)
    clock.note(BYTES_PER_AUDIO_S * 10)
    assert clock.due() is True
    clock.note_failure()
    assert clock.due() is False
    clock.note(BYTES_PER_AUDIO_S * 29)
    assert clock.due() is False
    clock.note(BYTES_PER_AUDIO_S)
    assert clock.due() is True


# --------------------------------------------------------------------------
# 2. the unset default is today's behaviour
# --------------------------------------------------------------------------


def test_the_unset_env_leaves_the_knob_off() -> None:
    assert VoiceConfig().stt_max_session_s == 0.0
    assert VoiceConfig.from_env({}).stt_max_session_s == 0.0
    # And an env that sets everything else still leaves this one off.
    assert VoiceConfig.from_env({"BRAIN_VOICE_STT_URL": "ws://x/y"}).stt_max_session_s == 0.0


def test_the_clock_is_inert_at_the_default_even_past_the_cap() -> None:
    clock = SttSessionClock(VoiceConfig().stt_max_session_s)
    assert clock.enabled is False
    clock.note(2 * STT_UPLOAD_LIMIT_BYTES)
    assert clock.due() is False


@pytest.mark.asyncio
async def test_the_unset_default_is_todays_behaviour(caplog) -> None:
    """The proof by behaviour, not by reading the constant.

    Today is: one STT socket per gateway session, opened by the first binary
    frame (task 10 Part A.2), never replaced. So a session fed twice the
    threshold's worth of audio -- 3600 s, which would be two rotations with
    the knob set -- must open exactly ONE socket, push every byte of it to
    that one socket, commit on it, and emit no reopen line at all.

    The "no line at all" half matters as much as the count: a fix that fires
    when it was not asked for is the second of the two failures task 30
    names.
    """
    caplog.set_level(logging.INFO, logger="brain.gateway_voice.session")
    engine = QuietSttEngine()
    session, frames, _ = make_session(engine)
    await session.start()

    await idle(session, 2 * THRESHOLD_S)
    assert await utterance(session, frames, "good morning") == "good morning"

    assert len(engine.streams) == 1
    only = engine.streams[0]
    assert only.closed is False
    assert only.commits == 1
    # Every byte the session was handed reached that one socket.
    assert only.n_bytes == int(2 * THRESHOLD_S) * len(PCM_SECOND) + 10 * len(PCM_FRAME)
    assert session._stt_clock.enabled is False
    assert "reopened" not in caplog.text

    await session.aclose()
    assert only.closed is True


# --------------------------------------------------------------------------
# 3. the fault itself: idle past the threshold, then an utterance
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_session_idle_past_the_threshold_still_transcribes(caplog) -> None:
    """The brief's first test, and task 28's morning in miniature.

    No turn happens during the idle -- that is the whole shape of the fault --
    so the rotation has to be decided by the audio the socket has carried and
    by nothing else. After it, the utterance is transcribed on the fresh
    socket, which is the one whose cumulative clock is near zero.
    """
    caplog.set_level(logging.INFO, logger="brain.gateway_voice.session")
    engine = QuietSttEngine()
    session, frames, _ = make_session(engine, stt_max_session_s=THRESHOLD_S)
    await session.start()

    await session.on_binary(PCM_FRAME)  # the frame that opens the session
    assert len(engine.streams) == 1

    await idle(session, THRESHOLD_S)
    assert len(engine.streams) == 2, "the socket was not replaced on the clock"
    first, second = engine.streams
    assert await settle(lambda: first.closed) is True
    assert second.n_bytes == 0

    assert await utterance(session, frames, "Hey Reachy") == "Hey Reachy"
    assert first.commits == 0, "the commit went to the socket that was replaced"
    assert second.commits == 1
    assert second.audio_s < 1.0

    await session.aclose()


@pytest.mark.asyncio
async def test_two_utterances_an_hour_apart(caplog) -> None:
    """The brief's second test. An hour is two thresholds, so two rotations
    happen between the two utterances and both are transcribed."""
    caplog.set_level(logging.INFO, logger="brain.gateway_voice.session")
    engine = QuietSttEngine()
    session, frames, _ = make_session(engine, stt_max_session_s=THRESHOLD_S)
    await session.start()

    assert await utterance(session, frames, "what time is it") == "what time is it"
    assert len(engine.streams) == 1

    await idle(session, 3600)

    assert await utterance(session, frames, "and now") == "and now"
    assert len(engine.streams) == 3
    assert await settle(lambda: all(s.closed for s in engine.streams[:2])) is True
    assert engine.streams[-1].closed is False
    assert [s.commits for s in engine.streams] == [1, 0, 1]
    # The live socket has carried the second utterance and nothing else.
    assert engine.streams[-1].audio_s < 1.0

    await session.aclose()


@pytest.mark.asyncio
async def test_the_reopen_log_line_names_the_clock_it_reset(caplog) -> None:
    """Observability, and it is the point of the whole exercise.

    A line that says "session reopened" asserts a condition. The line has to
    carry **the number** -- 30,000 s says it fired far too late, 1,800 s says
    the cadence is the configured one, and no line at all says it never fired.
    Task 28 turned on exactly that distinction.
    """
    caplog.set_level(logging.INFO, logger="brain.gateway_voice.session")
    engine = QuietSttEngine()
    session, _, _ = make_session(engine, stt_max_session_s=THRESHOLD_S)
    await session.start()
    await idle(session, THRESHOLD_S)

    lines = [r.getMessage() for r in caplog.records if "STT session reopened" in r.getMessage()]
    assert len(lines) == 1, lines
    line = lines[0]
    assert "audio clock reset from 1800.0 s" in line
    assert "57600000 B" in line
    assert "10.7% of the 512 MiB cap" in line
    assert "threshold 1800.0 s" in line
    assert "open " in line and "ms" in line  # the socket-open cost, measured

    await session.aclose()


@pytest.mark.asyncio
async def test_the_rotation_waits_for_the_turn_to_end() -> None:
    """A swap in the middle of an utterance would drop the audio the old
    socket holds and the `final` the commit is owed. The clock may come due
    mid-turn; the replacement waits for the quiet."""
    engine = QuietSttEngine()
    session, frames, _ = make_session(engine, stt_max_session_s=1.0)
    await session.start()

    await session.on_binary(PCM_FRAME)
    # A partial is what tells a VAD-less build that a turn is open.
    session.stt.script = [SttEvent("partial", "hello")]
    await session.on_binary(PCM_FRAME)
    assert session.endpointer.turn_in_progress is True

    await idle(session, 5)  # five times the threshold, mid-utterance
    assert len(engine.streams) == 1, "the socket was replaced under an open turn"

    assert await utterance(session, frames, "hello there") == "hello there"
    assert engine.streams[0].commits == 1
    # The turn is over; the next frame is free to rotate.
    await session.on_binary(PCM_FRAME)
    assert len(engine.streams) == 2

    await session.aclose()


@pytest.mark.asyncio
async def test_a_refused_reopen_keeps_the_session_that_works(caplog) -> None:
    """The engine being briefly unreachable must not cost the user a turn.

    `_ensure_stt`'s failure is sticky and closes the socket with 4502, which
    is right for a session that has no recognizer at all and wrong for one
    that has a working recognizer with 1800 s on its clock and four hours of
    headroom left.
    """
    caplog.set_level(logging.INFO, logger="brain.gateway_voice.session")
    engine = QuietSttEngine()
    session, frames, _ = make_session(engine, stt_max_session_s=THRESHOLD_S)
    await session.start()
    await session.on_binary(PCM_FRAME)
    first = engine.streams[0]

    engine.fail = RuntimeError("connection refused")
    await idle(session, THRESHOLD_S)
    assert len(engine.streams) == 1
    assert session.stt is first
    assert first.closed is False
    assert session.close_code is None
    assert "reopen failed" in caplog.text
    # Still able to hear.
    assert await utterance(session, frames, "still here") == "still here"

    # And it tries again once the backoff's audio has gone by.
    engine.fail = None
    await idle(session, 31)
    assert len(engine.streams) == 2

    await session.aclose()


# --------------------------------------------------------------------------
# 4. the named trap: the reset is a socket close, never `clear` or `cancel`
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_reset_is_a_socket_close_and_never_clear_or_cancel() -> None:
    """Results 30: `input_audio_buffer.clear` and `response.cancel` discard
    only the *buffered* audio, which is not the quantity the 512 MiB cap
    measures -- they would look like a fix and do nothing.

    This runs the shipped adapter (`NemoSpeechWsStream`, its reader task, its
    `session.update`, its `commit`, its `aclose`) over a socket double, so
    what it asserts is the bytes that actually went down the wire: the old
    socket was CLOSED, a new one was opened with its own `session.update`,
    and neither event was ever sent.
    """
    engine = FakeWsEngine(transcripts=["the first word of the morning"])
    session, frames, _ = make_session(engine, stt_max_session_s=THRESHOLD_S)
    await session.start()

    await session.on_binary(PCM_FRAME)
    assert len(engine.sockets) == 1

    await idle(session, THRESHOLD_S)
    assert len(engine.sockets) == 2
    old, new = engine.sockets
    assert await settle(lambda: old.closed) is True
    assert new.closed is False

    for _ in range(10):
        await session.on_binary(PCM_FRAME)
    before = len(frames)
    session.endpointer.client_commit()
    assert await settle(lambda: any(f.get("type") == "final" for f in frames[before:]))
    assert [f["text"] for f in frames[before:] if f["type"] == "final"] == [
        "the first word of the morning"
    ]

    types_old = [f["type"] for f in old.sent_json]
    types_new = [f["type"] for f in new.sent_json]
    assert types_old == ["session.update"]
    assert types_new == ["session.update", "input_audio_buffer.commit"]
    every = types_old + types_new
    assert "input_audio_buffer.clear" not in every
    assert "response.cancel" not in every
    # The commit -- the thing that failed in results 28 -- went to the socket
    # whose cumulative clock is ten seconds old, not the one carrying 1800 s.
    assert new.n_bytes == 10 * len(PCM_FRAME)
    assert old.n_bytes == len(PCM_FRAME) + int(THRESHOLD_S) * len(PCM_SECOND)

    await session.aclose()
