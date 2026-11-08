"""405: the filler lands on 32 under any tokenizer.

Brief `docs/tasks/405-the-filler-lands-on-32-under-any-tokenizer.md`. Serves
`docs/rules/turn-latency-invariants.md` invariants 1 to 3 and 14.

THE MEASURED CAUSE (gx10-1, 2026-11-08, the live Gemma 4 engine's `/tokenize`
on 127.0.0.1:18300, bench bodies only): every one of the 63 `ALIGN_WORDS`
costs exactly one token in every position, on three different bases; a
space-separated letter costs one, a space-separated digit TWO; `ALIGN_HEAD`
costs 33; and the filler's closing newline costs one more. So the tokenizer
did not merge the filler. The search failed on its own arithmetic: when
`base + 33 + 1` sits exactly on a boundary (residues 29 and 30 of 32), the
first estimate ignores the closing newline and overshoots by one, the target
moves 31 tokens up, and the per-word estimate `(count - base) / words` carries
the 33-token header, so it reads 35 tokens a word at one word and the steps
come out 1, 2, 3, 4, 5, 5, 4, 3, 2: ten counts, two short. That reproduces
all three live failure lines to the token (14846 -> 14910, 23454 -> 23518,
24125 -> 24191). 395's fixture left the newline free, which is why it passed.
"""
from __future__ import annotations

import logging

import pytest
from brain.context import align
from brain.context.align import (
    ALIGN_HEAD,
    ALIGN_WORDS,
    MAX_ALIGN_ITERS,
    AlignmentError,
    PrefixAligner,
)

GEMMA_ID = "gemma-4-26b-a4b-nvfp4"


@pytest.fixture(autouse=True)
def _fresh_book():
    reset = getattr(align, "reset_filler_book", lambda: None)
    reset()
    yield
    reset()


class Gemma:
    """A tokenizer double shaped on the live counts above.

    The base is ``"x " * c0`` and counts one token a word. Past `ALIGN_HEAD`:
    the header 33, each unit by `unit_cost`, the closing newline 1. A counter
    with `tokenizer_id` set is what `tier_a_counter` builds; one without is a
    stub, and stubs never trigger the measurement.
    """

    def __init__(self, *, tokenizer_id: str | None = None, pair_merge: bool = False,
                 one_token_words: frozenset[str] | None = None) -> None:
        self.calls = 0
        self.measure_calls = 0
        self.pair_merge = pair_merge
        self.one_token_words = one_token_words
        if tokenizer_id is not None:
            self.tokenizer_id = tokenizer_id

    def unit_cost(self, units: list[str]) -> int:
        # A single letter or digit is a unit of its own (the fallbacks), even
        # where it is also a filler word ("a"): one token, or two for a digit.
        words = [u for u in units if len(u) > 1]
        other = [u for u in units if u not in words]
        cost = sum(2 if u.isdigit() else 1 for u in other)
        if self.pair_merge:
            # Every pair of adjacent filler words is ONE token.
            return cost + (len(words) + 1) // 2
        if self.one_token_words is not None:
            return cost + sum(1 if w in self.one_token_words else 2 for w in words)
        return cost + len(words)

    def __call__(self, text: str) -> int:
        self.calls += 1
        at = text.find(ALIGN_HEAD)
        if at < 0:
            return len(text.split())
        if at == 0:
            self.measure_calls += 1
        tail = text[at + len(ALIGN_HEAD):]
        units = tail.split()
        return (len(text[:at].split()) + 33 + self.unit_cost(units)
                + (1 if units and tail.endswith("\n") else 0))


def _base(c0: int) -> str:
    return "x " * c0


# ------------------------------------------------------ the live failures, land


@pytest.mark.parametrize("c0, minimum", [
    (14846, 0),        # 04:29:12,890 the boot seal on 232f597d
    (23454, 23424),    # 04:24:59 / 04:29:08 the reseal
    (24125, 24064),    # 03:48:41 the reseal on c64397ac
])
def test_the_three_live_failures_land_on_32(c0, minimum):
    count = Gemma()
    out = PrefixAligner(count, block=32).align(_base(c0), minimum=minimum)
    assert out.tokens_after % 32 == 0 and out.tokens_after >= minimum
    assert out.tokens_after == count(out.text)
    #: and quickly: the base, the header, and at most three filler counts
    assert count.calls - 1 <= 5


def test_every_residue_of_a_32_block_lands_under_the_gemma_shape():
    for r in range(32):
        c0 = 32 * 500 + r
        count = Gemma()
        out = PrefixAligner(count, block=32).align(_base(c0))
        assert out.tokens_after % 32 == 0, r
        assert out.tokens_after - c0 <= 33 + 1 + 32 + 32, r   # at most the header's two blocks


def test_the_measured_gemma_tokenizer_lands_on_its_first_filler_count():
    """Measured, the closing newline is in the first estimate, so every
    residue lands on ONE filler count -- the base, the header, the filler --
    and never retargets (live on gx10-1 before this: 31 of 31 retargeted)."""
    count = Gemma(tokenizer_id=GEMMA_ID)
    PrefixAligner(count, block=32).align(_base(14846))            # measures
    assert align.alignment_health()["filler"]["source"] == "words"
    for r in range(1, 32):
        before = count.calls
        out = PrefixAligner(count, block=32).align(_base(32 * 500 + r))
        assert out.tokens_after % 32 == 0
        assert count.calls - before == 3, r
    assert align.alignment_health()["search"]["retargets"] == 0


# ------------------------------------------------- a tokenizer that merges pairs


def test_a_double_merging_every_pair_of_filler_words_lands_within_the_budget():
    count = Gemma(tokenizer_id="merges-pairs", pair_merge=True)
    for c0, minimum in ((14846, 0), (23454, 23424), (16000 + 7, 0)):
        before = count.calls
        out = PrefixAligner(count, block=32).align(_base(c0), minimum=minimum)
        searched = count.calls - before - count.measure_calls * (before == 0)
        assert out.tokens_after % 32 == 0 and out.tokens_after >= minimum
        assert searched <= MAX_ALIGN_ITERS + 2
    filler = align.alignment_health()["filler"]
    assert filler["source"] == "letters"
    assert set(out.text.split(ALIGN_HEAD)[1].split()) <= set("abcdefghijklmnopqrstuvwxyz")


def test_fewer_than_eight_one_token_words_falls_back_to_letters():
    count = Gemma(tokenizer_id="three-cheap-words",
                  one_token_words=frozenset({"the", "of", "and"}))
    out = PrefixAligner(count, block=32).align(_base(14846))
    assert out.tokens_after % 32 == 0
    assert align.alignment_health()["filler"]["source"] == "letters"


# ------------------------------------------- one per word: no regression in calls


class OnePerWord:
    """`len(text.split())`: the header is 26 words, the newline free -- the
    shape every test before 405 used."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, text: str) -> int:
        self.calls += 1
        return len(text.split())


#: Counter calls per residue BEFORE 405 (`a.calls` + 1), read off 232f597d.
BEFORE_32 = [1, 4, 4, 4, 3, 3] + [7] * 19 + [6, 6, 6, 5, 5, 5, 5]
BEFORE_1600 = {0: 1, 50: 5, 600: 5, 1150: 5, 1200: 6, 1450: 6, 1500: 7, 1550: 7}


def test_a_one_per_word_double_lands_in_no_more_calls_than_before():
    after_32 = []
    for r in range(32):
        count = OnePerWord()
        out = PrefixAligner(count, block=32).align(_base(32 * 20 + r))
        assert out.tokens_after % 32 == 0
        after_32.append(count.calls)
    assert all(a <= b for a, b in zip(after_32, BEFORE_32, strict=True)), (after_32, BEFORE_32)
    #: pinned: the base, the header, and one or two filler counts -- never more
    assert after_32 == [1, 4, 4, 4, 3, 3] + [4] * 26, after_32
    for r, before in BEFORE_1600.items():
        count = OnePerWord()
        out = PrefixAligner(count, block=1600).align(_base(1600 * 20 + r))
        assert out.tokens_after % 1600 == 0
        assert count.calls <= before, (r, count.calls, before)
        assert count.calls <= 4, (r, count.calls)


# ---------------------------------------------- the measurement: once per boot


def test_the_measurement_runs_once_per_boot_and_not_per_seal(caplog):
    caplog.set_level(logging.INFO, logger="brain.context.align")
    count = Gemma(tokenizer_id=GEMMA_ID)
    for c0 in (14846, 15379, 21005, 23454, 24125, 16799):
        # a new aligner per seal, exactly as `seal_history` builds one
        PrefixAligner(count, block=32).align(_base(c0))
    lines = [r.getMessage() for r in caplog.records
             if r.getMessage().startswith("prefix filler: measured")]
    assert len(lines) == 1, lines
    assert "63 of 63" in lines[0] and GEMMA_ID in lines[0]
    #: the header alone, then the cycle and its wrap
    assert count.measure_calls == 1 + len(ALIGN_WORDS) + 1
    assert align.alignment_health()["filler"]["closing"] == 1
    assert align.alignment_health()["filler"]["measurements"] == 1
    #: a new model name is a new tokenizer, measured again
    PrefixAligner(Gemma(tokenizer_id="another-model"), block=32).align(_base(14846))
    assert align.alignment_health()["filler"]["measurements"] == 2


def test_a_stub_without_a_tokenizer_id_is_never_measured():
    count = OnePerWord()
    PrefixAligner(count, block=32).align(_base(14846))
    assert align.alignment_health()["filler"]["measurements"] == 0


def test_the_live_counter_names_its_tokenizer():
    from brain.context.tokenizer import tier_a_counter
    counter = tier_a_counter("http://127.0.0.1:9", GEMMA_ID)
    assert counter.tokenizer_id == GEMMA_ID


# ------------------------------------------------ the failure keeps its counts


def test_the_failure_message_still_names_its_counts():
    def odd(text: str) -> int:                 # never a multiple of 32
        return 2 * len(text.split()) + 1
    with pytest.raises(AlignmentError) as raised:
        PrefixAligner(odd, block=32).align(_base(100))
    message = str(raised.value)
    assert "token counts did not reach a multiple of 32 at or above 0" in message
    assert "started at 201" in message and "last count" in message
    assert "estimate step(s)" in message and "walk step(s)" in message
    search = align.alignment_health()["search"]
    assert search["failures"] == 1


def test_health_counts_the_search():
    PrefixAligner(Gemma(), block=32).align(_base(14846))
    PrefixAligner(Gemma(), block=32).align(_base(32 * 400))
    search = align.alignment_health()["search"]
    assert search["aligns"] == 2 and search["already_aligned"] == 1
    assert search["landed"] == 1 and search["failures"] == 0
    assert search["last"]["base"] == 14846 and search["last"]["count"] % 32 == 0


def test_the_budget_is_the_estimates_and_a_walk_bounded_by_the_block():
    assert MAX_ALIGN_ITERS == align.ALIGN_ESTIMATE_ITERS + align.ALIGN_WALK_MAX
    assert align.ALIGN_WALK_MAX >= 32
