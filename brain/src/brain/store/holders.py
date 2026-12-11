"""BRIEF 878: a holder of the store, stopped and awaited before the store closes.

`docs/architecture/personality.md` section 3: the store closes after everything
that reads or writes it has stopped. Live 2026-12-07 17:54:53Z three callers
ran after `stop.store` (the nightly stamp, 867; the off-loop writer's row; the
mind's `mind.mood`/`mind.taste` reads). Cancelling a task does not stop the
thread it is awaiting: `asyncio.to_thread` work runs on after the cancel, and a
mind tick's thread read the state after the database had closed.

A `Holder` counts the threads its work started and refuses a new one after its
stop. Which holder a thread is the work of is the context it was started from
(`HOLDER`, bound by `bound`): `asyncio.to_thread` submits on the loop, inside
the task's context, to the loop's default executor, and `HeldExecutor` is that
executor, so not one `to_thread` call site needs to change. Its `stop()` waits
(an event, no poll) until the holder's threads have returned; the shutdown's
one budget (`Brain.shutdown`) bounds it -- no timer of its own.

BRIEF 951: only RUNNING threads are awaited. A job still queued at the stop
is dropped (cancelled, said by name at INFO; its caller reads
`HolderStopped`), and a job cancelled while queued (its cap) leaves the book
at once, never standing `not started` for a stop to await.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import contextvars
import logging
import threading
import time
from collections.abc import Iterator
from typing import Any

log = logging.getLogger("brain.store.holders")


class HolderStopped(RuntimeError):
    """Work refused because its holder of the store has stopped."""


class Holder:
    """One holder of the store: its threads in flight, and whether it stopped."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._lock = threading.Lock()
        self._in_flight = 0
        self._stopped = False
        self._idle: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        #: Set when `stop()` begins (a test waits on it; health can read it).
        self.stopping = threading.Event()
        self._said: set[str] = set()
        self.refused = 0
        #: BRIEF 930 (rider): each thread in flight, by a serial: the job it
        #: was started under, the call it runs, and when it began.
        #: BRIEF 939 (rider): when it was SUBMITTED and when it STARTED (None
        #: while it waits in the executor's queue), told apart in the stop's
        #: lines: a job that queued behind another is not one that ran long.
        self._work: dict[int, list[Any]] = {}
        self._serial = 0

    @property
    def stopped(self) -> bool:
        return self._stopped

    @property
    def in_flight(self) -> int:
        return self._in_flight

    def enter(self, job: str | None = None, what: str = "") -> int | None:
        """Count one thread in; its serial (for `leave`). None (counted
        nothing) once stopped. BRIEF 930 (rider): `job` and `what` are kept
        for the stop's line."""
        with self._lock:
            if self._stopped or self.stopping.is_set():
                return None
            self._in_flight += 1
            self._serial += 1
            #: BRIEF 951: [job, call, submitted, started, the executor's future].
            self._work[self._serial] = [job or self.name, what or "?", time.monotonic(), None,
                                        None]
            return self._serial

    def track(self, serial: int, future: concurrent.futures.Future[Any]) -> None:
        """BRIEF 951: the executor's future of job `serial`. A future
        cancelled before its thread started never runs the worker's
        `finally`, so it leaves the book here, said at INFO by name (live
        12-11 07:55:21Z: the scheduler's 5 s cap cancelled `mind_rest_beats`
        while its call was still queued; its entry stood `not started` for
        2,018.8 s and the 08:29:05Z stop awaited it to the budget)."""
        with self._lock:
            work = self._work.get(serial)
            if work is not None:
                work[4] = future
        future.add_done_callback(lambda done: self._dropped(serial, done))

    def _dropped(self, serial: int, future: concurrent.futures.Future[Any]) -> None:
        if not future.cancelled():
            return
        with self._lock:
            work = self._work.get(serial)
            said = tuple(work[:3]) if work is not None else None
        if said is None:
            return
        job, what, submitted = said
        log.info("%s: dropped %s (%s, queued for %.1fs, cancelled before it started; "
                 "never run)", self.name, job, what, time.monotonic() - submitted)
        self.leave(serial)

    def drop_queued(self) -> int:
        """BRIEF 951: cancel every job of this holder still queued (not
        started); each leaves the book by `_dropped`. How many were dropped."""
        with self._lock:
            queued = [w[4] for w in self._work.values() if w[3] is None and w[4] is not None]
        return sum(1 for future in queued if future.cancel())

    def start(self, serial: int | None) -> bool:
        """BRIEF 939 (rider): the thread of job `serial` is starting. False
        (decline it: it does not run) once this holder's stop has begun -- a
        job queued before the stop and reaching a thread after it would start
        at 0.0 s and run the stop's budget (live 12-11 00:26:54Z,
        `WarmMemory.refresh`). True: it runs, its clock read from now."""
        with self._lock:
            if self.stopping.is_set():
                return False
            work = self._work.get(serial) if serial is not None else None
            if work is not None:
                work[3] = time.monotonic()
            return True

    def in_flight_work(self) -> str:
        """The threads in flight, named: `job (call, queued for N.Ns, running
        for N.Ns)` (or `not started`), comma-joined. BRIEF 939 (rider): the
        running clock reads from the job's START, not its submit."""
        now = time.monotonic()
        with self._lock:
            work = [tuple(w) for w in self._work.values()]
        said = []
        for job, what, submitted, started, _future in work:
            if started is None:
                said.append(f"{job} ({what}, queued for {now - submitted:.1f}s, not started)")
            else:
                said.append(f"{job} ({what}, queued for {started - submitted:.1f}s, "
                            f"running for {now - started:.1f}s)")
        return ", ".join(said)

    def leave(self, serial: int | None = None) -> None:
        with self._lock:
            if serial is not None and self._work.pop(serial, None) is None:
                return  # BRIEF 951: already left (dropped, then declined)
            self._in_flight -= 1
            idle, loop = self._idle, self._loop
            wake = self._in_flight <= 0 and idle is not None
        if wake and loop is not None and idle is not None:
            with contextlib.suppress(RuntimeError):  # its loop has closed
                loop.call_soon_threadsafe(idle.set)

    def refuse(self, what: str) -> None:
        """A call after this holder's stop began: refused here, said at INFO
        once per `what` (the row's key, or the call's name). BRIEF 939
        (rider): INFO, not WARNING -- declining new work is the stop's order
        working, not a fault."""
        with self._lock:
            self.refused += 1
            first = what not in self._said
            self._said.add(what)
        if first:
            log.info("%s: stopping; refused %s (submitted or reaching its thread after "
                     "the stop began; it was never attempted on the store)", self.name, what)

    async def stop(self) -> int:
        """Refuse new work, then wait for the threads in flight to return.
        Returns how many were in flight. Bounded by its caller's budget."""
        self.stopping.set()
        #: BRIEF 951: a job still queued is dropped (cancelled, said by name
        #: at INFO), not awaited: only the running are.
        self.drop_queued()
        with self._lock:
            self._stopped = True
            waiting = self._in_flight
            if waiting <= 0:
                return 0
            self._idle = asyncio.Event()
            self._loop = asyncio.get_running_loop()
        log.info("%s: stopping; awaiting %d thread(s) in flight: %s", self.name,
                 waiting, self.in_flight_work())
        try:
            await self._idle.wait()
        except asyncio.CancelledError:
            #: BRIEF 930 (rider): the stop step is abandoned (the shutdown's
            #: budget cancelled it) with threads still running: each by name.
            log.warning("%s: stop abandoned with %d thread(s) still in flight: %s",
                        self.name, self._in_flight, self.in_flight_work())
            raise
        return waiting


#: The holder whose work the current context is (`bound`). None: nobody's.
HOLDER: contextvars.ContextVar[Holder | None] = contextvars.ContextVar(
    "store_holder", default=None)


@contextlib.contextmanager
def bound(holder: Holder | None) -> Iterator[None]:
    """Tasks created and threads started inside are `holder`'s work."""
    token = HOLDER.set(holder)
    try:
        yield
    finally:
        HOLDER.reset(token)


def stopping() -> bool:
    """BRIEF 938: has the stop of the holder whose work this is begun? Read by
    a long job's thread BETWEEN its batches (the decay pass, a long encode),
    so it ends at the next batch's edge and the stop's wait is one batch, not
    the whole pass. `asyncio.to_thread` runs the thread in a copy of the
    caller's context, so the holder is the job's. False for nobody's work."""
    holder = HOLDER.get()
    return holder is not None and holder.stopping.is_set()


#: BRIEF 930 (rider): the job whose work the current context is (the
#: scheduler binds it beside the holder), named when a stop waits on its thread.
JOB: contextvars.ContextVar[str | None] = contextvars.ContextVar("store_job", default=None)


@contextlib.contextmanager
def job_bound(name: str | None) -> Iterator[None]:
    """Threads started inside are job `name`'s work."""
    token = JOB.set(name)
    try:
        yield
    finally:
        JOB.reset(token)


def bind_job(name: str | None) -> contextvars.Token[str | None]:
    return JOB.set(name)


def unbind_job(token: contextvars.Token[str | None]) -> None:
    JOB.reset(token)


def bind(holder: Holder | None) -> contextvars.Token[Holder | None]:
    return HOLDER.set(holder)


def unbind(token: contextvars.Token[Holder | None]) -> None:
    HOLDER.reset(token)


def call_name(fn: Any) -> str:
    inner = getattr(fn, "func", fn)  # a `functools.partial`
    if getattr(inner, "__self__", None) is not None and hasattr(inner, "__func__"):
        inner = inner.__func__
    #: `asyncio.to_thread` hands the executor `partial(ctx.run, fn, ...)`.
    if getattr(inner, "__qualname__", "") == "Context.run" and getattr(fn, "args", ()):
        return call_name(fn.args[0])
    return str(getattr(inner, "__qualname__", None) or getattr(inner, "__name__", None)
               or type(inner).__name__)


#: BRIEF 951b (rider): what a job's meter says it waited on while its call
#: stood in this executor's queue (the cap's line: "after waiting N s on ...").
THREAD_WAIT = "an executor thread"


def _thread_wait() -> Any:
    """BRIEF 951b (rider): a scheduler job's call queued for a thread is a
    WAIT, not its own work: its meter (`brain.job_meter`) enters a wait on
    `THREAD_WAIT` now, and the returned `release` (idempotent, any thread)
    ends it on the loop when the call reaches its thread, is cancelled or
    fails to submit. A busy box delays a beat; it no longer cancels it (live
    12-11 07:55:21Z: `mind_rest_beats` "timed out after 5s" never having
    run). None outside a job or off the loop: nothing is metered. No hard
    outer bound on the wait exists (580's cap has none); the stop drops a
    call still queued (951)."""
    from .. import job_meter  # lazy: job_meter imports `brain.store`

    meter = job_meter.current()
    if meter is None:
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    meter.enter_wait(THREAD_WAIT)
    once = threading.Lock()
    left: list[bool] = []

    def release() -> None:
        with once:
            if left:
                return
            left.append(True)
        with contextlib.suppress(RuntimeError):  # its loop has closed
            loop.call_soon_threadsafe(meter.exit_wait)

    return release


class HeldExecutor(concurrent.futures.ThreadPoolExecutor):
    """The loop's default executor, counting each holder's threads."""

    def submit(self, fn: Any, /, *args: Any, **kwargs: Any) -> concurrent.futures.Future[Any]:
        holder = HOLDER.get()
        release = _thread_wait()
        if holder is None:
            if release is None:
                return super().submit(fn, *args, **kwargs)

            def metered() -> Any:
                release()
                return fn(*args, **kwargs)

            plain = super().submit(metered)
            plain.add_done_callback(lambda _done: release())
            return plain
        what = call_name(fn)
        serial = holder.enter(JOB.get(), what)
        if serial is None:
            if release is not None:
                release()
            holder.refuse(what)
            refused: concurrent.futures.Future[Any] = concurrent.futures.Future()
            refused.set_exception(HolderStopped(f"{holder.name}: stopped; {what} refused"))
            return refused

        def held() -> Any:
            if release is not None:
                release()
            try:
                if not holder.start(serial):
                    #: BRIEF 939 (rider): queued before the stop, reached a
                    #: thread after it began: declined, never run.
                    holder.refuse(what)
                    raise HolderStopped(f"{holder.name}: stopping; {what} declined")
                return fn(*args, **kwargs)
            finally:
                holder.leave(serial)

        try:
            inner = super().submit(held)
        except BaseException:
            holder.leave(serial)
            if release is not None:
                release()
            raise
        if release is not None:
            inner.add_done_callback(lambda _done: release())
        #: BRIEF 951: the caller's future is chained to the executor's. Its
        #: cancel (a job's cap) cancels the queued work; the holder's drop
        #: at the stop cancels the queued work and the caller reads
        #: `HolderStopped`, as a call refused at the stop does.
        outer: concurrent.futures.Future[Any] = concurrent.futures.Future()

        def settle(done: concurrent.futures.Future[Any]) -> None:
            if outer.done():
                return
            with contextlib.suppress(concurrent.futures.InvalidStateError):
                if done.cancelled():
                    outer.set_exception(HolderStopped(
                        f"{holder.name}: stopping; {what} dropped before it started"))
                elif done.exception() is not None:
                    outer.set_exception(done.exception())  # type: ignore[arg-type]
                else:
                    outer.set_result(done.result())

        def cancelled(done: concurrent.futures.Future[Any]) -> None:
            if done.cancelled():
                inner.cancel()

        holder.track(serial, inner)
        inner.add_done_callback(settle)
        outer.add_done_callback(cancelled)
        return outer


def install(loop: asyncio.AbstractEventLoop | None = None) -> bool:
    """Make `HeldExecutor` the loop's default executor. True when installed
    now; False when it already was. Called first thing at boot."""
    loop = loop or asyncio.get_running_loop()
    if isinstance(getattr(loop, "_default_executor", None), HeldExecutor):
        return False
    loop.set_default_executor(HeldExecutor(thread_name_prefix="asyncio"))
    return True


__all__ = ["HOLDER", "JOB", "HeldExecutor", "Holder", "HolderStopped", "bind", "bind_job",
           "bound", "call_name", "install", "job_bound", "stopping", "unbind", "unbind_job"]
