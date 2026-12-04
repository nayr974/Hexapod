"""Brief 679, as ruled: the hand-over is measured, not modelled.

Ryan (679): "a pause between the first and second sentances sounds natural
and it's fine" -- so where clauses are cut is unchanged, and what lands is the
record 680's after-read reads:

(3) Every clause boundary is a `handovers` row on the trace with both clause
    indexes: `boundary` (the pause the Pi actually had, 0 when it still had
    audio), `dry` for a dry INSIDE a clause (a distinct kind: a mid-word
    dropout is not the pause between sentences), `hold` for the cushion's
    hold of a clause's first piece.
(2) Clause 1's row carries request 2's first delta and its first spoken
    character (`t_first_delta_ms`, `t_first_word_ms`): the tag's cost.
"""

from __future__ import annotations

import asyncio
import gc
import time

import pytest
from brain.gateway_voice import cushion
from brain.gateway_voice.tts import TTS_TRACE_EVENT

from tests.rules.test_675b_the_second_sentence_is_ready import (
    CLAUSE_ZERO as CLAUSE_ZERO_675B,
)
from tests.rules.test_675b_the_second_sentence_is_ready import (
    TWO_CLAUSES,
    ClauseScriptedTts,
    PiModel,
    _clause_one,
    make_session,
    speak,
    tone,
)

asyncio_test = pytest.mark.asyncio

CLAUSE_ZERO = "Sure thing, Ryan."
TAG = "[EMOTION:happy] "
TEN = "I looked at the shelf by the window this morning"
TWENTY = ("and the little plant you moved there last week is finally "
          "putting out two new leaves that look much greener than before.")
#: Thirty words, a comma after the first ten.
SECOND = f"{TEN}, {TWENTY}"
WORD_S = 0.06  # Tier A's ~47 ms a token, a word at a time


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "0")
    cushion.set_last_interval(None)
    yield
    cushion.set_last_interval(None)


@pytest.fixture(autouse=True)
def _no_collection_pause_inside_a_burst():
    """rcpt8: these arms read the Pi model's WALL-CLOCK gaps to 20 ms, and a
    clause's frames are handed over in one synchronous burst. A collection
    pause inside that burst splits it, and on a Pi that has just restarted
    from dry the split is a gap the gateway never made: 2026-12-04's
    test-orders seed 1904648001 put this file 811th, and its red was a second
    gap 80 ms into clause 1's one 1.0 s chunk (`assert 2 == 1`), where gen2
    collections over that heap measured up to 260 ms. Collected first, then
    off for the arm, so no order can put a pause in the burst."""
    was = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        yield
    finally:
        if was:
            gc.enable()


def _pieces() -> list[str]:
    words = SECOND.split(" ")
    return [CLAUSE_ZERO + " ", TAG] + [w + " " for w in words[:-1]] + [words[-1]]


def _scripts(c0_s: float, one: list | None = None) -> list:
    return [[(0.05, tone(c0_s))], one or [(0.05, tone(1.0))]]


async def _reply(c0_s: float, one: list | None = None):
    tts, pi, rows = ClauseScriptedTts(_scripts(c0_s, one)), PiModel(), []
    session = make_session(tts, pi, rows)
    session._turn_run_id = "r679"
    session._driven_done = False
    try:
        for piece in _pieces():
            await session._on_delta(piece)
            await asyncio.sleep(WORD_S)
        await session._on_terminal("final")
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            await asyncio.sleep(0.005)
            if any(f.get("type") == "audio.end" for f in pi.json) and not session._speech_pending():
                session._finish_turn("audio_end")
                break
        else:
            raise AssertionError("the reply never drained")
        return tts, pi, rows
    finally:
        await session.aclose()


def _trace(rows: list) -> dict:
    traces = [r for r in rows if isinstance(r, dict) and r.get("event") == TTS_TRACE_EVENT]
    assert traces, "the trace row was written"
    return traces[-1]


def _kinds(trace: dict) -> list[list]:
    return [r[:3] for r in trace["handovers"]]


@asyncio_test
async def test_a_boundary_with_audio_in_hand_is_a_boundary_row_of_zero():
    """A 4 s clause 0 covers the whole second sentence: one boundary row,
    `ms` 0, and nothing else. The clauses are cut where they always were."""
    _tts, pi, rows = await _reply(4.0)
    trace = _trace(rows)
    assert trace["handover_fields"] == ["from", "to", "kind", "t_ms", "ms"]
    assert [c["chars"] for c in trace["clauses"]] == [len(CLAUSE_ZERO), len(SECOND)]
    assert _kinds(trace) == [[0, 1, "boundary"]], trace["handovers"]
    assert trace["handovers"][0][4] == 0.0
    assert not pi.gaps(min_s=0.02)


@asyncio_test
async def test_the_pause_at_the_hand_over_is_measured_where_it_happens():
    """A 1.0 s clause 0 is over before thirty words are written: the Pi waits
    at the boundary. One `boundary` row: `t` when it ran out of clause 0 and
    its pause, `ms` the wait the Pi model sees, to 30 ms."""
    tts, pi, rows = await _reply(1.0)
    trace = _trace(rows)
    (row,) = [r for r in trace["handovers"] if r[2] == "boundary"]
    assert row[:2] == [0, 1]
    gaps = pi.gaps(min_s=0.02)
    assert len(gaps) == 1, gaps
    assert row[4] > 300.0
    assert row[4] == pytest.approx(gaps[0][1] * 1000.0, abs=30), (row, gaps)
    # The wait ends when clause 1's first piece leaves: its engine chunk.
    t0 = tts.arrivals[0][0] - trace["clauses"][0]["t_first_chunk_ms"] / 1000.0
    assert row[3] + row[4] == pytest.approx((tts.arrivals[1][0] - t0) * 1000.0, abs=30)
    assert [r for r in trace["handovers"] if r[2] == "dry"] == []


@asyncio_test
async def test_a_dry_inside_a_clause_is_its_own_kind(monkeypatch):
    """Clause 1's second chunk arrives 1.2 s after a 0.3 s first one: the Pi
    runs dry mid-clause. That is `[1, 1, "dry", t, ms]`, a kind of its own,
    beside the boundary's pause before it."""
    monkeypatch.setenv("BRAIN_VOICE_DRY_CUSHION", "0")
    one = [(0.05, tone(0.3)), (1.25, tone(0.5))]
    _tts, pi, rows = await _reply(1.0, one)
    trace = _trace(rows)
    assert _kinds(trace) == [[0, 1, "boundary"], [1, 1, "dry"]], trace["handovers"]
    boundary, dry = trace["handovers"]
    gaps = pi.gaps(min_s=0.02)
    assert len(gaps) == 2, gaps
    assert boundary[4] == pytest.approx(gaps[0][1] * 1000.0, abs=30), (boundary, gaps)
    assert dry[4] == pytest.approx(gaps[1][1] * 1000.0, abs=30), (dry, gaps)


@asyncio_test
async def test_the_cushions_hold_of_a_first_piece_is_a_hold_row(monkeypatch):
    """675b's dry-Pi shape: clause 1's first chunk is held until chunk 1 is
    reachable. The row names the boundary, and lasts as long as the hold."""
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    tts = ClauseScriptedTts([CLAUSE_ZERO_675B, _clause_one(1.2)])
    pi, rows = PiModel(), []
    session = make_session(tts, pi, rows)
    try:
        await speak(session, pi, TWO_CLAUSES)
    finally:
        await session.aclose()
    trace = _trace(rows)
    one = tts.arrivals[1]
    holds = [r for r in trace["handovers"] if r[2] == "hold"]
    assert [r[:3] for r in holds] == [[0, 1, "hold"]], trace["handovers"]
    assert holds[0][4] == pytest.approx((one[1] - one[0]) * 1000.0, abs=40)
    cushion_holds = [e for e in trace["clauses"][1]["cushion"] if e[0] == "hold"]
    assert holds[0][3:] == pytest.approx(cushion_holds[0][1:], abs=1.0), "the same hold"
    assert [r[:3] for r in trace["handovers"] if r[2] != "hold"] == [[0, 1, "boundary"]]


@asyncio_test
async def test_clause_one_carries_request_twos_first_delta_and_first_word():
    """The first delta after clause 0's cut is the tag; the next delivers
    clause 1's first word, one delta (60 ms) later. Every other clause:
    `None`."""
    _tts, _pi, rows = await _reply(4.0)
    clauses = _trace(rows)["clauses"]
    one = clauses[1]
    gap = one["t_first_word_ms"] - one["t_first_delta_ms"]
    assert gap == pytest.approx(1000.0 * WORD_S, abs=40), one
    assert clauses[0]["t_first_delta_ms"] is None and clauses[0]["t_first_word_ms"] is None
