"""BRIEF 910: the memory lookup on his words runs at his pause, and the
commit reuses it when his words have not changed.

901's tally: a kept speculation reaches first token in 358-781 ms against
about 1,300, but only 2 of 19 were kept. The lookup that changed the tail is
the COMMIT's own on his final words (`LateContext.start`'s warm leg), started
after the commit and landing 34-374 ms later, so the commit's tail held a
memory the pause's never could. Now the pause makes that same lookup (the
same `_legs_look`, the same query) on his words so far, and the speculation
starts when it lands, with its result in its tail; at the commit, his words
the same and no other reading from the second listen, that result is the
turn's and no second lookup is made. Words changed or another reading: the
commit looks up afresh and the speculation is discarded, as before.

Each test was seen RED on d72e71814 (no lookup at the pause).
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.turn import late_context as lc

from tests.rules.test_672_the_reply_starts_while_it_waits import SESSION, WORDS, his, sent
from tests.rules.test_672_the_reply_starts_while_it_waits import (
    store as store,  # noqa: F401 - the fixture
)
from tests.rules.test_901_the_pause_carries_the_warm_tail import (
    LATER,
    REMEMBERED,
    Gateway,
    commit_row,
    engine_for,
    tail_of,
)

pytestmark = pytest.mark.asyncio

#: His words at a pause he then talks on from.
SO_FAR = "What is the tallest mountain"
#: The lookup's own time on the timing test's double.
LOOKUP_S = 0.2


class Legs:
    """`LateContext.memory_legs`: every lookup asked, its words, and a result
    by the words it was asked on."""

    def __init__(self, delay_s: float = 0.0) -> None:
        self.asked: list[str] = []
        self.delay_s = delay_s

    async def __call__(self, session_id: str, words: str) -> list[str]:
        self.asked.append(words)
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        return [REMEMBERED] if words == SO_FAR else [LATER]


# ======================================================================
# 1. the same words at the pause and the commit: one lookup, kept
# ======================================================================


async def test_the_same_words_make_one_lookup_and_the_speculation_is_kept(store):
    legs = Legs()
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    #: The speculation started with the lookup's result in its tail.
    assert "Saint Elias range" in tail_of(gateway.requests[0])
    await engine.submit(his(WORDS))
    await engine.settle()
    assert legs.asked == [WORDS], "one lookup: the pause's, reused at the commit"
    assert len(gateway.requests) == 1, [tail_of(r) for r in gateway.requests]
    assert spec.adopted_by is not None
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted" and outcome["split"] == "kept", outcome
    #: The row names the pause's lookup and when the speculation started.
    [leg] = [x for x in engine.late_context.holding.every() if x.origin == lc.WARM]
    assert outcome["pause_lookup"] == leg.ident, outcome
    assert isinstance(outcome["started_at"], str) and outcome["started_at"].endswith("Z")
    assert outcome["pause_lookup_ms"] is not None and outcome["pause_lookup_ms"] >= 0
    #: The reply's tail carries the memory, used once.
    assert leg.state == lc.IN_TAIL


# ======================================================================
# 2. his words changed between them: two lookups, discarded
# ======================================================================


async def test_changed_words_look_up_afresh_and_the_reply_carries_the_second(store):
    legs = Legs()
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    assert await engine.speculate(his(SO_FAR))
    spec = await sent(engine)
    assert "Mount Logan was the peak" in tail_of(gateway.requests[0])
    await engine.submit(his(WORDS))
    await engine.settle()
    assert legs.asked == [SO_FAR, WORDS], legs.asked
    assert spec.adopted_by is None and spec.ended is not None
    assert len(gateway.requests) == 2
    reply = tail_of(gateway.requests[1])
    assert "Saint Elias range" in reply
    assert "Mount Logan was the peak" not in reply, "the pause's words did not stand"
    outcome = commit_row(store)
    assert outcome["outcome"] == "aborted", outcome


# ======================================================================
# 3. the second listen gave another reading: fresh, as today
# ======================================================================


async def test_another_reading_looks_up_afresh(store):
    legs = Legs()
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    ((_words, paused),) = engine.late_context._pause_looks.values()
    turn = his(WORDS)
    turn.other_reading = "What is the tallest mountain in Kanata?"
    await engine.submit(turn)
    await engine.settle()
    assert legs.asked == [WORDS, WORDS], "the commit's own lookup, not the pause's"
    assert spec.adopted_by is None
    assert len(gateway.requests) == 2
    assert "Saint Elias range" in tail_of(gateway.requests[1])
    outcome = commit_row(store)
    assert outcome["split"] == "other_listen", outcome
    #: The pause's lookup was dropped; the reply's is the commit's own.
    assert paused.state == lc.DROPPED and paused.reason == "other reading", paused
    [used] = [x for x in engine.late_context.holding.every() if x.state == lc.IN_TAIL]
    assert used is not paused and used.origin == lc.WARM


# ======================================================================
# 4. the start is later by no more than the lookup's own time
# ======================================================================


async def test_the_start_is_later_by_no_more_than_the_lookups_own_time(store):
    """Measured on the doubles: the same pause with no lookup, and with a
    lookup that takes `LOOKUP_S`. The number is printed."""

    async def start_ms(engine, gateway) -> float:
        t0 = time.monotonic()
        assert await engine.speculate(his(WORDS))
        await sent(engine, timeout_s=5.0)
        return (gateway.sent_at[0] - t0) * 1000.0

    bare_gateway = Gateway(tail_s=1.0)
    bare, _ = engine_for(store, bare_gateway)
    bare_ms = await start_ms(bare, bare_gateway)
    bare.abandon_speculation(SESSION, "closed")

    legs = Legs(delay_s=LOOKUP_S)
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    took_ms = await start_ms(engine, gateway)
    later_ms = took_ms - bare_ms
    print(f"910 start: bare {bare_ms:.1f} ms, with a {LOOKUP_S * 1000:.0f} ms lookup "
          f"{took_ms:.1f} ms, later by {later_ms:.1f} ms")
    assert "Saint Elias range" in tail_of(gateway.requests[0]), "it waited for the lookup"
    assert later_ms <= LOOKUP_S * 1000.0 + 50.0, (took_ms, bare_ms)
    await engine.submit(his(WORDS))
    await engine.settle()
    outcome = commit_row(store)
    #: The row's delay is the lookup's own time, as the start saw it.
    assert LOOKUP_S * 1000.0 - 20.0 <= outcome["pause_lookup_ms"] <= LOOKUP_S * 1000.0 + 50.0, \
        outcome
    assert outcome["outcome"] == "adopted", outcome
    assert legs.asked == [WORDS]
