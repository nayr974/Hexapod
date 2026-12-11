"""BRIEF 939 (rider): a stopping holder refuses new work.

`docs/architecture/personality.md` section 3 (the stop order). Live 12-11
00:26:54Z "warm_memory: stopping; awaiting 1 thread(s) in flight: warm_memory
(WarmMemory.refresh, 0.0s)", then 00:26:57Z "stop abandoned ...
WarmMemory.refresh, 3.0s": a refresh submitted as the stop began reached its
thread after it and ran the whole budget. Now a job reaching its thread after
its holder's stop began is declined (never run, said at INFO), a running
refresh ends at its next step, and the stop's lines tell a job's time queued
from its time running (23:31:33Z mind_inner_life, BgeSmallEmbedder.encode,
22.2 s: queued or running, the line could not say).
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
from typing import Any

import pytest
from brain.context.warm_memory import WarmMemory
from brain.store import holders

HANG_S = 5.0
#: The stop's budget here (the live shutdown's is 3.0 s); each fake read
#: takes READ_S, so a refresh reading all three keys passes it.
BUDGET_S = 1.0
READ_S = 0.5
KEYS = ("fact.a", "fact.b", "fact.c")


class _SlowStore:
    """A store double: each state read takes READ_S and is recorded."""

    def __init__(self, first: threading.Event | None = None,
                 gate: threading.Event | None = None) -> None:
        self.read: list[str] = []
        self.first, self.gate = first, gate

    def get(self, table: str, key: str) -> dict[str, Any]:
        self.read.append(key)
        if self.first is not None and len(self.read) == 1:
            self.first.set()
            assert self.gate is not None
            self.gate.wait(HANG_S)
        time.sleep(READ_S)
        return {"json": {"text": f"the fact {key}"}, "updated_at": "x"}

    def query(self, *_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    def append(self, *_a: Any, writer: str, **_k: Any) -> None:  # production signature
        return None


def _marked(store: _SlowStore) -> WarmMemory:
    warm = WarmMemory(store)
    warm._loaded = True
    warm._dirty = set(KEYS)
    return warm


async def _until(cond: Any) -> None:
    deadline = time.monotonic() + HANG_S
    while not cond():
        assert time.monotonic() < deadline
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_a_refresh_queued_when_the_stop_begins_does_not_run(caplog):
    """The executor's one thread is busy (another holder's job); the refresh
    is submitted and waits in the queue; the stop begins; the thread frees.
    The refresh is declined, never read, and the stop is inside its budget.
    On cf8a07e59 it ran its three reads (1.5 s) past the 1.0 s budget."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    other, hold = holders.Holder("mind"), holders.Holder("warm_memory")
    gate = threading.Event()
    store = _SlowStore()
    warm = _marked(store)
    with holders.bound(other):
        busy = asyncio.ensure_future(asyncio.to_thread(gate.wait, HANG_S))
    with holders.bound(hold), holders.job_bound("warm_memory"):
        refresh = asyncio.ensure_future(asyncio.to_thread(warm.refresh))
    await _until(lambda: hold.in_flight == 1 and other.in_flight == 1)
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        began = time.monotonic()
        stopping = asyncio.create_task(hold.stop())
        await _until(hold.stopping.is_set)
        gate.set()
        #: BRIEF 951: a job still queued at the stop is dropped (cancelled,
        #: said by name at INFO), not awaited: the stop awaits 0 threads.
        assert await asyncio.wait_for(stopping, BUDGET_S) == 0
        took = time.monotonic() - began
    await busy
    with pytest.raises(holders.HolderStopped):
        await refresh
    assert store.read == [], store.read
    assert took < BUDGET_S, took
    said = [r for r in caplog.records if "dropped" in r.getMessage()
            and "WarmMemory.refresh" in r.getMessage()]
    assert said and said[0].levelno == logging.INFO, caplog.text


@pytest.mark.asyncio
async def test_a_running_refresh_ends_at_its_next_step_after_the_stop(caplog):
    """A refresh reading its first key when the stop begins reads no other:
    the stop waits one read, inside its budget. On cf8a07e59 it read all
    three (1.5 s) and the stop passed the budget."""
    holders.install()
    hold = holders.Holder("warm_memory")
    first, gate = threading.Event(), threading.Event()
    store = _SlowStore(first, gate)
    warm = _marked(store)
    with holders.bound(hold), holders.job_bound("warm_memory"):
        refresh = asyncio.ensure_future(asyncio.to_thread(warm.refresh))
    await asyncio.to_thread(first.wait, HANG_S)
    with caplog.at_level(logging.INFO, logger="brain.context.warm_memory"):
        began = time.monotonic()
        stopping = asyncio.create_task(hold.stop())
        await _until(hold.stopping.is_set)
        gate.set()
        assert await asyncio.wait_for(stopping, BUDGET_S) == 1
        took = time.monotonic() - began
    assert await refresh == 0
    assert len(store.read) == 1, store.read
    assert took < BUDGET_S, took
    assert warm.counters["refreshes"] == 0
    assert "the stop began" in caplog.text, caplog.text


@pytest.mark.asyncio
async def test_a_job_that_queued_says_its_queued_time_apart_from_its_running(caplog):
    """A job waits ~0.4 s behind another holder's, then runs ~0.3 s: the
    stop's awaiting line says both, and the running clock is from its start
    (on cf8a07e59 the line said one number, from the submit: ~0.7 s)."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    other, hold = holders.Holder("views"), holders.Holder("mind")
    gate, ran, done = threading.Event(), threading.Event(), threading.Event()

    def encode() -> str:
        ran.set()
        done.wait(HANG_S)
        return "vectors"

    with holders.bound(other):
        busy = asyncio.ensure_future(asyncio.to_thread(gate.wait, HANG_S))
    with holders.bound(hold), holders.job_bound("mind_inner_life"):
        work = asyncio.ensure_future(asyncio.to_thread(encode))
    await asyncio.sleep(0.4)
    gate.set()
    await _until(ran.is_set)  # not a thread: the executor's one is the job's
    await asyncio.sleep(0.3)
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        stopping = asyncio.create_task(hold.stop())
        await _until(lambda: "awaiting" in caplog.text)
        done.set()
        assert await asyncio.wait_for(stopping, HANG_S) == 1
    await busy
    assert await work == "vectors"
    [line] = [r.getMessage() for r in caplog.records if "awaiting 1 thread(s)" in r.getMessage()]
    found = re.search(r"mind_inner_life \([^,]*encode, "
                      r"queued for ([\d.]+)s, running for ([\d.]+)s\)", line)
    assert found, line
    queued, running = float(found.group(1)), float(found.group(2))
    assert 0.3 <= queued < 0.7, line
    assert 0.2 <= running < 0.6, line


def test_a_job_not_yet_started_says_so():
    """A job still in the queue at the stop is `not started`, its queued time
    its only clock."""
    hold = holders.Holder("warm_memory")
    serial = hold.enter("warm_memory", "WarmMemory.refresh")
    assert serial is not None
    assert re.fullmatch(r"warm_memory \(WarmMemory\.refresh, queued for [\d.]+s, not started\)",
                        hold.in_flight_work()), hold.in_flight_work()
    assert hold.start(serial) is True
    assert "running for" in hold.in_flight_work()
    hold.stopping.set()
    assert hold.enter("warm_memory", "WarmMemory.refresh") is None
    assert hold.start(serial) is False
