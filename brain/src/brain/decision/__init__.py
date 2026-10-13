"""The decision engine's brain-side half: the client, the questions, the row.

Task 158. `d3-flash` answers a CLOSED question with a probability per option
in one forward pass and generates no text. Results 157 measured it on this
box: twenty identical requests returned twenty BIT-IDENTICAL probability
vectors, 109 ms p50 at 274 input tokens.

**NOTHING HERE DECIDES ANYTHING BY ITSELF.** Every consumer reads a knob that
is OFF in code, a per-question probability floor, and a fall-through to the
path the robot uses today. A failure of any kind -- timeout, 5xx, connect
error, a malformed answer, a knob off -- is the live path, and every one of
them that reached the engine writes a row saying so.
"""

from .client import (
    DECISION_MAX_STATE_CHARS,
    Decision,
    DecisionClient,
    DecisionUnavailable,
    Question,
)
from .rows import DECISION_ROW_KEYS, decision_row

__all__ = [
    "DECISION_MAX_STATE_CHARS",
    "DECISION_ROW_KEYS",
    "Decision",
    "DecisionClient",
    "DecisionUnavailable",
    "Question",
    "decision_row",
]
