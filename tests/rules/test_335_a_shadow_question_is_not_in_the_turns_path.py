"""TASK 335: the `addressed` shadow ask is off the turn's critical path.

Results 334 (gx10-1, 2026-10-30) measured what this moves: the question is
asked IN SHADOW on every voice turn, NOTHING consumes its answer (RYAN-
DECISIONS 61), and `gates.py` nevertheless AWAITED it before `_addressing`
ruled and `_apply` admitted -- so its own latency sat on the critical path of
every turn of his: p50 85 ms, p90 112 ms, max 456 ms over 1,276 asks, 5.75
asks per turn.

**THE PREMISE WAS CHECKED AT THE SOURCE BEFORE ANYTHING MOVED**, because the
whole task rests on it: the ruling is computed WITHOUT the shadow's result.
`_addressing` has no parameter that could carry it, the `addressed` binding
was read only by the `is not None` test and the row writer, and
`_addressed_shadow` assigns nothing on the stack -- so neither data nor a side
effect connected the await to the ruling. The first two of those three are
pinned below rather than left to the reading, because a premise nobody can
re-run is an opinion.

What the move must NOT change is the row: 255 wanted a labelled population,
each row carrying the engine's four-valued answer beside the live path's
two-valued one, and a row whose `live_answer` came from a later turn's ruling
would be worse than an unlabelled one -- it reads as a sound join. So the
background task is handed the ruling at creation, and the byte-equality arm
below is the one that proves the move changed the TIMING and nothing else.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import json
import logging
import pathlib
import threading

import brain.row_keys as bk
import pytest
from brain.decision import questions as q
from brain.decision.client import Decision
from brain.social import addressing as addr
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import (
    ADDRESSED_SHADOW_TASK,
    MODE_ENFORCE,
    MODE_OFF,
    GateConfig,
    GateStack,
)

from tests.rules.live_state import no_live_state_dir  # noqa: F401

T0 = 1_000.0
WALL = 1_761_000_000.0
#: Every blocked ask is released inside the test's own `finally`, so this
#: bound is the stub's backstop and never the thing a green run waits on.
RELEASE_S = 10.0


def _in_the_worktree() -> None:
    """CLAUDE.md's worktree rule, asserted on the module under test itself.

    A bare `pytest` from a worktree without `PYTHONPATH` tests the LIVE TREE,
    and the only way to tell is to ask the imported module where it came from.
    This file edits `brain.turn.gates`, so that is the one to ask; the check is
    a no-op when the two are the same tree.
    """
    import brain.turn.gates as gates_mod

    here = pathlib.Path(__file__).resolve()
    mod = pathlib.Path(gates_mod.__file__).resolve()
    #: The repo root is three directories up from `tests/rules/<file>`; no
    #: worktree path is spelled here (324's class arm).
    root = here.parent.parent.parent
    assert str(mod).startswith(str(root)), (
        f"the tests are running against {mod}, not the tree holding {here}")


@pytest.fixture
def store(tmp_path):
    """A `tmp_path` DB with a fresh room row, as 255's own file does.

    Without the room row `room_age` reads `no-row`, the state machine answers
    `cannot_tell` and the gate has NOT judged -- a third no-answer case, and
    every `live_answer` assertion here would have been taken under it.
    """
    _in_the_worktree()
    with Store.open(tmp_path / "hexapod.db") as s:
        s.set("state", bk.ROOM_STATE_KEY,
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


def decision(chosen: str, p: float) -> Decision:
    other = [o for o in q.ADDRESSED.options if o != chosen]
    rest = (1.0 - p) / len(other)
    return Decision(kind=q.ADDRESSED.kind, chosen=chosen,
                    probs={chosen: p, **{o: rest for o in other}},
                    latency_ms=7, state_chars=11)


def stack_for(store, *, ask=None, shadow=True, **knobs) -> GateStack:
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    knobs.setdefault("addressed_shadow", shadow)
    stack = GateStack(config=dataclasses.replace(GateConfig(), **knobs),
                      store=store, clock=ManualClock(T0), wall_clock=lambda: WALL)
    stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    if ask is not None:
        stack.bind(ask_addressed=ask)
    return stack


def addressed_rows(store):
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get(bk.DECISION_EVENT_KEY) == bk.DECISION_EVENT
            and r["json"].get("kind") == bk.DECISION_KIND_ADDRESSED]


async def settle(stack: GateStack) -> None:
    """Wait for every shadow ask this stack started. Harness only.

    The row is written by a background task now, so a test that reads the row
    waits for the task rather than for a duration -- a sleep here would be a
    race somebody else inherits. The second pass is not belt-and-braces: a
    done callback runs through `call_soon`, so the set can still hold a
    finished task when `gather` returns.
    """
    for _ in range(4):
        pending = tuple(stack.addressed_asks)
        if not pending:
            return
        await asyncio.gather(*pending, return_exceptions=True)
        #: gather on tasks already done returns without a loop turn, so the
        #: done callbacks queued by `call_soon` get one here.
        await asyncio.sleep(0)
    raise AssertionError(f"shadow asks never drained: {stack.addressed_asks}")


def turn_of(text: str) -> Turn:
    return Turn(text=text, trigger="voice", speaker="id:Ryan")


async def decide_bounded(stack: GateStack, text: str):
    """`decide`, under a bound that FAILS rather than hangs.

    On the pre-335 code every arm that blocks the ask would hang here instead
    of reding, and a hanging arm is not an arm anybody runs: the bound is what
    makes "the decision is in hand before the answer is" a falsifiable
    sentence. 2 s against a path whose longest measured ask was 456 ms.
    """
    return await asyncio.wait_for(stack.decide(turn_of(text)), timeout=2.0)


# --------------------------------------------------------------------------
# the premise, re-runnable
# --------------------------------------------------------------------------


def _gatestack_functions() -> dict[str, ast.AST]:
    import brain.turn.gates as gates_mod

    tree = ast.parse(pathlib.Path(gates_mod.__file__).read_text())
    cls = next(n for n in ast.walk(tree)
               if isinstance(n, ast.ClassDef) and n.name == "GateStack")
    return {n.name: n for n in cls.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_THE_RULING_CANNOT_SEE_THE_SHADOWS_ANSWER():
    """**335's PREMISE, AS AN ARM.** Three of the last six briefs on this box
    had a premise wrong in the direction that mattered, so the one this task
    rests on is asserted and not read.

    Filtered by DATAFLOW and not by name: every parameter `_addressing` can
    take, against every argument the one call site hands it. A fifth argument
    appearing here later is a fifth thing the ruling could depend on, and this
    arm is where it has to be argued.
    """
    fns = _gatestack_functions()
    args = fns["_addressing"].args
    params = [p.arg for p in args.posonlyargs + args.args] + [
        p.arg for p in args.kwonlyargs]
    #: 520's `question` is argued here: it is the robot's own last spoken
    #: question, read from the turns rows (`question_floor`), never anything
    #: the shadow ask produces. 643's `room_word` is the room as `_decide`
    #: read it (`_room_word`), also never the shadow's. 801's `unmute` is
    #: his console unmute weighed (`_unmute_evidence`: the console's mute row,
    #: the turns since, the music, the floor's voices, his gaze), never the
    #: shadow's. 843b's `known_names` is the people it knows by name
    #: (`social/known_names.read`: labelled person rows, `mind.people`, the
    #: room's names), read by `_known_names` from the store, never the shadow's.
    #: 843c's `doubt_lines` is the console's `hearing.doubt_lines` level
    #: (`_doubt_lines`, the knobs table), never the shadow's.
    assert params == ["self", "turn", "room", "now", "wall", "details",
                      "dismissal_confirmed", "question", "room_word", "unmute",
                      "known_names", "doubt_lines"], params
    calls = [n for n in ast.walk(fns["_decide"])
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "_addressing"]
    #: 643 (c): two call sites -- the empty room's refusal ahead of the rest
    #: gate, and the ordinary one -- and neither is handed the shadow's answer.
    calls.sort(key=lambda c: c.lineno)
    assert len(calls) == 2, "two call sites, or this census is partial"
    handed = [[ast.unparse(a) for a in c.args] + [ast.unparse(k.value) for k in c.keywords]
              for c in calls]
    assert handed == [["turn", "room", "now", "wall", "details", "room_word"],
                      ["turn", "room", "now", "wall", "details", "confirmed",
                       "question", "room_word", "unmute", "known", "doubt_lines"]]
    #: And nothing the shadow ask produces is in scope at the call: the name
    #: the pre-335 code bound its answer to is gone from `_decide` entirely.
    assert not [n for n in ast.walk(fns["_decide"])
                if isinstance(n, ast.Name) and n.id == "addressed"]


def test_THE_ASK_IS_STILL_PUT_FROM_A_THREAD_AND_NEVER_ON_THE_LOOP():
    """166's contract, UNCHANGED: `DecisionClient.decide` "must not be called
    from the event loop".

    Moving the call onto the loop is the obvious wrong implementation of this
    task -- it would take the await out of the gate chain and put the whole
    blocking call on the loop instead, which is strictly worse and would
    measure as better on the gate's own clock. The call therefore still goes
    through `asyncio.to_thread`, and this is the arm that says so.
    """
    fns = _gatestack_functions()
    threaded = [n for n in ast.walk(fns["_addressed_shadow"])
                if isinstance(n, ast.Call)
                and ast.unparse(n.func) == "asyncio.to_thread"]
    assert len(threaded) == 1, "the ask is put through exactly one to_thread"
    assert ast.unparse(threaded[0].args[0]) == "self.ask_addressed"
    #: The bound asker is called NOWHERE else in the whole gate stack, so
    #: there is no second, loop-side path to the same client.
    import brain.turn.gates as gates_mod

    whole = ast.parse(pathlib.Path(gates_mod.__file__).read_text())
    direct = [n.lineno for n in ast.walk(whole)
              if isinstance(n, ast.Call)
              and ast.unparse(n.func) == "self.ask_addressed"]
    assert direct == [], direct


# --------------------------------------------------------------------------
# the turn does not wait
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_THE_DECISION_IS_IN_HAND_BEFORE_THE_SHADOWS_ANSWER_IS(store):
    """**THE TASK, IN ONE ARM.** The ask blocks in its thread; the gate's
    decision for a voice turn comes back anyway; the row arrives afterwards
    carrying the ruling's `live_answer`.

    MUTATION IT REDS: the pre-335 order, `addressed = await
    self._addressed_shadow(turn)` above the ruling. `decide` then cannot
    return until the event is set, which only happens after it returned, and
    the bound in `decide_bounded` turns that deadlock into a TimeoutError.
    Seen to fail on the pre-335 code that way.
    """
    released = threading.Event()

    def blocked_ask(text: str):
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_ROOM, 0.61)

    stack = stack_for(store, ask=blocked_ask)
    try:
        out = await decide_bounded(stack, "did you see the game last night")

        assert out.admit is True
        #: THE DECISION IS IN HAND AND THE ANSWER IS NOT. Asserted on the
        #: store rather than on a flag: the row is the whole output of this
        #: question, so "no row yet" is the only statement of the fact that
        #: cannot be true for some other reason.
        assert addressed_rows(store) == []
        health = stack.addressed_shadow_health()
        assert health["asked"] == 1
        assert health["written"] == 0 and health["failed"] == 0
        assert health["inflight"] == 1, "the ask is in flight, not lost"
        task, = tuple(stack.addressed_asks)
        assert task.get_name() == ADDRESSED_SHADOW_TASK, (
            "a leaked task has to be findable by name")
        assert not task.done()
    finally:
        released.set()
    await settle(stack)

    row, = addressed_rows(store)
    assert row["chosen"] == q.ADDRESSED_ROOM
    assert row["probs"][q.ADDRESSED_ROOM] == 0.61
    #: FROM THE RULING THE TASK WAS HANDED, which is the one thing that could
    #: have been lost in the move: an OPEN conversation is the live path
    #: answering "to the robot".
    assert row["live_answer"] == q.ADDRESSED_ROBOT
    assert row["consumed"] is False, "255's literal; the move did not arm it"
    done = stack.addressed_shadow_health()
    assert (done["asked"], done["written"], done["failed"], done["inflight"]) \
        == (1, 1, 0, 0)


@pytest.mark.asyncio
async def test_THE_LATE_ROW_IS_THE_ROW_THE_AWAITING_CODE_WROTE(store, tmp_path):
    """**BYTE-EQUAL IN EVERY FIELD, which is how the move is shown to have
    changed the timing and nothing else.**

    The left half is the new path: the ask blocks, the turn returns, the row
    lands late. The right half is the pre-335 ORDER, driven by hand on a
    second stack over the same turn and the same state -- await the ask, rule,
    write the row -- which is exactly the three lines this task replaced.
    `wall_clock` is a constant here, so `ts` and `latency_ms` are the same
    numbers in both halves and the comparison is a real byte comparison
    rather than a field-by-field excuse.

    MUTATIONS IT REDS. (1) The pre-335 order: the left half's `decide` cannot
    return before the event is set and the bound reds it. (2) The task
    re-reading the live answer instead of taking the handed ruling -- a fresh
    `_addressing` call for the row, which is what "write the same row" invites
    -- reds here because the second call moves the state machine on and the
    two rows' `live_answer` and `fallback_reason` part company.
    """
    released = threading.Event()

    def blocked_ask(text: str):
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_SELF, 0.73)

    text = "and the other one, what happened there"
    late_stack = stack_for(store, ask=blocked_ask)
    try:
        await decide_bounded(late_stack, text)
        assert addressed_rows(store) == [], "the turn did not wait for it"
    finally:
        released.set()
    await settle(late_stack)
    late_row, = addressed_rows(store)

    #: THE PRE-335 SEQUENCE, BY HAND, on its own store and its own stack built
    #: by the same fixture: the await, then the ruling, then the row.
    with Store.open(tmp_path / "awaited.db") as awaited:
        awaited.set("state", bk.ROOM_STATE_KEY,
                    {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
                    writer="perception.room")
        old = stack_for(awaited, ask=lambda t: decision(q.ADDRESSED_SELF, 0.73))
        from brain.turn.gates import read_room

        asked = await old._addressed_shadow(turn_of(text))
        ruling = old._addressing(turn_of(text), read_room(awaited), T0, WALL, {})
        assert old._addressed_row(asked, turn=turn_of(text), wall=WALL,
                                  ruling=ruling) is True
        awaited_row, = addressed_rows(awaited)

    assert json.dumps(late_row, sort_keys=True) == json.dumps(
        awaited_row, sort_keys=True)


@pytest.mark.asyncio
async def test_THE_LATE_ROW_CARRIES_ITS_OWN_TURNS_LIVE_ANSWER_NOT_A_LATER_ONE(store):
    """**THE HAZARD THE HANDED RULING EXISTS FOR, and the sweep found that the
    byte-equality arm above does not catch it.**

    While the ask sits in its thread the state machine can move: the
    conversation closes, a dismissal lands, another person speaks. A row that
    read `live_answer` at WRITE time would then pair this turn's engine answer
    with a later turn's live answer -- a labelled population whose labels are
    off by one turn, which is worse than an unlabelled one because it reads as
    a sound join. The ruling is handed over at creation for exactly this.

    MUTATION IT REDS: `ruling=self._addressing(...)` recomputed inside the
    task instead of the handed `ruling`. It survives the byte-equality arm --
    the recomputed ruling there is identical, because nothing moved between
    the two calls -- and it reds here, where something did.
    """
    released = threading.Event()

    def blocked_ask(text: str):
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_ROBOT, 0.95)

    stack = stack_for(store, ask=blocked_ask)
    try:
        #: An OPEN conversation: the live path answers "to the robot".
        out = await decide_bounded(stack, "and what about the other one")
        assert out.admit is True
        #: And now it closes, which is what a dismissal or a timeout does
        #: while the ask is still in its thread.
        stack.addressing = addr.closed(T0)
    finally:
        released.set()
    await settle(stack)

    row, = addressed_rows(store)
    assert row["live_answer"] == q.ADDRESSED_ROBOT, (
        "the row took a later state's answer, not its own turn's")


@pytest.mark.asyncio
async def test_A_SUPPRESSED_TURNS_ROW_IS_STILL_WRITTEN_AND_STILL_DISAGREES(store):
    """The turns the gate suppresses are the only ones where the two answers
    differ, so the row has to survive `_apply` RETURNING.

    It is written after `_apply` now instead of before it, which is safe for
    one reason worth stating: the addressing ruling carries no `on_drop`, so
    `_apply` cannot change anything the row reads.

    MUTATION IT REDS: starting the task below the `if stands is not None:
    return stands` -- the natural place to put it -- which silently drops the
    row on every suppressed turn, i.e. on exactly the population 255 is for.
    """
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROBOT, 0.95))
    #: A closed conversation and no name in the utterance: the state machine
    #: overhears, which is the live path saying "not to the robot".
    stack.addressing = addr.closed(T0)

    out = await decide_bounded(stack, "pass me the salt")
    await settle(stack)

    assert out.admit is False, "the live path suppressed this one"
    row, = addressed_rows(store)
    assert row["live_answer"] == q.ADDRESSED_LIVE_NOT_ROBOT
    assert row["chosen"] == q.ADDRESSED_ROBOT, "and the engine disagreed"
    assert stack.addressed_shadow_health()["written"] == 1


@pytest.mark.asyncio
async def test_TWO_OVERLAPPING_TURNS_ARE_TWO_ASKS_AND_INFLIGHT_IS_A_COUNT(store):
    """ONE ASK PER TURN, and `inflight` is a number because turns overlap.

    One task per turn is structural -- one call site, below the three gates'
    returns -- and two turns whose asks are both blocked prove the reading is
    not a 0-or-1 flag by construction: a leak of n tasks has to be a reading
    of n, or the counter cannot find it.

    MUTATION IT REDS: `inflight` as `bool(self.addressed_asks)` or as a
    single-slot field -- both read 1 here, and both would make a leaking
    process indistinguishable from a busy one.
    """
    released = threading.Event()

    def blocked_ask(text: str):
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_ROOM, 0.5)

    stack = stack_for(store, ask=blocked_ask)
    try:
        await decide_bounded(stack, "one")
        await decide_bounded(stack, "two")

        health = stack.addressed_shadow_health()
        assert health["asked"] == 2
        assert health["inflight"] == 2, "two turns, two asks, both in flight"
        assert len({t.get_name() for t in stack.addressed_asks}) == 1
    finally:
        released.set()
    await settle(stack)

    assert len(addressed_rows(store)) == 2
    assert stack.addressed_shadow_health() == {
        "enabled": True, "asked": 2, "written": 2, "failed": 0, "inflight": 0}


# --------------------------------------------------------------------------
# a failed ask writes nothing and counts once
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_AN_ASK_THAT_PRODUCES_NO_ROW_WRITES_NOTHING_AND_COUNTS_FAILED(store):
    """**THE INSTRUMENT'S IDENTITY: every ask ends in `written` or `failed`.**

    A background task nobody awaits is the classic place for a swallowed
    exception, so the counter is the surface and the log line is not. Both
    no-row paths are driven: the ledger write failing, and the writer itself
    raising, which is the one the task's own `except` catches.

    An ask that RAISES is deliberately NOT this case -- 255 turns that into
    the row's `fallback_reason`, a reading it wants kept -- and that row
    counts `written`. The third arm here is what holds those two apart.

    MUTATION IT REDS: counting `written` off the call rather than off the
    row's return (the row writer suppresses its own failures, so an attempt
    reads as a success), and the task's `except` swallowing without counting.
    """
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

    def boom(*a, **k):
        raise RuntimeError("the ledger is unavailable")

    store.append = boom
    out = await decide_bounded(stack, "did you see the game last night")
    await settle(stack)

    assert out.admit is True, "a failed row never costs the turn"
    assert addressed_rows(store) == []
    assert stack.addressed_shadow_health() == {
        "enabled": True, "asked": 1, "written": 0, "failed": 1, "inflight": 0}

    #: THE WRITER ITSELF RAISING, which only the task's own handler can catch.
    second = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

    def raising_row(*a, **k):
        raise RuntimeError("the row writer is broken")

    second._addressed_row = raising_row  # type: ignore[method-assign]
    await decide_bounded(second, "and again")
    await settle(second)

    assert second.addressed_shadow_health()["failed"] == 1
    assert second.addressed_shadow_health()["written"] == 0


@pytest.mark.asyncio
async def test_AN_ASK_THAT_RAISES_IS_A_ROW_AND_COUNTS_WRITTEN(store):
    """255's contract, held across the move: an exception from the engine is
    a READING -- `fallback_reason` names the exception type -- and a reading
    is a row. `failed` is for a turn that produced no row at all, and this is
    the arm that stops the two being conflated."""
    def raises(text: str):
        raise RuntimeError("the engine refused the connection")

    stack = stack_for(store, ask=raises)

    out = await decide_bounded(stack, "say that again")
    await settle(stack)

    assert out.admit is True, "an opinion is never an outage"
    row, = addressed_rows(store)
    assert row["fallback_reason"] == "RuntimeError"
    assert stack.addressed_shadow_health() == {
        "enabled": True, "asked": 1, "written": 1, "failed": 0, "inflight": 0}


@pytest.mark.asyncio
async def test_THE_KNOB_OFF_STARTS_NO_TASK_AND_COUNTS_NOTHING(store):
    """A question nobody asked is not a sample (158's rule), and with the knob
    off there is no task to leak either -- the four counters read as a process
    that has asked nothing, which is what `enabled: false` is beside them
    for."""
    asked: list[str] = []
    stack = stack_for(store, ask=lambda t: asked.append(t), shadow=False)

    await decide_bounded(stack, "what do you make of that")
    await settle(stack)

    assert asked == []
    assert addressed_rows(store) == []
    assert stack.addressed_asks == set()
    assert stack.addressed_shadow_health() == {
        "enabled": False, "asked": 0, "written": 0, "failed": 0, "inflight": 0}


@pytest.mark.asyncio
async def test_THE_KNOB_TURNED_OFF_MID_ASK_WRITES_NO_ROW_AND_COUNTS_ONCE(store, caplog):
    """The one branch inside the task that is not about a failure: the ask
    was put, and by the time it came back the question was switched off.

    **IT IS REACHABLE IN PRODUCTION, WHICH IS WHY IT IS ARMED.** The console
    swaps the whole frozen `GateConfig` on the live stack to make a gate knob
    live (`console/knobs.py`'s `_gate_field`), so the knob can go off between
    the task's creation and its return. `_addressed_shadow` then answers with
    the bare None that means "the question was NOT PUT" and no row is written
    -- a question nobody asked is not a sample (158's rule) -- and the ask
    still counts once, because it was started.

    MUTATION IT REDS: dropping the `if asked is not None` guard in the task,
    which unpacks None, raises inside the handler and reaches the same
    `failed` count by an exception nobody meant.
    """
    released = threading.Event()

    def blocked_ask(text: str):
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_ROOM, 0.61)

    stack = stack_for(store, ask=blocked_ask)
    with caplog.at_level(logging.DEBUG, logger="brain.turn.gates"):
        try:
            await decide_bounded(stack, "did you see the game last night")
            stack.config = dataclasses.replace(stack.config,
                                               addressed_shadow=False)
        finally:
            released.set()
        await settle(stack)

    assert addressed_rows(store) == []
    assert stack.addressed_shadow_health() == {
        "enabled": False, "asked": 1, "written": 0, "failed": 1, "inflight": 0}
    #: **AND IT IS A BRANCH, NOT AN EXCEPTION.** Without the guard the task
    #: unpacks None, raises a TypeError inside its own handler and reaches
    #: the SAME `failed` count -- so the counter alone cannot tell the two
    #: apart and the log line is what does. A knob somebody turned off is not
    #: a defect, and a traceback in the journal for it is a false alarm
    #: somebody reads at 2am.
    assert "the late addressed shadow row raised" not in caplog.text


# --------------------------------------------------------------------------
# shutdown
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_SHUTDOWN_CANCELS_AN_ASK_IN_FLIGHT_AND_LEAVES_NO_PENDING_TASK(store):
    """**PROVED THROUGH THE REAL TEARDOWN, not asserted about it.**

    `Brain.shutdown` is the production path and it is bounded; the gates step
    is above `stop()`, which closes the store the task's last act writes to.
    The cancellation is read off the task itself (`cancelled()`), off the
    stack's set, and off the loop -- a task still pending under this name
    after the teardown IS the leak this arm exists to catch.

    The THREAD is not cancelled and cannot be: the stub is released in the
    `finally` so the test's own worker exits, and in production a decision
    call in flight runs to its own end with its answer dropped.

    MUTATION IT REDS: the `gates` step deleted from `_teardown` (the task
    stays pending and holds a reference to a closed store), or `aclose`
    cancelling without awaiting (the task is still pending when the teardown
    returns).
    """
    from brain.app import Brain, Config

    released = threading.Event()
    entered = threading.Event()

    def blocked_ask(text: str):
        entered.set()
        released.wait(RELEASE_S)
        return decision(q.ADDRESSED_ROOM, 0.61)

    stack = stack_for(store, ask=blocked_ask)
    brain = Brain(Config())
    brain.scheduler = None
    brain._warm_task = None
    brain._warm_resume = None
    brain.gates = stack

    async def stop() -> None:
        return None

    brain.stop = stop  # type: ignore[method-assign]
    try:
        await decide_bounded(stack, "did you see the game last night")
        task, = tuple(stack.addressed_asks)
        #: **THE CANCEL MUST LAND INSIDE THE ASK, WHICH IS THE PRODUCTION
        #: CASE, and it does not do so by itself.** A task cancelled before
        #: its first step never enters its own `try`, so a teardown driven
        #: without this wait proves cancellation of a coroutine that never
        #: ran -- and the arm then cannot see a cancellation miscounted as a
        #: failed ask. Found by 335's mutation sweep, which reported that
        #: mutation unarmed until this wait was added.
        for _ in range(500):
            if entered.is_set():
                break
            await asyncio.sleep(0.01)
        assert entered.is_set(), "the ask never reached its thread"
        assert not task.done()

        await asyncio.wait_for(brain.shutdown(), timeout=5.0)

        assert task.cancelled(), "the ask in flight was not cancelled"
        assert stack.addressed_asks == set(), "the stack still holds it"
        assert addressed_rows(store) == [], "a cancelled ask writes no row"
        pending = [t for t in asyncio.all_tasks()
                   if t.get_name() == ADDRESSED_SHADOW_TASK]
        assert pending == [], f"a shadow ask outlived the teardown: {pending}"
        #: Neither written nor failed: a cancellation is not an answer to the
        #: question, and counting it as either would make the identity lie
        #: about a torn-down process.
        health = stack.addressed_shadow_health()
        assert (health["written"], health["failed"]) == (0, 0)
        assert health["asked"] == 1
    finally:
        released.set()


@pytest.mark.asyncio
async def test_ACLOSE_IS_IDEMPOTENT_AND_RETURNS_WITH_NOTHING_IN_FLIGHT(store):
    """Every step in that teardown must RETURN (task 36 A.2), including the
    two cases with no work: nothing started, and already closed."""
    stack = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.61))

    await asyncio.wait_for(stack.aclose(), timeout=2.0)
    await decide_bounded(stack, "one more")
    await settle(stack)
    await asyncio.wait_for(stack.aclose(), timeout=2.0)

    assert stack.addressed_asks == set()
    assert stack.addressed_shadow_health()["written"] == 1


# --------------------------------------------------------------------------
# /health
# --------------------------------------------------------------------------


def test_HEALTH_CARRIES_THE_FOUR_COUNTERS_UNDER_SOCIAL(store):
    """`/health.social.addressed_shadow`, driven through the real method.

    MUTATION IT REDS: the block left off `social_health` entirely, or hung
    under the moment task's branch (`BRAIN_SOCIAL_MOMENT=0` is this box's
    live value, so a key under that branch is a key nobody can read here).
    """
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = stack_for(store, ask=lambda t: decision(q.ADDRESSED_ROOM, 0.6))
    brain.social_moment_task = None

    block = Brain.social_health(brain)["addressed_shadow"]

    assert block == {"enabled": True, "asked": 0, "written": 0, "failed": 0,
                     "inflight": 0}
    #: The identity a reader checks, stated once here so it is in the arms and
    #: not only in a docstring.
    assert block["asked"] - block["written"] - block["failed"] == block["inflight"]


def test_WITH_NO_GATE_STACK_THE_FOUR_KEYS_ARE_NULL_AND_NOT_ZERO():
    """A process with no gates has not asked zero questions -- it cannot ask
    one. Zeros there are the absent-versus-zero fault this page has already
    been bitten by twice (`leased_ticks`, `camera_heal.readings`), so the keys
    stay and the values go None with a reason."""
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = None

    block = Brain._addressed_shadow_health(brain)

    assert block["reason"] == "no gate stack on this process"
    for key in ("enabled", "asked", "written", "failed", "inflight"):
        assert block[key] is None, key


def test_THE_BLOCK_IS_PUBLISHED_ON_EVERY_BRANCH_OF_SOCIAL_HEALTH():
    """228's conditional-key fault, for 335's block, by AST: a key present on
    only some branches leaves a reader unable to tell "no answer" from "not
    published"."""
    import brain

    src = (pathlib.Path(brain.__file__).parent / "app.py").read_text()
    tree = ast.parse(src)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "social_health")
    returns = [n.value for n in ast.walk(fn)
               if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
    assert len(returns) >= 3, "the three branches: no task, describe, error"
    for dct in returns:
        keys = {k.value for k in dct.keys if isinstance(k, ast.Constant)}
        assert "addressed_shadow" in keys, (
            "a /health.social branch with no addressed_shadow block")
