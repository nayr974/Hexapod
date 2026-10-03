"""The run state machine's vocabulary, and the admission outcomes.

`docs/rules/brain-core.md` section 1: "Run states `PENDING, STREAMING, FINAL,
SILENT, ABORTED, ERROR`" (`engine.py:221-227`), "Terminal set `{FINAL, SILENT,
ABORTED, ERROR}`" (`engine.py:230`), both **verbatim**, "the body contract
depends on these names".

Two spellings, one machine. The store's `runs.state` column takes the
uppercase member names (`docs/contracts/store.md`, the `runs` row: "the 6.1
machine: `PENDING`, `STREAMING`, `FINAL`, ..."); the wire takes the lowercase
ones and only the four terminals (`body-protocol-v1.md` section 4.5 and the
schema's `terminal_run_state_value`). `RunState.wire` and `RunState.stored`
are the two, so no string is spelled twice in the engine.
"""

from __future__ import annotations

import enum


class RunState(enum.Enum):
    """`engine.py:221-227`. `PENDING` and `STREAMING` never reach the wire."""

    PENDING = "pending"
    STREAMING = "streaming"
    FINAL = "final"
    SILENT = "silent"
    ABORTED = "aborted"
    ERROR = "error"

    @property
    def wire(self) -> str:
        """The `run_state.state` spelling (contract 4.5)."""
        return self.value

    @property
    def stored(self) -> str:
        """The `runs.state` spelling (`docs/contracts/store.md`)."""
        return self.name

    @property
    def terminal(self) -> bool:
        return self in TERMINAL


#: `engine.py:230`. Only these four are ever broadcast.
TERMINAL = frozenset({RunState.FINAL, RunState.SILENT, RunState.ABORTED, RunState.ERROR})


class Admission(enum.Enum):
    """What `submit` did with a turn (`engine.py:233-239`, contract 3.1).

    `RUN_NOW`, `PREEMPT`, `QUEUED` and `COALESCED` all end in a run id;
    `DROPPED` is the gate's answer and has none; `BUSY` is the priority < 100
    collision, which `chat.send` (priority 100) can never see.
    """

    RUN_NOW = "run_now"
    PREEMPT = "preempt"
    QUEUED = "queued"
    COALESCED = "coalesced"
    DROPPED = "dropped"
    BUSY = "busy"


#: `docs/rules/brain-core.md` section 2, "Admission priorities", verbatim.
PRIORITY = {
    "voice": 100,
    "web": 100,
    "inner_voice": 40,
    "iv_proposal": 40,
    # Declared by task 11 and unused until task 31 Part B.6: the producer is
    # `brain/mind_loop/presence.py`, which turns perception's ledger wakes into
    # `trigger="presence"` turns. Below `voice`/`web` (100) and the inner
    # voice's own proposal (40), above `proactive`/`ritual` (20) -- a wake is
    # the robot noticing someone, and it never outranks a person speaking.
    "presence": 30,
    "proactive": 20,
    "ritual": 20,
    "iv_proposal_deliver": 15,
}
#: TASK 137 E2: the social submitter's trigger, named HERE beside its admission
#: priority rather than in `brain/social/`, so there is one spelling of it and
#: `turn/engine.py` -- which reads it to put `source='social'` on the user row --
#: does not have to import the social package. It is the `proactive` slot the
#: priority table above has reserved since task 11 and that nothing has ever
#: submitted: a grep for `trigger="proactive"` across `brain/` finds only
#: `note_held("proactive")`, a hold COUNTER's label, so no existing producer's rows
#: are relabelled by this.
SOCIAL_TRIGGER = "proactive"
#: What such a turn's `turns.source` reads. **A DELIBERATE DUPLICATE** of
#: `brain/social/rows.py`'s `SOURCE`, held equal by a test, because `social/`
#: imports `turn.states` for the trigger and `turn/` importing `social/` back would
#: be a cycle. One of the two has to carry the word; the test is what keeps them
#: from drifting, the same arrangement the two `row_keys` modules have.
SOCIAL_SOURCE = "social"

#: `engine.py:265`, "Unknown trigger default", verbatim.
DEFAULT_PRIORITY = 20


def priority_of(trigger: str) -> int:
    return PRIORITY.get(trigger, DEFAULT_PRIORITY)
