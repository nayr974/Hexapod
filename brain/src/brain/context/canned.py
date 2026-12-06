"""BRIEF 842: the robot's fixed lines, which the model never wrote.

A canned line is said (or written) by the turn engine when the model could not
answer his turn: `LOST_LINE` for one reply truly lost (brief 534),
`OFFLINE_NOTICE` once when Tier A is known down (the gateway's own state, a
stopped or loading engine), and `OFFLINE_ACK` (written, never spoken) for each
of his turns while that state holds, which the body answers with a glance.

THEY ARE NOT LINES OF THE CONVERSATION. 831's engine-down window wrote 244
`LOST_LINE` replies; 841 found 163 of 304 history lines were lost lines, and at
03:12:25Z on 12-06 the model, its history full of them, wrote "Sorry, I lost
that." as its own reply. The history the model reads leaves every canned line
out (`context/history.py`: the region at ingest, the tail in `tail_lines`), and
keeps the words of his that they answered, so the first real reply reads them.

A leaf module, so both `turn/engine.py` and `context/history.py` read the one
set without either importing the other.
"""

from __future__ import annotations

from typing import Any

#: BRIEF 534: one reply truly lost (two failures, a stall, a tool that ran).
LOST_LINE = "Sorry, I lost that. Could you say it again?"
#: BRIEF 842 (1): spoken once while Tier A is known down, in the robot's words.
OFFLINE_NOTICE = "My thinking is offline for a few minutes, so I can't answer yet."
#: BRIEF 842 (1): the `turns` row of each later turn while the state holds.
#: Never spoken (no delta is emitted for it); the body glances instead.
OFFLINE_ACK = "[glanced at him; my thinking was offline]"

CANNED_LINES: frozenset[str] = frozenset({LOST_LINE, OFFLINE_NOTICE, OFFLINE_ACK})


def is_canned(text: Any) -> bool:
    """True when `text` is one of the engine's fixed lines, as written to a
    `turns` row (whitespace folded). Pure."""
    if not isinstance(text, str) or not text:
        return False
    return " ".join(text.split()) in CANNED_LINES


__all__ = ["CANNED_LINES", "LOST_LINE", "OFFLINE_ACK", "OFFLINE_NOTICE", "is_canned"]
