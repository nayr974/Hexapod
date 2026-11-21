"""BRIEF 488 (2): the event loop's own report of what blocked it.

THE READING THAT ORDERED THIS. Two boots running (2026-11-15, 04:17:15Z and
05:23:59Z on gx10-1), the brain's log goes silent for about 2.6 s inside its
second minute -- `mind_presence`, a one-second job, writes nothing from
04:19:05.954 to 04:19:08.921 and from 05:25:09.117 to 05:25:12.352, and the
five ten-second mind jobs that were in flight at 05:25:09.68 all report
`success in 2676 ms` to `3052 ms` against their usual 5 to 35 -- and each
silence ends on the gaze relay's stale line (544 ms, 789 ms). Something
synchronous held the loop. The log cannot say what: the 04:19 silence starts
before the ten-second batch was due and touches no job of its own, and the
05:25 one starts inside that batch, 0.6 s after a camera frame. So the next
boot is made to say it.

HOW, AND WHAT IT COSTS. A heartbeat on the loop (`call_later`, every
`TICK_S`) stamps the monotonic clock; a daemon thread wakes on the same
cadence and, when the stamp is older than the threshold, takes the loop
thread's stack from `sys._current_frames()` -- the frame that is running
WHILE the loop is blocked, which is the callee and not a guess -- and the
name of the task the loop is stepping. When the loop comes back, the
heartbeat sees its own lateness and writes ONE line: how long, which task,
the innermost frame of this repository's code, and the stack it sampled.
Two timer callbacks and two thread wake-ups a tick; nothing on any path a
turn takes. `BRAIN_LOOP_LAG_MS` sets the threshold (default 200 ms since
brief 490 (1); 0 turns it off).

WARNING once the brain is ready, INFO before: the boot's own startup work
(the alignment's `/tokenize` POSTs, the store open) is on the loop by design
and is a trace, not a fault, and the first-minute WARNING count is read at
every restart.
"""

from __future__ import annotations

import asyncio
import gc
import logging
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

#: The default threshold, ms. BRIEF 490 (1): 200, down from 488's 500 (the
#: gaze relay's 400 ms horizon, a bound for the head and not for his turn).
#: `docs/rules/turn-latency-invariants.md` invariant 16 counts a synchronous
#: call on the loop at p50 130 ms as a latency fault on every turn, and the
#: speaker's cushion at a reply's start is 0.0 ms on 29 of 29, so a hold of a
#: few hundred ms is a gap he hears. 200 is two `TICK_S`: the lowest hold the
#: sampler is still awake inside to name its callee.
LOOP_LAG_MS = 200.0
#: Heartbeat and sampler cadence, s.
TICK_S = 0.1
#: At most one line per this many seconds; the rest are counted.
REPORT_MIN_S = 5.0
#: Frames of the sampled stack kept on the line, innermost last.
STACK_FRAMES = 12

_STDLIB = os.path.dirname(os.__file__)


def _own(filename: str) -> bool:
    """A frame of this repository's code, not the stdlib's or a library's."""
    if filename.startswith("<") or filename.startswith(_STDLIB):
        return False
    return "site-packages" not in filename and "dist-packages" not in filename \
        and not filename.endswith("loop_watch.py")


def _running_task(loop: asyncio.AbstractEventLoop) -> str | None:
    """The task the loop is stepping, read from another thread. Best effort."""
    try:
        task = asyncio.tasks._current_tasks.get(loop)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - a diagnostic never raises
        return None
    if task is None:
        return None
    try:
        return task.get_name()
    except Exception:  # noqa: BLE001
        return repr(task)


class LoopLagWatch:
    """The heartbeat, the sampler and the counters."""

    def __init__(self, *, threshold_ms: float = LOOP_LAG_MS, tick_s: float = TICK_S,
                 report_min_s: float = REPORT_MIN_S,
                 ready: Callable[[], bool] = lambda: True,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.threshold_s = max(0.0, float(threshold_ms)) / 1000.0
        self.tick_s = max(0.01, float(tick_s))
        self.report_min_s = max(0.0, float(report_min_s))
        self.ready = ready
        self.clock = clock
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._loop_ident: int | None = None
        self._stop = threading.Event()
        self._handle: asyncio.TimerHandle | None = None
        self._beat_at = 0.0
        #: What the sampler saw during the stall in progress, first sample.
        self._sample: dict[str, Any] | None = None
        self._lock = threading.Lock()
        self._last_report = -1e9
        self.stalls = 0
        self.suppressed = 0
        self.worst_ms = 0.0
        self.last: dict[str, Any] | None = None
        #: BRIEF 573: the longest garbage collection since the last beat
        #: (ms, generation). On 11-21 24 of the 38 holds were sampled nowhere
        #: (no stack) or in the idle `select`, all in a 200-303 ms band: a
        #: collection holds the GIL, so neither the loop nor this sampler
        #: runs, and the sample lands wherever the loop is after it. The line
        #: says so when one did.
        self._gc_began: float | None = None
        self._gc_worst: tuple[float, int] = (0.0, -1)

    # -- the loop side -------------------------------------------------------
    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> bool:
        """Arm on the running loop. False when off. Idempotent."""
        if self.threshold_s <= 0:
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._loop = loop or asyncio.get_running_loop()
        self._loop_ident = threading.get_ident()
        self._stop.clear()
        self._beat_at = self.clock()
        self._handle = self._loop.call_later(self.tick_s, self._beat)
        self._thread = threading.Thread(target=self._watch, name="loop-lag-watch",
                                        daemon=True)
        self._thread.start()
        if self._gc_seen not in gc.callbacks:
            gc.callbacks.append(self._gc_seen)
        log.info("loop watch: names any callee that holds the event loop %.0f ms "
                 "or more (BRAIN_LOOP_LAG_MS)", self.threshold_s * 1000)
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._gc_seen in gc.callbacks:
            gc.callbacks.remove(self._gc_seen)
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=1.0)

    def _gc_seen(self, phase: str, info: dict[str, Any]) -> None:
        """BRIEF 573: `gc.callbacks`. Two clock reads a collection."""
        if phase == "start":
            self._gc_began = time.perf_counter()
            return
        began, self._gc_began = self._gc_began, None
        if began is None:
            return
        ms = (time.perf_counter() - began) * 1000.0
        if ms > self._gc_worst[0]:
            self._gc_worst = (ms, int(info.get("generation", -1)))

    def _beat(self) -> None:
        now = self.clock()
        late = now - self._beat_at - self.tick_s
        gc_worst, self._gc_worst = self._gc_worst, (0.0, -1)
        if late >= self.threshold_s:
            with self._lock:
                sample, self._sample = self._sample, None
            if gc_worst[0] >= 1.0:
                sample = {**(sample or {}), "gc_ms": round(gc_worst[0]),
                          "gc_gen": gc_worst[1]}
            self._report(late, sample)
        else:
            with self._lock:
                self._sample = None
        self._beat_at = now
        if not self._stop.is_set() and self._loop is not None:
            self._handle = self._loop.call_later(self.tick_s, self._beat)

    def _report(self, late_s: float, sample: dict[str, Any] | None) -> None:
        ms = round(late_s * 1000.0)
        self.stalls += 1
        self.worst_ms = max(self.worst_ms, float(ms))
        sample = sample or {}
        self.last = {"ms": ms, "at": time.time(), "task": sample.get("task"),
                     "callee": sample.get("callee"), "stack": sample.get("stack", []),
                     "gc_ms": sample.get("gc_ms")}
        now = self.clock()
        if now - self._last_report < self.report_min_s:
            self.suppressed += 1
            return
        self._last_report = now
        try:
            ready = bool(self.ready())
        except Exception:  # noqa: BLE001
            ready = True
        gc_said = (f"; a gen {sample.get('gc_gen')} garbage collection held "
                   f"{sample.get('gc_ms')} ms of it" if sample.get("gc_ms") else "")
        log.log(logging.WARNING if ready else logging.INFO,
                "loop watch: the event loop was held %d ms (task %s) in %s; "
                "stack: %s%s%s",
                ms, sample.get("task") or "none", sample.get("callee") or "unsampled",
                " <- ".join(reversed(sample.get("stack") or [])) or "unsampled", gc_said,
                f" ({self.suppressed} more since the last line)" if self.suppressed else "")
        self.suppressed = 0

    # -- the thread side -----------------------------------------------------
    def _watch(self) -> None:
        while not self._stop.wait(self.tick_s):
            try:
                if self.clock() - self._beat_at < self.threshold_s:
                    continue
                with self._lock:
                    if self._sample is not None:
                        continue
                sample = self._take()
                with self._lock:
                    if self._sample is None:
                        self._sample = sample
            except Exception:  # noqa: BLE001 - the watch never takes anything down
                continue

    def _take(self) -> dict[str, Any]:
        frame = sys._current_frames().get(self._loop_ident or -1)
        stack: list[str] = []
        callee = None
        if frame is not None:
            summary = traceback.extract_stack(frame)
            # From the loop's own dispatch inward: the frames above it are the
            # loop machinery and the process's start, the same on every hold.
            for i in range(len(summary) - 1, -1, -1):
                if summary[i].name == "_run" and summary[i].filename.endswith("events.py"):
                    summary = summary[i + 1:]
                    break
            for entry in summary[-STACK_FRAMES:]:
                stack.append(f"{os.path.basename(entry.filename)}:{entry.lineno} {entry.name}")
            for entry in reversed(summary):
                if _own(entry.filename):
                    callee = f"{entry.name} ({os.path.basename(entry.filename)}:{entry.lineno})"
                    break
        task = _running_task(self._loop) if self._loop is not None else None
        return {"task": task, "callee": callee, "stack": stack}

    def snapshot(self) -> dict[str, Any]:
        return {"threshold_ms": round(self.threshold_s * 1000), "stalls": self.stalls,
                "worst_ms": self.worst_ms, "last": self.last}
