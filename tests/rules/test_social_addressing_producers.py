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
    knobs.setdefault("presence_mode", MODE_OFF)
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

    Each of the five `step_*` functions is either called from `brain/src`
    outside its own module, or is named here with why it cannot be. A sixth
    arriving unwired fails this rather than shipping green.
    """
    import ast
    import pathlib
    import warnings

    src = pathlib.Path(addr.__file__).resolve().parents[3]
    steps = {n for n in dir(addr) if n.startswith("step_")}
    assert steps == {"step_voice", "step_arrival", "step_wake",
                     "step_robot_spoke", "step_tick"}, sorted(steps)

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
    """Only what `_tick_addressing` reads off the moment: the stashed figure."""

    def __init__(self, best_f=None):
        self._best_f = best_f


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


def test_A_REMARK_OPENS_THE_REPLY_WINDOW_FROM_THE_DECISION(store):
    """Driven with a DECISION through `_note_spoke`, the moment task's own
    hook, not by calling `step_robot_spoke`.

    Before this, `spoke_at` was stamped only by the voice path -- the 20 s
    window existed for replies the robot made to being spoken to and not for
    the remarks it started, which are exactly the ones step 4 waits after.
    """
    stack = stack_for(store)
    task = moment_task(stack)

    task._note_spoke({"target": "id:Ryan", "rung": 4})

    assert stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert stack.addressing.spoke_at == T0
    assert stack.addressing.window_left(T0) == addr.REPLY_WINDOW_S
    assert transitions(store)[-1]["reason"] == social_rows.ADDRESSING_BY_REMARK


def test_A_REMARK_AIMED_AT_THE_ROOM_STILL_OPENS_A_WINDOW(store):
    """`target` absent is the robot talking to nobody in particular, which is
    an OPENING with no `who` and not a reason to skip the stamp."""
    stack = stack_for(store)
    moment_task(stack)._note_spoke({"rung": 3})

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
    task._note_spoke({"target": "id:Ryan"})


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
    task._note_spoke({"target": "id:Ryan"})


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
