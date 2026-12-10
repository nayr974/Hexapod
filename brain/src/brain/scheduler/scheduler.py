"""The runner: one asyncio task, the rules of `docs/rules/brain-core.md` s10.

The port of `/home/ryan/Repos/RRRobot/brain/reachyd/scheduler/scheduler.py`
with APScheduler taken out (`cron.py` is the trigger, the loop below is the
scheduler) and the subprocess path taken out (this slice's two jobs are
in-process handlers). What is kept, rule by rule:

| rule | rules doc | here |
|---|---|---|
| per-job misfire policy, `skip` or `coalesce` | s10 line 197 | `JobSpec.misfire`, `_due` |
| misfire grace 3600 s coalesce / 60 s skip | s10 line 198 | `jobs.GRACE_S`, `_due` |
| one instance per job | s10 line 199 | `Scheduler._running` |
| after-guards, else recorded `skipped` | s10 line 200 | `after_satisfied`, `run_job` |
| `AFTER_LOOKBACK_S` 26 h | s10 line 201 | `jobs.AFTER_LOOKBACK_S` |
| boot catch-up, coalesce cron jobs, once | s10 line 202 | `should_catch_up` |
| killed-mid-run guard | s10 line 203 | `should_catch_up`, `JobRow` |
| orphan `running` rows to `error` at boot | s10 line 204 | `JobLedger.mark_orphans` |
| catch-up off the startup path | s10 line 205 | `start()` spawns it |
| previous-fire window 8 days | s10 line 206 | `cron.PREVIOUS_FIRE_WINDOW_DAYS` |
| wall-clock cap, then cancel | s10 line 207 | `_run_capped` |
| timeout exit code 124, state `error` | s10 line 208 | `ledger.TIMEOUT_EXIT_CODE` |
| sub-minute `every_s` jobs must be `skip` | s10 line 209 | `jobs._spec` |
| last 1,000 chars of detail per run | s10 line 212 | `ledger.DETAIL_CHARS` |

Everything time-shaped goes through the injected `Timebase`, so
`tests/rules/test_scheduler.py` crosses a 26-hour lookback and a wall-clock
cap without sleeping.

Task 12 Part D adds three things, all additive and none of them RRRobot's:

* `add_job(spec, handler, delay_s=)` -- a job registered after start, because
  which integrations exist depends on a credentials file read at start and
  their interval is a backoff, not a cron line.
* `schedule_in(name, delay_s)` -- arm one job for a moment of the caller's
  choosing, and wake the loop so a sleep already in flight does not outlast
  it. A job with neither `cron` nor `every_s` leaves the due table when it
  fires and comes back only through this, which is how a variable interval is
  expressed on a scheduler whose loop is otherwise fixed-interval.
* `JobSpec.quiet` -- the `jobs` row, no `ledger` history. The integration
  probes run every 600 s when the thing is up (the 10 s retry floor until
  2026-10-14), and `ledger` is never pruned.

Task 14 Part D adds one more, `REWRITE-PLAN.md` 6.1's yield rule:

* `hold(reason)` / `release(why)` and the `ambient` set -- "the scheduler holds
  the appraiser, gist and enrichment from the first streamed token until the
  last audio chunk is out, then resumes them". An ambient job that fires while
  the hold is on does not run: it records `held` on its row and returns. Every
  other job is untouched, and the floor classifier is not a job at all
  (`hold.py`'s docstring has the whole reasoning).
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
import inspect
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

from .. import job_meter
from ..store import holders as _holders
from ..store.read_ahead import write_off_the_loop, written_off_the_loop
from .cron import PREVIOUS_FIRE_WINDOW_DAYS, CronSpec
from .hold import AMBIENT_JOBS, SpeechHold
from .jobs import AFTER_LOOKBACK_S, JobsFile, JobSpec
from .ledger import (
    ERROR,
    HANDLER_STATUS_KEY,
    HANDLER_STATUSES,
    HELD,
    MISFIRE,
    RUNNING,
    SKIPPED,
    SUCCESS,
    TIMEOUT_EXIT_CODE,
    JobLedger,
)
from .timebase import RealTime, Timebase

log = logging.getLogger("brain.scheduler")

#: A handler takes nothing and may be sync or async, as `scheduler.py:220-224`
#: allows ("res = handler(); if asyncio.iscoroutine(res): await res").
Handler = Callable[[], Awaitable[Any] | Any]

#: BRIEF 538 (planning's add-on): A JOB ON A TICK OF THIS MANY SECONDS OR LESS
#: LOGS ITS SUCCESS AT DEBUG. `mind_timers`' one-second "success" line was
#: about 86k INFO lines a day, a quarter of brain.log, saying nothing. Its
#: failure, timeout, skip or a run slower than its own tick still logs at INFO
#: or above (the warnings and errors elsewhere in this module are untouched).
#: Covers today: `mind_timers`, `mind_room_tasks`, `mind_presence` (1 s) and
#: `mind_subconscious` (2 s); the next fastest are 10 s spins, left at INFO.
FAST_JOB_LOG_S = 5


def outcome_level(spec: Any, status: str, ms: float) -> int:
    """The level a run's end line is logged at: DEBUG for a SUCCESS of a job
    whose `every_s` is at most `FAST_JOB_LOG_S` that finished inside its own
    tick; INFO for everything else, as before."""
    every = getattr(spec, "every_s", None)
    if (status == SUCCESS and every and 0 < every <= FAST_JOB_LOG_S
            and ms < every * 1000.0):
        return logging.DEBUG
    return logging.INFO


@dataclass(frozen=True)
class RunResult:
    """What one attempt to run a job did. The return of `run_job`."""

    name: str
    status: str
    detail: str = ""
    ms: float = 0.0
    triggered: tuple[RunResult, ...] = ()

    @property
    def ok(self) -> bool:
        return self.status == SUCCESS


class Scheduler:
    """Two jobs, one loop, one row per job on the store's `jobs` table."""

    def __init__(
        self,
        *,
        jobs: JobsFile,
        handlers: dict[str, Handler],
        ledger: JobLedger,
        time: Timebase | None = None,
        lookback_s: float = AFTER_LOOKBACK_S,
        hold: SpeechHold | None = None,
        ambient: Iterable[str] = AMBIENT_JOBS,
    ) -> None:
        self.jobs = jobs
        self.handlers = dict(handlers)
        self.ledger = ledger
        self.tz = ZoneInfo(jobs.timezone)
        self.time: Timebase = time or RealTime(self.tz)
        self.lookback_s = lookback_s
        self.crons: dict[str, CronSpec] = {
            j.name: CronSpec.parse(j.cron) for j in jobs.jobs if j.cron
        }
        self._running: set[str] = set()
        self._next: dict[str, _dt.datetime] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        #: BRIEF 878: job name -> the holder of the store whose work it is.
        self._holds: dict[str, Any] = {}
        #: BRIEF 892: the scheduler's own holder: a job no holder named runs
        #: as the scheduler's work, and `stop` awaits its threads (a cancel
        #: does not stop a `to_thread`). No job's thread is nobody's.
        self.threads = _holders.Holder("scheduler")
        self._loop_task: asyncio.Task[Any] | None = None
        self._catch_up_task: asyncio.Task[Any] | None = None
        self._stopping = False
        #: Task 12 Part D. `schedule_in` sets it, the loop's sleep waits on it:
        #: a job re-armed for sooner than the loop's current sleep must be able
        #: to wake it, or an integration probe that re-arms itself for 10 s
        #: from now sleeps until the next 04:00 instead.
        self._wake = asyncio.Event()
        #: Task 14 Part D. The 6.1 yield valve and the jobs it applies to. The
        #: set is seeded with the names 6.1 gives and grows through
        #: `mark_ambient`, which is how a job registered at runtime -- the
        #: mind's `mind_appraise`, and the scene gist when perception exists --
        #: declares itself ambient without this module importing it.
        self.speech_hold = hold if hold is not None else SpeechHold()
        self._ambient: set[str] = set(ambient)
        for spec in jobs.jobs:
            if spec.quiet:
                self.ledger.quiet.add(spec.name)

    # ------------------------------------------------------------ lookup

    def spec(self, name: str) -> JobSpec:
        try:
            return self.jobs.by_name[name]
        except KeyError:
            raise KeyError(f"no job named {name!r} in {self.jobs.path}") from None

    def next_fire(self, name: str) -> _dt.datetime | None:
        return self._next.get(name)

    @property
    def running(self) -> frozenset[str]:
        return frozenset(self._running)

    # --------------------------------------------- the yield valve (Part D)

    @property
    def ambient(self) -> frozenset[str]:
        """The jobs 6.1 holds while the robot speaks."""
        return frozenset(self._ambient)

    def mark_ambient(self, *names: str) -> None:
        """Declare jobs ambient. `MindLoop.attach` calls it for `mind_appraise`.

        Registering a name that is not a job is not an error: the scene gist
        and the enrichment jobs 6.1 names do not exist yet, and a set entry
        that never matches a fire costs nothing.
        """
        self._ambient.update(n for n in names if n)

    def hold(self, reason: str = "speaking", *, run_id: str | None = None) -> bool:
        """Hold the ambient jobs. The voice gateway's first-token signal.

        `run_id` is whose speech it is, passed straight through: the hold needs
        it to tell its own run's continuation from a new ambient call
        (`hold.py`'s `is_held_for`). Keyword-only and defaulted, so nothing
        that held without naming a run has to change -- and such a hold owns
        nothing and exempts nothing.
        """
        return self.speech_hold.hold(reason, run_id=run_id)

    def release(self, why: str = "") -> float | None:
        """Resume them. The voice gateway's last-audio-chunk signal."""
        return self.speech_hold.release(why)

    def held(self, name: str | None = None, now: _dt.datetime | None = None) -> bool:
        """Is the valve shut -- and, with a name, shut *for that job*?

        A job that is not ambient is never held, which is the whole of the
        floor classifier's exemption on the job side (`hold.py`): the gate call
        is not a job and cannot reach this at all.
        """
        if name is not None and name not in self._ambient:
            return False
        at = now.timestamp() if now is not None else None
        return self.speech_hold.held(at)

    # ------------------------------------------------- jobs added at runtime

    def add_job(
        self,
        spec: JobSpec,
        handler: Handler | None = None,
        *,
        delay_s: float | None = None,
        now: _dt.datetime | None = None,
    ) -> JobSpec:
        """Register a job that was not in `jobs.yaml`. Task 12 Part D.

        The integration probes are why this exists: which integrations there
        are depends on what `~/.config/hexapod/integrations.env` carries, and
        their interval is a backoff rather than a cron line, so they cannot be
        declared in a file that is read before any of that is known
        (`brain/integrations/supervisor.py`).

        A job with neither `cron` nor `every_s` fires only when something arms
        it -- `delay_s` here, `schedule_in` afterwards -- which is what makes a
        variable interval expressible at all.
        """
        at = now or self.time.now()
        self.jobs.add(spec)
        if handler is not None:
            self.handlers[spec.handler or spec.name] = handler
        if spec.quiet:
            self.ledger.quiet.add(spec.name)
        if spec.cron:
            self.crons[spec.name] = CronSpec.parse(spec.cron)
        self.ledger.register(spec)
        if spec.cron:
            self._next[spec.name] = self.crons[spec.name].next_after(at)
        elif spec.every_s:
            self._next[spec.name] = at + _dt.timedelta(seconds=spec.every_s)
        elif delay_s is not None:
            self.schedule_in(spec.name, delay_s, now=at)
        log.info(
            "job %s added at runtime (%s)",
            spec.name,
            spec.cron
            or (f"every {spec.every_s}s" if spec.every_s else f"armed for +{delay_s}s"),
        )
        return spec

    def schedule_in(
        self, name: str, delay_s: float, *, now: _dt.datetime | None = None
    ) -> _dt.datetime:
        """Arm one job for ``delay_s`` from now, and wake the loop.

        The wake matters: the loop sleeps until the nearest due time it knew
        about when it went to sleep, and a probe that re-arms itself from
        inside its own run is arming a job the sleeping loop has already
        forgotten.
        """
        at = (now or self.time.now()) + _dt.timedelta(seconds=max(0.0, float(delay_s)))
        self._next[name] = at
        self._wake.set()
        return at

    # ------------------------------------------------------- the decisions

    def after_satisfied(self, spec: JobSpec, now: _dt.datetime) -> tuple[bool, str]:
        """`scheduler.py:147-154`: every dep succeeded inside the lookback."""
        for dep in spec.after:
            last = self.ledger.last_success_at(dep)
            if last is None:
                return False, f"after {dep}: never succeeded"
            age = (now - last).total_seconds()
            if age > self.lookback_s:
                return False, f"after {dep}: last success {age / 3600:.1f} h ago"
        return True, ""

    def previous_fire(self, spec: JobSpec, now: _dt.datetime) -> _dt.datetime | None:
        cron = self.crons.get(spec.name)
        if cron is None:
            return None
        return cron.previous_at_or_before(now, window_days=PREVIOUS_FIRE_WINDOW_DAYS)

    def should_catch_up(self, spec: JobSpec, now: _dt.datetime) -> tuple[bool, str]:
        """`scheduler.py:173-182`, on the one-row ledger (`ledger.py` header).

        Coalesce cron jobs only; run once if the last scheduled fire was
        missed; never if the last run started and did not succeed, because
        that is the job that was killed mid-run.
        """
        if spec.misfire != "coalesce":
            return False, "misfire: skip"
        previous = self.previous_fire(spec, now)
        if previous is None:
            return False, "no fire in the search window"
        row = self.ledger.row(spec.name)
        if row is None or (row.last_start is None and row.last_status is None):
            return True, f"never run; missed {previous:%Y-%m-%d %H:%M}"
        success = row.last_success_at
        if success is not None and success >= previous:
            return False, f"already ran for {previous:%Y-%m-%d %H:%M}"
        if row.last_start is not None and (success is None or row.last_start > success):
            return False, f"killed mid-run ({row.last_status}); not re-running"
        return True, f"missed {previous:%Y-%m-%d %H:%M}"

    # ------------------------------------------------------------- running

    async def run_job(self, job: str | JobSpec, *, reason: str = "fire") -> RunResult:
        """One attempt: one-instance, after-guard, handler under its cap, row.

        Returns the terminal state, as `scheduler.py:210-243` does. It never
        raises for a job that failed: the failure is the row.
        """
        spec = self.spec(job) if isinstance(job, str) else job
        now = self.time.now()

        if self.held(spec.name):
            # `REWRITE-PLAN.md` 6.1, and the outermost gate on purpose: the
            # robot is speaking, so this fire does not happen at all. Recorded
            # like a skip (`ledger.HELD`) -- `last_start` untouched, so the
            # catch-up rule reads it as a job that did not run rather than one
            # killed mid-run -- and counted, because every ambient job is quiet
            # and the counter is the only place a held fire is visible.
            detail = f"held: {self.speech_hold.reason or 'the robot is speaking'}"
            self.speech_hold.note_held(spec.name)
            log.debug("job %s %s", spec.name, detail)
            await self._written(self.ledger.record, spec.name, HELD, now,
                                       detail=detail)
            return RunResult(spec.name, HELD, detail)

        if spec.name in self._running:
            # s10 line 199: `max_instances=1`, "prevents pile-up".
            detail = "already running"
            log.info("job %s skipped: %s", spec.name, detail)
            await self._written(self.ledger.record, spec.name, SKIPPED, now,
                                       detail=detail)
            return RunResult(spec.name, SKIPPED, detail)

        ok, why = self.after_satisfied(spec, now)
        if not ok:
            log.info("job %s skipped: %s", spec.name, why)
            await self._written(self.ledger.record, spec.name, SKIPPED, now,
                                       detail=why)
            return RunResult(spec.name, SKIPPED, why)

        handler = self.handlers.get(spec.handler or spec.name)
        self._running.add(spec.name)
        #: BRIEF 798b (3): the job row's writes on the store's writer, awaited
        #: in their order (`ledger.start` held his turn on 145 runs, `end` 59).
        try:
            await self._written(self.ledger.start, spec.name, now)
        except BaseException:
            self._running.discard(spec.name)
            raise
        started = self.time.monotonic()
        #: BRIEF 807: the stages the handler names (`job_meter.stage`), kept
        #: here so a run cut at its cap still writes the ones it finished.
        stages: dict[str, Any] = {}
        try:
            if handler is None:
                status, detail, code = ERROR, f"no handler {spec.handler!r}", None
                log.error("job %s: %s", spec.name, detail)
            else:
                status, detail, code = await self._run_capped(spec, handler,
                                                               stages=stages)
        except asyncio.CancelledError:
            # A cancel from outside (the scheduler is stopping) is still a run
            # that ended: the row must not be left `running`, or the next boot
            # reads it as killed mid-run and refuses its catch-up.
            self._write(
                self.ledger.end,
                spec.name,
                ERROR,
                self.time.now(),
                detail="cancelled: scheduler stopping",
            )
            self._running.discard(spec.name)
            raise
        finally:
            self._running.discard(spec.name)

        ms = (self.time.monotonic() - started) * 1000.0
        await self._written(
            self.ledger.end,
            spec.name,
            status,
            self.time.now(),
            detail=detail,
            exit_code=code,
            ms=ms,
            **({"stages": dict(stages)} if stages else {}),
        )
        log.log(outcome_level(spec, status, ms),
                "job %s %s in %.0f ms (%s)%s",
                spec.name, status, ms, reason, f": {detail}" if detail else "")

        triggered: list[RunResult] = []
        if status == SUCCESS:
            for name in spec.triggers:
                triggered.append(await self.run_job(name, reason=f"triggered by {spec.name}"))
        return RunResult(spec.name, status, detail, ms, tuple(triggered))

    @staticmethod
    def _outcome(result: Any) -> tuple[str, str, int | None]:
        """**250: A HANDLER THAT RETURNED IS NOT A HANDLER THAT SUCCEEDED.**

        This read `return SUCCESS, "", None` on both non-raising paths, so
        the handler's return value was discarded and every outcome short of
        an exception was recorded green. Inside the gates241 outage
        `briefing_summarize` wrote its OWN ledger row reading
        `unavailable / TierUnavailable: tier a is not answering / items 78 /
        stories 0` and the scheduler wrote `success` over the job row 2.2 ms
        later: Ryan got no briefing and `jobs` was green end to end.
        `reflective.py:304` records the same complaint from the other side
        ("`Scheduler._run_capped` discards the handler's return value and
        writes `success` with `detail=""` for all six outcomes").

        A handler may now ASK for a terminal status by returning a mapping
        carrying `job_status`. Opt-in and narrow on purpose:

        * only `HANDLER_STATUSES` is honoured -- `running` is not terminal
          and `error` is not askable, because a handler that wants `error`
          raises, and one quietly asking to be recorded broken instead of
          raising loses the traceback that makes the row worth reading;
        * an unknown value is IGNORED and the run is a success, because a
          typo must not invent a status the vocabulary does not have;
        * a handler that returns anything else -- which is all of them but
          one today -- is unchanged.

        The key is namespaced because the briefing's handler returns the
        same dict it writes to `state`, so a bare `status` would collide
        with a payload's own field.
        """
        if not isinstance(result, Mapping):
            return SUCCESS, "", None
        asked = result.get(HANDLER_STATUS_KEY)
        if not isinstance(asked, str) or asked not in HANDLER_STATUSES:
            return SUCCESS, "", None
        detail = result.get("reason")
        return asked, str(detail)[:200] if detail else "", None

    async def _run_capped(
        self, spec: JobSpec, handler: Handler, *,
        stages: dict[str, Any] | None = None,
    ) -> tuple[str, str, int | None]:
        """Run the handler, cancelling it at `wall_cap_s` (s10 line 207).

        Returns ``(status, detail, exit_code)``; the exit code is 124 and only
        124, for the cap (s10 line 208), because nothing here is a process.

        A SYNCHRONOUS handler is caught here, and in the same shape as an
        async one (task 13 Part C ruling 3). `Handler` allows both (`:62-64`)
        and `run_job`'s contract is RRRobot's -- "It never raises for a job
        that failed: the failure is the row" (`scheduler.py:210-243`) -- but
        a sync handler raises during the CALL, before there is a future to
        collect the exception from, so without this it escaped `run_job`, the
        row was left `running` by `ledger.start`, and `should_catch_up` read
        that as killed-mid-run and refused the job's catch-up from then on.
        `Exception`, not `BaseException`: an outside cancel is `run_job`'s to
        handle and is still the caller's to see.
        """
        #: BRIEF 580: the run's meter, bound BEFORE the handler is called so
        #: its coroutine's task (and every task it starts) carries it.
        meter = job_meter.JobMeter(spec.name, self.time.monotonic)
        if stages is not None:
            meter.stages = stages
        token = job_meter.bind(meter)
        #: BRIEF 878: a job a holder of the store registered as its own runs
        #: as that holder's work, so its threads are awaited by the holder's
        #: stop step (`brain.store.holders`), before the store closes.
        held = _holders.bind(self.holder_of(spec.name))
        #: BRIEF 930 (rider): and under its job's name, which a stop that
        #: waits on (or abandons) its thread says.
        job = _holders.bind_job(spec.name)
        try:
            try:
                result = handler()
            except Exception as error:  # noqa: BLE001 -- the failure is the row
                log.warning("job %s failed: %s", spec.name, error)
                return ERROR, f"{type(error).__name__}: {error}", None
            if not inspect.isawaitable(result):
                return self._outcome(result)
            work = asyncio.ensure_future(result)
        finally:
            _holders.unbind_job(job)
            _holders.unbind(held)
            job_meter.unbind(token)
        try:
            return await self._await_capped(spec, work, meter)
        finally:
            meter.close()

    async def _await_capped(
        self, spec: JobSpec, work: asyncio.Future[Any], meter: job_meter.JobMeter
    ) -> tuple[str, str, int | None]:
        """BRIEF 580: THE CAP MEASURES THE JOB'S OWN WORK, NOT ITS QUEUE.

        Before 580 this slept `wall_cap_s` once, so the time a job spent
        queued on another job's lock or behind another job's model call was
        charged to it: 11-22 01:15Z, `mind_presence`, `mind_rhythm` and
        `mind_residents` timed out having done nothing, queued on the mind
        lock `mind_taste` held across its Tier A calls. Now the cap's clock
        stops while the meter says the job is waiting (`job_meter.waiting`),
        and runs again when it is not; a job that is still over its cap of
        its own work is cancelled, and its ONE WARNING says what it was in
        and what it had waited on. Its work stays due: nothing a cancelled
        handler had not committed is marked done, and no retry is armed.
        """
        cap_s = float(spec.wall_cap_s)
        try:
            while True:
                meter.changed.clear()
                waits: set[asyncio.Future[Any]] = {work}
                changed = asyncio.ensure_future(meter.changed.wait())
                waits.add(changed)
                cap: asyncio.Future[Any] | None = None
                if not meter.waiting:
                    left = cap_s - meter.worked()
                    if left <= 1e-9:
                        changed.cancel()
                        break
                    cap = asyncio.ensure_future(self.time.sleep(left))
                    waits.add(cap)
                try:
                    await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in (changed, cap):
                        if task is not None and not task.done():
                            task.cancel()
                            with contextlib.suppress(asyncio.CancelledError, Exception):
                                await task
                if work.done():
                    error = work.exception()
                    if error is None:
                        return self._outcome(work.result())
                    log.warning("job %s failed: %s", spec.name, error)
                    return ERROR, f"{type(error).__name__}: {error}", None
        except asyncio.CancelledError:
            work.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await work
            raise

        what = meter.describe()
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await work
        detail = f"timed out after {spec.wall_cap_s:g}s"
        if what:
            detail = f"{detail} of its own work ({what})"
        log.warning("job %s %s; cancelled, its work stays due", spec.name, detail)
        return ERROR, detail, TIMEOUT_EXIT_CODE

    # --------------------------------------------------------------- boot

    async def catch_up_on_boot(self, now: _dt.datetime | None = None) -> list[str]:
        """Reconcile the orphans, then run every missed coalesce fire once."""
        at = now or self.time.now()
        self.ledger.mark_orphans([j.name for j in self.jobs.jobs], at)
        ran: list[str] = []
        for spec in self.jobs.jobs:
            do, why = self.should_catch_up(spec, at)
            if not do:
                log.debug("job %s: no catch-up (%s)", spec.name, why)
                continue
            log.info("boot catch-up: %s (%s)", spec.name, why)
            await self.run_job(spec, reason="boot catch-up")
            ran.append(spec.name)
        return ran

    # ---------------------------------------------------------- the loop

    def arm(self, now: _dt.datetime | None = None) -> None:
        """Register every job's row and compute its first fire."""
        at = now or self.time.now()
        for spec in self.jobs.jobs:
            self.ledger.register(spec)
            if spec.cron:
                self._next[spec.name] = self.crons[spec.name].next_after(at)
            elif spec.every_s:
                self._next[spec.name] = at + _dt.timedelta(seconds=spec.every_s)

    async def start(self, *, catch_up: bool = True) -> None:
        """Arm the jobs, start the loop, and put the catch-up behind it.

        s10 line 205: the catch-up is a background task, never on the startup
        path -- `main.py:47-49`, "it can take minutes per missed model job --
        must not block the socket".
        """
        self._stopping = False
        if self.threads.stopped:
            #: BRIEF 892: a scheduler started again takes threads again.
            self.threads = _holders.Holder("scheduler")
        self.arm()
        self._loop_task = asyncio.create_task(self._loop(), name="scheduler")
        if catch_up:
            self._catch_up_task = asyncio.create_task(
                self._catch_up_quietly(), name="scheduler-catch-up"
            )
        log.info(
            "scheduler started: %d job(s), tz=%s, next %s",
            len(self.jobs.jobs),
            self.jobs.timezone,
            {k: v.isoformat(timespec="minutes") for k, v in self._next.items()},
        )

    async def _catch_up_quietly(self) -> list[str]:
        try:
            return await self.catch_up_on_boot()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover - a boot must not die here
            log.warning("boot catch-up failed: %s", exc)
            return []

    async def _loop(self) -> None:
        try:
            while not self._stopping:
                now = self.time.now()
                if not self._next:
                    await self._sleep(3600.0)
                    continue
                due_at, name = min((when, key) for key, when in self._next.items())
                if due_at > now:
                    await self._sleep((due_at - now).total_seconds())
                    continue
                spec = self.spec(name)
                if spec.cron:
                    self._next[name] = self.crons[name].next_after(now)
                elif spec.every_s:
                    self._next[name] = now + _dt.timedelta(seconds=spec.every_s)
                else:
                    # Task 12 Part D: a job with no schedule of its own was
                    # armed by `schedule_in` and re-arms itself from inside its
                    # own run. It leaves the table until it does, so a probe
                    # that stops re-arming stops rather than spinning.
                    self._next.pop(name, None)
                self._dispatch(spec, due_at)
        except asyncio.CancelledError:
            raise

    async def _sleep(self, seconds: float) -> None:
        """Sleep on the timebase, or until `schedule_in` says something is due.

        Two awaitables and `FIRST_COMPLETED`, not one sleep: everything
        time-shaped goes through the injected `Timebase` (so a test drives it
        with `FakeTime`), and a `Timebase.sleep` in flight cannot be shortened.
        The event is the second door. Both are cancelled on the way out, so a
        `FakeTime` waiter never outlives the iteration that made it.
        """
        self._wake.clear()
        if seconds <= 0:
            return
        sleeper = asyncio.ensure_future(self.time.sleep(seconds))
        waker = asyncio.ensure_future(self._wake.wait())
        try:
            await asyncio.wait({sleeper, waker}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (sleeper, waker):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    def _dispatch(self, spec: JobSpec, scheduled_for: _dt.datetime) -> None:
        """Fire one job, unless it is late past its grace (s10 line 198)."""
        now = self.time.now()
        late = (now - scheduled_for).total_seconds()
        if late > spec.grace_s:
            detail = (
                f"misfire: {late:.0f}s late for {scheduled_for:%Y-%m-%d %H:%M}, "
                f"grace {spec.grace_s:g}s ({spec.misfire})"
            )
            log.warning("job %s %s", spec.name, detail)
            self._write(self.ledger.record, spec.name, MISFIRE, now, detail=detail)
            return
        task = asyncio.create_task(self._fire(spec), name=f"job:{spec.name}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _written(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 798b (3): a job-row write, awaited on the store's writer in
        its order. Under a `FakeTime` (a test driving the clock, where every
        step is a loop yield) it is made here, as before."""
        if isinstance(self.time, RealTime):
            return await written_off_the_loop(fn, *args, **kwargs)
        return fn(*args, **kwargs)

    def _write(self, fn: Any, *args: Any, **kwargs: Any) -> None:
        """BRIEF 798b (3): a job-row write nobody waits for (a misfire, a
        cancel), on the store's writer; inline under a `FakeTime`."""
        if isinstance(self.time, RealTime):
            write_off_the_loop(fn, *args, **kwargs)
            return
        fn(*args, **kwargs)

    async def _fire(self, spec: JobSpec) -> None:
        with contextlib.suppress(Exception):
            await self.run_job(spec)

    def hold_threads(self, name: str, holder: Any) -> None:
        """BRIEF 878: job `name`'s runs are `holder`'s work (`run_job`)."""
        self._holds[name] = holder

    def holder_of(self, name: str) -> Any:
        """BRIEF 892: whose work job `name`'s threads are: the holder that
        named it, else the scheduler's own."""
        return self._holds.get(name) or self.threads

    async def stop(self) -> None:
        """Stop the loop and every job in flight. Rows end terminal."""
        self._stopping = True
        for task in (self._loop_task, self._catch_up_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        for task in list(self._tasks):
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self._loop_task = None
        self._catch_up_task = None
        #: BRIEF 892: the cancelled jobs' threads (12-08 04:25:31Z: a mind
        #: faculty's `to_thread` read ran on through `stop.store`). This step
        #: returns when they have; a new one is refused. Held jobs' threads
        #: are their holder's step's (`stop.mind`). No timer: the shutdown's.
        await self.threads.stop()
        log.info("scheduler stopped")

    # ------------------------------------------------------------- health

    def health(self) -> dict[str, Any]:
        return {
            "timezone": self.jobs.timezone,
            "running": self._loop_task is not None and not self._loop_task.done(),
            "in_flight": sorted(self._running),
            # Task 14 Part D: the yield valve, and which jobs it applies to.
            "hold": {**self.speech_hold.health(), "ambient": sorted(self._ambient)},
            "jobs": [
                {
                    "name": spec.name,
                    "schedule": spec.cron or (f"every {spec.every_s}s" if spec.every_s else None),
                    "misfire": spec.misfire,
                    "after": list(spec.after),
                    "triggers": list(spec.triggers),
                    "wall_cap_s": spec.wall_cap_s,
                    "quiet": spec.quiet,
                    "ambient": spec.name in self._ambient,
                    "next_fire": (
                        self._next[spec.name].isoformat() if spec.name in self._next else None
                    ),
                    "last_status": getattr(self.ledger.row(spec.name), "last_status", None),
                }
                for spec in self.jobs.jobs
            ],
        }


__all__ = [
    "Handler",
    "RunResult",
    "Scheduler",
    "SpeechHold",
    "RUNNING",
    "SUCCESS",
    "ERROR",
    "SKIPPED",
    "MISFIRE",
    "HELD",
]
