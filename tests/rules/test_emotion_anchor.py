"""**The emotion frame is dated against the audio, not against the text.**

Task 44, and it is a RESTORATION. Ryan, 2026-09-18: *"it's critical that the
emotions play at the exact point in the audio where the tags appear, no matter
what other pipeline mechanics are causing dynamic latency"*, and separately *"I
also am seeing the emotion animations play several seconds before audio is even
first heard at all."*

The deployed app already did this: `[EMOTION:x]` became a positioned mark and
fired when *playback* reached its character offset
(`RRRobot/robot/src/rrrobot/audio_subprocess.py:669-713`, with `:557-565`
rejecting split-and-resynthesize in favour of exactly that). The v2 tap fired
on the reply TEXT, which reaches the brain seconds before the sound reaches the
room. `docs/rules/body-audio.md` section 22 writes the rule down; this file
holds the brain's half of it.

WHAT IS EXACT AND WHAT IS NOT, because one of the five below is the
approximation and it should be impossible to forget which:

* a tag at a clause START is exact -- `_pcm_bytes // 2` at that clause's first
  PCM IS its sample offset from the reply's one `audio.start`, pause silence
  included;
* a tag INSIDE a clause is INTERPOLATED by characters and emitted at clause
  end, because a clause is one TTS request and its sample count is not final
  until it has been produced.

THE MEASUREMENT BEHIND "THE FRAME IS ALWAYS AHEAD OF THE SOUND", which every
one of these tests assumes and which was read from this brain's own store on
2026-09-18 rather than assumed:

    sqlite3 ~/.local/share/hexapod/hexapod.db "
      WITH r AS (SELECT json_extract(json,'$.pcm_seconds') pcm,
                        json_extract(json,'$.chain.audio_ms')/1000.0 wall
                 FROM ledger WHERE source='gateway'
                   AND json_extract(json,'$.event')='turn_marks'
                   AND json_extract(json,'$.driven')=1
                   AND json_extract(json,'$.chain.audio_ms')>0
                   AND json_extract(json,'$.pcm_seconds')>0
                   AND ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-3 days'))
      SELECT count(*), sum(CASE WHEN pcm<wall THEN 1 ELSE 0 END),
             min(pcm/wall), avg(pcm/wall) FROM r;"

    293 replies | 0 slower than realtime | min ratio 1.028 | mean 5.251

**Zero of 293 replies in the last three days sent their audio slower than it
plays**, and the worst case still finished 0.106 s of audio ahead. So the shell
holds every frame before its anchor arrives. The claim is not free: the same
query by day shows 306 of 542 replies on 2026-09-07 WERE slower than realtime,
before the driven path settled, which is why it is measured on the window that
matters and both numbers are written here.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.body import emotion as body_emotion
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.marks import TURN_MARKS_EVENT
from brain.gateway_voice.playback import (
    FIRST_SOUND_ARRIVAL,
    FIRST_SOUND_BODY,
    PLAYBACK,
)
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import pause_ms_for, shape_text

asyncio_test = pytest.mark.asyncio

#: `StubTtsEngine`'s rate and its samples-per-character, spelled here so the
#: expected sample counts below are arithmetic and not a second implementation.
RATE = 24000
MS_PER_CHAR = 60.0
#: The SPEAKER's rate, not the gateway's. `body/src/body/frames.py:playback`:
#: `first_speech_sample` and `buffered_samples_at_start` are on this and
#: `samples_played` is on `sample_rate`, and reading one against the other is
#: wrong by 1.5x with no symptom. The tests below assert the brain converts
#: with the right one.
DEVICE_RATE = 16000


def clause_samples(text: str) -> int:
    """What `StubTtsEngine.stream` produces for one clause, in samples."""
    return int(RATE * len(text) * MS_PER_CHAR / 1000.0)


def silence_samples(ms: int) -> int:
    """What `VoiceSession._silence(ms)` produces, in samples."""
    return int(RATE * ms / 1000.0)


class Sends:
    """`send_json` / `send_bytes` for a session built without a socket."""

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.pcm_bytes = 0

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.pcm_bytes += len(data)


class Harness:
    """A driven `VoiceSession` with the emotion tap wired to it, as `app.py` does.

    The ONE thing this reproduces that a unit test of either half would miss is
    the ORDER: the tap runs inside `broadcast`, synchronously, as the engine
    publishes the delta, and the speaking socket sees the same delta later off
    a hub queue. `deliver` below is that order, and it is the reason a tag at a
    clause's first character is never late for its own clause.
    """

    def __init__(self, session_id: str = "reachy", run_id: str = "r44test", **kw):
        self.session_id = session_id
        self.run_id = run_id
        self.sends = Sends()
        self.rows: list[dict] = []
        self.session = VoiceSession(
            send_json=self.sends.json,
            send_bytes=self.sends.bytes,
            config=VoiceConfig(),
            stt_engine=StubSttEngine(),
            tts_engine=StubTtsEngine(sample_rate=RATE, ms_per_char=MS_PER_CHAR),
            ledger=self.rows.append,
            **kw,
        )
        self.session.driven = True
        self.session._turn_run_id = run_id
        #: Every `emotion` frame the tap put on the body broadcast, and how
        #: many PCM bytes had gone out when it did -- which is what makes
        #: "emitted at clause start" and "emitted at clause end" different
        #: assertions rather than the same one.
        self.emitted: list[tuple[dict, int]] = []
        self.tap = body_emotion.emotion_tap(self._downstream, anchor=ANCHORS.offer)
        ANCHORS.attach(session_id, self.session._offer_anchor)

    def _downstream(self, session_id: str, frame: dict) -> None:
        if frame.get("type") == "emotion":
            self.emitted.append((frame, self.sends.pcm_bytes))

    def close(self) -> None:
        ANCHORS.detach(self.session_id, self.session._offer_anchor)

    async def deliver(self, *deltas: str) -> None:
        """The engine publishes a delta; then the speaking socket gets it."""
        for text in deltas:
            self.tap(
                self.session_id,
                {"type": "assistant_delta", "run_id": self.run_id, "text": text},
            )
            await self.session._on_delta(text)
            await self.drain()

    async def finish(self, state: str = "final") -> None:
        self.tap(
            self.session_id,
            {"type": "run_state", "run_id": self.run_id, "state": state},
        )
        await self.session._on_terminal(state)
        await self.drain()
        await self.session._maybe_finish_turn("audio_end")

    async def drain(self) -> None:
        for _ in range(8000):
            if not self.session._speech_pending():
                return
            await asyncio.sleep(0.001)
        raise AssertionError("the TTS queue never drained")

    @property
    def anchors(self) -> list[int | None]:
        return [frame.get("anchor_samples") for frame, _ in self.emitted]


@pytest.fixture(autouse=True)
def _clean_registries():
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


# --------------------------------------------------------------------------
# 1. a tag at a clause start is the sum of the clauses before it -- INCLUDING
#    the inter-clause pause silence
# --------------------------------------------------------------------------


@asyncio_test
async def test_clause_start_anchor_is_the_sum_of_the_clauses_before_it():
    """`anchor_samples` for clause *k* == sum of `bytes/2` over 0..k-1.

    The pause is the half that a text-derived count would miss:
    `_silence(pause_ms)` goes out through `_send_frames` like any other PCM
    (`session.py:2153`), so it is part of the stream the body is counting and
    must be part of the anchor. At `PAUSE_SENTENCE_MS` it is not a rounding
    error -- it is a fifth of a second of face that would be early.
    """
    # BRIEF 662: the reply's FIRST tag is pulled to its first sample, so the
    # tag under test here is the SECOND one, which is dated where it stands.
    h = Harness()
    try:
        await h.deliver("[EMOTION:happy]One two three. ", "[EMOTION:curious]Four five six.")
        await h.finish()
    finally:
        h.close()

    assert h.anchors == [0, clause_samples(shape_text("One two three."))
                         + silence_samples(pause_ms_for("One two three. "))]
    # ...and the pause is genuinely in it: strictly more than the text alone.
    assert h.anchors[1] > clause_samples(shape_text("One two three."))
    # The frame went out before the clause it marks made a sound: the bytes on
    # the socket when it was emitted are exactly the clauses before it.
    assert h.emitted[1][1] // 2 == h.anchors[1]


# --------------------------------------------------------------------------
# 2. offset 0
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_tag_at_offset_zero_anchors_at_zero():
    """**The early-emote symptom, closed by construction.**

    Results 44: "offset 0 fires at the first audible sample", so the fix is not
    a tuned delay -- there is no number here to get wrong. A reply that opens
    with its tag anchors at sample 0 and the body holds it until its own device
    position leaves zero.
    """
    h = Harness()
    try:
        await h.deliver("[EMOTION:happy]Hello there, Ryan.")
        await h.finish()
    finally:
        h.close()

    assert h.anchors == [0]
    assert h.emitted[0][0]["tag"] == "happy"
    # Emitted before a byte of audio, not merely computed as zero.
    assert h.emitted[0][1] == 0


# --------------------------------------------------------------------------
# 3. mid-clause: interpolated, and emitted at clause END
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_mid_clause_tag_is_interpolated_and_emitted_at_clause_end():
    """**The one approximate part of task 44**, asserted as approximate.

    A clause is one TTS request, so its sample count is final only once it has
    been produced; a tag between two of its words is therefore placed by
    characters and sent at clause end. The alternative -- splitting the clause
    and synthesising each half -- was considered and rejected in the app this
    is carried from, in writing (`audio_subprocess.py:557-565`).
    """
    h = Harness()
    try:
        # BRIEF 662: a leading tag, so the one under test is not the reply's
        # first (which is pulled to sample 0) but an inline one.
        await h.deliver("[EMOTION:happy]Hello there[EMOTION:curious] friend, how are you?")
        await h.finish()
    finally:
        h.close()

    spoken = "Hello there friend, how are you?"
    shaped = shape_text(spoken)
    total = len(spoken)
    before = len("Hello there")
    expected = round(clause_samples(shaped) * before / total)

    assert h.anchors == [0, expected]
    # Not at a boundary, and not at zero: it really is inside the clause.
    assert 0 < expected < clause_samples(shaped)
    # **Emitted at clause end**: the whole clause's PCM was already on the
    # socket when the frame went out. This is the assertion that separates
    # interpolation from the exact path.
    assert h.emitted[1][1] // 2 >= clause_samples(shaped)


# --------------------------------------------------------------------------
# 4. old-shell interop: no anchor at all, and the frame still goes out
# --------------------------------------------------------------------------


def test_a_tap_with_no_anchor_sink_emits_the_frame_with_no_anchor_samples():
    """`anchor=None`, or an offer nobody takes: the pre-task-44 behaviour.

    This is half of what makes the two halves independent. A session with no
    voice socket -- the inner voice, a console turn, every test double -- must
    still move the robot's face, and the field must be ABSENT rather than null
    or zero, because 0 is a position and means "at the first sample".
    """
    sent: list[dict] = []
    tap = body_emotion.emotion_tap(
        lambda _sid, frame: sent.append(frame), anchor=None
    )
    tap("reachy", {"type": "assistant_delta", "run_id": "r1",
                   "text": "[EMOTION:sad]Oh."})

    frames = [f for f in sent if f.get("type") == "emotion"]
    assert len(frames) == 1
    assert frames[0]["tag"] == "sad"
    assert "anchor_samples" not in frames[0]
    assert tap.immediate == 1 and tap.anchored == 0


def test_an_offer_nobody_claims_falls_back_to_the_immediate_path():
    """The registry's own half of the same rule: `offer` returns False."""
    sent: list[dict] = []
    tap = body_emotion.emotion_tap(
        lambda _sid, frame: sent.append(frame), anchor=ANCHORS.offer
    )
    tap("nobody-is-speaking-this",
        {"type": "assistant_delta", "run_id": "r1", "text": "[EMOTION:sad]Oh."})

    frames = [f for f in sent if f.get("type") == "emotion"]
    assert len(frames) == 1
    assert "anchor_samples" not in frames[0]
    assert ANCHORS.unclaimed == 1 and ANCHORS.taken == 0


# --------------------------------------------------------------------------
# 5. the turn row carries the measurement, and degrades when it cannot
# --------------------------------------------------------------------------


def _playback(run_id: str, samples: int, **extra) -> dict:
    frame = {
        "type": "playback",
        "ts": "2026-09-18T16:04:11.372Z",
        "run_id": run_id,
        "state": "position",
        "samples_played": samples,
        "sample_rate": RATE,
        "position_source": "device",
        "device_rate": DEVICE_RATE,
    }
    frame.update(extra)
    return frame


@asyncio_test
async def test_the_turn_row_carries_first_heard_and_the_tag_to_sound_lead():
    """**Turn end -> first heard, on the row, for the first time.**

    Results 44's first finding: "turn end -> first *audible* speech has no
    stamp anywhere", and the `playback` frame that answers it "is read by the
    brain, but only for the barge gate and the echo check; no ledger row is
    written". This is the row, and `lead_ms` is the tag-to-sound reading that
    rides with it: how far AHEAD of the sound it marks each anchored frame was
    put on the socket.
    """
    h = Harness()
    try:
        h.session.marks["speech_end"] = 100.0
        await h.deliver("[EMOTION:happy]Hello there, Ryan.")
        PLAYBACK.note(
            h.session_id,
            _playback(h.run_id, 480, first_speech_sample=DEVICE_RATE // 2,
                      buffered_samples_at_start=DEVICE_RATE),
        )
        await h.finish()
    finally:
        h.close()

    rows = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT]
    assert len(rows) == 1
    heard = rows[0]["heard"]
    assert heard["source"] == FIRST_SOUND_BODY
    assert heard["anchored"] == 1
    # **The complaint's own size**, converted on the DEVICE's rate and not the
    # gateway's. Half a second of filler played before the first word; a
    # conversion against `sample_rate` would read 333.3 here.
    assert heard["filler_ahead_ms"] == 500.0
    assert heard["buffered_at_start_ms"] == 1000.0
    assert heard["device_rate"] == DEVICE_RATE
    # The chain gained the span the whole of results 44 is about.
    assert rows[0]["chain"]["eos_to_first_heard_ms"] is not None
    assert rows[0]["chain"]["first_audio_to_first_heard_ms"] is not None
    # The anchored frame, its position, and how far ahead of its own sound it
    # reached the socket. Positive: the gateway runs faster than realtime.
    only = heard["anchors"][0]
    assert only["tag"] == "happy"
    assert only["anchor_samples"] == 0
    assert only["how"] == "start"
    assert only["char_offset"] == 0
    assert only["lead_ms"] is not None
    assert heard["lead_ms_min"] == only["lead_ms"]


@asyncio_test
async def test_the_row_degrades_to_the_brains_own_arrival_when_the_shell_sends_no_stamp():
    """**The shell's field may not be there yet, and that is not a crash.**

    Contract 2.1's additive rule is what stops the two halves of task 44 being
    a lock-step deploy. With no `first_sound_ts` the brain stamps the arrival
    of the first frame reporting a position past zero -- the same quantity plus
    one link hop -- and LABELS it, so the degraded reading can never be read as
    the body's own.
    """
    h = Harness()
    try:
        h.session.marks["speech_end"] = 100.0
        await h.deliver("[EMOTION:happy]Hello there, Ryan.")
        PLAYBACK.note(h.session_id, _playback(h.run_id, 480))
        await h.finish()
    finally:
        h.close()

    heard = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT][0]["heard"]
    assert heard["source"] == FIRST_SOUND_ARRIVAL
    # No stamp, so no filler reading -- and no crash, and still a row.
    assert heard["filler_ahead_ms"] is None
    assert heard["anchors"][0]["anchor_samples"] == 0
    assert heard["anchors"][0]["lead_ms"] is not None


@asyncio_test
async def test_no_playback_frame_at_all_leaves_the_span_absent_not_zero():
    """The deployed app reports no position. Absent, never 0.0."""
    h = Harness()
    try:
        h.session.marks["speech_end"] = 100.0
        await h.deliver("Hello there, Ryan.")
        await h.finish()
    finally:
        h.close()

    row = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT][0]
    assert "heard" not in row
    assert row["chain"]["eos_to_first_heard_ms"] is None


@asyncio_test
async def test_a_turn_with_no_run_never_adopts_another_replys_first_sound():
    """**A span of minus two minutes is not a degraded reading.** Task 44.

    The `playback` tracker is keyed by SESSION; the session has two sockets. The
    MICROPHONE socket is the one that holds the true `speech_end`, and its turn
    ends with no run at all -- so it asked `first_sound(None)`, which handed back
    whatever the tracker was holding: the PREVIOUS reply's first sound. Twelve
    live rows, 2026-09-18 21:43-21:52Z:

        sqlite3 ~/.local/share/hexapod/hexapod.db "
          SELECT ts, json_extract(json,'$.anchor'),
                 json_extract(json,'$.chain.eos_to_first_heard_ms')
          FROM ledger WHERE source='gateway'
            AND json_extract(json,'$.event')='turn_marks'
            AND ts >= '2026-09-18T21:43:00' ORDER BY ts;"

    Every `speech_end`-anchored row read between **-11,746 ms and -155,104 ms**:
    the turn "heard" a sound the robot had made up to two and a half minutes
    before the user stopped speaking. The row says nothing rather than that.
    """
    h = Harness()
    try:
        # A reply that really did make a sound, on the DRIVEN socket's run.
        PLAYBACK.note(
            h.session_id,
            _playback("r-the-previous-reply", 480,
                      first_speech_sample=DEVICE_RATE // 2),
        )
        # The MICROPHONE socket's turn ends AFTER it: true end of speech, and no
        # run of its own. `first_heard` from the reply above would be negative.
        h.session._turn_run_id = None
        h.session._audio_run_id = None
        h.session.marks["speech_end"] = time.monotonic()
        h.session._finish_turn("audio_end")
    finally:
        h.close()

    row = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT][0]
    assert row["anchor"] == "speech_end"
    assert "first_heard" not in row["marks_ms"]
    assert row["chain"]["eos_to_first_heard_ms"] is None


# --------------------------------------------------------------------------
# 6. THE DECLINE INSTRUMENT, and the two-level ordering fault it found
#
# 2026-09-18, three live replies on ONE socket: brain `anchored 0, immediate
# 3`; shell `emotes {queued 0, fired 0}`; registry `{offered 3, taken 0,
# unclaimed 3, errors 0}`. That is the entire record, and it cannot say which
# of seven guards refused -- `unclaimed` counted "nothing was listening" and
# "the socket said no" as one number, and the answer was BOTH, at two
# different levels:
#
#   * reply 1 -- `no_sink`. `ANCHORS.attach` runs inside the PER-REPLY driven
#     `tts` request (`session.py:attach_driven`), hours after the socket
#     connected, so the reply's offset-0 tag reached a registry with no sink
#     for the session at all.
#   * replies 2 and 3 -- per-reply state read before the reply had begun on
#     this socket: `_driven_done` still held reply n's terminal and
#     `_speech_run_id` still answered run n through `_audio_run_id`, which is
#     set at audio start and never cleared at a terminal.
#
# Every test below fails on the build that produced those numbers.
# --------------------------------------------------------------------------


class FakeObserver:
    """The run watcher, reduced to what this path touches.

    `run_id` is the SESSION's current run, bound at the ack
    (`driven.RunObserver._begin`) -- which is the binding that makes an offer
    recognisable before the socket has been asked to speak the run it belongs
    to. The rest are the calls the audio path makes on its way past.
    """

    def __init__(self, session_id: str = "reachy", run_id: str | None = None):
        self.session_id = session_id
        self.run_id = run_id
        self.speaker = None
        self.progress = None

    def note_audio(self, *a, **kw) -> None:
        pass

    def claim(self, sink) -> None:
        self.speaker = sink

    def release(self, sink) -> None:
        if self.speaker is sink:
            self.speaker = None

    def detach(self, sink) -> None:
        self.release(sink)


class Live(Harness):
    """The session's REAL lifetimes, which `Harness` alone does not have.

    One socket, open from connect; a run observer that learns the run at the
    ack; and one driven `tts` request per REPLY, arriving after the tap has
    already seen that reply's first tag. `request()` is the two lines of
    `attach_driven` this work is about -- `_begin_reply` (`session.py:1648`)
    and `ANCHORS.attach` (`:1699`) -- and `tag()`/`speak()` keep the order the
    module docstring promises: the tap sees a delta synchronously inside
    `broadcast`, the socket sees it later off a hub queue.
    """

    def __init__(self, session_id: str = "reachy"):
        super().__init__(session_id=session_id, run_id="")
        # Undo the base harness's "already the speaker" shortcut: this socket
        # has connected and nothing has asked it to speak yet.
        ANCHORS.detach(session_id, self.session._offer_anchor)
        self.session.driven = False
        self.session._turn_run_id = None
        self.observer = FakeObserver(session_id)
        self.session._observer = self.observer
        self.tap = body_emotion.emotion_tap(
            self._downstream,
            anchor=ANCHORS.offer,
            anchor_terminal=ANCHORS.run_terminal,
        )
        #: `session.start()`'s line for a drive-false socket.
        ANCHORS.open(session_id)

    def close(self) -> None:
        super().close()
        ANCHORS.close(self.session_id)

    def ack(self, run_id: str) -> None:
        """A turn was acked: the session's current run is this one."""
        self.observer.run_id = run_id
        self.run_id = run_id

    def request(self, run_id: str | None = None) -> None:
        """The shell's driven `tts` for the next reply (`attach_driven`)."""
        self.session.driven = True
        self.session._begin_reply()
        ANCHORS.attach(
            self.session_id,
            self.session._offer_anchor,
            run_id=run_id or self.observer.run_id,
            release=self.session._release_anchors,
        )

    def tag(self, text: str) -> None:
        """The engine publishes a delta. The socket has NOT seen it yet."""
        self.tap(
            self.session_id,
            {"type": "assistant_delta", "run_id": self.run_id, "text": text},
        )

    async def speak(self, *deltas: str) -> None:
        """...and now the socket does, and takes the run as its own."""
        for text in deltas:
            if self.session._turn_run_id is None:
                self.session._turn_run_id = self.run_id  # `on_run_text`'s line
            await self.session._on_delta(text)
            await self.drain()

    async def terminal(self, state: str = "final") -> None:
        self.tap(
            self.session_id,
            {"type": "run_state", "run_id": self.run_id, "state": state},
        )
        await self.session._on_terminal(state)
        await self.drain()
        await self.session._maybe_finish_turn("audio_end")


def test_every_guard_that_declines_is_counted_and_named_in_one_line(caplog):
    """**The instrument.** Seven reasons, seven counters, one log line each.

    Run against the live build this is the reading that was missing: the
    journal said nothing at all when an offer was refused, so telling `no_sink`
    from `run_mismatch` took four reads of four different records.
    """
    caplog.set_level("INFO")
    h = Harness(run_id="r-mine")
    try:
        # `closed`
        h.session.closed = True
        assert h.session._offer_anchor("r-mine", "happy", 0, lambda _at: None) is False
        h.session.closed = False
        # `not_speaks`
        h.session.driven = False
        h.session.drive = False
        assert h.session._offer_anchor("r-mine", "happy", 0, lambda _at: None) is False
        h.session.driven = True
        # `run_mismatch`: a run that is neither this reply's nor the session's
        assert h.session._offer_anchor("r-other", "sad", 0, lambda _at: None) is False
        # `cap`
        for i in range(32):
            assert h.session._offer_anchor("r-mine", "happy", i, lambda _at: None)
        assert h.session._offer_anchor("r-mine", "happy", 99, lambda _at: None) is False
    finally:
        h.close()

    declines = ANCHORS.snapshot()["declines"]
    assert declines["closed"] == 1
    assert declines["not_speaks"] == 1
    assert declines["run_mismatch"] == 1
    assert declines["cap"] == 1
    # The guards the fix RETIRED are present as counters and never fire.
    assert declines["driven_done"] == 0 and declines["tts_failed"] == 0
    # One line per decline, naming the guard and carrying the four fields the
    # answer needs. This is the line whose absence cost the night.
    lines = [r.getMessage() for r in caplog.records
             if "declined [EMOTION:" in r.getMessage()]
    assert len(lines) == 4
    assert "run_mismatch" in lines[2]
    assert "mine=r-mine" in lines[2] and "driven=True" in lines[2]
    assert "drive=" in lines[2] and "speak=" in lines[2]


def test_no_sink_is_split_from_a_sink_that_declined():
    """**The ambiguity that cost four reads.** Two faults, two numbers.

    `unclaimed` counts both and always has; `declines.no_sink` is the half
    that means "the registry had nobody to ask", which for reply 1 was the
    whole answer and was indistinguishable from the other three.
    """
    sent: list[dict] = []
    tap = body_emotion.emotion_tap(lambda _s, f: sent.append(f), anchor=ANCHORS.offer)
    # Nobody listening at all.
    tap("no-socket-here",
        {"type": "assistant_delta", "run_id": "r1", "text": "[EMOTION:sad]Oh."})
    assert ANCHORS.snapshot()["declines"]["no_sink"] == 1
    assert ANCHORS.unclaimed == 1

    # A socket that IS listening and says no: same `unclaimed`, different reason.
    h = Harness(run_id="r-mine")
    try:
        tap(h.session_id,
            {"type": "assistant_delta", "run_id": "r-elsewhere",
             "text": "[EMOTION:sad]Oh."})
    finally:
        h.close()
    snap = ANCHORS.snapshot()
    assert snap["declines"]["no_sink"] == 1          # unchanged
    assert snap["declines"]["run_mismatch"] == 1
    assert snap["unclaimed"] == 2                    # the merged number: 2 == 2
    assert len([f for f in sent if f.get("type") == "emotion"]) == 2


# --------------------------------------------------------------------------
# 7. THE FIX. The anchor for the session's current run is accepted BEFORE the
#    reply's request arrives.
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_next_runs_tag_is_accepted_before_its_request_arrives():
    """**Replies 2 and 3.** The offer lands between two replies and is kept.

    Reply *n* has ended, so `_driven_done` is True and `_audio_run_id` still
    names run *n* -- both of which declined this offer on the build of
    2026-09-18. The tag is taken, survives `_begin_reply`, and is dated at the
    sample its offset maps to: offset 0, so the first one.
    """
    h = Live()
    try:
        h.ack("r-one")
        h.request()
        h.tag("Hello.")
        await h.speak("Hello.")
        await h.terminal()
        # Reply 1 is over on this socket, and it left its state behind.
        assert h.session._driven_done is True
        assert h.session._audio_run_id == "r-one"

        # Run 2 is acked and its first tag is broadcast -- BEFORE the shell
        # has asked this socket to speak it.
        h.ack("r-two")
        h.tag("[EMOTION:curious]Yes?")
        assert ANCHORS.snapshot()["declines"]["driven_done"] == 0
        assert len(h.session._pending_anchors) == 1

        # ...and now the request arrives.
        h.request()
        assert len(h.session._pending_anchors) == 1, "it must survive _begin_reply"
        spoken_before = h.sends.pcm_bytes
        await h.speak("[EMOTION:curious]Yes?")
        await h.terminal()
    finally:
        h.close()

    assert h.anchors == [0], "the second reply's tag is dated, not immediate"
    # Offset 0 of THIS reply: the frame was on the socket before reply 2 had
    # sent a byte, and `anchor_samples` counts from this reply's `audio.start`.
    assert h.emitted[-1][1] == spoken_before
    assert h.tap.immediate == 0 and h.tap.anchored == 1


@asyncio_test
async def test_a_tag_for_a_run_that_is_cancelled_goes_out_undated_at_the_cancel():
    """**Nothing is lost and nothing hangs.** The fall-back, moved.

    The offer is taken for the session's current run, and then that run ends
    without this socket ever being asked to speak it. The frame goes out at
    the terminal with NO `anchor_samples` -- the tap's own pre-task-44
    behaviour, one run late -- rather than waiting for audio that is never
    coming.
    """
    h = Live()
    try:
        h.ack("r-one")
        h.request()
        h.tag("Hello.")
        await h.speak("Hello.")
        await h.terminal()

        h.ack("r-two")
        h.tag("[EMOTION:sad]I was going to say")
        assert len(h.session._pending_anchors) == 1
        assert not h.emitted[1:], "not emitted while it could still be dated"

        # The reply is cancelled: no driven request ever arrives for r-two.
        await h.terminal("aborted")
    finally:
        h.close()

    assert len(h.emitted) == 1
    frame, _ = h.emitted[0]
    assert frame["tag"] == "sad"
    assert "anchor_samples" not in frame, "undated, not dated at zero"
    assert h.session.anchors_released == 1
    assert not h.session._pending_anchors, "not left hanging either"


@asyncio_test
async def test_the_first_reply_after_the_socket_connects_anchors():
    """**Reply 1**, the case the registry half exists for.

    The sink is registered inside the per-reply request, so the session's very
    first tag is offered to an EMPTY registry. It is held for the run, handed
    to the sink at the attach that begins that run, and dated -- instead of
    counting `no_sink` and firing seconds early, which is what every reply 1
    has done since task 44 landed.
    """
    h = Live()
    try:
        h.ack("r-first")
        h.tag("[EMOTION:happy]Hello there, Ryan.")
        snap = ANCHORS.snapshot()
        assert snap["held"] == 1 and snap["declines"]["no_sink"] == 0
        assert not h.emitted, "held, not fired early"

        h.request()
        await h.speak("[EMOTION:happy]Hello there, Ryan.")
        await h.terminal()
    finally:
        h.close()

    assert h.anchors == [0]
    assert h.emitted[0][1] == 0
    assert ANCHORS.snapshot()["late"] == 0


def test_an_offer_with_no_sink_yet_is_held_for_the_run_and_delivered_at_attach():
    """The registry half on its own: held, keyed by run, handed over once.

    A second run's offer stays held while the first is delivered -- the key is
    the run id, so a socket that attaches for run *n* cannot be handed run
    *n+1*'s tags and date them against the wrong audio.
    """
    h = Live()
    took: list[tuple[str, str, int]] = []

    def sink(run_id, tag, offset, _emit):
        took.append((run_id, tag, offset))
        return True

    try:
        h.ack("r-one")
        assert ANCHORS.offer(h.session_id, "r-one", "happy", 0, lambda _a: None)
        assert ANCHORS.offer(h.session_id, "r-two", "sad", 7, lambda _a: None)
        snap = ANCHORS.snapshot()
        assert snap["held"] == 2 and snap["holding"] == {h.session_id: 2}
        assert snap["taken"] == 0 and snap["unclaimed"] == 0

        ANCHORS.attach(h.session_id, sink, run_id="r-one")
        assert took == [("r-one", "happy", 0)]
        assert ANCHORS.snapshot()["holding"] == {h.session_id: 1}
        assert ANCHORS.taken == 1
    finally:
        ANCHORS.detach(h.session_id, sink)
        h.close()
