"""BRIEF 738 (3): replay reads the newest turns, from where it last stopped.

The 737 audit (docs/results/737-the-inner-life-audit.md, "Replay"): the
faculty fired every 600 s all week and judged nothing. `replay.prepare` read
the session's turns `order="id", limit=200` -- the OLDEST two hundred -- and
kept those past its cursor; the live cursor stood at 206, so from the day the
session passed its first two hundred turns every batch was empty: 0 model
calls, 0 priors, every nightly row `priors 0`.

Now it reads the turns PAST its cursor, the newest first, and judges the
latest exchange among them; its cursor is the reply it judged, so the next
pass reads from there. A cursor far behind (206 against a session of tens of
thousands) jumps to the newest exchange instead of walking the history.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from mind.common import read_state, write_state

from mind import replay

NOW = 1_764_700_000.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "replay-738.db") as handle:
        yield handle


def _turn(store, role, text, *, session="reachy"):
    return store.append("turns", {"session_id": session, "turn_seq": 1, "role": role,
                                  "text": text}, writer="test")


def _history(store, n):
    """`n` exchanges on the robot's session; the ids of the last one."""
    last = (0, 0)
    for i in range(n):
        said = _turn(store, "user", f"old question {i}")
        last = (said, _turn(store, "assistant", f"old answer {i}"))
    return last


def test_a_cursor_behind_the_oldest_two_hundred_still_finds_the_newest_exchange(store):
    """The live shape: a cursor at 206 and a session far past its first two
    hundred turns. Before 738 the ascending read saw only ids 1..200, all at
    or under the cursor, and the pass had nothing to replay."""
    _history(store, 150)  # 300 turns: ids 1..300
    write_state(store, replay.STATE, {"priors": [], "cursor": 206}, writer="test")
    said = _turn(store, "user", "what did you make of the window being open")
    reply = _turn(store, "assistant", "I thought you were airing the room out")
    pass_ = replay.prepare(store, NOW)
    assert pass_ is not None, "a cursor behind the session's oldest batch read nothing"
    assert "what did you make of the window being open" in pass_.user
    assert "I thought you were airing the room out" in pass_.user
    assert pass_.cursor == reply > said > 206


def test_the_next_pass_reads_from_where_the_last_one_stopped(store):
    """The cursor is the reply it judged: the next pass reads only what came
    after it, and with nothing new there is nothing to replay."""
    _history(store, 150)
    write_state(store, replay.STATE, {"priors": [], "cursor": 206}, writer="test")
    first = replay.prepare(store, NOW)
    replay.apply(store, NOW, {"better_way": "I could have asked first", "felt": 0.0}, first)
    assert read_state(store, replay.STATE)["cursor"] == first.cursor
    assert replay.prepare(store, NOW + 600) is None, "the same exchange is replayed twice"

    _turn(store, "user", "did you see the cat")
    newest = _turn(store, "assistant", "I saw something move by the door")
    second = replay.prepare(store, NOW + 1200)
    assert second is not None and second.cursor == newest
    assert "did you see the cat" in second.user


def test_the_newest_exchange_is_judged_when_more_than_a_batch_came_after_the_cursor(store):
    """More than two hundred turns past the cursor: the newest exchange, not
    the oldest one after the cursor."""
    write_state(store, replay.STATE, {"priors": [], "cursor": 0}, writer="test")
    _, last = _history(store, 260)
    pass_ = replay.prepare(store, NOW)
    assert pass_ is not None and pass_.cursor == last
    assert "old question 259" in pass_.user


def test_the_robot_session_alone_and_an_unreplied_turn_still_waits(store):
    """Unchanged: another session is not read, and a batch ending on his turn
    with no reply yet waits for the reply."""
    _turn(store, "user", "hello", session="reachy-iv")
    _turn(store, "assistant", "hi", session="reachy-iv")
    assert replay.prepare(store, NOW) is None
    _turn(store, "user", "are you there")
    assert replay.prepare(store, NOW) is None
