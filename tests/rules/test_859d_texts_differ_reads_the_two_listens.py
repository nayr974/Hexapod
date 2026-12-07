"""BRIEF 859d (rider): the turn_marks row's `texts_differ` compares the TWO
LISTENS, not the settled text with the first.

On 12-07 (00:35:21, 00:38:22, 00:42:42 and 00:47:34Z, gx10-1, mode=ro) four
voice rows with `second_pass_rule` `first_pass_brief` read `texts_differ` 0
while their first and second texts differ: the rule kept the first listen, and
`differs` compared that settled text with the first listen, so it was equal by
construction. The writer is the brain's (`gateway_voice.second_pass.transcribe`,
put on the row by `gateway_voice.session` as `MARKS_TEXTS_DIFFER`).
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice import second_pass as sp

RULE = "first_pass_brief"
#: (first listen, second listen) as the four rows carry them.
PAIRS = [
    ("Okay.", "Over?"),
    ("Thanks for the tip.", "And thanks for the tip."),
    ("I yeah.", "Yeah."),
    ("Oh man, these cards.", "these cards."),
]


def _speech(seconds: float) -> bytes:
    return b"\x01\x00" * int(round(seconds * sp.SAMPLE_RATE))


def _answer(text: str):
    def post(url, pcm, key, timeout, model):
        return text
    return post


@pytest.mark.parametrize(("first", "second"), PAIRS, ids=[p[0] for p in PAIRS])
def test_a_brief_turn_whose_listens_differ_reads_texts_differ_true(first, second):
    res = asyncio.run(sp.transcribe(_speech(0.8), first, url="http://x",
                                    post=_answer(second), first_partial_s=0.3,
                                    voiced_s=0.6, first_stands_under_s=2.2))
    assert (res.text, res.rule, res.second_text) == (first, RULE, second)
    assert res.differs is True


def test_two_listens_that_agree_still_read_false():
    res = asyncio.run(sp.transcribe(_speech(0.8), "Okay.", url="http://x",
                                    post=_answer("okay."), first_partial_s=0.3,
                                    voiced_s=0.6, first_stands_under_s=2.2))
    assert res.differs is False
