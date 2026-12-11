"""BRIEF 892: nothing reads the store after it closes (`docs/architecture/
personality.md` section 3; 878's hole).

gx10-1 brain.log 2026-12-08: 04:25:31,510 "scheduler stopped"; ,534 WARNING
"state mind.goals could not be read", ,537 "mind.opinions" and "mind.people",
each "Cannot operate on a closed database." from `store.get` <- `read_state`
(the traceback cut there); ,561 "brain stopped", last step 'stop.store'.
Goals, opinions, his page, in that order: `ask_worth.held`, run by
`asyncio.to_thread` from the inner life's job -- a job `MindLoop.attach`
registered through `inner_life.register_jobs`, which 878's `_hold_threads`
never saw, so its thread was no holder's and ran on through `stop.store`.

No test here orders anything by a sleep: each waits on an event it sets.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import types

import pytest
from brain.app import Brain, Config
from brain.scheduler import JobLedger, JobsFile, JobSpec, Scheduler
from brain.store import Store, holders
from mind.common import read_state

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: A hang guard only (each wait is on an event); never an order.
HANG_S = 60.0

KEYS = ("mind.goals", "mind.opinions", "mind.people")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        for key in KEYS:
            handle.set("state", key, {"json": {"k": key}}, writer="t892")
        yield handle


def _bare_brain(store: Store) -> Brain:
    """`Brain.__init__` only assigns attributes: the real `stop`, a real store."""
    b = Brain(Config())
    b.scheduler = None
    b._warm_task = None
    b._warm_resume = None
    b.store = store
    return b


class _Reader:
    """A thread's reads of the three rows, gated on `go`, which the first
    holder to begin its stop sets -- or, when no holder stops for it, the
    store's close sets after the database has closed (the defect)."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.started = threading.Event()
        self.go = threading.Event()
        self.done = threading.Event()
        self.order: list[str] = []
        self.errors: list[BaseException] = []

    def read(self) -> None:
        self.started.set()
        try:
            self.go.wait(HANG_S)
            for key in KEYS:
                try:
                    self.store.get("state", key)
                    self.order.append(key)
                except BaseException as exc:  # noqa: BLE001 - the defect under test
                    self.errors.append(exc)
        finally:
            self.done.set()

    def arm(self, monkeypatch) -> None:
        real_stop = holders.Holder.stop

        async def stop(hold: holders.Holder) -> int:
            self.go.set()
            return await real_stop(hold)

        monkeypatch.setattr(holders.Holder, "stop", stop)
        real_close = self.store.close

        def close() -> None:
            self.store.close = real_close  # type: ignore[method-assign]
            real_close()
            self.order.append("close")
            self.go.set()
            self.done.wait(HANG_S)

        self.store.close = close  # type: ignore[method-assign]


# ------------------------------------------------------------ the scheduler


@pytest.mark.asyncio
async def test_a_jobs_thread_in_flight_at_shutdown_reads_before_stop_store(store, monkeypatch):
    """A job no holder named (a faculty's, registered by `add_job` alone) is
    cancelled by `Scheduler.stop` while its `to_thread` read runs on: the
    scheduler's step awaits that thread, so the reads are made before the
    store closes and none runs on a closed database."""
    holders.install()
    reader = _Reader(store)
    sched = Scheduler(jobs=JobsFile(timezone="America/Vancouver", jobs=()),
                      handlers={}, ledger=JobLedger(store))

    async def job() -> None:
        await asyncio.to_thread(reader.read)

    sched.add_job(JobSpec(name="t892_faculty", every_s=3600, quiet=True), job)
    run = asyncio.create_task(sched.run_job("t892_faculty"))
    assert await asyncio.to_thread(reader.started.wait, HANG_S)
    reader.arm(monkeypatch)
    brain_ = _bare_brain(store)
    brain_.scheduler = sched
    await asyncio.wait_for(brain_.shutdown(), HANG_S)
    run.cancel()
    await asyncio.gather(run, return_exceptions=True)
    assert reader.errors == [], reader.errors
    assert reader.order == [*KEYS, "close"], reader.order


@pytest.mark.asyncio
async def test_a_job_thread_after_the_schedulers_stop_is_refused(store, caplog):
    """After the scheduler's stop a job's new thread is refused and named,
    never run on the store."""
    holders.install()
    sched = Scheduler(jobs=JobsFile(timezone="America/Vancouver", jobs=()),
                      handlers={}, ledger=JobLedger(store))
    ran: list[str] = []

    async def job() -> None:
        await asyncio.to_thread(ran.append, "read")

    sched.add_job(JobSpec(name="t892_late", every_s=3600, quiet=True), job)
    await sched.stop()
    #: BRIEF 939 (rider): the refusal is said at INFO (the stop working).
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        await sched.run_job("t892_late")
    assert ran == []
    assert "refused" in caplog.text and "append" in caplog.text


# ------------------------------------------------------------------ the mind


def test_every_job_the_mind_attaches_is_the_minds_work(store):
    """THE CENSUS: a thread-run read counts as holding. Every job
    `MindLoop.attach` registers -- the ten, the knob jobs, and each faculty's
    (`inner_life`, `subconscious`, ...) -- runs as the mind's work, so
    `stop.mind` awaits its threads. 12-08's reader was the inner life's."""
    from brain.mind_loop import inner_life, subconscious
    from brain.mind_loop.loop import MindConfig, MindLoop

    sched = Scheduler(jobs=JobsFile(timezone="America/Vancouver", jobs=()),
                      handlers={}, ledger=JobLedger(store))
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True, subconscious=True),
                    clock=time.time)
    registered = loop.attach(sched)
    assert inner_life.JOB in registered and subconscious.JOB in registered, registered
    unheld = sorted(n for n in registered if sched._holds.get(n) is not loop.threads)
    assert not unheld, f"jobs whose threads no stop step awaits: {unheld}"
    #: And no job the scheduler runs is nobody's: what no holder named is
    #: the scheduler's own (awaited at its step).
    assert all(sched.holder_of(n) is not None for n in sched.handlers), sched.handlers


@pytest.mark.asyncio
async def test_the_warm_memorys_boot_thread_is_awaited_at_its_stop(store, monkeypatch):
    """BRIEF 799c's boot load runs on a thread under a bound; a boot cancelled
    (or past the bound) leaves it running. `stop.warm_memory` awaits it."""
    holders.install()
    reader = _Reader(store)

    def boot() -> bool:
        reader.read()
        return True

    brain_ = _bare_brain(store)
    brain_.warm_memory = types.SimpleNamespace(boot=boot)
    loading = asyncio.create_task(brain_.warm_memory_boot())
    assert await asyncio.to_thread(reader.started.wait, HANG_S)
    loading.cancel()  # a boot stopped while the load runs
    await asyncio.gather(loading, return_exceptions=True)
    reader.arm(monkeypatch)
    await asyncio.wait_for(brain_.shutdown(), HANG_S)
    assert reader.errors == [], reader.errors
    assert reader.order == [*KEYS, "close"], reader.order


# --------------------------------------------------------------- the warning


def test_a_failed_state_read_names_its_caller(caplog):
    """The warning carries the caller's frames, not a traceback cut at
    `read_state`."""

    class Closed:
        def get(self, table: str, key: str) -> None:
            raise RuntimeError("Cannot operate on a closed database.")

    def the_caller_892() -> None:
        assert read_state(Closed(), "goals") is None

    with caplog.at_level(logging.WARNING, logger="mind"):
        the_caller_892()
    [record] = [r for r in caplog.records if "could not be read" in r.getMessage()]
    assert record.exc_info is not None
    assert record.stack_info and "the_caller_892" in record.stack_info, record.stack_info
