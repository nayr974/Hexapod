"""BRIEF 793 (3): the store reads made on the loop thread, each with its wall.

A `loop.reply_hold` row named the FRAME the sampler caught (616), and a hold
inside a store read named `store.py:460 get` -- the line every keyed read
passes through -- so which read held the reply, and for how long, was a guess
from the stack (live 12-04 20:20:21Z, turn 52284: 526 ms, read back by hand as
`history.py`'s `hold_tail`). Here every store read made ON THE WATCHED THREAD
(the loop's, `LoopLagWatch.start`) is recorded as it ends: what it was
(`get state`, `query turns`, `read_sql`, `reading`, or a read the read-ahead's
door made on a worker while the loop waited), the first frame outside the
store that made it, and its own wall from its first statement to its last
row. The watch takes the records at every heartbeat (`take`), on the loop, so
the beat that measures a hold holds exactly the reads made inside it, and the
longest of them is the read that held it.

Costs one integer compare per read on any other thread, and nothing is kept
for them. Never raises into a read.
"""

from __future__ import annotations

import contextlib
import contextvars
import os
import sys
import threading
import time
from collections.abc import Iterator
from typing import Any

#: The records one beat may carry; a hold that made more keeps the newest.
RING_MAX = 64

_HERE = os.path.dirname(os.path.abspath(__file__))
_CONTEXTLIB = os.path.abspath(contextlib.__file__)


def _site(depth: int = 2) -> str | None:
    """The first frame outside the store package (and `contextlib`) above the
    caller, as the loop watch spells a frame: `file.py:line name`."""
    try:
        frame: Any = sys._getframe(depth)
    except ValueError:
        return None
    while frame is not None:
        path = os.path.abspath(frame.f_code.co_filename)
        if os.path.dirname(path) != _HERE and path != _CONTEXTLIB:
            return f"{os.path.basename(path)}:{frame.f_lineno} {frame.f_code.co_name}"
        frame = frame.f_back
    return None


class ReadClock:
    """The watched thread's store reads since the last `take`."""

    def __init__(self) -> None:
        self._ident: int | None = None
        self._reads: list[dict[str, Any]] = []
        #: Nested reads (a `get` inside `reading()`) record the outermost only.
        self._depth = 0

    def watch(self, ident: int | None) -> None:
        """Record the reads made on thread `ident` from now on (None: none)."""
        self._ident = ident
        self._reads = []
        self._depth = 0

    def watching_ident(self) -> int | None:
        return self._ident

    def watching(self) -> bool:
        return self._ident is not None and threading.get_ident() == self._ident

    @contextlib.contextmanager
    def timing(self, what: str, table: str | None = None,
               site: str | None = None) -> Iterator[None]:
        """Around one read (`what`, of `table`): recorded when it is made on
        the watched thread; the name is spelled only then."""
        if not self.watching() or self._depth:
            yield
            return
        where = site if site is not None else _site(1)
        self._depth += 1
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self._depth -= 1
            ms = (time.perf_counter() - t0) * 1000.0
            reads = self._reads
            if len(reads) >= RING_MAX:
                del reads[0]
            name = what if table is None else f"{what} {table}"
            reads.append({"read": name, "read_site": where, "read_ms": round(ms, 1)})

    def take(self) -> list[dict[str, Any]]:
        """The reads recorded since the last take, oldest first. On the loop."""
        reads, self._reads = self._reads, []
        return reads


def longest(reads: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The read that held a hold: the longest made inside it, or None."""
    return max(reads, key=lambda r: r.get("read_ms") or 0.0) if reads else None


#: The process's one clock: the store records into it, the loop watch takes.
READS = ReadClock()


class RowTally:
    """BRIEF 807: the rows the store handed back inside one `counting()`
    block, on whatever thread (or task) the block runs: what a stage of a job
    READ, beside its seconds. A context variable, so a worker thread started
    by `asyncio.to_thread` inside the block counts into it and a read on
    another thread does not. A `query` or `read_sql` adds the rows it
    returned, a `get` one per row found; a raw `reading()` block is not seen
    (it counts its own, if it wants to). A block inside a block adds its
    rows to the outer one when it ends."""

    def __init__(self) -> None:
        self.rows = 0


_TALLY: contextvars.ContextVar[RowTally | None] = contextvars.ContextVar(
    "brain_store_row_tally", default=None)


@contextlib.contextmanager
def counting() -> Iterator[RowTally]:
    """Count the rows read inside the block (`RowTally`)."""
    outer = _TALLY.get()
    tally = RowTally()
    token = _TALLY.set(tally)
    try:
        yield tally
    finally:
        _TALLY.reset(token)
        if outer is not None:
            outer.rows += tally.rows


def rows_read(n: int) -> None:
    """The store read `n` rows: added to the block counting them, if any."""
    tally = _TALLY.get()
    if tally is not None:
        tally.rows += int(n)


__all__ = ["READS", "RING_MAX", "ReadClock", "RowTally", "counting", "longest",
           "rows_read"]
