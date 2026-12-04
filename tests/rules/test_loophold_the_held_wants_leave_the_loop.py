"""loophold: the mull's held wants are worked out off the loop (decision 216).

Live on gx10-1 after the 2026-12-03 23:43:28Z restart, `brain.loop_watch`
named the social moment's tick holding the event loop up to 405 ms at a time,
113 of 114 lines under `inner_life.held_wants` <- `goals.day_want` <-
`risen_interest` <- `_carried` (`subject.words`, `stem`, `_initials_of`,
`interests.parted`, `common.slug`) <- `MomentTask._mull_candidates` <- `_drain`
<- `tick`. The read-ahead served the reads; the CPU work of matching every
risen interest against every open goal still ran in the tick, on the loop.

THE FIX: `MomentTask._before_tick` (the prefetch's worker thread) works the
held wants out ahead, and the tick's `_mull_candidates` takes that answer.

DOUBLES ONLY: 557's rig (a real `Store` under tmp_path, the read-ahead over
490's read spy, a task built as `app.py` builds it). Assertions are about the
thread a call ran on and the answer it gave, never a duration.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from brain.mind_loop import inner_life
from brain.store import Store

from mind import goals
from tests.rules.test_557_the_social_moment_reads_the_store_off_the_loop import SESSION, _rig


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-loophold.db") as handle:
        yield handle


@pytest.mark.asyncio
async def test_the_held_wants_are_worked_out_off_the_loop_and_reach_the_mull(
        store, monkeypatch) -> None:
    """Ticks through `MomentTask._tick_read_ahead` with an opening, a
    stepless focus goal (a held want), a turn of his and a person in the
    scene: `held_wants` and `goals.day_want` never run on the loop thread, and
    the mull candidate the tick drains still carries the held want's key, the
    same answer `held_wants` gives over the plain store. RED before loophold:
    `_mull_candidates` called `held_wants` inside the tick, on the loop."""
    si, slow, ahead, task, now, wall = await _rig(store)
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "let us water the balcony plants tonight"},
                 writer="test")
    state = goals.load(store)
    goal = goals.mint(state, title="sleeve the magic gathering deck", now=wall(),
                      next_step="")
    assert goal is not None and goals.needs_step(goal)
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=wall())
    si.scene_row(store, wall=wall())
    loop_thread = threading.get_ident()
    on_loop: list[str] = []
    ran: list[str] = []

    def spied(module: Any, name: str) -> None:
        real = getattr(module, name)

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            ran.append(name)
            if threading.get_ident() == loop_thread:
                on_loop.append(name)
            return real(*args, **kwargs)

        monkeypatch.setattr(module, name, wrapped)

    spied(inner_life, "held_wants")
    spied(goals, "day_want")
    drained: list[list[str]] = []
    real_mull = task._mull_candidates

    def mull(scene: Any, at: float) -> list[Any]:
        got = real_mull(scene, at)
        drained.extend(list((c.meta or {}).get("wants") or ()) for c in got)
        return got

    task._mull_candidates = mull
    for _ in range(3):
        si.an_opening(store, wall=wall())
        await task._tick_read_ahead()
        now[0] += 300.0
        si.scene_row(store, wall=wall())
    assert "held_wants" in ran, "the held wants were never worked out"
    assert not on_loop, f"the held wants ran on the loop thread: {on_loop}"
    plain = [k for k, v in inner_life.held_wants(store, wall()) if v > 0.0]
    assert f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}" in plain, plain
    assert drained, "no mull candidate was drained"
    assert all(set(plain) <= set(w) for w in drained), (plain, drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
