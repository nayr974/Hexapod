"""The 04:00 day boundary.

`docs/contracts/store.md` rule 1 and `docs/rules/brain-core.md` section 9: the
04:00 reset is a boundary, not a delete. It writes a `state.day_boundary` row
and starts a new `session_id`; nothing is removed. The boundary key is the max
turn id, not a timestamp -- `session.py:181`, "monotonic, unambiguous regardless
of ms granularity".

THE HOUR IS 04:00 IN THE ROBOT'S ZONE, NOT THE BOX'S (task 211 step 2b,
2026-10-17). The cron line `0 4 * * *` is read by the scheduler in
`jobs.yaml`'s own `timezone:` (`jobs.yaml:29`, `scheduler.py:119`
`ZoneInfo(jobs.timezone)`), so the job has always fired at 04:00 in the room.
This module did NOT: until 2b every function here went through a bare
`.astimezone()`, which reads the BOX, and on gx10-1 (`Etc/UTC`) that named a
date one day ahead of the robot's from 04:00Z to 10:00Z -- seven hours a
night, in the `Today is` line the model reads (`context/prelude.py:222`) and
in the key the store's day-scoped rows are written under (`store.py:438`).
Latent on gx10-2, whose box zone IS the robot's, so the defect was invisible
on the box that tested it.

**The citation that kept it there.** The sentence this docstring used to carry
("the hour is local wall clock ... on the box's own clock") cited
`jobs.yaml:197-202`, which a 69-line file does not have, and `jobs.yaml:18`
cited THIS FILE for "the timezone is the box's own" eleven lines above its own
`timezone: America/Vancouver`. Two files citing each other for one premise
have no source between them, and a reviewer who checked the citation found a
citation. Store timestamps stay UTC; only the day the boundary names is local,
and "local" now names its zone.

`Store.day_boundary()` does the writing. This module is the arithmetic.
`next_boundary` and `boundary_at` have no caller outside tests (checked
2026-10-17, `brain/src` and `mind/src`); the sentence that used to claim the
scheduler asks them "when the next one is" named a caller that was never
written. They are kept and fixed because they share the defect's one line, and
they are honestly recorded here as unreached rather than described as a
service somebody uses.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

#: `docs/rules/brain-core.md` section 9, "Schedule": cron `0 4 * * *`.
BOUNDARY_HOUR = 4


def robot_zone() -> _dt.tzinfo:
    """The robot's own zone, as a `tzinfo`.

    ONE OWNER, IMPORTED, NOT A SECOND COPY: the name lives at
    `context/blocks.py:50` (`DEFAULT_TZ`), which is also what
    `scheduler/jobs.py:35` imports for a jobs file that declares none. The
    import is deferred to call time because `context/prelude.py` imports THIS
    module inside its own functions for the same reason -- the two packages
    would otherwise close a cycle at import.

    It does not fall back. A zone this cannot resolve is a broken install, and
    the fallback that suggests itself (`.astimezone()`, the box) is the bug
    task 211 step 2b removed; failing loudly beats naming the wrong day.
    """
    from ..context.blocks import DEFAULT_TZ

    return ZoneInfo(DEFAULT_TZ)


def _local_now(now: _dt.datetime | None = None,
               tz: _dt.tzinfo | None = None) -> _dt.datetime:
    """``now`` as the ROBOT's wall clock reads it, aware.

    ``tz`` is a **tzinfo**, never a zone name (task 110 B.5: two modules
    agreeing on the word `tz` and disagreeing on its type cost every one of
    Ryan's turns for six minutes). `None` means the robot's own zone --
    **never the box's**, which is what the bare `.astimezone()` here used to
    mean and what made this wrong on gx10-1 seven hours a night.

    `None` means a DIFFERENT thing here than in `context/stamps.py`, where it
    means UTC, and the difference is deliberate. `render_stamp` has callers
    that genuinely hold no zone, and UTC is an honest answer for them. Every
    caller of `service_day` is naming the robot's day, and a UTC default would
    move the boundary from 04:00 in the room to 04:00 UTC -- the same class of
    defect pointing the other way. What neither may default to is the box.

    The three shapes of ``now``, each named because the wrong one is silent:

    * **aware** -- converted into ``tz``. The same instant spelled UTC or
      Vancouver gives the same service day, which it must.
    * **naive** -- read as a wall clock already IN ``tz``, not converted from
      the box. A naive datetime here came from a cron-shaped wall clock, which
      is the room's clock.
    * **None** -- `datetime.now(tz)`.
    """
    zone = tz if tz is not None else robot_zone()
    if now is None:
        return _dt.datetime.now(zone)
    if now.tzinfo is None:
        return now.replace(tzinfo=zone)
    return now.astimezone(zone)


def service_day(now: _dt.datetime | None = None,
                tz: _dt.tzinfo | None = None) -> _dt.date:
    """The day whose 04:00 boundary is the most recent one before ``now``.

    01:30 on the 7th still belongs to the 6th: the robot's day runs 04:00 to
    04:00, which is what makes "yesterday" mean the same thing to the daily
    prelude and to the console.

    04:00 IN ``tz``, defaulting to the robot's zone -- see `_local_now`.
    """
    local = _local_now(now, tz)
    if local.hour < BOUNDARY_HOUR:
        return local.date() - _dt.timedelta(days=1)
    return local.date()


def boundary_at(day: _dt.date, tz: _dt.tzinfo | None = None) -> _dt.datetime:
    """The 04:00 instant, in ``tz``, that opens ``day``.

    `replace(tzinfo=...)` and not `.astimezone()`: the naive value IS the
    room's wall clock, so it is labelled with the zone, never converted into
    it from the box's.
    """
    zone = tz if tz is not None else robot_zone()
    return _dt.datetime.combine(day, _dt.time(hour=BOUNDARY_HOUR), tzinfo=zone)


def next_boundary(now: _dt.datetime | None = None,
                  tz: _dt.tzinfo | None = None) -> _dt.datetime:
    """The next 04:00 instant in ``tz`` strictly after ``now``."""
    local = _local_now(now, tz)
    today = boundary_at(local.date(), local.tzinfo)
    if local < today:
        return today
    return boundary_at(local.date() + _dt.timedelta(days=1), local.tzinfo)


def default_session_id(now: _dt.datetime | None = None,
                       tz: _dt.tzinfo | None = None) -> str:
    """The session id a boundary starts when the caller does not name one.

    THE DAY KEY IS THE SESSION ID NIGHTLY, BY DESIGN: two of the three
    production callers of `Store.day_boundary` deliberately pass none
    (`scheduler/handlers.py`, `console/api.py:1799`), so this string is the
    stored `session_id` on most nights (gx10-1's census, 2026-10-17: stored
    ids read as ISO dates, length 10). That is why the zone reaches further
    than the prelude's one line.
    """
    return service_day(now, tz).isoformat()
