"""A lone close tag discards what it closed that was not yet said (planning, after 636430a5).

At a `</think>` with no opener, everything before it that has NOT been released
is reasoning by the model's own mark and is discarded; what was released stays
spoken (it cannot be recalled), and what follows the tag is speech. By the
prefix rule the release point is the decision point, so the discarded text is
the same at every chunking.

WHAT IT MEANS IN PRACTICE. Within one pass, once a head is released nothing
after it is ever held again: `_plain` returns each later piece on arrival
(the suspect tail ends at its release; a partial tag held in `_carry` is the
tag itself). So for a released head the discard is EMPTY at every size: the
task-26 text voices "48273." (released at its first character, a digit) and
then the answer; "So ..." held to its sentence end, then released, is spoken
whole. The one place unreleased text sat before a lone tag while something
had been spoken is a pass the engine asked for itself (`new_pass`, 670): its
head is held afresh, and the old rule ("discard only if nothing was spoken
yet") let that held reasoning through after the tag. It is discarded now.
"""

from __future__ import annotations

import pytest
from brain.turn.think_filter import FORM_CLOSE_ONLY, ThinkFilter

SIZES = (1, 3, 7, None)

#: Task 26's DeepSeek leak, verbatim (tests/rules/test_decode_pacing.py).
TASK_26 = "48273.</think>The calibration constant is 48273."
#: A head held (a starter, "So") to its sentence's end, then released, then the tag.
HELD_THEN_RELEASED = "So the answer is yes, and it is sunny today. </think>Done."
#: A head still held when the tag arrives (an obligation head under 12 words).
HELD_AT_THE_TAG = "I need to plan the answer.</think>It is sunny."


def _feed(f: ThinkFilter, text: str, size: int | None) -> list[str]:
    step = size or max(1, len(text))
    out: list[str] = []
    for i in range(0, len(text), step):
        out += f.feed_pieces(text[i:i + step])
    return out


def voiced(text: str, size: int | None) -> tuple[str, ThinkFilter]:
    f = ThinkFilter(listener="Ryan")
    out = _feed(f, text, size)
    return "".join(out + f.flush_pieces()), f


@pytest.mark.parametrize("size", SIZES)
def test_task_26_voices_its_released_head_then_the_answer_and_discards_nothing(size):
    said, f = voiced(TASK_26, size)
    assert said == "48273.The calibration constant is 48273."
    assert FORM_CLOSE_ONLY in f.forms
    assert f.thinking_text == "", "released on arrival: nothing was left to discard"


@pytest.mark.parametrize("size", SIZES)
def test_a_held_then_released_head_is_spoken_and_the_discard_is_empty(size):
    said, f = voiced(HELD_THEN_RELEASED, size)
    assert said == "So the answer is yes, and it is sunny today. Done."
    assert f.thinking_text == ""


@pytest.mark.parametrize("size", SIZES)
def test_a_head_still_held_at_the_tag_is_discarded(size):
    said, f = voiced(HELD_AT_THE_TAG, size)
    assert said == "It is sunny."
    assert f.thinking_text == "I need to plan the answer."


@pytest.mark.parametrize("size", SIZES)
def test_after_a_spoken_pass_a_new_pass_held_head_is_discarded_at_the_tag(size):
    f = ThinkFilter(listener="Ryan")
    first = _feed(f, "Sure.", size) + f.release_head()
    f.new_pass()
    rest = _feed(f, HELD_AT_THE_TAG, size) + f.flush_pieces()
    assert "".join(first) == "Sure."
    assert "".join(rest) == "It is sunny."
    assert f.pass_thinking == "I need to plan the answer."
