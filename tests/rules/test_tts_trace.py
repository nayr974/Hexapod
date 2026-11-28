"""The per-chunk TTS trace: the knob, the three timestamps, and the row.

Task 19 Part B. Task 15 D.3.3 said the measurement that would separate the
head link from the gateway's failure to produce audio at real time is "a
per-chunk arrival trace under a fixed synthetic reply"; this file is the test
of the instrument that takes it.

What is asserted, and why each one is here:

* **The knob is off by default.** The whole point of an additive trace is that
  the deployed path is unchanged, so the first assertion is that a session
  built with no environment writes exactly the one `turn_marks` row it wrote
  before, allocates no trace, and calls neither engine hook to any effect.
* **The three points.** `t_engine_first_byte_ms` comes from inside the adapter
  (`Qwen3TtsEngine.stream`, and `StubTtsEngine.stream` so this file needs no
  engine), `t_chunk_received_ms` from `VoiceSession._speak`'s loop, and
  `t_sent_to_pi_ms` from after that chunk's 20 ms frames went to `send_bytes`.
  Their order per chunk is the physical order and is asserted as such.
* **The context is per clause, not per process.** One `Qwen3TtsEngine` is
  shared by every socket, so the engine's hook reads a `ContextVar` that
  `_speak` sets in its own task. Two sessions speaking at once must not write
  each other's first byte, and that is exercised with two sessions on one loop.
* **The row.** `event: "tts_trace"`, beside the `turn_marks` row in the same
  `source='gateway'` stream, joined by `run_id` and `socket_id`, with a
  wall-clock `t0_ts` so it joins to the Pi's journal; the totals arithmetic;
  and the cap, so one long reply cannot write an unbounded row.

The socket tests drive the real route through Starlette's `TestClient`, the
same way `tests/contract/test_voice_protocol_v1.py` does, with the same two
stub engines.
"""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig, mount_voice
from brain.gateway_voice.marks import TURN_MARKS_EVENT
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CHUNK_FIELDS,
    TRACE_ENV,
    TRACE_MAX_CHUNKS,
    TRACE_MAX_CHUNKS_ENV,
    TTS_TRACE_EVENT,
    TtsError,
    TtsTrace,
    current_trace,
    note_engine_first_byte,
    note_engine_request,
    trace_enabled,
    trace_max_chunks,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

#: 24 kHz PCM16: one second of audio is this many bytes.
BYTES_PER_SECOND = 24000 * 2


# --------------------------------------------------------------------------
# the harness
# --------------------------------------------------------------------------


def build(*, ledger=None, **config_kwargs):
    """The route, mounted the way `brain/app.py` mounts it, engines stubbed.

    The route builds its own sessions, so the knob a socket picks up is the
    process environment -- which is exactly the knob the deployed brain reads,
    and why these two tests set it with `monkeypatch` rather than a keyword."""
    app = FastAPI()
    config = VoiceConfig(debug_frames=True, **config_kwargs)
    tts = StubTtsEngine()
    mount_voice(
        app,
        config=config,
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        ledger=ledger,
        vad_factory=lambda: None,
    )
    return app, tts


class Rows(list):
    """A ledger sink: one call per row, and a lookup by event."""

    def __call__(self, row) -> None:
        # The store round-trips the payload through JSON, so anything this
        # row holds that JSON cannot carry would be a bug the tests miss.
        self.append(json.loads(json.dumps(dict(row))))

    def of(self, event: str) -> list[dict]:
        return [row for row in self if row.get("event") == event]


class Sends:
    """`send_json` / `send_bytes` for a `VoiceSession` built without a socket."""

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)


def session_for(rows: Rows, *, trace: bool | None = None, tts=None, **kwargs) -> VoiceSession:
    """One `VoiceSession` with no socket: the queue and the engine are real."""
    sends = Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts if tts is not None else StubTtsEngine(),
        ledger=rows,
        trace=trace,
        **kwargs,
    )
    session.sends = sends  # type: ignore[attr-defined]
    return session


async def speak(session: VoiceSession, *clauses: str) -> None:
    """Enqueue the clauses and wait for the queue to drain, as a socket does."""
    for clause in clauses:
        await session.on_tts({"type": "tts", "text": clause, "flush": True})
    for _ in range(4000):
        if not session._speech_pending():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the TTS queue never drained")


# --------------------------------------------------------------------------
# 1. the knob
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("1", True),
        ("true", True),
        ("TRUE", True),
        (" on ", True),
        ("yes", True),
        ("0", False),
        ("", False),
        ("off", False),
        ("no", False),
        ("2", False),
    ],
)
def test_the_knob_reads_the_usual_true_words(value: str, expected: bool) -> None:
    assert trace_enabled({TRACE_ENV: value}) is expected


def test_the_knob_is_off_when_the_environment_says_nothing() -> None:
    assert trace_enabled({}) is False


def test_the_cap_has_a_default_and_a_knob_and_never_goes_below_one() -> None:
    assert trace_max_chunks({}) == TRACE_MAX_CHUNKS
    assert trace_max_chunks({TRACE_MAX_CHUNKS_ENV: "12"}) == 12
    assert trace_max_chunks({TRACE_MAX_CHUNKS_ENV: "0"}) == 1
    assert trace_max_chunks({TRACE_MAX_CHUNKS_ENV: "-5"}) == 1
    assert trace_max_chunks({TRACE_MAX_CHUNKS_ENV: "nonsense"}) == TRACE_MAX_CHUNKS


def test_the_session_reads_the_environment_when_it_is_not_told(monkeypatch) -> None:
    monkeypatch.delenv(TRACE_ENV, raising=False)
    assert session_for(Rows())._trace_on is False
    monkeypatch.setenv(TRACE_ENV, "1")
    assert session_for(Rows())._trace_on is True


@pytest.mark.asyncio
async def test_with_the_knob_off_the_reply_writes_one_row_and_no_trace(monkeypatch) -> None:
    """The deployed path, unchanged: one `turn_marks` row, no trace object."""
    monkeypatch.delenv(TRACE_ENV, raising=False)
    rows = Rows()
    session = session_for(rows)
    await speak(session, "The room is quiet this morning.")
    session._finish_turn("audio_end")
    assert session._trace is None
    assert [row["event"] for row in rows] == [TURN_MARKS_EVENT]
    assert current_trace.get() is None


# --------------------------------------------------------------------------
# 2. the three timestamps
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_trace_row_carries_the_three_points_per_chunk() -> None:
    rows = Rows()
    session = session_for(rows, trace=True)
    await speak(session, "The room is quiet this morning, and the light is grey.")
    session._finish_turn("audio_end")

    marks = rows.of(TURN_MARKS_EVENT)
    traces = rows.of(TTS_TRACE_EVENT)
    assert len(marks) == 1 and len(traces) == 1
    row = traces[0]

    # the join keys, and the wall clock that joins to the Pi's journal
    assert row["socket_id"] == marks[0]["socket_id"] == session.socket_id
    assert row["session_id"] == session.session_id
    assert row["sample_rate"] == 24000
    assert row["t0_ts"].endswith("Z")
    assert row["chunk_fields"] == list(CHUNK_FIELDS)

    # point 1: the engine's first byte, before the first chunk reached the
    # session, and after the request went out
    clause = row["clauses"][0]
    assert clause["t_engine_first_byte_ms"] is not None
    assert clause["t_request_ms"] <= clause["t_engine_first_byte_ms"]
    assert clause["t_engine_first_byte_ms"] <= clause["t_first_chunk_ms"]

    # points 2 and 3: every chunk, received then sent, in index order
    chunks = row["chunks"]
    assert chunks and len(chunks) == row["totals"]["chunks"]
    assert [c[0] for c in chunks] == list(range(len(chunks)))
    for index, nbytes, received, sent in chunks:
        assert nbytes > 0
        assert sent is not None, f"chunk {index} was never sent"
        assert received <= sent
    assert [c[2] for c in chunks] == sorted(c[2] for c in chunks)
    assert row["totals"]["bytes"] == sum(c[1] for c in chunks)


@pytest.mark.asyncio
async def test_the_bytes_traced_are_the_bytes_the_socket_was_given() -> None:
    """The trace's byte count and the `turn_marks` row's `pcm_bytes` are the
    same audio, so the two rows cannot disagree about how much was spoken.

    They are equal only when nothing was appended after the engine: a clause
    ending in a sentence mark gets the contract's 200 ms trailing pause, which
    is the gateway's own zeros, is counted on the clause as `pause_ms`, and is
    deliberately not in the chunk list."""
    rows = Rows()
    session = session_for(rows, trace=True)
    await speak(session, "no trailing mark here")
    session._finish_turn("audio_end")
    trace, marks = rows.of(TTS_TRACE_EVENT)[0], rows.of(TURN_MARKS_EVENT)[0]
    assert trace["clauses"][0]["pause_ms"] == 0
    assert trace["totals"]["bytes"] == marks["pcm_bytes"]

    rows = Rows()
    session = session_for(rows, trace=True)
    await speak(session, "a sentence ends here.")
    session._finish_turn("audio_end")
    trace, marks = rows.of(TTS_TRACE_EVENT)[0], rows.of(TURN_MARKS_EVENT)[0]
    assert trace["clauses"][0]["pause_ms"] == 200
    pause_bytes = int(BYTES_PER_SECOND * 0.2)
    assert marks["pcm_bytes"] == trace["totals"]["bytes"] + pause_bytes


@pytest.mark.asyncio
async def test_every_clause_of_a_reply_is_its_own_engine_request() -> None:
    """One reply, three clauses, three first bytes; the chunk index runs across
    the whole reply because the Pi hears one utterance."""
    rows = Rows()
    session = session_for(rows, trace=True)
    await speak(session, "First clause here.", "Second clause here.", "Third clause here.")
    session._finish_turn("audio_end")
    row = rows.of(TTS_TRACE_EVENT)[0]
    assert [c["index"] for c in row["clauses"]] == [0, 1, 2]
    assert all(c["t_engine_first_byte_ms"] is not None for c in row["clauses"])
    assert row["totals"]["clauses"] == 3
    assert sum(c["chunks"] for c in row["clauses"]) == row["totals"]["chunks"]
    starts = [c["t_request_ms"] for c in row["clauses"]]
    assert starts == sorted(starts)


@pytest.mark.asyncio
async def test_a_backend_failure_is_on_the_clause_and_the_row_is_still_written() -> None:
    rows = Rows()
    engine = StubTtsEngine(fail_after_first=TtsError("boom", status=500))
    session = session_for(rows, trace=True, tts=engine)
    await speak(session, "The engine dies after the first chunk.")
    session._finish_turn("audio_end")
    row = rows.of(TTS_TRACE_EVENT)[0]
    assert row["clauses"][0]["error"] == "boom"
    assert row["totals"]["chunks"] >= 1


# --------------------------------------------------------------------------
# 3. the context, and two sessions at once
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_two_sessions_speaking_at_once_do_not_share_a_trace() -> None:
    """One engine object serves every socket, so the hook has to be scoped to
    the clause's own task. Two sessions speak concurrently and each row holds
    only its own audio."""
    left_rows, right_rows = Rows(), Rows()
    left = session_for(left_rows, trace=True)
    right = session_for(right_rows, trace=True)
    await asyncio.gather(
        speak(left, "The left socket speaks a much longer clause than the other one does."),
        speak(right, "Short."),
    )
    left._finish_turn("audio_end")
    right._finish_turn("audio_end")
    left_row = left_rows.of(TTS_TRACE_EVENT)[0]
    right_row = right_rows.of(TTS_TRACE_EVENT)[0]
    assert left_row["socket_id"] != right_row["socket_id"]
    assert left_row["totals"]["bytes"] > right_row["totals"]["bytes"]
    assert left_row["totals"]["chunks"] == sum(c[1] > 0 for c in left_row["chunks"])
    assert current_trace.get() is None


def test_the_engine_hooks_are_no_ops_with_no_trace_in_context() -> None:
    """The adapter calls both on every request; with the knob off there is no
    trace in the context and neither may raise."""
    assert current_trace.get() is None
    note_engine_request()
    note_engine_first_byte(960)


def test_the_engine_hooks_write_the_trace_that_is_in_context() -> None:
    """And `note_engine_request` re-stamps the request from inside the adapter,
    so `t_request_ms` is the HTTP call and not the queue hand-off before it."""
    trace = TtsTrace(clock=FakeClock([0.0, 0.005, 0.010, 0.030]).tick)
    token = current_trace.set(trace)
    try:
        trace.clause_start("hello")
        assert trace.clauses[0].t_request_ms == 5.0
        note_engine_request()
        note_engine_first_byte(960)
    finally:
        current_trace.reset(token)
    assert trace.clauses[0].t_request_ms == 10.0
    assert trace.clauses[0].t_engine_first_byte_ms == 30.0


# --------------------------------------------------------------------------
# 4. the trace object itself
# --------------------------------------------------------------------------


class FakeClock:
    """A monotonic clock that returns the given seconds, then holds the last."""

    def __init__(self, seconds: list[float]) -> None:
        self.seconds = list(seconds)
        self.last = self.seconds[0] if self.seconds else 0.0

    def tick(self) -> float:
        if self.seconds:
            self.last = self.seconds.pop(0)
        return self.last


def test_the_totals_are_the_arithmetic_the_cells_table_uses() -> None:
    """Two seconds of audio produced in one second of wall: `2.0` audio
    seconds per wall second, `0.5` wall seconds per audio second. Task 17
    C.2's standalone figure is in the second sense (0.7344), task 15's brief
    asks for the first; the row carries both so no reader has to invert."""
    audio_bytes = 2 * BYTES_PER_SECOND
    clock = FakeClock([0.0, 0.0, 0.2, 0.5, 1.0, 1.0, 1.0])
    trace = TtsTrace(clock=clock.tick)
    trace.clause_start("x" * 40)
    trace.engine_first_byte(1)
    mark = trace.chunk_received(audio_bytes)
    trace.chunk_sent(mark)
    trace.clause_end()
    totals = trace.totals()
    assert totals["audio_seconds"] == 2.0
    assert totals["produce_ms"] == 500.0
    assert totals["audio_s_per_wall_s"] == 4.0
    assert totals["wall_s_per_audio_s"] == 0.25
    assert totals["t_engine_first_byte_ms"] == 200.0
    assert totals["chunks"] == 1 and totals["truncated"] is False


def test_past_the_cap_the_counts_stay_exact_and_the_list_stops() -> None:
    trace = TtsTrace(max_chunks=3)
    trace.clause_start("x")
    for _ in range(10):
        trace.chunk_sent(trace.chunk_received(960))
    trace.clause_end()
    totals = trace.totals()
    assert totals["chunks"] == 10
    assert totals["chunks_recorded"] == 3
    assert totals["truncated"] is True
    assert totals["bytes"] == 9600
    assert len(trace.chunks) == 3
    # the reply's last send is still known, which is the point the Pi's own
    # arrival is compared against
    assert totals["t_last_sent_ms"] is not None


def test_an_empty_trace_writes_nothing_that_pretends_to_be_a_measurement() -> None:
    trace = TtsTrace()
    totals = trace.totals()
    assert totals["chunks"] == 0
    assert totals["audio_s_per_wall_s"] is None
    assert totals["produce_ms"] is None


def test_the_row_stamps_t0_on_the_wall_clock() -> None:
    """`t0_ts` is `t0` converted through the (monotonic, wall) pair the caller
    passes, exactly as `marks.build_turn_marks_row` does its anchor."""
    trace = TtsTrace(clock=FakeClock([100.0, 100.0, 100.5]).tick)
    trace.clause_start("hello")
    trace.chunk_sent(trace.chunk_received(960))
    row = trace.row(
        session_id="reachy",
        socket_id="abcd1234",
        run_id="r0123456789ab",
        now_monotonic=102.0,
        now_wall=1_757_000_000.0,
    )
    assert row["event"] == TTS_TRACE_EVENT
    assert row["run_id"] == "r0123456789ab"
    # t0 is two seconds before `now_monotonic`, so `t0_ts` is two seconds
    # before `now_wall`.
    assert row["t0_ts"] == "2025-09-04T15:33:18.000Z"


# --------------------------------------------------------------------------
# 5. through the real socket
# --------------------------------------------------------------------------


def test_over_the_socket_the_trace_row_lands_beside_the_marks_row(monkeypatch) -> None:
    """The route, not the session object: a v1 `tts` request with text is the
    play-only path `bench/19/partB/speak_trace.py` drives the fixed text down,
    and it must produce both rows when the knob is on."""
    monkeypatch.setenv(TRACE_ENV, "1")
    rows = Rows()
    app, _ = build(ledger=rows)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "The room is quiet this morning.", "flush": True})
        seen = []
        while True:
            message = ws.receive()
            if message.get("bytes") is not None:
                seen.append("binary")
                continue
            frame = json.loads(message["text"])
            seen.append(frame["type"])
            if frame["type"] == "audio.end":
                break
    assert "binary" in seen
    for _ in range(200):
        if rows.of(TTS_TRACE_EVENT):
            break
        time.sleep(0.01)
    trace = rows.of(TTS_TRACE_EVENT)
    marks = rows.of(TURN_MARKS_EVENT)
    assert len(trace) == 1 and len(marks) == 1
    assert trace[0]["socket_id"] == marks[0]["socket_id"]
    assert trace[0]["totals"]["chunks"] > 0
    assert all(chunk[3] is not None for chunk in trace[0]["chunks"])


def test_over_the_socket_the_knob_off_writes_only_the_marks_row(monkeypatch) -> None:
    monkeypatch.delenv(TRACE_ENV, raising=False)
    rows = Rows()
    app, _ = build(ledger=rows)
    with TestClient(app) as client, client.websocket_connect("/v1/realtime") as ws:
        ws.send_json({"type": "tts", "text": "The room is quiet this morning.", "flush": True})
        while True:
            message = ws.receive()
            if message.get("bytes") is not None:
                continue
            if json.loads(message["text"])["type"] == "audio.end":
                break
    assert rows.of(TTS_TRACE_EVENT) == []


@pytest.mark.asyncio
async def test_each_clause_on_the_row_says_which_style_it_was_sent_with() -> None:
    """The `instruct` the voice model was asked in, per clause, as `style`;
    null on a clause sent with none."""
    rows = Rows()
    session = session_for(rows, trace=True)
    await session.on_tts({"type": "tts", "text": "Well, that is a surprise.", "flush": True,
                          "instructions": "Speak with gentle surprise."})
    await speak(session, "And the light is grey.")
    session._finish_turn("audio_end")
    (row,) = rows.of(TTS_TRACE_EVENT)
    assert [c.get("style", "absent") for c in row["clauses"]] == [
        "Speak with gentle surprise.", None]


def test_the_style_is_on_the_clause_mark_from_clause_start() -> None:
    trace = TtsTrace(clock=lambda: 0.0)
    trace.clause_start("hello", style="Warmly.")
    trace.clause_start("again")
    assert [c.as_row(24000)["style"] for c in trace.clauses] == ["Warmly.", None]
