"""**The clause pipeline is serial, and a stalled socket stops the engine.**

Two sequence tests rehomed from `tests/rules/test_clause_lookahead.py` when
task 84 removed the lookahead. The file they came from was task 71's, and all
but these two of its fifteen tests were about a state that only the lookahead
could reach: a clause synthesised and waiting behind another clause's frames.
These two are about the pipeline that is actually here, and both of them are
the control that task 71's file ran against the serial code and passed.

WHAT THEY ASSERT, and it is results 70's invariant 8b from the brain's side.
`_run_queue` awaits each clause's whole `_speak` -- engine stream exhausted
and every frame handed to the socket -- before pulling the next, so clause
N+1's synthesis cannot start until N is fully written. Over 588 boundaries on
five nights the next clause's request went out a median 0.1 ms after the
previous clause's last byte and the engine's first byte came back 574.5 ms
later: 338.0 s of 2,720.1 s of reply production, 12.4 % of all speaking wall
time, with 95.1 % of those boundaries already holding the next clause's TEXT.
Only the synthesis was missing. Task 71 built a producer that ran a clause
ahead of the sender to spend that window, and results 78 Part C closed it: the
speech service holds one graph set with shared buffers and KV caches per
process, so a second synthesis cannot overlap the first in this engine and
running ahead buys nothing. Task 84 removed the feature; these two tests are
what is left standing, and they now assert the serial shape as the only shape.

They are SEQUENCE tests in CLAUDE.md's sense: they drive a state ORDER through
the production path and assert on what happened in what order, rather than
poking one predicate with the state that predicate wants. That is why the TTS
stub's requests and the socket's frames go on ONE list (`events`) and not two
-- the interleaving is the measurement, and two lists cannot show an
interleaving.

Offline, with fakes: no engine, no TTS endpoint, no Pi.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import pause_ms_for, shape_text

asyncio_test = pytest.mark.asyncio

RATE = 24000
MS_PER_CHAR = 60.0
#: One 20 ms frame at `RATE`, in bytes -- `_send_frames`' own arithmetic.
FRAME_BYTES = RATE * 2 * 20 // 1000

#: Two clauses the driven cutter emits as two clauses, pinned by an assertion
#: in every test that uses them rather than assumed: a change in the cutter
#: must break these loudly, not silently re-shape what they measure.
DELTA_ONE = "One two three four five. "
DELTA_TWO = "Six seven eight nine ten."
CLAUSE_ONE = shape_text("One two three four five.")
CLAUSE_TWO = shape_text("Six seven eight nine ten.")


def clause_bytes(text: str) -> int:
    """What `StubTtsEngine.stream` produces for one clause, in bytes."""
    return 2 * int(RATE * len(text) * MS_PER_CHAR / 1000.0)


def silence_bytes(ms: int) -> int:
    """What `VoiceSession._silence(ms)` produces, in bytes."""
    return 2 * int(RATE * ms / 1000.0)


#: Clause one's own audio, and then the same with the sentence pause `_speak`
#: sends behind it. Two numbers because "the current clause's last frame" is
#: the first of them and the next clause's request must stand after the
#: second, and a test that used one for the other would be asserting the
#: pause's 200 ms twice.
ONE_BYTES = clause_bytes(CLAUSE_ONE)
ONE_TOTAL = ONE_BYTES + silence_bytes(pause_ms_for(DELTA_ONE))


class Sink:
    """The socket. **JSON frames and PCM frames on one ordered list.**

    Every other voice test in this tree keeps `frames` and `binary` in two
    lists, which is enough when the question is "what was sent". The question
    here is "what was sent BEFORE what", and across the two kinds, so the
    order goes in `events` as it happens: `("request", text)` from the engine,
    `("pcm", running_total)` from this sink, `("frame", type)` from the JSON
    side.

    `hold_after` stops the socket dead once that many bytes have been taken,
    which is the stalled Pi of task 71's brief A.4; `per_frame_s` makes it
    merely slow, which is what holds a clause on the wire long enough for the
    ordering of the next request to mean something.
    """

    def __init__(self, events: list[tuple]) -> None:
        self.events = events
        self.frames: list[dict] = []
        self.total = 0
        self.hold_after: int | None = None
        self.per_frame_s = 0.0
        self.gate = asyncio.Event()

    async def json(self, frame) -> None:
        kind = str(frame.get("type"))
        self.frames.append(frame)
        self.events.append(("frame", kind))

    async def bytes(self, data: bytes) -> None:
        """**Counted where the frame is HANDED OVER, not where it lands.**

        `_cancel_tts` sends `audio.cancelled` after `_drop` is set, so a frame
        already inside `send_bytes` is on this side of it; on the wire the
        order is the handover order. Every reader of `total` in this file
        reads it between two sends, where the two are equal anyway.
        """
        if self.hold_after is not None and self.total >= self.hold_after:
            await self.gate.wait()
        self.total += len(data)
        self.events.append(("pcm", self.total))
        if self.per_frame_s:
            await asyncio.sleep(self.per_frame_s)

    def release(self) -> None:
        self.gate.set()


class TracingTts:
    """`StubTtsEngine` with the instant its request leaves on the shared list.

    The event is appended inside `stream`'s body, so it fires when the
    generator is first pulled -- which is when `_speak` has actually asked the
    engine for this clause, and not when the coroutine object was made.
    """

    def __init__(self, events: list[tuple], **kwargs) -> None:
        self.inner = StubTtsEngine(sample_rate=RATE, ms_per_char=MS_PER_CHAR, **kwargs)
        self.events = events

    @property
    def sample_rate(self) -> int:
        return self.inner.sample_rate

    @property
    def requests(self) -> list[tuple[str, str | None]]:
        return self.inner.requests

    @property
    def texts(self) -> list[str]:
        return [text for text, _ in self.inner.requests]

    async def health(self) -> dict:
        return await self.inner.health()

    async def stream(self, text: str, instruct: str | None = None):
        self.events.append(("request", text))
        async for chunk in self.inner.stream(text, instruct):
            yield chunk

    async def aclose(self) -> None:
        await self.inner.aclose()


class Reply:
    """A driven `VoiceSession` speaking one reply onto one `Sink`."""

    def __init__(self, *, session_id: str = "reachy", run_id: str = "r84serial") -> None:
        self.session_id = session_id
        self.run_id = run_id
        # The one ordered list: the engine's requests and the socket's frames
        # interleaved, because the interleaving IS the measurement.
        self.events: list[tuple] = []
        self.sink = Sink(self.events)
        self.tts = TracingTts(self.events)
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=VoiceConfig(),
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            ledger=self.rows.append,
            session_id=session_id,
            trace=False,
        )
        self.session.driven = True
        self.session._turn_run_id = run_id

    async def deliver(self, *deltas: str) -> None:
        """The deltas, with **no drain between them**.

        Waiting for the pipeline to empty after every delta would make the
        ordering these tests are about unobservable: the window they measure
        is exactly the one a drain closes.
        """
        for text in deltas:
            await self.session._on_delta(text)

    async def terminal(self, state: str = "final") -> None:
        await self.session._on_terminal(state)

    def spoken_out(self) -> bool:
        """Is every clause of this reply off the pipeline and on the socket?"""
        return not self.session._speech_pending()

    async def close(self) -> None:
        self.sink.release()
        await self.session.aclose()


async def until(predicate, timeout_s: float = 5.0, what="") -> None:
    """The tree's `until`, with `what` allowed to be a CALLABLE.

    It is allowed to be one because an f-string argument is evaluated where
    the call is WRITTEN, so a message built there reports the state before the
    wait rather than the state that failed it. The values in a failure message
    are read when it fails.
    """
    for _ in range(int(timeout_s * 1000)):
        if predicate():
            return
        await asyncio.sleep(0.001)
    text = what() if callable(what) else what
    raise AssertionError(text or "the condition never became true")


async def settle(seconds: float = 0.3) -> None:
    """Task 67's settle, and its reason: an assertion that nothing MORE
    arrived is only a measurement if something more had the time to."""
    await asyncio.sleep(seconds)


def sent_at(events: list[tuple], index: int) -> int:
    """PCM bytes on the socket at `events[index]`."""
    for kind, value in reversed(events[:index]):
        if kind == "pcm":
            return int(value)
    return 0


@pytest.fixture(autouse=True)
def _clean_registries():
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


@asyncio_test
async def test_the_next_clauses_request_waits_for_this_clauses_last_frame():
    """**Invariant 8b, from the brain's side: the pipeline is serial.**

    Clause 2's request does not leave until clause 1's last frame -- its
    trailing pause included -- is on the socket. That is the 0.1 ms of results
    70 seen from this end, and it is why the per-boundary gap IS the engine's
    time to first byte and nothing else.

    The socket is deliberately slow (`per_frame_s`), so that "the request came
    after the last frame" is a real ordering on a real wait and not two events
    that happened to land in one tick.
    """
    reply = Reply()
    reply.sink.per_frame_s = 0.001
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO)
        await reply.terminal()
        await until(lambda: reply.spoken_out() and reply.sink.total >= ONE_TOTAL,
                    what="the reply never finished sending")

        assert reply.tts.texts == [CLAUSE_ONE, CLAUSE_TWO], reply.tts.texts
        request_two = reply.events.index(("request", CLAUSE_TWO))
        last_frame_of_one = reply.events.index(("pcm", ONE_BYTES))
        assert request_two > last_frame_of_one, (
            "clause 2 was asked for before clause 1 was written: the clause "
            "pipeline is not serial and invariant 8b no longer reads"
        )
        # The whole clause, its pause included, was out before the next request.
        assert sent_at(reply.events, request_two) == ONE_TOTAL
    finally:
        await reply.close()


@asyncio_test
async def test_a_socket_that_stops_reading_stops_the_engine():
    """**The backpressure chain, and it reaches the TTS box.**

    `Qwen3TtsEngine.stream` is pull-based (`tts.py`, `aiter_bytes`), so for as
    long as nobody resumes the generator the engine's HTTP body goes unread
    and the stall reaches the TTS box. `_speak` keeps that chain by sending
    inside its own `async for`: a socket that stops taking frames stops the
    loop that is pulling the engine.

    Four clauses are offered to a socket that takes one frame and then stops.
    **Exactly one request may leave** -- the clause being sent. A second would
    mean the gateway synthesising into memory against a robot that is not
    playing anything. (Task 71's producer made it two, one being sent and one
    held; task 84 removed the held one.)

    And it is a stall and not a wedge: the socket reads again and the reply
    finishes. A backpressure that could not be released would be a worse fault
    than the gap it was built to close.
    """
    reply = Reply()
    reply.sink.hold_after = FRAME_BYTES
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO,
                            "Eleven twelve thirteen fourteen. ",
                            "Fifteen sixteen seventeen eighteen.")
        await until(
            lambda: reply.sink.total >= FRAME_BYTES,
            what=lambda: (
                "the socket never took a frame at all, so nothing was stalled: "
                f"bytes={reply.sink.total}, requests={reply.tts.texts}"
            ),
        )
        await settle()

        assert len(reply.tts.texts) == 1, (
            f"{len(reply.tts.texts)} TTS requests left for a socket that stopped "
            f"reading after {FRAME_BYTES} bytes: {reply.tts.texts}"
        )
        assert reply.sink.total == FRAME_BYTES
        # The pipeline is stopped, not spinning: nothing more went out.
        await settle(0.2)
        assert reply.sink.total == FRAME_BYTES
        assert len(reply.tts.texts) == 1, reply.tts.texts
        # And the text it has not synthesised is still queued, not dropped.
        assert not reply.session._queue.empty()

        reply.sink.release()
        await reply.terminal()
        await until(lambda: reply.spoken_out(), timeout_s=20.0,
                    what="the reply never resumed after the socket read again")
        assert len(reply.tts.texts) == 4, reply.tts.texts
    finally:
        await reply.close()
