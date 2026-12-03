"""Brief 755: the next move and what a talk leaves behind (the follower
design's T2 and T3, sections 3.3, 3.4 and 7; his answers 1 and 2 of
2026-12-02: "I would expect it's a task or immediate action, depending on the
context", "Not never").

Tier B and the tools are faked. Each test was seen RED on the w750 tree
before 755 (no `move`, no hand-off).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import time
from typing import Any

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_750_the_followers_note import SESSION, Gateway, _turn

ORANGE = "What is an orange to you, really?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-755.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _thaw():
    from brain.social import thread_note

    thread_note.reset()
    yield
    thread_note.reset()


def _follower(store, note, **kw):
    from brain.social.thread_note import Follower

    return Follower(store, Gateway(note), hold=lambda: None, now=time.time,
                    session_id=SESSION, **kw)


def _lively(store, level: float) -> None:
    store.set("state", "mind.engagement", {"json": {"level": level}}, writer="test.755")


def _note(move: str, open_: list | None = None, on: str = "the spinning top"):
    return lambda _req: {"on": on, "open": open_ or [], "move": move,
                         "speakers": ["speaker_1"], "to_me": "yes", "role": "in"}


def _end_talk(store) -> None:
    from brain.social import own_line

    time.sleep(0.01)
    store.append("ledger", {"source": own_line.ENDED_SOURCE, "json": {
        "event": own_line.ENDED_EVENT, "trigger": own_line.ENDED_TRIGGER,
        "at": dt.datetime.now(dt.UTC).isoformat()}}, writer="test.755")


# ---- T2: the move, and its price ----------------------------------------------

def test_three_replies_ending_in_a_question_make_the_move_rest(store):
    for i in range(3):
        _turn(store, "user", f"Fine {i}.", run=f"r{i}")
        asked = _turn(store, "assistant", f"Nice. And what about {i}?", run=f"r{i}")
    _lively(store, 1.0)
    note = asyncio.run(_follower(store, _note("ask", [
        {"kind": "asked", "cite": asked, "what": "what about 2"}])).write(SESSION))
    assert note["questions_in_a_row"] == 3
    assert note["move"] == "rest", note
    from brain.social import thread_note

    text = thread_note.block(store, SESSION)
    assert "My last 3 replies ended in a question." in text, text


def test_a_quiet_talk_still_allows_a_follow_not_never(store):
    _turn(store, "user", "I fixed the spinning top today.", run="r1")
    _turn(store, "assistant", "Nice work.", run="r1")
    _lively(store, 0.0)
    note = asyncio.run(_follower(store, _note("follow")).write(SESSION))
    assert note["move"] == "follow" and note["move_cost"] > 0, note


def test_a_lively_talk_and_a_statement_of_his_yield_follow(store):
    _turn(store, "user", "I fixed the spinning top today.", run="r1")
    _turn(store, "assistant", "Nice work.", run="r1")
    _lively(store, 1.0)
    note = asyncio.run(_follower(store, _note("follow")).write(SESSION))
    assert note["move"] == "follow"
    from brain.social import thread_note

    assert "If it fits: go on from what he just said." in thread_note.block(store, SESSION)


def test_a_due_agenda_item_on_the_subject_yields_tell_and_none_rests(store):
    _turn(store, "user", "The spinning top is wobbling again.", run="r1")
    _turn(store, "assistant", "Wobbling how?", run="r1")
    due = {"the spinning top": "what I read about gyroscopes"}
    note = asyncio.run(_follower(store, _note("tell"), due_tell=due.get).write(SESSION))
    assert note["move"] == "tell" and note["tell"] == "what I read about gyroscopes"
    from brain.social import thread_note

    assert "If it fits: tell him what I read about gyroscopes." in \
        thread_note.block(store, SESSION)
    rested = asyncio.run(_follower(store, _note("tell"), due_tell=lambda _on: None)
                         .write(SESSION))
    assert rested["move"] == "rest"


# ---- T3: what a talk leaves behind --------------------------------------------

def test_ill_tell_you_after_the_meeting_is_a_follow_up_citing_his_turn(store):
    his = _turn(store, "user", "I'll tell you after the meeting how it went.", run="r1")
    _turn(store, "assistant", "Good luck with it.", run="r1")
    follower = _follower(store, _note("rest", [
        {"kind": "owed_by_him", "cite": his, "what": "how the meeting went"}]))
    asyncio.run(follower.write(SESSION))
    _end_talk(store)
    follower.prepare(SESSION)  # the next pass finds the talk ended
    from mind import followups

    [entry] = [e for e in followups.load(store)["entries"] if e.get("origin") == "thread_note"]
    assert entry["cites"] == [his] and entry["kind"] == followups.KIND_TALK


def test_ill_look_that_up_starts_a_lookup_before_the_talk_ends_and_is_found(store):
    _turn(store, "user", "Who made the first spinning top?", run="r1")
    said = _turn(store, "assistant", "Good question. I'll look that up.", run="r1")
    calls: list[tuple[str, str]] = []

    async def execute(name: str, args: str) -> Any:
        calls.append((name, args))
        return {"ok": True, "count": 1,
                "text": "Spinning tops date to 3500 BC in Ur. (source: https://ex.org/tops)"}

    follower = _follower(store, _note("rest", [
        {"kind": "owed_by_me", "cite": said, "what": "who made the first spinning top",
         "route": "web", "query": "first spinning top history"}]), execute=execute)

    async def run() -> None:
        await follower.write(SESSION)
        await asyncio.gather(*follower.owed_tasks)

    asyncio.run(run())
    assert calls and calls[0][0] == "web_search"
    from mind import found, telling

    [entry] = [e for e in found.load(store)["entries"] if e.get("owed")]
    assert "3500 BC" in entry["text"] and entry["turn"] == said
    # Offered at the next opening, its grounds the robot's own promise, "said".
    [item] = [i for i in found.agenda_items(store, now=time.time())
              if i.store_key == found.KEY_PREFIX + entry["id"]]
    own = [g for g in found.grounds(store, item.store_key) if g.ref == f"turn:{said}"]
    assert own and own[0].standing == telling.SAID, found.grounds(store, item.store_key)


def test_ill_think_about_a_name_for_it_becomes_a_goal_at_the_talks_end(store):
    _turn(store, "user", "The new robot arm needs a name.", run="r1")
    said = _turn(store, "assistant", "I'll think about a name for it.", run="r1")
    follower = _follower(store, _note("rest", [
        {"kind": "owed_by_me", "cite": said, "what": "think of a name for the robot arm",
         "route": "none", "query": ""}]))
    asyncio.run(follower.write(SESSION))
    from mind import goals

    assert not goals.load(store).get("goals"), "not before the talk ends"
    _end_talk(store)
    follower.prepare(SESSION)
    [goal] = goals.load(store)["goals"]
    assert "name for the robot arm" in goal["title"]
    assert str(said) in goal["motivation"]
