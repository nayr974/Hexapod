"""BRIEF 745 (planning's addition 1): the reply when the room is unknown.

At 2026-12-03 00:44:39Z the robot told him "Yeah, I see you" (turn 50806)
after 52 blind minutes. Its room block that turn (turn_request 8354194) read
"Blind: nothing is watching the room right now -- the room model is stale (53
min ago, the freshness window is 360 s)": no words that it CANNOT SEE, and from
60 s to 360 s past the last write the roster, the objects and the scene of a
frozen row still rode a reply as the room now.

Past room-sense's bound (`mind.vitals.ROOM_UNKNOWN_AFTER_S`) a reply's room
block says in words that it cannot see the room right now and since about when
(733b's bands, `stamps.when_words`), carries no people, objects or activity
from the stale row, and the Just-noticed line and the Self block's room lines
are withheld the same way. With a fresh row, all is as today.
"""

from __future__ import annotations

import pytest
from brain.context import blocks, self_block
from brain.context.assembly import LiveBlockSource
from brain.context.stamps import when_words
from brain.store import Store

from mind import vitals

NOW = 1_796_258_678.0  # 00:44:38Z, the turn's own instant
BLIND_FOR_S = 53 * 60.0


def _room(age_s: float) -> dict:
    return {"ts": NOW - age_s, "camera_ok": True, "people": 1, "unknowns": 0,
            "names": ["Ryan"],
            "roster": [{"key": "id:Ryan", "identity": "Ryan", "last_seen": NOW - age_s}],
            "gist": {"text": "A bearded man sits at a desk using a computer mouse.",
                     "ts": NOW - age_s, "activity": "desk"},
            "doing": {"text": "typing on a keyboard", "ts": NOW - age_s}}


ENTITIES = [{"key": "id:Ryan", "kind": "person", "label": "Ryan", "last_seen": NOW - 1.0},
            {"key": "obj:guitar:1", "kind": "object", "label": "guitar",
             "last_seen": NOW - 1.0}]


@pytest.mark.parametrize("age_s", [120.0, BLIND_FOR_S])
def test_a_reply_past_the_bound_says_it_cannot_see_and_carries_nothing_of_the_row(age_s):
    """RED before: at 120 s the roster, the guitar and the scene rode; at 53
    min the block never said it cannot see, nor since when."""
    text = blocks.render_room(_room(age_s), ENTITIES, now=NOW, for_reply=True)
    assert "cannot see the room right now" in text
    assert when_words(NOW - age_s, NOW) in text
    for stale in ("Ryan", "guitar", "bearded", "desk", "typing"):
        assert stale not in text, (stale, text)


def test_a_fresh_row_renders_as_today():
    text = blocks.render_room(_room(5.0), ENTITIES, now=NOW, for_reply=True)
    assert "cannot see" not in text
    assert "Ryan" in text and "guitar" in text


def test_the_just_noticed_line_is_withheld_while_the_room_is_unknown():
    """RED before: `pick_noticed` took no room reading."""
    surface = {"text": "he picks up the guitar", "strength": 5, "at": NOW - 30.0,
               "ledger_id": 7}
    assert blocks.pick_noticed(surface, now=NOW) is not None
    assert blocks.pick_noticed(surface, now=NOW, room_unknown=True) is None


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def test_the_live_source_reads_the_room_unknown_past_the_bound(store):
    store.set("state", "room_now", {"json": _room(vitals.ROOM_UNKNOWN_AFTER_S + 1.0)},
              writer="perception.room")
    assert LiveBlockSource(store).room_unknown(NOW) is True
    store.set("state", "room_now", {"json": _room(5.0)}, writer="perception.room")
    assert LiveBlockSource(store).room_unknown(NOW) is False


def test_the_self_blocks_room_lines_take_no_one_from_a_stale_row():
    """RED before: `_present_names` and `_room_now` read up to 360 s."""
    stale = self_block.Ctx(state={self_block.ROOM_KEY: _room(120.0)}, now=NOW)
    fresh = self_block.Ctx(state={self_block.ROOM_KEY: _room(5.0)}, now=NOW)
    assert self_block._present_names(stale) == []
    assert self_block._room_now(stale) is None
    assert self_block._present_names(fresh) == ["Ryan"]
    assert self_block._room_now(fresh) is not None
