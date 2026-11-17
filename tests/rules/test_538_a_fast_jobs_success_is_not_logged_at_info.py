"""BRIEF 538, planning's add-on: a job on a tick of a few seconds or less logs
its SUCCESS at DEBUG, not INFO. Live, `mind_timers` wrote "job mind_timers
success in N ms (fire)" at INFO every second, about 86k lines a day. A
failure still logs at its level; a slow job's success is unchanged.

A real `Scheduler` over a temp-file store and `FakeTime` set from the clock
the run is under; nothing sleeps.
"""

from __future__ import annotations

import datetime as _dt
import logging
from zoneinfo import ZoneInfo

import pytest
from brain.scheduler import FakeTime, JobLedger, JobsFile, JobSpec, Scheduler
from brain.store import Store

pytestmark = pytest.mark.asyncio

TZ = "America/Vancouver"


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def sched(store, specs, handlers) -> Scheduler:
    time = FakeTime(_dt.datetime.now(ZoneInfo(TZ)).replace(microsecond=0))
    return Scheduler(jobs=JobsFile(timezone=TZ, jobs=tuple(specs)), handlers=handlers,
                     ledger=JobLedger(store), time=time)


def lines(caplog, name: str) -> list[tuple[int, str]]:
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name == "brain.scheduler" and f"job {name} " in r.getMessage()]


async def _ok():
    return None


async def _boom():
    raise RuntimeError("the store is gone")


async def test_a_ONE_SECOND_jobs_success_is_NOT_logged_at_INFO_and_its_FAILURE_is(store, caplog):
    caplog.set_level(logging.DEBUG, logger="brain.scheduler")
    fast = JobSpec(name="fast", every_s=1, handler="fast")
    broke = JobSpec(name="broke", every_s=1, handler="broke")
    s = sched(store, [fast, broke], {"fast": _ok, "broke": _boom})
    s.arm()

    assert (await s.run_job("fast")).status == "success"
    got = lines(caplog, "fast")
    assert got and all(level < logging.INFO for level, _ in got), got
    assert any("success" in text for _, text in got)

    assert (await s.run_job("broke")).status == "error"
    assert any(level >= logging.INFO and "error" in text for level, text in lines(caplog, "broke"))


async def test_a_TEN_MINUTE_jobs_success_is_logged_at_INFO_as_before(store, caplog):
    caplog.set_level(logging.DEBUG, logger="brain.scheduler")
    slow = JobSpec(name="slow", every_s=600, handler="slow")
    s = sched(store, [slow], {"slow": _ok})
    s.arm()
    assert (await s.run_job("slow")).status == "success"
    assert any(level == logging.INFO and "success" in text
               for level, text in lines(caplog, "slow"))
