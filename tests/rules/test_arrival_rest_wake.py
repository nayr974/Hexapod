"""TASK 210 RULING 1, the brain half on the REAL objects: a person arrived.

`tests/rules/test_mind_presence_wakes.py` asks whether the presence job CALLS
the wake, with a spy. This file asks whether the thing it calls actually ends
sleep and puts the awake frame on the wire, against a real `GateStack`, a real
`RestScalar` and a real store -- the two halves of the `Gate.decide`-has-no-
caller lesson, which is that a mechanism and its caller are two claims.

THE THIRD CLAIM IS THE WIRING, and it is the one this project keeps losing:
`tools/box_census.sh` was ruled into every receipt and had no caller for ten
days; `Gate.decide` was green behind a knob nobody called; `MomentTask` was
never constructed. So the last test here reads `app.py`'s own construction of
`MindLoop` by AST and asserts the argument is passed. A test that drove the
closure but not the wiring would be green on a brain that never wakes.
"""

from __future__ import annotations

import ast
import dataclasses
import pathlib
import time as _time

import pytest
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def never_quiet() -> _time.struct_time:
    return _time.struct_time((2026, 9, 6, 12, 0, 0, 6, 249, 0))


def stack_for(store, clock, **knobs) -> GateStack:
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    #: TASK 228: THIS HARNESS IS ABOUT ANOTHER GATE, so it pins the
    #: addressing gate OFF rather than inheriting the live default, which is
    #: `enforce`. 195's lesson in one line: an arm that drives a
    #: mode-selected feature pins its mode, or its coverage is a property of
    #: whatever the tree currently defaults to.
    knobs.setdefault("addressing_mode", MODE_OFF)
    return GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store, clock=clock, localtime=never_quiet,
    )


def force_resting(stack: GateStack) -> None:
    """`tests/golden/test_gates_rest.py`'s own helper, so the two files agree
    on what asleep means. NOT an assignment to `resting`: the scalar's own
    `_recompute` decides it from `w`, which is the production path and the
    reason 171's boundary fixture was wrong (`w == rest_at` is depth 1.0 and
    `resting` still False, a measure-zero point the robot never sits in)."""
    stack.rest.w = 0.05
    stack.rest._recompute(stack.clock.now())
    assert stack.rest.resting is True


# ======================================================================
# 1. the mechanism: `GateStack.wake_now`
# ======================================================================


def test_wake_now_ends_sleep_and_returns_the_awake_frame(store):
    """The three lines 210 factored, driven as the sequence they are."""
    clock = ManualClock(1_000.0)
    stack = stack_for(store, clock)
    force_resting(stack)
    assert stack.rest.resting is True and stack.rest.depth > 0.0

    frame = stack.wake_now("presence")

    assert stack.rest.resting is False, "the robot is awake"
    assert frame is not None, "and the body is told"
    assert frame.get("type") == "rest"
    # THE ROW IS WRITTEN TOO, and not only the frame: `save` is the third line
    # of the sequence and a caller that took the frame without it would leave
    # `state.rest` disagreeing with what the body was just sent.
    rows = store.query("state", where={"key": "rest"})
    assert rows, "wake_now wrote no rest row"


def test_wake_now_writes_the_row_even_when_the_frame_gate_drops_it(store):
    """A SECOND WAKE IN THE SAME BREATH RETURNS NO FRAME, and that is correct:
    `take_frame`'s change gate has nothing new to say. The row is still the
    state, which is why `save` is unconditional in the factored method and why
    a caller must not treat `None` as "nothing happened"."""
    clock = ManualClock(1_000.0)
    stack = stack_for(store, clock)
    force_resting(stack)

    first = stack.wake_now("presence")
    second = stack.wake_now("presence")

    assert first is not None
    assert second is None, "the change gate drops an unchanged frame"
    assert stack.rest.resting is False


def test_the_turn_gate_and_the_event_wake_take_the_same_path(store):
    """Both callers run the same three lines in the same order. The turn gate
    appends the frame to its decision; the event wake pushes it itself. If
    these two ever diverge, one of them is a wake the body never hears about.
    """
    clock = ManualClock(1_000.0)
    stack = stack_for(store, clock)
    force_resting(stack)
    frames: list = []

    # the turn path, as `_early_wake` runs it
    stack._early_wake(type("T", (), {"trigger": "presence"})(), [], frames)
    assert stack.rest.resting is False
    assert len(frames) == 1

    # and the event path, from sleep again, reaching the same state
    force_resting(stack)
    frame = stack.wake_now("presence")
    assert stack.rest.resting is False
    assert frame is not None
    assert frame.get("type") == frames[0].get("type")


def test_rest_mode_off_still_wakes_because_the_scalar_is_the_robots_eyes(store):
    """`MODE_OFF` means the gate does not REFUSE a turn on rest; it does not
    mean the robot stops having a wakefulness. `_early_wake` checks the
    mode for the turn path and the mind loop's wiring is the policy for this
    one, which is stated in `wake_now`'s docstring and asserted here so the
    statement is not only prose."""
    clock = ManualClock(1_000.0)
    stack = stack_for(store, clock, rest_mode=MODE_OFF)
    force_resting(stack)

    stack.wake_now("presence")

    assert stack.rest.resting is False


# ======================================================================
# 2. the wiring, which is the claim a driven mechanism does not make
# ======================================================================


def test_app_passes_the_arrival_wake_into_the_mind_loop():
    """**THE `box_census.sh` LESSON, AS A TEST RATHER THAN A HOPE.**

    `MindLoop.arrival_wake` defaults to None, and a loop built without it is
    the pre-210 robot with every other line of 210 in the tree: perception
    mints the row, the consumer reads it, and nothing wakes. The only thing
    standing between those two states is one keyword in `app.py`.

    Found by AST at the `MindLoop(` construction site rather than by a grep,
    because a grep for `arrival_wake` would match this file, the parameter's
    own declaration and three comments -- and because the site is what must
    carry it, not the name.
    """
    src = (REPO / "brain" / "src" / "brain" / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    sites = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name) and node.func.id == "MindLoop"
    ]
    assert len(sites) == 1, f"app.py builds {len(sites)} MindLoops; expected one"
    passed = {kw.arg for kw in sites[0].keywords}
    assert "arrival_wake" in passed, (
        "app.py builds the mind loop without `arrival_wake`, so task 210's "
        "event wake has no caller and a stranger walking in wakes nothing")
    assert "asleep" in passed, "and the 171 door is still wired beside it"
