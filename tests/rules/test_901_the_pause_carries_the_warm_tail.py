"""BRIEF 901: the speculation is given its late tail.

899's adoption read (`bench/899/adoption/notes.txt`): from 799 the warm memory
legs' results join the first request's late tail, while the pause's
speculation was built with its tail forced "" and the tail is an assembly
input the commit compares (`speculation.KEY_FIELDS`), so a non-empty tail
was NEVER kept: 0 of 481. Now the pause reads the tail as his commit's
`tail_for` will (`LateContext.pause_tail`): the warm memory in hand that
instant and the kept results on his subject, with no wait for a leg still
out. The commit compares the bytes as before: the same tail keeps the
speculation; a tail holding memory that landed after the pause discards it,
and the reply's prompt carries that memory. 779's other-reading turns stay
fresh. Every claim names its column of the adoption table (`split`).

Each test was seen RED on 9c939b7c1 (the pause's tail forced "", no
`split` on the claim).
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.turn import late_context as lc

from tests.rules.test_672_the_reply_starts_while_it_waits import (
    REPLY,
    SESSION,
    WORDS,
    his,
    ledger,
    sent,
)
from tests.rules.test_672_the_reply_starts_while_it_waits import (
    Gateway as _Gateway672,
)
from tests.rules.test_672_the_reply_starts_while_it_waits import (
    engine_for as _engine_for672,
)
from tests.rules.test_672_the_reply_starts_while_it_waits import (
    store as store,  # noqa: F401 - the fixture
)

pytestmark = pytest.mark.asyncio

REMEMBERED = "2026-12-01 · ryan · Mount Logan was the peak Ryan said he wanted to see"
LATER = "2026-12-02 · ryan · Ryan flew over the Saint Elias range in 2019"


class Gateway(_Gateway672):
    """672's double, plus the judgement's `complete_json` (no lookup wanted)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.json_requests: list = []

    async def complete_json(self, req):
        self.json_requests.append(req)
        return {"web_query": "", "memory_query": ""}


def engine_for(store, gateway, legs=None):
    engine, sink = _engine_for672(store, gateway)
    engine.late_context = lc.LateContext(gateway)
    engine.late_context.memory_legs = legs
    return engine, sink


def tail_of(req) -> str:
    return str(req.messages[-1]["content"])


def commit_row(store) -> dict:
    (row,) = ledger(store, "commit_to_submit")
    return row["speculation"]


async def landed(lookup) -> None:
    if lookup is not None and lookup.task is not None:
        await asyncio.gather(lookup.task, return_exceptions=True)


def stable_partial(engine, words: str = WORDS):
    """The warm leg his stable partial starts (`LateContext._legs_start`)."""
    return engine.late_context._legs_look(SESSION, words, run_id="")


# ======================================================================
# 1. the same warm tail at the pause and at the admission: kept
# ======================================================================


async def test_the_same_warm_tail_at_pause_and_admission_is_kept(store):
    async def legs(session_id, words):
        return [REMEMBERED]

    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    await landed(stable_partial(engine))
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    #: The speculative request rode the warm memory in hand at the pause.
    assert "Mount Logan was the peak" in tail_of(gateway.requests[0])
    await engine.submit(his(WORDS))
    await engine.settle()
    #: One request: the speculation became the turn's.
    assert len(gateway.requests) == 1, [tail_of(r) for r in gateway.requests]
    assert spec.adopted_by is not None
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted", outcome
    assert outcome["split"] == "kept" and outcome["pause_tail"] is True, outcome
    #: 799's row: the memory was in the first request, used once.
    [row] = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
             if isinstance(r["json"], dict) and r["json"].get("event") == "late_context"]
    assert row["memory"] == lc.MEMORY_IN_REQUEST
    [leg] = [x for x in engine.late_context.holding.every() if x.origin == lc.WARM]
    assert leg.state == lc.IN_TAIL


async def test_a_kept_result_riding_on_both_sides_is_kept(store):
    """Riding-only (751/751b's kept result on his subject): equal on both
    sides, it no longer discards."""
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway)
    late = engine.late_context
    kept = lc.Lookup(ident="lk-kept", session_id=SESSION, run_id="run-before",
                     source=lc.MEMORY, query="tallest mountain in Canada",
                     started_at=late.now(), state=lc.KEPT, landed_at=late.now(),
                     text="Looked up earlier: Mount Logan, 5,959 m.")
    late.holding.add(kept)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    assert "Mount Logan, 5,959 m." in tail_of(gateway.requests[0])
    assert kept.state == lc.KEPT, "the pause's read moves nothing"
    await engine.submit(his(WORDS))
    await engine.settle()
    assert len(gateway.requests) == 1, [tail_of(r) for r in gateway.requests]
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted" and outcome["split"] == "kept", outcome
    assert kept.state == lc.IN_TAIL


# ======================================================================
# 2. memory that lands between the pause and the admission: discarded,
#    and the reply's prompt carries it
# ======================================================================


async def test_memory_arriving_between_pause_and_admission_discards_and_reaches_the_reply(store):
    """BRIEF 910: the pause now waits for its own lookup on his words (here
    it finds nothing), so the memory that lands after it is an earlier
    partial's leg, on fewer of his words, still out at the pause."""
    go = asyncio.Event()

    async def legs(session_id, words):
        if words == WORDS:
            return []
        await go.wait()
        return [LATER]

    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    leg = stable_partial(engine, "What is the tallest mountain")
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    assert lc.TAIL_HEADER not in tail_of(gateway.requests[0])
    #: The leg lands after the pause, before his commit.
    go.set()
    await landed(leg)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert spec.adopted_by is None and spec.ended is not None
    assert len(gateway.requests) == 2
    assert "Saint Elias range" in tail_of(gateway.requests[1])
    outcome = commit_row(store)
    assert outcome["outcome"] == "aborted" and outcome["differs"] == "late_tail", outcome
    assert outcome["split"] == "tail_memory" and outcome["pause_tail"] is False, outcome


# ======================================================================
# 3. an empty tail on both sides: kept as today
# ======================================================================


async def test_an_empty_tail_on_both_sides_is_kept_as_today(store):
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert len(gateway.requests) == 1
    assert lc.TAIL_HEADER not in tail_of(gateway.requests[0])
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted", outcome
    assert outcome["split"] == "kept" and outcome["pause_tail"] is False, outcome


# ======================================================================
# 4. 779's other-reading turn: always fresh
# ======================================================================


async def test_an_other_reading_turn_is_made_fresh(store):
    async def legs(session_id, words):
        return [REMEMBERED]

    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    await landed(stable_partial(engine))
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    turn = his(WORDS)
    turn.other_reading = "What is the tallest mountain in Kanata?"
    await engine.submit(turn)
    await engine.settle()
    assert spec.adopted_by is None
    #: The reply is its own request, made on the words that stand.
    assert len(gateway.requests) == 2
    assert spec.ended == "prompt_differs"
    outcome = commit_row(store)
    assert outcome["outcome"] == "aborted", outcome
    assert outcome["differs"] == "base_not_taken", outcome
    assert outcome["split"] == "other_listen", outcome


# ======================================================================
# 5. the speculation never delays its own start waiting on memory
# ======================================================================


async def test_the_speculation_never_waits_for_a_leg_still_out(store):
    """Measured on the double: one leg in hand, one that never lands. The
    speculative request leaves within the bound of the same start with no
    leg at all, and carries what was in hand."""
    never = asyncio.Event()

    async def legs(session_id, words):
        if words == WORDS:
            return [REMEMBERED]
        await never.wait()
        return [LATER]

    async def start_ms(engine, gateway) -> float:
        t0 = time.monotonic()
        assert await engine.speculate(his(WORDS))
        await sent(engine)
        return (gateway.sent_at[0] - t0) * 1000.0

    bare_gateway = Gateway(tail_s=1.0)
    bare, _ = engine_for(store, bare_gateway)
    bare_ms = await start_ms(bare, bare_gateway)
    bare.abandon_speculation(SESSION, "closed")

    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, legs)
    await landed(stable_partial(engine))
    out = engine.late_context._legs_look(SESSION, "the tallest mountain in Canada",
                                         run_id="")
    assert out is not None and out.in_flight
    took_ms = await start_ms(engine, gateway)
    assert out.in_flight, "the leg is still out when the request leaves"
    assert took_ms < bare_ms + 50.0, (took_ms, bare_ms)
    assert "Mount Logan was the peak" in tail_of(gateway.requests[0])
    assert "Saint Elias" not in tail_of(gateway.requests[0])
    engine.abandon_speculation(SESSION, "closed")
    never.set()
    await landed(out)
    assert REPLY
