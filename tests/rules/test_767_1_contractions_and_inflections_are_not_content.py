"""BRIEF 767 (1): CONTRACTIONS AND INFLECTIONS ARE NOT UNFOUNDED CONTENT.

`recount.content`'s stop list holds straight-apostrophe forms only and its
skeleton is a five-letter prefix, so true lines were refused and, refused
twice, dropped: told "I'm testing the mics", the line "You’re testing the mics
again." on "youre"; "Still can't bend it?" on "cant"; "tested" against
"testing". Each of the first three fails on d49fc9185; the last pins that a
word no ground holds is still refused.
"""

from __future__ import annotations

import time

from brain.social import l4

from mind import telling


def _told(text):
    return telling.ground_line(telling.Ground(standing=telling.TOLD, text=text,
                                              at=time.time() - 3600))


MICS = [_told("I'm testing the mics")]


def test_a_curly_contraction_is_not_a_word_he_never_said():
    assert l4.unfounded_premise("You’re testing the mics again.", l4.held_lines(MICS)) == ""


def test_cant_is_not_content_in_a_follow_up_question():
    grounds = [_told("My finger won't bend since the fall")]
    assert l4.unfounded_question("Still can't bend it?", grounds) == ""


def test_tested_is_testing():
    assert l4.unfounded_premise("You tested the mics.", l4.held_lines(MICS)) == ""


def test_a_word_no_ground_holds_is_still_refused():
    assert l4.unfounded_premise("You’re testing the speakers again.",
                                l4.held_lines(MICS)) == l4.UNSPEAKABLE_PREMISE
