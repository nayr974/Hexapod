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
    # BRIEF 432, AS RULED BY PLANNING: the inner life's pass
    # (`INNER_LIFE_TRIGGER`, below), admitted at `DEFAULT_PRIORITY` (20) until
    # 432. 25: below `presence` (30), because a wake ("Ryan just arrived")
    # outranks the robot's own thinking pass, and above `proactive`/`ritual`
    # (20). The brief's 35 was an error. On the robot's side of the wake/robot
    # partition (`ROBOT_TRIGGERS`): it is the robot's own pass, never a person
    # reaching for it.
    "inner_life": 25,
    #: BRIEF 535 (decision 198): a timer he set, firing at its time. Above
    #: every robot-own trigger (it preempts a remark or a greeting), below his
    #: voice (100): it never cuts his reply -- `RunEngine.submit` holds it until
    #: his reply ends (`_Session.timers`) -- and his speaking over it is his.
    "timer": 90,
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

#: TASK 163: the OTHER THREE robot-written turn paths, named HERE for
#: `SOCIAL_TRIGGER`'s own reason -- `turn/engine.py` reads them to label the user
#: row and must not import `mind_loop/`, which would be the cycle
#: `social/` already avoids in the other direction. `mind_loop/presence.py` and
#: `mind_loop/deliver.py` import these rather than spelling them, so each
#: trigger has ONE spelling in the tree (the fault `context/history.py:222`
#: shows the cost of: a second `SOCIAL_SOURCE = "social"` that no import
#: reaches, so a name added here would never arrive there).
PRESENCE_TRIGGER = "presence"
IV_PROPOSAL_TRIGGER = "iv_proposal"
IV_PROPOSAL_DELIVER_TRIGGER = "iv_proposal_deliver"

#: **EVERY TRIGGER THAT WRITES A `role='user'` ROW THE ROBOT PRODUCED, AND THE
#: `turns.source` IT GETS. ONE TABLE, so `_turn_source` has no special case
#: beside it.**
#:
#: Before task 163 this was one `if` for `social` and NULL for the rest, and
#: NULL is also what a person on an unrecognised channel gets -- so for all
#: three readers the robot's own turns were indistinguishable from his (442
#: rows, 2026-09-06 to 2026-10-13, gx10-1 measured). `_turn_source`'s docstring
#: claimed to be total while naming one of four paths.
#:
#: **ONE VALUE PER TRIGGER AND NEVER A SHARED BUCKET.** Brief 163 asked for a
#: single `proposer` over both `deliver.py` turns; that is the widening its own
#: step 1 forbids, and the two are different acts rather than two spellings of
#: one -- `iv_proposal` is the robot THINKING (an observation, `read_only=True`,
#: admission 40) and `iv_proposal_deliver` is the robot SAYING a chosen proposal
#: out loud (admission 15). `test_turn_source.py` asserts this mapping is
#: INJECTIVE, so a future merge of two paths into one name goes red rather than
#: making "which of the two spoke" unanswerable.
#:
#: An internal path absent from this table reads NULL and is visible as an
#: unlabelled row -- never folded into one of these. `inner_voice` (40) and
#: `ritual` (20) are in `PRIORITY` and build NO turn (no `trigger=` site in the
#: tree names either), so they are deliberately absent.
#:
#: BRIEF 398: the inner life's pass trigger (`mind_loop/inner_life.SOURCE`),
#: spelled here for the reason the block above gives and held equal by
#: `test_398_an_inner_directive_is_never_spoken.py`. Its row's text is the
#: pass's directive.
INNER_LIFE_TRIGGER = "inner_life"

#: BRIEF 535: the timer's firing turn (`mind_loop/timers.py`), its own source
#: (migration 0025) so its directive renders as the robot's, never his.
TIMER_TRIGGER = "timer"

#: BRIEF 429: the inner life's pass is the FIFTH path and is named here, with
#: the value `'inner_life'` (migration 0023 widens the CHECK). Until 429 its
#: row was NULL and the history renderer put the robot's own directive under
#: `user:` on `reachy-iv`. The NULL rows written before 429 stay NULL.
#: BRIEF 432: it is now in `PRIORITY` at 25 and in `ROBOT_TRIGGERS`.
ROBOT_TURN_SOURCES = {
    SOCIAL_TRIGGER: SOCIAL_SOURCE,
    PRESENCE_TRIGGER: "presence",
    IV_PROPOSAL_TRIGGER: "iv_proposal",
    IV_PROPOSAL_DELIVER_TRIGGER: "iv_proposal_deliver",
    INNER_LIFE_TRIGGER: "inner_life",
    TIMER_TRIGGER: "timer",
}

#: **BRIEF 398: A TURN WHOSE TEXT IS THE BRAIN'S OWN NOTE, NOT A LINE OF THE
#: CONVERSATION.** The four robot paths and the inner life's pass. Their text
#: is an instruction or a note to the model (the presence wake, the remark's
#: "nothing was said to you", the impulse marker, the pass's observation), so
#: `RunEngine._messages_for` renders it in the SYSTEM position, in the
#: `system_context` section, and the user line of such a request is empty --
#: the model is never handed it as something it may answer or quote.
#: BRIEF 429: `INNER_LIFE_TRIGGER` is now a key of `ROBOT_TURN_SOURCES`.
NOTE_TRIGGERS: tuple[str, ...] = tuple(ROBOT_TURN_SOURCES)

#: BRIEF 398: the robot-own turns whose reply is SPOKEN on the person's
#: session, and therefore the ones the deliverer reads before the speaker
#: hears a byte (`RunEngine._directive_guarded`). `iv_proposal` and the inner
#: life run read-only on `reachy-iv` and are never spoken; a person's own turn
#: is never held for this (its first audible clause is invariant 8's).
SPOKEN_ROBOT_TRIGGERS: tuple[str, ...] = (
    PRESENCE_TRIGGER, SOCIAL_TRIGGER, IV_PROPOSAL_DELIVER_TRIGGER)

#: **TASK 171 STEP 1: THE WAKE SET IS DATA, AND THE PARTITION HAS NO
#: REMAINDER.** Ryan, 2026-10-14 08:1xZ (RYAN-DECISIONS 67): "While asleep, it
#: shouldn't wake up to act, besides when a new person is detected or if woken
#: up through it's wake up logic (by noise or speech)."
#:
#: `turn/gates.py:1516` carried this as a literal `("voice", "web",
#: "presence")`, and the literal is the reason `proactive` was never
#: considered: task 43 Part B.1 ADDED `presence` to it for the arrival wake and
#: nobody asked what the other four triggers did there. The two tuples are
#: declared rather than derived -- `ROBOT_TRIGGERS` could be computed as
#: `PRIORITY - WAKE_TRIGGERS` and then a sixth trigger would join it silently,
#: which is the opposite of what step 1 asks for. `test_rest_asleep.py`
#: asserts they PARTITION `PRIORITY`: disjoint, and their union equal to its
#: keys, so a sixth trigger reds here rather than picking a side by default.
#:
#: WAKE_TRIGGERS is "a person is reaching for the robot": his voice, the
#: console, and a person appearing in the room. Everything else in `PRIORITY`
#: is the ROBOT'S OWN impulse, which is exactly what must not wake it.
#:
#: BRIEF 535 (decision 198): A TIMER IS HIS REACHING TOO, by the clock he set
#: ("the robot will actively wake and do what it was asked even if nobody is
#: around"). It wakes the robot from a nap or doze and is not the robot's own
#: impulse, so the asleep refusal and every volunteering door pass it by.
WAKE_TRIGGERS: tuple[str, ...] = ("voice", "web", PRESENCE_TRIGGER, TIMER_TRIGGER)
ROBOT_TRIGGERS: tuple[str, ...] = (
    "inner_voice",
    IV_PROPOSAL_TRIGGER,
    SOCIAL_TRIGGER,
    "ritual",
    IV_PROPOSAL_DELIVER_TRIGGER,
    #: BRIEF 432: the inner life's pass is robot-internal (read-only, on
    #: `reachy-iv`, never spoken), so asleep it meets the gate's backstop
    #: like `iv_proposal`; its scene trigger already skips while asleep.
    INNER_LIFE_TRIGGER,
)

#: `engine.py:265`, "Unknown trigger default", verbatim.
DEFAULT_PRIORITY = 20


def priority_of(trigger: str) -> int:
    return PRIORITY.get(trigger, DEFAULT_PRIORITY)
