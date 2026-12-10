"""BRIEF 930 (rider): a stop names the threads it waits for, and the ones it
abandons.

Live 12-10 21:24:37Z: "mind: stopping; awaiting 1 thread(s) in flight", then
"shutdown did not finish inside its 3.0 s budget; last step 'stop.mind',
abandoning the rest" -- and nothing said WHICH thread, of which job, doing
what. `brain.store.holders` now keeps, per thread in flight, the job it was
started under (`holders.job_bound`, bound by the scheduler beside the holder)
and the call it runs (`call_name`), says them at the stop, and logs a thread
the stop is cancelled over (the shutdown's budget) by name with its work.
"""

from __future__ import annotations

import asyncio
import logging
import threading

import pytest
from brain.store import holders

HANG_S = 5.0


def _pending_mood_read(gate: threading.Event) -> str:
    """The work a mind job's thread holds (named in the log)."""
    gate.wait(HANG_S)
    return "read"


async def _one_thread_in_flight(hold: holders.Holder, gate: threading.Event,
                                job: str) -> asyncio.Future:
    with holders.bound(hold), holders.job_bound(job):
        work = asyncio.ensure_future(asyncio.to_thread(_pending_mood_read, gate))
    while hold.in_flight < 1:
        await asyncio.sleep(0.01)
    return work


@pytest.mark.asyncio
async def test_a_stop_with_a_thread_in_flight_names_its_job_and_its_work(caplog):
    holders.install()
    hold = holders.Holder("mind")
    gate = threading.Event()
    work = await _one_thread_in_flight(hold, gate, "mind_mood")
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        stopping = asyncio.create_task(hold.stop())
        await asyncio.to_thread(hold.stopping.wait, HANG_S)
        await asyncio.sleep(0.05)
        gate.set()
        assert await asyncio.wait_for(stopping, HANG_S) == 1
    await work
    said = [r.getMessage() for r in caplog.records
            if "awaiting 1 thread(s) in flight" in r.getMessage()]
    assert said, caplog.text
    assert "mind_mood" in said[0] and "_pending_mood_read" in said[0], said[0]


@pytest.mark.asyncio
async def test_a_thread_the_stop_abandons_is_logged_by_name_with_its_work(caplog):
    holders.install()
    hold = holders.Holder("mind")
    gate = threading.Event()
    work = await _one_thread_in_flight(hold, gate, "mind_taste")
    try:
        with caplog.at_level(logging.INFO, logger="brain.store.holders"):
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(hold.stop(), 0.1)
    finally:
        gate.set()
        await work
    abandoned = [r for r in caplog.records if "abandon" in r.getMessage()]
    assert abandoned, caplog.text
    line = abandoned[0].getMessage()
    assert abandoned[0].levelno >= logging.WARNING
    assert "mind_taste" in line and "_pending_mood_read" in line, line
