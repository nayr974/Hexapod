"""The brain's scheduler: `jobs.yaml`, the 04:00 boundary, and the re-warm.

`docs/rules/brain-core.md` sections 9 and 10, ported from
`/home/ryan/Repos/RRRobot/brain/reachyd/scheduler/`. The registry keeps that
file's shape; the runner keeps its rules and drops APScheduler and the
subprocess path (`scheduler.py`'s module docstring says which, line by line).

    from brain.scheduler import build_brain_scheduler

    scheduler = build_brain_scheduler(brain)
    await scheduler.start()      # arms the jobs, then catches up behind them
    ...
    await scheduler.stop()

Everything time-shaped is injected (`timebase.py`), so the tests in
`tests/rules/test_scheduler.py` cross a day boundary, a 26-hour lookback and a
wall-clock cap without sleeping.
"""

from __future__ import annotations

from .cron import CronError, CronSpec
from .handlers import (
    BOUNDARY_JOB,
    REWARM_JOB,
    boundary_handler,
    build_brain_scheduler,
    build_scheduler,
    make_handlers,
    resolve_rewarm,
    rewarm_handler,
)
from .hold import AMBIENT_JOBS, HOLD_MAX_S, SpeechHold
from .jobs import (
    AFTER_LOOKBACK_S,
    DEFAULT_JOBS_PATH,
    GRACE_S,
    JOB_TIMEOUT_S,
    JobsError,
    JobsFile,
    JobSpec,
    load_jobs,
)
from .ledger import (
    ERROR,
    HELD,
    MISFIRE,
    RUNNING,
    SKIPPED,
    SUCCESS,
    TIMEOUT_EXIT_CODE,
    JobLedger,
    JobRow,
)
from .nightly import (
    ONCE_JOB,
    WINDOW_JOB,
    NightlyConfig,
    NightlyWindow,
    build_nightly,
)
from .scheduler import RunResult, Scheduler
from .timebase import FakeTime, RealTime, Timebase

__all__ = [
    "AFTER_LOOKBACK_S",
    "AMBIENT_JOBS",
    "BOUNDARY_JOB",
    "CronError",
    "CronSpec",
    "DEFAULT_JOBS_PATH",
    "ERROR",
    "FakeTime",
    "GRACE_S",
    "HELD",
    "HOLD_MAX_S",
    "JOB_TIMEOUT_S",
    "JobLedger",
    "JobRow",
    "JobSpec",
    "JobsError",
    "JobsFile",
    "MISFIRE",
    "NightlyConfig",
    "NightlyWindow",
    "ONCE_JOB",
    "REWARM_JOB",
    "RUNNING",
    "RealTime",
    "RunResult",
    "SKIPPED",
    "SUCCESS",
    "Scheduler",
    "SpeechHold",
    "TIMEOUT_EXIT_CODE",
    "Timebase",
    "WINDOW_JOB",
    "boundary_handler",
    "build_nightly",
    "build_brain_scheduler",
    "build_scheduler",
    "load_jobs",
    "make_handlers",
    "resolve_rewarm",
    "rewarm_handler",
]
