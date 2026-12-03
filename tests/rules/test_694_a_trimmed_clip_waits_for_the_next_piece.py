"""Brief 694: a trimmed clip waits for the next piece.

His replies since 11-28 22:08Z: 91 in-clause dries in 63 of 99 replies, real
on the Pi (62 of the 63 show `underruns_speech` > 0), 43 of them between chunk
0 and chunk 1. The head trim (median 320 ms) left chunk 0 a median 0.28 s and
chunk 1 arrived ~540 ms later; the cushion's interval, a mean that bursts
pulled to ~275 ms, released the 0.28 s at once.

(1) A head the trim CUT is released with the next chunk, by rule; an uncut
    first chunk goes at once.
(2) The cushion's interval is the real wait: the slowest recent non-burst gap.
(3) A yielded late_context judgement goes again at clause 0's LAST chunk.

Sequence tests on a real `VoiceSession` with 675's scripted engine and Pi
model (`test_675_a_dry_restarts_on_a_cushion`): what is asserted is the
timeline the listener hears.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway import TextDelta
from brain.gateway_voice import cushion

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    engine_for,
    his_turn,
    store,  # noqa: F401 - the fixture
    web_search_tool,
)
from tests.rules.test_673_the_early_judgement_yields_to_the_voice import (
    PCM,
    Judge,
    judgements_out,
    wired,
)
from tests.rules.test_675_a_dry_restarts_on_a_cushion import (
    CHUNK_S,
    RATE,
    PiModel,
    ScriptedTts,
    make_session,
    silence,
    speak,
    tone,
)

asyncio_test = pytest.mark.asyncio

#: The live mean the pre-694 cushion carried from clause to clause: burst
#: arrivals averaged to ~275 ms, half the real wait (the brief's read).
LIVE_MEAN_S = 0.275


@pytest.fixture(autouse=True)
def _prior():
    cushion.set_last_interval(None)
    yield
    cushion.set_last_interval(None)


def _inside(pi: PiModel, tts: ScriptedTts) -> list[tuple[float, float]]:
    """Dries that start after the first audio and end before the clause's
    last chunk was played: the in-clause ones."""
    return [g for g in pi.gaps() if g[0] < tts.arrivals[-1]]


@asyncio_test
async def test_a_chunk_zero_trimmed_to_280ms_with_chunk_one_at_540ms_plays_with_no_dry(
        monkeypatch):
    """Chunk 0 is 400 ms of engine silence and 240 ms of speech: the trim cuts
    at the rise less its 40 ms pre-roll, so 280 ms are left. Chunk 1 arrives
    540 ms later. With the live mean as the prior, the old cushion let the
    280 ms go at once and the Pi ran dry for 260 ms before chunk 1. Now it
    waits for chunk 1 and the clause plays through."""
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    cushion.set_last_interval(LIVE_MEAN_S)
    script = [
        (0.00, silence(0.40) + tone(0.24)),
        (0.54, tone(CHUNK_S)),
        (1.08, tone(CHUNK_S)),
        (1.62, tone(CHUNK_S)),
    ]
    tts, pi = ScriptedTts(script), PiModel()
    session = make_session(tts, pi)
    try:
        await speak(session, pi, "Hey there.")
    finally:
        await session.aclose()
    first_s = pi.frames[0][1] / (2.0 * RATE)
    early = sum(n for at, n in pi.frames if at < tts.arrivals[1] - 0.005) / (2.0 * RATE)
    assert early == 0.0, (
        f"{early:.3f} s of the trimmed head went out before chunk 1 was in hand "
        f"(first piece {first_s:.3f} s)")
    gaps = _inside(pi, tts)
    assert not gaps, (
        "the Pi ran dry inside the clause: "
        f"{[(round(s - pi.started(), 3), round(d, 3)) for s, d in gaps]}")


@asyncio_test
async def test_an_untrimmed_chunk_zero_goes_at_once(monkeypatch):
    """A chunk 0 that opens on speech is not cut, so nothing waits for the
    next: it goes the moment it arrives, even after a slow previous clause
    (0.9 s per chunk), where 675b's estimate held it for chunk 1."""
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM", "1")
    monkeypatch.setenv("BRAIN_CLAUSE_TRIM_HEAD", "1")
    cushion.set_last_interval(0.9)
    script = [(0.00, tone(CHUNK_S)), (0.60, tone(CHUNK_S))]
    tts, pi = ScriptedTts(script), PiModel()
    session = make_session(tts, pi)
    try:
        await speak(session, pi, "Hey there.")
    finally:
        await session.aclose()
    sent = sum(n for at, n in pi.frames if at < tts.arrivals[0] + 0.05) / (2.0 * RATE)
    assert sent == pytest.approx(CHUNK_S, abs=0.001), (
        f"only {sent:.3f} s went out within 50 ms of chunk 0's arrival")


def test_arrivals_100_100_540_540_give_an_interval_of_540() -> None:
    """Gaps of 100, 100, 540 and 540 ms between 640 ms chunks: the two short
    ones are a burst (a chunk made in under half its length was buffered),
    so the interval is the real wait, 540 ms -- not the 320 ms mean."""
    gate = cushion.DryCushion(bytes_per_s=2 * RATE)
    size = len(silence(CHUNK_S))
    for at in (0.0, 0.10, 0.20, 0.74, 1.28):
        gate.arrived(size, at)
    assert gate.interval() == pytest.approx(0.54)
    assert gate.need_s(1.28) == pytest.approx(0.54)
    gate.close()
    assert cushion.last_interval() == pytest.approx(0.54), "the next clause's prior"

    # Two real gaps, 400 and 540 ms: the SLOWEST, never their 470 ms mean.
    slow = cushion.DryCushion(bytes_per_s=2 * RATE)
    for at in (0.0, 0.40, 0.94):
        slow.arrived(size, at)
    assert slow.interval() == pytest.approx(0.54)

    # With no non-burst gap yet: the previous clause's figure, else the chunk.
    fresh = cushion.DryCushion(bytes_per_s=2 * RATE)
    fresh.arrived(size, 5.0)
    fresh.arrived(size, 5.05)
    assert fresh.interval() == pytest.approx(0.54)
    cushion.set_last_interval(None)
    assert fresh.interval() == pytest.approx(CHUNK_S)


def test_a_cut_head_is_held_until_the_next_arrival_by_rule() -> None:
    """The arithmetic of (1): held on a Pi with plenty in hand too (a rule,
    not an estimate); released whole, in order, with the next chunk; and a
    clause that ends first releases it at its end."""
    gate = cushion.DryCushion(bytes_per_s=2 * RATE)
    gate.arrived(len(silence(CHUNK_S)), 0.0)
    gate.hold_for_next()
    assert gate.offer(silence(0.28), now=0.0, pi_left_s=2.0) == []
    gate.arrived(len(silence(CHUNK_S)), 0.54)
    out = gate.offer(silence(CHUNK_S), now=0.54, pi_left_s=1.5)
    assert [len(p) for p in out] == [len(silence(0.28)), len(silence(CHUNK_S))]
    assert gate.last_hold == (0.0, pytest.approx(0.54))

    ended = cushion.DryCushion(bytes_per_s=2 * RATE)
    ended.arrived(len(silence(CHUNK_S)), 0.0)
    ended.hold_for_next()
    assert ended.offer(silence(0.28), now=0.0, pi_left_s=0.0) == []
    assert [len(p) for p in ended.flush(0.01)] == [len(silence(0.28))]

    off = cushion.DryCushion(bytes_per_s=2 * RATE, wait_next=False)
    off.arrived(len(silence(CHUNK_S)), 0.0)
    off.hold_for_next()
    assert off.offer(silence(0.70), now=0.0, pi_left_s=0.0), "the switch off: 675b"
    assert cushion.trim_waits_enabled({}) is True, "decision 220: on"
    assert cushion.trim_waits_enabled({cushion.TRIM_WAITS_ENV: "0"}) is False


@asyncio_test
async def test_a_yielded_late_context_is_reissued_at_clause_zeros_last_chunk(
        store):  # noqa: F811
    """Clause 0 gives its first byte, then a second chunk, then ends. The
    yielded judgement does not go again at the first byte (it would share
    gx10-2's GPU with the rest of clause 0); it goes at the last chunk."""
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)

    first, last = asyncio.Event(), asyncio.Event()
    seen: list[int] = []

    async def clause_zero():
        yield PCM
        seen.append(judge.calls)
        await last.wait()
        yield PCM

    async def drain() -> None:
        async for _ in hub.around(clause_zero(), run_id="r694"):
            first.set()

    speaking = asyncio.ensure_future(drain())
    await asyncio.wait_for(first.wait(), 5)
    for _ in range(50):
        await asyncio.sleep(0)
    assert judge.calls == 1, "re-issued at the first byte, beside clause 0's synthesis"
    last.set()
    await speaking
    await asyncio.wait_for(judge.reissued.wait(), 5)
    await judgements_out(engine)
    assert judge.calls == 2, "re-issued exactly once, at the last chunk"
    assert hub.counts["reissued"] == 1


@asyncio_test
async def test_the_last_chunk_switch_off_is_673s_first_byte(store, monkeypatch):  # noqa: F811
    from brain.gateway_voice import tier_b_yield

    monkeypatch.setenv(tier_b_yield.LAST_ENV, "0")
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    last = asyncio.Event()

    async def clause_zero():
        yield PCM
        await last.wait()
        yield PCM

    speaking = asyncio.ensure_future(_drain(hub.around(clause_zero())))
    await asyncio.wait_for(judge.reissued.wait(), 5)
    assert not last.is_set(), "went again at the first byte"
    last.set()
    await speaking
    await judgements_out(engine)
    assert tier_b_yield.last_enabled({}) is True, "decision 220: on"


async def _drain(stream) -> None:
    async for _ in stream:
        pass


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
