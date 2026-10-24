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

import datetime as _dt
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .jobs import DEFAULT_JOBS_PATH, load_jobs
from .ledger import HANDLER_STATUS_KEY, UNAVAILABLE, WRITER, JobLedger
from .scheduler import Handler, Scheduler
from .timebase import Timebase

log = logging.getLogger("brain.scheduler")

BOUNDARY_JOB = "boundary_0400"
REWARM_JOB = "prefix_rewarm"


def boundary_handler(
    store: Any, *, time: Timebase | None = None, session_id: str | None = None,
    tz: _dt.tzinfo | None = None,
) -> Handler:
    """`Store.day_boundary`: a boundary, not a delete (contract rule 1).

    ``session_id`` is left to the store by default, which names the new day's
    session after the service day (`brain/store/boundary.py`,
    `default_session_id`). The 04:00 job is the one place that is right: the
    day it opens is the day the prelude is about to render.

    ``tz`` IS THE JOB'S OWN ZONE, handed down from `build_scheduler` where
    `jobs.yaml`'s `timezone:` is read (task 211 step 2b). The scheduler fires
    this job on `ZoneInfo(jobs.timezone)` (`scheduler.py:119`), so the day it
    names is read in the same zone it fired in rather than in a constant that
    a config override could leave behind. `None` falls to the robot's zone in
    `boundary._local_now`, never to the box's.
    """

    def run() -> None:
        now = time.now() if time is not None else None
        row = store.day_boundary(writer=WRITER, session_id=session_id, now=now,
                                 tz=tz)
        record = row.get("json") if isinstance(row, dict) else None
        log.info("04:00 boundary: %s", record)

    return run


def rewarm_handler(rewarm: Callable[[], Awaitable[Any]]) -> Handler:
    """Part D's rebuild-and-re-warm, with its result logged AND recorded.

    **250: IT RETURNED `None` UNCONDITIONALLY, SO IT COULD NEVER SAY IT
    FAILED.** `rebuild_prelude_and_rewarm` swallows both of its own
    exceptions into `PreludeRewarm.error` (`prelude.py:413`, `:430`) and
    this handler LOGGED that error and returned `None`, so the scheduler
    recorded `success`. Inside the gates241 outage `prefix_rewarm` fired at
    11:00:00Z with a clean 119.3 ms success and no reason field -- "a
    reading that cannot tell a lost call from a made one", in the brief's
    words, which is why a window's cost could not count it.

    It now asks for `unavailable` when the result carries an error, with
    that error as the row's reason, and returns `None` otherwise so every
    healthy run is unchanged. The job's own ledger row is `quiet`; the
    `jobs` row is the only place this was ever going to be visible.
    """

    async def run() -> dict[str, Any] | None:
        result = await rewarm()
        if result is None:
            return None
        error = getattr(result, "error", None)
        log.info(
            "prefix re-warm: changed=%s aligned=%s warmed=%s error=%s",
            getattr(result, "changed", None),
            getattr(result, "aligned", None),
            getattr(result, "warmed", None),
            error,
        )
        if error:
            return {HANDLER_STATUS_KEY: UNAVAILABLE, "reason": str(error)}
        return None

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
    tz: _dt.tzinfo | None = None,
) -> dict[str, Handler]:
    """The handler table `jobs.yaml`'s `handler:` names index.

    ``tz`` is the jobs file's own zone, forwarded to the 04:00 boundary so the
    day it names is read in the zone it fired in (task 211 step 2b).
    """
    return {
        BOUNDARY_JOB: boundary_handler(store, time=time, session_id=session_id, tz=tz),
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
    # THE JOB'S ZONE, READ ONCE, HANDED TO THE HANDLER THAT NAMES A DAY: the
    # same value `Scheduler.__init__` turns into `self.tz` (`scheduler.py:119`)
    # and fires the cron line on. Before task 211 step 2b the boundary handler
    # fired in this zone and then named its day with a bare `.astimezone()`,
    # which is the BOX -- one day ahead of the robot's from 04:00Z to 10:00Z on
    # gx10-1, every night.
    zone = ZoneInfo(jobs.timezone)
    return Scheduler(
        jobs=jobs,
        handlers=make_handlers(store=store, rewarm=rewarm, time=time,
                               session_id=session_id, tz=zone),
        ledger=JobLedger(store, history=history),
        time=time,
    )


def build_brain_scheduler(brain: Any) -> Scheduler:
    """The one call `brain/app.py` makes: the brain's store, Part D's re-warm."""
    return build_scheduler(store=brain.store, rewarm=resolve_rewarm(brain))
