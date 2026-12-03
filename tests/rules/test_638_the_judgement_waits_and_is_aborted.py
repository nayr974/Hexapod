"""Brief 638: the answer judgement is deferrable work (decision 216).

It starts only after the reply's LAST TOKEN (the engine's `exchange_done`
hook, beside 628's appraisal), waits out 598's hold, and its Tier B call runs
in its own deferrable scope: a reply becoming certain (`reply_coming` rises,
`ModelGateway.abort_deferrable` -> `deferrable.abort`) aborts it in flight,
as does his speech onset; nothing is written, and it is asked again once the
hold is down.

Events only, no sleeps: the reply's stream and every Tier B call are held on
events, and the hold is moved by hand. The Tier B client is faked the way the
gateway behaves: its call is tracked on the deferrable scope it was made in,
and an abort cancels it with `AmbientAborted`. No date literal.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.gateway import AmbientAborted, deferrable
from brain.scheduler.hold import SpeechHold
from brain.turn import ManualClock, Turn

from mind import curiosity

from .test_628_the_appraisal_starts_after_the_reply import _HeldStream
from .test_638_an_answer_he_gives_resolves_it import (
    ANSWER,
    RAISED,
    answered_rows,
    judge,
    numbers_of,
    row,
    seed,
    start,
    stated,
    turn,
)
from .test_tool_loop import make_engine, text

SPIN = 50
KEY = "curiosity.is-the-green-glow-on-his-desk-a-lamp"


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-638c.db") as handle:
        yield handle


async def _spin() -> None:
    for _ in range(SPIN):
        await asyncio.sleep(0)


class _Call:
    """What the gateway tracks on a deferrable scope: `abort` cancels it."""

    consumer = "curiosity_answer"

    def __init__(self, fut: asyncio.Future) -> None:
        self.fut = fut

    def abort(self, reason: str, force: bool = False) -> bool:
        del reason, force
        if self.fut.done():
            return False
        self.fut.cancel()
        return True


class HeldTierB:
    """Each call waits on its own event, then answers which questions are
    about the glow. An aborted call raises `AmbientAborted`, as the
    gateway's does."""

    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.gates: list[asyncio.Event] = []
        self.aborted = 0
        self.arrived = asyncio.Event()

    async def asked(self, n: int) -> None:
        """Until the n-th request has arrived (an event, not a sleep)."""
        while len(self.requests) < n:
            self.arrived.clear()
            await asyncio.wait_for(self.arrived.wait(), 5.0)

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        self.arrived.set()
        gate = asyncio.Event()
        self.gates.append(gate)
        fut = asyncio.ensure_future(gate.wait())
        scope = deferrable.current()
        call = _Call(fut)
        if scope is not None:
            scope.track(call)
        try:
            await fut
        except asyncio.CancelledError:
            if not fut.cancelled():
                raise
            self.aborted += 1
            raise AmbientAborted("aborted") from None
        finally:
            if scope is not None:
                scope.untrack(call)
        return stated(req, {"answered": numbers_of(req, "green glow")})


def his_answer(store: Any, run_id: str = "r-1") -> None:
    turn(store, "assistant", "That green glow on your desk, is it a lamp?", run_id="r-0",
         source=None)
    turn(store, "user", ANSWER, run_id=run_id, source="voice")
    turn(store, "assistant", "The mouse charger, then.", run_id=run_id, source=None)


@pytest.mark.asyncio
async def test_IT_STARTS_AFTER_THE_LAST_TOKEN_AND_WAITS_OUT_THE_REPLY(store):
    """Through the run engine: nothing is judged while the reply streams or
    while its audio holds the valve; at the release it is asked once.

    MUTATION IT REDS ON: the task inheriting the reply's context (it would
    not wait on the hold); a judgement started before the terminal."""
    t0 = start(store)
    seed(store, KEY, RAISED, born=t0 - 3600)
    turn(store, "assistant", "That green glow on your desk, is it a lamp?", run_id="r-0",
         source=None)
    hold = SpeechHold(clock=lambda: t0)
    gate = asyncio.Event()
    reply_model = _HeldStream([text("A mouse charger, ", "then."), text("Right.")], gate)
    reply_model.ambient_hold = hold
    engine, _sink = make_engine(store, reply_model, ManualClock(1_000.0))
    tier_b = HeldTierB()
    app = judge(store, tier_b, t0, hold=hold)
    engine.exchange_done = app.exchange

    run1, _ = await engine.submit(Turn(text=ANSWER))
    await _spin()
    assert reply_model.requests and tier_b.requests == [] and app.pending == []

    hold.hold("audio.start", run_id=run1)
    gate.set()
    await asyncio.wait_for(engine.settle(), 5.0)
    await _spin()
    assert len(app.pending) == 1 and tier_b.requests == [], "it waited out the audio"
    assert hold._clear_waiters, "it is waiting on the hold, not past it"

    hold.release("audio.end")
    await tier_b.asked(1)
    assert len(tier_b.requests) == 1 and tier_b.requests[0].tier == "b"
    tier_b.gates[0].set()
    await asyncio.wait_for(app.task, 5.0)
    assert row(store, KEY)["status"] == curiosity.RESOLVED
    assert row(store, KEY)["answer"] == ANSWER


@pytest.mark.asyncio
async def test_THE_JUDGEMENT_IS_ABORTED_WHEN_REPLY_COMING_RISES_AND_ASKED_AGAIN(store):
    """A reply becoming certain aborts the call in flight
    (`ModelGateway.abort_deferrable`'s `deferrable.abort`): nothing closes,
    nothing is written, and it waits on `reply_coming` before it is asked
    again; at its fall it is, and resolves.

    MUTATION IT REDS ON: the call made outside a deferrable scope (the abort
    cannot reach it); an aborted call taken as a judgement (a FAILED row, the
    exchange dropped); a retry that does not wait on the reply hold."""
    t0 = start(store)
    seed(store, KEY, RAISED, born=t0 - 3600)
    his_answer(store)
    hold = SpeechHold(clock=lambda: t0)
    tier_b = HeldTierB()
    app = judge(store, tier_b, t0, hold=hold)
    assert app.exchange(heard=ANSWER, said="The mouse charger, then.", who="Ryan",
                        run_id="r-1", session_id="reachy", final=True)
    await tier_b.asked(1)

    assert hold.reply_coming("r-next")
    stopped = deferrable.abort("a reply is coming")
    assert stopped == ["curiosity_answer"]
    await _spin()
    assert tier_b.aborted == 1 and len(tier_b.requests) == 1, "it waits on the reply hold"
    assert hold._clear_waiters, "it is waiting on the reply hold, not past it"
    assert curiosity.is_open(row(store, KEY)) and answered_rows(store) == []

    hold.reply_over("r-next", "audio.end")
    await tier_b.asked(2)
    tier_b.gates[1].set()
    await asyncio.wait_for(app.task, 5.0)
    assert row(store, KEY)["status"] == curiosity.RESOLVED
    (ledger,) = answered_rows(store)
    assert ledger["outcome"] == "judged" and ledger["answered"] == [KEY]
    assert app.counters["aborted_reply"] == 1


@pytest.mark.asyncio
async def test_HIS_ONSET_ABORTS_IT_AND_IT_IS_ASKED_AGAIN_WHEN_HE_IS_DONE(store):
    """Decision 216: his speech onset aborts the call; while his turn is
    admitted it waits; then it is asked again.

    MUTATION IT REDS ON: an onset that aborts nothing; the exchange dropped
    on the abort."""
    t0 = start(store)
    seed(store, KEY, RAISED, born=t0 - 3600)
    his_answer(store)
    hold = SpeechHold(clock=lambda: t0)
    speaking = [False]
    hold.admission = lambda: speaking[0]
    tier_b = HeldTierB()
    app = judge(store, tier_b, t0, hold=hold)
    app.exchange(heard=ANSWER, said="The mouse charger, then.", who="Ryan", run_id="r-1",
                 session_id="reachy", final=True)
    await tier_b.asked(1)

    speaking[0] = True
    assert app.on_onset()
    await _spin()
    assert tier_b.aborted == 1 and len(tier_b.requests) == 1
    assert curiosity.is_open(row(store, KEY))

    speaking[0] = False
    hold.held()  # the admission's release is read where it is asked
    await tier_b.asked(2)
    tier_b.gates[1].set()
    await asyncio.wait_for(app.task, 5.0)
    assert row(store, KEY)["status"] == curiosity.RESOLVED


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
