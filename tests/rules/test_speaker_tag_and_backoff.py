"""Task 34 D.2 and D.3: the speaker tag, its three-state record, and the hold.

Three things are under test here, all of them on the gateway's own side of the
STT socket:

* **the reduce rule** (`brain.gateway_voice.diarization`) -- majority by word
  count, keyed on `start`, a tie or a split binding nobody -- against the word
  shape gx10-2 dumped off the wire in results 34 D.1c;
* **the three-state acceptance record**: asked-and-accepted, asked-and-refused,
  never-asked, each one `ledger` row with the session id, the epoch and the
  reason, because the symptom of a lost diarizer is `turns.speaker` going NULL
  and that is indistinguishable from the 2,327 voice turns already in the
  store unless something says so positively;
* **the connect backoff**, against the real event of 2026-09-12 22:17-22:19Z:
  47 STT connect attempts in two bursts, about 15 a second, one per Pi reopen,
  with no backoff at all.

Nothing here touches a socket, a GPU or the store.
"""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from brain.gateway_voice import stt as stt_mod
from brain.gateway_voice.diarization import (
    SpeakerWord,
    frame_fields,
    normalize_speaker_id,
    reduce_words,
    words_from_event,
)
from brain.gateway_voice.stt import (
    COMPLETED,
    DIAR_ACCEPTED,
    DIAR_NOT_ASKED,
    DIAR_REFUSED,
    ConnectBackoff,
    NemoSpeechWsEngine,
    SttError,
)

# --------------------------------------------------------------------------
# 1. the reduce rule
# --------------------------------------------------------------------------


def word(text, speaker, start, end):
    return SpeakerWord(word=text, speaker=speaker, start=start, end=end)


def test_one_speaker_binds() -> None:
    result = reduce_words(
        [word("hello", "speaker_1", 0.0, 0.4), word("there", "speaker_1", 0.4, 0.9)]
    )
    assert result.speaker == "speaker_1"
    assert result.split is False
    assert result.turn == (0.0, 0.9)
    assert result.speakers == ({"spk": "speaker_1", "talk_s": 0.9, "words": 2},)


def test_a_split_turn_binds_nobody_and_says_it_is_a_split() -> None:
    """The rule fixed in results 34 before it was built: a tie or a split
    binds nobody. Both speakers are still reported, dominant first."""
    result = reduce_words(
        [
            word("we", "speaker_1", 0.0, 0.2),
            word("agreed", "speaker_1", 0.2, 0.8),
            word("no", "speaker_2", 1.0, 1.2),
        ]
    )
    assert result.speaker is None
    assert result.split is True
    assert [entry["spk"] for entry in result.speakers] == ["speaker_1", "speaker_2"]
    assert result.majority == "speaker_1"
    assert result.majority_fraction == pytest.approx(2 / 3)


def test_a_tie_has_no_majority() -> None:
    """`"yes"` and `"no"` are one word each, which is why the tie was named in
    advance rather than discovered in service."""
    result = reduce_words(
        [word("yes", "speaker_1", 0.0, 0.3), word("no", "speaker_2", 0.4, 0.7)]
    )
    assert result.speaker is None and result.split is True
    assert result.majority is None and result.majority_fraction == 0.0


def test_the_rule_is_keyed_on_start_and_a_long_last_word_does_not_reorder_it() -> None:
    """Results 34 D.1c, measured: the boundary is exact at word `start`, but
    clip A's last word of speaker 1 ends 1.16 s PAST the change, its span
    running into the silence. Ordering on `end` would put it after the next
    speaker's first word; ordering on `start` does not."""
    words = [
        word("amphitheatre.", "speaker_1", 28.32, 30.80),
        word("So", "speaker_2", 30.72, 30.80),
    ]
    result = reduce_words(words)
    # first appearance decides the display order when the counts tie, and it
    # is the START that decides which word came first.
    assert [entry["spk"] for entry in result.speakers] == ["speaker_1", "speaker_2"]
    assert result.turn == (28.32, 30.8)


def test_untagged_words_reduce_to_nothing() -> None:
    result = reduce_words([word("hello", None, 0.0, 0.4)])
    assert result.speaker is None and result.split is False and result.tagged is False


def test_the_engines_integer_ids_become_the_contracts_string() -> None:
    """D.1c: the ids are 1 and 2, positional. The contract's `final.speaker`
    is `^speaker_[0-9]+$`, so an id that cannot be put in that shape may not
    travel -- and both shapes the engine might use are accepted."""
    assert normalize_speaker_id(1) == "speaker_1"
    assert normalize_speaker_id("2") == "speaker_2"
    assert normalize_speaker_id("speaker_0") == "speaker_0"
    assert normalize_speaker_id(None) is None
    assert normalize_speaker_id("Ryan") is None
    assert normalize_speaker_id(True) is None


def test_words_are_read_off_the_completed_event_as_the_wire_has_them() -> None:
    """The key set D.1c dumped: word, start, end, confidence, speaker."""
    message = {
        "type": COMPLETED,
        "transcript": "hello there",
        "words": [
            {"word": "hello", "start": 0.0, "end": 0.4, "confidence": 0.9, "speaker": 1},
            {"word": "there", "start": 0.4, "end": 0.9, "confidence": 0.8, "speaker": 1},
        ],
    }
    words = words_from_event(message)
    assert [w.speaker for w in words] == ["speaker_1", "speaker_1"]
    assert reduce_words(words).speaker == "speaker_1"


def test_the_four_fields_are_all_there_or_none() -> None:
    """Contract 5.2's `dependentRequired`. A tagged turn with no timings has
    no honest value for `talk_s` or `turn`, so it sends nothing at all."""
    timed = reduce_words([word("hi", "speaker_1", 0.0, 0.4)])
    fields = frame_fields(timed, "3fa9c01e")
    assert set(fields) == {"speaker", "speakers", "turn", "speaker_epoch"}
    assert fields["speakers"] == [{"spk": "speaker_1", "talk_s": 0.4}]
    untimed = reduce_words([SpeakerWord(word="hi", speaker="speaker_1")])
    assert untimed.tagged is True and frame_fields(untimed, "3fa9c01e") == {}
    # and no epoch means no set either: an id with no epoch is not a speaker,
    # because the ids are positional and renumber on every socket.
    assert frame_fields(timed, None) == {}


# --------------------------------------------------------------------------
# 2. the epoch, and the three-state record, against a fake socket
# --------------------------------------------------------------------------


class FakeWs:
    """The engine's WebSocket, with a queue the test pushes events onto."""

    def __init__(self) -> None:
        self.sent: list = []
        self.closed = False
        self._queue: asyncio.Queue = asyncio.Queue()

    async def send(self, data) -> None:
        self.sent.append(data)

    async def close(self) -> None:
        self.closed = True
        self._queue.put_nowait(None)

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self._queue.get()
        if item is None:
            raise StopAsyncIteration
        return item

    def deliver(self, message: dict) -> None:
        self._queue.put_nowait(json.dumps(message))

    def json_sent(self) -> list[dict]:
        return [json.loads(m) for m in self.sent if isinstance(m, str)]


class FakeEngine(NemoSpeechWsEngine):
    """The real engine with the dial replaced. Everything else is the real
    code: the same `session.update`, the same reader, the same parsing."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.sockets: list[FakeWs] = []
        self.dials = 0
        self.fail = False

    async def _connect(self):
        self.dials += 1
        if self.fail:
            raise OSError("connection refused")
        ws = FakeWs()
        self.sockets.append(ws)
        return ws


async def _open(engine):
    stream = await engine.open()
    await asyncio.sleep(0)  # let the reader task start
    return stream


def test_session_update_asks_for_diarization_before_any_audio() -> None:
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        # The FIRST thing on the socket, before a single byte of audio: the
        # service rejects the field once audio has started.
        assert ws.json_sent()[0]["type"] == "session.update"
        assert ws.json_sent()[0]["session"]["speaker_diarization"] is True
        # and `word_timestamps` is NOT sent beside it (D.1b withdrew that).
        assert "word_timestamps" not in ws.json_sent()[0]["session"]
        await stream.push(b"\x00\x00" * 160)
        assert isinstance(ws.sent[1], bytes)
        await stream.aclose()

    asyncio.run(main())


def test_every_socket_mints_its_own_epoch() -> None:
    """Rules 216, and D.1c's demonstration of why: the ids are positional, so
    a rotation renumbers everyone and the tags on either side of it are not
    comparable. One socket, one epoch, minted here because the engine has no
    such field."""

    async def main():
        engine = FakeEngine()
        first = await _open(engine)
        second = await _open(engine)
        assert re.match(r"^[0-9a-f]{8}$", first.speaker_epoch)
        assert re.match(r"^[0-9a-f]{8}$", second.speaker_epoch)
        assert first.speaker_epoch != second.speaker_epoch
        await first.aclose()
        await second.aclose()

    asyncio.run(main())


def test_the_tagged_final_carries_its_words_and_its_epoch() -> None:
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        states: list[tuple[str, str]] = []

        async def note(s) -> None:
            states.append((s.diarization, s.diarization_reason))

        stream.on_diarization = note
        await stream.push(b"\x00\x00" * 160)
        task = asyncio.create_task(stream.commit())
        await asyncio.sleep(0)
        ws.deliver(
            {
                "type": COMPLETED,
                "transcript": "hello there",
                "words": [
                    {"word": "hello", "start": 0.0, "end": 0.4, "speaker": 1},
                    {"word": "there", "start": 0.4, "end": 0.9, "speaker": 1},
                ],
            }
        )
        events = await asyncio.wait_for(task, timeout=2)
        assert events[0].kind == "final"
        assert events[0].speaker_epoch == stream.speaker_epoch
        assert reduce_words(events[0].words).speaker == "speaker_1"
        assert stream.diarization == DIAR_ACCEPTED
        assert states and states[0][0] == DIAR_ACCEPTED
        await stream.aclose()

    asyncio.run(main())


def test_a_final_with_no_tags_is_recorded_as_refused_not_as_silence() -> None:
    """The whole point of the positive check: an engine that answers with
    untagged words looks exactly like today, and today is the fault."""

    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        await stream.push(b"\x00\x00" * 160)
        task = asyncio.create_task(stream.commit())
        await asyncio.sleep(0)
        ws.deliver(
            {
                "type": COMPLETED,
                "transcript": "hello",
                "words": [{"word": "hello", "start": 0.0, "end": 0.4}],
            }
        )
        await asyncio.wait_for(task, timeout=2)
        assert stream.diarization == DIAR_REFUSED
        assert "none had a speaker" in stream.diarization_reason
        await stream.aclose()

    asyncio.run(main())


def test_an_error_answering_session_update_is_a_refusal() -> None:
    """`speaker_diarization` is documented to need a loaded diarizer; the
    refusal arrives as an `error` before any audio."""

    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        ws.deliver(
            {"type": "error", "error": {"message": "requires a loaded diarizer"}}
        )
        for _ in range(20):
            await asyncio.sleep(0)
            if stream.diarization == DIAR_REFUSED:
                break
        assert stream.diarization == DIAR_REFUSED
        assert "requires a loaded diarizer" in stream.diarization_reason
        await stream.aclose()

    asyncio.run(main())


def test_session_updated_echoing_the_field_settles_it_at_once() -> None:
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        engine.sockets[0].deliver(
            {"type": "session.updated", "session": {"speaker_diarization": True}}
        )
        for _ in range(20):
            await asyncio.sleep(0)
            if stream.diarization == DIAR_ACCEPTED:
                break
        assert stream.diarization == DIAR_ACCEPTED
        await stream.aclose()

    asyncio.run(main())


def test_a_build_that_does_not_ask_records_never_asked() -> None:
    async def main():
        engine = FakeEngine(diarization=False)
        stream = await _open(engine)
        assert stream.diarization == DIAR_NOT_ASKED
        session = engine.sockets[0].json_sent()[0]["session"]
        assert "speaker_diarization" not in session
        await stream.aclose()

    asyncio.run(main())


# --------------------------------------------------------------------------
# 3. the backoff: 47 reopens in two seconds (task 34 D.3)
# --------------------------------------------------------------------------


def test_47_pi_reopens_in_two_seconds_produce_a_handful_of_stt_dials() -> None:
    """The measured event, replayed on a fake clock.

    2026-09-12 22:17-22:19Z, while gx10-2 restarted the STT unit: the Pi
    reopened its socket to this gateway every ~64 ms and the gateway dialled
    the STT service once per reopen -- **47 attempts in two bursts, about 15 a
    second, with no backoff of any kind**. Each attempt was a different
    `VoiceSession`, which is why the hold lives on the engine and not on the
    session.

    250 ms doubling to a 5 s ceiling over the 2.944 s that 47 reopens at 64 ms
    span gives dials at 0, 0.256, 0.768 and 1.792 s: **four**.
    """
    now = 0.0
    backoff = ConnectBackoff(clock=lambda: now)
    engine = FakeEngine(backoff=backoff)
    engine.fail = True

    async def main():
        nonlocal now
        refused = 0
        for reopen in range(47):
            now = reopen * 0.064  # the Pi's measured reopen cadence
            with pytest.raises(SttError):
                await engine.open()
            refused += 1
        return refused

    assert asyncio.run(main()) == 47, "every Pi reopen is still answered"
    assert engine.dials == 4, "and only four of them reached the STT service"
    assert backoff.suppressed == 43
    # the shape of the hold, not just its count
    assert backoff.failures == 4
    assert backoff.hold_s == pytest.approx(2.0)


def test_the_hold_doubles_to_a_ceiling_and_a_good_dial_clears_it() -> None:
    now = 0.0
    backoff = ConnectBackoff(clock=lambda: now)
    holds = []
    for _ in range(8):
        backoff.note_failure()
        holds.append(backoff.hold_s)
    assert holds == [0.25, 0.5, 1.0, 2.0, 4.0, 5.0, 5.0, 5.0]
    assert backoff.held_for() == pytest.approx(5.0)
    backoff.note_success()
    assert backoff.held_for() == 0.0 and backoff.failures == 0


def test_a_dial_that_succeeds_still_sends_session_update_first() -> None:
    """D.3's other half: the hold must not cost the field. Every attempt that
    does succeed asks for diarization before any frame."""
    now = 0.0
    backoff = ConnectBackoff(clock=lambda: now)
    engine = FakeEngine(backoff=backoff)

    async def main():
        nonlocal now
        engine.fail = True
        with pytest.raises(SttError):
            await engine.open()
        engine.fail = False
        with pytest.raises(SttError):
            await engine.open()  # held: no dial
        assert engine.dials == 1
        now = 0.3  # past the 250 ms hold
        stream = await _open(engine)
        assert engine.dials == 2
        first = engine.sockets[0].json_sent()[0]
        assert first["type"] == "session.update"
        assert first["session"]["speaker_diarization"] is True
        assert backoff.held_for() == 0.0
        await stream.aclose()

    asyncio.run(main())


def test_the_backoff_is_process_wide_because_each_reopen_is_a_new_session() -> None:
    """A per-session hold would be reset by the very event it damps: the 47
    attempts were 47 different sockets. `mount_voice` is given one engine, and
    the hold is on it."""
    engine = NemoSpeechWsEngine()
    assert isinstance(engine.backoff, ConnectBackoff)
    assert engine.backoff.start_s == stt_mod.CONNECT_BACKOFF_START_S == 0.25
    assert engine.backoff.ceiling_s == stt_mod.CONNECT_BACKOFF_CEILING_S == 5.0
