"""Brief 420: the note's day is the robot's day, and a blind gap does not split a span.

419 framed the Objects row in the robot's day (04:00 to 04:00) while the
note's other rows took the calendar day (`becoming.on_day`), so a sighting at
00:30 landed in one row's yesterday and another's today. And every object's
spans broke at the same gaps (11-08, 15:02 to 16:28: darkness, the stage saw
nothing), so the row described perception's absence, not the objects'.

(1) ONE DAY FOR THE NOTE: every row selects by `daynotes.note_day_bounds`.
(2) A BLIND GAP IS BRIDGED: by a `stage.blind` row's interval (brief 414,
built and not yet on main), or -- with no such row -- by a gap every object in
view shared, and the note says `(camera away HH:MM to HH:MM)` once at its foot.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import becoming, daynotes, nightly
from mind import music as music_engine

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
#: Two days before the run, so both robot's days are over whatever the clock says.
DAY = (_dt.datetime.now(TZ) - _dt.timedelta(days=3)).date()
NEXT = DAY + _dt.timedelta(days=1)
PREV = DAY - _dt.timedelta(days=1)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def local(hour: int, minute: int = 0, day: date = DAY) -> float:
    return (_dt.datetime(day.year, day.month, day.day, tzinfo=TZ)
            + _dt.timedelta(hours=hour, minutes=minute)).timestamp()


def note_of(store, day: date = DAY) -> str:
    root = daynotes.memory_root(store.path)
    return daynotes.note_path(root, day.isoformat()).read_text(encoding="utf-8")


def perception(store, payload: dict) -> None:
    store.append("ledger", {"source": "perception", "json": payload}, writer="perception")


def track(store, label: str, n: int, start: float, end: float | None) -> None:
    key = f"obj:{label}:{n}"
    perception(store, {"event": "object.enter", "key": key, "label": label, "at": iso(start)})
    if end is not None:
        perception(store, {"event": "object.leave", "key": key, "label": label,
                           "at": iso(end)})


def blind(store, start: float, end: float, reason: str = "nothing_seen") -> None:
    """A `stage.blind` row in 414's own shape (b657cf2e, `ObjectsStage._blind_close`)."""
    perception(store, {"event": "stage.blind", "stage": "objects", "start": iso(start),
                       "end": iso(end), "s": round(end - start, 1), "reason": reason,
                       "reasons_s": {reason: round(end - start, 1)}, "at": iso(end)})


def add_turn(store, *, ts: float, role: str, seq: int, speaker: str | None = None,
             outcome: str | None = None) -> None:
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute(
            "INSERT INTO turns (ts, writer, session_id, turn_seq, role, text, speaker,"
            " speech_outcome) VALUES (?,?,?,?,?,?,?,?)",
            (iso(ts), "test", "reachy", seq, role, "x", speaker, outcome))
        conn.commit()
    finally:
        conn.close()


def scrobble(store, title: str, at: float) -> None:
    store.append("ledger", {"source": music_engine.LEDGER_SOURCE, "json": {
        "event": "scrobble", "at": iso(at), "artist": "X", "title": title, "album": ""}},
        writer="integration")


def seed_one_moment(store, at: float, tag: str, seq: int) -> None:
    """One of everything the note has a row for, at `at`, named by `tag`."""
    write_state(store, "mind.mood", {"recent_nudges": [
        *((read_state(store, "mind.mood") or {}).get("recent_nudges") or []),
        {"at": at, "reason": f"mood {tag}"}]}, writer="t")
    add_turn(store, ts=at, role="user", seq=seq, speaker=f"Visitor{tag}")
    add_turn(store, ts=at + 30, role="assistant", seq=seq + 1, outcome="spoken")
    scrobble(store, f"Song{tag}", at)
    perception(store, {"event": "person.enter", "at": iso(at), "key": f"id:Visitor{tag}",
                       "identity": f"Visitor{tag}"})
    track(store, f"thing{tag}", seq, at, at + 300)


# --------------------------------------------- (1) one day for the note


def test_a_0030_row_lands_in_the_previous_robot_days_note_for_every_row(store):
    #: 00:30 on DAY is the calendar DAY and the robot's PREV; 00:30 on NEXT is
    #: the calendar NEXT and the robot's DAY. Every row must agree.
    seed_one_moment(store, local(0, 30, DAY), "a", 10)
    seed_one_moment(store, local(0, 30, NEXT), "b", 20)
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    text = note_of(store, DAY)
    for item in ("- Around: Visitorb", "Songb — X", "mood b", "Visitorb: 1 of 1",
                 "thingb (briefly at 00:30)"):
        assert item in text, (item, text)
    for item in ("Visitora", "Songa", "mood a", "thinga"):
        assert item not in text, (item, text)
    becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    later = note_of(store, NEXT)
    assert "b" not in later.replace("# ", "").split("\n", 1)[1], later
    assert "A quiet day" in later, later


def test_the_note_never_calls_the_calendar_day(store, monkeypatch):
    calls: list[str] = []
    real_on_day, real_bounds = becoming.on_day, becoming.day_bounds

    def on_day(*a, **k):
        calls.append("on_day")
        return real_on_day(*a, **k)

    def day_bounds(*a, **k):
        calls.append("day_bounds")
        return real_bounds(*a, **k)

    monkeypatch.setattr(becoming, "on_day", on_day)
    monkeypatch.setattr(becoming, "day_bounds", day_bounds)
    seed_one_moment(store, local(12), "c", 30)
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert calls == [], calls
    assert all(out["counts"][k] == 1 for k in ("around", "music", "mood", "speech",
                                                 "objects")), out["counts"]


def test_the_next_nightly_reads_the_whole_robots_day_again(store):
    """The nightly runs at about 01:45, before its day's 04:00; the next
    night's re-run reads the day through to 04:00."""
    add_turn(store, ts=local(12), role="user", seq=1, speaker="Ryan")
    add_turn(store, ts=local(12, 1), role="assistant", seq=2, outcome="spoken")
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert "Ryan: 1 of 1 replies spoken" in note_of(store, DAY)
    add_turn(store, ts=local(2, 30, NEXT), role="user", seq=3, speaker="Ryan")
    add_turn(store, ts=local(2, 31, NEXT), role="assistant", seq=4, outcome="spoken")
    scrobble(store, "Late", local(3, 0, NEXT))
    out = becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    assert out["note_rerendered"], out
    text = note_of(store, DAY)
    assert "Ryan: 2 of 2 replies spoken" in text and "Late — X" in text, text


def test_music_is_found_under_a_day_of_perception(store):
    """11-08: a 10:30 Requiem and no Music line -- the newest 500 ledger rows
    of every source were four minutes of perception. The read is by index."""
    scrobble(store, "Requiem", local(10, 30))
    for n in range(1200):
        perception(store, {"event": "object.re_mint", "at": iso(local(11) + n)})
    assert [t["title"] for t in music_engine.played(store, DAY)] == ["Requiem"]


def test_the_day_is_one_boundary():
    assert daynotes.NOTE_DAY_START_HOUR == nightly.DAY_BOUNDARY_HOUR \
        == becoming.OBJECT_DAY_START_HOUR == 4
    start, end = daynotes.note_day_bounds(DAY, TZ_NAME)
    assert (start, end) == becoming._object_day_frame(DAY, TZ_NAME)
    assert daynotes.in_note_day(local(0, 30, NEXT), DAY, TZ_NAME)
    assert not daynotes.in_note_day(local(0, 30, DAY), DAY, TZ_NAME)


# ----------------------------------------- (2) a blind gap is bridged


def objects(store) -> tuple[list[str], list[str]]:
    """The Objects row (`_objects_seen`, 419's reader) and the note's foot."""
    rows = becoming._objects_seen(store, DAY, TZ_NAME)
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    last = note_of(store, DAY).rstrip("\n").splitlines()[-1]
    away = last[len("(camera away "):-1].split(", ") if last.startswith("(camera away ") else []
    return rows, away


def test_two_tracks_across_a_stage_blind_interval_are_one_span(store):
    track(store, "glasses", 1, local(9, 0), local(14, 55))
    blind(store, local(15, 2), local(16, 28))
    track(store, "glasses", 2, local(16, 35), local(20, 0))
    rows, away = objects(store)
    assert rows == ["glasses (all day)"], rows
    assert away == ["15:02 to 16:28"], away


def test_a_gap_shared_by_every_object_is_one_span_each_and_one_foot_line(store):
    """11-08 with no `stage.blind` row (414 is not on main): every object in
    view left by 15:02 and came back from 16:28."""
    for n, label in enumerate(("shelf", "microphone_stand", "desk")):
        track(store, label, n, local(9, 7 + n), local(15, 2 - n))
        track(store, label, 10 + n, local(16, 28 + n), local(21, 0))
    #: a key the stage held through the dark without seeing it (11-08: the
    #: shelf's 14:50 to 18:18) is no sighting and does not break the gap
    track(store, "poster", 99, local(14, 59), local(18, 17))
    rows, away = objects(store)
    assert rows == ["shelf (all day)", "microphone_stand (all day)", "desk (all day)",
                    "poster (from 14:59 to 18:17)"], rows
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    text = note_of(store, DAY)
    assert text.count("camera away") == 1, text
    assert text.rstrip("\n").splitlines()[-1] == "(camera away 15:02 to 16:28)", text
    assert daynotes.note_tokens(text) <= daynotes.NOTE_TOKENS


def test_a_gap_one_object_has_alone_still_splits(store):
    track(store, "shelf", 1, local(9), local(21))
    track(store, "glasses", 2, local(9), local(12))
    track(store, "glasses", 3, local(13), local(15, 30))
    rows, away = objects(store)
    assert rows == ["shelf (all day)", "glasses (from 09:00 to 12:00, from 13:00 to 15:30)"], \
        rows
    assert away == []
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    assert "camera away" not in note_of(store, DAY)


def test_one_object_alone_cannot_tell_its_absence_from_the_cameras(store):
    track(store, "glasses", 1, local(9), local(12))
    track(store, "glasses", 2, local(13), local(15, 30))
    rows, away = objects(store)
    assert rows == ["glasses (from 09:00 to 12:00, from 13:00 to 15:30)"], rows
    assert away == []


def test_a_blind_row_that_leaves_a_long_seen_gap_does_not_bridge(store):
    track(store, "glasses", 1, local(9), local(12))
    blind(store, local(12, 40), local(13, 0))     # 40 min seen-and-absent before it
    track(store, "glasses", 2, local(13, 5), local(16))
    rows, away = objects(store)
    assert rows == ["glasses (from 09:00 to 12:00, from 13:05 to 16:00)"], rows
    assert away == []


def test_the_blind_event_is_the_perception_rows_name():
    from brain import row_keys

    #: 414 (b657cf2e) adds `row_keys.STAGE_BLIND`; until it lands the name is
    #: this module's alone, and once it does the two are held equal here.
    assert becoming.STAGE_BLIND_EVENT == getattr(row_keys, "STAGE_BLIND",
                                                 "stage.blind") == "stage.blind"
    assert becoming.PERSON_SIGHTING_EVENTS == (row_keys.PERSON_ENTER, row_keys.PERSON_LEAVE)


def test_the_foot_renders_once_after_the_rows():
    text = daynotes.render_note(DAY.isoformat(), {
        "around": ["Ryan"], "objects": ["shelf (all day)"],
        daynotes.NOTE_FOOT_ROW: ["15:02 to 16:28", "19:10 to 19:40"]}, quiet=False)
    assert text.splitlines()[-1] == "(camera away 15:02 to 16:28, 19:10 to 19:40)", text
    assert text.count("camera away") == 1
