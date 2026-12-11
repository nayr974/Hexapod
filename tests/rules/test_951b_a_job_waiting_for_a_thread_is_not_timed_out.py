"""BRIEF 951b (rider): a job's cap counts its OWN work, not its wait for a thread.

`docs/architecture/personality.md` section 3. Live 12-11 07:55:21Z "job
mind_rest_beats timed out after 5s; cancelled": its `to_thread` call never
reached a thread (the 08:29:05Z stop still read it "not started"). The wait
in the loop's default executor's queue was charged to the job's cap as its
own work, so a busy box cancelled a 20 ms beat. Since 580 the cap's clock
stops while the job's meter says it waits (the mind lock, the speech hold);
now a wait for an executor thread is one of those waits, and the cap's line
says it ("of its own work (after waiting N s on an executor thread)").

No hard outer bound exists on a waiting job today (580's cap has none), so
none is added: the stop drops a still-queued job (951).

Real seconds, a real `Scheduler` over `RealTime` and a SQLite store in
`tmp_path`; the executor has one thread, held by another job.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

import pytest
from brain.scheduler import JobLedger, JobsFile, JobSpec, RealTime, Scheduler
from brain.store import Store, holders

TZ = "America/Vancouver"
HANG_S = 15.0


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def _scheduler(store, spec: JobSpec, handler) -> Scheduler:
    return Scheduler(jobs=JobsFile(timezone=TZ, jobs=(spec,)),
                     handlers={spec.name: handler}, ledger=JobLedger(store),
                     time=RealTime(TZ))


async def _hold_the_thread(gate: threading.Event) -> asyncio.Future[bool]:
    """The executor's one thread, held by another holder's job."""
    with holders.bound(holders.Holder("views")):
        busy = asyncio.ensure_future(asyncio.to_thread(gate.wait, HANG_S))
    await asyncio.sleep(0.05)
    return busy


@pytest.mark.asyncio
async def test_a_job_that_waits_6s_for_a_thread_and_runs_20ms_is_not_timed_out(store):
    """Waits 6 s for the executor's one thread, then runs 20 ms: at a 5 s
    cap it succeeds. On 40076dd1d it was cancelled at 5 s, never run."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    gate, ran = threading.Event(), threading.Event()
    busy = await _hold_the_thread(gate)
    loop.call_later(6.0, gate.set)

    def beat() -> dict[str, bool]:
        time.sleep(0.02)
        ran.set()
        return {"beat": True}

    async def job():
        return await asyncio.to_thread(beat)

    sched = _scheduler(store, JobSpec(name="mind_rest_beats", every_s=10, wall_cap_s=5),
                       job)
    began = time.monotonic()
    result = await sched.run_job("mind_rest_beats")
    assert result.status == "success", result.detail
    assert ran.is_set()
    assert time.monotonic() - began >= 5.5
    await busy


@pytest.mark.asyncio
async def test_a_job_over_its_cap_of_its_own_work_says_it_waited_for_a_thread(store, caplog):
    """Waits 0.5 s for a thread, then runs past its 0.3 s cap of its own
    work: cancelled, and its line says the wait apart from the work."""
    loop = asyncio.get_running_loop()
    loop.set_default_executor(holders.HeldExecutor(max_workers=1))
    gate, stop = threading.Event(), threading.Event()
    busy = await _hold_the_thread(gate)
    loop.call_later(0.5, gate.set)

    async def job():
        return await asyncio.to_thread(stop.wait, HANG_S)

    sched = _scheduler(store, JobSpec(name="mind_rest_beats", every_s=10, wall_cap_s=0.3),
                       job)
    with caplog.at_level(logging.WARNING, logger="brain.scheduler"):
        began = time.monotonic()
        try:
            result = await sched.run_job("mind_rest_beats")
        finally:
            stop.set()
    took = time.monotonic() - began
    assert result.status == "error", result.detail
    assert "of its own work" in result.detail, result.detail
    assert "on an executor thread" in result.detail, result.detail
    assert took >= 0.75, took
    await busy
