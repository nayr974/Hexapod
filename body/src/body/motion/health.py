"""The motion health surface: what a 47 Hz tick over a frozen robot cannot say.

THE FAILURE THIS EXISTS FOR, QUOTED

  `docs/rules/body-motion.md` 19.6 item 2, on the code this package lifted:

    "Every send can be failing and every surface says the robot is fine:
    `_sends_in_window` is incremented before the send (`manager.py:880`),
    the dedup state is updated as though the pose landed
    (`manager.py:868-871`), and the 5 s diagnostic reports a healthy send
    count."

  The exception itself is swallowed at DEBUG and never retried
  (`manager.py:896-897`). So a robot whose every `set_target` raises looks,
  from every surface the old app exposes, exactly like a robot that is
  working -- the tick runs, the diagnostic counts sends, the log is quiet.

  This is the motion side of window 1 (results 38 C.3): a pipeline that
  played and served nothing. That took two minutes to diagnose instead of a
  whole second window ONLY because the camera's health surface named the
  sink, the exception and the call, and put the last fault's words on
  `/status`. This module is the same instrument, one subsystem over.

THE THREE NUMBERS, AND WHY THEY ARE THREE

  `poses_committed`   the tick handed a pose to the sender thread
  `sends_attempted`   the sender called `set_target`
  `sends_acknowledged` `set_target` returned without raising

  The old app has ONE counter, incremented at the first of those three and
  reported as a send rate. Splitting it is the whole fix: a healthy rate
  over a robot that does not move shows up as `attempted` climbing while
  `acknowledged` does not, which is readable from gx10-1 with no ssh. The
  no-retry decision is carried unchanged and its reasoning with it
  ("the integrator's next tick produces a fresh pose anyway",
  `manager.py:863-867`); the DEBUG level is not carried, per rules 19.4:
  "The no-retry reasoning is sound and should be carried. The debug level
  should not be."

WHAT THE COUNTERS DO NOT DO

  They are not the robot's proprioception. `acknowledged` means the SDK call
  returned, which is not the same as a servo having moved -- nothing on this
  box can tell the difference, and claiming otherwise would be the
  reconstruction-presented-as-record mistake. `acknowledged` is spelled
  `acknowledged` and not `landed` for that reason.

UNTESTED UNTIL THE ROBOT

  Every number here is exercised against a fake sink. That the real SDK's
  `set_target` raises rather than blocking for ever on a dead daemon is NOT
  established here; a send that blocks is caught by the send-path stall
  watch, which is why that watch exists in addition to the fault counter.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

log = logging.getLogger(__name__)

#: A tick or a send path quiet for this long is a stall. The tick runs at
#: 47 Hz and the sender is woken per commit, so two seconds is ~94 missed
#: ticks -- far outside jitter, far inside the ten seconds Part D asks for.
STALL_S = 2.0

#: The stall watch's period. `STALL_S + STALL_PERIOD_S` = 2.5 s is the worst
#: case between a stall starting and it being reported, and the test asserts
#: that bound rather than trusting this arithmetic.
STALL_PERIOD_S = 0.5

#: How long after `note_start` a tick or a send may be absent before that is
#: a stall rather than a start-up. The manager's own start sequence is a
#: thread spawn; the Reachy's is a 2 s neutral `goto_target` before the tick
#: thread starts at all (`main.py:876-879`, rules 19.4).
FIRST_TICK_GRACE_S = 5.0

#: Bound on the retained fault words. The COUNT is never truncated.
MAX_FAULTS_KEPT = 32

#: BRIEF 894: the fault LOG's rate, per `where`. Every fault is counted; the
#: first is logged with its words, the second says the rest are counted, and
#: after that one line per this many seconds carries the count. A rate on the
#: log only, read when a fault arrives: no timer runs to produce a line, so a
#: fault that stops stops the log too, and `/status` still carries the count.
FAULT_LOG_EVERY_S = 60.0


class MonotonicClock:
    """The default clock: `time.monotonic()`, and nothing else.

    Injected rather than called directly so a test can drive a stall in
    microseconds instead of waiting two real seconds for one, and so the
    shell can pass its own `body.shell.clock.Clock` -- which satisfies this
    shape -- and get one clock across the whole app. The wall clock is NOT
    here: rules 19.3 records that the motion system has exactly one
    clock-domain crossing (the audio self-noise report) and everything else
    is monotonic.
    """

    def mono(self) -> float:
        return time.monotonic()


@dataclass(frozen=True)
class Fault:
    """One thing that went wrong, with the words a human reads."""

    at_mono_s: float
    where: str
    words: str

    def line(self) -> str:
        return f"{self.where}: {self.words}"


class MotionHealth:
    """Counters, the flag, and the last words. Thread-safe.

    Written by the tick thread and the sender thread, read by the stall
    watch and by whatever builds the `status` frame. One lock, never held
    across anything that can block.
    """

    def __init__(self, clock=None, *, grace_s: float = FIRST_TICK_GRACE_S) -> None:
        self.clock = clock or MonotonicClock()
        self.grace_s = grace_s
        self._lock = threading.Lock()

        self.started_mono_s: float | None = None
        self.ticks = 0
        self.last_tick_mono_s: float | None = None
        self.tick_hz: float | None = None

        self.poses_committed = 0
        self.sends_attempted = 0
        self.sends_acknowledged = 0
        self.last_commit_mono_s: float | None = None
        self.last_attempt_mono_s: float | None = None
        self.last_ack_mono_s: float | None = None
        self.send_hz: float | None = None
        #: Sends slower than the manager's `_SLOW_SEND_MS`, and the slowest.
        #: Carried from the old diagnostic (T2.4) because daemon slowness and
        #: daemon failure are different faults with the same symptom.
        self.slow_sends = 0
        self.max_send_ms = 0.0

        self.fault_count = 0
        self.faults: list[Fault] = []
        #: BRIEF 894: per `where`, `[faults counted, faults at the last line,
        #: when the last line was logged]` -- the log's rate, nothing else.
        self._fault_log: dict[str, list] = {}
        self.tick_stalled = False
        self.send_stalled = False

        #: What the real-time priority request actually did. Rules section 14:
        #: "carry the fallback, change the log level. Debug-level means a body
        #: running without RT scheduling looks identical to one that got it.
        #: On the hexapod this belongs in the status frame, not in a debug
        #: log." `None` until `start()` has tried.
        self.rt: str | None = None

        #: TASK 145's head-speed budget, attached by the manager that owns
        #: it. `None` on a `MotionHealth` with no manager, and then the
        #: `head_speed` key is ABSENT from `detail()` rather than present
        #: with zeros -- `camera_detail`'s rule, which this file already
        #: keeps for `rt` and `dead`: a zero refusal count from a body with
        #: no budget would read as "looked, found nothing wrong".
        self.head_budget = None

        #: A motion system that cannot come back on its own. Nothing sets this
        #: today -- the tick thread has no known unrecoverable state -- and it
        #: is here because `camera_detail.dead` is the precedent and an absent
        #: key is honest where a `false` would be a claim.
        self.dead: str | None = None

        #: Throughput windows, closed by `close_windows()` -- which the stall
        #: watch calls on ITS thread, never the tick's and never the sender's.
        #: That placement is results 34's recommendation 3 generalised: the
        #: old app's 10 s throughput line sits after the blocking pull, so the
        #: one line that would print `0.0 Hz` never can. A window closed by
        #: the thread being measured has exactly that defect -- a wedged
        #: sender closes no window and its last healthy rate stands for ever.
        #: Closed from the watch, a dead tick or a parked send prints 0.0.
        self._tick_window_start: float | None = None
        self._ticks_in_window = 0
        self._send_window_start: float | None = None
        self._sends_in_window = 0
        self._window_s = 5.0

    # -- writers ------------------------------------------------------------

    def note_start(self, at_mono_s: float) -> None:
        with self._lock:
            self.started_mono_s = at_mono_s
            self._tick_window_start = at_mono_s
            self._send_window_start = at_mono_s

    def note_rt(self, words: str) -> None:
        """What `sched_setscheduler` did, in words, success or not."""
        with self._lock:
            self.rt = words

    def note_tick(self, at_mono_s: float) -> None:
        """One integrator tick ran to completion."""
        with self._lock:
            self.ticks += 1
            self.last_tick_mono_s = at_mono_s
            self.tick_stalled = False
            self._ticks_in_window += 1

    def note_commit(self, at_mono_s: float) -> None:
        """The tick handed a pose to the sender thread."""
        with self._lock:
            self.poses_committed += 1
            self.last_commit_mono_s = at_mono_s

    def note_send_attempt(self, at_mono_s: float) -> None:
        """About to call `set_target`. Counted BEFORE the blocking call.

        Before, deliberately: a send that never returns must be visible, and
        the pair with `sends_acknowledged` is what makes counting it early
        honest rather than the old app's mistake. Counting only successes
        would hide the blocked case entirely.
        """
        with self._lock:
            self.sends_attempted += 1
            self.last_attempt_mono_s = at_mono_s

    def note_send_ack(self, at_mono_s: float, send_ms: float, *, slow_ms: float) -> None:
        """`set_target` returned without raising."""
        with self._lock:
            self.sends_acknowledged += 1
            self._sends_in_window += 1
            self.last_ack_mono_s = at_mono_s
            self.send_stalled = False
            if send_ms > slow_ms:
                self.slow_sends += 1
                if send_ms > self.max_send_ms:
                    self.max_send_ms = send_ms

    def note_fault(self, where: str, words: str, *, at_mono_s: float | None = None) -> Fault:
        """One fault, counted, with its words kept. Logged here, at a rate.

        At WARNING, which is the single most consequential line in this
        module: the swallowed `set_target` exception was at DEBUG, and that
        is why a robot with every send failing looked healthy.
        """
        fault = Fault(
            at_mono_s=self.clock.mono() if at_mono_s is None else at_mono_s,
            where=where,
            words=words,
        )
        with self._lock:
            self.fault_count += 1
            total = self.fault_count
            self.faults.append(fault)
            if len(self.faults) > MAX_FAULTS_KEPT:
                del self.faults[:-MAX_FAULTS_KEPT]
            # BRIEF 894: counted every time, LOGGED at a rate. A daemon that
            # refuses every send faults ~47 times a second, and a line per
            # fault buried every other line on the Pi.
            seen = self._fault_log.setdefault(where, [0, 0, None])
            seen[0] += 1
            here = seen[0]
            line = None
            if here == 1:
                line = "first"
            elif here == 2:
                line = "second"
            elif fault.at_mono_s - seen[2] >= FAULT_LOG_EVERY_S:
                line = "minute"
            if line is not None:
                since, seen[1], seen[2] = here - seen[1], here, fault.at_mono_s
        if line == "first":
            log.warning("motion fault %d -- %s", total, fault.line())
        elif line == "second":
            log.warning(
                "motion fault %d -- %s (repeating: every %s fault is counted, "
                "one line a minute)", total, fault.line(), where,
            )
        elif line == "minute":
            log.warning(
                "motion fault %d -- %s (%d %s faults, %d since the last line)",
                total, fault.line(), here, where, since,
            )
        return fault

    def close_windows(self, now_mono_s: float) -> None:
        """Close any throughput window older than `_window_s`. Watch-thread.

        Called from `StallWatch.check`, which is the one thread that cannot
        be the thread that has stopped. `0.0` is a real, printable value and
        printing it is the entire point.
        """
        with self._lock:
            start = self._tick_window_start
            if start is not None and now_mono_s - start >= self._window_s:
                self.tick_hz = self._ticks_in_window / (now_mono_s - start)
                self._ticks_in_window = 0
                self._tick_window_start = now_mono_s
            start = self._send_window_start
            if start is not None and now_mono_s - start >= self._window_s:
                self.send_hz = self._sends_in_window / (now_mono_s - start)
                self._sends_in_window = 0
                self._send_window_start = now_mono_s

    def note_stalled(self, where: str, stalled: bool) -> None:
        with self._lock:
            if where == "tick":
                self.tick_stalled = stalled
            elif where == "send":
                self.send_stalled = stalled

    # -- readers ------------------------------------------------------------

    @property
    def last_fault(self) -> Fault | None:
        with self._lock:
            return self.faults[-1] if self.faults else None

    def state(self, *, now_mono_s: float | None = None) -> str:
        """Contract 3.10's three values for `status.motion`.

        The order of the branches is the rule:

          * a body whose motion system has not been started reports
            `unknown` -- it has not looked, and `ok` from a checker that
            could not run is the mistake the three-valued enum exists to
            prevent;
          * a motion system that cannot recover reports `fault` for the life
            of the process;
          * a stalled tick or a stalled send path reports `fault` while it is
            stalled, and `ok` again when either recovers. The history stays
            in `motion_detail.faults`, which is never reset, so a recovery
            can stop asserting a present fault but cannot hide a past one;
          * inside the start-up grace, before any tick has run, `unknown`.
        """
        now = self.clock.mono() if now_mono_s is None else now_mono_s
        with self._lock:
            if self.started_mono_s is None:
                return "unknown"
            if self.dead is not None:
                return "fault"
            if self.tick_stalled or self.send_stalled:
                return "fault"
            if self.last_tick_mono_s is None:
                waited = now - self.started_mono_s
                return "unknown" if waited < self.grace_s else "fault"
            return "ok"

    def attach_head_budget(self, budget) -> None:
        """Give this surface the manager's head-speed budget (task 145).

        A reference, not a copy: the budget's counters rise on the tick
        thread and `detail()` is called on the HTTP thread, so a copy taken
        at attach time would report the state at construction for ever --
        the shape of instrument fault my own notes name six times over.
        """
        self.head_budget = budget

    def detail(self) -> dict[str, object]:
        """The `status.motion_detail` object, contract 3.10.

        `faults`, `last_fault`, `sends_attempted` and `sends_acknowledged`
        are the four the contract requires of the object when it is present
        at all. The last two are required where `camera_detail` requires only
        the first two, and that is deliberate: the pair IS the diagnosis this
        field exists for, and an object that says it is motion health while
        carrying no send counts is the shape of thing that passes for ever
        because nobody can read anything out of it.
        """
        last = self.last_fault
        with self._lock:
            out: dict[str, object] = {
                "faults": self.fault_count,
                "last_fault": None if last is None else last.line(),
                "sends_attempted": self.sends_attempted,
                "sends_acknowledged": self.sends_acknowledged,
                "poses_committed": self.poses_committed,
                "ticks": self.ticks,
                "tick_hz": None if self.tick_hz is None else round(self.tick_hz, 2),
                "send_hz": None if self.send_hz is None else round(self.send_hz, 2),
                "slow_sends": self.slow_sends,
                "max_send_ms": round(self.max_send_ms, 1),
                "stalled": {"tick": self.tick_stalled, "send": self.send_stalled},
            }
            budget = self.head_budget
            if budget is not None:
                # Magnitudes and reasons only. The budget's own docstring
                # carries the privacy rule this obeys: a person's bearing is
                # their position, and no commanded goal, channel position,
                # target or origin goes on this surface.
                out["head_speed"] = budget.detail()
            if self.rt is not None:
                out["rt"] = self.rt
            if self.dead is not None:
                out["dead"] = self.dead
        return out


class StallWatch(threading.Thread):
    """The instrument that survives the fault it watches for.

    It reads floats and calls nothing that can block: not the SDK, not the
    sender's condition variable, not the tick. That is the same discipline
    the camera's `StallWatch` keeps, and for the same reason -- at the
    failure it is watching for, anything that had to ask the subsystem a
    question would be waiting with it. Here the two candidates are a tick
    thread wedged in a voice and a sender thread parked inside a WebSocket
    send to a dead daemon; a watch that took `_sender_cv` would park too.

    One fault per stall, not one per pass: a tick that is down stays down,
    and a fault counter that counts passes is a fault counter nobody can
    read.
    """

    def __init__(
        self,
        health: MotionHealth,
        clock=None,
        *,
        stall_s: float = STALL_S,
        period_s: float = STALL_PERIOD_S,
    ) -> None:
        super().__init__(name="body-motion-stall", daemon=True)
        self.health = health
        self.clock = clock or health.clock
        self.stall_s = stall_s
        self.period_s = period_s
        self._reported: set[str] = set()
        self._stopping = threading.Event()

    def check(self, now_mono_s: float | None = None) -> list[str]:
        """One pass. Returns what was newly reported as stalled this pass."""
        now = self.clock.mono() if now_mono_s is None else now_mono_s
        started = self.health.started_mono_s
        if started is None:
            return []
        # Close the throughput windows from here, not from the threads being
        # measured. See `MotionHealth.close_windows`.
        self.health.close_windows(now)
        newly: list[str] = []

        # -- the tick ------------------------------------------------------
        last_tick = self.health.last_tick_mono_s
        if last_tick is None:
            quiet, since = now - started, "start"
            in_grace = quiet < self.health.grace_s
        else:
            quiet, since = now - last_tick, "the last tick"
            in_grace = False
        if not in_grace and quiet >= self.stall_s:
            if "tick" not in self._reported:
                self._reported.add("tick")
                self.health.note_stalled("tick", True)
                self.health.note_fault(
                    "tick",
                    f"stalled: no tick for {quiet:.1f}s since {since} "
                    f"(threshold {self.stall_s:.1f}s)",
                    at_mono_s=now,
                )
                newly.append("tick")
        elif "tick" in self._reported:
            self._reported.discard("tick")
            self.health.note_stalled("tick", False)
            log.warning("motion tick recovered after a stall")

        # -- the send path --------------------------------------------------
        # Only meaningful once a pose has been committed and is waiting: a
        # body that is quiet because nothing asked it to move is not stalled,
        # which is the difference between this and a timeout on the tick.
        committed = self.health.last_commit_mono_s
        acked = self.health.last_ack_mono_s
        outstanding = committed is not None and (acked is None or acked < committed)
        if outstanding and (now - committed) >= self.stall_s:
            if "send" not in self._reported:
                self._reported.add("send")
                self.health.note_stalled("send", True)
                waited = now - committed
                self.health.note_fault(
                    "send",
                    f"stalled: a pose committed {waited:.1f}s ago has not been "
                    f"acknowledged (attempted {self.health.sends_attempted}, "
                    f"acknowledged {self.health.sends_acknowledged}, "
                    f"threshold {self.stall_s:.1f}s)",
                    at_mono_s=now,
                )
                newly.append("send")
        elif "send" in self._reported and not outstanding:
            self._reported.discard("send")
            self.health.note_stalled("send", False)
            log.warning("motion send path recovered after a stall")

        return newly

    def run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.check()
            except Exception:  # noqa: BLE001 -- a watchdog is not an app exit
                log.debug("motion stall watch pass raised", exc_info=True)
            self._stopping.wait(self.period_s)

    def stop(self) -> None:
        self._stopping.set()


__all__ = [
    "FAULT_LOG_EVERY_S",
    "FIRST_TICK_GRACE_S",
    "MonotonicClock",
    "MAX_FAULTS_KEPT",
    "STALL_PERIOD_S",
    "STALL_S",
    "Fault",
    "MotionHealth",
    "StallWatch",
]
