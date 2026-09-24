"""**The PCM send-ahead is bounded, and the first sound is not held back.**

Task 83 Part B. Ryan reported a 3-5 second lag between his interrupting and
the robot stopping. Part A found half of it (the 0.5 s decision gate); the
brain half is this: `VoiceSession._send_frames` had no pacing, no sleep and no
reference to the Pi's playback position, so it handed the socket every frame
the transport would take. The transport takes a lot -- a 64 KiB asyncio write
buffer, `wmem_max` here and the Pi's `tcp_rmem`, ~388 KB = 8.1 s at 48,000
B/s, plus the Pi's 3.0 s speaker. Measured over 465 `tts_trace` rows since
2026-09-17 the per-reply peak send-ahead was p50 2.71 s, p95 7.53 s, max
**10.86 s**, which agrees with that arithmetic to 2 %.

**Why those seconds are barge lag and not just buffering.** The Pi reads the
voice socket on one thread and parks, without a timeout, inside
`SpeakerBuffer.write()` whenever the speaker is full
(`body/src/body/shell/audio.py`, `_on_pcm` -> `write(... timeout=None)`), so
the `barge_in` text frame -- FIFO behind the PCM on the one websocket --
cannot be READ until every queued byte ahead of it has been read, written and
played at 1x. The cancel is instant; its ARRIVAL is gated at playback speed.

**WHAT THESE TESTS ARE.** Sequence tests in CLAUDE.md's sense, not predicate
tests. Each one drives a whole reply (deltas -> cutter -> engine -> trim ->
frames) against a fake socket that stamps every handover, and asserts on the
shape of the resulting timeline. The bound and the first-audio latency are
NOT two independent predicates: the way to satisfy either alone is trivial
(never send / always send), and the fault that actually exists in a paced
sender lives in their COMPOSITION -- a virtual playback clock left standing
across a cancel paces the next reply's first frame against audio the Pi has
already thrown away. `test_a_cancel_does_not_leave_the_pacer_holding_the_
next_replys_first_sound` is that composition and it is the reason this file
does not just assert a maximum.

Every assertion here was seen to fail first, against the unpaced sender and
against a pacer with the cancel reset removed; the failure text is in the
Part B hand-back.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig, protocol
from brain.gateway_voice.session import VoiceSession

asyncio_test = pytest.mark.asyncio

RATE = 24000
#: One 20 ms frame's seconds -- `_send_frames`' own unit, and the second term
#: of the bound: the pacer waits until the audio already sent has `bound` left
#: to play and then hands over ONE more frame.
FRAME_S = protocol.TTS_FRAME_MS / 1000.0

#: The bound these tests run at. **Not 2.0**: the live constant is 2.0 s and a
#: test at 2.0 s would spend five real seconds a case proving arithmetic that
#: is linear in the bound. `test_the_live_bound_is_the_constant_plus_one_frame`
#: is what pins the shipped number; everything else here measures the SHAPE.
BOUND = 0.2

#: The bound `test_a_cancel_does_not_leave_the_pacer_holding_the_next_replys_
#: first_sound` runs at. **Bigger than `BOUND` on purpose**, and that test's
#: docstring says why: a ghost shorter than the path from a delta to the first
#: frame cannot delay anything, so the small bound hides the fault it exists
#: to catch.
CANCEL_BOUND = 1.0

#: `StubTtsEngine`'s audio is `ms_per_char` of silence a character, yielded one
#: 20 ms frame at a time with no delay -- so the engine is never the thing that
#: paces this pipeline and every hold on the socket is the pacer's own.
MS_PER_CHAR = 30.0
DELTA_ONE = "One two three four five six seven. "
DELTA_TWO = "Eight nine ten eleven twelve thirteen."


def audio_s(text: str) -> float:
    """Seconds of PCM `StubTtsEngine` makes for `text`, at `MS_PER_CHAR`."""
    return len(text) * MS_PER_CHAR / 1000.0


class Sink:
    """The socket, stamping every handover. **The timeline is the record.**

    `pcm` is `(monotonic, bytes)` at the instant `_send_frames` handed the
    frame over -- the same instant the live gateway's `tts_trace` calls
    `t_sent_to_pi_ms`, so what this file measures is the quantity the live
    measurement measured. The sink itself is instant: it models the ~388 KB of
    socket buffer that takes 8.1 s of audio without blocking, which is what
    the live transport does and is the only sink that can show a pacer
    failing. A sink that drained at realtime would hold the sender at
    realtime by itself and would pass against the unpaced code.
    """

    def __init__(self) -> None:
        self.pcm: list[tuple[float, int]] = []
        self.frames: list[dict] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.pcm.append((time.monotonic(), len(data)))

    def ahead(self) -> list[tuple[float, float]]:
        """`(seconds since the first frame, audio seconds sent beyond it)`.

        This is the send-ahead: audio handed over, less the wall time it has
        had to play in. It is what a `barge_in` frame queued at that instant
        would have to wait out at the Pi before it could be read.
        """
        if not self.pcm:
            return []
        base = self.pcm[0][0]
        out: list[tuple[float, float]] = []
        total = 0
        for at, n in self.pcm:
            total += n
            out.append((at - base, total / float(2 * RATE) - (at - base)))
        return out

    def peak_ahead(self) -> float:
        return max((a for _, a in self.ahead()), default=0.0)

    def sent_s(self) -> float:
        return sum(n for _, n in self.pcm) / float(2 * RATE)

    def first_at(self, since: float) -> float:
        """Wall seconds from `since` to the first PCM frame of the socket."""
        return self.pcm[0][0] - since if self.pcm else float("inf")

    def took_to_send(self, seconds: float) -> float:
        """Wall seconds from the first frame until `seconds` of audio are out.

        **This, and not the first frame's latency, is what a pacer breaks.**
        A pacer cannot delay frame one -- there is nothing sent for it to be
        ahead OF -- so a test that only stamps frame one passes against a
        pacer that throttles every frame after it. The first `bound` seconds
        of a reply are supposed to leave in a burst, and this measures that.
        """
        if not self.pcm:
            return float("inf")
        base = self.pcm[0][0]
        total = 0
        for at, n in self.pcm:
            total += n
            if total / float(2 * RATE) >= seconds:
                return at - base
        return float("inf")


class Reply:
    """A driven `VoiceSession` speaking replies onto one `Sink`.

    `send_ahead_max_s` is passed through `VoiceConfig` rather than patched
    onto the session, so what these tests exercise is the knob a restart
    reads. `getattr` on the way back out, for the same reason task 71's
    harness uses it: on a tree without this change the config has no such
    field and these tests must fail on the TIMELINE -- "the sender ran 4.72 s
    ahead" -- and not on a `TypeError` that says nothing about pacing.
    """

    def __init__(self, *, bound: float = BOUND, lookahead: int = 0) -> None:
        self.sink = Sink()
        self.tts = StubTtsEngine(sample_rate=RATE, ms_per_char=MS_PER_CHAR)
        try:
            config = VoiceConfig(clause_lookahead=lookahead, send_ahead_max_s=bound)
        except TypeError:  # a tree without task 83 Part B
            config = VoiceConfig(clause_lookahead=lookahead)
        self.session = VoiceSession(
            send_json=self.sink.json,
            send_bytes=self.sink.bytes,
            config=config,
            stt_engine=StubSttEngine(),
            tts_engine=self.tts,
            ledger=lambda row: None,
            session_id="test83b",
            trace=False,
        )
        self.session.driven = True

    async def speak(self, run_id: str, *deltas: str) -> None:
        """One whole reply: the deltas, the terminal, and the drain."""
        self.session._turn_run_id = run_id
        self.session._driven_done = False
        self.sink.frames.clear()
        for text in deltas:
            await self.session._on_delta(text)
        await self.session._on_terminal("final")
        await self.drain()

    async def drain(self, timeout_s: float = 20.0) -> None:
        """Wait for this reply's terminal frame and an empty pipeline.

        The terminal frame and not `_run_done`: this harness attaches no
        `RunObserver`, so nothing sets that flag, and `_speech_pending()`
        alone reads False in the window between the delta and the worker
        picking the clause up -- a drain that trusted it would return before
        a byte had been sent and every timeline here would be empty.
        """
        deadline = time.monotonic() + timeout_s
        terminal = ("audio.end", "audio.cancelled")
        while time.monotonic() < deadline:
            await asyncio.sleep(0.005)
            done = any(str(f.get("type")) in terminal for f in self.sink.frames)
            if done and not self.session._speech_pending():
                return
        raise AssertionError(
            f"the reply never drained: frames="
            f"{[str(f.get('type')) for f in self.sink.frames]} "
            f"pending={self.session._speech_pending()}"
        )

    async def close(self) -> None:
        await self.session.aclose()


@asyncio_test
async def test_the_sender_never_runs_more_than_the_bound_ahead_of_the_ear():
    """The property, over a whole reply, frame by frame.

    Three assertions and they have to be together. The first alone is met by a
    sender that never sends; the third alone is met by the unpaced sender; the
    second is the one that says the pacer is holding the line rather than
    merely being slow. Unpaced, this reply's whole 2.19 s of audio reaches the
    socket in under 20 ms and the peak reads 2.17.
    """
    reply = Reply()
    try:
        await reply.speak("r83b1", DELTA_ONE, DELTA_TWO)
        timeline = reply.sink.ahead()
        assert timeline, "the reply sent no PCM at all"
        ceiling = BOUND + FRAME_S
        peak = reply.sink.peak_ahead()
        worst = max(timeline, key=lambda row: row[1])
        assert peak <= ceiling + 0.010, (
            f"the sender ran {peak:.3f} s of audio ahead of realtime at "
            f"t={worst[0]:.3f} s; the bound is {BOUND:.3f} s plus the "
            f"{protocol.TTS_FRAME_MS} ms frame in hand = {ceiling:.3f} s"
        )
        assert peak >= BOUND * 0.5, (
            f"the sender never got within half the bound ({peak:.3f} s of "
            f"{BOUND:.3f} s): this reply was held by something other than "
            "the pacer and proves nothing about it"
        )
        # The pacer costs the reply exactly the audio it is holding back at
        # the end, and nothing else: it must not stretch the reply.
        spoken = reply.sink.sent_s()
        wall = timeline[-1][0]
        assert spoken - BOUND - 0.050 <= wall <= spoken - BOUND + 0.400, (
            f"{spoken:.3f} s of audio took {wall:.3f} s to hand over; a "
            f"sender paced to {BOUND:.3f} s should finish at "
            f"{spoken - BOUND:.3f} s"
        )
    finally:
        await reply.close()


@asyncio_test
async def test_the_first_audio_of_a_reply_is_not_delayed_by_the_pacing():
    """**The whole point of sending ahead is that the first bytes go early.**

    The design protects this structurally rather than by a special case:
    `ahead` is audio already SENT and not yet played, so it cannot exceed the
    bound until `bound` seconds of this socket's audio are already out. The
    first frame therefore finds `ahead == 0` and every frame up to the bound
    finds `ahead <= bound`, and none of them sleeps. That is what these two
    assertions measure -- the first frame's latency, and the burst behind it.
    """
    reply = Reply()
    try:
        started = time.monotonic()
        reply.session._turn_run_id = "r83b2"
        await reply.session._on_delta(DELTA_ONE)
        await reply.session._on_terminal("final")
        await reply.drain()
        first = reply.sink.first_at(started)
        assert first < 0.100, (
            f"the first PCM frame of the reply left {first * 1000:.0f} ms "
            "after the delta; the pacer must never delay the first audio"
        )
        # Everything up to the bound is unpaced: the frames that make up the
        # first `BOUND` seconds of audio leave in a burst, not at 1x.
        burst = reply.sink.took_to_send(BOUND)
        assert burst < BOUND * 0.5, (
            f"the first {BOUND:.3f} s of audio took {burst:.3f} s to hand "
            "over; the pacer is throttling audio the Pi has not got yet"
        )
    finally:
        await reply.close()


@asyncio_test
async def test_a_cancel_does_not_leave_the_pacer_holding_the_next_replys_first_sound():
    """**The composition, and it is the fault a per-predicate test misses.**

    A pacer needs a clock for "when does the audio already sent finish
    playing". A cancel makes the Pi throw that audio away (`_cancel_run` ->
    `speaker.clear()`), so a clock left standing is a ghost: the next reply's
    first frame gets paced against up to a whole bound of speech nobody is
    going to hear, and the barge fix pays for itself in first-audio latency on
    the very reply the person interrupted FOR. Neither test above can see it
    -- one drives no cancel, and the other's reply is the first on its socket.

    **The bound here is `CANCEL_BOUND` and not `BOUND`, and that is the test,
    not a convenience.** The ghost is at most one bound long, and the reply
    after a barge takes a cutter and an engine call to reach its first frame;
    at 0.2 s the ghost has expired before the first frame would have been due
    and the broken code passes. It was seen to: with the reset deleted and
    `BOUND = 0.2` this test read six passes. A bound of 1.0 s is longer than
    the path to the next reply's first frame, so the ghost is still standing
    when it matters and the assertion can see it.

    The sequence is the live one: speak until the link is full, barge
    mid-reply, speak again.
    """
    reply = Reply(bound=CANCEL_BOUND)
    try:
        reply.session._turn_run_id = "r83b3a"
        await reply.session._on_delta(DELTA_ONE)
        await reply.session._on_delta(DELTA_TWO)
        await reply.session._on_terminal("final")
        # Barge while the link is FULL -- a cancel against a drained socket
        # clears nothing and this test would prove nothing.
        deadline = time.monotonic() + 10.0
        while reply.sink.peak_ahead() < CANCEL_BOUND * 0.9:
            assert time.monotonic() < deadline, (
                f"the link never filled to {CANCEL_BOUND:.2f} s "
                f"(peak {reply.sink.peak_ahead():.3f} s); nothing here is "
                "the barge this test is about"
            )
            await asyncio.sleep(0.005)
        await reply.session._cancel_tts(notify=True, reason="barge")
        assert any(
            str(f.get("type")) == "audio.cancelled" for f in reply.sink.frames
        ), "the barge did not terminate the reply"
        reply.sink.pcm.clear()

        started = time.monotonic()
        await reply.speak("r83b3b", DELTA_ONE, DELTA_TWO)
        first = reply.sink.first_at(started)
        assert first < 0.300, (
            f"the reply after the cancel waited {first * 1000:.0f} ms for its "
            f"first PCM frame; the Pi cleared its buffer at the cancel and "
            f"the pacer is still counting audio it threw away"
        )
        # **And this is the assertion the ghost actually trips.** A clock left
        # standing sits at exactly the bound, so frame one still leaves at
        # once -- and every frame after it is paced at 1x, because the pacer
        # believes the Pi is already full of speech it has thrown away. The
        # reply after a barge then dribbles out at realtime with no cushion at
        # all, which is the opposite of what a send-ahead is for.
        burst = reply.sink.took_to_send(CANCEL_BOUND)
        assert burst < CANCEL_BOUND * 0.5, (
            f"the reply after the cancel took {burst:.3f} s to hand over its "
            f"first {CANCEL_BOUND:.2f} s of audio; the pacer is still pacing "
            "against the buffer the Pi dropped at the barge"
        )
    finally:
        await reply.close()


@asyncio_test
async def test_the_bound_is_off_when_the_knob_says_so():
    """The way back, and the control for the three tests above.

    `BRAIN_VOICE_SEND_AHEAD_MAX_S=0` restores the unpaced sender exactly. It
    is here so that "the pacer held it" is a measured difference and not an
    assumption: the same reply, same sink, same engine, and the peak reads an
    order of magnitude higher.
    """
    reply = Reply(bound=0.0)
    try:
        await reply.speak("r83b4", DELTA_ONE, DELTA_TWO)
        peak = reply.sink.peak_ahead()
        assert peak > BOUND * 4, (
            f"with the knob at 0 the sender peaked at only {peak:.3f} s "
            "ahead: something other than the pacer is holding this socket "
            "and the paced measurements above are not attributable"
        )
    finally:
        await reply.close()


def test_the_live_bound_is_the_constant_plus_one_frame():
    """**The shipped number, and its live window as bounds.**

    CLAUDE.md's rule: a constant's live value is the one after every knob that
    touches it. `SEND_AHEAD_MAX_S` is 2.0 s and no knob rewrites it -- but the
    pacer releases a frame the moment `ahead` is back AT the bound, so the
    audio in the link peaks one frame above it. The live window is
    `[0, 2.020]` s, and the start-up line must print the 2.020 and not just
    the 2.0, or it is the label and not the arithmetic.
    """
    assert protocol.SEND_AHEAD_MAX_S == 2.0
    assert VoiceConfig().send_ahead_max_s == protocol.SEND_AHEAD_MAX_S
    assert protocol.SEND_AHEAD_MAX_S + FRAME_S == pytest.approx(2.020)
    # The env knob, including junk reading as the default rather than as 0 --
    # "could not be read" and "the operator asked for no pacing" must not be
    # the same outcome.
    assert VoiceConfig.from_env({}).send_ahead_max_s == 2.0
    assert VoiceConfig.from_env({"BRAIN_VOICE_SEND_AHEAD_MAX_S": "1.25"}).send_ahead_max_s == 1.25
    assert VoiceConfig.from_env({"BRAIN_VOICE_SEND_AHEAD_MAX_S": "nope"}).send_ahead_max_s == 2.0
    assert VoiceConfig.from_env({"BRAIN_VOICE_SEND_AHEAD_MAX_S": "0"}).send_ahead_max_s == 0.0
    assert VoiceConfig.from_env({"BRAIN_VOICE_SEND_AHEAD_MAX_S": "-3"}).send_ahead_max_s == 0.0


def test_the_bound_names_itself_in_one_start_up_line(caplog):
    """Results 71's finding, not repeated.

    `BRAIN_CLAUSE_LOOKAHEAD` decided which speech pipeline the live process
    ran and was never logged at start-up, so the only way to read it off a
    running brain was `/proc/<pid>/environ`. This knob decides how many
    seconds of speech a barge can be stuck behind. It gets a line, in every
    mode, `off` included -- and the line carries the enforced window, not the
    knob alone.
    """
    from brain.app import log_send_ahead

    with caplog.at_level("INFO", logger="brain.app"):
        log_send_ahead(VoiceConfig())
        log_send_ahead(VoiceConfig(send_ahead_max_s=0.0))
    lines = [r.getMessage() for r in caplog.records if r.name == "brain.app"]
    assert lines == [
        "voice: send_ahead_max_s=2.00 (in flight <= 2.020 s of audio beyond "
        "realtime, incl. the 20 ms frame in hand)",
        "voice: send_ahead=off (BRAIN_VOICE_SEND_AHEAD_MAX_S=0; the PCM "
        "sender is unpaced and bounded only by the transport)",
    ]
