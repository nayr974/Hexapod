"""The admission gate, as an interface with a stub behind it.

Task 08 is explicit: "no gates beyond admitting every turn" (brief, opening),
and "This slice admits every turn, so the gate-dropped shape is implemented
and covered by a test with the gate stubbed to drop" (Part C).

So the three gates of `docs/rules/brain-core.md` section 3 -- voice-presence,
rest name-gate, floor -- are one `Gate` protocol here, `AdmitEveryTurn` is the
only implementation, and the engine's gate-dropped path is real: a
`user_message_ack` with `run_id: null`, no run, nothing persisted, no terminal
(`engine.py:239`, "no run, nothing persisted"; contract 4.1 and invariant 1).

The gates' own rule, when they arrive, is `engine.py:480-482`: "every gate
fails OPEN (respond) on any exception", because "going mute on a camera or
daemon hiccup is a worse failure than answering an empty room". `decide`
here is therefore allowed to raise: `RunEngine` catches and admits.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Protocol

from .turns import Turn


@dataclasses.dataclass(frozen=True)
class GateDecision:
    """Admit or drop, and which gate said so.

    `which` lands in the `runs.gate` column, "which of the three gates decided,
    and how" (`docs/contracts/store.md`). `admit=True` carries the name of the
    gate stack that passed it.

    `frames` are the body frames the decision itself earned, independent of
    any run: task 11 Part B's rest gate pushes a `rest` frame on a stir drop
    ("the body eases up, eyes ember", `engine.py:756-759`) and on the early
    wake, "so the awake frame precedes any speech" (`engine.py:765-768`).
    The engine emits them through `_emit_raw`, after the ack; the stub gates
    here return none, so the gate-dropped shape is still a single frame.
    """

    admit: bool
    which: str = "admit-all"
    reason: str = ""
    frames: tuple[dict[str, Any], ...] = ()
    #: TASK 228: does this DROP store the utterance as `turns.source =
    #: 'overheard'`? Only the addressing gate sets it and only on an enforced
    #: drop (`gates._apply`).
    #:
    #: **IT IS NEW BEHAVIOUR AND NOT A RE-POINTING.** `RunEngine.overheard`
    #: has existed since task 45 with ONE caller -- the body websocket's
    #: `chat.overheard` (`body/server.py:594-607`) -- whose only senders are
    #: `bench/08`, and a gate drop has always written a `turn_dropped` ledger
    #: row and NO `turns` row at all (`engine.py:775-787`). So `overheard` is a
    #: row the robot has never written in anger: 0 rows in the census week,
    #: and the 16 all-time are the bench's (results 228's census part).
    #: A reader comparing step 6's count against "the week before" is
    #: comparing against a structural zero, which is why the brief's
    #: comparison is the gates' own would-drop counts instead.
    overhear: bool = False

    @classmethod
    def admitted(cls, which: str = "admit-all") -> GateDecision:
        return cls(True, which)

    @classmethod
    def dropped(cls, which: str, reason: str = "") -> GateDecision:
        return cls(False, which, reason)


#: The `runs.gate` marker for a turn that waited in the queue slot before it
#: ran. Task 11 Part F found the bug this fixes: `_promote_locked` used to
#: start the promoted run with `GateDecision.admitted("queued")`, which
#: OVERWROTE the gates' own trace on `runs.gate` -- three of arm 1's ten turns
#: and one of arm 2's read a bare `queued`, and Part B's "each gate records
#: its decision on the `runs` row" was true of every turn except one that
#: arrived while a reply was running. The trace is a space-joined list of
#: `name:verdict` tokens (`gates.GateStack._early_wake`), not JSON, so the
#: queue state is one more token on the end of it and needs no migration:
#: `rest:awake floor:solo addressing:open admission:queued`. `gate LIKE
#: '%admission:queued%'` is the query for "this turn waited". 643: the trace
#: has no `presence:` token any more (the presence gate is the addressing
#: decision's input), so a `gate LIKE 'presence:%'` query matches only rows
#: written before it; an empty room's refusal is `addressing:nobody-visible`
#: and the room's word for every voice turn is the gate row's
#: `detail.addressing.room`.
QUEUED_MARKER = "admission:queued"


def mark_queued(decision: GateDecision | None) -> GateDecision:
    """The gates' decision for a queued turn, marked as having waited.

    `None` -- a slot filled before this field existed, or a caller with no
    decision to hand on -- keeps the old bare marker rather than inventing a
    trace, so the column always says at least that the turn was queued.
    """
    if decision is None:
        return GateDecision.admitted(QUEUED_MARKER)
    which = f"{decision.which} {QUEUED_MARKER}".strip() if decision.which else QUEUED_MARKER
    # `frames` are not carried: they were emitted when the turn was admitted,
    # at `submit`, and a promoted run must not re-push a stir.
    return GateDecision(True, which, decision.reason)


class Gate(Protocol):
    """One decision per submitted turn."""

    def decide(self, turn: Turn) -> GateDecision: ...


class AdmitEveryTurn:
    """The slice-1 gate: every turn is admitted, and the seam is real."""

    def decide(self, turn: Turn) -> GateDecision:
        return GateDecision.admitted()


class DropEveryTurn:
    """The gate-dropped shape's test double, kept beside the real one.

    `tests/rules/test_run_engine.py` uses it for the null-run ack; nothing in
    the running brain constructs it.
    """

    def __init__(self, which: str = "test-gate", reason: str = "dropped") -> None:
        self.which = which
        self.reason = reason

    def decide(self, turn: Turn) -> GateDecision:
        return GateDecision.dropped(self.which, self.reason)
