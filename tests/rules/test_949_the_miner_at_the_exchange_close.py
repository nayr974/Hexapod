"""Brief 949 (design 3.3 (3)): the miner runs when an exchange closes.

Not on the quarter hour alone: when his reply's line is voiced (`audio.end`
wrote `spoken`) the brain hands it to `MindLoop.taste_at_close`, so a first
tease is a held taste within the minute. It is a call his voice cancels while
it asks (`taste_on_onset`), and a cancelled scan writes nothing. Switch:
`BRAIN_MIND_TASTE_AT_CLOSE` (default on), under the miner's own.

Real `ModelGateway` over an `httpx.MockTransport` engine and a real `Store`
in tmp_path, as 759b's arms are. No order is decided by a sleep: the engine
sets an event when the scan's first ask arrives.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from brain.decision import questions as q
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

from mind import taste

SESSION = MindConfig().session_id

pytestmark = pytest.mark.asyncio


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "t949c.db") as handle:
        yield handle


class Engine:
    def __init__(self, *, hold: bool = False) -> None:
        self.bodies: list[dict] = []
        self.arrived = asyncio.Event()
        self.release = asyncio.Event()
        if not hold:
            self.release.set()

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        self.arrived.set()
        await self.release.wait()
        content = json.dumps({"verdict": q.VERDICT_LIKES, "target": "blue mug"})
        return httpx.Response(200, json={
            "id": f"chatcmpl-{len(self.bodies)}",
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })


def gateway(engine: Engine) -> ModelGateway:
    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(engine.handle))


def voiced(store) -> int:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "Like the mug?",
                           "source": "voice"}, writer="test")
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": "I really love the blue mug."}, writer="test")
    store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                             writer="test")
    return turn_id


def shadows(store) -> list:
    return [r for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == "verdict_shadow"]


async def test_A_CLOSED_EXCHANGE_IS_MINED_AT_ONCE(store):
    """MUTATION IT REDS ON: no scan started at the close (the quarter hour
    alone), or a second scan started beside one running."""
    engine = Engine()
    gw = gateway(engine)
    turn_id = voiced(store)
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True))
    assert loop.taste_at_close() is True
    assert loop.taste_at_close() is False  # joined to the one running
    await loop._taste_close_task
    assert taste.read_cursor(store) == turn_id
    assert len(shadows(store)) == 1
    assert loop.taste_close_counts == {"started": 1, "cancelled_onset": 0, "joined": 1}
    await gw.aclose()


async def test_HIS_VOICE_CANCELS_THE_SCAN_WHILE_IT_ASKS_AND_NOTHING_IS_WRITTEN(store):
    """MUTATION IT REDS ON: the onset not reaching the close's scan, or a
    cancelled scan writing its cursor."""
    engine = Engine(hold=True)
    gw = gateway(engine)
    voiced(store)
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True))
    assert loop.taste_on_onset() is False  # nothing running
    assert loop.taste_at_close() is True
    await engine.arrived.wait()
    assert loop.taste_on_onset() is True
    assert await loop._taste_close_task is None
    assert taste.read_cursor(store) == 0 and shadows(store) == []
    assert loop.taste_close_counts["cancelled_onset"] == 1
    await gw.aclose()


async def test_THE_SWITCH_AND_THE_MINERS_OWN_TURN_IT_OFF(store):
    """MUTATION IT REDS ON: the switch read and ignored."""
    gw = gateway(Engine())
    for config in (MindConfig(enabled=True, taste_verdicts=True, taste_at_close=False),
                   MindConfig(enabled=True, taste_verdicts=False)):
        assert MindLoop(store=store, gateway=gw, config=config).taste_at_close() is False
    assert MindConfig.from_env({"BRAIN_MIND_TASTE_AT_CLOSE": "0"}).taste_at_close is False
    assert MindConfig.from_env({}).taste_at_close is True
    await gw.aclose()


async def test_THE_BRAIN_HANDS_A_VOICED_REPLY_OF_ITS_SESSION_TO_THE_CLOSE():
    """`audio.end`'s `spoken` on the mind's session schedules the close on the
    loop; another session, or a line not voiced, does not.

    MUTATION IT REDS ON: the hand-off placed after 900b's same-row return (a
    NULL row now `spoken` renders the same and is returned there)."""
    from brain.app import Brain as BrainApp

    called: list[str] = []
    mind = SimpleNamespace(config=SimpleNamespace(session_id=SESSION),
                           taste_at_close=lambda: called.append("close"))
    done = asyncio.Event()
    loop = asyncio.get_running_loop()

    class Loop:
        def call_soon_threadsafe(self, fn):
            loop.call_soon(lambda: (fn(), done.set()))

    me = SimpleNamespace(mind=mind, _history_loop=Loop())
    hand = BrainApp._taste_close_on
    assert hand(me, {"speech_outcome": "spoken"}, "bench") is False
    assert hand(me, {"speech_outcome": "cut"}, SESSION) is False
    assert hand(me, {"speech_outcome": "spoken"}, SESSION) is True
    await done.wait()
    assert called == ["close"]
    import inspect

    src = inspect.getsource(BrainApp)
    at = src.index("self._taste_close_on(row, session)")
    assert at < src.index("THE SAME ROW AGAIN IS NOT A REPLY LANDING")
