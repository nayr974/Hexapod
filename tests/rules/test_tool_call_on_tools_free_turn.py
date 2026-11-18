"""BRIEF 554: a tool call on a turn that offered no tools still ends in a reply.

The live shape (gx10-1's `brain.log`, 19 lines across the rotated logs, the
latest run `r226f57107ff4` at 2026-11-18T16:05:26Z): `brain.turn.engine`
warns "the model called 'web_fetch' but this request offered no tools (an
empty registry, or the tool loop's final tools-free turn)". Before 554 the
call was dropped and the pass's terminal was the run's: whatever the model
had said around the call was the whole reply, and a pass that was only the
call ended SILENT.

Now the dropped call earns ONE more tools-free step whose last message says
no more lookups are available and to answer from what it has; a second call
there ends in a plain spoken line that it could not finish looking that up.
Both causes are driven: the tool loop's final tools-free turn (the cap spent)
and an empty registry (no `tools` field from the first request). The doubles
are a scripted gateway of contract delta types, a real SQLite store in
`tmp_path`, a list sink and a manual clock; nothing here reaches a live store,
service or engine.
"""

from __future__ import annotations

import logging

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn

pytestmark = pytest.mark.asyncio

#: The words the plain line and the step's notice are recognised by. Literals
#: on purpose, so the module collects (and its arms fail) on the pre-554 code.
UNFINISHED = "couldn't finish looking that up"
NOTICE = "No more lookups are available"
ARGS = '{"url": "https://example.com/weather"}'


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


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def of(self, kind: str) -> list[dict]:
        return [f for f in self.frames if f["type"] == kind]

    def spoken(self) -> str:
        """Every `assistant_delta`, joined: what the voice socket hands TTS."""
        return "".join(f["text"] for f in self.of("assistant_delta"))


def fetch() -> ToolCallDelta:
    return ToolCallDelta(id="", name="web_fetch", arguments_json=ARGS)


def text(t: str) -> TextDelta:
    return TextDelta(text=t)


def web_registry() -> ToolRegistry:
    async def web_fetch(args, ctx):
        return {"text": "Sunny, 14 degrees."}

    return ToolRegistry([Tool(
        name="web_fetch", description="fetch a page",
        parameters={"type": "object", "properties": {"url": {"type": "string"}},
                    "additionalProperties": False},
        executor=web_fetch, timeout_s=5.0, family="web")])


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


async def drive(store, script, registry, **kwargs):
    gateway = ScriptedGateway(script)
    sink = Sink()
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink,
                       clock=ManualClock(1_000.0), tools=registry, **kwargs)
    await engine.submit(Turn(text="what's the weather page say?"))
    await engine.settle()
    return gateway, sink


def assert_no_call_text_spoken(sink: Sink) -> None:
    spoken = sink.spoken()
    assert "web_fetch" not in spoken
    assert "example.com" not in spoken and "url" not in spoken


def the_terminal(sink: Sink) -> dict:
    states = sink.of("run_state")
    assert len(states) == 1, states
    return states[0]


# --------------------------------------------------------------------------
# the tool loop's final tools-free turn (the cap spent)
# --------------------------------------------------------------------------


async def test_a_call_on_the_caps_final_turn_gets_one_more_step_and_a_spoken_reply(store):
    """The cap is 1: request 1 calls `web_fetch` and it runs, request 2 is the
    final tools-free turn and calls it AGAIN (the live shape). Request 3 is the
    one more tools-free step, told no more lookups are available, and its
    answer is what he hears. The call's own text never reaches TTS."""
    gateway, sink = await drive(store, [
        [text("Let me check that page. "), fetch()],
        [fetch()],
        [text("It says sunny, fourteen degrees.")],
    ], web_registry(), max_tool_iterations=1)

    assert [bool(r.tools) for r in gateway.requests] == [True, False, False]
    final = gateway.requests[-1]
    last = final.messages[-1]
    assert last["role"] == "user"
    assert NOTICE in last["content"]
    assert "\n" not in last["content"].strip(), "the notice is one line"
    # Nothing in the step's messages asks the model to resume a call it was
    # not offered: no assistant `tool_calls` after the last `tool` result.
    after_tool = final.messages[[m["role"] for m in final.messages].index("tool") + 1:]
    assert not any(m.get("tool_calls") for m in after_tool)
    assert sink.spoken().endswith("It says sunny, fourteen degrees.")
    assert_no_call_text_spoken(sink)
    assert the_terminal(sink)["state"] == "final"


async def test_two_calls_on_tools_free_steps_end_in_the_plain_line(store):
    """The final tools-free turn calls, and so does the one more step: the
    turn ends in the plain line, spoken, and never in silence."""
    gateway, sink = await drive(store, [[fetch()]], web_registry(),
                                max_tool_iterations=1)

    assert [bool(r.tools) for r in gateway.requests] == [True, False, False]
    assert UNFINISHED in sink.spoken()
    assert_no_call_text_spoken(sink)
    terminal = the_terminal(sink)
    assert terminal["state"] == "final"
    assert terminal["reason"] == "lookup-unfinished"
    turns = [r for r in store.query("turns", order="id asc") if r["role"] == "assistant"]
    assert UNFINISHED in turns[-1]["text"], "the line is the turn's own record"


async def test_the_step_and_the_line_are_once_each_no_counter_across_turns(store):
    """No counter caps anything ACROSS turns: a second turn on the same engine
    gets its own one more step, and the line is spoken once per turn."""
    gateway = ScriptedGateway([[fetch()]])
    sink = Sink()
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink,
                       clock=ManualClock(1_000.0), tools=web_registry(),
                       max_tool_iterations=1)
    for _ in range(2):
        await engine.submit(Turn(text="and again?"))
        await engine.settle()
    assert [bool(r.tools) for r in gateway.requests] == [True, False, False] * 2
    assert sink.spoken().count(UNFINISHED) == 2


async def test_a_reply_on_the_final_turn_without_a_call_is_left_alone(store):
    """The control: the final tools-free turn that answers gets no extra step
    and no line -- the 290 shape, byte for byte."""
    gateway, sink = await drive(store, [
        [text("Checking. "), fetch()],
        [text("It is sunny.")],
    ], web_registry(), max_tool_iterations=1)
    assert [bool(r.tools) for r in gateway.requests] == [True, False]
    assert NOTICE not in str(gateway.requests[-1].messages)
    assert UNFINISHED not in sink.spoken()


# --------------------------------------------------------------------------
# an empty registry
# --------------------------------------------------------------------------


@pytest.mark.parametrize("registry", [None, ToolRegistry()], ids=["no-registry", "empty"])
async def test_a_call_on_a_turn_with_an_empty_registry_still_ends_in_a_reply(store, registry):
    """No `tools` field from request 1 (`_tool_specs` is None), and the model
    calls `web_fetch` anyway: pre-554 that pass's terminal was SILENT with
    nothing said."""
    gateway, sink = await drive(
        store, [[text("One moment. "), fetch()], [text("I can't open pages, sorry.")]],
        registry)
    assert [bool(r.tools) for r in gateway.requests] == [False, False]
    step = gateway.requests[-1].messages
    assert NOTICE in step[-1]["content"]
    #: The step is shown what the robot already said, so it is not said twice.
    assert step[-2] == {"role": "assistant", "content": "One moment. "}
    assert sink.spoken() == "One moment. I can't open pages, sorry."
    assert the_terminal(sink)["state"] == "final"


async def test_two_calls_on_an_empty_registry_end_in_the_plain_line(store):
    gateway, sink = await drive(store, [[fetch()]], ToolRegistry())
    assert [bool(r.tools) for r in gateway.requests] == [False, False]
    assert UNFINISHED in sink.spoken()
    assert_no_call_text_spoken(sink)
    assert the_terminal(sink)["reason"] == "lookup-unfinished"


# --------------------------------------------------------------------------
# the warning names the run's source and which cause
# --------------------------------------------------------------------------


async def test_the_warning_keeps_its_line_and_names_source_and_cause(store, caplog):
    caplog.set_level(logging.WARNING, logger="brain.turn.engine")
    await drive(store, [[fetch()], [fetch()], [text("ok")]], web_registry(),
                max_tool_iterations=1)
    await drive(store, [[fetch()], [text("ok")]], ToolRegistry())
    lines = [r.getMessage() for r in caplog.records
             if "offered no tools" in r.getMessage()]
    assert all("(an empty registry, or the tool loop's final tools-free turn)" in m
               for m in lines)
    assert all("source=voice" in m for m in lines)
    causes = [m.rsplit("cause=", 1)[-1] for m in lines]
    assert causes == ["final_tools_free_turn", "empty_registry"]


async def test_a_step_that_says_nothing_at_all_ends_in_the_plain_line(store):
    """Never silence: the step answers with no call and no words, and the run
    had said nothing before it, so the plain line is the reply."""
    gateway, sink = await drive(store, [[fetch()], [text("")]], ToolRegistry())
    assert [bool(r.tools) for r in gateway.requests] == [False, False]
    assert sink.spoken() == "Sorry, I couldn't finish looking that up."
    assert the_terminal(sink)["state"] == "final"


async def test_a_pass_that_answers_after_its_dropped_call_is_its_own_reply(store):
    """The control for the step: words AFTER the dropped call are an answer
    (`tests/golden/test_run_state_machine.py`'s preamble-then-followup), so
    no step is issued and no line is spoken."""
    gateway, sink = await drive(
        store, [[text("Let me look. "), fetch(), text("It is sunny.")]], ToolRegistry())
    assert len(gateway.requests) == 1
    assert sink.spoken() == "Let me look. It is sunny."
    assert UNFINISHED not in sink.spoken()
