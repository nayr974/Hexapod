"""Task 10 Part D: decode paced to speech, against `brain/turn/pacing.py`.

The brief: "Implement behind a knob, `turn.decode_pacing`, default off ...
the brain requests the reply in bursts. Each burst is one streaming request
with `max_tokens` sized to about one sentence ... that stops at a sentence
boundary ...; the next burst is issued as a continuation on the same prefix
plus the text so far (cached by Tier A) when the unspoken text buffer falls
under a threshold ... The turn's frames to the Pi are unchanged; the Pi sees
the same deltas, later."

Everything here runs offline and in microseconds: the gateway is a script
that answers one burst per request, the store is a real SQLite file, the
speaker is a `SpeechProgress` the test moves by hand, and time is
`ManualClock`, so the buffer gate is crossed deliberately rather than waited
out. The live half -- that `continue_final_message` really does continue the
message and really does hit Tier A's prefix cache -- is
`bench/10/partD/00-continuation-probe.txt`, because no double can prove that.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway import TextDelta, TierUnavailable, UsageDelta
from brain.store import Store
from brain.turn import (
    ManualClock,
    PacingConfig,
    RunEngine,
    SpeechProgress,
    SpeechProgressRegistry,
    Turn,
    cut_at_sentence_end,
)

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
                yield TextDelta(text=text[start : start + self.chunk])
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
    assert store.query("ledger", where={"source": "gateway"}) == []


@asyncio_test
async def test_a_lookup_that_raises_degrades_to_continuous(store, clock):
    def boom(_session_id):
        raise RuntimeError("registry is broken")

    gateway = BurstGateway([("Still answered.", 4)])
    sink = Sink()
    engine = RunEngine(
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
    assert store.query("ledger", where={"source": "gateway"}) == []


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
    cfg = PacingConfig.from_env(
        {
            "BRAIN_DECODE_PACING": "paced",
            "BRAIN_PACING_BURST_TOKENS": "24",
            "BRAIN_PACING_BUFFER_S": "3.5",
            "BRAIN_PACING_CHARS_PER_S": "12",
        }
    )
    assert (cfg.burst_tokens, cfg.buffer_s, cfg.chars_per_s) == (24, 3.5, 12.0)
    junk = PacingConfig.from_env({"BRAIN_PACING_BURST_TOKENS": "forty"})
    assert junk.burst_tokens == 40, "a junk value falls back to the default"
