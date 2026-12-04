"""767 (7): "What?", "Pardon?", "Sorry?" and "I don't know" are not a denial
of the robot's line, and "Good." and "Morning." are not only a wake word;
none of them blocks a later take-up. Planning's third review of `own_line.
outcome_of`. Seen RED before the fix.
"""

from __future__ import annotations

import pytest
from brain.social import own_line

from tests.rules.test_738_taken_up_means_taken_up import (
    SESSION,
    _events,
    _his,
    _line,
    _losses,
    _turn_at,
    store,  # noqa: F401
)


@pytest.mark.parametrize("first", ["What?", "Pardon?", "Sorry?"])
def test_a_short_what_is_no_denial_and_his_next_turn_takes_the_line_up(store, first):  # noqa: F811
    _line(store, at=_turn_at(store) - 20.0)
    _his(store, first, "r-1")
    assert own_line.take_up_run(store, "r-1", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_DENIED) == [] and _losses(store) == 0.0
    assert own_line.read(store).get("outcome") is None, "it waits for his next turn"
    _his(store, "Yeah, I did.", "r-2")
    assert own_line.take_up_run(store, "r-2", session_id=SESSION) is True


def test_i_dont_know_is_an_answer_not_a_denial(store):  # noqa: F811
    _line(store, at=_turn_at(store) - 20.0)
    _his(store, "I don't know.", "r-1")
    own_line.take_up_run(store, "r-1", session_id=SESSION)
    assert _events(store, own_line.EVENT_DENIED) == [] and _losses(store) == 0.0


@pytest.mark.parametrize("text", ["Good.", "Morning."])
def test_good_and_morning_alone_are_not_only_a_wake_word(text):
    assert not own_line.only_wakes(text)


@pytest.mark.parametrize("text", ["Robot.", "Hey robot.", "Good morning, robot.",
                                  "Good morning."])
def test_a_call_or_a_greeting_still_only_wakes(text):
    assert own_line.only_wakes(text)
