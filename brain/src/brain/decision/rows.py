"""The `social.decision` row: one per decision, both answers, never any text.

Task 158 step 4. The row is the whole record of what the engine was asked, what
it said, what today's path said, and WHICH OF THE TWO DECIDED. Without the last
of those the rows cannot answer the only question H4 asks -- was consuming this
answer better than not.

**THE ROW CARRIES NO TEXT AND THE BUILDER REFUSES IT.** Not "we are careful
not to pass it": `decision_row` raises on a `state`, `text`, `transcript`,
`utterance` or `reply` key, so the rule is enforced where the row is made
rather than at every call site. `brain.log` carries Ryan's transcripts and the
standing rule is counts and never raw lines; a decision row is read by the
planning session, by the console, and in a results file, and the state it was
asked about is the most private thing on this box. What is kept is its LENGTH,
which is what the `-b` bound needs to be read against anyway.

**`consumed` IS THE JOIN, AND IT IS NOT "the engine answered".** It is true
only when the engine's answer actually changed what happened: the knob was on,
the call returned, AND the top probability cleared that question's floor. A row
with `consumed: false` and a `chosen` beside a `live_answer` is the shadow
reading we would otherwise have had to run a week to collect -- so every call,
consumed or not, is a labelled sample.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .. import row_keys as rk

#: Keys a decision row may never carry, checked by name at the builder. The
#: list is deliberately wider than the one field anybody would pass by
#: accident: `state` is what the client sends, and the other four are what the
#: three consumers each call their own input.
FORBIDDEN_ROW_KEYS: frozenset[str] = frozenset({
    "state", "text", "transcript", "utterance", "reply", "words", "note",
})

DECISION_ROW_KEYS: frozenset[str] = frozenset({
    rk.DECISION_EVENT_KEY, "ts", "kind", "options", "probs", "chosen",
    "live_answer", "consumed", "min_p", "fallback", "fallback_reason",
    "latency_ms", "state_chars", "turn_id", "run_id", rk.DECISION_REGEX_HIT,
})


def decision_row(*, kind: str, options: tuple[str, ...] | list[str],
                 probs: Mapping[str, float] | None,
                 chosen: str | None,
                 live_answer: str | None,
                 consumed: bool,
                 min_p: float,
                 ts: float,
                 fallback: bool = False,
                 fallback_reason: str | None = None,
                 latency_ms: int | None = None,
                 state_chars: int | None = None,
                 turn_id: str | None = None,
                 run_id: str | None = None,
                 regex_hit: bool | None = None,
                 **forbidden: Any) -> dict[str, Any]:
    """Build one row. Raises on any text-bearing key, by name.

    `**forbidden` exists ONLY to catch them: a caller that passes `state=` gets
    a TypeError today and a silent leak never. A bare `**kwargs` that was
    quietly dropped would be worse than no check, because the call site would
    read as though the field were recorded.
    """
    if forbidden:
        bad = sorted(set(forbidden) & FORBIDDEN_ROW_KEYS)
        if bad:
            raise ValueError(
                f"a decision row may not carry {bad}: the row keeps LENGTHS, never "
                "text (Ryan's words are in the store on gx10-1 and nowhere else)")
        raise TypeError(f"decision_row got unexpected keys: {sorted(forbidden)}")

    if consumed and fallback:
        raise ValueError("a row cannot be both consumed and a fallback")
    if consumed and chosen is None:
        raise ValueError("consumed with no chosen option: nothing decided it")
    if fallback and not fallback_reason:
        raise ValueError("a fallback row must name its reason")

    return {
        rk.DECISION_EVENT_KEY: rk.DECISION_EVENT,
        "ts": round(float(ts), 3),
        "kind": str(kind),
        #: The vocabulary travels WITH the row. A later reader cannot otherwise
        #: tell a two-option question from a three-option one whose third option
        #: was never chosen, and the probability floor means different things
        #: against different arities.
        "options": list(options),
        "probs": (None if probs is None
                  else {str(k): round(float(v), 6) for k, v in probs.items()}),
        "chosen": chosen,
        "live_answer": live_answer,
        "consumed": bool(consumed),
        "min_p": round(float(min_p), 4),
        "fallback": bool(fallback),
        "fallback_reason": fallback_reason or None,
        "latency_ms": (None if latency_ms is None else int(latency_ms)),
        "state_chars": (None if state_chars is None else int(state_chars)),
        "turn_id": turn_id,
        "run_id": run_id,
        #: TASK 158 D2: THREE STATES AND NOT TWO. True and False are the phrase
        #: list's verdict on the utterance; None is "not asked" -- every other
        #: kind, and a response row whose utterance could not be read. A False
        #: standing for both would make "the phrase list disagreed with the
        #: engine" and "there was nothing to disagree about" one number.
        rk.DECISION_REGEX_HIT: (None if regex_hit is None else bool(regex_hit)),
    }


def read_decision(row: Mapping[str, Any]) -> dict[str, Any]:
    """Select this row's keys by name. The reader half of the row contract.

    BY NAME and not `dict(row)`: a ledger row carries the store's own columns
    beside the payload, and a reader that took everything would hand a caller
    fields it has no contract for -- and would start passing text the day
    anything upstream added some.
    """
    return {k: row.get(k) for k in sorted(DECISION_ROW_KEYS)}
