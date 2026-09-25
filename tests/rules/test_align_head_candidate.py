"""Task 110 B.1: the candidate `ALIGN_HEAD`, and its token length held.

Results 109 B: a rule placed in the aligned base, 16,000 tokens before the
generation point, bound on 79 of 80 rows — so it is not that nothing before
the filler has force. What loses is the robot's own last LINE, and the
cheapest suspect is the filler header, whose last instruction today is
**"ignore it"**, a few tokens before the user's new line.

The candidate says the two things today's does not — that the lines above are
the robot's own recent speech, and that the conversation continues after the
padding — and ends pointing forward.

**Its token length must not move**, and that is not a style point: the header
sits inside every filler run, so its length is what the filler makes up for.
"""

from __future__ import annotations

import glob

import pytest
from brain.context import align

#: Every real tokenizer on this box, so the assertion is a measurement and not
#: a guess. The Qwen family is Tier A's and Tier B's.
TOKENIZERS = sorted(glob.glob(
    "/home/ryan/.cache/huggingface/hub/models--*Qwen*/snapshots/*/tokenizer.json"))


def _count(path: str, text: str) -> int:
    from tokenizers import Tokenizer

    return len(Tokenizer.from_file(path).encode(text, add_special_tokens=False).ids)


@pytest.mark.skipif(not TOKENIZERS, reason="no Qwen tokenizer on this box")
@pytest.mark.parametrize("path", TOKENIZERS, ids=lambda p: p.split("models--")[1].split("/")[0])
def test_the_candidate_header_holds_its_token_length(path):
    """THE COST ARGUMENT, MEASURED. A header one token longer is one filler
    word fewer, which is free; a header that pushes the run across a block
    boundary is not. Counted under the real tokenizer rather than eyeballed."""
    old = _count(path, align.ALIGN_HEAD)
    new = _count(path, align.ALIGN_HEAD_CONTINUES)
    assert new == old, (
        f"the candidate is {new} tokens against today's {old}; the header sits "
        f"inside every filler run and its length is what the filler makes up for")


def test_the_candidate_says_the_two_things_todays_header_does_not():
    text = align.ALIGN_HEAD_CONTINUES.lower()
    assert "your own recent speech" in text, "the lines above are his robot's own"
    assert "conversation continues" in text, "and it does not end here"


def test_it_does_not_end_by_telling_the_model_to_ignore_something():
    """The suspicion itself. Today's header's LAST instruction is `ignore it`,
    a few tokens before the user's new line."""
    assert align.ALIGN_HEAD.strip().endswith("ignore it.)"), (
        "precondition: this is what makes today's header a suspect")
    assert "ignore" not in align.ALIGN_HEAD_CONTINUES.lower()
    #: and the last clause points FORWARD
    tail = align.ALIGN_HEAD_CONTINUES.strip().rstrip(".)").split(".")[-1].lower()
    assert "continues" in tail


def test_the_knob_defaults_to_today(monkeypatch):
    monkeypatch.delenv(align.ALIGN_HEAD_ENV, raising=False)
    assert align.align_head() == align.ALIGN_HEAD
    monkeypatch.setenv(align.ALIGN_HEAD_ENV, "0")
    assert align.align_head() == align.ALIGN_HEAD


def test_the_knob_selects_the_candidate(monkeypatch):
    monkeypatch.setenv(align.ALIGN_HEAD_ENV, "1")
    assert align.align_head() == align.ALIGN_HEAD_CONTINUES
    assert align.align_filler(4).startswith(align.ALIGN_HEAD_CONTINUES)


def test_the_filler_is_still_deterministic_and_prefix_stable_under_either(monkeypatch):
    """`align_filler(w)` must stay a prefix of `align_filler(w + 1)` — the
    aligner's own invariant, which a header swap must not break."""
    for flag in ("0", "1"):
        monkeypatch.setenv(align.ALIGN_HEAD_ENV, flag)
        assert align.align_filler(7).rstrip("\n") in align.align_filler(8)
        assert align.align_filler(0) == ""
        assert align.align_filler(5) == align.align_filler(5)
