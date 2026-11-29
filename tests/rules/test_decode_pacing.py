"""Task 10 Part D: decode paced to speech, against `brain/turn/pacing.py`.

The brief: "Implement behind a knob, `turn.decode_pacing`, default off ...
the brain requests the reply in bursts. Each burst is one streaming request
with `max_tokens` sized to about one sentence ... that stops at a sentence
boundary ...; the next burst is issued as a continuation on the same prefix
plus the text so far (cached by Tier A) when the unspoken text buffer falls
under a threshold ... The turn's frames to the Pi are unchanged; the Pi sees
the same deltas, later."

**One exception, and section 9b is where it is tested.** The arrival greeting's
bound (`docs/results/arrival-greeting-read-aloud-20261010.md`) CUTS a bounded
turn's continuation, so on that one path the Pi does NOT see the same text: it
sees less of it, and in sentence-sized deltas rather than wire-sized ones. The
brief's sentence above still holds for every other turn, which is what the
unbounded arms of 9b pin.

Everything here runs offline and in microseconds: the gateway is a script
that answers one burst per request, the store is a real SQLite file, the
speaker is a `SpeechProgress` the test moves by hand, and time is
`ManualClock`, so the buffer gate is crossed deliberately rather than waited
out. The live half -- that `continue_final_message` really does continue the
message and really does hit Tier A's prefix cache -- is
`bench/10/partD/00-continuation-probe.txt`, because no double can prove that.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib

import pytest
from brain.context.emotion_tags import spoken_len, strip_tags
from brain.gateway import TextDelta, TierUnavailable, UsageDelta
from brain.gateway_voice.tts import (
    FIRST_CUT_MAX_CHARS,
    FIRST_CUT_MIN_CHARS,
    ClauseCutter,
)
from brain.store import Store
from brain.turn import (
    Admission,
    ManualClock,
    PacingConfig,
    RunEngine,
    SpeechProgress,
    SpeechProgressRegistry,
    Turn,
    cut_at_first_clause,
    cut_at_sentence_end,
)
from brain.turn.engine import PACING_POLL_S
from brain.turn.pacing import (
    DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED,
    DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL,
    DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR,
    DEFAULT_GREETING_BOUND_FLOOR_CHARS,
    DEFAULT_GREETING_BOUND_K,
)
from brain.turn.rows import COMMIT_TO_SUBMIT_EVENT, TURN_REQUEST_EVENT
from brain.turn.turn_route import MERGE_WINDOW_S
from brain.turn.turns import Run

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: Not a module-level mark: this file has synchronous unit tests over
#: `pacing.py` beside the engine's async ones, and `asyncio_mode = "strict"`
#: warns on every sync test a blanket mark touches.
asyncio_test = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles
# --------------------------------------------------------------------------


class BurstGateway:
    """A Tier A that answers request k with burst k of a scripted reply.

    `bursts` is a list of `(text, completion_tokens)`. `completion_tokens` is
    what tells the engine whether the model stopped or ran out of room: a
    burst that returns fewer tokens than it was allowed is `finish_reason:
    stop`, which is the signal the gateway's delta types do not carry.
    Requests past the end of the script hang, so a test that over-runs its
    script deadlocks visibly instead of passing by accident.
    """

    def __init__(self, bursts, *, prompt=100, cached=0, chunk=6) -> None:
        self.bursts = list(bursts)
        self.prompt = prompt
        self.cached = cached
        self.chunk = chunk
        self.requests: list[object] = []
        self.opened = 0
        self.closed = 0
        self.started: list[asyncio.Event] = [asyncio.Event() for _ in self.bursts]
        #: What each request actually got down the wire, and whether the
        #: generator reached the end of its script. `first_clause_hold` aborts
        #: request 1 at the clause boundary, and "the engine stopped early"
        #: is only assertable from the producer's side: a consumer that broke
        #: out of the `async for` sees the same text either way.
        self.sent: list[str] = ["" for _ in self.bursts]
        self.completed: list[bool] = [False for _ in self.bursts]

    def stream_turn(self, req):
        index = len(self.requests)
        self.requests.append(req)
        return self._run(index)

    async def _run(self, index):
        self.opened += 1
        try:
            if index >= len(self.bursts):
                await asyncio.Event().wait()
            self.started[index].set()
            text, tokens = self.bursts[index]
            if text is None:  # a burst that parks forever, for the abort test
                await asyncio.Event().wait()
            for start in range(0, len(text), self.chunk):
                piece = text[start : start + self.chunk]
                self.sent[index] += piece
                yield TextDelta(text=piece)
            # Past the last text chunk: this request decoded everything it was
            # asked for. An aborted one never reaches here, and so never
            # delivers the usage block below either -- which is exactly what
            # the real stream does when the client disconnects.
            self.completed[index] = True
            yield UsageDelta(
                prompt_tokens=self.prompt + index,
                cached_tokens=self.cached + index,
                completion_tokens=tokens,
            )
        finally:
            self.closed += 1

    # -- what the assertions read ----------------------------------------

    def prefixes(self) -> list[str | None]:
        """The assistant continuation each request carried, in order."""
        out: list[str | None] = []
        for req in self.requests:
            last = req.messages[-1]
            out.append(last["content"] if last["role"] == "assistant" else None)
        return out


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def types(self) -> list[str]:
        return [f["type"] for _, f in self.frames]

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]

    def reply(self) -> str:
        return "".join(f["text"] for f in self.of("assistant_delta"))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def paced(**kwargs) -> PacingConfig:
    return PacingConfig(mode="paced", **kwargs)


def make_engine(store, gateway, clock, *, progress=None, session="reachy", **kwargs):
    """An engine with one session's `SpeechProgress` attached, or none."""
    sink = Sink()
    registry = SpeechProgressRegistry()
    if progress is not None:
        registry.attach(session, progress)
    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        speech_progress=registry.get,
        **kwargs,
    )
    return engine, sink


async def settle(engine: RunEngine) -> None:
    await engine.drain()


def _pacing_rows(store) -> list[dict]:
    """`engine.py:_record_pacing`'s rows, oldest first."""
    return [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == "decode_pacing"
    ]


# --------------------------------------------------------------------------
# 1. the burst boundary: cut at the last sentence end, carry the remainder
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "head", "tail"),
    [
        ("Hello there. And then", "Hello there. ", "And then"),
        ("Hi. Ok. Tail", "Hi. Ok. ", "Tail"),
        ("no boundary at all", "", "no boundary at all"),
        # The TTS adapter's rule, imported not restated: a mark only counts
        # when whitespace follows, so a decimal is not a sentence end.
        ("Pi is 3.14 exactly. Yes", "Pi is 3.14 exactly. ", "Yes"),
        # A mark at the very end of a burst is NOT a boundary: the burst may
        # have stopped inside "..." or "3." and the next burst finishes it.
        ("Done.", "", "Done."),
        ("A! B? C", "A! B? ", "C"),
        ("", "", ""),
    ],
)
def test_cut_at_sentence_end_is_the_tts_boundary_rule(text, head, tail):
    assert cut_at_sentence_end(text) == (head, tail)
    assert head + tail == text, "head + tail must reconstruct the burst exactly"


@asyncio_test
async def test_three_bursts_lose_and_duplicate_nothing(store, clock):
    """The brief: "carry the remainder into the next burst's prefix text so
    nothing is lost or duplicated"."""
    reply = ["I can do that. Give me a", " moment to look. Here is the", " answer."]
    gateway = BurstGateway([(reply[0], 8), (reply[1], 8), (reply[2], 3)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=paced(burst_tokens=8)
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    whole = "".join(reply)
    assert sink.reply() == whole, "the Pi sees the same text, byte for byte"
    assert gateway.opened == 3
    # Burst k+1 continues exactly what has been emitted so far -- the whole
    # sentences plus the partial one after the last boundary.
    assert gateway.prefixes() == [None, reply[0], reply[0] + reply[1]]
    assert [r.continue_final_message for r in gateway.requests] == [False, True, True]
    assert [r.max_tokens for r in gateway.requests] == [8, 8, 8]
    # And the join of the continuations plus the last burst is the reply once.
    assert gateway.prefixes()[-1] + reply[2] == whole
    assert sink.types()[-1] == "run_state"
    assert sink.of("run_state") == [
        {"type": "run_state", "run_id": sink.of("run_state")[0]["run_id"],
         "state": "final", "reason": ""}
    ]


@asyncio_test
async def test_the_run_frames_are_one_ack_deltas_and_one_terminal(store, clock):
    """`docs/rules/brain-core.md` section 1: a burst is not a run."""
    gateway = BurstGateway([("One. ", 8), ("Two. ", 8), ("Three.", 2)])
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=SpeechProgress(),
        pacing=paced(burst_tokens=8),
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert sink.types().count("user_message_ack") == 1
    assert sink.types().count("run_state") == 1
    assert all(f.get("run_id") in (run_id, None) for _, f in sink.frames)
    seqs = [f["seq"] for f in sink.of("assistant_delta")]
    assert seqs == list(range(len(seqs))), "one delta sequence across the bursts"
    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert [r["state"] for r in rows] == ["PENDING", "STREAMING", "FINAL"]


# --------------------------------------------------------------------------
# 2. the buffer gate
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_next_burst_waits_for_the_unspoken_buffer(store, clock):
    """"...when the unspoken text buffer falls under a threshold (a knob,
    default 6 s of speech at the measured 15 chars/s)"."""
    gateway = BurstGateway([("First. ", 8), ("Second. ", 8), ("Third.", 2)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=progress,
        pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0),
    )
    # 150 characters emitted, none spoken: 10 s of speech owed.
    progress.note_emitted(150)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1, "burst 2 is held: 10.0 s unspoken is over the 6 s buffer"

    # Time alone does not release it; the speaker has to actually play.
    clock.advance(30.0)
    await settle(engine)
    assert gateway.opened == 1, "the gate is the buffer, not a timer"

    # 90 characters of audio sent leaves 60 chars = 4.0 s, under the buffer.
    progress.note_spoken(90)
    clock.advance(5.0)
    await settle(engine)
    assert gateway.opened >= 2, "burst 2 goes out once the buffer has drained"

    # Let the rest run.
    progress.note_spoken(60)
    for _ in range(4):
        clock.advance(5.0)
        await settle(engine)
    assert gateway.opened == 3
    assert sink.reply() == "First. Second. Third."
    assert sink.types().count("run_state") == 1


@asyncio_test
async def test_the_watchdog_counts_burst_boundaries(store, clock):
    """The 120 s inactivity timer must not fire while the reply is waiting on
    the speaker: a burst boundary and every nap are provider events."""
    gateway = BurstGateway([("First. ", 8), ("Second.", 2)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=progress,
        pacing=paced(burst_tokens=8, buffer_s=6.0),
        stall_timeout_s=120.0,
    )
    progress.note_emitted(1500)  # 100 s of speech owed
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    for _ in range(60):  # 300 s of held decode, well past the 120 s watchdog
        clock.advance(5.0)
        await settle(engine)
    assert sink.of("run_state") == [], "a paced wait is not a stall"

    progress.note_spoken(1500)
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 2
    assert [f["state"] for f in sink.of("run_state")] == ["final"]


@asyncio_test
async def test_a_hook_attached_mid_run_is_honoured_from_the_next_burst(store, clock):
    """The deployed topology's timing: the socket that speaks the reply
    attaches *after* the run has started.

    The Pi opens one socket per reply (contract 2.3) and sends its driven
    `tts` when the reply begins, so the `SpeechProgress` the run should pace
    on is not the one the run started with. The engine therefore resolves the
    hook at every burst boundary -- and inside the wait, so a wait that
    outlived its speaker ends rather than holding the reply against speech
    nobody is going to produce -- instead of once at the start.

    (A run that starts with *no* hook at all is a different case and stays
    continuous: `test_paced_degrades_to_continuous_without_a_progress_hook`.
    The gateway attaches the session's hook when a socket that will speak
    opens, not when it speaks, which is what makes that distinction hold.)
    """
    gateway = BurstGateway([("First. ", 8), ("Second. ", 8), ("Third.", 2)])
    registry = SpeechProgressRegistry()
    opening = SpeechProgress()
    opening.note_emitted(150)  # 10 s of speech owed: burst 2 is held
    registry.attach("reachy", opening)
    sink = Sink()
    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        speech_progress=registry.get,
        pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0),
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1, "the run is holding on the hook it started with"

    # The reply's own speaker attaches now, one burst in, and replaces it.
    speaker = SpeechProgress()
    speaker.note_emitted(150)
    registry.attach("reachy", speaker)
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 2, "the wait ends on the hook it was waiting on going"
    assert speaker.spoken_chars == 0
    clock.advance(30.0)
    await settle(engine)
    assert gateway.opened == 2, "and burst 3 is now held by the new hook's buffer"

    speaker.note_spoken(150)
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 3
    assert sink.reply() == "First. Second. Third."
    assert sink.types().count("run_state") == 1
    row = _pacing_rows(store)[-1]
    assert row["bursts"] == 3, "a paced run is more than one burst; that is the check"


@asyncio_test
async def test_a_second_turn_paces_on_the_hook_the_first_one_left(store, clock):
    """Socket churn between turns must not cost the next turn its pacing.

    In service every reply gets its own TTS socket, so the speaker of turn 1
    is gone before turn 2 is submitted. The hook is the *session's*
    (`gateway_voice/driven.py` holds it for as long as any voice socket is
    open), so turn 2 finds it exactly where turn 1 left it -- and is paced
    with no harness socket anywhere on the session.
    """
    gateway = BurstGateway([("One. ", 8), ("Two.", 2), ("Three. ", 8), ("Four.", 2)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=progress,
        pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0),
    )
    await engine.submit(Turn(text="one", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 2, "turn 1: nothing owed, so nothing waits"

    # Turn 1's speaker hung up; the session's hook did not, and the next
    # reply's speaker is filling it.
    progress.reset()
    progress.note_emitted(150)
    await engine.submit(Turn(text="two", client_msg_id="m2"))
    await settle(engine)
    assert gateway.opened == 3, "turn 2 is paced: its second burst is held"

    progress.note_spoken(150)
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 4
    assert sink.reply() == "One. Two.Three. Four."
    assert [row["bursts"] for row in _pacing_rows(store)] == [2, 2]



# --------------------------------------------------------------------------
# 3. degrading to continuous
# --------------------------------------------------------------------------


@asyncio_test
async def test_paced_degrades_to_continuous_without_a_progress_hook(store, clock):
    """A text-only `/robot` turn has no speaker, so `paced` is `off` for it."""
    gateway = BurstGateway([("The whole reply in one go.", 9)])
    engine, sink = make_engine(  # progress=None: nothing attached
        store, gateway, clock, pacing=paced(burst_tokens=8)
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 1
    assert gateway.prefixes() == [None]
    assert gateway.requests[0].continue_final_message is False
    assert gateway.requests[0].max_tokens == 512, "the reply cap, not the burst size"
    assert sink.reply() == "The whole reply in one go."
    # NO `decode_pacing` ROW ON THIS PATH -- ASSERTED AS THE EXACT SET OF
    # EVENTS, NOT AS A FILTER. The claim is "the continuous path writes
    # nothing of this module's on the shared `source='gateway'` ledger", and
    # a test narrowed to `event == "decode_pacing"` would go on passing while
    # any number of new row types appeared beside it. So every event this
    # path writes is named, and a sixth kind fails here and gets read.
    #
    #   `turn_admitted`  task 48 Part B: every admitted turn writes one (the
    #                    commit time and `n_present` the user turn row has
    #                    nowhere to put).
    #   `turn_request`   task 73 Part A.2: one per request the turn engine
    #                    sends, carrying enough to rebuild that request's
    #                    body exactly. The continuous path sends one request,
    #                    so there is one row -- and it is EXPECTED in a
    #                    pacing test because the record is per REQUEST, not
    #                    per pacing mode.
    #   `commit_to_submit`  brief 667: one per run at its first request, the
    #                    commit to the request leaving, per run and not per
    #                    pacing mode.
    assert {r["json"].get("event")
            for r in store.query("ledger", where={"source": "gateway"})} == {
        "turn_admitted", TURN_REQUEST_EVENT, COMMIT_TO_SUBMIT_EVENT}


@asyncio_test
async def test_a_lookup_that_raises_degrades_to_continuous(store, clock):
    def boom(_session_id):
        raise RuntimeError("registry is broken")

    gateway = BurstGateway([("Still answered.", 4)])
    sink = Sink()
    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        pacing=paced(),
        speech_progress=boom,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1
    assert sink.reply() == "Still answered."


# --------------------------------------------------------------------------
# 4. the knob's default leaves the continuous path alone
# --------------------------------------------------------------------------


def _shape(sink: Sink) -> list[tuple]:
    """Every frame with the run id blanked, so two runs compare equal."""
    return [
        tuple((k, "<run>" if k == "run_id" else v) for k, v in sorted(f.items()))
        for _, f in sink.frames
    ]


@pytest.mark.parametrize(
    "pacing", [None, PacingConfig(mode="off")], ids=["default", "explicit-off"]
)
@asyncio_test
async def test_the_knob_off_is_the_continuous_path_unchanged(store, clock, pacing):
    """An existing engine scenario, run under both settings, frame for frame.

    `tests/rules/test_run_engine.py::test_frame_order_is_ack_then_message_then
    _deltas_then_terminal` is the scenario; the point here is that turning the
    knob's *default* on nothing changes nothing, even with a speaker attached.
    """
    kwargs = {} if pacing is None else {"pacing": pacing}
    gateway = BurstGateway([("a", None), ("b", None)], chunk=1)
    engine, sink = make_engine(
        store, gateway, clock, progress=SpeechProgress(), **kwargs
    )
    await engine.submit(Turn(text="hello there", client_msg_id="m1"))
    await settle(engine)

    assert sink.types() == [
        "user_message_ack",
        "user_message",
        "assistant_delta",
        "run_state",
    ]
    assert gateway.opened == 1, "off is one request"
    assert gateway.requests[0].continue_final_message is False
    assert gateway.requests[0].max_tokens == 512
    # NO `decode_pacing` ROW ON THIS PATH -- ASSERTED AS THE EXACT SET OF
    # EVENTS, NOT AS A FILTER. The claim is "the continuous path writes
    # nothing of this module's on the shared `source='gateway'` ledger", and
    # a test narrowed to `event == "decode_pacing"` would go on passing while
    # any number of new row types appeared beside it. So every event this
    # path writes is named, and a sixth kind fails here and gets read.
    #
    #   `turn_admitted`  task 48 Part B: every admitted turn writes one (the
    #                    commit time and `n_present` the user turn row has
    #                    nowhere to put).
    #   `turn_request`   task 73 Part A.2: one per request the turn engine
    #                    sends, carrying enough to rebuild that request's
    #                    body exactly. The continuous path sends one request,
    #                    so there is one row -- and it is EXPECTED in a
    #                    pacing test because the record is per REQUEST, not
    #                    per pacing mode.
    #   `commit_to_submit`  brief 667: one per run at its first request, the
    #                    commit to the request leaving, per run and not per
    #                    pacing mode.
    assert {r["json"].get("event")
            for r in store.query("ledger", where={"source": "gateway"})} == {
        "turn_admitted", TURN_REQUEST_EVENT, COMMIT_TO_SUBMIT_EVENT}


@asyncio_test
async def test_off_and_paced_without_a_speaker_are_frame_identical(store, clock, tmp_path):
    """The same reply, the same frames, both arms."""
    shapes = []
    for pacing in (PacingConfig(), paced(burst_tokens=8)):
        with Store.open(tmp_path / f"{id(pacing)}.db") as arm_store:
            gateway = BurstGateway([("One two three.", 5)], chunk=4)
            engine, sink = make_engine(arm_store, gateway, ManualClock(1_000.0),
                                       pacing=pacing)
            await engine.submit(Turn(text="hello", client_msg_id="m1"))
            await settle(engine)
            shapes.append(_shape(sink))
    assert shapes[0] == shapes[1]


# --------------------------------------------------------------------------
# 5. abort, and the store record
# --------------------------------------------------------------------------


@asyncio_test
async def test_abort_mid_burst_ends_the_run_once(store, clock):
    """"abort cancels the current burst; one terminal"."""
    gateway = BurstGateway([("First sentence. ", 8), (None, 0)])  # burst 2 parks
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=paced(burst_tokens=8)
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 2, "burst 2 is open and hanging"

    assert await engine.abort("reachy", run_id, reason="user") is True
    await settle(engine)

    assert [f["state"] for f in sink.of("run_state")] == ["aborted"]
    assert sink.of("run_state")[0]["reason"] == "user"
    assert gateway.closed == 2, "the parked burst's stream was closed"
    assert engine.active_run_id("reachy") is None
    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert rows[-1]["state"] == "ABORTED"
    # The bursts that did happen are still on the record.
    ledger = [
        r for r in store.query("ledger", where={"source": "gateway"})
        if r["json"]["event"] == "decode_pacing"
    ]
    assert [r["json"]["bursts"] for r in ledger] == [2]


@asyncio_test
async def test_a_gateway_error_mid_reply_ends_the_run_as_error(store, clock):
    class Failing(BurstGateway):
        async def _run(self, index):
            if index == 0:
                async for item in BurstGateway._run(self, 0):
                    yield item
                return
            raise TierUnavailable("tier a is not answering", tier="a")

    gateway = Failing([("Half a reply. ", 8)])
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=SpeechProgress(),
        pacing=paced(burst_tokens=8),
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert [f["state"] for f in sink.of("run_state")] == ["error"]
    assert sink.reply() == "Half a reply. "
    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert rows[-1]["state"] == "ERROR"


@asyncio_test
async def test_tokens_are_summed_over_bursts_and_the_count_is_in_the_ledger(store, clock):
    """"the runs row must record the SUM of prompt/cached/completion over
    bursts plus the burst count"."""
    gateway = BurstGateway(
        [("One. ", 8), ("Two. ", 8), ("Three.", 3)], prompt=100, cached=10
    )
    engine, _sink = make_engine(
        store,
        gateway,
        clock,
        progress=SpeechProgress(),
        pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0),
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    final = store.query("runs", where={"run_id": run_id}, order="id asc")[-1]
    assert final["prompt_tokens"] == 100 + 101 + 102
    assert final["cached_tokens"] == 10 + 11 + 12
    assert final["completion_tokens"] == 8 + 8 + 3

    rows = [
        r["json"]
        for r in store.query("ledger", where={"source": "gateway"})
        if r["json"]["event"] == "decode_pacing"
    ]
    assert len(rows) == 1
    assert rows[0]["run_id"] == run_id
    assert rows[0]["bursts"] == 3
    assert rows[0]["mode"] == "paced"
    assert rows[0]["burst_tokens"] == 8
    assert rows[0]["buffer_s"] == 6.0
    assert rows[0]["chars_per_s"] == 15.0
    assert rows[0]["completion_tokens"] == 19


@asyncio_test
async def test_the_reply_cap_bounds_the_bursts(store, clock):
    """The knob sizes a burst; `max_tokens` still caps the whole reply."""
    gateway = BurstGateway([("aaaa. ", 8)] * 10)
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=SpeechProgress(),
        pacing=paced(burst_tokens=8),
        max_tokens=20,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 3, "8 + 8 + 4 = the 20-token cap"
    assert [r.max_tokens for r in gateway.requests] == [8, 8, 4]


# --------------------------------------------------------------------------
# 6. SpeechProgress itself
# --------------------------------------------------------------------------


def test_speech_progress_is_emitted_minus_spoken_at_the_rate():
    p = SpeechProgress(chars_per_s=15.0)
    assert p.unspoken_seconds() == 0.0
    p.note_emitted("a" * 150)
    assert p.emitted_chars == 150
    assert p.unspoken_seconds() == pytest.approx(10.0)
    p.note_spoken("b" * 90)
    assert p.spoken_chars == 90
    assert p.unspoken_chars() == 60
    assert p.unspoken_seconds() == pytest.approx(4.0)
    assert p.unspoken_seconds(30.0) == pytest.approx(2.0)
    # Never negative: the accounting is two independent counters and a clause
    # credited before its delta was counted must not read as a debt.
    p.note_spoken(1000)
    assert p.unspoken_seconds() == 0.0
    p.reset()
    assert (p.emitted_chars, p.spoken_chars) == (0, 0)


def test_the_registry_is_per_session_and_a_stale_detach_is_a_no_op():
    registry = SpeechProgressRegistry()
    first, second = SpeechProgress(), SpeechProgress()
    assert registry.get("reachy") is None
    registry.attach("reachy", first)
    assert registry("reachy") is first
    registry.attach("reachy", second)  # a second socket takes the session over
    registry.detach("reachy", first)  # the first socket closing must not unhook it
    assert registry.get("reachy") is second
    registry.detach("reachy", second)
    assert registry.get("reachy") is None


def test_the_mode_knob_reads_off_unless_it_says_paced():
    assert PacingConfig.from_env({}).mode == "off"
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "paced"}).paced is True
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": " PACED "}).paced is True
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "on"}).mode == "off"
    # The addendum's third value. It paces (it takes the burst loop) and it is
    # the only one that answers to `first_clause`.
    third = PacingConfig.from_env({"BRAIN_DECODE_PACING": "paced_first_clause"})
    assert (third.paced, third.first_clause) == (True, True)
    assert third.first_burst_tokens == 24, "the shipped opening size"
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "paced"}).first_clause is False
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause"}).mode == "off"
    cfg = PacingConfig.from_env(
        {
            "BRAIN_DECODE_PACING": "paced",
            "BRAIN_PACING_BURST_TOKENS": "24",
            "BRAIN_PACING_BUFFER_S": "3.5",
            "BRAIN_PACING_CHARS_PER_S": "12",
            "BRAIN_PACING_FIRST_BURST_TOKENS": "10",
        }
    )
    assert (cfg.burst_tokens, cfg.buffer_s, cfg.chars_per_s) == (24, 3.5, 12.0)
    assert cfg.first_burst_tokens == 10
    junk = PacingConfig.from_env(
        {"BRAIN_PACING_BURST_TOKENS": "forty", "BRAIN_PACING_FIRST_BURST_TOKENS": "x"}
    )
    assert junk.burst_tokens == 40, "a junk value falls back to the default"
    assert junk.first_burst_tokens == 24


# --------------------------------------------------------------------------
# 7. the deadlock the Part D measurement found (the addendum)
# --------------------------------------------------------------------------


class CutterSpeaker:
    """A speaker with the **real** `ClauseCutter` between emitted and spoken.

    This is the piece the original 23 cases did not have, and it is why they
    could not see `bench/10/runs/d-paced/BLOCK.md`: they moved `note_emitted`
    and `note_spoken` by hand, so text was never *held*. The gateway holds it
    (`gateway_voice/session.py:_on_delta` feeds the cutter and
    `_speak` credits a clause only once its audio has gone), and a clause with
    no sentence mark in it is held until `LATER_CUT_MAX_CHARS` = 200
    characters. It is the same three calls the voice session makes, in the
    same order, plus the flush hook it registers.
    """

    def __init__(self, progress: SpeechProgress) -> None:
        self.progress = progress
        self.cutter = ClauseCutter()
        self.spoken: list[str] = []
        self.flushes = 0
        progress.set_flush(self.flush)

    def hear(self, text: str) -> None:
        """`_on_delta`: count it as emitted, then cut what is complete."""
        self.progress.note_emitted(text)
        for clause in self.cutter.feed(text):
            self._speak(clause)

    def _speak(self, clause: str) -> None:
        """`_speak`: the clause's audio has gone out, so it is spoken."""
        if not self.spoken:
            # `_begin_audio`: the reply's first PCM frame.
            self.progress.note_first_audio_sent()
        self.spoken.append(clause)
        self.progress.note_spoken(clause)

    def flush(self) -> bool:
        """`_flush_cutter`: release the tail the cutter is sitting on.

        Counted, because "was the engine forced to ask?" is an assertion.
        """
        if not self.cutter.buffer.strip():
            return False
        self.flushes += 1
        self.end()
        return True

    def end(self) -> None:
        """`_on_terminal`: the run is over, so whatever is left is one clause."""
        for clause in self.cutter.flush():
            self._speak(clause)


def speaking_engine(store, gateway, clock, **kwargs):
    """An engine whose deltas are fed to a real cutter, as the gateway does."""
    sink = Sink()
    progress = SpeechProgress(chars_per_s=15.0)
    speaker = CutterSpeaker(progress)
    registry = SpeechProgressRegistry()
    registry.attach("reachy", progress)

    def broadcast(session_id: str, frame: dict) -> None:
        sink(session_id, frame)
        if frame.get("type") == "assistant_delta":
            speaker.hear(frame["text"])
        elif frame.get("type") == "run_state":
            speaker.end()

    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store,
        gateway=gateway,
        broadcast=broadcast,
        clock=clock,
        speech_progress=registry.get,
        **kwargs,
    )
    return engine, sink, speaker


async def pump(engine, clock, seconds: float = 1.0, times: int = 40) -> None:
    """Run the fake clock forward until the run has had every chance to end."""
    for _ in range(times):
        await settle(engine)
        clock.advance(seconds)
        await settle(engine)


#: A reply with no sentence mark anywhere in it. Burst 1 is over the first
#: cut's 70-character ceiling, so the cutter makes its first cut and switches
#: to the later rule; burst 2 then leaves it holding 124 characters, which is
#: over the 90-character release threshold and under the 200-character forced
#: cut. That is the deadlock, exactly.
NO_MARKS = [
    "the robot keeps moving through the wide open field and it never once stops ",
    "to look behind itself while the sun keeps going down over the far hills "
    "and the long grass moves in the evening wind ",
    "and then it rests",
]


@asyncio_test
async def test_a_reply_without_sentence_marks_does_not_deadlock(store, clock):
    """The Part D block, as a test: `bench/10/runs/d-paced/BLOCK.md`.

    `_await_buffer` releases the next burst at `buffer_s x chars_per_s` = 90
    unspoken characters. `ClauseCutter` holds a clause with no sentence mark
    in it until `LATER_CUT_MAX_CHARS` = 200. Text inside the cutter is emitted
    and not spoken. So a reply that gets 91 to 200 characters into the cutter
    with no mark deadlocks: the engine waits for the cutter and the cutter
    waits for the engine. On the robot that was a run with no terminal row, a
    speaker silent mid-sentence and every later turn blocked.

    **Against the pre-fix engine this fails** on the first assertion below:

        assert gateway.opened == 3, "every burst went out"
        AssertionError: every burst went out
        assert 2 == 3

    with the run still `STREAMING`, no `run_state` frame, and the last 124
    characters of the reply never spoken -- and it fails after 40 seconds of
    fake clock, which is the "no timeout" half of the finding.
    """
    gateway = BurstGateway([(NO_MARKS[0], 8), (NO_MARKS[1], 8), (NO_MARKS[2], 3)])
    engine, sink, speaker = speaking_engine(
        store, gateway, clock, pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0)
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await pump(engine, clock)

    assert gateway.opened == 3, "every burst went out"
    assert sink.reply() == "".join(NO_MARKS), "the Pi saw the whole reply"
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert [r["state"] for r in rows] == ["PENDING", "STREAMING", "FINAL"]

    # Audio was produced, and the tail the cutter was sitting on was spoken.
    assert speaker.flushes >= 1, "the engine asked the speaker to cut its tail"
    assert "".join(speaker.spoken).replace(" ", "") == "".join(NO_MARKS).replace(" ", "")
    assert speaker.cutter.buffer == "", "nothing is still held at the end"


@asyncio_test
async def test_a_draining_speaker_is_never_cut_mid_sentence(store, clock):
    """The flush is the escape from a stalled wait, not the normal path.

    A reply whose clauses are draining crosses the threshold and comes back
    under it on its own, so `request_flush` is never reached and the speaker
    keeps its sentence boundaries.
    """
    reply = [
        "Here is the first sentence of the reply. ",
        "Here is the second one, which is longer than it needs to be. ",
        "Done.",
    ]
    gateway = BurstGateway([(reply[0], 8), (reply[1], 8), (reply[2], 3)])
    engine, sink, speaker = speaking_engine(
        store, gateway, clock, pacing=paced(burst_tokens=8, buffer_s=6.0, chars_per_s=15.0)
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await pump(engine, clock)

    assert sink.reply() == "".join(reply)
    assert speaker.flushes == 0, "nothing was ever held past a poll"
    assert speaker.spoken == [
        "Here is the first sentence of the reply.",
        "Here is the second one, which is longer than it needs to be.",
        "Done.",
    ]


# --------------------------------------------------------------------------
# 8. `paced_first_clause`: the opening clause, then first audio
# --------------------------------------------------------------------------


def first_clause(**kwargs) -> PacingConfig:
    return PacingConfig(mode="paced_first_clause", **kwargs)


@pytest.mark.parametrize(
    ("text", "head", "tail"),
    [
        # The eight-word floor: the comma after "Sure" is one word in and is
        # not a cut; the one after "of that" is nine.
        (
            "Sure, I can absolutely take care of all of that, right now",
            "Sure, I can absolutely take care of all of that, ",
            "right now",
        ),
        # A sentence end counts anywhere, floor or no floor.
        ("Sure, I can do that. Anything else?", "Sure, I can do that. ", "Anything else?"),
        # Nothing yet: the engine extends the opening burst.
        ("Sure, I can", "", "Sure, I can"),
        ("no boundary at all in this one", "", "no boundary at all in this one"),
        # A mark at the very end is not a boundary: the burst may have stopped
        # inside "3." -- the same rule `cut_at_sentence_end` uses.
        ("Sure, I can do that.", "", "Sure, I can do that."),
        ("", "", ""),
    ],
)
def test_cut_at_first_clause_is_the_gateway_cutters_first_boundary(text, head, tail):
    assert cut_at_first_clause(text) == (head, tail)
    assert head + tail == text, "head + tail must reconstruct the burst exactly"


@asyncio_test
async def test_burst_one_stops_at_the_first_clause_then_waits_for_first_audio(store, clock):
    """The mode in one turn: a small opening burst cut at the first clause,
    burst 2 held on the first audio frame, and the buffer from there."""
    opening = "Sure, I can absolutely take care of all of that, right now and here is more. "
    gateway = BurstGateway([(opening, 4), ("It is a good day for it. ", 8), ("Done.", 2)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=progress,
        pacing=first_clause(
            burst_tokens=8, first_burst_tokens=4, buffer_s=6.0, chars_per_s=15.0
        ),
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.requests[0].max_tokens == 4, "burst 1 is the opening size"
    assert gateway.opened == 1, "burst 2 waits for the first audio frame"
    clock.advance(30.0)
    await settle(engine)
    assert gateway.opened == 1, "and it is not a timer either"

    # The Pi's speaker started playing, with 10 s of speech still owed.
    progress.note_emitted(150)
    progress.note_first_audio_sent()
    clock.advance(1.0)
    await settle(engine)
    assert gateway.opened == 2, "burst 2 goes out once the reply is audible"
    assert gateway.requests[1].max_tokens == 8, "and it is a normal burst"
    # Burst 2 continues from the first clause boundary, with the remainder of
    # burst 1 carried into the prefix rather than dropped.
    assert gateway.prefixes()[1] == opening
    assert gateway.requests[1].continue_final_message is True

    # From here it is `paced` exactly: the unspoken buffer gates burst 3.
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 2, "burst 3 is held by the buffer, as in `paced`"
    progress.note_spoken(150)
    clock.advance(6.0)
    await settle(engine)
    assert gateway.opened == 3
    assert sink.reply() == opening + "It is a good day for it. Done."
    assert sink.types().count("run_state") == 1


@asyncio_test
async def test_a_reply_shorter_than_a_clause_ends_normally(store, clock):
    """The floor must never hold a reply that finishes before it: one burst,
    one terminal, and no wait for an audio frame that is not owed."""
    gateway = BurstGateway([("Sure thing.", 3)])
    engine, sink = make_engine(
        store,
        gateway,
        clock,
        progress=SpeechProgress(),
        pacing=first_clause(burst_tokens=8, first_burst_tokens=4),
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 1
    assert sink.reply() == "Sure thing."
    assert [f["state"] for f in sink.of("run_state")] == ["final"]


@asyncio_test
async def test_the_opening_burst_is_extended_once_and_capped(store, clock):
    """"extend once by another 24 if no boundary yet, cap at the burst-token
    knob": with the shipped 24 and 40, that is one request of 24 and one of 16,
    issued back to back with no wait between them -- there is no clause to
    speak yet, so there is nothing to pace against."""
    gateway = BurstGateway(
        [
            ("the reply has no boundary yet ", 24),
            ("and now it does, here is the rest of it. ", 16),
            ("Done.", 2),
        ]
    )
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=first_clause()
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "the opening was extended, without waiting"
    assert [r.max_tokens for r in gateway.requests] == [24, 16], "capped at burst_tokens"
    assert gateway.prefixes() == [None, "the reply has no boundary yet "]

    progress.note_first_audio_sent()
    clock.advance(1.0)
    await settle(engine)
    assert gateway.opened == 3
    assert sink.reply() == (
        "the reply has no boundary yet and now it does, here is the rest of it. Done."
    )
    assert [f["state"] for f in sink.of("run_state")] == ["final"]


@asyncio_test
async def test_first_clause_mode_does_not_deadlock_without_punctuation(store, clock):
    """The same reply that blocked `paced`, through the first-clause mode and
    a real `ClauseCutter`: the opening never finds a clause mark, so it is
    extended, given up on, and spoken by the cutter's own 70-character first
    cut -- which is what releases the wait for first audio."""
    gateway = BurstGateway([(NO_MARKS[0], 8), (NO_MARKS[1], 8), (NO_MARKS[2], 3)])
    engine, sink, speaker = speaking_engine(
        store,
        gateway,
        clock,
        pacing=first_clause(
            burst_tokens=8, first_burst_tokens=4, buffer_s=6.0, chars_per_s=15.0
        ),
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await pump(engine, clock)

    assert sink.reply() == "".join(NO_MARKS), "the Pi saw the whole reply"
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert speaker.progress.first_audio_sent is True
    assert speaker.cutter.buffer == "", "nothing is still held at the end"


@asyncio_test
async def test_the_ledger_row_carries_the_mode_and_the_prompt_tokens_per_burst(store, clock):
    """The re-prefill a paced turn pays is the cost the arm has to weigh, and
    the sum on the `runs` row hides its shape (Part D, "the cache holds, but
    in blocks"). One number per burst, in order, on the same row."""
    gateway = BurstGateway(
        [("Sure, I can take care of that for you, right away. ", 4), ("Done.", 2)],
        prompt=1000,
    )
    progress = SpeechProgress()
    engine, _sink = make_engine(
        store,
        gateway,
        clock,
        progress=progress,
        pacing=first_clause(burst_tokens=8, first_burst_tokens=4),
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    progress.note_first_audio_sent()
    clock.advance(1.0)
    await settle(engine)

    row = _pacing_rows(store)[-1]
    assert row["run_id"] == run_id
    assert row["mode"] == "paced_first_clause"
    assert row["bursts"] == 2
    assert row["burst_tokens"] == 8
    assert row["first_burst_tokens"] == 4
    assert row["prompt_tokens_per_burst"] == [1000, 1001]
    assert sum(row["prompt_tokens_per_burst"]) == (
        store.query("runs", where={"run_id": run_id}, order="id asc")[-1]["prompt_tokens"]
    )


# --------------------------------------------------------------------------
# 9. `first_clause_hold`: one clause, a hold on first audio, one continuation
#    (task 11 Part F; the abort that sizes request 1 is the task 11 addendum)
# --------------------------------------------------------------------------


def hold(**kwargs) -> PacingConfig:
    """`first_clause_hold`, with brief 675b's every-clause continuation OFF
    unless a test asks for it: these tests are of the HOLD itself (its cap,
    its release, its poll), which 675b leaves standing behind
    `BRAIN_FIRST_CLAUSE_CONTINUE_EVERY=0` and for a short clause under 675's
    lead. 675b's own tests take the live default. BRIEF 680: and with the
    one-request reply OFF unless a test asks for it -- these are tests of the
    two-request shape, which `BRAIN_FIRST_CLAUSE_ONE_REQUEST=0` keeps."""
    kwargs.setdefault("continue_every_clause", False)
    kwargs.setdefault("one_request", False)
    return PacingConfig(mode="first_clause_hold", **kwargs)


class VanishingLookup:
    """A `speech_progress` hook whose session goes away after `alive` calls.

    The engine resolves the hook twice before it waits -- once to choose the
    path in `_stream`, once on entering the hold -- so `alive=1` is the
    speaker's socket closing in between: exactly the case the brief asks the
    hold to release on immediately rather than sit out its cap.
    """

    def __init__(self, progress: SpeechProgress, alive: int = 1) -> None:
        self.progress, self.alive, self.calls = progress, alive, 0

    def __call__(self, session_id: str) -> SpeechProgress | None:
        self.calls += 1
        return self.progress if self.calls <= self.alive else None


#: One opening burst with a clause boundary in it, and its cut. The comma
#: after "of that" is the ninth word, so it clears `FIRST_CUT_MIN_WORDS`.
OPENING = "Sure, I can absolutely take care of all of that, and here is the rest of it. "
OPENING_CLAUSE = "Sure, I can absolutely take care of all of that, "


def abort_point(text: str, chunk: int = 6) -> str:
    """What request 1 has decoded when the abort fires, at `chunk`-sized deltas.

    Not `OPENING_CLAUSE` itself, and the difference is the rule rather than an
    off-by-one: `cut_at_first_clause` takes a mark as a boundary only once a
    character FOLLOWS it ("a burst truncated by `max_tokens` may have stopped
    inside '3.' or 'e.g.'"), so the abort fires on the delta that *completes*
    the boundary and whatever else that delta carried rides along with it. On
    the wire a delta is one to three tokens; here it is `chunk` characters.
    """
    for size in range(chunk, len(text) + chunk, chunk):
        head = text[:size]
        if cut_at_first_clause(head)[0]:
            return head
    raise AssertionError(f"no clause boundary in {text!r}")


#: What the engine gets to say before it is cut off, at the doubles' 6-char
#: deltas: the clause, plus the five characters of the delta that ended it.
OPENING_ABORTED = abort_point(OPENING)


@asyncio_test
async def test_request_one_ends_at_the_first_clause_and_the_engine_is_aborted(store, clock):
    """The mode as the addendum specifies it. Request 1 is issued with a
    ceiling it never reaches: the engine is cut off -- the stream closed, which
    disconnects the HTTP response -- on the delta that completes the first
    clause boundary. Decode is then held until the first audio chunk is sent,
    and exactly ONE continuation finishes the reply, with no pacing after it.

    Part F measured the version this replaces: a whole 40-token burst at
    6-7 tok/s is ~6 s, the TTS needs ~3.3 s, so the audio was always out
    before the hold began and `hold_s` was 0.000-0.753 s. The size of request
    1 is the lever, and the abort is what pulls it.
    """
    rest = "It should not take long at all."
    gateway = BurstGateway([(OPENING, 40), (rest, 6)], prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=40,
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 1, "decode is held after the first request"
    assert gateway.requests[0].max_tokens == 40, "the ceiling, which it will not reach"
    assert gateway.requests[0].stop is None, "the boundary is ours, not a stop string"
    # The producer's own record: it was cut off mid-script, at the clause.
    assert gateway.completed[0] is False, "the engine did not decode its ceiling"
    assert gateway.closed == 1, "the stream was closed, which is the disconnect"
    assert gateway.sent[0] == OPENING_ABORTED, "it stopped on the delta that ended the clause"
    assert cut_at_first_clause(OPENING_ABORTED)[0] == OPENING_CLAUSE, "the cut is the cutter's"
    assert len(OPENING_ABORTED) < len(OPENING), "and the rest was never decoded"
    assert sink.reply() == OPENING_ABORTED, "everything decoded was emitted, and no more"

    clock.advance(3.0)
    await settle(engine)
    assert gateway.opened == 1, "and it is held until the audio, not on a timer"

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    assert gateway.opened == 2, "exactly one continuation, once the clause is audible"
    assert gateway.prefixes() == [None, OPENING_ABORTED], "it continues what was emitted"
    assert [r.continue_final_message for r in gateway.requests] == [False, True]
    assert gateway.requests[1].max_tokens == 40 - len(OPENING_ABORTED) // 3, (
        "the rest of the reply cap, charged the estimate the abort left"
    )
    assert sink.reply() == OPENING_ABORTED + rest, "the Pi sees one reply, in order"
    assert sink.types().count("user_message_ack") == 1
    assert sink.types().count("run_state") == 1
    assert [f["state"] for f in sink.of("run_state")] == ["final"]

    row = _pacing_rows(store)[-1]
    assert row["mode"] == "first_clause_hold"
    assert (row["requests"], row["bursts"]) == (2, 2)
    assert row["abort_used"] is True
    assert row["request1_max_tokens"] == 40
    assert row["first_clause_chars"] == len(OPENING_CLAUSE)
    assert row["first_clause_tokens"] == len(OPENING_ABORTED) // 3, (
        "an estimate: the abort beat the usage chunk, which is the last one"
    )
    assert row["hold_release"] == "audio_sent"
    assert row["hold_s"] == pytest.approx(3.25)
    assert row["hold_max_s"] == 4.0
    # The other half of that same missing usage chunk: request 1 is not priced.
    assert row["prompt_tokens_per_burst"] == [0, 1001]
    assert row["continuation_prompt_tokens"] == 1001
    # Task 10's fields are all still on the row, so its queries still read.
    for key in ("run_id", "session_id", "bursts", "burst_tokens", "buffer_s",
                "chars_per_s", "wait_s", "prompt_tokens", "cached_tokens",
                "completion_tokens"):
        assert key in row
    final = store.query("runs", where={"run_id": run_id}, order="id asc")[-1]
    assert final["completion_tokens"] == 6, "request 2's, because request 1's never came"


# -- 9b. the presence greeting's continuation bound -------------------------
#
# `docs/results/arrival-greeting-read-aloud-20261010.md`, "THE BOUND". The
# complaint was "the arrival messages are being read aloud now": the greeting
# was cut at its first clause and the CONTINUATION then ran to 345-471
# characters / 26-35 seconds, against 36-74 characters / 2.1-4.5 s on every
# known-good day. The directive itself was refuted as the text being spoken
# (not present anywhere in either reply), as was the arrival message, a raised
# `max_tokens` and a tool call. What is bounded here is the UTTERANCE, and the
# guarantee is **the bound plus at most one sentence** -- see `_past_bound`.

#: A ~400-character continuation, as its sentences, so the arithmetic of the
#: overrun is visible rather than counted off a blob. Sentences and not filler
#: because the cut has to have sentence ends to land on.
LONG_REST_SENTENCES = (
    "It is good to see you again today. ",
    "The room is warm and the light is low. ",
    "I have been waiting here for a while. ",
    "Nothing much has happened since you left. ",
    "The battery is holding up well enough. ",
    "I checked the camera twice this hour. ",
    "Everything looks about the same as before. ",
    "I hope the rest of your day goes well. ",
    "There is nothing else to report right now. ",
    "That is all I have for you at the moment. ",
)
LONG_REST = "".join(LONG_REST_SENTENCES)
#: The overrun the bound permits: one sentence, the longest this script has.
LONGEST_SENTENCE = max(spoken_len(x) for x in LONG_REST_SENTENCES)

#: THE REGRESSION SHAPE, and the reason `_past_bound` asks AFTER the release.
#: One sentence longer than the headroom the bound leaves (144 - 54 = 90
#: spoken characters; this is 100), with more sentences behind it. An
#: implementation that refuses the sentence which would cross the bound emits
#: NOTHING from the continuation here and the reply ends mid-word, at "and h",
#: where request 1's abort fell.
LONG_FIRST_SENTENCE = (
    "I have been standing here in this very quiet room for a long while now, "
    "waiting for you to get back. "
)
LONG_FIRST_REST = LONG_FIRST_SENTENCE + "Nothing much happened. The light is low. "

#: The per-turn `system_context` the mind loop mints for an arrival. Its TEXT
#: is irrelevant to the gate -- only that it is there -- which is the point:
#: the directive licenses the bound by its PRESENCE, never by its length
#: (`unknown:<pid>:dwell`'s source literal is 1043 characters and asks for a
#: SHORTER line, so a bound sized on directive length inverts).
ARRIVAL_DIRECTIVE = "Someone just arrived. Greet them in one short line."


class TruncatedGateway:
    """A Tier A whose stream ends with its last TEXT delta: no usage block.

    `BurstGateway` always yields a scripted `UsageDelta` after its text, and
    that block takes the engine's `elif pending` branch, so under it the
    end-of-stream flush can never be entered -- a test that credits its pass
    to that branch is crediting a branch it did not execute. vLLM also sends
    usage last (`stream_options.include_usage`), so this is not a live shape
    either; it is the backstop's only witness, which is why it is a separate
    double rather than a flag on the one three test files share.
    """

    def __init__(self, bursts, *, chunk=6) -> None:
        self.bursts = list(bursts)
        self.chunk = chunk
        self.requests: list[object] = []
        self.opened = 0
        self.sent: list[str] = ["" for _ in self.bursts]
        self.completed: list[bool] = [False for _ in self.bursts]

    def stream_turn(self, req):
        index = len(self.requests)
        self.requests.append(req)
        return self._run(index)

    async def _run(self, index):
        self.opened += 1
        if index >= len(self.bursts):
            await asyncio.Event().wait()
        text = self.bursts[index]
        for start in range(0, len(text), self.chunk):
            piece = text[start : start + self.chunk]
            self.sent[index] += piece
            yield TextDelta(text=piece)
        self.completed[index] = True


async def _greeting_run(store, clock, turn: Turn, *, rest: str = LONG_REST,
                        gateway=None):
    """One `first_clause_hold` turn, through the hold and the continuation."""
    if gateway is None:
        gateway = BurstGateway([(OPENING, 40), (rest, 200)], prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=40,
    )
    run_id, _ = await engine.submit(turn)
    await settle(engine)
    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)
    return gateway, sink, run_id


def _real_merge_engine(store, gateway, clock, progress):
    """An engine with the REAL merge window, which `make_engine` does not give.

    Every engine `make_engine` builds pins `merge_window_s=0.0`, and that is
    why nothing in this file saw `_merge_locked` carry a directive onto a
    presence turn: with a zero window the merge route is never taken at all.
    `MERGE_WINDOW_S` is 12.0 and `brain/app.py` does not override it.
    """
    sink = Sink()
    registry = SpeechProgressRegistry()
    registry.attach("reachy", progress)
    engine = RunEngine(
        merge_window_s=MERGE_WINDOW_S,
        store=store,
        gateway=gateway,
        broadcast=sink,
        clock=clock,
        speech_progress=registry.get,
        pacing=hold(burst_tokens=40, hold_max_s=4.0),
        max_tokens=40,
    )
    return engine, sink


def _gate(engine, turn: Turn, spoken: int = 48):
    """`_continuation_bound`'s verdict for one turn. `None` is "not bounded"."""
    run = Run(run_id="rgate", session_id=turn.session_id, turn=turn,
              generation=0, started_at=0.0)
    run.first_clause_spoken_chars = spoken
    return engine._continuation_bound(run)


#: The bound this script earns, spelled out rather than imported, so that a
#: change to `k`, to the FLOOR or to `spoken_len` has to be noticed here.
#: `OPENING_CLAUSE` is 49 characters and the speaker is handed 48 of them (the
#: trailing space is a cut point, not speech), so k=3 gives 144 -- above the
#: 120 floor, which is therefore not what is being tested by this number.
GREETING_FIRST_CLAUSE_SPOKEN = 48
GREETING_BOUND = 144


def test_the_bound_is_the_two_constants_and_nothing_else():
    """`max(FLOOR, k * first_clause_spoken_chars)`, and k and FLOOR are NOT
    sized on the two runs that produced the complaint (n = 2, 345-471
    characters): they come from the known-good days' first-clause distribution
    -- 36-74 spoken characters -- with headroom. The FLOOR is why a 5-character
    clause cannot license a 15-character reply (results 29's run
    `r9823dacd9764` handed the speaker 15 characters off 78 of model text).
    """
    cfg = hold()
    assert (DEFAULT_GREETING_BOUND_K, DEFAULT_GREETING_BOUND_FLOOR_CHARS) == (3, 120)
    assert spoken_len(OPENING_CLAUSE, head=True) == GREETING_FIRST_CLAUSE_SPOKEN
    assert cfg.greeting_bound_chars(GREETING_FIRST_CLAUSE_SPOKEN) == GREETING_BOUND
    # The floor, where k alone would truncate the greeting to nothing.
    assert cfg.greeting_bound_chars(5) == 120
    assert cfg.greeting_bound_chars(0) == 120
    # And it is a multiplier, not a second chars<->time conversion: nothing
    # here moves when the one conversion's three fit values do.
    assert hold(
        first_clause_audio_ms_per_char=1.0, first_clause_audio_ms_fixed=0.0
    ).greeting_bound_chars(GREETING_FIRST_CLAUSE_SPOKEN) == GREETING_BOUND


@asyncio_test
async def test_a_greeting_is_cut_at_the_first_sentence_end_past_the_bound(store, clock):
    """**The upper side of the pin: the bug.** A greeting whose continuation
    wants to run to ~400 characters is cut at a sentence end once the utterance
    -- request 1's clause plus the continuation -- has reached
    `max(FLOOR, k * first_clause_spoken_chars)`.

    **The guarantee is the bound PLUS AT MOST ONE SENTENCE, not `<= bound`.**
    `_past_bound` is asked after the sentence is released, deliberately: asking
    first caps the utterance exactly but discards the whole continuation
    whenever its first sentence alone exceeds the headroom, which is the common
    shape, not the exotic one (`test_a_sentence_longer_than_the_headroom_is_...`
    below is that case). A slightly-long greeting beats a greeting that stops
    mid-word.

    Red before the fix by construction: `BurstGateway` emits its whole script
    and then a scripted `UsageDelta`, so with no bound `sink.reply()` is the
    full 400-odd characters. That is also why the mechanism is a stream cut and
    not a `max_tokens` ceiling -- **no double in `tests/` generates according
    to `max_tokens`**, so a ceiling-shaped fix would leave this green on
    pre-fix code.
    """
    gateway, sink, run_id = await _greeting_run(
        store, clock,
        Turn(text="Ryan just arrived.", trigger="presence",
             system_context=ARRIVAL_DIRECTIVE),
    )

    assert gateway.opened == 2, "the hold path: request 1, the hold, one continuation"
    # The budget arithmetic is UNCHANGED by the bound: it is a stream cut, and
    # request 2 still carries whatever is left of the reply cap.
    assert gateway.requests[1].max_tokens == 40 - len(OPENING_ABORTED) // 3, (
        "the bound is not a ceiling; the rest of the cap still goes out"
    )

    reply = sink.reply()
    # The three sentences that fit plus the one that crossed, and nothing else.
    assert reply == OPENING_ABORTED + "".join(LONG_REST_SENTENCES[:3])
    assert spoken_len(reply, head=True) == 165
    assert spoken_len(reply, head=True) > GREETING_BOUND, "the overrun is real"
    assert spoken_len(reply, head=True) <= GREETING_BOUND + LONGEST_SENTENCE, (
        "and it is at most one sentence, which is the whole of the trade"
    )
    assert spoken_len(reply, head=True) < spoken_len(OPENING_ABORTED + LONG_REST), (
        "against the 451 the same script produces unbounded"
    )
    # The continuation CONTRIBUTED -- no half-greeting. This is the assertion
    # the exact-ceiling version failed.
    assert reply.startswith(OPENING_ABORTED + LONG_REST_SENTENCES[0])
    # The cut is a STREAM cut: the producer never reached the end of its
    # script, which is the only side the early close is visible from.
    assert gateway.completed[1] is False, "the engine closed the continuation early"
    assert gateway.closed == 2
    # ... and it lands on a SENTENCE end, not wherever a ceiling would fall.
    assert cut_at_sentence_end(reply)[1] == "", "the reply is whole sentences"

    row = _pacing_rows(store)[-1]
    assert row["run_id"] == run_id
    assert row["first_clause_spoken_chars"] == GREETING_FIRST_CLAUSE_SPOKEN
    assert row["continuation_bound_chars"] == GREETING_BOUND
    assert row["continuation_bound_hit"] is True, "the receipt says the cut FIRED"
    assert row["reply_spoken_chars"] == 165, "and what the utterance came to"
    # The price of a cut, named rather than left to be read as a cache hit:
    # the usage block is the last chunk of a stream, so a disconnected
    # request 2 is never priced.
    assert row["continuation_prompt_tokens"] == 0, "not measured, NOT a cache hit"


@asyncio_test
async def test_a_sentence_longer_than_the_headroom_is_released_whole(store, clock):
    """**The no-half-greeting pin, and it is the common shape.** The bound
    leaves 90 spoken characters of headroom after a 54-character opening, and
    one sentence of a 32B model's prose routinely runs 60-120. So the FIRST
    sentence of the continuation alone can exceed the headroom.

    It is released whole and the cut happens after it. The alternative --
    refuse the sentence that would cross -- emits nothing at all here, and the
    reply then ends at "and h", where request 1's abort fell: a greeting that
    stops mid-word, on most arrivals, in exchange for an exact ceiling.
    """
    assert spoken_len(LONG_FIRST_SENTENCE) == 100
    assert spoken_len(LONG_FIRST_SENTENCE) > GREETING_BOUND - spoken_len(OPENING_ABORTED)

    gateway, sink, _ = await _greeting_run(
        store, clock,
        Turn(text="Ryan just arrived.", trigger="presence",
             system_context=ARRIVAL_DIRECTIVE),
        rest=LONG_FIRST_REST,
    )
    reply = sink.reply()
    assert reply == OPENING_ABORTED + LONG_FIRST_SENTENCE, (
        "the whole first sentence, and the stream cut right after it"
    )
    assert reply != OPENING_ABORTED, "NOT a half-greeting"
    assert not reply.endswith("and h"), "and not a mid-word end"
    assert cut_at_sentence_end(reply)[1] == ""
    assert gateway.completed[1] is False, "the rest of the script was cut"
    row = _pacing_rows(store)[-1]
    assert row["continuation_bound_hit"] is True
    assert row["reply_spoken_chars"] == spoken_len(reply, head=True)


@asyncio_test
async def test_a_greeting_shorter_than_its_bound_is_emitted_whole(store, clock):
    """A bound is not a cut. The reply the known-good days produced -- one
    short line -- comes out byte for byte.

    **Which branch releases it:** the usage block. `BurstGateway` yields a
    `UsageDelta` after its text, and a non-text delta must not overtake text
    held in the bound's buffer, so the held tail goes out there. The
    end-of-stream flush is a different branch and
    `test_the_held_tail_is_released_when_a_stream_ends_without_usage` is what
    enters it.
    """
    rest = "Hello again"
    gateway, sink, _ = await _greeting_run(
        store, clock,
        Turn(text="Ryan just arrived.", trigger="presence",
             system_context=ARRIVAL_DIRECTIVE),
        rest=rest,
    )
    assert sink.reply() == OPENING_ABORTED + rest
    assert gateway.completed[1] is True, "nothing was cut: the script ran out first"
    row = _pacing_rows(store)[-1]
    assert row["continuation_bound_chars"] == GREETING_BOUND
    assert row["continuation_bound_hit"] is False, (
        "bounded, and the bound did not fire -- which the value alone cannot say"
    )
    assert row["reply_spoken_chars"] == spoken_len(OPENING_ABORTED + rest, head=True)


@asyncio_test
async def test_a_sentence_mark_at_the_very_end_is_still_released(store, clock):
    """`cut_at_sentence_end` refuses a mark that is the last character of its
    input -- "a burst that stopped on `max_tokens` may have stopped inside
    '...' or '3.'". So a continuation ending in "." never completes a sentence
    as far as the buffer is concerned, and the held tail has to be released by
    something other than the sentence rule or the last words of the greeting
    are silently dropped.
    """
    rest = "Good to see you."
    assert cut_at_sentence_end(rest) == ("", rest), "no boundary: the mark is last"
    gateway, sink, _ = await _greeting_run(
        store, clock,
        Turn(text="Ryan just arrived.", trigger="presence",
             system_context=ARRIVAL_DIRECTIVE),
        rest=rest,
    )
    assert sink.reply() == OPENING_ABORTED + rest, "nothing was swallowed"
    assert gateway.completed[1] is True


@asyncio_test
async def test_the_held_tail_is_released_when_a_stream_ends_without_usage(store, clock):
    """The end-of-stream flush, which `BurstGateway` cannot reach: it always
    yields a `UsageDelta` after its text and that takes the non-text branch.
    `TruncatedGateway` ends with its last text delta, which is the only way
    into the post-loop flush, and a continuation with no sentence mark at all
    is the only text that is still held when it is reached.
    """
    rest = "Good to see you"
    assert cut_at_sentence_end(rest) == ("", rest), "nothing the sentence rule releases"
    gateway = TruncatedGateway([OPENING, rest])
    _, sink, _ = await _greeting_run(
        store, clock,
        Turn(text="Ryan just arrived.", trigger="presence",
             system_context=ARRIVAL_DIRECTIVE),
        gateway=gateway,
    )
    assert gateway.opened == 2
    assert sink.reply() == OPENING_ABORTED + rest, "the flush released the tail"
    row = _pacing_rows(store)[-1]
    assert row["continuation_bound_hit"] is False
    assert row["reply_spoken_chars"] == spoken_len(OPENING_ABORTED + rest, head=True)


@pytest.mark.parametrize(
    ("turn", "why"),
    [
        (
            Turn(text="hello", client_msg_id="m1"),
            "what Ryan says: the deployed Pi never sends a per-turn directive",
        ),
        (
            Turn(text="Ryan just arrived.", trigger="presence"),
            "a presence turn with no directive is not a greeting either",
        ),
        (
            Turn(text="say something", system_context=ARRIVAL_DIRECTIVE),
            "the inner voice and the social remark carry directives on voice",
        ),
    ],
    ids=["voice-no-directive", "presence-no-directive", "directive-not-presence"],
)
@asyncio_test
async def test_a_turn_outside_the_gate_runs_to_the_end_of_its_reply(
    store, clock, turn, why
):
    """**The lower side of the pin: the cure being worse than the disease.**

    The SAME 400-character script, on a turn the gate does not admit, runs to
    the end. `completed[1]` is the producer's own witness of that -- it goes
    `False` the moment the engine closes the stream early, which is how the
    abort test reads request 1 -- so this arm fails if the bound ever fires
    outside its gate.

    Ryan's spoken turns take this identical path (`aborted:first_clause` ran
    3x on 10-09, 13x on 10-08, 25x on 10-06, and those are his turns), so a
    bound that truncated them would be a worse bug than the monologue it
    fixes. `body/frames.py:194-195` omits `system_context` entirely when it is
    `None`, so it is `None` on everything the Pi sends. Both the trigger and
    the directive clause are tested because neither is redundant -- the
    trigger clause is what keeps the inner voice (`mind_loop/deliver.py`) and
    the social remark (`social/submit.py`), which DO carry directives on
    session "reachy" and DO take this path, at an ordinary length.
    """
    gateway, sink, _ = await _greeting_run(store, clock, turn)

    assert gateway.completed[1] is True, f"request 2 ran to the end of its script: {why}"
    assert sink.reply() == OPENING_ABORTED + LONG_REST, "the whole reply, unbounded"
    assert spoken_len(sink.reply(), head=True) > GREETING_BOUND + LONGEST_SENTENCE, (
        "and it is a reply the bound WOULD have cut, so this is not a free pass"
    )
    assert gateway.requests[1].max_tokens == 40 - len(OPENING_ABORTED) // 3
    row = _pacing_rows(store)[-1]
    assert row["continuation_bound_chars"] is None
    assert row["continuation_bound_hit"] is None, "no bound, so no result either"
    assert row["reply_spoken_chars"] == spoken_len(sink.reply(), head=True)


# -- 9b.2 the third clause: the gate is reachable from Ryan's own speech -----
#
# The safety argument "`system_context` is None on everything he says" is true
# of what the Pi SENDS and false of what the gate READS, because the engine
# joins turns after submission and both joins carry the directive while keeping
# the presence trigger.


def test_the_gate_refuses_a_turn_whose_text_has_two_authors(store, clock):
    """`_continuation_bound` on the exact shapes the two joins produce.

    Driven as a unit as well as end to end below, because the verdict is the
    whole safety argument and it must be readable without a run.
    """
    engine, _ = make_engine(store, BurstGateway([]), clock,
                            progress=SpeechProgress(), pacing=hold())
    greeting = Turn(text="Ryan just arrived.", trigger="presence", via=None,
                    system_context=ARRIVAL_DIRECTIVE)
    assert _gate(engine, greeting) == GREETING_BOUND, "the shape the bound is FOR"

    merged = Turn(text="what did you do today Ryan just arrived.",
                  trigger="presence", via=None, system_context=ARRIVAL_DIRECTIVE,
                  merged_fragments=1, text_joined=True)
    assert _gate(engine, merged) is None, "a merge: Ryan's words under the wake's trigger"

    coalesced = Turn(text="Ryan just arrived. / what did you do today",
                     trigger="presence", via=None,
                     system_context=ARRIVAL_DIRECTIVE, text_joined=True)
    assert coalesced.merged_fragments == 0, (
        "a coalesce leaves the counter at 0, which is why `text_joined` exists"
    )
    assert _gate(engine, coalesced) is None
    # `via` would not have caught either one: the merge never re-stamps it and
    # the coalesce keeps the queued turn's, and a wake's own `via` is None.
    assert (merged.via, coalesced.via) == (None, None)


@asyncio_test
async def test_a_wake_that_merges_into_a_voice_turn_is_not_bounded(store, clock):
    """**CRITICAL, and only visible with the REAL merge window.** A presence
    wake arriving within `MERGE_WINDOW_S` of a live voice turn is priority 30
    against 100, so it routes rather than preempts; `route_final` has no
    trigger condition, so it MERGED: `_merge_locked` mutated the INCOMING
    turn -- which kept its own `trigger` -- while carrying the active turn's
    text in, and aborted his run `superseded-merge`.

    BRIEF 530 CLOSED THE HAZARD AT ITS SOURCE. A turn that is not a person's
    never takes the merge route past his run in flight: it goes where it went
    outside the window, `_queue_locked`, which refuses it (`BUSY`, presence is
    under `USER_PRIORITY`). His run is not aborted and the wake carries none
    of his words, so the greeting bound's third clause is no longer the only
    thing between his question and a bounded answer -- it stays, pinned by
    `test_the_gate_refuses_a_turn_whose_text_has_two_authors`.
    """
    gateway = BurstGateway(
        [(OPENING, 40), (OPENING, 40), (LONG_REST, 200)], prompt=1000
    )
    progress = SpeechProgress()
    engine, sink = _real_merge_engine(store, gateway, clock, progress)

    his_run, _ = await engine.submit(Turn(text="what did you do today", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1, "run A is held at its first clause"

    wake = Turn(text="Ryan just arrived.", trigger="presence", via=None,
                system_context=ARRIVAL_DIRECTIVE, client_msg_id="presence:1")
    _, admission = await engine.submit(wake)
    await settle(engine)

    assert admission is Admission.BUSY, "it yields to his turn"
    assert wake.merged_fragments == 0 and wake.text_joined is False
    assert "what did you do today" not in wake.text
    assert not [f for f in sink.of("run_state")
                if f["run_id"] == his_run and f["state"] == "aborted"]

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    await engine.drain()
    [terminal] = [f for f in sink.of("run_state") if f["run_id"] == his_run]
    assert terminal["state"] == "final", "his reply ran to its end"
    assert sink.reply().startswith(OPENING), "and it is his reply that spoke"


@asyncio_test
async def test_a_wake_cannot_reach_the_queue_slot_so_the_coalesce_half_is_latent(
    store, clock
):
    """The second join, and WHY it is not a live hole -- probed, not argued.

    `_coalesce` returns the QUEUED turn, so a presence wake in the queue slot
    would take a voice final's words while keeping its own trigger and
    directive, and `merged_fragments` would stay 0 -- the counter alone cannot
    see it, which is why `Turn.text_joined` exists. But a wake can never
    occupy that slot: `_queue_locked` refuses it to anything under
    `USER_PRIORITY` and presence is 30, so the wake comes back `BUSY` and the
    queue slot only ever holds priority-100 turns.

    This test pins that refusal. If the admission policy changes, this reds
    and says what it costs -- a greeting bound reachable from Ryan's own
    speech through the other join -- rather than the bound quietly firing on
    an answer.
    """
    gateway = BurstGateway([(OPENING, 40), ("Done.", 6)], prompt=1000)
    engine, _ = make_engine(
        store, gateway, clock, progress=SpeechProgress(),
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="first question", client_msg_id="m1"))
    await settle(engine)

    wake = Turn(text="Ryan just arrived.", trigger="presence", via=None,
                system_context=ARRIVAL_DIRECTIVE, client_msg_id="presence:1")
    run_id, admission = await engine.submit(wake)
    await settle(engine)

    assert (run_id, admission.value) == (None, "busy"), (
        "a wake under USER_PRIORITY is refused the queue slot, never coalesced"
    )
    assert wake.text_joined is False and wake.merged_fragments == 0
    assert wake.text == "Ryan just arrived.", "nobody else's words got in"
    # The slot took the next VOICE final instead, which is the only thing that
    # can be coalesced -- and a voice turn is outside the gate on clause one.
    await engine.submit(Turn(text="second question", client_msg_id="m2"))
    await settle(engine)
    queued = engine._sessions["reachy"].queued
    assert queued is not None and queued.trigger == "voice"
    assert _gate(engine, queued) is None


@asyncio_test
async def test_the_abort_fires_on_the_first_boundary_after_the_eight_word_floor(store, clock):
    """The boundary is `ClauseCutter._first_boundary`, applied incrementally:
    a clause mark only after `FIRST_CUT_MIN_WORDS` = 8 words. An opening comma
    is NOT the end of request 1 -- a stop string on `,` would have made the
    robot's first audible clause one word long, which is the whole reason the
    boundary is decided here."""
    opening = "Sure, I can take care of all of that, and here is more. "
    early = "Sure, "
    gateway = BurstGateway([(opening, 40), ("Done.", 2)], chunk=2)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.sent[0] != early, "the eight-word floor holds the first comma"
    assert gateway.sent[0] == cut_at_first_clause(opening)[0]
    assert gateway.sent[0].split() == opening.split()[:9], "nine words: the floor plus its mark"
    assert gateway.completed[0] is False
    row_progress = progress  # released below, once the clause is audible
    row_progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)
    assert sink.reply() == gateway.sent[0] + "Done."
    assert _pacing_rows(store)[-1]["abort_used"] is True


@asyncio_test
async def test_the_fallback_is_a_small_request_one_and_the_post_hoc_cut(store, clock):
    """`BRAIN_FIRST_CLAUSE_ABORT=0`: no abort, request 1 at
    `hold_request1_tokens`, and the clause carved out of it afterwards. This is
    Part F's shape at a size that does not outlast the TTS, and it is the
    recorded fallback if the abort is ever unclean against a live engine."""
    gateway = BurstGateway([(OPENING, 16), ("Done.", 2)], prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_abort=False, hold_request1_tokens=16),
        max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.requests[0].max_tokens == 16, "the fallback's own ceiling"
    assert gateway.completed[0] is True, "nothing was aborted"
    assert gateway.closed == 1, "the generator ended on its own"
    assert sink.reply() == OPENING, "the whole burst is emitted, as Part F had it"
    assert gateway.opened == 1, "and decode is held after it"

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    assert gateway.opened == 2
    assert gateway.prefixes() == [None, OPENING], "the continuation carries the burst"
    assert gateway.requests[1].max_tokens == 24, "40 - the 16 the tier priced"
    row = _pacing_rows(store)[-1]
    assert row["abort_used"] is False
    assert row["request1_max_tokens"] == 16
    assert row["first_clause_chars"] == len(OPENING_CLAUSE), "the cut, post hoc"
    assert row["first_clause_tokens"] == 16, "request 1's whole decode, as priced"
    assert row["hold_release"] == "audio_sent"
    assert row["prompt_tokens_per_burst"] == [1000, 1001], "both requests are priced"


@asyncio_test
async def test_the_hold_releases_on_the_cap_when_no_audio_is_ever_sent(store, clock):
    """The safety net. A speaker that never reports a frame -- a TTS backend
    that refused the clause, a socket that went quiet -- must cost the turn
    `hold_max_s` and not the turn."""
    gateway = BurstGateway([(OPENING, 40), ("Done.", 2)])
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=1.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    for _ in range(2):
        clock.advance(0.25)
        await settle(engine)
    assert gateway.opened == 1, "half the cap is not the cap"

    for _ in range(2):
        clock.advance(0.25)
        await settle(engine)
    assert gateway.opened == 2, "the continuation runs anyway"

    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "cap"
    assert row["hold_s"] == pytest.approx(1.0)
    assert row["requests"] == 2
    assert row["abort_used"] is True
    assert progress.first_audio_sent is False
    assert sink.reply() == OPENING_ABORTED + "Done."
    assert [f["state"] for f in sink.of("run_state")] == ["final"]


@asyncio_test
async def test_the_hold_releases_at_once_when_the_session_is_gone(store, clock):
    """"the hold must release ... immediately when no SpeechProgress exists
    for the session". No poll, no cap, no wait at all."""
    gateway = BurstGateway([(OPENING, 40), ("Done.", 2)])
    lookup = VanishingLookup(SpeechProgress(), alive=1)
    sink = Sink()
    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store, gateway=gateway, broadcast=sink, clock=clock,
        speech_progress=lookup, pacing=hold(burst_tokens=40, hold_max_s=60.0),
        max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "the continuation went out without a wait"
    assert sink.reply() == OPENING_ABORTED + "Done."
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "no_session"
    assert row["hold_s"] == 0.0, "the clock never moved"
    assert row["wait_s"] == 0.0


@asyncio_test
async def test_a_session_with_no_speaker_takes_the_continuous_path(store, clock):
    """No hook at all is no speaker to be audible for, so the mode is `off`
    for that turn -- the same degradation `paced` takes (`pacing.py`,
    "Degrading to continuous"). One request, the whole reply cap, nothing
    aborted, no ledger row: a 4-second hold in front of nobody would be the
    bug."""
    gateway = BurstGateway([(OPENING + "Done.", 12)])
    engine, sink = make_engine(
        store, gateway, clock, progress=None,
        pacing=hold(burst_tokens=8, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 1
    assert gateway.requests[0].max_tokens == 40, "the whole reply cap, in one request"
    assert gateway.requests[0].continue_final_message is False
    assert gateway.completed[0] is True, "the continuous path never aborts"
    assert sink.reply() == OPENING + "Done."
    assert _pacing_rows(store) == [], "an unpaced run writes no decode_pacing row"


@asyncio_test
async def test_a_reply_that_ends_inside_the_first_request_never_holds(store, clock):
    """A reply that reaches no clause boundary and stops on its own finishes
    on request 1: no abort, no hold, no continuation, one terminal."""
    gateway = BurstGateway([("Sure thing", 3)])
    engine, sink = make_engine(
        store, gateway, clock, progress=SpeechProgress(),
        pacing=hold(burst_tokens=8, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    clock.advance(10.0)
    await settle(engine)

    assert gateway.opened == 1
    assert gateway.completed[0] is True, "the model stopped; nothing was cut off"
    assert sink.reply() == "Sure thing"
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    row = _pacing_rows(store)[-1]
    assert (row["requests"], row["hold_release"], row["hold_s"]) == (1, "", 0.0)
    assert row["abort_used"] is False
    # No clause boundary was reached, so the whole request is what was cut.
    assert row["first_clause_chars"] == len("Sure thing")


@asyncio_test
async def test_the_hold_asks_the_speaker_to_flush_the_clause_it_is_holding(store, clock):
    """The task 10 deadlock protection, which matters more here than anywhere.

    Request 1 ends at a *clause*, so its text may carry no sentence mark at
    all, and `ClauseCutter` holds text with no mark in it until
    `FIRST_CUT_MAX_CHARS` = 70 characters. With no more text coming until the
    hold releases, and no release until audio goes out, the cutter would be
    waiting for the engine and the engine for the cutter. A poll interval with
    the buffer not moving asks the speaker to cut what it has.
    """
    opening = "the robot keeps moving through "                 # 31 chars, no marks
    gateway = BurstGateway([(opening, 8), ("the field and stops.", 6)])
    engine, sink, speaker = speaking_engine(
        store, gateway, clock,
        pacing=hold(burst_tokens=8, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert speaker.progress.first_audio_sent is False, "the cutter is holding it all"
    assert gateway.opened == 1
    assert gateway.completed[0] is True, "no boundary in it, so nothing to abort at"

    for _ in range(3):
        clock.advance(0.25)
        await settle(engine)

    assert speaker.flushes == 1, "the engine asked, once"
    assert speaker.progress.first_audio_sent is True
    assert gateway.opened == 2, "and the flush, not the cap, released the hold"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "audio_sent"
    assert row["hold_s"] < 4.0
    assert sink.reply() == opening + "the field and stops."
    assert speaker.cutter.buffer == "", "nothing is still held at the end"


# --------------------------------------------------------------------------
# 9b. whose cutter the hold's flush is addressed to
#     (results 29, "The flush is an idle-speaker filler", 2026-09-11T21:25Z)
#
# The hold's flush reaches `SpeechProgress`, which is the SESSION's, and its
# hook belongs to whichever socket is speaking NOW. The Pi opens one socket
# per reply, so while reply n drains, run n+1's hold loop is holding the only
# live `request_flush` call site in the brain and pointing it at reply n's
# cutter -- and because the buffer was reset at n+1's `user_message_ack` and
# n+1's socket has not attached, `unspoken >= last` is `0 >= 0` and fires on
# every 0.25 s poll. Measured: 24 of the 38 word-splitting clause pairs in one
# day came from a flush, median flush clause 4 characters.
#
# `BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY` is the knob and it is OFF by default,
# because production sits at 1.8 % dry gaps against a 7.7 % baseline and the
# idle filler may be why. These three cases are what "on" and "off" mean.
# --------------------------------------------------------------------------


class DrainingSpeaker:
    """Reply *n*'s socket, still speaking, when reply *n+1* is acked.

    The half of `CutterSpeaker` that a draining reply still does: its cutter
    is holding text, its flush hook is the session's
    (`session.py:_progress_if_speaker` re-registers it on every spoken
    clause), and it credits `note_spoken` as each clause's audio goes out. It
    does NOT call `note_first_audio_sent` -- `_begin_audio` is once per reply
    on a driven socket (`_utterance_open`), and this reply's was long ago.
    """

    def __init__(self, progress: SpeechProgress) -> None:
        self.progress = progress
        self.cutter = ClauseCutter()
        self.spoken: list[str] = []
        self.flushes = 0
        progress.set_flush(self.flush)

    def hear(self, text: str) -> None:
        self.progress.note_emitted(text)
        for clause in self.cutter.feed(text):
            self.spoken.append(clause)
            self.progress.note_spoken(clause)

    def flush(self) -> bool:
        """`_flush_cutter`: cut what is held. Counted only when it cut."""
        if not self.cutter.buffer.strip():
            return False
        self.flushes += 1
        for clause in self.cutter.flush():
            self.spoken.append(clause)
            self.progress.note_spoken(clause)
        return True


#: Reply *n*'s tail: no sentence mark and under `FIRST_CUT_MAX_CHARS`, so the
#: cutter holds all of it -- which is the state a draining reply is in
#: between two clauses, and the text a stray flush cuts in half.
DRAINING_TAIL = "and the answer people like is about seven hundred"


def _cross_run_hold(store, clock, progress, **pacing_kwargs):
    """Run *n+1*'s hold, with reply *n* still holding text in its cutter."""
    speaker = DrainingSpeaker(progress)
    speaker.hear(DRAINING_TAIL)
    assert speaker.cutter.buffer == DRAINING_TAIL, "reply n's cutter is holding it"
    # `driven.RunObserver._begin`, at run n+1's `user_message_ack`. Reply n's
    # socket is still speaking; run n+1's has not been opened yet, so nothing
    # will credit `note_emitted` for the whole of this hold.
    progress.reset()
    gateway = BurstGateway([(OPENING, 40), ("Done.", 2)])
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=1.0, **pacing_kwargs), max_tokens=40,
    )
    return gateway, engine, sink, speaker


async def _hold_out_the_cap(engine, clock) -> None:
    for _ in range(5):
        clock.advance(PACING_POLL_S)
        await settle(engine)


@asyncio_test
async def test_the_hold_loop_never_cuts_another_runs_reply(store, clock):
    """**The defect.** Run *n+1*'s hold must not flush reply *n*'s cutter.

    Nothing has been emitted for this run -- its socket has not attached -- so
    there is no speaker of this turn to ask, and the speaker that IS holding
    the hook is finishing somebody else's sentence.
    """
    progress = SpeechProgress()
    gateway, engine, sink, speaker = _cross_run_hold(
        store, clock, progress, hold_flush_stall_only=True
    )
    await engine.submit(Turn(text="hello", client_msg_id="m2"))
    await settle(engine)
    await _hold_out_the_cap(engine, clock)

    assert speaker.flushes == 0, "one run's hold loop cut another run's buffer"
    assert speaker.cutter.buffer == DRAINING_TAIL, "reply n's tail is untouched"
    assert speaker.spoken == [], "reply n's clause was not split at 'about'"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "cap", "the hold still ends, and on its own cap"
    assert gateway.opened == 2, "and the continuation still runs"
    assert sink.reply() == OPENING_ABORTED + "Done."


@asyncio_test
async def test_a_real_stall_is_still_flushed_with_the_knob_on(store, clock):
    """`bench/10/runs/d-paced/BLOCK.md` is real and stays impossible.

    Text held in this run's own cutter, nothing draining, a genuine poll
    interval passing: the engine still asks, the speaker still cuts, and the
    hold is released by the audio rather than by the cap. Narrowing the flush
    to a stall cannot reach this case -- held text IS unspoken text, and the
    socket holding it is the one this turn's `note_emitted` came through.
    """
    opening = "the robot keeps moving through "                 # 31 chars, no marks
    gateway = BurstGateway([(opening, 8), ("the field and stops.", 6)])
    engine, sink, speaker = speaking_engine(
        store, gateway, clock,
        pacing=hold(burst_tokens=8, hold_max_s=4.0, hold_flush_stall_only=True),
        max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert speaker.progress.first_audio_sent is False, "the cutter is holding it all"
    assert speaker.progress.unspoken_chars() == len(opening), "and it is owed"

    for _ in range(3):
        clock.advance(PACING_POLL_S)
        await settle(engine)

    assert speaker.flushes == 1, "the engine asked, once, exactly as with the knob off"
    assert speaker.progress.first_audio_sent is True
    assert gateway.opened == 2, "and the flush, not the cap, released the hold"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "audio_sent"
    assert row["hold_s"] < 4.0
    assert sink.reply() == opening + "the field and stops."
    assert speaker.cutter.buffer == "", "nothing is still held at the end"


@asyncio_test
async def test_the_flush_knob_off_is_todays_flush_byte_for_byte(store, clock):
    """**The default is the shipped behaviour, defect included.**

    The knob is decided by measurement (`bench19-speak`, dry-gap rate and
    clauses per reply, on against off), so until that measurement exists the
    unset path must be the one production is running -- and the sharpest proof
    of that is that the cross-run cut above is still reproducible, in full,
    with the knob unset. `request_flush()` without `owned` is also still the
    unconditional ask that `_stream_paced`'s two waits make.
    """
    assert PacingConfig().hold_flush_stall_only is False, "the dataclass default"
    assert PacingConfig.from_env({}).hold_flush_stall_only is False, "and unset env"
    for off in ("0", "false", "off", "no", ""):
        assert (
            PacingConfig.from_env(
                {"BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY": off}
            ).hold_flush_stall_only
            is False
        )
    for on in ("1", "true", " On "):
        assert (
            PacingConfig.from_env(
                {"BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY": on}
            ).hold_flush_stall_only
            is True
        )

    # A bare `request_flush()` asks whoever holds the hook, with no turn of
    # its own ever having emitted a character -- `_stream_paced`'s two calls,
    # unchanged.
    bare = SpeechProgress()
    asked = DrainingSpeaker(bare)
    asked.hear(DRAINING_TAIL)
    bare.reset()
    assert bare.request_flush() is True, "the unaddressed ask is unchanged"
    assert asked.flushes == 1

    # And end to end: the same cross-run hold as the first case, knob unset.
    progress = SpeechProgress()
    gateway, engine, sink, speaker = _cross_run_hold(store, clock, progress)
    await engine.submit(Turn(text="hello", client_msg_id="m2"))
    await settle(engine)
    await _hold_out_the_cap(engine, clock)

    assert speaker.flushes == 1, "today's behaviour: reply n's cutter is cut"
    assert speaker.cutter.buffer == "", "by a hold loop belonging to another run"
    assert speaker.spoken == [DRAINING_TAIL]
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "cap", "and it bought this run nothing at all"
    assert gateway.opened == 2
    assert sink.reply() == OPENING_ABORTED + "Done."


def test_the_hold_mode_and_its_cap_are_read_from_the_environment():
    assert PacingConfig.from_env({}).mode == "off", "off is still the default"
    assert PacingConfig.from_env({}).hold is False
    assert PacingConfig.from_env({}).hold_max_s == 4.0
    cfg = PacingConfig.from_env(
        {"BRAIN_DECODE_PACING": " First_Clause_Hold ", "BRAIN_FIRST_CLAUSE_HOLD_MAX_S": "2.5"}
    )
    assert (cfg.mode, cfg.hold, cfg.paced, cfg.first_clause) == (
        "first_clause_hold", True, False, False)
    assert cfg.hold_max_s == 2.5
    # The mode is not a paced one, and the paced ones are not the hold.
    for other in ("paced", "paced_first_clause"):
        assert PacingConfig.from_env({"BRAIN_DECODE_PACING": other}).hold is False
    # A typo is `off`: it must not turn an experiment on in front of a person.
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "hold"}).mode == "off"
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "first-clause-hold"}).mode == "off"
    assert PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_HOLD_MAX_S": "soon"}).hold_max_s == 4.0
    assert PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_HOLD_MAX_S": "-1"}).hold_max_s == 0.0


def test_the_abort_and_its_fallback_are_read_from_the_environment():
    """The one knob that turns the abort off without turning the mode off."""
    base = PacingConfig.from_env({})
    assert base.hold_abort is True, "the abort is the mode as specified"
    assert base.hold_request1_tokens == 16
    assert base.request1_max_tokens == base.burst_tokens == 40, (
        "with the abort on, request 1's ceiling is the burst size"
    )
    off = PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_ABORT": "0"})
    assert off.hold_abort is False
    assert off.request1_max_tokens == 16, "the fallback is sized, not a ceiling"
    for falsy in ("false", "off", "no", "0", ""):
        assert PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_ABORT": falsy}).hold_abort is False
    assert PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_ABORT": "1"}).hold_abort is True
    sized = PacingConfig.from_env(
        {"BRAIN_FIRST_CLAUSE_ABORT": "0", "BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS": "24"}
    )
    assert (sized.hold_request1_tokens, sized.request1_max_tokens) == (24, 24)
    junk = PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS": "soon"})
    assert junk.hold_request1_tokens == 16
    clamped = PacingConfig.from_env({"BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS": "0"})
    assert clamped.hold_request1_tokens == 1, "a request for nothing is a request for one"


# --------------------------------------------------------------------------
# the mode is observable on a RUNNING brain (task 11 addendum, the flip)
# --------------------------------------------------------------------------
#
# The flip to `first_clause_hold` was made by setting the env key and
# restarting, and nothing about the started process said which mode it was in:
# the start-up line was logged only for the two burst-loop modes, `/health` did
# not carry the knob at all, and the `decode_pacing` ledger row is written per
# paced turn -- which a text-only probe session never produces, because with no
# `SpeechProgress` attached it takes the continuous path
# (`engine.py:677`, and `test_a_session_with_no_speaker_takes_the_continuous_path`
# above). So a brain in the hold mode was indistinguishable from a brain with
# pacing off. These two tests are that gap closed.


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, "turn: decode_pacing=off"),
        ({"BRAIN_DECODE_PACING": "typo"}, "turn: decode_pacing=off"),
        (
            {"BRAIN_DECODE_PACING": "paced"},
            "turn: decode_pacing=paced (burst 40 tokens, buffer 6.0 s at 15 chars/s)",
        ),
        (
            {"BRAIN_DECODE_PACING": "paced_first_clause"},
            "turn: decode_pacing=paced_first_clause "
            "(burst 40 tokens, buffer 6.0 s at 15 chars/s)",
        ),
        (
            {"BRAIN_DECODE_PACING": "first_clause_hold"},
            "turn: decode_pacing=first_clause_hold "
            "(request 1 40 tokens, abort on, hold 4.0 s max, release poll)",
        ),
        (
            {
                "BRAIN_DECODE_PACING": "first_clause_hold",
                "BRAIN_FIRST_CLAUSE_RELEASE": "event",
            },
            "turn: decode_pacing=first_clause_hold "
            "(request 1 40 tokens, abort on, hold 4.0 s max, release event)",
        ),
        (
            {
                "BRAIN_DECODE_PACING": "first_clause_hold",
                "BRAIN_FIRST_CLAUSE_ABORT": "0",
                "BRAIN_FIRST_CLAUSE_HOLD_MAX_S": "2.5",
            },
            "turn: decode_pacing=first_clause_hold "
            "(request 1 16 tokens, abort off, hold 2.5 s max, release poll)",
        ),
    ],
)
def test_every_mode_names_itself_in_one_start_up_line(caplog, env, expected):
    """`off` included: an absent line is not evidence of a mode."""
    from brain.app import log_decode_pacing

    with caplog.at_level("INFO", logger="brain.app"):
        log_decode_pacing(PacingConfig.from_env(env))
    lines = [r.getMessage() for r in caplog.records if r.name == "brain.app"]
    assert lines == [expected]


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        (
            {},
            {
                "mode": "off",
                "hold_max_s": 4.0,
                "abort": True,
                "request1_max_tokens": 40,
                "release": "poll",
                "greeting_bound_k": 3,
                "greeting_bound_floor_chars": 120,
            },
        ),
        (
            {"BRAIN_DECODE_PACING": "first_clause_hold"},
            {
                "mode": "first_clause_hold",
                "hold_max_s": 4.0,
                "abort": True,
                "request1_max_tokens": 40,
                "release": "poll",
                "greeting_bound_k": 3,
                "greeting_bound_floor_chars": 120,
            },
        ),
        (
            {
                "BRAIN_DECODE_PACING": "first_clause_hold",
                "BRAIN_FIRST_CLAUSE_ABORT": "0",
                "BRAIN_FIRST_CLAUSE_HOLD_MAX_S": "2.5",
                "BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS": "12",
            },
            {
                "mode": "first_clause_hold",
                "hold_max_s": 2.5,
                "abort": False,
                "request1_max_tokens": 12,
                "release": "poll",
                "greeting_bound_k": 3,
                "greeting_bound_floor_chars": 120,
            },
        ),
        (
            {
                "BRAIN_DECODE_PACING": "first_clause_hold",
                "BRAIN_FIRST_CLAUSE_RELEASE": "event",
            },
            {
                "mode": "first_clause_hold",
                "hold_max_s": 4.0,
                "abort": True,
                "request1_max_tokens": 40,
                "release": "event",
                "greeting_bound_k": 3,
                "greeting_bound_floor_chars": 120,
            },
        ),
        (
            {
                "BRAIN_DECODE_PACING": "first_clause_hold",
                "BRAIN_PACING_GREETING_BOUND_K": "2",
                "BRAIN_PACING_GREETING_BOUND_FLOOR_CHARS": "200",
            },
            {
                "mode": "first_clause_hold",
                "hold_max_s": 4.0,
                "abort": True,
                "request1_max_tokens": 40,
                "release": "poll",
                "greeting_bound_k": 2,
                "greeting_bound_floor_chars": 200,
            },
        ),
    ],
)
def test_health_reports_the_decode_path_the_process_is_on(env, expected):
    """`/health` answers "which decode path is this brain on" with no turn."""
    import pathlib

    from brain.app import Brain, Config

    repo = pathlib.Path(__file__).resolve().parents[2]
    brain = Brain(
        Config(prompts_root=str(repo / "prompts"), pacing=PacingConfig.from_env(env))
    )
    assert brain.health()["decode_pacing"] == expected


# --------------------------------------------------------------------------
# 12. `BRAIN_FIRST_CLAUSE_RELEASE`: the hold wakes on the mark, not on the poll
#     (task 12, the peer's bounded item; `bench/12/ttft/ANALYSIS.md`)
# --------------------------------------------------------------------------
#
# What the addendum's arm measured, and why this knob exists. Request 2's own
# TTFT is 627-776 ms (p50 681), not the 1.199 s the arm table's `TTFT` column
# shows -- that column is the turn's `send -> first delta`, and 812-840 ms of
# it is the tier B floor classifier that runs BEFORE Tier A is asked anything
# (`bench/11/addendum/runs/*/ledger-audit.txt`, the `tier=b` rows). Of the 681
# ms, ~96 ms is fixed and ~237 ms is the ~480-token uncached tail at the rate
# 21 quiet requests fit (0.49 ms/token); the remaining ~348 ms is the TTS
# holding the same GPU, which the same files price directly -- the two
# CONTINUOUS-arm requests that happened to be issued while the previous
# reply's audio was still being synthesised cost 762 and 800 ms against
# 302-349 ms for the other ten.
#
# The reply's single longest gap in text arriving at the Pi is exactly
# `hold_s` + request 2's TTFT, on all nine aborted requests, to within 6 ms
# (1.27-3.54 s, p50 1.68). `0.046-0.246 s` of that (p50 0.213) is this poll:
# the ledger audit puts request 2's start that far after the `first_audio`
# mark on every one of them. `event` is that interval, and only that
# interval.


def _progress_waiters(progress: SpeechProgress) -> int:
    """How many first-audio waiters the speaker is holding. A leak check."""
    return len(progress._audio_waiters)  # noqa: SLF001 - the leak is the point


def test_the_hold_release_mode_is_read_from_the_environment():
    """`poll` is the default, and a typo is `poll` rather than an experiment."""
    base = PacingConfig.from_env({})
    assert base.hold_release == "poll", "the measured behaviour is the default"
    assert base.hold_release_event is False
    on = PacingConfig.from_env(
        {"BRAIN_DECODE_PACING": "first_clause_hold", "BRAIN_FIRST_CLAUSE_RELEASE": " Event "}
    )
    assert (on.hold_release, on.hold_release_event) == ("event", True)
    for junk in ("first_audio", "first_frames:8", "1", "", "poll "):
        cfg = PacingConfig.from_env(
            {"BRAIN_DECODE_PACING": "first_clause_hold", "BRAIN_FIRST_CLAUSE_RELEASE": junk}
        )
        assert cfg.hold_release == "poll", junk
    # A knob for a mode that is OFF must not read as on anywhere: only
    # `first_clause_hold` has a hold to release.
    for mode in ("off", "paced", "paced_first_clause"):
        cfg = PacingConfig.from_env(
            {"BRAIN_DECODE_PACING": mode, "BRAIN_FIRST_CLAUSE_RELEASE": "event"}
        )
        assert cfg.hold_release == "event", "the knob is read"
        assert cfg.hold_release_event is False, f"but {mode} has no hold to release"


@asyncio_test
async def test_the_polling_hold_waits_out_the_interval_after_the_audio_mark(store, clock):
    """The shipped path, stated so the knob's effect is a difference and not a
    claim: with `poll`, marking the audio does NOT release the hold -- the wait
    is still asleep and only the next 0.25 s poll reads the flag.

    This is the 0.046-0.246 s (p50 0.213) the addendum measured between the
    `first_audio` mark and request 2's start on all nine aborted requests.
    """
    gateway = BurstGateway([(OPENING, 40), ("Done.", 6)], prompt=1000)
    progress = SpeechProgress()
    engine, _sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1

    progress.note_first_audio_sent()
    await settle(engine)
    assert gateway.opened == 1, "the wait is asleep; the mark alone does not reach it"
    assert _progress_waiters(progress) == 0, "and `poll` registers no waiter at all"

    clock.advance(PACING_POLL_S)
    await settle(engine)
    assert gateway.opened == 2, "the next poll is what releases it"
    assert _pacing_rows(store)[-1]["hold_release_mode"] == "poll"


@asyncio_test
async def test_the_event_release_submits_the_continuation_on_the_audio_mark(store, clock):
    """`BRAIN_FIRST_CLAUSE_RELEASE=event`: the same wait, woken by the mark.

    The clock does not move between the mark and the continuation, which is
    the whole knob -- the interval the addendum measured is gone and nothing
    else about the mode changed: the same abort, the same one continuation,
    the same `hold_release: audio_sent`.
    """
    rest = "It should not take long at all."
    gateway = BurstGateway([(OPENING, 40), (rest, 6)], prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0, hold_release="event"), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1, "request 1 still ends at the clause"
    assert gateway.sent[0] == OPENING_ABORTED
    assert _progress_waiters(progress) == 1, "one waiter for the whole wait, not one per poll"

    at = clock.now()
    progress.note_first_audio_sent()
    await settle(engine)

    assert clock.now() == at, "the clock never moved: the mark is what released it"
    assert gateway.opened == 2, "the continuation is submitted on the mark"
    assert gateway.prefixes() == [None, OPENING_ABORTED]
    assert sink.reply() == OPENING_ABORTED + rest
    row = _pacing_rows(store)[-1]
    assert (row["requests"], row["abort_used"]) == (2, True)
    assert row["hold_release"] == "audio_sent", "WHY it ended is unchanged"
    assert row["hold_release_mode"] == "event", "HOW it noticed is the new field"
    assert row["hold_s"] == 0.0, "no poll interval was spent waiting"
    assert _progress_waiters(progress) == 0, "and the waiter is not left on the speaker"


@asyncio_test
async def test_the_event_release_still_ends_on_the_cap(store, clock):
    """The safety net is not a poll-mode feature. A speaker that never reports
    audio still gets its continuation at `hold_max_s`, and the row still says
    `cap` -- `event` adds a way to wake early, it does not remove the others.
    """
    gateway = BurstGateway([(OPENING, 40), ("Done.", 6)], prompt=1000)
    progress = SpeechProgress()
    engine, _sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=1.0, hold_release="event"), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1

    for _ in range(5):
        clock.advance(PACING_POLL_S)
        await settle(engine)

    assert gateway.opened == 2, "the cap released it with no audio at all"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "cap"
    assert row["hold_release_mode"] == "event"
    assert _progress_waiters(progress) == 0, "the wait discards its waiter on every exit"


@asyncio_test
async def test_the_event_release_still_gives_up_when_the_session_goes(store, clock):
    """`no_session` is untouched too: the hook the wait started on stopped
    being the session's, so waiting longer is waiting on speech nobody will
    produce. The waiter goes with it.
    """
    gateway = BurstGateway([(OPENING, 40), ("Done.", 6)], prompt=1000)
    progress = SpeechProgress()
    sink = Sink()
    engine = RunEngine(
        # TASK 48 PART B: the route is off here -- these hold the depth-1
        # QUEUE, which is still every non-continuation's path. The route's own
        # behaviour is `tests/rules/test_turn_route.py`.
        merge_window_s=0.0,
        store=store, gateway=gateway, broadcast=sink, clock=clock,
        speech_progress=VanishingLookup(progress, alive=1),
        pacing=hold(burst_tokens=40, hold_max_s=4.0, hold_release="event"),
        max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "the socket went; the continuation ran at once"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == "no_session"
    assert row["hold_release_mode"] == "event"
    assert _progress_waiters(progress) == 0


@asyncio_test
async def test_an_audio_mark_that_beats_the_wait_releases_it_anyway(store, clock):
    """The race the latch is for: the first audio is marked BEFORE the hold
    starts waiting on it -- a very short clause whose frames are out before
    the abort has been processed. `add_first_audio_waiter` answers "already
    sent", the loop's own check releases on its first pass, and no waiter is
    left behind for the next turn to trip over.
    """
    gateway = BurstGateway([(OPENING, 40), ("Done.", 6)], prompt=1000)
    progress = SpeechProgress()
    progress.note_first_audio_sent()
    engine, _sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0, hold_release="event"), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "the audio was already out; nothing was waited for"
    row = _pacing_rows(store)[-1]
    assert (row["hold_release"], row["hold_s"]) == ("audio_sent", 0.0)
    assert _progress_waiters(progress) == 0


def test_the_speaker_fires_its_first_audio_waiters_once_and_drops_them():
    """`SpeechProgress`, on its own. The callback runs on whichever task marks
    the audio -- the one that is about to send the first PCM frame -- so it is
    called exactly once, never again on a second mark, and a raising waiter
    does not cost the audio its frame.
    """
    progress = SpeechProgress()
    calls: list[str] = []
    assert progress.add_first_audio_waiter(lambda: calls.append("a")) is False
    assert progress.add_first_audio_waiter(lambda: calls.append("b")) is False

    def boom() -> None:
        calls.append("boom")
        raise RuntimeError("a broken waiter")

    assert progress.add_first_audio_waiter(boom) is False
    progress.note_first_audio_sent()
    assert calls == ["a", "b", "boom"], "every waiter ran, the raising one included"
    assert progress.first_audio_sent is True

    progress.note_first_audio_sent()
    assert calls == ["a", "b", "boom"], "a second mark fires nothing: they were dropped"

    # After the mark, registering is answered rather than queued.
    assert progress.add_first_audio_waiter(lambda: calls.append("late")) is True
    assert calls == ["a", "b", "boom"], "and the late waiter was not called either"

    # `reset` is a new turn: the flag goes and any waiter goes with it.
    progress.reset()
    assert progress.first_audio_sent is False
    kept: list[str] = []
    assert progress.add_first_audio_waiter(lambda: kept.append("next")) is False
    progress.reset()
    progress.note_first_audio_sent()
    assert kept == [], "reset dropped it, so the next turn's mark found nothing"


def test_a_discarded_waiter_is_never_called_and_discarding_twice_is_fine():
    """The wait's `finally` runs on every exit, including the ones that never
    slept, so `discard` has to tolerate a waiter that already fired.
    """
    progress = SpeechProgress()
    calls: list[str] = []

    def wake() -> None:
        calls.append("x")

    progress.add_first_audio_waiter(wake)
    progress.discard_first_audio_waiter(wake)
    progress.discard_first_audio_waiter(wake)
    progress.note_first_audio_sent()
    assert calls == [], "a discarded waiter is not woken"



# --------------------------------------------------------------------------
# Task 13 E.14, defect D-E2, on the hold path
#
# `first_clause_hold` is two full requests, and request 2 resumes through
# `continue_final_message` -- which is supposed to make a re-say impossible,
# because the model is handed its own half-finished sentence rather than a
# fresh turn. The tool loop is where it was actually seen (E.13.2 item 1, and
# `tests/rules/test_run_engine.py`), but the hold path is the one that reaches
# the speaker, so the guard covers it too and this is that shape:
#
#     request 1  yields the clause, and is aborted at it
#     request 2  yields the WHOLE reply again, clause included
#     the Pi     sees the reply once
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_continuation_that_re_says_the_clause_is_spoken_once(store, clock):
    """D-E2. Everything decoded is still emitted -- once."""
    rest = "It should not take long at all."
    gateway = BurstGateway([(OPENING, 40), (OPENING_ABORTED + rest, 6)], prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=400,
    )
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert sink.reply() == OPENING_ABORTED, "request 1's clause, as always"

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    assert gateway.opened == 2, "the same two requests the mode always makes"
    assert gateway.prefixes() == [None, OPENING_ABORTED]
    assert sink.reply() == OPENING_ABORTED + rest, "the reply, once"
    assert sink.reply().count(OPENING_CLAUSE) == 1
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    final = store.query("turns", where={"run_id": run_id, "role": "assistant"})[-1]
    assert final["text"] == OPENING_ABORTED + rest, "and once in the store"
    row = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
           if (r["json"] or {}).get("event") == "echo_suppressed"]
    assert len(row) == 1 and row[0]["chars"] == len(OPENING_ABORTED)


@asyncio_test
async def test_an_ordinary_hold_continuation_is_byte_identical(store, clock):
    """And a continuation that resumes MID-SENTENCE -- which is what
    `continue_final_message` normally produces, and what the paced path
    produces on every burst -- is emitted exactly as it arrives, leading
    space and all."""
    rest = " and here is the rest of it."
    aborted = abort_point(OPENING, 3)
    gateway = BurstGateway([(OPENING, 40), (rest, 6)], prompt=1000, chunk=3)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress,
        pacing=hold(burst_tokens=40, hold_max_s=4.0), max_tokens=400,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    assert sink.reply() == aborted + rest
    tail = "".join(f["text"] for f in sink.of("assistant_delta"))[len(aborted):]
    assert tail == rest, "not one character of it moved"
    assert [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if (r["json"] or {}).get("event") == "echo_suppressed"] == []


# ---------------------------------------------------------------------------
# Task 26: the reasoning parser's leaked `</think>` must never be spoken
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        # Task 25 Part E.4, measured verbatim off the 100k prompt.
        ("48273.</think>The calibration constant is 48273.",
         "48273.The calibration constant is 48273."),
        ("<think>", ""),
        ("</think>", ""),
        ("</THINK >", ""),
        ("plain text, no tags", "plain text, no tags"),
        ("", ""),
    ],
)
def test_reasoning_tags_are_stripped_before_the_clause_cut(raw, expected):
    """`--reasoning-parser deepseek_v4` leaks a bare closing tag into `content`
    even with `chat_template_kwargs {"thinking": false}` (task 25 Part E.4).

    Nothing else in the brain strips angle-bracket markup, so left in it is
    SPOKEN -- and under `first_clause_hold` it lands in the first audio chunk,
    which is the chunk task 26 Part D times and the one Ryan hears first.
    """
    from brain.gateway_voice.tts import strip_reasoning_tags

    assert strip_reasoning_tags(raw) == expected


def test_a_reasoning_tag_split_across_stream_frames_is_still_stripped():
    """The strip runs on the ACCUMULATED hold buffer, not per frame.

    A streamed tag arrives in pieces (`</thi` then `nk>`), so it is only whole
    once the buffer holds both halves. This is why the call sits on
    `self._hold + text` in `session.py` `on_tts` rather than inside
    `shape_text`, which runs after the cut.
    """
    from brain.gateway_voice.tts import strip_reasoning_tags

    held = ""
    for frame in ("Answer is 42.", "</thi", "nk>", " Next clause."):
        held = strip_reasoning_tags(held + frame)
    assert "think" not in held
    assert held == "Answer is 42. Next clause."


# ---------------------------------------------------------------------------
# Task 28: the first cut's CHARACTER floor -- turn 2's 815 ms of silence
# ---------------------------------------------------------------------------
#
# Run `r8a8a7a3760f4` turn 2 (2026-09-11T04:36Z) had a 1,338 ms audio gap.
# The per-chunk TTS trace decomposes it: transport clear (max send lag 2.51 ms
# over 90 chunks), synthesis a flat ~560 ms floor on every clause, and one
# anomaly -- 815.6 ms of Tier A decode-wait before clause 2, which matches the
# 815 ms the audio budget predicts to 0.4 ms. The reply opened with the
# vocative "Ryan." (`bench/28/gx10-1/partE-ryan/21-pi-journal-masked.txt`), and
# `_first_boundary` returned on ANY sentence mark unconditionally, so clauses 1
# and 2 were 5 and 1 characters: 1,120 ms of audio at 24 kHz/16-bit mono that
# cost 1,109 ms to synthesise, i.e. the Pi starts speaking with no reserve and
# starves while the next 85-char clause decodes. Ryan's ruling is that the
# vocative is "fine if it's a deliberate model choice", so `first_min_chars`
# moves only WHERE the cut falls -- never what is spoken, which is what
# `test_the_first_cut_floor_never_changes_the_spoken_text` is here to hold.


#: Openings that reproduce turn 2's shape: a mark inside the first six chars.
STARVING_OPENINGS = [
    "Oooh! ! Here is the rest of the reply for you.",
    "Ryan. I can help with that, sure.",
]

#: Five reply openings, one per boundary the first cut can hit.
FLOOR_CORPUS = [
    # The vocative that starved turn 2.
    "Ryan. I can take a look at that for you right now, if you like.",
    # An interjection: the same shape, one word.
    "Oh! That is a good question, and here is the answer to it.",
    # A short acknowledgement.
    "Yes. That is exactly right, and here is why it works.",
    # A long first sentence with no early mark at all.
    "The quick brown fox jumped over the extremely lazy dog and kept on running for a while.",
    # Clause marks only: the eight-word floor, not the character floor, rules.
    "Well, I think so, and then some more words after that, plenty of them and more still",
]


def cut_all(text: str, **kwargs) -> list[str]:
    """Every clause one reply is cut into: the stream, then its flush."""
    cutter = ClauseCutter(**kwargs)
    return cutter.feed(text) + cutter.flush()


@pytest.mark.parametrize("text", STARVING_OPENINGS)
def test_the_first_cut_floor_defaults_to_todays_behaviour(text):
    """`FIRST_CUT_MIN_CHARS` is 0, so an unset knob changes nothing.

    Both openings still cut at the mark five characters in -- exactly what
    turn 2 did. This test is the regression guard on the default, not an
    endorsement of it: a deployment sets the knob to stop the starve.
    """
    assert cut_all(text)[0] == text[:5]
    assert len(cut_all(text)[0]) == 5
    # And the floor named explicitly as its default is the same cut.
    assert cut_all(text, first_min_chars=FIRST_CUT_MIN_CHARS) == cut_all(text)


@pytest.mark.parametrize("text", STARVING_OPENINGS)
def test_the_first_cut_floor_pushes_the_opening_past_the_starve(text):
    """Floor 20: the five-character mark is skipped and the scan takes a later
    one, so the first clause carries enough audio to cover the next decode."""
    first = cut_all(text, first_min_chars=20)[0]
    assert len(first) >= 20, first
    # The floor moved the cut, it did not invent one: the clause still ends on
    # a real boundary the cutter found in the text.
    assert text.startswith(first)


@pytest.mark.parametrize("text", FLOOR_CORPUS)
@pytest.mark.parametrize("floor", [0, 20])
def test_the_first_cut_floor_never_changes_the_spoken_text(text, floor):
    """The property Ryan asked to be CHECKED: the floor moves cut positions
    only. What the Pi speaks, concatenated, is still the reply.

    The invariant is asserted in its whitespace-normalised form, and that is
    the correct form rather than a weakened one: `_cut` takes the clause as
    `self.buffer[: index + 1].strip()`, so the run of whitespace that sat
    *between* two clauses is deliberately dropped -- it is a cut point, not
    speech. Byte-exact reconstruction is therefore impossible by design at any
    floor, including 0, so demanding it would only prove the strip exists. What
    must hold, and what is asserted here, is that the sequence of spoken
    characters is identical: every non-space character, in order, with runs of
    whitespace collapsed to one space. If the floor ever dropped, duplicated or
    reordered a character, this fails.
    """
    clauses = cut_all(text, first_min_chars=floor)
    spoken = " ".join(" ".join(clauses).split())
    assert spoken == " ".join(text.split())


def test_a_reply_shorter_than_the_floor_is_still_spoken():
    """"Yes." never reaches a 20-character floor, so no cut fires -- and the
    flush at the end of the run still emits it. The floor can withhold a cut;
    it can never swallow text."""
    cutter = ClauseCutter(first_min_chars=20)
    assert cutter.feed("Yes.") == [], "the floor withholds the cut"
    assert cutter.flush() == ["Yes."], "and the end of the run releases it"


def test_the_forced_cut_still_fires_when_the_floor_is_never_reached():
    """The floor cannot hang a stream. When `_first_boundary` finds no legal
    boundary at all, `_cut` still forces one at `first_max_chars` -- the same
    path a reply with no punctuation has always taken."""
    # No mark anywhere, floor far past the forced cut.
    run_on = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike"
    first = cut_all(run_on, first_min_chars=500)[0]
    assert 0 < len(first) <= FIRST_CUT_MAX_CHARS
    assert run_on.startswith(first)

    # And with turn 2's own shape: the period at five characters is below the
    # floor and is skipped, no later mark ever arrives, and the forced cut is
    # what releases the audio. This is the case that would hang if `continue`
    # were the whole story.
    starving = "Ryan. " + run_on
    first = cut_all(starving, first_min_chars=500)[0]
    assert 0 < len(first) <= FIRST_CUT_MAX_CHARS
    assert first.startswith("Ryan. alpha")


@asyncio_test
async def test_the_first_cut_floor_knob_reaches_the_cutter():
    """A knob that does not reach the object is the failure mode task 28 spent
    an hour proving about the other two. So: environment to `VoiceConfig` to
    the `ClauseCutter` the session actually feeds."""
    from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    config = VoiceConfig.from_env({"BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS": "20"})
    assert config.tts_first_cut_min_chars == 20

    async def send_json(_payload):
        pass

    async def send_bytes(_payload):
        pass

    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=config,
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(),
    )
    assert session._cutter.first_min_chars == 20
    # The unset environment is still byte-identical to today.
    assert VoiceConfig.from_env({}).tts_first_cut_min_chars == FIRST_CUT_MIN_CHARS


# ---------------------------------------------------------------------------
# Task 29 Part A: the opening clause's floor, where the opening is CUT
# ---------------------------------------------------------------------------
#
# fd29951 put a character floor on the SESSION cutter. Under
# `first_clause_hold` -- the mode the robot runs -- that cutter never sees the
# opening: `engine._one_request` aborts request 1 on the delta that completes
# `pacing.cut_at_first_clause`'s boundary, and that call built a bare
# `ClauseCutter()` at floor 0. With `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS=20`
# live, the opener came back at 7 characters in three runs of three
# (`docs/results/28-qwen-single-box.md` G): the knob was real and the path was
# not. Task 29's rule, and the reason for the source scan below: "a knob is
# verified when a live trace shows it decided the thing at every site that can
# decide it, not when it reaches one site and a config object agrees."
#
# The floor is expressed in SECONDS here and not in characters, because what
# it has to cover is a wait (the hold, plus the continuation's first token,
# plus one synthesis) and a fixed character count is a race against a
# continuation whose tail lengthens with every sample.

#: Task 29 Part A item 5's reply, verbatim: a vocative that starves, and a
#: real clause boundary 42 characters in.
FLOOR_REPLY = "Ryan. I think the answer is in the garden, near the shed."
#: What a 20-character floor cuts, and what floor 0 cuts.
FLOOR_CLAUSE = "Ryan. I think the answer is in the garden,"
FLOOR_CLAUSE_ZERO = "Ryan."


def test_the_floor_is_the_fits_lower_bound_and_the_property_is_the_only_arithmetic():
    """Results 29, fitted 2026-09-11 over 833 clauses::

        audio_ms = 697.80 + 60.146 * spoken_chars      (p5 residual -913.9)
        n        = ceil((min_s * 1000 - (a + p5)) / b)

    At `min_s = 2.0` that is `(2000 - (697.80 - 913.9)) / 60.146 = 2216.1 /
    60.146 = 36.845`, so **37 characters** -- the number this test exists to
    pin, and the arithmetic spelled out beside it so a changed constant cannot
    quietly change the answer.

    Three values feed it and all three move the answer, which is what makes
    this a conversion and not a knob; `chars_per_s` no longer does, which is
    the half of the change that had to happen at the same time as the spoken
    count or it would have halved the floor.
    """
    a, b, p5 = 697.80, 60.146, -913.9
    assert (a, b, p5) == (
        DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED,
        DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR,
        DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL,
    ), "the fit, as shipped"
    print(f"2000 - ({a} + {p5}) = {2000.0 - (a + p5)}")
    print(f"{2000.0 - (a + p5)} / {b} = {(2000.0 - (a + p5)) / b}")
    assert (2000.0 - (a + p5)) / b == pytest.approx(36.845, abs=0.001)
    assert PacingConfig(first_clause_min_s=2.0).first_clause_min_chars == 37

    # The three landmarks the brief names, from the same expression.
    mean = PacingConfig(first_clause_min_s=2.0, first_clause_audio_ms_p5_residual=0.0)
    assert mean.first_clause_min_chars == 22, "the fit's MEAN: 21.65, and a floor half the time"
    retired = PacingConfig(
        first_clause_min_s=2.0,
        first_clause_audio_ms_fixed=0.0,
        first_clause_audio_ms_p5_residual=0.0,
        first_clause_audio_ms_per_char=1000.0 / 15.0,
    )
    assert retired.first_clause_min_chars == 30, "the retired constant, reproduced from the fit"
    print("lower bound 37, mean 22, retired chars_per_s 30")

    # Rounded UP: a floor that lands between two characters buys the longer
    # clause, because the shorter one is what failed to cover the decode.
    assert PacingConfig(first_clause_min_s=1.0).first_clause_min_chars == 21  # 20.219
    assert PacingConfig(first_clause_min_s=3.0).first_clause_min_chars == 54  # 53.47

    # `chars_per_s` is retired FROM THIS PATH and from nowhere else: it no
    # longer moves the floor, and it still sizes the unspoken buffer.
    for rate in (1.0, 10.0, 15.0, 20.0):
        assert PacingConfig(first_clause_min_s=2.0, chars_per_s=rate).first_clause_min_chars == 37
    assert SpeechProgress(chars_per_s=15.0).unspoken_seconds() == 0.0

    # And the fit reaches the CUT, not just the config: same seconds, two
    # slopes, two different opening clauses out of the same reply.
    fast = PacingConfig(first_clause_min_s=2.0, first_clause_audio_ms_per_char=100.0)
    slow = PacingConfig(first_clause_min_s=2.0, first_clause_audio_ms_per_char=1000.0)
    assert (fast.first_clause_min_chars, slow.first_clause_min_chars) == (23, 3)
    assert cut_at_first_clause(FLOOR_REPLY, fast.first_clause_min_chars)[0].strip() == FLOOR_CLAUSE
    assert (
        cut_at_first_clause(FLOOR_REPLY, slow.first_clause_min_chars)[0].strip()
        == FLOOR_CLAUSE_ZERO
    )


# ---------------------------------------------------------------------------
# Results 29: the floor is measured on what is SPOKEN, not on what was written
# ---------------------------------------------------------------------------
#
# Run `r9823dacd9764` (2026-09-11): the turn engine counted 78 characters into
# the opening-clause floor and the speaker received 15. Sixty-three were tags
# and whitespace, eighteen of them a single `[EMOTION:thinking]`. Tags buy no
# audio, so a floor that counts them buys none either -- it was spending a
# budget in one currency and paying in another.
#
# The tag block below is 63 characters, exactly what the run carried, with
# `[EMOTION:thinking]`'s 18 among them. The trace records the two lengths and
# not the text, so the text is reconstructed to that shape rather than quoted:
# `test_tonights_head_is_the_measured_shape` pins 78 and 15 to the character.

#: 63 characters of tags and newlines. Not one of them reaches the speaker.
TONIGHTS_TAGS = "[EMOTION:thinking]\n[LOOK:ryan]\n[FACE_TRACKING:on]\n[DANCE:sway]\n"
#: The head as the engine counted it: 78 raw characters, 15 spoken.
TONIGHTS_HEAD = TONIGHTS_TAGS + "Ryan. Honestly,"
#: The same tag block in front of the reply the floor tests already use, so
#: the two halves of the defect can be read against a cut that is already
#: pinned: `FLOOR_CLAUSE_ZERO` is the starve, `FLOOR_CLAUSE` is the fix.
TAGGED_FLOOR_REPLY = TONIGHTS_TAGS + FLOOR_REPLY


def test_tonights_head_is_the_measured_shape():
    """78 and 15, to the character, and 18 of the difference in one tag."""
    print(f"raw={len(TONIGHTS_HEAD)} spoken={spoken_len(TONIGHTS_HEAD, head=True)} "
          f"tags+space={len(TONIGHTS_HEAD) - spoken_len(TONIGHTS_HEAD, head=True)}")
    assert len(TONIGHTS_HEAD) == 78
    assert spoken_len(TONIGHTS_HEAD, head=True) == 15
    assert len(TONIGHTS_HEAD) - spoken_len(TONIGHTS_HEAD, head=True) == 63
    assert len("[EMOTION:thinking]") == 18
    assert "[EMOTION:thinking]" in TONIGHTS_TAGS


def test_the_engine_cutter_floors_on_the_spoken_characters():
    """The turn engine cuts RAW model text, so the floor has to measure the
    STRIPPED length of the candidate head or the tags spend it.

    The head up to the vocative's full stop is 68 raw characters and 5 spoken.
    At a 37-character floor the raw length clears it and the spoken length does
    not, so this text is the whole defect in one line: before the change the
    floor was satisfied by `[EMOTION:thinking]` and cut "Ryan.".
    """
    floor = PacingConfig(first_clause_min_s=2.0).first_clause_min_chars
    assert floor == 37
    to_the_period = TONIGHTS_TAGS + "Ryan."
    print(f"candidate head: raw={len(to_the_period)} spoken="
          f"{spoken_len(to_the_period, head=True)} floor={floor}")
    assert len(to_the_period) == 68 >= floor, "raw: the tags clear the floor on their own"
    assert spoken_len(to_the_period, head=True) == 5 < floor, "spoken: five characters of audio"

    head, tail = cut_at_first_clause(TAGGED_FLOOR_REPLY, floor)
    print(f"floored cut: {head!r}")
    print(f"   raw={len(head)} spoken={spoken_len(head, head=True)}")
    assert head + tail == TAGGED_FLOOR_REPLY, "and nothing is lost or duplicated"
    assert spoken_len(head, head=True) >= floor, "the floor bought the audio it was set for"
    assert strip_tags(head, head=True).strip() == FLOOR_CLAUSE
    assert strip_tags(head, head=True).strip() != FLOOR_CLAUSE_ZERO

    # The same text with the floor unset is still the vocative: the change is
    # in WHAT is counted, not in where the boundaries are.
    bare, _ = cut_at_first_clause(TAGGED_FLOOR_REPLY, 0)
    print(f"unfloored cut: {bare!r}")
    assert strip_tags(bare, head=True).strip() == FLOOR_CLAUSE_ZERO


def test_the_session_cutter_floors_on_the_spoken_characters_too():
    r"""The session cutter is handed text `parse_tags` has already stripped, so
    its tags are gone -- but the whitespace they left behind is not, and that
    whitespace is not audio either.

    `[EMOTION:thinking]` on its own line leaves the newline: the head the
    session weighs is "\n\n\n\nRyan.", 9 raw characters and 5 spoken. A
    7-character floor is cleared by the raw count and not by the spoken one,
    which is the same defect one layer down.
    """
    speech = strip_tags(TAGGED_FLOOR_REPLY, head=True)
    to_the_period = speech[: speech.index(".") + 1]
    print(f"session head: {to_the_period!r} raw={len(to_the_period)} "
          f"spoken={spoken_len(to_the_period)}")
    assert (len(to_the_period), spoken_len(to_the_period)) == (9, 5)

    at_seven = cut_all(speech, first_min_chars=7)
    print(f"floor 7: {at_seven}")
    assert at_seven[0] != FLOOR_CLAUSE_ZERO, "the four newlines do not buy the floor"
    assert at_seven[0] == FLOOR_CLAUSE
    # Below the spoken length the mark is a boundary again, so the floor is a
    # floor on audio and not a blanket ban on a short opening.
    assert cut_all(speech, first_min_chars=5)[0] == FLOOR_CLAUSE_ZERO


@pytest.mark.parametrize("text", [TONIGHTS_HEAD, TAGGED_FLOOR_REPLY])
def test_the_unset_floor_is_todays_cut_on_tagged_text_too(text):
    """Requirement 6, on the texts the change is about: floor 0 is the cut it
    is today, byte for byte, whatever the fit's three values say."""
    assert PacingConfig.from_env({}).first_clause_min_chars == 0
    assert cut_at_first_clause(text, 0) == cut_at_first_clause(text)
    assert cut_all(text, first_min_chars=0) == cut_all(text)
    head, tail = cut_at_first_clause(text)
    assert head + tail == text


def test_the_fit_reaches_the_cut_from_the_environment():
    """Trap 1, the one task 28 shipped: a knob that reaches a config object and
    not the deciding code. So this goes env -> `PacingConfig` -> the CUT, and
    the two arms differ only in the three `BRAIN_FIRST_CLAUSE_AUDIO_MS_*`
    values -- same seconds, same reply, two different opening clauses.
    """
    env = {"BRAIN_DECODE_PACING": "first_clause_hold", "BRAIN_FIRST_CLAUSE_MIN_S": "2.0"}
    shipped = PacingConfig.from_env(env)
    assert (
        shipped.first_clause_audio_ms_fixed,
        shipped.first_clause_audio_ms_per_char,
        shipped.first_clause_audio_ms_p5_residual,
    ) == (697.80, 60.146, -913.9), "the fit, off the environment's defaults"
    assert shipped.first_clause_min_chars == 37

    # A box whose clauses cost ten times as much per character: same 2.0 s,
    # a floor small enough that the vocative is legal audio again.
    refit = PacingConfig.from_env(
        {
            **env,
            "BRAIN_FIRST_CLAUSE_AUDIO_MS_FIXED": "0",
            "BRAIN_FIRST_CLAUSE_AUDIO_MS_PER_CHAR": "1000",
            "BRAIN_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL": "0",
        }
    )
    assert refit.first_clause_min_chars == 2
    rows = [
        ("shipped fit", shipped.first_clause_min_chars,
         cut_at_first_clause(FLOOR_REPLY, shipped.first_clause_min_chars)[0].strip()),
        ("re-fitted", refit.first_clause_min_chars,
         cut_at_first_clause(FLOOR_REPLY, refit.first_clause_min_chars)[0].strip()),
    ]
    for row in rows:
        print(row)
    assert [r[2] for r in rows] == [FLOOR_CLAUSE, FLOOR_CLAUSE_ZERO]
    # A junk value in the env file is the shipped fit, not a crash and not a
    # silently different floor -- `_flag_float`'s rule, on the new three.
    junk = PacingConfig.from_env({**env, "BRAIN_FIRST_CLAUSE_AUDIO_MS_PER_CHAR": "fast"})
    assert junk.first_clause_min_chars == 37


def test_an_unusable_fit_is_refused_rather_than_divided_by():
    """A zero or negative slope is not a conversion. It must read as "no
    floor", not as an unbounded one -- a division by zero in the property
    would take the turn engine down on a typo in the env file."""
    for per_char in (0.0, -1.0):
        cfg = PacingConfig(first_clause_min_s=2.0, first_clause_audio_ms_per_char=per_char)
        assert cfg.first_clause_min_chars == 0
    # And a fit whose fixed lead-in already covers the ask floors at 0, never
    # at a negative number the cutter would read as "any mark will do".
    generous = PacingConfig(
        first_clause_min_s=0.1,
        first_clause_audio_ms_fixed=5_000.0,
        first_clause_audio_ms_p5_residual=0.0,
    )
    assert generous.first_clause_min_chars == 0


def test_the_unset_floor_is_todays_cut_byte_for_byte():
    """`BRAIN_FIRST_CLAUSE_MIN_S` unset must change nothing, anywhere.

    The default is 0.0 s, which is 0 characters, which is
    `FIRST_CUT_MIN_CHARS` -- so the floored call and the bare call are the
    same call, on every text in this file's two corpora. The end-to-end half
    of this proof is that every pre-existing test in this file, all of which
    build a `PacingConfig` without a floor and assert exact wire bytes, is
    unchanged.
    """
    default = PacingConfig.from_env({})
    assert default.first_clause_min_s == 0.0
    assert default.first_clause_min_chars == 0 == FIRST_CUT_MIN_CHARS
    assert PacingConfig().first_clause_min_chars == 0
    corpus = [
        *FLOOR_CORPUS,
        *STARVING_OPENINGS,
        FLOOR_REPLY,
        OPENING,
        OPENING_ABORTED,
        "Sure, I can absolutely take care of all of that, right now",
        "Sure, I can do that. Anything else?",
        "Sure, I can",
        "no boundary at all in this one",
        "Sure, I can do that.",
        "",
    ]
    for text in corpus:
        assert cut_at_first_clause(text, default.first_clause_min_chars) == (
            cut_at_first_clause(text)
        ), text
        head, tail = cut_at_first_clause(text, 0)
        assert head + tail == text, "and it still loses and duplicates nothing"


def test_the_floor_keeps_fd29951s_three_rules():
    """The floor passed through `cut_at_first_clause` is the same rule the
    session cutter got in fd29951, not a second one: a sentence mark under the
    floor is not a boundary, a short whole reply still ends at end of stream,
    and the forced cut still fires at the ceiling."""
    # 1. A sentence mark under the floor is skipped; the scan takes a later one.
    assert cut_at_first_clause(FLOOR_REPLY, 20)[0].strip() == FLOOR_CLAUSE
    assert cut_at_first_clause(FLOOR_REPLY, 0)[0].strip() == FLOOR_CLAUSE_ZERO
    # 2. A reply shorter than the floor has no boundary at all -- `("", text)`,
    #    which is the engine's "keep going", and the run's end emits it whole.
    assert cut_at_first_clause("Yes.", 20) == ("", "Yes.")
    assert cut_all("Yes.", first_min_chars=20) == ["Yes."], "the flush still speaks it"
    # 3. And when no boundary is ever found, the session cutter's forced cut at
    #    `first_max_chars` is untouched by the floor.
    run_on = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike"
    assert cut_at_first_clause("Ryan. " + run_on, 500) == ("", "Ryan. " + run_on)
    forced = cut_all("Ryan. " + run_on, first_min_chars=500)[0]
    assert 0 < len(forced) <= FIRST_CUT_MAX_CHARS


class LaggingGateway(BurstGateway):
    """A `BurstGateway` that takes `lag_s` on the manual clock to answer one
    request, so the continuation's first-token time is a number this test
    chose rather than zero."""

    def __init__(self, bursts, *, clock, lag_s, lag_on=1, **kwargs) -> None:
        super().__init__(bursts, **kwargs)
        self._clock, self._lag_s, self._lag_on = clock, lag_s, lag_on

    async def _run(self, index):
        if index == self._lag_on:
            # Inside the generator: the engine has already stamped the send
            # time and is now sitting in `async for`, which is the wait.
            self._clock.advance(self._lag_s)
        async for delta in super()._run(index):
            yield delta


@asyncio_test
async def test_the_floor_moves_the_aborted_opening_clause_end_to_end(store, clock):
    """Part A item 5, the whole of it: a fake tier streaming turn 2's shape at
    a 20-character floor. The abort fires at the garden comma, NOT at the
    vocative, so the clause the Pi is handed is 42 characters of audio instead
    of 5 -- which is the underrun task 28 Part G measured, fixed at the site
    that actually decides it.

    The floor arrives as SECONDS: 0.95 s through results 29's fit, which is
    `ceil((950 + 216.1) / 60.146) = 20`. Nothing in this test names 20
    characters except the assertion on the property itself.
    """
    pacing = hold(burst_tokens=40, hold_max_s=4.0, first_clause_min_s=0.95)
    assert pacing.first_clause_min_chars == 20
    rest = " It is behind the pots."
    gateway = LaggingGateway(
        [(FLOOR_REPLY, 40), (rest, 6)], clock=clock, lag_s=0.6, chunk=1, prompt=1000
    )
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=pacing, max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    # The tier was cut off at the garden comma and nowhere else.
    assert gateway.sent[0].strip() == FLOOR_CLAUSE
    assert gateway.sent[0].strip() != FLOOR_CLAUSE_ZERO, "the vocative is not the cut"
    assert gateway.completed[0] is False, "it was aborted, not finished"
    assert gateway.closed == 1
    assert "near the shed" not in gateway.sent[0], "and the rest was never decoded"
    assert sink.reply().strip() == FLOOR_CLAUSE, "what the Pi is handed first"

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    assert gateway.opened == 2, "one continuation, after the clause is audible"
    assert sink.reply() == gateway.sent[0] + rest, "one reply, in order"
    row = _pacing_rows(store)[-1]
    assert row["abort_used"] is True
    assert row["first_clause_chars"] >= 20, "the floor bought the audio it was set for"
    assert row["first_clause_chars"] == len(FLOOR_CLAUSE) + 1, (
        "the clause plus the space that separates it from the next one"
    )
    # Part A item 6: the continuation's first-token time, measured.
    assert row["continuation_first_token_ms"] == 600
    assert (
        row["continuation_first_delta_ms"] - row["continuation_sent_ms"]
        == row["continuation_first_token_ms"]
    ), "the third column is the difference of the two measured ones"


@asyncio_test
async def test_the_unset_floor_still_aborts_at_the_vocative(store, clock):
    """The same reply, the same engine, no floor: "Ryan." -- turn 2's own cut,
    byte for byte. This is the default's proof at the call site rather than on
    the config object, and it is deliberately the BAD behaviour: an unset
    `BRAIN_FIRST_CLAUSE_MIN_S` must not quietly become a fix."""
    pacing = hold(burst_tokens=40, hold_max_s=4.0)
    assert pacing.first_clause_min_chars == 0, "the default, as shipped"
    gateway = BurstGateway([(FLOOR_REPLY, 40), ("Done.", 2)], chunk=1, prompt=1000)
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=pacing, max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.sent[0].strip() == FLOOR_CLAUSE_ZERO, "five characters, as today"
    # BRIEF 675: a clause this short no longer holds request 2 for its first
    # audio -- the continuation leaves at the cut, so "Done." follows at once.
    assert sink.reply().strip() == FLOOR_CLAUSE_ZERO + " Done."
    assert gateway.completed[0] is False

    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)
    row = _pacing_rows(store)[-1]
    assert row["first_clause_chars"] == len(FLOOR_CLAUSE_ZERO) + 1
    assert row["abort_used"] is True
    # No continuation lag was scripted, so the measured wait is a real zero and
    # not a missing one: the columns exist on every turn that continued.
    assert row["continuation_sent_ms"] is not None
    assert row["continuation_first_token_ms"] == 0


@asyncio_test
async def test_the_pacing_row_records_the_raw_and_the_spoken_first_clause(store, clock):
    """Results 29 item 2: tonight's 78-vs-15 must be visible in ONE row.

    The reply opens with 63 characters of tags. The engine cuts it, aborts
    request 1 at the boundary, and writes `decode_pacing`: `first_clause_chars`
    is what the model wrote and `first_clause_spoken_chars` is what the speaker
    is handed. Without the second column the row says the floor bought 106
    characters of audio, and 64 of them were never spoken.
    """
    pacing = hold(burst_tokens=60, hold_max_s=4.0, first_clause_min_s=2.0)
    assert pacing.first_clause_min_chars == 37
    gateway = BurstGateway(
        [(TAGGED_FLOOR_REPLY, 60), (" It is behind the pots.", 6)], chunk=1, prompt=1000
    )
    progress = SpeechProgress()
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=pacing, max_tokens=60,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)

    row = _pacing_rows(store)[-1]
    for key in ("first_clause_chars", "first_clause_spoken_chars"):
        print(f"{key}: {row[key]}")
    print(f"what the Pi was handed first: {gateway.sent[0]!r}")
    print(f"   ... as speech: {strip_tags(gateway.sent[0], head=True).strip()!r}")

    assert row["abort_used"] is True
    assert row["first_clause_chars"] == 106, "the head as the model wrote it"
    assert row["first_clause_spoken_chars"] == 42, "the head as the speaker gets it"
    # The gap IS the tag block, and the row says so without the trace beside it.
    assert row["first_clause_chars"] - row["first_clause_spoken_chars"] == 64
    # And the floor was met in the currency it is written in.
    assert row["first_clause_spoken_chars"] >= pacing.first_clause_min_chars
    assert row["first_clause_chars"] > row["first_clause_spoken_chars"]
    assert strip_tags(gateway.sent[0], head=True).strip() == FLOOR_CLAUSE
    assert sink.reply().startswith(gateway.sent[0]), "one reply, in order"


@asyncio_test
async def test_the_pacing_row_carries_both_lengths_on_an_untagged_reply(store, clock):
    """A reply with no tags in it: the two columns agree, which is what makes
    a disagreement elsewhere mean something. `first_clause_chars` keeps its old
    value exactly, so a query written against task 11's rows still reads."""
    gateway = BurstGateway([(OPENING, 40), (" Done.", 2)], chunk=6, prompt=1000)
    progress = SpeechProgress()
    engine, _sink = make_engine(
        store, gateway, clock, progress=progress, pacing=hold(burst_tokens=40), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    progress.note_first_audio_sent()
    clock.advance(0.25)
    await settle(engine)
    row = _pacing_rows(store)[-1]
    print({k: row[k] for k in ("first_clause_chars", "first_clause_spoken_chars")})
    assert row["first_clause_chars"] == len(OPENING_CLAUSE)
    assert row["first_clause_spoken_chars"] == len(OPENING_CLAUSE.strip())


@asyncio_test
async def test_a_turn_with_no_continuation_has_no_continuation_time(store, clock):
    """`None`, not 0: a reply that ended inside request 1 never waited on a
    continuation, and a 0 there would read as "instant" in the p95 Part B
    takes of exactly this column."""
    gateway = BurstGateway([("Yes.", 2)], chunk=6)
    engine, _sink = make_engine(
        store, gateway, clock, progress=SpeechProgress(),
        pacing=hold(burst_tokens=40), max_tokens=40,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    row = _pacing_rows(store)[-1]
    assert row["continuation_sent_ms"] is None
    assert row["continuation_first_delta_ms"] is None
    assert row["continuation_first_token_ms"] is None


# ---------------------------------------------------------------------------
# Task 30 Part C: the floor reaches the SESSION cutter, so there is ONE knob
# ---------------------------------------------------------------------------
#
# Measured on run `rbca4b25d2703`. Under `first_clause_hold` the turn engine
# cut the opening with `pacing.cut_at_first_clause`, floored by task 29 Part A
# (`BRAIN_FIRST_CLAUSE_MIN_S` through `PacingConfig.first_clause_min_chars`),
# and handed the Pi a 51-character head. The voice session's own
# `ClauseCutter`, whose `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` (fd29951) was
# unset, then RE-CUT that head down to "Ryan." -- 5 characters, 960 ms of
# audio, and a +351 ms dry gap before clause 1. With both floors set by hand
# (engine 2.0 s, session 30) three runs gave clause 0 of 33 / 36 / 38
# characters and no gaps at all.
#
# Two knobs that must agree BY HAND is the defect, not the fix. One set and
# one unset does not fail cleanly: it produces a plausible wrong diagnosis.
# `elicit-min20` returned 7-character openers with the session knob at 20 and
# that was read as "the knob never reached the cut"; it had reached it, and
# the engine had handed it a short head to re-cut.
#
# So `PacingConfig.first_cut_min_chars` is the one place the two are resolved
# -- the larger wins -- and the driven session cutter is the one site that
# takes it. Every other path (a drive-mode socket, and any mode that is not
# `first_clause_hold`) still takes fd29951's knob alone, because on those the
# session cutter really is the thing deciding the opening.

#: Request 1's emitted head on `rbca4b25d2703`, at its measured length: the
#: vocative that starves five characters in, and the clause boundary 51
#: characters in that the engine's floor made it stop at.
HOLD_HEAD = "Ryan. I had another look at the garden shed today, "
#: What the session cutter did to that head with its own knob unset.
HOLD_RECUT = "Ryan."
#: The head as a clause: `ClauseCutter._cut` strips the boundary whitespace.
HOLD_CLAUSE = HOLD_HEAD.strip()


def driven_session(pacing, *, env=None):
    """A driven `VoiceSession` on a run engine paced by `pacing`.

    The deployed shape (contract 2.3 / v1.1): the Pi opens one socket per
    reply and sends `{"type": "tts", "driven": true}`, so `attach_driven`
    builds the cutter under test. The engine is a stand-in for the run engine
    the session reads its pacing off -- a driven socket submits nothing and
    touches nothing else on it.
    """
    from types import SimpleNamespace

    from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
    from brain.gateway_voice.driven import RunObserver
    from brain.gateway_voice.session import VoiceSession

    async def send_json(_payload):
        pass

    async def send_bytes(_payload):
        pass

    tts = StubTtsEngine(ms_per_char=1.0)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig.from_env(dict(env or {})),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
        engine=SimpleNamespace(pacing=pacing),
        observers=None,
        drive=False,
    )
    session._observer = observer
    return session, observer, tts


async def clauses_spoken(session, observer, text, *, run_id="rbca4b25d2703"):
    """Attach the socket, hand it `text` as the run's delta, and return the
    clauses it cut -- in order, exactly as the Pi was handed them.

    The recording wraps `_speak_clause`, which is the first thing downstream
    of the cut, and calls through: the clauses still reach the TTS engine, so
    `tts.requests` is the same list seen from the other end.
    """
    spoken: list[str] = []
    speak_clause = session._speak_clause

    async def record(clause):
        spoken.append(clause)
        await speak_clause(clause)

    session._speak_clause = record
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    await session.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": run_id, "text": text})
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": "final"})
    for _ in range(10_000):
        if not session._speech_pending():
            break
        await asyncio.sleep(0.001)
    await session.aclose()
    return spoken


@asyncio_test
async def test_the_session_does_not_re_cut_the_engines_head_with_its_own_knob_unset():
    """`rbca4b25d2703`, both halves, with `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`
    UNSET in both -- which is the state the box was in when it was measured.

    The 51 characters the engine cut arrive at a driven socket under
    `first_clause_hold`. Before task 30 Part C the session cut them back to
    "Ryan."; now the engine's 2.0 s floor reaches this cutter and the clause
    the Pi is handed is the head the engine chose.
    """
    assert len(HOLD_HEAD) == 51, "the head as measured, to the character"

    # The engine's floor, and nothing else: the session knob is not in the env.
    pacing = hold(first_clause_min_s=2.0)
    assert pacing.first_clause_min_chars == 37, "2.0 s at results 29's fitted lower bound"
    session, observer, tts = driven_session(pacing)
    assert session.config.tts_first_cut_min_chars == 0, "fd29951's knob is unset"
    floored = await clauses_spoken(session, observer, HOLD_HEAD)
    print("floor from the engine's seconds:", floored)
    print("   what the TTS engine was asked for:", tts.requests)

    # The same head, the same unset session knob, and the engine's floor unset
    # too: this is the re-cut that was measured, reproduced.
    session, observer, tts_bare = driven_session(hold())
    bare = await clauses_spoken(session, observer, HOLD_HEAD)
    print("both floors unset (the measured defect):", bare)
    print("   what the TTS engine was asked for:", tts_bare.requests)

    assert bare[0] == HOLD_RECUT, "the defect: 5 characters out of the engine's 51"
    assert floored[0] == HOLD_CLAUSE, floored
    assert len(floored[0]) == 50, "the 51 the engine cut, less the boundary space"
    assert floored[0].startswith(HOLD_RECUT), "the vocative is still spoken, in clause 0"
    # The floor moved a cut; it did not eat, add or reorder a character.
    assert " ".join(" ".join(floored).split()) == " ".join(HOLD_HEAD.split())
    assert " ".join(" ".join(bare).split()) == " ".join(HOLD_HEAD.split())


@asyncio_test
async def test_the_session_knob_alone_still_floors_the_driven_cut():
    """Requirement 4: `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` is not retired.

    With the ENGINE's floor unset and fd29951's knob at 30, the driven cutter
    floors the same head at the same place -- so the two knobs are now
    interchangeable on this path rather than conjoined, and setting either one
    alone gives the same clause.
    """
    session, observer, _tts = driven_session(
        hold(), env={"BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS": "30"}
    )
    rows = await clauses_spoken(session, observer, HOLD_HEAD)
    print("floor from fd29951's knob alone:", rows)
    assert rows[0] == HOLD_CLAUSE, rows


@asyncio_test
async def test_a_drive_mode_socket_keeps_fd29951s_knob_and_only_that():
    """The path the engine's floor must NOT reach.

    A `?drive=1` socket cuts its own opening -- it is what sits between the
    model and the TTS, and nothing has cut the reply in front of it -- so the
    floor there is fd29951's knob, whatever the decode mode is. Both cutters a
    drive-mode socket builds (the one in `__init__` and the one `submit_turn`
    rebuilds) take it.
    """
    from types import SimpleNamespace

    from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    async def send_json(_payload):
        pass

    async def send_bytes(_payload):
        pass

    def socket(env):
        return VoiceSession(
            send_json=send_json,
            send_bytes=send_bytes,
            config=VoiceConfig.from_env(dict(env)),
            stt_engine=StubSttEngine(),
            tts_engine=StubTtsEngine(),
            engine=SimpleNamespace(pacing=hold(first_clause_min_s=2.0)),
            drive=True,
        )

    # The engine's 30 characters do not reach a drive-mode cutter...
    assert socket({})._cutter.first_min_chars == 0
    # ... and its own knob still does.
    assert socket({"BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS": "20"})._cutter.first_min_chars == 20


def test_which_knob_governs_which_path():
    """The resolver itself, as a table. Every cell is a path that exists:
    driven or drive-mode, each of the four decode modes, each floor set alone
    and both together."""
    engine_floor = hold(first_clause_min_s=2.0)
    assert engine_floor.first_clause_min_chars == 37
    rows = []
    for mode in ("off", "paced", "paced_first_clause", "first_clause_hold"):
        pacing = PacingConfig(mode=mode, first_clause_min_s=2.0)
        for driven in (True, False):
            for session_knob in (0, 20, 40):
                rows.append(
                    (mode, driven, session_knob,
                     pacing.first_cut_min_chars(session_knob, driven=driven))
                )
    for row in rows:
        print(row)
    # Only a driven socket under `first_clause_hold` takes the engine's floor,
    # and there it is the larger of the two.
    assert [r for r in rows if r[3] != r[2]] == [
        ("first_clause_hold", True, 0, 37),
        ("first_clause_hold", True, 20, 37),
    ], "the engine's floor reaches exactly one path, and never lowers the other knob"
    # 40 is above the engine's 37 and survives: neither knob is discarded.
    assert PacingConfig(mode="first_clause_hold", first_clause_min_s=2.0).first_cut_min_chars(
        40, driven=True
    ) == 40


@asyncio_test
async def test_the_driven_session_default_is_todays_cut_byte_for_byte():
    """Requirement 1, proved from the clauses the session SPEAKS.

    Every knob unset -- `BRAIN_FIRST_CLAUSE_MIN_S`, `BRAIN_DECODE_PACING` and
    `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` -- and the clauses a driven socket
    cuts are exactly the ones a bare `ClauseCutter()` cuts, on every reply in
    this file's corpora. The expected side is computed with the cutter's own
    defaults and does not mention the floor at all, so it is today's cut by
    construction rather than by a number copied out of the new code.

    The hold mode with its floor unset is in the table too, and it is the
    important row: that is the mode the robot runs, and it must still cut at
    the vocative when nobody has asked for anything else.
    """
    corpus = [
        *FLOOR_CORPUS,
        *STARVING_OPENINGS,
        FLOOR_REPLY,
        HOLD_HEAD,
        "Sure, I can do that. Anything else?",
        "no boundary at all in this one",
    ]
    for pacing in (PacingConfig(), hold(), PacingConfig(mode="paced_first_clause")):
        for text in corpus:
            session, observer, _tts = driven_session(pacing)
            assert session._cutter.first_min_chars == FIRST_CUT_MIN_CHARS
            rows = await clauses_spoken(session, observer, text)
            print(f"{pacing.mode:19} {rows}")
            assert rows == cut_all(text), (pacing.mode, text, rows)


# -- the scan: there is no fourth call site -------------------------------


def _package_sources() -> list[pathlib.Path]:
    """Every `.py` file of the installed `brain` package."""
    import brain

    root = pathlib.Path(brain.__file__).resolve().parent
    return sorted(root.rglob("*.py"))


#: The expressions a first-cut floor is allowed to BE (task 30 Part C). The
#: floor has to reach the call site, which is what task 29's scan checks, and
#: its VALUE has to come from the one property, which is what these are:
#:
#: * `<anything>.first_clause_min_chars` -- `PacingConfig`'s property, the only
#:   place `BRAIN_FIRST_CLAUSE_MIN_S` is turned into characters.
#: * `first_cut_min_chars(...)` / `_first_cut_min_chars(...)` -- the one
#:   resolver, `PacingConfig.first_cut_min_chars`, and the one session method
#:   that calls it. It reads the property and folds fd29951's session knob into
#:   it, and `test_the_floor_has_one_resolver_and_it_reads_the_property` pins
#:   that chain, so a call of either is a read of the property once removed.
#: * `first_min_chars` as a bare name, in `pacing.py` only -- the parameter
#:   `cut_at_first_clause` hands straight to the cutter it builds. A
#:   pass-through is not a source.
#:
#: Anything else -- a literal, `os.environ`, a second config attribute, a fresh
#: `min_s * chars_per_s` -- is a second source for a number that has one, which
#: is the defect run `rbca4b25d2703` is made of.
FLOOR_PROPERTY = "first_clause_min_chars"
FLOOR_RESOLVERS = ("first_cut_min_chars", "_first_cut_min_chars")


def _floor_source_is_the_property(node: ast.expr, where: str) -> bool:
    if isinstance(node, ast.Attribute):
        return node.attr == FLOOR_PROPERTY
    if isinstance(node, ast.Call):
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        return name in FLOOR_RESOLVERS
    if isinstance(node, ast.Name):
        # The pass-through inside `cut_at_first_clause` itself, and nowhere
        # else: a local named `first_min_chars` in another module would be a
        # number that came from somewhere this scan cannot see.
        return node.id == "first_min_chars" and where.endswith("pacing.py")
    return False


def opening_cut_decisions(source: str, where: str) -> tuple[list[str], list[str], list[str]]:
    """(every site that decides an opening clause, the unfloored, the foreign).

    Two shapes can decide where a reply's FIRST clause ends:

    * `cut_at_first_clause(text)` -- the turn engine's cut, and in
      `first_clause_hold` also the abort that ends request 1. Its floor is the
      second positional argument.
    * `ClauseCutter(...)` -- a cutter object whose first `_cut` is a first
      boundary. Its floor is `first_min_chars`.

    A call of either shape that passes no floor is a site the knob does not
    reach, which is the exact failure task 28 shipped and task 29 exists to
    stop repeating. `ClauseCutter._first_mark` and friends are attribute
    accesses on the class, not constructions, and are not decisions.

    **Task 30 Part C adds the third list.** A floor that is passed but comes
    from somewhere other than `PacingConfig.first_clause_min_chars` (through
    the one resolver, `FLOOR_PROPERTY` / `FLOOR_RESOLVERS`) is *foreign*: the
    site is floored and the suite must still fail, because a second source for
    the number is how the engine came to cut 51 characters and the session to
    re-cut them to five.
    """
    sites: list[str] = []
    bare: list[str] = []
    foreign: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        keywords = {kw.arg: kw.value for kw in node.keywords}
        if name == "cut_at_first_clause":
            floor = node.args[1] if len(node.args) >= 2 else keywords.get("first_min_chars")
        elif name == "ClauseCutter":
            floor = keywords.get("first_min_chars")
        else:
            continue
        site = f"{where}:{node.lineno}: {name}"
        sites.append(site)
        if floor is None:
            bare.append(site)
        elif not _floor_source_is_the_property(floor, where):
            foreign.append(f"{site}({ast.unparse(floor)})")
    return sites, bare, foreign


#: A module somebody adds next month: a fourth cut and a fresh cutter, both
#: without the floor. The scan below has to fail on this, or it is decoration.
A_FOURTH_BARE_CALL = """
from ..gateway_voice.tts import ClauseCutter
from .pacing import cut_at_first_clause


def decide_the_opening(text):
    head, tail = cut_at_first_clause(text)
    cutter = ClauseCutter(first_max_chars=70)
    return head, tail, cutter
"""

#: The regression task 30 Part C exists for, and the one task 29's scan lets
#: through: both sites ARE floored, so the `bare` list stays empty, and the
#: floor is a second knob read straight off a config object and an environment
#: variable. This is `session.py` as it was tonight, transplanted into a module
#: somebody adds next month.
A_FLOOR_FROM_A_SECOND_KNOB = """
import os

from ..gateway_voice.tts import ClauseCutter
from .pacing import cut_at_first_clause


def decide_the_opening(text, config, pacing):
    head, tail = cut_at_first_clause(text, int(os.environ.get("BRAIN_FLOOR", "0")))
    cutter = ClauseCutter(first_min_chars=config.tts_first_cut_min_chars)
    literal = ClauseCutter(first_min_chars=30)
    arithmetic = ClauseCutter(first_min_chars=int(pacing.first_clause_min_s * 15.0))
    return head, tail, cutter, literal, arithmetic
"""

#: The same module written correctly.
A_FOURTH_FLOORED_CALL = """
from ..gateway_voice.tts import ClauseCutter
from .pacing import cut_at_first_clause


def decide_the_opening(text, pacing):
    head, tail = cut_at_first_clause(text, pacing.first_clause_min_chars)
    cutter = ClauseCutter(first_max_chars=70, first_min_chars=pacing.first_clause_min_chars)
    return head, tail, cutter
"""

#: And the way the session writes it: through the one resolver, which is a
#: read of the same property once removed.
A_SESSION_STYLE_CALL = """
from .tts import ClauseCutter


class Socket:
    def cut(self):
        return ClauseCutter(first_min_chars=self._first_cut_min_chars(driven=True))
"""


def test_the_scan_would_catch_a_fourth_bare_call():
    """The detector, on the regression it exists for. Without this the scan
    below could pass by finding nothing at all."""
    sites, bare, foreign = opening_cut_decisions(A_FOURTH_BARE_CALL, "brain/turn/newmod.py")
    assert len(sites) == 2
    assert [s.split(": ")[1] for s in bare] == ["cut_at_first_clause", "ClauseCutter"]
    assert foreign == [], "an unfloored site is not also a foreign source"
    # And it does not cry wolf on the same code written with the floor.
    sites, bare, foreign = opening_cut_decisions(A_FOURTH_FLOORED_CALL, "brain/turn/newmod.py")
    assert len(sites) == 2
    assert bare == []
    assert foreign == []


def test_the_scan_would_catch_a_floor_that_came_from_a_second_knob():
    """Task 30 Part C's own regression, and the reason the scan needed
    extending: every site here passes a floor, so task 29's scan was satisfied
    by exactly this code -- and every one of those floors is a second source
    for a number that has one place to come from.

    The four shapes are the four ways it has actually been written or nearly
    written: an environment read, another config object's knob (this is
    `session.py` before tonight, verbatim), a literal, and the seconds
    multiplied out at the call site.
    """
    sites, bare, foreign = opening_cut_decisions(
        A_FLOOR_FROM_A_SECOND_KNOB, "brain/turn/newmod.py"
    )
    for row in foreign:
        print(row)
    assert len(sites) == 4
    assert bare == [], "the old rule passes this module, which is the point"
    assert [row.split(": ")[1] for row in foreign] == [
        "cut_at_first_clause(int(os.environ.get('BRAIN_FLOOR', '0')))",
        "ClauseCutter(config.tts_first_cut_min_chars)",
        "ClauseCutter(30)",
        "ClauseCutter(int(pacing.first_clause_min_s * 15.0))",
    ]
    # And the correctly written module is not foreign, in either spelling.
    for good in (A_FOURTH_FLOORED_CALL, A_SESSION_STYLE_CALL):
        _sites, _bare, clean = opening_cut_decisions(good, "brain/gateway_voice/newmod.py")
        assert clean == [], good


def test_no_site_in_the_package_decides_an_opening_without_the_floor():
    """Part A item 2's "a test asserts there is no fourth".

    The scan is over the whole package, not a list of files, so a NEW module
    that cuts an opening is covered the day it is written. It is an AST walk
    rather than a grep: `cut_at_first_clause(text)` and
    `cut_at_first_clause(text, floor)` differ by an argument, not by a string.
    """
    sites: list[str] = []
    bare: list[str] = []
    foreign: list[str] = []
    files = _package_sources()
    assert len(files) > 20, "the package was not found; the scan must not pass empty"
    for path in files:
        found, missing, elsewhere = opening_cut_decisions(path.read_text(), path.name)
        sites += found
        bare += missing
        foreign += elsewhere
    for site in sites:
        print(site)
    assert bare == [], f"these decide an opening clause with no floor: {bare}"
    assert foreign == [], (
        "these floor an opening from something other than "
        f"PacingConfig.{FLOOR_PROPERTY}: {foreign}"
    )
    # The positive control: the sites the brief names are all present, so a
    # scan that silently stopped matching would fail here rather than pass.
    engine_sites = [s for s in sites if s.startswith("engine.py")]
    assert len(engine_sites) == 3, engine_sites
    # BRIEF 679: the session's three cutters (init, turn, driven attach) are
    # built in ONE place, `VoiceSession._new_cutter`, beside the reply's
    # hand-over; each of the three calls it with its own `driven`.
    assert len([s for s in sites if s.startswith("session.py")]) == 1
    session_src = next(p for p in files if p.name == "session.py").read_text()
    assert session_src.count("self._new_cutter(driven=") == 3
    # BRIEF 663: the pre-attach clause 0's cutter, floored through the
    # session's own resolver (`presynth.reply_cutter`).
    assert len([s for s in sites if s.startswith("presynth.py")]) == 1
    assert len([s for s in sites if s.startswith("pacing.py")]) == 1


def test_the_seconds_to_characters_conversion_lives_in_one_module():
    """"One property, `first_clause_min_chars`, is the only place the
    arithmetic lives." So `first_clause_min_s` is readable only where it is
    defined: every other module asks the property."""
    readers = sorted(
        path.name for path in _package_sources() if "first_clause_min_s" in path.read_text()
    )
    assert readers == ["pacing.py"], readers


class _Reads(ast.NodeVisitor):
    """Every read of one attribute name, with the function it happens in."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.stack: list[str] = []
        self.found: list[tuple[int, str]] = []

    def visit_FunctionDef(self, node):  # noqa: N802 - ast's own spelling
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Attribute(self, node):  # noqa: N802
        if node.attr == self.name:
            self.found.append((node.lineno, self.stack[-1] if self.stack else "<module>"))
        self.generic_visit(node)


def _definitions(name: str) -> list[tuple[str, ast.FunctionDef]]:
    out = []
    for path in _package_sources():
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
                out.append((path.name, node))
    return out


def test_the_floor_has_one_resolver_and_it_reads_the_property():
    """`FLOOR_RESOLVERS` is why the scan above accepts a call as a read of the
    property, so the chain those two names stand for is pinned here: the
    session's method exists once and calls the pacing one, the pacing one
    exists once and reads `first_clause_min_chars`. Break either link and a
    floored call site stops meaning what the scan says it means.
    """
    pacing_defs = _definitions("first_cut_min_chars")
    session_defs = _definitions("_first_cut_min_chars")
    print([(where, node.lineno) for where, node in pacing_defs + session_defs])
    assert [where for where, _ in pacing_defs] == ["pacing.py"]
    assert [where for where, _ in session_defs] == ["session.py"]

    resolver = ast.unparse(pacing_defs[0][1])
    assert FLOOR_PROPERTY in resolver, "the resolver must read the one property"
    assert "session_min_chars" in resolver, "and fold fd29951's knob into it"
    caller = ast.unparse(session_defs[0][1])
    assert "first_cut_min_chars(" in caller, "the session asks the resolver"


def test_fd29951s_knob_is_read_in_exactly_one_place():
    """`BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` is not deleted -- requirement 4 --
    but it is no longer read at a cut site. The one read is the resolver, which
    is where it meets the engine's floor; `config.py` only parses the
    environment into the field (a keyword and an annotation, neither of them an
    attribute read, which is why it does not appear here).

    A new `ClauseCutter(first_min_chars=self.config.tts_first_cut_min_chars)`
    anywhere in the package fails this test AND the foreign-source scan above:
    that line is exactly the defect of run `rbca4b25d2703`.
    """
    rows: list[str] = []
    for path in _package_sources():
        reads = _Reads("tts_first_cut_min_chars")
        reads.visit(ast.parse(path.read_text()))
        rows += [f"{path.name}:{line}: in {func}" for line, func in reads.found]
    for row in rows:
        print(row)
    assert [row.split(": ", 1)[1] for row in rows] == ["in _first_cut_min_chars"], rows


# --------------------------------------------------------------------------
# 12. every burst of one turn thinks the same way (task 40, 2026-09-17)
# --------------------------------------------------------------------------


@asyncio_test
async def test_every_burst_carries_the_turns_own_thinking_flag_and_budget(store, clock):
    """Task 40: reasoning is on for the interactive turn, bounded to 21.

    The requests of one turn must agree on it, and the reason is the prefix
    cache rather than tidiness. `enable_thinking` makes this model's template
    render a +38-token "Reasoning effort is set to xhigh..." preamble at the
    HEAD of the system message (measured on gx10-1, 2026-09-17), which is
    where it also puts the tool definitions -- so a continuation issued with a
    different flag from the request it continues diverges from it within the
    first few tokens and reuses no block of the 12,000-token prefix. That is
    task 12 Part E finding 2's `cached 0` again, mid-sentence, in the middle
    of a spoken reply.
    """
    from brain.turn.engine import DEFAULT_THINKING_BUDGET

    gateway = BurstGateway([("One word, Ryan. ", 8), ("I'll take that as a hello.", 7)])
    progress = SpeechProgress()
    #: BRIEF 516: off by default now; turned on, every burst agrees on it.
    engine, sink = make_engine(
        store, gateway, clock, progress=progress, pacing=paced(burst_tokens=8),
        thinking=True,
    )
    await engine.submit(Turn(text="The."))
    await settle(engine)

    assert len(gateway.requests) == 2, "two bursts, so there is an agreement to check"
    assert gateway.requests[1].continue_final_message is True, "burst 2 is a continuation"
    assert {(r.thinking, r.thinking_budget) for r in gateway.requests} == {
        (True, DEFAULT_THINKING_BUDGET)
    }, "one flag and one budget across the whole turn"
    assert sink.reply() == "One word, Ryan. I'll take that as a hello."
