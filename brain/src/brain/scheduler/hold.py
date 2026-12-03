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

**The hold knows WHICH RUN it is held for** (`run_id`, 2026-10-13). It did not
until a social turn killed itself with it: `social/submit.py` sends its remark
at `AMBIENT_PRIORITY` on tier a *by design*, so that a voice turn of Ryan's can
cancel it before its first token -- and with
`BRAIN_DECODE_PACING=first_clause_hold` a remark longer than its first clause
needs a SECOND request, which `ModelGateway._check_ambient_hold` then held
against the hold the run's own first token had just taken. 16 of 16 social runs
that sent a continuation died of `AmbientHeld`; 0 of 26 single-request runs
did. The hold exists to protect the audio and the continuation IS that audio,
so `gateway.py` exempts the holder's own burst -- which it can only ask if the
hold says whose it is. `None` is "nobody", and `None` never matches a request:
a taker that supplies no run id holds everything, including a request whose own
`run_id` tag is missing. The exemption is the SPEECH HOLD's only; the ambient
registry (`_register_ambient`) is untouched, so the remark stays abortable.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import time
from typing import Any

from .. import job_meter

log = logging.getLogger("brain.scheduler")

__all__ = ["HOLD_MAX_S", "AMBIENT_JOBS", "SpeechHold", "ask_deferrable", "embed_deferrable",
           "until_clear", "until_released", "wait_to_start"]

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


#: BRIEF 482 (1): `SpeechHold.holder`'s two words, one per thing that shuts it.
HOLDER_HIS_TURN = "his voice turn"
HOLDER_SPEAKING = "the robot speaking"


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
        #: WHOSE SPEECH THIS HOLD IS FOR, or `None` for "nobody said".
        #:
        #: Set by `hold()` from the taker's own `run_id` and cleared by
        #: `release()`, so it is never a stale id outliving the hold that
        #: carried it. `None` is the only value a taker that does not supply one
        #: leaves behind, and `is_held_for()` NEVER matches it -- not even
        #: against another `None` -- so a second taker anywhere inherits
        #: hold-everything rather than a blanket exemption.
        self.run_id: str | None = None
        #: Fires of an ambient job this hold stopped, process-lifetime.
        self.held_count: int = 0
        #: Jobs held, by name, so `/health` says which consumer yielded.
        self.held_by: dict[str, int] = {}
        #: 2026-10-13: calls let through because they are the HOLDER'S OWN
        #: continuation -- the burst of the very run whose first token took
        #: this hold (`ModelGateway._check_ambient_hold`). A fail-open path
        #: writes a row or moves a counter a census can read; this is that
        #: counter, and the day the exemption misfires it is not an absence.
        #: `/health.mind.hold.self_exempt` and `.self_exempt_by`.
        self.self_exempt: int = 0
        self.self_exempt_by: dict[str, int] = {}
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
        #: BRIEF 598: THE REPLY HOLD, a second and earlier hold beside the
        #: audio hold, and NOT part of `held()`. The audio hold rises at a
        #: reply's first token (and drops at its terminal when no audio is
        #: open yet, to rise again at `audio.start`); this one is up for every
        #: run whose reply is certain, from the run's start (his voice turn's
        #: admission, a greeting's or a bid's drive) to that reply's last
        #: audio, and is raised and lowered only by `RunEngine._reply_coming`.
        #: Run id -> the instant it rose. Only `deferring()` reads it, and only
        #: 596's waiters (`wait_to_start`) ask that: the gateway's ambient
        #: check, the scheduler's jobs, the deferred warm and seal and the
        #: nightly waiter all ask `held()`, which this does not touch.
        self._coming: dict[str, float] = {}
        #: `wait_to_start`'s wake-ups: fired, one-shot, at every release of
        #: either hold; the waiter asks `deferring()` again.
        self._clear_waiters: list[Any] = []
        #: BRIEF 600: the reply hold, PUBLISHED for perception's scene gist (a
        #: second process, which cannot be reached by `abort_deferrable`).
        #: `publish(coming, max_s)` is called with a copy of `_coming` (run id
        #: -> the wall instant it rose) at every rise and fall, and nowhere
        #: else; `app.py` sets it to the speech-onset writer's
        #: `note_reply_hold`. None (every test, every box without the
        #: gateway): nothing is published. Never raises into the hold.
        self.publish: Any = None
        #: BRIEF 612: the process's garbage collector (`collector.CollectorHold`),
        #: whose FULL collections wait while any reply is coming: `defer()` at
        #: the first rise, `resume(why)` when the last reply hold falls, and
        #: nowhere else. `serve` makes it (`Brain._lifespan` hands it here); None
        #: (every test that does not wire it): the collector is untouched.
        self.collector: Any = None
        #: BRIEF 616: the brain's `loop_watch.LoopLagWatch`, told the runs whose
        #: reply is coming at every rise and fall (`reply_coming(run_ids)`), so
        #: its floor is one audio block from the rise to the last audio.
        #: `Brain._wire_reply_watch` sets it; None: the watch is as before.
        self.loop_watch: Any = None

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

    def hold(self, reason: str = "speaking", *, run_id: str | None = None) -> bool:
        """Take the hold. Idempotent: the first token of a reply wins.

        Re-holding does not restart `since`, so a reply whose audio arrives in
        several bursts is one hold with one duration, and the expiry is
        measured from the first streamed token as 6.1 says.

        `run_id` is WHOSE speech this is, and the first taker owns it for the
        same reason it owns `since`: a re-hold returns False above and changes
        nothing, so a later run cannot steal the owner from the reply already
        speaking. Omitted, the owner is `None` and nothing is ever exempt from
        this hold (see `run_id` and `is_held_for`).
        """
        if not self.enabled:
            return False
        if self.since is not None:
            return False
        self.since = self.now()
        self.reason = reason
        self.run_id = str(run_id) if isinstance(run_id, str) and run_id else None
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
        #: With the hold goes its owner. A stale id would outlive the hold it
        #: was taken for and exempt a run that holds nothing.
        self.run_id = None
        self.releases += 1
        self.last_release = why
        self.last_hold_s = round(duration, 3)
        self.total_hold_s = round(self.total_hold_s + duration, 3)
        log.info("yield: ambient jobs resumed after %.2fs (%s)", duration, why)
        if not self.held():
            self._fire_release_waiters(why)
        self._fire_clear_waiters(why)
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
        if released:
            self._fire_clear_waiters("voice admission released")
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

    # ------------------------------------------------- the reply hold (598)

    def reply_coming(self, run_id: str) -> bool:
        """BRIEF 598: `run_id`'s reply is certain; raise the reply hold for it.

        Off with the yield knob, as `hold()` is. True when it rose."""
        if not self.enabled or not isinstance(run_id, str) or not run_id:
            return False
        if run_id in self._coming:
            return False
        self._coming[run_id] = self.now()
        log.info("yield: reply hold up for %s", run_id)
        if len(self._coming) == 1:
            self._collector("defer")
        self._tell_watch()
        self._publish()
        return True

    def reply_over(self, run_id: str, why: str = "") -> bool:
        """BRIEF 598: `run_id`'s reply is over (its last audio, or the run
        failed, was cancelled or had nothing to speak). Idempotent; never
        raises. The only caller is `RunEngine._reply_coming`'s exit."""
        since = self._coming.pop(str(run_id), None)
        if since is None:
            return False
        log.info("yield: reply hold down for %s after %.2fs (%s)",
                 run_id, max(0.0, self.now() - since), why)
        if not self._coming:
            self._collector("resume", why)
        self._tell_watch()
        self._publish()
        self._fire_clear_waiters(why)
        return True

    def _collector(self, step: str, *args: Any) -> None:
        """BRIEF 612: `collector.defer()` or `.resume(why)`. Never raises."""
        collector = self.collector
        if collector is None:
            return
        try:
            getattr(collector, step)(*args)
        except Exception:  # noqa: BLE001 - a collector never breaks a reply
            log.exception("yield: the collector could not %s", step)

    def _tell_watch(self) -> None:
        """BRIEF 616: the runs whose reply is coming, to the loop watch."""
        watch = self.loop_watch
        if watch is None:
            return
        try:
            watch.reply_coming(tuple(self._coming))
        except Exception:  # noqa: BLE001 - a diagnostic never breaks a reply
            log.exception("yield: the loop watch could not be told of the reply hold")

    def _publish(self) -> None:
        """BRIEF 600: hand the reply hold to `publish`. Never raises."""
        publish = self.publish
        if publish is None:
            return
        try:
            publish(dict(self._coming), self.max_s)
        except Exception:  # noqa: BLE001 - a publication never breaks a reply
            log.exception("yield: the reply hold could not be published")

    def reply_held(self, now: float | None = None) -> bool:
        """Is any reply coming? A reply hold older than `max_s` is a leak (a
        reply whose last audio was never reported) and is dropped here, the
        audio hold's own leak bound and the same comparison, not a timer."""
        if not self._coming:
            return False
        at = self.now() if now is None else float(now)
        for run_id, since in list(self._coming.items()):
            if at - since > self.max_s:
                log.warning("yield: reply hold for %s exceeded %.0fs and was dropped as leaked",
                            run_id, self.max_s)
                self.reply_over(run_id, f"expired after {self.max_s:g}s")
        return bool(self._coming)

    def deferring(self, now: float | None = None) -> bool:
        """BRIEF 598: does deferrable Tier B work wait? `held()` (the audio hold
        and his turn's admission) or the reply hold. `wait_to_start` is the one
        reader."""
        held = self.held(now)
        return self.reply_held(now) or held

    def on_clear(self, callback: Any) -> bool:
        """`on_release`'s twin for `deferring()`: run `callback(why)` once, at
        the next release of either hold. False, registering nothing, when
        nothing defers. The waiter asks `deferring()` again when woken."""
        if not self.deferring():
            return False
        if callback not in self._clear_waiters:
            self._clear_waiters.append(callback)
        return True

    def _fire_clear_waiters(self, why: str) -> None:
        """Never raises."""
        waiters, self._clear_waiters = self._clear_waiters, []
        for callback in waiters:
            try:
                callback(why)
            except Exception:  # noqa: BLE001 - a waiter never breaks a release
                log.exception("yield: a clear waiter raised")

    def holder(self) -> str:
        """BRIEF 482 (1): WHAT shuts the valve, in words, or "" when it is open.

        `held()` is a boolean, and a mull it stopped could say only "held"
        (three of them on 2026-11-14 23:14Z, each passed by the gate). Two
        things shut it, and they are told apart: his voice turn (the task-57
        admission predicate: his speech onset or his run in flight) and the
        robot's own reply (the audio hold, with its reason and its run).
        Asks the predicate once; never raises; changes no state.
        """
        try:
            external = bool(self.admission and self.admission())
        except Exception:  # noqa: BLE001 - an unreadable predicate names nothing
            external = False
        if external:
            return HOLDER_HIS_TURN
        if self.since is None:
            return ""
        run = f", run {self.run_id}" if self.run_id else ""
        return f"{HOLDER_SPEAKING} ({self.reason or 'speaking'}{run})"

    def is_held_for(self, run_id: Any) -> bool:
        """Is this hold the one `run_id`'s own first token took? FAILS CLOSED.

        The only question `ModelGateway._check_ambient_hold` asks of the owner,
        and the one place the `None` rule is written:

        * a hold with NO owner matches NOTHING -- a taker that supplies no run
          id inherits hold-everything, so a second taker added anywhere cannot
          become an accidental blanket exemption;
        * `None` does not match `None`. Two absences are not an identity, and
          the day both halves go missing the request is held, which is the
          direction that costs an appraisal rather than Ryan's reply;
        * a non-string or empty id on either side is an absent id, never a
          match. `in`/`is not None` would be the wrong test here: the owner is
          an opaque id, and the only empty value it can take IS absence.

        Asked of the hold rather than read off it so that the rule has one
        reader and one writer; the gateway adds the *burst* half (an ambient
        call a holding run happens to make under the same id is not its
        continuation), and this adds the *owner* half.
        """
        owner = self.run_id
        if not isinstance(owner, str) or not owner:
            return False
        if not isinstance(run_id, str) or not run_id:
            return False
        return run_id == owner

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

    def note_self_exempt(self, name: str) -> None:
        """One call of `name` was let through as the HOLDER'S OWN continuation.

        `note_held`'s mirror, and deliberately a separate counter rather than a
        `held_by` entry with a different spelling: `held_by` means "work this
        hold stopped" and a fire this hold *allowed* under the same name would
        be an instrument whose meaning changed under its own name. Counted at
        the gateway, after `held()` has already said yes, so it is exactly the
        population that would have raised `AmbientHeld` before 2026-10-13.
        """
        self.self_exempt += 1
        self.self_exempt_by[name] = self.self_exempt_by.get(name, 0) + 1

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
            #: 2026-10-13: whose speech this is, and the continuations let
            #: through because they were that run's own. A nested block of
            #: `/health.mind.hold`, so no `HEALTH_WRITES` entry: that surface
            #: is asserted equal to `Brain.health()`'s TOP-LEVEL keys.
            "run_id": self.run_id,
            "self_exempt": self.self_exempt,
            "self_exempt_by": dict(self.self_exempt_by),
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
            #: BRIEF 598: the runs whose reply is coming (the reply hold).
            "reply_coming": sorted(self._coming),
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


async def until_released(hold: Any, timeout_s: float) -> bool:
    """BRIEF 563: ONE sleeping wait, on the brain's loop, for a hold to lift.

    The async twin of `scheduler.nightly.hold_waiter` (561), for a caller that
    is ON the loop (the daytime briefing) rather than in a nightly child's
    thread: the callback goes on `hold.on_release` and this coroutine sleeps
    on it until `timeout_s` (the caller's bound). The only re-ask is the
    hold's own leak bound (`max_s`): a release the valve never fired (an
    admission that ended with nobody asking) is seen at the next ask.

    True when the hold lifted (or was already open); False when the time ran
    out first, or there is no hold or it gives no signal to wait on -- the
    caller then ends as held rather than calling into a valve it cannot
    watch. No counter: the bound ends it. Never raises."""
    on_release = getattr(hold, "on_release", None)
    if hold is None or on_release is None:
        return False
    #: BRIEF 580: a job asleep here is waiting on the hold, not working, so
    #: the scheduler's cap does not run while it sleeps (`job_meter`).
    try:
        holder = str(hold.holder() or "") if hasattr(hold, "holder") else ""
    except Exception:  # noqa: BLE001 - a label never stops the wait
        holder = ""
    async with job_meter.waiting(f"the speech hold ({holder or 'held'})"):
        return await _until_released(hold, on_release, timeout_s)


async def until_clear(hold: Any, timeout_s: float) -> bool:
    """BRIEF 599: `until_released`, woken by the release of EITHER hold (598's
    `on_clear`: the audio hold or the reply hold), for a caller with a bound
    of its own (the daytime briefing's next fire). A hold with no `on_clear`
    is `until_released`. True when nothing defers."""
    on_clear = getattr(hold, "on_clear", None)
    if hold is None or on_clear is None:
        return await until_released(hold, timeout_s)
    try:
        holder = str(hold.holder() or "") if hasattr(hold, "holder") else ""
    except Exception:  # noqa: BLE001 - a label never stops the wait
        holder = ""
    async with job_meter.waiting(f"the speech hold ({holder or 'a reply coming'})"):
        return await _until_released(hold, on_clear, timeout_s)


def his_turn(hold: Any) -> bool:
    """BRIEF 749: is a voice turn of his in flight (the hold's admission
    predicate, task 57)? Never raises."""
    try:
        admission = getattr(hold, "admission", None)
        return bool(admission and admission())
    except Exception:  # noqa: BLE001 - unread is not in flight
        return False


async def wait_to_start(hold: Any, *, tier_b: bool = False) -> bool:
    """BRIEF 596, widened by 598: a daytime inner-life call on gx10-2's Tier B
    does not START while a reply is coming or being spoken or a voice turn of
    his is in flight.

    It waits on `SpeechHold.deferring()`: `held()` (the audio hold, from the
    reply's first token to its last audio chunk, and the task-57 admission
    predicate for his turn) or the reply hold (598: from the run's start to its
    reply's last audio). Asked with nothing deferring this returns False at
    once and the call goes; otherwise it sleeps on `on_clear` with no bound of
    the caller's own (no timer, counter or cap: the only re-ask is the hold's
    leak bound, `max_s`), and returns True once nothing defers. Nothing is
    spent or cancelled here: the caller has not started yet. A hold with no
    `deferring` (a double) is 596's wait on `held()` alone.

    No hold, or one that cannot be read, is never a reason to wait. Never
    raises but for the caller's own cancel. BRIEF 599: nor is a reply run's own
    work (`gateway.deferrable.outside`): it never waits on its own reply."""
    if hold is None:
        return False
    from ..gateway import deferrable

    if deferrable.in_reply():
        return False
    if tier_b:
        from ..gateway_voice.tier_b_yield import sharing

        if sharing() and not his_turn(hold):
            #: BRIEF 749: under share a Tier B call waits for his turn only,
            #: never for the voice.
            return False
    deferring = getattr(hold, "deferring", None)
    on_clear = getattr(hold, "on_clear", None)
    if deferring is None or on_clear is None:
        try:
            shut = bool(hold.held())
        except Exception:  # noqa: BLE001 - an unreadable valve holds nothing
            return False
        if not shut:
            return False
        await until_released(hold, math.inf)
        return True
    try:
        shut = bool(deferring())
    except Exception:  # noqa: BLE001 - an unreadable valve holds nothing
        return False
    if not shut:
        return False
    try:
        holder = str(hold.holder() or "") if hasattr(hold, "holder") else ""
    except Exception:  # noqa: BLE001 - a label never stops the wait
        holder = ""
    loop = asyncio.get_running_loop()
    recheck = float(getattr(hold, "max_s", 0.0) or HOLD_MAX_S)
    async with job_meter.waiting(f"the speech hold ({holder or 'a reply coming'})"):
        while True:
            lifted = asyncio.Event()

            def wake(_why: str = "", _lifted: asyncio.Event = lifted) -> None:
                loop.call_soon_threadsafe(_lifted.set)

            try:
                if not on_clear(wake):
                    return True
            except Exception as exc:  # noqa: BLE001 - an unreadable hold is open
                log.info("yield: the reply hold could not be awaited (%s)", exc)
                return True
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(lifted.wait(), timeout=recheck)


async def ask_deferrable(hold: Any, name: str, ask: Any) -> Any:
    """BRIEF 599 (decision 216): 598's two things for ONE model call, at its
    call site, and nothing more: `wait_to_start` and `gateway.deferrable`.

    * It does not START while a reply is coming or being spoken: it waits on
      the one hold (`wait_to_start`, no bound of its own).
    * Its call runs inside a deferrable scope of its own (`nested`), so a reply
      that becomes certain while it is IN FLIGHT aborts it
      (`ModelGateway.abort_deferrable`, from `RunEngine._reply_coming`). The
      `AmbientAborted` that abort raises is not the caller's failure: nothing
      is returned to the caller, so nothing is written, stamped or spent by
      it; the call waits out the reply by the same wait and is asked again.
      One INFO line per loss.

    `ask` is a zero-argument callable returning the awaitable call; it is
    called again for each try. An `AmbientAborted` that this scope did not
    lose (the voice admission's `abort_ambient` on a Tier A call) is the
    caller's, as it always was. No timer, counter or cap: the only re-ask is
    the hold's own leak bound inside `wait_to_start`."""
    from ..gateway import deferrable
    from ..gateway.errors import AmbientAborted

    if deferrable.in_reply():
        #: A reply run's own call: never waits, never deferrable.
        return await ask()
    while True:
        await wait_to_start(hold)
        with deferrable.deferrable(name, nested=True) as scope:
            try:
                result = await ask()
            except AmbientAborted:
                if not scope.lost:
                    raise
                result = None
        if not scope.lost:
            #: A caller that swallows its call's failure (a fail-soft tool)
            #: is still asked again when the abort was this scope's.
            return result
        log.info("yield: %s lost its call to a reply coming; it is due again and is "
                 "asked after the reply", name)


async def embed_deferrable(gateway: Any, texts: Any, name: str, **kw: Any) -> list[Any]:
    """BRIEF 600 (decision 216): `ask_deferrable` for an EMBED BATCH, the one
    model call that is CPU on a thread rather than a request to cancel.

    Every vector, in order, for `texts`. The batch does not START while a reply
    is coming (`wait_to_start`); in flight it runs in a nested deferrable scope
    with `yielding=True`, so a reply becoming certain stops it after the text
    in hand (`ModelGateway.embed`) and the vectors already made are kept. The
    rest is RE-QUEUED: it waits out the reply by the same wait and goes again,
    so no row loses its vector. A reply run's own work never waits. No timer,
    counter or cap; one INFO line per split. `kw` is `embed`'s."""
    from ..gateway import deferrable
    from ..gateway.errors import AmbientAborted

    items = list(texts)
    if deferrable.in_reply() or not _takes(gateway.embed, "yielding"):
        #: A reply run's own work, or an embedder that cannot yield (a test
        #: double): one batch, as before 600.
        if not deferrable.in_reply():
            await wait_to_start(getattr(gateway, "ambient_hold", None))
        return list(await gateway.embed(items, **kw))
    hold = getattr(gateway, "ambient_hold", None)
    done: list[Any] = []
    while len(done) < len(items):
        await wait_to_start(hold)
        with deferrable.deferrable(name, nested=True) as scope:
            try:
                done.extend(await gateway.embed(items[len(done):], yielding=True, **kw))
                return done
            except AmbientAborted as exc:
                if not scope.lost:
                    raise
                done.extend(list(getattr(exc, "partial", None) or []))
        log.info("yield: %s split its embed batch at a reply coming (%d of %d made); "
                 "the rest goes after the reply", name, len(done), len(items))
    return done


def _takes(fn: Any, name: str) -> bool:
    """Does `fn` accept the keyword `name` (or `**kw`)? Never raises."""
    import inspect

    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.name == name or p.kind is inspect.Parameter.VAR_KEYWORD for p in params)


async def _until_released(hold: Any, on_release: Any, timeout_s: float) -> bool:
    """`until_released`'s body, inside its meter wait."""
    loop = asyncio.get_running_loop()
    end = loop.time() + max(0.0, float(timeout_s))
    recheck = float(getattr(hold, "max_s", 0.0) or HOLD_MAX_S)
    lifted = asyncio.Event()

    def wake(_why: str = "") -> None:
        lifted.set()

    while True:
        try:
            waiting = bool(on_release(wake))
        except Exception as exc:  # noqa: BLE001 - an unreadable hold is the bound
            log.info("yield: the hold's release could not be awaited (%s)", exc)
            return False
        if not waiting:
            return True
        left = end - loop.time()
        if left <= 0:
            return False
        try:
            await asyncio.wait_for(lifted.wait(), timeout=min(left, recheck))
            return True
        except TimeoutError:
            continue
