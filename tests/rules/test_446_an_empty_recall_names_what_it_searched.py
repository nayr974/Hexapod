"""446 (5): an empty `recall_memory` names the kind, the span and the subject.

The amendment of brief 446 (RULING 2026-11-12 02:18Z), 442's unbuilt clause
moved here from 445: the robot's own audit at 02:17Z read two honest empties
as "date lookups are broken". A miss is a sentence, never a bare empty list;
for the days and weeks it also says whether notes are held in the span that
the words did not match, or the span is before the first day note (read from
`mind.episodic`).

No date literal: every day below is derived from the box's clock in the same
call or from the rows the test seeds.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import json
from typing import Any

import pytest
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import epoch

from mind import episodic

SESSION = "reachy"
RUN = "run-446"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "recall-446.db") as handle:
        yield handle


def registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def recall(store: Any, **args: Any) -> dict[str, Any]:
    ctx = ToolContext(store=store, session_id=SESSION, run_id=RUN)
    return asyncio.run(registry().execute("recall_memory", json.dumps(args), ctx)).result


def today() -> _dt.date:
    return _dt.datetime.now(_dt.UTC).date()


def seed_day(store: Any, day: _dt.date, summary: str) -> str:
    state = episodic.empty_state()
    state["episodes"] = [{"date": day.isoformat(), "summary": summary,
                          "beats": [], "salience": 0.4}]
    episodic.save(store, state)
    return day.isoformat()


def arrival(store: Any) -> float:
    """One perception row through the store's own append; ITS instant."""
    ident = store.append("ledger", {"source": "perception",
                                    "json": {"event": "person.enter", "key": "id:Ryan",
                                             "identity": None, "pid": "446"}},
                         writer="perception.room")
    return float(epoch(store.query("ledger", where={"id": ident})[0]["ts"]))


# ------------------------------------------- moved from 445's step (6)


def test_an_EMPTY_recall_NAMES_THE_SPAN_AND_SUBJECT_it_searched(store):
    """RULING (6): a miss says the store holds nothing for that span and
    subject, so the model cannot read an empty list as a fact."""
    at = arrival(store)
    day = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert day == at
    since = _dt.datetime.fromtimestamp(at, _dt.UTC).date().isoformat()
    got = recall(store, query="the microphone", about="Ryan", since=since)
    assert got["ok"] is True and got["found"] == 0, got
    note = str(got.get("note") or "")
    assert "nothing" in note, got
    assert "the microphone" in note and "Ryan" in note and since in note, note


# ------------------------------------------- 446 (5): one per kind


@pytest.mark.parametrize("kind", ["fact", "moment", "conversation", "day", "week",
                                  "made", "any"])
def test_an_empty_recall_is_a_sentence_naming_its_KIND_SPAN_AND_SUBJECT(store, kind):
    since = (today() - _dt.timedelta(days=2)).isoformat()
    args: dict[str, Any] = {"query": "the microphone", "kind": kind, "since": since}
    if kind == "fact":
        args["about"] = "Ryan"
    got = recall(store, **args)
    assert got["ok"] is True and got["found"] == 0 and got["memories"] == [], got
    note = str(got.get("note") or "")
    assert note.startswith("No ") and note.endswith("."), note
    assert memory_tool.EMPTY_KIND_NAMES[kind] in note, note
    assert f"since {since}" in note and "'the microphone'" in note, note
    if kind == "fact":
        assert "about Ryan" in note, note


def test_a_day_BEFORE_THE_FIRST_DAY_NOTE_says_when_the_notes_begin(store):
    first = seed_day(store, today() - _dt.timedelta(days=3), "the hall light flickered")
    asked = (today() - _dt.timedelta(days=40)).isoformat()
    got = recall(store, kind="day", since=asked, until=asked)
    assert got["ok"] is True and got["found"] == 0, got
    assert got["note"].startswith(f"No day notes exist for {asked}; "
                                  f"your day notes begin {first}."), got["note"]


def test_a_week_before_the_first_day_note_says_when_the_notes_begin(store):
    first = seed_day(store, today() - _dt.timedelta(days=3), "the hall light flickered")
    since = (today() - _dt.timedelta(days=60)).isoformat()
    until = (today() - _dt.timedelta(days=50)).isoformat()
    got = recall(store, kind="week", since=since, until=until)
    assert got["found"] == 0, got
    assert got["note"].startswith(f"No week notes exist from {since} to {until}; "
                                  f"your day notes begin {first}."), got["note"]


def test_a_day_HELD_BUT_UNMATCHED_says_it_is_held_and_how_to_read_it(store):
    """With NO date range the words are the whole search, so a miss says the
    notes are held and how to read them, never that they are missing. (With a
    range, 446 (a) gives the range's notes back instead: the tests below.)"""
    day = seed_day(store, today() - _dt.timedelta(days=3), "the hall light flickered")
    got = recall(store, query="what happened", kind="day")
    assert got["found"] == 0, got
    note = got["note"]
    assert note.startswith("1 of your day notes is held across all time, but none "
                           "matched 'what happened'."), note
    assert "No day notes" not in note
    whole = recall(store, kind="day", since=day, until=day)
    assert whole["found"] == 1 and "hall light" in whole["memories"][0], whole


# ------------------------------------------- 446 (a): the date is the lookup


def seed_vivid(store: Any, day: str, summary: str) -> None:
    """An ARCHIVED vivid day, the shape the live 2026-10-05 note has."""
    episodic.save_archive(store, {"chapters": [], "vivid_days": [
        {"date": day, "summary": summary, "beats": [], "salience": 0.9}]})


def test_the_021645Z_call_RETURNS_THE_DAY_its_words_did_not_match(store):
    """The live call, its exact arguments, on a seeded double: the archive
    held 2026-10-05 and the words matched no summary, so it answered found 0.
    The date is the lookup; the words only filter, and a filter that keeps
    nothing gives the day back with a sentence saying so."""
    args = {"query": "October 5 what happened", "kind": "day",
            "since": "2026-10-05", "until": "2026-10-05"}
    seed_vivid(store, args["since"], "Ryan rewired the hall light and we talked music")
    got = recall(store, **args)
    assert got["ok"] is True and got["found"] == 1, got
    assert args["since"] in got["memories"][0] and "hall light" in got["memories"][0]
    note = str(got.get("note") or "")
    assert "'October 5 what happened'" in note and "matched nothing" in note, note
    assert "here is" in note.lower(), note


def test_words_that_DO_match_still_filter_the_range(store):
    first = (today() - _dt.timedelta(days=4)).isoformat()
    second = (today() - _dt.timedelta(days=3)).isoformat()
    state = episodic.empty_state()
    state["episodes"] = [
        {"date": first, "summary": "the kettle broke", "beats": [], "salience": 0.4},
        {"date": second, "summary": "we played chess", "beats": [], "salience": 0.4}]
    episodic.save(store, state)
    got = recall(store, query="chess", kind="day", since=first, until=second)
    assert got["found"] == 1 and "chess" in got["memories"][0], got
    assert "matched nothing" not in str(got.get("note") or "")


# ------------------------------------------- 446 (6), decision 168


def local_iso(day: _dt.date, hour: int, minute: int = 0) -> str:
    """A local wall time on `day`, as the store's UTC ISO."""
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ
    at = _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(DEFAULT_TZ))
    return at.astimezone(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def seed_fact(store: Any, at: str, fact: str, slug: str) -> None:
    store.set("state", f"fact.ryan.pref.{slug}",
              {"json": {"who": "ryan", "fact": fact, "kind": "pref", "at": at,
                        "first_seen": at, "last_seen": at, "times": 1}},
              writer=memory_tool.WRITER)


def test_a_day_with_NO_NOTE_and_one_fact_RETURNS_THE_FACT(store):
    day = today() - _dt.timedelta(days=6)
    seed_fact(store, local_iso(day, 15, 58), "Ryan drinks coffee, not tea.", "coffee")
    got = recall(store, kind="day", since=day.isoformat(), until=day.isoformat())
    assert got["found"] == 1, got
    line = got["memories"][0]
    assert line.startswith("fact · ") and "coffee" in line, line
    assert "No day notes" not in str(got.get("note") or "")


def test_the_NOTE_STAYS_FIRST_then_facts_moments_and_made(store):
    day = today() - _dt.timedelta(days=6)
    seed_vivid(store, day.isoformat(), "a quiet day in the workshop")
    seed_fact(store, local_iso(day, 9), "Ryan's sister is called Ana.", "sister")
    store.append("ledger", {"source": ToolsConfig.from_env({}).memory_ledger_source,
                            "json": {"event": "mark_moment", "moment": "the first light test",
                 "at": local_iso(day, 20)}}, writer=memory_tool.WRITER)
    got = recall(store, query="workshop", kind="day", since=day.isoformat(),
                 until=day.isoformat())
    lines = got["memories"]
    assert len(lines) == 3, lines
    assert "workshop" in lines[0] and not lines[0].startswith(("fact", "moment")), lines
    assert lines[1].startswith("fact · ") and "Ana" in lines[1], lines
    assert lines[2].startswith("moment · ") and "light test" in lines[2], lines


def test_a_fact_at_0330_local_BELONGS_TO_THE_PREVIOUS_robot_day(store):
    day = today() - _dt.timedelta(days=6)
    before = day - _dt.timedelta(days=1)
    seed_fact(store, local_iso(day, 3, 30), "Ryan fixed the router at night.", "router")
    on_day = recall(store, kind="day", since=day.isoformat(), until=day.isoformat())
    assert on_day["found"] == 0, on_day
    assert on_day["note"].startswith("No day notes"), on_day
    prior = recall(store, kind="day", since=before.isoformat(), until=before.isoformat())
    assert prior["found"] == 1 and "router" in prior["memories"][0], prior


def test_the_day_answer_stays_inside_RECALL_MAX_LINES(store):
    day = today() - _dt.timedelta(days=6)
    seed_vivid(store, day.isoformat(), "a long day")
    for i in range(memory_tool.RECALL_MAX_LINES + 5):
        seed_fact(store, local_iso(day, 10, i), f"Ryan likes thing number {i}.", f"t{i}")
    got = recall(store, kind="day", since=day.isoformat(), until=day.isoformat())
    assert got["found"] == memory_tool.RECALL_MAX_LINES, got["found"]
    assert "a long day" in got["memories"][0]


# ------------------------------------------- 446 (8): how to ask for a day

#: The description as it was before 446, byte for byte. It sits in the
#: sealed prefix, so (8) adds ONE sentence and changes nothing else.
QUERY_BEFORE_446 = (
    "What to look for, in your own words. Required for every kind "
    "but 'day' and 'week', where a date range alone is enough. A "
    "date (2026-09-01) or a week (2026-W36) here is a direct "
    "lookup of that day or that week.")


def test_the_query_description_SAYS_HOW_TO_ASK_FOR_A_DAY_in_one_added_sentence():
    text = memory_tool.RECALL_PARAMETERS["properties"]["query"]["description"]
    assert text.startswith(QUERY_BEFORE_446), text
    added = text[len(QUERY_BEFORE_446):]
    assert added.startswith(" ") and added.count(".") == 1 and added.endswith("."), added
    low = added.lower()
    assert "day" in low and "week" in low and "leave query empty" in low, added
    assert "since/until" in low and "narrow" in low, added
