"""Brief 663: the first clause does not wait for the socket.

The reply's text is cut, and clause 0 handed to the voice model, from the
engine's first delta -- before the Pi's driven socket has attached -- and the
audio is held brain-side until that socket asks for it. Offline throughout: a
real `Hub`, a real `RunObservers`, real `VoiceSession`s, and a timed TTS
engine; the run's frames are handed to the observer as the hub would.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.body import Hub
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.floor import FLOOR
from brain.gateway_voice.marks import TURN_MARKS_EVENT
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession

try:  # absent on the pre-663 tree, where every test below must FAIL, not error
    from brain.gateway_voice.presynth import Presynth
except ImportError:  # pragma: no cover - the pre-fix run only
    Presynth = None

asyncio_test = pytest.mark.asyncio

RATE = 24000
SESSION = "t663"
#: Long enough to clear the eight-word floor at its comma, and a sentence.
OPENING = "Hello there Ryan, it is good to hear your voice again. "
REST = "I was just thinking about the garden and the rain."
CHUNK = 2 * RATE * 50 // 1000  # 50 ms of PCM per chunk


def _voice(text: str) -> bytes:
    """One 16-bit sample, distinct per clause: r1's opening is 0x1111."""
    return b"\x11\x11" if text.startswith("That one") else b"\x10\x27"


class TimedEngine:
    """Records when each request LEFT (its first `__anext__`) and whether its
    stream was closed before it finished. 50 ms chunks, 10 ms apart."""

    def __init__(self, chunks: int = 8) -> None:
        self.sample_rate = RATE
        self.chunks = chunks
        self.requests: list[tuple[str, float]] = []
        self.unfinished: list[str] = []
        self.started = asyncio.Event()

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, time.monotonic()))
        self.started.set()
        done = False
        try:
            for _ in range(self.chunks):
                await asyncio.sleep(0.01)
                # Loud (no head trim to wait on), and a word of its own per
                # request, so whose audio reached the Pi can be read off it.
                yield _voice(text) * (CHUNK // 2)
            done = True
        finally:
            if not done:
                self.unfinished.append(text)

    async def aclose(self) -> None:
        return None


class Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)

    @property
    def pcm_bytes(self) -> int:
        return sum(len(b) for b in self.binary)


@pytest.fixture(autouse=True)
def _clean():
    FLOOR.clear()
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    FLOOR.clear()
    ANCHORS.clear()
    PLAYBACK.clear()


def _observers(hub: Hub, engine, config: VoiceConfig, presynth: bool = True):
    if Presynth is None or not presynth:
        return RunObservers(hub)
    return RunObservers(hub, presynth=Presynth(tts_engine=engine, config=config))


class Rig:
    """One session: the shell's socket (microphone and driven speaker in one,
    as body protocol v2 runs it) and, optionally, other sockets."""

    def __init__(self, engine: TimedEngine, *, presynth: bool = True,
                 drive: bool = False, speak: bool = True) -> None:
        self.hub = Hub()
        self.config = VoiceConfig()
        self.engine = engine
        self.observers = _observers(self.hub, engine, self.config, presynth)
        self.sends = Sends()
        self.rows: list[dict] = []
        self.socket = self.make(drive=drive, speak=speak, sends=self.sends)

    def make(self, *, drive: bool = False, speak: bool = True,
             sends: Sends | None = None) -> VoiceSession:
        sends = sends or Sends()
        return VoiceSession(
            send_json=sends.json,
            send_bytes=sends.bytes,
            config=self.config,
            stt_engine=StubSttEngine(),
            tts_engine=self.engine,
            hub=self.hub,
            observers=self.observers,
            ledger=self.rows.append,
            session_id=SESSION,
            drive=drive,
            speak=speak,
        )

    async def start(self) -> None:
        await self.socket.start()

    @property
    def observer(self):
        return self.socket._observer

    async def frame(self, frame: dict) -> None:
        await self.observer.on_frame(frame)

    async def begin(self, run_id: str, *, via: str = "voice") -> None:
        await self.frame({"type": "user_message_ack", "run_id": run_id})
        await self.frame({"type": "user_message", "run_id": run_id, "via": via,
                          "text": "hi"})

    async def delta(self, run_id: str, text: str) -> float:
        at = time.monotonic()
        await self.frame({"type": "assistant_delta", "run_id": run_id, "text": text})
        return at

    async def end(self, run_id: str, state: str = "final") -> None:
        await self.frame({"type": "run_state", "run_id": run_id, "state": state})

    async def drain(self) -> None:
        for _ in range(4000):
            if not self.socket._speech_pending() and self.socket._driven_done:
                return
            await asyncio.sleep(0.001)
        raise AssertionError("the reply never drained")

    async def close(self) -> None:
        await self.socket.aclose()

    def marks_row(self) -> dict:
        rows = [r for r in self.rows if r.get("event") == TURN_MARKS_EVENT
                and "attach" in (r.get("marks_ms") or {})]
        assert rows, self.rows
        return rows[-1]


def _expected_pcm(engine: TimedEngine, n_requests: int) -> int:
    return n_requests * engine.chunks * CHUNK


# --------------------------------------------------------------------------
# 1. the attach is 400 ms late: the voice request leaves at the cut
# --------------------------------------------------------------------------


@asyncio_test
async def test_an_attach_400ms_late_and_the_voice_request_leaves_at_the_cut():
    engine = TimedEngine()
    rig = Rig(engine)
    await rig.start()
    try:
        await rig.begin("r1")
        cut_at = await rig.delta("r1", OPENING)
        await asyncio.sleep(0.4)
        # Nothing reached the Pi before it asked.
        assert rig.sends.binary == [] and rig.sends.frames == []
        attach_at = time.monotonic()
        await rig.socket.attach_driven()
        await rig.delta("r1", REST)
        await rig.end("r1")
        await rig.drain()
    finally:
        await rig.close()

    texts = [t for t, _ in engine.requests]
    assert texts, "no voice request at all"
    first_text, first_at = engine.requests[0]
    assert first_text.startswith("Hello there Ryan")
    assert first_at - cut_at < 0.1, f"clause 0 left {first_at - cut_at:.3f}s after the cut"
    assert attach_at - first_at >= 0.35, "clause 0 waited for the attach"
    # Clause 0 was asked for ONCE: the socket took the held audio, it did
    # not synthesise its own copy.
    assert texts.count(first_text) == 1, texts
    # Every byte of both clauses reached the socket, after its audio.start.
    assert rig.sends.pcm_bytes >= _expected_pcm(engine, len(texts))
    kinds = [f.get("type") for f in rig.sends.frames]
    assert kinds[0] == "audio.start" and kinds[-1] == "audio.end", kinds
    row = rig.marks_row()
    marks = row["marks_ms"]
    assert marks["voice_request"] < marks["attach"] - 350.0, marks
    assert marks["first_delta"] < marks["attach"]


# --------------------------------------------------------------------------
# 2. cancelled before the attach: nothing reaches the Pi or the next run
# --------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["aborted", "tts_cancel", "superseded"])
@asyncio_test
async def test_a_cancel_before_the_attach_reaches_neither_the_pi_nor_the_next_run(how):
    engine = TimedEngine(chunks=40)  # still synthesising when it is cancelled
    rig = Rig(engine)
    await rig.start()
    try:
        await rig.begin("r1")
        await rig.delta("r1", "That one is going to be cut off before you hear it. ")
        await asyncio.wait_for(engine.started.wait(), 2.0)
        # The pre-attach request for r1 left (this is the case under test).
        assert [t for t, _ in engine.requests] == [
            "That one is going to be cut off before you hear it."]
        if how == "aborted":
            await rig.end("r1", "aborted")
        elif how == "tts_cancel":
            await rig.socket.on_json({"type": "tts_cancel"})
        await rig.begin("r2")
        await asyncio.sleep(0.05)
        assert rig.sends.binary == [] and rig.sends.frames == [], "r1 reached the Pi"
        # r1's synthesis was stopped, not left running to its end.
        assert engine.unfinished == ["That one is going to be cut off before you hear it."]
        await rig.socket.attach_driven()
        await rig.delta("r2", OPENING)
        await rig.end("r2")
        await rig.drain()
    finally:
        await rig.close()

    texts = [t for t, _ in engine.requests]
    assert texts[1:] == ["Hello there Ryan, it is good to hear your voice again."], texts
    # Only r2's clause went to the Pi: not one sample of r1's buffered PCM.
    pcm = b"".join(rig.sends.binary)
    assert pcm.count(_voice("Hello")) >= _expected_pcm(engine, 1) // 2
    assert _voice("That one") not in pcm


# --------------------------------------------------------------------------
# 3. nothing will speak it: no voice request
# --------------------------------------------------------------------------


async def _requests_before_attach(*, drive: bool, speak: bool, via: str = "voice",
                                  presynth: bool = True) -> list[str]:
    engine = TimedEngine()
    rig = Rig(engine, drive=drive, speak=speak, presynth=presynth)
    await rig.start()
    try:
        await rig.begin("r1", via=via)
        await rig.delta("r1", OPENING)
        await asyncio.sleep(0.1)
        return [t for t, _ in engine.requests]
    finally:
        rig.observer.cancel_first_clause("test over")
        await rig.close()


@asyncio_test
async def test_a_turn_with_no_speaking_socket_makes_no_voice_request():
    # The control: the Pi's socket is open, so the request leaves early.
    assert await _requests_before_attach(drive=False, speak=True) == [
        "Hello there Ryan, it is good to hear your voice again."]
    # `?speak=0`: the harness submits and speaks nothing.
    assert await _requests_before_attach(drive=True, speak=False) == []
    # A web turn, though the Pi's socket is open.
    assert await _requests_before_attach(drive=False, speak=True, via="web") == []
    # A `drive=1` socket that speaks for itself never asks for a driven reply.
    assert await _requests_before_attach(drive=True, speak=True) == []
    # No voice socket on the session: no observer, nothing to start it.
    hub = Hub()
    engine = TimedEngine()
    observers = _observers(hub, engine, VoiceConfig())
    assert observers.acquire("nobody") is not None  # acquired, but no socket
    obs = observers._by_session["nobody"]
    await obs.on_frame({"type": "user_message_ack", "run_id": "r9"})
    await obs.on_frame({"type": "user_message", "run_id": "r9", "via": "voice"})
    await obs.on_frame({"type": "assistant_delta", "run_id": "r9", "text": OPENING})
    await asyncio.sleep(0.05)
    await observers.release(obs)
    assert engine.requests == []


@asyncio_test
async def test_another_reply_on_the_floor_and_no_voice_request_is_made_early():
    engine = TimedEngine(chunks=40)
    rig = Rig(engine)
    await rig.start()
    try:
        await rig.begin("r1")
        await rig.socket.attach_driven()
        await rig.delta("r1", OPENING)
        await asyncio.wait_for(engine.started.wait(), 2.0)
        await rig.begin("r2")  # r1 still speaking: r2 will queue
        await rig.delta("r2", "Second reply here, with enough words to cut it. ")
        await asyncio.sleep(0.05)
        assert [t for t, _ in engine.requests] == [
            "Hello there Ryan, it is good to hear your voice again."]
    finally:
        await rig.close()


# --------------------------------------------------------------------------
# 4. attached first: unchanged
# --------------------------------------------------------------------------


async def _attach_first(presynth: bool) -> tuple[list[str], int, list[str], dict]:
    engine = TimedEngine()
    rig = Rig(engine, presynth=presynth)
    await rig.start()
    try:
        await rig.begin("r1")
        await rig.socket.attach_driven()
        await rig.delta("r1", OPENING)
        await rig.delta("r1", REST)
        await rig.end("r1")
        await rig.drain()
    finally:
        await rig.close()
    row = rig.marks_row()
    return ([t for t, _ in engine.requests], rig.sends.pcm_bytes,
            [f.get("type") for f in rig.sends.frames], row["marks_ms"])


@asyncio_test
async def test_a_turn_whose_socket_attached_first_is_unchanged():
    on = await _attach_first(True)
    off = await _attach_first(False)
    assert on[0] == off[0]  # the same requests, in the same order
    assert on[1] == off[1]  # the same bytes
    assert on[2] == off[2]  # the same frames
    assert set(on[3]) == set(off[3])  # the same marks
    marks = on[3]
    # The socket asked for clause 0 itself, after it attached.
    assert marks["voice_request"] >= marks["attach"]
    assert marks["first_delta"] >= marks["attach"]
