"""The run engine: `docs/rules/brain-core.md` sections 1 and 5.

    from brain.turn import RunEngine, Turn

    engine = RunEngine(store=store, gateway=gateway, assembler=assembler,
                       broadcast=hub.broadcast)
    engine.reconcile_boot()
    run_id, admission = await engine.submit(Turn(text="hello", session_id="reachy"))

Layout:

* `states.py`   `RunState`, `TERMINAL`, `Admission`, the priority table
* `turns.py`    `Turn` (a submitted utterance) and `Run` (one live run)
* `gate.py`     the `Gate` protocol and this slice's admit-everything stub
* `clock.py`    `Clock`, the loop's clock, and the manual one the tests drive
* `pacing.py`   task 10 Part D: the `decode_pacing` knobs, `SpeechProgress`
                (the unspoken text buffer) and the burst's sentence cut
* `engine.py`   `RunEngine`: submit, abort, the single emit chokepoint,
                the depth-1 queue, the age cap, the watchdog, the store writes
"""

from __future__ import annotations

from .clock import Clock, LoopClock, ManualClock, TimerHandle
from .engine import (
    COALESCE_MAX_CHARS,
    QUEUE_AGE_CAP_S,
    STALL_TIMEOUT_S,
    WRITER,
    RunEngine,
)
from .gate import AdmitEveryTurn, DropEveryTurn, Gate, GateDecision
from .pacing import (
    PROGRESS,
    PacingConfig,
    SpeechProgress,
    SpeechProgressRegistry,
    cut_at_first_clause,
    cut_at_sentence_end,
)
from .states import (
    DEFAULT_PRIORITY,
    PRIORITY,
    TERMINAL,
    Admission,
    RunState,
    priority_of,
)
from .turns import Run, Turn, new_run_id

__all__ = [
    "COALESCE_MAX_CHARS",
    "DEFAULT_PRIORITY",
    "PRIORITY",
    "PROGRESS",
    "QUEUE_AGE_CAP_S",
    "STALL_TIMEOUT_S",
    "TERMINAL",
    "WRITER",
    "AdmitEveryTurn",
    "Admission",
    "Clock",
    "DropEveryTurn",
    "Gate",
    "GateDecision",
    "LoopClock",
    "ManualClock",
    "PacingConfig",
    "Run",
    "RunEngine",
    "RunState",
    "SpeechProgress",
    "SpeechProgressRegistry",
    "TimerHandle",
    "Turn",
    "cut_at_first_clause",
    "cut_at_sentence_end",
    "new_run_id",
    "priority_of",
]
