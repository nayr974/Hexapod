"""BRIEF 951: a job still queued is dropped, not awaited; a cancel leaves the book.

`docs/architecture/personality.md` section 3 (the stop order). Live 12-11
08:29:05Z "mind: stopping; awaiting 1 thread(s) in flight: mind_rest_beats
(rest_beats, queued for 2018.8s, not started)", then "stop abandoned" at the
3.0 s budget. 2,018.8 s earlier (07:55:21Z) the scheduler's 5 s cap cancelled
a `mind_rest_beats` run whose `to_thread` call was still in the default
executor's queue: the cancel reached the executor's future, the work item was
skipped, and the holder's book (cleared only in the worker's `finally`) kept
it in flight for good. The stop then awaited a ghost.

Now a submission cancelled before it starts leaves the book at once (said at
INFO by name), and a stop cancels what has not started (each dropped by name
at INFO) and awaits only the running.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

import pytest
from brain.store import holders

HANG_S = 5.0
#: The stop's budget here (the live shutdown's is 3.0 s).
BUDGET_S = 1.0
#: The job's deadline here (the live `mind_rest_beats` cap is 5 s).
DEADLINE_S = 0.2


async def _until(cond: Any) -> None:
    deadline = time.monotonic() + HANG_S
    while not cond():
        assert time.monotonic() < deadline
        await asyncio.sleep(0.01)


def _blocked(other: holders.Holder, gate: threading.Event) -> asyncio.Future[Any]:
    """The executor's one thread held by another holder's job."""
    with holders.bound(other):
        return asyncio.ensure_future(asyncio.to_thread(gate.wait, HANG_S))


@pytest.mark.asyncio
async def test_a_queued_job_at_the_stop_is_dropped_inside_the_budget(caplog):
    """The executor's one thread is busy; the mind's job waits in the queue;
    the stop begins. The job is cancelled and logged by name (dropped), the
    stop awaits nothing and returns inside its budget, and the job never runs.
    On 31ddfe516 the stop awaited it to the budget."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    other, hold = holders.Holder("views"), holders.Holder("mind")
    gate, ran = threading.Event(), threading.Event()
    busy = _blocked(other, gate)
    with holders.bound(hold), holders.job_bound("mind_rest_beats"):
        work = asyncio.ensure_future(asyncio.to_thread(ran.set))
    await asyncio.sleep(0.05)
    assert "not started" in hold.in_flight_work()
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        began = time.monotonic()
        try:
            awaited = await asyncio.wait_for(hold.stop(), BUDGET_S)
        finally:
            gate.set()
        took = time.monotonic() - began
    assert awaited == 0, caplog.text
    assert took < BUDGET_S
    assert hold.in_flight == 0 and hold.in_flight_work() == ""
    dropped = [r for r in caplog.records if "dropped" in r.getMessage()]
    assert dropped and all(r.levelno == logging.INFO for r in dropped), caplog.text
    assert "mind_rest_beats" in dropped[0].getMessage()
    assert "awaiting" not in caplog.text, caplog.text
    with pytest.raises(holders.HolderStopped):  # as a call refused at the stop
        await work
    await busy
    await asyncio.sleep(0.05)
    assert not ran.is_set()


@pytest.mark.asyncio
async def test_a_job_cancelled_at_its_deadline_before_it_starts_leaves_the_book(caplog):
    """The 07:55:21Z shape: a job's deadline (the scheduler's cap) cancels it
    while it is still queued behind another holder's thread. Its holder's book
    is empty at once, the next run is not behind it, and the stop awaits
    nothing. On 31ddfe516 the entry stayed `not started` for good."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    other, hold = holders.Holder("views"), holders.Holder("mind")
    gate, ran = threading.Event(), threading.Event()
    busy = _blocked(other, gate)
    await asyncio.sleep(0.05)  # the other holder's job has the one thread
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        with holders.bound(hold), holders.job_bound("mind_rest_beats"):
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(asyncio.to_thread(ran.set), DEADLINE_S)
        assert hold.in_flight == 0, hold.in_flight_work()
        assert hold.in_flight_work() == ""
        gate.set()
        await busy
        with holders.bound(hold), holders.job_bound("mind_rest_beats"):
            assert await asyncio.wait_for(asyncio.to_thread(lambda: "next"), HANG_S) == "next"
        assert await asyncio.wait_for(hold.stop(), BUDGET_S) == 0
    assert not ran.is_set()
    dropped = [r for r in caplog.records if "dropped" in r.getMessage()]
    assert dropped and dropped[0].levelno == logging.INFO, caplog.text
    assert "mind_rest_beats" in dropped[0].getMessage()
