"""The run engine: `docs/rules/brain-core.md` sections 1 and 5.

    from brain.turn import RunEngine, Turn

    engine = RunEngine(store=store, gateway=gateway, assembler=assembler,
                       broadcast=hub.broadcast)
    engine.reconcile_boot()
    run_id, admission = await engine.submit(Turn(text="hello", session_id="reachy"))

Layout:

* `states.py`   `RunState`, `TERMINAL`, `Admission`, the priority table
* `turns.py`    `Turn` (a submitted utterance) and `Run` (one live run)
* `gate.py`     the `Gate` protocol and slice 1's admit-everything stub
* `gates.py`    task 11 Part B: the three real gates in order (voice
                presence, rest name-gate, floor), the rest scalar and its
                hysteresis, the floor tracker, and the `STAY_SILENT`
                head-hold classifier behind structural silence
* `clock.py`    `Clock`, the loop's clock, and the manual one the tests drive
* `heard.py`    task 30 Part B.3's follow-up: what the microphone heard
                nearest an abort and whether the robot was audible, in a
                process-wide registry the voice gateway writes and the abort
                record reads
* `pacing.py`   task 10 Part D: the `decode_pacing` knobs, `SpeechProgress`
                (the unspoken text buffer) and the burst's sentence cut
* `engine.py`   `RunEngine`: submit, abort, the single emit chokepoint,
                the depth-1 queue, the age cap, the watchdog, the store
                writes, and (task 12 Part B) the engine-driven tool loop
                around all three streaming shapes. The registry itself is
                `brain.tools`.
"""

from __future__ import annotations

from .clock import Clock, LoopClock, ManualClock, TimerHandle
from .engine import (
    COALESCE_MAX_CHARS,
    DEFAULT_THINKING,
    DEFAULT_THINKING_BUDGET,
    MAX_TOOL_ITERATIONS,
    QUEUE_AGE_CAP_S,
    STALL_TIMEOUT_S,
    WRITER,
    RunEngine,
)
from .gate import QUEUED_MARKER, AdmitEveryTurn, DropEveryTurn, Gate, GateDecision, mark_queued
from .gates import (
    FLOOR_CLASSIFY_DEADLINE_S,
    FLOOR_MARGIN_HI,
    HEAD_HOLD_MAX_CHARS,
    HYST_BAND,
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    SILENT_SENTINEL,
    GateConfig,
    GateStack,
    RestScalar,
    SilenceHold,
)
from .heard import HEARD, Heard, HeardRegistry, Listening, Speaking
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
    "DEFAULT_THINKING",
    "DEFAULT_THINKING_BUDGET",
    "HEARD",
    "DEFAULT_PRIORITY",
    "FLOOR_CLASSIFY_DEADLINE_S",
    "FLOOR_MARGIN_HI",
    "HEAD_HOLD_MAX_CHARS",
    "MAX_TOOL_ITERATIONS",
    "HYST_BAND",
    "MODE_ENFORCE",
    "MODE_OFF",
    "MODE_SHADOW",
    "PRIORITY",
    "PROGRESS",
    "QUEUED_MARKER",
    "QUEUE_AGE_CAP_S",
    "STALL_TIMEOUT_S",
    "TERMINAL",
    "WRITER",
    "AdmitEveryTurn",
    "Admission",
    "Clock",
    "DropEveryTurn",
    "Gate",
    "GateConfig",
    "GateDecision",
    "GateStack",
    "Heard",
    "HeardRegistry",
    "Listening",
    "LoopClock",
    "ManualClock",
    "PacingConfig",
    "RestScalar",
    "Run",
    "RunEngine",
    "RunState",
    "SILENT_SENTINEL",
    "SilenceHold",
    "SpeechProgress",
    "SpeechProgressRegistry",
    "Speaking",
    "TimerHandle",
    "Turn",
    "cut_at_first_clause",
    "cut_at_sentence_end",
    "mark_queued",
    "new_run_id",
    "priority_of",
]
