"""Brief 415: the note's news and objects are facts.

411 gave the daily note a News row and an Objects row, and both said things
the day did not. News took the first sentence of each story under the
briefing model's `## Highlights` -- that model's own prose, in the second
person ("Because you enjoy gaming, you might be interested ...", the 11-07
note on gx10-1) -- and a note is read back to him as memory, so it must never
quote a model's address to him. Objects counted the 12 newest object ENTITY
rows, so `glasses (6)` said six rows existed, not that glasses were seen six
times that day.

So: News is up to three FEED HEADLINES from the briefing cache, source named,
never a line of the summary, and a cache with no items has no News row.
Objects are the objects SIGHTED on the note's day (`object.enter` ledger
rows, the same `on_day` rule `people.seen_on` uses), counted by sightings,
the top twelve; an object with rows but no sighting that day is absent.

BRIEF 419 replaced the count with the span (`glasses (945)` was re-admission
churn): the object tests below assert the span words now, and
`test_419_an_objects_day_is_a_span.py` holds the rule itself.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.integrations import briefing as briefing_integration
from brain.store import Store
from mind.common import iso, read_state, write_state
from mind.nightly import Digest as Context

from mind import becoming, daynotes
from mind import briefing as briefing_engine

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
DAY = date(2026, 11, 7)
NEXT = date(2026, 11, 8)
#: The window's own instant: 00:45 local, the morning after the note's day.
NOW = _dt.datetime(2026, 11, 8, 0, 45, tzinfo=TZ).timestamp()

#: 11-07's summary, the shape the briefing model writes (gx10-1,
#: `state.mind.briefing.today`, read-only): the opener, the marker, stories
#: in the second person. Not one of its words may reach the note.
SUMMARY = (
    "It is a rainy and windy day, with storms expected to hit the Island this evening.\n\n"
    "## Highlights\n\n"
    "Because you enjoy gaming, you might be interested to hear that re-releases of the "
    "*Wing Commander* and *Ultima* titles have hit Steam and GOG.\n\n"
    "The GVPL has launched a free take-home board game program, which might interest you."
)

#: Cache items in the fetch's own shape (`state.briefing.cache`, gx10-1 11-09):
#: the weather item first, then the feeds in source order, topic stamped.
#: Their words are chosen disjoint from SUMMARY's, so "no word of the summary"
#: is a test of provenance and not of luck.
WEATHER = {"kind": "weather", "source": "environment-canada",
           "title": "Victoria: Mostly Cloudy, 7C, Mainly cloudy. 60 percent chance of showers."}
ITEMS = [
    WEATHER,
    {"title": "Thousands still without power after B.C. storm",
     "source": "https://www.cbc.ca", "topic": "news"},
    {"title": "B.C. businesses push back against slop with pen-and-paper ads",
     "source": "https://www.cbc.ca", "topic": "news"},
    {"title": "Saanich council approves new bike lanes on Shelbourne",
     "source": "https://www.saanichnews.com", "topic": "local news"},
    {"title": "Wah-wah pedal inventor Del Casher dies at 88",
     "source": "https://pitchfork.com", "topic": "music"},
    {"title": "Physicists use electrical noise to solve superconductor mystery",
     "source": "https://feeds.arstechnica.com", "topic": "technology"},
]
#: What the row must be: one headline per kind in cache order, weather
#: skipped, the source named by its host.
HEADLINES = [
    "Thousands still without power after B.C. storm (cbc.ca)",
    "Saanich council approves new bike lanes on Shelbourne (saanichnews.com)",
    "Wah-wah pedal inventor Del Casher dies at 88 (pitchfork.com)",
]


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, reply: Any = "") -> None:
        self.reply = reply

    def complete(self, messages, **kwargs) -> str:
        return str(self.reply)


def ctx(gateway: Any) -> Context:
    return Context(target_date=DAY, gateway=gateway)


def cache_row(store, items: list[dict]) -> None:
    fetched = (_dt.datetime.fromtimestamp(NOW - 3600, _dt.UTC)
               .isoformat(timespec="milliseconds").replace("+00:00", "Z"))
    store.set("state", briefing_integration.CACHE_KEY,
              {"json": {"fetched_at": fetched, "items": items, "ok": 1,
                        "sources": [{"source": "https://www.cbc.ca", "ok": True}]}},
              writer="brain.integrations")


def local(day: date, hour: int, minute: int = 0) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def note_of(store, day: date = DAY) -> str:
    root = daynotes.memory_root(store.path)
    return daynotes.note_path(root, day.isoformat()).read_text(encoding="utf-8")


def line_of(text: str, title: str) -> str:
    found = [ln for ln in text.splitlines() if ln.startswith(f"- {title}:")]
    assert len(found) == 1, (title, text)
    return found[0]


def items_of(line: str) -> list[str]:
    return line.split(": ", 1)[1].split("; ")


def words(text: str) -> set[str]:
    return {w.strip(".,;:!?*()'\"").lower() for w in text.split()} - {""}


def sighting(store, label: str, at: float, n: int) -> None:
    """An `object.enter` row in the objects stage's own shape."""
    store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "key": f"obj:{label}:{n}", "label": label,
        "sightings": 2, "persistence": 0.41, "bearing_rad": -0.2, "at": iso(at)}},
        writer="perception")


def object_row(store, label: str, n: int, at: float) -> None:
    store.set("entities", f"obj:{label}:{n}",
              {"kind": "object", "label": label, "last_seen": iso(at)}, writer="perception")


# ------------------------------------------------------ (1) news is the headline


def test_the_news_row_is_three_headlines_and_no_word_of_the_summary(store):
    cache_row(store, ITEMS)
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    row = read_state(store, becoming.DAILY_DIGEST_STATE)["rows"]["news"]
    assert row == HEADLINES, row
    line = line_of(note_of(store), "News")
    assert items_of(line) == HEADLINES, line
    shared = words(line.split(": ", 1)[1]) & words(SUMMARY)
    assert not shared, shared
    assert "you" not in words(line)


def test_items_with_an_empty_summary_still_render_news(store):
    cache_row(store, ITEMS)
    out = briefing_engine.nightly(store, ctx(Gateway("")), DAY, now=NOW)
    assert out["status"] == "unavailable"
    assert items_of(line_of(note_of(store), "News")) == HEADLINES


def test_a_cache_with_no_items_renders_no_news_row(store):
    cache_row(store, [])
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    assert read_state(store, becoming.DAILY_DIGEST_STATE)["rows"]["news"] == []
    assert "- News:" not in note_of(store)


def test_the_digest_reads_the_briefings_headlines_not_its_summary(store):
    """`_news_lines` is the digest's and the re-run path's reader: it reads
    the headlines the briefing stored, for that day only."""
    cache_row(store, ITEMS)
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    assert read_state(store, briefing_engine.BRIEFING_STATE)["headlines"] == HEADLINES
    assert becoming._news_lines(store, DAY.isoformat()) == HEADLINES
    assert becoming._news_lines(store, NEXT.isoformat()) == []
    #: a briefing row written before 415 has a summary and no headlines
    write_state(store, briefing_engine.BRIEFING_STATE,
                {"date": DAY.isoformat(), "today": SUMMARY, "status": "summarised"},
                writer="t")
    assert becoming._news_lines(store, DAY.isoformat()) == []


# ----------------------------------------------------- (2) objects are the day's


def test_six_sightings_and_nine_rows_render_glasses_once(store):
    for n in range(9):
        object_row(store, "glasses", n, local(DAY, 9, n))
    for n in range(6):
        sighting(store, "glasses", local(DAY, 10, n), n)
    out = becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    items = items_of(line_of(note_of(store), "Objects in the room"))
    assert items == ["glasses (from 10:00)"], items
    assert out["counts"]["objects"] == 1


def test_an_object_with_rows_and_no_sighting_that_day_is_absent(store):
    object_row(store, "shelf", 1, local(DAY, 12))   # a row, last seen on the day
    object_row(store, "lamp", 1, local(DAY, 12))
    sighting(store, "lamp", local(DAY, 13), 1)
    sighting(store, "shelf", local(NEXT, 4, 30), 2)  # the next (robot's) day's sighting
    sighting(store, "shelf", local(DAY, 0) - 60, 3)  # the day before's
    becoming.nightly_daily_digest(store, None, DAY, tz=TZ_NAME)
    line = line_of(note_of(store), "Objects in the room")
    assert items_of(line) == ["lamp (from 13:00)"], line
    assert "shelf" not in line


def test_objects_are_the_top_twelve_by_hours_in_view(store):
    for i in range(14):
        sighting(store, f"thing{i}", local(DAY, 8), i)
        store.append("ledger", {"source": "perception", "json": {
            "event": "object.leave", "key": f"obj:thing{i}:{i}", "label": f"thing{i}",
            "at": iso(local(DAY, 8) + (i + 1) * 1200)}}, writer="perception")
    rows = becoming._objects_seen(store, DAY, TZ_NAME)
    assert rows[0] == "thing13 (from 08:00 to 12:40)", rows
    assert len(rows) == becoming.DIGEST_OBJECTS, rows
    assert not any(r.startswith(("thing0 ", "thing1 ")) for r in rows), rows


def test_the_sighting_event_is_the_perception_rows_name():
    from brain import row_keys

    assert becoming.OBJECT_SIGHTING_EVENT == row_keys.OBJECT_ENTER == "object.enter"


# ------------------------------------------- (3) the re-run path drops 411's prose


def test_the_rerun_path_drops_a_summary_news_row_and_recounts_objects(store):
    """11-07 as the robot has it: the stored row is 411's (summary sentences,
    entity-row counts) and the briefing row has no headlines. The next
    nightly re-renders it with no News row and the day's sightings."""
    stored = {"around": ["Ryan"], "mood": ["the room's quiet now"],
              "news": ["Because you enjoy gaming, you might be interested to hear that "
                       "re-releases of the *Wing Commander* and *Ultima*…"],
              "objects": ["glasses (6)", "shelf (2)"], "speech": [], "music": []}
    write_state(store, becoming.DAILY_DIGEST_STATE,
                {"date": DAY.isoformat(), "rows": stored, "line": "", "quiet": False},
                writer="t")
    write_state(store, briefing_engine.BRIEFING_STATE,
                {"date": DAY.isoformat(), "today": SUMMARY, "status": "summarised"},
                writer="t")
    for n in range(3):
        sighting(store, "glasses", local(DAY, 15, n), n)
    root = daynotes.memory_root(store.path)
    root.mkdir(parents=True)
    old = daynotes.note_path(root, DAY.isoformat())
    old.write_text("# 2026-11-07 (Saturday)\n\n- News: " + stored["news"][0] + "\n",
                   encoding="utf-8")
    out = becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    assert out["note_rerendered"] == str(old), out
    text = old.read_text(encoding="utf-8")
    assert "- News:" not in text and "you" not in words(text), text
    assert items_of(line_of(text, "Objects in the room")) == ["glasses (from 15:00)"], text


def test_the_rerun_path_keeps_the_days_headlines(store):
    write_state(store, becoming.DAILY_DIGEST_STATE,
                {"date": DAY.isoformat(), "rows": {"around": ["Ryan"], "news": HEADLINES},
                 "line": "", "quiet": False}, writer="t")
    write_state(store, briefing_engine.BRIEFING_STATE,
                {"date": DAY.isoformat(), "today": SUMMARY, "headlines": HEADLINES},
                writer="t")
    root = daynotes.memory_root(store.path)
    root.mkdir(parents=True)
    daynotes.note_path(root, DAY.isoformat()).write_text("# old\n", encoding="utf-8")
    becoming.nightly_daily_digest(store, None, NEXT, tz=TZ_NAME)
    assert items_of(line_of(note_of(store), "News")) == HEADLINES
