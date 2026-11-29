"""Brief 675b: the second sentence is ready when the first ends.

The replies since 08:05Z on 11-28: in tagged replies the c0->c1 send gap ran
583-1366 ms (median ~1080), the Pi was dry at the hand-over on 8 of 10 and dry
again mid-c1 on 8 of 10; every untrimmed clause 1+ carried ~400-560 ms of
engine silence at its head; and the dry cushion (675) held c1 for <= 30 ms,
because it released a clause's first 640 ms chunk at once.

(1) THE CONTINUATION ALWAYS STARTS AT THE CUT. Every clause 0, a long one too,
    starts request 2 at its cut (`hold_release` `at_cut`); a barge-in during
    it still records exactly the words spoken.
(2) EVERY CLAUSE'S HEAD IS TRIMMED by 662d's bed rule, with the same refusals
    and bound. The September heads over 990 ms (all on later clauses) are
    inside the bound; one past it is sent whole.
(3) THE CUSHION HOLDS A CLAUSE'S FIRST CHUNK when the Pi is dry, or will be
    before the next chunk can arrive, at the previous clause's rate. A Pi
    with enough in hand is never held from.
(5) Every hold and every predicted dry is logged, per event, on the clause's
    trace row (`cushion`: `[kind, t_ms, ms]`).
"""

from __future__ import annotations

import asyncio
import math
import time
from array import array

import pytest
from brain.context.emotion_tags import spoken_len
from brain.context.history import said_line
from brain.gateway_voice import StubSttEngine, VoiceConfig, cushion
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_HEAD_MAX_MS,
    CLAUSE_TRIM_PREROLL_MS,
    TTS_TRACE_EVENT,
    clause_trim_head_all_enabled,
)
from brain.mind_loop.speech_outcome import SPOKEN_CHARS_KEY, SpeechOutcomeRecorder
from brain.store import Store
from brain.turn import ManualClock, PacingConfig, Turn
from brain.turn.pacing import HOLD_RELEASE_AT_CUT, HOLD_RELEASE_SHORT_CLAUSE

from tests.rules.test_675_a_short_opener_does_not_starve import (
    ParkingGateway,
    _engine,
    _stamp,
    _turn_id,
)
from tests.rules.test_decode_pacing import (
    OPENING,
    BurstGateway,
    _pacing_rows,
    abort_point,
    hold,
    settle,
)

asyncio_test = pytest.mark.asyncio

RATE = 24000
CHUNK_S = 0.64


# --------------------------------------------------------------------------
# (1) every clause 0 starts request 2 at the cut
# --------------------------------------------------------------------------

#: A clause 0 of 49 spoken characters: 675 held request 2 for its first audio.
LONG_REPLY = OPENING + "That is the second sentence, and it goes on for a while."
LONG_ABORTED = abort_point(LONG_REPLY)
LONG_REST = LONG_REPLY[len(LONG_ABORTED):]
LONG_CLAUSE = "Sure, I can absolutely take care of all of that,"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def test_every_clause_zero_continues_at_the_cut_by_default() -> None:
    cfg = hold(continue_every_clause=True)
    assert cfg.continues_at_cut(4) and cfg.continues_at_cut(49) and cfg.continues_at_cut(70)
    assert cfg.short_first_clause(21) and not cfg.short_first_clause(22)
    assert PacingConfig(mode="first_clause_hold").continue_every_clause is True, (
        "decision 220: lands ON"
    )
    env = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold"})
    assert env.continue_every_clause is True and env.continues_at_cut(49)
    off = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold",
                                 "BRAIN_FIRST_CLAUSE_CONTINUE_EVERY": "0"})
    assert off.continue_every_clause is False
    assert off.continues_at_cut(21) and not off.continues_at_cut(22), "675's rule exactly"
    assert not hold(continue_every_clause=True,
                    early_continuation=False).continues_at_cut(4), "675's switch still rules"
    assert not PacingConfig(mode="paced").continues_at_cut(49), "hold mode only"


@asyncio_test
async def test_a_long_clause_zero_starts_request_two_at_the_cut(store, clock):
    """49 spoken characters: 675 held request 2 until its first audio. Now
    request 2 leaves at the cut, before clause 0 has sent a frame."""
    gateway = BurstGateway([(LONG_REPLY, 40), (LONG_REST, 40)], prompt=1000)
    engine, sink, voice = _engine(store, gateway, clock, continue_every_clause=True)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert voice.requested[:1] == [LONG_CLAUSE]
    assert voice.progress.first_audio_sent is False, "clause 0's audio is not out"
    assert gateway.opened == 2, "request 2 left at the cut"
    assert gateway.prefixes() == [None, LONG_ABORTED]
    assert sink.reply() == LONG_ABORTED + LONG_REST, "one reply, in order"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == HOLD_RELEASE_AT_CUT
    assert row["hold_s"] == 0.0
    assert row["first_clause_spoken_chars"] == spoken_len(LONG_CLAUSE, head=True)


@asyncio_test
async def test_a_short_clause_zero_still_says_short_clause(store, clock):
    reply = "Hey. That is a much longer second sentence, and it keeps on going."
    aborted = abort_point(reply)
    gateway = BurstGateway([(reply, 40), (reply[len(aborted):], 40)], prompt=1000)
    engine, _sink, _voice = _engine(store, gateway, clock, continue_every_clause=True)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 2
    assert _pacing_rows(store)[-1]["hold_release"] == HOLD_RELEASE_SHORT_CLAUSE


@asyncio_test
async def test_a_barge_during_a_long_clause_zero_records_exactly_the_words_spoken(
        store, clock):
    """Request 2 is running (it left at a 49-character cut) and has written
    part of the next sentence; clause 0 alone was played. The line his next
    turn sees is clause 0 and nothing the voice never said."""
    partial = LONG_REST[:30]
    gateway = ParkingGateway(LONG_REPLY, partial)
    engine, _sink, voice = _engine(store, gateway, clock, continue_every_clause=True)
    recorder = SpeechOutcomeRecorder(store)
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "request 2 is running before clause 0 is audible"
    observer = type("Observer", (), {"progress": voice.progress, "run_id": run_id})()
    voice.audio()
    recorder.note_audio(observer, True, "audio.start", run_id=run_id)
    voice.spoken(LONG_CLAUSE)
    assert voice.progress.emitted_chars > voice.progress.spoken_chars

    recorder.note_audio(observer, False, "barge_in", run_id=run_id, spoken_ms=2400)
    assert await engine.abort("reachy", run_id, reason="barge_in", drop_queued=True)
    await settle(engine)
    recorder.apply_pending(run_id, _turn_id(store, run_id), store=store)

    row = store.query("turns", where={"run_id": run_id, "role": "assistant"})[-1]
    assert row["text"] == LONG_ABORTED + partial, "the turn keeps what was written"
    assert row["speech_outcome"] == "cut"
    stamp = _stamp(store, run_id)
    assert stamp[SPOKEN_CHARS_KEY] == spoken_len(LONG_CLAUSE)
    assert said_line(row, stamp[SPOKEN_CHARS_KEY]) == LONG_CLAUSE, "exactly the words spoken"


# --------------------------------------------------------------------------
# the voice session harness: a scripted engine per clause, a modelled Pi
# --------------------------------------------------------------------------


def samples(seconds: float) -> int:
    return int(round(RATE * seconds))


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * samples(seconds)


def tone(seconds: float, level: float = 0.3) -> bytes:
    amp = int(32767 * level)
    return array("h", (int(amp * math.sin(2 * math.pi * 220 * i / RATE))
                       for i in range(samples(seconds)))).tobytes()


class ClauseScriptedTts:
    """Clause k's chunks, each at `(seconds after ITS request, pcm)`."""

    sample_rate = RATE

    def __init__(self, scripts: list[list[tuple[float, bytes]]]) -> None:
        self.scripts = list(scripts)
        self.arrivals: list[list[float]] = []

    async def health(self):
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        script = self.scripts[len(self.arrivals)]
        mine: list[float] = []
        self.arrivals.append(mine)
        start = time.monotonic()
        for at, pcm in script:
            wait = start + at - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            mine.append(time.monotonic())
            yield pcm

    async def aclose(self) -> None:
        return None


class PiModel:
    """The Pi's speaker, from the frames as they were handed over."""

    def __init__(self) -> None:
        self.frames: list[tuple[float, bytes]] = []
        self.json: list[dict] = []

    async def on_json(self, frame) -> None:
        self.json.append(frame)

    async def on_bytes(self, data: bytes) -> None:
        self.frames.append((time.monotonic(), bytes(data)))

    def gaps(self, *, min_s: float = 0.010) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        end: float | None = None
        for at, data in self.frames:
            if end is not None and at > end + min_s:
                out.append((end, at - end))
            end = max(end if end is not None else at, at) + len(data) / float(2 * RATE)
        return out

    def sent_between(self, start: float, stop: float) -> float:
        return sum(len(d) for at, d in self.frames if start <= at < stop) / (2.0 * RATE)


def make_session(tts, pi: PiModel, rows: list) -> VoiceSession:
    session = VoiceSession(
        send_json=pi.on_json, send_bytes=pi.on_bytes, config=VoiceConfig(),
        stt_engine=StubSttEngine(), tts_engine=tts, ledger=rows.append,
        session_id="test675b", trace=True,
    )
    session.driven = True
    return session


async def speak(session: VoiceSession, pi: PiModel, text: str) -> None:
    session._turn_run_id = "r675b"
    session._driven_done = False
    await session._on_delta(text)
    await session._on_terminal("final")
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        await asyncio.sleep(0.005)
        if any(f.get("type") == "audio.end" for f in pi.json) and not session._speech_pending():
            session._finish_turn("audio_end")
            return
    raise AssertionError("the reply never drained")


def clause_rows(rows: list) -> list[dict]:
    traces = [r for r in rows if isinstance(r, dict) and r.get("event") == TTS_TRACE_EVENT]
    assert traces, "the trace row was written"
    return traces[-1]["clauses"]


@pytest.fixture(autouse=True)
def _no_prior():
    cushion.set_last_interval(None)
    yield
    cushion.set_last_interval(None)


TWO_CLAUSES = "Okay then, here we go now, my friend. And here is the second sentence of it."


def chunked(pcm: bytes, step_s: float, first_at: float, every: float):
    size = samples(CHUNK_S) * 2
    return [(first_at + i * every, pcm[o:o + size])
            for i, o in enumerate(range(0, len(pcm), size))]


# --------------------------------------------------------------------------
# (2) clause 1's head is trimmed by the bed rule, inside the bound
# --------------------------------------------------------------------------


async def _clause_one_head(monkeypatch, head_s: float, **env) -> dict:
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    monkeypatch.setenv("BRAIN_VOICE_DRY_CUSHION", "0")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    zero = [(0.0, silence(0.03) + tone(0.61))]
    one = chunked(silence(head_s) + tone(0.9), CHUNK_S, 0.0, 0.0)
    tts, pi, rows = ClauseScriptedTts([zero, one]), PiModel(), []
    session = make_session(tts, pi, rows)
    try:
        await speak(session, pi, TWO_CLAUSES)
    finally:
        await session.aclose()
    clauses = clause_rows(rows)
    assert [c["index"] for c in clauses] == [0, 1]
    return clauses[1]


@asyncio_test
async def test_clause_ones_engine_silence_is_trimmed_by_the_bed_rule(monkeypatch):
    """The live shape: ~450 ms of engine silence ahead of clause 1's speech.
    Cut at the rise less the pre-roll, as clause 0 already was."""
    assert clause_trim_head_all_enabled({}) is True, "decision 220: lands ON"
    row = await _clause_one_head(monkeypatch, 0.45)
    assert row["head_trim_ms"] == pytest.approx(450 - CLAUSE_TRIM_PREROLL_MS, abs=10)
    assert row["head_trim_bounded"] is False


@asyncio_test
@pytest.mark.parametrize("head_ms", [1010, 1100])
async def test_the_september_heads_over_990ms_are_inside_the_bound(monkeypatch, head_ms):
    """tts_trace 560695 (clauses 2, 5, 6: 1,000-1,010 ms) and 569489 (clause
    1: 1,100 ms): later clauses, all under `CLAUSE_TRIM_HEAD_MAX_MS`, so the
    hold on them is bounded and they are cut at their onset."""
    assert head_ms < CLAUSE_TRIM_HEAD_MAX_MS
    row = await _clause_one_head(monkeypatch, head_ms / 1000.0)
    assert row["head_trim_ms"] == pytest.approx(head_ms - CLAUSE_TRIM_PREROLL_MS, abs=10)
    assert row["head_trim_bounded"] is False


@asyncio_test
async def test_a_clause_one_head_past_the_bound_is_sent_whole(monkeypatch):
    row = await _clause_one_head(monkeypatch, (CLAUSE_TRIM_HEAD_MAX_MS + 150) / 1000.0)
    assert row["head_trim_bounded"] is True
    assert row["head_trim_ms"] == 0.0, "the bound is a bound on the hold, never a cut"


@asyncio_test
async def test_the_switch_off_is_clause_zero_only(monkeypatch):
    row = await _clause_one_head(monkeypatch, 0.45, BRAIN_CLAUSE_TRIM_HEAD_ALL="0")
    assert row["head_trim_ms"] == 0.0


# --------------------------------------------------------------------------
# (3) the cushion holds a clause's first chunk; (5) holds and dries logged
# --------------------------------------------------------------------------


def test_a_first_chunk_is_held_on_a_pi_that_will_run_dry_before_the_next() -> None:
    """The arithmetic. Previous clause's rate: 0.9 s per chunk (the engine
    under a second-tier call). The Pi has 0.1 s left; clause 1's 640 ms first
    chunk would run out 0.16 s before chunk 1: held, and released with it. A
    Pi with 0.5 s in hand reaches chunk 1: sent at once. Mid-clause, a Pi
    still playing is never held from (675's rule)."""
    cushion.set_last_interval(0.9)
    gate = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 10.0)
    assert gate.offer(silence(CHUNK_S), now=10.0, pi_left_s=0.1) == [], "will be dry: held"
    gate.arrived(len(silence(CHUNK_S)), 10.9)
    assert len(gate.offer(silence(CHUNK_S), now=10.9, pi_left_s=0.0)) == 2
    kinds = [e[0] for e in gate.events]
    assert kinds == [cushion.CUSHION_DRY, cushion.CUSHION_HOLD]
    dry, held = gate.events
    assert dry[1] == pytest.approx(10.0 + 0.1 + CHUNK_S) and dry[2] == pytest.approx(0.16)
    assert held[1] == pytest.approx(10.0) and held[2] == pytest.approx(0.9)
    assert gate.rows(9.0) == [["dry", 1740.0, 160.0], ["hold", 1000.0, 900.0]]

    gate = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 10.0)
    assert gate.offer(silence(CHUNK_S), now=10.0, pi_left_s=0.5), "enough in hand: sent"
    assert gate.events == [], "nothing held, nothing predicted"

    gate = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    gate.arrived(len(silence(CHUNK_S)), 10.0)
    assert gate.offer(silence(CHUNK_S), now=10.0, pi_left_s=0.5)
    gate.arrived(len(silence(CHUNK_S)), 10.9)
    assert gate.offer(silence(0.1), now=10.9, pi_left_s=0.05), "mid-clause: never held"
    assert [e[0] for e in gate.events] == [cushion.CUSHION_DRY], "but the dry is logged"

    off = cushion.DryCushion(bytes_per_s=2 * RATE, first_chunk=False, wait_next=False)
    off.arrived(len(silence(CHUNK_S)), 10.0)
    assert off.offer(silence(CHUNK_S), now=10.0, pi_left_s=0.1), "675's rule exactly"
    assert cushion.first_chunk_enabled({}) is True, "decision 220: on"
    assert cushion.first_chunk_enabled({"BRAIN_VOICE_CUSHION_FIRST_CHUNK": "0"}) is False


#: Clause 0: two 640 ms chunks 0.46 s apart (the engine's ~1.4x; that rate is
#: the prior clause 1 is judged by).
CLAUSE_ZERO = [(0.0, tone(CHUNK_S)), (0.46, tone(CHUNK_S))]


def _clause_one(first_at: float) -> list[tuple[float, bytes]]:
    """The live shape of clause 1: ~450 ms of engine silence and 190 ms of
    speech in chunk 0, then chunks at the same 0.46 s."""
    return [
        (first_at, silence(0.45) + tone(0.19)),
        (first_at + 0.46, tone(CHUNK_S)),
        (first_at + 0.92, tone(CHUNK_S)),
    ]


async def _two_clause_reply(monkeypatch, clause_one):
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    tts, pi, rows = ClauseScriptedTts([CLAUSE_ZERO, clause_one]), PiModel(), []
    session = make_session(tts, pi, rows)
    try:
        await speak(session, pi, TWO_CLAUSES)
    finally:
        await session.aclose()
    return tts, pi, clause_rows(rows)


@asyncio_test
async def test_a_dry_pi_holds_clause_ones_first_chunk_until_the_next_is_reachable(
        monkeypatch):
    """Clause 0 (1.28 s and its pause) has played out when clause 1's first
    chunk arrives 1.2 s after its request. Its trimmed ~230 ms does not reach
    chunk 1: it is held, the two go together, and the Pi -- dry once, at the
    hand-over -- is not dry again inside clause 1. Pre-675b the untrimmed
    640 ms chunk went at once and played 450 ms of engine silence first."""
    tts, pi, clauses = await _two_clause_reply(monkeypatch, _clause_one(1.2))
    one = tts.arrivals[1]
    assert pi.sent_between(one[0] - 0.002, one[1] - 0.005) == 0.0, (
        "clause 1's first chunk was released before chunk 1 was reachable"
    )
    inside = [g for g in pi.gaps() if one[0] < g[0] < one[-1]]
    assert not inside, f"the Pi ran dry inside clause 1: {inside}"
    events = clauses[1]["cushion"]
    assert [e[0] for e in events][:2] == ["dry", "hold"], events
    hold_ms = events[1][2]
    assert hold_ms == pytest.approx((one[1] - one[0]) * 1000.0, abs=40), events


@asyncio_test
async def test_a_pi_with_enough_in_hand_plays_through_the_hand_over(monkeypatch):
    """Clause 1's first chunk arrives 0.05 s after its request, with most of
    clause 0 still to play. Brief 694 (1): its head was CUT, so what is left
    waits for chunk 1 by rule -- and costs the listener nothing, because the
    Pi still has clause 0 and its pause in hand: no gap anywhere."""
    tts, pi, clauses = await _two_clause_reply(monkeypatch, _clause_one(0.05))
    one = tts.arrivals[1]
    assert pi.sent_between(one[0] - 0.002, one[1] - 0.005) == 0.0, "waits for chunk 1"
    assert pi.sent_between(one[1] - 0.002, one[1] + 0.03) > 0.1, "goes with chunk 1"
    assert pi.gaps() == [], f"the Pi ran dry: {pi.gaps()}"
