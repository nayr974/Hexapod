"""Time, injectable.

The run engine has two time-shaped rules -- the 30 s queue age cap and the
120 s inactivity watchdog (`docs/rules/brain-core.md` section 1) -- and both
have to be testable without a test that sleeps. So the engine never calls
`time` or `loop.call_later` itself: it holds a `Clock`.

`LoopClock` is the running asyncio loop. `ManualClock` is a clock a test
drives: `advance(seconds)` moves it and fires whatever became due, in due
order, so a table-driven test can walk a run past its age cap and its
watchdog in microseconds and assert exactly which frames came out.
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import Callable
from typing import Protocol


class TimerHandle(Protocol):
    """What `Clock.call_later` returns. `asyncio.TimerHandle` satisfies it."""

    def cancel(self) -> None: ...


class Clock(Protocol):
    """Monotonic seconds, and one-shot timers on the same time base."""

    def now(self) -> float: ...

    def call_later(self, delay: float, callback: Callable[[], None]) -> TimerHandle: ...


class LoopClock:
    """The running asyncio loop's monotonic clock and its timers."""

    def now(self) -> float:
        return asyncio.get_running_loop().time()

    def call_later(self, delay: float, callback: Callable[[], None]) -> TimerHandle:
        return asyncio.get_running_loop().call_later(delay, callback)


class _ManualTimer:
    __slots__ = ("cancelled", "due", "callback", "order")

    def __init__(self, due: float, callback: Callable[[], None], order: int) -> None:
        self.due = due
        self.callback = callback
        self.order = order
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True


class ManualClock:
    """A clock a test moves by hand. Timers fire in (due, scheduling) order."""

    def __init__(self, start: float = 0.0) -> None:
        self._t = float(start)
        self._timers: list[_ManualTimer] = []
        self._seq = itertools.count()

    def now(self) -> float:
        return self._t

    def call_later(self, delay: float, callback: Callable[[], None]) -> TimerHandle:
        timer = _ManualTimer(self._t + float(delay), callback, next(self._seq))
        self._timers.append(timer)
        return timer

    def advance(self, seconds: float) -> None:
        """Move to ``now + seconds``, firing every timer that comes due."""
        target = self._t + float(seconds)
        while True:
            due = [t for t in self._timers if not t.cancelled and t.due <= target]
            if not due:
                break
            timer = min(due, key=lambda t: (t.due, t.order))
            self._timers.remove(timer)
            self._t = max(self._t, timer.due)
            timer.callback()
        self._t = target
        self._timers = [t for t in self._timers if not t.cancelled]

    @property
    def pending(self) -> int:
        return sum(1 for t in self._timers if not t.cancelled)
