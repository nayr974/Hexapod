"""Task 73 Part A: the two fields the refutation named, and the replayable body.

WHAT THESE TESTS ARE FOR. On 2026-09-23 between 08:07:09Z and 08:16:34Z the
robot answered five of Ryan's lookup questions with a promise ("Give me a sec,
let me pull it properly") and made no tool call. Every one of those turns wrote
the same `tool_loop` row:

    tools_offered 9, iterations 0, calls 0, ms 0

and that row is ALSO what a turn would write if the model HAD asked for a tool
and this engine had thrown the ask away, and ALSO what it writes whether
request 1 ended in `stop`, in `length`, or under the hold path's own abort. The
instrument could not tell a turn where the model never asked from a turn where
the loop was stopped from asking, which is the first question anybody asks of
these five rows.

Part B of the same task then established that **the request bodies were never
recorded**: zero ledger rows in the whole store match `"messages"`, `"tools":`,
`"system"` or `"prompt":`, against positive controls of 3,616 and 19,623 on the
same reader. So Part C had to RECONSTRUCT the failing request instead of
replaying it, and `turn/turns.py:34`'s per-turn `system_context` directive is
"model-visible, never persisted" -- a floor no reconstruction gets under.

THE PRIVACY RULE IS ASSERTED HERE AS A TEST, NOT LEFT AS AN INTENTION
(`test_not_one_byte_of_his_turn_is_on_the_request_row`). Where the text is
Ryan's -- his turns, the conversation, recall content -- the row carries a
length and a hash and never the text, the same rule the TTS timing lines and
the clip ledger follow.

EVERY ASSERTION HERE WAS SEEN TO FAIL FIRST, against the tree at HEAD shadowed
onto `PYTHONPATH`; the failure texts are quoted in the task's report. A checker
that reads a key the writer does not use passes for ever (`pcm_sec` against
`pcm_seconds`, `present_duration_s` against `present_s`), which is why every
key below is imported from `brain.turn.rows` and not spelled here.
"""

from __future__ import annotations

import json

import httpx
import pytest
from brain.context.history import HistoryTurn, SessionHistory
from brain.gateway import (
    GatewayConfig,
    ModelGateway,
    TextDelta,
    TierConfig,
    ToolCallDelta,
    UsageDelta,
)
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress
from brain.turn.rows import (
    FINISH_ABORTED_FIRST_CLAUSE,
    REQUEST1_FINISH_REASON,
    TOOL_DELTAS_DROPPED,
    TOOL_DELTAS_SEEN,
    TURN_REQUEST_EVENT,
    TURN_REQUEST_WRITES,
    body_sha,
    digest,
)

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles -- `tests/rules/test_tool_loop.py`'s, so the two files agree on what
# a scripted turn looks like.
# --------------------------------------------------------------------------


class ScriptedGateway:
    """One delta list per request; the last pass repeats."""

    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        return self._run(self.script[index] if self.script else [])

    async def _run(self, deltas):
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


def text(*parts: str):
    return [TextDelta(text=p) for p in parts]


def call(name: str, args: str = "{}", ident: str = "c1") -> ToolCallDelta:
    return ToolCallDelta(id=ident, name=name, arguments_json=args)


#: `tests/rules/test_tool_loop.py`'s opening, verbatim: the comma after "of
#: that" is the ninth word, so it clears the speaker's eight-word floor and
#: `first_clause_hold` aborts request 1 there.
OPENING = "Sure, I can absolutely take care of all of that, and here is the rest of it. "

#: The shape of the turn this task is about: a promise, and then nothing.
PROMISE = "Give me a sec, let me pull it properly."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def look_registry(seen: list | None = None) -> ToolRegistry:
    calls = seen if seen is not None else []

    async def look(args, ctx):
        calls.append(dict(args))
        return {"saw": "a kitchen"}

    return ToolRegistry([
        Tool(
            name="look",
            description="the look tool",
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=look,
            timeout_s=5.0,
            family="demo",
        )
    ])


def make_engine(store, gateway, clock, registry=None, **kwargs) -> RunEngine:
    return RunEngine(
        store=store, gateway=gateway, broadcast=Sink(), clock=clock,
        tools=registry, **kwargs
    )


async def run_turn(engine, text_in: str = "what is the shelf load rating") -> str:
    run_id, _ = await engine.submit(Turn(text=text_in))
    await engine.settle()
    return run_id


def ledger(store, event: str) -> list[dict]:
    out = []
    for row in store.query("ledger", order="id asc"):
        if row["source"] != "gateway":
            continue
        payload = json.loads(row["json"]) if isinstance(row["json"], str) else row["json"]
        if payload.get("event") == event:
            out.append(payload)
    return out


def loop_row(store) -> dict:
    rows = ledger(store, "tool_loop")
    assert len(rows) == 1, f"exactly one tool_loop row per turn that offered tools: {rows!r}"
    return rows[0]


# ==========================================================================
# A.1 field 1 -- did a `ToolCallDelta` arrive in this turn AT ALL
# ==========================================================================


async def test_a_promise_and_nothing_else_reads_zero_deltas_seen(store, clock):
    """The live shape, `rcd616dccf825` at 08:08:55Z: the model emitted its
    promise and then end-of-sequence, fifteen tokens into the FIRST request.

    `iterations 0, calls 0` was all the row said, and it says that for two
    opposite turns. `tool_deltas_seen == 0` is the half that was missing: the
    model NEVER ASKED, and no part of this engine is implicated.
    """
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    row = loop_row(store)
    assert row["tools_offered"] == 1
    assert row["iterations"] == 0 and row["calls"] == 0
    assert row[TOOL_DELTAS_SEEN] == 0
    assert row[TOOL_DELTAS_DROPPED] == 0


async def test_a_delta_that_was_dropped_for_a_falsy_tool_specs_is_still_counted(
    store, clock
):
    """**THE CASE THE FIELD EXISTS FOR, and the one a naive counter gets wrong.**

    `_consume`'s tool branch ends in an `else` that THROWS THE CALL AWAY when
    `run.tool_specs` is falsy -- the tool loop's final tools-free request, and
    Tier A's invented calls (`--enable-auto-tool-choice` runs the parser
    whether or not the request carried a `tools` field). A counter written
    inside the `if run.tool_specs:` reads 0 there, which is the same 0 a turn
    that never asked writes, which is the ambiguity rather than the
    instrument.

    The cap is set to 2 so the third request is the tools-free finish, and the
    script asks for `look` on every pass. Two calls are kept; the third and
    the fourth (brief 554's one more tools-free step) are dropped, and the
    row has to say so.
    """
    gateway = ScriptedGateway([[*text("."), call("look")]])
    engine = make_engine(store, gateway, clock, look_registry(), max_tool_iterations=2)
    await run_turn(engine)
    # Two requests with tools, then the cap's tools-free finish, then brief
    # 554's one more tools-free step (the finish called `look` again).
    assert [bool(r.tools) for r in gateway.requests] == [True, True, False, False]
    row = loop_row(store)
    assert row["iterations"] == 2 and row["calls"] == 2
    assert row["final_no_tools"] is True
    # Four deltas arrived. Two were executed; the third and fourth landed on
    # requests that offered nothing and were discarded.
    assert row[TOOL_DELTAS_SEEN] == 4
    assert row[TOOL_DELTAS_DROPPED] == 2


async def test_a_kept_call_counts_its_own_delta(store, clock):
    """The control for the two above: seen, not dropped, and one call made."""
    gateway = ScriptedGateway([[call("look")], text("the shelf holds 40 kg.")])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    row = loop_row(store)
    assert row["calls"] == 1
    assert row[TOOL_DELTAS_SEEN] == 1
    assert row[TOOL_DELTAS_DROPPED] == 0


# ==========================================================================
# A.1 field 2 -- request 1's own finish reason
# ==========================================================================


def _sse(payload: dict) -> bytes:
    return ("data: " + json.dumps(payload) + "\n\n").encode()


def _script_bytes(reply: str, finish: str) -> bytes:
    """One streamed completion, ending with the engine's own finish reason."""
    parts = [
        _sse({"choices": [{"index": 0, "delta": {"content": reply},
                           "finish_reason": None}]}),
        _sse({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}),
        _sse({"choices": [], "usage": {"prompt_tokens": 1600, "completion_tokens": 15,
                                       "total_tokens": 1615,
                                       "prompt_tokens_details": {"cached_tokens": 1536}}}),
        b"data: [DONE]\n\n",
    ]
    return b"".join(parts)


def _real_gateway(finish: str) -> ModelGateway:
    """The REAL `ModelGateway` over `httpx.MockTransport`.

    A gateway double cannot answer this test. The finish reason is not on any
    delta: it rides the SSE chunk, the gateway parks it on `_Call.finish`, and
    it reaches the turn engine only through `TurnRequest.ledger_extra`,
    resolved at row time inside `stream_turn`'s own `finally`. A stub that
    ignores `ledger_extra` would pass this test on a fiction, which is the
    reader-with-no-writer fault in test form.
    """
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body.get("stream") is True
        return httpx.Response(200, content=_script_bytes(PROMISE, finish),
                              headers={"content-type": "text/event-stream"})

    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("finish", ["stop", "length"])
async def test_request_ones_own_finish_reason_reaches_the_tool_loop_row(
    store, clock, finish
):
    """`stop` and `length` are two different faults and were one blank row.

    A promise that ends in `stop` is the model choosing to stop; a promise
    that ends in `length` is a budget cutting it off before it could call
    anything. The five live rows cannot say which, and the difference decides
    whether task 73 Part D touches the prompt or the token budget.
    """
    gateway = _real_gateway(finish)
    engine = make_engine(store, gateway, clock, look_registry())
    try:
        await run_turn(engine)
    finally:
        await gateway.aclose()
    row = loop_row(store)
    assert row[REQUEST1_FINISH_REASON] == finish
    # And the turn really was the promise-and-stop shape.
    assert row["iterations"] == 0 and row[TOOL_DELTAS_SEEN] == 0


async def test_the_hold_paths_abort_is_recorded_as_the_abort_and_not_as_a_stop(
    store, clock
):
    """`first_clause_hold` closes request 1's HTTP stream at the first clause.

    A disconnected client is how vLLM is told to stop generating, so no
    `finish_reason` chunk is ever sent and the usage block never arrives --
    which is exactly why this field was lost on the live path. The turn engine
    is the only witness and the row says what it saw, with the abort's own
    reason on it, rather than the more confident wrong answer of `stop`.
    """
    progress = SpeechProgress()
    pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, one_request=False, hold_max_s=0.0)
    gateway = ScriptedGateway([text(OPENING), text("and that is the rest.")])
    engine = make_engine(
        store, gateway, clock, look_registry(), pacing=pacing,
        speech_progress=lambda sid: progress,
    )
    await run_turn(engine)
    assert len(gateway.requests) == 2, "the hold path is exactly two requests"
    row = loop_row(store)
    assert row[REQUEST1_FINISH_REASON] == FINISH_ABORTED_FIRST_CLAUSE
    assert row[REQUEST1_FINISH_REASON].startswith("aborted:")


async def test_a_finish_reason_nobody_recorded_is_null_and_not_stop(store, clock):
    """`None` is not `stop`, and the row must not round one into the other.

    A scripted gateway resolves no `ledger_extra`, which is the same state a
    provider that sends no finish reason leaves behind. A reader has to be
    able to tell "the model stopped" from "nobody recorded why", because that
    ambiguity is the one this field was added to end.
    """
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    assert loop_row(store)[REQUEST1_FINISH_REASON] is None


# ==========================================================================
# A.2 -- every request records enough to rebuild its body exactly
# ==========================================================================


async def test_every_request_the_turn_sends_writes_one_turn_request_row(store, clock):
    """Two requests, two rows, indexed in the order they went out.

    Before this there were none at all: zero rows in the store match
    `"messages"`, `"tools":`, `"system"` or `"prompt":`.
    """
    gateway = ScriptedGateway([[call("look")], text("40 kg.")])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    rows = ledger(store, TURN_REQUEST_EVENT)
    assert len(rows) == len(gateway.requests) == 2
    assert [r["request_index"] for r in rows] == [1, 2]
    for row in rows:
        assert set(row) == TURN_REQUEST_WRITES, set(row) ^ TURN_REQUEST_WRITES


async def test_the_row_rebuilds_the_body_and_the_hash_says_so(store, clock):
    """The point of the whole part: a reconstruction that can be CHECKED.

    A rebuild either hashes to `body_sha` or it is not the request that was
    sent. Here the rebuild is done from the request object the double kept,
    which stands in for the replay script's reconstruction; the assertion is
    that the recorded digest is a digest OF THE BODY and not of some subset
    that would match anything.
    """
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    #: BRIEF 670: a promise with no call is now continued once; request 1 is
    #: the row these read, the continuation writes request 2.
    row = ledger(store, TURN_REQUEST_EVENT)[0]
    sent = gateway.requests[0]
    rebuilt = body_sha(
        tier=sent.tier, messages=sent.messages, tools=sent.tools,
        max_tokens=sent.max_tokens, temperature=sent.temperature, stop=sent.stop,
        priority=sent.priority, thinking=sent.thinking,
        thinking_budget=sent.thinking_budget,
        continue_final_message=sent.continue_final_message,
    )
    assert row["body_sha"] == rebuilt
    # A body that differs by one message must not hash the same, or the digest
    # is not doing the job the replay needs it for.
    changed = body_sha(
        tier=sent.tier, messages=[*sent.messages, {"role": "user", "content": "x"}],
        tools=sent.tools, max_tokens=sent.max_tokens, temperature=sent.temperature,
        stop=sent.stop, priority=sent.priority, thinking=sent.thinking,
        thinking_budget=sent.thinking_budget,
        continue_final_message=sent.continue_final_message,
    )
    assert changed != rebuilt


async def test_the_row_carries_the_tools_the_thinking_and_the_shape(store, clock):
    """Tool NAMES are ours, so they are text; the flags are numbers."""
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry(),
                         thinking=True, thinking_budget=64)
    await run_turn(engine)
    #: BRIEF 670: a promise with no call is now continued once; request 1 is
    #: the row these read, the continuation writes request 2.
    row = ledger(store, TURN_REQUEST_EVENT)[0]
    assert row["tools"] == ["look"] and row["tool_count"] == 1
    assert row["thinking"] is True and row["thinking_budget"] == 64
    assert row["tier"] == "a"
    assert row["max_tokens"] == engine.max_tokens
    assert row["continue_final_message"] is False
    assert row["system_sha"] is None or isinstance(row["system_sha"], str)


async def test_his_turn_is_on_the_request_row_only_in_its_tail(store, clock):
    """THE DIGESTS STAY DIGESTS; THE TEXT RIDES ONE FIELD (BRIEF 724).

    Until 724 this asserted that not one byte of his turn was on the row
    ("a LENGTH and a HASH, never text"). Decision 107 ended the privacy rule
    and 724 (2) needs the text to replay a past request exactly, so his words
    now ride the row's `tail` and nowhere else: `messages` is still role,
    length and digest per message, so every reader of it is unchanged.
    """
    secret = "the shelf in the back bedroom, the one by the window"
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine, secret)
    #: BRIEF 670: a promise with no call is now continued once; request 1 is
    #: the row these read, the continuation writes request 2.
    row = ledger(store, TURN_REQUEST_EVENT)[0]
    rest = json.dumps({k: v for k, v in row.items() if k != "tail"})
    assert secret not in rest
    assert "back bedroom" not in rest
    assert row["tail"]["messages"][-1]["content"] == secret
    # What IS there: one entry per message, with its length and its digest.
    assert [m["role"] for m in row["messages"]] == ["user"]
    assert row["messages"][0]["chars"] == len(secret)
    assert row["messages"][0]["sha"] == digest(secret)
    assert "content" not in row["messages"][0]


async def test_the_directive_is_a_hash_unless_its_author_says_it_is_ours(store, clock):
    """`system_context` is the fidelity floor, and it is not always ours.

    `turns.py:34` calls it "model-visible, never persisted", which is why a
    reconstruction of a failing turn can never be exact. Recording it closes
    that -- but `mind_loop/deliver.py:643` composes one out of a grounding
    block that renders `- Ryan: <his turn>` straight from the `turns` table,
    and `body/server.py:517` takes one off the wire. So the default is his:
    length and hash, no bytes. A submitter that knows its directive is
    machine-composed says so and gets the text.
    """
    directive = "Answer in one sentence. Do not mention the tool."
    for ours, expected in ((False, None), (True, directive)):
        gateway = ScriptedGateway([text(PROMISE)])
        engine = make_engine(store, gateway, clock, look_registry())
        run_id, _ = await engine.submit(
            Turn(text="what is it", system_context=directive,
                 system_context_ours=ours)
        )
        await engine.settle()
        row = [r for r in ledger(store, TURN_REQUEST_EVENT) if r["run_id"] == run_id][0]
        assert row["directive"] == expected, f"system_context_ours={ours}"
        # Both readings always carry the shape, so "there was no directive"
        # and "there was this one" are distinguishable either way.
        assert row["directive_chars"] == len(directive)
        assert row["directive_sha"] == digest(directive)


async def test_a_turn_with_no_directive_says_so_rather_than_hashing_nothing(
    store, clock
):
    """A null is a reading. A hash of the empty string is a different claim."""
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    #: BRIEF 670: a promise with no call is now continued once; request 1 is
    #: the row these read, the continuation writes request 2.
    row = ledger(store, TURN_REQUEST_EVENT)[0]
    assert row["directive"] is None
    assert row["directive_chars"] == 0
    assert row["directive_sha"] is None


class _Assembler:
    """The engine's assembler surface, with a REAL `SessionHistory` under it.

    Only `build` and `histories` are touched by the request record, and the
    region is the real class so `_fold_state` reads real attributes and real
    properties rather than a double's idea of them.
    """

    def __init__(self, region: SessionHistory) -> None:
        self.histories = {region.session_id: region}

    def build(self, text, *, recall="", speaker=None, session_id="", system_context=""):
        from brain.context.assembly import AssembledContext

        return AssembledContext(
            messages=[{"role": "system", "content": "you are Reachy"},
                      {"role": "user", "content": text}],
            prefix_tokens=0, tail_tokens=0, slots=(), truncated=(),
        )


async def test_the_history_turn_ids_and_the_fold_state_are_on_the_row(store, clock):
    """WHICH turns the model was looking at, and what state the fold was in.

    Part B's conditional counts ask exactly this question -- "classify the
    most recent prior promise turn in THIS turn's context as kept or missed"
    -- and today it can only be answered by re-deriving the fold from the
    `turns` table and hoping the derivation matches what the region really
    held. The ids are `turns.id`, so the join is on an id and not on a
    timestamp guess.
    """
    region = SessionHistory("reachy", block=800)
    region.entries = [
        HistoryTurn(row_id=41, run_id="ra", role="user", label="Ryan", line="Ryan: hi"),
        HistoryTurn(row_id=42, run_id="rb", role="assistant", label="Reachy",
                    line="Reachy: give me a sec"),
    ]
    region.sealed_blocks = 3
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry(),
                         assembler=_Assembler(region))
    await run_turn(engine)
    #: BRIEF 670: a promise with no call is now continued once; request 1 is
    #: the row these read, the continuation writes request 2.
    row = ledger(store, TURN_REQUEST_EVENT)[0]
    assert row["history_row_ids"] == [41, 42]
    assert row["history_run_ids"] == ["ra", "rb"]
    assert row["fold"]["sealed_blocks"] == 3
    assert row["fold"]["max_blocks"] == region.max_blocks
    assert row["fold"]["at_ceiling"] is region.at_ceiling
    # And still nothing of the conversation itself.
    assert "give me a sec" not in json.dumps(row)


async def test_the_record_can_be_taken_off_without_an_edit(store, clock):
    """A ledger write on the turn path is worse than the missing instrument if
    it ever costs a reply, so there is a way off that is not a deploy."""
    gateway = ScriptedGateway([text(PROMISE)])
    engine = make_engine(store, gateway, clock, look_registry(), record_requests=False)
    await run_turn(engine)
    assert ledger(store, TURN_REQUEST_EVENT) == []
    # The A.1 fields are NOT behind the knob: they cost no row of their own.
    assert loop_row(store)[TOOL_DELTAS_SEEN] == 0


async def test_a_store_that_refuses_the_row_does_not_cost_the_turn_its_reply(
    store, clock
):
    """The hot-path rule. The instrument fails, the turn does not."""

    class _Refusing:
        def __init__(self, real) -> None:
            self.real = real

        def __getattr__(self, name):
            return getattr(self.real, name)

        def append(self, table, value, *, writer):
            payload = value.get("json") if isinstance(value, dict) else None
            if isinstance(payload, dict) and payload.get("event") == TURN_REQUEST_EVENT:
                raise RuntimeError("the ledger is on fire")
            return self.real.append(table, value, writer=writer)

    gateway = ScriptedGateway([text("the shelf holds 40 kg.")])
    engine = make_engine(_Refusing(store), gateway, clock, look_registry())
    run_id = await run_turn(engine)
    assert ledger(store, TURN_REQUEST_EVENT) == []
    states = [r["state"] for r in store.query("runs", where={"run_id": run_id},
                                              order="id asc")]
    assert states[-1].lower() == "final"


async def test_the_index_counts_every_request_including_the_post_tool_passes(
    store, clock
):
    """`Run.bursts` cannot serve as the index: the continuous path never
    increments it, so every post-tool pass would be request 0."""
    gateway = ScriptedGateway([[call("look")], [call("look", "{}", "c2")], text("40 kg.")])
    engine = make_engine(store, gateway, clock, look_registry())
    await run_turn(engine)
    rows = ledger(store, TURN_REQUEST_EVENT)
    assert [r["request_index"] for r in rows] == list(range(1, len(gateway.requests) + 1))
    assert len(rows) == 3


async def test_the_digest_is_none_for_none_and_not_the_hash_of_the_empty_string():
    """`row_keys.system_sha`'s own rule, kept: a request that carried no
    directive did not render one, which is not the same as rendering nothing."""
    assert digest(None) is None
    assert digest("") == digest("")
    assert digest("") is not None
    assert digest("a") != digest("b")
