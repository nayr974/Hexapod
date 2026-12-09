"""The tool registry and the engine-driven tool loop, table-driven.

Task 12 Part B: "Tests: table-driven over the loop rules with a stub gateway
that scripts tool calls, including the eight-iteration cap, a timing-out tool,
and a tool that raises."

The rules each test holds are `docs/rules/archive/tools-rrrobot-2026-09-06.md` sections 1 and 2 and
the discrepancies T2 (the cap has no final tools-free turn in RRRobot), T3 (there
is no per-tool timeout at all), T4 (the `tool_calls` row has no result,
duration or error) and T9 (there is no withdraw path), plus
`REWRITE-PLAN.md:431-432` and `docs/contracts/store.md`'s `tool_calls` and
`ledger` shapes.

Everything here is offline: the gateway is a script of contract delta types,
the store is a real SQLite file in `tmp_path` so the rows are asserted against
the real schema, the broadcast sink is a list, and the clock is
`brain.turn.ManualClock`.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence

import pytest
from brain.context import history as history_mod
from brain.gateway import TextDelta, TierUnavailable, ToolCallDelta, UsageDelta
from brain.store import Store
from brain.tools import (
    DEFAULT_PLACEHOLDER,
    SLOW_TOOL_S,
    Tool,
    ToolContext,
    ToolRegistry,
    parse_arguments,
    register_core_families,
)
from brain.turn import MAX_TOOL_ITERATIONS, ManualClock, RunEngine, Turn
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles
# --------------------------------------------------------------------------


class ScriptedGateway:
    """A `ModelGateway` stand-in that scripts one delta list per request.

    `script` is a list of *passes*: pass k is the deltas the k-th
    `stream_turn` call yields, in order. A pass shorter than the number of
    requests made repeats the last one, which is what the cap test needs (the
    model asking for a tool over and over). Every request object is kept, so
    the tests can assert on what carried `tools` and what did not.
    """

    def __init__(self, script, error: Exception | None = None) -> None:
        self.script = [list(p) for p in script]
        self.error = error
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        return self._run(self.script[index] if self.script else [])

    async def _run(self, deltas):
        if self.error is not None:
            raise self.error
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def types(self) -> list[str]:
        return [f["type"] for _, f in self.frames]

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


def text(*parts: str):
    return [TextDelta(text=p) for p in parts]


def call(name: str, args: str = "{}", ident: str = "") -> ToolCallDelta:
    return ToolCallDelta(id=ident, name=name, arguments_json=args)


#: `tests/rules/test_decode_pacing.py`'s opening burst, verbatim: the comma
#: after "of that" is the ninth word, so it clears `FIRST_CUT_MIN_WORDS` and
#: `first_clause_hold` aborts request 1 there.
OPENING = "Sure, I can absolutely take care of all of that, and here is the rest of it. "


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def tool(name: str, executor, *, family: str = "demo", timeout_s: float = 5.0,
         read_only: bool = False, takes: Sequence[str] = ()) -> Tool:
    """A stub tool. **`takes` IS NOT DECORATION (320).**

    The schema is CLOSED, like every real tool's, and since 320
    `ToolRegistry.execute` enforces that -- so a stub that declares no
    properties and is then handed `{"text": "hi"}` is a double disagreeing
    with itself, and the registry refuses the call rather than the arm
    asserting on an executor that never ran. Five arms here were exactly
    that. `takes` names the fields the arm sends, so each stub's schema says
    what the arm hands it.
    """
    return Tool(
        name=name,
        description=f"the {name} tool",
        parameters={"type": "object",
                    "properties": {f: {"type": "string"} for f in takes},
                    "additionalProperties": False},
        executor=executor,
        timeout_s=timeout_s,
        family=family,
        read_only=read_only,
    )


def make_engine(store, gateway, clock, registry=None, **kwargs):
    sink = Sink()
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, clock=clock, tools=registry, **kwargs
    )
    return engine, sink


async def run_turn(engine, text_in: str = "do the thing") -> str:
    """Submit one turn and wait for its drive task to finish.

    `settle` and not `drain`: a tool with a real timeout in it (0.05 s) needs
    wall clock, and the drive task is one of the tasks `_spawn` tracks.
    """
    run_id, _ = await engine.submit(Turn(text=text_in))
    await engine.settle()
    return run_id


def rows(store, table):
    return store.query(table, order="id asc")


def pacing_rows(store) -> list[dict]:
    """`engine._record_pacing`'s rows, oldest first
    (`tests/rules/test_decode_pacing.py:_pacing_rows`, same query)."""
    return [
        json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
        for r in rows(store, "ledger")
        if r["source"] == "gateway"
        and (json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]).get("event")
        == "decode_pacing"
    ]


def tool_loop_rows(store):
    return [
        json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
        for r in rows(store, "ledger")
        if r["source"] == "gateway"
        and (json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]).get("event")
        == "tool_loop"
    ]


# --------------------------------------------------------------------------
# 1. the registry, on its own
# --------------------------------------------------------------------------


async def test_specs_render_the_openai_function_definition():
    """`registry.py:56-58`: `{"type": "function", "function": {...}}`."""

    async def ok(args, ctx):
        return "ok"

    registry = ToolRegistry([tool("look", ok)])
    assert registry.specs() == [
        {
            "type": "function",
            "function": {
                "name": "look",
                "description": "the look tool",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
            },
        }
    ]


async def test_an_empty_registry_renders_none_not_an_empty_list():
    """`registry.py:51-52`: "None if empty so a provider that takes tools=None
    for 'no tools' is happy". The gateway omits a falsy `tools` field."""
    assert ToolRegistry().specs() is None


async def test_read_only_narrows_the_surface():
    """`REWRITE-PLAN.md:471-472`, the inner-voice proposer's family."""

    async def ok(args, ctx):
        return "ok"

    registry = ToolRegistry(
        [tool("look", ok, read_only=True), tool("move", ok, read_only=False)]
    )
    assert [s["function"]["name"] for s in registry.specs()] == ["look", "move"]
    assert [s["function"]["name"] for s in registry.specs(read_only=True)] == ["look"]


async def test_a_family_registers_and_withdraws():
    """`REWRITE-PLAN.md:494-496`: registered only while reachable."""

    async def ok(args, ctx):
        return "ok"

    registry = ToolRegistry()
    registry.register_family("roon", [tool("roon_status", ok, family="roon")])
    assert registry.families() == ("roon",) and "roon_status" in registry
    registry.withdraw_family("roon")
    assert registry.families() == () and registry.specs() is None
    # Withdrawing a family that is not there is not an error: the probe calls
    # this on every failure, including the first.
    registry.withdraw_family("roon")


async def test_two_families_cannot_own_the_same_name():
    """RRRobot's registration is last-write-wins (`registry.py:36-37`) and one
    family silently shadows another. That is a wiring bug, so it raises."""

    async def ok(args, ctx):
        return "ok"

    registry = ToolRegistry([tool("look", ok, family="camera")])
    with pytest.raises(ValueError, match="already registered by family 'camera'"):
        registry.register_family("web", [tool("look", ok, family="web")])


@pytest.mark.parametrize(
    ("arguments_json", "expected", "bad"),
    [
        ("", {}, False),
        ("   ", {}, False),
        ('{"place": "Toronto"}', {"place": "Toronto"}, False),
        ("not json", "not json", True),
        ("[1, 2]", [1, 2], True),
    ],
)
async def test_arguments_are_parsed_and_never_raise(arguments_json, expected, bad):
    parsed, error = parse_arguments(arguments_json)
    assert parsed == expected
    assert (error is not None) is bad


@pytest.mark.parametrize(
    ("name", "executor", "arguments", "error_contains", "timed_out"),
    [
        ("missing", None, "{}", "unknown tool: missing", False),
        ("boom", "raise", "{}", "RuntimeError: kaboom", False),
        ("slow", "hang", "{}", "timed out after 0.05 s", True),
        ("look", "ok", "not json", "arguments are not JSON", False),
    ],
    ids=["unknown", "raises", "times-out", "bad-arguments"],
)
async def test_every_failure_is_a_result_never_an_exception(
    name, executor, arguments, error_contains, timed_out
):
    """`registry.py:7-8`, the initial commit: "Executors NEVER raise into the
    stream: an error becomes a `{"error": ...}` result body the model can
    recover from". T3 adds the timeout, which RRRobot does not have at all."""

    async def raiser(args, ctx):
        raise RuntimeError("kaboom")

    async def hang(args, ctx):
        await asyncio.Event().wait()

    async def ok(args, ctx):
        return "fine"

    registry = ToolRegistry(
        [
            tool("boom", raiser),
            tool("slow", hang, timeout_s=0.05),
            tool("look", ok),
        ]
    )
    result = await registry.execute(name, arguments, ToolContext())
    assert result.error is not None and error_contains in result.error
    assert result.timed_out is timed_out
    assert result.result == {"error": result.error}
    # The model always gets a body it can read.
    assert json.loads(result.content())["error"] == result.error


async def test_the_executor_is_handed_the_arguments_and_the_context():
    seen = {}

    async def echo(args, ctx: ToolContext):
        seen["args"] = dict(args)
        seen["ctx"] = ctx
        return {"said": args["text"]}

    registry = ToolRegistry([tool("echo", echo, timeout_s=3.0, takes=("text",))])
    context = ToolContext(store="S", gateway="G", session_id="reachy", run_id="r1")
    result = await registry.execute("echo", '{"text": "hi"}', context)
    assert seen["args"] == {"text": "hi"}
    assert seen["ctx"].store == "S" and seen["ctx"].gateway == "G"
    assert seen["ctx"].session_id == "reachy" and seen["ctx"].run_id == "r1"
    # The tool's own budget arrives with the call, so a tool that calls a
    # model can hand it on as a deadline instead of inventing one.
    assert seen["ctx"].tool_name == "echo" and seen["ctx"].timeout_s == 3.0
    assert result.ok and result.result == {"said": "hi"}
    assert result.content() == '{"said": "hi"}'


async def test_a_string_result_passes_through_unquoted():
    """`engine.py:1715-1718`: a string result is the tool message body."""

    async def prose(args, ctx):
        return "the kitchen light is on"

    registry = ToolRegistry([tool("say", prose)])
    result = await registry.execute("say", "{}")
    assert result.content() == "the kitchen light is on"


async def test_a_cancellation_that_is_not_the_timeout_is_re_raised():
    """An aborted run is not a tool result."""
    started = asyncio.Event()

    async def hang(args, ctx):
        started.set()
        await asyncio.Event().wait()

    registry = ToolRegistry([tool("hang", hang, timeout_s=30.0)])
    task = asyncio.ensure_future(registry.execute("hang", "{}"))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


# --------------------------------------------------------------------------
# 2. the loop in the engine
# --------------------------------------------------------------------------


def echo_registry(calls: list | None = None, **kwargs) -> ToolRegistry:
    """One `look` tool that records what it was called with."""
    seen = calls if calls is not None else []

    async def look(args, ctx):
        seen.append(dict(args))
        return {"saw": "a kitchen", "n": len(seen)}

    #: 320: the arms below hand `look` a `where` or a `what`; its schema says
    #: so, because the registry now enforces the closed schema it declares.
    kwargs.setdefault("takes", ("where", "what"))
    return ToolRegistry([tool("look", look, **kwargs)])


async def test_no_tools_means_no_tools_field_on_the_request(store, clock):
    """The flip probe's question, answered on this side of the wire.

    `bench/11/addendum/flip/probe-hold.txt` recorded Tier A finishing with
    `finish_reason: "tool_calls"` on a request that offered none. It is not
    the brain sending an empty `tools`: an empty registry renders `None` and
    `gateway._body` omits the field. Both halves are asserted here.
    """
    gateway = ScriptedGateway([text("hello")])
    for registry in (None, ToolRegistry()):
        engine, _ = make_engine(store, gateway, clock, registry)
        await run_turn(engine)
    assert [r.tools for r in gateway.requests] == [None, None]

    from brain.gateway.gateway import _body
    from brain.gateway.types import TierConfig

    body = _body(TierConfig(base_url="http://x", served_model_name="tier-a"),
                 gateway.requests[0], stream=True)
    assert "tools" not in body


async def test_one_call_runs_and_the_turn_continues(store, clock):
    """The loop step (`engine.py:1220-1231`): execute, append the assistant
    tool-call message and the tool result message, re-open the stream."""
    seen: list[dict] = []
    gateway = ScriptedGateway(
        [
            [*text("Let me look."), call("look", '{"where": "kitchen"}', "c1")],
            text("I see a kitchen."),
        ]
    )
    engine, sink = make_engine(store, gateway, clock, echo_registry(seen))
    run_id = await run_turn(engine)
    assert seen == [{"where": "kitchen"}]
    assert len(gateway.requests) == 2
    # Request 2 carries the transcript: the assistant message with the call,
    # then the tool result. `cortex_resident.py:168-172`, one assistant
    # message with the pre-tool text AND the calls.
    messages = list(gateway.requests[1].messages)
    assert messages[-2] == {
        "role": "assistant",
        "content": "Let me look.",
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "look", "arguments": '{"where": "kitchen"}'},
            }
        ],
    }
    assert messages[-1]["role"] == "tool" and messages[-1]["tool_call_id"] == "c1"
    assert json.loads(messages[-1]["content"]) == {"saw": "a kitchen", "n": 1}
    # Both requests were offered the tool; the terminal is one FINAL frame.
    assert all(r.tools for r in gateway.requests)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert sink.of("run_state")[0]["run_id"] == run_id


async def test_two_calls_in_one_iteration_are_one_assistant_message(store, clock):
    """`cortex_resident.py:168-169`: ALL of this iteration's tool_calls, with
    unique ids. Parallel calls in one iteration are the normal case."""
    order: list[str] = []

    async def a(args, ctx):
        order.append("a")
        return "A"

    async def b(args, ctx):
        order.append("b")
        return "B"

    registry = ToolRegistry([tool("a", a), tool("b", b)])
    gateway = ScriptedGateway(
        [[*text("checking"), call("a", "{}"), call("b", "{}")], text("done")]
    )
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert order == ["a", "b"]
    messages = list(gateway.requests[1].messages)
    assistant = messages[-3]
    assert [c["function"]["name"] for c in assistant["tool_calls"]] == ["a", "b"]
    # Empty ids collide (`cortex_resident.py:170`), so the fallback is unique
    # within the iteration AND across the turn's iterations.
    ids = [c["id"] for c in assistant["tool_calls"]]
    assert ids == ["call_1_0", "call_1_1"]
    assert [m["tool_call_id"] for m in messages[-2:]] == ids
    assert [f["name"] for f in sink.of("tool_call")] == ["a", "b"]


async def test_the_eight_iteration_cap_ends_in_a_turn_without_tools(store, clock):
    """`REWRITE-PLAN.md:431-432` and T2, the rule RRRobot never implemented.

    Both of its loops fall out of the `for` and finalize with whatever was
    spoken (`engine.py:1232-1235`, `cortex_resident.py:188`). Here the cap
    issues one more request with NO `tools` field, so the model has to answer.
    """
    seen: list[dict] = []
    # Every pass asks for the tool again; the last scripted pass repeats.
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    engine, sink = make_engine(store, gateway, clock, echo_registry(seen))
    await run_turn(engine)
    assert len(seen) == MAX_TOOL_ITERATIONS == 8
    # Eight requests with tools, then exactly one without -- and, because
    # that one calls the tool again, brief 554's one more tools-free step.
    assert len(gateway.requests) == 10
    assert [bool(r.tools) for r in gateway.requests] == [True] * 8 + [False, False]
    row = tool_loop_rows(store)[0]
    assert row["iterations"] == 8 and row["calls"] == 8
    assert row["cap_hit"] is True and row["final_no_tools"] is True
    assert row["max_iterations"] == 8
    assert [f["state"] for f in sink.of("run_state")] == ["final"]


async def test_the_cap_is_a_knob(store, clock):
    seen: list[dict] = []
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    engine, _ = make_engine(
        store, gateway, clock, echo_registry(seen), max_tool_iterations=2
    )
    await run_turn(engine)
    assert len(seen) == 2
    # The cap's final turn, then brief 554's one more step (it calls again).
    assert [bool(r.tools) for r in gateway.requests] == [True, True, False, False]


async def test_THE_CAPPED_FINAL_PASS_IS_TOLD_THE_BUDGET_IS_GONE(store, clock):
    """**TASK 290 STEP 3: HE WAS NEVER TOLD IT HAD FAILED.**

    On 2026-10-26 the robot spent all eight calls failing to play music and
    its reply ended "It won't take the browse path either. One more." There
    was no ninth call -- `cap_hit: true`, `final_no_tools: true`, ledger
    3127492 (results 290 section 1.5) -- and the last thing Ryan heard was
    the robot about to try again. The loop's shape was right; what was
    missing is that "no `tools` field" is not a sentence, so a model that
    cannot see the cap writes a promise it cannot keep.

    The notice rides on the LAST request, after the tool results of the
    iteration that spent the cap, and it names the number so the model is
    not told a bound it cannot check.
    """
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    engine, _ = make_engine(store, gateway, clock, echo_registry(),
                            max_tool_iterations=2)
    await run_turn(engine)

    #: The cap's final turn is the FIRST tools-free request; the one after it
    #: is brief 554's step, there because this script calls on every pass.
    final = next(r for r in gateway.requests if not r.tools)
    assert bool(final.tools) is False
    last = final.messages[-1]
    assert last["role"] == "user"
    assert "all 2 tool calls" in last["content"]
    assert "did not finish" in last["content"]
    #: It lands after the tool results, not before them: a notice the model
    #: reads before the result it is about is a different instruction.
    assert final.messages[-2]["role"] == "tool"


async def test_THE_NOTICE_IS_ABSENT_FROM_EVERY_REQUEST_THAT_STILL_HAS_TOOLS(
    store, clock
):
    """**THE CONTROL, AND IT IS THE HALF THAT COULD GO WRONG QUIETLY.** A
    notice appended one lap early tells a model with six calls left that it
    has none, which would cost the robot the tools it still had. Driven on
    the laps before the cap and on a turn that never reaches it."""
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    engine, _ = make_engine(store, gateway, clock, echo_registry(),
                            max_tool_iterations=3)
    await run_turn(engine)
    with_tools = [r for r in gateway.requests if r.tools]
    assert len(with_tools) == 3
    for request in with_tools:
        assert not any("tool calls for this turn" in str(m.get("content") or "")
                       for m in request.messages)

    #: And a turn that stops asking for tools of its own accord gets none.
    gateway2 = ScriptedGateway([[*text("."), call("look", "{}")], [*text("done")]])
    engine2, _ = make_engine(store, gateway2, clock, echo_registry())
    await run_turn(engine2)
    assert not any("tool calls for this turn" in str(m.get("content") or "")
                   for r in gateway2.requests for m in r.messages)


@pytest.mark.parametrize(
    ("kind", "expect_error"),
    [("timeout", "timed out after 0.05 s"), ("raises", "RuntimeError: kaboom")],
)
async def test_a_failing_tool_is_a_result_string_not_an_exception(
    store, clock, kind, expect_error
):
    """Plan 432, "Tool errors are results, never exceptions", and T3's timeout.

    The turn reaches FINAL, the model is handed the error as the tool message,
    and the `tool_calls` row carries it in the `error` column.
    """

    async def slow(args, ctx):
        await asyncio.sleep(3600)

    async def raiser(args, ctx):
        raise RuntimeError("kaboom")

    registry = ToolRegistry(
        [tool("t", slow if kind == "timeout" else raiser, timeout_s=0.05)]
    )
    gateway = ScriptedGateway([[call("t", "{}", "c1")], text("never mind then")])
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    tool_message = list(gateway.requests[1].messages)[-1]
    assert expect_error in json.loads(tool_message["content"])["error"]
    (row,) = rows(store, "tool_calls")
    assert row["name"] == "t" and expect_error in row["error"]
    assert row["result"] == {"error": row["error"]}


async def test_a_family_withdrawn_mid_turn_answers_instead_of_raising(store, clock):
    """T9. RRRobot has no withdraw path at all; here the model may hold a
    definition for a tool that has just gone, and the answer is a result."""
    registry = ToolRegistry()

    async def status(args, ctx):
        raise AssertionError("the withdrawn executor must never run")

    registry.register_family("roon", [tool("roon_status", status, family="roon")])
    gateway = ScriptedGateway([[call("roon_status", "{}", "c1")], text("music is off")])
    engine, sink = make_engine(store, gateway, clock, registry)

    # The probe fails while the first request is in flight: the turn's specs
    # were rendered before this call and still name the tool.
    original = gateway.stream_turn

    def withdraw_then_stream(req):
        if len(gateway.requests) == 0:
            registry.withdraw_family("roon")
        return original(req)

    gateway.stream_turn = withdraw_then_stream
    await run_turn(engine)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert gateway.requests[0].tools and [
        s["function"]["name"] for s in gateway.requests[0].tools
    ] == ["roon_status"]
    # ... and request 2 STILL offers it, because the specs are rendered once
    # per turn and not once per request: the surface the model was given must
    # not change under it mid-turn. Which is exactly why a withdrawn tool has
    # to be answerable rather than raise -- the model can ask again.
    assert gateway.requests[1].tools == gateway.requests[0].tools
    tool_message = list(gateway.requests[1].messages)[-1]
    assert json.loads(tool_message["content"]) == {"error": "unknown tool: roon_status"}
    (row,) = rows(store, "tool_calls")
    assert row["error"] == "unknown tool: roon_status"


async def test_the_tool_calls_rows_carry_the_contract_columns(store, clock):
    """`docs/contracts/store.md`: `run_id, name, arguments, result, ms, error`.

    T4: RRRobot's row is `run_id, session_id, name, args, created_at` with
    `args` the 80-character console preview -- no result, no duration, no
    error. All three are new, and they are what the slice's timings come from.
    """
    gateway = ScriptedGateway(
        [[call("look", '{"where": "kitchen"}', "c1")], text("a kitchen")]
    )
    engine, _ = make_engine(store, gateway, clock, echo_registry())
    run_id = await run_turn(engine)
    (row,) = rows(store, "tool_calls")
    assert row["run_id"] == run_id
    assert row["name"] == "look"
    # The store owns the json encoding in both directions, so these come back
    # as Python values and NOT as the console's `k=v` preview.
    assert row["arguments"] == {"where": "kitchen"}
    assert row["result"] == {"saw": "a kitchen", "n": 1}
    assert isinstance(row["ms"], int) and row["ms"] >= 0
    assert row["error"] is None
    assert row["writer"] == "brain.turn"


async def test_one_tool_loop_ledger_row_per_turn_that_was_offered_tools(store, clock):
    gateway = ScriptedGateway([[call("look", "{}")], text("done")])
    engine, _ = make_engine(store, gateway, clock, echo_registry())
    run_id = await run_turn(engine)
    (row,) = tool_loop_rows(store)
    assert row == {
        "event": "tool_loop",
        "run_id": run_id,
        "session_id": "reachy",
        "tools_offered": 1,
        "iterations": 1,
        "calls": 1,
        "ms": row["ms"],
        "cap_hit": False,
        "final_no_tools": False,
        # The 6.1 additions of 2026-09-06: how many of the turn's calls arrived
        # with `arguments` that would not parse (task 12 Part E, turn 6).
        "truncated": 0,
        "max_iterations": 8,
        # TASK 73 PART A.1, the two fields the refutation named. `iterations
        # 0, calls 0` was the same row for a turn the model never asked a tool
        # of and a turn whose ask this engine dropped, and request 1's finish
        # reason was lost on the hold path (its usage block never arrives
        # after the abort). Each is driven in
        # `tests/rules/test_promise_without_call_record.py`; they appear here
        # because this assertion is exact, and a key added to the writer has
        # to fail it rather than pass silently.
        #
        # `None` is "a scripted gateway resolves no `ledger_extra`", the same
        # reading a provider that sends no finish reason leaves behind -- and
        # it is not `stop`.
        "tool_deltas_seen": 1,
        "tool_deltas_dropped": 0,
        "request1_finish_reason": None,
        # TASK 104 ITEM 4. `brain.context.history.opens_with_promise(run.text)`
        # -- the LIVE fold predicate -- on the reply this turn spoke, so the
        # promise-without-a-call rate stops needing a pass over `turns.text`.
        # `"done"` does not open with a promise, and the sibling below drives
        # the `True` side through this same engine.
        "opens_with_promise": False,
        # TASK 177. Zero on an ordinary turn, and the exactness of this
        # assertion is what made the key announce itself: adding it to the
        # writer reddened this test, which is the behaviour the comment above
        # asks for. The non-zero side is driven in
        # `test_A_READ_ONLY_TURN_IS_OFFERED_EVERYTHING_AND_MAY_RUN_ONLY_THE_READERS`.
        "refused_read_only": 0,
    }


async def test_the_row_says_the_reply_opened_with_a_promise(store, clock):
    """TASK 104 ITEM 4, the True side, through the real engine.

    The shape is one of results 104 §2's seven: the model emits one of
    `prompts/TOOLS.md`'s own worked placeholder lines, finishes, and never asks
    for a tool. `opens_with_promise true` beside `calls 0` is the fault, and
    before this field the only way to count it was to re-run a text predicate
    over Ryan's conversation.
    """
    gateway = ScriptedGateway([text("Let me take a look.")])
    engine, _ = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine)
    (row,) = tool_loop_rows(store)
    assert row["opens_with_promise"] is True
    assert row["calls"] == 0 and row["tool_deltas_seen"] == 0, \
        "the model never asked -- which is the whole fault"
    # and the field is the predicate, not a guess at it: a reply that answers
    # is False on the same path with the same zero `calls`.
    assert history_mod.opens_with_promise("Let me take a look.") is True


async def test_a_turn_that_used_no_tool_still_writes_the_row(store, clock):
    """So "the registry was live and the model used nothing" is queryable."""
    gateway = ScriptedGateway([text("no tool needed")])
    engine, _ = make_engine(store, gateway, clock, echo_registry())
    await run_turn(engine)
    (row,) = tool_loop_rows(store)
    assert row["iterations"] == 0 and row["calls"] == 0 and row["tools_offered"] == 1
    assert rows(store, "tool_calls") == []


async def test_a_turn_with_no_registry_writes_no_row(store, clock):
    gateway = ScriptedGateway([text("hello")])
    engine, _ = make_engine(store, gateway, clock, None)
    await run_turn(engine)
    assert tool_loop_rows(store) == []


async def test_the_tool_call_frame_precedes_the_post_tool_deltas(store, clock):
    """Contract 4.4, and `engine.py:1207-1209`: "broadcast first so the chip
    shows during execution". `args` is the one-line preview, not the payload."""
    order: list[str] = []

    async def look(args, ctx):
        order.append("executed")
        return "ok"

    registry = ToolRegistry([tool("look", look, takes=("where",))])
    gateway = ScriptedGateway(
        [[*text("Let me look."), call("look", '{"where": "kitchen"}')], text(" A kitchen.")]
    )
    engine, sink = make_engine(store, gateway, clock, registry)
    run_id = await run_turn(engine)
    kinds = [t for t in sink.types() if t in ("assistant_delta", "tool_call", "run_state")]
    assert kinds == ["assistant_delta", "tool_call", "assistant_delta", "run_state"]
    assert sink.of("tool_call") == [
        {
            "type": "tool_call",
            "run_id": run_id,
            "name": "look",
            "args": "where='kitchen'",
        }
    ]
    assert order == ["executed"]


async def test_a_provider_error_is_not_a_tool_result(store, clock):
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 2: a dead engine is a run
    failure."""
    gateway = ScriptedGateway([], error=TierUnavailable("tier a is down", tier="a"))
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    # BRIEF 534: a WEB turn, because his voice turn that fails before any
    # audio now ends in `LOST_LINE` (`test_534_...`); the rule here is the
    # loop's, not the recovery's.
    await engine.submit(Turn(text="do the thing", trigger="web", via="web"))
    await engine.settle()
    assert [f["state"] for f in sink.of("run_state")] == ["error"]
    assert rows(store, "tool_calls") == []


async def test_the_specs_are_rendered_once_per_turn(store, clock):
    """A family that registers and withdraws at runtime cannot be cached at
    build (`cortex_resident.py:111`), and re-rendering per REQUEST would let
    the offered surface change under the model mid-turn."""
    registry = echo_registry()
    gateway = ScriptedGateway([[call("look", "{}")], text("done")])
    engine, _ = make_engine(store, gateway, clock, registry)
    calls = {"n": 0}
    real = registry.specs

    def counting(**kwargs):
        calls["n"] += 1
        return real(**kwargs)

    registry.specs = counting
    await run_turn(engine)
    assert calls["n"] == 1
    assert gateway.requests[0].tools == gateway.requests[1].tools


async def test_a_broken_registry_costs_the_turn_its_tools_and_nothing_else(store, clock):
    class Broken(ToolRegistry):
        def specs(self, **kwargs):
            raise RuntimeError("the integration exploded")

    gateway = ScriptedGateway([text("hello anyway")])
    engine, sink = make_engine(store, gateway, clock, Broken())
    await run_turn(engine)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert gateway.requests[0].tools is None


# --------------------------------------------------------------------------
# 3. the hold mode, which is what the robot runs today
# --------------------------------------------------------------------------


async def test_a_tool_call_in_the_hold_mode_continuation_resumes_with_no_new_hold(
    store, clock
):
    """Task 11's addendum flipped `BRAIN_DECODE_PACING` to `first_clause_hold`.

    The rule this slice takes, and the reason: a tool call ends the current
    request normally, the tool runs, and the continuation after tools resumes
    on the CONTINUOUS path. The turn's first audible clause is already out by
    then, so a second four-second hold would land in the middle of a sentence,
    and the messages now end in a `tool` message, which is not something
    `continue_final_message` can resume.
    """
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    gateway = ScriptedGateway(
        [
            # request 1: aborted at the first clause boundary. The comma
            # after "of that" is the ninth word, so it clears the speaker's
            # eight-word floor (`pacing.FIRST_CUT_MIN_WORDS`) -- the same
            # opening `tests/rules/test_decode_pacing.py` uses.
            text(OPENING),
            # request 2, the continuation: it asks for the tool.
            [*text("one moment."), call("look", "{}", "c1")],
            # request 3: after the tool, and NOT a continuation.
            text(" The kitchen light is on."),
        ]
    )
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        echo_registry(),
        pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert len(gateway.requests) == 3
    # Requests 1 and 2 are the hold mode's pair; request 2 continues request
    # 1's text in place.
    assert gateway.requests[0].continue_final_message is False
    assert gateway.requests[1].continue_final_message is True
    # Request 3 is a fresh request carrying the tool transcript, with no
    # `continue_final_message` and no second hold.
    assert gateway.requests[2].continue_final_message is False
    assert gateway.requests[2].max_tokens == engine.max_tokens
    messages = list(gateway.requests[2].messages)
    assert messages[-2]["role"] == "assistant" and messages[-2]["tool_calls"]
    # The assistant message carries only THIS pass's text, so the clause the
    # speaker already said is not in it twice.
    assert messages[-1]["role"] == "tool"
    assert all(r.tools for r in gateway.requests)
    (loop_row,) = tool_loop_rows(store)
    assert loop_row["iterations"] == 1 and loop_row["calls"] == 1


async def test_the_hold_mode_without_tools_is_unchanged(store, clock):
    """Two requests and no more, exactly as task 11's addendum left it."""
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    gateway = ScriptedGateway([text(OPENING), text("it is on.")])
    engine, _ = make_engine(
        store, gateway, clock, None, pacing=pacing, speech_progress=lambda sid: progress
    )
    await run_turn(engine)
    assert len(gateway.requests) == 2
    assert [r.tools for r in gateway.requests] == [None, None]


# --------------------------------------------------------------------------
# 7. the 6.1 additions of 2026-09-06: the watchdog across a tool, the spoken
#    backstop, and task 12 Part E's turn 6
# --------------------------------------------------------------------------


def slow_tool(rounds, *, name: str = "ponder", placeholder: str = "",
              expected_s: float = 0.0, on_call=None, **kwargs):
    """A tool that waits on each event in `rounds`, ticking `ctx.progress`.

    `expected_s` is the announce rule's input (task 12, closing addition 3):
    over `SLOW_TOOL_S` the engine speaks a line for it. `on_call` is a hook
    run when the executor starts, which is how the hold test stands in for the
    voice session marking the placeholder's first audio.
    """

    async def ponder(args, ctx):
        if on_call is not None:
            on_call()
        for gate in rounds:
            await gate.wait()
            ctx.progress()
        return {"thought": "steel"}

    return ToolRegistry(
        [
            Tool(
                name=name,
                description=f"the {name} tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                executor=ponder,
                timeout_s=kwargs.get("timeout_s", 5.0),
                family="demo",
                expected_s=expected_s,
                placeholder=placeholder,
            )
        ]
    )


async def test_a_running_tool_keeps_the_run_watched_and_its_ticks_re_arm_it(store, clock):
    """The 6.1 additions, engine half.

    Before this the streaming path's `finally` disarmed the watchdog and the
    tool loop re-armed it only after the whole iteration's calls had returned,
    so a run was UNWATCHED for the entire time a tool ran -- which is also why
    task 12 Part C's reading ("the 120 s watchdog caps every tool") was wrong.
    The watchdog is armed across execution now, and `ctx.progress` is how a
    tool that is still producing says so: `deep_think` calls it on every delta
    of its own streamed Tier A call, thinking deltas included.
    """
    rounds = [asyncio.Event() for _ in range(3)]
    gateway = ScriptedGateway([[call("ponder", "{}", "c1")], text("Steel, then.")])
    engine, sink = make_engine(store, gateway, clock, slow_tool(rounds))
    run_id, _ = await engine.submit(Turn(text="think about the bridge"))
    await engine.drain()

    for gate in rounds:
        clock.advance(119.0)  # 357 s of tool, in three ticks
        await engine.drain()
        assert sink.of("run_state") == [], "a ticking tool is not a stalled provider"
        gate.set()
        await engine.drain()

    await engine.settle()
    assert sink.of("run_state") == [
        {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}
    ]
    assert [d["text"] for d in sink.of("assistant_delta")] == ["Steel, then."]


async def test_a_tool_that_reports_nothing_for_the_watchdogs_window_aborts_the_run(
    store, clock
):
    """The bound is real, and it is the one 6.1 names: 120 s of no event."""
    gate = asyncio.Event()

    async def stuck(args, ctx):
        await gate.wait()
        return "far too late"

    registry = ToolRegistry([tool("stuck", stuck, timeout_s=30.0)])
    gateway = ScriptedGateway([[call("stuck", "{}", "c1")], text("never")])
    engine, sink = make_engine(store, gateway, clock, registry)
    # BRIEF 534: a WEB turn; his voice turn stalled before any audio gets
    # `LOST_LINE` instead of the abort (`test_534_...`).
    run_id, _ = await engine.submit(Turn(text="do it", trigger="web", via="web"))
    await engine.drain()

    clock.advance(119.0)
    await engine.drain()
    assert sink.of("run_state") == []

    clock.advance(2.0)
    await engine.drain()
    assert sink.of("run_state") == [
        {"type": "run_state", "run_id": run_id, "state": "aborted", "reason": "stall-timeout"}
    ]
    gate.set()
    await engine.settle()


async def test_a_slow_tool_speaks_its_placeholder_when_the_turn_said_nothing(store, clock):
    """`prompts/TOOLS.md` asks the MODEL for the placeholder; this is the
    dead-air backstop for the turn that did not give one -- task 12 Part E's
    turn 6, which called `deep_think` with nothing said and then went quiet."""
    registry = slow_tool([], placeholder="Let me think about that properly.")
    gateway = ScriptedGateway([[call("ponder", "{}", "c1")], text("Steel, on balance.")])
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == [
        "Let me think about that properly.",
        "Steel, on balance.",
    ]
    # The model is shown the words the robot said, so it does not say them again.
    assistant = list(gateway.requests[1].messages)[-2]
    assert assistant["content"] == "Let me think about that properly."


async def test_the_models_own_lead_keeps_the_backstop_quiet(store, clock):
    """"Only before the FIRST tool call of a turn", and only if there was none."""
    registry = slow_tool([], placeholder="Let me think about that properly.")
    gateway = ScriptedGateway(
        [[*text("One moment."), call("ponder", "{}", "c1")], text(" Steel.")]
    )
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == ["One moment.", " Steel."]


async def test_a_fast_tool_speaks_nothing(store, clock):
    """The three memory writes are one local SQLite insert each and are not
    announced -- `prompts/TOOLS.md` says so in the same words ("Skip it for
    the instant ones") -- and an engine that invented a line for them would be
    narrating its own bookkeeping."""
    gateway = ScriptedGateway([[call("look", "{}", "c1")], text("The light is on.")])
    engine, sink = make_engine(store, gateway, clock, echo_registry())
    assert echo_registry().get("look").announced is False
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == ["The light is on."]


async def test_expected_s_over_one_second_is_what_earns_a_placeholder(store, clock):
    """**Task 12, closing addition 3, the whole rule.** The decision: "any
    tool whose expected time exceeds one second (camera, deep_think, web) gets
    the spoken placeholder from the rules before it runs".

    So the registry decides by `expected_s`, not by whether someone remembered
    to write a line: a slow tool that declares none gets `DEFAULT_PLACEHOLDER`
    rather than silence, and a tool under the threshold gets nothing whatever
    it declares. `SLOW_TOOL_S` is 1.0 because that is the number
    `docs/rules/archive/tools-rrrobot-2026-09-06.md` line 85 carries from
    `workspace-engines/AGENTS.md:162` -- "Before any tool call that may take
    more than ~1s ... always emit one short line of visible text first".
    """
    registry = slow_tool([], expected_s=2.0)
    assert SLOW_TOOL_S == 1.0
    assert registry.get("ponder").spoken_placeholder == DEFAULT_PLACEHOLDER
    gateway = ScriptedGateway([[call("ponder", "{}", "c1")], text("Steel.")])
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == [
        DEFAULT_PLACEHOLDER, "Steel."]


async def test_a_tool_under_the_threshold_is_never_announced(store, clock):
    """Exactly one second is not "more than about a second"."""
    registry = slow_tool([], expected_s=SLOW_TOOL_S)
    assert registry.get("ponder").announced is False
    assert registry.get("ponder").spoken_placeholder == ""
    gateway = ScriptedGateway([[call("ponder", "{}", "c1")], text("Steel.")])
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == ["Steel."]


async def test_the_four_slow_core_tools_are_the_announced_ones(store, clock):
    """The decision names them -- camera, deep_think, web -- and
    `prompts/TOOLS.md` names the same four to the model. This asserts the two
    lists against the real registry rather than against a copy of either.
    """
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(), config=None)
    announced = sorted(t.name for t in registry if t.announced)
    assert announced == ["camera", "deep_think", "web_fetch", "web_search"]
    quiet = sorted(t.name for t in registry if not t.announced)
    # `enrol_face` (task 32 Part B) joins the quiet ones: a file read and one
    # insert, made mid-conversation with the person being named. "One moment,
    # checking" in the middle of "Ryan, is that right?" would be absurd.
    #: 254: `recall_memory` joins the quiet ones. The announce rule reads
    #: `expected_s`, not `timeout_s`, and a memory search is local SQLite
    #: with no model call -- the same legs the automatic recall block runs
    #: on every turn. "One moment, checking" in the middle of being asked
    #: whether you remember something is `enrol_face`'s absurdity again.
    #: 445: `intend` is one local write, quiet like `note_curiosity`.
    #: 447: `forget_fact` marks one row, quiet like `remember_fact`.
    #: 513: `task` is one local write, quiet like `intend`.
    #: 641: `on_my_mind` is local reads, quiet like `recall_memory`.
    #: 859: `think_over` is one local write, quiet like `note_curiosity`.
    #: 915: `start_project` is local writes, quiet like `think_over`.
    assert quiet == ["enrol_face", "forget_fact", "intend", "mark_moment", "note_curiosity",
                     "on_my_mind", "recall_memory", "remember_fact", "start_project", "task",
                     "think_over"]
    # every announced tool says something, and no two of the four say the
    # same thing back to back on different tools
    lines = [registry.get(name).spoken_placeholder for name in announced]
    assert all(lines) and len(set(lines)) == len(lines)


async def test_a_registry_whose_tools_predate_the_rule_gets_silence(store, clock):
    """`_placeholder_for` reads through `getattr`: the registry is a protocol
    here, not a class, and an older tree's `Tool` has neither
    `spoken_placeholder` nor `expected_s`."""

    class Ancient:
        name = "look"

    class Registry(ToolRegistry):
        def get(self, name):
            return Ancient()

    registry = Registry([tool("look", lambda a, c: None)])
    gateway = ScriptedGateway([[call("look", "{}", "c1")], text("done")])
    engine, sink = make_engine(store, gateway, clock, registry)
    await run_turn(engine)
    assert [d["text"] for d in sink.of("assistant_delta")] == ["done"]


async def test_the_placeholder_goes_out_as_an_ordinary_reply_delta(store, clock):
    """**The hold interaction, first half** (task 12, closing addition 3).

    `first_clause_hold` waits on `SpeechProgress.first_audio_sent`, which the
    voice session sets where it marks `first_audio` -- the `audio.start` that
    precedes the first PCM frame (`gateway_voice/session.py:_begin_audio`).
    Nothing in that path knows what a placeholder is: the session speaks
    whatever arrives as an `assistant_delta` for the run
    (`session.py:940-942`, `_on_delta`). So the requirement is that the
    placeholder IS one, and this asserts the frame rather than trusting the
    method it came out of.

    Which is also why `run.ttft_ms` is set from it: the turn's time to first
    token is the time to the first thing the person hears.
    """
    registry = slow_tool([], expected_s=90.0, placeholder="Let me look into it.")
    gateway = ScriptedGateway([[call("ponder", "{}", "c1")], text("Steel.")])
    engine, sink = make_engine(store, gateway, clock, registry)
    run_id = await run_turn(engine)

    first = sink.of("assistant_delta")[0]
    assert first == {"type": "assistant_delta", "run_id": run_id, "seq": 0,
                     "text": "Let me look into it."}
    # ... and the reply that follows it continues the same sequence, so the
    # session cannot tell the two apart and does not have to.
    assert [d["seq"] for d in sink.of("assistant_delta")] == [0, 1]
    row = [r for r in rows(store, "runs") if r["run_id"] == run_id][-1]
    assert row["ttft_ms"] is not None, "the placeholder is the turn's first token"


async def test_a_turn_that_opens_on_a_slow_tool_never_reaches_the_hold(store, clock):
    """**The hold interaction, second half**: on this shape the mode's wait
    never begins, and the placeholder is the whole of the turn's first audio.

    Two engine rules meet here and the result is worth stating, because "the
    placeholder releases the hold" would be the wrong picture of it:

    * request 1 of a turn that opens straight into a tool emits no text, so
      `produced < take` and `_stream_first_clause_hold` returns before its
      wait (`done`), and
    * "Once a tool has run in this turn, every later pass is CONTINUOUS"
      (`_stream`) -- the turn's first audible clause is already out and the
      messages now end in a `tool` message, which `continue_final_message`
      cannot resume.

    So the hold and the placeholder are never both pending: the placeholder is
    spoken, the tool runs behind it, and the reply after it is one continuous
    request. `hold_release` is empty on the row because there was no hold,
    which is the honest record of it. The cap here is 600 s and the clock
    never advances, so a turn that DID reach a wait would hang rather than
    pass.
    """
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=600.0)
    registry = slow_tool([], expected_s=90.0,
                         placeholder="Let me think about that properly.")
    gateway = ScriptedGateway(
        [[call("ponder", "{}", "c1")], text(OPENING), text(" So: steel.")]
    )
    engine, sink = make_engine(
        store, gateway, clock, registry, pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)

    assert [d["text"] for d in sink.of("assistant_delta")][0] == (
        "Let me think about that properly."), "the first audio of the turn"
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    row = pacing_rows(store)[-1]
    assert row["hold_release"] == "", "no hold ran; there was nothing to hold"
    assert row["hold_s"] == 0.0


async def test_when_the_hold_does_run_the_model_already_spoke_so_the_backstop_stays_quiet(
    store, clock
):
    """The other order, and the reason the two mechanisms cannot double up.

    A hold only runs when request 1 produced text -- which means the model
    gave its own lead, which is what `prompts/TOOLS.md` asks for -- and
    `_speak_placeholder` is a no-op the moment `run.seq` is non-zero. So a
    turn either hears the model's own line (and holds on it) or hears the
    backstop (and does not hold at all); never both, and never neither.
    """
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0,
                          continue_every_clause=False)  # 675b: the hold itself
    registry = slow_tool([], expected_s=90.0, placeholder="BACKSTOP")
    gateway = ScriptedGateway(
        [
            [*text(OPENING)],                              # request 1: the lead
            [*text(" One sec."), call("ponder", "{}", "c1")],  # the continuation
            text(" Steel."),
        ]
    )
    engine, sink = make_engine(
        store, gateway, clock, registry, pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)
    spoken = [d["text"] for d in sink.of("assistant_delta")]
    assert "BACKSTOP" not in spoken
    assert spoken[0] == OPENING
    assert pacing_rows(store)[-1]["hold_release"] == "cap"


async def test_the_hold_does_not_cap_request_1_that_carries_a_tool_call(store, clock):
    """**Task 12 Part E, turn 6, run `r47c30d30532b`.**

    `first_clause_hold` issued request 1 with `max_tokens=40`; a turn that
    opens with a tool call emits no text, so `cut_at_first_clause` never fires
    and the abort never fires, and request 1 ran to the ceiling and cut the
    `arguments` mid-JSON. With the abort on, the abort is what bounds text, so
    request 1 now carries the whole reply budget and a tool call runs to its
    natural end.
    """
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    assert pacing.request1_max_tokens == 40, "the ceiling that cut turn 6"
    gateway = ScriptedGateway(
        [
            [call("look", '{"what": "the kitchen light"}', "c1")],
            text("The light is on."),
        ]
    )
    engine, sink = make_engine(
        store, gateway, clock, echo_registry(), pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)
    assert gateway.requests[0].max_tokens == engine.max_tokens
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    (loop_row,) = tool_loop_rows(store)
    assert (loop_row["calls"], loop_row["truncated"]) == (1, 0)


async def test_with_the_abort_off_the_ceiling_still_stands(store, clock):
    """`BRAIN_FIRST_CLAUSE_ABORT=0` is the fallback shape, where the ceiling is
    the only bound on request 1 there is -- so it stands even with tools, and
    a call it truncates is caught by the loop instead."""
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0,
                          hold_abort=False)
    gateway = ScriptedGateway([text(OPENING), text("done")])
    engine, _ = make_engine(
        store, gateway, clock, echo_registry(), pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)
    assert gateway.requests[0].max_tokens == pacing.hold_request1_tokens == 16


async def test_a_turn_with_no_tools_keeps_task_tens_request_1_ceiling(store, clock):
    """The narrowing: nothing on a tools-free turn can be truncated into a 400,
    and the ceiling is also task 10 Part D's own deadlock protection
    (`tests/rules/test_decode_pacing.py`, the cutter flush)."""
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    gateway = ScriptedGateway([text(OPENING), text("done")])
    engine, _ = make_engine(
        store, gateway, clock, None, pacing=pacing, speech_progress=lambda sid: progress
    )
    await run_turn(engine)
    assert gateway.requests[0].max_tokens == pacing.burst_tokens == 40


async def test_a_truncated_tool_call_is_a_result_not_a_message_that_400s(store, clock):
    """The rest of turn 6, from the live shape: `tool_call` fragments cut at
    the ceiling (`finish_reason: length`), so `arguments` is unterminated JSON.

    Tier A rejected the continuation carrying that assistant message with
    `HTTP 400: Unterminated string starting at: line 1 column 14 (char 13)`
    and the run ended ERROR with no reply. Two things now: the malformed
    `arguments` never reach the wire, and the model is told the call was cut
    off rather than that its arguments were wrong.
    """
    seen: list[dict] = []
    gateway = ScriptedGateway(
        [
            # exactly the shape of the row: `{"what": "the kit` and no more.
            [call("look", '{"what": "the kit', "c1")],
            text("Sorry -- say that again?"),
        ]
    )
    engine, sink = make_engine(store, gateway, clock, echo_registry(seen))
    await run_turn(engine)

    assert [f["state"] for f in sink.of("run_state")] == ["final"], "the turn survives"
    assert seen == [], "the executor never ran on a call that was cut off"
    messages = list(gateway.requests[1].messages)
    assistant, tool_message = messages[-2], messages[-1]
    arguments = assistant["tool_calls"][0]["function"]["arguments"]
    assert json.loads(arguments) == {}, "what goes back on the wire always parses"
    assert tool_message["role"] == "tool"
    assert "cut off" in tool_message["content"]
    row = rows(store, "tool_calls")[0]
    assert row["error"] and "cut off" in row["error"]
    (loop_row,) = tool_loop_rows(store)
    assert loop_row["truncated"] == 1


async def test_a_call_with_arguments_that_parse_is_untouched(store, clock):
    """The guard is on malformed JSON only: a real call goes through whole."""
    seen: list[dict] = []
    gateway = ScriptedGateway(
        [[call("look", '{"what": "the kitchen"}', "c1")], text("On.")]
    )
    engine, _ = make_engine(store, gateway, clock, echo_registry(seen))
    await run_turn(engine)
    assert seen == [{"what": "the kitchen"}]
    assistant = list(gateway.requests[1].messages)[-2]
    assert assistant["tool_calls"][0]["function"]["arguments"] == '{"what": "the kitchen"}'
    (loop_row,) = tool_loop_rows(store)
    assert loop_row["truncated"] == 0


# --------------------------------------------------------------------------
# task 88 B.5: a long tool result reaches the model whole
# --------------------------------------------------------------------------


async def test_a_full_length_camera_result_reaches_the_model_whole(store, clock):
    """**TASK 88 PART B.5.** The camera tool's ceiling went 220 -> 600 tokens
    (`DEFAULT_CAMERA_MAX_TOKENS`), so the result the model reads is now up to
    about six times longer than any result this loop was measured on.

    The brief said "no truncation of tool results found on the reply path".
    Reading it confirms that, and this is the part that matters: found-by-
    reading is not held-by-a-test, so the path is driven here with a result of
    the new size and the request the model actually gets is asserted to carry
    it byte for byte.

    WHAT WAS READ, and what each line would have to do to truncate:

    * `registry.ToolResult.content()` -- a `str` result passes through
      unquoted, anything else is `json.dumps`ed. No slice, no cap.
    * `turn/engine.py`'s tool loop -- appends ``{"role": "tool",
      "tool_call_id": ..., "content": result.content()}`` to `run.tool_messages`
      and nothing rewrites it afterwards.
    * `turn/engine.py:_messages_for` -- ``messages + [dict(m) for m in
      run.tool_messages]``. The assembler builds the PREFIX (turn text, recall,
      system context) and never sees the tool messages, so no block budget can
      reach them: `context/blocks.py`'s `ROOM_BUDGET_TOKENS` and `_clamp` bound
      the Room block only.
    * `gateway/gateway.py:_body` -- "Invariant 1: `messages` is passed through
      as given", ``"messages": list(req.messages)``.

    So the whole chain is asserted: the tool message the loop built, the
    request the gateway was handed, AND the JSON body that would go on the
    wire -- because a clamp added at any one of those three would be invisible
    to a test that only checked the first.
    """
    # ~600 tokens of a description, in the shape a look now comes back in:
    # paragraphs, no early sentence end that some future "first sentence only"
    # rule could be tempted by.
    paragraph = (
        "The desk lamp is on, throwing a warm pool of light across the left "
        "half of the desk. A man sits at the centre of the frame in a dark "
        "grey sweatshirt, leaning slightly forward with both forearms resting "
        "on the desk, looking down at a mechanical keyboard with a white "
        "travel mug beside his right hand. "
    )
    description = (paragraph * 8).strip()
    # 600 tokens is roughly 2,400 characters at the usual ~4 chars a token,
    # which is the size the brief names and the size this drives.
    assert 2_000 <= len(description) <= 2_800, len(description)

    async def look(arguments, ctx):
        return {"ok": True, "description": description, "tier": "b",
                "frame": "1920x1080 -> 640x360, 90000 -> 44000 bytes"}

    registry = ToolRegistry()
    registry.register_family(
        "camera", [tool("camera", look, family="camera", takes=("question",))])
    gateway = ScriptedGateway(
        [
            [*text("Let me take a look."), call("camera", '{"question": "is the lamp on?"}', "c1")],
            text("Yes, the lamp is on."),
        ]
    )
    engine, _ = make_engine(store, gateway, clock, registry)
    await run_turn(engine, "is the desk lamp on?")

    assert len(gateway.requests) == 2
    tool_message = list(gateway.requests[1].messages)[-1]
    assert tool_message["role"] == "tool" and tool_message["tool_call_id"] == "c1"
    # Byte for byte, not "contains a prefix of": a clamp that took 2,000 of the
    # 2,400 characters would still pass a substring check.
    assert json.loads(tool_message["content"])["description"] == description
    assert len(tool_message["content"]) > len(description)

    # ... and the body the gateway would put on the wire carries the same
    # string. `_body` is invariant 1's own line.
    from brain.gateway.gateway import _body
    from brain.gateway.types import TierConfig

    body = _body(TierConfig(base_url="http://x", served_model_name="tier-a"),
                 gateway.requests[1], stream=True)
    assert json.loads(body["messages"][-1]["content"])["description"] == description
    assert description in json.dumps(body)


async def test_a_long_string_tool_result_is_not_clamped_either(store, clock):
    """The other arm of the same rule: a tool that returns PROSE, not a dict.

    `ToolResult.content` has two branches and B.5 must hold on both -- a string
    result passes through unquoted, so it is the branch where a clamp would be
    easiest to add and hardest to see.
    """
    description = "A long look at the room. " * 100          # 2,500 chars

    async def look(arguments, ctx):
        return description

    registry = ToolRegistry()
    registry.register_family(
        "camera", [tool("camera", look, family="camera", takes=("question",))])
    gateway = ScriptedGateway(
        [[call("camera", "{}", "c1")], text("Right.")],
    )
    engine, _ = make_engine(store, gateway, clock, registry)
    await run_turn(engine)

    tool_message = list(gateway.requests[1].messages)[-1]
    assert tool_message["content"] == description


# --------------------------------------------------------------------------
# TASK 177: the full list is OFFERED and read-only is enforced at EXECUTION
# --------------------------------------------------------------------------
#
# Ryan's decision 70, verbatim: "Show the full list." The two halves landed in
# one commit because widening the offer WITHOUT the execution wall is not a
# step, it is the 2026-09-12 defect restored: the inner voice was offered
# three tools, called `enrol_face` anyway, and the engine ran it, overwriting
# the provisional name the person in the room had just given the conversation.
# These arms drive the offer and the wall as one property.


def world_registry(ran: list) -> ToolRegistry:
    """One reader and one writer, the writer recording that it ran at all.

    The executor appends BEFORE it returns, so "never invoked" is a fact about
    the list and not about the result -- a refusal that ran the tool and threw
    the answer away would pass an assertion on the result alone.
    """

    async def look(args, ctx):
        ran.append("look")
        return {"saw": "a kitchen"}

    async def change_the_world(args, ctx):
        ran.append("change_the_world")
        return {"did": "something"}

    return ToolRegistry([tool("look", look, read_only=True),
                         tool("change_the_world", change_the_world, read_only=False)])


async def test_THE_REGISTRY_REFUSES_A_WRITER_ON_A_READ_ONLY_CONTEXT(store, clock):
    """The wall itself, at `ToolRegistry.execute`, both ways round."""
    ran: list = []
    registry = world_registry(ran)

    refused = await registry.execute("change_the_world", "{}", ToolContext(read_only=True))
    assert ran == [], "the executor must never be invoked"
    assert refused.refused_read_only is True
    assert refused.error and "robot started itself" in refused.error

    #: THE CONTROL, which is what makes the refusal a refusal and not a dead
    #: tool: the same call on an ordinary turn runs.
    ok = await registry.execute("change_the_world", "{}", ToolContext())
    assert ran == ["change_the_world"]
    assert ok.ok and ok.refused_read_only is False

    #: AND A READ-ONLY TOOL RUNS ON A READ-ONLY TURN, so the flag refuses by
    #: the TOOL's own `read_only` and not by the turn's alone.
    reading = await registry.execute("look", "{}", ToolContext(read_only=True))
    assert reading.ok and ran == ["change_the_world", "look"]


async def test_A_READ_ONLY_TURN_IS_OFFERED_EVERYTHING_AND_MAY_RUN_ONLY_THE_READERS(
    store, clock
):
    """THE WHOLE OF TASK 177, through the loop.

    The model asks for the writer on a turn the robot started itself. The
    request carried BOTH tools (decision 70), the executor is never invoked
    (the guarantee), the refusal comes back as a tool message the model reads,
    the loop continues to its answer, and the `tool_loop` row carries the
    refusal as a NUMBER a census can find rather than only a log line.
    """
    ran: list = []
    gateway = ScriptedGateway([
        [call("change_the_world"), *text("one moment")],
        text("I thought better of it."),
    ])
    engine, _ = make_engine(store, gateway, clock, world_registry(ran))
    await engine.submit(Turn(text="(the robot's own prompt)", read_only=True))
    await engine.settle()

    offered = [s["function"]["name"] for s in (gateway.requests[0].tools or ())]
    assert offered == ["change_the_world", "look"], offered
    assert ran == [], "a read-only turn ran a tool that changes the world"

    tool_messages = [m for m in (gateway.requests[1].messages or ())
                     if m.get("role") == "tool"]
    assert len(tool_messages) == 1
    assert "robot started itself" in tool_messages[0]["content"]

    row = tool_loop_rows(store)[-1]
    assert row["tools_offered"] == 2, row
    assert row["calls"] == 1, row
    assert row["refused_read_only"] == 1, row


async def test_AN_ORDINARY_TURN_STILL_RUNS_THE_WRITER_and_counts_no_refusal(
    store, clock
):
    """The control for the arm above, and the one that would catch a wall
    built in the wrong place: a flag read off the registry instead of the
    turn would refuse HIS calls too, and every assertion above would still
    pass."""
    ran: list = []
    gateway = ScriptedGateway([
        [call("change_the_world"), *text("one moment")],
        text("done"),
    ])
    engine, _ = make_engine(store, gateway, clock, world_registry(ran))
    await run_turn(engine)

    assert ran == ["change_the_world"]
    row = tool_loop_rows(store)[-1]
    assert row["tools_offered"] == 2 and row["calls"] == 1
    assert row["refused_read_only"] == 0, row


async def test_THE_ENGINE_HANDS_THE_TURNS_READ_ONLY_FLAG_TO_THE_REGISTRY(store, clock):
    """The seam, asserted where a `getattr` could quietly answer False for ever.

    `ToolContext.read_only` is a DECLARED field (`registry.py`), and this is
    the arm that proves the engine fills it from the turn rather than leaving
    the default: the registry's own `execute` is replaced by a recorder, so
    the assertion is on what the engine PASSED and not on what the refusal
    did. `app.py:2575`'s `getattr(self._rest, "depth", 0.0)` read 0 at every
    depth for a year of nights; the shape is only safe where something reads
    the value back.
    """
    seen: list = []

    class Recorder(ToolRegistry):
        async def execute(self, name, arguments_json, context=None):
            seen.append(context)
            return await super().execute(name, arguments_json, context)

    ran: list = []
    registry = Recorder([t for t in world_registry(ran)._tools.values()])
    gateway = ScriptedGateway([
        [call("look"), *text("looking")],
        text("a kitchen"),
    ])
    engine, _ = make_engine(store, gateway, clock, registry)
    await engine.submit(Turn(text="(the robot's own prompt)", read_only=True))
    await engine.settle()
    assert [c.read_only for c in seen] == [True], seen


# --------------------------------------------------------------------------
# BRIEF 512: the read-only turn is TOLD, in its tail, what will be refused
# --------------------------------------------------------------------------
#
# 31 refusals on 2026-11-15..17 (remember_fact, note_curiosity, deep_think,
# mark_moment), every one an inner-life pass on `reachy-iv`. The offer stays
# the full list (decision 70: the list is the prompt's head), so the fix is a
# line in the directive naming the tools the registry would refuse.


def _all_text(request) -> str:
    return "\n".join(str(m.get("content") or "") for m in (request.messages or ()))


async def test_A_READ_ONLY_TURN_IS_TOLD_WHICH_TOOLS_ARE_REFUSED_AND_ITS_HEAD_IS_HIS(
    store, clock
):
    ran: list = []
    gateway = ScriptedGateway([text("a thought"), text("an answer")])
    engine, _ = make_engine(store, gateway, clock, world_registry(ran))
    await engine.submit(Turn(text="(the robot's own prompt)", read_only=True,
                             system_context="the frame"))
    await engine.settle()
    await run_turn(engine)

    own, his = gateway.requests[0], gateway.requests[1]
    told = _all_text(own)
    assert "refused" in told and "change_the_world" in told, told
    line = next(ln for ln in told.splitlines() if "change_the_world" in ln)
    assert "look" not in line, line
    #: PREPENDED: the turn's own directive still ends the section.
    system = next(m["content"] for m in own.messages if m.get("role") == "system")
    assert system.rstrip().endswith("the frame"), system
    #: His turn is told nothing of the kind.
    assert "change_the_world" not in _all_text(his)
    #: THE HEAD IS UNCHANGED (decision 70): the same full list on both.
    assert own.tools == his.tools
    assert [s["function"]["name"] for s in own.tools] == ["change_the_world", "look"]


async def test_HIS_OWN_VOICE_TURN_CAN_REMEMBER_A_FACT(store, clock):
    """Step 0 found no turn of his marked read-only; this pins that his voice
    turn is not, so `remember_fact` runs on it."""
    ran: list = []

    async def remember_fact(args, ctx):
        ran.append(ctx.read_only)
        return {"ok": True}

    gateway = ScriptedGateway([[call("remember_fact"), *text("noted")], text("done")])
    engine, _ = make_engine(store, gateway, clock,
                            ToolRegistry([tool("remember_fact", remember_fact)]))
    await engine.submit(Turn(text="my partner is Allison", via="voice"))
    await engine.settle()
    assert ran == [False]
    assert "refused" not in _all_text(gateway.requests[0])
    assert tool_loop_rows(store)[-1]["refused_read_only"] == 0


# --------------------------------------------------------------------------
# BRIEF 595: a refusal on the robot's own turn is the rule working
# --------------------------------------------------------------------------
#
# gx10-1, 2026-11-17..22: 26 read-only refusals (remember_fact 7,
# note_curiosity 16, deep_think 2, task 1), every one an inner-life pass on
# `reachy-iv` and none a turn he addressed, so the guard stays. The offer
# cannot shrink on such a turn: the list is the prompt's head (decision 70,
# pinned above by 512's arm), so the refusal is not a WARNING instead.


async def test_A_READ_ONLY_REFUSAL_OF_deep_think_LOGS_NO_WARNING_AND_THE_HEAD_IS_HIS(
    store, clock, caplog
):
    #: BRIEF 597: `remember_fact` and `note_curiosity` are allowed on an
    #: inner-life pass now (decision 214); `deep_think` is still refused, so
    #: the rule working is shown on it.
    ran: list = []

    async def deep_think(args, ctx):
        ran.append(ctx.read_only)
        return {"ok": True}

    registry = ToolRegistry([tool("deep_think", deep_think, family="think")])
    gateway = ScriptedGateway([
        [call("deep_think"), *text("one moment")],
        text("a thought"),
        text("an answer"),
    ])
    engine, _ = make_engine(store, gateway, clock, registry)
    caplog.set_level("INFO")
    await engine.submit(Turn(text="(the robot's own prompt)", read_only=True,
                             trigger="inner_life"))
    await engine.settle()

    #: The guard held: nothing was written and the census still counts it.
    assert ran == [], "a read-only pass ran deep_think"
    assert tool_loop_rows(store)[-1]["refused_read_only"] == 1
    #: THE RULE WORKING IS NOT A WARNING. It is still said, at INFO.
    loud = [r for r in caplog.records
            if r.levelno >= 30 and "deep_think" in r.getMessage()]
    assert loud == [], [r.getMessage() for r in loud]
    assert any("deep_think" in r.getMessage() and r.levelname == "INFO"
               for r in caplog.records)

    #: THE HEAD IS HIS: the read-only turn's list equals his ordinary turn's,
    #: which is what keeps the sealed prefix one family (decision 70).
    await run_turn(engine)
    own, his = gateway.requests[0], gateway.requests[-1]
    assert own.tools == his.tools


# --------------------------------------------------------------------------
# BRIEF 597: its own thinking may note a curiosity and keep what it works out
# --------------------------------------------------------------------------


async def test_AN_INNER_LIFE_PASS_RUNS_remember_fact_AND_IS_NOT_TOLD_IT_IS_REFUSED(
    store, clock
):
    """Decision 214: the engine hands the pass's source to the wall, so the
    two writers run there; the tail line names only what is still refused,
    and the head is still his."""
    ran: list = []

    async def remember_fact(args, ctx):
        ran.append((ctx.read_only, ctx.turn_source))
        return {"ok": True}

    async def deep_think(args, ctx):
        ran.append("deep_think")
        return {"ok": True}

    registry = ToolRegistry([tool("remember_fact", remember_fact, family="memory"),
                             tool("deep_think", deep_think, family="think")])
    gateway = ScriptedGateway([
        [call("remember_fact"), *text("kept")],
        text("a thought"),
        text("an answer"),
    ])
    engine, _ = make_engine(store, gateway, clock, registry)
    await engine.submit(Turn(text="(the robot's own prompt)", read_only=True,
                             trigger="inner_life"))
    await engine.settle()
    assert ran == [(True, "inner_life")], ran
    assert tool_loop_rows(store)[-1]["refused_read_only"] == 0
    line = next(ln for ln in _all_text(gateway.requests[0]).splitlines() if "refused" in ln)
    assert "deep_think" in line and "remember_fact" not in line, line
    await run_turn(engine)
    assert gateway.requests[0].tools == gateway.requests[-1].tools
