"""BRIEF 908: two leftovers (`docs/rules/turn-latency-invariants.md`, and
`docs/architecture/personality.md` section 3's stop order).

(a) The last agenda loads on the loop. A relief deliberation's landing
(`Activities._relief` -> `_relief_landed`) offered its converse bid
(`_converse` -> `_bid` -> `agenda.offer` -> `agenda.load`) and matched a
research title (`_enrich` -> `topics.match` -> `read_curiosities`) on the
loop, and read the goals there. 618's split: the landing's reads and writes
on a worker, then the goal step's task started on the loop from their result.

(b) gx10-1 brain.log 2026-12-09 03:14:27,793: "shutdown did not finish inside
its 3.0 s budget; last step 'stop.warm_memory'", the first overrun since 892.
905's warm reads its live blocks on a worker (`assembly.read_ambient`); a
warm cancelled at the stop left that thread running, no holder's. It is the
warm's work now (`Brain._warm_reads`, the holder `warm`), awaited at the
`warm` step inside the budget, and refused once that stop has begun.

No test here orders anything by a sleep: each waits on an event it sets.
"""

from __future__ import annotations

import asyncio
import time
import types
from typing import Any

import pytest
from brain.context.assembly import read_ambient
from brain.store import Store, holders
from brain.store.read_ahead import on_the_loop

from mind import agenda, goals, relief, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_892_nothing_reads_the_store_after_it_closes import (
    HANG_S,
    KEYS,
    _bare_brain,
    _Reader,
)

NOW = 1_765_000_000.0
WARM_TEXT = "(warm)"


@pytest.fixture()
def store(tmp_path):
    """892's store: the three state rows its reader reads."""
    with Store.open(tmp_path / "hexapod.db") as handle:
        for key in KEYS:
            handle.set("state", key, {"json": {"k": key}}, writer="t908")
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


class Jobs:
    """The reflective faculties as `_relief` and `_step` use them."""

    def __init__(self) -> None:
        self.stepped: list[str] = []

    def goal_step_due(self, now: float) -> tuple[bool, str, float]:
        return True, "", 0.0

    async def run_goal_step(self, goal_id: str, *, by: str = "") -> dict[str, Any]:
        self.stepped.append(goal_id)
        return {"goal": goal_id, "by": by}


async def _land(store: Any, got: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """`Activities._relief` over one finished deliberation."""
    from brain.mind_loop import activities as act

    task = act.Activities(types.SimpleNamespace(store=store, reflective=Jobs(),
                                                now=lambda: NOW))
    task._relief_asked_at = NOW
    task._relief_t0 = time.monotonic()
    done = asyncio.get_running_loop().create_future()
    done.set_result({"outcome": "ran", "decided": True, **got})
    task._relief_task = done
    out = await task._relief(act.Readings(research_wired=True, research_quiet=True), NOW)
    return task, out


# ---- (a) the landing's reads, off the loop ----------------------------------


@pytest.mark.asyncio
async def test_a_converse_landing_offers_its_bid_off_the_loop(store, monkeypatch):
    """RED before 908: `_converse` -> `_bid` -> `agenda.offer` -> `agenda.load`
    ran on the loop."""
    loads = Spy(agenda.load)
    monkeypatch.setattr(agenda, "load", loads)
    _task, out = await _land(store, {"choice": relief.CONVERSE, "topic": "barn owls"})
    assert "offered a bid" in out["relief"]["acted"], out
    assert loads.on_loop == 0 and loads.off_loop >= 1, (loads.on_loop, loads.off_loop)
    items = agenda.load(store).get("items") or ()
    assert any("barn owls" in str(i.get("subject") or i.get("text") or i) for i in items)


@pytest.mark.asyncio
async def test_a_research_landing_matches_its_topic_off_the_loop(store, monkeypatch):
    """RED before 908: `_enrich` -> `topics.match` -> `read_curiosities` ran
    on the loop."""
    reads = Spy(residents.read_curiosities)
    monkeypatch.setattr(residents, "read_curiosities", reads)
    _task, out = await _land(store, {"choice": relief.RESEARCH, "title": "barn owls",
                                     "plan": ["read about them", "write it down"]})
    assert "set out to research" in out["relief"]["acted"], out
    assert reads.on_loop == 0 and reads.off_loop >= 1, (reads.on_loop, reads.off_loop)


@pytest.mark.asyncio
async def test_a_goal_step_is_started_on_the_loop_from_the_landings_result(store, monkeypatch):
    """RED before 908: the goals were read on the loop. The step's task is
    still started, on the loop, from what the worker found."""
    made = goals.create_enrichment(store, choice=relief.MAKE, title="a poem",
                                   why="to make", plan=["draft", "finish"], now=NOW)
    assert made is not None
    loaded = Spy(goals.load)
    monkeypatch.setattr(goals, "load", loaded)
    task, out = await _land(store, {"choice": relief.MAKE, "title": "a poem"})
    assert "working on a poem" in out["relief"]["acted"], out
    assert loaded.on_loop == 0 and loaded.off_loop >= 1, (loaded.on_loop, loaded.off_loop)
    assert isinstance(task._stepping, asyncio.Task), task._stepping
    assert (await asyncio.wait_for(task._stepping, HANG_S))["goal"] == made["id"]
    assert task.mind.reflective.stepped == [made["id"]]


# ---- (b) the warm's reads at the stop ---------------------------------------


def _warm_reads(brain_: Any):
    """The warm's reads as `warm_prefix` takes them; before 908, 905's own
    call (`read_ambient` in the warm's task, no holder's)."""
    reads = getattr(brain_, "_warm_reads", None)
    if reads is not None:
        return reads
    return lambda session: read_ambient(brain_.assembler, WARM_TEXT, session_id=session)


@pytest.mark.asyncio
async def test_a_warm_read_in_flight_at_shutdown_finishes_before_stop_store(store, monkeypatch):
    """A warm cancelled at the stop while its reads run on their worker: the
    `warm` step awaits that thread, so the reads are made before the store
    closes, inside the budget, and none runs on a closed database."""
    holders.install()
    reader = _Reader(store)
    brain_ = _bare_brain(store)
    brain_.assembler = types.SimpleNamespace(
        take_ahead=lambda session_id, user_text="": (reader.read(), {})[1])
    warm = asyncio.create_task(_warm_reads(brain_)("s908"))
    assert await asyncio.to_thread(reader.started.wait, HANG_S)
    warm.cancel()  # the warm, cancelled at the stop's `warm` step
    await asyncio.gather(warm, return_exceptions=True)
    reader.arm(monkeypatch)
    began = time.monotonic()
    await asyncio.wait_for(brain_.shutdown(), HANG_S)
    assert reader.errors == [], reader.errors
    assert reader.order == [*KEYS, "close"], reader.order
    assert time.monotonic() - began < brain_.config.shutdown_timeout_s


@pytest.mark.asyncio
async def test_a_warm_read_once_the_stop_has_begun_is_refused(store):
    """Once the `warm` step has begun, a warm's read is refused, never
    attempted on the store, and the warm ends there (no build on the loop)."""
    holders.install()
    brain_ = _bare_brain(store)
    taken: list[str] = []
    brain_.assembler = types.SimpleNamespace(
        take_ahead=lambda session_id, user_text="": taken.append(session_id) or {})
    await asyncio.wait_for(brain_.shutdown(), HANG_S)
    with pytest.raises(holders.HolderStopped):
        await _warm_reads(brain_)("s908")
    assert taken == []
