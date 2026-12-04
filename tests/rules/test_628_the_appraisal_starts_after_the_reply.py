"""Brief 628: the appraisal starts at the reply's last token and is aborted on
his onset.

Never by the reply's model and never before the reply: the run engine hands
the finished exchange on at its terminal (`RunEngine._finalize`), and the
Tier B call is deferrable work under 598's hold (it waits out the reply's
audio). His speech onset aborts the call in flight (decision 216); the next
exchange's appraisal covers both.

Events only, no sleeps: the reply's stream is held on an event between its
first and second token, the Tier B call on another, and the hold is moved by
hand. No date literal (627's `_start`). The Tier B client is faked.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.scheduler.hold import SpeechHold
from brain.turn import ManualClock, Turn

from mind import mood

from .test_627_a_fast_mood_over_the_slow_one_with_momentum import (
    _row,
    _start,
)
from .test_628_an_exchange_moves_the_fast_layer import answer, exchange_rows, user_text
from .test_tool_loop import ScriptedGateway, make_engine, text

SPIN = 50


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-628b.db") as handle:
        yield handle


async def _spin() -> None:
    for _ in range(SPIN):
        await asyncio.sleep(0)


class _HeldStream(ScriptedGateway):
    """The reply's model: the first pass's first token, then `gate`."""

    def __init__(self, script, gate: asyncio.Event) -> None:
        super().__init__(script)
        self.gate = gate

    async def _run(self, deltas):
        first, rest = deltas[:1], deltas[1:]
        for delta in first:
            yield delta
        await self.gate.wait()
        async for delta in super()._run(rest):
            yield delta


class HeldTierB:
    """The Tier B client, faked: each call waits on its own event, then
    answers; a cancelled call is counted."""

    def __init__(self, answers: list[dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.requests: list[Any] = []
        self.gates: list[asyncio.Event] = []
        self.cancelled = 0

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        gate = asyncio.Event()
        self.gates.append(gate)
        try:
            await gate.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        return self.answers.pop(0)


@pytest.mark.asyncio
async def test_the_call_starts_after_the_last_token_and_his_onset_aborts_it(store):
    """MUTATION IT REDS ON: the exchange handed on before the reply is done;
    the appraisal's task inheriting the reply's context (it would not wait on
    the hold); an onset that aborts nothing; an aborted exchange dropped
    rather than covered by the next."""
    from brain.mind_loop.exchange_appraisal import ExchangeAppraiser

    wall = _start(store) + 60.0
    before = _row(store)
    hold = SpeechHold(clock=lambda: wall)
    gate = asyncio.Event()
    reply_model = _HeldStream([text("[EMOTION:sad] Hey, ", "that's not nice."),
                               text("Fine, I'll stop.")], gate)
    reply_model.ambient_hold = hold
    engine, _sink = make_engine(store, reply_model, ManualClock(1_000.0))
    tier_b = HeldTierB([answer("disliked", 1, "teased it")])
    app = ExchangeAppraiser(store, tier_b, hold=lambda: hold, now=lambda: wall,
                            session_id="reachy")
    engine.exchange_done = app.exchange

    run1, _ = await engine.submit(Turn(text="You're a silly toaster."))
    assert run1
    await _spin()
    assert reply_model.requests, "the reply's stream has started"
    assert tier_b.requests == [] and app.pending == [], "appraised before the reply's end"

    #: The reply's audio holds the valve (598); its last token arrives.
    hold.hold("audio.start", run_id=run1)
    gate.set()
    await asyncio.wait_for(engine.settle(), 5.0)
    await _spin()
    assert len(app.pending) == 1 and app.pending[0].tags == ("sad",)
    assert tier_b.requests == [], "the appraisal did not wait out the reply's audio"

    hold.release("audio.end")
    await _spin()
    assert len(tier_b.requests) == 1
    assert tier_b.requests[0].tier == "b"
    assert "You're a silly toaster." in user_text(tier_b.requests[0])
    assert "that's not nice." in user_text(tier_b.requests[0])

    #: He speaks again while it is in flight: aborted, nothing written.
    assert app.on_onset()
    await _spin()
    assert tier_b.cancelled == 1
    assert _row(store) == before and exchange_rows(store) == []
    assert len(app.pending) == 1

    #: His next exchange's appraisal covers both.
    run2, _ = await engine.submit(Turn(text="Sorry, you're a silly toaster though."))
    await asyncio.wait_for(engine.settle(), 5.0)
    await _spin()
    assert len(tier_b.requests) == 2
    second = user_text(tier_b.requests[1])
    assert "You're a silly toaster." in second and "Sorry, you're a silly toaster" in second
    tier_b.gates[1].set()
    await asyncio.wait_for(app.task, 5.0)
    (row,) = exchange_rows(store)
    assert row["run_ids"] == [run1, run2] and row["covers"] == 2
    assert row["cause"] == "someone:teased it"
    assert _row(store)["fast_valence"] == pytest.approx(mood.DISLIKE[0])
    assert app.pending == []


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
