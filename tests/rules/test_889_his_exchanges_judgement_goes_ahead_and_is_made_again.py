"""BRIEF 889 (personality.md 5, the exchange pass): his exchange's judgement
goes ahead of ambient Tier B work, and one cut by his turn or timed out is
made again after it, once, never dropped.

Live 12-01 to 12-08 (gx10-1 store, read mode=ro; gx10-2's Tier B journal):
343 of 1,212 exchange judgements ended `DeadlineExceeded` and were written
off as failed rows, never asked again. 325 were one 43-minute window of the
brain's Tier B pool giving no connection (12-06 02:46-03:29Z, the engine
idle); the other 18 each went out beside the reply's afterthought, its
appraisal and the subconscious, all at the ambient priority, and ran past
8 s on the one engine.

THE FIXTURE: the curiosity rows and turns as the store holds them (638's
helpers), 888's open ask, and a Tier B double per test. The engine of the
first test is a double of `--scheduling-policy priority`: it serves what is
waiting by (the wire's `priority`, arrival). No test orders anything by a
sleep: the cut waits on an event the double sets.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.gateway import AMBIENT_PRIORITY, AmbientAborted, DeadlineExceeded, JsonRequest
from brain.store import Store

from mind import asked, curiosity
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_638_an_answer_he_gives_resolves_it import (
    SIBLING,
    answered_rows,
    judge,
    numbers_of,
    row,
    seed,
    start,
    stated,
    turn,
)
from tests.rules.test_888_the_talk_on_an_ask_reaches_it_and_its_working_rides import (
    judge as judge_888,
)
from tests.rules.test_888_the_talk_on_an_ask_reaches_it_and_its_working_rides import (
    the_ask,
)

KEY = "curiosity.what-is-the-green-glow-on-the-desk"
LINE = ("Right. The green glow on the desk is still going, which is the most "
        "interesting thing over here.")
HEARD = "Oh, that's just the mouse charger."
SAID = "A mouse charger. I'll take it."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "judge-889.db") as handle:
        yield handle


def answer(req: Any) -> dict[str, Any]:
    return stated(req, {"answered": numbers_of(req, "green glow")})


def timed_out() -> DeadlineExceeded:
    return DeadlineExceeded("tier b: deadline of 8.0 s passed (TimeoutError)",
                            tier="b", deadline_s=8.0)


class Hold:
    """The speech hold, as `wait_to_start` reads it: his voice turn is in
    flight between `begin` and `end`."""

    def __init__(self) -> None:
        self.turn = False
        self.wakes: list[Any] = []
        self.max_s = 3600.0

    def admission(self) -> bool:
        return self.turn

    def deferring(self) -> bool:
        return self.turn

    def holder(self) -> str:
        return "his voice turn"

    def on_clear(self, wake: Any) -> bool:
        """`SpeechHold.on_clear`: False, registering nothing, when clear."""
        if not self.turn:
            return False
        self.wakes.append(wake)
        return True

    def end(self) -> None:
        self.turn = False
        wakes, self.wakes = self.wakes, []
        for wake in wakes:
            wake("clear")


class Scripted:
    """The Tier B client: each call is the next step of the script, recorded
    in `events` as it is made."""

    def __init__(self, *steps: Any) -> None:
        self.steps = list(steps)
        self.requests: list[Any] = []
        self.events: list[str] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        self.events.append("call")
        step = self.steps.pop(0)
        result = step(req)
        if isinstance(result, BaseException):
            raise result
        return result


async def his_exchange(app: Any, store: Any, run_id: str = "r-1") -> None:
    turn(store, "user", HEARD, run_id=run_id, source="voice")
    turn(store, "assistant", SAID, run_id=run_id, source=None)
    assert app.exchange(heard=HEARD, said=SAID, who="Ryan", run_id=run_id,
                        session_id="reachy", final=True)


def glow(store: Any) -> float:
    t0 = start(store)
    seed(store, KEY, SIBLING, born=t0 - 3600)
    turn(store, "user", "Things and stuff.", run_id="r-0", source="voice")
    turn(store, "assistant", LINE, run_id="r-0", source=None)
    return t0


def ambient(consumer: str, priority: int) -> JsonRequest:
    return JsonRequest(tier="b", priority=priority, deadline_s=8.0,
                       messages=[{"role": "user", "content": consumer}],
                       schema={"type": "object"}, schema_name=consumer,
                       tags={"consumer": consumer})


@pytest.mark.asyncio
async def test_queued_behind_ambient_calls_it_runs_before_them(store):
    """Three ambient Tier B calls are waiting on the engine when his
    exchange's judgement arrives; the engine serves it first, and to the
    brain it is still ambient (held, aborted by his voice, yielding).

    MUTATION IT REDS ON: the judgement sent at the ambient priority (the
    engine serves it last, by arrival)."""
    from brain.gateway.gateway import _body
    from brain.gateway.types import TierConfig
    from brain.mind_loop import exchange_appraisal, subconscious
    from brain.mind_loop.curiosity_answers import CONSUMER

    t0 = glow(store)
    tier_b = Scripted(answer)
    app = judge(store, tier_b, t0)
    await his_exchange(app, store)
    await app.task
    (req,) = tier_b.requests
    assert int(req.priority) >= AMBIENT_PRIORITY, "still ambient to the brain"

    cfg = TierConfig(base_url="http://tier-b/v1", served_model_name="qwen")
    waiting = [ambient("subconscious", subconscious.PRIORITY),
               ambient(exchange_appraisal.CONSUMER, exchange_appraisal.PRIORITY),
               ambient("mind.intent", AMBIENT_PRIORITY), req]
    #: `--scheduling-policy priority`: lower first, then arrival.
    served = sorted(range(len(waiting)),
                    key=lambda i: (_body(cfg, waiting[i], stream=False)["priority"], i))
    order = [str(waiting[i].tags.get("consumer")) for i in served]
    assert order[0] == CONSUMER, order
    assert row(store, KEY)["status"] == curiosity.RESOLVED


@pytest.mark.asyncio
async def test_cancelled_by_his_turn_it_is_made_again_after_the_turn(store):
    """His voice turn's admission aborts the judgement in flight (not this
    judge's own scope). It is asked again once his turn is over, and his
    answer closes the question.

    MUTATION IT REDS ON: the cut call written off as a failed row."""
    t0 = glow(store)
    hold = Hold()
    cut = asyncio.Event()

    def his_turn_cuts(_req: Any) -> BaseException:
        hold.turn = True
        cut.set()
        return AmbientAborted("tier b: curiosity_answer is ambient (priority 1) and was "
                              "aborted_for_voice", tier="b", priority=1,
                              consumer="curiosity_answer")

    tier_b = Scripted(his_turn_cuts, answer)
    app = judge(store, tier_b, t0, hold=hold)
    await his_exchange(app, store)
    await cut.wait()
    tier_b.events.append("his turn over")
    hold.end()
    await app.task

    assert tier_b.events == ["call", "his turn over", "call"], tier_b.events
    assert row(store, KEY)["status"] == curiosity.RESOLVED
    (last,) = [r for r in answered_rows(store) if r.get("pass") == "exchange"]
    assert last["outcome"] == "judged" and last["retried"] == 1


@pytest.mark.asyncio
async def test_timed_out_it_is_retried_once_and_the_exchange_is_not_lost(store):
    """The judgement's call passes its deadline: it is asked again, once, and
    the exchange is judged. Two in a row: two calls, no third, and the
    exchange's row stands with what was shown.

    MUTATION IT REDS ON: a timed-out call written off; a retry without end."""
    t0 = glow(store)
    tier_b = Scripted(lambda _r: timed_out(), answer)
    app = judge(store, tier_b, t0)
    await his_exchange(app, store)
    await app.task
    assert len(tier_b.requests) == 2
    assert row(store, KEY)["status"] == curiosity.RESOLVED
    (got,) = answered_rows(store)
    assert got["outcome"] == "judged" and got["retried"] == 1

    again = Scripted(lambda _r: timed_out(), lambda _r: timed_out(), answer)
    app = judge(store, again, t0)
    seed(store, KEY + "-2", "Does the green glow on the desk stay on all night?",
         born=t0 - 3600)
    turn(store, "user", "More things and stuff.", run_id="r-1b", source="voice")
    turn(store, "assistant", LINE, run_id="r-1b", source=None)
    await his_exchange(app, store, run_id="r-2")
    await app.task
    assert len(again.requests) == 2, "retried once, not more"
    last = answered_rows(store)[-1]
    assert last["outcome"] == "failed" and last["retried"] == 1
    assert last["run_id"] == "r-2" and last["shown"], "the exchange is kept"


@pytest.mark.asyncio
async def test_888s_placement_applies_on_the_retry(store):
    """His turn on an open ask, whose judgement times out: 888's code-side
    placement is made once, after the retry's call.

    MUTATION IT REDS ON: no retry (placed after the one failed call); a
    placement per attempt."""
    item = the_ask(store)
    seed(store, KEY + "-name", "What name would he call the robot, Owlbot or another?",
         born=time.time() - 3600)
    #: 888's talk before his turn.
    turn(store, "user", "You know, Reachy?", run_id="r-8", source="voice")
    turn(store, "assistant", "Yeah, I'm here. What's up?", run_id="r-8", source=None)
    tier_b = Scripted(lambda _r: timed_out(), lambda req: stated(req, {"answered": []}))
    #: 888's own judge, on the clock its placement reads.
    app = judge_888(store, tier_b)
    placed = app.place_on_asks

    def place(ex: Any, **kw: Any) -> int:
        tier_b.events.append("placed")
        return placed(ex, **kw)

    app.place_on_asks = place
    words = "We could just call you Owlbot, as a name."
    #: BRIEF 926 (b): the exchange is on the ask by its own texts (the reply
    #: names its candidates), never by his words already placed on it.
    reply = ("Owlbot. That's the third name today, after Runa and Rowan, and the first "
             "one that sounds like a threat.")
    his = turn(store, "user", words, run_id="r-9", source="voice")
    turn(store, "assistant", reply, run_id="r-9", source=None)
    assert app.exchange(heard=words, said=reply, who="Ryan", run_id="r-9",
                        session_id="reachy", final=True)
    await app.task

    assert tier_b.events == ["call", "call", "placed"], tier_b.events
    held = asked.by_key(store, asked.key_of(item))
    assert [h["turn"] for h in held[asked.HIS]].count(his) == 1, held[asked.HIS]
