"""BRIEF 423: a fixed line when the engine is down (decision 156).

A voice turn whose run ends `error` because Tier A did not answer speaks
`OFFLINE_LINE` once, through TTS, at most once per five minutes, counted on
`/health.gateway.offline_lines`; the run's rows are written as before and the
line is in no history. The brief's four tests, on the thin shell's one socket
(`test_driven_socket_speaks_again.py`'s harness).
"""

from __future__ import annotations

import pytest
from brain.gateway_voice import StubTtsEngine
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.floor import FLOOR
from brain.gateway_voice.offline import OFFLINE, OFFLINE_EVERY_S, OFFLINE_LINE
from brain.store import Store
from brain.turn import SpeechProgress

from tests.rules.test_driven_socket_speaks_again import (
    REPLY_A,
    bind_recorder,
    marks_rows,
    shell_socket,
    speak_one_reply,
    turn_for,
)

#: `gateway._map_transport`'s text for a refused connect, as `run_state` carries it.
DOWN = "tier a is not answering: ConnectError('All connection attempts failed')"


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _empty_floor():
    FLOOR.clear()
    yield
    FLOOR.clear()


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    clock = _Clock()
    OFFLINE.reset()
    monkeypatch.setattr(OFFLINE, "monotonic", clock)
    yield clock
    OFFLINE.reset()


def _spoken(tts) -> int:
    return sum(1 for text, _ in tts.requests if text == OFFLINE_LINE)


async def _cancelled_turn(observer, store, run_id, *, state="error", reason=DOWN,
                          via="voice"):
    """A turn the engine never answered: the ack, his words, the terminal.
    No delta, so the shell never asks for driven speech for it."""
    turn_for(store, run_id)
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    await observer.on_frame({"type": "user_message", "run_id": run_id,
                             "text": "are you there", "via": via})
    await observer.on_frame({"type": "run_state", "run_id": run_id,
                             "state": state, "reason": reason})
    task = getattr(observer, "offline_task", None)
    if task is not None:
        await task
        observer.offline_task = None


async def _setup(observer, socket, store):
    turn_for(store, "rA")
    await speak_one_reply(observer, socket, "rA", REPLY_A)


@pytest.mark.asyncio
async def test_a_cancelled_turn_with_the_engine_down_speaks_the_line_once(store, monkeypatch):
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _setup(observer, socket, store)
        starts = socket.sends.count("audio.start")
        ends = socket.sends.count("audio.end")
        await _cancelled_turn(observer, store, "rX")
        assert _spoken(tts) == 1
        assert socket.sends.count("audio.start") == starts + 1
        assert socket.sends.count("audio.end") == ends + 1
        assert OFFLINE.health() == {"offline_lines": 1}
        # The run's row is what it was: a broken terminal, outcome cancelled.
        row = store.query("turns", where={"run_id": "rX"})[0]
        assert row["speech_outcome"] == "cancelled"


@pytest.mark.asyncio
async def test_a_second_within_five_minutes_is_silent(store, monkeypatch, _offline):
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _setup(observer, socket, store)
        await _cancelled_turn(observer, store, "rX1")
        assert _spoken(tts) == 1
        _offline.now += OFFLINE_EVERY_S - 1.0
        await _cancelled_turn(observer, store, "rX2")
        assert _spoken(tts) == 1, "a second line inside five minutes"
        assert OFFLINE.lines == 1
        _offline.now += 2.0
        await _cancelled_turn(observer, store, "rX3")
        assert _spoken(tts) == 2, "the window never reopened"


@pytest.mark.asyncio
async def test_a_cancelled_turn_for_any_other_reason_speaks_nothing(store, monkeypatch):
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _setup(observer, socket, store)
        others = (
            ("r1", "aborted", "barge_in", "voice"),
            ("r2", "aborted", "watchdog", "voice"),
            ("r3", "error", "tier a: deadline of 30.0 s passed (ReadTimeout)", "voice"),
            ("r4", "error", "tier a: HTTP 503: loading", "voice"),
            ("r5", "error", "tier a dropped the connection: ReadError('')", "voice"),
            ("r6", "error", DOWN, "web"),
        )
        for run_id, state, reason, via in others:
            await _cancelled_turn(observer, store, run_id, state=state, reason=reason, via=via)
        assert _spoken(tts) == 0
        assert OFFLINE.lines == 0
        # The control: the same socket does speak it for the engine-down turn.
        await _cancelled_turn(observer, store, "r7")
        assert _spoken(tts) == 1


@pytest.mark.asyncio
async def test_the_line_is_absent_from_the_history(store, monkeypatch):
    bind_recorder(monkeypatch, store)
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _setup(observer, socket, store)
        marks_before = len(marks_rows(store))
        await _cancelled_turn(observer, store, "rX")
        assert _spoken(tts) == 1
        turns = store.query("turns", order="id asc")
        assert not any(OFFLINE_LINE in str(t.get("text") or "") for t in turns)
        assert len(turns) == 2, "the line became a turn"
        ledger = store.query("ledger", order="id asc")
        assert not any(OFFLINE_LINE in str(r.get("json")) for r in ledger)
        assert len(marks_rows(store)) == marks_before, "the line wrote a turn_marks row"
        assert OFFLINE_LINE not in observer.text
