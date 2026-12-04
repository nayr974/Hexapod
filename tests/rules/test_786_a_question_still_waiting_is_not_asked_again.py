"""Brief 786: the follower's note's `ask` is worded for a question still
waiting for his turn (personality.md section 3.3, the follower).

Step 0 (`bench/786/agreement.json`): the same 12 `thread_note` requests twice
on the live Tier B at the brain's own JUDGING sampling agreed on `to_me`,
`role` and `move` in 8 of 12, three of the four flips `move` between `ask` and
`rest` on the same open question, most while the robot's question was the
talk's LAST line. "ask its open question again" did not say that a question
he has not yet had his turn at is not asked again; the old wording wrote `ask`
there 21 times in 24, the new 3 in 24 (`bench/786/pooled.txt`). The sampling
was already JUDGING (no console override is set) and the schema already writes
`open` before the three fields. A `to_me` reworded to "the last line a person
spoke" read worse live and was not kept.

The request is read where it is sent: the follower's own call (a recording
Tier B) and the fold that rides 725's judgement (`Fold.system`). RED on the
present request (the 750/755 wording); green on the new.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_750_the_followers_note import SESSION, Gateway, _turn

QUESTION = "Okay, no potatoes. What are you actually having?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-786.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _thaw():
    from brain.social import thread_note

    thread_note.reset()
    yield
    thread_note.reset()


def _sent_systems(store) -> list[str]:
    """The system text of the follower's own request and of the fold, for a
    talk whose last line is the robot's question (thread_note-11's shape)."""
    from brain.social.thread_note import Follower

    _turn(store, "user", "I'm actually good with just the sausages, I think.", run="r1")
    _turn(store, "assistant", "Sausages it is.", run="r1")
    _turn(store, "user", "But I don't really want potatoes.", run="r2")
    asked = _turn(store, "assistant", QUESTION, run="r2")
    gw = Gateway(lambda _req: {"on": "dinner", "open": [
        {"kind": "asked", "cite": asked, "what": "what he is having"}],
        "speakers": ["speaker_1"], "to_me": "yes", "role": "in", "move": "rest"})
    follower = Follower(store, gw, hold=lambda: None, now=time.time, session_id=SESSION)
    asyncio.run(follower.write(SESSION))
    own = [r for r in gw.requests if r.schema_name == "thread_note"]
    assert len(own) == 1, gw.requests
    fold = follower.prepare(SESSION)
    assert fold is not None
    return [own[0].messages[0]["content"], fold.system]


def _field_line(system: str, name: str) -> str:
    lines = [ln for ln in system.splitlines() if ln.startswith(f"- {name}:")]
    assert len(lines) == 1, system
    return lines[0]


def test_ask_waits_while_its_question_is_the_last_line(store):
    """`ask` is for a question he has had his turn at and did not answer;
    while the robot's question is the last line, he has not had it, and it is
    never asked again then. RED on the present request: "ask its open question
    again", no condition."""
    for system in _sent_systems(store):
        line = _field_line(system, "move")
        ask = line[line.index('"ask"'):]
        assert "only when he has spoken since it was asked" in ask, line
        assert "while the robot's question is the last line" in ask, line
        assert ask.rstrip(".").endswith('the move is "rest")'), line


def test_the_schema_and_what_the_follower_does_with_the_note_are_unchanged():
    """No change to what the follower does with the note: the same fields in
    the same order, the evidence (`open`) before the three deciding fields,
    and `to_me` worded as it was."""
    from brain.social import thread_note

    shape = thread_note.schema([1, 2])
    assert shape["required"] == ["on", "open", "speakers", "to_me", "role", "move"]
    assert list(shape["properties"]) == shape["required"]
    assert thread_note.MOVES == ("rest", "follow", "tell", "ask")
    assert thread_note.TO_ME == ("yes", "no", "unclear")
    assert "- to_me: was the LAST line addressed to the robot: yes, no or unclear;\n" \
        in thread_note.SYSTEM
