"""BRIEF 788 (planning's addition): 746's `head_kept` rule is not for a
stutter.

Live 17:52:01Z: the first pass "I'd remove that I'd remove that robot."
against the second listen "I'd remove that robot.". The second is the
first's tail, so the head "I'd remove that" was kept -- but that head is
the second listen's own opening words again: the streaming pass repeated
itself, it did not clip a first word. When the kept head's words
(`readings.bare_words`, the whole head, one word or more) equal the leading
words of the second listen, the second stands and the row names
`second_listen`.
"""

from __future__ import annotations

from brain.gateway_voice import second_pass as sp


def test_the_live_stutter_gives_the_second_listen():
    assert sp.settle("I'd remove that I'd remove that robot.", "I'd remove that robot.") == (
        "I'd remove that robot.", sp.RULE_SECOND_LISTEN)


def test_746s_head_the_second_lacks_is_still_kept():
    assert sp.settle("I could put it in your servos.", "Put it in your servos.") == (
        "I could put it in your servos.", sp.RULE_HEAD_KEPT)


def test_a_one_word_repeat_gives_the_second_by_the_same_guard():
    assert sp.settle("No no I said sleepy", "No I said sleepy") == (
        "No I said sleepy", sp.RULE_SECOND_LISTEN)
