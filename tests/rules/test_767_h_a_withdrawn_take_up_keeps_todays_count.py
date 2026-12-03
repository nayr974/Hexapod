"""767 (builder H's finding): a take-up withdrawn across the 04:00 robot-day
boundary, whose stamp carries the earlier day, kept that day's count and
threw today's away: `reach_out.unanswered(at=was)` budgeted at `was`. It is
now budgeted at the instant of the withdrawal (`now=`), from
`own_line.denied_by_judgement`. Seen RED before the fix.
"""

from __future__ import annotations

import datetime as dt
import time
from zoneinfo import ZoneInfo

import pytest
from brain.social import own_line
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import reach_out

REF = "ref-767h"
ZONE = ZoneInfo(DEFAULT_TZ)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "own-line-767h.db") as handle:
        yield handle


def _instants() -> tuple[float, float]:
    """03:50 his time (yesterday's robot-day) and 04:10 the same date (today's),
    a few days back from the clock (no literal)."""
    day = (dt.datetime.fromtimestamp(time.time(), ZONE) - dt.timedelta(days=3)).date()
    return (dt.datetime.combine(day, dt.time(3, 50), ZONE).timestamp(),
            dt.datetime.combine(day, dt.time(4, 10), ZONE).timestamp())


def test_a_take_up_withdrawn_after_the_boundary_keeps_todays_count(store):
    was, now = _instants()
    reach_out.spend(store, now=was, ref=REF, caller="topic")
    assert reach_out.answered(store, ref=REF, at=was)
    reach_out.spend(store, now=now, ref="later-1", caller="topic")
    reach_out.spend(store, now=now + 60.0, ref="later-2", caller="topic")
    store.set("state", own_line.STATE_KEY, {"json": {
        "said": "Did you find the charger?", "session_id": "reachy", "at": was,
        "agenda_ref": REF, "taken_up_at": was, "taken_up_turn": 7,
        "taken_up_run": "r7", "outcome": None}}, writer="test.767h")

    assert own_line.denied_by_judgement(store, 7, now=now + 120.0)
    row = store.get("state", reach_out.STATE)["json"]
    assert row["day"] == reach_out.robot_day(now + 120.0, DEFAULT_TZ)
    assert row["used"] == 2, row
