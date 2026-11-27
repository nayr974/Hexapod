"""The inner voice reaches vLLM as ambient traffic, not as Ryan's voice.

TWO NAMESPACES SHARE THE WORD "PRIORITY" AND ONLY ONE OF THEM REACHES THE
WIRE. `mind_loop/loop.py:551` submits the proposer turn at **40**, and that is
the ADMISSION priority (`turn/states.py:priority_of`, higher-is-first) which
decides what preempts what inside this process. It is never sent anywhere. The
number vLLM sees is `TurnRequest.priority` (lower-first), and until this test
it came from `RunEngine.priority`, which is built with no `priority=` at
`brain/src/brain/app.py:1527` and therefore defaults to **0**
(`turn/engine.py:439`) -- the same 0 as Ryan's voice turn. One engine serves
both, so the robot's own daydreaming queued at the head of the line beside the
man talking to it.

`warm`, `history_summary`, the appraiser and the `mind.*` faculties all call at
1 (`gateway/gateway.py:71`, `AMBIENT_PRIORITY`). The proposer is the same kind
of work and now says so. The other half of the assertion is the one that
matters as much: an interactive turn must still be 0, because lowering the
engine's default would have demoted Ryan with it.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.gateway import AMBIENT_PRIORITY, INNER_LIFE_WIRE_PRIORITY, TextDelta
from brain.mind_loop import deliver
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn

pytestmark = pytest.mark.asyncio


class RecordingGateway:
    """Every `TurnRequest` the engine put on the wire, in order."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield TextDelta(text="ok")

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


def _engine(store, gateway) -> RunEngine:
    return RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda session_id, frame: None,
        clock=ManualClock(1_000.0),
    )


async def test_the_inner_voice_is_ambient_on_the_wire_and_ryan_is_not(store):
    gateway = RecordingGateway()
    engine = _engine(store, gateway)

    # RYAN. The ordinary interactive turn, through the same engine.
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await engine.drain()

    # THE INNER VOICE. The proposer turn exactly as `MindLoop.run_propose`
    # builds it (`mind_loop/loop.py:564`).
    proposer = deliver.proposer_turn(
        store, now=1_000.0, observation="the room went quiet"
    )
    assert proposer.session_id == deliver.PROPOSER_SESSION
    await engine.submit(proposer)
    await engine.drain()

    assert len(gateway.requests) == 2, "both turns must have reached the wire"
    voice, inner = gateway.requests

    assert voice.priority == 0, (
        "the interactive turn was demoted to "
        f"{voice.priority}; vLLM serves lower-first, so this would put Ryan "
        "behind every ambient call the brain makes"
    )
    assert inner.priority == INNER_LIFE_WIRE_PRIORITY > AMBIENT_PRIORITY, (
        "the inner voice reached vLLM at wire priority "
        f"{inner.priority}; it must be {INNER_LIFE_WIRE_PRIORITY}, behind "
        "the warm of his prefix (BRIEF 665) and still ambient"
    )
    assert voice.priority < inner.priority


async def test_the_engine_default_is_untouched_so_every_other_turn_is_still_zero(
    store,
):
    """The demotion is per-turn, not global.

    `Turn.wire_priority` is None everywhere but the proposer, and a None means
    "whatever the engine was built with". This asserts the field's default and
    the engine's default in the same breath, so a later edit that moves the 1
    onto `RunEngine.__init__` fails here rather than in Ryan's conversation.
    """
    gateway = RecordingGateway()
    engine = _engine(store, gateway)
    assert engine.priority == 0
    assert Turn().wire_priority is None

    for trigger in ("voice", "presence", "iv_proposal_deliver"):
        await engine.submit(Turn(text="x", trigger=trigger, client_msg_id=trigger))
        await engine.drain()

    assert [r.priority for r in gateway.requests] == [0, 0, 0], (
        "a turn that is not the inner voice's proposer must ride the engine's "
        "own priority"
    )
    # The delivery run SPEAKS to Ryan on his own session; it is a foreground
    # turn that happens to have been prompted from inside, and it is deliberate
    # that it is not in the ambient lane.
    assert deliver.deliver_turn(
        {"block": "b", "directive": "d", "run": None}
    ).wire_priority is None


async def test_the_admission_priority_is_not_the_wire_priority(store):
    """The two numbers that share the word, side by side.

    40 is what `loop.py:551` means and it stays in this process; 1 is what vLLM
    is told. A reader who conflates them is the reason this part existed.
    """
    proposer = deliver.proposer_turn(store, now=1_000.0, observation="quiet")
    assert proposer.priority == 40, "the admission priority of `iv_proposal`"
    assert proposer.wire_priority == INNER_LIFE_WIRE_PRIORITY
    assert proposer.priority != proposer.wire_priority
