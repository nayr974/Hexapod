"""BRIEF 910, rider: 898's overheard-talk reading ran ON THE LOOP.

gx10-1 2026-12-09 06:21:28Z: "loop watch: the event loop was held 210 ms
(task social-moment) in epoch (common.py:1231); stack: common.py:1231 epoch
<- overheard_talk.py:230 read_spans ...". The call path: `MomentTask.
_tick_read_ahead` -> `tick` (on the loop) -> `Gate._dampers` ->
`_overheard_damper` -> `overheard_talk.damper_now` -> `reading` ->
`read_spans`: its store reads were served by the read-ahead (898's
`hold_ahead`), but the reading itself (an `epoch` parse of up to 600 turns
and 1,200 marks, each turn's mark found) was made on the loop.

Now `Gate.ahead_of_tick` makes the reading on the moment's worker thread
(`overheard_talk.reading`) and the tick only weighs it at its own instant
(`overheard_talk.damper_of`): the same number.
"""

from __future__ import annotations

import asyncio
import types
from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import overheard_talk
from brain.store import Store
from brain.store.read_ahead import ReadAhead, on_the_loop

from tests.rules.test_898_overheard_talk_weighs_on_speaking_first import (
    _anchor,
    _room_talk,
)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    """A real `Store` on tmp_path. Never the live one."""
    monkeypatch.delenv("BRAIN_SESSION_ID", raising=False)
    with Store.open(tmp_path / "bench-910.db") as handle:
        yield handle


class Spy:
    """Counts the calls made on the loop and off it."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.on_loop = 0
        self.off_loop = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if on_the_loop():
            self.on_loop += 1
        else:
            self.off_loop += 1
        return self.real(*args, **kwargs)


def _gate(store: Any, wall: float, now: list[float]) -> Any:
    moment = moment_mod.Moment(store, clock=lambda: now[0], wall=lambda: wall)
    return moment_mod.Gate(store, moment, clock=lambda: now[0], wall=lambda: wall, rng=None)


def _weigh(gate: Any, now: float) -> tuple[float, str]:
    return gate._dampers(now=now, muted=False, unmuted_at=None, speaking=False,
                         his_turn=False, overheard=True)


@pytest.mark.asyncio
async def test_the_overheard_reading_is_made_off_the_loop_and_weighs_the_same(
        store, monkeypatch):
    """RED before 910: `read_spans` ran inside the tick, on the loop."""
    wall = _anchor(store)
    _room_talk(store, wall, minutes=10.0)
    want = _weigh(_gate(store, wall, [1000.0]), 1000.0)
    assert want[0] > 0.0 and want[1] == overheard_talk.DAMPER_WHY, want

    spans = Spy(overheard_talk.read_spans)
    monkeypatch.setattr(overheard_talk, "read_spans", spans)
    ahead = ReadAhead(store)
    now = [1000.0]
    gate = await asyncio.to_thread(_gate, ahead, wall, now)  # as `app.py` builds it
    got = []
    for _ in range(3):
        now[0] += 1.0
        got.append(await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
            _store=ahead, _gate=gate, _before_tick=lambda: None,
            tick=lambda: _weigh(gate, now[0]))))
    assert spans.on_loop == 0, f"the overheard reading ran on the loop {spans.on_loop}x"
    assert spans.off_loop >= 3, spans.off_loop
    assert got == [want] * 3, (got, want)
