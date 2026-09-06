"""The two jobs of this slice, and the wiring that builds them.

`boundary_0400` closes the robot's day on the store and hands off to
`prefix_rewarm`, which rebuilds the daily prelude and re-warms the stable
prefix. Both are internal handlers -- no subprocess, no engine script -- and
both take the thing they act on by injection, so a test can drive them with a
real store in `tmp_path` and a counter for a re-warm.

The re-warm callable is Part D's (`bench/11/partD/SCHEDULER-NOTE.md`):

    await rebuild_prelude_and_rewarm(brain)      # brain.context.prelude
    await brain.rewarm_prefix()                  # the same thing, bound

`resolve_rewarm` binds whichever of those exists, and binds it *at call time*,
so the scheduler starts on a brain whose prelude module has not landed yet and
the first 04:00 still finds it.

Both forms end in `Brain.warm_prefix`, so the 04:00 re-warm carries the tool
registry's `specs()` on its request the way the startup warm does (task 12
Part E finding 2: a warm with no `tools` field warms a prompt the turns do not
send). Nothing about that is this module's business, and that is the point --
there is one warm.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .jobs import DEFAULT_JOBS_PATH, load_jobs
from .ledger import WRITER, JobLedger
from .scheduler import Handler, Scheduler
from .timebase import Timebase

log = logging.getLogger("brain.scheduler")

BOUNDARY_JOB = "boundary_0400"
REWARM_JOB = "prefix_rewarm"


def boundary_handler(
    store: Any, *, time: Timebase | None = None, session_id: str | None = None
) -> Handler:
    """`Store.day_boundary`: a boundary, not a delete (contract rule 1).

    ``session_id`` is left to the store by default, which names the new day's
    session after the service day (`brain/store/boundary.py`,
    `default_session_id`). The 04:00 job is the one place that is right: the
    day it opens is the day the prelude is about to render.
    """

    def run() -> None:
        now = time.now() if time is not None else None
        row = store.day_boundary(writer=WRITER, session_id=session_id, now=now)
        record = row.get("json") if isinstance(row, dict) else None
        log.info("04:00 boundary: %s", record)

    return run


def rewarm_handler(rewarm: Callable[[], Awaitable[Any]]) -> Handler:
    """Part D's rebuild-and-re-warm, with its result logged onto the run."""

    async def run() -> None:
        result = await rewarm()
        if result is not None:
            log.info(
                "prefix re-warm: changed=%s aligned=%s warmed=%s error=%s",
                getattr(result, "changed", None),
                getattr(result, "aligned", None),
                getattr(result, "warmed", None),
                getattr(result, "error", None),
            )

    return run


def resolve_rewarm(brain: Any) -> Callable[[], Awaitable[Any]]:
    """The Part D callable, bound late.

    `Brain.rewarm_prefix` first (it is the bound form, and it exists only once
    Part D has landed in `app.py`), then the module function, and a job that
    finds neither fails on its own row rather than at start-up.
    """

    async def rewarm() -> Any:
        bound = getattr(brain, "rewarm_prefix", None)
        if callable(bound):
            return await bound()
        try:
            from ..context.prelude import rebuild_prelude_and_rewarm
        except ImportError as exc:
            raise RuntimeError(
                "no prefix re-warm available: neither Brain.rewarm_prefix nor "
                "brain.context.prelude.rebuild_prelude_and_rewarm "
                f"(task 11 Part D) -- {exc}"
            ) from exc
        return await rebuild_prelude_and_rewarm(brain)

    return rewarm


def make_handlers(
    *,
    store: Any,
    rewarm: Callable[[], Awaitable[Any]],
    time: Timebase | None = None,
    session_id: str | None = None,
) -> dict[str, Handler]:
    """The handler table `jobs.yaml`'s `handler:` names index."""
    return {
        BOUNDARY_JOB: boundary_handler(store, time=time, session_id=session_id),
        REWARM_JOB: rewarm_handler(rewarm),
    }


def build_scheduler(
    *,
    store: Any,
    rewarm: Callable[[], Awaitable[Any]],
    jobs_path: str | Path = DEFAULT_JOBS_PATH,
    timezone: str | None = None,
    time: Timebase | None = None,
    session_id: str | None = None,
    history: bool = True,
) -> Scheduler:
    """A scheduler over `jobs.yaml`, this slice's handlers and the store."""
    jobs = load_jobs(jobs_path, timezone=timezone)
    return Scheduler(
        jobs=jobs,
        handlers=make_handlers(store=store, rewarm=rewarm, time=time, session_id=session_id),
        ledger=JobLedger(store, history=history),
        time=time,
    )


def build_brain_scheduler(brain: Any) -> Scheduler:
    """The one call `brain/app.py` makes: the brain's store, Part D's re-warm."""
    return build_scheduler(store=brain.store, rewarm=resolve_rewarm(brain))
