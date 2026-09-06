"""The volatile tail: live blocks, the empty slots, and the 500-token budget.

`docs/rules/brain-core.md` section 8:

* live block order ``## Now`` -> ``## Room model (live)`` -> ``## Self
  (live)``; this slice renders ``Now`` only, and the rule's reason for its
  position is carried: "Authoritative wall clock first, so it anchors
  everything below it";
* ``## Now`` format: "weekday, date, 12-hour time, tz label, minute
  granularity" (`self_block.py:86-102`);
* dynamic prefix order: prelude (first turn) -> live -> recall, then the
  user message.

REWRITE-PLAN 6.1 sizes that whole tail: "volatile tail at or under 500
tokens, and the tail's contents (room, self, recall, clock, user text)
sized to that".
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_TZ = "America/Vancouver"
TAIL_BUDGET_TOKENS = 500

# bench/03/loadgen.py, "TOKEN APPROXIMATION": words = tokens * 0.75. The same
# ratio the task 03 runs sized their prompts by, so a tail budgeted here and a
# tail budgeted there mean the same thing.
WORDS_PER_TOKEN = 0.75

TokenCounter = Callable[[str], int]


def approx_tokens(text: str) -> int:
    """Tokens by word budget, the task 03 convention. No tokenizer, no
    dependency; the real count comes from the gateway's `usage`."""
    return int(round(len(text.split()) / WORDS_PER_TOKEN))


def render_now(now: float, tz: str = DEFAULT_TZ) -> str:
    """The ``## Now`` block: weekday, date, 12-hour time, tz label, minutes."""
    try:
        dt = datetime.fromtimestamp(now, ZoneInfo(tz))
    except Exception:  # noqa: BLE001 - a bad tz name must not cost the turn
        dt = datetime.fromtimestamp(now)
    try:
        stamp = dt.strftime("%A, %B %-d, %Y · %-I:%M %p %Z")
    except ValueError:  # a platform without the '-' flag
        stamp = dt.strftime("%A, %B %d, %Y · %I:%M %p %Z")
    return "## Now\n" + stamp.strip()


@dataclasses.dataclass
class TailBlock:
    """One slot of the volatile tail. Present even when empty, so the order
    is visible and a later slice fills it without moving anything."""

    name: str
    text: str = ""
    protected: bool = False  # trimmed only after every unprotected slot is gone


def fit_tail(blocks: Sequence[TailBlock], *, budget: int = TAIL_BUDGET_TOKENS,
             count_tokens: TokenCounter = approx_tokens) -> tuple[list[TailBlock], int, list[str]]:
    """Cut the tail to `budget` tokens, oldest content first.

    Task 08 Part D.3: "the volatile tail is capped at 500 tokens and
    truncated from the oldest content if exceeded". Oldest is first in the
    assembly order, so the trimming walks front to back: the prelude, then
    recall.

    Two slots are `protected` and are only reached once the unprotected
    ones are gone, and then in reverse: the user's own words first, because
    a long user turn is what overflows in practice, and the clock last of
    all, because the rule's reason for putting it at the head of the live
    blocks is that it "anchors everything below it" (`self_block.py:155-156`,
    rules section 8).

    Returns the fitted blocks, their token count, and the names that lost
    content.
    """
    kept = [dataclasses.replace(b) for b in blocks]
    counts = [count_tokens(b.text) if b.text else 0 for b in kept]
    over = sum(counts) - budget
    truncated: list[str] = []
    order = ([i for i, b in enumerate(kept) if not b.protected]
             + [i for i, b in enumerate(kept) if b.protected][::-1])
    for i in order:
        if over <= 0:
            break
        block = kept[i]
        if not block.text:
            continue
        keep_tokens = max(0, counts[i] - over)
        if keep_tokens == 0 and not block.protected:
            over -= counts[i]
            block.text = ""
            truncated.append(block.name)
            continue
        words = block.text.split()
        # One word is 1/0.75 tokens under the approximation and about that
        # under a BPE tokenizer, so dropping words converges from above; the
        # count is re-read rather than assumed.
        while words and count_tokens(" ".join(words) + "\u2026") > keep_tokens:
            words.pop()
        block.text = (" ".join(words) + "\u2026") if words else ""
        over -= counts[i] - count_tokens(block.text)
        truncated.append(block.name)
    return kept, sum(count_tokens(b.text) for b in kept if b.text), truncated


def render_tail(blocks: Sequence[TailBlock]) -> str:
    """The fitted tail as one user-message body; empty slots contribute
    nothing to the text but stay in the list."""
    return "\n\n".join(b.text.strip() for b in blocks if b.text.strip())
