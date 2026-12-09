"""228 STEP 1b: the transition producers, DRIVEN FROM THEIR EVENTS.

Brief 228 shipped a five-function state machine and wired one of them.
`git grep -nE '\\.addressing\\s*='` over the four src dirs returned the
constructor's CLOSED and the line after `step_voice`, and nothing else -- so
once OPEN the state returned to CLOSED on a dismissal phrase or a restart and
on nothing else. gx10-1 measured the consequence: an OPEN state held through a
**2 h 45 m 48 s hard mute**, with 132 `person.enter` and 89 `person.leave` rows
in the same window closing nothing at all.

**THE SUITE THAT MISSED IT WAS 550 TESTS GREEN.** It drove all four functions
directly, so every transition in the table was exercised and no caller was.
That is why every test in this file drives the CALLER with the EVENT -- a wake
row through the mind loop, a scene through the moment task, a `web` turn
through the gate stack -- and asserts the state afterwards. A test here that
called `step_arrival` would be the bug reproduced in the test suite.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

T0 = 1_000.0
WALL = 1_761_000_000.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", "room_now",
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


def stack_for(store, **knobs) -> GateStack:
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    return GateStack(config=dataclasses.replace(GateConfig(), **knobs),
                     store=store, clock=ManualClock(T0), wall_clock=lambda: WALL)


def transitions(store):
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == social_rows.ADDRESSING_EVENT]


# --------------------------------------------------------------------------
# the hole itself, pinned so it cannot reopen
# --------------------------------------------------------------------------


def test_EVERY_TRANSITION_FUNCTION_HAS_A_PRODUCTION_CALLER_OR_A_WRITTEN_REASON():
    """**THE PIN FOR THE WHOLE OF STEP 1b**, and the one that would have gone
    red on the day brief 228 landed.

    Each of the six `step_*` functions is either called from `brain/src`
    outside its own module, or is named here with why it cannot be. A seventh
    arriving unwired fails this rather than shipping green.

    260 step 2 added `step_speech_ended`, whose production caller is
    `turn/gates.py`'s `note_speech_ended` -- reached from the falling edge of
    `speaking_state.SpeakingWriter.note`, bound by `Brain._bind_speech_edges`.

    296 step 2 added `step_speech_started`, the RISING edge's twin of that
    one, wired through `turn/gates.py`'s `note_speech_started` from the same
    `note` and bound by the same method -- an EIGHTH arriving wired, and the
    one whose absence let the window run during the robot's own sentence.

    260's 2026-10-24 amendment added `step_speaker_drained`, whose production
    caller is `turn/gates.py`'s `note_speaker_drained` -- reached from
    `brain/body/telemetry.py:speaker_report`, bound by
    `Brain._bind_speaker_base`. It is a SEVENTH arriving wired, which is what
    this pin is for: the amendment's whole subject is a base that was stamped
    at the wrong edge, and a re-stamp nobody called would read exactly like
    the robot's room never going quiet.
    """
    import ast
    import pathlib
    import warnings

    src = pathlib.Path(addr.__file__).resolve().parents[3]
    steps = {n for n in dir(addr) if n.startswith("step_")}
    assert steps == {"step_voice", "step_arrival", "step_wake",
                     "step_robot_spoke", "step_speech_ended",
                     "step_speech_started", "step_speaker_drained",
                     "step_tick",
                     #: 886: the reply's `go_quiet`, wired through
                     #: `turn/gates.py`'s `note_quiet_tool`.
                     "step_dismissed",
                     #: 904 (a): the reply's `not_for_me`, through
                     #: `note_not_for_me`; (b) an abort over talk, through
                     #: `_aborted_over_talk` at the run's terminal.
                     "step_not_for_me", "step_aborted_over_talk"}, sorted(steps)

    called: set[str] = set()
    for path in sorted(src.rglob("*.py")):
        if path.name == "addressing.py" or "/tests/" in str(path):
            continue
        with warnings.catch_warnings():
            #: The scan compiles files the interpreter imported from cache, so
            #: it re-raises their escape-sequence warnings. They are real --
            #: `console/perception_views.py` and `context/blocks.py` each hold
            #: a `\w` in a non-raw docstring, which Python 3.12 warns on and a
            #: later one will refuse -- but they belong to those files and are
            #: reported separately, not fixed inside this pin.
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if name in steps:
                    called.add(name)

    assert called == steps, f"unwired: {sorted(steps - called)}"


def test_THE_TOUCH_HALF_OF_OPENER_3_IS_RECORDED_UNREACHABLE_NOT_WIRED():
    """A `touch` frame is telemetry and never becomes a `Turn`.

    The brief asks for `step_wake` "wired or recorded unreachable with the
    reason". The console half IS wired; the touch half cannot be, because
    there is no trigger for it to arrive on -- `states.WAKE_TRIGGERS` is
    voice, web and presence, and a touch produces a row in `body/telemetry`
    and nothing else. An empty branch written for it would be a producer
    that reads as present and fires zero times, which is the shape of the
    four this step repairs. The reason lives at `note_wake`.
    """
    from brain.turn.states import WAKE_TRIGGERS

    assert "touch" not in WAKE_TRIGGERS
    assert "web" in WAKE_TRIGGERS
    assert "touch" in (GateStack.note_wake.__doc__ or "").lower()
    assert "telemetry" in (GateStack.note_wake.__doc__ or "").lower()


# --------------------------------------------------------------------------
# opener 3: a console turn, driven through `GateStack.decide`
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_A_CONSOLE_TURN_OPENS_THE_CONVERSATION(store):
    """Driven with a `web` TURN through `decide`, not by calling `step_wake`.

    Before this, Ryan typing to the robot and then speaking was two
    strangers: the console turn is admitted without this gate judging it,
    and his next spoken sentence met a CLOSED state.
    """
    stack = stack_for(store)
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED

    out = await stack.decide(Turn(text="say hello", trigger="web",
                                  speaker="id:Ryan"))

    assert out.admit is True
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert stack.addressing.who == "id:Ryan"
    assert [t["reason"] for t in transitions(store)] == [
        social_rows.ADDRESSING_BY_WAKE]


@pytest.mark.asyncio
async def test_A_ROBOT_ORIGIN_TURN_OPENS_NOTHING(store):
    """The complement, and it is the one that matters: `proactive` takes the
    same not-voice branch and must NOT open. Only `web` is a person."""
    stack = stack_for(store)

    await stack.decide(Turn(text="a remark of its own", trigger="proactive"))

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store) == []


@pytest.mark.asyncio
async def test_THE_GATE_OFF_MEANS_NO_PRODUCER_FIRES(store):
    """`BRAIN_GATE_ADDRESSING=off` skips the gate, so every producer is a
    no-op -- not a state change nobody publishes."""
    stack = stack_for(store, addressing_mode=MODE_OFF)

    await stack.decide(Turn(text="say hello", trigger="web", speaker="id:Ryan"))
    assert stack.note_arrival("id:Ryan") is None
    assert stack.note_robot_spoke("id:Ryan") is None
    assert stack.note_tick(present=False) is None

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store) == []


# --------------------------------------------------------------------------
# the timeouts: driven through the moment task's own tick
# --------------------------------------------------------------------------


class _Moment:
    """Only what `_tick_addressing` reads off the moment: the stashed figure.

    **260 MADE THE READ A METHOD AND THAT IS WHY THIS STUB GREW A SECOND
    FIELD.** It used to be reached as `getattr(moment, "_best_f", None)`,
    whose default is unreachable against the real `Moment` (the attribute is
    always set) and which therefore answered for this stub a question
    production can never be asked. That is the exact trap
    `Moment.gaze_decision`'s docstring names -- a getattr default over a
    duck-typed object cannot report ABSENT -- and it reached a test double
    before it reached anything else.
    """

    def __init__(self, best_f=None, best_who="id:Ryan"):
        self._best_f = best_f
        #: `best_focus` RETURNS THE PAIR TOGETHER, and it takes a key only on
        #: `f > 0.0`. So a figure with no key behind it is the absent reading
        #: and not a low one, and a stub that held one would be a room that
        #: cannot occur.
        self._best_who = None if best_f is None else best_who

    def best_f_reading(self):
        """What `Moment.best_f_reading` does, over the same discriminator."""
        if self._best_who is None:
            return None
        return self._best_f


def moment_task(stack, *, best_f=None):
    """A `MomentTask` shell bound exactly as `_bind_social_addressing` binds it."""
    from brain.social.moment import MomentTask

    task = MomentTask.__new__(MomentTask)
    task._note_addressing_tick = None
    task._note_robot_spoke = None
    task._moment = _Moment(best_f)
    task.bind_addressing(tick=lambda **kw: stack.note_tick(**kw),
                         robot_spoke=stack.note_robot_spoke)
    return task


@pytest.mark.asyncio
async def test_A_HARD_MUTE_CLOSES_THE_CONVERSATION_THROUGH_THE_TICK(store):
    """**THE MEASURED FAULT, REPRODUCED AND THEN FIXED.**

    gx10-1 held an OPEN state through 2 h 45 m 48 s of hard mute. The mute is
    Ryan's hand and outranks every other close in `step_tick`'s precedence.
    Driven by handing the task a muted SCENE, which is the event.
    """
    stack = stack_for(store)
    await stack.decide(Turn(text="say hello", trigger="web", speaker="id:Ryan"))
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN

    task = moment_task(stack)
    task._tick_addressing(present=["id:Ryan"], scene={"muted": True})

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_MUTE


@pytest.mark.asyncio
async def test_AN_EMPTY_ROOM_CLOSES_IT_AND_AN_UNREADABLE_MUTE_DOES_NOT(store):
    """Two arms in one place because they are each other's complement.

    89 `person.leave` rows closed nothing before this. And `scene["muted"]`
    is THREE-STATE -- None when the row could not be read -- which becomes
    False here: an unreadable mute is not a mute, which is the direction
    every failure in this layer takes.
    """
    stack = stack_for(store)
    await stack.decide(Turn(text="say hello", trigger="web", speaker="id:Ryan"))
    task = moment_task(stack)

    task._tick_addressing(present=["id:Ryan"], scene={"muted": None})
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN, \
        "an unreadable mute closed nothing"

    #: **260'S AMENDMENT, AND THIS IS THE PRODUCER SIDE OF IT.** One empty
    #: roster tick used to close a live conversation, and on 2026-10-23 two
    #: of Ryan's three overheard turns followed exactly that: a departure
    #: taken 7 ms after a `person.leave` for a track that re-keyed 13.5 s
    #: later, with nine leaves and twelve re-key enters for one track in
    #: fifteen minutes (results 259 §3.2). He never left the room.
    task._tick_addressing(present=[], scene={"muted": None})
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN, \
        "one empty tick is a detection gap, not a departure"
    assert stack.addressing.absent_since is not None, "but the clock started"

    #: A PRESENT TICK CLEARS IT, so a gap cannot accumulate across the
    #: re-keys into a departure from a room he is sitting in.
    task._tick_addressing(present=["id:Ryan"], scene={"muted": None})
    assert stack.addressing.absent_since is None
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN

    #: And CONTINUOUS absence past the window is a real departure.
    task._tick_addressing(present=[], scene={"muted": None})
    stack.clock.advance(addr.REPLY_WINDOW_S + 1.0)
    task._tick_addressing(present=[], scene={"muted": None})
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_DEPARTURE


@pytest.mark.asyncio
async def test_THE_DECAY_CLOSE_USES_THE_MOMENTS_OWN_FIGURE(store):
    """`best_f` is the moment's and `follow_f` is passed IN, so `addressing`
    holds no fourth spelling of rules 5's ladder. Below the band edge the
    engaged conversation ends; `best_f is None` closes nothing, because an
    absent reading is not a low one."""
    stack = stack_for(store)
    await stack.decide(Turn(text="say hello", trigger="web", speaker="id:Ryan"))

    moment_task(stack, best_f=None)._tick_addressing(
        present=["id:Ryan"], scene={"muted": False})
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN, \
        "no reading closes nothing"

    #: **260 / DECISION 103: "gaze dropping should only matter after this
    #: duration".** A low reading inside the robot's own reply window closes
    #: nothing, so this needs the robot to have finished speaking a whole
    #: window ago -- stamped through the production producer, not assigned.
    stack.note_robot_spoke("id:Ryan")
    moment_task(stack, best_f=0.1)._tick_addressing(
        present=["id:Ryan"], scene={"muted": False})
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN, \
        "a low reading inside the window closes nothing"

    stack.clock.advance(addr.REPLY_WINDOW_S + 1.0)
    moment_task(stack, best_f=0.1)._tick_addressing(
        present=["id:Ryan"], scene={"muted": False})
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_DECAY


def test_A_TICK_ON_A_CLOSED_STATE_WRITES_NO_ROW(store):
    """What makes this safe to call at the tick rate."""
    stack = stack_for(store)
    task = moment_task(stack)

    for _ in range(20):
        task._tick_addressing(present=[], scene={"muted": True})

    assert transitions(store) == []


# --------------------------------------------------------------------------
# the robot's own utterance: the reply window's base
# --------------------------------------------------------------------------


#: BRIEF 385: the window opens on what `perform` RETURNED, after it, and only
#: for delivered words -- so every remark below is driven as one that was said.
SAID = {"performed": True, "reason": "", "rung": 4,
        "words": {"admitted": True, "reason": "", "text": "Nice light today."}}


def test_A_REMARK_OPENS_THE_REPLY_WINDOW_FROM_THE_DECISION(store):
    """Driven with a DECISION through `_note_spoke`, the moment task's own
    hook, not by calling `step_robot_spoke`.

    Before this, `spoke_at` was stamped only by the voice path -- the 20 s
    window existed for replies the robot made to being spoken to and not for
    the remarks it started, which are exactly the ones step 4 waits after.
    """
    stack = stack_for(store)
    task = moment_task(stack)

    task._note_spoke({"who": "id:Ryan", "rung": 4, "act": True}, SAID)

    assert stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert stack.addressing.spoke_at == T0
    assert stack.addressing.window_left(T0) == pytest.approx(
        addr.REPLY_WINDOW_S)
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_REMARK


def test_A_REMARK_AIMED_AT_THE_ROOM_STILL_OPENS_A_WINDOW(store):
    """`target` absent is the robot talking to nobody in particular, which is
    an OPENING with no `who` and not a reason to skip the stamp.
    Decision 138 / brief 359: a wordless act (rungs 0-3) opens no window by
    design, so this is driven at rung 4, a spoken rung, where it still holds."""
    stack = stack_for(store)
    moment_task(stack)._note_spoke({"rung": 4, "act": True}, SAID)

    assert stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert stack.addressing.who is None
    assert stack.addressing.spoke_at == T0


def test_AN_UNBOUND_PRODUCER_IS_A_NO_OP_AND_NEVER_A_RAISE(store):
    """A task built without a brain still ticks. The bind is optional and the
    absence must not cost the tick -- the gate's own fail-open rule."""
    from brain.social.moment import MomentTask

    task = MomentTask.__new__(MomentTask)
    task._note_addressing_tick = None
    task._note_robot_spoke = None
    task._moment = _Moment()

    task._tick_addressing(present=[], scene={"muted": True})
    task._note_spoke({"who": "id:Ryan"})


def test_A_PRODUCER_THAT_RAISES_DOES_NOT_COST_THE_TICK(store):
    """One bad close is not a dead task, and one bad stamp is not a lost act."""
    from brain.social.moment import MomentTask

    def boom(**kw):
        raise RuntimeError("the gate stack went away")

    task = MomentTask.__new__(MomentTask)
    task._note_addressing_tick = None
    task._note_robot_spoke = None
    task._moment = _Moment()
    task.bind_addressing(tick=boom, robot_spoke=lambda who: boom())

    task._tick_addressing(present=[], scene={"muted": True})
    task._note_spoke({"who": "id:Ryan"})


# --------------------------------------------------------------------------
# 260 STEP 2: the END of the robot's speech, driven from the falling edge
#
# RYAN-DECISIONS 103: "important that it's after the robot finishes speaking,
# not when it starts speaking". Every arm here drives the EVENT -- a `note`
# on the speaking writer -- and never calls `step_speech_ended`, for this
# file's own reason: a test that called the step would be the 228 bug
# reproduced in the suite.
# --------------------------------------------------------------------------


def brain_with(stack, writer):
    """A `Brain` shell bound exactly as `_lifespan` binds the two of them."""
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = stack
    brain._bind_speech_edges(writer)
    return brain


def speaking_writer(store):
    from brain.speaking_state import SpeakingWriter

    writer = SpeakingWriter()
    writer.bind(store)
    return writer


def test_THE_FALLING_EDGE_OF_THE_ROBOTS_OWN_SPEECH_RE_STAMPS_THE_BASE(store):
    """**THE WHOLE OF 260 STEP 2, DRIVEN FROM THE EDGE.**

    The robot starts a remark at T0 (the occasion, through `_note_spoke`),
    speaks for 15.3 s -- the shorter of the two sentences results 259
    measured -- and falls quiet. The base must be the END.

    Before this the stamp stayed at T0 and a 15.3 s utterance left 4.68 s of
    the window by the time the robot stopped talking.
    """
    stack = stack_for(store)
    writer = speaking_writer(store)
    brain_with(stack, writer)

    moment_task(stack)._note_spoke({"who": "id:Ryan", "rung": 4, "act": True}, SAID)
    assert stack.addressing.spoke_at == T0, "the occasion is the provisional base"

    writer.note(True, "enqueue", session_id="reachy")
    assert stack.addressing.spoke_at == T0, "the rising edge moves nothing"

    stack.clock.advance(15.3)
    writer.note(False, "drained", session_id="reachy")

    assert stack.addressing.spoke_at == T0 + 15.3
    assert stack.addressing.window_left(T0 + 15.3) == pytest.approx(
        addr.REPLY_WINDOW_S)
    assert writer.describe()["ended_fired"] == 1


def test_A_PERFORM_THAT_DECLINES_TO_SPEAK_DOES_NOT_MOVE_THE_STAMP(store):
    """The brief asks for this in those words, and it is true BY
    CONSTRUCTION rather than by a guard somebody has to remember:
    `SpeakingWriter.note` writes only on a CHANGE, so `_finish_turn`'s
    unconditional `note(False, DRAINED)` over a reply that made no sound is
    not an edge and the hook is never reached.

    `skipped_unchanged` is asserted so that a future `note` that stopped
    deduping could not leave this arm quietly passing on a different
    mechanism.
    """
    stack = stack_for(store)
    writer = speaking_writer(store)
    brain_with(stack, writer)

    moment_task(stack)._note_spoke({"who": "id:Ryan", "rung": 4, "act": True}, SAID)
    stack.clock.advance(60.0)

    writer.note(False, "drained", session_id="reachy")

    assert stack.addressing.spoke_at == T0, "the provisional base stands"
    assert writer.describe()["ended_fired"] == 0
    assert writer.describe()["skipped_unchanged"] == 1


def test_A_BARGE_IN_ENDS_THE_SENTENCE_AS_SURELY_AS_RUNNING_OUT_OF_CLAUSES(store):
    """`_cancel_tts` notes the same falling edge as `_finish_turn` and the
    reason word is the only difference. The robot's mouth stopped; the window
    runs from there."""
    stack = stack_for(store)
    writer = speaking_writer(store)
    brain_with(stack, writer)

    moment_task(stack)._note_spoke({"who": "id:Ryan", "rung": 4, "act": True}, SAID)
    writer.note(True, "enqueue", session_id="reachy")
    stack.clock.advance(2.0)
    writer.note(False, "cancelled", session_id="reachy")

    assert stack.addressing.spoke_at == T0 + 2.0


def test_THE_END_OF_SPEECH_HOOK_OPENS_NOTHING_THAT_WAS_CLOSED(store):
    """A falling edge against a CLOSED state is a no-op, so the robot's audio
    stopping cannot open a conversation by itself. The reply path, which
    stamps nothing on the way in, therefore gains a base only inside a
    conversation something else opened -- which is the scope 103 has."""
    stack = stack_for(store)
    writer = speaking_writer(store)
    brain_with(stack, writer)
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED

    writer.note(True, "enqueue", session_id="reachy")
    stack.clock.advance(5.0)
    writer.note(False, "drained", session_id="reachy")

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store) == [], "and it writes no row"


def test_THE_END_OF_SPEECH_HOOK_HAS_A_PRODUCTION_BIND_AND_IS_NOT_A_NO_OP(store):
    """**THE PIN THAT WOULD HAVE GONE RED ON THE DAY 228 LANDED.** This
    file's whole subject is a producer that shipped green and unreachable,
    so the new one is asserted to be WIRED and not merely callable: an
    unbound writer reports it, and `Brain._bind_speech_edges` is the
    thing that changes the answer -- for BOTH edges since 296.
    """
    stack = stack_for(store)
    writer = speaking_writer(store)
    assert writer.describe()["ended_bound"] is False
    assert writer.describe()["started_bound"] is False

    brain_with(stack, writer)
    assert writer.describe()["ended_bound"] is True
    assert writer.describe()["started_bound"] is True, "296: the rising edge too"

    #: AND IT IS BOUND IN `Brain.start`, beside `SPEAKING_WRITER.bind` and
    #: for the same reason -- it is the same object's wiring -- asserted by
    #: AST, because a method a test drives and production never calls is the
    #: same hole this file exists for. By NAME and not by line.
    import ast
    import inspect
    import textwrap

    from brain.app import Brain

    tree = ast.parse(textwrap.dedent(inspect.getsource(Brain.start)))
    called = {getattr(n.func, "attr", getattr(n.func, "id", ""))
              for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert "_bind_speech_edges" in called


def test_A_BRAIN_WITH_NO_GATE_STACK_TAKES_THE_EDGE_AND_DOES_NOTHING(store):
    """The callable resolves `self.gates` AT THE CALL, so a process that
    never built a gate stack is a no-op and not an exception -- the contract
    `_addressing_tick` keeps, and the reason a reply must never break on the
    bookkeeping that records it."""
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = None
    writer = speaking_writer(store)
    brain._bind_speech_edges(writer)

    writer.note(True, "enqueue")
    writer.note(False, "drained")

    assert writer.describe()["ended_errors"] == 0
    assert writer.describe()["started_errors"] == 0


def test_A_HOOK_THAT_RAISES_NEVER_REACHES_THE_GATEWAY(store):
    """A reply is not worth breaking to record that it ended. The failure is
    COUNTED rather than swallowed silently, so `/health` can tell a hook that
    is wired and failing from a robot that has not spoken."""
    writer = speaking_writer(store)
    writer.bind_speech_ended(lambda reason, run_id: (_ for _ in ()).throw(
        RuntimeError("the gate stack went away")))

    writer.note(True, "enqueue")
    writer.note(False, "drained")

    assert writer.describe()["ended_errors"] == 1
    assert writer.describe()["busy"] is False, "and the edge still landed"


# --------------------------------------------------------------------------
# opener 2: the arrival, driven through the mind loop's own tick
# --------------------------------------------------------------------------


class StubEngine:
    def __init__(self, run_id="rdeadbeef0001"):
        self.run_id = run_id
        self.turns: list = []

    async def submit(self, turn):
        self.turns.append(turn)
        return self.run_id, "run_now"


def arrival_loop(store, stack, *, run_id="rdeadbeef0001"):
    from brain.mind_loop.loop import MindConfig, MindLoop

    return MindLoop(
        store=store, gateway=None, engine=StubEngine(run_id),
        config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False),
        clock=lambda: WALL,
        addressing_arrival=stack.note_arrival,
    )


def wake_row(store, kind):
    return store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "event_type": "person.enter", "kind": kind,
        "delivered": False}}, writer="perception.room")


@pytest.mark.asyncio
async def test_AN_ARRIVAL_GREETING_OPENS_THE_CONVERSATION(store):
    """Driven with a WAKE ROW through `tick_presence`, not by calling
    `step_arrival`. 132 `person.enter` rows gave this its chance and it fired
    0 times before step 1b.

    The person comes from the WAKE's kind: the greeting reaches the engine
    with `via=None` and a NULL `turns.source` (brief 163), so a state machine
    taking its `who` from the turn would open with nobody.
    """
    stack = stack_for(store)
    loop = arrival_loop(store, stack)
    await loop.tick_presence()          # the initialising tick
    wake_row(store, "arrival:Ryan")

    await loop.tick_presence()

    assert stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert stack.addressing.who == "Ryan", "from the wake, never from the turn"
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_ARRIVAL


@pytest.mark.asyncio
async def test_A_GREETING_THE_ENGINE_REFUSED_OPENS_NOTHING(store):
    """**OPENER 2 IS "SOMEBODY ARRIVED AND THE ROBOT GREETS THEM".**

    `run_id is None` means the greeting was not admitted, so nothing was
    said. Opening here would start a conversation the robot never had -- and
    before step 1b that state could then only be closed by a dismissal
    phrase or a restart, which is precisely the hole being filled.
    """
    stack = stack_for(store)
    loop = arrival_loop(store, stack, run_id=None)
    await loop.tick_presence()
    wake_row(store, "arrival:Ryan")

    await loop.tick_presence()

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert transitions(store) == []


@pytest.mark.asyncio
async def test_A_NON_ARRIVAL_WAKE_OPENS_NOTHING(store):
    """A dwell wake is a stranger standing there, not an arrival. Only
    `arrival_subject` decides, which is the one declaration of what an
    arrival is -- so the loop and `vocabulary` cannot disagree."""
    stack = stack_for(store)
    loop = arrival_loop(store, stack)
    await loop.tick_presence()
    wake_row(store, "unknown:15b0c1:dwell")

    await loop.tick_presence()

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED


# --------------------------------------------------------------------------
# the persisted clock stamps
# --------------------------------------------------------------------------


def test_A_ROW_READ_BACK_AFTER_A_REBOOT_CARRIES_NO_STALE_STAMP():
    """**A SIMULATED REBOOT: written under one monotonic base, read under
    another.** The row survives a restart and carries no boot id, so a stamp
    in it belongs to a clock that no longer exists.

    `since` would decode through the console's non-negative age helper as a
    plausible age rather than an error. `spoke_at` is worse: `window_left`
    subtracts it from a live `now` and `max(0.0, ...)` turns the nonsense
    into an exact 0.0, which this layer spells "the reply window ran out".
    gx10-1 found the `since` half; its twin is named with it because a fix
    that guards one stamp and leaves the other is a narrowing whose
    complement went unwritten.
    """
    before = addr.step_robot_spoke(addr.closed(34_000.0), who="id:Ryan",
                                   now=34_679.4)
    row = before.state.as_row()
    assert row[social_rows.ADDRESSING_SINCE] == 34_679.4
    assert row[social_rows.ADDRESSING_SPOKE_AT] == 34_679.4

    #: The box reboots: the monotonic clock restarts near zero.
    after = addr.from_row(row, now=12.0)

    assert after.state == before.state.state, "the STATE survives; the clock does not"
    assert after.who == "id:Ryan"
    #: **NEITHER THE ROW'S STAMP NOR THE CALLER'S `now`.** The first version
    #: of this fix took `now`, which is a fresh stamp claiming the state was
    #: entered at the moment it was read back -- a different false answer,
    #: and the one that made `open_for_s` publish the box's uptime. A
    #: restored state has NO stamp, which `since: float | None` now lets it
    #: say.
    assert after.since is None
    assert after.spoke_at is None
    assert after.window_left(12.0) is None, \
        "None is 'no window', and 0.0 would have said 'it ran out'"
