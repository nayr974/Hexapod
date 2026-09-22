"""The yield valve: `REWRITE-PLAN.md` 6.1's "ambient consumers yield".

The rule, verbatim from 6.1:

    Ambient consumers yield while the robot is speaking. Task 06 measured
    that on one GB10 the interactive decode plus the appraiser and gist hold
    the GPU at 96 % during a reply, and the TTS engine then cannot keep up
    with its own output; with the ambient streams paused it keeps up. **The
    scheduler holds** the appraiser, gist and enrichment from the first
    streamed token until the last audio chunk is out, then resumes them. The
    floor classifier is exempt, since it runs on Tier B at 2 % duty.

Two design decisions follow from that sentence and are recorded here because
task 14 Part D's brief offers the alternative.

**The scheduler holds, so the hold is the scheduler's.** The alternative was a
predicate each ambient job checks for itself. 6.1 names the holder ("the
scheduler holds"), and a scheduler-side hold is what makes the *registry* work:
"the appraiser, gist and enrichment" is a list of ambient jobs, and the scene
gist and the enrichment jobs do not exist yet (perception is Phase 4). A job
that registers itself ambient is held the day it is written with no edit here,
and `Scheduler.run_job` is the single chokepoint every one of them fires
through. The per-job predicate survives as a *second*, inner check inside
`brain.mind_loop.loop.tick_appraise` -- the brief's "mid-job before each Tier
call" -- for the window between the job firing and the model call leaving.

**The floor classifier is exempt structurally, not by an exception.** It is a
gate call on the turn's own path (`brain/turn/gates.py`, `classify`), not a
scheduler job, so nothing here can reach it: there is no `AMBIENT` entry to
leave out and no branch to get wrong. `tests/rules/test_yield.py` asserts it --
a held scheduler still lets a turn's gate call run -- rather than trusting the
reading.

**Nothing here starts a task.** The hold is set and cleared by the voice
gateway's observer (`brain/gateway_voice/driven.py`), and `held()` is only ever
asked at a job's fire, so the expiry is a comparison rather than a timer. That
matters: a hold that leaked -- a socket that died between `audio.start` and
`audio.end`, a run whose terminal frame never reached the observer -- would
stop the appraiser for the life of the process. `HOLD_MAX_S` bounds it.
"""

from __future__ import annotations

import logging
import time
from typing import Any

log = logging.getLogger("brain.scheduler")

__all__ = ["HOLD_MAX_S", "AMBIENT_JOBS", "SpeechHold"]

#: The longest a single reply may hold the ambient jobs before the hold is
#: treated as leaked and released on its own.
#:
#: It is a backstop, not a budget. The longest reply measured end to end on
#: this box is 92.6 s of Pi playback wall time (`bench/13/addendum/check1/
#: measure.md`, run `r2e076d487720`), and the run engine's own inactivity
#: watchdog ends a run at 120 s (`REWRITE-PLAN.md` 6.1, the stall watchdog), so
#: audio can legitimately still be going out well past either. 300 s is over
#: three times the longest reply seen and still short enough that a leak costs
#: at most five minutes of appraisals rather than a day of them.
HOLD_MAX_S = 300.0

#: The jobs 6.1 names, by the names they are registered under. `mind_appraise`
#: is `brain.mind_loop.loop.APPRAISE_JOB`; the gist and the enrichment jobs do
#: not exist yet (perception is Phase 4, `REWRITE-PLAN.md` 6.3), and when they
#: do they join this set -- or call `Scheduler.mark_ambient` at their own
#: attach, which is what `MindLoop.attach` does so this module never has to
#: import the mind.
AMBIENT_JOBS: frozenset[str] = frozenset({"mind_appraise"})


class SpeechHold:
    """Held or not, since when, why, and how much work it stopped.

    One instance per process, owned by `Scheduler`. Everything is plain
    attributes and a monotonic-free wall clock, because `/health` reports the
    `since` as an instant a human reads and the expiry only needs a duration.
    """

    def __init__(
        self,
        *,
        clock: Any = time.time,
        max_s: float = HOLD_MAX_S,
        enabled: bool = True,
    ) -> None:
        self.clock = clock
        self.max_s = float(max_s)
        #: `BRAIN_MIND_YIELD`. Off, `hold()` is a no-op and `held()` is always
        #: False -- which is task 14 Part D's `appraiser-on` arm, the loop
        #: running with the yield rule off.
        self.enabled = bool(enabled)
        self.since: float | None = None
        self.reason: str = ""
        #: Fires of an ambient job this hold stopped, process-lifetime.
        self.held_count: int = 0
        #: Jobs held, by name, so `/health` says which consumer yielded.
        self.held_by: dict[str, int] = {}
        #: Task 14 Part F.6, the yield rule's second half: calls that were
        #: already in flight when a voice turn was admitted and were
        #: **aborted** rather than waited for. A hold stops the next call;
        #: this counts the ones it could not stop because they were already
        #: out. `/health.mind.hold.aborted` and `.aborted_by`.
        self.aborted: int = 0
        self.aborted_by: dict[str, int] = {}
        self.holds: int = 0
        self.releases: int = 0
        self.expiries: int = 0
        self.last_release: str = ""
        #: Seconds of the last completed hold, for the results table.
        self.last_hold_s: float | None = None
        self.total_hold_s: float = 0.0
        #: Task 18, the 2026-09-07 ruling on the per-turn seal's warm: work
        #: that was DEFERRED rather than skipped, waiting for the last audio
        #: chunk. One-shot callbacks, fired by `release()` after the valve is
        #: open, so a callback that asks `held()` is told the truth. Nothing
        #: here starts a task and nothing here awaits: the callback is the
        #: caller's, and `Brain._defer_warm` hands the work back to its own
        #: loop with `call_soon_threadsafe`.
        self._release_waiters: list[Any] = []
        # Optional task-57 predicate; independent of the audio hold and its knob.
        self.admission: Any = None
        self._admission_was_held = False

    # ----------------------------------------------------------- the valve

    def now(self) -> float:
        return float(self.clock())

    def configure(self, *, enabled: bool | None = None, max_s: float | None = None) -> None:
        """Apply the knobs once they are known. `MindLoop.attach` calls it."""
        if enabled is not None:
            self.enabled = bool(enabled)
            if not self.enabled and self.since is not None:
                self.release("yield disabled")
        if max_s is not None:
            self.max_s = float(max_s)

    def hold(self, reason: str = "speaking") -> bool:
        """Take the hold. Idempotent: the first token of a reply wins.

        Re-holding does not restart `since`, so a reply whose audio arrives in
        several bursts is one hold with one duration, and the expiry is
        measured from the first streamed token as 6.1 says.
        """
        if not self.enabled:
            return False
        if self.since is not None:
            return False
        self.since = self.now()
        self.reason = reason
        self.holds += 1
        log.info("yield: ambient jobs held (%s)", reason)
        return True

    def release(self, why: str = "") -> float | None:
        """Let them go again. Returns how long the hold lasted, or None."""
        if self.since is None:
            return None
        duration = max(0.0, self.now() - self.since)
        self.since = None
        self.reason = ""
        self.releases += 1
        self.last_release = why
        self.last_hold_s = round(duration, 3)
        self.total_hold_s = round(self.total_hold_s + duration, 3)
        log.info("yield: ambient jobs resumed after %.2fs (%s)", duration, why)
        if not self.held():
            self._fire_release_waiters(why)
        return duration

    def held(self, now: float | None = None) -> bool:
        """Is the valve shut? The one question `Scheduler.run_job` asks.

        The expiry lives here rather than in a timer task (module docstring):
        a hold older than `max_s` is a leak, and it clears itself the next time
        anything asks.
        """
        try:
            external = bool(self.admission and self.admission())
        except Exception:
            external = False
        released = self._admission_was_held and not external
        self._admission_was_held = external
        if external:
            return True
        if released and self.since is None:
            self._fire_release_waiters("voice admission released")
        if self.since is None:
            return False
        at = self.now() if now is None else float(now)
        if at - self.since > self.max_s:
            self.expiries += 1
            log.warning(
                "yield: hold %r exceeded %.0fs and was released as leaked",
                self.reason,
                self.max_s,
            )
            self.release(f"expired after {self.max_s:g}s")
            return False
        return True

    def on_release(self, callback: Any) -> bool:
        """Run `callback(why)` once, the next time this hold releases.

        Task 18, the 2026-09-07 ruling: the per-turn seal's background warm is
        **deferred** until the last audio chunk is out, not skipped and not
        aborted. A deferral needs a wake-up the hold did not have -- `held()`
        is a question, `note_held` is a counter, and neither says "and come
        back when it is open".

        Returns False and registers nothing when the valve is already open, so
        the caller's shape is `if not hold.on_release(cb): cb("")` -- the race
        between asking and registering resolves to "do it now" rather than to
        "wait for a release that already happened". Callbacks are one-shot: a
        deferral that wants the next hold too registers again.
        """
        if not self.held():
            return False
        if callback in self._release_waiters:
            return True
        self._release_waiters.append(callback)
        return True

    def _fire_release_waiters(self, why: str) -> None:
        """Called by `release()`, after the valve is open. Never raises."""
        waiters, self._release_waiters = self._release_waiters, []
        for callback in waiters:
            try:
                callback(why)
            except Exception:  # noqa: BLE001 - a waiter never breaks a release
                log.exception("yield: a release waiter raised")

    def note_held(self, name: str) -> None:
        """One fire of `name` did not happen because of this hold."""
        self.held_count += 1
        self.held_by[name] = self.held_by.get(name, 0) + 1

    def note_aborted(self, name: str) -> None:
        """One in-flight call of `name` was aborted for a voice turn.

        Task 14 Part F.6. Called by `ModelGateway.abort_ambient`, which is on
        the admission path -- so this can be counted **before** the hold is
        taken, and usually is: the first streamed token of the reply is what
        takes the hold, and the abort happens when the turn is admitted.
        """
        self.aborted += 1
        self.aborted_by[name] = self.aborted_by.get(name, 0) + 1

    # ---------------------------------------------------------- the report

    def health(self) -> dict[str, Any]:
        """`/health.mind.hold` and `/health.scheduler.hold`.

        `held` and `active` are the same boolean under two names: `held` is
        what task 14 Part C's `/health.mind.hold` already reported and what
        `tests/rules/test_mind_loop.py` asserts; `active` is the name Part D's
        brief gives. Both are kept rather than renaming a live key.
        """
        active = self.since is not None
        return {
            "enabled": self.enabled,
            "active": active,
            "held": active,
            "since": _iso(self.since),
            "since_ts": self.since,
            "held_s": (round(self.now() - self.since, 3) if active else None),
            "reason": self.reason,
            "held_count": self.held_count,
            "held_by": dict(self.held_by),
            "aborted": self.aborted,
            "aborted_by": dict(self.aborted_by),
            "holds": self.holds,
            "releases": self.releases,
            "expiries": self.expiries,
            "last_release": self.last_release,
            "last_hold_s": self.last_hold_s,
            "total_hold_s": self.total_hold_s,
            "max_s": self.max_s,
            #: Task 18: deferred work waiting for the last audio chunk.
            "release_waiters": len(self._release_waiters),
        }


def _iso(ts: float | None) -> str | None:
    """The store's instant form, for a health object a human reads."""
    if ts is None:
        return None
    import datetime as _dt

    return (
        _dt.datetime.fromtimestamp(float(ts), _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
