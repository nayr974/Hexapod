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

import contextlib
import logging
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
        self.runners: dict[str, IntegrationRunner] = {}
        self._extra_jobs: list[tuple[JobSpec, Any]] = []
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
        }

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
                delay_s=self.first_probe_s + index * self.stagger_s,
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
    #: gateway mounted, and the job then writes `no_news` with the reason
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
                wall_cap_s=briefing_module.SUMMARIZE_WALL_CAP_S,
                #: KEPT EVEN THOUGH THE TRIGGER IMPLIES IT, for the reason
                #: `prefix_rewarm` keeps its own: a summary can then never
                #: precede a fetch however it was armed -- a hand-arm, a
                #: catch-up, or a trigger added later from somewhere else.
                after=("briefing_fetch",),
            ),
            briefing_module.summarize_handler(
                store=store, gateway=gateway, clock=clock, registry=registry
            ),
        )
    return supervisor


__all__ = [
    "JOB_PREFIX",
    "PROBE_WALL_CAP_S",
    "IntegrationSupervisor",
    "build_integrations",
    "job_name",
]
