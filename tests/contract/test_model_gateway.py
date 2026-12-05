"""Conformance tests for `docs/contracts/model-gateway.md`.

The contract's own "Conformance tests" section names five cases; the rest of
the document names a dozen more (the invariants, the error table, the two
non-streaming methods, the ledger row). Every one of them is a test here,
named after the sentence it comes from.

The stub is a real OpenAI-compatible HTTP server: FastAPI on uvicorn, two
instances on free ports, one per tier, each recording the requests it saw and
able to stall, fail, or stream a scripted SSE transcript. That is deliberate
-- the gateway's job is httpx behaviour (streams, timeouts, aborts), and a
mocked transport would test the mock.

`test_live_smoke` is the exception: it talks to the real engines on loopback
and is marked `live`. It runs when `--live` is given or when both tiers
answer `/health`, and writes its numbers to `gateway-live.txt` inside this
run's own directory under `~/bench-archive/08-live/` (the `live_out_dir`
fixture in
`tests/conftest.py`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from brain.gateway import (
    AmbientAborted,
    BadJson,
    Completion,
    CompletionRequest,
    DeadlineExceeded,
    EngineError,
    GatewayConfig,
    GatewayUnconfigured,
    ImageLimitExceeded,
    InMemoryLedger,
    JsonRequest,
    ModelGateway,
    ReasoningDelta,
    TextDelta,
    TierConfig,
    TierUnavailable,
    ToolCallDelta,
    TurnRequest,
    UsageDelta,
    store_ledger_sink,
)
from brain.gateway.errors import PoolPreempted
from brain.gateway.gateway import _timeout
from brain.row_keys import (
    ABORTED_BY,
    ABORTED_BY_PREEMPT,
    ABORTED_IN,
    ABORTED_IN_IN_FLIGHT,
    ABORTED_IN_WAITING,
)
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

# --------------------------------------------------------------------------
# the stub engine
# --------------------------------------------------------------------------


def chunk(**delta: Any) -> dict[str, Any]:
    return {
        "id": "chatcmpl-stub",
        "object": "chat.completion.chunk",
        "model": "stub",
        "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
    }


def finish_chunk(reason: str = "stop") -> dict[str, Any]:
    return {
        "id": "chatcmpl-stub",
        "object": "chat.completion.chunk",
        "model": "stub",
        "choices": [{"index": 0, "delta": {}, "finish_reason": reason}],
    }


def usage_chunk(
    prompt: int = 1600,
    cached: int = 1536,
    completion: int = 7,
    reasoning: int | None = None,
) -> dict[str, Any]:
    """The engine's usage block. `reasoning=None` omits the whole nested dict.

    The default is the ABSENT case on purpose: an engine with no reasoning
    parser sends no `completion_tokens_details`, and every other test in this
    file then asserts the row's `reasoning_tokens` is `None` by way of
    `LEDGER_FIELDS`. Pass an int for the shape this vLLM really sends -- the
    count is nested under `completion_tokens_details`, never at the top level
    of `usage` (verified on 84 live responses, task 40, 2026-09-17).
    """
    usage: dict[str, Any] = {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "prompt_tokens_details": {"cached_tokens": cached, "multimodal_tokens": None},
    }
    if reasoning is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning}
    return {
        "id": "chatcmpl-stub",
        "object": "chat.completion.chunk",
        "model": "stub",
        "choices": [],
        "usage": usage,
    }


def default_script() -> list[dict[str, Any]]:
    return [
        chunk(role="assistant", content=""),
        chunk(content="Hello"),
        chunk(content=", "),
        chunk(content="Ryan."),
        finish_chunk("stop"),
        usage_chunk(),
    ]


def tool_call_script() -> list[dict[str, Any]]:
    return [
        chunk(role="assistant", content=""),
        chunk(content="Checking."),
        chunk(
            tool_calls=[
                {
                    "index": 0,
                    "id": "chatcmpl-tool-92f3efacbd406137",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": ""},
                }
            ]
        ),
        chunk(tool_calls=[{"index": 0, "function": {"arguments": '{"city": "Cal'}}]),
        chunk(tool_calls=[{"index": 0, "function": {"arguments": 'gary"}'}}]),
        finish_chunk("tool_calls"),
        usage_chunk(prompt=311, cached=0, completion=40),
    ]


def completion_body(
    text: str = "Hi.", finish: str = "stop", prompt: int = 20, cached: int = 0, completion: int = 5
) -> dict[str, Any]:
    return {
        "id": "chatcmpl-stub",
        "object": "chat.completion",
        "model": "stub",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text, "reasoning": None},
                "finish_reason": finish,
            }
        ],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
            "prompt_tokens_details": {"cached_tokens": cached, "multimodal_tokens": None},
        },
    }


@dataclass
class StubState:
    requests: list[dict[str, Any]] = field(default_factory=list)
    script: list[dict[str, Any]] = field(default_factory=default_script)
    completion: dict[str, Any] = field(default_factory=completion_body)
    chunk_delay_s: float = 0.0
    response_delay_s: float = 0.0
    status: int = 200
    error_body: str = ""
    health_status: int = 200
    streams_completed: int = 0
    streams_aborted: int = 0
    #: TASK 46 INSTRUMENT A. The engine at `:18300` answers
    #: `stream_options.continuous_usage_stats` by putting a usage block on
    #: EVERY chunk, starting with the role chunk -- and, measured on 8
    #: sequential streams on 2026-09-18, WITHOUT `prompt_tokens_details`, which
    #: it sends only on the terminal chunk. This stub does the same thing, and
    #: only when the request asks for it, so a test can tell "the gateway asked"
    #: from "the stub answered anyway". Off by default so that every test
    #: written before it keeps the script it wrote -- a stub that volunteers
    #: usage nobody asked for cannot test "the engine sent none".
    continuous_usage: bool = False
    continuous_prompt_tokens: int = 1600
    #: BRIEF 813: a request the stub HOLDS until the test releases it, in place
    #: of a timed `response_delay_s`. `arrived` is set the moment a request's
    #: body is read, so a test knows the call is on the wire; with `hold` set
    #: to an unset `threading.Event` the stub answers only after `hold.set()`.
    #: Threading events because the stub runs on its own loop in its own thread.
    hold: threading.Event | None = None
    arrived: threading.Event = field(default_factory=threading.Event)
    #: BRIEF 819: set when the client closes the connection of a request the
    #: stub is HOLDING (before it has sent the response headers), so a test
    #: sees the abort reach the wire rather than inferring it.
    disconnected: threading.Event = field(default_factory=threading.Event)

    def reset(self) -> None:
        self.requests.clear()
        self.script = default_script()
        self.completion = completion_body()
        self.chunk_delay_s = 0.0
        self.response_delay_s = 0.0
        self.status = 200
        self.error_body = ""
        self.health_status = 200
        self.streams_completed = 0
        self.streams_aborted = 0
        self.continuous_usage = False
        self.continuous_prompt_tokens = 1600
        self.hold = None
        self.arrived = threading.Event()
        self.disconnected = threading.Event()

    @property
    def last(self) -> dict[str, Any]:
        return self.requests[-1]


def build_app(state: StubState) -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    async def health() -> PlainTextResponse:
        return PlainTextResponse("ok", status_code=state.health_status)

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Any:
        body = await request.json()
        state.requests.append({"body": body, "headers": dict(request.headers)})
        state.arrived.set()
        hold = state.hold
        if hold is not None:
            #: BRIEF 819: while the headers are held, the next ASGI message
            #: after the body is the client's disconnect, if it closes.
            async def watch() -> None:
                if (await request.receive()).get("type") == "http.disconnect":
                    state.disconnected.set()

            watcher = asyncio.ensure_future(watch())
            try:
                await asyncio.to_thread(hold.wait)
            finally:
                watcher.cancel()
        if state.status != 200:
            return PlainTextResponse(state.error_body, status_code=state.status)
        if state.response_delay_s:
            await asyncio.sleep(state.response_delay_s)
        if not body.get("stream"):
            return JSONResponse(state.completion)

        continuous = state.continuous_usage and bool(
            (body.get("stream_options") or {}).get("continuous_usage_stats"))

        async def sse() -> Any:
            done = False
            produced = 0
            try:
                for raw_item in state.script:
                    item = raw_item
                    if state.chunk_delay_s:
                        await asyncio.sleep(state.chunk_delay_s)
                    if continuous and "usage" not in item:
                        # The engine's own shape: `prompt_tokens` and a running
                        # `completion_tokens` on every chunk, and NO
                        # `prompt_tokens_details` -- so `cached_tokens` is still
                        # only on the terminal usage chunk. Measured, not
                        # assumed (see `continuous_prompt_tokens`).
                        item = dict(raw_item, usage={
                            "prompt_tokens": state.continuous_prompt_tokens,
                            "completion_tokens": produced,
                            "total_tokens": state.continuous_prompt_tokens + produced,
                        })
                        produced += 1
                    yield f"data: {json.dumps(item)}\n\n"
                yield "data: [DONE]\n\n"
                done = True
            finally:
                if done:
                    state.streams_completed += 1
                else:
                    state.streams_aborted += 1

        return StreamingResponse(sse(), media_type="text/event-stream")

    return app


class StubServer:
    def __init__(self) -> None:
        self.state = StubState()
        self.port = _free_port()
        config = uvicorn.Config(
            build_app(self.state),
            host="127.0.0.1",
            port=self.port,
            log_level="error",
            lifespan="off",
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + 15
        while not self.server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        if not self.server.started:  # pragma: no cover - the box is broken
            raise RuntimeError("stub engine did not start")

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@dataclass
class Stubs:
    a: StubServer
    b: StubServer

    def config(self, *, connect_timeout_s: float = 2.0, api_key: str = "") -> GatewayConfig:
        return GatewayConfig(
            a=TierConfig(
                base_url=self.a.base_url,
                served_model_name="tier-a",
                api_key=api_key,
                connect_timeout_s=connect_timeout_s,
            ),
            b=TierConfig(
                base_url=self.b.base_url,
                served_model_name="tier-b",
                api_key=api_key,
                connect_timeout_s=connect_timeout_s,
            ),
        )


@pytest.fixture(scope="module")
def servers() -> Any:
    stubs = Stubs(a=StubServer(), b=StubServer())
    stubs.a.start()
    stubs.b.start()
    try:
        yield stubs
    finally:
        stubs.a.stop()
        stubs.b.stop()


@pytest.fixture
def stubs(servers: Stubs) -> Stubs:
    servers.a.state.reset()
    servers.b.state.reset()
    return servers


def make_gateway(stubs: Stubs, **kwargs: Any) -> ModelGateway:
    # `is None`, not `or`: an empty InMemoryLedger is falsy (it has __len__).
    ledger = kwargs.pop("ledger", None)
    if ledger is None:
        ledger = InMemoryLedger()
    return ModelGateway(stubs.config(**kwargs), ledger=ledger)


def turn(**kwargs: Any) -> TurnRequest:
    base: dict[str, Any] = {
        "tier": "a",
        "priority": 0,
        "deadline_s": None,
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 150,
    }
    base.update(kwargs)
    return TurnRequest(**base)


def completion(**kwargs: Any) -> CompletionRequest:
    base: dict[str, Any] = {
        "tier": "a",
        "priority": 1,
        "deadline_s": None,
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 24,
    }
    base.update(kwargs)
    return CompletionRequest(**base)


def json_request(**kwargs: Any) -> JsonRequest:
    base: dict[str, Any] = {
        "tier": "b",
        "priority": 1,
        "deadline_s": None,
        "messages": [{"role": "user", "content": "verdict?"}],
        "schema": {
            "type": "object",
            "properties": {"verdict": {"type": "string"}},
            "required": ["verdict"],
        },
        "max_tokens": 24,
    }
    base.update(kwargs)
    return JsonRequest(**base)


async def drain(gw: ModelGateway, req: TurnRequest) -> list[Any]:
    return [delta async for delta in gw.stream_turn(req)]


# --------------------------------------------------------------------------
# "every call carries priority"
# --------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["stream_turn", "complete", "complete_json"])
@pytest.mark.parametrize("priority", [0, 1, 2])
async def test_every_call_forwards_priority(stubs: Stubs, method: str, priority: int) -> None:
    stubs.b.state.completion = completion_body(text='{"verdict": "SILENT"}')
    async with make_gateway(stubs) as gw:
        if method == "stream_turn":
            await drain(gw, turn(priority=priority))
            state = stubs.a.state
        elif method == "complete":
            await gw.complete(completion(priority=priority))
            state = stubs.a.state
        else:
            await gw.complete_json(json_request(priority=priority))
            state = stubs.b.state
    assert state.last["body"]["priority"] == priority


@pytest.mark.asyncio
@pytest.mark.parametrize("tier", ["a", "b"])
async def test_priority_is_forwarded_on_both_tiers(stubs: Stubs, tier: str) -> None:
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(tier=tier, priority=2))
    state = stubs.a.state if tier == "a" else stubs.b.state
    assert state.last["body"]["priority"] == 2


# --------------------------------------------------------------------------
# "thinking maps to the template kwarg"
# --------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("thinking", [False, True])
async def test_thinking_maps_to_chat_template_kwargs(stubs: Stubs, thinking: bool) -> None:
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(thinking=thinking))
    assert stubs.a.state.last["body"]["chat_template_kwargs"] == {"enable_thinking": thinking}


@pytest.mark.asyncio
async def test_thinking_defaults_to_off(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        await gw.complete(completion())
    assert stubs.a.state.last["body"]["chat_template_kwargs"] == {"enable_thinking": False}


#: Turn 6316, 2026-09-17 20:37:29.225Z: 12.88 s of the robot's own
#: deliberation, SPOKEN, because with `enable_thinking: false` this model's
#: chat template pre-closes an empty `<think>` block and a reasoning-first
#: model deliberates in `content` instead. Reproduced verbatim off-line from a
#: reconstructed prompt (`docs/results/40-thin-body-app-slice-4.md`, "The
#: thinking probe"); the live turn's stored text is the same first 161
#: characters.
LEAKED_DELIBERATION = (
    "Ryan's speaking directly to me with just \"The.\" -- possibly a partial "
    "utterance or a test. I should respond briefly and naturally, without "
    "treating it as a wake."
)


@pytest.mark.asyncio
async def test_a_budgeted_thinking_turn_puts_the_deliberation_in_reasoning(
    stubs: Stubs,
) -> None:
    """Task 40, the turn engine's own request shape, on the bench prompt.

    The engine now sends `thinking=True, thinking_budget=21` on every
    interactive turn. On the wire that is `chat_template_kwargs.enable_thinking`
    plus vLLM's `thinking_token_budget`, and the deliberation comes back in
    `reasoning` -- the field name measured on this box, 2026-09-06 16:27:32Z,
    80 chunks all `choices[0].delta.reasoning` and zero `reasoning_content`.

    **What this proves and what it does not.** It proves the plumbing: the two
    fields reach the wire together and a deliberation carried in `reasoning`
    never enters the text the robot speaks. It does NOT prove the model puts
    the words there -- that is measured, leak 0/30 at budget 21 against 4/30
    with thinking off, and the budget suppresses the leak rather than
    precluding it (1/45 overall, at budget 32).
    """
    from brain.turn.engine import DEFAULT_THINKING_BUDGET

    stubs.a.state.script = [
        chunk(role="assistant", content=""),
        chunk(reasoning=LEAKED_DELIBERATION[:60]),
        chunk(reasoning=LEAKED_DELIBERATION[60:]),
        chunk(content="[EMOTION:thinking] One word, Ryan."),
        chunk(content=" I'll take that as a hello."),
        finish_chunk("stop"),
        usage_chunk(),
    ]
    async with make_gateway(stubs) as gw:
        deltas = await drain(
            gw, turn(thinking=True, thinking_budget=DEFAULT_THINKING_BUDGET)
        )

    body = stubs.a.state.last["body"]
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    assert body["thinking_token_budget"] == DEFAULT_THINKING_BUDGET == 21

    spoken = "".join(d.text for d in deltas if isinstance(d, TextDelta))
    thought = "".join(d.text for d in deltas if isinstance(d, ReasoningDelta))
    # The robot's mouth first: this is the assertion turn 6316 failed.
    assert "Ryan's speaking directly to me" not in spoken, "the deliberation is spoken"
    assert "partial utterance" not in spoken
    assert spoken == "[EMOTION:thinking] One word, Ryan. I'll take that as a hello."
    assert thought == LEAKED_DELIBERATION, "and it arrived as reasoning, in full"


# --------------------------------------------------------------------------
# "images are capped at four"
# --------------------------------------------------------------------------


def image_messages(n: int) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = [{"type": "text", "text": "what is in these?"}]
    parts += [
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,AAAA{i}"}}
        for i in range(n)
    ]
    return [{"role": "user", "content": parts}]


@pytest.mark.asyncio
async def test_four_images_are_sent(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(messages=image_messages(4)))
    assert len(stubs.a.state.requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["stream_turn", "complete", "complete_json"])
async def test_a_fifth_image_is_rejected_before_sending(stubs: Stubs, method: str) -> None:
    messages = image_messages(5)
    async with make_gateway(stubs) as gw:
        with pytest.raises(ImageLimitExceeded) as caught:
            if method == "stream_turn":
                await drain(gw, turn(messages=messages))
            elif method == "complete":
                await gw.complete(completion(messages=messages))
            else:
                await gw.complete_json(json_request(tier="a", messages=messages))
    assert caught.value.count == 5
    assert caught.value.limit == 4
    assert stubs.a.state.requests == []


# --------------------------------------------------------------------------
# stream_turn against a recorded SSE transcript
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stream_turn_yields_text_deltas_in_order(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn())
    texts = [d.text for d in deltas if isinstance(d, TextDelta)]
    assert texts == ["Hello", ", ", "Ryan."]


@pytest.mark.asyncio
async def test_stream_turn_emits_on_every_chunk_and_does_not_buffer(stubs: Stubs) -> None:
    stubs.a.state.script = [chunk(content=c) for c in "abcdef"] + [finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn())
    assert [d.text for d in deltas if isinstance(d, TextDelta)] == list("abcdef")


@pytest.mark.asyncio
async def test_stream_turn_assembles_one_tool_call(stubs: Stubs) -> None:
    stubs.a.state.script = tool_call_script()
    async with make_gateway(stubs) as gw:
        tools = [{"type": "function", "function": {"name": "get_weather"}}]
        deltas = await drain(gw, turn(tools=tools))
    calls = [d for d in deltas if isinstance(d, ToolCallDelta)]
    assert len(calls) == 1
    assert calls[0].id == "chatcmpl-tool-92f3efacbd406137"
    assert calls[0].name == "get_weather"
    assert json.loads(calls[0].arguments_json) == {"city": "Calgary"}
    assert stubs.a.state.last["body"]["tools"][0]["function"]["name"] == "get_weather"


#: The fragments Tier A actually sent on 2026-09-06, copied from
#: `bench/12/partB/00-wire-shape-probe.txt` (`uv run python` against
#: http://127.0.0.1:8000/v1/chat/completions, `tools` + `tool_choice: auto`).
#: They differ from `tool_call_script` above in two ways that matter to the
#: assembler: the opening fragment carries NO `arguments` key at all, and the
#: later ones carry neither `id` nor `type`.
LIVE_TOOL_CALL_FRAGMENTS = [
    {"id": "chatcmpl-tool-9fc8bafa7d59bbca", "type": "function", "index": 0,
     "function": {"name": "get_weather"}},
    {"index": 0, "function": {"arguments": '{"place": "'}},
    {"index": 0, "function": {"arguments": "Toronto"}},
    {"index": 0, "function": {"arguments": '"}'}},
]


@pytest.mark.asyncio
async def test_stream_turn_assembles_the_live_fragment_shape(stubs: Stubs) -> None:
    """Task 12 Part B's wire-shape check, pinned as a regression."""
    stubs.a.state.script = [
        *(chunk(tool_calls=[fragment]) for fragment in LIVE_TOOL_CALL_FRAGMENTS),
        finish_chunk("tool_calls"),
        usage_chunk(prompt=295, cached=0, completion=26),
    ]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn(tools=[{"type": "function",
                                              "function": {"name": "get_weather"}}]))
    (call,) = [d for d in deltas if isinstance(d, ToolCallDelta)]
    assert call.id == "chatcmpl-tool-9fc8bafa7d59bbca"
    assert call.name == "get_weather"
    assert json.loads(call.arguments_json) == {"place": "Toronto"}


@pytest.mark.asyncio
@pytest.mark.parametrize("tools", [None, []], ids=["none", "empty"])
async def test_no_tools_means_no_tools_field(stubs: Stubs, tools: Any) -> None:
    """`registry.py:51-52` and task 12 Part B: an empty registry renders
    `None`, and a falsy `tools` is omitted from the body entirely -- so
    "no tools" is never spelled as `tools: []` on this wire."""
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(tools=tools))
    assert "tools" not in stubs.a.state.last["body"]


@pytest.mark.asyncio
async def test_stream_turn_yields_one_final_usage_with_cached_tokens(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn())
    usages = [d for d in deltas if isinstance(d, UsageDelta)]
    assert len(usages) == 1
    assert deltas[-1] is usages[0]
    assert (usages[0].prompt_tokens, usages[0].cached_tokens, usages[0].completion_tokens) == (
        1600,
        1536,
        7,
    )
    # TASK 46 INSTRUMENT A: `continuous_usage_stats` rides beside
    # `include_usage`; the terminal block is unchanged and is still the only
    # one carrying `prompt_tokens_details`.
    assert stubs.a.state.last["body"]["stream_options"] == {
        "include_usage": True, "continuous_usage_stats": True,
    }


@pytest.mark.asyncio
async def test_cached_tokens_is_none_without_prompt_tokens_details(stubs: Stubs) -> None:
    """`--enable-prompt-tokens-details` off (task 01): the field is None."""
    last = usage_chunk()
    last["usage"].pop("prompt_tokens_details")
    stubs.a.state.script = [chunk(content="hi"), finish_chunk(), last]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn())
    assert deltas[-1].cached_tokens is None
    assert deltas[-1].prompt_tokens == 1600


@pytest.mark.asyncio
async def test_stream_turn_yields_reasoning_deltas(stubs: Stubs) -> None:
    stubs.a.state.script = [
        chunk(reasoning_content="thinking "),
        chunk(reasoning_content="about it"),
        chunk(content="Yes."),
        finish_chunk(),
        usage_chunk(),
    ]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn(thinking=True))
    assert [d.text for d in deltas if isinstance(d, ReasoningDelta)] == ["thinking ", "about it"]
    assert [d.text for d in deltas if isinstance(d, TextDelta)] == ["Yes."]


@pytest.mark.asyncio
async def test_stream_turn_still_yields_usage_when_the_engine_sends_none(stubs: Stubs) -> None:
    stubs.a.state.script = [chunk(content="hi"), finish_chunk()]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn())
    assert isinstance(deltas[-1], UsageDelta)
    assert deltas[-1].prompt_tokens is None


# --------------------------------------------------------------------------
# deadlines and cancellation
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_deadline_of_0_05_raises_deadline_exceeded_and_closes_the_connection(
    stubs: Stubs,
) -> None:
    stubs.a.state.chunk_delay_s = 1.0
    started = time.monotonic()
    async with make_gateway(stubs) as gw:
        with pytest.raises(DeadlineExceeded) as caught:
            await drain(gw, turn(deadline_s=0.05))
    assert caught.value.deadline_s == 0.05
    assert time.monotonic() - started < 1.0
    await _wait_for(lambda: stubs.a.state.streams_aborted == 1)
    assert stubs.a.state.streams_completed == 0


@pytest.mark.asyncio
async def test_complete_raises_deadline_exceeded(stubs: Stubs) -> None:
    stubs.a.state.response_delay_s = 1.0
    async with make_gateway(stubs) as gw:
        with pytest.raises(DeadlineExceeded):
            await gw.complete(completion(deadline_s=0.05))


@pytest.mark.asyncio
async def test_closing_the_iterator_mid_stream_closes_the_http_stream(stubs: Stubs) -> None:
    """`chat.abort`: the caller closes the iterator, the gateway aborts."""
    stubs.a.state.chunk_delay_s = 0.05
    stubs.a.state.script = [chunk(content=f"{i} ") for i in range(200)]
    stubs.a.state.script += [finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        stream = gw.stream_turn(turn())
        first = await stream.__anext__()
        assert isinstance(first, TextDelta)
        await stream.aclose()
        await _wait_for(lambda: stubs.a.state.streams_aborted == 1)
        assert stubs.a.state.streams_completed == 0
        # the pool is reusable straight afterwards
        deltas = await drain(gw, turn(messages=[{"role": "user", "content": "again"}]))
    assert isinstance(deltas[-1], UsageDelta)


@pytest.mark.asyncio
async def test_an_aborted_stream_still_writes_its_ledger_row(stubs: Stubs) -> None:
    stubs.a.state.chunk_delay_s = 0.05
    stubs.a.state.script = [chunk(content=f"{i} ") for i in range(200)]
    stubs.a.state.script += [finish_chunk(), usage_chunk()]
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        stream = gw.stream_turn(turn(tags={"turn_id": "t-1"}))
        await stream.__anext__()
        await stream.aclose()
    assert len(ledger) == 1
    assert ledger.rows[0]["error"] == "GeneratorExit"
    assert ledger.rows[0]["tags"] == {"turn_id": "t-1"}


# --------------------------------------------------------------------------
# the error table
# --------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["stream_turn", "complete", "complete_json"])
async def test_a_refused_connection_raises_tier_unavailable_within_connect_timeout(
    stubs: Stubs, method: str
) -> None:
    dead = GatewayConfig(
        a=TierConfig(
            base_url=f"http://127.0.0.1:{_free_port()}",
            served_model_name="tier-a",
            connect_timeout_s=1.0,
        ),
        b=stubs.config().b,
    )
    started = time.monotonic()
    async with ModelGateway(dead) as gw:
        with pytest.raises(TierUnavailable) as caught:
            if method == "stream_turn":
                await drain(gw, turn())
            elif method == "complete":
                await gw.complete(completion())
            else:
                await gw.complete_json(json_request(tier="a"))
    assert caught.value.tier == "a"
    assert time.monotonic() - started < 1.0


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 404, 500, 503])
@pytest.mark.parametrize("method", ["stream_turn", "complete"])
async def test_http_4xx_and_5xx_raise_engine_error_with_the_body(
    stubs: Stubs, status: int, method: str
) -> None:
    stubs.a.state.status = status
    stubs.a.state.error_body = '{"error": "no such model"}'
    async with make_gateway(stubs) as gw:
        with pytest.raises(EngineError) as caught:
            if method == "stream_turn":
                await drain(gw, turn())
            else:
                await gw.complete(completion())
    assert caught.value.status_code == status
    assert "no such model" in caught.value.body
    assert caught.value.tier == "a"


@pytest.mark.asyncio
async def test_complete_json_raises_bad_json_with_the_raw_text_and_does_not_retry(
    stubs: Stubs,
) -> None:
    stubs.b.state.completion = completion_body(text="Sure! Here you go: {verdict")
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson) as caught:
            await gw.complete_json(json_request())
    assert caught.value.raw == "Sure! Here you go: {verdict"
    assert len(stubs.b.state.requests) == 1


@pytest.mark.asyncio
async def test_complete_json_bad_json_carries_the_engines_finish_reason(stubs: Stubs) -> None:
    """BRIEF 467 (2): a reply `max_tokens` cut says so, so a caller can count
    it apart from a malformed one."""
    stubs.b.state.completion = completion_body(text='{"thought": "he is', finish="length")
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson) as caught:
            await gw.complete_json(json_request())
    assert caught.value.finish_reason == "length"
    stubs.b.state.completion = completion_body(text="Sure! {verdict", finish="stop")
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson) as caught:
            await gw.complete_json(json_request())
    assert caught.value.finish_reason == "stop"


@pytest.mark.asyncio
async def test_complete_json_rejects_json_that_is_not_an_object(stubs: Stubs) -> None:
    stubs.b.state.completion = completion_body(text="[1, 2, 3]")
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson):
            await gw.complete_json(json_request())


# --------------------------------------------------------------------------
# complete and complete_json
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_complete_returns_text_usage_and_finish_reason(stubs: Stubs) -> None:
    stubs.a.state.completion = completion_body(
        text="A red square.", finish="length", prompt=311, cached=256, completion=40
    )
    async with make_gateway(stubs) as gw:
        got = await gw.complete(completion())
    assert isinstance(got, Completion)
    assert got.text == "A red square."
    assert got.finish_reason == "length"
    assert (got.usage.prompt_tokens, got.usage.cached_tokens, got.usage.completion_tokens) == (
        311,
        256,
        40,
    )
    assert stubs.a.state.last["body"].get("stream") is None


@pytest.mark.asyncio
async def test_complete_json_sends_the_schema_and_returns_the_parsed_object(stubs: Stubs) -> None:
    stubs.b.state.completion = completion_body(text='{"verdict": "RESPOND"}')
    async with make_gateway(stubs) as gw:
        got = await gw.complete_json(json_request())
    assert got == {"verdict": "RESPOND"}
    fmt = stubs.b.state.last["body"]["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["schema"]["required"] == ["verdict"]


# --------------------------------------------------------------------------
# the invariants
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_messages_are_never_rewritten_reordered_or_truncated(stubs: Stubs) -> None:
    messages = [
        {"role": "system", "content": "stable prefix"},
        {"role": "user", "content": "volatile tail"},
        {"role": "assistant", "content": "earlier reply"},
        {"role": "user", "content": "now"},
    ]
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(messages=messages))
    assert stubs.a.state.last["body"]["messages"] == messages


@pytest.mark.asyncio
async def test_prefix_id_and_tags_are_never_sent_to_the_engine(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(prefix_id="interactive-v0", tags={"consumer": "turn", "job": "chat"}))
    body = stubs.a.state.last["body"]
    assert "prefix_id" not in body
    assert "tags" not in body
    assert "interactive-v0" not in json.dumps(body)


@pytest.mark.asyncio
async def test_one_pool_per_tier_and_no_request_reaches_the_other_tier(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        await drain(gw, turn(tier="a"))
        await gw.complete(completion(tier="b"))
        assert gw.client("a") is not gw.client("b")
        assert gw.client("a") is gw.client("a")
    assert len(stubs.a.state.requests) == 1
    assert len(stubs.b.state.requests) == 1
    assert stubs.a.state.last["body"]["model"] == "tier-a"
    assert stubs.b.state.last["body"]["model"] == "tier-b"


@pytest.mark.asyncio
async def test_an_unknown_tier_is_refused(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        with pytest.raises(ValueError, match="unknown tier"):
            await gw.complete(completion(tier="c"))


def test_timeouts_are_the_callers_deadline_never_a_library_default() -> None:
    cfg = TierConfig(
        base_url="http://127.0.0.1:8000", served_model_name="tier-a", connect_timeout_s=0.7
    )
    bounded = _timeout(cfg, 3.5)
    assert (bounded.read, bounded.write, bounded.connect) == (3.5, 3.5, 0.7)
    unbounded = _timeout(cfg, None)
    assert (unbounded.read, unbounded.write) == (None, None)
    assert unbounded.connect == 0.7


@pytest.mark.asyncio
async def test_the_pools_own_timeout_has_no_read_default(stubs: Stubs) -> None:
    async with make_gateway(stubs, connect_timeout_s=0.9) as gw:
        assert gw.client("a").timeout.read is None
        assert gw.client("a").timeout.connect == 0.9


@pytest.mark.asyncio
async def test_a_slow_stream_with_no_deadline_is_not_cut_off(stubs: Stubs) -> None:
    stubs.a.state.chunk_delay_s = 0.4
    stubs.a.state.script = [chunk(content="slow"), finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        deltas = await drain(gw, turn(deadline_s=None))
    assert [d.text for d in deltas if isinstance(d, TextDelta)] == ["slow"]


@pytest.mark.asyncio
async def test_an_api_key_is_sent_as_a_bearer_header(stubs: Stubs) -> None:
    async with make_gateway(stubs, api_key="loopback-token") as gw:
        await drain(gw, turn())
    assert stubs.a.state.last["headers"]["authorization"] == "Bearer loopback-token"


@pytest.mark.asyncio
@pytest.mark.parametrize("status,expected", [(200, True), (503, False)])
async def test_health_reports_the_tier(stubs: Stubs, status: int, expected: bool) -> None:
    stubs.a.state.health_status = status
    async with make_gateway(stubs) as gw:
        assert await gw.health("a") is expected


@pytest.mark.asyncio
async def test_health_is_false_when_the_tier_is_refused() -> None:
    cfg = GatewayConfig(
        a=TierConfig(
            base_url=f"http://127.0.0.1:{_free_port()}",
            served_model_name="tier-a",
            connect_timeout_s=0.5,
        ),
        #: Tier B spelled out, because there is no code default to borrow one
        #: from any more (147 B.2, below). This test only ever needed an
        #: address nothing answers on, and now it says so.
        b=TierConfig(
            base_url=f"http://127.0.0.1:{_free_port()}",
            served_model_name="tier-b",
            connect_timeout_s=0.5,
        ),
    )
    async with ModelGateway(cfg) as gw:
        assert await gw.health("a") is False


def test_configuration_comes_from_the_five_contract_names() -> None:
    cfg = GatewayConfig.from_mapping(
        {
            "gateway.tier_a.base_url": "http://127.0.0.1:9000/v1",
            "gateway.tier_a.connect_timeout_s": "1.5",
            #: BOTH base_urls are supplied now: the other four names per tier
            #: still fall back to `TierConfig`'s own field defaults (which are
            #: not addresses), and the address does not.
            "gateway.tier_b.base_url": "http://127.0.0.1:9004",
            "gateway.tier_b.served_model_name": "tier-b",
        }
    )
    assert cfg.a.chat_url == "http://127.0.0.1:9000/v1/chat/completions"
    assert cfg.a.health_url == "http://127.0.0.1:9000/health"
    assert cfg.a.connect_timeout_s == 1.5
    assert cfg.b.base_url == "http://127.0.0.1:9004"
    assert cfg.a.served_model_name == "tier-a", \
        "a served model name is not an address and keeps its default"


def test_NEITHER_TIER_HAS_A_CODE_DEFAULT_FOR_ITS_ADDRESS() -> None:
    """**TASK 147 B.2, ALREADY RULED: a service URL is read from the env with
    NO code default, or its absence fails loudly.**

    `GatewayConfig.default()` shipped `http://127.0.0.1:8000` and
    `http://127.0.0.1:8004`, and `ModelGateway(config=None)` reached for it, so
    a process that failed to configure a tier dialled a dead port on loopback
    instead of saying so. Latent rather than live -- `app.py` builds both tiers
    from `Config`, which carries the env names -- and latent is exactly how
    `192.168.200.2` outlived the cable it named: every consumer carrying the
    default went on calling a dead host while its own health check passed.

    The three ways in are each refused BY NAME, because "something is not
    configured" sends a reader nowhere.
    """
    from brain.gateway import types as types_mod

    #: The constructor that invented addresses is gone outright, not merely
    #: made to raise: a method named `default` that raises is a worse reader's
    #: experience than one that does not exist.
    assert not hasattr(GatewayConfig, "default"), \
        "GatewayConfig.default() is back and it can only invent an address"

    #: One tier at a time, so a half-fixed `from_mapping` cannot pass.
    for missing in ("a", "b"):
        values = {
            f"gateway.tier_{t}.base_url": "http://127.0.0.1:9000"
            for t in ("a", "b")
            if t != missing
        }
        with pytest.raises(GatewayUnconfigured) as caught:
            GatewayConfig.from_mapping(values)
        assert f"gateway.tier_{missing}.base_url" in str(caught.value), \
            f"the refusal does not name the missing name: {caught.value}"

    #: And an empty value is the same as an absent one: a blank in an env file
    #: is a mistake, not a request for loopback.
    with pytest.raises(GatewayUnconfigured):
        GatewayConfig.from_mapping(
            {"gateway.tier_a.base_url": "  ", "gateway.tier_b.base_url": "x"})

    #: The bare constructor no longer invents a config.
    with pytest.raises(GatewayUnconfigured):
        ModelGateway()

    #: AND THE DENOMINATOR, over the module's CODE and not its prose: a grep of
    #: the source matches the docstring explaining why there is no address,
    #: which is the shape where a check passes on the comment describing the
    #: thing it checks for (`test_decision_client.py`'s own form). Only
    #: non-docstring string CONSTANTS count.
    import ast

    tree = ast.parse(Path(types_mod.__file__).read_text())
    docstrings = {
        id(ast.get_docstring(node, clean=False))
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef))
    }
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node.value) not in docstrings
    ]
    bad = [t for t in literals if any(c.isdigit() for c in t) and t.count(".") >= 3]
    assert not bad, f"the module carries a literal address: {bad}"


# --------------------------------------------------------------------------
# the ledger row
# --------------------------------------------------------------------------

LEDGER_FIELDS = {
    "ts",
    "method",
    "tier",
    "priority",
    "prefix_id",
    "deadline_s",
    "ttft_ms",
    "total_ms",
    "prompt_tokens",
    "cached_tokens",
    "completion_tokens",
    "reasoning_tokens",
    "finish_reason",
    #: TASK 111 D.4. The engine's own `chatcmpl-...`, so a row here and a line
    #: in the engine's log are the same call rather than two things joined on a
    #: timestamp. This set is what caught the new column, which is what it is
    #: for.
    "request_id",
    "system_sha",
    "error",
    "error_message",
    "tags",
}


@pytest.mark.asyncio
async def test_a_streamed_call_writes_one_ledger_row_with_every_contract_field(
    stubs: Stubs,
) -> None:
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        req = turn(prefix_id="interactive-v0", deadline_s=30.0, tags={"consumer": "turn"})
        await drain(gw, req)
    assert len(ledger) == 1
    row = ledger.rows[0]
    assert set(row) == LEDGER_FIELDS
    assert row["method"] == "stream_turn"
    assert row["tier"] == "a"
    assert row["priority"] == 0
    assert row["prefix_id"] == "interactive-v0"
    assert row["deadline_s"] == 30.0
    assert row["ttft_ms"] is not None and row["ttft_ms"] > 0
    assert row["total_ms"] >= row["ttft_ms"]
    assert (row["prompt_tokens"], row["cached_tokens"], row["completion_tokens"]) == (1600, 1536, 7)
    # The default script's engine sends no `completion_tokens_details`: absent
    # stays absent, and `None` is not `0`.
    assert row["reasoning_tokens"] is None
    assert row["finish_reason"] == "stop"
    assert row["error"] is None
    assert row["tags"] == {"consumer": "turn"}


@pytest.mark.asyncio
async def test_the_ledger_row_carries_the_reasoning_count_from_completion_tokens_details(
    stubs: Stubs,
) -> None:
    """Task 40, 2026-09-17: the instrument for `thinking_token_budget`.

    The budget shipped at 22:27:58Z with nothing on the row that could show it
    was honoured -- `/health` said what the process INTENDED to send, and the
    ledger said nothing at all. The count is on the wire and always has been;
    the row builder simply never asked for it.

    **Where it is.** `usage.completion_tokens_details.reasoning_tokens` --
    NESTED, like `cached_tokens` under `prompt_tokens_details` and unlike
    every other count on this row. It is NOT `usage.reasoning_tokens`: that
    key was absent on all 84 live responses read off this engine (vLLM
    0.1.dev20073+g8e685d198) -- 30 in the evening's budget probe, 54 in the
    budget sweep, and the two printed in full in
    `bench/32/route2/00-thinking-off.txt`.
    """
    ledger = InMemoryLedger()
    stubs.a.state.script = [
        chunk(role="assistant", content=""),
        chunk(reasoning="Ryan asked. Answer short."),  # `reasoning` on this box
        chunk(content="Morning."),
        finish_chunk("stop"),
        usage_chunk(prompt=1600, cached=1536, completion=27, reasoning=20),
    ]
    async with make_gateway(stubs, ledger=ledger) as gw:
        await drain(gw, turn(thinking=True, thinking_budget=21))
    row = ledger.rows[0]
    assert row["reasoning_tokens"] == 20
    # and it is a part of the completion, not a second total
    assert row["completion_tokens"] == 27


@pytest.mark.asyncio
async def test_a_non_streaming_call_carries_the_reasoning_count_too(stubs: Stubs) -> None:
    """`complete` reads the same block off the response body."""
    ledger = InMemoryLedger()
    body = completion_body(text="Yes.", completion=31)
    body["usage"]["completion_tokens_details"] = {"reasoning_tokens": 20}
    stubs.a.state.completion = body
    async with make_gateway(stubs, ledger=ledger) as gw:
        await gw.complete(completion(thinking=True, thinking_budget=21))
    assert ledger.rows[0]["reasoning_tokens"] == 20


@pytest.mark.asyncio
async def test_an_engine_that_sends_no_reasoning_count_leaves_the_row_none(
    stubs: Stubs,
) -> None:
    """Absent is `None`, and `None` is not `0`.

    `None` is "the engine returned no count"; `0` is "the engine returned a
    count of zero", which is what this engine reports on every thinking-OFF
    call -- so `0` does NOT mean "asked to think and thought nothing", and
    `None` does not mean "not asked". This very test proves it: the second
    half drives an ordinary `turn()` and asserts the row reads `0`. What the
    request asked for is `turn_request.thinking`, never this field.

    A ratio with no denominator is not a measurement -- the distinction
    `voice.vad_per_turn` already draws with its null. The two cases are
    asserted side by side so neither can quietly become the other.

    (Prose reconciled 2026-09-25 with `ledger.LedgerRow.reasoning_tokens` and
    `gateway._Call.take_usage`, which gave opposite meanings for `0` against
    `None` until results 109 Part A s6. Assertions unchanged.)
    """
    ledger = InMemoryLedger()
    stubs.a.state.script = [
        chunk(role="assistant", content=""),
        chunk(content="Morning."),
        finish_chunk("stop"),
        usage_chunk(completion=7),           # no completion_tokens_details
    ]
    async with make_gateway(stubs, ledger=ledger) as gw:
        await drain(gw, turn())
    assert ledger.rows[0]["reasoning_tokens"] is None

    stubs.a.state.script[-1] = usage_chunk(completion=7, reasoning=0)
    ledger2 = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger2) as gw:
        await drain(gw, turn())
    row = ledger2.rows[0]
    assert row["reasoning_tokens"] == 0
    assert row["reasoning_tokens"] is not None


@pytest.mark.asyncio
async def test_the_ledger_row_is_written_by_the_time_the_usage_delta_arrives(
    stubs: Stubs,
) -> None:
    """A consumer may stop at the usage delta; the row is already written."""
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        stream = gw.stream_turn(turn())
        async for delta in stream:
            if isinstance(delta, UsageDelta):
                break
        assert len(ledger) == 1
        assert ledger.rows[0]["error"] is None
        await stream.aclose()
    assert len(ledger) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["complete", "complete_json"])
async def test_a_non_streaming_call_writes_one_ledger_row(stubs: Stubs, method: str) -> None:
    stubs.b.state.completion = completion_body(text='{"verdict": "SILENT"}', prompt=300, cached=128)
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        if method == "complete":
            await gw.complete(completion(tier="b", priority=1))
        else:
            await gw.complete_json(json_request(priority=1))
    assert len(ledger) == 1
    row = ledger.rows[0]
    assert row["method"] == method
    assert row["tier"] == "b"
    assert (row["prompt_tokens"], row["cached_tokens"]) == (300, 128)
    assert row["error"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "make_failure,error_class",
    [
        ("status", "EngineError"),
        ("deadline", "DeadlineExceeded"),
    ],
)
async def test_a_failed_call_writes_a_ledger_row_naming_the_error_class(
    stubs: Stubs, make_failure: str, error_class: str
) -> None:
    ledger = InMemoryLedger()
    if make_failure == "status":
        stubs.a.state.status = 500
        stubs.a.state.error_body = "boom"
        req = turn()
    else:
        stubs.a.state.chunk_delay_s = 1.0
        req = turn(deadline_s=0.05)
    async with make_gateway(stubs, ledger=ledger) as gw:
        with pytest.raises(Exception):  # noqa: B017 - the class is the assertion below
            await drain(gw, req)
    assert len(ledger) == 1
    assert ledger.rows[0]["error"] == error_class
    assert ledger.rows[0]["total_ms"] > 0


@pytest.mark.asyncio
async def test_a_ledger_sink_that_raises_never_breaks_a_call(stubs: Stubs) -> None:
    class Angry:
        def write(self, row: dict[str, Any]) -> None:
            raise RuntimeError("the store is closed")

    async with ModelGateway(stubs.config(), ledger=Angry()) as gw:
        deltas = await drain(gw, turn())
    assert isinstance(deltas[-1], UsageDelta)


@pytest.mark.asyncio
async def test_store_ledger_sink_appends_through_the_store_contract(stubs: Stubs) -> None:
    class FakeStore:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, Any], str]] = []

        def append(self, table: str, value: dict[str, Any], *, writer: str) -> int:
            self.calls.append((table, value, writer))
            return len(self.calls)

    store = FakeStore()
    async with ModelGateway(stubs.config(), ledger=store_ledger_sink(store)) as gw:
        await drain(gw, turn())
    assert len(store.calls) == 1
    table, value, writer = store.calls[0]
    assert (table, writer) == ("ledger", "model_gateway")
    assert value["source"] == "model_gateway"
    assert json.loads(value["json"])["method"] == "stream_turn"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


async def _wait_for(predicate: Any, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not reached within the timeout")


# --------------------------------------------------------------------------
# the ambient registry and the abort, task 14 Part F.6
#
# `REWRITE-PLAN.md` 6.1's yield rule has two halves. `AmbientHeld` is the
# first: a priority-1 Tier A call is not *made* while the robot speaks. This
# is the second, which Part F.3.7 measured the cost of leaving out -- 16 of 41
# turns queued behind a call that was already out, TTFT p50 3,017 ms against
# 571 ms. The ruling: "a voice turn arriving while a priority-1 Tier A call is
# in flight aborts that call (stream close, vLLM stops on disconnect) instead
# of waiting behind it, and the job retries after the reply".
# --------------------------------------------------------------------------


class _Valve:
    """The duck type `abort_ambient` notes an abort on. `SpeechHold`'s."""

    def __init__(self) -> None:
        self.aborted: list[str] = []
        self.held: list[str] = []

    def note_aborted(self, name: str) -> None:
        self.aborted.append(name)

    def note_held(self, name: str) -> None:  # pragma: no cover - not exercised
        self.held.append(name)


@pytest.mark.asyncio
async def test_an_ambient_complete_in_flight_is_aborted_for_a_voice_turn(
    stubs: Stubs,
) -> None:
    """The non-streaming case, which is the one the appraiser and the
    summariser use. Cancelling the pending request closes the connection;
    measured against Tier A itself in `bench/14/partF6/` -- a 300-token
    priority-1 request runs 48.8 s uncancelled and the engine's
    `num_requests_running` is back to baseline 2.5-3.6 s after the cancel.

    BRIEF 813: the order is the test's, not a clock's. The stub HOLDS the
    request until the test releases it (it was a 5 s `response_delay_s`, and a
    land under the 12-shard load saw the answer arrive before the abort: DID
    NOT RAISE). The abort is sent once the stub has the request, so the call
    is provably on the wire; the stub is released only after the abort, so a
    gateway whose abort does not cancel the request gets its answer and the
    `raises` is red, and one that does is aborted whatever the box's load."""
    state = stubs.a.state
    state.hold = threading.Event()
    ledger = InMemoryLedger()
    valve = _Valve()
    try:
        async with make_gateway(stubs, ledger=ledger) as gw:
            gw.ambient_hold = valve
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None, tags={"consumer": "history_summary"})))
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the call ended before the stub had its request")
            in_flight = gw.ambient_in_flight("a")
            assert in_flight[0]["consumer"] == "history_summary"
            assert in_flight[0]["method"] == "complete"

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["history_summary"]
            #: the engine would answer now: only the abort stands between the
            #: caller and a normal return.
            state.hold.set()
            with pytest.raises(AmbientAborted) as caught:
                await call
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()

    assert caught.value.consumer == "history_summary"
    assert AmbientAborted.REASON in str(caught.value)
    assert gw.ambient_in_flight() == [], "the registry is emptied by the finally"
    #: BRIEF 817: the row says the abort found the call on the wire.
    aborted = [r for r in ledger.rows if r.get("error") == "AmbientAborted"]
    assert [r.get(ABORTED_IN) for r in aborted] == [ABORTED_IN_IN_FLIGHT]


# --------------------------------------------------------------------------
# BRIEF 815 (personality.md section 9, decision 216): an ambient call that is
# still WAITING on a full pool when the abort for his voice turn arrives. The
# abort has nothing to cancel then; before 815 nothing read `aborted_by` after
# the acquire, so the call went out beside his turn. The order is the test's:
# the pool's wait signals the test when the call is parked in it, the abort is
# sent, and only then is a slot handed back. `POOL_ACQUIRE_S` is lifted so no
# wall deadline can end the wait first.
# --------------------------------------------------------------------------


@contextlib.contextmanager
def _full_pool_with_a_waiter(gw: ModelGateway, monkeypatch: pytest.MonkeyPatch):
    """Tier A's pool filled by the robot's own (fake) holders, and an event
    set the moment a call enters the pool's wait. Yields (pool, holders,
    waiting); every holder still held is handed back on the way out."""
    import brain.gateway.gateway as gateway_module

    monkeypatch.setattr(gateway_module, "POOL_ACQUIRE_S", 600.0)
    pool = gw._pool("a")
    holders = [pool.take(completion(tags={"consumer": f"holder{i}"}))
               for i in range(pool.size)]
    assert pool.full
    waiting = asyncio.Event()
    wait_free = pool.wait_free

    async def signalled(timeout_s: float) -> bool:
        waiting.set()
        return await wait_free(timeout_s)

    monkeypatch.setattr(pool, "wait_free", signalled)
    try:
        yield pool, holders, waiting
    finally:
        for lease in holders:
            pool.release(lease)


@pytest.mark.asyncio
async def test_an_ambient_call_waiting_on_a_full_pool_is_aborted_for_a_voice_turn(
    stubs: Stubs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pool full, an ambient call waiting, the abort arrives, a slot frees:
    the ambient call raises `AmbientAborted`, posts nothing, hands its slot
    back, and his voice call goes out on it."""
    from brain.gateway.pool import HIS_TURN_TAG

    state = stubs.a.state
    ledger = InMemoryLedger()
    valve = _Valve()
    async with make_gateway(stubs, ledger=ledger) as gw:
        gw.ambient_hold = valve
        with _full_pool_with_a_waiter(gw, monkeypatch) as (pool, holders, waiting):
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None, tags={"consumer": "history_summary"})))
            parked = asyncio.ensure_future(waiting.wait())
            await asyncio.wait({parked, call}, return_when=asyncio.FIRST_COMPLETED)
            assert parked.done() and not call.done(), (
                "the call ended before it was waiting on the pool")
            assert gw.ambient_in_flight("a")[0]["consumer"] == "history_summary"

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["history_summary"]
            #: a slot frees: only the post-acquire check stands between the
            #: waiting call and the wire now.
            pool.release(holders.pop())
            with pytest.raises(AmbientAborted) as caught:
                await call

            assert state.requests == [], "the aborted call posted nothing"
            assert pool.in_use == pool.size - 1, "its slot was handed back"
            assert not pool.full

            voice = await gw.complete(completion(
                priority=0, deadline_s=None,
                tags={"consumer": "turn", HIS_TURN_TAG: "1"}))
            assert voice.text
            assert len(state.requests) == 1, "only his voice call reached the engine"

    assert caught.value.consumer == "history_summary"
    assert AmbientAborted.REASON in str(caught.value)
    assert gw.ambient_in_flight() == [], "the registry is emptied by the finally"
    aborted = [r for r in ledger.rows if r.get("error") == "AmbientAborted"]
    assert len(aborted) == 1, "one row for the aborted call, as an in-flight abort writes"
    assert aborted[0]["tags"]["consumer"] == "history_summary"
    #: BRIEF 817: and it says where the abort found it.
    assert aborted[0].get(ABORTED_IN) == ABORTED_IN_WAITING
    assert [r.get(ABORTED_IN) for r in ledger.rows if r is not aborted[0]] == [None], \
        "his voice call's row carries no aborted_in"


@pytest.mark.asyncio
async def test_an_ambient_call_waiting_on_a_full_pool_and_not_aborted_proceeds(
    stubs: Stubs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The check reads the abort only: a waiting call no one aborted is sent
    when a slot frees, and answers."""
    state = stubs.a.state
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        with _full_pool_with_a_waiter(gw, monkeypatch) as (pool, holders, waiting):
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None, tags={"consumer": "history_summary"})))
            parked = asyncio.ensure_future(waiting.wait())
            await asyncio.wait({parked, call}, return_when=asyncio.FIRST_COMPLETED)
            assert parked.done() and not call.done(), (
                "the call ended before it was waiting on the pool")
            pool.release(holders.pop())
            result = await call
            assert result.text
            assert len(state.requests) == 1
            assert pool.in_use == pool.size - 1

    assert [r.get("error") for r in ledger.rows] == [None]
    assert ABORTED_IN not in ledger.rows[0], "a call not aborted carries no aborted_in"


# --------------------------------------------------------------------------
# BRIEF 817 (personality.md section 9, decision 216): 815's check on the
# STREAMING path. `stream_turn` registered its ambient call before `_acquire`
# and first read `aborted_by` inside the read loop, after `client.stream()` had
# POSTed, so a streamed ambient call (the warm, an ambient turn) aborted while
# it waited on the pool still reached the engine beside his turn. Same event
# form as 815's: the pool's wait signals the park, the abort is sent, and only
# then does a slot free. The row says where the abort found the call.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_waiting_on_a_full_pool_is_aborted_before_it_posts(
    stubs: Stubs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pool full, a streamed ambient call parked, the abort arrives, a slot
    frees: it raises `AmbientAborted`, the stub sees no request, his voice
    stream goes out alone, and the row says `waiting`."""
    from brain.gateway.pool import HIS_TURN_TAG

    state = stubs.a.state
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        gw.ambient_hold = _Valve()
        with _full_pool_with_a_waiter(gw, monkeypatch) as (pool, holders, waiting):
            stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
            call = asyncio.ensure_future(stream.__anext__())
            parked = asyncio.ensure_future(waiting.wait())
            await asyncio.wait({parked, call}, return_when=asyncio.FIRST_COMPLETED)
            assert parked.done() and not call.done(), (
                "the stream ended before it was waiting on the pool")
            assert gw.ambient_in_flight("a")[0]["consumer"] == "warm"
            assert gw.ambient_in_flight("a")[0]["method"] == "stream_turn"

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["warm"]
            #: a slot frees: only the post-acquire check stands between the
            #: parked stream and the wire now.
            pool.release(holders.pop())
            with pytest.raises(AmbientAborted) as caught:
                await call

            assert state.requests == [], "the aborted stream posted nothing"
            assert pool.in_use == pool.size - 1, "its slot was handed back"

            voice = [d async for d in gw.stream_turn(turn(
                tags={"consumer": "turn", HIS_TURN_TAG: "1"}))]
            assert isinstance(voice[0], TextDelta)
            assert isinstance(voice[-1], UsageDelta)
            assert len(state.requests) == 1, "only his voice stream reached the engine"
            assert state.streams_completed == 1 and state.streams_aborted == 0

    assert caught.value.consumer == "warm"
    assert gw.ambient_in_flight() == [], "the registry is emptied by the finally"
    aborted = [r for r in ledger.rows if r.get("error") == "AmbientAborted"]
    assert len(aborted) == 1, "one row for the aborted stream"
    assert aborted[0]["method"] == "stream_turn"
    assert aborted[0]["tags"]["consumer"] == "warm"
    assert aborted[0].get(ABORTED_IN) == ABORTED_IN_WAITING
    assert [r.get(ABORTED_IN) for r in ledger.rows if r is not aborted[0]] == [None]


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_aborted_in_flight_says_in_flight(
    stubs: Stubs,
) -> None:
    """The other state: the stub HOLDS the posted stream (813's events), the
    abort is sent once the stub has it, then the stub answers. It raises, and
    its row says `in_flight`."""
    state = stubs.a.state
    state.hold = threading.Event()
    ledger = InMemoryLedger()
    try:
        async with make_gateway(stubs, ledger=ledger) as gw:
            gw.ambient_hold = _Valve()
            stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
            call = asyncio.ensure_future(stream.__anext__())
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the stream ended before the stub had its request")

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["warm"]
            state.hold.set()
            with pytest.raises(AmbientAborted):
                await call
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()

    assert len(state.requests) == 1, "this one was on the wire"
    aborted = [r for r in ledger.rows if r.get("error") == "AmbientAborted"]
    assert [r.get(ABORTED_IN) for r in aborted] == [ABORTED_IN_IN_FLIGHT]


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_waiting_on_a_full_pool_and_not_aborted_proceeds(
    stubs: Stubs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The check reads the abort only: a parked stream no one aborted is sent
    when a slot frees, streams to its end, and its row carries no aborted_in."""
    state = stubs.a.state
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        with _full_pool_with_a_waiter(gw, monkeypatch) as (pool, holders, waiting):
            stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
            call = asyncio.ensure_future(stream.__anext__())
            parked = asyncio.ensure_future(waiting.wait())
            await asyncio.wait({parked, call}, return_when=asyncio.FIRST_COMPLETED)
            assert parked.done() and not call.done(), (
                "the stream ended before it was waiting on the pool")
            pool.release(holders.pop())
            first = await call
            rest = [d async for d in stream]
            assert isinstance(first, TextDelta)
            assert isinstance(rest[-1], UsageDelta)
            assert len(state.requests) == 1
            assert pool.in_use == pool.size - 1

    assert [r.get("error") for r in ledger.rows] == [None]
    assert ABORTED_IN not in ledger.rows[0]


# --------------------------------------------------------------------------
# BRIEF 819 (personality.md section 9, decision 216): 817's last window. An
# abort that arrives after `stream_turn`'s POST and before the response
# headers found nothing bound to the handle (the read loop had not begun), so
# the stream waited for the headers and the cancel reached the engine late,
# beside his turn. The stub HOLDS the headers on an event; the abort is sent
# once the stub has the request; the call must raise before the event is set.
# --------------------------------------------------------------------------

#: A hang guard only, never an order: on a gateway with the window open the
#: call waits for headers the stub never sends, and this turns that hang into
#: a failure. The pass path never reaches it; the order is asserted on events.
_HANG_GUARD_S = 60.0


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_aborted_before_its_headers_raises_at_once(
    stubs: Stubs,
) -> None:
    """POSTed, headers held: the abort cancels the wait for the headers, the
    call raises `AmbientAborted` while the stub still holds them, the stub sees
    the connection close, the slot is handed back, his voice stream goes out,
    and the row says `in_flight`."""
    from brain.gateway.pool import HIS_TURN_TAG

    state = stubs.a.state
    held = threading.Event()
    state.hold = held
    ledger = InMemoryLedger()
    try:
        async with make_gateway(stubs, ledger=ledger) as gw:
            gw.ambient_hold = _Valve()
            stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
            call = asyncio.ensure_future(stream.__anext__())
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the stream ended before the stub had its request")

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["warm"]
            done, _ = await asyncio.wait({call}, timeout=_HANG_GUARD_S)
            assert call in done, (
                "the aborted stream is still waiting for its response headers")
            #: the order: it raised while the stub still held the headers.
            assert not held.is_set(), "the headers were released before it raised"
            with pytest.raises(AmbientAborted) as caught:
                call.result()

            closed = asyncio.ensure_future(asyncio.to_thread(state.disconnected.wait))
            await closed
            assert state.disconnected.is_set(), "the stub saw the connection close"
            pool = gw._pool("a")
            assert pool.in_use == 0, "its slot was handed back"

            #: his turn: the held handler keeps its own event; this one is not held.
            state.hold = None
            voice = [d async for d in gw.stream_turn(turn(
                tags={"consumer": "turn", HIS_TURN_TAG: "1"}))]
            assert isinstance(voice[0], TextDelta)
            assert isinstance(voice[-1], UsageDelta)
            assert len(state.requests) == 2, "the aborted POST, then his voice stream"
            assert state.streams_completed == 1
    finally:
        #: never leave the stub's handler (or the wait threads) held
        held.set()
        state.arrived.set()
        state.disconnected.set()

    assert caught.value.consumer == "warm"
    assert gw.ambient_in_flight() == [], "the registry is emptied by the finally"
    aborted = [r for r in ledger.rows if r.get("error") == "AmbientAborted"]
    assert len(aborted) == 1, "one row for the aborted stream"
    assert aborted[0]["method"] == "stream_turn"
    assert aborted[0].get(ABORTED_IN) == ABORTED_IN_IN_FLIGHT
    assert [r.get(ABORTED_IN) for r in ledger.rows if r is not aborted[0]] == [None]


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_not_aborted_while_its_headers_are_held_proceeds(
    stubs: Stubs,
) -> None:
    """The other side: the same held headers and no abort. Released, the
    stream reads to its end, the connection is not closed under it, and its
    row carries no aborted_in."""
    state = stubs.a.state
    held = threading.Event()
    state.hold = held
    ledger = InMemoryLedger()
    try:
        async with make_gateway(stubs, ledger=ledger) as gw:
            gw.ambient_hold = _Valve()
            stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
            call = asyncio.ensure_future(stream.__anext__())
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the stream ended before the stub had its request")
            assert gw.ambient_in_flight("a")[0]["consumer"] == "warm"

            held.set()
            first = await call
            rest = [d async for d in stream]
            assert isinstance(first, TextDelta)
            assert isinstance(rest[-1], UsageDelta)
            assert state.streams_completed == 1 and state.streams_aborted == 0
            assert not state.disconnected.is_set()
            assert gw._pool("a").in_use == 0
    finally:
        held.set()
        state.arrived.set()

    assert [r.get("error") for r in ledger.rows] == [None]
    assert ABORTED_IN not in ledger.rows[0]


# --------------------------------------------------------------------------
# BRIEF 820 (personality.md section 9, decision 216): 819 left his turn's own
# pool preemption blind to one state. `lease.send` was not set for a stream's
# open, so `Lease.stoppable` was False while an ambient stream waited for its
# headers and only `abort_ambient` could reach it. The entry task is now the
# lease's `send`: preemption stops that lease as it stops a posted call. The
# stub HOLDS the headers on an event; no `abort_ambient` call is made.
# --------------------------------------------------------------------------


def _his_voice() -> TurnRequest:
    from brain.gateway.pool import HIS_TURN_TAG

    return turn(tags={"consumer": "turn", HIS_TURN_TAG: "1"})


async def _preempt_a_held_ambient_call(gw: ModelGateway, state: StubState,
                                       start: Any) -> BaseException | None:
    """Tier A's pool filled: every slot but one by holders with nothing to
    close (never stoppable), the last by the ambient call `start()` begins,
    held by the stub before its response headers. His voice stream then asks
    for a slot. Asserts the order on events; returns what the ambient call
    raised."""
    held = threading.Event()
    state.hold = held
    state.arrived = threading.Event()
    state.disconnected = threading.Event()
    pool = gw._pool("a")
    client = pool.client
    holders = [pool.take(completion(tags={"consumer": f"holder{i}"}))
               for i in range(pool.size - 1)]
    try:
        call = asyncio.ensure_future(start())
        arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
        await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
        assert arrived.done() and not call.done(), (
            "the ambient call ended before the stub had its request")
        assert pool.full
        (lease,) = [x for x in pool.leases.values() if x not in holders]
        assert lease.stoppable, "an ambient call held at its headers can be stopped"

        #: his request is not held; the ambient handler keeps its own event.
        state.hold = None
        voice = gw.stream_turn(_his_voice())
        first = asyncio.ensure_future(voice.__anext__())
        done, _ = await asyncio.wait({call}, timeout=_HANG_GUARD_S)
        assert call in done, "the ambient call was not preempted for his turn"
        #: the order: it raised while the stub still held its headers.
        assert not held.is_set(), "the headers were released before it raised"
        assert isinstance(await first, TextDelta)
        rest = [d async for d in voice]
        assert isinstance(rest[-1], UsageDelta)
        assert gw.client("a") is client, (
            "his turn took the preempted slot, not a fresh client")
        assert await asyncio.to_thread(state.disconnected.wait, _HANG_GUARD_S), (
            "the stub saw the preempted call's connection close")
        assert pool.in_use == len(holders), "the preempted slot was handed back"
        return call.exception()
    finally:
        #: never leave the stub's handler (or the wait threads) held
        held.set()
        state.arrived.set()
        state.disconnected.set()
        for holder in holders:
            pool.release(holder)


@pytest.mark.asyncio
async def test_a_streamed_ambient_call_held_at_its_headers_is_preempted_for_his_turn(
    stubs: Stubs,
) -> None:
    """Pool full, an ambient stream (the warm) holding at its headers, his
    voice stream asks for a slot and nobody calls `abort_ambient`: the warm is
    preempted while its headers are held, its connection closed, and his
    stream takes its slot. The row is the row a preempted posted call writes
    (the same scenario run on a one-shot ambient call), and nothing aborted
    it through the handle.

    BRIEF 822: both are ambient (a handle), so each ends as an abort does:
    `AmbientAborted`, `aborted_in: in_flight`, `aborted_by: preempt`."""
    state = stubs.a.state
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        valve = _Valve()
        gw.ambient_hold = valve
        stream = gw.stream_turn(turn(priority=1, tags={"consumer": "warm"}))
        streamed = await _preempt_a_held_ambient_call(gw, state, stream.__anext__)
        posted = await _preempt_a_held_ambient_call(
            gw, state, lambda: gw.complete(completion(tags={"consumer": "gist"})))
        assert valve.aborted == [], "no abort_ambient was made"
        assert gw.ambient_in_flight() == []

    assert isinstance(streamed, AmbientAborted), streamed
    assert streamed.consumer == "warm"
    assert isinstance(posted, AmbientAborted), posted
    rows = {(r.get("tags") or {}).get("consumer"): r for r in ledger.rows}
    warm, gist = rows["warm"], rows["gist"]
    assert warm["method"] == "stream_turn"
    assert warm.get("error") == gist.get("error") == "AmbientAborted"
    assert warm.get(ABORTED_IN) == gist.get(ABORTED_IN) == ABORTED_IN_IN_FLIGHT, (
        "the stream's row says what a preempted posted call's row says")
    assert warm.get(ABORTED_BY) == gist.get(ABORTED_BY) == ABORTED_BY_PREEMPT


# --------------------------------------------------------------------------
# BRIEF 822 (personality.md section 9, decision 216: cancelled work resumes
# after). 820's preemption reached an ambient call, but the call raised
# `PoolPreempted`, which no consumer catches: the work was lost, not resumed,
# and its row had no `aborted_in`. A preempted call WITH an ambient handle now
# ends as an abort does (`AmbientAborted`, `aborted_in`, `aborted_by:
# preempt`, its deferrable scope's loss) and resumes by the abort's own route
# (`scheduler.hold.ask_deferrable`: wait on the hold, ask again). The stub
# HOLDS the ambient request on an event; his turn's hold double says when the
# retry may start; nothing waits on a clock.
# --------------------------------------------------------------------------


class _HisTurnHold:
    """`SpeechHold`'s deferring/on_clear duck type for `wait_to_start`:
    deferring while his turn is out. `waiting` is set the moment a caller
    starts waiting on it, which is the event "the lost call is due again"."""

    def __init__(self) -> None:
        self.his = False
        self.waiting = threading.Event()
        self._wakes: list[Any] = []

    def deferring(self) -> bool:
        return self.his

    def on_clear(self, wake: Any) -> bool:
        if not self.his:
            return False
        self._wakes.append(wake)
        self.waiting.set()
        return True

    def clear(self) -> None:
        self.his = False
        wakes, self._wakes = self._wakes, []
        for wake in wakes:
            wake("his turn is over")


async def _read_text(stream: Any) -> str:
    return "".join([d.text async for d in stream if isinstance(d, TextDelta)])


async def _a_preempted_ambient_call_resumes(stubs: Stubs, ask: Any,
                                            consumer: str) -> list[dict[str, Any]]:
    """Tier A's pool full but one slot; the ambient call `ask()` makes runs
    through `ask_deferrable` (the abort's resume route) and is held by the
    stub before its response; his voice stream preempts it. Asserts, on
    events: the lost call waits on the hold (not raised to its caller), his
    turn reads to its end on the slot, and once the hold clears the call is
    asked again and returns. Returns the consumer's ledger rows."""
    from brain.scheduler.hold import ask_deferrable

    state = stubs.a.state
    held = threading.Event()
    state.hold = held
    state.arrived = threading.Event()
    state.disconnected = threading.Event()
    ledger = InMemoryLedger()
    hold = _HisTurnHold()
    try:
        async with make_gateway(stubs, ledger=ledger) as gw:
            gw.ambient_hold = _Valve()
            pool = gw._pool("a")
            holders = [pool.take(completion(tags={"consumer": f"holder{i}"}))
                       for i in range(pool.size - 1)]
            try:
                work = asyncio.ensure_future(
                    ask_deferrable(hold, consumer, lambda: ask(gw)))
                arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
                await asyncio.wait({arrived, work}, return_when=asyncio.FIRST_COMPLETED)
                assert arrived.done() and not work.done(), (
                    "the ambient call ended before the stub had its request")
                assert pool.full

                #: his turn is admitted (the hold defers) and asks for a slot;
                #: his own request is not held by the stub.
                hold.his = True
                state.hold = None
                voice = gw.stream_turn(_his_voice())
                first = asyncio.ensure_future(voice.__anext__())
                waiting = asyncio.ensure_future(asyncio.to_thread(hold.waiting.wait))
                done, _ = await asyncio.wait({waiting, work}, timeout=_HANG_GUARD_S,
                                             return_when=asyncio.FIRST_COMPLETED)
                assert waiting in done and not work.done(), (
                    "the preempted call was not kept to resume: "
                    f"{work.exception() if work.done() else 'no event'!r}")
                assert not held.is_set(), "it was preempted while the stub held it"
                lost = [r for r in ledger.rows
                        if (r.get("tags") or {}).get("consumer") == consumer]
                assert len(lost) == 1, "the lost attempt wrote its row before the wait"

                assert isinstance(await first, TextDelta)
                assert isinstance([d async for d in voice][-1], UsageDelta)
                assert pool.in_use == len(holders), "his turn handed the slot back"

                hold.clear()
                done, _ = await asyncio.wait({work}, timeout=_HANG_GUARD_S)
                assert work in done, "the lost call was not asked again"
                assert work.result() in ("Hi.", "Hello, Ryan."), work.result()
            finally:
                for holder in holders:
                    pool.release(holder)
            assert gw.ambient_in_flight() == []
    finally:
        #: never leave the stub's handler (or the wait threads) held
        held.set()
        state.arrived.set()
        state.disconnected.set()
        hold.waiting.set()
    return [r for r in ledger.rows if (r.get("tags") or {}).get("consumer") == consumer]


def _assert_lost_then_resumed(rows: list[dict[str, Any]], method: str) -> None:
    assert [r["method"] for r in rows] == [method, method]
    lost, resumed = rows
    assert lost.get("error") == "AmbientAborted", lost.get("error")
    assert lost.get(ABORTED_IN) == ABORTED_IN_IN_FLIGHT, "where it was"
    assert lost.get(ABORTED_BY) == ABORTED_BY_PREEMPT, "that it was a preemption"
    assert resumed.get("error") is None
    assert ABORTED_IN not in resumed and ABORTED_BY not in resumed


@pytest.mark.asyncio
async def test_a_preempted_posted_ambient_call_resumes_and_its_row_says_preempt(
    stubs: Stubs,
) -> None:
    """A one-shot ambient call (the gist) on the wire when his turn takes its
    slot: the consumer's deferrable route loses it as an abort, waits out his
    turn and asks again; the lost row says `in_flight` and `preempt`."""

    async def ask(gw: ModelGateway) -> str:
        return (await gw.complete(completion(tags={"consumer": "gist"}))).text

    _assert_lost_then_resumed(
        await _a_preempted_ambient_call_resumes(stubs, ask, "gist"), "complete")


@pytest.mark.asyncio
async def test_a_preempted_streamed_ambient_call_resumes_and_its_row_says_preempt(
    stubs: Stubs,
) -> None:
    """The streamed half: an ambient stream held at its headers (820's
    window) when his turn takes its slot resumes by the same route."""

    async def ask(gw: ModelGateway) -> str:
        return await _read_text(gw.stream_turn(
            turn(priority=1, tags={"consumer": "inner_life"})))

    _assert_lost_then_resumed(
        await _a_preempted_ambient_call_resumes(stubs, ask, "inner_life"), "stream_turn")


@pytest.mark.asyncio
async def test_a_preempted_call_with_no_ambient_handle_keeps_pool_preempted(
    stubs: Stubs,
) -> None:
    """BRIEF 822's other side: a call that is not ambient (priority 0, not
    his, outside any deferrable scope: no handle) keeps `PoolPreempted`, and
    its row carries neither `aborted_in` nor `aborted_by`."""
    state = stubs.a.state
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        raised = await _preempt_a_held_ambient_call(
            gw, state, lambda: gw.complete(completion(
                priority=0, tags={"consumer": "describe"})))
    assert isinstance(raised, PoolPreempted), raised
    (row,) = [r for r in ledger.rows if (r.get("tags") or {}).get("consumer") == "describe"]
    assert row.get("error") == "PoolPreempted"
    assert ABORTED_IN not in row and ABORTED_BY not in row


@pytest.mark.asyncio
async def test_a_turns_own_stream_held_at_its_headers_is_never_stoppable(
    stubs: Stubs,
) -> None:
    """A turn's own stream (priority 0, no handle) waiting for its headers is
    never stoppable and never the slot his turn takes: the entry task is the
    lease's `send` for an ambient stream only. Released, it reads to its end."""
    state = stubs.a.state
    held = threading.Event()
    state.hold = held
    try:
        async with make_gateway(stubs) as gw:
            stream = gw.stream_turn(turn(tags={"consumer": "turn"}))
            call = asyncio.ensure_future(stream.__anext__())
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the stream ended before the stub had its request")
            pool = gw._pool("a")
            (lease,) = pool.leases.values()
            assert lease.send is None
            assert not lease.stoppable
            assert pool.oldest_not_his() is None

            held.set()
            first = await call
            rest = [d async for d in stream]
            assert isinstance(first, TextDelta)
            assert isinstance(rest[-1], UsageDelta)
            assert pool.in_use == 0
    finally:
        held.set()
        state.arrived.set()


@pytest.mark.asyncio
async def test_an_abort_and_a_deferral_together_still_drops_the_deferral(
    stubs: Stubs,
) -> None:
    """**FOUND BY `tools/shadow_lint.py` ON ITS FIRST WHOLE-TREE RUN (task 112
    C.7).** `abort_ambient` takes a `consumer` parameter -- None means every
    ambient call on the tier -- and looped `for consumer in stopped:` over the
    names it had just aborted, rebinding that parameter. The line after the loop
    is `drop_deferred(...) if consumer is None else []`, so the deferred work was
    dropped only when NOTHING was aborted, which is the opposite of the ruling:
    a voice turn that really did cut an ambient call is exactly the turn whose
    own prefill should take the deferred warm's place.

    Every existing test staged one half. `test_a_turn_arriving_during_the_
    deferral_drops_the_pending_warm` asserts `abort_ambient(...) == []` -- an
    empty `stopped`, so the parameter survived -- and the in-flight abort test
    above has no deferral to lose. The sequence, not the predicates: an abort AND
    a deferral in one call is where a right implementation and this one part.

    BRIEF 813b: 813's event form. The stub HOLDS the request (it was a 5 s
    `response_delay_s`, the same clock 813 took out of the in-flight abort
    test); the abort is sent once the stub has the request, and the stub is
    released only after it, so the order is the test's whatever the box's load.
    """
    state = stubs.a.state
    state.hold = threading.Event()
    dropped: list[str] = []
    try:
        async with make_gateway(stubs) as gw:
            gw.ambient_hold = _Valve()
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None, tags={"consumer": "history_summary"})))
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the call ended before the stub had its request")
            assert gw.ambient_in_flight("a"), "precondition: the call is registered"
            #: The callback takes the REASON (`drop_deferred` calls `drop(reason)`)
            #: and runs under `contextlib.suppress(Exception)`, so that a drop can
            #: never cost the admission path. That means a callback with the wrong
            #: signature is invisible -- the first draft of this test had a zero-arg
            #: lambda and read exactly like the product defect -- so the assertion
            #: below is on what the callback RECORDED, which is the only place the
            #: suppressed failure can show.
            gw.defer_ambient("warm:reachy", dropped.append, tier="a", consumer="warm")
            assert gw.deferred_ambient() == ["warm:reachy"], "precondition"

            assert gw.abort_ambient(tier="a", reason="voice:reachy") == ["history_summary"]
            #: the engine would answer now: only the abort stands between the
            #: caller and a normal return.
            state.hold.set()
            with pytest.raises(AmbientAborted):
                await call

            assert gw.deferred_ambient() == [], \
                "the deferral survived a call that aborted something"
            assert dropped == ["voice:reachy"], \
                "the drop callback never ran, or not with the abort's reason"
            assert gw.ambient_dropped == {"warm": 1}
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()


@pytest.mark.asyncio
async def test_an_abort_for_one_named_consumer_leaves_the_deferrals_alone(
    stubs: Stubs,
) -> None:
    """The other side of the same clause, so the fix cannot be "always drop".
    `abort_ambient(consumer=...)` aborts one consumer's calls; the deferred work
    belongs to no consumer in particular and is NOT dropped by a targeted
    abort.

    BRIEF 817: 813's event form (it was a 5 s `response_delay_s`). The stub
    HOLDS the request; the abort is sent once the stub has it, and the stub is
    released only after it."""
    state = stubs.a.state
    state.hold = threading.Event()
    dropped: list[str] = []
    try:
        async with make_gateway(stubs) as gw:
            gw.ambient_hold = _Valve()
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None, tags={"consumer": "history_summary"})))
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the call ended before the stub had its request")
            gw.defer_ambient("warm:reachy", dropped.append, tier="a", consumer="warm")

            assert gw.abort_ambient(tier="a", reason="voice:reachy",
                                   consumer="history_summary") == ["history_summary"]
            state.hold.set()
            with pytest.raises(AmbientAborted):
                await call

            assert gw.deferred_ambient() == ["warm:reachy"], \
                "a targeted abort is not the whole-tier drop"
            assert dropped == []
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()

@pytest.mark.asyncio
async def test_a_priority_zero_call_is_not_in_the_registry_and_is_not_aborted(
    stubs: Stubs,
) -> None:
    """The turn path is outside this by construction: every turn-path call is
    `priority=0`, so there is no list it could be left off."""
    stubs.a.state.response_delay_s = 0.5
    async with make_gateway(stubs) as gw:
        call = asyncio.ensure_future(gw.complete(completion(priority=0, deadline_s=30.0)))
        await asyncio.sleep(0.05)
        assert gw.ambient_in_flight() == []
        assert gw.abort_ambient(tier="a") == []
        assert (await call).text == "Hi."


@pytest.mark.asyncio
async def test_a_tier_b_ambient_call_is_untouched(stubs: Stubs) -> None:
    """The floor classifier is `priority=1` on tier `b`, at 2 % duty. It is
    exempt from the hold structurally and it is exempt from the abort the same
    way: `abort_ambient` is asked for one tier."""
    stubs.b.state.response_delay_s = 0.4
    async with make_gateway(stubs) as gw:
        call = asyncio.ensure_future(gw.complete(completion(
            tier="b", priority=1, deadline_s=30.0, tags={"consumer": "floor"})))
        await asyncio.sleep(0.05)
        # It is not in the registry at all -- the registry keys on tier `a`,
        # so there is nothing to leave off a list and nothing to forget.
        assert gw.ambient_in_flight() == []
        assert gw.abort_ambient(tier="a") == []
        assert gw.abort_ambient(tier="b") == []
        assert (await call).text == "Hi."


@pytest.mark.asyncio
async def test_aborting_with_nothing_in_flight_does_nothing(stubs: Stubs) -> None:
    async with make_gateway(stubs) as gw:
        assert gw.abort_ambient(tier="a") == []
        assert gw.ambient_aborts == {}
        assert (await gw.complete(completion(priority=1))).text == "Hi."
        assert gw.ambient_in_flight() == []


@pytest.mark.asyncio
async def test_an_outer_cancellation_stays_a_cancellation(stubs: Stubs) -> None:
    """Only a call this gateway aborted becomes `AmbientAborted`. A shutdown,
    or the caller's own deadline, must still cancel the caller.

    BRIEF 817: 813's event form (it was a 5 s `response_delay_s`). The stub
    HOLDS the request, and the caller is cancelled once the stub has it."""
    state = stubs.a.state
    state.hold = threading.Event()
    try:
        async with make_gateway(stubs) as gw:
            call = asyncio.ensure_future(gw.complete(completion(
                priority=1, deadline_s=None)))
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, call}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not call.done(), (
                "the call ended before the stub had its request")
            assert gw.ambient_in_flight("a"), "precondition: the call is registered"
            call.cancel()
            with pytest.raises(asyncio.CancelledError):
                await call
            assert gw.ambient_in_flight() == []
            assert gw.ambient_aborts == {}
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()


@pytest.mark.asyncio
async def test_an_ambient_stream_is_aborted_by_closing_the_stream(stubs: Stubs) -> None:
    """The streaming half. An ambient stream aborts the way task 11's
    `chat.abort` does -- the HTTP stream is closed and the engine stops on the
    disconnect -- and the stub sees exactly that."""
    stubs.a.state.chunk_delay_s = 0.05
    stubs.a.state.script = [chunk(content=f"{i} ") for i in range(200)]
    stubs.a.state.script += [finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        stream = gw.stream_turn(turn(priority=1, tags={"consumer": "gist"}))
        assert isinstance(await stream.__anext__(), TextDelta)
        assert gw.ambient_in_flight("a")[0]["consumer"] == "gist"

        assert gw.abort_ambient(tier="a") == ["gist"]
        with pytest.raises(AmbientAborted):
            await stream.__anext__()
        await _wait_for(lambda: stubs.a.state.streams_aborted == 1)
        assert stubs.a.state.streams_completed == 0
        assert gw.ambient_in_flight() == []


@pytest.mark.asyncio
async def test_a_turns_stream_never_enters_the_registry(stubs: Stubs) -> None:
    """`priority=0`, so the read loop is the one it has always been and an
    abort meant for the mind can never reach a person's own reply."""
    async with make_gateway(stubs) as gw:
        stream = gw.stream_turn(turn())
        assert isinstance(await stream.__anext__(), TextDelta)
        assert gw.ambient_in_flight() == []
        assert gw.abort_ambient(tier="a") == []
        rest = [d async for d in stream]
        assert isinstance(rest[-1], UsageDelta)


# --------------------------------------------------------------------------
# the live smoke test
# --------------------------------------------------------------------------

#: TASK 153 C, CONTINUED: **TIER A'S HALF OF `LIVE_TIERS` IS GONE AND NOTHING
#: REPLACES IT AS A LITERAL.** The pair was
#: `"a": ("http://127.0.0.1:8000", "tier-a")` -- task 08's address beside task
#: 08's served-model name, and the engine has served on `--port 18300` since
#: task 28, serving `qwen3.8-flash-next`. Both halves were dead and each hid
#: the other: without `--live` the test skipped while NAMING `:8000`, a reason
#: TRUE of `:8000` and silent about the engine; with `--live` it attempted and
#: failed at `assert await gw.health("a") is True` (measured 2026-10-13 on
#: gx10-1 with the engine serving: `assert False is True`, nothing listening
#: on `:8000`), and fixing only the port would then have 404ed on
#: `{"model": "tier-a"}` the way `test_context.py`'s did.
#:
#: Tier A now comes from the `tier_a_base` / `tier_a_model` fixtures in
#: `tests/conftest.py`, which read the port out of the ENGINE'S OWN ARGV via
#: `tools/quiet_gate.py`'s `read_engine_argv` + `tier_a_url_from_argv`. That
#: is the repo's ONE spelling for this; a second one here would be the same
#: fault with a different number.

#: **TIER B IS NOT RETIRED -- IT RUNS ON THE OTHER BOX** (gx10-2), recorded
#: at `docs/results/118-tap-and-units.md:72`: "`tts`, `stt` and `tier-b` run
#: on gx10-2 since the speech box moved". There is no Tier B container and no
#: `:8004` listener on gx10-1 (measured 2026-10-13: `ss -ltn` has neither,
#: and `:8004/health` answers `000`), so on THIS box `test_live_smoke` SKIPS
#: BY TOPOLOGY and never by accident: the tier it needs is simply not local.
#:
#: **gx10-2's ADDRESS IS DELIBERATELY NOT WRITTEN HERE, and that is not
#: squeamishness -- it has moved three times.** The results files carry it as
#: `10.0.0.46:8004` (`17-gx10-2-baseline-and-speech-box.md:652`), then
#: `192.168.200.2:8004` (`33-perception-enabled.md:688`), and the current LAN
#: address is `148-lan-static-address.md`'s. A comment that restated today's
#: number would be the remembered-port fault one directory over, in prose
#: instead of code, and nothing in a test run would ever contradict it. The
#: citation is to the fact that does not move: which BOX serves the tier. Two things this constant
#: deliberately is not:
#:
#:   * it is not DELETED, which would turn a test that cannot run here into
#:     one that looks as if it passes; and
#:   * it is not repointed at gx10-2, because a cross-box address in a test
#:     is a bench reaching another box's engine, which is coordinated through
#:     the planning session and never by a test file.
#:
#: The address is the gateway's own default for Tier B, pinned independently
#: at `test_model_gateway.py:965`.
LIVE_TIER_B = ("http://127.0.0.1:8004", "tier-b")


def _tier_b_is_up() -> bool:
    """Tier B's `/health`, and Tier B's ONLY.

    Tier A's readiness is the `tier_a_base` fixture's job -- it probes
    `/v1/models` on the port it read from the argv and skips with three
    distinguishable reasons -- so nothing here dials Tier A. The old
    `_tiers_are_up()` probed both and collapsed them into one answer, which
    is how a dead `:8000` constant read as "the tiers are down".
    """
    try:
        return httpx.get(f"{LIVE_TIER_B[0]}/health", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_smoke(request: pytest.FixtureRequest, live_out_dir: Path,
                          tier_a_base: str, tier_a_model: str) -> None:
    """One 20-token completion on each tier, TTFT and `usage` recorded.

    TIER A'S ADDRESS AND SERVED-MODEL NAME ARE READ FROM THE ENGINE, never
    remembered: the `tier_a_base` / `tier_a_model` fixtures take the port out
    of the engine's own argv and the model name off `/v1/models` on that port.

    THE SKIP NAMES WHICH TIER IS DARK. On gx10-1 the dark one is always Tier
    B, and that is the box's TOPOLOGY and not a fault -- Tier B serves on
    gx10-2. So: runs when `--live` is given or when Tier B answers `/health`,
    and Tier A's readiness is the fixture's, which skips with its own three
    reasons. One consequence worth knowing: `tier_a_base` is SESSION-SCOPED
    and skips when the engine is down, so a dead engine now skips this whole
    smoke test even under `--live`. That is the trade -- the fixture is the
    readiness check, and `--live` forces past Tier B's dark `/health` only.

    Numbers go to `gateway-live.txt` in this run's own directory under
    `~/bench-archive/08-live/` -- one file per run, written whole, never
    appended, and OUTSIDE the repository since task 204 so a receipt cannot
    dirty the tree it certifies.
    `bench/08/gateway-live.txt` is the frozen historical record and is not
    touched.
    """
    if not request.config.getoption("--live") and not _tier_b_is_up():
        pytest.skip(
            f"TIER B IS DARK at {LIVE_TIER_B[0]}/health, and on gx10-1 it is "
            "NOT LOCAL: Tier B serves on gx10-2 (whose address has moved "
            "three times and is deliberately not spelled here), so this skip "
            "is the box's topology and not an accident. Tier A is up and was "
            f"resolved to {tier_a_base} (model {tier_a_model}) from the "
            "engine's own argv, not from a remembered port. Pass --live to "
            "force the attempt against Tier B anyway.")

    #: Tier A's pair comes from the fixtures, Tier B's from the constant; the
    #: report lines below read both out of here rather than two spellings.
    addresses = {"a": (tier_a_base, tier_a_model), "b": LIVE_TIER_B}
    config = GatewayConfig(
        a=TierConfig(base_url=tier_a_base, served_model_name=tier_a_model),
        b=TierConfig(base_url=LIVE_TIER_B[0], served_model_name=LIVE_TIER_B[1]),
    )
    ledger = InMemoryLedger()
    lines = [
        f"# gateway live smoke, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}",
        "# tests/contract/test_model_gateway.py::test_live_smoke",
        "# one 20-token streamed completion per tier, priority 0, thinking off.",
    ]
    async with ModelGateway(config, ledger=ledger) as gw:
        for tier in ("a", "b"):
            assert await gw.health(tier) is True
            req = TurnRequest(
                tier=tier,
                priority=0,
                deadline_s=30.0,
                prefix_id=f"live-smoke-{tier}",
                thinking=False,
                tags={"consumer": "test_live_smoke"},
                messages=[
                    {"role": "system", "content": "You are a robot. Answer in one short sentence."},
                    {"role": "user", "content": "Say hello and name one thing you can see."},
                ],
                max_tokens=20,
                temperature=0.0,
            )
            started = time.monotonic()
            ttft = None
            text = []
            usage = None
            async for delta in gw.stream_turn(req):
                if isinstance(delta, TextDelta):
                    if ttft is None:
                        ttft = time.monotonic() - started
                    text.append(delta.text)
                elif isinstance(delta, UsageDelta):
                    usage = delta
            total = time.monotonic() - started
            assert usage is not None
            assert ttft is not None
            assert "".join(text).strip()
            row = ledger.rows[-1]
            lines += [
                "",
                f"tier {tier} ({addresses[tier][1]} at {addresses[tier][0]})",
                f"  ttft_s              {ttft:.3f}",
                f"  total_s             {total:.3f}",
                f"  ledger ttft_ms      {row['ttft_ms']}",
                f"  ledger total_ms     {row['total_ms']}",
                f"  usage.prompt_tokens {usage.prompt_tokens}",
                f"  usage.cached_tokens {usage.cached_tokens}",
                f"  usage.completion_tokens {usage.completion_tokens}",
                f"  finish_reason       {row['finish_reason']}",
                f"  reply               {''.join(text).strip()!r}",
            ]
    assert len(ledger) == 2
    live_out_dir.mkdir(parents=True, exist_ok=True)
    (live_out_dir / "gateway-live.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# stream_json  (task 18 F.7.7's owed test, written in task 20 Part D.3)
# --------------------------------------------------------------------------
#
# Task 18 recorded this gap in its own words: "`ModelGateway.stream_json` has no
# test in `tests/`. The contract test file for the gateway was not this pass's
# to edit, so its coverage is the probe under `bench/` and the pool-side tests
# in `test_nightly.py`. A contract test belongs in the next pass."
#
# What stream_json promises is narrow and worth pinning: the same request and
# the same `BadJson` as `complete_json`, the deltas consumed inside so only the
# finished object leaves, and -- the one thing the non-streaming path cannot
# give -- an actual stream, so the engine's first token is observable and
# `past_prefill` can be set. The night of 2026-09-06 is why: becoming's 90 s
# `complete_json` reported `past_prefill: false` at `age_s 87.7` after fifty
# seconds of decode, because on that path there is no such moment to observe.


@pytest.mark.asyncio
async def test_stream_json_returns_the_parsed_object(stubs: Stubs) -> None:
    stubs.b.state.script = [chunk(content=part) for part in ('{"verd', 'ict": "y', 'es"}')] + [
        finish_chunk(), usage_chunk()
    ]
    async with make_gateway(stubs) as gw:
        out = await gw.stream_json(json_request())
    assert out == {"verdict": "yes"}


@pytest.mark.asyncio
async def test_stream_json_actually_streams(stubs: Stubs) -> None:
    """The whole reason it exists. `complete_json` sends `stream` false and has
    no first-token moment; this path must ask the engine to stream."""
    stubs.b.state.script = [chunk(content='{"verdict": "yes"}'), finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        await gw.stream_json(json_request())
    assert stubs.b.state.requests[-1]["body"]["stream"] is True
    assert stubs.b.state.streams_completed == 1


@pytest.mark.asyncio
async def test_stream_json_carries_the_same_response_format_as_complete_json(
    stubs: Stubs,
) -> None:
    stubs.b.state.script = [chunk(content='{"verdict": "yes"}'), finish_chunk(), usage_chunk()]
    async with make_gateway(stubs) as gw:
        await gw.stream_json(json_request())
    streamed = stubs.b.state.requests[-1]["body"]
    stubs.b.state.completion = completion_body(text='{"verdict": "yes"}')
    async with make_gateway(stubs) as gw:
        await gw.complete_json(json_request())
    completed = stubs.b.state.requests[-1]["body"]
    assert streamed["response_format"] == completed["response_format"]
    assert streamed["max_tokens"] == completed["max_tokens"]


@pytest.mark.asyncio
async def test_stream_json_raises_bad_json_on_text_that_does_not_parse(stubs: Stubs) -> None:
    """The same failure as `complete_json`, with the same raw text on it -- a
    caller must not have to know which path it used to handle a bad answer."""
    stubs.b.state.script = [chunk(content="Sure! Here you go: {verdict"), finish_chunk()]
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson) as caught:
            await gw.stream_json(json_request())
    assert caught.value.raw == "Sure! Here you go: {verdict"


@pytest.mark.asyncio
async def test_stream_json_rejects_json_that_is_not_an_object(stubs: Stubs) -> None:
    stubs.b.state.script = [chunk(content="[1, 2, 3]"), finish_chunk()]
    async with make_gateway(stubs) as gw:
        with pytest.raises(BadJson):
            await gw.stream_json(json_request())


@pytest.mark.asyncio
async def test_stream_json_does_not_leak_deltas_to_the_caller(stubs: Stubs) -> None:
    """"the deltas are consumed here and only the finished object leaves" --
    the return is a dict, not an iterator, and a caller cannot see a partial."""
    stubs.b.state.script = [chunk(content=part) for part in ('{"verd', 'ict": "no"}')] + [
        finish_chunk()
    ]
    async with make_gateway(stubs) as gw:
        out = await gw.stream_json(json_request())
    assert isinstance(out, dict)
    assert not hasattr(out, "__aiter__")


# --------------------------------------------------------------------------
# TASK 46 INSTRUMENT A: usage on the call that is cut at the first clause
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_call_cut_before_the_terminal_chunk_still_records_prompt_tokens(
    stubs: Stubs,
) -> None:
    """**The defect this instrument closes.** `turn/engine.py:_one_request`
    ends request 1 on the delta that completes the first clause by leaving the
    `async for` and closing the stream, which disconnects the client and stops
    vLLM. The usage block used to be the LAST chunk of the stream, so a request
    that ended there never delivered one: `prompt_tokens` and `cached_tokens`
    were NULL on 30 of 34 first calls (task 46), and the ledger was blind on
    exactly the population that produces Ryan's first word.

    With `stream_options.continuous_usage_stats` the count rides every chunk
    from the role chunk onward, so the row the `finally` writes has it.

    `cached_tokens` is asserted `None` HERE ON PURPOSE and it is not an
    oversight: measured on this engine on 2026-09-18 (`:18300`, 8 sequential
    streams), `prompt_tokens_details` is on the terminal usage chunk and on no
    other, even when the prefix really was cached (`cached_tokens: 2400` on the
    terminal chunk, absent from the 16 before it). An aborted request cannot
    have it, from either candidate mechanism, and the row says so with a null
    rather than with a number nobody measured.
    """
    ledger = InMemoryLedger()
    stubs.a.state.continuous_usage = True
    stubs.a.state.script = [
        chunk(role="assistant", content=""),
        chunk(content="Hello there, "),
        chunk(content="and then some more."),
        finish_chunk(),
        usage_chunk(),
    ]
    async with make_gateway(stubs, ledger=ledger) as gw:
        stream = gw.stream_turn(turn(tags={"consumer": "turn", "burst": "1"}))
        async for delta in stream:
            if isinstance(delta, TextDelta):
                break  # the first clause: exactly what `_one_request` does
        await stream.aclose()

    assert len(ledger) == 1
    row = ledger.rows[0]
    assert row["error"] == "GeneratorExit", "the row of a cut call, as before"
    assert row["prompt_tokens"] == 1600, "the count the cut used to take with it"
    assert row["completion_tokens"] is not None
    assert row["cached_tokens"] is None, (
        "the engine sends prompt_tokens_details on the terminal chunk only"
    )


@pytest.mark.asyncio
async def test_the_ledger_row_carries_the_rendered_system_messages_hash(
    stubs: Stubs,
) -> None:
    """TASK 46 INSTRUMENT B, the writer's half: one key, one recipe, both paths.

    The warm's request and the turn's bursts both come through this gateway, so
    the row is where the two become comparable. The digest covers the `tools`
    field as well as the system message, because this model's chat template
    renders the tool definitions at the head of the system message: a warm sent
    without them warmed a prompt that shared three tokens with the turn's (task
    12 Part E, `cached 0`, TTFT 7,366 ms), and a digest that could not see that
    would have called the two equal.
    """
    from brain.row_keys import SYSTEM_SHA_CHARS, system_sha

    ledger = InMemoryLedger()
    messages = [{"role": "system", "content": "you are a robot"},
                {"role": "user", "content": "hello"}]
    tools = [{"type": "function", "function": {"name": "camera"}}]
    async with make_gateway(stubs, ledger=ledger) as gw:
        await drain(gw, turn(messages=messages, tools=tools))
        await drain(gw, turn(messages=messages, tools=tools))
        await drain(gw, turn(messages=messages))
        await drain(gw, turn())

    rows = ledger.rows
    assert len(rows[0]["system_sha"]) == SYSTEM_SHA_CHARS
    assert rows[0]["system_sha"] == rows[1]["system_sha"], "same bytes, same hash"
    assert rows[0]["system_sha"] != rows[2]["system_sha"], (
        "the tool definitions are part of the rendered prompt head"
    )
    assert rows[3]["system_sha"] is None, "no system message is not an empty one"
    assert rows[0]["system_sha"] == system_sha(messages, tools)


# ==========================================================================
# TASK 111 D.4: the engine's own request id
# ==========================================================================
#
# It ALREADY ARRIVED on every response and was thrown away: `data["id"]` on the
# non-streaming path and the same `id` on every streamed chunk. With it a row
# here and a line in the engine's log are the same call; without it they are
# joined on a timestamp and a token count, which is a guess whenever two calls
# land in the same second -- and this box's ambient traffic runs at 7 to 10
# requests a minute under motion, so they do.


@pytest.mark.asyncio
async def test_a_streamed_turns_row_carries_the_engines_request_id(
    stubs: Stubs,
) -> None:
    """The streaming path, which is where every TURN call is."""
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        await drain(gw, turn())
    assert len(ledger) == 1
    assert ledger.rows[0]["request_id"] == "chatcmpl-stub"


@pytest.mark.asyncio
async def test_a_non_streaming_row_carries_it_too(stubs: Stubs) -> None:
    """`data["id"]`, the line the brief points at."""
    ledger = InMemoryLedger()
    async with make_gateway(stubs, ledger=ledger) as gw:
        await gw.complete(completion())
    assert len(ledger) == 1
    assert ledger.rows[0]["request_id"] == "chatcmpl-stub"


@pytest.mark.asyncio
async def test_the_id_is_taken_ONCE_however_many_chunks_repeat_it(
    stubs: Stubs,
) -> None:
    """A streamed response repeats the id on every chunk, so the taker has to be
    idempotent -- and keeping the FIRST means a provider that changed it
    mid-stream could not silently rewrite what the row says."""
    from brain.gateway.gateway import _Call

    call = _Call("stream_turn", turn())
    call.take_request_id("chatcmpl-first")
    call.take_request_id("chatcmpl-second")
    assert call.request_id == "chatcmpl-first"


@pytest.mark.asyncio
async def test_a_missing_or_unusable_id_leaves_the_field_None(stubs: Stubs) -> None:
    """A row never carries `""` or a number for an id: those are not ids, and a
    reader joining on them would join on nothing while looking like it worked."""
    from brain.gateway.gateway import _Call

    for bad in (None, "", "   ", 17, {"id": "x"}, True):
        call = _Call("stream_turn", turn())
        call.take_request_id(bad)
        assert call.request_id is None, bad


@pytest.mark.asyncio
async def test_a_failed_calls_row_still_carries_the_id_when_one_arrived(
    stubs: Stubs,
) -> None:
    """The row a failure writes is the one a log join is MOST wanted for.

    The deadline arm is the one that can carry an id: chunks arrive and then the
    clock runs out, so the engine has already named the call. A 500 carries no
    body to take one from, and `None` there is the truthful answer.
    """
    ledger = InMemoryLedger()
    stubs.a.state.chunk_delay_s = 1.0
    async with make_gateway(stubs, ledger=ledger) as gw:
        with pytest.raises(Exception):  # noqa: B017 - the row is the assertion
            await drain(gw, turn(deadline_s=0.05))
    assert len(ledger) == 1
    assert ledger.rows[0]["error"], "this arm is a failure"
    assert "request_id" in ledger.rows[0], (
        "the column is on every row, present or None -- a reader must be able "
        "to tell 'no id arrived' from 'this writer does not carry the field'"
    )


@pytest.mark.asyncio
async def test_598_a_deferrable_tier_b_call_is_aborted_when_a_reply_is_coming(
    stubs: Stubs,
) -> None:
    """BRIEF 598 (decision 215): a Tier B call made inside a deferrable scope
    is tracked, whatever its priority (the mull's eyes go at 0), and
    `abort_deferrable` cancels its request, closing the connection; the scope
    records the loss. A Tier B call outside any scope is not touched.

    BRIEF 817: 813's event form (it was a 5 s `response_delay_s` and a 0.1 s
    sleep). The stub HOLDS both requests; the abort is sent once it has both,
    and the stub is released after it, so the call outside the scope is shown
    to answer rather than merely to be not done yet."""
    from brain.gateway import deferrable

    state = stubs.b.state
    state.hold = threading.Event()
    try:
        async with make_gateway(stubs) as gw:
            with deferrable.deferrable("mull") as scope:
                inside = asyncio.ensure_future(gw.complete(completion(
                    tier="b", priority=0, deadline_s=None, tags={"consumer": "mind.eyes"})))
                arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
                await asyncio.wait({arrived, inside}, return_when=asyncio.FIRST_COMPLETED)
                assert arrived.done() and not inside.done(), (
                    "the call ended before the stub had its request")
            state.arrived.clear()
            outside = asyncio.ensure_future(gw.complete(completion(
                tier="b", priority=1, deadline_s=None, tags={"consumer": "nightly.leg"})))
            arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
            await asyncio.wait({arrived, outside}, return_when=asyncio.FIRST_COMPLETED)
            assert arrived.done() and not outside.done(), (
                "the outside call ended before the stub had its request")
            assert len(state.requests) == 2

            assert gw.abort_deferrable(reason="reply coming") == ["mind.eyes"]
            state.hold.set()
            with pytest.raises(AmbientAborted):
                await inside
            assert scope.lost == ["mind.eyes"]
            assert (await outside).text == "Hi.", \
                "a call outside any deferrable scope was aborted"
    finally:
        #: never leave the stub's handler (or the arrival wait's thread) held
        state.hold.set()
        state.arrived.set()


@pytest.mark.asyncio
async def test_599_a_tier_a_call_in_a_deferrable_scope_is_aborted_when_a_reply_is_coming(
    stubs: Stubs,
) -> None:
    """BRIEF 599 (decision 216): on gx10-1 too. A one-shot Tier A call made
    inside a deferrable scope (the scene pass's describe, at priority 0 on
    `BRAIN_CAMERA_TIER=a`; the briefing's summary at 1) is tracked and
    `abort_deferrable` cancels it; the voice admission's `abort_ambient`
    records its loss on the scope too, so its owner asks again. A Tier A
    STREAM at priority 0 in a scope is a run's own drive and is not tracked.

    BRIEF 817: 813's event form (it was a 5 s `response_delay_s`). Each call
    is HELD by the stub; its abort is sent once the stub has it, and the stub
    is released only after the abort."""
    from brain.gateway import deferrable

    state = stubs.a.state
    holds = [threading.Event(), threading.Event()]
    state.hold = holds[0]
    try:
        async with make_gateway(stubs) as gw:
            with deferrable.deferrable("scene") as scope:
                look = asyncio.ensure_future(gw.complete(completion(
                    tier="a", priority=0, deadline_s=None, tags={"consumer": "mind.eyes"})))
                arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
                await asyncio.wait({arrived, look}, return_when=asyncio.FIRST_COMPLETED)
                assert arrived.done() and not look.done(), (
                    "the call ended before the stub had its request")
            assert gw.abort_deferrable(reason="reply coming") == ["mind.eyes"]
            holds[0].set()
            with pytest.raises(AmbientAborted):
                await look
            assert scope.lost == ["mind.eyes"]

            state.hold = holds[1]
            state.arrived.clear()
            with deferrable.deferrable("briefing") as summary_scope:
                summary = asyncio.ensure_future(gw.complete(completion(
                    tier="a", priority=1, deadline_s=None,
                    tags={"consumer": "briefing_summarize"})))
                arrived = asyncio.ensure_future(asyncio.to_thread(state.arrived.wait))
                await asyncio.wait({arrived, summary}, return_when=asyncio.FIRST_COMPLETED)
                assert arrived.done() and not summary.done(), (
                    "the call ended before the stub had its request")
            assert gw.abort_ambient(tier="a", reason="voice") == ["briefing_summarize"]
            holds[1].set()
            with pytest.raises(AmbientAborted):
                await summary
            assert summary_scope.lost == ["briefing_summarize"], \
                "the voice abort did not record the deferrable loss"

            assert gw._register_ambient("stream_turn", completion(
                tier="a", priority=0, deadline_s=30.0)) is None
            with deferrable.deferrable("mull"):
                assert gw._register_ambient("stream_turn", completion(
                    tier="a", priority=0, deadline_s=30.0)) is None, \
                    "a run's own Tier A drive was tracked as deferrable"
    finally:
        #: never leave the stub's handlers (or the arrival wait's thread) held
        for hold in holds:
            hold.set()
        state.arrived.set()


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
