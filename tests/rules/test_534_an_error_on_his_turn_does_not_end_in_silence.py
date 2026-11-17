"""Brief 534: an error on his turn does not end in silence.

530's finding (2): a voice turn of his whose run ends ERROR before any of its
words left the brain was silence -- the case in which he cannot tell a broken
robot from one that did not hear him. Now, on `RunEngine._stream_his`:

* a failure before any audio (an engine error, a crash inside the stream, a
  tool round that raises) is tried ONCE more, on the same run, from the same
  prompt, when the engine is in a state to take it;
* a second failure, or an engine that is not (a connect that was refused, the
  stall watchdog), or a turn whose tool already ran, ends in `LOST_LINE`,
  spoken as the run's own reply: its delta, its `turns` row, its speech
  outcome, its TTS;
* a failure after audio began adds nothing;
* his new speech during the retry wins, by the engine's own abort.

Doubles: a scripted gateway (raise, deltas, or hang per request), a real
SQLite store, `ManualClock`, and the thin shell's socket harness for the two
arms that need the voice side (`test_driven_socket_speaks_again.py`).
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway import EngineError, TextDelta, TierUnavailable, ToolCallDelta, UsageDelta
from brain.gateway_voice import StubTtsEngine
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.floor import FLOOR
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunState, SpeechProgress, Turn
from brain.turn import engine as engine_mod

from tests.rules.test_driven_socket_speaks_again import bind_recorder, shell_socket, until
from tests.rules.test_turn_route import Sink, ledger, make_engine, turns_of

pytestmark = pytest.mark.asyncio

#: Read off the module so each arm fails on its own assertion on the pre-534
#: code rather than the file failing to import.
LOST_LINE = getattr(engine_mod, "LOST_LINE", "<no lost line before 534>")
RECOVERY_EVENT = getattr(engine_mod, "RECOVERY_EVENT", "turn_recovery")
REPLY = "Half past four, by my reckoning."
HANG = object()


def boom(text: str = "tier a: HTTP 500: worker died") -> EngineError:
    return EngineError(text, tier="a", status_code=500, body="")


class ScriptGateway:
    """Request k plays `script[k]`: an exception (raised before any delta), a
    list of deltas (an exception inside the list is raised in place), or HANG
    (parks until `release`, then speaks `REPLY`)."""

    def __init__(self, script) -> None:
        self.script = list(script)
        self.requests: list[object] = []
        self.release = asyncio.Event()

    def stream_turn(self, req):
        self.requests.append(req)
        index = min(len(self.requests) - 1, len(self.script) - 1)
        return self._run(self.script[index])

    async def _run(self, step):
        if step is HANG:
            await self.release.wait()
            yield TextDelta(text=REPLY)
            return
        if isinstance(step, BaseException):
            raise step
        for delta in step:
            if isinstance(delta, BaseException):
                raise delta
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture(autouse=True)
def _empty_floor():
    FLOOR.clear()
    yield
    FLOOR.clear()


def his(text: str = "what time is it", i: int = 0) -> Turn:
    return Turn(text=text, session_id="reachy", speaker="speaker_1",
                speaker_epoch="e1", trigger="voice", via="voice",
                client_msg_id=f"m{i}")


def said(sink: Sink, run_id: str) -> str:
    return "".join(f["text"] for f in sink.of("assistant_delta") if f["run_id"] == run_id)


def terminal(sink: Sink, run_id: str) -> dict:
    [frame] = [f for f in sink.of("run_state") if f["run_id"] == run_id]
    return frame


def final_runs_row(store, run_id: str) -> dict:
    return [r for r in store.query("runs", order="id asc") if r["run_id"] == run_id][-1]


def recovery(store, run_id: str) -> list[dict]:
    return [r for r in ledger(store, RECOVERY_EVENT) if r["run_id"] == run_id]


async def one_turn(engine, turn: Turn | None = None) -> str:
    run_id, _ = await engine.submit(turn or his())
    await engine.settle()
    return run_id


# ---------------------------------------------------------------- the engine


async def test_an_engine_error_before_audio_is_retried_and_answered(store, clock):
    gateway = ScriptGateway([boom(), [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    assert len(gateway.requests) == 2, "no retry"
    assert terminal(sink, run_id)["state"] == RunState.FINAL.wire
    assert said(sink, run_id) == REPLY
    # One user row (the retry is the same run, not a second turn), one reply.
    assert [r["text"] for r in turns_of(store, "user")] == ["what time is it"]
    assert [r["text"] for r in turns_of(store, "assistant")] == [REPLY]
    assert len(sink.of("user_message_ack")) == 1
    row = final_runs_row(store, run_id)
    assert row["state"] == "FINAL"
    assert row["error"].startswith("retried:") and "worker died" in row["error"]
    [rec] = recovery(store, run_id)
    assert rec["retried"] is True and rec["outcome"] == "answered"
    assert rec["causes"][0].startswith("EngineError")


async def test_a_crash_inside_the_stream_is_retried_too(store, clock):
    """Invariant 15's shape: the prompt build raising before a token. The same
    crash twice ends in the line, not in a zero-length reply."""
    gateway = ScriptGateway([[TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    calls = {"n": 0}
    real = engine._request_for

    def broken(run):
        calls["n"] += 1
        raise TypeError("tzinfo argument must be None or of a tzinfo subclass")

    engine._request_for = broken  # type: ignore[method-assign]
    run_id = await one_turn(engine)
    engine._request_for = real  # type: ignore[method-assign]
    assert calls["n"] == 2
    assert said(sink, run_id) == LOST_LINE
    assert terminal(sink, run_id)["state"] == RunState.FINAL.wire


async def test_two_failures_end_in_the_fixed_line(store, clock):
    gateway = ScriptGateway([boom("tier a: HTTP 500: one"), boom("tier a: HTTP 500: two")])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    assert len(gateway.requests) == 2
    assert said(sink, run_id) == LOST_LINE
    assert terminal(sink, run_id)["state"] == RunState.FINAL.wire
    assert [r["text"] for r in turns_of(store, "assistant")] == [LOST_LINE]
    assert [r["text"] for r in turns_of(store, "user")] == ["what time is it"]
    row = final_runs_row(store, run_id)
    assert row["error"].startswith("lost_line:") and "two" in row["error"]
    [rec] = recovery(store, run_id)
    assert rec["retried"] is True and rec["outcome"] == "line"
    assert len(rec["causes"]) == 2


async def test_an_engine_that_did_not_answer_gets_the_line_without_a_retry(store, clock):
    down = TierUnavailable("tier a is not answering: ConnectError('refused')", tier="a")
    gateway = ScriptGateway([down, [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    assert len(gateway.requests) == 1, "retried an engine that is not there"
    assert said(sink, run_id) == LOST_LINE
    [rec] = recovery(store, run_id)
    assert rec["retried"] is False and rec["why_not"] == "engine_down"


async def test_a_failure_after_a_tool_ran_gets_the_line_and_the_tool_ran_once(store, clock):
    ran: list[dict] = []

    async def note_it(args, ctx):
        ran.append(args)
        return "noted"

    registry = ToolRegistry()
    registry.register_family("demo", [Tool(
        name="note_it", description="the note_it tool",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        executor=note_it, timeout_s=5.0, family="demo")])
    gateway = ScriptGateway([
        [ToolCallDelta(id="c1", name="note_it", arguments_json="{}")],
        boom(),
        [TextDelta(text=REPLY)],
    ])
    engine, sink = make_engine(store, gateway, clock, tools=registry)
    run_id = await one_turn(engine)

    assert len(ran) == 1, "the tool's side effect ran twice"
    assert len(gateway.requests) == 2, "a turn whose tool ran was retried"
    assert said(sink, run_id) == LOST_LINE
    [rec] = recovery(store, run_id)
    assert rec["retried"] is False and rec["why_not"] == "tool_ran"


async def test_a_failure_after_audio_began_adds_nothing(store, clock):
    head = "Well, the first part of it is this. "
    gateway = ScriptGateway([[TextDelta(text=head), boom()], [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    assert len(gateway.requests) == 1
    assert LOST_LINE not in said(sink, run_id)
    assert REPLY not in said(sink, run_id)
    assert terminal(sink, run_id)["state"] == RunState.ERROR.wire
    assert final_runs_row(store, run_id)["error"].startswith("EngineError")
    assert recovery(store, run_id) == []


async def test_a_stall_before_audio_gets_the_line_without_a_retry(store, clock):
    gateway = ScriptGateway([HANG])
    engine, sink = make_engine(store, gateway, clock)
    run_id, _ = await engine.submit(his())
    await until(lambda: len(gateway.requests) == 1, what="the request never went")
    clock.advance(engine.stall_timeout_s + 1.0)
    await engine.settle()

    assert len(gateway.requests) == 1
    assert said(sink, run_id) == LOST_LINE
    assert terminal(sink, run_id)["state"] == RunState.FINAL.wire
    [rec] = recovery(store, run_id)
    assert rec["why_not"] == "stall" and "stall-timeout" in rec["causes"][0]
    assert final_runs_row(store, run_id)["error"].startswith("lost_line:stall-timeout")


async def test_a_robot_turn_that_fails_is_not_retried(store, clock):
    gateway = ScriptGateway([boom(), [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine, Turn(text="Ryan is at the desk.", trigger="presence"))
    assert len(gateway.requests) == 1
    assert terminal(sink, run_id)["state"] == RunState.ERROR.wire
    assert said(sink, run_id) == ""


@pytest.mark.parametrize("how", ["barge", "new_speech"])
async def test_his_new_speech_during_the_retry_wins(store, clock, how):
    gateway = ScriptGateway([boom(), HANG, [TextDelta(text=REPLY)]])
    engine, sink = make_engine(store, gateway, clock)
    first, _ = await engine.submit(his("tell me a story", 0))
    await until(lambda: len(gateway.requests) == 2, what="the retry never went")
    if how == "barge":
        assert await engine.abort("reachy", first, reason="barge_in", origin="body",
                                  drop_queued=True)
        second, _ = await engine.submit(his("actually, what time is it", 1))
    else:
        clock.advance(1.0)
        second, _ = await engine.submit(his("actually, what time is it", 1))
    await engine.settle()

    assert terminal(sink, first)["state"] == RunState.ABORTED.wire
    assert all(LOST_LINE not in f["text"] for f in sink.of("assistant_delta"))
    assert terminal(sink, second)["state"] == RunState.FINAL.wire
    assert said(sink, second) == REPLY
    assert not any(r["text"] == LOST_LINE for r in turns_of(store, "assistant"))


# ------------------------------------------------- the voice side: it is spoken


async def _speak(observer, socket, sink: Sink, run_id: str) -> None:
    """Replay the engine's frames for `run_id` as the shell meets them: the
    first delta makes the shell open its driven `tts` (`attach_driven`)."""
    ends = socket.sends.count("audio.end") + socket.sends.count("audio.cancelled")
    attached = False
    for _, frame in sink.frames:
        if frame.get("run_id") != run_id:
            continue
        await observer.on_frame(frame)
        if frame["type"] == "assistant_delta" and not attached:
            await socket.attach_driven()
            attached = True
    assert attached, "the line never reached the socket"
    await until(lambda: socket.sends.count("audio.end") + socket.sends.count(
        "audio.cancelled") > ends or socket.sends.count("error") > 0,
        what="the line's audio never ended")
    await asyncio.sleep(0.01)


async def test_the_line_is_spoken_through_tts_onto_its_turn(store, clock, monkeypatch):
    bind_recorder(monkeypatch, store)
    gateway = ScriptGateway([boom(), boom()])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _speak(observer, socket, sink, run_id)
        assert any(LOST_LINE.startswith(text.strip()) or text.strip() in LOST_LINE
                   for text, _ in tts.requests), tts.requests
        assert socket.sends.count("audio.start") == 1
    [row] = [r for r in turns_of(store, "assistant") if r["run_id"] == run_id]
    assert row["text"] == LOST_LINE
    assert row["speech_outcome"] == "spoken"


async def test_with_tts_down_the_row_says_the_line_was_not_said(store, clock, monkeypatch):
    bind_recorder(monkeypatch, store)
    gateway = ScriptGateway([boom(), boom()])
    engine, sink = make_engine(store, gateway, clock)
    run_id = await one_turn(engine)

    tts = StubTtsEngine(delay_s=0.001, open_fail=RuntimeError("connection refused"))
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    async with shell_socket(observer, store, tts) as socket:
        await _speak(observer, socket, sink, run_id)
        assert socket.sends.count("audio.start") == 0
    [row] = [r for r in turns_of(store, "assistant") if r["run_id"] == run_id]
    assert row["text"] == LOST_LINE, "the line was not the run's reply"
    # The existing record of a reply TTS could not say, on the line's own run:
    # an outcome of no audio, and the `speech_dropped` row naming the cause.
    assert row["speech_outcome"] == "silent", row["speech_outcome"]
    dropped = [r for r in ledger(store, "speech_dropped") if r["run_id"] == run_id]
    assert [r["why"] for r in dropped] == ["tts_unavailable"]


async def test_423s_offline_line_adds_nothing_after_audio_began(store, monkeypatch):
    """BRIEF 423's line fired on any voice run ending `error` with the engine
    down, so a continuation whose connect was refused after his reply began
    was followed by "I'm offline for a few minutes." -- half a reply and then
    an apology. It now speaks only for a run none of whose text came."""
    from brain.gateway_voice.offline import OFFLINE, OFFLINE_LINE

    OFFLINE.reset()
    bind_recorder(monkeypatch, store)
    store.append("turns", {"session_id": "reachy", "role": "assistant",
                           "text": "rM", "run_id": "rM"}, writer="brain.turn")
    tts = StubTtsEngine(delay_s=0.001)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    down = "tier a is not answering: ConnectError('All connection attempts failed')"
    try:
        async with shell_socket(observer, store, tts) as socket:
            await observer.on_frame({"type": "user_message_ack", "run_id": "rM"})
            await observer.on_frame({"type": "user_message", "run_id": "rM",
                                     "text": "tell me a story", "via": "voice"})
            await observer.on_frame({"type": "assistant_delta", "run_id": "rM",
                                     "text": "Once there was a lighthouse. "})
            await socket.attach_driven()
            await observer.on_frame({"type": "run_state", "run_id": "rM",
                                     "state": "error", "reason": down})
            task = getattr(observer, "offline_task", None)
            if task is not None:
                await task
            await asyncio.sleep(0.05)
            assert not [t for t, _ in tts.requests if t == OFFLINE_LINE]
            assert OFFLINE.lines == 0
    finally:
        OFFLINE.reset()
