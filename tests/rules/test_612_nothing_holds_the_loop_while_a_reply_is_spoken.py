"""BRIEF 612: nothing holds the brain's loop while a reply is spoken.

The read (gx10-1, read-only, the query is in the DONE): of the `loop_watch`
holds since 11-17, the one that fell between a reply's first and last audio
was a generation 2 garbage collection (206 ms, 181 ms of it the collection),
and across every hold since 11-22 the collector was three in four. VAD
inference is the inline model call that runs on the loop all through every
reply (the microphone stays open for a barge). So:

1. the collector is frozen after start-up and its FULL collections wait while
   `SpeechHold.reply_coming` is up -- deferred, never forbidden: the young
   generations keep running, and the full one runs when the hold falls;
2. the VAD's model call is awaited off the loop, on the executor the brain
   already has (`read_ahead.own_thread`), its decisions still made on it;
3. a reply's chunk forwarding, with both causes present, shows no gap over
   one audio block (32 ms) beyond its own 20 ms frame.

A slow full collection is made with a `gc.callbacks` entry that sleeps at a
generation 2 start: the live heap's 200 ms traversal would need gigabytes
here, and the callback runs inside the collection, on the thread that
triggered it, exactly where the traversal holds the loop. A slow VAD is the
real `SileroVad` over a fake ONNX session that sleeps (and so releases the
GIL, as onnxruntime's `run` does).
"""

from __future__ import annotations

import asyncio
import gc
import time

import numpy as np
import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.vad import WINDOW, SileroVad
from brain.scheduler.hold import SpeechHold

asyncio_test = pytest.mark.asyncio

#: One audio block: one VAD window at 16 kHz, the gap the brief bounds.
BLOCK_S = WINDOW / 16000.0
#: The TTS frame the forwarder sends (protocol.TTS_FRAME_MS).
FRAME_S = 0.020
#: A held loop the forwarding must not show.
SLOW_S = 0.08


def _wire(hold: SpeechHold) -> SpeechHold:
    """The production wiring: `serve` hands the brain a `CollectorHold` and
    `Brain._lifespan` puts it on the speech hold. Absent (the pre-612 tree), the
    hold carries no collector and the tests below fail on what they observe."""
    try:
        from brain.scheduler.collector import CollectorHold
    except ImportError:
        return hold
    hold.collector = CollectorHold()
    return hold


def _churn(n: int) -> None:
    """`n` container objects in reference cycles: young collections, and
    with the thresholds below a full one due every few of those."""
    for _ in range(n):
        a: list = []
        a.append(a)


@pytest.fixture
def collector():
    """A process whose full collection is due by count alone: everything
    already alive is frozen (as the start-up freeze does), and a collection of
    the then-empty old generation sets CPython's long-lived total to zero, so
    its quarter rule never skips one. Thresholds and the freeze are restored."""
    saved = gc.get_threshold()
    gc.collect()
    gc.freeze()
    gc.collect()
    gc.set_threshold(50, 1, 1)
    try:
        yield
    finally:
        gc.set_threshold(*saved)
        gc.unfreeze()


class _Gen2:
    """`gc.callbacks`: every collection's generation, and optionally a slow
    generation 2 (the stand-in for the live heap's traversal)."""

    def __init__(self, slow_s: float = 0.0) -> None:
        self.starts: list[int] = []
        self.slow_s = slow_s
        self.full_at: list[float] = []

    def __call__(self, phase: str, info: dict) -> None:
        if phase != "start":
            return
        gen = int(info.get("generation", -1))
        self.starts.append(gen)
        if gen == 2:
            self.full_at.append(time.monotonic())
            if self.slow_s:
                time.sleep(self.slow_s)

    def __enter__(self) -> _Gen2:
        gc.callbacks.append(self)
        return self

    def __exit__(self, *exc) -> None:
        gc.callbacks.remove(self)


# =========================================================================
# 1. a full collection waits for the reply, and runs when it falls
# =========================================================================


def test_with_a_reply_coming_no_full_collection_starts_and_one_runs_when_it_falls(collector):
    hold = _wire(SpeechHold())
    with _Gen2() as seen:
        assert hold.reply_coming("r612a")
        _churn(5000)
        during = list(seen.starts)
        assert any(g < 2 for g in during), (
            "no young collection ran during the reply: the churn proves nothing")
        assert 2 not in during, (
            f"{during.count(2)} full collection(s) started while the reply was "
            "coming; they hold the loop for the heap's whole traversal")
        seen.starts.clear()
        assert hold.reply_over("r612a", "last audio")
        # Wait for the condition itself: the deferred collection is the
        # collector's own, at its next young collection after the fall.
        for _ in range(400):
            if 2 in seen.starts:
                break
            _churn(25)
        assert 2 in seen.starts, (
            "the full collection deferred for the reply never ran after its "
            "last audio: deferred must not mean forbidden")


def test_two_replies_keep_the_deferral_until_the_last_one_falls(collector):
    hold = _wire(SpeechHold())
    with _Gen2() as seen:
        assert hold.reply_coming("r612b")
        assert hold.reply_coming("r612c")
        assert hold.reply_over("r612b", "last audio")
        _churn(5000)
        assert 2 not in seen.starts, "a full collection started with a reply still coming"
        assert hold.reply_over("r612c", "last audio")
        for _ in range(400):
            if 2 in seen.starts:
                break
            _churn(25)
        assert 2 in seen.starts


def test_the_start_up_freeze_collects_then_freezes(monkeypatch):
    from brain.scheduler import collector as module

    calls: list[str] = []
    monkeypatch.setattr(module.gc, "collect", lambda *a: calls.append("collect") or 0)
    monkeypatch.setattr(module.gc, "freeze", lambda: calls.append("freeze"))
    #: BRIEF 885 (3): the freeze also sets the old generation's threshold
    #: (`test_885c_...`); patched so this process's own collector is untouched.
    monkeypatch.setattr(module.gc, "set_threshold", lambda *t: calls.append("threshold"))
    module.CollectorHold().freeze()
    assert calls[:2] == ["collect", "freeze"], calls


def test_serve_arms_the_collector_and_the_lifespan_freezes_it():
    """The wiring, read from the two functions that own it: `serve` (the
    process's one entry, never a test) hands the brain its collector, and
    the lifespan freezes it once start-up is done, before it yields."""
    import inspect

    from brain import app

    assert "CollectorHold()" in inspect.getsource(app.serve)
    life = inspect.getsource(app.Brain._lifespan)
    wired = life.index('speech_hold.collector = getattr(self, "collector", None)')
    assert wired < life.index("collector.freeze()") < life.index("        yield\n")


# =========================================================================
# 2. the VAD's model call is awaited off the loop
# =========================================================================


class _SlowOnnx:
    """`onnxruntime.InferenceSession`'s `run`, sleeping like a model does."""

    def __init__(self, run_s: float) -> None:
        self.run_s = run_s
        self.calls = 0

    def run(self, _outputs, feeds):
        self.calls += 1
        time.sleep(self.run_s)
        return [np.array([[0.05]], dtype=np.float32)], feeds["state"]


def _slow_vad(monkeypatch, run_s: float) -> tuple[SileroVad, _SlowOnnx]:
    from brain.ort_quiet import load_onnxruntime

    onnxruntime = load_onnxruntime()  # 857: the one import site

    fake = _SlowOnnx(run_s)
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *a, **k: fake)
    return SileroVad("unused.onnx"), fake


class _Sink:
    def __init__(self) -> None:
        self.pcm: list[float] = []
        self.frames: list[dict] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.pcm.append(time.monotonic())


def _session(sink: _Sink, vad, **config) -> VoiceSession:
    return VoiceSession(
        send_json=sink.json, send_bytes=sink.bytes,
        config=VoiceConfig(**config), stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(sample_rate=24000, ms_per_char=30.0),
        ledger=lambda row: None, session_id="test612", vad=vad, trace=False)


def _frame() -> bytes:
    return b"\x10\x00" * WINDOW


@asyncio_test
async def test_the_vad_inference_is_awaited_off_the_loop(monkeypatch):
    vad, fake = _slow_vad(monkeypatch, SLOW_S)
    session = _session(_Sink(), vad)
    ticks: list[float] = []
    running = True

    async def probe() -> None:
        while running:
            ticks.append(time.monotonic())
            await asyncio.sleep(0.004)

    task = asyncio.create_task(probe())
    try:
        await asyncio.sleep(0.02)
        t0 = time.monotonic()
        await session.on_binary(_frame())
        t1 = time.monotonic()
    finally:
        running = False
        await task
        await session.aclose()
    assert fake.calls == 1, "the frame never reached the model"
    assert t1 - t0 >= SLOW_S
    inside = [t for t in ticks if t0 < t < t1]
    assert len(inside) >= 5, (
        f"the loop probe ticked {len(inside)} times during an {SLOW_S * 1000:.0f} ms "
        "VAD inference: the model call held the loop")


# =========================================================================
# 3. a reply's chunk forwarding shows no gap from the causes fixed
# =========================================================================


@asyncio_test
async def test_a_replys_chunk_forwarding_has_no_gap_over_one_audio_block(monkeypatch, collector):
    """A paced reply (realtime, 20 ms frames) forwarded while the microphone's
    frames reach a slow VAD and the loop churns enough garbage to make full
    collections due, each of which would hold the loop `SLOW_S`."""
    vad, fake = _slow_vad(monkeypatch, SLOW_S)
    sink = _Sink()
    session = _session(sink, vad, send_ahead_max_s=0.2)
    session.driven = True
    hold = _wire(SpeechHold())
    speaking = True

    async def mic() -> None:
        while speaking:
            await session.on_binary(_frame())
            await asyncio.sleep(0.05)

    async def churn() -> None:
        while speaking:
            _churn(200)
            await asyncio.sleep(0.005)

    with _Gen2(slow_s=SLOW_S) as seen:
        assert hold.reply_coming("r612d")
        others = [asyncio.create_task(mic()), asyncio.create_task(churn())]
        try:
            session._turn_run_id = "r612d"
            session._driven_done = False
            await session._on_delta("One two three four five six seven. ")
            await session._on_delta("Eight nine ten eleven twelve thirteen fourteen.")
            await session._on_terminal("final")
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                await asyncio.sleep(0.005)
                if (any(f.get("type") == "audio.end" for f in sink.frames)
                        and not session._speech_pending()):
                    break
        finally:
            speaking = False
            await asyncio.gather(*others)
            await session.aclose()
        assert hold.reply_over("r612d", "last audio")
        during = [t for t in seen.full_at if t <= sink.pcm[-1]] if sink.pcm else []
    assert any(f.get("type") == "audio.end" for f in sink.frames), "the reply never ended"
    assert fake.calls >= 5, "the microphone's frames never reached the VAD"
    assert len(sink.pcm) > 50
    gaps = [b - a for a, b in zip(sink.pcm, sink.pcm[1:], strict=False)]
    worst = max(gaps)
    assert worst <= FRAME_S + BLOCK_S, (
        f"a {worst * 1000:.0f} ms gap in the reply's chunk forwarding (a frame is "
        f"{FRAME_S * 1000:.0f} ms, one audio block {BLOCK_S * 1000:.0f} ms); "
        f"{len(during)} full collection(s) ran inside the reply")
