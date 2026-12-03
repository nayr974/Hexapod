"""767 (9): "say that again" is read only when it is about what the robot
said, or his turn is short. A subject change was swallowed: "I didn't catch
the game last night", "What was that noise?", "I missed that meeting" carried
a stale line and could stamp it taken up. Seen RED before the fix.
"""

from __future__ import annotations

import pytest
from brain.social import own_line


@pytest.mark.parametrize("text", [
    "I didn't catch the game last night.",
    "What was that noise?",
    "I missed that meeting this morning.",
    "What was that movie we watched on Friday called?",
])
def test_a_subject_change_is_not_asking_again(text):
    assert not own_line.asks_again(text)


@pytest.mark.parametrize("text", [
    "Had your volume down. I didn't hear you if you asked it what orange is. "
    "What did you say?",
    "What did you say?",
    "Sorry, I didn't catch that.",
    "What was that?",
    "Say that again?",
    "Come again?",
    "I missed what you said.",
    "Missed that.",
    "What were you saying?",
])
def test_asking_for_its_line_again_still_is(text):
    assert own_line.asks_again(text)
