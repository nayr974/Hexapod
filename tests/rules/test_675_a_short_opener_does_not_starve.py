"""Brief 675 (1): what follows a short opener is ready sooner.

THE FAULT. Under `first_clause_hold` request 2 -- the rest of the reply -- was
held until clause 0's first audio was sent. The hold "exists to keep the
opening clause's TTS off the engine" (`pacing.DEFAULT_HOLD_MAX_S`) and it was
safe because a long clause 0 plays for longer than request 2 needs to reach
clause 1. A one-word opener does not: after 06:23Z on 11-28 clause 0 was often
"Hey." or "Fair." (0.4-1.4 s of audio), clause 1 was requested ~2 s in, the
0->1 gap ran 1.1-2.3 s and the Pi went dry for 0.7-1.7 s.

THE RULE. A clause 0 whose expected audio (results 29's fit at its mean) is
shorter than request 2's lead (`PacingConfig.early_continuation_lead_s`, 2.0 s,
which is 21 spoken characters) does not hold: request 2 leaves at the cut and
clause 1's text reaches the voice while clause 0 is still being synthesised or
played. A longer clause 0 holds exactly as before, and a barge-in during the
earlier request 2 still records only the words that were spoken.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context.emotion_tags import spoken_len
from brain.context.history import said_line
from brain.gateway import TextDelta
from brain.gateway_voice.tts import ClauseCutter
from brain.mind_loop.speech_outcome import SPOKEN_CHARS_KEY, SpeechOutcomeRecorder
from brain.store import Store
from brain.turn import (
    ManualClock,
    PacingConfig,
    RunEngine,
    SpeechProgress,
    SpeechProgressRegistry,
    Turn,
)
from brain.turn.pacing import HOLD_RELEASE_SHORT_CLAUSE

from tests.rules.test_decode_pacing import (
    OPENING,
    BurstGateway,
    Sink,
    _pacing_rows,
    abort_point,
    hold,
    settle,
)

asyncio_test = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def clock():
    return ManualClock(1_000.0)

#: The brief's shape: a one-word opener and a long second sentence.
HEY_REPLY = (
    "Hey. That is a much longer second sentence, and it keeps on going for "
    "quite a while before it stops. And then one more."
)
#: What request 1 has decoded when the abort fires: "Hey." plus the delta that
#: completed the boundary.
HEY_ABORTED = abort_point(HEY_REPLY)
HEY_REST = HEY_REPLY[len(HEY_ABORTED):]
LONG_SECOND = "That is a much longer second sentence, and it keeps on going for " \
    "quite a while before it stops."


class VoiceDouble:
    """The voice session's three calls, with clause 0's audio NOT yet out.

    `hear` is `_on_delta` (count it emitted, cut it with the real cutter, hand
    each clause to the voice -- `requested` is the order the voice requests
    leave in). Nothing is spoken until the test says so: `audio()` is clause
    0's first PCM frame, `spoken(clause)` its frames all sent. `head_end` is
    the hook `first_clause_hold` calls when request 1 is over.
    """

    def __init__(self, progress: SpeechProgress) -> None:
        self.progress = progress
        self.cutter = ClauseCutter()
        self.requested: list[str] = []
        progress.set_head_end(self.head_end)

    def hear(self, text: str) -> None:
        self.progress.note_emitted(text)
        self.requested.extend(self.cutter.feed(text))

    def head_end(self) -> bool:
        out = self.cutter.head_end()
        self.requested.extend(out)
        return bool(out)

    def audio(self) -> None:
        self.progress.note_first_audio_sent()

    def spoken(self, clause: str) -> None:
        self.progress.note_spoken(clause)


def _engine(store, gateway, clock, **pacing):
    """`make_engine`'s engine, with the voice double hearing every delta."""
    progress = SpeechProgress()
    voice = VoiceDouble(progress)
    sink = Sink()
    registry = SpeechProgressRegistry()
    registry.attach("reachy", progress)

    def broadcast(session_id: str, frame: dict) -> None:
        sink(session_id, frame)
        if frame.get("type") == "assistant_delta":
            voice.hear(frame["text"])

    engine = RunEngine(
        merge_window_s=0.0, store=store, gateway=gateway, broadcast=broadcast,
        clock=clock, speech_progress=registry.get,
        pacing=hold(burst_tokens=40, hold_max_s=4.0, **pacing), max_tokens=200,
    )
    return engine, sink, voice


class ParkingGateway(BurstGateway):
    """Request 2 emits `partial` and then parks: a continuation still running
    when the barge lands, which is the case the earlier start creates."""

    def __init__(self, first: str, partial: str) -> None:
        super().__init__([(first, 40), (partial, 60)], prompt=1000)
        self.partial = partial

    async def _run(self, index):
        if index == 0:
            async for item in super()._run(0):
                yield item
            return
        self.opened += 1
        try:
            self.started[1].set()
            for start in range(0, len(self.partial), self.chunk):
                piece = self.partial[start:start + self.chunk]
                self.sent[1] += piece
                yield TextDelta(text=piece)
            await asyncio.Event().wait()
        finally:
            self.closed += 1


def test_the_lead_is_twenty_one_spoken_characters_through_the_fit() -> None:
    """The threshold is the fit's, at its mean: 2.0 s of expected audio is a
    clause of at most 21 spoken characters. "Hey." is short; the 49-character
    opening every older hold test uses is not, so they keep their hold."""
    cfg = hold()
    assert cfg.early_continuation is True, "decision 220: lands ON"
    assert cfg.continues_at_cut(spoken_len("Hey.", head=True))
    assert cfg.continues_at_cut(21)
    assert not cfg.continues_at_cut(22)
    assert not cfg.continues_at_cut(49)
    assert not PacingConfig(mode="paced").continues_at_cut(4), "hold mode only"
    assert not hold(early_continuation=False).continues_at_cut(4), "the switch"
    env = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold",
                                 "BRAIN_FIRST_CLAUSE_EARLY_CONTINUATION": "0"})
    assert env.early_continuation is False
    env = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold"})
    assert (env.early_continuation, env.early_continuation_lead_s) == (True, 2.0)


@asyncio_test
async def test_hey_requests_clause_ones_voice_before_clause_zeros_audio_ends(store, clock):
    """"Hey. <long second sentence>": request 2 leaves at the cut, and clause
    1 is handed to the voice while clause 0 has not even sent its first frame,
    let alone finished playing. Pre-675 request 2 waited for that frame."""
    gateway = BurstGateway([(HEY_REPLY, 40), (HEY_REST, 40)], prompt=1000)
    engine, sink, voice = _engine(store, gateway, clock)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.sent[0] == HEY_ABORTED, "request 1 still ends at the clause"
    assert voice.requested[:1] == ["Hey."], "clause 0 went to the voice"
    assert voice.progress.first_audio_sent is False, "and its audio is not out yet"
    assert gateway.opened == 2, "request 2 left at the cut, not at the first audio"
    assert gateway.prefixes() == [None, HEY_ABORTED]
    assert LONG_SECOND in voice.requested, (
        "clause 1's voice request left before clause 0's audio ended"
    )
    assert sink.reply() == HEY_ABORTED + HEY_REST, "one reply, in order, nothing lost"
    row = _pacing_rows(store)[-1]
    assert row["hold_release"] == HOLD_RELEASE_SHORT_CLAUSE
    assert row["hold_s"] == 0.0
    assert row["first_clause_spoken_chars"] == 4


@asyncio_test
async def test_a_long_opening_clause_still_holds_for_its_first_audio(store, clock):
    """The text runs no further ahead of the voice than before: a clause 0
    that covers request 2's lead keeps the hold, byte for byte."""
    gateway = BurstGateway([(OPENING, 40), ("And the rest.", 6)], prompt=1000)
    engine, _sink, voice = _engine(store, gateway, clock)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    clock.advance(1.0)
    await settle(engine)
    assert gateway.opened == 1, "held: the clause is 49 spoken characters"
    voice.audio()
    clock.advance(0.25)
    await settle(engine)
    assert gateway.opened == 2
    assert _pacing_rows(store)[-1]["hold_release"] == "audio_sent"


@asyncio_test
async def test_the_switch_off_is_the_old_hold(store, clock):
    gateway = BurstGateway([(HEY_REPLY, 40), (HEY_REST, 40)], prompt=1000)
    engine, _sink, voice = _engine(store, gateway, clock, early_continuation=False)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)
    assert gateway.opened == 1, "BRAIN_FIRST_CLAUSE_EARLY_CONTINUATION=0 holds"
    voice.audio()
    clock.advance(0.25)
    await settle(engine)
    assert gateway.opened == 2
    assert _pacing_rows(store)[-1]["hold_release"] == "audio_sent"


@asyncio_test
async def test_a_barge_during_the_earlier_request_two_records_exactly_the_words_spoken(
        store, clock):
    """Request 2 is running (it started at the cut) and has emitted part of
    the long sentence when he barges in; only "Hey." had its audio sent. The
    turn keeps the whole emitted text and the cut mark says 4 characters, so
    the line his next turn sees is "Hey." and nothing the voice never said."""
    partial = HEY_REST[:30]
    gateway = ParkingGateway(HEY_REPLY, partial)
    engine, _sink, voice = _engine(store, gateway, clock)
    recorder = SpeechOutcomeRecorder(store)
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settle(engine)

    assert gateway.opened == 2, "request 2 is running before clause 0 is audible"
    observer = type("Observer", (), {"progress": voice.progress, "run_id": run_id})()
    voice.audio()
    recorder.note_audio(observer, True, "audio.start", run_id=run_id)
    voice.spoken("Hey.")
    assert voice.progress.emitted_chars > voice.progress.spoken_chars, (
        "the continuation's text is out ahead of the voice, unspoken"
    )

    recorder.note_audio(observer, False, "barge_in", run_id=run_id, spoken_ms=600)
    assert await engine.abort("reachy", run_id, reason="barge_in", drop_queued=True)
    await settle(engine)
    recorder.apply_pending(run_id, _turn_id(store, run_id), store=store)

    row = store.query("turns", where={"run_id": run_id, "role": "assistant"})[-1]
    assert row["text"] == HEY_ABORTED + partial, "the turn keeps what was written"
    assert row["speech_outcome"] == "cut"
    stamp = _stamp(store, run_id)
    assert stamp[SPOKEN_CHARS_KEY] == spoken_len("Hey.")
    assert said_line(row, stamp[SPOKEN_CHARS_KEY]) == "Hey.", "exactly the words spoken"


def _turn_id(store, run_id: str) -> int:
    return store.query("turns", where={"run_id": run_id, "role": "assistant"})[-1]["id"]


def _stamp(store, run_id: str) -> dict:
    rows = [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("run_id") == run_id
            and SPOKEN_CHARS_KEY in (r.get("json") or {})]
    assert rows, "the cut was stamped"
    return rows[-1]
