"""BRIEF 958 (3): the console's task row for a RECURRING task shows TODAY's
occurrence, never the series' "open".

Live 12-11 after 960b: the briefing given at 8:30 am showed status "open",
due_since "" and done_at "Friday 11 December at 8:30 am". `task_view`'s
`status` for a recurring task is today's occurrence, read from the briefing's
`given` mark or the row's `done_ts`/`done_by`/`due`: "given today at 8:30 am",
"skipped today", "due since ...", "missed"; the series is its `schedule`.
Nothing else in the row changes. A once task keeps its own status.

Every day is the NOTE day (04:00 to 04:00 local) derived from this run's clock
by 678b's helpers; no date literal.
"""

from __future__ import annotations

import asyncio
import datetime as dt

import pytest
from brain.store import Store

from mind import intentions
from tests.rules import test_678b_the_briefing_is_his_daily_task as B


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-958.db") as handle:
        yield handle


def view(store, now: float) -> dict:
    shown = B.listed(store, now)
    assert shown is not None
    return shown


def test_the_LIVE_case_given_at_half_eight_reads_given_today_not_open(store):
    """MUTATION: the pre-958 view, `status` the series' "open"."""
    day = B._day()
    B.run_job(store, B.at(day, "06:17"))
    asyncio.run(B._read(store, now=B.at(day, "08:30")))
    B._spoken(store, "r-read", "Here's the news. " + B.SUMMARY_TEXT, now=B.at(day, "08:30"))
    before = intentions.briefing_row(intentions.load(store))
    assert before["status"] == "open", "the series stands for tomorrow"
    shown = view(store, B.at(day, "09:00"))
    assert shown["status"] == "given today at 8:30 am", shown
    assert shown["schedule"] == intentions.BRIEFING_SCHEDULE_WORDS
    #: Nothing else in the row changes.
    assert shown["due_since"] == "" and shown["done_at"].endswith("at 8:30 am")


def test_skipped_today_due_since_and_missed(store):
    day = B._day()
    B.run_job(store, B.at(day, "06:17"))
    assert view(store, B.at(day, "09:00"))["status"] == "due since 6:17 am"
    #: 05:00 the next note day: yesterday's is still held, undone on its day.
    tomorrow = day + dt.timedelta(days=1)
    assert view(store, B.at(tomorrow, "05:00"))["status"] == "missed"
    out = B.task(store, {"action": "change", "what": "skip the briefing today"},
                 now=B.at(day, "09:10"), said="Skip the briefing today.")
    assert out["ok"], out
    assert view(store, B.at(day, "09:15"))["status"] == "skipped today"


def test_a_daily_task_reads_its_day_and_a_once_task_keeps_its_status(store):
    six = B.at(B._day(), "06:00")
    daily, _, why = intentions.schedule_task(
        store, "tell him the weather", {"repeat": "daily", "time": "07:00"}, now=six,
        source="turn:seed", asked_by="ryan", tz=B.TZ)
    assert daily is not None, why
    once, _, why = intentions.schedule_task(
        store, "remind him to call the vet", {"repeat": "once", "time": "15:00",
                                              "date": "today"}, now=six,
        source="turn:seed", asked_by="ryan", tz=B.TZ)
    assert once is not None, why

    def status(ident: str, now: float) -> str:
        (got,) = [t for t in intentions.list_tasks(store, now=now) if t["id"] == ident]
        return got["status"]

    assert status(daily["id"], six) == "due today at 7:00 am"
    seven = B.at(B._day(), "07:01")
    intentions.refresh_tasks(store, now=seven, offer=False, tz=B.TZ)
    assert status(daily["id"], seven) == "due since 7:00 am"
    assert status(once["id"], seven) == "open"
