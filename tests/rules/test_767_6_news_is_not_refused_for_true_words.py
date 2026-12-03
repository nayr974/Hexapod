"""BRIEF 767 (6): THE NEWS CHECK REFUSED TRUE LINES, AND NEWS HAD NO FORM OF
ITS OWN.

`news_line` refused "I read on CBC that Toyota will recall the Tacoma." (the
word recall), a mid-sentence "I've" or "I'm" (read as a name), "twenty-five"
for a note's 25, "I recently read" (as a day word) and "a coal mine collapsed"
(as its own "mine"); and the tell form told the model to speak to him as
"you", which the news check refuses. Each fails on d49fc9185; the last test
pins that a number the note does not hold is still refused.
"""

from __future__ import annotations

import pytest
from brain.social import l4

NOTE = ("CBC, Tuesday: Toyota will recall the Tacoma over a brake fault affecting 25 "
        "models; separately a coal mine collapsed in Kentucky.")


@pytest.mark.parametrize("line", [
    "I read on CBC that Toyota will recall the Tacoma.",
    "Toyota will recall the Tacoma, I've read, over a brake fault.",
    "CBC says twenty-five models are affected, and I'm glad they caught it.",
    "I recently read that Toyota will recall the Tacoma.",
    "I read that a coal mine collapsed in Kentucky.",
])
def test_a_true_line_of_news_passes(line):
    assert l4.news_line(line, NOTE) == ""


def test_a_number_the_note_does_not_hold_is_still_refused():
    assert l4.news_line("CBC says thirty-five models are affected.", NOTE) \
        == l4.UNSPEAKABLE_NEWS


def test_news_has_its_own_form_and_never_says_you():
    frame = l4.words_frame(subject="Tacoma recall", origin=l4.NEWS_ORIGIN, why="gate",
                           note=NOTE, store_key="feed.x", form="tell")
    assert l4.NEWS_FORM_FRAME in frame
    assert l4.FORM_FRAMES["tell"] not in frame
