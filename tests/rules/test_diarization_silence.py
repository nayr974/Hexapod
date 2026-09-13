"""An empty transcription is silence, not a refusal. Task 34 Part C, fix 3.

THE FALSE ALARM. The three-state diarization record read **10 refused against
20 accepted**, which reads as a third of sessions losing diarization. All ten
refusals carried the same reason::

    "the completed event carried no words at all, so nothing was tagged"

An empty word list is not evidence that diarization was refused -- it is
evidence that **nobody said anything**. A silent or noise-only utterance
produces a completed event with an empty `words[]` whether or not a diarizer is
loaded, so the engine's answer to "is diarization on" is not in it either way,
and the code downgraded on it.

THE FOUR STATES, AND WHAT `empty` IS:

    accepted     asked and the service gave it
    refused      asked and it did not
    not_asked    the knob is off
    empty        a completed event carried no words at all -- nobody spoke

`empty` is a COUNT on every row and a STATE in exactly one case. It never
overwrites `accepted` or `refused`: a session that was accepted and then heard
three silent utterances is still `accepted`, with `empty: 3`. It becomes the
state only when the socket ends still pending and silence was the only thing
that ever happened on it -- that session has no word evidence either way, and
calling it `refused` was the false alarm.

THE THREE REAL REFUSALS ARE UNTOUCHED and each has a test here beside the empty
case, so the two cannot be confused: an `error` answering `session.update`, an
echo saying `false`, and **a completed event that carried words with none
tagged**. The last is the one that matters most and the easiest to lose while
fixing this.

`not_asked` keeps its stored spelling and is NOT renamed to `never_asked`: rows
carrying it are already on the robot and the record's whole value is that it is
one query over all of them.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from brain.gateway_voice.marks import DIARIZATION_EVENT, build_diarization_row
from brain.gateway_voice.session import VoiceConfig, VoiceSession
from brain.gateway_voice.stt import (
    COMPLETED,
    DIAR_ACCEPTED,
    DIAR_ASKED,
    DIAR_EMPTY,
    DIAR_NOT_ASKED,
    DIAR_REFUSED,
    DIARIZATION_STATES,
    NemoSpeechWsEngine,
    StubSttEngine,
)
from brain.gateway_voice.tts import StubTtsEngine

# --------------------------------------------------------------------------
# the rig: the real stream, the real reader, a fake socket
# --------------------------------------------------------------------------


class FakeWs:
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


class FakeEngine(NemoSpeechWsEngine):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.sockets: list[FakeWs] = []

    async def _connect(self):
        ws = FakeWs()
        self.sockets.append(ws)
        return ws


async def _open(engine):
    stream = await engine.open()
    await asyncio.sleep(0)
    return stream


async def _final(stream, ws, message: dict) -> None:
    """One completed event through the real reader, awaited to its `final`."""
    await stream.push(b"\x00\x00" * 160)
    task = asyncio.create_task(stream.commit())
    await asyncio.sleep(0)
    ws.deliver(message)
    await asyncio.wait_for(task, timeout=2)


SILENCE = {"type": COMPLETED, "transcript": "", "words": []}
TAGGED = {"type": COMPLETED, "transcript": "hello",
          "words": [{"word": "hello", "start": 0.0, "end": 0.4, "speaker": 1}]}
UNTAGGED = {"type": COMPLETED, "transcript": "hello",
            "words": [{"word": "hello", "start": 0.0, "end": 0.4}]}


# --------------------------------------------------------------------------
# the fix
# --------------------------------------------------------------------------


def test_the_four_states_are_the_four_states():
    assert set(DIARIZATION_STATES) == {
        DIAR_ACCEPTED, DIAR_REFUSED, DIAR_NOT_ASKED, DIAR_EMPTY}
    assert DIAR_EMPTY == "empty"
    assert DIAR_NOT_ASKED == "not_asked", (
        "the stored spelling does not change: rows carrying it are already on "
        "the robot and the record's value is one query over all of them")
    assert DIAR_ASKED not in DIARIZATION_STATES, "pending is never written"


def test_silence_does_not_downgrade_an_accepted_session():
    """THE FALSE ALARM, and the whole of the fix.

    Ten of the ten live refusals were this: an accepted socket heard somebody
    not speak, and the record said diarization had been refused.
    """
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        await _final(stream, ws, TAGGED)
        assert stream.diarization == DIAR_ACCEPTED

        for _ in range(3):
            await _final(stream, ws, SILENCE)

        assert stream.diarization == DIAR_ACCEPTED, (
            "still accepted: nobody spoke, and that is not the service "
            "refusing anything")
        assert stream.diarization_empty == 3, "counted beside the state"
        assert "no words at all" not in stream.diarization_reason
        await stream.aclose()

    asyncio.run(main())


def test_silence_and_a_real_refusal_are_not_the_same_thing():
    """The two cases side by side, which is the only way to keep them apart.

    A completed event with WORDS and none tagged is the diarizer answering and
    not tagging: that is a refusal and it stays one. A completed event with no
    words is nobody speaking.
    """
    async def main():
        engine = FakeEngine()
        silent = await _open(engine)
        await _final(silent, engine.sockets[0], SILENCE)
        assert silent.diarization == DIAR_ASKED, "silence resolves nothing"
        assert silent.diarization_empty == 1

        untagged = await _open(engine)
        await _final(untagged, engine.sockets[1], UNTAGGED)
        assert untagged.diarization == DIAR_REFUSED, (
            "words with none tagged is the refusal that matters and it stays")
        assert "none had a speaker" in untagged.diarization_reason
        assert untagged.diarization_empty == 0

        await silent.aclose()
        await untagged.aclose()

    asyncio.run(main())


def test_silence_does_not_lift_a_refusal_either():
    """`empty` is not a transition in either direction."""
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        ws = engine.sockets[0]
        await _final(stream, ws, UNTAGGED)
        assert stream.diarization == DIAR_REFUSED
        await _final(stream, ws, SILENCE)
        assert stream.diarization == DIAR_REFUSED, "still refused, with empty: 1"
        assert stream.diarization_empty == 1
        await stream.aclose()

    asyncio.run(main())


def test_the_error_and_the_false_echo_are_still_refusals():
    """The other two real refusals, unchanged by this fix."""
    async def main():
        engine = FakeEngine()
        stream = await _open(engine)
        engine.sockets[0].deliver(
            {"type": "error",
             "error": {"message": "speaker_diarization requires a loaded diarizer"}})
        for _ in range(50):
            if stream.diarization == DIAR_REFUSED:
                break
            await asyncio.sleep(0.001)
        assert stream.diarization == DIAR_REFUSED
        assert "requires a loaded diarizer" in stream.diarization_reason

        echo = await _open(engine)
        engine.sockets[1].deliver(
            {"type": "session.updated", "session": {"speaker_diarization": False}})
        for _ in range(50):
            if echo.diarization == DIAR_REFUSED:
                break
            await asyncio.sleep(0.001)
        assert echo.diarization == DIAR_REFUSED
        assert "echoed speaker_diarization: false" in echo.diarization_reason

        await stream.aclose()
        await echo.aclose()

    asyncio.run(main())


def test_silence_is_not_counted_when_the_knob_is_off():
    async def main():
        engine = FakeEngine(diarization=False)
        stream = await _open(engine)
        await _final(stream, engine.sockets[0], SILENCE)
        assert stream.diarization == DIAR_NOT_ASKED
        assert stream.diarization_empty == 0, (
            "nothing was asked, so there is nothing for silence to be evidence "
            "about")
        await stream.aclose()

    asyncio.run(main())


def test_the_row_carries_the_count():
    row = build_diarization_row(
        state=DIAR_ACCEPTED, reason="r", session_id="reachy", socket_id="s",
        speaker_epoch="f3484d44", rotation=0, engine="stub",
        now_wall=1_789_000_000.0, empty=3)
    assert row["event"] == DIARIZATION_EVENT
    assert row["state"] == DIAR_ACCEPTED and row["empty"] == 3
    assert build_diarization_row(
        state=DIAR_NOT_ASKED, reason="", session_id="reachy", socket_id="s",
        speaker_epoch=None, rotation=0, engine="stub",
        now_wall=1.0)["empty"] == 0


# --------------------------------------------------------------------------
# the close: how a pending socket resolves
# --------------------------------------------------------------------------


def make_session(stt_engine, ledger):
    async def send_json(frame):
        return None

    async def send_bytes(data):
        return None

    return VoiceSession(
        send_json=send_json, send_bytes=send_bytes,
        config=VoiceConfig(), stt_engine=stt_engine,
        tts_engine=StubTtsEngine(), vad=None, ledger=ledger.append,
    )


class _Pending:
    """A stub stream that stayed pending, with a settable silence count."""

    def __init__(self, empty: int) -> None:
        self.diarization = DIAR_ASKED
        self.diarization_reason = "asked"
        self.diarization_empty = empty
        self.speaker_epoch = "f3484d44"


@pytest.mark.parametrize(
    ("empty", "state", "phrase"),
    [
        (3, DIAR_EMPTY, "nobody spoke"),
        (0, DIAR_REFUSED, "no evidence that diarization was ever on"),
    ],
)
def test_a_pending_socket_resolves_by_what_actually_happened(empty, state, phrase):
    """Silence closes as `empty`; nothing at all closes as `refused`.

    D.2 wrote every pending close as `refused`, on the argument that what the
    row answers is "did the turns on this socket get a speaker". That argument
    holds when nothing happened -- there were no turns and no answer. It does
    not hold when the only thing that happened was silence: nobody spoke, so
    there was no turn to lose, and there is no word evidence either way.
    """
    rows: list[dict] = []
    session = make_session(StubSttEngine(), rows)
    stream = _Pending(empty)
    session._close_diarization_record(stream)

    assert stream.diarization == state
    assert phrase in stream.diarization_reason
    written = [r for r in rows if r.get("event") == DIARIZATION_EVENT]
    assert [(r["state"], r["empty"]) for r in written] == [(state, empty)]


def test_a_settled_socket_writes_one_more_row_only_if_it_heard_silence():
    """"Accepted, and then three people said nothing" is a readable row.

    The dedupe key carries the count, so the closing call writes exactly one
    extra row when silence arrived after the state settled, and none when it
    did not.
    """
    rows: list[dict] = []
    session = make_session(StubSttEngine(), rows)

    class Settled:
        diarization = DIAR_ACCEPTED
        diarization_reason = "2 of 2 words carried a speaker"
        diarization_empty = 0
        speaker_epoch = "f3484d44"

    stream = Settled()
    session._record_diarization(stream)
    assert len(rows) == 1 and rows[0]["empty"] == 0

    session._close_diarization_record(stream)
    assert len(rows) == 1, "nothing changed, so nothing is written"

    stream.diarization_empty = 3
    session._close_diarization_record(stream)
    assert len(rows) == 2
    assert rows[-1]["state"] == DIAR_ACCEPTED and rows[-1]["empty"] == 3
