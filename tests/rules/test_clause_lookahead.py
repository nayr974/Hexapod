"""**One clause of lookahead: the synthesis of N+1 overlaps the sending of N.**

Task 71 Part A, and what it implements is results 70's measurement, carried in
`docs/rules/turn-latency-invariants.md` as invariant 8b: the clause pipeline
was strictly serial, `_run_queue` awaited each clause's whole `_speak` before
pulling the next, and so the per-boundary gap WAS the TTS engine's time to
first byte. Over 588 boundaries on five nights the next clause's request went
out a median 0.1 ms after the previous clause's last byte and the engine's
first byte came back 574.5 ms later -- 338.0 s of 2,720.1 s of reply
production, 12.4 % of all speaking wall time, with 95.1 % of those boundaries
already holding the next clause's TEXT. Only the synthesis was missing.

WHAT EACH TEST HERE IS AND IS NOT. Every one of the six is a SEQUENCE test, in
CLAUDE.md's sense: it drives a state ORDER through the production path and
asserts on what happened in what order, rather than poking one predicate with
the state that predicate wants. That is why the TTS stub's requests and the
socket's frames go on ONE list (`events`) and not two -- the interleaving is
the measurement, and two lists cannot show an interleaving. It is also why the
preconditions are assertions: five of the six are ABOUT a state that the
serial pipeline cannot reach (a clause synthesised and waiting behind another
clause's frames), so a test that quietly skipped when it could not reach that
state would pass for ever on the code it exists to refute.

EACH OF THE SIX WAS SEEN TO FAIL against the serial code before it was
trusted, on a reverted copy of this tree on tmpfs -- the method task 70 used,
and CLAUDE.md's "a check is seen to fail before it is trusted". The failure
text of each is in `docs/results/71-clause-lookahead.md`. So that those runs
fail on BEHAVIOUR and not on an `AttributeError`, every new attribute of the
session is read here through `getattr(..., default)`: a tree without task 71
then fails on "the next clause's request never went out while this one was
still sending", which is the finding, instead of on a missing field, which is
not.

`test_the_serial_path_is_still_there` is the control and the switch back
(`BRAIN_CLAUSE_LOOKAHEAD=0`, Part B.1). It is the one test in this file that
passes both ways, and it is supposed to: it asserts the behaviour the other
six refute.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.body import emotion as body_emotion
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
#: in every test that uses them rather than assumed: the cutter is untouched by
#: task 71 and a change in it must break these loudly, not silently re-shape
#: what they measure.
DELTA_ONE = "One two three four five. "
DELTA_TWO = "Six seven eight nine ten."
CLAUSE_ONE = shape_text("One two three four five.")
CLAUSE_TWO = shape_text("Six seven eight nine ten.")

#: The same pair with an `[EMOTION:curious]` standing at clause two's first
#: character. The tag is stripped from the spoken text before the cutter sees
#: it, so the clauses are the same two; what changes is that one tag is held
#: and has to be dated against audio that was made a clause early.
TAGGED = (DELTA_ONE, "[EMOTION:curious]" + DELTA_TWO)

#: A third clause, for the one state two cannot reach: with one clause of
#: lookahead the gate only SHUTS on the second take (`_ahead` 2 > 1), so the
#: producer can only be found waiting at `_await_lookahead_room` on the third.
DELTA_THREE = "Eleven twelve thirteen fourteen fifteen."
CLAUSE_THREE = shape_text(DELTA_THREE)


def clause_bytes(text: str) -> int:
    """What `StubTtsEngine.stream` produces for one clause, in bytes."""
    return 2 * int(RATE * len(text) * MS_PER_CHAR / 1000.0)


def silence_bytes(ms: int) -> int:
    """What `VoiceSession._silence(ms)` produces, in bytes."""
    return 2 * int(RATE * ms / 1000.0)


#: Clause one's own audio, and then the same with the sentence pause that
#: `_send_clause` sends behind it. Two numbers because "the current clause's
#: last frame" is the first of them and the next clause's anchor base is the
#: second, and a test that used one for the other would be asserting the
#: pause's 200 ms twice.
ONE_BYTES = clause_bytes(CLAUSE_ONE)
ONE_TOTAL = ONE_BYTES + silence_bytes(pause_ms_for(DELTA_ONE))


def config_for(lookahead: int) -> VoiceConfig:
    """A `VoiceConfig` with the knob set, on a tree that has the knob.

    **The fallback is what makes the reverted-copy run worth running.** A tree
    without task 71 has no `clause_lookahead` and exactly one pipeline, the
    serial one; building the config anyway lets these tests RUN there and fail
    on the behaviour they are about. Raising instead -- which this helper did
    when it was first written -- made all eight fail with "no such keyword",
    which proves the knob is absent and says nothing whatever about the gap
    between clauses. A check that fails for the wrong reason has not been seen
    to fail (CLAUDE.md).
    """
    try:
        return VoiceConfig(clause_lookahead=lookahead)
    except TypeError:
        return VoiceConfig()


class Sink:
    """The socket. **JSON frames and PCM frames on one ordered list.**

    Every other voice test in this tree keeps `frames` and `binary` in two
    lists, which is enough when the question is "what was sent". The question
    here is "what was sent BEFORE what", and across the two kinds, so the
    order goes in `events` as it happens: `("request", text)` from the engine,
    `("pcm", running_total)` from this sink, `("frame", type)` from the JSON
    side.

    `hold_after` stops the socket dead once that many bytes have been taken,
    which is the stalled Pi of brief A.4; `per_frame_s` makes it merely slow,
    which is what holds a clause on the wire long enough for the clause behind
    it to be synthesised.
    """

    def __init__(self, events: list[tuple]) -> None:
        self.events = events
        self.frames: list[dict] = []
        self.total = 0
        self.hold_after: int | None = None
        self.per_frame_s = 0.0
        #: TASK 71 FIX. Audio seconds this socket accepts per wall second, on
        #: an ABSOLUTE clock: 1.0 is a speaker playing it and **1.49 is what
        #: the live socket to the Pi does** (4.56 s of audio handed over in
        #: 3.06 s on Ryan's turns of 2026-09-23 06:19Z). `per_frame_s` is the
        #: other sink in this file and it is a delay per frame, which is a
        #: rate only if the frames are all the same size; this one is a rate
        #: whatever the gateway hands over. 0 leaves the sink instant.
        self.rate = 0.0
        self._next: float | None = None
        self.gate = asyncio.Event()
        #: Bytes taken at the instant `audio.cancelled` reached the socket.
        #: Task 67's `cancel_input_bytes`, and taken in the same place for the
        #: same reason: `_cancel_tts` sends that frame after `_drop` is set,
        #: so a frame already inside `send_bytes` is counted on this side of
        #: it and `total - cancel_at` is exactly what leaked afterwards.
        self.cancel_at: int | None = None

    async def json(self, frame) -> None:
        kind = str(frame.get("type"))
        self.frames.append(frame)
        self.events.append(("frame", kind))
        if kind == "audio.cancelled" and self.cancel_at is None:
            self.cancel_at = self.total

    async def bytes(self, data: bytes) -> None:
        """**Counted where the frame is HANDED OVER, not where it lands.**

        This docstring's own rule, from `cancel_at` above: "`_cancel_tts`
        sends that frame after `_drop` is set, so a frame already inside
        `send_bytes` is counted on this side of it". The counter used to be
        incremented AFTER `per_frame_s`, which is the other side of it: a
        frame handed to this sink a millisecond before the cancel was counted
        a millisecond after the `audio.cancelled` frame and read as a byte
        that leaked.

        It never showed, because until the fix of 2026-09-23 the hold was only
        ever full with a PRODUCER BLOCKED INSIDE IT -- `_produce_queue` awaited
        clause N's whole synthesis, so a cancel in the held state always had a
        live task to cancel and await, and that await is what let the pending
        frame land before `audio.cancelled` went out. With the producer
        running ahead the held clause is COMPLETE and no task is alive, the
        cancel returns in 70 microseconds, and the same pre-cancel frame lands
        after it. Measured on the fixed code: `send_bytes` entered at 2.46 ms,
        `_cancel_tts` entered at 3.53 ms, both left at 3.60 ms.

        On the wire the order is the handover order -- the frame is ahead of
        the `audio.cancelled` in the same transport -- so this is where the
        count belongs and the gateway sent nothing after the cancel. Nothing
        else in this file can see the difference: every other reader of
        `total` reads it between two sends, where the two are equal.
        """
        if self.hold_after is not None and self.total >= self.hold_after:
            await self.gate.wait()
        if self.rate:
            now = asyncio.get_running_loop().time()
            if self._next is None:
                self._next = now
            if self._next > now:
                await asyncio.sleep(self._next - now)
            self._next += (len(data) / float(2 * RATE)) / self.rate
        self.total += len(data)
        self.events.append(("pcm", self.total))
        if self.per_frame_s:
            await asyncio.sleep(self.per_frame_s)

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]

    def release(self) -> None:
        self.gate.set()


class TracingTts:
    """`StubTtsEngine` with the instant its request leaves on the shared list.

    The event is appended inside `stream`'s body, so it fires when the
    generator is first pulled -- which is when `_produce` (or `_speak`) has
    actually asked the engine for this clause, and not when the coroutine
    object was made.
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
    """A driven `VoiceSession` speaking one reply, with the emotion tap wired.

    The same shape as task 44's harness in `test_emotion_anchor.py` -- the tap
    runs synchronously inside `broadcast` as the engine publishes the delta and
    the speaking socket sees the same delta later, which is the order that
    decides whether a tag is in time for its own clause.
    """

    def __init__(self, *, lookahead: int = 1, session_id: str = "reachy",
                 run_id: str = "r71test", trace: bool = False, engine=None,
                 events: list[tuple] | None = None, **stub) -> None:
        self.session_id = session_id
        self.run_id = run_id
        # The one ordered list. An injected engine has to be given THIS list
        # (pass it in as `events`), or its requests stand on a list nothing
        # else writes to and every ordering assertion reads an empty one.
        self.events: list[tuple] = [] if events is None else events
        self.sink = Sink(self.events)
        self.tts = engine if engine is not None else TracingTts(self.events, **stub)
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=config_for(lookahead),
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            ledger=self.rows.append,
            session_id=session_id,
            # Off by default, as it is on a socket without `BRAIN_TTS_TRACE=1`.
            # The three tests at the foot of this file turn it on, because the
            # producer's take record rides the `tts_trace` row.
            trace=trace,
        )
        self.session.driven = True
        self.session._turn_run_id = run_id
        self.emitted: list[tuple[dict, int]] = []
        self.tap = body_emotion.emotion_tap(self._downstream, anchor=ANCHORS.offer)
        ANCHORS.attach(session_id, self.session._offer_anchor)

    def _downstream(self, session_id: str, frame: dict) -> None:
        if frame.get("type") == "emotion":
            self.emitted.append((frame, self.sink.total))

    async def deliver(self, *deltas: str) -> None:
        """The engine publishes each delta; the speaking socket then gets it.

        **No drain between them**, unlike task 44's harness. Waiting for the
        pipeline to empty after every delta is what makes the serial and the
        overlapped pipeline indistinguishable: the overlap this file is about
        happens exactly in the window a drain closes.
        """
        for text in deltas:
            self.tap(self.session_id,
                     {"type": "assistant_delta", "run_id": self.run_id, "text": text})
            await self.session._on_delta(text)

    async def terminal(self, state: str = "final") -> None:
        self.tap(self.session_id,
                 {"type": "run_state", "run_id": self.run_id, "state": state})
        await self.session._on_terminal(state)

    # -- the state this file is about -----------------------------------

    def held_bytes(self) -> int:
        """Bytes of PCM made and not yet sent. 0 on a tree without task 71."""
        return int(getattr(self.session, "_held_pcm_bytes", 0) or 0)

    def audio_pending(self) -> bool:
        pending = getattr(self.session, "_audio_pending", None)
        return bool(pending()) if callable(pending) else False

    def spoken_out(self) -> bool:
        """Is every clause of this reply off the pipeline and on the socket?"""
        pending = getattr(self.session, "_speech_pending", None)
        if callable(pending):
            return not pending()
        return self.session._current is None and self.session._queue.empty()

    async def close(self) -> None:
        self.sink.release()
        ANCHORS.detach(self.session_id, self.session._offer_anchor)
        await self.session.aclose()


async def until(predicate, timeout_s: float = 5.0, what="") -> None:
    """The tree's `until`, with `what` allowed to be a CALLABLE.

    It is allowed to be one because the first time these tests were run
    against the serial code every message read `requests=[], bytes on the
    socket=0`: an f-string argument is evaluated where the call is WRITTEN,
    so the message reported the state before the wait rather than the state
    that failed it, and the serial pipeline looked like a pipeline that had
    not started. The values in a failure message are read when it fails.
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


async def held_reply(deltas: tuple[str, ...] = (DELTA_ONE, DELTA_TWO), **kwargs) -> Reply:
    """Two clauses, a slow socket, driven to the held state and asserted there.

    THE PRECONDITION IS THE POINT. "Clause N+1 synthesised and waiting behind
    clause N's frames" is the state the serial pipeline cannot produce, so
    every test that is about it starts by asserting it was reached -- and the
    assertion below is the one that fails, first and by name, on a tree
    without task 71.
    """
    reply = Reply(**kwargs)
    reply.sink.per_frame_s = 0.001
    await reply.deliver(*deltas)
    await until(
        # `0 <` as well as `< ONE_BYTES`: the held state this file is about is
        # clause N SOUNDING while N+1 waits, and a hold reached before the
        # first frame of N left would make "the barge during clause N's
        # playback" a barge during silence.
        lambda: len(reply.tts.texts) >= 2 and 0 < reply.sink.total < ONE_BYTES,
        what=lambda: (
            "clause 2 was never synthesised while clause 1 was still being sent: "
            f"requests={reply.tts.texts}, bytes on the socket={reply.sink.total} "
            f"of clause 1's {ONE_BYTES} (its pause takes it to {ONE_TOTAL}). This "
            "is the serial pipeline of invariant 8b -- by the time clause 2 is "
            "asked for, clause 1 is already written, so the gap between them IS "
            "the engine's time to first byte."
        ),
    )
    assert reply.tts.texts == [CLAUSE_ONE, CLAUSE_TWO], reply.tts.texts
    return reply


# --------------------------------------------------------------------------
# 1. the next clause's TTS request leaves before the current clause's last
#    frame is sent
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_next_clauses_request_leaves_before_this_clauses_last_frame():
    """**The finding, inverted.** Invariant 8b measured 0.1 ms AFTER; this is
    the same instant measured before.

    The assertion is on the ORDER of two events on one list, not on a pair of
    timestamps: `("request", clause two)` stands earlier in `events` than the
    `("pcm", ...)` that carries clause one's last byte. A wall-clock
    comparison would be the same claim with a race in it.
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
        sent_then = sent_at(reply.events, request_two)

        assert request_two < last_frame_of_one, (
            f"clause 2's request stands at event {request_two} and clause 1's "
            f"last frame at {last_frame_of_one}: the request went out AFTER the "
            "clause before it was written, which is the serial pipeline"
        )
        # Not merely a frame early: most of clause one was still unsent. The
        # margin is what turns into the 574.5 ms that used to be silence.
        assert sent_then < ONE_BYTES // 2, (
            f"{sent_then} of clause 1's {ONE_BYTES} bytes were already on the "
            "socket when clause 2 was asked for"
        )
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 2. a cancel during the held state sends no held frame and leaves zero
#    buffered bytes
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_cancel_in_the_held_state_sends_no_held_frame():
    """**`post_cancel_input_bytes == 0` with a clause in the hold.**

    Task 67's assertion, at the site task 67 could not build: a whole clause
    of sound, made and waiting, with no task of its own left alive to cancel.
    `_cancel_tts` cancels `self._current` and only that; the hold is reached
    by the epoch on every record and by the drain in `_drain_pcm`, and this is
    the test that says so.
    """
    reply = await held_reply()
    try:
        held_before = reply.held_bytes()
        await reply.session._cancel_tts(notify=True, reason="test_cancel")
        # READ AT THE CANCEL, not after the settle. "Leaves zero buffered
        # bytes" is a statement about the instant `_cancel_tts` returns; read
        # later it is also satisfied by a hold that drained itself afterwards.
        # A mutant whose cancel dropped `_drain_pcm` entirely passed the later
        # read -- its stale records were refused one at a time by the sender's
        # epoch check, so nothing leaked and the count fell to zero on its own.
        # Both properties are wanted; they are two assertions.
        held_when_returned = reply.held_bytes()
        assert reply.sink.cancel_at is not None, (
            "no audio.cancelled frame: the reply was not speaking when it was "
            f"cancelled, frames={reply.sink.kinds()}"
        )
        await settle()

        post = reply.sink.total - reply.sink.cancel_at
        assert post == 0, f"{post} bytes of PCM reached the socket after the cancel"
        assert held_when_returned == 0, (
            f"{held_when_returned} bytes were still buffered when the cancel returned"
        )
        assert reply.held_bytes() == 0, (
            f"{reply.held_bytes()} bytes are still buffered after the settle"
        )
        assert not reply.audio_pending(), "the pipeline still reports audio owed"
        # The hold really did hold a clause: otherwise "zero after" is the
        # arithmetic of an empty buffer and says nothing (CLAUDE.md, the
        # checker that reads a key the writer does not use).
        assert held_before > 0, "nothing was in the hold, so nothing was dropped"
        # And clause 2 never made a sound.
        assert reply.sink.total < ONE_TOTAL + clause_bytes(CLAUSE_TWO)
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 3. a barge-in during clause N's playback with N+1 synthesised discards both
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_barge_during_clause_n_discards_the_held_clause_too():
    """Both clauses go, and the socket is left able to speak the next reply.

    The barge is driven the way task 67's harness drives it -- through the
    production `_cancel_tts`, which is what `_abort_for_barge` calls -- and the
    reason one cancel has to reach two clauses is that with lookahead the
    person is interrupting sound that has not been made yet as well as sound
    that has.
    """
    reply = await held_reply()
    try:
        mid_clause_one = reply.sink.total
        assert 0 < mid_clause_one < ONE_BYTES, (
            f"clause 1 was not mid-flight at the barge: {mid_clause_one} bytes"
        )
        await reply.session._cancel_tts(notify=True, reason="barge_in")
        await settle()

        assert reply.sink.cancel_at is not None
        assert reply.sink.total - reply.sink.cancel_at == 0
        # Clause 1 was cut where it stood -- not run to its end -- and clause
        # 2 never started. One cancel, both clauses.
        assert reply.sink.total < ONE_BYTES, (
            f"clause 1 finished anyway: {reply.sink.total} of {ONE_BYTES}"
        )
        assert reply.held_bytes() == 0
        assert reply.session._queue.empty()
        assert "audio.end" not in reply.sink.kinds(), (
            "a barged reply ended with audio.end instead of audio.cancelled"
        )
        # Task 39 Part F.1: the socket is not silenced for good by a barge.
        assert reply.session._reply_in_progress() is False
    finally:
        await reply.close()


@asyncio_test
async def test_the_reply_after_a_cancel_gets_none_of_the_cancelled_ones_audio():
    """**The sequence the cancel epoch is actually for**, and the one three
    mutants walked through untouched before it was written.

    `_drop` is what stops a frame the instant a cancel lands, and while the
    socket stays silent it is sufficient on its own -- which is why a cancel
    test that stops at the cancel cannot see whether the epoch works. But
    `_begin_audio` clears `_drop` for the NEXT reply (`session.py`, "the drop
    is per reply"), and with a clause of lookahead the previous reply's sound
    can still be sitting in the hold when that happens. From there a held
    clause of the barged answer plays underneath the answer to what the person
    actually said, which is the fault this whole guard exists to prevent and
    is not a state any earlier test could reach.

    So: hold a clause, barge, then speak a second reply on the same socket and
    count. The bytes after the cancel must be the second reply's own, to the
    byte -- not one frame of the first.
    """
    reply = await held_reply()
    try:
        await reply.session._cancel_tts(notify=True, reason="barge_in")
        at_cancel = reply.sink.total
        assert reply.session._drop is True, "the cancel did not set _drop"

        # The person's next turn, on the same socket. `_begin_reply` is the
        # one reset (task 39 Part F.1) and `_begin_audio` will clear `_drop`
        # behind it.
        reply.session._begin_reply()
        reply.session.driven = True
        reply.session._turn_run_id = "r71test-second"
        reply.run_id = "r71test-second"
        second = "Now something completely different."
        await reply.deliver(second)
        await reply.terminal()
        await until(lambda: reply.spoken_out(), what="the second reply never drained")

        assert reply.session._drop is False, (
            "the second reply never cleared _drop, so this test did not reach "
            "the state it is about"
        )
        shaped = shape_text(second)
        assert reply.tts.texts == [CLAUSE_ONE, CLAUSE_TWO, shaped], reply.tts.texts
        expected = clause_bytes(shaped) + silence_bytes(pause_ms_for(second))
        assert reply.sink.total - at_cancel == expected, (
            f"{reply.sink.total - at_cancel} bytes were sent after the cancel and "
            f"the second reply is {expected}: the difference is the cancelled "
            "reply's held clause, played under the answer to the next question"
        )
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 4. the emote anchor on a held clause lands on its first sent frame
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_anchor_on_a_held_clause_lands_on_its_first_sent_frame():
    """**Brief A.3: task 44's guarantee, re-derived at the SENDER.**

    `_speak` took `_pcm_bytes // 2` on the line above the engine call and
    called it byte-for-byte what it would be at the clause's first
    `send_bytes`. That was true because one coroutine both made the audio and
    sent it. A producer running ahead is a second thing in the pipeline, and
    an anchor bound where the audio is MADE would be dated against whatever
    the sender happened to have written by then -- somewhere in the middle of
    the clause BEFORE it, which is the several-seconds-early emote task 44 was
    written to end.

    So the anchor for a clause that was synthesised while another clause was
    playing must still date to the sum of the clauses before it, pause
    included, and must still go out on that clause's first frame and not one
    byte later.
    """
    reply = await held_reply(TAGGED)
    try:
        await reply.terminal()
        await until(lambda: reply.spoken_out(), what="the reply never drained")

        assert len(reply.emitted) == 1, [f for f, _ in reply.emitted]
        frame, pcm_at_emit = reply.emitted[0]
        assert frame["tag"] == "curious"
        # Where it was dated: the whole of clause one, its sentence pause
        # included, because `_silence` goes out through `_send_frames` and the
        # same counter.
        assert frame["anchor_samples"] == ONE_TOTAL // 2, (
            f"anchor at {frame['anchor_samples']} samples, clause 1 + pause is "
            f"{ONE_TOTAL // 2}"
        )
        # And WHEN it was sent: on clause two's first frame. Not before (which
        # would be an anchor bound at production, against a counter still
        # inside clause one) and not after.
        assert pcm_at_emit == ONE_TOTAL, (
            f"the frame went out at {pcm_at_emit} bytes, clause 2's first frame "
            f"is at {ONE_TOTAL}"
        )
        # The clause it marks was already made when its frame went out -- the
        # state that did not exist before task 71, restated as arithmetic.
        assert reply.sink.total >= ONE_TOTAL + clause_bytes(CLAUSE_TWO)
    finally:
        await reply.close()


@asyncio_test
async def test_the_anchor_on_a_held_clause_is_not_dated_at_production():
    """The same tag, and the number a production-side binding would give.

    Named separately because it is the fault, not the fix: if the base were
    taken where the clause is synthesised, the anchor would carry whatever
    `_pcm_bytes` read mid-clause-one. This asserts the emitted value is NOT
    that -- and that the two are far enough apart for the difference to be
    heard, rather than merely different.
    """
    reply = await held_reply(TAGGED)
    try:
        produced_at = reply.sink.total
        await reply.terminal()
        await until(lambda: reply.spoken_out(), what="the reply never drained")

        anchored = reply.emitted[0][0]["anchor_samples"]
        assert anchored != produced_at // 2
        assert anchored == ONE_TOTAL // 2
        # The gap between the two, in samples of real speech.
        assert ONE_TOTAL // 2 - produced_at // 2 > RATE // 10, (
            "clause 1 was nearly finished when clause 2 was made, so this test "
            "cannot tell a sender-bound anchor from a producer-bound one"
        )
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 5. `audio.end` is not sent while the queue is non-empty
# --------------------------------------------------------------------------


@asyncio_test
async def test_audio_end_waits_for_the_hold_not_only_for_the_task():
    """**The drain check, taught the new state** (brief A.2).

    `_maybe_finish_turn` used to ask `_current is not None or not
    _queue.empty()`, and that was the whole pipeline: a clause was in flight
    exactly while its task was alive. With lookahead the last clause's
    producer task can be finished and collected while every byte it made is
    still in the hold, and an `audio.end` sent there tells the Pi the reply is
    over with a clause of it unplayed -- which the Pi answers by ending the
    run, because it counts one `audio.end` per `tts` request it sent.

    The sequence driven here is exactly that state: run terminal in, text
    queue empty, no clause task alive, audio still held.
    """
    reply = await held_reply()
    try:
        await reply.terminal()
        await until(
            lambda: (reply.session._run_done
                     and reply.session._current is None
                     and reply.session._queue.empty()
                     and reply.audio_pending()),
            what=lambda: (
                "the pipeline never held audio with its text queue empty and no "
                "clause task alive -- the state the old drain check could not "
                f"see, and the state this test is about. held={reply.held_bytes()} "
                f"bytes, run_done={reply.session._run_done}, "
                f"sent={reply.sink.total}"
            ),
        )
        assert "audio.end" not in reply.sink.kinds(), (
            "audio.end went out with a clause still in the hold; frames="
            f"{reply.sink.kinds()}, held={reply.held_bytes()} bytes"
        )

        await until(lambda: reply.spoken_out(), what="the reply never drained")
        await until(lambda: "audio.end" in reply.sink.kinds(),
                    what="audio.end never went out at all")
        # And it came last: after every byte of both clauses.
        end_at = reply.events.index(("frame", "audio.end"))
        assert sent_at(reply.events, end_at) == reply.sink.total
        assert reply.sink.total == ONE_TOTAL + clause_bytes(CLAUSE_TWO) + silence_bytes(
            pause_ms_for(DELTA_TWO)
        )
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 6. a socket that stops reading stops the producer within one clause
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_socket_that_stops_reading_stops_the_producer():
    """**Brief A.4: the backpressure chain, kept.**

    `Qwen3TtsEngine.stream` is pull-based (`tts.py`, `aiter_bytes`), so for as
    long as nobody resumes the generator the engine's HTTP body goes unread
    and the stall reaches the TTS box. `_speak` kept that chain by sending
    inside its `async for`; the producer keeps it by blocking inside the same
    `async for`, on the hold's byte budget and then on the lookahead gate.

    Four clauses are offered to a socket that takes one frame and then stops.
    Exactly two requests may leave: the clause being sent, and the one clause
    of lookahead. A third would mean the gateway synthesising into memory
    against a robot that is not playing anything.
    """
    reply = Reply()
    reply.sink.hold_after = FRAME_BYTES
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO,
                            "Eleven twelve thirteen fourteen. ",
                            "Fifteen sixteen seventeen eighteen.")
        await until(
            lambda: len(reply.tts.texts) >= 2,
            what=lambda: (
                "the producer never reached the second clause: the socket "
                f"stopped after {reply.sink.total} bytes and the pipeline "
                f"stopped with it, requests={reply.tts.texts}. On the serial "
                "path that is the whole behaviour -- there is nothing to run "
                "ahead, so there is nothing for backpressure to reach."
            ),
        )
        await settle()

        assert len(reply.tts.texts) == 2, (
            f"{len(reply.tts.texts)} TTS requests left for a socket that stopped "
            f"reading after {FRAME_BYTES} bytes: {reply.tts.texts}"
        )
        assert reply.sink.total == FRAME_BYTES
        # The producer is stopped, not spinning: the hold stopped growing.
        held = reply.held_bytes()
        await settle(0.2)
        assert reply.held_bytes() == held
        # And the text it has not synthesised is still queued, not dropped.
        assert not reply.session._queue.empty()

        # It is a stall and not a wedge: the socket reads again and the reply
        # finishes. (A backpressure that could not be released would be a
        # worse fault than the gap it was built to close.)
        reply.sink.release()
        await reply.terminal()
        await until(lambda: reply.spoken_out(), timeout_s=10.0,
                    what="the reply never resumed after the socket read again")
        assert len(reply.tts.texts) == 4
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# the control: the switch back (Part B.1), and the knob itself
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_serial_path_is_still_there_at_lookahead_zero():
    """**`BRAIN_CLAUSE_LOOKAHEAD=0` is the pipeline of invariant 8b.**

    The one test in this file that passes both ways, and it has to: it asserts
    what the other six refute. Clause 2's request does not leave until clause
    1's last frame is on the socket -- the 0.1 ms of results 70, from this
    side.
    """
    reply = Reply(lookahead=0)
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
            "clause 2 was asked for before clause 1 was written: the lookahead "
            "path ran with the knob at 0"
        )
        # The whole clause, its pause included, was out before the next request.
        assert sent_at(reply.events, request_two) == ONE_TOTAL
        assert reply.held_bytes() == 0, "the serial path allocated a hold"
    finally:
        await reply.close()


def test_the_knob_reads_off_the_environment():
    """`BRAIN_CLAUSE_LOOKAHEAD`, by the name the results file will print.

    CLAUDE.md's rule about a reader and a writer sharing one key: the switch
    back is only a switch back if the name in the rollback line is the name
    the process reads. Junk reads as the default and NOT as 0, so a typo
    cannot look like the rollback.
    """
    assert VoiceConfig().clause_lookahead == 1
    assert VoiceConfig.from_env({}).clause_lookahead == 1
    assert VoiceConfig.from_env({"BRAIN_CLAUSE_LOOKAHEAD": "0"}).clause_lookahead == 0
    assert VoiceConfig.from_env({"BRAIN_CLAUSE_LOOKAHEAD": "2"}).clause_lookahead == 2
    assert VoiceConfig.from_env({"BRAIN_CLAUSE_LOOKAHEAD": " 1 "}).clause_lookahead == 1
    assert VoiceConfig.from_env({"BRAIN_CLAUSE_LOOKAHEAD": "-3"}).clause_lookahead == 0
    assert VoiceConfig.from_env({"BRAIN_CLAUSE_LOOKAHEAD": "yes"}).clause_lookahead == 1


# --------------------------------------------------------------------------
# 9-11. the take record: WHICH of the producer's two lines it waited at
# --------------------------------------------------------------------------
#
# Task 71 shipped and the gap did not close: 566.4 ms p50 per boundary on
# Ryan's own turns, which is the serial path's 558-576 ms, with every clause's
# request leaving 0.4 to 1.9 ms after the previous clause's last sent frame,
# 8 of 8. That single number is what BOTH failures look like. `_produce_queue`
# blocks at exactly two lines -- `_await_lookahead_room()` (no ROOM: the gate's
# accounting is wrong) and `_queue.get()` (no TEXT: the cutter had nothing to
# give, and the boundary is decode-bound rather than TTS-bound) -- and the
# fix lives in a different file depending on which.
#
# THE INSTRUMENT IS SEEN TO REPORT EACH OF ITS THREE ANSWERS. The offline
# harness (`bench/71/gx10-1/gap_demo.py`) reaches only `neither`, because it
# hands the session one whole clause per `_on_delta` and its text queue is
# never empty; an instrument only ever seen to print one of its values is the
# non-discriminating reader of CLAUDE.md, and a live row saying `text` would
# be read off an instrument nobody had watched say it. So each of the three
# cases below is built to produce ONE label and asserts the other two are
# absent from it.


def take_rows(reply: Reply) -> list[dict | None]:
    """Each clause's `take` record, off this reply's own `tts_trace` row.

    Read from the LEDGER row and not from `session._trace`, because the ledger
    row is what the live path writes and what the two readings are compared
    across; a test that read the object would pass with the record never
    reaching a row.
    """
    for row in reply.rows:
        if isinstance(row, dict) and row.get("event") == "tts_trace":
            return [clause.get("take") for clause in row.get("clauses", [])]
    raise AssertionError(
        "no tts_trace row was written: events="
        f"{[r.get('event') for r in reply.rows if isinstance(r, dict)]}"
    )


@asyncio_test
async def test_the_take_says_neither_when_the_text_is_queued_and_the_gate_open():
    """The harness's own case, in the suite: nothing held the producer.

    Both deltas are delivered before the first clause is synthesised, so the
    text queue is never empty and one clause of lookahead never shuts the
    gate. This is the row shape `gap_demo.py` prints, and the control for the
    two below.
    """
    reply = await held_reply(trace=True)
    try:
        await reply.terminal()
        await until(lambda: reply.spoken_out(),
                    what="the reply never finished sending")
        takes = take_rows(reply)
        assert len(takes) == 2, takes
        for index, take in enumerate(takes):
            assert take is not None, f"clause {index} carried no take record"
            assert take["waited_on"] == "neither", (take, index)
            assert take["room_blocked"] is False and take["text_empty"] is False
            assert take["wait_room_ms"] < 50.0 and take["wait_text_ms"] < 50.0
            assert take["lookahead"] == 1
            assert take["budget_bytes"] == 2 * RATE * 2  # CLAUSE_BUFFER_MAX_S
    finally:
        await reply.close()


@asyncio_test
async def test_the_take_says_text_when_the_cutter_has_released_nothing_yet():
    """**The decode-bound case.** The producer is at `_queue.get()`.

    Clause 1 is delivered, synthesised and going out; clause 2 does not exist
    yet, which is what the cutter under `first_clause_hold` does to a producer
    when the model is still decoding. The gate is wide open the whole time
    (`_ahead` 1, `_lookahead` 1), so a row like this says the lookahead had
    nothing to run ahead WITH -- and that no accounting fix in `_ahead` can
    close the boundary it belongs to.
    """
    reply = Reply(trace=True)
    reply.sink.per_frame_s = 0.001
    try:
        await reply.deliver(DELTA_ONE)
        await until(lambda: len(reply.tts.texts) >= 1,
                    what="clause 1 was never asked for")
        # The producer is now blocked at `_queue.get()`. `settle` is the wait
        # being measured: the assertion below is on ITS length, so a take that
        # merely reported a label would not pass it.
        await settle(0.25)
        await reply.deliver(DELTA_TWO)
        await reply.terminal()
        await until(lambda: reply.spoken_out(),
                    what="the reply never finished sending")

        takes = take_rows(reply)
        assert len(takes) == 2, takes
        assert takes[0]["waited_on"] == "neither", takes[0]
        second = takes[1]
        assert second["waited_on"] == "text", second
        assert second["text_empty"] is True and second["room_blocked"] is False
        assert second["wait_text_ms"] >= 200.0, second
        assert second["wait_room_ms"] < 50.0, second
        # The gate was open and the hold was not full: nothing but the absent
        # text held this clause.
        assert second["ahead"] <= second["lookahead"], second
        assert second["room_set"] is True, second
    finally:
        await reply.close()


@asyncio_test
async def test_the_take_says_room_when_the_gate_holds_the_producer():
    """**The gate case.** The producer is at `_await_lookahead_room()`.

    Three clauses delivered at once and a socket that takes them at 1 ms a
    frame: the producer takes clause 1 (`_ahead` 1), takes clause 2 (`_ahead`
    2, above the lookahead, so `_ahead_room` clears) and is held there until
    the sender finishes clause 1 and `_clause_done` gives the slot back. The
    text for clause 3 is in the queue the whole time, so `text_empty` is False
    and the wait is the gate's alone.

    `ahead` reads 1 and not 2 on that row on purpose: `room_blocked` is the
    predicate on the line ABOVE the wait and `ahead` is the count AFTER it,
    which is the pair that says the gate shut and then opened.
    """
    reply = Reply(trace=True)
    reply.sink.per_frame_s = 0.001
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO, DELTA_THREE)
        await reply.terminal()
        await until(lambda: reply.spoken_out(),
                    what=lambda: f"the reply never finished: {reply.tts.texts}")
        assert reply.tts.texts == [CLAUSE_ONE, CLAUSE_TWO, CLAUSE_THREE], reply.tts.texts

        takes = take_rows(reply)
        assert len(takes) == 3, takes
        assert takes[0]["waited_on"] == "neither", takes[0]
        assert takes[1]["waited_on"] == "neither", takes[1]
        third = takes[2]
        assert third["waited_on"] == "room", third
        assert third["room_blocked"] is True and third["text_empty"] is False
        assert third["wait_room_ms"] > 0.0, third
        assert third["wait_text_ms"] < 50.0, third
        assert third["ahead"] <= third["lookahead"], third
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 12. THE FIX (2026-09-23): the sequence at the LIVE rates
# --------------------------------------------------------------------------
#
# Task 71 shipped, and the live read of Part B.2 said it did nothing: 566.4 ms
# p50 per boundary on Ryan's turns, the serial path's own 558-576 ms band,
# with clause N+1's TTS request leaving 0.62 to 4.06 ms after clause N's
# `t_last_chunk_ms` on 8 of 8 boundaries and `held_bytes` 0 on every take. The
# cause was one await: `_produce_queue` awaited the whole of clause N's
# `_produce` before taking clause N+1, so two engine calls never overlapped,
# `_ahead` never passed 1 and `_ahead_room` was never cleared -- the bound that
# defines the feature had never bound anything.
#
# **THE SIX TESTS ABOVE DID NOT SEE IT, AND THE REASON IS THE RATES.** Every
# one of them drives a sink that is SLOWER than the engine (`per_frame_s`
# against a `StubTtsEngine` that yields a whole clause at once), so the hold
# saturated at its byte budget, `_produce` blocked INSIDE the engine's stream,
# and the producer reached clause N+1 about two seconds before clause N was
# sent. That is a real state -- it is what a stalled Pi does -- but it is not
# the live one. The live socket accepts audio at about 1.49x real time (4.56 s
# handed over in 3.06 s, nine clauses, 1.47 to 1.60x) and the engine produces
# at 1/0.67 = 1.4925x. **They are the same rate**, so the hold never fills,
# `_produce` is never blocked on the budget, and it simply ends when the
# stream ends -- which on that code was the instant clause N+1 was asked for.
#
# So this one drives both rates, at the live pair, and asserts the three
# things the live rows could not say. Seen to fail on the code before the fix,
# on a `git archive HEAD` copy on tmpfs, on all three.


class PacedTts:
    """A TTS engine with a time to first byte AND a production rate.

    `StubTtsEngine` yields a whole clause the instant it is asked, which is an
    engine of infinite speed; against it the hold always saturates and the
    ratio that decides whether a producer can run ahead is never exercised.
    This one yields 20 ms at a time on an absolute clock at `rate` audio
    seconds per wall second, which is what an RTF is.

    Both the request and every chunk go on the shared event list, because the
    sequence this test is about is "clause N+1's request left WHILE clause N
    was still streaming" and the second half of that is a chunk.
    """

    sample_rate = RATE

    def __init__(self, events: list[tuple], *, ttfb_s: float = 0.15,
                 ms_per_char: float = 20.0, rate: float = 1.0 / 0.67) -> None:
        self.events = events
        self.ttfb_s = ttfb_s
        self.ms_per_char = ms_per_char
        self.rate = float(rate)
        self.requests: list[tuple[str, str | None]] = []

    @property
    def texts(self) -> list[str]:
        return [text for text, _ in self.requests]

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, instruct))
        self.events.append(("request", text))
        await asyncio.sleep(self.ttfb_s)
        total = int(self.sample_rate * len(text) * self.ms_per_char / 1000.0)
        frame = max(1, self.sample_rate * 20 // 1000)
        sent = 0
        next_at = asyncio.get_running_loop().time()
        while sent < total:
            n = min(frame, total - sent)
            next_at += (n / float(self.sample_rate)) / self.rate
            now = asyncio.get_running_loop().time()
            if next_at > now:
                await asyncio.sleep(next_at - now)
            self.events.append(("chunk", text))
            yield b"\x00\x00" * n
            sent += n

    async def aclose(self) -> None:
        return None


#: The live pair, and the whole reason this test exists: a socket that accepts
#: audio at the rate the engine makes it. Changing either of these two numbers
#: without the other is changing what this file measures.
LIVE_SINK_RATE = 1.49
LIVE_ENGINE_RATE = 1.0 / 0.67


@asyncio_test
async def test_the_producer_runs_ahead_when_the_socket_drains_at_the_engines_rate():
    """**The fix, as a sequence, at the rates the robot actually runs at.**

    Three clauses, all delivered before the first is synthesised, into a
    socket that takes 1.49 audio seconds per wall second from an engine that
    makes 1.4925 of them. The producer must reach clause N+1 while clause N is
    still coming off the engine, the gate must be the thing that stops it, and
    the hold must be holding something at a take -- the column that read 0 on
    every live boundary.

    Against the code before the fix this fails on the first of the three:
    clause 2's request stands after the last chunk of clause 1, because
    `_produce_queue` awaited clause 1's whole `_produce` before it took clause
    2 and, at these rates, that await ends exactly when the stream does.
    """
    events: list[tuple] = []
    engine = PacedTts(events, rate=LIVE_ENGINE_RATE)
    reply = Reply(trace=True, engine=engine, events=events)
    reply.sink.rate = LIVE_SINK_RATE
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO, DELTA_THREE)
        await reply.terminal()
        await until(lambda: reply.spoken_out(), timeout_s=20.0,
                    what=lambda: f"the reply never finished: {reply.tts.texts}")
        assert reply.tts.texts == [CLAUSE_ONE, CLAUSE_TWO, CLAUSE_THREE], reply.tts.texts

        # 1. CLAUSE N+1'S REQUEST LEAVES WHILE CLAUSE N IS STILL STREAMING.
        # Not "before clause N's last SENT frame", which a hold saturated by a
        # slow sink also satisfies, but before clause N's last chunk came off
        # the engine -- `t_last_chunk_ms`, the stamp the live rows were read
        # against. Asserted as the order of two events on one list.
        request_two = reply.events.index(("request", CLAUSE_TWO))
        chunks_of_one = [
            i for i, event in enumerate(reply.events) if event == ("chunk", CLAUSE_ONE)
        ]
        assert chunks_of_one, "clause 1 never produced a chunk"
        assert request_two < chunks_of_one[-1], (
            f"clause 2's request stands at event {request_two} and clause 1's "
            f"last chunk off the engine at {chunks_of_one[-1]}: the request went "
            "out after the clause before it had finished being MADE, which is "
            "the producer awaiting its own clause (session.py, `await "
            "self._current`) and is what the live rows measured at +0.62 to "
            "+4.06 ms on 8 of 8 boundaries"
        )
        # And it overlapped most of it, not merely the last chunk.
        assert request_two < chunks_of_one[len(chunks_of_one) // 2], (
            "clause 2 was asked for only after clause 1 was nearly made"
        )

        takes = take_rows(reply)
        assert len(takes) == 3, takes
        # 2. `_ahead` REACHED ITS BOUND AND THE GATE IS WHAT HELD THE PRODUCER.
        # `room_blocked` is read on the line above the wait, so True there is
        # `_ahead` (2) above `_lookahead` (1) -- the bound binding, which it
        # had never done in five nights of serving. `text_empty` False beside
        # it is what says the producer had text and was held by the gate and
        # not by the cutter, and `room_set` True is the sender giving the slot
        # back rather than a socket that wedged.
        blocked = [take for take in takes if take["room_blocked"]]
        assert blocked, (
            "no take was ever held at the lookahead gate, so `_ahead` never "
            f"passed `_lookahead`: {takes}"
        )
        for take in blocked:
            assert take["waited_on"] == "room", take
            assert take["text_empty"] is False, take
            assert take["wait_room_ms"] > 0.0, take
            assert take["room_set"] is True, take
            assert take["ahead"] <= take["lookahead"], take
        # 3. THE HOLD WAS HOLDING SOMETHING. The column that reads 0 on every
        # live boundary today: a clause made and waiting behind the clause
        # being sent is the feature, and 0 there is the feature not running.
        held = [take["held_bytes"] for take in takes]
        assert max(held) > 0, (
            f"the hold was empty at every take: {held} bytes against a budget "
            f"of {takes[0]['budget_bytes']}. Nothing was ever produced ahead, "
            "which is the live state of 2026-09-23 06:19Z"
        )
        # Not a stray frame: a real clause of sound was waiting.
        assert max(held) > FRAME_BYTES * 4, held
    finally:
        await reply.close()


# --------------------------------------------------------------------------
# 13. THE CANCEL, WITH TWO SYNTHESES ALIVE
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_cancel_reaches_every_synthesis_not_only_the_newest():
    """**The trap the fix had to walk through, as a sequence.**

    Before 2026-09-23 the producer awaited each clause's `_produce`, so
    `self._current` was THE synthesis and `_cancel_tts` cancelling it was
    cancelling all of it -- the comment at that await said so in as many
    words. The fix takes the await out, and from that moment a cancel can land
    with `_lookahead + 1` syntheses alive. One left running would go on
    pulling the TTS engine's HTTP body for a reply that has been cancelled and
    could put its audio into the hold behind the answer to what the person
    actually said.

    **`post_cancel_input_bytes == 0` does not see it**, and that is why this
    test exists beside the three cancel tests above: a surviving producer's
    chunks are refused by the epoch check on every record, so nothing leaks
    onto the socket and every byte-counting assertion passes while the
    synthesis runs on. What sees it is the ENGINE: `PacedTts` puts a `chunk`
    event on the shared list every time it is pulled, so "the engine was still
    being read after the cancel returned" is a fact on the same list as
    everything else.

    Every other cancel test in this file reaches the held state through a sink
    slower than the engine, where the clause ahead is COMPLETE and its task is
    already gone -- so none of them can reach two live syntheses at all.
    """
    events: list[tuple] = []
    # Real time, both clauses: long enough that the two streams are certainly
    # overlapping when the cancel lands, short enough to stay a unit test.
    engine = PacedTts(events, ttfb_s=0.02, ms_per_char=20.0, rate=1.0)
    reply = Reply(trace=True, engine=engine, events=events)
    reply.sink.per_frame_s = 0.001
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO)

        def chunks(text: str) -> int:
            return sum(1 for event in reply.events if event == ("chunk", text))

        def interleaved() -> bool:
            """Did a chunk of clause 1 arrive AFTER a chunk of clause 2?

            The counts cannot answer it. "Three chunks of each" is also true
            of a pipeline that finished clause 1 and then started clause 2,
            which is the serial behaviour this test exists to refute -- and a
            precondition that the old code satisfies is a test that reaches
            its assertions there and fails on whatever it touches first
            (measured: `AttributeError: no attribute '_producing'`, which is
            CLAUDE.md's "failed for the wrong reason", not a finding). Two
            streams are alive at once exactly when their chunks interleave,
            and the interleaving is on the one ordered list.
            """
            seen_two = False
            for event in reply.events:
                if event == ("chunk", CLAUSE_TWO):
                    seen_two = True
                elif seen_two and event == ("chunk", CLAUSE_ONE):
                    return True
            return False

        await until(
            lambda: interleaved() and chunks(CLAUSE_TWO) >= 3,
            timeout_s=10.0,
            what=lambda: (
                "the two clauses were never streaming at the same time: clause 1 "
                f"yielded {chunks(CLAUSE_ONE)} chunks and clause 2 "
                f"{chunks(CLAUSE_TWO)}, and no chunk of clause 1 came after a "
                f"chunk of clause 2 (requests={reply.tts.texts}). On the code "
                "before the fix the second engine call does not begin until the "
                "first has ended, so this state does not exist and a cancel "
                "never has two syntheses to reach."
            ),
        )
        # THE PRECONDITION, ASSERTED: two syntheses alive, neither finished.
        # Through `getattr`, so a tree without the fix fails on the wait above
        # -- the behaviour -- and never on a missing attribute.
        producing = getattr(reply.session, "_producing", ())
        assert len(producing) == 2, producing
        total_chunks = int(RATE * len(CLAUSE_TWO) * 20.0 / 1000.0) // (RATE * 20 // 1000)
        assert chunks(CLAUSE_TWO) < total_chunks, (
            f"clause 2 had already finished streaming ({chunks(CLAUSE_TWO)} of "
            f"{total_chunks} chunks), so its synthesis was not alive to survive"
        )

        await reply.session._cancel_tts(notify=True, reason="barge_in")
        # Read AFTER the cancel returns: `_cancel_tts` awaits what it cancels,
        # so a correct cancel has already stopped both engines here and the
        # settle below can only show a synthesis that outlived it.
        one_at_cancel, two_at_cancel = chunks(CLAUSE_ONE), chunks(CLAUSE_TWO)
        sent_at_cancel = reply.sink.total
        await settle()

        assert chunks(CLAUSE_TWO) == two_at_cancel, (
            f"clause 2's engine yielded {chunks(CLAUSE_TWO) - two_at_cancel} more "
            "chunks after the cancel returned: its synthesis survived "
            "`_cancel_tts`, which is the TTS engine's HTTP body being pulled for "
            "a reply that has been cancelled"
        )
        assert chunks(CLAUSE_ONE) == one_at_cancel, "clause 1's engine ran on too"
        assert not getattr(reply.session, "_producing", ()), (
            f"{len(getattr(reply.session, '_producing', ()))} synthesis tasks "
            "are still tracked after the cancel"
        )
        assert reply.session._current is None
        # And the wire, which the assertions above do NOT imply.
        assert reply.sink.cancel_at is not None, reply.sink.kinds()
        assert reply.sink.total - reply.sink.cancel_at == 0
        assert reply.sink.total == sent_at_cancel
        assert reply.held_bytes() == 0
        assert not reply.audio_pending()
        assert not reply.session._speech_pending()
    finally:
        await reply.close()
