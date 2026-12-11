"""BRIEF 958 (2), decision 406. Ryan: "The robot may play music in an empty room."

`music_refusal`'s presence clause ("nobody present") is gone: its own music is
on offer with nobody in the room, and nothing else of his rule moves. The
volume rules are unchanged: its own play at `MUSIC_VOLUME` (8), its own
initiative capped at `roon.OWN_VOLUME_CAP` (10).
"""

from __future__ import annotations

from typing import Any

from brain.integrations import roon
from brain.mind_loop import activities as act


def empty_room(**kw: Any) -> act.Readings:
    """Every clause of his rule passes, and the room is empty."""
    base: dict[str, Any] = dict(
        music_enabled=True, conversation_open=False, relief_wired=True,
        music_zone=act.MUSIC_ZONE, local_hour=act.MUSIC_FROM_H + 1.0,
        present=False, people=0, unknowns=0, presence_why="nobody in the room",
        content={"type": "artist", "query": "Neil Young",
                 "from": act.CONTENT_LAST_PLAYED})
    base.update(kw)
    return act.Readings(**base)


def test_its_own_music_is_ON_OFFER_with_nobody_present():
    """MUTATION: the pre-958 fifth clause, `nobody present (...)`."""
    for r in (empty_room(),
              #: `present_now`'s fail-open reading: True with nobody counted.
              empty_room(present=True, presence_why="room row unreadable")):
        assert act.music_refusal(r) is None, act.music_refusal(r)
        assert act.music_unavailable_why(r) is None
        assert act.AVAILABLE[act.MUSIC](r) is True


def test_no_clause_is_named_nobody_present_and_the_rest_still_close_it():
    assert "nobody present" not in {name for _, name in act.CLAUSE_NAMES}
    assert act.music_refusal(empty_room(conversation_open=True)) == "a conversation is open"
    assert act.music_refusal(empty_room(music_enabled=False)) == "the music knob is off"
    assert act.music_refusal(empty_room(local_hour=act.MUSIC_FROM_H - 1.0))
    assert act.music_refusal(empty_room(content=None)) == "nothing to play"


def test_the_volume_rules_are_unchanged():
    assert act.MUSIC_VOLUME == 8
    assert roon.OWN_VOLUME_CAP == 10
