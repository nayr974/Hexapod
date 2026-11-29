"""Brief 675 (2) and (3): after a dry, playback restarts on a real cushion.

Sequence tests on a real `VoiceSession`: a scripted engine yields 640 ms
chunks at scripted instants, the sink stamps every frame, and `PiModel` plays
the stamped frames back the way the Pi's buffer does (start on the first byte,
drain at 1x, a gap whenever it runs out). What is asserted is the timeline the
listener hears, not the gate's predicate.

(2) A 1 s dry inside a clause whose chunks then arrive slower than they play:
pre-675 the first chunk after the dry restarted playback alone and the speaker
ran dry again before the next one. Now the restart waits until the audio in
hand reaches the next arrival, at this clause's measured rate, and survives
the next two arrivals.

(3) A clause 0 the head trim cut to ~200 ms of speech (95a55a: trim 450, 190
ms left, dry 272 ms): it is held until what is in hand reaches chunk 1.
"""

from __future__ import annotations

import asyncio
import math
import time
from array import array

import pytest
from brain.gateway_voice import StubSttEngine, VoiceConfig, cushion
from brain.gateway_voice.session import VoiceSession

asyncio_test = pytest.mark.asyncio

RATE = 24000
CHUNK_S = 0.64


def samples(seconds: float) -> int:
    return int(round(RATE * seconds))


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * samples(seconds)


def tone(seconds: float, level: float = 0.3) -> bytes:
    n = samples(seconds)
    amp = int(32767 * level)
    return array("h", (int(amp * math.sin(2 * math.pi * 220 * i / RATE))
                       for i in range(n))).tobytes()


class ScriptedTts:
    """One clause's chunks, each yielded at `(seconds after the request, pcm)`."""

    sample_rate = RATE

    def __init__(self, script: list[tuple[float, bytes]]) -> None:
        self.script = script
        self.arrivals: list[float] = []

    async def health(self):
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        start = time.monotonic()
        for at, pcm in self.script:
            wait = start + at - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self.arrivals.append(time.monotonic())
            yield pcm

    async def aclose(self) -> None:
        return None


class PiModel:
    """The Pi's speaker, from the frames as they were handed over."""

    def __init__(self) -> None:
        self.frames: list[tuple[float, int]] = []
        self.json: list[dict] = []

    async def on_json(self, frame) -> None:
        self.json.append(frame)

    async def on_bytes(self, data: bytes) -> None:
        self.frames.append((time.monotonic(), len(data)))

    def gaps(self, *, min_s: float = 0.010) -> list[tuple[float, float]]:
        """`(when the speaker ran dry, for how long)`, in playback order."""
        out: list[tuple[float, float]] = []
        end: float | None = None
        for at, n in self.frames:
            if end is not None and at > end + min_s:
                out.append((end, at - end))
            end = max(end if end is not None else at, at) + n / float(2 * RATE)
        return out

    def started(self) -> float:
        return self.frames[0][0]


def make_session(tts: ScriptedTts, pi: PiModel) -> VoiceSession:
    session = VoiceSession(
        send_json=pi.on_json, send_bytes=pi.on_bytes, config=VoiceConfig(),
        stt_engine=StubSttEngine(), tts_engine=tts, ledger=lambda row: None,
        session_id="test675", trace=False,
    )
    session.driven = True
    return session


async def speak(session: VoiceSession, pi: PiModel, text: str) -> None:
    session._turn_run_id = "r675"
    session._driven_done = False
    await session._on_delta(text)
    await session._on_terminal("final")
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        await asyncio.sleep(0.005)
        if any(f.get("type") == "audio.end" for f in pi.json) and not session._speech_pending():
            return
    raise AssertionError("the reply never drained")


@pytest.fixture(autouse=True)
def _no_prior(monkeypatch):
    """The prior rate is process-wide; every case here starts without one."""
    cushion.set_last_interval(None)
    yield
    cushion.set_last_interval(None)


#: (2): two fast chunks, then the engine stalls so the Pi is dry for 1.0 s,
#: then chunks every 0.9 s -- slower than the 0.64 s each one plays.
STALL_SCRIPT = [
    (0.00, silence(CHUNK_S)),
    (0.30, silence(CHUNK_S)),
    (2.28, silence(CHUNK_S)),   # the Pi ran out at 1.28: a 1.0 s dry
    (3.18, silence(CHUNK_S)),
    (4.08, silence(CHUNK_S)),
    (4.98, silence(CHUNK_S)),
]


@asyncio_test
async def test_a_one_second_dry_is_followed_by_a_release_that_survives_two_arrivals(
        monkeypatch):
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "0")
    tts, pi = ScriptedTts(STALL_SCRIPT), PiModel()
    session = make_session(tts, pi)
    try:
        await speak(session, pi, "One long clause that the engine is slow to finish.")
    finally:
        await session.aclose()
    gaps = pi.gaps()
    assert gaps, "the scripted stall is a dry the listener hears"
    first_end, first_len = gaps[0]
    assert first_len >= 0.95, f"the scripted dry itself: {gaps}"
    # The restart is whatever ended the first gap. BRIEF 694 (2): the cushion
    # waits until what is in hand covers the clause's SLOWEST recent gap (the
    # stall itself among them), so the speaker never runs out again inside
    # the clause; pre-694 a mean let it restart on less.
    second = [g for g in gaps[1:] if g[0] < tts.arrivals[-1] + 0.005]
    assert not second, (
        f"the restart after the dry ran out again inside the clause: "
        f"gaps {[(round(s - pi.started(), 3), round(d, 3)) for s, d in gaps]}, "
        f"arrivals {[round(a - pi.started(), 3) for a in tts.arrivals]}"
    )


@asyncio_test
async def test_a_clause_zero_trimmed_to_200ms_is_held_until_chunk_one_is_reachable(
        monkeypatch):
    """Chunk 0 is 440 ms of engine silence and 200 ms of speech; the head trim
    sends ~240 ms of it. Chunk 1 arrives 0.46 s later (the engine's 1.4x).
    Released at once, the trimmed head ran out before chunk 1: the 272 ms dry
    of 95a55a. Held until chunk 1, the Pi never runs dry inside the clause."""
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    script = [
        (0.00, silence(0.44) + tone(0.20)),
        (0.46, tone(CHUNK_S)),
        (0.92, tone(CHUNK_S)),
    ]
    tts, pi = ScriptedTts(script), PiModel()
    session = make_session(tts, pi)
    try:
        await speak(session, pi, "Hey there.")
    finally:
        await session.aclose()
    first_sent = pi.frames[0][1]
    assert first_sent, "audio went out"
    sent_head_s = sum(n for at, n in pi.frames if at < tts.arrivals[1] - 0.005) / (2 * RATE)
    assert sent_head_s == 0.0, (
        f"{sent_head_s:.3f} s of the trimmed head went out before chunk 1 arrived"
    )
    gaps = [g for g in pi.gaps() if g[0] < tts.arrivals[-1]]
    assert not gaps, f"the Pi ran dry inside clause 0: {gaps}"


def test_the_rule_is_the_arrival_rate_and_nothing_padded() -> None:
    """The arithmetic on its own. A chunk that already reaches the next
    arrival goes at once (no pad on every clause); one that does not is held
    until it does; a Pi still playing is never held from."""
    gate = cushion.DryCushion(bytes_per_s=2 * RATE)
    gate.arrived(len(silence(CHUNK_S)), 0.0)
    assert gate.offer(silence(CHUNK_S), now=0.0, pi_left_s=0.0), "0.64 s reaches 0.64 s"

    # A first piece is held only under 675b's estimate, which since brief 694
    # is the way back (`wait_next=False`); 694 sends an uncut one at once.
    cushion.set_last_interval(0.46)
    gate = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 0.0)
    assert gate.offer(silence(0.24), now=0.0, pi_left_s=0.0) == [], "0.24 s < 0.46 s"
    assert gate.offer(silence(0.01), now=0.0, pi_left_s=0.0) == [], "still holding"
    gate.arrived(len(silence(CHUNK_S)), 0.46)
    out = gate.offer(silence(CHUNK_S), now=0.46, pi_left_s=0.0)
    assert len(out) == 3, "chunk 1 is in hand: everything held goes, in order"

    # The prior is the measured rate, so a head that reaches a 0.46 s arrival
    # goes at once even though it is shorter than its own 0.64 s chunk.
    gate = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 0.0)
    assert gate.offer(silence(0.50), now=0.0, pi_left_s=0.0), "0.50 s reaches 0.46 s"

    # Brief 675b: a clause's FIRST piece is held on a Pi that will run dry
    # (`test_675b_*`); this is 675's rule, the first-chunk switch off.
    gate = cushion.DryCushion(bytes_per_s=2 * RATE, first_chunk=False, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 0.0)
    assert gate.offer(silence(0.01), now=0.0, pi_left_s=0.2), "not dry: never held"

    off = cushion.DryCushion(bytes_per_s=2 * RATE, enabled=False)
    off.arrived(len(silence(CHUNK_S)), 0.0)
    assert off.offer(silence(0.01), now=0.0, pi_left_s=0.0), "the switch off"
    assert cushion.dry_cushion_enabled({}) is True, "decision 220: on"
    assert cushion.dry_cushion_enabled({"BRAIN_VOICE_DRY_CUSHION": "0"}) is False
