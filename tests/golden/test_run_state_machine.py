"""Golden: the run state machine.

Ported from RRRobot `brain/tests/golden/test_engine.py` at commit `fae7481`
(with `brain/tests/golden/test_backpressure.py::test_head_hold_flushed_on_error`
and `brain/tests/golden/test_review_fixes2.py::test_drive_crash_finalizes_error_and_frees_slot`,
which belong to the same state machine).

Disposition of the source file: 29 tests -- 13 carried, 2 carried-failing,
3 re-derived, 11 dropped. Every test below carries its own disposition line; the full mapping
is `bench/13/golden/dispositions.tsv`.

Part C fixes, 2026-09-06: the two carried-failing tests in this file now
PASS. Preempt is implemented (ruling 1) and `bind_speaker` guards a junk vote
(ruling 2); neither assertion was touched, and the disposition line above is
left as the record of what the port found. The changes and their rules are
`docs/results/13-console-and-golden-tests.md`, "Part C fixes (rulings 1-5)".

The port is fixture-and-API only. RRRobot drove a `TurnEngine` with a
`ScriptedProvider` yielding `TurnEvent`s into a `ClientHub`; this drives
`brain.turn.RunEngine` with the scripted gateway, real `Store` and list sink
that `tests/rules/test_run_engine.py` already established, on a `ManualClock`.
Assertions are the originals.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context.recall import BLOCK_GUARD, MIN_QUERY_CHARS, recall_for_turn
from brain.gateway import TextDelta, ToolCallDelta
from brain.store import Store
from brain.turn import (
    QUEUE_AGE_CAP_S,
    Admission,
    ManualClock,
    RunEngine,
    RunState,
    SilenceHold,
    Turn,
)
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# harness (tests/rules/test_run_engine.py's, reused rather than reinvented)
# --------------------------------------------------------------------------


class ScriptedGateway:
    """RRRobot's `ScriptedProvider`, in the model-gateway's delta vocabulary.

    `scripts` is a list of scripts, one per `stream_turn` call, exactly as the
    original was. `gate` is the original's `gate`/`released` pair: an
    `asyncio.Event` that holds a stream open so a test can race an abort or a
    second submit against it.
    """

    def __init__(self, scripts, *, error: Exception | None = None) -> None:
        self.scripts = [list(s) for s in scripts] or [[]]
        self.error = error
        self.i = 0
        self.gate: asyncio.Event | None = None
        self.requests: list[object] = []
        self.closed = 0
        self.calls = 0

    def stream_turn(self, request):
        self.requests.append(request)
        script = self.scripts[min(self.i, len(self.scripts) - 1)]
        self.i += 1
        self.calls += 1
        return self._run(script)

    async def _run(self, script):
        try:
            if self.error is not None:
                raise self.error
            for item in script:
                if self.gate is not None:
                    await self.gate.wait()
                yield item
        finally:
            self.closed += 1

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def types(self) -> list[str]:
        return [f["type"] for f in self.frames]

    def of(self, kind: str) -> list[dict]:
        return [f for f in self.frames if f["type"] == kind]


def text(*parts: str) -> list[TextDelta]:
    return [TextDelta(text=p) for p in parts]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def make_engine(store, clock, scripts, **kwargs):
    # TASK 48 PART B. **THE ROUTE IS OFF IN THIS HELPER, ON PURPOSE.** Same-
    # speaker voice collisions inside the merge window now MERGE into one turn
    # (`brain/turn/turn_route.py`) instead of queueing; these golden sequences
    # predate that ruling and hold the depth-1 QUEUE, which is still the path
    # every collision outside the window, every vetoed one and every
    # non-continuation takes. `merge_window_s=0.0` is "no final is ever a
    # continuation", which is the pre-task admission path byte for byte. The
    # route's own sequence is `tests/rules/test_turn_route.py`, including
    # results 48 Part C.0's replay of the run of eight.
    kwargs.setdefault("merge_window_s", 0.0)
    """RRRobot's `_engine(scripts)`: engine, store, sink, gateway."""
    gateway = ScriptedGateway(scripts)
    sink = Sink()
    kwargs.setdefault("silence", SilenceHold)
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink, clock=clock, **kwargs)
    return engine, sink, gateway


async def settle(engine: RunEngine) -> None:
    """`drain` plus the fire-and-forget work: some of these tests spend real
    time (the recall deadline), and `drain` is only loop yields."""
    await engine.settle()


def turns_of(store, session_id: str = "reachy") -> list[dict]:
    """RRRobot's `store.message_log(session)`: the user/assistant rows in order."""
    rows = store.query("turns", where={"session_id": session_id}, order="id asc")
    return [r for r in rows if r["role"] in ("user", "assistant")]


# ==========================================================================
# incremental deltas and FINAL
# ==========================================================================


async def test_incremental_deltas_and_final(store, clock):
    """CARRIED from `test_engine.py::test_incremental_deltas_and_final`.

    The ack, then the user turn's content frame, then INCREMENTAL (not
    cumulative) deltas with a monotonic seq, then exactly one terminal; and
    the joined buffer is the persisted assistant row.
    """
    engine, sink, _ = make_engine(
        store, clock, [[*text("[EMOTION:happy] Hel", "lo", " Ryan")]]
    )
    run_id, _ = await engine.submit(
        Turn(text="hi there friend", trigger="voice", client_msg_id="m1")
    )
    await settle(engine)

    kinds = sink.types()
    assert kinds[0] == "user_message_ack"
    um = sink.of("user_message")
    assert len(um) == 1 and um[0]["text"] == "hi there friend" and um[0]["run_id"] == run_id
    deltas = sink.of("assistant_delta")
    assert [d["text"] for d in deltas] == ["[EMOTION:happy] Hel", "lo", " Ryan"]
    assert [d["seq"] for d in deltas] == [0, 1, 2]
    assert sink.frames[-1] == {
        "type": "run_state",
        "run_id": run_id,
        "state": "final",
        "reason": "",
    }
    log = turns_of(store)
    assert [t["role"] for t in log] == ["user", "assistant"]
    assert log[1]["text"] == "[EMOTION:happy] Hello Ryan"


async def test_accept_binding_vote_persists_and_junk_votes_are_ignored(store, clock):
    """CARRIED from `test_engine.py::test_accept_binding_vote_persists_and_renders`.

    RRRobot: `accept_binding_vote` persists additively and junk votes are
    ignored, never raised. Adapted to `RunEngine.bind_speaker` and the
    `speaker_bindings` keyed table (`docs/contracts/store.md`), which is where
    the same state lives now; the render-join half is re-derived as the row
    itself, because nothing joins bindings onto `turns` yet (see
    `test_store_session.py`).
    """
    # Task 34 Part C.2: the row is keyed `<speaker_epoch>:<turn_seq>:<speaker_N>`,
    # because the diarizer's id cannot be relied on across an utterance
    # boundary. A vote with no epoch and no turn to take one from is a FOURTH
    # kind of junk vote and is ignored the same way, and so is a vote whose
    # utterance this store has never seen.
    epoch = "f3484d44"
    engine, _sink, _ = make_engine(store, clock, [[]])
    store.append("turns",
                 {"session_id": "reachy", "turn_seq": 1, "role": "user",
                  "text": "hello", "speaker": "speaker_0",
                  "speaker_epoch": epoch, "source": "voice"}, writer="test")
    engine.bind_speaker("reachy", "speaker_0", "Ryan", confidence=0.8,
                        speaker_epoch=epoch)
    assert store.get("speaker_bindings", f"{epoch}:1:speaker_0")["name"] == "Ryan"

    engine.bind_speaker("reachy", "", "Ryan", speaker_epoch=epoch)  # no speaker
    engine.bind_speaker("reachy", "speaker_0", "", speaker_epoch=epoch)  # no label
    engine.bind_speaker("reachy", "speaker_9", "Sam")  # no epoch, no turn
    assert store.get("speaker_bindings", f"{epoch}:1:speaker_0")["name"] == "Ryan"
    assert store.get("speaker_bindings", "speaker_0") is None
    assert store.get("speaker_bindings", f"{epoch}:speaker_0") is None
    assert [r["key"] for r in store.query("speaker_bindings")] == [
        f"{epoch}:1:speaker_0"], "one vote, one row, and the junk wrote nothing"


async def test_voice_tool_use_streams_preamble_then_followup(store, clock):
    """CARRIED from `test_engine.py::test_voice_tool_use_streams_preamble_then_followup`.

    REGRESSION (2026-06-14): a direct turn that uses a tool must STREAM the
    preamble (before the chip) and the followup (after), not queue the whole
    turn to the end. A plain-prose preamble is held only until the tool_call
    flushes it (`docs/rules/brain-core.md` section 4, "Tool call flushes the
    head", verbatim).
    """
    engine, sink, _ = make_engine(
        store,
        clock,
        [
            [
                TextDelta(text="Hold on, let me look that up."),
                ToolCallDelta(id="t1", name="web_search", arguments_json='{"q": "weather"}'),
                TextDelta(text=" Here's what I found: 29 today."),
            ]
        ],
    )
    await engine.submit(Turn(text="what's the weather", trigger="voice"))
    await settle(engine)

    seq = [t for t in sink.types() if t in ("assistant_delta", "tool_call")]
    assert seq == ["assistant_delta", "tool_call", "assistant_delta"], seq
    assert [d["text"] for d in sink.of("assistant_delta")] == [
        "Hold on, let me look that up.",
        " Here's what I found: 29 today.",
    ]
    assert (
        turns_of(store)[1]["text"]
        == "Hold on, let me look that up. Here's what I found: 29 today."
    )


# ==========================================================================
# task 43 part B.1: the arrival wake, and its ORDER
# ==========================================================================


async def test_an_arrival_wakes_the_body_before_the_greeting_speaks(store, clock):
    """TASK 43 PART B.1, the ordering half, end to end through the engine.

    `RRRobot/brain/reachyd/app.py:594-599` woke the scalar and broadcast the
    frame BEFORE handing the wake to the turn engine -- "A person appeared:
    EARLY rest reset so the awake frame precedes the greet's speech". On this
    side the gate stack appends the frame to the decision and
    `RunEngine.submit` emits every `decision.frames` entry before the run is
    started, so the same ordering falls out of the same place; this test is
    what pins it, because nothing else asserts that the frame the body needs
    to open its eyes reaches the socket ahead of the first spoken clause.
    """
    gates = GateStack(
        config=GateConfig(presence_mode=MODE_OFF, rest_mode=MODE_ENFORCE,
                          floor_mode=MODE_OFF,
                          #: TASK 228: pinned off -- this arm is about the frame order.
                          addressing_mode=MODE_OFF),
        store=store,
        clock=clock,
    )
    gates.rest.tick(clock.now())
    gates.rest.w = 0.05
    gates.rest._recompute(clock.now())
    assert gates.rest.resting, "the robot is asleep when the person walks in"

    engine, sink, _ = make_engine(
        store, clock, [[*text("Oh, hello", " there")]], gate=gates
    )
    await engine.submit(Turn(text="someone arrived", trigger="presence"))
    await settle(engine)

    types = sink.types()
    awake = [
        i for i, f in enumerate(sink.frames)
        if f["type"] == "rest" and f.get("event") == "wake"
    ]
    assert awake, "the arrival produced no awake frame at all"
    assert "assistant_delta" in types, "the greeting has to have spoken"
    assert awake[0] < types.index("assistant_delta"), (
        "the awake frame must precede the greeting's first clause"
    )
    assert sink.frames[awake[0]]["resting"] is False


# ==========================================================================
# structural silence (the STAY_SILENT sentinel), no deltas
# ==========================================================================


async def test_whole_turn_sentinel_is_silent_no_deltas(store, clock):
    """CARRIED from `test_engine.py::test_whole_turn_sentinel_is_silent_no_deltas`.

    Zero deltas, terminal `silent`, and the persisted assistant row is empty.
    RRRobot also asserted `meta.was_silent`; the new `turns` row has no `meta`
    column (`docs/contracts/store.md`), and the empty text plus the `silent`
    terminal carry the same fact, so that half is re-derived onto `runs.state`.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("STAY_", "SILENT")]])
    run_id, _ = await engine.submit(Turn(text="quietly observe the room", trigger="presence"))
    await settle(engine)

    assert sink.of("assistant_delta") == []  # ZERO deltas
    assert sink.frames[-1]["state"] == "silent"
    assert turns_of(store)[1]["text"] == ""  # persisted empty
    assert store.query("runs", where={"run_id": run_id}, order="id asc")[-1]["state"] == "SILENT"


async def test_tag_prefixed_sentinel_still_silent(store, clock):
    """CARRIED from `test_engine.py::test_tag_prefixed_sentinel_still_silent`.

    Leading action tag then STAY_SILENT, split across fragments -> still
    whole-turn silent.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("[EMOTION:calm] ", "STAY_SILENT")]])
    await engine.submit(Turn(text="just keep an eye out", trigger="proactive"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "silent"
    assert sink.of("assistant_delta") == []


async def test_tag_only_turn_is_not_silent(store, clock):
    """CARRIED from `test_engine.py::test_tag_only_turn_is_not_silent`.

    An action tag with no words is NOT silence -- it flushes as a delta and
    goes FINAL.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("[EMOTION:happy]")]])
    await engine.submit(Turn(text="wave hello to ryan now", trigger="voice"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "final"
    assert [d["text"] for d in sink.of("assistant_delta")] == ["[EMOTION:happy]"]


async def test_sentinel_prefix_then_diverges_flushes_all(store, clock):
    """RE-DERIVED from `test_engine.py::test_heartbeat_prefix_then_diverges_flushes_all`.

    Decision: `docs/rules/brain-core.md` section 4, "Sentinel", port note
    "verbatim `STAY_SILENT`; **drop the alias** (plan 6.1 drops it)" -- so
    `HEARTBEAT_OK`, and therefore the original's `"HEART"` prefix, no longer
    classify. The rule under test is the prefix hold and its flush, which is
    unchanged; the fixture moves to the surviving sentinel's prefix.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("STAY", " with me a while")]])
    await engine.submit(Turn(text="say something warm", trigger="voice"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "final"
    deltas = sink.of("assistant_delta")
    assert "".join(d["text"] for d in deltas) == "STAY with me a while"
    assert deltas[0]["seq"] == 0


async def test_the_legacy_heartbeat_alias_is_no_longer_a_sentinel(store, clock):
    """RE-DERIVED from `test_engine.py::test_legacy_heartbeat_alias_still_silent`.

    Decision: `docs/rules/brain-core.md` section 4, "Sentinel" row, port note
    "drop the alias (plan 6.1 drops it)" -- `brain/turn/gates.py:216-217`
    declares `SENTINELS = ("STAY_SILENT",)` and nothing else. The original
    asserted `HEARTBEAT_OK` was swallowed; the decision inverts it, so the
    assertion is inverted with it rather than deleted.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("HEARTBEAT", "_OK")]])
    await engine.submit(Turn(text="quietly observe the room", trigger="presence"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "final"
    assert "".join(d["text"] for d in sink.of("assistant_delta")) == "HEARTBEAT_OK"
    assert turns_of(store)[1]["text"] == "HEARTBEAT_OK"


async def test_head_hold_flushed_on_error(store, clock):
    """CARRIED from `test_backpressure.py::test_head_hold_flushed_on_error`.

    M1: a withheld head-hold is flushed, not lost, when the turn ERRORs
    mid-classification (`docs/rules/brain-core.md` section 4, "Unflushed head
    at terminal", verbatim). The RRRobot fixture withheld `"HEART"`; with the
    alias dropped it withholds the surviving sentinel's prefix instead.
    """

    class HeadThenError(ScriptedGateway):
        async def _run(self, script):
            self.calls += 1
            yield TextDelta(text="STAY")
            raise RuntimeError("boom")

    gateway = HeadThenError([[]])
    sink = Sink()
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, clock=clock, silence=SilenceHold
    )
    # BRIEF 534: a WEB turn. His VOICE turn that errors with nothing released
    # (a held head is not released) is retried and then answered with
    # `LOST_LINE`, which replaces the unheard head; M1 holds for every other run.
    run_id, _ = await engine.submit(
        Turn(text="say something heartfelt", trigger="web", via="web"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "error"
    assert [d["text"] for d in sink.of("assistant_delta")] == ["STAY"]
    log = turns_of(store)
    assert log[-1]["role"] == "assistant" and log[-1]["text"] == "STAY"
    assert store.query("runs", where={"run_id": run_id}, order="id asc")[-1]["state"] == "ERROR"


# ==========================================================================
# single-flight, the depth-1 queue, coalesce, preempt, the age cap
# ==========================================================================


async def test_single_flight_proactive_collision_is_busy(store, clock):
    """CARRIED from `test_engine.py::test_single_flight_proactive_collision_is_busy`.

    A proactive (priority 20) wake colliding with an active voice run is
    dropped as busy (`docs/rules/brain-core.md` section 1, "BUSY", verbatim).
    """
    engine, sink, gateway = make_engine(store, clock, [[*text("thinking")]])
    gateway.gate = asyncio.Event()
    run_id, _ = await engine.submit(Turn(text="first real user message", trigger="voice"))
    await asyncio.sleep(0)

    run2, admission = await engine.submit(Turn(text="proactive nudge", trigger="proactive"))
    assert admission is Admission.BUSY and run2 is None

    gateway.gate.set()
    await settle(engine)
    assert sink.frames[-1] == {
        "type": "run_state",
        "run_id": run_id,
        "state": "final",
        "reason": "",
    }


async def test_two_user_turns_queue_then_run(store, clock):
    """CARRIED from `test_engine.py::test_two_user_turns_queue_then_run`.

    Two real user turns -> a depth-1 QUEUE, then the queued turn promotes and
    runs (`docs/rules/brain-core.md` section 1, "Depth-1 queue", verbatim).
    """
    engine, _sink, gateway = make_engine(
        store, clock, [[*text("answer one")], [*text("answer two")]]
    )
    gateway.gate = asyncio.Event()
    await engine.submit(Turn(text="the first question here", trigger="voice"))
    await asyncio.sleep(0)
    _run2, admission = await engine.submit(Turn(text="the second question here", trigger="web"))
    assert admission is Admission.QUEUED

    gateway.gate.set()
    await settle(engine)

    texts = [t["text"] for t in turns_of(store)]
    assert "the first question here" in texts and "the second question here" in texts
    assert "answer one" in texts and "answer two" in texts


async def test_third_user_turn_coalesces(store, clock):
    """CARRIED from `test_engine.py::test_third_user_turn_coalesces`.

    A third turn merges into the waiting queued turn, joined with `" / "`
    (`docs/rules/brain-core.md` section 1, "Coalesce", verbatim).
    """
    engine, _sink, gateway = make_engine(store, clock, [[*text("ok")]])
    gateway.gate = asyncio.Event()
    await engine.submit(Turn(text="active question one", trigger="voice"))
    await asyncio.sleep(0)
    run2, _ = await engine.submit(Turn(text="queued question two", trigger="voice"))
    run3, admission = await engine.submit(Turn(text="and also three", trigger="voice"))

    assert admission is Admission.COALESCED
    assert run3 == run2  # merged into the same queued run
    queued = engine._sessions["reachy"].queued
    assert " / " in queued.text and "three" in queued.text

    gateway.gate.set()
    await settle(engine)


async def test_abort_is_authoritative_no_post_abort_deltas(store, clock):
    """CARRIED from `test_engine.py::test_abort_is_authoritative_no_post_abort_deltas`.

    No `assistant_delta` leaks after the abort acks, the terminal is
    `aborted`, and the active slot is freed (`docs/rules/brain-core.md`
    section 1, "Generation guard at the single emit chokepoint", verbatim).
    """
    engine, sink, gateway = make_engine(
        store, clock, [[*text("I am about to ", "keep talking forever")]]
    )
    gateway.gate = asyncio.Event()  # nothing streams until released
    run_id, _ = await engine.submit(Turn(text="tell me a long story please", trigger="voice"))
    await asyncio.sleep(0)

    await engine.abort("reachy", run_id, reason="user")
    gateway.gate.set()
    await settle(engine)

    assert sink.of("assistant_delta") == []  # authoritative: none leaked
    assert sink.frames[-1]["state"] == "aborted"
    assert engine._sessions["reachy"].active is None  # slot freed


async def test_real_user_turn_preempts_lower_priority_run(store, clock):
    """CARRIED from `test_engine.py::test_real_user_turn_preempts_lower_priority_run`."""
    engine, _sink, gateway = make_engine(
        store, clock, [[*text("proactive musing")], [*text("real answer")]]
    )
    gateway.gate = asyncio.Event()
    run1, _ = await engine.submit(Turn(text="a proactive thought to share", trigger="proactive"))
    await asyncio.sleep(0)
    _run2, admission = await engine.submit(Turn(text="hey reachy a real question", trigger="voice"))
    assert admission is Admission.PREEMPT

    gateway.gate.set()
    await settle(engine)
    rows = store.query("runs", where={"run_id": run1}, order="id asc")
    assert rows[-1]["state"] == "ABORTED"  # the proactive run was preempted


async def test_queue_age_cap_drops_stale_turn(store, clock):
    """CARRIED from `test_engine.py::test_queue_age_cap_drops_stale_turn`.

    A long-stale queued turn is dropped with a terminal `aborted` frame whose
    reason is `queue-age-cap`, and never starts a model turn
    (`docs/rules/brain-core.md` section 1, "Age-cap drop is a terminal frame",
    verbatim).
    """
    engine, sink, gateway = make_engine(store, clock, [[*text("done")]])
    gateway.gate = asyncio.Event()
    await engine.submit(Turn(text="the active long question", trigger="voice"))
    await asyncio.sleep(0)
    stale, admission = await engine.submit(Turn(text="a queued question to go stale",
                                                trigger="voice"))
    assert admission is Admission.QUEUED

    # age the queued turn past the cap
    clock.advance(QUEUE_AGE_CAP_S + 5)
    fresh, admission2 = await engine.submit(Turn(text="a newer question", trigger="voice"))
    assert admission2 is Admission.QUEUED and fresh != stale

    gateway.gate.set()
    await settle(engine)

    dropped = [f for f in sink.of("run_state") if f["run_id"] == stale]
    assert dropped and dropped[-1]["reason"] == "queue-age-cap"
    assert gateway.calls == 2, "the stale turn never reached the gateway"


async def test_drive_crash_finalizes_error_and_frees_slot(store, clock):
    """CARRIED from `test_review_fixes2.py::test_drive_crash_finalizes_error_and_frees_slot`.

    S1: a crash inside the drive would otherwise be swallowed by the
    fire-and-forget task and permanently wedge the active slot
    (`docs/rules/brain-core.md` section 1, "Drive-crash guard", verbatim).
    """

    class Boom(ScriptedGateway):
        def stream_turn(self, request):
            raise RuntimeError("drive exploded before the stream")

    gateway = Boom([[]])
    sink = Sink()
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink, clock=clock)
    # BRIEF 534: a WEB turn. His VOICE turn whose stream crashes before any
    # audio is retried and then answered with `LOST_LINE` (FINAL, slot freed).
    run_id, _ = await engine.submit(Turn(text="hello", trigger="web", via="web"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "error"
    assert sink.frames[-1]["run_id"] == run_id
    assert engine._sessions["reachy"].active is None  # slot freed, not wedged
    # and the engine still serves the next turn
    engine.gateway = ScriptedGateway([[*text("still here")]])
    await engine.submit(Turn(text="again", trigger="voice"))
    await settle(engine)
    assert sink.frames[-1]["state"] == "final"


# ==========================================================================
# per-turn recall
# ==========================================================================


class RecallAssembler:
    """The test seam RRRobot's `FakeContext` was: the recall block, verbatim,
    in front of the user's words, so the assertion can be made on what the
    gateway was sent."""

    def build(self, user_text, *, recall="", **kwargs):
        class Built:
            messages = [{"role": "user", "content": f"{recall}\n{user_text}"}]
            prefix_tokens = 0
            tail_tokens = 0

        return Built()


def seed_turn(store, text_, *, session_id="reachy", speaker="ryan", source="voice"):
    return store.append(
        "turns",
        {
            "session_id": session_id,
            "turn_seq": 1,
            "role": "user",
            "text": text_,
            "speaker": speaker,
            "source": source,
        },
        writer="test",
    )


async def test_recall_block_lands_in_the_messages_behind_the_untrusted_guard(store, clock):
    """RE-DERIVED from `test_engine.py::test_recall_block_from_daemon_lands_in_messages`.

    Decision: `docs/rules/brain-core.md` section 8, "Recall: legs", port note
    "re-derive on sqlite-vec + FTS5 (plan)" -- the warm `qmd` daemon, its
    `hybrid`/`lex` knob and its markdown corpus are gone, and
    `REWRITE-PLAN.md:496` names one in-process recall call. What is carried is
    the assertion: the hit's text reaches the turn's messages, fenced by the
    UNTRUSTED guard (section 8, "Recall block caps ... anti-injection",
    verbatim). The hook is the real one, `brain.context.recall.recall_for_turn`,
    over the real store's `turns_fts` leg.
    """
    seed_turn(store, "Ryan sorts records alphabetically by artist")
    gateway = ScriptedGateway([[*text("ok")]])
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        assembler=RecallAssembler(),
        recall=recall_for_turn,
    )
    await engine.submit(
        Turn(text="thinking about rearranging all the records", trigger="voice")
    )
    await settle(engine)

    joined = str(gateway.requests[0].messages)
    assert "Ryan sorts records alphabetically" in joined
    assert BLOCK_GUARD in joined  # the guard fence wraps every hit
    # RRRobot spelled the fence "UNTRUSTED"; `brain/context/recall.py:141-144`
    # rewrote the wording, so the assertion is on the constant, not the word.


async def test_recall_skipped_for_short_utterances(store, clock):
    """CARRIED from `test_engine.py::test_recall_skipped_for_short_utterances`.

    `docs/rules/brain-core.md` section 8, "Recall: trigger": text >= 24 chars,
    or no search at all. The constant is a re-derive in the rules table and
    `brain/context/recall.py`'s `MIN_QUERY_CHARS` is what it settled on, so the
    assertion is on the rule, not the number.
    """
    seed_turn(store, "never surface this line at all")
    gateway = ScriptedGateway([[*text("ok")]])
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        assembler=RecallAssembler(),
        recall=recall_for_turn,
    )
    await engine.submit(Turn(text="Hey, Reachy.", trigger="voice"))
    await settle(engine)

    assert len("Hey, Reachy.") < MIN_QUERY_CHARS
    assert "never surface this line" not in str(gateway.requests[0].messages)


async def test_recall_past_deadline_ships_turn_without_block(store, clock):
    """CARRIED from `test_engine.py::test_recall_past_deadline_ships_turn_without_block`.

    `docs/rules/brain-core.md` section 11, "Past-deadline behaviour": the turn
    ships recall-less rather than waiting. The deadline lives in the hook now
    rather than the engine's `wait_for`, so the slow leg is the embed and the
    remaining budget is what the legs are cut against.
    """
    seed_turn(store, "the late block that must not ride this turn")

    class SlowEmbed:
        def __init__(self) -> None:
            self.calls = 0

        async def embed(self, texts, **kwargs):
            self.calls += 1
            await asyncio.sleep(0.2)
            return [[0.0] * 384]

    embedder = SlowEmbed()

    class Gateway(ScriptedGateway):
        async def embed(self, texts, **kwargs):
            return await embedder.embed(texts, **kwargs)

    gateway = Gateway([[*text("ok")]])
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        assembler=RecallAssembler(),
        recall=recall_for_turn,
        recall_deadline_s=0.05,
    )
    await engine.submit(Turn(text="a sufficiently long utterance for recall", trigger="voice"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "final"  # the turn shipped anyway
    assert "the late block that must not ride" not in str(gateway.requests[0].messages)
    assert embedder.calls == 1


async def test_recall_error_fails_soft(store, clock):
    """CARRIED from `test_engine.py::test_recall_daemon_error_fails_soft`.

    `docs/rules/brain-core.md` section 11, "Recall is garnish": never raises;
    failure -> empty block. Verbatim. The hook itself is the thing that blew
    up in RRRobot, so the hook is what raises here.
    """

    async def boom(store_, text_, deadline_s=None, **kwargs):
        raise RuntimeError("recall backend dead")

    gateway = ScriptedGateway([[*text("ok")]])
    sink = Sink()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        assembler=RecallAssembler(),
        recall=boom,
    )
    await engine.submit(Turn(text="a sufficiently long utterance for recall", trigger="voice"))
    await settle(engine)

    assert sink.frames[-1]["state"] == "final"
    assert BLOCK_GUARD not in str(gateway.requests[0].messages)


async def test_the_terminal_run_state_is_the_only_one_per_run(store, clock):
    """CARRIED (invariant, from `test_engine.py`'s shared assertion shape).

    `docs/rules/brain-core.md` section 1, "One terminal frame per run":
    `_finalize` is idempotent, so exactly one `run_state` frame per run.
    """
    engine, sink, _ = make_engine(store, clock, [[*text("hi")]])
    run_id, _ = await engine.submit(Turn(text="hello", trigger="voice"))
    await settle(engine)
    assert len(sink.of("run_state")) == 1
    assert sink.of("run_state")[0]["run_id"] == run_id
    assert RunState(sink.of("run_state")[0]["state"]).terminal
