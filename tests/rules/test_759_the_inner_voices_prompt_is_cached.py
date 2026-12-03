"""BRIEF 759 (a): what in the mull's prompt changes call to call, and where.

THE DEFECT, read on gx10-1 (read-only, ledger ids 7917555..8382913, the
three days to 2026-12-03T03:06Z): 2,374 completed `reachy-iv` Tier A calls
left 11,362,372 tokens uncached. 72 of them -- every one a pass's tools-free
step (the closing step `RunEngine._close_pass`, or the cap's final turn) --
left 3,232,748 of those, 28%: their `cached_tokens` fell from the previous
step's ~60 K to 0-20,800. The tools-free step sent no `tools` field, and the
chat template renders the tool list at the HEAD of the system message, so
every token after it -- the trunk, the history region, the frame and every
tool result of the pass -- was a different prompt and was prefilled again.

Now a private pass's tools-free step carries the same `tools` field as every
step before it (the model is shown the same words it was shown all pass), and
a call it makes there is still not run: the offer is what `run.tool_specs`
says, and that stays empty. A voice turn's tools-free step is not changed.

Driven through the production turn builder (`InnerLife.turn`) and a real
`RunEngine` over a scripted gateway and a SQLite store in `tmp_path`;
nothing here reaches a live store, service or engine.
"""

from __future__ import annotations

import json

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn

pytestmark = pytest.mark.asyncio

NOW = 1_800_000_000.0
ARGS = '{"query": "the green light on the top shelf", "kind": "any"}'
#: The stated share: two consecutive requests of one pass share at least this
#: much of the later one's bytes as a common prefix (the tools field and the
#: messages, as the template renders them in order). On this fixture's small
#: head the step adds ~10%; on the live ~60 K-token pass it adds ~3%. Pre-759
#: the tools-free step shared only the `{"tools": ` opener.
PREFIX_SHARE = 0.85


class ScriptedGateway:
    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        return self._run(self.script[index])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def recall() -> ToolCallDelta:
    return ToolCallDelta(id="", name="recall_memory", arguments_json=ARGS)


def registry(ran: list) -> ToolRegistry:
    async def recall_memory(args, ctx):
        ran.append(dict(args))
        return {"found": 1, "memories": ["a mouse charger's green light"]}

    return ToolRegistry([Tool(
        name="recall_memory", description="search memory",
        parameters={"type": "object",
                    "properties": {"query": {"type": "string"},
                                   "kind": {"type": "string"}},
                    "additionalProperties": False},
        executor=recall_memory, timeout_s=5.0, family="memory", read_only=True)])


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


def pass_turn(store) -> Turn:
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: NOW)
    trigger = il.Trigger(kind="quiet_pressure", why="working a curiosity",
                         observation="Something you have been turning over: "
                                     "the green light on the top shelf.")
    return il.InnerLife(loop).turn(trigger, research=True)


async def drive(store, script, turn, *, cap: int = 1):
    ran: list = []
    gateway = ScriptedGateway(script)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(NOW), tools=registry(ran),
                       max_tool_iterations=cap)
    engine.max_pass_tool_iterations = cap
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    assert run_id is not None
    outcome = await deliver.await_terminal(store, run_id, timeout_s=1.0, poll_s=0.01)
    return gateway, outcome, ran


def rendered(request) -> str:
    """What the template reads, in its order: the tools, then the messages."""
    return json.dumps({"tools": request.tools}, sort_keys=True) + "".join(
        json.dumps(m, sort_keys=True) for m in request.messages)


def shared(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


async def test_a_pass_s_tools_free_step_carries_the_tools_of_every_step_before_it(store):
    gateway, _outcome, ran = await drive(store, [
        [recall()],
        [TextDelta(text="THOUGHT it is the mouse charger, and I can let it go.")],
    ], pass_turn(store))
    first, final = gateway.requests
    assert first.tools, "the pass is offered its tools"
    assert final.tools == first.tools, (
        "the tools-free step dropped the tools field: the template renders it "
        "at the head, so the whole prompt is prefilled again")
    assert len(ran) == 1


async def test_two_consecutive_requests_of_a_pass_share_a_prefix_of_at_least_the_stated_share(
        store):
    gateway, _outcome, _ran = await drive(store, [
        [recall()],
        [TextDelta(text="THOUGHT it is the mouse charger, and I can let it go.")],
    ], pass_turn(store))
    for before, after in zip(gateway.requests, gateway.requests[1:], strict=False):
        a, b = rendered(before), rendered(after)
        assert shared(a, b) >= PREFIX_SHARE * len(b), (shared(a, b), len(b))
        assert shared(a, b) == len(a), "the earlier request is not whole at the head"


async def test_a_call_on_the_tools_free_step_is_still_not_run(store):
    gateway, outcome, ran = await drive(store, [
        [recall()], [recall()], [recall()],
    ], pass_turn(store))
    assert len(ran) == 1, "only the offered step's call runs"
    assert all(r.tools for r in gateway.requests)
    assert "recall_memory" not in outcome.text


async def test_a_voice_turn_s_tools_free_step_is_unchanged(store):
    gateway, _outcome, _ran = await drive(store, [
        [recall()], [TextDelta(text="It is the mouse charger.")],
    ], Turn(text="what is that green light", session_id="reachy"))
    assert [bool(r.tools) for r in gateway.requests] == [True, False]
