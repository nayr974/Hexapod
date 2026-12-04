"""BRIEF 767 (2): A LINE WORDED AS ITS OWN SEEING IS THE SEEN RULE'S.

"I noticed you typing away." with a seen ground "Ryan is typing" was refused
by the told/found loop before the seen rule (planning's ruling on 741 (2)) was
reached. Fails on d49fc9185; the second test pins that with no seen ground
the line is still refused.
"""

from __future__ import annotations

from brain.social import l4

from mind import telling

SEEN = [telling.ground_line(telling.Ground(standing=telling.SEEN, text="Ryan is typing"))]


def test_its_own_seeing_with_a_seen_ground_passes():
    assert l4.unfounded_premise("I noticed you typing away.", l4.held_lines(SEEN),
                                seen=l4.seen_lines(SEEN)) == ""


def test_its_own_seeing_with_no_seen_ground_is_refused():
    assert l4.unfounded_premise("I noticed you typing away.", [], seen=[]) \
        == l4.UNSPEAKABLE_PREMISE
