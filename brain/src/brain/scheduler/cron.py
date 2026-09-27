"""Five-field cron, enough of it and no more.

RRRobot's scheduler leans on APScheduler's `CronTrigger`
(`brain/reachyd/scheduler/scheduler.py:28`, `:62-70`). Nothing in the Hexapod
brain depends on APScheduler and this slice schedules two jobs, one of them on
`0 4 * * *` (`docs/rules/brain-core.md` section 9, "Schedule"), so the trigger
is 90 lines here rather than a dependency and a thread pool.

What is supported: five space-separated fields -- minute, hour, day of month,
month, day of week -- each of them `*`, a number, `a-b`, a comma list of those,
and any of them with a `/step`. Day-of-week is 0-6 with 0 = Sunday, and 7 is
Sunday too. Names (`sun`, `jan`) are not supported; the rules doc's own table
of 26 job lines uses none.

Vixie's day rule is kept: when both day-of-month and day-of-week are
restricted, a day matches if **either** matches. Both of the fields being `*`
is the common case and matches every day.

Times are local wall clock, on a `ZoneInfo` the caller passes, because that is
what a cron line means (`brain/store/boundary.py`: "The hour is local wall
clock, because the rule it carries is a cron entry").
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

#: Enough minutes to walk a year forward one hop at a time. `next_after` steps
#: by day, hour or minute -- never by minute alone through a whole year -- so
#: this is a guard against a malformed field, not a working budget.
_MAX_HOPS = 400_000

#: `scheduler.py:157`, the previous-fire search window: "Cheap for the
#: daily/weekly coalesce jobs this is called on."
PREVIOUS_FIRE_WINDOW_DAYS = 8


class CronError(ValueError):
    """A cron field this parser will not guess at."""


def _field(text: str, low: int, high: int, *, what: str) -> frozenset[int]:
    try:
        return _parse_field(text, low, high, what=what)
    except ValueError as exc:
        if isinstance(exc, CronError):
            raise
        # `sun`, `jan`, `L`, `#`: names and the Quartz extensions. A cron line
        # this parser cannot read is a job that would never fire, so it is a
        # load-time refusal, not a shrug.
        raise CronError(f"{what} field {text!r}: {exc}") from exc


def _parse_field(text: str, low: int, high: int, *, what: str) -> frozenset[int]:
    values: set[int] = set()
    for raw_part in text.split(","):
        part = raw_part.strip()
        if not part:
            raise CronError(f"empty {what} field in {text!r}")
        body, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if step < 1:
            raise CronError(f"step {step_text!r} in {what} must be >= 1")
        if body == "*":
            start, stop = low, high
        elif "-" in body:
            a, _, b = body.partition("-")
            start, stop = int(a), int(b)
        else:
            start = stop = int(body)
            if step_text:  # `5/15` is APScheduler's "from 5, every 15"
                stop = high
        if start < low or stop > high or start > stop:
            raise CronError(f"{what} range {body!r} outside {low}-{high}")
        values.update(range(start, stop + 1, step))
    return frozenset(values)


@dataclass(frozen=True)
class CronSpec:
    """A parsed cron line. `text` is kept so the `jobs` row records it verbatim."""

    text: str
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]
    dom_restricted: bool
    dow_restricted: bool

    @classmethod
    def parse(cls, text: str) -> CronSpec:
        fields = text.split()
        if len(fields) != 5:
            raise CronError(f"cron needs 5 fields, got {len(fields)}: {text!r}")
        minute, hour, dom, month, dow = fields
        weekdays = {d % 7 for d in _field(dow, 0, 7, what="day-of-week")}
        return cls(
            text=text,
            minutes=_field(minute, 0, 59, what="minute"),
            hours=_field(hour, 0, 23, what="hour"),
            days=_field(dom, 1, 31, what="day-of-month"),
            months=_field(month, 1, 12, what="month"),
            weekdays=frozenset(weekdays),
            dom_restricted=dom.strip() != "*",
            dow_restricted=dow.strip() != "*",
        )

    # ------------------------------------------------------------- matching

    def _day_matches(self, when: _dt.datetime) -> bool:
        if when.month not in self.months:
            return False
        dom = when.day in self.days
        # Python's weekday(): Monday 0. Cron's: Sunday 0.
        dow = ((when.weekday() + 1) % 7) in self.weekdays
        if self.dom_restricted and self.dow_restricted:
            return dom or dow
        if self.dom_restricted:
            return dom
        if self.dow_restricted:
            return dow
        return True

    def matches(self, when: _dt.datetime) -> bool:
        """Does ``when`` (to the minute) fall on this line?"""
        return (
            self._day_matches(when)
            and when.hour in self.hours
            and when.minute in self.minutes
        )

    # -------------------------------------------------------------- walking

    def next_after(self, now: _dt.datetime) -> _dt.datetime:
        """The first fire strictly after ``now``, in ``now``'s timezone."""
        cursor = now.replace(second=0, microsecond=0) + _dt.timedelta(minutes=1)
        for _ in range(_MAX_HOPS):
            if not self._day_matches(cursor):
                cursor = (cursor + _dt.timedelta(days=1)).replace(hour=0, minute=0)
                continue
            if cursor.hour not in self.hours:
                cursor = (cursor + _dt.timedelta(hours=1)).replace(minute=0)
                continue
            if cursor.minute not in self.minutes:
                cursor = cursor + _dt.timedelta(minutes=1)
                continue
            return cursor
        raise CronError(f"no fire within {_MAX_HOPS} steps for {self.text!r}")

    def previous_at_or_before(
        self, now: _dt.datetime, *, window_days: int = PREVIOUS_FIRE_WINDOW_DAYS
    ) -> _dt.datetime | None:
        """The latest fire at or before ``now``, or None if none in the window.

        `scheduler.py:157-168` searches an 8-day window forward from
        ``now - 8 days``; this walks backwards from ``now``, which finds the
        same instant and stops at the first hit.
        """
        floor = now - _dt.timedelta(days=window_days)
        cursor = now.replace(second=0, microsecond=0)
        while cursor >= floor:
            if not self._day_matches(cursor):
                cursor = (cursor - _dt.timedelta(days=1)).replace(hour=23, minute=59)
                continue
            if cursor.hour not in self.hours:
                cursor = (cursor - _dt.timedelta(hours=1)).replace(minute=59)
                continue
            if cursor.minute not in self.minutes:
                cursor = cursor - _dt.timedelta(minutes=1)
                continue
            return cursor
        return None
