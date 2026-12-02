"""BRIEF 730: WHAT IT HAS REACHES THE AGENDA (landing B of the redesign of what it
brings up, `docs/research/what-it-brings-up-design-2026-12-01.md` 3.3, 3.4 and
7 row B).

Three producers on the existing agenda, each an agenda writer on the existing
collect, every item worded by 728's telling frame. This file holds the first
landing, FOUND, and what rides it:

* CARRIED FROM 728: `last_bid`'s cause line and its wordless-act line (an act
  with nothing behind it) are first person, him in the third, never "you";
* a question it resolved by search yields one telling and not a second;
* a sourced detail written by the pass after a conversation yields an item at
  once, linked to that talk, its grounds the URL and the turn of his that
  raised it.

Each test failed first on the code before 730 (`ecb7b319b`). Fixture text only;
the store is a tmp one.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store

from .test_728_it_tells_what_it_has import WANT, _second_person


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# ------------------------------------------- carried from 728: last_bid's two lines

SEEN = "a mug was set down on the desk"


def _wordless_row(*, state: str, cause: dict | None = None, rung: int | None = None,
                  words: str = "") -> dict:
    from brain.social import last_bid

    return {"delivered": True, "state": state, "at": time.time() - 30.0,
            "rung": sorted(last_bid.SLOT_RUNGS)[-1] if rung is None else rung,
            "who": "id:Ryan", "parts": ["glance", "emotion"],
            **({"cause": cause} if cause else {}), **({"words": words} if words else {})}


@pytest.mark.parametrize("kind", ["curiosity", "rhythm", "mull", "attention", "event"])
def test_the_cause_line_is_first_person_with_him_in_the_third(kind):
    """Planning's 730 ruling (from 728's ruling 2): the line after a wordless
    act with a cause said "You looked over ... because this was on your mind
    ... You had nothing more to tell than that. If asked what's up or why,
    that is your true answer." -- the second person the 728 frame took out."""
    from brain.social import last_bid

    row = _wordless_row(state=last_bid.STATE_CAUSE,
                        cause={"kind": kind, "opening": "arrival"}, words=WANT)
    line = last_bid.line(row, now=time.time())
    assert line and WANT in line, line
    assert line.startswith("I "), line
    assert _second_person(line, note=WANT) == [], line
    plain = last_bid.line(_wordless_row(state=last_bid.STATE_CAUSE,
                                        cause={"kind": kind, "opening": "attentive_episode"}),
                          now=time.time())
    assert _second_person(plain) == [], plain


@pytest.mark.parametrize("opening", ["", "attentive_episode", "ambient_gate", "noticed"])
def test_the_wordless_act_with_nothing_behind_it_is_first_person(opening):
    """The act with nothing recorded behind it ("You flashed your eyes ...
    because you heard talk in the room; there was nothing more behind it")."""
    from brain.social import last_bid

    row = _wordless_row(state=last_bid.STATE_NONE,
                        cause={"opening": opening} if opening else None)
    line = last_bid.line(row, now=time.time())
    assert line and line.startswith("I "), line
    assert _second_person(line) == [], line
    assert "my true answer" in line
