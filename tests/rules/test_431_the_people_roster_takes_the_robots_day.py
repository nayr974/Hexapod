"""Brief 431: the people roster takes the robot's day.

422 moved episodic and the corpus to the robot's day (`daynotes.note_day_bounds`,
04:00 to 04:00 local) and left the two people readers they call,
`people.seen_on` and `people.seen_live_on`, on the calendar day, so a person
seen only at 00:30 was absent from the episode and the corpus of the day that
saw them and present in the next day's.

(1) Both readers select by `note_day_bounds(target_date, tz)`; `people.py` no
longer imports the calendar `on_day`, and 422's AST arm covers the module.
(2) `seen_days` holds calendar dates by contract (`becoming._note_around`'s
docstring), and still does: pinned below. (3) Nothing else in `people.py`
changes.

No date literal: each row is seeded at a local wall time derived from the
clock, and `nightly.target_date_for` says which robot's day it is in. The zone
is the one handed to the code, never the host's.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso

from mind import becoming, nightly, people
from tests.rules.test_422_episodic_and_the_corpus_take_the_robots_day import (
    calendar_calls_in_people,
)

TZ_NAME = "Asia/Tokyo"
TZ = ZoneInfo(TZ_NAME)
PEOPLE_SRC = becoming.__file__.replace("becoming.py", "people.py")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def wall(day: _dt.date, hour: int, minute: int = 0) -> float:
    """`hour:minute` local on the calendar date `day`, in the zone the code is handed."""
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def robot_day_of(at: float) -> _dt.date:
    """The robot's day a row at `at` belongs to, by the rule production uses."""
    return nightly.target_date_for(_dt.datetime.fromtimestamp(at, TZ))


def calendar_of(at: float) -> _dt.date:
    return _dt.datetime.fromtimestamp(at, TZ).date()


def a_calendar_day() -> _dt.date:
    """A calendar date well over, from the clock (never typed)."""
    return (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()


def entity(store, name: str, last_seen: float) -> None:
    store.set("entities", f"id:{name}",
              {"kind": "person", "label": name, "last_seen": iso(last_seen)}, writer="t")


def snapshot(store, names: list[str], at: float) -> None:
    store.append("ledger", {"source": "perception",
                            "json": {"ts": iso(at), "names": names, "present": True}},
                 writer="t")


def enrolled(store, *names: str) -> None:
    state = people.load(store)
    for name in names:
        state["people"][name] = people.new_record(name, date=a_calendar_day().isoformat())
    assert people.save(store, state)


def live(store, day: _dt.date) -> set[str]:
    return people.seen_live_on(people.load(store), day, tz=TZ_NAME)


# ----------------------------------------------------------------- seen_on


def test_an_entity_last_seen_at_0030_is_in_the_previous_robot_days_seen_on(store):
    at = wall(a_calendar_day(), 0, 30)
    day = robot_day_of(at)
    assert day == calendar_of(at) - _dt.timedelta(days=1)
    entity(store, "Ana", at)

    assert people.seen_on(store, day, tz=TZ_NAME) == {"ana"}
    assert people.seen_on(store, calendar_of(at), tz=TZ_NAME) == set()


def test_a_0359_perception_row_is_in_that_day_and_a_0400_row_in_the_next(store):
    calendar = a_calendar_day()
    before, after = wall(calendar, 3, 59), wall(calendar, 4, 0)
    snapshot(store, ["Ana"], before)
    snapshot(store, ["Ben"], after)
    first, second = robot_day_of(before), robot_day_of(after)
    assert second == first + _dt.timedelta(days=1)

    assert people.seen_on(store, first, tz=TZ_NAME) == {"ana"}
    assert people.seen_on(store, second, tz=TZ_NAME) == {"ben"}


# ------------------------------------------------------------ seen_live_on


def test_a_live_sighting_at_0030_is_in_the_previous_robot_days_seen_live_on(store):
    enrolled(store, "ana")
    at = wall(a_calendar_day(), 0, 30)
    day = robot_day_of(at)
    assert people.note_seen(store, "ana", at=at, tz=TZ_NAME) is not None

    assert live(store, day) == {"ana"}
    assert live(store, calendar_of(at)) == set()


def test_a_0359_live_sighting_is_in_that_day_and_a_0400_one_in_the_next(store):
    enrolled(store, "ana", "ben")
    calendar = a_calendar_day()
    before, after = wall(calendar, 3, 59), wall(calendar, 4, 0)
    people.note_seen(store, "ana", at=before, tz=TZ_NAME)
    people.note_seen(store, "ben", at=after, tz=TZ_NAME)
    first, second = robot_day_of(before), robot_day_of(after)
    assert second == first + _dt.timedelta(days=1)

    assert live(store, first) == {"ana"}
    assert live(store, second) == {"ben"}


def test_a_day_seen_before_this_visit_is_still_seen_live(store):
    """392's case on the robot's day: a catch-up pass that runs after the
    person came back the next morning still finds the day that ended, through
    the sighting before the current visit."""
    enrolled(store, "ana")
    evening = wall(a_calendar_day(), 22, 0)
    morning = evening + 11 * 3600.0
    day = robot_day_of(evening)
    assert robot_day_of(morning) == day + _dt.timedelta(days=1)
    people.note_seen(store, "ana", at=evening, tz=TZ_NAME)
    people.note_seen(store, "ana", at=morning, tz=TZ_NAME)

    assert live(store, day) == {"ana"}
    assert live(store, day + _dt.timedelta(days=1)) == {"ana"}
    assert live(store, day - _dt.timedelta(days=1)) == set()


# ---------------------------------------------- (2) seen_days stays calendar


def test_seen_days_still_holds_calendar_dates(store):
    """`seen_days` is the calendar dates a sighting fell on (`SEEN_FIELDS`'
    comment, `becoming._note_around`): a 00:30 and a 04:00 sighting on one
    calendar date are one entry, the calendar date, while the robot's day puts
    them on two."""
    enrolled(store, "ana")
    calendar = a_calendar_day()
    early, late = wall(calendar, 0, 30), wall(calendar, 4, 0)
    people.note_seen(store, "ana", at=early, tz=TZ_NAME)
    people.note_seen(store, "ana", at=late, tz=TZ_NAME)

    record = people.load(store)["people"]["ana"]
    assert record["seen_days"] == [calendar_of(early).isoformat()], record
    assert calendar_of(late) == calendar_of(early)
    assert robot_day_of(early) != robot_day_of(late)
    assert live(store, robot_day_of(early)) == {"ana"}
    assert live(store, robot_day_of(late)) == {"ana"}


# ------------------------------------------------------------- the AST arm


def test_people_calls_no_calendar_selector():
    with open(PEOPLE_SRC, encoding="utf-8") as fh:
        assert calendar_calls_in_people(fh.read()) == {}


def test_the_ast_arm_goes_red_on_a_reintroduced_calendar_call():
    with open(PEOPLE_SRC, encoding="utf-8") as fh:
        source = fh.read()
    anchor = "def seen_on(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ)" \
             " -> set[str]:\n"
    assert anchor in source
    broken = source.replace(anchor, anchor + "    on_day(0, target_date, tz=tz)\n")
    assert calendar_calls_in_people(broken) == {"seen_on": {"on_day"}}
    broken = source.replace("from .becoming import (\n",
                            "from .becoming import (\n    on_day,\n")
    assert calendar_calls_in_people(broken) == {"<import>": {"on_day"}}
