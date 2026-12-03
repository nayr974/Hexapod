"""BRIEF 767 (5): WRONG_DAY REFUSED THE PRESENT AND A WEEK TO THE DAY.

"You said yesterday you felt rough. Any better today?" was refused on "today"
(true of no quoted turn's day, but it is about now), and "last Friday" at
exactly seven days back was refused. Both fail on d49fc9185; the last test
pins that a "you said" on the wrong day is still refused. The day is derived
from the clock the check reads, never typed.
"""

from __future__ import annotations

import datetime as dt
import time
from zoneinfo import ZoneInfo

from brain.social import l4
from mind.common import DEFAULT_TZ

from mind import telling


def _told(text, days_back, now):
    return telling.ground_line(telling.Ground(standing=telling.TOLD, text=text,
                                              at=now - days_back * 86400.0))


def test_today_about_now_is_not_a_wrong_day():
    now = time.time()
    grounds = [_told("I feel rough, I think I'm getting sick", 1, now)]
    assert l4.wrong_day("You said yesterday you felt rough. Any better today?", grounds,
                        now=now) == ""


def test_last_friday_a_week_to_the_day():
    now = time.time()
    zone = ZoneInfo(DEFAULT_TZ)
    today = dt.datetime.fromtimestamp(now, zone).date()
    name = today.strftime("%A")
    grounds = [_told("Big meeting with the vendor", 7, now)]
    assert l4.wrong_day(f"How did the meeting go last {name}?", grounds, now=now) == ""


def test_a_said_day_that_is_not_true_is_still_refused():
    now = time.time()
    grounds = [_told("I feel rough, I think I'm getting sick", 3, now)]
    assert l4.wrong_day("You said yesterday you felt rough.", grounds, now=now) \
        == l4.UNSPEAKABLE_WRONG_DAY
