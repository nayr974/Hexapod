"""`jobs.yaml` in the RRRobot shape, and the constants the rules fix.

The file is the registry: one list of jobs, each a name, a trigger, a misfire
policy and its guards. The shape is
`/home/ryan/Repos/RRRobot/brain/reachyd/scheduler/jobs.yaml:16-26` and the
loader that reads it is `scheduler.py:52-59`; the keys here are that file's
keys, with two additions and one subtraction:

* added `triggers: [names]` -- a job to run when this one succeeds. RRRobot
  fans out inside the engine scripts; this brain's 04:00 boundary has to hand
  off to the prefix re-warm, and the hand-off belongs in the registry where
  the after-guard can see it (`prefix_rewarm` also declares
  `after: [boundary_0400]`, so a re-warm can never precede its boundary).
* added `wall_cap_s` -- per job. `scheduler.py:34` has one process-wide
  `JOB_TIMEOUT_S = 1800`, with the port note "re-derive per job on GX10
  timings"; the two jobs in this slice are in-process handlers measured in
  seconds, not nightly engines.
* dropped `model: true|false` -- it selected the Claude-CLI auth retry
  (`scheduler.py:237-240`), which the rules doc marks "drop".

`kind: shell` is parsed but refused at load: this slice has no engine scripts
to run and nothing to gain from a subprocess path no test covers. The field
stays because the registry's shape is the port, and the shell path arrives
with the first engine job.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..context.blocks import DEFAULT_TZ

#: `scheduler.py:34`. The fallback cap for a job that names none.
JOB_TIMEOUT_S = 1800.0

#: `scheduler.py:35`: "a dep counts as satisfied if it succeeded within ~a day".
AFTER_LOOKBACK_S = 26 * 3600.0

#: `scheduler.py:341`: misfire grace, 3600 s if coalesce, 60 s if skip.
GRACE_S = {"coalesce": 3600.0, "skip": 60.0}

MISFIRE_POLICIES = frozenset(GRACE_S)

#: Ships inside the package, as `scheduler.py:36` does
#: (`DEFAULT_JOBS = Path(__file__).with_name("jobs.yaml")`).
DEFAULT_JOBS_PATH = Path(__file__).with_name("jobs.yaml")


class JobsError(ValueError):
    """A registry this loader will not guess at."""


@dataclass(frozen=True)
class JobSpec:
    """One entry of `jobs.yaml`."""

    name: str
    cron: str | None = None
    every_s: int | None = None
    kind: str = "internal"
    handler: str | None = None
    misfire: str = "skip"
    after: tuple[str, ...] = ()
    triggers: tuple[str, ...] = ()
    wall_cap_s: float = JOB_TIMEOUT_S
    cmd: str | None = None
    #: Task 12 Part D. A quiet job keeps its `jobs` row -- what it is, when it
    #: last ran, how it ended -- and writes **no** `ledger` history. It exists
    #: for the integration probes: a reachable integration is probed every
    #: `HEALTHY_INTERVAL_S` (600 s; the brief's 10 s backoff floor until
    #: 2026-10-14, when that floor turned out to be polling a WORKING
    #: integration six times a minute), and `ledger` is never pruned
    #: (`docs/contracts/store.md` rule 2), so four rows a probe would have
    #: been a hundred thousand rows a day carrying no information. What
    #: does reach the ledger from an integration is one row per *transition*,
    #: written by `IntegrationRunner`.
    quiet: bool = False

    @property
    def grace_s(self) -> float:
        return GRACE_S[self.misfire]

    @property
    def scheduled(self) -> bool:
        """Does it fire on its own, or only when something triggers it?"""
        return bool(self.cron or self.every_s)


@dataclass(frozen=True)
class JobsFile:
    """A loaded registry: the timezone every cron line is read in, and the jobs."""

    timezone: str
    jobs: tuple[JobSpec, ...]
    path: Path | None = None
    by_name: dict[str, JobSpec] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_name.update({j.name: j for j in self.jobs})

    def add(self, spec: JobSpec) -> None:
        """Append a job that was not in the file. Task 12 Part D.

        `jobs.yaml` is the registry of jobs that exist before anything is
        configured; the integration probes exist only once
        `brain.integrations.build_integrations` has read the credentials and
        decided which integrations there are, and their interval is a backoff,
        not a cron line. So they are added here at attach time rather than
        declared in the file.

        The dataclass is frozen because a loaded registry is a fact about a
        file; `object.__setattr__` is the deliberate exception, and it is the
        only mutation this class has.
        """
        if spec.name in self.by_name:
            raise JobsError(f"job {spec.name!r} is already registered")
        object.__setattr__(self, "jobs", (*self.jobs, spec))
        self.by_name[spec.name] = spec


def _spec(raw: dict[str, Any]) -> JobSpec:
    try:
        name = str(raw["name"])
    except KeyError:
        raise JobsError(f"job with no name: {raw!r}") from None
    kind = str(raw.get("kind", "internal"))
    if kind != "internal":
        raise JobsError(
            f"job {name}: kind={kind!r}. This slice runs internal handlers only "
            "(task 11 Part E); the shell path arrives with the first engine job."
        )
    misfire = str(raw.get("misfire", "skip"))
    if misfire not in MISFIRE_POLICIES:
        raise JobsError(f"job {name}: misfire={misfire!r}, not one of {sorted(MISFIRE_POLICIES)}")
    every_s = raw.get("every_s")
    if every_s and misfire != "skip":
        # `scheduler.py:43-44`, `64-70`: sub-minute jobs must be skip.
        raise JobsError(f"job {name}: every_s jobs must be misfire: skip")
    if raw.get("cron") and every_s:
        raise JobsError(f"job {name}: cron and every_s are exclusive")
    handler = raw.get("handler") or name
    return JobSpec(
        name=name,
        cron=raw.get("cron"),
        every_s=int(every_s) if every_s else None,
        kind=kind,
        handler=str(handler),
        misfire=misfire,
        after=tuple(raw.get("after") or ()),
        triggers=tuple(raw.get("triggers") or ()),
        wall_cap_s=float(raw.get("wall_cap_s", JOB_TIMEOUT_S)),
        cmd=raw.get("cmd"),
        quiet=bool(raw.get("quiet", False)),
    )


def load_jobs(path: str | Path = DEFAULT_JOBS_PATH, *, timezone: str | None = None) -> JobsFile:
    """Read a registry. ``timezone`` overrides the file's own (config wins)."""
    file = Path(path)
    data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise JobsError(f"{file}: expected a mapping at the top level")
    jobs = tuple(_spec(raw) for raw in (data.get("jobs") or []))
    names = [j.name for j in jobs]
    if len(set(names)) != len(names):
        raise JobsError(f"{file}: duplicate job names in {names}")
    known = set(names)
    for job in jobs:
        for dep in (*job.after, *job.triggers):
            if dep not in known:
                raise JobsError(f"job {job.name}: names {dep!r}, which is not in {file.name}")
    return JobsFile(
        timezone=timezone or str(data.get("timezone") or DEFAULT_TZ),
        jobs=jobs,
        path=file,
    )
