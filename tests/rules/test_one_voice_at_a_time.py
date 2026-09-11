"""One voice at a time: the queue, and the barge that clears it. Task 30 Part C.

**The defect.** Results 28 Part G, class 2: two spoken runs on one session
stream into the one TTS engine and both starve. "Last speaker wins"
(`driven.RunObserver.claim`) governs only which socket paces decode -- each
driven socket keeps its own TTS connection and its own clause queue -- so on
2026-09-11, on 3 of 7 harness runs, **two sockets synthesised and sent the same
reply in full, ~4 s apart.**

**Ryan's rule, 16:10Z:** "a new reply admitted while the robot is speaking
waits for the current reply to finish (queue); a barge-in cancels the speaking
reply and clears the queue."

The three cases the brief names, one test each:

* two runs admitted 2 s apart -- the second is queued, it starts at the first's
  last audio, and both are `spoken`;
* a barge during the first with one queued -- both `cancelled`, and the barge's
  own run `spoken`;
* a queue of three -- the third replaces the second, recorded.

**The barge's cause is out of scope and is deliberately not judged here.** The
Pi's rules decide whether a user final during playback is admitted
(`docs/rules/voice-gateway.md` 4) and deliver the decision as `chat.abort` ->
`chat.send`; the gateway recognises the abort and adds nothing. On the evening
these tests were written, 143 of Ryan's 187 turns were aborted while the robot
overheard a phone call, and whether that speech was addressed to the robot is
deferred until perception exists (`brain/turn/heard.py`). Nothing below tries
to tell the difference.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.floor import FLOOR, QUEUE_MAX, SpeechFloor
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.session import VoiceSession
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder
from brain.store import Store
from brain.turn import SpeechProgress
from brain.turn.why import (
    DROP_BARGE,
    DROP_QUEUE_REPLACED,
    DROPPED_SPEECH_EVENT,
    ROLE_QUEUED,
    ROLE_SPEAKING,
)

REPLY_A = "The light moves across the sill. It only ever goes one way. I notice it."
REPLY_B = "The kettle is loud enough to hear from the hall. It stops on its own."
REPLY_C = "Yes. The camera has been dark since this afternoon."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]


def bind_recorder(monkeypatch, store) -> SpeechOutcomeRecorder:
    """A fresh recorder in the three modules that call it."""
    recorder = SpeechOutcomeRecorder(store, writer="test")
    monkeypatch.setattr("brain.mind_loop.speech_outcome.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.driven.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.session.RECORDER", recorder)
    return recorder


def driven_socket(observer, store, *, delay_s: float = 0.005) -> VoiceSession:
    """One of the Pi's per-reply TTS sockets (contract 2.3), with a ledger."""
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(delay_s=delay_s),
        observers=None,
        ledger=store_marks_sink(store, writer="test"),
        drive=False,
    )
    session._observer = observer
    session.sends = sends  # type: ignore[attr-defined]
    return session


def turn_for(store, run_id: str) -> int:
    return store.append(
        "turns",
        {"session_id": "reachy", "role": "assistant", "text": run_id, "run_id": run_id},
        writer="brain.turn",
    )


def outcome(store, turn_id: int):
    row = store.query("turns", where={"id": turn_id})[0]
    return row["speech_outcome"]


def dropped_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": "gateway"}, order="id asc")
    return [
        r["json"] for r in rows
        if isinstance(r.get("json"), dict) and r["json"].get("event") == DROPPED_SPEECH_EVENT
    ]


async def drain(session: VoiceSession, timeout_s: float = 10.0) -> None:
    for _ in range(int(timeout_s * 1000)):
        if session._current is None and session._queue.empty():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the TTS queue never drained")


async def until(predicate, timeout_s: float = 10.0, what: str = "") -> None:
    for _ in range(int(timeout_s * 1000)):
        if predicate():
            return
        await asyncio.sleep(0.001)
    raise AssertionError(what or "the condition never became true")


async def finish(session: VoiceSession) -> None:
    """What the run's terminal and the drained queue do between them."""
    await drain(session)
    session._run_done = True
    await session._maybe_finish_turn("audio_end")


async def close_all(*sessions: VoiceSession) -> None:
    """What the Pi does with a per-reply socket when it is done with it.

    Every test closes what it opened. `VoiceSession._run_queue` suppresses the
    `CancelledError` raised into its `await self._current` and goes back to
    `self._queue.get()`, so a worker left running with a clause in flight is
    not collected by the loop's teardown -- it is `aclose`'s sentinel that ends
    it. That is older than this task and is not changed by it; closing is
    simply what the deployed topology does.
    """
    for session in sessions:
        await session.aclose()


# ------------------------------------------------------------------ item 1


@pytest.mark.asyncio
async def test_a_second_reply_is_queued_and_starts_at_the_first_s_last_audio(
    store, monkeypatch
):
    """[item 1] Two runs admitted while the robot is speaking. Zero overlap.

    This is the exact shape of results 28's class 2 -- reply A still draining
    when run B is acked and the Pi opens B's socket -- and before Part C both
    sockets synthesised at once. Now B accumulates its text, sends not one PCM
    frame while A is speaking, and starts at A's `audio.end`.
    """
    bind_recorder(monkeypatch, store)
    turn_a, turn_b = turn_for(store, "rA"), turn_for(store, "rB")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()

    socket_a = driven_socket(observer, store)
    await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
    await socket_a.attach_driven()
    assert FLOOR.holder("reachy") is socket_a
    await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})

    # Two seconds later, in service. Here: while A is provably still going out.
    await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
    assert socket_a._current is not None or not socket_a._queue.empty(), (
        "reply A must still be draining, or this is not the live shape"
    )
    socket_b = driven_socket(observer, store)
    await socket_b.attach_driven()

    # The admission, item 1.
    assert socket_b._queued is True
    assert FLOOR.holder("reachy") is socket_a, "A keeps the floor until its last audio"
    assert FLOOR.waiting("reachy") == (socket_b,)
    assert observer.speaker is socket_a, (
        "a queued socket does not claim the speaker: the reply being HEARD is "
        "the one whose pace the decode follows"
    )

    # Its text accumulates and none of it is synthesised.
    await observer.on_frame({"type": "assistant_delta", "run_id": "rB", "text": REPLY_B})
    assert socket_b._held_text == REPLY_B
    assert socket_b._queue.empty() and socket_b._current is None
    assert socket_b._pcm_bytes == 0 and not socket_b.sends.binary
    assert socket_b.tts_engine.requests == [], "not one TTS connection while A speaks"

    # A's last audio.
    await finish(socket_a)
    assert socket_a._driven_done is True
    assert "audio.end" in socket_a.sends.kinds()

    # ...is when B starts.
    assert socket_b._queued is False
    assert FLOOR.holder("reachy") is socket_b and FLOOR.waiting("reachy") == ()
    assert observer.speaker is socket_b
    await until(lambda: bool(socket_b.tts_engine.requests), what="B never started")
    await observer.on_frame({"type": "run_state", "run_id": "rB", "state": "final"})
    await finish(socket_b)

    assert outcome(store, turn_a) == "spoken"
    assert outcome(store, turn_b) == "spoken"
    assert socket_b.sends.binary, "B spoke its whole reply, just later"
    assert dropped_rows(store) == [], "nothing was dropped; they took turns"
    # The record says so: B's row carries the wait, A's does not.
    marks_b = next(
        r["json"] for r in store.query("ledger", where={"source": "gateway"}, order="id desc")
        if isinstance(r.get("json"), dict) and r["json"].get("run_id") == "rB"
        and r["json"].get("event") == "turn_marks"
    )
    assert marks_b["chain"]["queued_to_floor_ms"] is not None
    await close_all(socket_a, socket_b)


# ------------------------------------------------------------------ item 2


@pytest.mark.asyncio
async def test_a_barge_cancels_the_speaker_and_clears_the_queue(store, monkeypatch):
    """[item 2] A barge during the first reply with one queued behind it.

    The barge is the Pi's, as it delivers it today: a user final during
    playback that its own rules admit becomes `chat.abort` + `chat.send`, and
    the abort arrives here as the aborted run's terminal with the body's
    unlabelled `user` reason. The run the Pi aborts is the one still decoding
    (B), not the one that is audible (A) -- which is why the barge is read on
    the observer, the one object that sees every run's terminal for the
    session.
    """
    bind_recorder(monkeypatch, store)
    turn_a, turn_b, turn_c = (turn_for(store, r) for r in ("rA", "rB", "rC"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()

    socket_a = driven_socket(observer, store, delay_s=0.05)
    await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
    await socket_a.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": "rA", "text": REPLY_A})
    # The robot is audible: the barge is "a user final during PLAYBACK", and a
    # reply that had not started is a different case with a different outcome.
    await until(lambda: socket_a._utterance_open, what="A never became audible")

    await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
    socket_b = driven_socket(observer, store)
    await socket_b.attach_driven()
    assert socket_b._queued is True
    await observer.on_frame({"type": "assistant_delta", "run_id": "rB", "text": REPLY_B})

    # The barge. `reason: user` is what RRRobot's `brain_bridge.abort` sends on
    # every caller but the supersede merge, so this is the live string.
    await observer.on_frame(
        {"type": "run_state", "run_id": "rB", "state": "aborted", "reason": "user"}
    )

    assert FLOOR.holder("reachy") is None and FLOOR.waiting("reachy") == ()
    assert socket_a._driven_done is True, "the speaking reply went through the cancel path"
    assert "audio.cancelled" in socket_a.sends.kinds() or not socket_a.sends.binary
    assert socket_b._driven_done is True
    assert not socket_b.sends.binary, "the queued reply never made a sound"

    # `cancelled` and not `cut`: the classifier's own distinction, unchanged by
    # this task -- A's first clause had not finished, so none of it was heard.
    assert outcome(store, turn_a) == "cancelled", "nothing of A had been heard"
    assert outcome(store, turn_b) == "cancelled"

    # One `speech_dropped` row each, both saying `barge`, and they say which
    # reply was the one being spoken.
    rows = dropped_rows(store)
    assert [r["why"] for r in rows] == [DROP_BARGE, DROP_BARGE]
    assert {r["role"] for r in rows} == {ROLE_SPEAKING, ROLE_QUEUED}
    assert {r["run_id"] for r in rows} == {"rA", "rB"}
    for row in rows:
        assert row["barge_run_id"] == "rB"
        assert row["session_id"] == "reachy"
        # `heard.Listening`'s twelve fields ride along on every one, so a barge
        # row and a `run_aborted` row answer the same question in one select.
        assert "heard_while_speaking" in row and "speaking" in row
    queued = next(r for r in rows if r["role"] == ROLE_QUEUED)
    assert queued["spoke"] is False and queued["queued_ms"] is not None
    assert queued["unspoken_chars"] >= len(REPLY_B)

    # The new turn is then the only speaker.
    await observer.on_frame({"type": "user_message_ack", "run_id": "rC"})
    socket_c = driven_socket(observer, store)
    await socket_c.attach_driven()
    assert socket_c._queued is False and FLOOR.holder("reachy") is socket_c
    await observer.on_frame({"type": "assistant_delta", "run_id": "rC", "text": REPLY_C})
    await observer.on_frame({"type": "run_state", "run_id": "rC", "state": "final"})
    await finish(socket_c)
    assert outcome(store, turn_c) == "spoken"
    await close_all(socket_a, socket_b, socket_c)


# ------------------------------------------------------------------ item 3


@pytest.mark.asyncio
async def test_the_third_reply_in_the_queue_replaces_the_second(store, monkeypatch):
    """[item 3] The bound is two, and the third replaces the second.

    The HEAD of the queue is not displaced: it is the reply that speaks next
    and reordering the conversation would be worse than dropping one. The
    tail is, because of two replies neither of which has been heard, the newer
    one answers what the person just said.
    """
    bind_recorder(monkeypatch, store)
    turns = {r: turn_for(store, r) for r in ("rA", "rB", "rC", "rD")}
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()

    sockets = {}
    for run_id, text in (("rA", REPLY_A), ("rB", REPLY_B), ("rC", REPLY_C), ("rD", REPLY_A)):
        await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
        sockets[run_id] = driven_socket(observer, store, delay_s=0.2)
        await sockets[run_id].attach_driven()
        await observer.on_frame(
            {"type": "assistant_delta", "run_id": run_id, "text": text}
        )

    assert QUEUE_MAX == 2
    assert FLOOR.holder("reachy") is sockets["rA"]
    assert FLOOR.waiting("reachy") == (sockets["rB"], sockets["rD"]), (
        "the head keeps its place; the newest arrival takes the tail slot"
    )
    assert sockets["rC"]._driven_done is True

    # Recorded, both ways.
    assert outcome(store, turns["rC"]) == "cancelled"
    rows = dropped_rows(store)
    assert len(rows) == 1
    assert rows[0]["why"] == DROP_QUEUE_REPLACED
    assert rows[0]["role"] == ROLE_QUEUED
    assert rows[0]["run_id"] == "rC"
    assert rows[0]["queue_depth"] == 2
    assert rows[0]["spoke"] is False
    # And the ones that were not displaced are untouched.
    assert outcome(store, turns["rB"]) is None
    assert outcome(store, turns["rD"]) is None

    # And closing them, which is what the Pi does, never wedges the floor: each
    # release promotes whatever was behind it and the last leaves it empty.
    await close_all(*sockets.values())
    assert FLOOR.holder("reachy") is None and FLOOR.waiting("reachy") == ()


# --------------------------------------------------- the floor on its own


class _Stub:
    """A `floor.Speaker` with no socket under it, for the bookkeeping tests."""

    def __init__(self, name: str, *, live: bool = True) -> None:
        self.socket_id = name
        self.live = live
        self.took = 0
        self.dropped: list[tuple[str, str]] = []

    def holds_floor(self) -> bool:
        return self.live

    async def take_floor(self) -> None:
        self.took += 1

    async def drop_speech(self, why_, *, role, barge_run_id=None, queue_depth=0) -> None:
        self.dropped.append((why_, role))


def test_a_holder_that_died_without_releasing_does_not_mute_the_session():
    """The worst failure this module could have, and the one probe that stops it.

    `aclose` releases, so this should never fire in service; a session that
    went permanently silent because one socket vanished is not a risk worth
    carrying on a robot, so the claim is checked rather than trusted.
    """
    floor = SpeechFloor()
    dead, waiting = _Stub("dead"), _Stub("waiting")
    assert floor.admit("s", dead).grant == "floor"
    assert floor.admit("s", waiting).grant == "queued"
    dead.live = False
    admission = floor.admit("s", _Stub("new"))
    assert admission.promoted is waiting
    assert floor.holder("s") is waiting


def test_a_stale_release_cannot_unhook_the_socket_that_replaced_it():
    """`RunObserver.release` and `HeardRegistry.detach_speaker` keep the same
    rule, for the same reason: the Pi opens one socket per reply."""
    floor = SpeechFloor()
    first, second = _Stub("first"), _Stub("second")
    floor.admit("s", first)
    floor.release("s", first)
    floor.admit("s", second)
    floor.release("s", first)
    assert floor.holder("s") is second
