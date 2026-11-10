"""The brain's integrations: a probe, a backoff, a status row, a family.

`REWRITE-PLAN.md:494-498`, the whole shape in five lines:

> Integrations are one module each (`roon`, `home_assistant`, `briefing`)
> behind a common shape: a reachability probe with backoff, a tool family
> that is registered only while reachable, and a status row the console and
> the self block can read. The model sees "music control unavailable" as a
> fact, not an error.

    from brain.integrations import build_integrations

    supervisor = build_integrations(registry=registry, store=store, config=cfg)
    supervisor.attach(scheduler)      # arms one probe job per integration

Layout:

* `base.py`       `Integration(name, probe, families, status)`, the `Backoff`
                  state machine (10 s to 600 s, reset on success), and
                  `IntegrationRunner`, which turns one probe into a registry
                  mutation, a `state.integration.<name>` row and a `ledger`
                  row. `sanitize_error` is here: no token and no URL query
                  ever reaches a status row.
* `secrets.py`    `~/.config/hexapod/integrations.env`, read with the same
                  parser as `brain.env` and never printed.
* `home_assistant.py`  `GET /api/` as the probe; four typed tools -- areas,
                  entities, one state, one service call on a named entity --
                  with enumerated domains and services and no free-form call.
* `roon.py`       a TCP reachability probe against `ROON_CORE`; the family is
                  `roon_status` only, this slice.
* `briefing.py`   the fetch job's shape with an empty source list; "no sources
                  configured" is an absence, not an error.
* `supervisor.py` `build_integrations`, and the scheduler jobs.

The registry mutation is the reason the whole thing exists:
`ToolRegistry.withdraw_family` is safe mid-turn (`docs/rules/archive/tools-rrrobot-2026-09-06.md`
T9), so a family disappears the moment its integration does and the model is never
offered a tool that cannot work. `docs/rules/archive/tools-rrrobot-2026-09-06.md` records the cost
of the alternative: commit `0171643`, 2026-06-21, "~a dozen tool calls" spent on a
tool that clean-failed.
"""

from __future__ import annotations

from .base import (
    BACKOFF_FACTOR,
    FIRST_PROBE_S,
    HEALTHY_INTERVAL_S,
    MAX_INTERVAL_S,
    MIN_INTERVAL_S,
    PROBE_TIMEOUT_S,
    STAGGER_S,
    STATE_PREFIX,
    WRITER,
    Backoff,
    Integration,
    IntegrationRunner,
    IntegrationStatus,
    Probe,
    ProbeOutcome,
    sanitize_error,
    utc_iso,
)
from .secrets import (
    DEFAULT_INTEGRATIONS_ENV,
    KEYS,
    IntegrationEnv,
    env_health,
    load_integration_env,
)
from .supervisor import (
    BOOT_PROBE_BUDGET_S,
    JOB_PREFIX,
    PROBE_WALL_CAP_S,
    IntegrationSupervisor,
    build_integrations,
    job_name,
)

__all__ = [
    "BACKOFF_FACTOR",
    "BOOT_PROBE_BUDGET_S",
    "DEFAULT_INTEGRATIONS_ENV",
    "FIRST_PROBE_S",
    "JOB_PREFIX",
    "KEYS",
    "HEALTHY_INTERVAL_S",
    "MAX_INTERVAL_S",
    "MIN_INTERVAL_S",
    "PROBE_TIMEOUT_S",
    "PROBE_WALL_CAP_S",
    "STAGGER_S",
    "STATE_PREFIX",
    "WRITER",
    "Backoff",
    "Integration",
    "IntegrationEnv",
    "IntegrationRunner",
    "IntegrationStatus",
    "IntegrationSupervisor",
    "Probe",
    "ProbeOutcome",
    "build_integrations",
    "env_health",
    "job_name",
    "load_integration_env",
    "sanitize_error",
    "utc_iso",
]
