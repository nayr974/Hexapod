"""Time for the scheduler, injectable, the way `brain/turn/clock.py` is.

The run engine's rules are on a monotonic clock; the scheduler's are on the
box's wall clock (`0 4 * * *` is a local time) *and* on elapsed seconds (the
wall-clock cap). So a `Timebase` carries both, plus the sleep the runner waits
on, and a test drives all three by hand:

    time = FakeTime(at("2026-09-07 03:59:00"))
    await time.advance(60)          # the 04:00 boundary fires

`FakeTime.sleep` does not return until `advance` walks past its deadline, so a
job that hangs and a cap that expires are ordered exactly, not raced. That is
the property the cap test needs: no test in this file sleeps for real.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Protocol
from zoneinfo import ZoneInfo


class Timebase(Protocol):
    """Local wall clock, elapsed seconds, and a sleep on the same time base."""

    def now(self) -> _dt.datetime: ...

    def monotonic(self) -> float: ...

    async def sleep(self, seconds: float) -> None: ...


class RealTime:
    """The box's clock: `datetime.now(tz)`, the loop's timer, `asyncio.sleep`."""

    def __init__(self, tz: str | ZoneInfo) -> None:
        self.tz = ZoneInfo(tz) if isinstance(tz, str) else tz

    def now(self) -> _dt.datetime:
        return _dt.datetime.now(self.tz)

    def monotonic(self) -> float:
        return asyncio.get_running_loop().time()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds))


class FakeTime:
    """A wall clock a test moves by hand. Sleepers wake in due order."""

    def __init__(self, start: _dt.datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("FakeTime needs an aware datetime")
        self.tz = start.tzinfo
        self._now = start
        self._waiters: list[tuple[_dt.datetime, int, asyncio.Future[None]]] = []
        self._seq = 0

    # ------------------------------------------------------------ Timebase

    def now(self) -> _dt.datetime:
        return self._now

    def monotonic(self) -> float:
        return self._now.timestamp()

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        loop = asyncio.get_running_loop()
        future: asyncio.Future[None] = loop.create_future()
        self._seq += 1
        entry = (self._now + _dt.timedelta(seconds=seconds), self._seq, future)
        self._waiters.append(entry)
        try:
            await future
        finally:
            if entry in self._waiters:
                self._waiters.remove(entry)

    # ---------------------------------------------------------- the handle

    @property
    def sleepers(self) -> int:
        return len(self._waiters)

    async def advance(self, seconds: float) -> None:
        """Move to ``now + seconds``, waking every sleeper that comes due.

        Each wake yields to the loop before the next one, so a job woken at
        04:00 has run to its next await by the time 04:00:01 arrives.
        """
        target = self._now + _dt.timedelta(seconds=seconds)
        while True:
            due = [w for w in self._waiters if w[0] <= target and not w[2].done()]
            if not due:
                break
            when, _, future = min(due, key=lambda w: (w[0], w[1]))
            self._now = max(self._now, when)
            future.set_result(None)
            await asyncio.sleep(0)
        self._now = target
        await asyncio.sleep(0)

    async def settle(self, rounds: int = 8) -> None:
        """Let every already-runnable task reach its next await."""
        for _ in range(rounds):
            await asyncio.sleep(0)
