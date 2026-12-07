"""BRIEF 861 (decision 370; personality 2.2/2.3, the interruptible read).

His answer: a hand on the mouse at the desk is free ("not a useful measure").
His 31 `occupied` labels share one of three things in their descriptions, his
notes and 787's A0 lines: a game controller in hand (13), talking into a
microphone (3), headphones on (the other 15); 22 of his 23 one-person `free`
items have none of them. The gist's `interruptible` line now says so, and
nothing else in the prompt moves.
"""
from __future__ import annotations

from perception import gist


def _interruptible_line() -> str:
    lines = gist.GIST_SYSTEM.splitlines()
    hits = [line for line in lines if line.startswith("interruptible:")]
    assert len(hits) == 1, lines
    return hits[0]


def test_a_hand_on_the_mouse_or_keyboard_is_free():
    line = _interruptible_line().lower()
    assert "mouse" in line and "keyboard" in line
    free_part, _, occupied_part = line.partition(" while ")
    assert "mouse" in free_part and free_part.rstrip(" ,;").endswith("is free"), line


def test_his_three_occupied_cues_are_named_occupied():
    line = _interruptible_line().lower()
    _, _, occupied_part = line.partition(" while ")
    for cue in ("game controller", "headphones", "microphone"):
        assert cue in occupied_part, (cue, line)
    assert occupied_part.rstrip().endswith("is occupied"), line


def test_the_scale_and_the_other_lines_are_unchanged():
    """The number, its direction and the two lines before it are as they were."""
    line = _interruptible_line()
    assert line.startswith("interruptible: a number from 0 to 1, how free the person "
                           "looks to be interrupted right now (1 is free, 0 is deeply "
                           "occupied)")
    assert "\npeople_in_frame: <integer>\n" in gist.GIST_SYSTEM
    assert ("\nactivity: one of idle, desk, eating, talking, moving, resting, unknown\n"
            in gist.GIST_SYSTEM)
