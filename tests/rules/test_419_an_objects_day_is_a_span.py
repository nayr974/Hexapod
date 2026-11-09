"""Brief 419: an object's day is a span, not a count.

415 made the note's Objects row count the day's `object.enter` rows, and the
11-08 note read `glasses (945), bottle (657)`: honest admissions, but the
objects stage re-admits a track every minute or two (4,943 enters and 22,151
re_mints on 11-08), and a number in a memory note is a number the model will
repeat as if it meant something. What the note says about an object is WHEN
it was there: its tracks (enter to leave, by key) joined where the gap is
under 15 minutes, rendered `all day`, `morning`, `afternoon`, `evening`,
`from 14:10 to 16:40`, `briefly at 09:12`, or `from HH:MM` while still open,
in the robot's day (04:00 to 04:00), objects by hours in view, the top twelve.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso

from mind import becoming, daynotes, nightly

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
#: The note's day, derived from the instant every seeded row is placed by:
#: two days before the run, so the frame is over whatever the clock says.
DAY = (_dt.datetime.now(TZ) - _dt.timedelta(days=2)).date()


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def local(hour: int, minute: int = 0, second: int = 0, day: date = DAY) -> float:
    return (_dt.datetime(day.year, day.month, day.day, tzinfo=TZ)
            + _dt.timedelta(hours=hour, minutes=minute, seconds=second)).timestamp()


def row(store, event: str, label: str, n: int, at: float) -> None:
    """A row in the objects stage's own shape (gx10-1 ledger, 11-09)."""
    payload = {"event": event, "key": f"obj:{label}:{n}", "label": label, "at": iso(at)}
    if event == "object.enter":
        payload.update({"sightings": 2, "persistence": 0.41, "bearing_rad": -0.2})
    store.append("ledger", {"source": "perception", "json": payload}, writer="perception")


def track(store, label: str, n: int, start: float, end: float | None) -> None:
    row(store, "object.enter", label, n, start)
    if end is not None:
        row(store, "object.leave", label, n, end)


def seen(store) -> list[str]:
    return becoming._objects_seen(store, DAY, TZ_NAME)


def test_945_enters_inside_one_presence_render_all_day(store):
    """09:00 to 23:00 of churn: a track every ~53 s, each living 40 s."""
    start, end = local(9), local(23)
    step = (end - start - 40) / 944
    for n in range(945):
        at = start + n * step
        track(store, "glasses", n, at, at + 40)
    assert seen(store) == ["glasses (all day)"]


def test_a_40_minute_gap_is_two_spans(store):
    track(store, "bottle", 1, local(14, 10), local(15, 0))
    track(store, "bottle", 2, local(15, 40), local(16, 40))
    assert seen(store) == ["bottle (from 14:10 to 15:00, from 15:40 to 16:40)"]


def test_a_gap_under_15_minutes_closes(store):
    track(store, "bottle", 1, local(14, 10), local(15, 0))
    track(store, "bottle", 2, local(15, 14), local(16, 40))
    assert seen(store) == ["bottle (from 14:10 to 16:40)"]


def test_a_six_minute_presence_is_briefly(store):
    track(store, "mug", 1, local(9, 12), local(9, 18))
    assert seen(store) == ["mug (briefly at 09:12)"]


def test_one_enter_and_no_leave_is_from(store):
    track(store, "lamp", 1, local(13, 5), None)
    assert seen(store) == ["lamp (from 13:05)"]


def test_the_words_of_the_day(store):
    track(store, "a", 1, local(7, 30), local(11, 45))      # morning
    track(store, "b", 1, local(12, 30), local(16, 30))     # afternoon
    track(store, "c", 1, local(17, 30), local(25, 0))      # evening, past midnight
    track(store, "d", 1, local(14, 10), local(16, 40))     # inside the afternoon, short of it
    got = dict(item.split(" ", 1) for item in seen(store))
    assert got == {"a": "(morning)", "b": "(afternoon)", "c": "(evening)",
                   "d": "(from 14:10 to 16:40)"}, got


def test_objects_are_ordered_by_hours_in_view(store):
    #: many short tracks against few long ones: hours, not tracks, rank
    for n in range(30):
        track(store, "pen", n, local(10, n * 2), local(10, n * 2, 20))   # 30 enters, ~1 h
    track(store, "shelf", 1, local(13), local(16))                         # 1 enter, 3 h
    track(store, "cup", 1, local(18), local(20))                           # 1 enter, 2 h
    labels = [item.split(" ")[0] for item in seen(store)]
    assert labels == ["shelf", "cup", "pen"], labels


def test_the_frame_is_the_robots_day(store):
    track(store, "early", 1, local(3, 0), local(3, 30))         # before 04:00: the day before
    track(store, "late", 1, local(26, 0), local(26, 5))         # 02:00 next: still this day
    track(store, "next", 1, local(28, 30), local(29))           # 04:30 next: the next day
    assert seen(store) == ["late (briefly at 02:00)"]
    assert becoming.OBJECT_DAY_START_HOUR == nightly.DAY_BOUNDARY_HOUR


def test_a_stale_sweep_closes_nothing(store):
    """The stage re-leaves 1,000 old keys at once (11-08, four times): the
    first leave after the enter closes the track, the rest are not presences."""
    track(store, "shelf", 1, local(9), local(9, 5))
    for h in (12, 13, 16):
        row(store, "object.leave", "shelf", 1, local(h))
    row(store, "object.leave", "armchair", 7, local(15))   # a leave with no enter today
    assert seen(store) == ["shelf (briefly at 09:00)"]


def test_the_row_stays_under_budget_with_twelve_objects(store, tmp_path):
    for i in range(14):
        for k in range(5):     # five spans each, 40 min apart, so +2 more on every item
            #: BRIEF 420: staggered by the hour in three groups, so some object
            #: is in view in every gap: a gap EVERY object shared would be the
            #: camera's (`becoming._stage_gaps`) and would not split.
            start = local(5 + k * 3 + i % 3, i)
            track(store, f"object_{i:02d}", i * 10 + k, start, start + 3600 + i * 60)
    rows = seen(store)
    assert len(rows) == becoming.DIGEST_OBJECTS == 12, rows
    assert all(r.endswith(", +2 more)") for r in rows), rows
    assert all(len(r.split()) <= daynotes.NOTE_ITEM_WORDS for r in rows), rows
    text = daynotes.render_note(DAY.isoformat(), {"objects": rows, "around": ["Ryan"]},
                                quiet=False)
    assert daynotes.note_tokens(text) <= daynotes.NOTE_TOKENS, text
    assert "- Objects in the room: object_13 (" in text, text


def test_the_digest_and_its_note_carry_the_span(store):
    track(store, "glasses", 1, local(9), local(23))
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    root = daynotes.memory_root(store.path)
    text = daynotes.note_path(root, DAY.isoformat()).read_text(encoding="utf-8")
    assert "- Objects in the room: glasses (all day)" in text, text
    assert out["counts"]["objects"] == 1


def test_the_leave_event_is_the_perception_rows_name():
    from brain import row_keys

    assert becoming.OBJECT_LEAVE_EVENT == row_keys.OBJECT_LEAVE == "object.leave"
