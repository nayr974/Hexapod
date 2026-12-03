"""BRIEF 610: a thinking pass that reaches for a tool it was not given.

THE DEFECT, read on gx10-1 (read-only): `brain.turn.engine` warned "the model
called 'recall_memory' but this request offered no tools" 26 times on 23 runs
since 11-17, every one an inner-life pass at the engine's eighth tool
iteration. The final tools-free turn's own words were the voice turn's cap
notice ("Finish your reply now ... say plainly that it did not finish"), which
says nothing of a lookup; the model asked for one anyway, and on the three
passes that asked again on 554's one more step the pass's observation ended
in the spoken apology "Sorry, I couldn't finish looking that up." (run
`r325aacd6f816`, 2026-11-23T21:52:30Z: no grammar line, 0 effects), and the
warning was written twice for one pass with no word of which pass it was.

Now a pass's tools-free turns say in their own words that no lookup is
possible and to conclude from what it has; a call that still arrives there
leaves no text in the observation, the pass ending with the prose it gave or
with nothing; the warning is written once per pass, with the tool's name and
the pass's kind. The tool list and the cached prefix are what they were
(decision 70): only the final turn's own message changes.

Driven through the production turn builder (`InnerLife.turn`) and a real
`RunEngine` over a scripted gateway of contract delta types and a SQLite store
in `tmp_path`; nothing here reaches a live store, service or engine.
"""

from __future__ import annotations

import logging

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
KIND = "quiet_pressure"
ARGS = '{"query": "the green light on the top shelf", "kind": "any"}'
#: Literals on purpose, so the module collects (and its arms fail) on the
#: pre-610 code.
NO_LOOKUP = "no lookup is possible now"
CONCLUDE = "conclude from what you already have"
UNFINISHED = "couldn't finish looking that up"


class ScriptedGateway:
    """Pass k of `script` is what the k-th request streams; the last repeats."""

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


def text(t: str) -> TextDelta:
    return TextDelta(text=t)


def registry() -> ToolRegistry:
    async def recall_memory(args, ctx):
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
    """The inner life's own turn for a quiet pass, built by production."""
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: NOW)
    trigger = il.Trigger(kind=KIND, why="working a curiosity",
                         observation="Something you have been turning over: "
                                     "the green light on the top shelf.")
    return il.InnerLife(loop).turn(trigger, research=True)


async def drive(store, script, turn, *, cap: int = 1):
    gateway = ScriptedGateway(script)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(NOW), tools=registry(),
                       max_tool_iterations=cap)
    #: BRIEF 621: a pass runs under the engine's own pass bound; the arms
    #: hold it at `cap` the way they hold the voice bound.
    engine.max_pass_tool_iterations = cap
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    assert run_id is not None
    outcome = await deliver.await_terminal(store, run_id, timeout_s=1.0, poll_s=0.01)
    return gateway, outcome


def content(message) -> str:
    get = message.get if isinstance(message, dict) else (lambda k: getattr(message, k, None))
    return str(get("content") or "")


async def test_the_final_turn_says_no_lookup_is_possible_and_to_conclude(store):
    """Request 1 looks something up; request 2 is the tool loop's final
    tools-free turn, and its own last message says, in plain words, that no
    lookup is possible now and to conclude from what it has. (Pre-610 it was
    the voice turn's cap notice: "Finish your reply now ...".)"""
    gateway, _ = await drive(store, [
        [recall()],
        [text("THOUGHT: it is the mouse charger, and I can let it go.")],
    ], pass_turn(store))
    #: BRIEF 759 (a): the tools-free step still SHOWS the list (the head of
    #: the prompt is unchanged, so it stays cached); nothing on it is run.
    assert [bool(r.tools) for r in gateway.requests] == [True, True]
    last = gateway.requests[-1].messages[-1]
    assert last["role"] == "user"
    said = content(last).lower()
    assert NO_LOOKUP in said and CONCLUDE in said, said
    assert "\n" not in said.strip(), "one line"


@pytest.mark.parametrize("before,observation", [
    ("", ""),
    ("The record disagrees with itself about the light. ",
     "The record disagrees with itself about the light. "),
], ids=["nothing-said", "prose-before-the-call"])
async def test_a_call_on_the_final_turn_leaves_no_call_text_in_the_observation(
        store, before, observation):
    """The final tools-free turn calls (after some prose, or none), and so does
    554's one more step. The observation the pass parses is the prose it gave,
    or nothing: never the call, its arguments, or the spoken apology a voice
    turn ends in (pre-610 the observation ended "Sorry, I couldn't finish
    looking that up.", the live `r325aacd6f816`)."""
    script = [[recall()], [text(before), recall()] if before else [recall()], [recall()]]
    gateway, outcome = await drive(store, script, pass_turn(store))
    assert [bool(r.tools) for r in gateway.requests] == [True, True, True]  # 759 (a)
    assert UNFINISHED not in outcome.text
    assert "recall_memory" not in outcome.text and "green light" not in outcome.text
    assert "{" not in outcome.text
    assert outcome.text == observation
    assert outcome.state in il.DISCHARGING_STATES


async def test_the_warning_is_logged_once_with_the_tool_and_the_pass_kind(store, caplog):
    """Two dropped calls on one pass (the final turn, then the one more step):
    ONE warning, naming the tool and which pass it was."""
    caplog.set_level(logging.WARNING, logger="brain.turn.engine")
    await drive(store, [[recall()], [recall()], [recall()]], pass_turn(store))
    lines = [r.getMessage() for r in caplog.records
             if r.levelno >= logging.WARNING and "offered no tools" in r.getMessage()]
    assert len(lines) == 1, lines
    assert "'recall_memory'" in lines[0]
    assert f"kind={KIND}" in lines[0]
    assert "source=inner_life" in lines[0]


async def test_the_tool_list_and_the_prefix_are_untouched(store):
    """Decision 70: the pass is offered the very list a voice turn is, and
    every request of the pass carries the same head. The final turn is the
    previous request's messages with only its own results and its own one
    message after them; nothing is added to the system position or the
    tools."""
    gateway, _ = await drive(store, [
        [recall()], [recall()],
        [text("THOUGHT: the light is the charger.")],
    ], pass_turn(store), cap=2)
    voice, _ = await drive(store, [[recall()], [text("It's the charger.")]],
                           Turn(text="what's that green light?"), cap=2)
    #: The same pass with its kind taken off: what the head was before 610.
    plain = pass_turn(store)
    if hasattr(plain, "pass_kind"):
        plain.pass_kind = None
    before, _ = await drive(store, [[recall()], [recall()],
                                    [text("THOUGHT: the light is the charger.")]],
                            plain, cap=2)
    offered = [r for r in gateway.requests if r.tools]
    #: BRIEF 759 (a): the final tools-free turn shows the same list too.
    assert len(offered) == 3
    assert all(r.tools == voice.requests[0].tools for r in offered)
    assert [bool(r.tools) for r in gateway.requests] == [True, True, True]
    heads = {repr(r.messages[0]) for r in gateway.requests}
    assert len(heads) == 1, "one system head across the pass"
    assert [r.tools for r in gateway.requests][:2] == [r.tools for r in before.requests][:2]
    assert [repr(r.messages[0]) for r in gateway.requests] == \
        [repr(r.messages[0]) for r in before.requests], "the head is what it was"
    assert [len(r.messages) for r in gateway.requests] == \
        [len(r.messages) for r in before.requests]
    prev, final = gateway.requests[1], gateway.requests[2]
    assert final.messages[:len(prev.messages)] == prev.messages
    tail = final.messages[len(prev.messages):]
    assert [m["role"] for m in tail] == ["assistant", "tool", "user"]
    assert getattr(final, "system", None) == getattr(prev, "system", None)
