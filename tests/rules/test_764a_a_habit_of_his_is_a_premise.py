"""BRIEF 764 (1): THE PREMISE CHECK MISSES A HABIT CLAIM.

Live 12-03 01:14:07Z (turn 50875, run r21f0d1a27ea7, item `topic:-:curiosity
about ryan s sleep pattern is going to`): "Hey Ryan, I've been thinking about
how you've been playing Slay the Spire with Allison almost every night." It
came 54 s after room speech (overheard 50861-50873: "We've been playing that
almost every night.", "It's usually Allison and I playing."). Nothing he told
it or it read holds the habit; `unfounded_premise` did not see it, because
"how" made the clause an indirect question.

What he has been doing, how often and with whom is a premise. With 758 an
overheard ground lets the line say it overheard the game talked of, never that
he plays it nightly. Fails on d49fc9185 (the first two tests).

Grounds as the run had them: the topic's own detail (its guess) and the
overheard turns recall returned (gx10-1, read-only, 12-03).
"""

from __future__ import annotations

from brain.social import l4

from mind import telling

LINE = ("Hey Ryan, I've been thinking about how you've been playing Slay the Spire "
        "with Allison almost every night.")
GROUNDS = [
    telling.ground_line(telling.Ground(
        standing=telling.THOUGHT,
        text="Face-rubbing and crossed arms inside a minute at the desk, midday Sunday, "
             "after five hours of sleep this morning.")),
    telling.ground_line(telling.Ground(
        standing=telling.OVERHEARD, text="We've been playing that almost every night.",
        at=1796260371.0)),
    telling.ground_line(telling.Ground(
        standing=telling.OVERHEARD, text="It's usually Allison and I playing.",
        at=1796260419.0)),
]


def test_the_live_line_is_refused_as_an_unfounded_premise():
    held = l4.held_lines(GROUNDS)
    assert held == []
    assert LINE in l4.claims_about_him(LINE)
    assert l4.unfounded_premise(LINE, held) == l4.UNSPEAKABLE_PREMISE


def test_overheard_does_not_soften_a_habit():
    assert l4.unfounded_premise(
        "I overheard that you play it almost every night with Allison.",
        l4.held_lines(GROUNDS)) == l4.UNSPEAKABLE_PREMISE


def test_saying_it_overheard_the_game_talked_of_passes():
    assert l4.unfounded_premise(
        "I overheard you talking about Slay the Spire the other day. What do you like "
        "about it?", l4.held_lines(GROUNDS)) == ""


def test_a_habit_he_told_it_may_be_said_as_his():
    told = [telling.ground_line(telling.Ground(
        standing=telling.TOLD,
        text="We've been playing Slay the Spire almost every night, Allison and I, "
             "we play it after dinner."))]
    assert l4.unfounded_premise("You told me you play it almost every night with Allison.",
                                l4.held_lines(told)) == ""
    assert l4.unfounded_premise("You've been playing Slay the Spire with Allison almost "
                                "every night.", l4.held_lines(told)) == ""
