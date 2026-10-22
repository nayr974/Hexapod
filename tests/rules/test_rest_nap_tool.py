"""TASK 43 PART B.3: the `rest` tool, the nap the robot can take on request.

Lifted from `RRRobot/brain/reachyd/tools/rest.py`. What these tests pin is the
half that is easy to get wrong and impossible to see in a unit of the tool
alone: the tool does NOT sink `W` when it is called. It arms an intent, and
the sink happens at the run's terminal -- because a run that spoke takes the
LATE `wake("spoke")` reset (`brain/turn/gates.py`, `GateStack.on_terminal`),
which would snap the body awake the instant "okay, night night" finished.
That is the catch the old tool's own docstring names, and the reason its
handshake exists at all.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.tools.rest import DISABLED_NOTE, NOTES, build
from brain.turn import ManualClock, RunState, Turn
from brain.turn.gates import (
    DOZE_INTENT_TTL_S,
    MODE_ENFORCE,
    MODE_OFF,
    REST_DROWSY_AT,
    REST_REST_AT,
    GateConfig,
    GateStack,
)
from brain.turn.turns import Run

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def awake_stack(store, clock, **knobs) -> GateStack:
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    stack = GateStack(
        config=GateConfig(presence_mode=MODE_OFF, floor_mode=MODE_OFF,
                          #: TASK 228: pinned off -- this file is the nap tool's.
                          addressing_mode=MODE_OFF, **knobs),
        store=store,
        clock=clock,
    )
    stack.rest.tick(clock.now())
    assert stack.rest.w == 1.0 and stack.rest.resting is False
    return stack


def a_run(clock) -> Run:
    return Run(
        run_id="r1",
        session_id="reachy",
        turn=Turn(text="go take a nap", trigger="voice", speaker="Ryan"),
        generation=0,
        started_at=clock.now(),
    )


async def tool_call(stack, action: str = "doze") -> dict:
    tool = build(stack.rest)[0]
    assert tool.name == "rest", "the old app's name, carried"
    return await tool.executor({"action": action}, None)


async def test_a_nap_sinks_w_below_rest_at_and_the_next_frame_says_resting(store, clock):
    """The whole of B.3 in one: the tool is called mid-run, the reply lands,
    and the body is asleep -- `W` under `rest_rest_at` and the frame the
    terminal hook hands back reading `resting true`.
    """
    stack = awake_stack(store, clock)

    result = await tool_call(stack, "doze")
    assert result["ok"] is True
    assert result["action"] == "doze"
    assert result["note"] == NOTES["doze"], "the old app's acknowledgement, verbatim"
    assert stack.rest.w == 1.0, "the tool arms; it does not sink (that is the catch)"

    frames = stack.on_terminal(a_run(clock), RunState.FINAL)

    assert stack.rest.w < REST_REST_AT, "the doze went below the resting line"
    assert stack.rest.w == pytest.approx(REST_REST_AT * 0.5), "`rest.py:264`'s target"
    assert stack.rest.resting is True
    assert [f["type"] for f in frames] == ["rest"]
    assert frames[0]["resting"] is True
    assert frames[0]["depth"] == 1.0
    # `rest.py:269`: "the deliberate lie-down sigh (not a startle)".
    assert frames[0]["event"] == "settle"
    assert stack.rest.last_reset_reason == "self-doze:doze"


async def test_without_the_tool_the_same_terminal_wakes_it(store, clock):
    """The control. The late reset is still there for every other run, which
    is why the tool cannot simply lower `W` itself."""
    stack = awake_stack(store, clock)
    stack.rest.w = 0.10
    stack.rest._recompute(clock.now())
    assert stack.rest.resting is True

    stack.on_terminal(a_run(clock), RunState.FINAL)

    assert stack.rest.w == 1.0, "a run that spoke wakes it"
    assert stack.rest.resting is False


async def test_drowsy_only_eases_it_halfway_down_the_ramp(store, clock):
    """`rest.py:264`: 'drowsy' -> `(drowsy + rest_at) / 2` -- "visibly sleepy,
    still awake"."""
    stack = awake_stack(store, clock)
    result = await tool_call(stack, "drowsy")
    assert result["note"] == NOTES["drowsy"]

    stack.on_terminal(a_run(clock), RunState.FINAL)

    assert stack.rest.w == pytest.approx((REST_DROWSY_AT + REST_REST_AT) / 2.0)
    assert stack.rest.resting is False, "half-asleep is not asleep"
    assert stack.rest.depth == pytest.approx(0.5)


async def test_a_stale_intent_is_dropped_and_the_run_wakes_normally(store, clock):
    """`rest.py:251-252`: "a crashed turn's leftover -> ignore". The intent is
    always consumed either way."""
    stack = awake_stack(store, clock)
    await tool_call(stack, "doze")
    clock.advance(DOZE_INTENT_TTL_S + 1.0)

    stack.on_terminal(a_run(clock), RunState.FINAL)

    assert stack.rest.w == 1.0, "the stale doze did not hold"
    assert stack.rest._doze_intent is None, "and it was consumed, not left armed"


async def test_a_sink_never_wakes(store, clock):
    """`rest.py:258-259`: "Only ever LOWERS W -- a sink never wakes"."""
    stack = awake_stack(store, clock)
    stack.rest.w = 0.02
    stack.rest._recompute(clock.now())
    await tool_call(stack, "drowsy")

    stack.on_terminal(a_run(clock), RunState.FINAL)

    assert stack.rest.w == 0.02, "already deeper than the drowsy target: unchanged"


async def test_an_unknown_action_is_a_result_not_an_exception(store, clock):
    """`camera.py:1-11`'s fail-soft rule, which the old tool followed too:
    "a dict with ok=False + reason, never a raised exception"."""
    stack = awake_stack(store, clock)
    result = await tool_call(stack, "hibernate")
    assert result["ok"] is False
    assert "unknown action" in result["error"]
    assert stack.rest._doze_intent is None


async def test_the_model_is_told_when_rest_is_switched_off(store, clock):
    """`tools/rest.py:43`: the note says so, because the model would otherwise
    narrate a nap that never happened."""
    stack = awake_stack(store, clock, rest_mode=MODE_OFF)
    result = await tool_call(stack, "doze")
    assert result["rest_enabled"] is False
    assert result["note"].endswith(DISABLED_NOTE)


async def test_the_tool_is_not_on_the_read_only_surface(store, clock):
    """`tools/rest.py:12-13`: "Families {openai, mcp} (NEVER mcp_ro)"."""
    tool = build(awake_stack(store, clock).rest)[0]
    assert tool.read_only is False
    assert tool.announced is False, "an armed attribute costs nothing to call"
