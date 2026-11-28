"""**A TOOL TURN through the voice session, end to end.**

**THE NAME IS HISTORY AND THE PATH IS LOAD-BEARING.** This file was written
for task 71 (2026-09-23) to reproduce a live regression seen with
`BRAIN_CLAUSE_LOOKAHEAD=1`: the robot said *"Give me a sec -- let me actually
pull it rather than guess"* and then never looked anything up, the ledger
reading **`tool_loop` with `iterations 0, calls 0, ms 0`** beside
`tools_offered: 9`. It did not reproduce it, and section 3 says why in data.
Task 84 removed the lookahead and this file was NOT renamed with it:
`brain/src/brain/gateway_voice/tts.py` cites it BY PATH twice (`:1099`,
`:1197`) as the ordering rule that keeps `BRAIN_CLAUSE_TRIM_HEAD` off by
default, and `bench/74/gx10-1/arms.py:21` loads it by path as a module. A
rename is a three-site edit, one of those sites is a bench record this repo
does not rewrite, and none of it is worth a file name.

**What it is now**: the only test in the tree that drives a tool turn against
the real speech pipeline. Every other tool-loop test hands the engine a
`SpeechProgress` it moves by hand. A refutation that runs is worth more than
one that is reasoned, and this is the one that runs.

WHAT IT DRIVES, end to end and with nothing hand-moved:

* a real `RunEngine` in `first_clause_hold`, with a real `ToolRegistry`, whose
  `speech_progress` is the real `pacing.PROGRESS` registry;
* a real `Hub` and a real `RunObserver`, so the reply reaches the speaker the
  way it does on the robot and not through a test's own call;
* a real driven `VoiceSession`, its worker, its trim and its socket;
* the model emitting a filler clause, request 1 aborted AT that clause, the
  hold released by audio the session really made, a continuation that asks for
  a tool, the tool returning, and the rest of the reply generated and spoken.

**THE TWO RATES ARE THE POINT** (task 71 Part C amendment). An engine stub
that yields a whole clause the instant its time to first byte elapses is an
engine of infinite speed: against any finite sink the pipeline saturates, the
speaking task blocks inside the stream, and a feature that did nothing live
looks like it worked. That stub cost a night. So both rates are modelled here,
on absolute clocks, from `bench/71/gx10-1/gap_demo.py`'s live-rate arm: the
engine produces at **1/0.67 = 1.4925** audio seconds per wall second (its RTF,
results 06 and 17 C.2) and the socket accepts at **1.49** (4.56 s of audio
handed over in 3.06 s on Ryan's turns of 2026-09-23 06:19Z). The 1.0x sink is
kept as the second arm because it is the one that backs the socket up.

Offline, with fakes, throughout: no engine, no TTS endpoint, no Pi.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from array import array

import pytest
from brain.body import Hub
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_ENV,
    CLAUSE_TRIM_HEAD_ENV,
    CLAUSE_TRIM_LEVEL_DBFS,
    TTS_FRAME_MS,
)
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import RunEngine, Turn
from brain.turn.engine import PACING_POLL_S
from brain.turn.pacing import (
    MODE_FIRST_CLAUSE_HOLD,
    PROGRESS,
    RELEASE_EVENT,
    RELEASE_POLL,
    PacingConfig,
)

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
#: to first byte -- 9:1, against the live 2.4 s against 575 ms, 4:1.
TTFB_S = 0.12
MS_PER_CHAR = 20.0

#: Request 1. The first sentence is over the deployed first-cut floor (37
#: spoken characters, `BRAIN_FIRST_CLAUSE_MIN_S=2.0`), so the cutter releases
#: it and the engine's own `cut_at_first_clause` aborts request 1 there.
FILLER = (
    "Give me a sec, let me actually pull it rather than guess. "
    "I would rather read it than paraphrase my own guess back at you. "
)
#: What the model says once the tool has answered. Several clauses, so the
#: continuation is a sequence on the socket and not one send.
TAIL = (
    "Got it this time. Here is what is actually out there. "
    "An election was called for the twenty fourth of October. "
    "Two years early, so the writs are already issued."
)


def words(text: str) -> list[TextDelta]:
    """`text` as word-sized deltas, each keeping its leading space."""
    return [TextDelta(text=w) for w in re.findall(r"\s*\S+|\s+", text)]


#: **The clause's own shape**, from gx10-2's measurement of stored Qwen3-TTS
#: PCM -- the measurement `ClauseSilenceTrim` was built on (21d6232a): about
#: 480 ms of TRUE silence before the first speech sample of every clause and
#: about 165 ms after the last, constant rather than proportional.
HEAD_SILENCE_MS = 480
TAIL_SILENCE_MS = 165
#: **Every real onset is ramped, never a step.** gx10-2 measured the first
#: 10 ms frame over -40 dBFS at -21 to -39 dBFS, reaching working level 20-40
#: ms later; the trim keeps 40 ms of pre-roll *because* of that attack. A
#: 30 ms ramp puts the first frame at about -31 dBFS -- inside the measured
#: band, and well over the trim's -50 dBFS threshold, so the onset is found on
#: the frame it really starts on.
ONSET_RAMP_MS = 30
#: Working level: a 140 Hz tone at 0.2 of full scale is -17 dBFS RMS, the
#: level of the stored clauses the trim's numbers came from. 140 Hz divides
#: `RATE` into whole cycles, so the table below loops phase-continuously.
TONE_HZ = 140
TONE_PEAK = 0.2
#: The sample value `CLAUSE_TRIM_LEVEL_DBFS` corresponds to, so "audible" in
#: this file means audible TO THE TRIM: one threshold, read from the
#: production constant, for the sink below and for section 1's peak assertion.
TRIM_FLOOR_PEAK = int(32768.0 * 10.0 ** (CLAUSE_TRIM_LEVEL_DBFS / 20.0))

#: One second of that tone, built once. Per-sample trigonometry on the path
#: between a paced engine and a paced sink would be the harness spending the
#: wall clock it is measuring.
_TONE = array(
    "h",
    (
        int(32767 * TONE_PEAK * math.sin(2.0 * math.pi * TONE_HZ * i / RATE))
        for i in range(RATE)
    ),
)


def clause_pcm(start: int, count: int, *, head: int, body: int, ramp: int) -> bytes:
    """`count` samples of one clause, from absolute sample `start`.

    Silence, then a ramped onset, then the tone at working level, then
    silence -- the shape of the thing, not merely the byte count of it.
    """
    out = array("h")
    for i in range(start, start + count):
        j = i - head
        if j < 0 or j >= body:
            out.append(0)
            continue
        value = _TONE[j % len(_TONE)]
        if j < ramp:
            value = int(value * (j + 1) / ramp)
        out.append(value)
    return out.tobytes()


def audible_samples(samples: array) -> int:
    """How many of `samples` are over the trim's own threshold.

    One threshold for the engine's side and the socket's side, read from
    `CLAUSE_TRIM_LEVEL_DBFS` like `TRIM_FLOOR_PEAK` above, so "the sound the
    engine made" and "the sound the socket got" are the same quantity counted
    twice rather than two quantities that happen to agree.
    """
    return sum(1 for v in samples if v > TRIM_FLOOR_PEAK or v < -TRIM_FLOOR_PEAK)


class TtfbTts:
    """A TTS engine with a time to first byte, a production rate **and a level**.

    `bench/71/gx10-1/gap_demo.py`'s engine, and its docstring's warning is why
    the rate is here: without it the stub is infinitely fast, the pipeline
    saturates against any sink, and the speaking task blocks inside the
    stream -- which is the state that made an offline harness report a working
    lookahead while the live one held nothing at all (task 71 Part C). The
    feature is gone; the reason this stub has a rate is not.

    **AND WHY THE AUDIO IS AUDIO.** This engine used to yield `b"\\x00\\x00"`
    -- digital silence at the right rate and the right length. The clause
    silence trim (21d6232a) is keyed on LEVEL, not on zeros, exactly because
    gx10-2 found the real head is QUIET rather than digitally silent, so to
    the trim this harness's whole clause read as one long silent head: with
    `BRAIN_CLAUSE_TRIM_HEAD=1` the head hold held the filler to its bound and
    the first PCM landed after the tool ran. That is a fault in the stand-in,
    not in the trim -- a dry run has to exercise the same modality as the real
    payload, and a stand-in that cannot fail the way the real one can is not
    one. So the clause now has the engine's measured shape, silent head
    included, and the sequence below is proved THROUGH the trim rather than
    around it.
    """

    sample_rate = RATE

    def __init__(self, events: list[tuple], *, ttfb_s: float = TTFB_S,
                 ms_per_char: float = MS_PER_CHAR, rate: float = ENGINE_RATE,
                 head_silence_ms: int = HEAD_SILENCE_MS,
                 tail_silence_ms: int = TAIL_SILENCE_MS) -> None:
        self.events = events
        self.ttfb_s = ttfb_s
        self.ms_per_char = ms_per_char
        self.rate = float(rate)
        self.head_silence_ms = int(head_silence_ms)
        self.tail_silence_ms = int(tail_silence_ms)
        self.requests: list[str] = []
        #: Audible samples handed OUT of this engine, one entry per request,
        #: parallel to `requests`. The other half of section 5's ledger.
        self.produced_audible: list[int] = []

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        # Inside the body, so it fires when the producer actually pulls the
        # generator and not when the coroutine object was made.
        self.requests.append(text)
        self.produced_audible.append(0)
        mine = len(self.produced_audible) - 1
        self.events.append(("tts_request", text))
        await asyncio.sleep(self.ttfb_s)
        # The spoken length is `ms_per_char` as it always was; the head and
        # the tail are ADDED to it, because on the robot they are added too --
        # the engine emits them on top of the speech, which is why the trim
        # can take them off without taking a syllable with them.
        head = int(self.sample_rate * self.head_silence_ms / 1000.0)
        body = int(self.sample_rate * len(text) * self.ms_per_char / 1000.0)
        tail = int(self.sample_rate * self.tail_silence_ms / 1000.0)
        ramp = max(1, int(self.sample_rate * ONSET_RAMP_MS / 1000.0))
        total = head + body + tail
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
            piece = clause_pcm(sent, n, head=head, body=body, ramp=ramp)
            made = array("h")
            made.frombytes(piece)
            self.produced_audible[mine] += audible_samples(made)
            yield piece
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
        #: **When the gateway handed over the clause's first PCM**, and when it
        #: handed over the first PCM WITH SPEECH IN IT -- both on the monotonic
        #: clock and BEFORE this sink's own pacing sleep, so they are arrivals
        #: at the socket rather than at the speaker. Section 4 reads them.
        #: The second is the one the person in the room hears, and it is the
        #: one the rolling tail window used to move: a clause's leading
        #: silence goes out promptly and the ONSET arrives 440 ms of audio
        #: late, which is the same delay heard a different way.
        self.first_pcm_at: float | None = None
        self.first_audible_at: float | None = None
        #: The largest sample the socket was ever given. It exists so the
        #: file can assert that what reached the wire was AUDIO -- the whole
        #: of the fault this harness had, and one an edit could reintroduce
        #: without any assertion below noticing.
        self.peak = 0
        #: **How much SOUND the socket was given**, in samples over the trim's
        #: own threshold. The byte total above counts silence too, and silence
        #: is exactly what the head hold drops on purpose, so a "was anything
        #: lost?" question asked in bytes cannot be answered. Asked in audible
        #: samples it can: section 5 compares this against what the engine
        #: PRODUCED and the two are equal or a syllable went missing.
        self.audible = 0
        self._next: float | None = None

    async def json(self, frame) -> None:
        self.frames.append(frame)
        self.events.append(("frame", str(frame.get("type"))))

    async def bytes(self, data: bytes) -> None:
        now_wall = time.monotonic()
        if self.first_pcm_at is None:
            self.first_pcm_at = now_wall
        if any(data):
            samples = array("h")
            samples.frombytes(data)
            self.audible += audible_samples(samples)
            if self.first_audible_at is None and (
                max(max(samples), -min(samples)) > TRIM_FLOOR_PEAK
            ):
                self.first_audible_at = now_wall
        now = asyncio.get_running_loop().time()
        if self._next is None:
            self._next = now
        if self._next > now:
            await asyncio.sleep(self._next - now)
        self._next += FRAME_S * (len(data) / FRAME_BYTES) / self.rate
        self.total += len(data)
        if self.peak == 0 and any(data):
            samples = array("h")
            samples.frombytes(data)
            self.peak = max(max(samples), -min(samples))
        self.events.append(("pcm", self.total))

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]


#: **The continuation's time to first delta, and it is NOT scaled.** Task 65's
#: final supervised live window, `docs/results/65-continuation-and-clause-
#: benchmarks.md:16`: "the elapsed time from sending that continuation to its
#: first delta was 901, 977 and 981 ms (median 977 ms)", on all three
#: multi-profile hold arms that aborted request 1 at a clause boundary -- this
#: exact path, at 19.2k prompt tokens with 17.6k cached. The live production
#: figures either side of it are request 2 TTFT p50 **0.563 s** and **0.690 s**
#: (`bench/12/release/decision.txt:15`, two builds, not an A/B).
#:
#: **The margin, so a reader can check it rather than take it.** With the head
#: hold ON the first PCM of the filler cannot leave before the engine has made
#: the clause's silent head, less the trim's 40 ms of pre-roll: 440 ms of audio
#: at the engine's 1.4925x is **295 ms** after its first byte. The tool cannot
#: run before the hold releases and the continuation answers.
#:
#: **THAT NUMBER WAS 616 ms IN THIS DOCSTRING UNTIL 2026-09-23, AND THE 176 ms
#: THE CORRECTION ADDS ARE THE WHOLE OF THE SUPPOSED RACE.** It carried the
#: trim's 440 ms tail window as a second term, and the tail window was removed
#: at `46a72742` -- "the tail is not trimmed by holding: the pause pays for it
#: instead". Nothing is held for the tail any more (`tts.py`,
#: `ClauseSilenceTrim`: "every byte goes out the instant it arrives"), so the
#: head is the only hold left and the sum was one release behind the code it
#: described. Every margin computed off 616 is short by 176 ms.
#:
#: **The corner that was thought to be a near thing, and measured is not.**
#: `BRAIN_FIRST_CLAUSE_RELEASE=event` submits the continuation on the audio
#: mark instead of up to `PACING_POLL_S` after it (p50 0.001 s against 0.213,
#: `bench/12/release/decision.txt:6-11`), which is 212 ms off the tool's side
#: of the race; and the mark it waits on is `audio.start`, which the head hold
#: does NOT move (`session.py`, the OPEN-ONLY record: the producer puts a
#: bytes-less chunk when the trim is still holding the head, precisely so
#: `audio.start` keeps the timing it always had). So at the live state -- both
#: knobs on -- the fast corner was reasoned to be about -52 ms, the filler's
#: first PCM arriving AFTER the tool. **Driven, it is +358 ms the other way**,
#: because of the 176 ms above and because the event release still leaves the
#: tool the continuation's whole TTFT to wait out. Section 5 is that
#: measurement, and it asserts the SOUND rather than the ordering.
#:
#: **Both knobs are ON in the live brain** (pid 2550066's environ, read
#: 2026-09-23: `BRAIN_CLAUSE_TRIM_HEAD=1`, `BRAIN_FIRST_CLAUSE_RELEASE=event`;
#: `BRAIN_CLAUSE_LOOKAHEAD` read 0 and task 84 removed it). This docstring
#: said "two knobs, both off
#: today" while the head hold had been on since 19:07:21Z the evening before;
#: it was a claim about a file the writer could not read, and it is why a
#: section that DRIVES the live state is now in this file rather than a
#: paragraph that reasons about it.
#:
#: **Why this one is at its live value while the engine's clock above is at a
#: third of it.** The engine's `TTFB_S` cancels out of the sequence under test:
#: it delays the first PCM and the tool boundary equally. What does not cancel
#: is a race between two ABSOLUTE constants -- the clause silence trim's
#: window (`CLAUSE_TRIM_TAIL_MAX_MS` + the post-roll, 440 ms of audio held
#: before the socket sees the first byte past the onset) and the pacing hold's
#: poll (`PACING_POLL_S`, 0.25 s) plus this. Both live in production code and
#: neither scales with a test's clock, so scaling the third term is the one
#: compression that would decide the assertion by arithmetic instead of by the
#: pipeline. A model that answers the continuation instantly is the same fault
#: as an engine of infinite speed, on the other side of the same turn, and it
#: is the fault that made this file fail with `BRAIN_CLAUSE_TRIM_HEAD=1`.
CONTINUATION_TTFT_S = 0.977


class ScriptedGateway:
    """`tests/rules/test_tool_loop.py`'s gateway, with the events list added.

    `script[k]` is the deltas the k-th `stream_turn` yields. A float in a pass
    is a sleep, which is how request 1 is made to outlive its own abort: the
    engine goes on holding the stream open until the brain closes it.

    **The continuation prefills.** `ttft_s` is spent before the first delta of
    the request that carries `continue_final_message` -- the one the hold
    releases and the one that asks for the tool. Requests 1 and 3 keep a
    time to first delta of zero: the tree has no published figure for them,
    and neither sits inside the ordering under test (request 1 is upstream of
    every event in it, request 3 is downstream of the tool).
    """

    def __init__(self, script, events: list[tuple], *,
                 ttft_s: float = CONTINUATION_TTFT_S,
                 req1_ttft_s: float = 0.0) -> None:
        self.script = [list(p) for p in script]
        self.events = events
        self.ttft_s = float(ttft_s)
        #: **Request 1's own time to first delta, and section 5 needs it
        #: non-zero to drive `BRAIN_FIRST_CLAUSE_RELEASE=event` AT ALL.**
        #:
        #: The driven run observer resets the session's `SpeechProgress` on
        #: `user_message_ack` (`gateway_voice/driven.py:435`), and a reset
        #: drops the first-audio waiters. With request 1 answering in zero
        #: time the engine's deltas, the abort and the hold all run inside one
        #: scheduling step, so the hold registers its waiter BEFORE the hub's
        #: pump has delivered the ack -- and the reset 2 ms later throws that
        #: waiter away. The hold then falls back to polling while the ledger
        #: row still reads `hold_release_mode: event`, which is a knob that
        #: reads on and behaves off. Measured 2026-09-23: with request 1 at
        #: zero the hold is 0.251 s in BOTH modes; with request 1 at 0.30 s
        #: the ack is long past, the waiter survives, and the hold is 0.135 s
        #: under `event` against 0.251 under `poll`.
        #:
        #: Live this cannot happen -- the ack goes out at the top of the turn
        #: and request 1 costs hundreds of milliseconds -- so it is the stub's
        #: fault, in the family this file's own header names: an engine of
        #: infinite speed makes a feature look like whatever the scheduler
        #: happened to do. Sections 1 to 4 keep zero because none of them
        #: turns the knob on.
        self.req1_ttft_s = float(req1_ttft_s)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        self.events.append(("model_request", len(self.requests)))
        continuation = bool(getattr(req, "continue_final_message", False))
        ttft = self.ttft_s if continuation else self.req1_ttft_s
        return self._run(self.script[index] if self.script else [], ttft)

    async def _run(self, deltas, ttft_s: float = 0.0):
        if ttft_s > 0:
            await asyncio.sleep(ttft_s)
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

    def __init__(self, tmp_path, *, sink_rate: float,
                 trim_head: bool | None = None, monkeypatch=None,
                 release: str = RELEASE_POLL,
                 ttft_s: float = CONTINUATION_TTFT_S,
                 req1_ttft_s: float = 0.0) -> None:
        self.events: list[tuple] = []
        self.tool_calls: list[str] = []
        #: When the tool's executor ran, on the monotonic clock. The events
        #: list ORDERS it against the socket; this DATES it, so an arm can
        #: report a margin in milliseconds and not only a verdict.
        self.tool_at: float | None = None
        self.hub = Hub()
        self.observers = RunObservers(self.hub)
        self.tts = TtfbTts(self.events)
        self.sink = RealTimeSink(self.events, rate=sink_rate)
        self.rows: list[dict] = []
        if trim_head is not None:
            # The session reads this knob ONCE, in its constructor
            # (`session.py:652`), so it is pinned here and not in a test body.
            # Pinned rather than inherited, so the arms below prove the
            # sequence in both states whatever the ambient environment says.
            assert monkeypatch is not None, "pinning the knob needs monkeypatch"
            monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "1" if trim_head else "0")
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=VoiceConfig(),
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
            ttft_s=ttft_s,
            req1_ttft_s=req1_ttft_s,
        )
        self.store = Store.open(tmp_path / "hexapod.db")
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            broadcast=self.hub.broadcast,
            tools=ToolRegistry([self._tool()]),
            # `release` is `BRAIN_FIRST_CLAUSE_RELEASE`, and passing it here
            # rather than through the environment IS that knob: `from_env`
            # reads the variable into this one field and nothing else
            # (`brain/turn/pacing.py:728-730`).
            pacing=PacingConfig(
                mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=4.0, hold_release=release,
                one_request=False,  # BRIEF 680: the two-request harness
            ),
            speech_progress=PROGRESS.get,
        )

    def _tool(self) -> Tool:
        async def weather(args, ctx):
            self.tool_calls.append("weather")
            self.tool_at = time.monotonic()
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
            f"the reply never left the pipeline: "
            f"tts requests={self.tts.requests!r}, bytes={self.sink.total:d}"
        )

    def tool_loop_row(self) -> dict:
        rows = [
            json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in self.store.query("ledger", order="id asc")
            if r["source"] == "gateway"
        ]
        loop = [r for r in rows if r.get("event") == "tool_loop"]
        assert len(loop) == 1, f"exactly one tool_loop row per turn: {loop!r}"
        return loop[0]

    def pacing_row(self) -> dict:
        """The turn's one `decode_pacing` row: what the HOLD did."""
        rows = [
            json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in self.store.query("ledger", order="id asc")
            if r["source"] == "gateway"
        ]
        paced = [r for r in rows if r.get("event") == "decode_pacing"]
        assert len(paced) == 1, f"one decode_pacing row per turn: {paced!r}"
        return paced[0]

    def index_of(self, kind: str, nth: int = 1) -> int:
        seen = 0
        for i, (k, _v) in enumerate(self.events):
            if k == kind:
                seen += 1
                if seen == nth:
                    return i
        raise AssertionError(f"no {kind} #{nth:d} in {self.events!r}")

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
# 1. the sequence: filler, tool, continuation
# --------------------------------------------------------------------------


@pytest.mark.parametrize("trim_head", [True, False], ids=["head-hold", "no-head-hold"])
@pytest.mark.parametrize(
    "sink_rate", [LIVE_SINK_RATE, SLOW_SINK_RATE], ids=["live-socket", "slow-sink"]
)
@asyncio_test
async def test_a_tool_turn_still_calls_its_tool(
    tmp_path, monkeypatch, sink_rate, trim_head
):
    """**The live failure, driven. It does not happen.**

    Ryan heard the filler and then nothing, and the `tool_loop` row read
    `iterations 0, calls 0`. This drives that exact turn -- a filler clause,
    request 1 aborted at it, the hold released by the session's own audio, a
    continuation that asks for a tool, the tool, the rest of the reply -- with
    the engine producing at its RTF and the socket draining at the live rate.
    The row reads `iterations 1, calls 1`.

    TASK 84: this ran at `clause_lookahead=1` and had a one-assertion control
    beside it at `=0` (`test_the_serial_path_takes_the_same_tool_turn`, "if
    this one ever diverges from it, the difference is the pipeline"). With one
    pipeline left the two arms are the same code, so the control folded into
    this test -- every claim it made is below, and this one makes more.

    **Both states of `BRAIN_CLAUSE_TRIM_HEAD`**, because the first PCM's
    arrival is what the head hold moves: with it on the clause's 480 ms silent
    head is withheld and dropped, so what reaches the socket first is the
    onset itself rather than silence. The promise stays audible before the
    tool either way -- which is what the trim is FOR, and it is only provable
    at all because this harness's clause has a level.

    **WHAT DECIDES IT, now that the clause is audio.** With the head hold OFF
    the leading silence goes straight out, so the first PCM is at the engine's
    first byte as it always was. With it ON nothing leaves until the onset is
    found (480 ms of audio) AND the trim's tail window has filled (a further
    `CLAUSE_TRIM_TAIL_MAX_MS` + post-roll = 440 ms, which the tail trim holds
    on EVERY clause with an onset, head knob or no head knob -- with the head
    hold off it is the leading silence that fills it). **That second term is
    gone**: `46a72742` stopped holding for the tail, so the head's 440 ms are
    the whole of it -- 295 ms of wall clock against a tool boundary that is
    the hold's release plus the continuation's own time to first delta. Both
    sides are measured; see `CONTINUATION_TTFT_S` and section 5.
    """
    turn = ToolTurn(
        tmp_path,
        sink_rate=sink_rate,
        trim_head=trim_head,
        monkeypatch=monkeypatch,
    )
    await turn.start()
    try:
        await turn.run()

        # THE FIELD THE LIVE FAILURE READS ZERO ON.
        row = turn.tool_loop_row()
        assert (row["iterations"], row["calls"]) == (1, 1), (
            f"the tool loop ran and did nothing, which is the live shape: {row!r}"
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
            f"audio.start is owed before the tool: {turn.sink.kinds()!r}"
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

        # AND WHAT WENT OUT WAS AUDIO. The sample the trim's own threshold
        # corresponds to, so this reads as the trim reads: a socket given
        # nothing but the old `b"\x00\x00"` fails here rather than passing
        # the sequence above on silence the trim never had to look at.
        assert turn.sink.peak > TRIM_FLOOR_PEAK, (
            f"the socket was given silence, so the trim was bypassed: "
            f"peak={turn.sink.peak:d}"
        )
    finally:
        await turn.close()


# --------------------------------------------------------------------------
# 2. the tool boundary is not a cancel
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_tool_boundary_cancels_no_synthesis(tmp_path):
    """**Task 71's prime suspect, driven rather than reasoned -- and it holds.**

    Task 71 taught `_cancel_tts` to cancel every synthesis rather than one, and
    a cancel that reaches further than it used to, landing at the point where a
    reply is interrupted and resumed, is exactly the shape that would discard a
    continuation. It did not happen, and the reason is structural rather than
    about that cancel: the turn engine has no `_cancel_tts` call site at a tool
    boundary at all. The session cancels on `tts_cancel`, on a barge-in, on an
    `aborted`/`error` terminal and on `aclose`, and a tool turn that ends
    `final` meets none of them. Task 84 put the cancel back to one task and the
    structural reason is untouched, so this stays: it asserts the consequence
    on the wire -- no `audio.cancelled` frame and exactly one `audio.start` for
    the whole reply -- and it is the only test in the tree that does.
    """
    turn = ToolTurn(tmp_path, sink_rate=LIVE_SINK_RATE)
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
    """**State left behind by turn one.**

    The live failures were consecutive turns in one brain process, so the
    question is whether the first turn leaves anything behind that costs the
    NEXT turn its tool. It does not -- and the live data already argued
    against it, because the first promise turn of that boot failed too. This
    drives the second turn through the same session, the same engine and the
    same registry, and asserts the pipeline is back where it started as well
    as the call being made.

    TASK 84: it was written about the producer's gate (`_ahead`, `_ahead_room`
    and the clause lanes) and it was run at `clause_lookahead=0` before those
    were removed, where it passed. The two gate fields it read are gone; the
    predicate that outlives them, `_speech_pending()`, is the one the rest of
    the tree drains on and is asserted below.
    """
    turn = ToolTurn(tmp_path, sink_rate=LIVE_SINK_RATE)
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

        # The pipeline is back where it started: nothing in flight, nothing
        # queued, and the worker free to take the next clause.
        assert turn.session._current is None
        assert turn.session._queue.empty()
        assert not turn.session._speech_pending()
    finally:
        await turn.close()

# --------------------------------------------------------------------------
# 4. the trim costs the first byte NOTHING
# --------------------------------------------------------------------------


#: One clause, short, over the same engine as section 1. Short because this
#: section times the FIRST byte and nothing after it: the clause's length
#: changes how long the arm runs and not what it measures.
FIRST_BYTE_CLAUSE = "Hello there."


async def first_pcm_seconds(monkeypatch, *, trim: bool) -> tuple[float, float, int]:
    """(first PCM, first AUDIBLE PCM, total bytes) for one clause.

    The two times are wall seconds from the `tts` frame; the bytes are what
    the socket was given. The engine is section 1's (480 ms silent head,
    ramped onset, a tone, 165 ms tail) at its real rate, and the head hold is
    pinned OFF -- the deployed state, so what is compared is the TRIM against
    no trim and not the head hold against itself.
    """
    monkeypatch.setenv(CLAUSE_TRIM_ENV, "1" if trim else "0")
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "0")
    events: list[tuple] = []
    tts = TtfbTts(events)
    sink = RealTimeSink(events)
    session = VoiceSession(
        send_json=sink.json,
        send_bytes=sink.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts,
    )
    started = time.monotonic()
    await session.on_tts({"type": "tts", "text": FIRST_BYTE_CLAUSE, "flush": True})
    for _ in range(4000):
        if not session._speech_pending():
            break
        await asyncio.sleep(0.001)
    else:
        raise AssertionError("the clause never left the pipeline")
    session._finish_turn("audio_end")
    assert sink.first_pcm_at is not None, "the socket was given no PCM at all"
    assert sink.first_audible_at is not None, "the socket was given no speech at all"
    return (
        sink.first_pcm_at - started,
        sink.first_audible_at - started,
        sink.total,
    )


@asyncio_test
async def test_the_trim_delays_the_first_audio_by_no_more_than_one_frame(monkeypatch):
    """**The regression test for the whole fault.**

    The trim's first shape (173c4b4e) held a rolling 440 ms window --
    `CLAUSE_TRIM_TAIL_MAX_MS` plus the post-roll -- so that it could cut the
    clause's trailing silence at the end. A rolling window delays EVERY byte
    that passes through it, not only the last ones, and 440 ms of audio at
    this engine's 1.4925x is ~295 ms of wall clock. So the tail cost ~295 ms
    at every clause to buy ~165 ms of removed silence, which is a design fault
    and not a tuning one: the delay is heard at the start of every clause and
    the silence it bought is heard only at the end of one.

    **WHICH BYTE IT MOVED, measured rather than assumed, because the two
    readings of "first PCM" disagree here.** With the head hold off -- the
    deployed state -- the clause's own 480 ms of leading silence goes straight
    out and FILLS the window on its way past, so the first BYTE left on time
    (0.135 s either way, against the trim off) and it was the ONSET that
    arrived 440 ms of audio late: 0.714 s with the trim on against 0.456 s
    with it off, 258 ms, on the arm this function drives. What the person in
    the room waits for is the first sound, not the first frame of silence, so
    that is the assertion that carries; the first byte is asserted beside it
    so that neither reading can regress unnoticed.

    Silence is silence, so the tail is no longer HELD FOR: every byte goes the
    instant it arrives and the trailing run is measured off what was already
    sent, then subtracted from the pause that follows it.
    """
    off_first, off_audible, off_bytes = await first_pcm_seconds(monkeypatch, trim=False)
    on_first, on_audible, on_bytes = await first_pcm_seconds(monkeypatch, trim=True)

    assert on_audible <= off_audible + FRAME_S, (
        f"the trim delays the first SOUND: {on_audible:.3f} s with it on against "
        f"{off_audible:.3f} s with it off, "
        f"{(on_audible - off_audible) * 1000:.0f} ms of added latency on every clause"
    )
    assert on_first <= off_first + FRAME_S, (
        f"the trim delays the first byte: {on_first:.3f} s against {off_first:.3f} s"
    )
    # ...and it is the PAUSE that pays for the tail, not the audio: with the
    # head hold off the clause's own bytes are now a pass-through, so the only
    # difference on the socket is the 165 ms of measured tail taken off the
    # 200 ms sentence pause behind it.
    assert off_bytes - on_bytes == RATE * 2 * TAIL_SILENCE_MS // 1000, (
        f"trim off {off_bytes} bytes, trim on {on_bytes}"
    )


# --------------------------------------------------------------------------
# 5. THE LIVE STATE: is the filler's SOUND ever lost?
# --------------------------------------------------------------------------


#: The two ends of the continuation's measured time to first delta, driven as
#: two arms rather than averaged into one. The fast end is the corner the
#: ordering was reasoned to invert in, so it is the arm that has to exist;
#: the median is beside it so a pass at the fast end cannot be a fluke of
#: the only value the file ever used.
LIVE_TTFT_FAST_S = 0.563
LIVE_TTFT_MEDIAN_S = CONTINUATION_TTFT_S
#: **Request 1 has to cost something for `release=event` to be on at all.**
#: `ScriptedGateway.req1_ttft_s` has the whole of why; 0.30 s is enough for
#: the run's `user_message_ack` to be delivered and its `SpeechProgress.reset`
#: spent before the hold arms, which is the live order and the only order in
#: which the knob under test is the knob being driven. Measured with it:
#: `hold_s` 0.135 s under `event` against 0.251 under `poll`.
LIVE_REQUEST1_TTFT_S = 0.30


@pytest.mark.parametrize(
    "ttft_s", [LIVE_TTFT_FAST_S, LIVE_TTFT_MEDIAN_S], ids=["ttft-fast", "ttft-median"]
)
@asyncio_test
async def test_the_filler_is_heard_whole_at_the_live_state(
    tmp_path, monkeypatch, ttft_s
):
    """**The brain's state as read on 2026-09-23: head hold ON, `release=event`.**

    **STALE AS A CLAIM ABOUT THE LIVE BRAIN, CORRECTED 2026-09-24.** The head
    hold was RETRACTED at 22:52:13Z on 2026-09-23 after Ryan reported clipped
    words (results 74 section K), and `BRAIN_CLAUSE_TRIM_HEAD=0` in the
    running process ever since -- read from the child that holds the store
    open, not from the `uv run` wrapper the unit reports as `MainPID`. This
    section therefore drives a combination the robot does NOT run today. It is
    kept, and kept running, because the knob is expected back once task 80
    re-derives the threshold and the pre-roll on a live population, and a
    section that only exists while a knob is on is a section nobody notices
    has rotted. The paragraph below is left in its original words as the
    reading it was, with its date and its pid.

    As read on 2026-09-23: sections 1 to 4 drive the head hold in both states
    and the SHIPPED poll release. The robot runs neither combination: pid
    2550066's environ has `BRAIN_CLAUSE_TRIM_HEAD=1` and
    `BRAIN_FIRST_CLAUSE_RELEASE=event` together, and together they were
    reasoned -- on this file's own arithmetic -- to put the tool ahead of the
    filler's first PCM at the fast end of the
    measured TTFT range. See `CONTINUATION_TTFT_S`: the arithmetic carried a
    tail window `46a72742` had already removed.

    **THE ASSERTION IS THE SOUND, AND THAT IS THE POINT OF THE SECTION.**
    Section 1 asserts an ORDERING -- first PCM before `tool_ran` -- and an
    ordering is stricter than the harm. The head hold does not delay the first
    non-silent frame; it drops the silence BEFORE it, so the tool starting a
    few tens of milliseconds earlier could cost nothing audible even if the
    ordering inverted. What would be a real fault is the filler's sound being
    LOST: held bytes discarded by a cancel at the tool boundary, so the robot
    promises to look something up and then goes silent on the promise. So this
    section counts sound in and sound out and requires them equal, and asks
    for the ordering afterwards, as a second and weaker question.

    Measured here on 2026-09-23 (live socket, request 1 at
    `LIVE_REQUEST1_TTFT_S` so the event release really fires; seconds from
    `engine.submit`). **The harness carried one clause of lookahead when these
    numbers were taken**, and task 84 removed it: the table is the record of
    that run, not a prediction of this one, and what is asserted below is the
    inequality and not these figures.

    | TTFT    | `audio.start` | first PCM | first SOUND | `tool_ran` | margin  |
    |---------|---------------|-----------|-------------|------------|---------|
    | 0.563 s | 0.436 s       | 0.759 s   | 0.773 s     | 1.001 s    | +228 ms |
    | 0.977 s | 0.437 s       | 0.761 s   | 0.775 s     | 1.416 s    | +642 ms |

    `hold_s` 0.135 s on both -- the hold released on the audio mark, not on a
    poll -- and every audible sample the engine made reached the socket in
    both, with no `_cancel_tts` and no `audio.cancelled`. The reasoned figure
    for the first row was **-52 ms**; the tool boundary is not a cancel
    (section 2 says why, structurally) and the head hold is not a way to lose
    a clause.
    """
    turn = ToolTurn(
        tmp_path,
        sink_rate=LIVE_SINK_RATE,
        trim_head=True,
        monkeypatch=monkeypatch,
        release=RELEASE_EVENT,
        ttft_s=ttft_s,
        req1_ttft_s=LIVE_REQUEST1_TTFT_S,
    )
    await turn.start()
    try:
        await turn.run()

        # The turn itself still worked, so the rest is about audio and not
        # about a turn that fell over before it made any.
        assert turn.tool_calls == ["weather"]
        row = turn.tool_loop_row()
        assert (row["iterations"], row["calls"]) == (1, 1), row

        # 0. AND THE KNOB UNDER TEST WAS ON. A `hold_release_mode` of
        #    `event` in the row is what the config SAID; `hold_s` under one
        #    poll interval is what the hold DID. Both, because the harness
        #    has already been seen to record the first while doing the second
        #    (`ScriptedGateway.req1_ttft_s`): an arm that quietly polls is not
        #    an arm at the live state, and nothing else in this test would
        #    notice -- the margins only get wider when the tool comes later.
        paced = turn.pacing_row()
        assert paced["hold_release_mode"] == RELEASE_EVENT, paced
        # BRIEF 675b: at the live state every clause 0 continues at the cut,
        # so there is no hold to release (`at_cut`, `hold_s` 0).
        assert paced["hold_release"] == "at_cut", paced
        assert paced["hold_s"] < PACING_POLL_S, (
            f"the hold released on a poll, not on the audio mark: "
            f"hold_s={paced['hold_s']:.3f} s against a {PACING_POLL_S:.2f} s poll "
            f"-- this arm is not driving `release=event`"
        )

        # 1. NOTHING CANCELLED. `_cancel_tts` writes a `speech_cancelled` row
        #    on EVERY cancel including the ones that send no frame (task 48
        #    Part B instrument 1), so this reads the cancels that happened and
        #    not merely the ones the wire would have shown.
        # `ledger=` takes the row the builder returns, a plain dict
        # (`turn/rows.py:80`), not the store's `{source, json}` envelope that
        # `tool_loop_row` above unwraps.
        cancelled = [
            r for r in turn.rows
            if isinstance(r, dict) and r.get("event") == "speech_cancelled"
        ]
        assert cancelled == [], (
            f"something cancelled the reply on a tool turn: {cancelled!r}"
        )
        assert "audio.cancelled" not in turn.sink.kinds(), turn.sink.kinds()

        # 2. THE FILLER'S SOUND WAS HEARD, ALL OF IT. Counted in samples over
        #    the trim's own threshold, so the head hold's dropped silence and
        #    the pause subtraction -- both of which move the BYTE count, and
        #    are meant to -- cannot hide a lost syllable or invent one.
        assert turn.sink.audible == sum(turn.tts.produced_audible), (
            f"sound was lost between the engine and the socket: the engine made "
            f"{sum(turn.tts.produced_audible):d} audible samples "
            f"({turn.tts.produced_audible!r}) and the socket was given "
            f"{turn.sink.audible:d}"
        )
        assert turn.tts.produced_audible[0] > 0, "the filler made no sound at all"

        # 3. AND IT WAS HEARD BEFORE THE TOOL RAN. The weaker question, asked
        #    last and on the SOUND rather than on the first frame: the promise
        #    is audible before the robot goes to work, which is what the
        #    person in the room is owed.
        assert turn.sink.first_audible_at is not None
        assert turn.tool_at is not None
        margin_ms = (turn.tool_at - turn.sink.first_audible_at) * 1000.0
        assert margin_ms > 0, (
            f"the tool ran {-margin_ms:.0f} ms before the filler was audible at "
            f"the socket (ttft {ttft_s:.3f} s)"
        )
        # The ordering section 1 asserts, restated at the live state so that a
        # regression in it is visible here too and not only in the sequence.
        assert turn.index_of("pcm", 1) < turn.index_of("tool_ran")
    finally:
        await turn.close()
