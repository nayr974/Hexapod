"""**A TOOL TURN through the voice session, with one clause of lookahead.**

Task 71 item 3, written 2026-09-23 to reproduce a live regression: with
`BRAIN_CLAUSE_LOOKAHEAD=1` the robot was heard to say *"Give me a sec -- let me
actually pull it rather than guess"* and then never look anything up. The
shape on the ledger is not a failed call, it is **`tool_loop` with
`iterations 0, calls 0, ms 0`** beside `tools_offered: 9` -- the loop ran and
did nothing.

**This file does not reproduce that, and section 3 says why in data.** It is
kept, and it is kept as a sequence test rather than deleted, because the state
it drives had no coverage at all: every other tool-loop test in the tree hands
the engine a `SpeechProgress` it moves by hand, so nothing exercised the tool
turn against the pipeline task 71 actually changed. A refutation that runs is
worth more than one that is reasoned, and this is the one that runs.

WHAT IT DRIVES, end to end and with nothing hand-moved:

* a real `RunEngine` in `first_clause_hold`, with a real `ToolRegistry`, whose
  `speech_progress` is the real `pacing.PROGRESS` registry;
* a real `Hub` and a real `RunObserver`, so the reply reaches the speaker the
  way it does on the robot and not through a test's own call;
* a real driven `VoiceSession` with `clause_lookahead` set, its producer, its
  sender, its hold and its byte budget;
* the model emitting a filler clause, request 1 aborted AT that clause, the
  hold released by audio the session really made, a continuation that asks for
  a tool, the tool returning, and the rest of the reply generated and spoken.

**THE TWO RATES ARE THE POINT** (task 71 Part C amendment). An engine stub
that yields a whole clause the instant its time to first byte elapses is an
engine of infinite speed: against any finite sink the hold saturates, the
producer blocks inside the stream, and the lookahead looks like it worked when
live it did nothing. That stub cost a night. So both rates are modelled here,
on absolute clocks, from `bench/71/gx10-1/gap_demo.py`'s live-rate arm: the
engine produces at **1/0.67 = 1.4925** audio seconds per wall second (its RTF,
results 06 and 17 C.2) and the socket accepts at **1.49** (4.56 s of audio
handed over in 3.06 s on Ryan's turns of 2026-09-23 06:19Z). The 1.0x sink is
kept as the second arm because it is the one that fills the hold.

Offline, with fakes, throughout: no engine, no TTS endpoint, no Pi.
"""

from __future__ import annotations

import asyncio
import json
import re
import time

import pytest
from brain.body import Hub
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import TTS_FRAME_MS
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import RunEngine, Turn
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PROGRESS, PacingConfig

asyncio_test = pytest.mark.asyncio

RATE = 24000
FRAME_BYTES = RATE * 2 * TTS_FRAME_MS // 1000
FRAME_S = TTS_FRAME_MS / 1000.0

#: The robot's engine: audio seconds produced per wall second.
ENGINE_RATE = 1.0 / 0.67
#: The live socket to the Pi, and a speaker playing it.
LIVE_SINK_RATE = 1.49
SLOW_SINK_RATE = 1.0
#: Short, because every arm of this file costs wall time by construction. The
#: engine's real median is 574.5 ms (invariant 8b); the shape under test is
#: "the clause takes longer to make than to say", and `MS_PER_CHAR` is scaled
#: with it so the ratio is the live one at a third of the wall clock. At 20 ms
#: a character a 55-character clause is 1.1 s of audio against a 120 ms time
#: to first byte -- 9:1, against the live 2.4 s against 575 ms, 4:1. The
#: lookahead has MORE room here, not less, which is the safe direction for a
#: file whose finding is that it changes nothing.
TTFB_S = 0.12
MS_PER_CHAR = 20.0

#: Request 1. The first sentence is over the deployed first-cut floor (37
#: spoken characters, `BRAIN_FIRST_CLAUSE_MIN_S=2.0`), so the cutter releases
#: it and the engine's own `cut_at_first_clause` aborts request 1 there.
FILLER = (
    "Give me a sec, let me actually pull it rather than guess. "
    "I would rather read it than paraphrase my own guess back at you. "
)
#: What the model says once the tool has answered. Several clauses, because
#: the lookahead only has anything to do between two of them.
TAIL = (
    "Got it this time. Here is what is actually out there. "
    "An election was called for the twenty fourth of October. "
    "Two years early, so the writs are already issued."
)


def words(text: str) -> list[TextDelta]:
    """`text` as word-sized deltas, each keeping its leading space."""
    return [TextDelta(text=w) for w in re.findall(r"\s*\S+|\s+", text)]


class TtfbTts:
    """A TTS engine with a time to first byte **and a production rate**.

    `bench/71/gx10-1/gap_demo.py`'s engine, and its docstring's warning is why
    the rate is here: without it the stub is infinitely fast, the hold
    saturates against any sink, and the producer blocks inside the stream --
    which is the state that made an offline harness report a working lookahead
    while the live one held nothing at all.
    """

    sample_rate = RATE

    def __init__(self, events: list[tuple], *, ttfb_s: float = TTFB_S,
                 ms_per_char: float = MS_PER_CHAR, rate: float = ENGINE_RATE) -> None:
        self.events = events
        self.ttfb_s = ttfb_s
        self.ms_per_char = ms_per_char
        self.rate = float(rate)
        self.requests: list[str] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        # Inside the body, so it fires when the producer actually pulls the
        # generator and not when the coroutine object was made.
        self.requests.append(text)
        self.events.append(("tts_request", text))
        await asyncio.sleep(self.ttfb_s)
        total = int(self.sample_rate * len(text) * self.ms_per_char / 1000.0)
        frame = max(1, self.sample_rate * TTS_FRAME_MS // 1000)
        sent = 0
        next_at = time.monotonic()
        while sent < total:
            n = min(frame, total - sent)
            if self.rate > 0:
                next_at += (n / float(self.sample_rate)) / self.rate
                now = time.monotonic()
                if next_at > now:
                    await asyncio.sleep(next_at - now)
            yield b"\x00\x00" * n
            sent += n

    async def aclose(self) -> None:
        return None


class RealTimeSink:
    """A socket taking `rate` audio seconds per wall second, absolute clock.

    Absolute and not a sleep per frame, so the sink cannot drift slower than
    its rate and flatter the arm by making the gateway look ahead of a
    consumer that is itself late.
    """

    def __init__(self, events: list[tuple], *, rate: float = LIVE_SINK_RATE) -> None:
        self.events = events
        self.rate = float(rate)
        self.frames: list[dict] = []
        self.total = 0
        self._next: float | None = None

    async def json(self, frame) -> None:
        self.frames.append(frame)
        self.events.append(("frame", str(frame.get("type"))))

    async def bytes(self, data: bytes) -> None:
        now = asyncio.get_running_loop().time()
        if self._next is None:
            self._next = now
        if self._next > now:
            await asyncio.sleep(self._next - now)
        self._next += FRAME_S * (len(data) / FRAME_BYTES) / self.rate
        self.total += len(data)
        self.events.append(("pcm", self.total))

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]


class ScriptedGateway:
    """`tests/rules/test_tool_loop.py`'s gateway, with the events list added.

    `script[k]` is the deltas the k-th `stream_turn` yields. A float in a pass
    is a sleep, which is how request 1 is made to outlive its own abort: the
    engine goes on holding the stream open until the brain closes it.
    """

    def __init__(self, script, events: list[tuple]) -> None:
        self.script = [list(p) for p in script]
        self.events = events
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        self.events.append(("model_request", len(self.requests)))
        return self._run(self.script[index] if self.script else [])

    async def _run(self, deltas):
        for delta in deltas:
            if isinstance(delta, float):
                await asyncio.sleep(delta)
                continue
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        return None


class ToolTurn:
    """One tool turn: a real engine, a real hub, a real driven session."""

    def __init__(self, tmp_path, *, lookahead: int, sink_rate: float) -> None:
        self.events: list[tuple] = []
        self.tool_calls: list[str] = []
        self.hub = Hub()
        self.observers = RunObservers(self.hub)
        self.tts = TtfbTts(self.events)
        self.sink = RealTimeSink(self.events, rate=sink_rate)
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=VoiceConfig(clause_lookahead=lookahead),
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            hub=self.hub,
            observers=self.observers,
            ledger=self.rows.append,
            session_id="reachy",
        )
        self.gateway = ScriptedGateway(
            [
                # Request 1: the filler. The float keeps the stream open past
                # the clause boundary so the abort is what ends it, which is
                # `abort_used: true` on every live row of this shape.
                words(FILLER) + [5.0],
                # Request 2, the continuation: it asks for the tool. This is
                # the delta the live failures never produced.
                [ToolCallDelta(id="c1", name="weather", arguments_json="{}")],
                # Request 3: the answer, after the tool.
                words(" " + TAIL),
            ],
            self.events,
        )
        self.store = Store.open(tmp_path / "hexapod.db")
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            broadcast=self.hub.broadcast,
            tools=ToolRegistry([self._tool()]),
            pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=4.0),
            speech_progress=PROGRESS.get,
        )

    def _tool(self) -> Tool:
        async def weather(args, ctx):
            self.tool_calls.append("weather")
            self.events.append(("tool_ran", len(self.tool_calls)))
            await asyncio.sleep(0.05)
            return "nineteen degrees, wind from the north"

        return Tool(
            name="weather",
            description="the weather tool",
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=weather,
            timeout_s=5.0,
            family="demo",
            read_only=True,
        )

    async def start(self) -> None:
        await self.session.start()
        await self.session.attach_driven()

    async def run(self) -> None:
        await self.engine.submit(Turn(text="what is the weather"))
        await self.engine.settle()
        await self.drain()

    async def drain(self, timeout_s: float = 20.0) -> None:
        """Wait for the speech pipeline, by its own predicate, not by luck."""
        for _ in range(int(timeout_s / 0.02)):
            if not self.session._speech_pending():
                return
            await asyncio.sleep(0.02)
        raise AssertionError(
            "the reply never left the pipeline: tts requests=%r, bytes=%d"
            % (self.tts.requests, self.sink.total)
        )

    def tool_loop_row(self) -> dict:
        rows = [
            json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in self.store.query("ledger", order="id asc")
            if r["source"] == "gateway"
        ]
        loop = [r for r in rows if r.get("event") == "tool_loop"]
        assert len(loop) == 1, "exactly one tool_loop row per turn: %r" % (loop,)
        return loop[0]

    def index_of(self, kind: str, nth: int = 1) -> int:
        seen = 0
        for i, (k, _v) in enumerate(self.events):
            if k == kind:
                seen += 1
                if seen == nth:
                    return i
        raise AssertionError("no %s #%d in %r" % (kind, nth, self.events))

    async def close(self) -> None:
        # `aclose` releases the observer (`session.py:998-999`), which detaches
        # the session's `SpeechProgress` from the global `PROGRESS` registry.
        # Without it the next test's engine would find this one's hook.
        await self.session.aclose()
        self.store.close()


@pytest.fixture(autouse=True)
def _clean_registries():
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


# --------------------------------------------------------------------------
# 1. the sequence: filler, tool, continuation -- at one clause of lookahead
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sink_rate", [LIVE_SINK_RATE, SLOW_SINK_RATE], ids=["live-socket", "slow-sink"]
)
@asyncio_test
async def test_a_tool_turn_still_calls_its_tool_with_one_clause_of_lookahead(
    tmp_path, sink_rate
):
    """**The live failure, driven. It does not happen.**

    Ryan heard the filler and then nothing, and the `tool_loop` row read
    `iterations 0, calls 0`. This drives that exact turn -- a filler clause,
    request 1 aborted at it, the hold released by the session's own audio, a
    continuation that asks for a tool, the tool, the rest of the reply -- with
    the lookahead on, the engine producing at its RTF and the socket draining
    at the live rate. The row reads `iterations 1, calls 1`.
    """
    turn = ToolTurn(tmp_path, lookahead=1, sink_rate=sink_rate)
    await turn.start()
    try:
        await turn.run()

        # THE FIELD THE LIVE FAILURE READS ZERO ON.
        row = turn.tool_loop_row()
        assert (row["iterations"], row["calls"]) == (1, 1), (
            "the tool loop ran and did nothing, which is the live shape: %r" % (row,)
        )
        assert turn.tool_calls == ["weather"]

        # The hold path took its two requests and then the post-tool one.
        assert [getattr(r, "continue_final_message", False)
                for r in turn.gateway.requests] == [False, True, False]

        # THE SEQUENCE, on one ordered list. The filler reached the socket as
        # audio BEFORE the tool ran -- that is the promise being kept audible
        # rather than the robot going quiet -- and the continuation was
        # synthesised AFTER the tool returned.
        assert turn.index_of("tts_request", 1) < turn.index_of("tool_ran")
        assert turn.index_of("frame", 1) < turn.index_of("tool_ran"), (
            "audio.start is owed before the tool: %r" % (turn.sink.kinds(),)
        )
        assert turn.index_of("pcm", 1) < turn.index_of("tool_ran")
        assert turn.index_of("tts_request", 2) > turn.index_of("tool_ran")

        # The continuation was spoken, not dropped: the tail's clauses were
        # asked of the engine and its bytes are on the socket.
        assert len(turn.tts.requests) >= 3, turn.tts.requests
        assert turn.tts.requests[0].startswith("Give me a sec")
        spoken = " ".join(turn.tts.requests[1:])
        assert "twenty fourth of October" in spoken, spoken
        assert turn.sink.total > 0
    finally:
        await turn.close()


@asyncio_test
async def test_the_serial_path_takes_the_same_tool_turn(tmp_path):
    """The control and the switch back (`BRAIN_CLAUSE_LOOKAHEAD=0`).

    It is here so that the arm above is a COMPARISON and not a lone pass: if
    this one ever diverges from it, the difference is the pipeline.
    """
    turn = ToolTurn(tmp_path, lookahead=0, sink_rate=LIVE_SINK_RATE)
    await turn.start()
    try:
        await turn.run()
        row = turn.tool_loop_row()
        assert (row["iterations"], row["calls"]) == (1, 1), row
        assert turn.tool_calls == ["weather"]
        assert turn.tts.requests[0].startswith("Give me a sec")
        assert len(turn.tts.requests) >= 3, turn.tts.requests
    finally:
        await turn.close()


# --------------------------------------------------------------------------
# 2. the tool boundary is not a cancel
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_tool_boundary_cancels_no_synthesis(tmp_path):
    """**The brief's prime suspect, driven rather than reasoned.**

    Task 71 taught `_cancel_tts` to cancel every synthesis rather than one, and
    a cancel that reaches further than it used to, landing at the point where a
    reply is interrupted and resumed, is exactly the shape that would discard a
    continuation. It does not happen here, and the reason is structural: the
    turn engine has no `_cancel_tts` call site at a tool boundary at all. The
    session cancels on `tts_cancel`, on a barge-in, on an `aborted`/`error`
    terminal and on `aclose`, and a tool turn that ends `final` meets none of
    them. This asserts the consequence on the wire: no `audio.cancelled` frame
    and exactly one `audio.start` for the whole reply.
    """
    turn = ToolTurn(tmp_path, lookahead=1, sink_rate=LIVE_SINK_RATE)
    await turn.start()
    try:
        await turn.run()
        kinds = turn.sink.kinds()
        assert "audio.cancelled" not in kinds, kinds
        assert kinds.count("audio.start") == 1, kinds
        assert turn.tool_calls == ["weather"]
    finally:
        await turn.close()


# --------------------------------------------------------------------------
# 3. two tool turns on one process
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_second_tool_turn_on_the_same_socket_still_calls(tmp_path):
    """**The one lookahead-shaped story left: state left behind by turn one.**

    The live failures were consecutive turns in one brain process, so the
    question is whether the producer's gate leaves `_ahead`, `_ahead_room` or
    a lane behind that costs the NEXT turn its tool. It does not -- and the
    live data already argued against it, because the first promise turn of
    that boot failed too. This drives the second turn through the same
    session, the same engine and the same registry, and asserts the gate is
    back where it started as well as the call being made.
    """
    turn = ToolTurn(tmp_path, lookahead=1, sink_rate=LIVE_SINK_RATE)
    await turn.start()
    try:
        await turn.run()
        assert turn.tool_calls == ["weather"]

        # The Pi opens a socket per reply; a driven socket may also speak
        # again (task 39 F.1), which is what the shell does. Re-attach and
        # take a second turn on the same everything.
        turn.gateway.script = [
            words(FILLER) + [5.0],
            [ToolCallDelta(id="c2", name="weather", arguments_json="{}")],
            words(" " + TAIL),
        ]
        turn.gateway.requests = []
        await turn.session.attach_driven()
        await turn.run()

        assert turn.tool_calls == ["weather", "weather"], turn.tool_calls
        rows = [
            json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in turn.store.query("ledger", order="id asc")
            if r["source"] == "gateway"
        ]
        loops = [r for r in rows if r.get("event") == "tool_loop"]
        assert [(r["iterations"], r["calls"]) for r in loops] == [(1, 1), (1, 1)], loops

        # The gate is back where it started: nothing held, no clause in
        # flight, and the producer free to take the next one.
        assert turn.session._ahead == 0
        assert turn.session._held_pcm_bytes == 0
        assert not turn.session._speech_pending()
    finally:
        await turn.close()
