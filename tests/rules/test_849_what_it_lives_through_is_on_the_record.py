"""Brief 849: two things the robot lives through and recorded nowhere.

(1) `engine.down`: one ledger row when the gateway opens a down spell (842)
with the tier and the reason, one `engine.up` when the tier's next response
closes it, with the spell's length. (2) `reply.lost`: one row at a run's
terminal when a reply of its own did not reach him for a reason that is not
his barge-in (`fault`, `withheld`), with the run id. Each is a mood cause of
its own under 231's momentum, on a `mood.move` row, sized as 848 sized a
failed tool call.

Doubles: a real SQLite store, the real `ModelGateway` over an
`httpx.MockTransport`, the real `RunEngine` with a scripted gateway and a
`ManualClock`; every order is an event the test sets, never a sleep. No date
literal and no derived day: the mood row is seeded at the wall clock.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib
import time
from typing import Any

import httpx
import pytest
from brain.gateway import (
    GatewayConfig,
    ModelGateway,
    TextDelta,
    TierConfig,
    TierUnavailable,
    TurnRequest,
)
from brain.gateway_voice.floor import FLOOR
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import RemarkHold, SilenceHold
from brain.turn.why import LEDGER_SOURCE
from mind.common import read_state

from mind import mood
from tests.rules.test_534_an_error_on_his_turn_does_not_end_in_silence import (
    HANG,
    ScriptGateway,
    boom,
    his,
)
from tests.rules.test_turn_route import make_engine

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: Read off the module so each arm fails on its own assertion on main.
ENGINE_DOWN_EVENT = getattr(mood, "ENGINE_DOWN_EVENT", "engine.down")
ENGINE_UP_EVENT = getattr(mood, "ENGINE_UP_EVENT", "engine.up")
REPLY_LOST_EVENT = getattr(mood, "REPLY_LOST_EVENT", "reply.lost")
MOVE_EVENT = getattr(mood, "MOVE_EVENT", "mood.move")


def _faults() -> Any:
    from brain.mind_loop import felt_faults

    return felt_faults


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean():
    FLOOR.clear()
    yield
    FLOOR.clear()


def _seed(store: Any) -> float:
    t0 = time.time()
    mood.tick(store, t0, inputs=mood.MoodInputs(present=("ryan",)))
    return t0


def _events(store: Any, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                           order="id")
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


def _moves(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == MOVE_EVENT]


# ------------------------------------------------------------ (1) the spell


@pytest.mark.asyncio
async def test_AN_UNREACHABLE_CONNECT_WRITES_ONE_ENGINE_DOWN_AND_THE_NEXT_RESPONSE_ONE_UP(store):
    _seed(store)
    up = {"serving": False}

    def handle(request: httpx.Request) -> httpx.Response:
        if not up["serving"]:
            raise httpx.ConnectError("All connection attempts failed", request=request)
        body = ('data: {"choices":[{"delta":{"content":"hi"},"finish_reason":"stop"}]}\n\n'
                "data: [DONE]\n\n")
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    kw: dict[str, Any] = {}
    try:
        kw["spells"] = _faults().spell_writer(store)
    except ImportError:
        pass
    gateway = ModelGateway(
        GatewayConfig(a=TierConfig(base_url="http://tier-a.test", served_model_name="a"),
                      b=TierConfig(base_url="http://tier-b.test", served_model_name="b")),
        transport=httpx.MockTransport(handle), **kw)
    req = TurnRequest(tier="a", priority=0, deadline_s=5.0,
                      messages=[{"role": "user", "content": "hello"}], max_tokens=8)

    async def call() -> None:
        async for _ in gateway.stream_turn(req):
            pass

    try:
        for _ in range(3):
            with pytest.raises(TierUnavailable):
                await call()
        downs = _events(store, ENGINE_DOWN_EVENT)
        assert len(downs) == 1, downs
        assert downs[0]["tier"] == "a"
        assert "not answering" in downs[0]["reason"]
        assert _events(store, ENGINE_UP_EVENT) == []
        up["serving"] = True
        await call()
        await call()
        (back,) = _events(store, ENGINE_UP_EVENT)
        assert back["tier"] == "a" and back["spell"] == downs[0]["spell"]
        assert isinstance(back["length_s"], float) and back["length_s"] >= 0.0
    finally:
        await gateway.aclose()
    (move,) = _moves(store)
    assert (move["source"], move["sign"]) == (ENGINE_DOWN_EVENT, -1)
    assert move["dv"] == pytest.approx(mood.TOOL_FAILED[0])


def test_THE_APP_WIRES_THE_SPELLS_TO_THE_STORE():
    """The brain's gateway is built with the spell observer."""
    tree = ast.parse((ROOT / "brain/src/brain/app.py").read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and ast.unparse(n.func) == "ModelGateway"]
    assert calls
    assert all("spells" in {k.arg for k in c.keywords} for c in calls)


# -------------------------------------------------------- (2) a lost reply


class StartedGateway(ScriptGateway):
    """The scripted gateway, telling the test when its request has started."""

    def __init__(self, script) -> None:
        super().__init__(script)
        self.started = asyncio.Event()

    async def _run(self, step):
        self.started.set()
        async for delta in super()._run(step):
            yield delta


def _remark(text: str = "I was thinking about the garden.") -> Turn:
    return Turn(text=text, session_id="reachy", trigger="proactive", via="social")


@pytest.mark.asyncio
async def test_A_RUN_WITHHELD_BY_THE_LINE_CHECK_WRITES_REPLY_LOST_WITHHELD(store):
    _seed(store)
    gateway = ScriptGateway([[TextDelta(text="I am now checking what I should say.")]])
    engine, _sink = make_engine(
        store, gateway, ManualClock(1_000.0), silence=SilenceHold,
        remark_silence=lambda: RemarkHold(speak=lambda _t: True,
                                          check=lambda _rid, _t: "narration"))
    run_id, _ = await engine.submit(_remark())
    await engine.settle()
    (lost,) = _events(store, REPLY_LOST_EVENT)
    assert (lost["run_id"], lost["reason"]) == (run_id, "withheld")
    (move,) = _moves(store)
    assert (move["source"], move["sign"]) == (REPLY_LOST_EVENT, -1)


@pytest.mark.asyncio
async def test_A_LINE_THE_CHECK_PASSES_WRITES_NONE(store):
    _seed(store)
    gateway = ScriptGateway([[TextDelta(text="The tomatoes are nearly ripe.")]])
    engine, _sink = make_engine(
        store, gateway, ManualClock(1_000.0), silence=SilenceHold,
        remark_silence=lambda: RemarkHold(speak=lambda _t: True, check=lambda _rid, _t: ""))
    await engine.submit(_remark())
    await engine.settle()
    assert _events(store, REPLY_LOST_EVENT) == []


@pytest.mark.asyncio
async def test_HIS_BARGE_IN_WRITES_NONE(store):
    _seed(store)
    gateway = StartedGateway([HANG, [TextDelta(text="Yes?")]])
    engine, _sink = make_engine(store, gateway, ManualClock(1_000.0))
    first, _ = await engine.submit(his("tell me a story", 0))
    await gateway.started.wait()
    assert await engine.abort("reachy", first, reason="barge_in", origin="body",
                              drop_queued=True)
    gateway.release.set()
    await engine.settle()
    assert _events(store, REPLY_LOST_EVENT) == []
    assert _moves(store) == []


@pytest.mark.asyncio
async def test_AN_ENGINE_FAULT_ON_HIS_TURN_WRITES_REPLY_LOST_FAULT(store):
    """534's lost line stood in for his reply: a fault."""
    _seed(store)
    gateway = ScriptGateway([boom(), boom()])
    engine, _sink = make_engine(store, gateway, ManualClock(1_000.0))
    run_id, _ = await engine.submit(his("what time is it", 0))
    await engine.settle()
    (lost,) = _events(store, REPLY_LOST_EVENT)
    assert (lost["run_id"], lost["reason"]) == (run_id, "fault")


def test_A_TTS_DROP_AND_THE_TERMINAL_WRITE_ONE_ROW_FOR_ONE_RUN(store):
    _seed(store)
    faults = _faults()
    assert faults.reply_lost(store, "r-849-tts", "fault", cause="tts_unavailable")
    assert not faults.reply_lost(store, "r-849-tts", "fault", cause="lost_line:x")
    assert len(_events(store, REPLY_LOST_EVENT)) == 1


# ------------------------------------------------------ each is a mood cause


def _three_in_a_row(store: Any, feel) -> list[float]:
    t0 = _seed(store)
    moved = []
    for k in range(3):
        at = t0 + 60.0 + k * 120.0
        before = read_state(store, mood.STATE) or {}
        decayed = before["fast_valence"] * mood.half_life_factor(
            at - before["fast_at"], mood.HL_FAST_VALENCE_MIN)
        feel(k, at)
        after = read_state(store, mood.STATE) or {}
        moved.append(decayed - after["fast_valence"])
    return moved


def test_THREE_SPELLS_IN_A_ROW_EACH_MOVE_VALENCE_DOWN_THE_THIRD_MORE(store):
    faults = _faults()
    moved = _three_in_a_row(store, lambda k, at: faults.engine_spell(
        store, {"event": ENGINE_DOWN_EVENT, "tier": "a", "spell": k + 1, "reason": "x"},
        now=at))
    assert all(m > 0.0 for m in moved), moved
    assert moved[2] > moved[0], moved


@pytest.mark.parametrize("reason", ["fault", "withheld"])
def test_THREE_LOST_REPLIES_IN_A_ROW_EACH_MOVE_VALENCE_DOWN_THE_THIRD_MORE(store, reason):
    faults = _faults()
    moved = _three_in_a_row(store, lambda k, at: faults.reply_lost(
        store, f"r-849-{reason}-{k}", reason, now=at))
    assert all(m > 0.0 for m in moved), moved
    assert moved[2] > moved[0], moved

