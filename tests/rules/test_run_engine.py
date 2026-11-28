"""The run engine against `docs/rules/brain-core.md`, with a clock we drive.

Task 08 Part C: "`tests/rules/test_run_engine.py` is table-driven over the
state machine, queue, age cap, watchdog and ack shapes, with a fake clock."

Every test here runs offline: the gateway is a script, the store is a real
SQLite file in `tmp_path` (so the store writes are asserted against the real
schema, not a double), the broadcast sink is a list, and time is
`brain.turn.ManualClock`, so the 30 s age cap and the 120 s watchdog are
crossed in microseconds and the assertions are exact rather than timed.

Each test names the rule it holds and the line in the extraction that fixed
it, so a rule that changes has one place to look.
"""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from brain.gateway import (
    ReasoningDelta,
    TextDelta,
    TierUnavailable,
    ToolCallDelta,
    UsageDelta,
)
from brain.store import Store
from brain.turn import (
    QUEUED_MARKER,
    Admission,
    DropEveryTurn,
    GateDecision,
    ManualClock,
    PacingConfig,
    RunEngine,
    RunState,
    SpeechProgress,
    SpeechProgressRegistry,
    Turn,
    mark_queued,
)
from brain.turn.engine import _Session
from brain.turn.turns import Run

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles
# --------------------------------------------------------------------------


class ScriptedGateway:
    """A `ModelGateway` stand-in with the contract's delta types.

    `script` is a list of deltas; a `Hang` entry parks the stream forever,
    which is what the watchdog and abort tests need. `stream_turn` is an
    async generator, exactly as the real one is, so `aclose()` and
    cancellation behave the same way.
    """

    class Hang:
        pass

    def __init__(self, script=None, error: Exception | None = None) -> None:
        self.script = list(script or [])
        self.error = error
        self.requests: list[object] = []
        self.closed = 0
        self.started = asyncio.Event()

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        self.started.set()
        try:
            if self.error is not None:
                raise self.error
            for item in self.script:
                if isinstance(item, ScriptedGateway.Hang):
                    await asyncio.Event().wait()
                else:
                    yield item
        finally:
            self.closed += 1

    async def aclose(self) -> None:
        pass


class Sink:
    """Every broadcast frame, in order, with the session it went to."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def types(self) -> list[str]:
        return [f["type"] for _, f in self.frames]

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]

    def terminals(self) -> list[dict]:
        return self.of("run_state")

    def reply(self) -> str:
        """Every `assistant_delta` in order: what the Pi would have spoken."""
        return "".join(f["text"] for f in self.of("assistant_delta"))


def text(*parts: str):
    return [TextDelta(text=p) for p in parts]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def make_engine(store, gateway, clock, **kwargs) -> tuple[RunEngine, Sink]:
    sink = Sink()
    # TASK 48 PART B. **THE ROUTE IS OFF IN THIS HELPER, ON PURPOSE.**
    # Same-speaker voice collisions inside the merge window now MERGE
    # (`turn/turn_route.py`) instead of queueing, and these tests predate
    # that ruling: they hold the depth-1 QUEUE, which is still the path
    # every collision outside the window, every vetoed one and every
    # non-continuation takes. `merge_window_s=0.0` is "no final is ever a
    # continuation", which is byte for byte the pre-task admission path.
    # The route's own behaviour is held by
    # `tests/rules/test_turn_route.py`, including Part C.0's replay.
    kwargs.setdefault("merge_window_s", 0.0)
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        **kwargs,
    )
    return engine, sink


async def settle(engine: RunEngine) -> None:
    await engine.drain()


# --------------------------------------------------------------------------
# 1. the state machine, table-driven
# --------------------------------------------------------------------------


@dataclasses.dataclass
class Case:
    name: str
    script: list | None
    error: Exception | None
    terminal: RunState
    reason: str
    deltas: int


STATE_MACHINE_CASES = [
    # `engine.py:221-230`: the four terminals, and only the four.
    Case("spoken reply is FINAL", text("Hi ", "there"), None, RunState.FINAL, "", 2),
    # Invariant 4: "A `silent` run has zero deltas."
    Case("no text at all is SILENT", [], None, RunState.SILENT, "", 0),
    Case("an empty fragment emits nothing", [TextDelta(text="")], None, RunState.SILENT, "", 0),
    Case("usage only is SILENT", [UsageDelta(None, None, None)], None, RunState.SILENT, "", 0),
    # model-gateway contract, Errors: never a bare exception on the emit path.
    Case(
        "a tier that is down is ERROR",
        None,
        TierUnavailable("tier a refused the connection", tier="a"),
        RunState.ERROR,
        "tier a refused the connection",
        0,
    ),
]


@pytest.mark.parametrize("case", STATE_MACHINE_CASES, ids=lambda c: c.name)
async def test_state_machine_terminals(store, clock, case):
    gateway = ScriptedGateway(case.script, error=case.error)
    engine, sink = make_engine(store, gateway, clock)
    # BRIEF 534: a WEB turn. These are the engine's terminals; his VOICE turn
    # that fails before any audio is retried and then answered with
    # `LOST_LINE` (`test_534_an_error_on_his_turn_does_not_end_in_silence.py`).
    run_id, admission = await engine.submit(
        Turn(text="hello", client_msg_id="m1", trigger="web", via="web"))
    await settle(engine)

    assert admission is Admission.RUN_NOW
    terminals = sink.terminals()
    assert len(terminals) == 1, "exactly one terminal run_state per run (invariant 1)"
    assert terminals[0] == {
        "type": "run_state",
        "run_id": run_id,
        "state": case.terminal.wire,
        "reason": case.reason,
    }
    assert len(sink.of("assistant_delta")) == case.deltas
    if case.terminal is RunState.SILENT:
        assert sink.of("assistant_delta") == [], "invariant 4: a silent run has zero deltas"


async def test_wire_states_are_only_the_four_terminals(store, clock):
    """Invariant 2: `pending` and `streaming` are engine-internal."""
    engine, sink = make_engine(store, ScriptedGateway(text("hi")), clock)
    await engine.submit(Turn(text="hello"))
    await settle(engine)
    assert {f["state"] for f in sink.terminals()} <= {"final", "silent", "aborted", "error"}


# --------------------------------------------------------------------------
# 2. persist, ack, stream, finalize -- the ordering and the store writes
# --------------------------------------------------------------------------


async def test_frame_order_is_ack_then_message_then_deltas_then_terminal(store, clock):
    """Invariant 6 and `engine.py:966-1040`."""
    engine, sink = make_engine(store, ScriptedGateway(text("a", "b")), clock)
    run_id, _ = await engine.submit(Turn(text="hello there", client_msg_id="m1"))
    await settle(engine)
    assert sink.types() == [
        "user_message_ack",
        "user_message",
        "assistant_delta",
        "assistant_delta",
        "run_state",
    ]
    assert all(f.get("run_id") == run_id for _, f in sink.frames)


async def test_deltas_are_incremental_and_seq_starts_at_zero(store, clock):
    """Invariant 3 (`engine.py:1287-1288`)."""
    engine, sink = make_engine(store, ScriptedGateway(text("one ", "two ", "three")), clock)
    await engine.submit(Turn(text="hello"))
    await settle(engine)
    deltas = sink.of("assistant_delta")
    assert [d["seq"] for d in deltas] == [0, 1, 2]
    assert [d["text"] for d in deltas] == ["one ", "two ", "three"]


async def test_no_user_message_frame_when_the_text_is_empty(store, clock):
    """Contract 4.2: "only if the turn text is non-empty"."""
    engine, sink = make_engine(store, ScriptedGateway(text("hm")), clock)
    await engine.submit(Turn(text=""))
    await settle(engine)
    assert "user_message" not in sink.types()


async def test_store_writes_land_in_the_order_the_rules_name(store, clock):
    """`engine.py:1002`: the user turn is persisted BEFORE the ack.

    Asserted by the store itself: the user row exists at the moment the ack
    is broadcast, which the recording sink checks as it goes.
    """
    seen: list[tuple[str, int]] = []

    def record(session_id, frame):
        rows = store.query("turns", where={"session_id": session_id})
        seen.append((frame["type"], len(rows)))

    gateway = ScriptedGateway(text("hi"))
    engine = RunEngine(store=store, gateway=gateway, broadcast=record, clock=clock)
    await engine.submit(Turn(text="hello"))
    await settle(engine)

    by_type = dict(seen)
    assert by_type["user_message_ack"] == 1, "the user row is written before the ack"
    assert by_type["run_state"] == 2, "the assistant row is written before the terminal"


async def test_runs_rows_carry_the_usage_the_gateway_reported(store, clock):
    """Task 08 Part D.4: prompt and cached tokens are a queryable number."""
    script = [
        *text("hello"),
        UsageDelta(prompt_tokens=14_400, cached_tokens=12_800, completion_tokens=9),
    ]
    engine, sink = make_engine(store, ScriptedGateway(script), clock)
    run_id, _ = await engine.submit(Turn(text="hello"))
    await settle(engine)

    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert [r["state"] for r in rows] == ["PENDING", "STREAMING", "FINAL"]
    final = rows[-1]
    assert final["prompt_tokens"] == 14_400
    assert final["cached_tokens"] == 12_800
    assert final["completion_tokens"] == 9
    assert final["prompt_tokens"] - final["cached_tokens"] == 1_600
    assert final["admission_priority"] == 100
    assert final["ttft_ms"] is not None and final["total_ms"] is not None


async def test_turns_rows_are_the_user_then_the_assistant(store, clock):
    engine, _ = make_engine(store, ScriptedGateway(text("hello back")), clock)
    run_id, _ = await engine.submit(Turn(text="hello", speaker="speaker_0"))
    await settle(engine)
    rows = store.query("turns", where={"run_id": run_id}, order="id asc")
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[0]["text"] == "hello"
    assert rows[0]["speaker"] == "speaker_0"
    assert rows[0]["source"] == "voice"
    assert rows[1]["text"] == "hello back"
    assert [r["turn_seq"] for r in rows] == [1, 2]


# --------------------------------------------------------------------------
# 3. the three ack shapes (contract ambiguity 2) plus the null-run ack
# --------------------------------------------------------------------------


async def test_ack_shape_admitted_run_is_acked_on_promotion(store, clock):
    engine, sink = make_engine(store, ScriptedGateway(text("hi")), clock)
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert sink.of("user_message_ack") == [
        {"type": "user_message_ack", "client_msg_id": "m1", "run_id": run_id}
    ]
    assert run_id is not None and len(run_id) == 13 and run_id[0] == "r"


async def test_ack_shape_gate_dropped_is_a_null_run_ack_and_no_terminal(store, clock):
    """Contract 4.1 and invariant 1: the null-run ack is the only frame."""
    engine, sink = make_engine(store, ScriptedGateway(text("hi")), clock, gate=DropEveryTurn())
    run_id, admission = await engine.submit(Turn(text="hello", client_msg_id="m9"))
    await settle(engine)

    assert (run_id, admission) == (None, Admission.DROPPED)
    assert sink.types() == ["user_message_ack"]
    assert sink.frames[0][1] == {
        "type": "user_message_ack",
        "client_msg_id": "m9",
        "run_id": None,
    }
    assert store.query("turns") == [], "a dropped turn persists nothing (engine.py:239)"
    assert store.query("runs") == []


async def test_ack_shape_age_capped_queue_gets_a_terminal_and_no_ack(store, clock):
    """`engine.py:1521-1531` and contract ambiguity 2 and 10.

    The queued run id is minted before any frame mentions it, so the
    `queue-age-cap` terminal is the first and only frame carrying it.
    """
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, admission = await engine.submit(Turn(text="two", client_msg_id="m2"))
    assert admission is Admission.QUEUED

    clock.advance(31.0)  # past QUEUE_AGE_CAP_S
    await engine.abort("reachy", first, reason="user")
    await settle(engine)

    acked = [f["client_msg_id"] for f in sink.of("user_message_ack")]
    assert acked == ["m1"], "the queued turn is never acked"
    terminals = {f["run_id"]: f for f in sink.terminals()}
    assert terminals[queued] == {
        "type": "run_state",
        "run_id": queued,
        "state": "aborted",
        "reason": "queue-age-cap",
    }
    rows = store.query("runs", where={"run_id": queued}, order="id asc")
    assert [r["state"] for r in rows] == ["PENDING", "ABORTED"]


async def test_ack_shape_coalesce_loses_the_earlier_correlation_id(store, clock):
    """`engine.py:390-407`, and ambiguity 2's "never acked" earlier id."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, first = await engine.submit(Turn(text="two", client_msg_id="m2"))
    same, second = await engine.submit(Turn(text="three", client_msg_id="m3"))

    assert (first, second) == (Admission.QUEUED, Admission.COALESCED)
    assert same == queued, "the coalesced turn keeps the queued run id"
    await engine.abort("reachy", reason="user")
    await settle(engine)

    ids = [f["client_msg_id"] for f in sink.of("user_message_ack")]
    assert ids == ["m1", "m3"], "m2 is never acked; the Pi times it out"
    promoted = [f for f in sink.of("user_message") if f["run_id"] == queued]
    assert promoted[0]["text"] == "two / three"


async def test_coalesced_text_is_capped(store, clock):
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock, coalesce_max_chars=20)
    await engine.submit(Turn(text="one"))
    await settle(engine)
    await engine.submit(Turn(text="a" * 15))
    await engine.submit(Turn(text="b" * 15))
    assert len(engine._sessions["reachy"].queued.text) == 20


# --------------------------------------------------------------------------
# 4. the depth-1 queue and single-flight
# --------------------------------------------------------------------------


async def test_queue_is_depth_one_and_promotes_after_the_terminal(store, clock):
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, admission = await engine.submit(Turn(text="two", client_msg_id="m2"))
    assert admission is Admission.QUEUED
    assert engine.active_run_id("reachy") == first
    assert engine.queued_run_id("reachy") == queued

    await engine.abort("reachy", first)
    await settle(engine)
    assert engine.active_run_id("reachy") == queued
    assert engine.queued_run_id("reachy") is None
    assert [f["run_id"] for f in sink.of("user_message_ack")] == [first, queued]


class TracingGate:
    """A gate that answers with a trace, as `GateStack` does.

    `GateStack._early_wake` returns `" ".join(trace)`: a space-joined list of
    `name:verdict` tokens, one per gate that ran. Each turn gets its own, so
    the test can tell the promoted run's trace from the running one's.
    """

    TRACES = (
        "presence:present rest:awake floor:shadow:margin:ambient",
        "presence:daemon-stale rest:awake floor:solo",
    )

    def __init__(self) -> None:
        self.calls = 0

    def decide(self, turn: Turn) -> GateDecision:
        trace = self.TRACES[min(self.calls, len(self.TRACES) - 1)]
        self.calls += 1
        return GateDecision.admitted(trace)


async def test_a_promoted_turn_keeps_its_gate_trace_and_says_it_queued(store, clock):
    """Task 11 addendum, item 3. Part F: "A queued turn loses its gate trace
    from `runs.gate`" -- `submit` ran the gates and wrote their `ledger` row,
    then `_promote_locked` started the promoted run with
    `GateDecision.admitted("queued")` and overwrote the column. Three of arm
    1's ten turns and one of arm 2's read a bare `queued`, and Part B's "each
    gate records its decision on the `runs` row" was true of every turn except
    one that arrived while a reply was running.

    Both facts now fit, because the trace is a space-joined token list and the
    queue state is one more token on the end of it (`docs/contracts/store.md`,
    "`runs.gate`: the trace, and the admission marker"). No column, no
    migration, and `gate LIKE 'presence:%'` still matches.
    """
    gate = TracingGate()
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock, gate=gate)
    first, _ = await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, admission = await engine.submit(Turn(text="two", client_msg_id="m2"))
    assert admission is Admission.QUEUED
    await engine.abort("reachy", first)
    await settle(engine)
    assert engine.active_run_id("reachy") == queued, "the promoted run is running"

    def gates_on(run_id: str) -> set[str]:
        return {r["gate"] for r in store.query("runs", where={"run_id": run_id})}

    assert gates_on(first) == {TracingGate.TRACES[0]}, "the running turn is unchanged"
    promoted = gates_on(queued)
    assert promoted == {f"{TracingGate.TRACES[1]} {QUEUED_MARKER}"}
    trace = promoted.pop()
    assert trace.startswith("presence:"), "the gates' own decision, first and whole"
    assert QUEUED_MARKER in trace.split(), "and the queue state, as its own token"
    assert "queued" not in trace.split(), "never the bare marker that overwrote it"


async def test_a_coalesced_turn_carries_the_last_gate_decision(store, clock):
    """`_coalesce` gives the incoming turn's ids to the queued slot, so its
    gate trace goes with them: the promoted run answers the text that arrived
    last, under the room the gates saw last."""
    gate = TracingGate()
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock, gate=gate)
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, _ = await engine.submit(Turn(text="two", client_msg_id="m2"))
    await engine.submit(Turn(text="three", client_msg_id="m3"))
    await engine.abort("reachy", reason="user")
    await settle(engine)

    rows = store.query("runs", where={"run_id": queued}, order="id asc")
    assert rows[0]["gate"] == f"{TracingGate.TRACES[1]} {QUEUED_MARKER}"
    assert gate.calls == 3, "every turn was gated, queued or not"


async def test_the_promoted_run_still_says_queued_with_no_decision_to_carry(store, clock):
    """The fallback in `mark_queued`: a slot with no decision (a caller that
    filled it directly, or a process that queued the turn before the field
    existed) still records that the turn waited."""
    assert mark_queued(None).which == QUEUED_MARKER
    marked = mark_queued(GateDecision.admitted("gates:off"))
    assert marked.which == f"gates:off {QUEUED_MARKER}"
    assert marked.admit is True and marked.frames == (), (
        "the frames were emitted at submit; a promotion must not re-push a stir"
    )


async def test_a_low_priority_turn_colliding_with_a_run_is_busy(store, clock):
    """`engine.py:748`. `chat.send` is priority 100 and never sees this."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="one"))
    await settle(engine)
    run_id, admission = await engine.submit(Turn(text="tick", trigger="proactive", via=None))
    assert (run_id, admission) == (None, Admission.BUSY)


async def test_a_stale_queued_turn_is_dropped_when_a_newer_one_arrives(store, clock):
    """The other half of the 30 s cap: coalesce eligibility (`engine.py:741`)."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    stale, _ = await engine.submit(Turn(text="two", client_msg_id="m2"))
    clock.advance(31.0)
    fresh, admission = await engine.submit(Turn(text="three", client_msg_id="m3"))

    assert admission is Admission.QUEUED and fresh != stale
    dropped = [f for f in sink.terminals() if f["run_id"] == stale]
    assert dropped == [
        {"type": "run_state", "run_id": stale, "state": "aborted", "reason": "queue-age-cap"}
    ]


# --------------------------------------------------------------------------
# 4b. preempt (task 13 Part C ruling 1)
# --------------------------------------------------------------------------
#
# `docs/rules/brain-core.md` section 1, "Preempt", **verbatim**: "higher
# priority than active aborts it (`reason=preempt`) and re-admits; bounded to
# 8 re-admit attempts, then BUSY". The golden carry is
# `tests/golden/test_run_state_machine.py::test_real_user_turn_preempts_lower_priority_run`
# (RRRobot `brain/tests/golden/test_engine.py:407-421`); these are the edges
# that test does not reach.


def proactive(text_: str = "a proactive thought to share") -> Turn:
    """A musing: priority 20 (`states.PRIORITY`), the thing a question cuts off."""
    return Turn(text=text_, trigger="proactive", via=None)


async def test_a_voice_turn_preempts_a_running_musing_and_starts_at_once(store, clock):
    """The rule's own case. The musing ends `aborted`/`preempt` through the one
    abort path -- one terminal frame, one `runs` row -- and the question does
    NOT take the queue slot: it is running before `submit` returns."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    musing, first = await engine.submit(proactive())
    await settle(engine)
    assert first is Admission.RUN_NOW and engine.active_run_id("reachy") == musing

    question, admission = await engine.submit(Turn(text="hey reachy a real question"))
    assert admission is Admission.PREEMPT
    assert engine.active_run_id("reachy") == question, "running, not queued"
    assert engine.queued_run_id("reachy") is None, "the queue slot was never used"

    terminals = [f for f in sink.terminals() if f["run_id"] == musing]
    assert terminals == [
        {"type": "run_state", "run_id": musing, "state": "aborted", "reason": "preempt"}
    ], "exactly one terminal, and the reason the contract enumerates (4.5, invariant 8)"
    await settle(engine)
    assert sink.of("user_message_ack")[-1]["run_id"] == question


async def test_a_preempted_run_is_persisted_ABORTED(store, clock):
    """The ledger half: the `runs` row the golden test asserts on, and the
    admission priority that says why it lost the slot."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock)
    musing, _ = await engine.submit(proactive())
    await settle(engine)
    question, _ = await engine.submit(Turn(text="hey reachy a real question"))
    await settle(engine)

    rows = store.query("runs", where={"run_id": musing}, order="id asc")
    assert [r["state"] for r in rows] == ["PENDING", "ABORTED"]
    assert rows[-1]["admission_priority"] == 20
    live = store.query("runs", where={"run_id": question}, order="id asc")
    assert live[0]["admission_priority"] == 100


async def test_equal_priority_still_queues_and_coalesces(store, clock):
    """`engine.py:740-748`: preempt is STRICTLY greater. Two voice turns are
    both 100, so the second waits in the depth-1 slot exactly as before -- the
    rule cuts off a musing, never the user's own last sentence."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    queued, admission = await engine.submit(Turn(text="two", client_msg_id="m2"))
    assert admission is Admission.QUEUED
    assert engine.active_run_id("reachy") == first, "not preempted"
    again, admission2 = await engine.submit(Turn(text="three", client_msg_id="m3"))
    assert (again, admission2) == (queued, Admission.COALESCED)
    assert sink.terminals() == [], "nothing was aborted"


async def test_a_lower_priority_turn_never_preempts_a_voice_run(store, clock):
    """The other direction, and the one that would be a regression: a musing
    arriving during a real answer is BUSY, dropped, never queued
    (`engine.py:748`)."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    voice, _ = await engine.submit(Turn(text="a real question"))
    await settle(engine)
    assert await engine.submit(proactive("tick")) == (None, Admission.BUSY)
    assert engine.active_run_id("reachy") == voice
    assert sink.terminals() == [], "the running answer was not touched"


async def test_a_terminal_active_run_is_free_and_is_not_preempted(store, clock):
    """"A terminal active is treated as free" (`engine.py:731-733`). A run that
    has finalized but whose slot has not been cleared is not a preempt victim:
    `abort` would refuse it (`run.finalized` -> False) on all eight attempts and
    the turn would come back BUSY. It takes the slot instead, as RUN_NOW."""
    gateway = ScriptedGateway(text("done"))
    engine, sink = make_engine(store, gateway, clock)
    await engine.submit(proactive())
    await settle(engine)
    session = engine._sessions["reachy"]
    stale = session.active or Run(
        run_id="rdeadbeefdead",
        session_id="reachy",
        turn=proactive(),
        generation=session.generation,
        started_at=clock.now(),
    )
    stale.finalized = True
    session.active = stale  # the window `_finalize` closes with no await in it

    run_id, admission = await engine.submit(Turn(text="hey reachy a real question"))
    assert admission is Admission.RUN_NOW, "not PREEMPT, and not BUSY"
    assert engine.active_run_id("reachy") == run_id
    assert [f["reason"] for f in sink.terminals()] == [""], "no second terminal for the stale run"


async def test_the_readmit_bound_gives_up_with_BUSY(store, clock):
    """The bound itself (`engine.py:777`, `791`). A session whose slot is
    re-filled by a lower-priority run after every abort is the pathological
    case the 8 exists for: `submit` gives up and answers BUSY rather than
    spinning, and it says so on the operator's log."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, _ = make_engine(store, gateway, clock)
    session = engine._session("reachy")

    aborts = 0
    real_abort = engine.abort

    async def refilling_abort(*args, **kwargs):
        nonlocal aborts
        aborts += 1
        ok = await real_abort(*args, **kwargs)
        # another musing wins the freed slot before the re-admit takes the lock
        session.active = Run(
            run_id=f"rrefill{aborts:06d}",
            session_id="reachy",
            turn=proactive(),
            generation=session.generation,
            started_at=clock.now(),
        )
        return ok

    await engine.submit(proactive())
    await settle(engine)
    engine.abort = refilling_abort  # type: ignore[method-assign]
    run_id, admission = await engine.submit(Turn(text="hey reachy a real question"))

    assert (run_id, admission) == (None, Admission.BUSY)
    assert aborts == 8, "bounded to 8 re-admit attempts, then BUSY"


async def test_a_run_held_for_first_audio_can_be_preempted(store, clock):
    """`first_clause_hold` (task 11 Part F) parks decode between request 1 and
    its continuation, waiting on audio that a musing nobody asked for may never
    get. The hold is inside the drive task, so the abort cancels it: the run
    ends `aborted`/`preempt`, request 2 is never opened, and the hold's ledger
    row records that it was released -- a held run is preemptable, not stuck."""
    progress = SpeechProgress()
    registry = SpeechProgressRegistry()
    registry.attach("reachy", progress)
    gateway = ScriptedGateway(text("Sure, I can absolutely take care of all of that, and more."))
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        speech_progress=registry.get,
        pacing=PacingConfig(mode="first_clause_hold", burst_tokens=40, hold_max_s=4.0,
                            continue_every_clause=False,  # 675b: the hold itself
                            one_request=False),  # 680: and its two requests
        max_tokens=40,
    )
    musing, _ = await engine.submit(proactive())
    await settle(engine)
    assert sink.terminals() == [], "still held: no terminal, and no continuation"
    assert len(gateway.requests) == 1
    assert progress.first_audio_sent is False

    question, admission = await engine.submit(Turn(text="hey reachy a real question"))
    await settle(engine)

    assert admission is Admission.PREEMPT
    held = [f for f in sink.terminals() if f["run_id"] == musing]
    assert held == [
        {"type": "run_state", "run_id": musing, "state": "aborted", "reason": "preempt"}
    ]
    assert engine.active_run_id("reachy") == question
    pacing_rows = [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == "decode_pacing"
    ]
    assert [r["run_id"] for r in pacing_rows] == [musing], "one row, for the held run"
    assert pacing_rows[0]["requests"] == 1, "request 2 was never opened"
    assert pacing_rows[0]["hold_release"], "the hold recorded why it ended"


# --------------------------------------------------------------------------
# 5. abort, and the watchdog
# --------------------------------------------------------------------------


async def test_abort_is_authoritative_and_no_delta_follows_the_terminal(store, clock):
    """Invariant 5 (`engine.py:1283-1291`, `1374`)."""
    gateway = ScriptedGateway([*text("half "), ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert sink.of("assistant_delta")

    assert await engine.abort("reachy", run_id, reason="superseded-merge") is True
    await settle(engine)

    kinds = sink.types()
    terminal_at = kinds.index("run_state")
    assert "assistant_delta" not in kinds[terminal_at:]
    assert sink.terminals() == [
        {
            "type": "run_state",
            "run_id": run_id,
            "state": "aborted",
            "reason": "superseded-merge",
        }
    ]
    # Every delta the Pi did see carries the aborted run's id, which is what
    # its own filter keys on (invariant 5, `audio_coordinator.py:350-356`).
    assert {d["run_id"] for d in sink.of("assistant_delta")} == {run_id}
    # `engine.py:1471-1477`: a superseded-merge abort writes no assistant row.
    assert [r["role"] for r in store.query("turns", where={"run_id": run_id})] == ["user"]


async def test_the_emit_chokepoint_drops_stale_and_terminal_deltas(store, clock):
    """The guard itself, called directly (`engine.py:1283-1291`).

    Three cases through one chokepoint: same generation and live (emits),
    already terminal (dropped), stale generation (dropped). This is what
    makes "after a run's `run_state` no `assistant_delta` for that `run_id`
    is ever sent" true no matter which path produced the terminal.
    """
    engine, sink = make_engine(store, ScriptedGateway([]), clock)
    session = _Session("reachy")
    run = Run(
        run_id="r0123456789ab",
        session_id="reachy",
        turn=Turn(text="hello"),
        generation=0,
        started_at=clock.now(),
    )

    engine._emit_delta(session, run, "live")
    assert [f["text"] for f in sink.of("assistant_delta")] == ["live"]
    assert run.seq == 1

    run.finalized = True
    engine._emit_delta(session, run, "after the terminal")
    run.finalized = False
    session.generation += 1
    engine._emit_delta(session, run, "after an abort")

    assert [f["text"] for f in sink.of("assistant_delta")] == ["live"]
    assert run.seq == 1, "a dropped delta does not consume a seq"


async def test_abort_of_an_unknown_run_id_is_a_silent_no_op(store, clock):
    """Contract 3.2: idempotent; a foreign run id does nothing, sends nothing."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="one"))
    await settle(engine)
    before = len(sink.frames)
    assert await engine.abort("reachy", "rdeadbeefdead") is False
    assert await engine.abort("nobody") is False
    assert len(sink.frames) == before


async def test_abort_twice_still_produces_one_terminal(store, clock):
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(Turn(text="one"))
    await settle(engine)
    await engine.abort("reachy", run_id)
    await engine.abort("reachy", run_id)
    await settle(engine)
    assert len(sink.terminals()) == 1


async def test_watchdog_aborts_after_120s_of_provider_silence(store, clock):
    """REWRITE-PLAN 6.1 as corrected over D6: an inactivity timer."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    # BRIEF 534: a WEB turn; his voice turn stalled before audio gets the line.
    run_id, _ = await engine.submit(Turn(text="hello", trigger="web", via="web"))
    await settle(engine)

    clock.advance(119.0)
    await settle(engine)
    assert sink.terminals() == [], "the watchdog has not fired yet"

    clock.advance(2.0)
    await settle(engine)
    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "aborted", "reason": "stall-timeout"}
    ]


async def test_watchdog_is_reset_by_every_provider_event(store, clock):
    """The correction itself: "long turns that are still producing survive"."""
    gate = asyncio.Event()

    class Slow(ScriptedGateway):
        async def _run(self):
            self.started.set()
            yield TextDelta(text="tick ")
            await gate.wait()
            yield TextDelta(text="tock")

    engine, sink = make_engine(store, Slow(), clock)
    run_id, _ = await engine.submit(Turn(text="hello"))
    await settle(engine)

    clock.advance(119.0)          # 119 s since the first delta: still alive
    await settle(engine)
    gate.set()                    # a provider event arrives and re-arms
    await settle(engine)
    clock.advance(119.0)
    await settle(engine)

    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}
    ]
    assert [d["text"] for d in sink.of("assistant_delta")] == ["tick ", "tock"]


async def test_reasoning_deltas_are_provider_events_and_keep_a_thinking_run_alive(
    store, clock
):
    """The 6.1 addition of 2026-09-06, and the first half of `deep_think`'s fix.

    A model with thinking on emits nothing but reasoning until `</think>`
    closes -- on this box one chunk per token, ~92 ms apart
    (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`, 80 chunks, all of
    them `choices[0].delta.reasoning`). The watchdog is an inactivity timer
    over *provider events*, and a reasoning chunk is one: a run that thinks for
    six minutes and says nothing is not a stalled provider.

    It also must not reach the robot: "reasoning never goes to TTS"
    (`docs/rules/brain-core.md`, Web-only frames), so the deltas below produce
    no `assistant_delta` at all.
    """
    gates = [asyncio.Event() for _ in range(3)]

    class Thinker(ScriptedGateway):
        async def _run(self):
            self.started.set()
            for gate in gates:
                await gate.wait()
                yield ReasoningDelta(text="weighing it up ")
            yield TextDelta(text="Steel.")

    engine, sink = make_engine(store, Thinker(), clock)
    run_id, _ = await engine.submit(Turn(text="think about this properly"))
    await settle(engine)

    for gate in gates:
        clock.advance(119.0)  # 119 s of pure thinking, three times over
        await settle(engine)
        assert sink.terminals() == [], "reasoning is a provider event"
        gate.set()
        await settle(engine)

    await settle(engine)
    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}
    ]
    assert [d["text"] for d in sink.of("assistant_delta")] == ["Steel."], (
        "the thinking never reached the robot socket"
    )
    assert [r["text"] for r in store.query("turns") if r["role"] == "assistant"] == ["Steel."]


async def test_a_run_that_stops_thinking_still_trips_the_watchdog(store, clock):
    """The other half: making reasoning count must not make silence free."""

    class StopsThinking(ScriptedGateway):
        async def _run(self):
            self.started.set()
            yield ReasoningDelta(text="hmm ")
            await asyncio.Event().wait()

    engine, sink = make_engine(store, StopsThinking(), clock)
    # BRIEF 534: a WEB turn; his voice turn stalled before audio gets the line.
    run_id, _ = await engine.submit(Turn(text="hello", trigger="web", via="web"))
    await settle(engine)

    clock.advance(119.0)
    await settle(engine)
    assert sink.terminals() == []

    clock.advance(2.0)
    await settle(engine)
    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "aborted", "reason": "stall-timeout"}
    ]
    assert sink.of("assistant_delta") == []


async def test_robot_overflow_aborts_the_run(store, clock):
    """`hub.py:114-122`, `engine.py:1385-1389`."""
    gateway = ScriptedGateway([ScriptedGateway.Hang()])
    engine, sink = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(Turn(text="hello"))
    await settle(engine)
    engine.on_robot_overflow("reachy", run_id)
    await settle(engine)
    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "aborted", "reason": "robot-overflow"}
    ]


# --------------------------------------------------------------------------
# 6. the non-run inbounds, and boot reconcile
# --------------------------------------------------------------------------


async def test_overheard_is_stored_with_no_run_and_no_frame(store, clock):
    """Contract 3.3 (`engine.py:1391-1420`)."""
    engine, sink = make_engine(store, ScriptedGateway([]), clock)
    row_id = engine.overheard(Turn(text="did you feed the cat", speaker="speaker_1"))
    assert row_id is not None
    assert sink.frames == []
    assert store.query("runs") == []
    row = store.query("turns")[0]
    assert (row["source"], row["run_id"], row["role"]) == ("overheard", None, "user")
    assert engine.overheard(Turn(text="   ")) is None, "whitespace is discarded"


async def test_bind_persists_and_broadcasts_speaker_relabel(store, clock):
    """Contract 3.4 and 4.10."""
    # Task 34 Part C.2: the store's key is the triple
    # `<speaker_epoch>:<turn_seq>:<speaker_N>` and the FRAME is unchanged --
    # contract 4.10 carries "the raw tag that was bound", so the Pi's parser
    # sees exactly what it always saw. `seq_floor` is the turn in the key.
    epoch = "f3484d44"
    engine, sink = make_engine(store, ScriptedGateway([]), clock)
    engine.bind_speaker("reachy", "speaker_0", "ryan", confidence=0.9,
                        speaker_epoch=epoch, turn_seq=1)
    assert store.get("speaker_bindings", f"{epoch}:1:speaker_0")["name"] == "ryan"
    assert sink.of("speaker_relabel") == [
        {"type": "speaker_relabel", "speaker": "speaker_0", "label": "ryan", "seq_floor": 1}
    ]
    assert engine.label_for("speaker_0", epoch, 1) == "ryan"
    assert engine.label_for("speaker_0", epoch, 2) == "speaker_0", (
        "the next utterance builds its own key and inherits nothing")
    assert engine.label_for("speaker_0", "a1b2c3d4", 1) == "speaker_0", (
        "the next socket renumbers everyone: this tag is not ryan there")
    assert engine.label_for("speaker_9", epoch, 1) == "speaker_9"
    assert engine.label_for(None) is None


async def test_a_bound_label_reaches_the_user_message_frame(store, clock):
    epoch = "f3484d44"
    engine, sink = make_engine(store, ScriptedGateway(text("hi")), clock)
    # Part C.2: the vote names the turn it is about, which is the one about to
    # arrive -- turn 1 of an empty session.
    engine.bind_speaker("reachy", "speaker_0", "ryan", speaker_epoch=epoch,
                        turn_seq=1)
    await engine.submit(Turn(text="hello", speaker="speaker_0", speaker_epoch=epoch))
    await settle(engine)
    assert sink.of("user_message")[0]["label"] == "ryan"
    assert sink.of("user_message")[0]["speaker"] == "speaker_0", (
        "the raw tag on the wire, the pair in the store")


async def test_boot_reconcile_closes_non_terminal_runs(store, clock):
    """`session.py:439-446`, ops-6: "no dangling runs"."""
    for run_id, state in (("rdead00000001", "STREAMING"), ("rdead00000002", "FINAL")):
        store.append(
            "runs",
            {"run_id": run_id, "session_id": "reachy", "state": state},
            writer="test",
        )
    engine, sink = make_engine(store, ScriptedGateway([]), clock)
    assert engine.reconcile_boot() == ["rdead00000001"]
    rows = store.query("runs", where={"run_id": "rdead00000001"}, order="id asc")
    assert [r["state"] for r in rows] == ["STREAMING", "ERROR"]
    assert rows[-1]["error"] == "boot-reconcile"
    assert sink.frames == [], "boot reconcile emits no frames; nobody is connected"
    assert engine.reconcile_boot() == [], "idempotent on a second boot"


async def test_a_tool_call_delta_becomes_the_contract_frame(store, clock):
    """Contract 4.4: `args` is a one-line preview string, not JSON."""
    script = [
        ToolCallDelta(id="t1", name="camera_look", arguments_json='{"direction": "left"}'),
        *text("looking"),
    ]
    engine, sink = make_engine(store, ScriptedGateway(script), clock)
    run_id, _ = await engine.submit(Turn(text="look left"))
    await settle(engine)
    assert sink.of("tool_call") == [
        {"type": "tool_call", "run_id": run_id, "name": "camera_look", "args": "direction='left'"}
    ]


async def test_the_gateway_request_carries_the_turn(store, clock):
    gateway = ScriptedGateway(text("hi"))
    engine, _ = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(
        Turn(text="hello", system_context="[Body: standing]")
    )
    await settle(engine)
    request = gateway.requests[0]
    assert request.tier == "a" and request.priority == 0
    assert request.tags["run_id"] == run_id
    # Contract 3.1: the per-turn directive is model-visible and never
    # persisted -- and, since task 10 Part A.1, it rides the *leading* system
    # message as a delimited final section rather than a trailing `system`
    # turn, which Qwen3's template refuses (task 09 Part D.5). This engine has
    # no assembler, so the merge makes the system message it has no prefix for.
    roles = [m["role"] for m in request.messages]
    assert roles.count("system") == 1 and roles[0] == "system"
    assert request.messages[0]["content"] == "--- system_context ---\n[Body: standing]"
    assert request.messages[-1] == {"role": "user", "content": "hello"}
    assert all(
        "[Body: standing]" not in (r["text"] or "") for r in store.query("turns")
    )


# --------------------------------------------------------------------------
# Task 13 E.14, defect D-E2: a two-request turn says its reply ONCE
#
# The live shape (`docs/results/13-console-and-golden-tests.md` E.13.2 item 1,
# E.13.11): `history-probe` turn 3, run `r0e8387b6a4c6`. Request 1 wrote the
# answer and a `remember_fact` call (`finish_reason: "tool_calls"`, 177
# completion tokens), the tool ran, and request 2 wrote the SAME answer again
# (41 tokens). Both copies went out as `assistant_delta` frames and both are
# in the persisted assistant turn (`turns` row 420), so on the voice path the
# robot says its whole reply twice.
#
# The assistant message the loop appends already carries the pre-tool text to
# stop this (`_assistant_tool_message`, "preserved, or the model re-says it
# and the user hears it twice") -- a prompt-side mitigation the model is free
# to ignore, and did. `engine._EchoGuard` is the emit-side backstop.
# --------------------------------------------------------------------------


class PerRequestGateway:
    """A Tier A that answers request k with script k. One list per request."""

    def __init__(self, scripts) -> None:
        self.scripts = [list(s) for s in scripts]
        self.requests: list[object] = []

    def stream_turn(self, req):
        index = len(self.requests)
        self.requests.append(req)
        return self._run(index)

    async def _run(self, index):
        if index >= len(self.scripts):
            await asyncio.Event().wait()
        for item in self.scripts[index]:
            yield item


def _echo_registry(seen: list | None = None):
    from brain.tools import ToolRegistry
    from brain.tools.registry import Tool

    async def look(arguments, context):
        (seen if seen is not None else []).append(arguments)
        return {"seen": "a wall"}

    return ToolRegistry([Tool(name="look", description="look at something.",
                              parameters={"type": "object", "properties": {}},
                              executor=look, family="camera")])


ANSWER = "You asked me about the tripod gait, which I answered."


async def test_a_post_tool_request_that_re_says_the_reply_says_it_once(store, clock):
    """D-E2, the live shape: request 1 answers and calls a tool, request 2
    repeats the answer verbatim. The Pi must see it once, and the persisted
    assistant turn must hold it once."""
    gateway = PerRequestGateway([
        [TextDelta(text=ANSWER), ToolCallDelta(id="t1", name="look", arguments_json="{}")],
        [TextDelta(text="\n\n" + ANSWER), UsageDelta(prompt_tokens=10, cached_tokens=0,
                                                     completion_tokens=4)],
    ])
    engine, sink = make_engine(store, gateway, clock, tools=_echo_registry())
    run_id, _ = await engine.submit(Turn(text="what did I just ask you"))
    await settle(engine)

    assert len(gateway.requests) == 2, "the loop's two requests, as the live turn made"
    assert sink.reply() == ANSWER, "said once on the wire"
    assert sink.reply().count("tripod gait") == 1
    rows = store.query("turns", where={"run_id": run_id}, order="id asc")
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[-1]["text"] == ANSWER, "and once in the store"
    assert [f["state"] for f in sink.terminals()] == ["final"]
    # And it is recorded rather than silently swallowed.
    dropped = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
               if (r["json"] or {}).get("event") == "echo_suppressed"]
    assert len(dropped) == 1
    assert dropped[0]["chars"] == len("\n\n" + ANSWER)
    assert dropped[0]["run_id"] == run_id


async def test_a_post_tool_request_that_re_says_it_and_goes_on_keeps_the_rest(store, clock):
    """The other half: the model re-says the whole answer and then adds to it.
    Only the duplicate goes; the new tail is spoken."""
    tail = " The wave gait is the slow one."
    gateway = PerRequestGateway([
        [TextDelta(text=ANSWER), ToolCallDelta(id="t1", name="look", arguments_json="{}")],
        [TextDelta(text=ANSWER[:20]), TextDelta(text=ANSWER[20:]), TextDelta(text=tail)],
    ])
    engine, sink = make_engine(store, gateway, clock, tools=_echo_registry())
    await engine.submit(Turn(text="what did I just ask you"))
    await settle(engine)

    assert sink.reply() == ANSWER + tail
    assert sink.reply().count("tripod gait") == 1


async def test_an_ordinary_post_tool_continuation_is_untouched(store, clock):
    """The guard must cost a normal turn nothing: request 2 says something
    else, and every delta of it is emitted, in order, unchanged."""
    gateway = PerRequestGateway([
        [TextDelta(text="Let me look. "), ToolCallDelta(id="t1", name="look",
                                                        arguments_json="{}")],
        [TextDelta(text="I can see "), TextDelta(text="a wall "), TextDelta(text="in front.")],
    ])
    engine, sink = make_engine(store, gateway, clock, tools=_echo_registry())
    await engine.submit(Turn(text="what do you see"))
    await settle(engine)

    assert sink.reply() == "Let me look. I can see a wall in front."
    assert [f["text"] for f in sink.of("assistant_delta")] == [
        "Let me look. ", "I can see ", "a wall ", "in front."], "delta for delta"
    assert [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "echo_suppressed"] == []


async def test_the_first_request_of_a_turn_is_never_guarded(store, clock):
    """Nothing has been said yet, so there is nothing a first request could be
    repeating -- and a reply that happens to open with its own words is not a
    duplicate."""
    gateway = PerRequestGateway([[TextDelta(text="Yes. "), TextDelta(text="Yes, really.")]])
    engine, sink = make_engine(store, gateway, clock)
    await engine.submit(Turn(text="are you sure"))
    await settle(engine)
    assert sink.reply() == "Yes. Yes, really."


# --------------------------------------------------------------------------
# 12. thinking on, bounded: the flag, the budget, and where the words land
#     (task 40, 2026-09-17, on Ryan's word)
# --------------------------------------------------------------------------

#: Turn 6316, 2026-09-17 20:37:29.225Z: what the robot SPOKE aloud for 12.88 s
#: because `enable_thinking: false` pre-closes an empty `<think>` block and a
#: reasoning-first model then deliberates in `content`. Reproduced verbatim
#: off-line from a reconstructed prompt (`docs/results/40-thin-body-app-
#: slice-4.md`, "The thinking probe"); the stored text of the live turn is the
#: same first 161 characters. It is here as a string so the test asserts
#: against the thing that happened rather than against a paraphrase.
SPOKEN_DELIBERATION = (
    "Ryan's speaking directly to me with just \"The.\" -- possibly a partial "
    "utterance or a test. I should respond briefly and naturally, without "
    "treating it as a wake. Given my stance (guarded, not volunteering "
    "warmth), a short puzzled line fits."
)

#: One of the five replies budget 21 actually produced to the same prompt.
BUDGETED_REPLY = "[EMOTION:thinking] One word, Ryan. I'll take that as a hello."


async def test_every_turn_request_thinks_within_the_measured_budget(store, clock):
    """The flag and the budget are on the turn path, not just available on it.

    `DEFAULT_THINKING_BUDGET` is 21 because `reasoning_tokens = budget - 1`
    held on every budgeted run and Tier A decoded at 20.83 tok/s on
    2026-09-17, so 20 tokens is ~0.96 s -- Ryan's "1 s or something to that
    effect". The gateway only sends `thinking_token_budget` when
    `enable_thinking` is on (`gateway._body`), so the pair travels together or
    not at all.
    """
    from brain.turn.engine import DEFAULT_THINKING_BUDGET

    #: BRIEF 516: the default is off; turned on, it travels on the turn path.
    engine, _ = make_engine(store, ScriptedGateway(text("Hi.")), clock, thinking=True)
    await engine.submit(Turn(text="hello"))
    await settle(engine)

    req = engine.gateway.requests[0]
    assert req.thinking is True, "reasoning, turned on, is on the interactive turn"
    assert req.thinking_budget == DEFAULT_THINKING_BUDGET == 21


async def test_the_deliberation_the_robot_spoke_stays_in_reasoning(store, clock):
    """**The fault this change exists for, in the shape the bench measured it.**

    With the flag on, the same deliberation arrives as `reasoning` -- the
    gateway maps `choices[].delta.reasoning` to `ReasoningDelta`
    (`tests/contract/test_model_gateway.py`) -- and `content` carries only the
    short tagged reply. Nothing of the deliberation reaches the robot socket
    or the `turns` row, so the 12.88 s of turn 6316 is not spoken.

    This is the bench prompt shape, not the live engine: no GPU, no Tier A,
    one scripted stream. What it cannot prove is that the model puts the words
    there -- that is measured, 0/30 leaks at budget 21 against 4/30 with
    thinking off, and the budget SUPPRESSES the leak rather than precluding it
    (1/45 across all budgets, at budget 32, where the reasoning was cut
    mid-sentence and the model carried on in `content` for 1,603 characters).
    """
    gateway = ScriptedGateway([
        ReasoningDelta(text=SPOKEN_DELIBERATION[:80]),
        ReasoningDelta(text=SPOKEN_DELIBERATION[80:]),
        TextDelta(text=BUDGETED_REPLY),
        UsageDelta(prompt_tokens=17_435, cached_tokens=16_000, completion_tokens=41),
    ])
    engine, sink = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(Turn(text="The."))
    await settle(engine)

    assert sink.reply() == BUDGETED_REPLY
    assert "Ryan's speaking directly to me" not in sink.reply()
    assert "possibly a partial utterance" not in sink.reply()
    spoken = [r["text"] for r in store.query("turns") if r["role"] == "assistant"]
    assert spoken == [BUDGETED_REPLY], "the turns row is the reply, not the thought"
    assert sink.terminals() == [
        {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}
    ]
