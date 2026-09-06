"""Padding the stable prefix to a whole attention block.

REWRITE-PLAN 6.1: "The hybrid model caches in 1,600-token blocks, so the
stable prefix must end on a block boundary and the volatile tail must be as
short as the rules allow." Task 03 measured the lever: 13,630 -> 14,400
tokens of prefix moved `cached_tokens` p50 from 11,200 to 12,800
(`docs/results/03-layout-and-prefix-levers.md`, Part B).

The count comes from Tier A's own tokenizer, once at startup, exactly as
`bench/03/loadgen.py:align_prefix` counted it: POST {root}/tokenize -- on the
root app, not under /v1 -- with the **messages** form, `add_generation_prompt`
false, `add_special_tokens` false, and the same
`chat_template_kwargs.enable_thinking = false` the interactive turn sends.
`bench/03/logs/preconditions.md`: "the two forms count different things ...
Whichever form the load generator uses to build the request is the form it
must use to count, or the padding will be off by the template."
"""

from __future__ import annotations

import dataclasses
import logging
import math

from .blocks import WORDS_PER_TOKEN, TokenCounter

BLOCK_TOKENS = 1600
MAX_ALIGN_ITERS = 10

_LOG = logging.getLogger(__name__)

ALIGN_HEAD = ("\n\n## Block alignment filler\n\n(Padding only, so the stable prefix above ends "
              "on a whole attention block. It carries no instruction and no content; ignore it.)\n")

# Short, common words, one BPE token each, so the count moves in steps of one
# and an exact multiple is reachable. Taken from bench/03/loadgen.py's
# ALIGN_WORDS; the order here is a fixed cycle rather than that script's
# seeded draw, which is deterministic on any machine without carrying an RNG.
ALIGN_WORDS = (
    "the of and to in a is it that for on with as at by from or an be this are was not but they "
    "will can has had one all you we she its their there when what which who how why then than "
    "into over about after before under while some more most other such only own same few both each"
).split()


def align_filler(words: int) -> str:
    """`words` filler words under a labelled header. Deterministic: identical
    text for the same count on every run, process and machine, and
    ``align_filler(w)`` is a prefix of ``align_filler(w + 1)``."""
    if words <= 0:
        return ""
    return ALIGN_HEAD + " ".join(ALIGN_WORDS[i % len(ALIGN_WORDS)] for i in range(words)) + "\n"


@dataclasses.dataclass(frozen=True)
class AlignedPrefix:
    """The result of one startup alignment."""

    text: str
    tokens_before: int
    tokens_after: int
    filler_words: int
    calls: int
    note: str

    @property
    def padding_tokens(self) -> int:
        return self.tokens_after - self.tokens_before


class AlignmentError(RuntimeError):
    """The prefix could not be aligned. A run that says "aligned" and is not
    would be mislabelled (loadgen returns 3 here and refuses to run)."""


class PrefixAligner:
    """Pads a stable prefix until `count_tokens` reports a multiple of `block`.

    `count_tokens` is injected: `tokenizer.tier_a_counter()` in the process,
    a word-budget stub in the tests.
    """

    def __init__(self, count_tokens: TokenCounter, *, block: int = BLOCK_TOKENS,
                 max_iters: int = MAX_ALIGN_ITERS, logger: logging.Logger | None = None) -> None:
        self.count_tokens = count_tokens
        self.block = block
        self.max_iters = max_iters
        self.log = logger or _LOG

    def align(self, prefix: str) -> AlignedPrefix:
        n, c0 = self.block, self.count_tokens(prefix)
        if c0 % n == 0:
            note = f"already a multiple of {n}; no filler added"
            self.log.info("prefix alignment: %d tokens, %s", c0, note)
            return AlignedPrefix(prefix, c0, c0, 0, 1, note)
        # One filler word is one token, so this converges in a couple of
        # calls; the ratio is re-measured each time anyway, and an overshoot
        # simply moves the target to the next multiple.
        per_word = 1.0 / WORDS_PER_TOKEN
        words = max(1, int(round(((-c0) % n) * WORDS_PER_TOKEN)))
        text, count, used = prefix, c0, 0
        while used < self.max_iters:
            used += 1
            text = prefix + align_filler(words)
            count = self.count_tokens(text)
            if count % n == 0:
                break
            if count > c0:
                per_word = max(0.25, (count - c0) / float(words))
            target = max(n * (c0 // n + 1), n * math.ceil(count / n))
            step = int(round((target - count) / per_word))
            words = max(1, words + (step if step else (1 if target > count else -1)))
        if count % n != 0:
            raise AlignmentError(
                f"{self.max_iters} token counts did not reach a multiple of {n} "
                f"(started at {c0}, last count {count})")
        note = f"{c0} -> {count} tokens, {words} filler words, {used + 1} token counts"
        self.log.info("prefix alignment: %s", note)
        return AlignedPrefix(text, c0, count, words, used + 1, note)
