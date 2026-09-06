"""The 04:00 day boundary.

`docs/contracts/store.md` rule 1 and `docs/rules/brain-core.md` section 9: the
04:00 reset is a boundary, not a delete. It writes a `state.day_boundary` row
and starts a new `session_id`; nothing is removed. The boundary key is the max
turn id, not a timestamp -- `session.py:181`, "monotonic, unambiguous regardless
of ms granularity".

The hour is local wall clock, because the rule it carries is a cron entry
(`0 4 * * *`, `jobs.yaml:197-202`) on the box's own clock. Store timestamps stay
UTC; only the day the boundary names is local.

`Store.day_boundary()` does the writing. This module is the arithmetic, so the
scheduler can ask when the next one is without touching the database.
"""

from __future__ import annotations

import datetime as _dt

#: `docs/rules/brain-core.md` section 9, "Schedule": cron `0 4 * * *`.
BOUNDARY_HOUR = 4


def _local_now(now: _dt.datetime | None = None) -> _dt.datetime:
    """``now`` in local time, aware. A naive datetime is read as local, as
    `datetime.astimezone` does, because a naive one here came from a cron-shaped
    wall clock."""
    return (_dt.datetime.now() if now is None else now).astimezone()


def service_day(now: _dt.datetime | None = None) -> _dt.date:
    """The day whose 04:00 boundary is the most recent one before ``now``.

    01:30 on the 7th still belongs to the 6th: the robot's day runs 04:00 to
    04:00, which is what makes "yesterday" mean the same thing to the daily
    prelude and to the console.
    """
    local = _local_now(now)
    if local.hour < BOUNDARY_HOUR:
        return local.date() - _dt.timedelta(days=1)
    return local.date()


def boundary_at(day: _dt.date) -> _dt.datetime:
    """The 04:00 local instant that opens ``day``."""
    naive = _dt.datetime.combine(day, _dt.time(hour=BOUNDARY_HOUR))
    return naive.astimezone()


def next_boundary(now: _dt.datetime | None = None) -> _dt.datetime:
    """The next 04:00 local instant strictly after ``now``."""
    local = _local_now(now)
    today = boundary_at(local.date())
    if local < today:
        return today
    return boundary_at(local.date() + _dt.timedelta(days=1))


def default_session_id(now: _dt.datetime | None = None) -> str:
    """The session id a boundary starts when the caller does not name one."""
    return service_day(now).isoformat()
