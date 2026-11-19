"""The wiring: three integrations, one job each, on the brain's scheduler.

`build_integrations(...)` is the single call `brain/app.py` makes, and it is
deliberately the same shape as `brain.tools.families.register_core_families`:
it takes the registry it will mutate and the store it will write, it contacts
nothing, and it returns the object the lifespan attaches to the scheduler.

    supervisor = build_integrations(registry=self.tools, store=self.store, config=cfg)
    ...                                     # `Brain.start`, no I/O
    supervisor.attach(self.scheduler)       # the lifespan, before `start()`

**Nothing here probes anything at build time.** The brief: "Integrations must
not block startup: the first probe runs shortly after start on the scheduler,
not inline." `attach` only arms a job; the first probe lands `FIRST_PROBE_S`
after the scheduler's loop begins, staggered by `STAGGER_S` per integration so
three probes do not leave the box together on every cycle.

**Why the probe is a scheduler job and not a task of its own.** The scheduler
already owns every property a probe needs and would otherwise be re-invented:
one instance at a time, a wall-clock cap that cancels a hung socket, a `jobs`
row the console reads, and a clean stop. What it did not own is a *variable*
interval, which is what backoff is; `Scheduler.schedule_in` (task 12 Part D) is
that one addition, and the handler re-arms itself from `IntegrationRunner`'s
backoff on every run, in a `finally`, so a probe cancelled at its cap still
comes back.

The probe jobs are declared `quiet`: they write their `jobs` row like every
other job, but no `ledger` history. A reachable integration probes every
`HEALTHY_INTERVAL_S` (600 s, so 144 runs a day each) and `ledger` is never
pruned (`docs/contracts/store.md` rule 2). **It was the brief's 10 s retry
floor until 2026-10-14 -- 8,640 runs a day, three of them, and for the
briefing that is 8,640 GETs a day at cbc.ca** while a BROKEN integration
waited 600 s; the ladder was upside down with respect to what it was probing
(gx10-1 read it live, task 172's window). What does reach the ledger is
one row per *transition*, from `IntegrationRunner`, which is the record worth
keeping and is bounded by how often the house actually breaks.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Iterable, Sequence
from typing import Any

from ..scheduler.jobs import JobSpec
from . import briefing as briefing_module
from . import home_assistant as ha_module
from . import roon as roon_module
from .base import (
    FIRST_PROBE_S,
    MAX_INTERVAL_S,
    MIN_INTERVAL_S,
    PROBE_TIMEOUT_S,
    STAGGER_S,
    Backoff,
    Integration,
    IntegrationRunner,
    IntegrationStatus,
)
from .secrets import IntegrationEnv, env_health, load_integration_env

log = logging.getLogger("brain.integrations")

#: `integration_<name>`. The scheduler's job names are flat and the `jobs`
#: table is keyed by them, so the prefix is what makes them greppable.
JOB_PREFIX = "integration_"

#: A probe's job cap. Well above `PROBE_TIMEOUT_S` and well below the floor
#: interval: the cap is a backstop for a socket that never returns, and if it
#: ever fires the probe's own timeout is the thing that is wrong.
PROBE_WALL_CAP_S = 20.0

#: BRIEF 407: `BRAIN_INTEGRATION_BOOT_PROBE_S`, how long `Brain.start` waits
#: for the first probe of every integration that OWNS a family, before the
#: boot seal. The same 2.0 s the scheduler's first probe used to wait
#: (`FIRST_PROBE_S`), so no family arrives later than it did; on gx10-1
#: home_assistant answered in 143-251 ms and roon in 5-9 ms (2026-11-08,
#: three boots). A probe still out at the budget is cancelled and probed by the
#: scheduler as before, and its family arrives late through
#: `Brain._on_tools_changed`. 0 is the old boot: nothing probed before the seal.
BOOT_PROBE_BUDGET_S = 2.0

#: The outcomes `probe_at_boot` records per integration.
BOOT_REGISTERED = "registered"
BOOT_UNREACHABLE = "unreachable"
BOOT_LATE = "late"
BOOT_NO_FAMILY = "no_family"


def job_name(integration: str) -> str:
    return JOB_PREFIX + integration


class IntegrationSupervisor:
    """The three runners, their jobs, and what `/health` says about them."""

    def __init__(
        self,
        integrations: Sequence[Integration],
        *,
        registry: Any,
        store: Any = None,
        env: IntegrationEnv | None = None,
        minimum_s: float = MIN_INTERVAL_S,
        maximum_s: float = MAX_INTERVAL_S,
        first_probe_s: float = FIRST_PROBE_S,
        stagger_s: float = STAGGER_S,
        jitter: float = 0.0,
        clock: Any = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.registry = registry
        self.store = store
        self.env = env
        self.first_probe_s = first_probe_s
        self.stagger_s = stagger_s
        self.log = logger or log
        self.scheduler: Any = None
        #: BRIEF 409: the wall clock `/health.integrations.briefing` reads the
        #: summary's age on (`None`, the real one, on the robot).
        self.clock = clock
        self.runners: dict[str, IntegrationRunner] = {}
        self._extra_jobs: list[tuple[JobSpec, Any]] = []
        #: BRIEF 407: what `probe_at_boot` found, `None` until it ran.
        self.boot: dict[str, Any] | None = None
        #: The integrations whose boot probe ANSWERED (up or down).
        self.boot_answered: set[str] = set()
        for integration in integrations:
            self.runners[integration.name] = IntegrationRunner(
                integration,
                registry=registry,
                store=store,
                backoff=Backoff(minimum=minimum_s, maximum=maximum_s, jitter=jitter),
                clock=clock,
                logger=self.log,
            )

    # --------------------------------------------------------------- reading

    def __iter__(self):
        return iter(self.runners.values())

    def __len__(self) -> int:
        return len(self.runners)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self.runners)

    def runner(self, name: str) -> IntegrationRunner:
        return self.runners[name]

    def status(self, name: str) -> IntegrationStatus:
        return self.runners[name].status

    def statuses(self) -> list[IntegrationStatus]:
        return [r.status for r in self.runners.values()]

    def unreachable_lines(self) -> list[str]:
        """What the Self block would print. `/health` and the tests read it;
        the block itself reads the `state` rows, not this object."""
        return [
            r.status.line
            for r in self.runners.values()
            if r.status.reachable is False and r.status.line
        ]

    def health(self) -> dict[str, Any]:
        """`GET /api/health`: "integrations' reachability"."""
        return {
            "credentials": env_health(self.env) if self.env is not None else None,
            "integrations": [r.status.health() for r in self.runners.values()],
            #: BRIEF 407: the boot probes, `None` when they never ran.
            "boot": self.boot,
            #: BRIEF 409: the summary row the family follows, and the
            #: summarise job's own last outcome beside it, so a held or
            #: timed-out run reads as `last_run.outcome` with the row still
            #: `fresh` rather than as a missing tool.
            "briefing": self._briefing_health(),
        }

    def _briefing_health(self) -> dict[str, Any] | None:
        if briefing_module.NAME not in self.runners or self.store is None:
            return None
        try:
            row = briefing_module.summary_state(self.store, now=self.clock)
            return {
                "summary": {key: row[key] for key in
                            ("present", "fresh", "at", "age_s", "no_news", "reason")}
                | {"stories": len(row["stories"])},
                "last_run": briefing_module.last_run_state(self.store) or None,
                #: BRIEF 514: calendars configured and last fetched, by count;
                #: never a URL, a name of an event or the rendered block.
                "calendars": {key: value for key, value in
                              briefing_module.calendar_state(
                                  self.store, now=self.clock).items()
                              if key != "block"} or None,
            }
        except Exception:  # noqa: BLE001 - /health never fails on one section
            self.log.warning("integrations: the briefing health could not be read",
                             exc_info=True)
            return None

    # ---------------------------------------------------------------- booting

    async def probe_at_boot(self, budget_s: float = BOOT_PROBE_BUDGET_S) -> dict[str, Any]:
        """BRIEF 407: the first probe of every family-owning integration, once,
        before the boot seal, bounded by `budget_s`.

        The chat template renders every tool definition at the head of the
        system message, so a family that registers after the seal moves the
        whole prefix and costs a realign and a full re-prefill. On gx10-1 every
        boot aligned three times (11, then 15, then 23 tools) because these
        probes landed 2 s after the seal on the scheduler. Probed here, the
        families they own are in the registry before `Brain._align` counts it.

        An integration with no family (the briefing: its family is keyed on
        the summary row, `briefing.apply_family`) is not probed: nothing it
        answers changes the seal. A probe still out at `budget_s` is cancelled
        (`probe_once` advances its backoff and re-raises), recorded `late`, and
        armed by `attach` at the usual first-probe delay, so its family comes
        through `Brain._on_tools_changed` exactly as every family used to.
        Never raises.
        """
        t0 = time.monotonic()
        outcomes: dict[str, dict[str, Any]] = {}
        runners = {name: r for name, r in self.runners.items() if r.integration.families}
        tasks: dict[str, asyncio.Task] = {}
        if budget_s > 0 and runners:
            for name, runner in runners.items():
                tasks[name] = asyncio.ensure_future(runner.probe_once())
            done, pending = await asyncio.wait(tasks.values(), timeout=budget_s)
            for task in pending:
                task.cancel()
            for task in pending:
                with contextlib.suppress(BaseException):
                    await task
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        for name, runner in self.runners.items():
            if name not in runners:
                outcomes[name] = {"outcome": BOOT_NO_FAMILY}
                continue
            task = tasks.get(name)
            if task is None or task.cancelled() or not task.done():
                outcomes[name] = {"outcome": BOOT_LATE}
                #: Cancelled at the budget: `probe_once` advanced the backoff,
                #: and `attach` arms the usual first probe for it instead.
                runner.next_probe_s = self.first_probe_s
                continue
            if task.exception() is not None:  # pragma: no cover - probe_once never raises
                outcomes[name] = {"outcome": BOOT_UNREACHABLE,
                                  "error": f"{type(task.exception()).__name__}"}
                continue
            self.boot_answered.add(name)
            families = list(runner.integration.families)
            if runner.registered:
                tools = sum(1 for t in self.registry if getattr(t, "family", None)
                            in families)
                outcomes[name] = {"outcome": BOOT_REGISTERED, "families": families,
                                  "tools": tools}
            else:
                outcomes[name] = {"outcome": BOOT_UNREACHABLE,
                                  "error": runner.status.last_error or ""}
        late = [n for n, o in outcomes.items() if o["outcome"] == BOOT_LATE]
        self.boot = {"budget_s": budget_s, "ms": elapsed_ms, "probes": outcomes,
                     "late": late}
        if budget_s <= 0:
            self.log.info("integrations: boot probes off (budget 0); every family "
                          "arrives on the scheduler, after the seal")
        else:
            self.log.info(
                "integrations: boot probes done in %d ms (budget %.1f s): %s; late: %s",
                elapsed_ms, budget_s,
                ", ".join(f"{n} {o['outcome']}" for n, o in outcomes.items()) or "-",
                ", ".join(late) or "none")
        return self.boot

    # ------------------------------------------------------------- attaching

    def add_job(self, spec: JobSpec, handler: Any) -> None:
        """A job this supervisor owns beyond the probes (the briefing fetch)."""
        self._extra_jobs.append((spec, handler))

    def attach(self, scheduler: Any) -> list[str]:
        """Register one probe job per integration and arm the first probe.

        Returns the job names, in the order they were armed. Nothing is
        probed here: `schedule_in` only writes a due time into the scheduler's
        table, and the scheduler's own loop is what fires it.
        """
        self.scheduler = scheduler
        armed: list[str] = []
        for index, (name, runner) in enumerate(self.runners.items()):
            #: BRIEF 407: a runner `probe_at_boot` already ran is armed from
            #: its own backoff (600 s when it answered), not at the first
            #: probe's 2 s: that second probe would ask the same question
            #: again two seconds after the answer.
            delay = (runner.next_probe_s if name in self.boot_answered
                     else self.first_probe_s + index * self.stagger_s)
            spec = JobSpec(
                name=job_name(name),
                kind="internal",
                handler=job_name(name),
                misfire="skip",
                wall_cap_s=PROBE_WALL_CAP_S,
                quiet=True,
            )
            scheduler.add_job(
                spec,
                self._handler(runner),
                delay_s=delay,
            )
            armed.append(spec.name)
        for spec, handler in self._extra_jobs:
            scheduler.add_job(spec, handler)
            armed.append(spec.name)
        self.log.info(
            "integrations: %d probe job(s) armed on the scheduler (%s); "
            "first probe in %.1f s, backoff %.0f-%.0f s",
            len(self.runners),
            ", ".join(armed),
            self.first_probe_s,
            self.runners[self.names[0]].backoff.minimum if self.runners else 0.0,
            self.runners[self.names[0]].backoff.maximum if self.runners else 0.0,
        )
        return armed

    def next_fire_of(self, name: str):
        """BRIEF 563: `() -> datetime | None`, the scheduler's next fire of one
        of this supervisor's jobs. Resolved at call time, not at build time,
        because the jobs are built before `attach` hands the supervisor its
        scheduler; None when there is none yet."""

        def next_fire() -> Any:
            if self.scheduler is None:
                return None
            return self.scheduler.next_fire(name)

        return next_fire

    def _handler(self, runner: IntegrationRunner):
        """One probe, then re-arm from the backoff. The re-arm is in a
        `finally`: a probe cancelled at the job's wall cap must still come
        back, or one hung socket ends the integration for the life of the
        process."""

        async def run() -> dict[str, Any]:
            try:
                status = await runner.probe_once()
                return status.event()
            finally:
                if self.scheduler is not None:
                    with contextlib.suppress(Exception):
                        self.scheduler.schedule_in(
                            job_name(runner.name), runner.next_probe_s
                        )

        return run

    # -------------------------------------------------------------- teardown

    async def aclose(self) -> None:
        """Close whatever client each module opened. Withdraws nothing: the
        registry dies with the process."""
        for runner in self.runners.values():
            closer = runner.integration.aclose
            if closer is None:
                continue
            with contextlib.suppress(Exception):
                await closer()


# ------------------------------------------------------------------ building


def build_integrations(
    *,
    registry: Any,
    store: Any = None,
    config: Any = None,
    env: IntegrationEnv | None = None,
    env_path: str | None = None,
    environ: dict[str, str] | None = None,
    transport: Any = None,
    connect: Any = None,
    clock: Any = None,
    only: Iterable[str] | None = None,
    #: TASK 170: the summarise job's one Tier A call. `None` is a brain with no
    #: gateway mounted, and the job then records `unavailable / no gateway`
    #: in `state.briefing.last_run` and keeps the summary row (brief 409)
    #: rather than raising -- the same shape as the fetch recording "skipped,
    #: no sources configured".
    gateway: Any = None,
) -> IntegrationSupervisor:
    """Read the credentials, build the three integrations, wire the jobs.

    `config` is `brain.app.Config` (duck-typed, so a test can pass anything
    with the attributes or nothing at all). `transport`, `connect` and `clock`
    are the test seams: an `httpx` transport for Home Assistant and the
    briefing, an `open_connection` stand-in for Roon, and a wall clock for
    `since`.
    """
    def knob(name: str, default: Any) -> Any:
        value = getattr(config, name, None)
        return default if value is None else value

    if env is None:
        env = load_integration_env(
            env_path or knob("integrations_env", None), environ=environ
        )

    probe_timeout = float(knob("integration_probe_timeout_s", PROBE_TIMEOUT_S))
    integrations: list[Integration] = [
        ha_module.build(env, transport=transport),
        #: 292: the store, for the storm detector's one countable row.
        roon_module.build(env, timeout_s=probe_timeout, connect=connect,
                          store=store),
        briefing_module.build(env, timeout_s=probe_timeout, transport=transport),
    ]
    if only is not None:
        wanted = set(only)
        integrations = [i for i in integrations if i.name in wanted]

    supervisor = IntegrationSupervisor(
        integrations,
        registry=registry,
        store=store,
        env=env,
        minimum_s=float(knob("integration_min_interval_s", MIN_INTERVAL_S)),
        maximum_s=float(knob("integration_max_interval_s", MAX_INTERVAL_S)),
        first_probe_s=float(knob("integration_first_probe_s", FIRST_PROBE_S)),
        clock=clock,
    )

    # `REWRITE-PLAN.md:705-707`: the briefing fetch is a scheduler job that
    # consults reachability first. It is registered whether or not there are
    # sources, because "skipped, no sources configured" every three hours is
    # the record that the shape is wired and the list is empty.
    brief = next((i for i in integrations if i.name == briefing_module.NAME), None)
    if brief is not None and isinstance(brief.probe, briefing_module.BriefingProbe):
        supervisor.add_job(
            JobSpec(
                name="briefing_fetch",
                cron=briefing_module.FETCH_CRON,
                kind="internal",
                handler="briefing_fetch",
                misfire="skip",
                wall_cap_s=briefing_module.FETCH_WALL_CAP_S,
                #: TASK 170 STEP 1: THE SUMMARY IS ARMED BY THE FETCH, not by a
                #: cron of its own. `jobs.yaml:48`'s `boundary_0400 triggers:
                #: [prefix_rewarm]` is the precedent, and `scheduler.py:381`
                #: fires them on success.
                #:
                #: A cron would have been a number to get wrong: brief 170 asked
                #: for `1 6,9,12,15,18,21`, carried from the old robot's
                #: `0 6,9,…` fetch, and THIS tree fetches at `17 */3` -- so the
                #: summary would have run 16 minutes BEFORE each fetch, reading
                #: the previous one's cache (still inside `FRESH_S`, so it would
                #: have looked like it worked) and finding nothing at all on the
                #: first run after the sources are placed. A trigger has no gap
                #: to get wrong, and it cannot drift when `FETCH_CRON` moves.
                triggers=("briefing_summarize",),
            ),
            briefing_module.fetch_handler(
                brief, brief.probe, store=store, clock=clock, registry=registry
            ),
        )
        #: NO CRON AND NO `every_s`: "a job with neither fires only when
        #: something arms it" (`Scheduler.add_job`'s own docstring). Registered
        #: HERE and not in `jobs.yaml` because `after` there is validated
        #: against the FILE (`jobs.py:170-173`) and `briefing_fetch` is a
        #: runtime job -- a declared dependency would raise `JobsError` and the
        #: brain would refuse to load its registry at boot. Between two runtime
        #: jobs the guard resolves through the LEDGER by name
        #: (`scheduler.py:266-275`), which is what makes this work at all.
        supervisor.add_job(
            JobSpec(
                name="briefing_summarize",
                kind="internal",
                handler="briefing_summarize",
                misfire="coalesce",
                #: BRIEF 563: a held run waits out the hold inside the run,
                #: to the next scheduled briefing, so the cap covers that wait.
                wall_cap_s=briefing_module.SUMMARIZE_HELD_CAP_S,
                #: KEPT EVEN THOUGH THE TRIGGER IMPLIES IT, for the reason
                #: `prefix_rewarm` keeps its own: a summary can then never
                #: precede a fetch however it was armed -- a hand-arm, a
                #: catch-up, or a trigger added later from somewhere else.
                after=("briefing_fetch",),
            ),
            briefing_module.summarize_handler(
                store=store, gateway=gateway, clock=clock, registry=registry,
                #: BRIEF 563: a HELD summarise waits on the hold's release up
                #: to the next scheduled briefing, the next `briefing_fetch`
                #: fire. Late-bound: `supervisor.scheduler` is set by
                #: `attach`, after this registration.
                next_briefing=supervisor.next_fire_of("briefing_fetch"),
            ),
        )
    return supervisor


__all__ = [
    "BOOT_LATE",
    "BOOT_NO_FAMILY",
    "BOOT_PROBE_BUDGET_S",
    "BOOT_REGISTERED",
    "BOOT_UNREACHABLE",
    "JOB_PREFIX",
    "PROBE_WALL_CAP_S",
    "IntegrationSupervisor",
    "build_integrations",
    "job_name",
]
