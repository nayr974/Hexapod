"""What a submitted turn is, and what a run is while it lives.

`Turn` is the engine's inbound record: everything `chat.send` carries
(`docs/contracts/body-protocol-v1.md` 3.1) plus the trigger and priority the
admission rules need. `Run` is the mutable per-run state the engine owns
between `submit` and the single terminal frame.
"""

from __future__ import annotations

import dataclasses
import secrets

from .states import RunState, priority_of

#: `engine.py:330-331` and the schema's `run_id` pattern: "r" + 12 lower hex.
RUN_ID_HEX = 12


def new_run_id() -> str:
    return "r" + secrets.token_hex(RUN_ID_HEX // 2)


@dataclasses.dataclass
class Turn:
    """One submitted utterance, before it has a run."""

    text: str = ""
    session_id: str = "reachy"
    speaker: str | None = None
    speaker_epoch: str | None = None
    client_msg_id: str | None = None
    system_context: str | None = None
    supersedes_run_id: str | None = None
    trigger: str = "voice"
    via: str | None = "voice"
    #: Set by the engine when the turn lands in the depth-1 queue slot; the
    #: 30 s age cap is measured from here (`engine.py:741`, `1521`).
    enqueued_at: float = 0.0

    @property
    def priority(self) -> int:
        return priority_of(self.trigger)


@dataclasses.dataclass
class Run:
    """One admitted turn on its way to exactly one terminal frame."""

    run_id: str
    session_id: str
    turn: Turn
    #: The session generation this run was admitted under. `abort` bumps the
    #: session's, which is what makes the emit chokepoint's guard work
    #: (`engine.py:1283-1291`, `1374`).
    generation: int
    started_at: float
    state: RunState = RunState.PENDING
    #: `assistant_delta.seq`: starts at 0 per run, +1 per delta (invariant 3).
    seq: int = 0
    text: str = ""
    #: Set once, by `_finalize`, and the reason a second terminal is impossible.
    finalized: bool = False
    reason: str = ""
    ttft_ms: int | None = None
    total_ms: int | None = None
    prompt_tokens: int | None = None
    cached_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None
    #: The store row's `turn_seq` for this run's user turn, echoed as
    #: `user_message.seq` (contract 4.2).
    user_seq: int | None = None
    gate: str = ""

    @property
    def priority(self) -> int:
        return self.turn.priority
