"""BRIEF 905: the laps inside a turn's `ahead_ms` (`commit_to_submit.legs`).

`RunEngine._take_ahead` hands a turn's live reads to a worker thread; 896's
`ahead_ms` was the whole of it, so a second spent there named nothing (9 of
10 slow voice turns on 12-08: 878-1,869 ms). A `Laps` is bound for the
worker's call (`recording`); each read stamps its end (`lap`) on the turn's
own stopwatch clock, and `split` turns the stamps into contiguous laps that
partition the span from entering the leg to the loop resuming the turn:

  ahead_wait_ms      the leg entered -> the worker starts (the executor's
                     queue: every `asyncio.to_thread` shares the default one)
  ahead_<read>_ms    one per read (`READS`), each from the previous stamp
  ahead_other_ms     the last read -> the worker returns (unlapped work)
  ahead_return_ms    the worker returns -> the loop resumes the turn (the
                     loop busy with something else)

No new row and no log line: the laps ride in the same `legs` dict, beside
the span legs they sit inside, and sum to `ahead_ms`. A read outside a
recording (a warm, a test double) stamps nothing.
"""

from __future__ import annotations

import contextlib
import contextvars
from collections.abc import Callable, Iterator

#: The reads `LiveBlockSource.take_ahead` and `ContextAssembler.take_ahead`
#: stamp, in their order. Pinned by `tests/rules/test_905_*`.
READS: tuple[str, ...] = (
    "states", "entities", "events", "lexicon", "own_line", "bid", "log_check",
    "sight", "thread", "ask_which", "ask_working", "tail",
)

START = "start"
DONE = "done"
WAIT_LAP = "ahead_wait_ms"
OTHER_LAP = "ahead_other_ms"
RETURN_LAP = "ahead_return_ms"

#: Every lap name, in the order a turn passes them.
LAPS: tuple[str, ...] = (WAIT_LAP, *(f"ahead_{r}_ms" for r in READS), OTHER_LAP,
                         RETURN_LAP)


class Laps:
    """One turn's stamps, taken on the worker thread with `now` (the turn's
    stopwatch clock) and read on the loop after the worker returned."""

    __slots__ = ("marks", "now")

    def __init__(self, now: Callable[[], float]) -> None:
        self.now = now
        self.marks: list[tuple[str, float]] = []

    def lap(self, name: str) -> None:
        self.marks.append((name, float(self.now())))


_CURRENT: contextvars.ContextVar[Laps | None] = contextvars.ContextVar(
    "ahead_laps", default=None)


@contextlib.contextmanager
def recording(laps: Laps | None) -> Iterator[None]:
    """Reads inside stamp onto `laps` (None: nothing is stamped)."""
    token = _CURRENT.set(laps)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def lap(name: str) -> None:
    """The read `name` ended. Never raises; a no-op outside a recording."""
    laps = _CURRENT.get()
    if laps is not None:
        with contextlib.suppress(Exception):
            laps.lap(name)


def split(entered: float, marks: list[tuple[str, float]], resumed: float) -> dict[str, float]:
    """The laps (ms) from `entered` through each stamp to `resumed`; they sum
    to `(resumed - entered) * 1e3`. No stamps: the whole is the wait (the
    worker never began)."""
    out: dict[str, float] = {}
    at = float(entered)
    for name, t in marks:
        key = (WAIT_LAP if name == START else OTHER_LAP if name == DONE
               else f"ahead_{name}_ms")
        out[key] = out.get(key, 0.0) + (float(t) - at) * 1e3
        at = float(t)
    key = RETURN_LAP if marks else WAIT_LAP
    out[key] = out.get(key, 0.0) + (float(resumed) - at) * 1e3
    return out


__all__ = ["DONE", "LAPS", "OTHER_LAP", "READS", "RETURN_LAP", "START", "WAIT_LAP",
           "Laps", "lap", "recording", "split"]
