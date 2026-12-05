"""BRIEF 580: what a running scheduler job is waiting on, and for how long.

`Scheduler._run_capped` used to sleep `wall_cap_s` once and cancel the job
when it woke, so a job's cap measured everything between its fire and its
end: its own work AND its time in somebody else's queue. On 11-22 01:15Z six
`mind_*` jobs timed out in one minute, and four of them (`mind_presence` x3,
`mind_rhythm`, `mind_residents`) had done no work at all: each was queued on
the mind loop's one lock while `mind_taste` held it across a quarter-hour of
Tier A verdict calls (`MindLoop.tick_taste`, before 580).

So a job carries a meter, and the cap is measured on the meter:

* `waiting(on)` -- the job is in a queue it does not own (the mind lock held
  by another job, a tier's turn behind another job's call, the speech hold).
  The cap's clock stops for the length of it, and the meter remembers what it
  waited on and how long.
* `doing(what)` -- a label for the job's OWN work in flight (the tier a call
  of `mind.taste_verdict`), so a cap that fires says what it cut.

The meter is a context variable, set by the scheduler around the handler's
task, so every coroutine the handler awaits (and every task it starts,
`asyncio.to_thread` included) sees it with no argument threaded through. It is
only ever touched from the event loop. A job that has ended closes its meter,
and `current()` is then None, so a task the job left running is no longer
metered as the job.

Nothing here counts anything that ends a wait: a wait ends when what it waited
for gives way, and the bound is whatever the caller already had.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import time
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any

from .store.read_clock import counting

__all__ = ["JobMeter", "MeteredLock", "current", "doing", "stage", "waiting"]


class JobMeter:
    """One run of one job: its own-work clock, and what it waited on."""

    def __init__(self, name: str, clock: Callable[[], float]) -> None:
        self.name = name
        self.clock = clock
        self.started = float(clock())
        self.closed = False
        #: Seconds spent in completed waits.
        self.waited_s = 0.0
        #: The wait in progress: its label and when it began (outermost one).
        self.waiting_on: str | None = None
        self._depth = 0
        self._since: float | None = None
        #: The last thing this job waited on, kept after the wait ends, so a
        #: cap that fires later still says what the job had queued behind.
        self.last_waited_on: str | None = None
        #: The job's own work in flight, innermost label last.
        self._doing: list[str] = []
        #: Set on every change of waiting state; the cap re-reads the clock.
        self.changed = asyncio.Event()
        #: BRIEF 807: each named stage's seconds and rows read (`stage`), in
        #: the order the stages first ran; the scheduler writes them on the
        #: job's end row as its `stages` field. A stage run twice adds up.
        self.stages: dict[str, dict[str, float | int]] = {}

    # ------------------------------------------------------------ reading

    @property
    def waiting(self) -> bool:
        return self._depth > 0

    @property
    def doing_now(self) -> str | None:
        return self._doing[-1] if self._doing else None

    def waited(self) -> float:
        """Seconds waited so far, the wait in progress included."""
        extra = 0.0
        if self._since is not None:
            extra = max(0.0, float(self.clock()) - self._since)
        return self.waited_s + extra

    def worked(self) -> float:
        """Seconds of the job's own: everything since its start but its waits."""
        return max(0.0, float(self.clock()) - self.started - self.waited())

    def describe(self) -> str:
        """What the job was on when its cap fired, in words. "" for nothing."""
        parts: list[str] = []
        if self.doing_now:
            parts.append(f"in {self.doing_now}")
        if self.last_waited_on:
            parts.append(f"after waiting {self.waited():.1f}s on {self.last_waited_on}")
        return "; ".join(parts)

    # ------------------------------------------------------------ writing

    def enter_wait(self, on: str) -> None:
        self._depth += 1
        if self._depth == 1:
            self._since = float(self.clock())
            self.waiting_on = on
            self.last_waited_on = on
            self.changed.set()

    def exit_wait(self) -> None:
        if self._depth <= 0:
            return
        self._depth -= 1
        if self._depth == 0:
            if self._since is not None:
                self.waited_s += max(0.0, float(self.clock()) - self._since)
            self._since = None
            self.waiting_on = None
            self.changed.set()

    def note_stage(self, name: str, seconds: float, rows: int,
                   fields: dict[str, Any] | None = None) -> None:
        """BRIEF 807: one stage's run, added to its line. Any thread: one
        dict per stage, each assignment atomic under the GIL. BRIEF 823:
        `fields` are the stage's own counts (the keep's, on a faculty that
        read `reach.context`), added up like its rows."""
        got = self.stages.get(name) or {"s": 0.0, "rows": 0}
        line: dict[str, float | int] = {**got, "s": round(float(got["s"]) + float(seconds), 3),
                                        "rows": int(got["rows"]) + int(rows)}
        for key, value in (fields or {}).items():
            if key not in ("s", "rows") and isinstance(value, int | float):
                line[key] = line.get(key, 0) + value
        self.stages[name] = line

    def close(self) -> None:
        self.closed = True


_METER: contextvars.ContextVar[JobMeter | None] = contextvars.ContextVar(
    "brain_job_meter", default=None)


def current() -> JobMeter | None:
    """The running job's meter, or None outside a job (or after it ended)."""
    meter = _METER.get()
    if meter is None or meter.closed:
        return None
    return meter


def bind(meter: JobMeter | None) -> contextvars.Token[JobMeter | None]:
    """Set the meter for the current context. The scheduler's, and tests'."""
    return _METER.set(meter)


def unbind(token: contextvars.Token[JobMeter | None]) -> None:
    _METER.reset(token)


@contextlib.asynccontextmanager
async def waiting(on: str) -> AsyncIterator[None]:
    """The caller is queued behind `on`; the job's cap does not run meanwhile.

    A no-op outside a job, so a caller does not have to ask."""
    meter = current()
    if meter is None:
        yield
        return
    meter.enter_wait(on)
    try:
        yield
    finally:
        meter.exit_wait()


@contextlib.contextmanager
def doing(what: str) -> Iterator[None]:
    """Label the job's own work in flight. A no-op outside a job."""
    meter = current()
    if meter is None:
        yield
        return
    meter._doing.append(what)
    try:
        yield
    finally:
        with contextlib.suppress(ValueError):
            meter._doing.remove(what)


@contextlib.contextmanager
def stage(name: str) -> Iterator[dict[str, Any] | None]:
    """BRIEF 807: one named stage of the running job: its wall seconds and the
    rows the store handed back inside it (`read_clock.counting`) go on the
    meter's `stages`, and while it runs it is what the job is `doing` (so a
    cap that fires names it). Usable on a worker thread the job started
    (`asyncio.to_thread` carries the meter). A no-op outside a job."""
    meter = current()
    if meter is None:
        yield
        return
    meter._doing.append(name)
    t0 = time.perf_counter()
    #: BRIEF 823: what the stage puts in this dict joins its line.
    fields: dict[str, Any] = {}
    with counting() as tally:
        try:
            yield fields
        finally:
            meter.note_stage(name, time.perf_counter() - t0, tally.rows, fields)
            with contextlib.suppress(ValueError):
                meter._doing.remove(name)


class MeteredLock:
    """An `asyncio.Lock` whose waiters are metered as waiting on its holder.

    `MindLoop._lock` is one: a job queued on it is waiting on another job's
    store phase, not doing its own work, and the WARNING a cap writes names
    which job held it."""

    def __init__(self, what: str) -> None:
        self.what = what
        self._lock = asyncio.Lock()
        self.holder: str | None = None

    def locked(self) -> bool:
        return self._lock.locked()

    async def acquire(self) -> bool:
        if self._lock.locked():
            async with waiting(f"{self.what} (held by {self.holder or 'a caller'})"):
                await self._lock.acquire()
        else:
            await self._lock.acquire()
        meter = current()
        self.holder = meter.name if meter is not None else None
        return True

    def release(self) -> None:
        self.holder = None
        self._lock.release()

    async def __aenter__(self) -> MeteredLock:
        await self.acquire()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.release()
