"""Brief 749: Tier B works while the voice synthesises (share or hold).

675b's hold and 673's yield become the console setting `voice.tier_b`, read
live: `share` (the default) lets the calls held or aborted for the voice run
when due; `hold` is today's, the way back; his speech onset cancels what it
cancels today under either. Each test was seen RED on dc07407ee (no
`voice.tier_b`, no `set_mode`: the yield, the deferral, the gateway's hold and
the abort all held Tier B for the voice).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time

import httpx
import pytest
from brain.gateway import (
    AmbientHeld,
    GatewayConfig,
    JsonRequest,
    ModelGateway,
    TierConfig,
    deferrable,
)
from brain.gateway_voice import tier_b_yield as tby


@pytest.fixture(autouse=True)
def _mode():
    before = tby.TIER_B_YIELD.mode
    yield
    tby.TIER_B_YIELD.mode = before


class Hold:
    """The speech hold, up: the robot is speaking and a reply is coming."""

    reason = "the robot is speaking"
    max_s = 60.0

    def __init__(self, his_turn: bool = False) -> None:
        self.admission = (lambda: his_turn)
        self.waiters: list = []

    def held(self) -> bool:
        return True

    def deferring(self) -> bool:
        return True

    def reply_held(self) -> bool:
        return True

    def on_clear(self, callback) -> bool:
        self.waiters.append(callback)
        return True

    def note_held(self, *_a) -> None:
        pass

    def holder(self) -> str:
        return "a reply"


def _req(tier: str) -> JsonRequest:
    return JsonRequest(tier=tier, priority=1, deadline_s=5.0,
                       messages=[{"role": "user", "content": "x"}], schema={"type": "object"},
                       schema_name="t749", max_tokens=8, tags={"consumer": f"t749{tier}"})


def _gateway(hold) -> ModelGateway:
    def handle(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "id": "c", "choices": [{"message": {"content": json.dumps({})},
                                    "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"))
    return ModelGateway(config, transport=httpx.MockTransport(handle), ambient_hold=hold)


def test_the_setting_is_a_console_knob_share_by_default_and_live():
    from brain.console import knobs

    spec = knobs.CATALOGUE_BY_NAME["voice.tier_b"]
    assert spec.value == "share" and spec.choices == ["share", "hold"]
    assert not spec.restart_required and "voice.tier_b" in knobs.APPLIERS
    knobs.APPLIERS["voice.tier_b"](None, "hold")
    assert not tby.sharing()
    knobs.APPLIERS["voice.tier_b"](None, '"share"')
    assert tby.sharing()


# ---- under share a due Tier B call is submitted during synthesis -----------

def test_under_share_the_exchange_starts_when_due_and_under_hold_at_the_last_chunk():
    started: list[bool] = []
    hub = tby.TierBYield()
    tby.set_mode(tby.SHARE)
    hub.after_voice("r1", started.append, speaking=True)
    assert started == [False], "share: the afterthought, judgement, appraisal start now"

    held: list[bool] = []
    tby.set_mode(tby.HOLD)
    hub.after_voice("r2", held.append, speaking=True)
    assert held == [], "hold: they wait for the voice's last chunk, as today"
    hub.voice_done("r2")
    assert held == [False]


def test_under_share_clause_0_aborts_nothing_and_under_hold_it_yields():
    taken: list[object] = []

    def listener(window) -> int:
        taken.append(window)
        window.took("late_context")
        return 1

    async def run() -> None:
        hub = tby.TierBYield()
        hub.listen(listener)
        tby.set_mode(tby.SHARE)
        assert hub.leaving("r1") is None and taken == []
        tby.set_mode(tby.HOLD)
        assert hub.leaving("r2") is not None and len(taken) == 1

    asyncio.run(run())


def test_under_share_the_gateway_submits_a_tier_b_call_while_the_robot_speaks():
    gw = _gateway(Hold())
    tby.set_mode("share")
    gw._check_ambient_hold(_req("b"))  # submitted: no AmbientHeld
    with pytest.raises(AmbientHeld):
        gw._check_ambient_hold(_req("a"))  # Tier A is not the voice's GPU: held
    tby.set_mode("hold")
    with pytest.raises(AmbientHeld):
        gw._check_ambient_hold(_req("b"))


def test_under_share_a_tier_b_caller_does_not_wait_for_the_voice():
    from brain.scheduler.hold import wait_to_start

    async def run(hold, **kw) -> bool:
        try:
            return await asyncio.wait_for(wait_to_start(hold, **kw), 0.2)
        except TimeoutError:
            return True  # still waiting

    tby.set_mode("share")
    assert asyncio.run(run(Hold(), tier_b=True)) is False, "share: it starts"
    assert asyncio.run(run(Hold(his_turn=True), tier_b=True)) is True, \
        "his turn in flight still holds it"
    tby.set_mode("hold")
    assert asyncio.run(run(Hold(), tier_b=True)) is True, "hold: it waits as today"


def test_under_share_a_reply_coming_leaves_tier_b_running_and_stops_tier_a():
    class Call:
        def __init__(self, tier: str) -> None:
            self.tier, self.consumer, self.aborted = tier, f"c{tier}", False

        def abort(self, _reason, force: bool = False) -> bool:
            self.aborted = True
            return True

    gw = _gateway(Hold())
    with deferrable.deferrable("t749") as scope:
        b, a = Call("b"), Call("a")
        scope.track(b)
        scope.track(a)
        tby.set_mode("share")
        gw.abort_deferrable(reason="a reply is coming")
        assert not b.aborted and a.aborted
        tby.set_mode("hold")
        gw.abort_deferrable(reason="a reply is coming")
        assert b.aborted


# ---- his onset still cancels what it cancels today --------------------------

def test_under_share_his_onset_still_cancels_the_judgement_and_the_lookups():
    from brain.turn import late_context as lc

    class Slow:
        async def complete_json(self, _req):
            await asyncio.sleep(10)

    class Run:
        run_id, session_id = "r1", "bench-749"

        class turn:  # noqa: N801
            text = "What is the weather in Toronto?"

    async def run() -> None:
        tby.set_mode("share")
        late = lc.LateContext(Slow())

        async def execute(*_a):
            return {}

        assert late.start(Run(), execute=execute)
        await asyncio.sleep(0)
        assert late.on_onset() == 1, "his onset cancels the judgement, share or not"

    asyncio.run(run())


# ---- end to end: a due judgement during synthesis (planning's fix 2) --------

def test_under_share_a_due_judgement_is_submitted_during_synthesis_and_under_hold_waits(
        tmp_path):
    """The after-exchange judgement (725) is due while the robot is speaking
    (the hold up). Under share its Tier B request reaches the gateway; under
    hold none is sent while the voice holds."""
    from brain.mind_loop.curiosity_answers import PASS_EXCHANGE, AnswerJudge, Exchange
    from brain.store import Store

    from tests.rules.test_725_a_question_he_has_answered_is_closed import (
        Gateway,
        _question,
        _turn,
        nothing,
    )

    def due(mode: str, path) -> int:
        tby.set_mode(mode)
        with Store.open(path) as store:
            _question(store, "What are you doing with that mic?")
            _turn(store, "assistant", "What are you doing with that mic?", run_id="r0")
            his = _turn(store, "user", "Karaoke.", run_id="r1", source="voice")
            _turn(store, "assistant", "Nice.", run_id="r1")
            gw = Gateway(nothing)
            judge = AnswerJudge(store, gw, hold=Hold, now=time.time, session_id="reachy")

            async def run() -> None:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(judge.judge(
                        Exchange(heard="Karaoke.", said="Nice.", who="Ryan", run_id="r1",
                                 session_id="reachy", turn_id=his),
                        pass_name=PASS_EXCHANGE), 0.5)

            asyncio.run(run())
            return len(gw.requests)

    assert due("share", tmp_path / "share.db") == 1, "share: submitted while it speaks"
    assert due("hold", tmp_path / "hold.db") == 0, "hold: it waits for the voice"
