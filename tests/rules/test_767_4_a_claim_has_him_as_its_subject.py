"""BRIEF 767 (4): A CLAIM ABOUT HIM HAS "YOU" AS ITS SUBJECT.

`_ABOUT_HIM_RE` refused non-claims even with no grounds ("I'll keep you
posted.", "You need to hear this.", "Let me tell you something.") and passed
present-tense claims ("You hate the new mic.", "You work nights now.") and a
statement with a tag ("You were testing mics Friday, right?"). Both
directions fail on d49fc9185.
"""

from __future__ import annotations

import pytest
from brain.social import l4


@pytest.mark.parametrize("line", ["I'll keep you posted.", "You need to hear this.",
                                  "Let me tell you something."])
def test_you_as_an_object_or_with_a_modal_claims_nothing(line):
    assert l4.unfounded_premise(line, []) == ""


@pytest.mark.parametrize("line", ["You hate the new mic.", "You work nights now.",
                                  "You were testing mics Friday, right?"])
def test_a_present_claim_or_a_tagged_one_needs_a_ground(line):
    assert l4.unfounded_premise(line, []) == l4.UNSPEAKABLE_PREMISE
