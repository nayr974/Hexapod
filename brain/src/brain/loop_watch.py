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

BRIEF 616: INSIDE A REPLY THE FLOOR IS ONE AUDIO BLOCK, AND A HOLD IS A ROW.
612 could count one hold inside 469 replies because nothing under 200 ms was
seen at all, and a 60 ms hold is two audio blocks late. While
`SpeechHold.reply_coming` is up for any run, and until that reply's last audio
(the hold calls `reply_coming(run_ids)` here at every rise and fall), the floor
is `AUDIO_BLOCK_S` -- one VAD window at the up-path's rate,
`gateway_voice.cut.FRAME_S`, read and not typed -- and the heartbeat and the
sampler run at `REPLY_TICK_PARTS` beats a block, so a hold of a block and a
quarter is always measured as at least a block and its callee is sampled
inside it. Each such hold is ONE ledger row (`row_keys.LOOP_REPLY_HOLD_EVENT`)
with the frame it names, handed to `on_reply_hold` on the sampler's thread,
never on the loop; it is not a log line, however long (a reply's holds would
otherwise flood the first-minute WARNING count). Outside a reply the tick, the
floor and the WARNING are exactly as they were.

BRIEF 793 (3): THE ROW NAMES THE READ THAT HELD IT. A hold inside a store read
named `store.py:767 query` -- the line every read passes through -- so which
read, and how long it took, was read back by hand (turn 52284's 526 ms was
`hold_tail`'s). The store records every read made on the loop thread with its
own wall and the first frame outside the store that made it
(`store.read_clock`, armed here at `start`); each beat takes the reads made
since the last one, and a hold's row carries the longest of them: `read`
(`get state`, `query turns`, `read_sql`, a read-ahead door's wait),
`read_site` and `read_ms`, all None when no store read was made inside it.

BRIEF 796: A HOLD OF A SECOND NAMES EVERY THREAD. On 12-04 the loop was held
1 to 9 s 61 times, 35 in the minute after the 600 s job batch starts, while
the store read each named took under 2 ms (`docs/results/794-store-health.md`
section 3): the holder is in the process and not on the loop's stack. So once
the loop has not run for `HOLD_DUMP_S`, this watch's thread takes
`sys._current_frames()` and logs every thread's stack as ONE line, once per
hold (`loop watch: hold N: the event loop has not run for ...`), written while
the hold is still on; the beat that ends it queues one more line under the
same number (`loop watch: hold N ended after M ms`), also written by the
thread. Log lines, not rows, as outside a reply: a ledger row would wait on
the store's writer lock, one of the suspected holders; and neither is
throttled by `REPORT_MIN_S`. Healthy, it costs one comparison a wake-up; the
loop only appends to a list under the watch's own lock.

BRIEF 885 (2): A HOLD NAMES THE FRAMES THAT HELD IT. 2,701 WARNINGs on 12-07,
725 of them `(task none) in unsampled; stack: unsampled` and most of the rest
in the idle `select` or the next callback: the thread took ONE sample, once the
floor was past, so a hold through two frames was named by its first, and a hold
in C under the GIL (a collection, one C call) left it nothing to read until it
was over. Now, from the moment the beat is overdue, the SAME thread wakes every
`1 / SAMPLE_PARTS` of the tick (no new timer: the wait it already makes is
shorter while a hold lasts, and back to the tick when the beat comes) and reads
the loop thread's stack each time from `sys._current_frames()` (from a quarter
of the floor late, so jitter takes none); each sample is
tagged with the beat it belongs to, so one taken after the loop came back is
never counted in the hold. It never holds the loop: it runs on its own thread,
takes the GIL for the few microseconds a frame walk needs (no source lines are
read), and the loop only swaps a list under the watch's lock at the beat. The
line adds `frames:` (each `file:line function` seen, innermost, with its count,
most seen first), `ours:` (the outermost frames of this repository's code in
the most seen sample) and the CPU the loop's own thread spent in the hold, read
from its thread clock at each beat: a hold on the loop's own work (Python, a C
call, a collection) spends it, a loop waiting on the GIL another thread held,
on a blocking call, or on a starved process does not. `in` names the innermost
frame of ours, else the innermost frame sampled, and `unsampled` only when no
sample was taken at all.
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

from .gateway_voice.cut import FRAME_S
from .row_keys import EVENT, LOOP_REPLY_HOLD_EVENT
from .store.read_clock import READS, longest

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
#: BRIEF 616: one audio block, s -- the floor while a reply is coming. The VAD
#: window over the up-path's rate (512 / 16 kHz), the gap 612 bounds a reply's
#: forwarding by. Read from the constant that defines it.
AUDIO_BLOCK_S = FRAME_S
#: BRIEF 616: heartbeats per audio block while a reply is coming. A beat late
#: by L was held at least L, and a hold of H is seen late by at least
#: H - block / parts, so every hold of 1 + 1/parts blocks reaches the floor.
REPLY_TICK_PARTS = 4
#: BRIEF 796: a hold this long (s, measured as the beat's lateness) has every
#: thread's stack written once, while it holds.
HOLD_DUMP_S = 1.0
#: BRIEF 796: frames kept per thread in that line, innermost first.
HOLD_DUMP_FRAMES = 30
#: BRIEF 885 (2): wake-ups per tick while a hold is in progress, each a sample.
SAMPLE_PARTS = 4
#: BRIEF 885 (2): the shortest wait between two samples, s.
SAMPLE_MIN_S = 0.002
#: BRIEF 885 (2): distinct frames named on a line, most seen first.
FRAMES_NAMED = 5
#: BRIEF 885 (2): the outermost frames of ours named on a line.
OURS_NAMED = 2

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
                 clock: Callable[[], float] = time.monotonic,
                 reply_floor_s: float = AUDIO_BLOCK_S,
                 on_reply_hold: Callable[[dict[str, Any]], Any] | None = None) -> None:
        self.threshold_s = max(0.0, float(threshold_ms)) / 1000.0
        self.tick_s = max(0.01, float(tick_s))
        #: BRIEF 616: the floor inside a reply, and the row writer each hold
        #: over it is handed to (on this watch's thread). No writer: no floor.
        self.reply_floor_s = max(0.0, float(reply_floor_s))
        self.reply_tick_s = self.reply_floor_s / REPLY_TICK_PARTS
        self.on_reply_hold = on_reply_hold
        #: The runs whose reply is coming now (`reply_coming`), and every run
        #: that was coming at any moment since the last beat: a hold the
        #: beat measures belongs to the reply that was up while it held.
        self._replies: tuple[str, ...] = ()
        self._replies_seen: set[str] = set()
        #: The tick the pending beat was scheduled with, so its lateness is
        #: measured against the right one.
        self._tick_due = self.tick_s
        #: Rows the beat measured, for the thread to write. Never capped: a
        #: row is one hold, and each is written.
        self._rows: list[dict[str, Any]] = []
        #: Wakes the thread at once when a reply rises (it may be inside a
        #: whole `tick_s` wait) and at stop.
        self._nudge = threading.Event()
        self.report_min_s = max(0.0, float(report_min_s))
        self.ready = ready
        self.clock = clock
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._loop_ident: int | None = None
        self._stop = threading.Event()
        self._handle: asyncio.TimerHandle | None = None
        self._beat_at = 0.0
        #: BRIEF 885 (2): every sample taken while the beat was overdue, each
        #: tagged with the `_beat_at` of the hold it was taken in.
        self._samples: list[tuple[float, dict[str, Any]]] = []
        #: BRIEF 885 (2): the loop thread's CPU clock and its reading at the
        #: last beat (None where the platform has no thread clock).
        self._cpu_clock: int | None = None
        self._cpu_at = 0.0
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
        #: BRIEF 796: the `_beat_at` of the hold whose stacks were written
        #: (one line per hold), the holds so numbered, and the lines queued
        #: for this watch's thread to log (the loop never logs them).
        self.hold_dump_s = HOLD_DUMP_S
        self._dumped_for: float | None = None
        self.holds_dumped = 0
        self._lines: list[tuple[int, str]] = []

    # -- the loop side -------------------------------------------------------
    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> bool:
        """Arm on the running loop. False when off. Idempotent."""
        if self.threshold_s <= 0:
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._loop = loop or asyncio.get_running_loop()
        self._loop_ident = threading.get_ident()
        try:
            self._cpu_clock = time.pthread_getcpuclockid(self._loop_ident)
        except (AttributeError, OSError):
            self._cpu_clock = None
        self._cpu_at = self._cpu_now()
        #: BRIEF 793 (3): the store's reads on this thread, timed from now.
        READS.watch(self._loop_ident)
        self._stop.clear()
        self._beat_at = self.clock()
        self._tick_due = self._tick()
        self._handle = self._loop.call_later(self._tick_due, self._beat)
        self._thread = threading.Thread(target=self._watch, name="loop-lag-watch",
                                        daemon=True)
        self._thread.start()
        if self._gc_seen not in gc.callbacks:
            gc.callbacks.append(self._gc_seen)
        log.info("loop watch: names any callee that holds the event loop %.0f ms "
                 "or more (BRAIN_LOOP_LAG_MS)", self.threshold_s * 1000)
        return True

    def stop(self) -> None:
        if self._loop_ident is not None and READS.watching_ident() == self._loop_ident:
            READS.watch(None)
        self._stop.set()
        self._nudge.set()
        if self._gc_seen in gc.callbacks:
            gc.callbacks.remove(self._gc_seen)
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=1.0)
        # BRIEF 616: a row the thread had not reached yet is written, not lost.
        self._write_rows()
        self._write_lines()

    # -- the reply floor (BRIEF 616) -----------------------------------------
    def _reply_armed(self) -> bool:
        return self.on_reply_hold is not None and self.reply_floor_s > 0

    def _tick(self) -> float:
        """The heartbeat's period now: a quarter block while a reply is coming."""
        if self._replies and self._reply_armed():
            return min(self.tick_s, self.reply_tick_s)
        return self.tick_s

    def reply_coming(self, run_ids: Any) -> None:
        """`SpeechHold`'s rise and fall: the runs whose reply is coming now.

        On the loop, from `SpeechHold.reply_coming` / `reply_over`. At the
        first rise and at the last fall the pending beat is taken NOW and
        re-armed at the new tick: the first hold of a reply is measured on the
        reply's tick, and a hold after its last audio is not counted in it."""
        was = bool(self._replies)
        self._replies = tuple(str(r) for r in (run_ids or ()))
        self._replies_seen.update(self._replies)
        if was == bool(self._replies) or not self._reply_armed():
            return
        self._nudge.set()
        if self._handle is not None and self._loop is not None and not self._stop.is_set():
            self._handle.cancel()
            self._beat()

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

    def _cpu_now(self) -> float:
        """The loop thread's CPU time, s; 0.0 without a thread clock."""
        if self._cpu_clock is None:
            return 0.0
        try:
            return time.clock_gettime(self._cpu_clock)
        except OSError:
            return 0.0

    def _held_sample(self, cpu_s: float) -> dict[str, Any] | None:
        """BRIEF 885 (2): the samples of the hold this beat closes, summed into
        one: the most seen sample's task, callee and stack, every frame seen
        with its count, the outermost frames of ours, and the loop's CPU."""
        with self._lock:
            taken, self._samples = self._samples, []
        mine = [s for at, s in taken if at == self._beat_at]
        out: dict[str, Any] = {}
        if self._cpu_clock is not None:
            out["cpu_ms"] = round(cpu_s * 1000.0)
        if not mine:
            return out or None
        counts: dict[str, int] = {}
        first: dict[str, dict[str, Any]] = {}
        for s in mine:
            key = s.get("frame") or "no frames"
            counts[key] = counts.get(key, 0) + 1
            first.setdefault(key, s)
        ranked = sorted(counts, key=lambda k: -counts[k])
        top = first[ranked[0]]
        out.update(top)
        out["callee"] = top.get("callee") or top.get("callee_any")
        out["frames"] = [f"{k} x{counts[k]}" for k in ranked[:FRAMES_NAMED]]
        out["samples"] = len(mine)
        return out

    def _beat(self) -> None:
        now = self.clock()
        late = now - self._beat_at - self._tick_due
        cpu = self._cpu_now()
        cpu_s, self._cpu_at = cpu - self._cpu_at, cpu
        gc_worst, self._gc_worst = self._gc_worst, (0.0, -1)
        replies, self._replies_seen = self._replies_seen, set(self._replies)
        #: BRIEF 793 (3): the store reads made on the loop since the last beat.
        reads = READS.take()
        if replies and self._reply_armed():
            if late >= self.reply_floor_s:
                sample = self._held_sample(cpu_s)
                if gc_worst[0] >= 1.0:
                    sample = {**(sample or {}), "gc_ms": round(gc_worst[0]),
                              "gc_gen": gc_worst[1]}
                self._reply_hold(late, sample, replies, reads)
            else:
                self._held_sample(cpu_s)
        elif late >= self.threshold_s:
            sample = self._held_sample(cpu_s)
            if gc_worst[0] >= 1.0:
                sample = {**(sample or {}), "gc_ms": round(gc_worst[0]),
                          "gc_gen": gc_worst[1]}
            self._report(late, sample)
        else:
            self._held_sample(cpu_s)
        with self._lock:
            #: BRIEF 796: this beat ends a hold whose stacks were written.
            if self._dumped_for is not None and self._dumped_for == self._beat_at:
                self._dumped_for = None
                self._lines.append((logging.WARNING if self._ready() else logging.INFO,
                                    f"loop watch: hold {self.holds_dumped} ended after "
                                    f"{round(late * 1000.0)} ms"))
                self._nudge.set()
            self._beat_at = now
        if not self._stop.is_set() and self._loop is not None:
            self._tick_due = self._tick()
            self._handle = self._loop.call_later(self._tick_due, self._beat)

    def _reply_hold(self, late_s: float, sample: dict[str, Any] | None,
                    replies: set[str], reads: list[dict[str, Any]] | None = None) -> None:
        """BRIEF 616: one row for one hold inside a reply; no line. A hold over
        the 200 ms line still counts on `/health` as it always did."""
        ms = round(late_s * 1000.0)
        sample = sample or {}
        if late_s >= self.threshold_s:
            self.stalls += 1
            self.worst_ms = max(self.worst_ms, float(ms))
            self.last = {"ms": ms, "at": time.time(), "task": sample.get("task"),
                         "callee": sample.get("callee"), "stack": sample.get("stack", []),
                         "gc_ms": sample.get("gc_ms")}
        row = {EVENT: LOOP_REPLY_HOLD_EVENT, "ms": ms,
               "floor_ms": round(self.reply_floor_s * 1000.0),
               "frame": sample.get("callee"), "task": sample.get("task"),
               "stack": list(sample.get("stack") or []), "gc_ms": sample.get("gc_ms"),
               "run_ids": sorted(replies)}
        #: BRIEF 793 (3): the read that held it, where it was made, its wall.
        held = longest(list(reads or ())) or {}
        row.update({"read": held.get("read"), "read_site": held.get("read_site"),
                    "read_ms": held.get("read_ms")})
        with self._lock:
            self._rows.append(row)
        self._nudge.set()

    def _write_rows(self) -> None:
        """Hand the measured rows to `on_reply_hold`, in order. Never raises."""
        with self._lock:
            rows, self._rows = self._rows, []
        writer = self.on_reply_hold
        for row in rows:
            if writer is None:
                return
            try:
                writer(row)
            except Exception:  # noqa: BLE001 - the watch never takes anything down
                log.warning("loop watch: an in-reply hold row was not stored", exc_info=True)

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
        #: BRIEF 885 (2): every frame sampled in it, ours outermost, the CPU.
        frames = sample.get("frames") or []
        named = (f"; frames: {', '.join(frames)} ({sample.get('samples', 0)} samples)"
                 if frames else "; frames: none sampled")
        if sample.get("ours"):
            named += "; ours: " + " -> ".join(sample["ours"])
        if sample.get("cpu_ms") is not None:
            named += f"; the loop's thread ran {sample['cpu_ms']} ms of CPU"
        log.log(logging.WARNING if ready else logging.INFO,
                "loop watch: the event loop was held %d ms (task %s) in %s; "
                "stack: %s%s%s%s",
                ms, sample.get("task") or "none", sample.get("callee") or "unsampled",
                " <- ".join(reversed(sample.get("stack") or [])) or "unsampled", named, gc_said,
                f" ({self.suppressed} more since the last line)" if self.suppressed else "")
        self.suppressed = 0

    # -- every thread's stack (BRIEF 796) -------------------------------------
    def _ready(self) -> bool:
        try:
            return bool(self.ready())
        except Exception:  # noqa: BLE001
            return True

    def _write_lines(self) -> None:
        """Log the queued hold lines, on this watch's thread. Never raises."""
        with self._lock:
            lines, self._lines = self._lines, []
        for level, text in lines:
            try:
                log.log(level, "%s", text)
            except Exception:  # noqa: BLE001 - the watch never takes anything down
                continue

    def _dump_if_held(self) -> None:
        """Once the loop has not run for `hold_dump_s`, every thread's stack,
        once per hold. One comparison when the loop is healthy."""
        beat_at = self._beat_at
        if self.hold_dump_s <= 0 or self._dumped_for == beat_at:
            return
        held_s = self.clock() - beat_at - self._tick_due
        if held_s < self.hold_dump_s:
            return
        text = self._every_stack(held_s)
        with self._lock:
            if self._beat_at != beat_at:
                return  # the loop came back while the stacks were taken
            self._dumped_for = beat_at
            self.holds_dumped += 1
            self._lines.append((logging.WARNING if self._ready() else logging.INFO,
                                f"loop watch: hold {self.holds_dumped}: {text}"))

    def _every_stack(self, held_s: float) -> str:
        """The line's body: the loop thread's callee and task, a collection
        in progress, then each thread's stack innermost first."""
        frames = sys._current_frames()
        names = {t.ident: t.name for t in threading.enumerate()}
        own = threading.get_ident()
        loop_sample = self._take(frames.get(self._loop_ident or -1))
        parts = []
        for ident, frame in frames.items():
            if ident == own:
                continue
            summary = traceback.StackSummary.extract(
                traceback.walk_stack(frame), limit=HOLD_DUMP_FRAMES, lookup_lines=False)
            stack = " <- ".join(f"{os.path.basename(e.filename)}:{e.lineno} {e.name}"
                                for e in summary)
            tag = ", the loop" if ident == self._loop_ident else ""
            parts.append(f"[{names.get(ident, '?')} {ident}{tag}] {stack or 'no frames'}")
        began = self._gc_began
        gc_said = (f"; a garbage collection has run {round((time.perf_counter() - began) * 1000)}"
                   f" ms" if began is not None else "")
        return (f"the event loop has not run for {round(held_s * 1000)} ms (task "
                f"{loop_sample.get('task') or 'none'}) in "
                f"{loop_sample.get('callee') or 'unsampled'}{gc_said}; every thread's "
                f"stack, innermost first: " + " | ".join(parts))

    # -- the thread side -----------------------------------------------------
    def _overdue(self) -> bool:
        """BRIEF 885 (2): the beat is late by a `SAMPLE_PARTS`th of the floor
        (the reply's inside one, else the threshold), so a hold is in progress.
        A beat a few ms late on a healthy loop is jitter and takes no frames
        (796); a hold of the floor is still sampled `SAMPLE_PARTS` - 1 times."""
        floor = (self.reply_floor_s if self._replies and self._reply_armed()
                 else self.threshold_s)
        late = self.clock() - self._beat_at - self._tick_due
        return late > 0 and late >= floor / SAMPLE_PARTS

    def _wait_s(self) -> float:
        """The tick, or a `SAMPLE_PARTS`th of it while a hold is in progress."""
        tick = self._tick()
        if self._overdue():
            return max(SAMPLE_MIN_S, tick / SAMPLE_PARTS)
        return tick

    def _watch(self) -> None:
        while not self._stop.is_set():
            self._nudge.wait(self._wait_s())
            self._nudge.clear()
            if self._stop.is_set():
                return
            try:
                self._write_lines()
                self._dump_if_held()
                self._write_lines()
                self._write_rows()
                # BRIEF 885 (2): every wake-up inside a hold is a sample.
                beat_at = self._beat_at
                if not self._overdue():
                    continue
                sample = self._take()
                if (sample.get("frame") or "").find("loop_watch.py") >= 0:
                    continue  # the beat that ends the hold, not the holder
                with self._lock:
                    if self._beat_at == beat_at:
                        self._samples.append((beat_at, sample))
            except Exception:  # noqa: BLE001 - the watch never takes anything down
                continue

    def _take(self, frame: Any = None) -> dict[str, Any]:
        if frame is None:
            frame = sys._current_frames().get(self._loop_ident or -1)
        stack: list[str] = []
        callee = None
        callee_any = None
        innermost = None
        ours: list[str] = []
        if frame is not None:
            #: BRIEF 885 (2): no source lines are read; outermost first.
            summary = traceback.StackSummary.extract(traceback.walk_stack(frame),
                                                     lookup_lines=False)
            summary.reverse()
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
            if len(summary):
                last = summary[-1]
                innermost = f"{os.path.basename(last.filename)}:{last.lineno} {last.name}"
                callee_any = f"{last.name} ({os.path.basename(last.filename)}:{last.lineno})"
                # The innermost frame of ours names the holder's line; the
                # frame counted is that one, else the innermost of any code.
                for entry in reversed(summary):
                    if _own(entry.filename):
                        innermost = (f"{os.path.basename(entry.filename)}:{entry.lineno} "
                                     f"{entry.name}")
                        break
            ours = [f"{os.path.basename(e.filename)}:{e.lineno} {e.name}"
                    for e in summary if _own(e.filename)][:OURS_NAMED]
        task = _running_task(self._loop) if self._loop is not None else None
        return {"task": task, "callee": callee, "stack": stack, "frame": innermost,
                "callee_any": callee_any, "ours": ours}

    def snapshot(self) -> dict[str, Any]:
        return {"threshold_ms": round(self.threshold_s * 1000), "stalls": self.stalls,
                "worst_ms": self.worst_ms, "last": self.last}
