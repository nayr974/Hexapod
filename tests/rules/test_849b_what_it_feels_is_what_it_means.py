"""Brief 849b: what 849 feels, narrowed to what it means.

(1) `reply.lost` `withheld` only when the line's checks REFUSED a line it meant
to say (690's checks, 803's day check and the rest of `l4.unspeakable`), never
when the remark hold trims by its length bound or drops an afterthought:
those are ordinary shaping and get no row. (2) Inside an engine-down spell the
spell is the one felt cause: 842's offline notice and acks write no
`reply.lost`, so a spell is felt once however many turns fall in it.

Doubles: a real SQLite store, the real `RunEngine` with 842's scripted down
gateway (telling its spell edges as the real gateway does, to 849's writer)
and a `ManualClock` advanced by hand; no sleep. No date literal and no derived
day: the mood row is seeded at the wall clock.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.gateway import TextDelta, TierUnavailable
from brain.gateway_voice.floor import FLOOR
from brain.mind_loop import felt_faults
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import RemarkHold, SilenceHold
from brain.turn.why import LEDGER_SOURCE

from mind import mood
from tests.rules.test_534_an_error_on_his_turn_does_not_end_in_silence import (
    ScriptGateway,
    his,
    one_turn,
)
from tests.rules.test_842_his_turn_with_the_engine_down import DOWN, OFFLINE_ACK, OFFLINE_NOTICE
from tests.rules.test_turn_route import make_engine, turns_of


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean():
    FLOOR.clear()
    yield
    FLOOR.clear()


def _seed(store: Any) -> None:
    mood.tick(store, time.time(), inputs=mood.MoodInputs(present=("ryan",)))


def _events(store: Any, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                           order="id")
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


def _moves(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == mood.MOVE_EVENT]


def _remark() -> Turn:
    return Turn(text="I was thinking about the garden.", session_id="reachy",
                trigger="proactive", via="social")


async def _one_remark(store: Any, text: str, hold) -> None:
    engine, _sink = make_engine(store, ScriptGateway([[TextDelta(text=text)]]),
                                ManualClock(1_000.0), silence=SilenceHold, remark_silence=hold)
    await engine.submit(_remark())
    await engine.settle()


# ----------------------------------------------- (1) shaping is not a refusal


@pytest.mark.asyncio
async def test_A_LENGTH_BOUND_TRIM_WRITES_NO_REPLY_LOST(store):
    _seed(store)
    await _one_remark(store, "A long line. " * 60, lambda: RemarkHold(
        speak=lambda _t: False, check=lambda _rid, _t: ""))
    assert [r["role"] for r in turns_of(store, "assistant")] == ["assistant"]
    assert _events(store, mood.REPLY_LOST_EVENT) == []
    assert _moves(store) == []


@pytest.mark.asyncio
async def test_A_DROPPED_AFTERTHOUGHT_WRITES_NO_REPLY_LOST(store):
    _seed(store)

    def hold() -> RemarkHold:
        made = RemarkHold(speak=lambda _t: True, check=lambda _rid, _t: "")
        made.guard = lambda _t: True  # 646's drop: nothing worth adding
        return made

    await _one_remark(store, "Also, the garden.", hold)
    assert _events(store, mood.REPLY_LOST_EVENT) == []
    assert _moves(store) == []


@pytest.mark.asyncio
async def test_A_LINE_ITS_CHECKS_REFUSE_STILL_WRITES_WITHHELD(store):
    _seed(store)
    await _one_remark(store, "I am now checking what I should say.", lambda: RemarkHold(
        speak=lambda _t: True, check=lambda _rid, _t: "narration"))
    (lost,) = _events(store, mood.REPLY_LOST_EVENT)
    assert lost["reason"] == mood.LOST_WITHHELD


# --------------------------------------------- (2) the spell is the one cause


class SpellGateway(ScriptGateway):
    """842's down gateway, telling its spell's edges as `ModelGateway` does
    (`engine.down` at the refused connect that opens it, `engine.up` at the
    next response) to 849's writer."""

    def __init__(self, script, store: Any) -> None:
        super().__init__(script)
        self.spell: int | None = None
        self.spells = 0
        self.tell = felt_faults.spell_writer(store)

    def engine_down(self, tier: str = "a") -> int | None:
        return self.spell

    async def _run(self, step):
        if isinstance(step, TierUnavailable):
            if self.spell is None:
                self.spells += 1
                self.spell = self.spells
                self.tell({"event": mood.ENGINE_DOWN_EVENT, "tier": "a", "spell": self.spell,
                           "reason": str(step)})
            raise step
        if self.spell is not None:
            self.tell({"event": mood.ENGINE_UP_EVENT, "tier": "a", "spell": self.spell,
                       "length_s": 48.0})
            self.spell = None
        async for delta in super()._run(step):
            yield delta


@pytest.mark.asyncio
async def test_A_SPELL_WITH_ONE_NOTICE_AND_THREE_ACKS_IS_FELT_ONCE(store):
    _seed(store)
    down = [TierUnavailable(DOWN, tier="a") for _ in range(4)]
    gateway = SpellGateway([*down, [TextDelta(text="I'm back.")]], store)
    clock = ManualClock(1_000.0)
    engine, _sink = make_engine(store, gateway, clock)
    engine.quiet_ack = lambda run: None
    for i in range(5):
        await one_turn(engine, his(f"hello {i}", i))
        clock.advance(12.0)

    said = [r["text"] for r in turns_of(store, "assistant")]
    assert said[:4] == [OFFLINE_NOTICE] + [OFFLINE_ACK] * 3, said
    assert len(_events(store, mood.ENGINE_DOWN_EVENT)) == 1
    assert len(_events(store, mood.ENGINE_UP_EVENT)) == 1
    assert _events(store, mood.REPLY_LOST_EVENT) == []
    assert [m["source"] for m in _moves(store)] == [mood.ENGINE_DOWN_EVENT]
