"""BRIEF 893: a finished reply is not lost when the voice socket reconnects,
and a reply that goes unspoken is always recorded.

Live 2026-12-08 (gx10-1 brain.log): 06:43:48.932 the STT stream ended
("13.356 s since the last frame received"); 06:43:50.047 his turn settled on
the second listen and its final went out; 06:43:50.106 the shell's one socket
f6bd98c3 closed (1000); 06:43:50.209 the ack of run ra8b33c91b5b6; 06:43:50.407
socket ad548715 opened; 06:43:52.968 it attached as driven speech; 06:43:55.098
the run ended "without this socket speaking it". No TTS request, no
`speech_outcome`, no `reply.lost`: the last close had closed the session's run
watcher, so the ack reached nobody and the new socket's fresh watcher had never
heard of the run.

Every test drives the registry the server uses (`RunObservers`) and real
`VoiceSession`s; the hub's frames go to whichever watcher the registry holds
for the session at that instant, which is what the hub does. Waits are on
events the test's doubles set, never on a sleep.
"""

from __future__ import annotations

import asyncio
import contextlib

import pytest
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObservers
from brain.gateway_voice.floor import FLOOR
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.session import VoiceSession
from brain.mind_loop import felt_faults
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder
from brain.store import Store

from brain import speaking_state

SID = "reachy"
REPLY = "I am right here. What would you like to do now?"
NEWER = "Then let us look out of the window together."
GUARD_S = 30.0  # a hang guard only; nothing is ordered by it


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean(monkeypatch, store):
    FLOOR.clear()
    recorder = SpeechOutcomeRecorder(store, writer="test")
    monkeypatch.setattr("brain.mind_loop.speech_outcome.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.driven.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.session.RECORDER", recorder)
    monkeypatch.setattr(felt_faults, "_LOST", {})

    def unspoken(reason, run_id=None):
        # `Brain._addressing_reply_unspoken`'s write, against this store.
        felt_faults.reply_lost(store, run_id, felt_faults.mood.LOST_FAULT, cause=reason)

    monkeypatch.setattr(speaking_state.writer(), "_unspoken", unspoken)
    yield
    FLOOR.clear()


class _Client:
    def __init__(self) -> None:
        self._never: asyncio.Future = asyncio.get_running_loop().create_future()

    async def get(self):
        return await self._never


class _Hub:
    def register(self, session_id, kind):
        return _Client()

    def unregister(self, client) -> None:
        pass


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.ended = asyncio.Event()

    async def json(self, frame) -> None:
        self.frames.append(frame)
        if frame.get("type") in ("audio.end", "audio.cancelled"):
            self.ended.set()

    async def bytes(self, data: bytes) -> None:
        pass

    def count(self, kind: str) -> int:
        return [f.get("type") for f in self.frames].count(kind)


class _Tts(StubTtsEngine):
    def __init__(self) -> None:
        super().__init__(ms_per_char=1.0)


async def open_socket(registry: RunObservers, store, tts) -> VoiceSession:
    sends = _Sends()
    socket = VoiceSession(
        send_json=sends.json, send_bytes=sends.bytes, config=VoiceConfig(),
        stt_engine=StubSttEngine(), tts_engine=tts, observers=registry,
        ledger=store_marks_sink(store, writer="test"), drive=False,
    )
    socket.sends = sends  # type: ignore[attr-defined]
    await socket.start()
    return socket


async def hub(registry: RunObservers, frame: dict) -> None:
    """The hub's broadcast: to the watcher registered for the session now."""
    observer = registry._by_session.get(SID)
    if observer is not None:
        await observer.on_frame(frame)


def turn_row(store, run_id: str) -> int:
    return store.append("turns", {"session_id": SID, "role": "assistant",
                                  "text": run_id, "run_id": run_id},
                        writer="brain.turn")


def outcome(store, turn_id: int):
    rows = store.query("turns", where={"id": turn_id})
    return rows[0].get("speech_outcome")


def lost_rows(store) -> list[dict]:
    rows = store.query("ledger", order="id asc")
    return [r["json"] for r in rows if isinstance(r.get("json"), dict)
            and r["json"].get("event") == "reply.lost"]


async def his_final_then_close(socket: VoiceSession, words: str) -> None:
    """06:43:50.047 his final goes out on the shell's socket; 50.106 it closes."""
    await socket._emit_final(words, "second_listen", False)
    await socket.aclose()


@contextlib.asynccontextmanager
async def closing(*sockets):
    try:
        yield
    finally:
        for socket in sockets:
            await socket.aclose()


@pytest.mark.asyncio
async def test_the_0643_sequence_speaks_the_reply_once_on_the_new_socket(store):
    registry = RunObservers(_Hub())
    tts_a, tts_b = _Tts(), _Tts()
    turn_id = turn_row(store, "ra8b")
    a = await open_socket(registry, store, tts_a)
    await his_final_then_close(a, "Okay. What? What now?")
    # The ack lands 103 ms after the close, the reply streams with no socket.
    await hub(registry, {"type": "user_message_ack", "run_id": "ra8b"})
    await hub(registry, {"type": "assistant_delta", "run_id": "ra8b", "text": REPLY})
    b = await open_socket(registry, store, tts_b)
    async with closing(b):
        await b.attach_driven()
        await hub(registry, {"type": "run_state", "run_id": "ra8b", "state": "final"})
        await asyncio.wait_for(b.sends.ended.wait(), GUARD_S)
        assert b.sends.count("audio.start") == 1
        assert b.sends.count("audio.end") == 1
        said = "".join(t for t, _ in tts_b.requests)
        assert said.replace(" ", "") == REPLY.replace(" ", ""), "not spoken once, whole"
        assert not tts_a.requests
        assert outcome(store, turn_id) == "spoken"
        assert lost_rows(store) == []


@pytest.mark.asyncio
async def test_a_newer_turn_of_his_in_between_drops_it_as_lost(store):
    registry = RunObservers(_Hub())
    tts_b = _Tts()
    old = turn_row(store, "rOld")
    turn_row(store, "rNew")
    a = await open_socket(registry, store, _Tts())
    await his_final_then_close(a, "Okay. What? What now?")
    await hub(registry, {"type": "user_message_ack", "run_id": "rOld"})
    await hub(registry, {"type": "assistant_delta", "run_id": "rOld", "text": REPLY})
    await hub(registry, {"type": "run_state", "run_id": "rOld", "state": "final"})
    b = await open_socket(registry, store, tts_b)
    async with closing(b):
        # His newer turn is acked before the new socket asks for speech.
        await hub(registry, {"type": "user_message_ack", "run_id": "rNew"})
        await hub(registry, {"type": "assistant_delta", "run_id": "rNew", "text": NEWER})
        await b.attach_driven()
        await hub(registry, {"type": "run_state", "run_id": "rNew", "state": "final"})
        await asyncio.wait_for(b.sends.ended.wait(), GUARD_S)
        said = "".join(t for t, _ in tts_b.requests)
        assert "right here" not in said, "the old reply was spoken after his newer turn"
        assert "window" in said
        assert outcome(store, old) == "cancelled"
        rows = lost_rows(store)
        assert [(r["run_id"], r["reason"]) for r in rows] == [("rOld", "fault")]
        assert "socket closed" in rows[0]["cause"]


@pytest.mark.asyncio
async def test_with_no_successor_socket_it_is_recorded_lost(store):
    registry = RunObservers(_Hub())
    old = turn_row(store, "rOld")
    a = await open_socket(registry, store, _Tts())
    await his_final_then_close(a, "Okay. What? What now?")
    await hub(registry, {"type": "user_message_ack", "run_id": "rOld"})
    await hub(registry, {"type": "assistant_delta", "run_id": "rOld", "text": REPLY})
    await hub(registry, {"type": "run_state", "run_id": "rOld", "state": "final"})
    # No socket ever came. His next turn (typed) is the bound.
    await hub(registry, {"type": "user_message_ack", "run_id": "rTyped"})
    assert outcome(store, old) == "cancelled"
    rows = lost_rows(store)
    assert [(r["run_id"], r["cause"]) for r in rows] == [
        ("rOld", "socket closed, no successor")]
    # And the watcher held for him is let go once nothing is held.
    assert SID not in registry._by_session


@pytest.mark.asyncio
async def test_two_sockets_never_both_speak_it(store):
    registry = RunObservers(_Hub())
    tts_b, tts_c = _Tts(), _Tts()
    turn_id = turn_row(store, "ra8b")
    a = await open_socket(registry, store, _Tts())
    await his_final_then_close(a, "Okay. What? What now?")
    await hub(registry, {"type": "user_message_ack", "run_id": "ra8b"})
    await hub(registry, {"type": "assistant_delta", "run_id": "ra8b",
                         "text": REPLY[:20]})
    b = await open_socket(registry, store, tts_b)
    c = await open_socket(registry, store, tts_c)
    async with closing(b, c):
        await b.attach_driven()
        await c.attach_driven()
        await hub(registry, {"type": "assistant_delta", "run_id": "ra8b",
                             "text": REPLY[20:]})
        await hub(registry, {"type": "run_state", "run_id": "ra8b", "state": "final"})
        await asyncio.wait_for(b.sends.ended.wait(), GUARD_S)
        said_b = "".join(t for t, _ in tts_b.requests)
        assert said_b.replace(" ", "") == REPLY.replace(" ", ""), "B did not speak it whole"
        assert not tts_c.requests, "a second socket spoke the same reply"
        assert c.sends.count("audio.start") == 0
        assert outcome(store, turn_id) == "spoken"
