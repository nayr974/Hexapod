"""Brief 676: a turn of his never ends in silence.

670's bench, "memory 3": a reply with no call that was all reasoning, which
515's filter kept off the voice, so the run ended SILENT and he heard
nothing. gx10-1's store has four of his voice turns like it in fourteen days,
every one with no call, and two more whose reply was tags only.

A run admitted for his voice or web turn that ends having spoken nothing
(every pass reasoning, empty, or tags only), when silence is not what the
gates ruled, gets ONE tools-free answer-now step under the same filter
(670's step, `RunEngine._answer_now`). A second result with no speech ends
SILENT and is counted; there is no third step. His onset cancels it.

The step hands the filtered deliberation back on the assistant message's
`reasoning` field: Tier A runs with `enable_thinking: false`, so its template
pre-closes `<think>` and the deliberation arrives as reply text; on the
`reasoning` field the template renders it inside `<think>`, as thought done.

No date literal, no sleep, no model: doubles ordered by events.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn.gates import SilenceHold
from brain.turn.turns import Turn

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    SESSION,
    Gateway,
    engine_for,
    his_turn,
    judged,
    judgement_done,
    memory_tool,
    spoken,
)

pytestmark = pytest.mark.asyncio

#: Literals, so an arm fails by assertion and not by import on the old tree.
ANSWER_NOW = "Nothing you wrote reached him"
EVENT = "silent_answered"
#: gx10-1, 2026-11-25T04:53:55Z (`r105d0c3f5cb5`), the whole of the reply.
REASONING = ('The user directly greeted me with "Hello robot," so I should keep it simple '
             "and friendly in response. I'm thinking about whether to circle back to my "
             "earlier question about headphones, but I'll keep things short.")
#: 2026-11-19T02:08:39Z (`r315ab44ffea0`), the second all-reasoning result.
REASONING_AGAIN = ("Ryan asked what I'm doing right now, so I'm just hanging out at the desk "
                   "while he's got something small and black in his hand.")
ANSWER = "Hey, Ryan. [EMOTION:happy] Good to see you."
#: 2026-11-22T01:12:57Z (`rec24eb63211a`): the reply was this and nothing else.
TAGS_ONLY = "[EMOTION:sad]"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-676.db") as handle:
        yield handle


def events(store, name: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == name]


def messages_text(req) -> str:
    return json.dumps(req.messages)


def words(text: str) -> list[TextDelta]:
    """Word by word, as a live stream arrives."""
    return [TextDelta(text=w) for w in text.replace(" ", "\0 ").split("\0")]


def rig(store, passes):
    gateway = Gateway(passes, judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    return engine, sink, gateway


def states(sink) -> list[str]:
    return [f["state"] for f in sink.of("run_state")]


# ======================================================================
# the step
# ======================================================================


async def test_an_all_reasoning_first_pass_gets_one_answer_now_step_and_speaks(store):
    engine, sink, gateway = rig(store, [words(REASONING), [TextDelta(text=ANSWER)]])
    await his_turn(engine, "Hello robot.")
    assert len(gateway.requests) == 2, [messages_text(r)[-160:] for r in gateway.requests]
    step = gateway.requests[1]
    assert not step.tools, "the step is tools-free"
    assert step.messages[-1]["role"] == "user" and ANSWER_NOW in step.messages[-1]["content"]
    #: The deliberation goes back on the reasoning channel, never as speech.
    (thought,) = [m for m in step.messages if m.get("role") == "assistant"]
    assert thought["content"] == ""
    assert thought["reasoning"].startswith("The user directly greeted me")
    assert spoken(sink) == ANSWER
    assert states(sink) == ["final"]
    (row,) = events(store, EVENT)
    assert row["cause"] == "reasoning" and row["spoke"] is True


async def test_a_second_all_reasoning_result_ends_silent_is_counted_and_has_no_third(store):
    engine, sink, gateway = rig(store, [words(REASONING), words(REASONING_AGAIN),
                                        [TextDelta(text="a third step")]])
    await his_turn(engine, "Hello robot.")
    assert len(gateway.requests) == 2, "one step, never a third"
    assert spoken(sink) == ""
    assert states(sink) == ["silent"]
    (row,) = events(store, EVENT)
    assert row["cause"] == "reasoning" and row["spoke"] is False


async def test_a_tags_only_reply_gets_the_step(store):
    engine, sink, gateway = rig(store, [[TextDelta(text=TAGS_ONLY)], [TextDelta(text=ANSWER)]])
    await his_turn(engine, "This is how all the violence")
    assert len(gateway.requests) == 2
    assert ANSWER_NOW in messages_text(gateway.requests[1])
    assert spoken(sink).endswith(ANSWER)
    (row,) = events(store, EVENT)
    assert row["cause"] == "tags_only" and row["spoke"] is True


async def test_a_reply_that_spoke_gets_no_step(store):
    engine, _sink, gateway = rig(store, [[TextDelta(text=ANSWER)]])
    await his_turn(engine, "Hello robot.")
    assert len(gateway.requests) == 1
    assert events(store, EVENT) == []


async def test_his_onset_cancels_the_step(store):
    started, never = asyncio.Event(), asyncio.Event()

    async def held():
        started.set()
        await never.wait()
        yield TextDelta(text="never said")

    engine, sink, _gateway = rig(store, [words(REASONING), held])
    await engine.submit(Turn(text="Hello robot.", session_id=SESSION, via="voice"))
    await asyncio.wait_for(started.wait(), 5.0)
    assert engine.on_onset() == 1
    await engine.settle()
    assert states(sink)[-1] == "aborted"
    assert spoken(sink) == ""


# ======================================================================
# a silence the gates ruled gets no step
# ======================================================================


async def test_be_quiet_gets_no_step(store):
    engine, sink, gateway = rig(store, [words(REASONING), [TextDelta(text=ANSWER)]])
    await engine.submit(Turn(text="Be quiet, Reachy.", session_id=SESSION, via="voice",
                             silence_ruled="be_quiet"))
    await engine.settle()
    assert len(gateway.requests) == 1
    assert spoken(sink) == "" and events(store, EVENT) == []


async def test_overheard_gets_no_step(store):
    """A dropped turn (the overheard) has its gate's outcome on it."""
    from brain.turn.why import GateOutcome, RoomSeen

    engine, sink, gateway = rig(store, [words(REASONING), [TextDelta(text=ANSWER)]])
    turn = Turn(text="Not to you.", session_id=SESSION, via="voice")
    turn.gate_outcome = GateOutcome(gate="addressing", reason="addressing:closed",
                                    room=RoomSeen())
    await engine.submit(turn)
    await engine.settle()
    assert len(gateway.requests) == 1
    assert spoken(sink) == "" and events(store, EVENT) == []


async def test_a_refusal_gets_no_step(store):
    engine, sink, gateway = rig(store, [[TextDelta(text="STAY_SILENT")],
                                        [TextDelta(text=ANSWER)]])
    engine.silence = SilenceHold
    await his_turn(engine, "Hello robot.")
    assert len(gateway.requests) == 1
    assert states(sink) == ["silent"]
    assert events(store, EVENT) == []


async def test_a_cancelled_run_gets_no_step(store):
    started, never = asyncio.Event(), asyncio.Event()

    async def held():
        started.set()
        await never.wait()
        yield TextDelta(text="never said")

    engine, sink, gateway = rig(store, [held, [TextDelta(text=ANSWER)]])
    run_id, _adm = await engine.submit(Turn(text="Hello robot.", session_id=SESSION,
                                            via="voice"))
    await asyncio.wait_for(started.wait(), 5.0)
    await engine.abort(SESSION, run_id)
    await engine.settle()
    assert len(gateway.requests) == 1
    assert states(sink)[-1] == "aborted"
    assert events(store, EVENT) == []


async def test_a_run_he_spoke_over_gets_no_step(store):
    started, go = asyncio.Event(), asyncio.Event()

    async def over():
        started.set()
        await go.wait()
        for delta in words(REASONING):
            yield delta

    engine, sink, gateway = rig(store, [over, [TextDelta(text=ANSWER)]])
    await engine.submit(Turn(text="Hello robot.", session_id=SESSION, via="voice"))
    await asyncio.wait_for(started.wait(), 5.0)
    assert engine.on_onset() == 0, "the first pass is not a continuation"
    go.set()
    await engine.settle()
    assert len(gateway.requests) == 1
    assert spoken(sink) == "" and events(store, EVENT) == []


# ======================================================================
# "be quiet" is the gates' ruling, carried on the turn
# ======================================================================


async def test_a_dismissal_the_gate_acts_on_marks_the_turn(store):
    from brain.decision import questions as q

    from tests.rules.test_social_dismissal import decision, stack_for

    stack = stack_for(store, ask=lambda text: decision(q.DISMISSAL_YES, 0.97))
    turn = Turn(text="not now", trigger="voice", speaker="id:Ryan")
    await stack.decide(turn)
    assert turn.silence_ruled == "be_quiet"

    saved = stack_for(store, ask=lambda text: decision(q.DISMISSAL_NO, 0.99))
    other = Turn(text="I'm busy Thursday, remind me", trigger="voice", speaker="id:Ryan")
    await saved.decide(other)
    assert getattr(other, "silence_ruled", None) is None
