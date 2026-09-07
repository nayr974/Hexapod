"""The weekly faculties over a fake month. Task 20 Part C's acceptance test.

"Tests over a fake month with the fake clock task 18 Part A used, including a
Sunday the brain is down" (the brief, Part C).

The same harness as `test_nightly_week.py`: `brain.scheduler.FakeTime` is the
scheduler's wall clock, so a month passes in milliseconds and in a fixed order,
and the store is a real SQLite file so the stamps are asserted against the real
`jobs` schema.

What this file is actually about is the stamp KEY. A nightly faculty is stamped
per target date and runs every night; a weekly one is stamped per the Sunday its
week ends and must run exactly once a week -- and, if the brain was down on the
night it was due, on the next night instead. That catch-up is not a schedule: it
is the absence of a stamp, which is why a month of nights is the test.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

import pytest
from brain.scheduler import FakeTime, build_scheduler
from brain.scheduler.nightly import NightlyConfig, NightlyWindow
from brain.store import Store
from mind.nightly import Digest, Faculty, NightlyPool, inline_runner, stamp_name, stamped, week_of

from .test_nightly_week import Rewarm, at, night, wait_for  # noqa: F401  (fixtures reused)

pytestmark = pytest.mark.asyncio

TZ = "America/Vancouver"


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


class Engines:
    """One nightly faculty and two weekly ones, each recording what it saw."""

    def __init__(self) -> None:
        self.seen: dict[str, list[_dt.date]] = {}

    def make(self, name: str, order: int, **kw) -> Faculty:
        def run(store: Any, digest: Digest, target_date: _dt.date) -> dict:
            self.seen.setdefault(name, []).append(target_date)
            return {"name": name, "date": target_date.isoformat()}

        return Faculty(name=name, run=run, timeout_s=5.0, order=order, **kw)

    def all(self) -> list[Faculty]:
        return [
            self.make("becoming", 30),
            self.make("eras", 118, cadence="weekly"),
            self.make("reflect", 120, cadence="weekly"),
        ]


def build(store, time):
    scheduler = build_scheduler(store=store, rewarm=Rewarm(), time=time)
    engines = Engines()
    pool = NightlyPool(faculties=engines.all(), size=1, runner=inline_runner(),
                       window=NightlyConfig().window)
    window = NightlyWindow(store=store, gateway=None, config=NightlyConfig(), pool=pool)
    return scheduler, window, engines


# --------------------------------------------------------------- the key


def test_the_week_key_is_the_sunday_the_week_ends():
    """A Sunday maps to itself; every other day maps back to the Sunday before.

    Keying on the Sunday's own date rather than an ISO week number is what makes
    the catch-up fall out: Monday's target date belongs to the SAME key as the
    Sunday before it, so an unstamped Sunday is still owed on Monday.
    """
    assert week_of(_dt.date(2026, 9, 6)) == _dt.date(2026, 9, 6)   # Sunday
    assert week_of(_dt.date(2026, 9, 7)) == _dt.date(2026, 9, 6)   # Monday
    assert week_of(_dt.date(2026, 9, 12)) == _dt.date(2026, 9, 6)  # Saturday
    assert week_of(_dt.date(2026, 9, 13)) == _dt.date(2026, 9, 13)  # the next Sunday


def test_a_weekly_stamp_is_keyed_on_the_week_not_the_date():
    assert stamp_name("reflect", _dt.date(2026, 9, 9), cadence="weekly") == \
        "weekly:reflect@2026-09-06"
    assert stamp_name("becoming", _dt.date(2026, 9, 9)) == "nightly:becoming@2026-09-09"


# ------------------------------------------------------------- the month


async def test_the_weekly_faculties_run_once_a_week_over_a_month(store):
    """28 nights. The nightly faculty runs 28 times; each weekly one runs 4."""
    time = FakeTime(at("2026-09-07 01:00"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        for _ in range(28):
            await night(time, window, scheduler, seconds=24 * 3600)
    finally:
        await scheduler.stop()

    assert len(engines.seen["becoming"]) == 28, "the nightly faculty runs every night"

    # The window starting 2026-09-07 targets the 6th, a Sunday, and runs on
    # through 2026-10-04. Four Sundays end weeks inside that span.
    for name in ("eras", "reflect"):
        ran = engines.seen[name]
        weeks = [week_of(d) for d in ran]
        assert len(ran) == 4, f"{name} ran {len(ran)} times: {[d.isoformat() for d in ran]}"
        assert len(set(weeks)) == 4, f"{name} ran twice in one week: {weeks}"
        # The first run of each week is on that week's Sunday, not later: the
        # brain was up, so there is nothing to catch up.
        assert all(d.weekday() == 6 for d in ran), [d.isoformat() for d in ran]


async def test_a_sunday_the_brain_is_down_is_caught_up_on_the_monday(store):
    """The catch-up is the stamp's absence, not a schedule.

    The brain misses the window that would have targeted Sunday. Monday's
    window targets Monday -- a different DATE, but the same WEEK -- finds the
    week unstamped, and runs the weekly pair then. The nightly faculty does not
    catch up: its Sunday is a different key and is gone.
    """
    time = FakeTime(at("2026-09-11 01:00"))  # the window targeting Thu the 10th
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler, seconds=24 * 3600)   # targets Thu 10th
        await night(time, window, scheduler, seconds=24 * 3600)   # targets Fri 11th
        await night(time, window, scheduler, seconds=24 * 3600)   # targets Sat 12th
        # Sunday the 13th's window never fires: the brain is down.
        await time.advance(24 * 3600)
        await time.settle(8)
        # Monday the 14th's window: the target date is Sunday the 13th.
        await night(time, window, scheduler, seconds=24 * 3600)
    finally:
        await scheduler.stop()

    ran = engines.seen.get("reflect") or []
    assert ran, "the weekly faculty must not be skipped forever by one missed night"
    assert week_of(ran[-1]) == _dt.date(2026, 9, 13)
    assert stamped(store, "reflect", ran[-1], cadence="weekly")


async def test_a_weekly_faculty_is_not_re_run_inside_its_week(store):
    """Once stamped, the rest of the week skips it -- the same guard the
    nightly stamp gives a date, one key wider."""
    time = FakeTime(at("2026-09-07 01:00"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        for _ in range(6):  # Sunday the 6th, then five weekdays of the next week
            await night(time, window, scheduler, seconds=24 * 3600)
    finally:
        await scheduler.stop()

    ran = engines.seen.get("reflect") or []
    assert len(ran) == 1, [d.isoformat() for d in ran]
    assert ran[0] == _dt.date(2026, 9, 6)


# ------------------------------------------------- task 20 Part D.2 and D.3


def test_the_inline_runner_stops_waiting_at_the_timeout(store):
    """[task 18 A.10 item 8, done in task 20 D.2] the inline runner had no
    timeout, so a faculty that hung hung the window.

    It is an ABANDONMENT, not a kill: Python cannot kill a thread, so the hung
    faculty keeps running and dies with the process. The window moving on is
    the whole gain, and the docstring says so rather than implying a kill.
    """
    import time as _t

    from mind.nightly import TIMEOUT, Digest, Faculty, inline_runner

    started = _t.monotonic()

    def hang(store: Any, digest: Digest, target_date: _dt.date) -> dict:
        _t.sleep(30)  # far past the faculty's own cap
        return {"never": True}

    f = Faculty(name="hangs", run=hang, timeout_s=0.3, order=10)
    state, outcome, data, code = inline_runner()(f, store, Digest(target_date=_dt.date.today()),
                                                 _dt.date.today())
    assert state == TIMEOUT
    assert "abandoned, not killed" in outcome["error"]
    assert _t.monotonic() - started < 5.0, "the window must not wait the full 30 s"


def test_the_inline_runner_can_still_be_asked_to_block(store):
    """`timeout=False` restores the old behaviour for a caller that would
    rather hang than leak a thread."""
    from mind.nightly import DONE, Digest, Faculty, inline_runner

    f = Faculty(name="quick", run=lambda s, d, t: {"ok": True}, timeout_s=0.01, order=10)
    state, outcome, _data, _code = inline_runner(timeout=False)(
        f, store, Digest(target_date=_dt.date.today()), _dt.date.today())
    assert state == DONE and outcome == {"ok": True}


def test_a_faculty_that_finishes_in_time_is_unaffected(store):
    from mind.nightly import DONE, Digest, Faculty, inline_runner

    f = Faculty(name="quick", run=lambda s, d, t: {"ok": True}, timeout_s=5.0, order=10)
    state, outcome, _data, _code = inline_runner()(
        f, store, Digest(target_date=_dt.date.today()), _dt.date.today())
    assert state == DONE and outcome == {"ok": True}
