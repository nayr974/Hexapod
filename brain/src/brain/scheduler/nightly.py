"""The nightly window as a scheduler job: 01:45 to 04:45, one target date.

Task 18 Part A. `mind/nightly.py` owns the pool -- the `Faculty` registry, the
process per faculty, the two-stage kill, the per-(faculty, target date) stamp
in the `jobs` table. This module is the brain's half: the knobs, the job that
fires the window, the target date the job hands the pool, the gateway handle a
faculty's model call comes back through, and `/health.nightly`.

Three rules meet here, and each is a decision recorded rather than an option:

**The target date is the service day that just ended.** Task 11's
`boundary_0400` (`jobs.yaml`, `cron: "0 4 * * *"`; `docs/rules/brain-core.md`
s9 D9) makes 04:00 local the day boundary, so a window starting 01:45 on the
8th is still inside the service day that opened at 04:00 on the 7th, and the
7th is the day being summarised -- "a 3am-the-next-morning run summarizes the
day that just ENDED, not the empty new one" (`becoming.py:62-77`, 2026-06-10).
The date is computed ONCE, from the window's own scheduled fire rather than
from the clock at handler time, which is what fixes D2: "a coalesce catch-up
that fires after noon of the following day, or two days later, summarizes the
wrong day". `Scheduler.previous_fire` is the cron machinery that already
knows when the window should have started; the catch-up asks it and gets
01:45 whatever hour the brain actually booted.

**A missed window catches up; a killed one resumes.** They are different
mechanisms on purpose. `misfire: coalesce` plus the boot catch-up (task 11 D9,
`docs/rules/brain-core.md` s10 line 202) covers a brain that was down at
01:45. It deliberately does NOT cover a brain killed mid-window: the
killed-mid-run guard refuses that ("fan-out is non-atomic, do not wholesale
re-run", ops-6, 2026-06-09), and the rules doc says to keep it -- "becoming
has its own resume (section 4)". That resume is `arm_resume` below: on attach,
a brain that comes up inside the window with faculties still unstamped for the
target date arms the window job directly, and the pool skips the ones already
stamped `success`. One night, one date, only what is missing.

**The window's calls are ambient.** Tier A at priority 2 by default (the
contract's "0 interactive, 1 ambient, 2 nightly"), Tier B at priority 1 for
the taste verdicts and predict. The pool forces both onto every call a
faculty makes, so `ModelGateway._check_ambient_hold` -- which keys on tier and
priority, not on a registry (task 14 Part D.10, defect D-D1) -- holds a
window faculty while the robot speaks exactly as it holds the appraiser.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import os
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .jobs import JobSpec


def _robot_zone() -> _dt.tzinfo:
    """The robot's own zone. Deferred, for `boundary.robot_zone`'s own reason.

    One owner, imported, never a second copy: `store/boundary.py:48` resolves
    it from `context/blocks.py`'s `DEFAULT_TZ`, which is the same name
    `scheduler/jobs.py:35` reads when a jobs file declares no timezone. The
    import is inside the function because `context` and `store` close a cycle
    at module level, which is why `boundary` defers its own.
    """
    from ..store.boundary import robot_zone

    return robot_zone()

log = logging.getLogger("brain.scheduler.nightly")

WINDOW_JOB = "nightly_window"
ONCE_JOB = "nightly_once"
#: The mid-window resume is its OWN job, not a re-arming of the window job.
#: `Scheduler.start` calls `arm()`, which recomputes the next fire of every
#: cron job -- so a `schedule_in` on the window job placed at attach time (and
#: attach is before start, as it must be for `add_job`) is overwritten by the
#: window's own 01:45. A job with neither `cron` nor `every_s` is left alone
#: by `arm`, which is exactly what task 12 Part D built `schedule_in` for.
RESUME_JOB = "nightly_resume"

#: How long after `attach` a mid-window resume fires. Long enough that the
#: brain has finished coming up (the warm turn, the prelude, the probes),
#: short enough that a 03:10 restart is back in the night before 03:12.
RESUME_DELAY_S = 90.0

#: Margin over the window's own length for the job's wall-clock cap. The pool
#: kills its own faculties at their own timeouts; this cap is the backstop for
#: the pool itself, and it must exceed the window or a night that legitimately
#: runs to 04:45 is recorded as a timeout.
WINDOW_CAP_MARGIN_S = 600.0

#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
NIGHTLY_PRIORITY = 2
AMBIENT_PRIORITY = 1


# ------------------------------------------------------------------ knobs


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def _timeouts(value: str | None) -> dict[str, float]:
    """`BRAIN_NIGHTLY_TIMEOUTS="becoming=900,predict=45"` -> a mapping.

    Per-faculty overrides, because the rules give per-faculty numbers
    (becoming's children 900 s, episodic 90, things 120, predict 8) and a box
    that measures a different one must be able to say so without a code
    change. An unparseable entry is dropped with a line, never a failed start.
    """
    out: dict[str, float] = {}
    for part in (value or "").split(","):
        entry = part.strip()
        if not entry:
            continue
        name, _, raw = entry.partition("=")
        try:
            out[name.strip()] = float(raw)
        except ValueError:
            log.warning("nightly: BRAIN_NIGHTLY_TIMEOUTS entry %r ignored", entry)
    return out


@dataclass(frozen=True)
class NightlyConfig:
    """Every knob the night has. `deploy/brain.env.example` documents them."""

    enabled: bool = True
    #: `BRAIN_NIGHTLY_WINDOW`, local `HH:MM-HH:MM`. The rules' s1.2 span.
    window: tuple[str, str] = ("01:45", "04:45")
    #: `BRAIN_NIGHTLY_POOL`: how many faculties may be in flight at once.
    #: Two, not one: the box has the cores, and a faculty blocked on a model
    #: call should not stop a deterministic one behind it. Not more, because
    #: the window's Tier A calls queue on one engine anyway.
    size: int = 2
    #: `BRAIN_NIGHTLY_TIMEOUTS`, per faculty, seconds.
    timeouts: Mapping[str, float] = field(default_factory=dict)
    #: `BRAIN_NIGHTLY_ONCE_AT`, local `HH:MM`. Part F's "run once tonight",
    #: with no console and no shell into the process: set it, restart, and one
    #: window runs at that time and never re-arms.
    once_at: str | None = None
    #: BRIEF 471: `BRAIN_NIGHTLY_ONCE_DATE`, `YYYY-MM-DD`. The one-shot's target
    #: date, when it is not the service day the one-shot fires in -- a night
    #: whose legs must be run again late, for the day they were owed on.
    once_date: str | None = None
    #: BRIEF 471: `BRAIN_NIGHTLY_ONCE_ONLY`, comma-separated faculty names.
    #: The one-shot runs ONLY these, with the resume guard OFF for them (each
    #: runs even if already stamped for that date), and offers no owed dates.
    #: Every other leg hands on its stamped outcome. Empty: the whole window.
    once_only: tuple[str, ...] = ()
    #: `BRAIN_NIGHTLY_RESUME`: arm the mid-window resume on attach.
    resume: bool = True
    #: `BRAIN_NIGHTLY_GATEWAY`: let faculties make model calls at all. Off is
    #: the deterministic night -- every faculty runs, the model ones record
    #: "no gateway" in their outcome.
    gateway: bool = True

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> NightlyConfig:
        from mind.nightly import WINDOW_END, WINDOW_START, parse_window

        values = dict(env if env is not None else os.environ)
        get = values.get
        try:
            window = parse_window(get("BRAIN_NIGHTLY_WINDOW") or f"{WINDOW_START}-{WINDOW_END}")
        except ValueError as exc:
            log.warning("nightly: %s; using %s-%s", exc, WINDOW_START, WINDOW_END)
            window = (WINDOW_START, WINDOW_END)
        once = (get("BRAIN_NIGHTLY_ONCE_AT") or "").strip() or None
        if once:
            try:
                parse_window(f"{once}-{once}")
            except ValueError:
                log.warning("nightly: BRAIN_NIGHTLY_ONCE_AT=%r is not HH:MM; ignored", once)
                once = None
        once_date = (get("BRAIN_NIGHTLY_ONCE_DATE") or "").strip() or None
        if once_date:
            try:
                _dt.date.fromisoformat(once_date)
            except ValueError:
                log.warning("nightly: BRAIN_NIGHTLY_ONCE_DATE=%r is not YYYY-MM-DD; ignored",
                            once_date)
                once_date = None
        #: BRIEF 478: `,` or `+` between names. `tools/brain_env_set.py`'s knob
        #: pattern refuses a comma and allows `+`, so the once-run's three legs
        #: can be set by the tool (`interests+goals+correspond`).
        once_only = tuple(n.strip() for n in re.split(r"[,+]", get("BRAIN_NIGHTLY_ONCE_ONLY") or "")
                          if n.strip())
        return cls(
            once_date=once_date,
            once_only=once_only,
            enabled=_flag(get("BRAIN_NIGHTLY"), True),
            window=window,
            size=max(1, int(get("BRAIN_NIGHTLY_POOL") or 2)),
            timeouts=_timeouts(get("BRAIN_NIGHTLY_TIMEOUTS")),
            once_at=once,
            resume=_flag(get("BRAIN_NIGHTLY_RESUME"), True),
            gateway=_flag(get("BRAIN_NIGHTLY_GATEWAY"), True),
        )


# --------------------------------------------------- the store, from a child


@dataclass(frozen=True)
class StoreFactory:
    """A picklable "open the store" for a spawned faculty.

    The store is one SQLite file, so a worker opens its own connection to the
    same path -- WAL and a 5 s busy timeout are already set by `Store.open`,
    which is what makes several faculties writing at once safe. A frozen
    dataclass rather than a closure because the pool spawns: the child gets
    this by pickle and calls it once.
    """

    path: str

    def __call__(self) -> Any:  # pragma: no cover - runs in the child
        from ..store import Store

        return Store.open(self.path)


# ------------------------------------------------- the gateway, from a child


def gateway_caller(
    gateway: Any, loop: asyncio.AbstractEventLoop, *, timeout_s: float = 300.0
) -> Callable[[dict], dict]:
    """A blocking, thread-safe "issue this model call" for the pool's parent.

    The faculty is in a spawned process and cannot hold the gateway; the pool
    relays its request up the pipe to here. This runs on the pool's own
    thread, so the coroutine is submitted to the brain's loop and waited on --
    which is exactly what puts the call under `_check_ambient_hold`, the
    ambient registry and the gateway ledger, with the faculty's tier and
    priority on it.
    """
    from ..gateway import (
        AMBIENT_EXEMPT_TAG,
        EXEMPT_PAST_PREFILL,
        CompletionRequest,
        JsonReply,
        JsonRequest,
    )
    from ..turn import sampling as _sampling

    def replied(out: Mapping[str, Any]) -> JsonReply:
        """BRIEF 555: the object, with the engine's finish reason kept on it
        for the pool's `_serve` to send beside the reply."""
        reply = JsonReply(out)
        reply.finish_reason = getattr(out, "finish_reason", None)
        return reply

    async def issue(req: Mapping[str, Any]) -> dict[str, Any]:
        """BRIEF 599 (decision 216): 598's two things for a nightly call.

        It does not START while a reply is coming or being spoken: refused as
        a hold (`AmbientHeld`), which the child waits out by its one wait
        (`becoming.through_holds` -> `hold_waiter`, on the hold's `on_clear`)
        and then asks again. One IN FLIGHT when a reply becomes certain is
        deferrable work (`ModelGateway.abort_deferrable`, past its prefill or
        not): aborted, it reaches the child as a hold too (`failure_reply`),
        so it is asked again after the reply, and a window that ends first is
        a held leg (564), never an attempt."""
        from ..gateway import AmbientHeld, deferrable

        tier = str(req.get("tier") or "a")
        consumer = str(req.get("consumer") or "nightly")
        hold = getattr(gateway, "ambient_hold", None)
        deferring = getattr(hold, "deferring", None)
        try:
            shut = bool(callable(deferring) and deferring())
        except Exception:  # noqa: BLE001 - an unreadable valve holds nothing
            shut = False
        if shut:
            raise AmbientHeld(
                f"tier {tier}: {consumer} is nightly and a reply is coming",
                tier=tier, priority=int(req.get("priority", NIGHTLY_PRIORITY)),
                consumer=consumer, reason="a reply is coming")
        with deferrable.deferrable(f"nightly:{consumer}", nested=True):
            return await issue_now(req)

    async def issue_now(req: Mapping[str, Any]) -> dict[str, Any]:
        tier = str(req.get("tier") or "a")
        priority = int(req.get("priority", NIGHTLY_PRIORITY))
        tags = {"consumer": str(req.get("consumer") or "nightly"), "component": "nightly"}
        if req.get("method") == "stream_json":
            # Task 18 Part F.7, F3. The streamed JSON path: the same request
            # with the same schema, read as deltas so the gateway can say when
            # the prefill ended -- and, having said it, leave the call alone
            # when a voice turn takes the tier back (Part E's exemption, the
            # same tag `Brain._summary_completion` sets on the fold).
            #
            # A gateway too old to have `stream_json` gets the non-streaming
            # call instead: a night that comprehends without the exemption is
            # better than a night that does not comprehend.
            stream = getattr(gateway, "stream_json", None)
            if stream is not None:
                out = await stream(JsonRequest(
                    tier=tier, priority=priority, deadline_s=req.get("deadline_s"),
                    tags={**tags, AMBIENT_EXEMPT_TAG: EXEMPT_PAST_PREFILL},
                    messages=list(req.get("messages") or []),
                    schema=dict(req.get("schema") or {}),
                    schema_name=str(req.get("schema_name") or "response"),
                    max_tokens=req.get("max_tokens"),
                    **_sampling.request_kwargs(_sampling.JUDGING),
                ))
                return replied(out)
            log.info("nightly: this gateway has no stream_json; %s falls back to "
                     "complete_json (no past-prefill exemption)", tags["consumer"])
        if req.get("method") in ("complete_json", "stream_json"):
            out = await gateway.complete_json(JsonRequest(
                tier=tier, priority=priority, deadline_s=req.get("deadline_s"), tags=tags,
                messages=list(req.get("messages") or []),
                schema=dict(req.get("schema") or {}),
                schema_name=str(req.get("schema_name") or "response"),
                max_tokens=req.get("max_tokens"),
                **_sampling.request_kwargs(_sampling.JUDGING),
            ))
            return replied(out)
        completion = await gateway.complete(CompletionRequest(
            tier=tier, priority=priority, deadline_s=req.get("deadline_s"), tags=tags,
            messages=list(req.get("messages") or []),
            max_tokens=req.get("max_tokens"),
            **_sampling.request_kwargs(_sampling.JUDGING),
        ))
        return {"text": completion.text}

    def call(req: dict) -> dict:
        future = asyncio.run_coroutine_threadsafe(issue(req), loop)
        return future.result(timeout=timeout_s)

    return call


#: BRIEF 561: how long the pool's thread waits for the brain's loop to
#: register its wake-up on the hold (a hop onto the loop, not the wait).
HOLD_REGISTER_S = 5.0
#: BRIEF 561: the backstop re-ask of a hold that never fired its release,
#: when the hold has no leak bound of its own (`SpeechHold.max_s` is it).
HOLD_RECHECK_S = 300.0


def hold_waiter(gateway: Any, loop: asyncio.AbstractEventLoop
                ) -> Callable[[float], bool] | None:
    """BRIEF 561: the pool's wait for the gateway's hold to lift.

    THE GATEWAY HAS ITS OWN SIGNAL: `ModelGateway.ambient_hold` is the
    scheduler's `SpeechHold`, whose `on_release(callback)` runs the callback
    once when the valve opens (`release()`, or `held()` seeing his voice
    admission end). So a held nightly call is ONE SLEEPING WAIT on that,
    never a polling loop of calls: the callback is registered on the brain's
    loop (where `held()` is asked) and sets an event this blocking thread
    sleeps on, until `timeout_s` (the window's end). The only re-ask is the
    hold's own leak bound (`max_s`, 300 s): a release the valve never fired
    (an admission that ended with nobody asking) is seen at the next ask.

    `wait(timeout_s) -> True` when the hold lifted (or nothing holds), False
    when the time ran out first or the hold gives no signal. None when the
    gateway has no hold at all."""
    if getattr(gateway, "ambient_hold", None) is None:
        return None

    def wait(timeout_s: float) -> bool:
        hold = gateway.ambient_hold
        #: BRIEF 599: the release of EITHER hold (598's `on_clear`: the audio
        #: hold and the reply hold), where the valve has it; else the audio
        #: hold's own release, as before.
        on_release = getattr(hold, "on_clear", None) or getattr(hold, "on_release", None)
        if hold is None:
            return True
        if on_release is None:
            return False
        lifted = threading.Event()

        def wake(_why: str = "") -> None:
            lifted.set()

        async def register() -> bool:
            return bool(on_release(wake))

        end = time.monotonic() + max(0.0, float(timeout_s))
        recheck = float(getattr(hold, "max_s", 0.0) or HOLD_RECHECK_S)
        while True:
            try:
                waiting = asyncio.run_coroutine_threadsafe(register(), loop).result(
                    timeout=HOLD_REGISTER_S)
            except Exception as exc:  # noqa: BLE001 - an unreadable hold is a yield
                log.warning("nightly: the hold's release could not be awaited (%s)", exc)
                return False
            if not waiting:
                return True
            left = end - time.monotonic()
            if left <= 0:
                return False
            if lifted.wait(min(left, recheck)):
                return True

    return wait


# ------------------------------------------------------------- the window


class NightlyWindow:
    """The window: its knobs, its job, its target date, its health.

    Built in `brain/app.py` beside the mind and attached to the scheduler on
    the ASGI lifespan, the way the integration probes and the mind's ten jobs
    are -- for the same reason: which faculties exist depends on which engine
    modules this tree carries, and a job in `jobs.yaml` whose handler is
    missing writes an error row on every fire.
    """

    def __init__(
        self,
        *,
        store: Any,
        gateway: Any = None,
        config: NightlyConfig | None = None,
        store_path: str | None = None,
        pool: Any = None,
        loop: asyncio.AbstractEventLoop | None = None,
        session_id: str = "",
    ) -> None:
        from mind.nightly import NightlyPool

        from mind import faculties as faculty_registry

        self.config = config or NightlyConfig()
        self.store = store
        self.gateway = gateway
        self._loop = loop
        self._scheduler: Any = None
        self._registry = faculty_registry
        #: Import every engine module and let it register. A module task 18's
        #: other parts have not written yet is skipped with its reason, which
        #: `/health.nightly.skipped` reports.
        self.faculties = faculty_registry.assemble()
        path = store_path if store_path is not None else str(getattr(store, "path", ""))
        self.pool = pool if pool is not None else NightlyPool(
            store_factory=StoreFactory(path) if path else None,
            gateway_call=None,  # bound at attach: the loop is not running yet
            size=self.config.size,
            timeouts=self.config.timeouts,
            window=self.config.window,
            #: BRIEF 451: the live session, handed to the faculties.
            session_id=session_id,
        )
        self.last: dict[str, Any] = {}
        self.armed: str | None = None
        #: BRIEF 592: the live session, whose spoken lines the scene vectors keep.
        self._session_id = session_id

    # ---------------------------------------------------------- the specs

    @property
    def window_spec(self) -> JobSpec:
        from mind.nightly import cron_at, window_bounds

        start, end = self.config.window
        day = _dt.date(2026, 1, 1)
        begin, finish = window_bounds(day, start=start, end=end, tz="UTC")
        span = (finish - begin).total_seconds()
        return JobSpec(
            name=WINDOW_JOB,
            cron=cron_at(start),
            handler=WINDOW_JOB,
            # Task 11 D9's re-derivation, and the same one: a brain that was
            # down at 01:45 runs the window once at boot, on the target date
            # the missed fire had.
            misfire="coalesce",
            wall_cap_s=span + WINDOW_CAP_MARGIN_S,
        )

    @property
    def resume_spec(self) -> JobSpec:
        """The mid-window resume: no schedule of its own, armed by `attach`."""
        return JobSpec(
            name=RESUME_JOB,
            handler=RESUME_JOB,
            misfire="skip",
            wall_cap_s=self.window_spec.wall_cap_s,
        )

    @property
    def once_spec(self) -> JobSpec:
        """Part F's one-shot: no cron, armed by `schedule_in`, never re-armed."""
        return JobSpec(
            name=ONCE_JOB,
            handler=ONCE_JOB,
            misfire="skip",
            wall_cap_s=self.window_spec.wall_cap_s,
        )

    # -------------------------------------------------------- the handlers

    def target_date(self, *, at: _dt.datetime, job: str = WINDOW_JOB) -> _dt.date:
        """The service day this fire is for. The one place the rule is applied.

        For the cron window, from its own *scheduled* fire, not from `at`: a
        catch-up that runs at 09:00 is still the 01:45 window, and 01:45's
        target date is yesterday. For the one-shot, from `at` itself -- it has
        no schedule to look back at, and an arming at 22:00 or at 02:00 both
        name the service day that is ending, which is the one the night reads.
        """
        from mind.nightly import target_date_for

        fire = at
        scheduler = self._scheduler
        if job != ONCE_JOB and scheduler is not None:
            # The window's own cron, whichever job is asking: a resume at 03:10
            # is finishing the 01:45 window, and 01:45's date is the answer.
            try:
                previous = scheduler.previous_fire(scheduler.spec(WINDOW_JOB), at)
            except Exception:  # noqa: BLE001 - a missing spec is not a missed night
                previous = None
            if previous is not None:
                fire = previous
        return target_date_for(fire)

    def handler(self, job: str = WINDOW_JOB) -> Callable[[], Any]:
        async def run() -> None:
            await self.run_window(job=job)

        return run

    async def run_window(
        self, *, job: str = WINDOW_JOB, at: _dt.datetime | None = None
    ) -> dict[str, Any]:
        """Run one window, off the brain's loop, and record it."""
        scheduler = self._scheduler
        #: **THE ROBOT'S ZONE, NOT THE BOX'S** (211 step 2c). This fallback
        #: was `_dt.datetime.now().astimezone()`, which asks the BOX what time
        #: it is: `timedatectl` reads `Etc/UTC` on gx10-1 and
        #: `America/Vancouver` on gx10-2, so the nightly's own idea of the day
        #: was seven hours ahead of the robot's between 04:00Z and 11:00Z on
        #: the box that runs it, and right only by coincidence on the box that
        #: tested it. `robot_zone()` is the one owner, and the SAME name the
        #: scheduler's own default reads (`scheduler/jobs.py:35` imports
        #: `DEFAULT_TZ` for a jobs file that declares none), so the present
        #: and absent scheduler branches now agree about the zone instead of
        #: differing by wherever the box happens to be.
        now = at or (
            scheduler.time.now() if scheduler is not None
            else _dt.datetime.now(_robot_zone())
        )
        day = self.target_date(at=now, job=job)
        self.pool.gateway_call = self._gateway_call()
        #: BRIEF 561: a held call waits on the gateway's own signal, until
        #: the end of the window this run stands in (none outside one).
        self.pool.hold_wait = self._hold_wait()
        self.pool.window_end = self._window_end(now)
        only = self.config.once_only if job == ONCE_JOB else ()
        if job == ONCE_JOB and self.config.once_date:
            day = _dt.date.fromisoformat(self.config.once_date)
        log.info("nightly: window %s-%s for %s (%d faculties, pool %d%s)",
                 self.config.window[0], self.config.window[1], day,
                 len(self.pool.faculties()), self.config.size,
                 f", only {', '.join(only)}" if only else "")
        if only:
            #: BRIEF 471: the named legs, again, for the named day: the resume
            #: guard would skip a leg already stamped `success`, which is the
            #: whole of what a late re-run of that leg is for.
            payload = await asyncio.to_thread(
                self.pool.run, self.store, target_date=day, only=only, resume=False)
        else:
            payload = await asyncio.to_thread(self.pool.run, self.store, target_date=day)
        payload["job"] = job
        #: TOPIC PAGES (3.4): one vector per rebuilt card and the link
        #: proposals they give, here in the brain (the pass's children do
        #: not import it), after the window and off the loop.
        #: BRIEF 548: on the window's clock, read again now the pool is done
        #: (the draft read the wall clock inside the job).
        done = at or (scheduler.time.now() if scheduler is not None
                      else _dt.datetime.now(_robot_zone()))
        #: BRIEF 603: each of the brain's own legs below is stamped where the
        #: pool's legs are (`_brain_leg`), so its result outlives a restart.
        payload["page_vectors"] = await self._brain_leg(
            "page_vectors", day, lambda: self._page_vectors(done.timestamp()))
        #: BRIEF 953: THE SHORT LEGS FIRST, `page_reads` LAST. Its matched
        #: part (932) can run to the job's wall cap (12-10: cut at 11:55:01Z
        #: inside it), and `finding_vectors`, `scene_vectors` and the owed
        #: dates, ordered after it, never ran; now nothing waits behind it.
        #: BRIEF 566: the findings' backfill, beside the page vectors and for
        #: the same reason (the children do not import the brain): the
        #: questions' DETAILs written as finding rows once, and a vector for
        #: every finding row with none. Never on a turn.
        payload["finding_vectors"] = await self._brain_leg(
            "finding_vectors", day, lambda: self._finding_vectors(done.timestamp()))
        #: BRIEF 592: the scene vectors' backfill, the same pattern: a vector
        #: for every stored scene line and spoken line with none, what a
        #: notice's novelty is measured against. Never on a turn.
        payload["scene_vectors"] = await self._brain_leg("scene_vectors", day,
                                                         self._scene_vectors)
        self.last = payload
        states = {f["name"]: f["state"] for f in payload.get("faculties", [])}
        log.info("nightly: window for %s done: %s", day, states)
        payload["owed"] = {} if only else await self._run_owed(day)
        #: BRIEF 863b2: the day's web reads filed by their meaning (the
        #: embedder and ONE Tier B call a read; the code holds the verdict),
        #: here for the same reason: the children hold neither model.
        #: BRIEF 953: last, after the owed dates (see above).
        payload["page_reads"] = await self._brain_leg(
            "page_reads", day, lambda: self._page_reads(day, done.timestamp()))
        #: BRIEF 564: one INFO line a night with the dates a hold carried
        #: over (tonight's and the owed ones): no attempt spent, due next night.
        from mind.nightly import held_names

        carried = dict(payload["owed"].get("carried") or {})
        if held_names(payload):
            carried = {day.isoformat(): held_names(payload), **carried}
        if carried:
            log.info("nightly: carried over by a hold, due the next night: %s",
                     "; ".join(f"{d} ({', '.join(names)})"
                               for d, names in sorted(carried.items())))
        return payload

    async def _brain_leg(self, name: str, day: _dt.date,
                         leg: Callable[[], Any]) -> dict[str, Any]:
        """BRIEF 603: one of the brain's own legs (they run here, after the
        pool, and never raise), its result STAMPED AS THE POOL'S LEGS ARE:
        the `jobs` row `nightly:<name>@<day>` (`mind.nightly.stamp`), written
        when the leg ends -- whether it completed, yielded at the window's
        end (`yielded` on its outcome) or failed (`error`). Before, the
        result lived only in `self.last`, so a restart erased it (11-23: the
        legs ran 09:15 to 09:28Z and left no row). Off the loop."""
        from mind.nightly import DONE, FAILED, FacultyRun, stamp

        started = time.time()
        result = dict(await leg() or {})
        ended = time.time()
        run = FacultyRun(name=name, state=FAILED if result.get("error") else DONE,
                         started=started, ended=ended, ms=(ended - started) * 1000.0,
                         outcome=result, tier="", priority=0,
                         detail=str(result.get("error") or ""))
        try:
            await asyncio.to_thread(stamp, self.store, run, day,
                                    writer=getattr(self.pool, "writer", "mind.nightly"),
                                    window=self.config.window)
        except Exception:  # noqa: BLE001 - the row never costs the window
            log.warning("nightly: the %s leg's row was not written", name, exc_info=True)
        return result

    async def _page_vectors(self, now: float) -> dict[str, Any]:
        """Never raises: the window is worth more than a link proposal. `now`
        is the window's own clock. The draft's DRAFT-UNVERIFIED, read (548):
        `self.gateway` is the brain's `Gateway` (`build_nightly` hands it
        `brain.gateway`), whose async `embed(texts, *, query, deadline_s,
        priority, tags)` is the one `recall.embed_turn` calls; a window run
        with the gateway off (`BRAIN_NIGHTLY_GATEWAY=0`) embeds nothing and
        still proposes over the vectors already held."""
        try:
            from ..context.page_vectors import embed_pages

            gateway = self.gateway if self.config.gateway else None
            return await embed_pages(self.store, gateway, now=now)
        except Exception as exc:  # noqa: BLE001
            log.warning("nightly: the page vectors were not made (%s)", exc)
            return {"embedded": 0, "proposed": [], "error": f"{type(exc).__name__}: {exc}"}

    async def _page_reads(self, day: _dt.date, now: float) -> dict[str, Any]:
        """BRIEF 863b2: the leg `page_reads` (`page_reads.file_reads`), through
        the brain's `Gateway` (its embed and a Tier B call at the nightly's
        priority, deferred at his reply). With the gateway off it judges
        nothing and the reads wait. Never raises."""
        try:
            from ..context import page_reads

            if not self.config.gateway or self.gateway is None:
                return {"reads": 0, "filed": 0, "error": None, "why": "no gateway"}
            return await page_reads.file_reads(self.store, self.gateway, target_date=day,
                                               now=now)
        except Exception as exc:  # noqa: BLE001
            log.warning("nightly: the page reads were not filed (%s)", exc)
            return {"filed": 0, "error": f"{type(exc).__name__}: {exc}"}

    async def _finding_vectors(self, now: float) -> dict[str, Any]:
        """BRIEF 566: the nightly leg `finding_vectors` (`findings.backfill`),
        through the brain's `Gateway.embed`, the path `_page_vectors` takes;
        with the gateway off it still writes the finding rows and embeds
        nothing. Never raises."""
        try:
            from ..context.findings import backfill

            gateway = self.gateway if self.config.gateway else None
            return await backfill(self.store, gateway, now=now)
        except Exception as exc:  # noqa: BLE001
            log.warning("nightly: the finding vectors were not made (%s)", exc)
            return {"embedded": 0, "error": f"{type(exc).__name__}: {exc}"}

    async def _scene_vectors(self) -> dict[str, Any]:
        """BRIEF 592: the nightly leg `scene_vectors` (`notice.backfill`),
        through the brain's `Gateway.embed` as `_finding_vectors`. Never raises."""
        try:
            from ..mind_loop.notice import backfill

            gateway = self.gateway if self.config.gateway else None
            #: The card leg's wall (`page_cards`), the same window end.
            return await backfill(self.store, gateway,
                                  session_id=self._session_id or "reachy",
                                  window_end=self.pool.window_end)
        except Exception as exc:  # noqa: BLE001
            log.warning("nightly: the scene vectors were not made (%s)", exc)
            return {"embedded": 0, "error": f"{type(exc).__name__}: {exc}"}

    async def _run_owed(self, today: _dt.date) -> dict[str, Any]:
        """Offer earlier dates that are still owed. **Task 232 step 2.**

        THE DEFECT THIS CLOSES. `arm_resume` targets only the date of the
        window it is standing in, and refuses outright outside one
        (`if not (begin <= now < finish): return None`), so a leg that failed
        at the window's end -- or at a boot catch-up outside any window -- was
        never offered its date again: the next window targets the next date,
        and `nightly:<leg>@<date>` kept its `error` for ever. That is how
        `becoming`'s 2026-10-17 digest was lost to a 0.546 s `ConnectError`,
        and why the loss was permanent rather than late.

        It runs AFTER tonight's own window, never instead of it: tonight's
        date is the one a reader is waiting on, and a backlog must not delay
        it. Oldest owed date first, so a backlog drains in order.

        The pool does the rest with machinery it already had: `only=` limits
        the run to the legs that owe that date, and `resume=True` skips any
        that reached success in between, so "fan-out is non-atomic, do not
        wholesale re-run" holds unchanged.
        """
        from mind.nightly import abandon_exhausted, held_names, owed_dates

        out: dict[str, Any] = {}
        try:
            retired = await asyncio.to_thread(
                abandon_exhausted, self.store, today, writer=self.pool.writer,
                faculties=self.pool.faculties())
            owed = await asyncio.to_thread(
                owed_dates, self.store, today, faculties=self.pool.faculties())
        except Exception:  # noqa: BLE001 - a retry must never cost the window
            log.warning("nightly: owed-date scan failed", exc_info=True)
            return {"error": "scan failed"}
        if retired:
            log.info("nightly: abandoned after the retry bound: %s", retired)
            out["abandoned"] = retired
        for iso_day, names in owed.items():
            day = _dt.date.fromisoformat(iso_day)
            log.info("nightly: re-offering %s to %d owed faculties: %s",
                     iso_day, len(names), ", ".join(names))
            try:
                payload = await asyncio.to_thread(
                    self.pool.run, self.store, target_date=day, only=names)
            except Exception:  # noqa: BLE001
                log.warning("nightly: re-offer of %s failed", iso_day, exc_info=True)
                out.setdefault("failed", []).append(iso_day)
                continue
            out.setdefault("retried", {})[iso_day] = {
                f["name"]: f["state"] for f in payload.get("faculties", [])
                if f["name"] in set(names)
            }
            if held_names(payload):
                out.setdefault("carried", {})[iso_day] = held_names(payload)
        return out

    def _hold_wait(self) -> Callable[[float], bool] | None:
        """BRIEF 561: `hold_waiter` over this window's gateway and loop."""
        if not self.config.gateway or self.gateway is None:
            return None
        loop = self._loop
        if loop is None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:  # pragma: no cover - only outside the brain
                return None
        return hold_waiter(self.gateway, loop)

    def _window_end(self, now: _dt.datetime) -> float | None:
        """BRIEF 561: the end of the window `now` stands in (epoch seconds),
        the way `arm_resume` finds it; None outside a window."""
        from mind.nightly import window_bounds

        if now.tzinfo is None:
            return None
        try:
            start, end = self.config.window
            zone = str(now.tzinfo)
            begin, finish = window_bounds(now.date(), start=start, end=end, tz=zone)
            if now < begin:
                begin, finish = window_bounds(now.date() - _dt.timedelta(days=1),
                                              start=start, end=end, tz=zone)
            return finish.timestamp() if begin <= now < finish else None
        except Exception:  # noqa: BLE001 - no bound is no wait, never a lost night
            log.warning("nightly: the window's end could not be read", exc_info=True)
            return None

    def _gateway_call(self) -> Callable[[dict], dict] | None:
        if not self.config.gateway or self.gateway is None:
            return None
        loop = self._loop
        if loop is None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:  # pragma: no cover - only outside the brain
                return None
        return gateway_caller(self.gateway, loop)

    # ------------------------------------------------------------- attach

    def attach(self, scheduler: Any) -> list[str]:
        """Register the window job (and the one-shot), and arm any resume."""
        self._scheduler = scheduler
        if self._loop is None:
            try:
                self._loop = asyncio.get_running_loop()
            except RuntimeError:  # pragma: no cover - attach is on the loop
                self._loop = None
        registered: list[str] = []
        specs = ((self.window_spec, WINDOW_JOB), (self.resume_spec, RESUME_JOB),
                 (self.once_spec, ONCE_JOB))
        for spec, job in specs:
            if job == ONCE_JOB and not self.config.once_at:
                continue
            if job == RESUME_JOB and not self.config.resume:
                continue
            try:
                scheduler.add_job(spec, self.handler(job))
            except Exception:  # noqa: BLE001 - one bad job is not a dead brain
                log.warning("nightly: job %s could not be registered", job, exc_info=True)
                continue
            registered.append(job)
        if ONCE_JOB in registered:
            self._arm_once(scheduler)
        if RESUME_JOB in registered:
            self.arm_resume(scheduler)
        log.info("nightly: %d job(s) registered (%s)", len(registered), ", ".join(registered))
        return registered

    def _arm_once(self, scheduler: Any) -> None:
        """`BRAIN_NIGHTLY_ONCE_AT`: one window at that local time, once."""
        now = scheduler.time.now()
        hour, _, minute = (self.config.once_at or "").partition(":")
        target = now.replace(hour=int(hour), minute=int(minute or 0), second=0, microsecond=0)
        if target <= now:
            target += _dt.timedelta(days=1)
        delay = (target - now).total_seconds()
        scheduler.schedule_in(ONCE_JOB, delay, now=now)
        self.armed = target.isoformat()
        log.info("nightly: one window armed for %s (BRAIN_NIGHTLY_ONCE_AT)", self.armed)

    def arm_resume(self, scheduler: Any) -> str | None:
        """A brain that comes up inside the window finishes the night.

        Not the boot catch-up: that one is refused for a job killed mid-run
        ("fan-out is non-atomic, do not wholesale re-run"), which is exactly
        the state a brain killed at 03:10 leaves behind. This arms the window
        job directly, and the pool's per-(faculty, date) stamp is what makes
        it safe -- the faculties that finished are skipped, and only the
        missing ones run, on the same target date.
        """
        from mind.nightly import missing_for, window_bounds

        now = scheduler.time.now()
        start, end = self.config.window
        begin, finish = window_bounds(now.date(), start=start, end=end, tz=str(now.tzinfo))
        if now < begin:  # the window is later tonight; the cron has it
            begin, finish = window_bounds(
                now.date() - _dt.timedelta(days=1), start=start, end=end, tz=str(now.tzinfo))
        if not (begin <= now < finish):
            return None
        day = self.target_date(at=begin)
        missing = missing_for(self.store, day, self.pool.faculties())
        if not missing:
            log.info("nightly: inside the window for %s, nothing missing", day)
            return None
        scheduler.schedule_in(RESUME_JOB, RESUME_DELAY_S, now=now)
        self.armed = (now + _dt.timedelta(seconds=RESUME_DELAY_S)).isoformat()
        log.info("nightly: resuming %s for %s in %.0f s (%d faculties missing: %s)",
                 RESUME_JOB, day, RESUME_DELAY_S, len(missing), ", ".join(missing))
        return self.armed

    def close(self) -> None:
        """BRIEF 867 (rider): the pool stamps nothing more (`NightlyPool.close`),
        called by the brain's shutdown before its store closes."""
        close = getattr(self.pool, "close", None)
        if callable(close):
            close()

    # ------------------------------------------------------------- health

    def health(self) -> dict[str, Any]:
        """`/health.nightly`, the brief's Part A.3 shape."""
        from mind.nightly import stamps_for, target_date_for

        scheduler = self._scheduler
        #: The same correction as `run_window`'s, and it mattered more here:
        #: `/health.nightly` is READ BY EYE, so a day computed from the box
        #: put the wrong date in front of whoever was diagnosing the night.
        now = (scheduler.time.now() if scheduler is not None
               else _dt.datetime.now(_robot_zone()))
        day = self.target_date(at=now) if scheduler is not None else target_date_for(now)
        names = [f.name for f in self.pool.faculties()]
        rows = stamps_for(self.store, day, names)
        # Task 18 Part F, finding F1: only if it is a run of THIS target date.
        # `self.last` is written when the window returns, so for the 93 s the
        # night of 2026-09-06 was running the block showed the new date beside
        # the previous night's eighteen faculties, every one of them stamped
        # `"date": "2026-09-05"`. The stamps are per (faculty, target date) and
        # are written as each faculty lands, so falling through to them is also
        # the more live answer: a window in flight reports the faculties that
        # have finished it.
        same_day = str(self.last.get("target_date") or "") == day.isoformat()
        live = {f["name"]: f for f in (self.last.get("faculties") or [])} if same_day else {}
        faculties = []
        for name in names:
            if name in live:
                faculties.append(live[name])
                continue
            row = rows.get(name) or {}
            detail = row.get("after_guards") if isinstance(row.get("after_guards"), dict) else {}
            faculties.append({
                "name": name,
                "state": (detail or {}).get("state", "pending" if not row else row.get(
                    "last_status")),
                "started": (detail or {}).get("started"),
                "ended": (detail or {}).get("ended"),
                "ms": (detail or {}).get("ms", 0.0),
                "outcome": (detail or {}).get("outcome", {}),
            })
        next_window = None
        if scheduler is not None:
            with_next = scheduler.next_fire(WINDOW_JOB)
            next_window = with_next.isoformat() if with_next is not None else None
        return {
            "enabled": self.config.enabled,
            "window": f"{self.config.window[0]}-{self.config.window[1]}",
            "target_date": day.isoformat(),
            "faculties": faculties,
            "next_window": next_window,
            "armed": self.armed,
            "pool": self.config.size,
            "timeouts": dict(self.config.timeouts),
            "gateway": bool(self.config.gateway and self.gateway is not None),
            "skipped": self._registry.skipped(),
            "last": {k: v for k, v in self.last.items() if k != "faculties"},
        }


def build_nightly(brain: Any) -> NightlyWindow | None:
    """The one call `brain/app.py` makes. `None` is a brain with no night."""
    config = NightlyConfig.from_env(dict(os.environ))
    if not config.enabled:
        log.info("nightly: disabled (BRAIN_NIGHTLY=0)")
        return None
    try:
        #: BRIEF 451: the brain's own session id (`Config.session_id`, read
        #: once from `BRAIN_SESSION_ID`) is HANDED to the faculties, so the
        #: goals pass reads his turns of the live conversation and never a
        #: bench session's, without `mind/` spelling or env-reading the id.
        session = str(getattr(getattr(brain, "config", None), "session_id", "") or "")
        return NightlyWindow(store=brain.store, gateway=brain.gateway, config=config,
                             session_id=session)
    except Exception as exc:  # noqa: BLE001 - a broken night is not a dead brain
        log.warning("nightly: could not be built (%s: %s)", type(exc).__name__, exc)
        return None


__all__ = [
    "ONCE_JOB",
    "RESUME_DELAY_S",
    "RESUME_JOB",
    "WINDOW_JOB",
    "NightlyConfig",
    "NightlyWindow",
    "StoreFactory",
    "build_nightly",
    "gateway_caller",
    "hold_waiter",
]
