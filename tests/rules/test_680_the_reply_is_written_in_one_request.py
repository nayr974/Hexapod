"""Brief 680: the reply is written in one request.

679's read on 18 traces: request 2's lead (clause 0's cut to its first delta)
is median 731 ms, the largest single term in the hand-over. Live
`first_clause_hold` aborted request 1 at the first clause and sent a
continuation. Now request 1 is NOT aborted: it reads on, and the cutter cuts
every clause from the one stream. No continuation request, no second
first-token wait.

What still takes a second request keeps one: 645's fold (it stops the stream
and writes the rest again with the result) and a tool lap. A barge-in still
records exactly the words spoken. `BRAIN_FIRST_CLAUSE_ONE_REQUEST`, ON
(decision 220); off is today's two requests.

These engines take the LIVE pacing defaults (`PacingConfig(mode=...)` with
nothing switched), so they describe the robot as it runs.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context.emotion_tags import spoken_len
from brain.context.history import said_line
from brain.gateway import TextDelta
from brain.mind_loop.speech_outcome import SPOKEN_CHARS_KEY, SpeechOutcomeRecorder
from brain.store import Store
from brain.turn import ManualClock, PacingConfig, RunEngine, Turn
from brain.turn.pacing import (
    HOLD_RELEASE_AT_CUT,
    SpeechProgress,
    SpeechProgressRegistry,
    cut_at_sentence_end,
)

from tests.rules import test_645_a_lookup_starts_early_and_folds_into_the_reply as t645
from tests.rules.test_675_a_short_opener_does_not_starve import VoiceDouble, _stamp, _turn_id
from tests.rules.test_decode_pacing import BurstGateway, Sink, _pacing_rows, abort_point
from tests.rules.test_tool_loop import (
    ScriptedGateway,
    call,
    echo_registry,
    make_engine,
    run_turn,
    text,
    tool_loop_rows,
)

asyncio_test = pytest.mark.asyncio

#: A 49-character clause 0, then a second sentence.
REPLY = ("Sure, I can absolutely take care of all of that, and here is the rest of it. "
         "That is the second sentence, and it goes on for a while.")
CLAUSE = "Sure, I can absolutely take care of all of that,"
ABORTED = abort_point(REPLY)
REST = REPLY[len(ABORTED):]
WAIT_S = 5.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def live(**overrides) -> PacingConfig:
    """The live mode with the live defaults (675b's every clause, 680's one
    request) unless a test names an override."""
    return PacingConfig(mode="first_clause_hold", burst_tokens=40, hold_max_s=4.0, **overrides)


def voiced_engine(store, gateway, clock, pacing: PacingConfig, **kwargs):
    progress = SpeechProgress()
    voice = VoiceDouble(progress)
    sink = Sink()
    registry = SpeechProgressRegistry()
    registry.attach(kwargs.pop("session", "reachy"), progress)

    def broadcast(session_id: str, frame: dict) -> None:
        sink(session_id, frame)
        if frame.get("type") == "assistant_delta":
            voice.hear(frame["text"])

    engine = RunEngine(merge_window_s=0.0, store=store, gateway=gateway, broadcast=broadcast,
                       clock=clock, speech_progress=registry.get, pacing=pacing,
                       max_tokens=200, **kwargs)
    return engine, sink, voice


async def settled(engine) -> None:
    """`drain`, bounded: a run waiting on a second request the script does not
    have fails here instead of hanging the suite."""
    await asyncio.wait_for(engine.drain(), WAIT_S)


def reply_of(sink) -> str:
    return "".join(f["text"] for f in sink.of("assistant_delta"))


# --------------------------------------------------------------------------
# (3) the switch
# --------------------------------------------------------------------------


def test_the_switch_is_on_and_read_from_the_environment(monkeypatch) -> None:
    assert PacingConfig(mode="first_clause_hold").one_request is True, "decision 220: ON"
    assert PacingConfig(mode="first_clause_hold").one_request_reply is True
    assert PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold"}).one_request
    off = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold",
                                 "BRAIN_FIRST_CLAUSE_ONE_REQUEST": "0"})
    assert off.one_request is False and off.one_request_reply is False
    #: The running child's own environment, which is what `from_env()` reads
    #: (and what `tools/restart_ordered.py --switch` reads back).
    monkeypatch.setenv("BRAIN_DECODE_PACING", "first_clause_hold")
    monkeypatch.setenv("BRAIN_FIRST_CLAUSE_ONE_REQUEST", "off")
    assert PacingConfig.from_env().one_request is False
    assert not PacingConfig(mode="paced").one_request_reply, "hold mode only"


# --------------------------------------------------------------------------
# (1) a plain reply is one request
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_plain_reply_is_one_request(store, clock):
    gateway = BurstGateway([(REPLY, 30)], prompt=1000)
    engine, sink, voice = voiced_engine(store, gateway, clock, live())
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settled(engine)

    assert gateway.opened == 1, "no continuation request"
    assert gateway.completed == [True], "request 1 read to its end, never aborted"
    assert gateway.prefixes() == [None]
    assert gateway.requests[0].max_tokens == 200, "the whole reply budget, not 40"
    assert reply_of(sink) == REPLY
    assert voice.requested[0] == CLAUSE, "clause 0 cut from the one stream"
    assert "That is the second sentence," in "".join(voice.requested[1:]) or (
        voice.cutter.buffer.strip())
    row = _pacing_rows(store)[-1]
    assert row["requests"] == 1 and row["one_request"] is True
    assert row["hold_release"] == "one_request" and row["hold_s"] == 0.0
    assert row["abort_used"] is False
    assert row["head_end"] is False, "clause 0 had already gone out at its boundary"
    assert row["first_clause_spoken_chars"] == spoken_len(CLAUSE, head=True)
    assert row["first_clause_cut_ms"] is not None
    assert row["continuation_sent_ms"] is None and row["continuation_prompt_tokens"] is None
    #: The usage block arrives now: the counts are real, not an abort's NULL.
    assert row["prompt_tokens"] == 1000 and row["completion_tokens"] == 30
    assert row["request1_max_tokens"] == 200


@asyncio_test
async def test_the_first_clause_is_the_same_words_with_and_without(store, clock, tmp_path):
    """The same model text through both arms: clause 0 is the same clause,
    handed to the voice at the same point, and the reply the same text."""
    gateway = BurstGateway([(REPLY, 30)], prompt=1000)
    engine, sink, voice = voiced_engine(store, gateway, clock, live())
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settled(engine)

    with Store.open(tmp_path / "off.db") as other:
        gateway_off = BurstGateway([(REPLY, 40), (REST, 30)], prompt=1000)
        engine_off, sink_off, voice_off = voiced_engine(other, gateway_off, clock,
                                                        live(one_request=False))
        await engine_off.submit(Turn(text="hello", client_msg_id="m1"))
        await settled(engine_off)
        assert gateway_off.opened == 2
        assert voice.requested[0] == voice_off.requested[0] == CLAUSE
        assert reply_of(sink) == reply_of(sink_off) == REPLY
        assert voice.requested == voice_off.requested


# --------------------------------------------------------------------------
# the switch off restores today's two requests
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_switch_off_restores_todays_two_requests(store, clock):
    pacing = PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold",
                                    "BRAIN_FIRST_CLAUSE_ONE_REQUEST": "0"})
    assert pacing.one_request is False
    gateway = BurstGateway([(REPLY, 40), (REST, 30)], prompt=1000)
    engine, sink, _voice = voiced_engine(store, gateway, clock, pacing)
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await settled(engine)
    assert gateway.opened == 2
    assert gateway.prefixes() == [None, ABORTED]
    assert gateway.completed[0] is False, "request 1 aborted at the cut"
    assert gateway.requests[0].max_tokens == 40
    row = _pacing_rows(store)[-1]
    assert row["requests"] == 2 and row["one_request"] is False
    assert row["hold_release"] == HOLD_RELEASE_AT_CUT and row["abort_used"] is True
    assert reply_of(sink) == REPLY


# --------------------------------------------------------------------------
# (2) a barge-in records exactly the words spoken
# --------------------------------------------------------------------------


class ParkedOne(BurstGateway):
    """Request 1 writes clause 0 and part of the next sentence, then parks:
    the one stream is still running when he talks over clause 0."""

    def __init__(self, written: str) -> None:
        super().__init__([(written, 60), (None, 0)], prompt=1000)

    async def _run(self, index):
        self.opened += 1
        try:
            if index > 0:
                await asyncio.Event().wait()
            text_, _ = self.bursts[0]
            for start in range(0, len(text_), self.chunk):
                piece = text_[start:start + self.chunk]
                self.sent[0] += piece
                yield TextDelta(text=piece)
            await asyncio.Event().wait()
        finally:
            self.closed += 1


@asyncio_test
async def test_a_barge_in_records_exactly_the_spoken_words(store, clock):
    """Now that the stream does not stop at the cut, the run has written well
    past what the voice played. The turns row keeps what was written; the
    `cut` mark counts what the voice played (`SpeechProgress.note_spoken`),
    and the line his next turn sees is clause 0 and nothing more."""
    written = ABORTED + REST[:30]
    gateway = ParkedOne(written)
    engine, _sink, voice = voiced_engine(store, gateway, clock, live())
    recorder = SpeechOutcomeRecorder(store)
    run_id, _ = await engine.submit(Turn(text="hello", client_msg_id="m1"))
    for _ in range(200):
        await asyncio.sleep(0)
        if gateway.sent[0] == written:
            break
    assert gateway.opened == 1, "one stream, still running"
    assert voice.requested[:1] == [CLAUSE]

    observer = type("Observer", (), {"progress": voice.progress, "run_id": run_id})()
    voice.audio()
    recorder.note_audio(observer, True, "audio.start", run_id=run_id)
    voice.spoken(CLAUSE)
    assert voice.progress.emitted_chars > voice.progress.spoken_chars
    recorder.note_audio(observer, False, "barge_in", run_id=run_id, spoken_ms=2400)
    assert await engine.abort("reachy", run_id, reason="barge_in", drop_queued=True)
    await settled(engine)
    recorder.apply_pending(run_id, _turn_id(store, run_id), store=store)

    assert gateway.closed == 1 and gateway.opened == 1, "the barge closed the one stream"
    row = store.query("turns", where={"run_id": run_id, "role": "assistant"})[-1]
    assert row["text"] == written, "the turn keeps what was written"
    assert row["speech_outcome"] == "cut"
    stamp = _stamp(store, run_id)
    assert stamp[SPOKEN_CHARS_KEY] == spoken_len(CLAUSE)
    assert said_line(row, stamp[SPOKEN_CHARS_KEY]) == CLAUSE, "exactly the words spoken"


# --------------------------------------------------------------------------
# what still takes a second request: a tool lap, the fold
# --------------------------------------------------------------------------


@asyncio_test
async def test_a_tool_lap_still_continues(store, clock):
    """A tool call after the opening clause: today the abort at the clause
    lost it and request 2 asked again. In one request the call arrives at the
    stream's end, runs, and the next lap is the continuous request."""
    progress = SpeechProgress()
    opening = "Sure, I can absolutely take care of all of that, and here is the rest of it. "
    gateway = ScriptedGateway([
        [*text(opening, "one moment."), call("look", "{}", "c1")],
        text(" The kitchen light is on."),
    ])
    engine, sink = make_engine(store, gateway, clock, echo_registry(), pacing=live(),
                               speech_progress=lambda sid: progress)
    await asyncio.wait_for(run_turn(engine), WAIT_S)
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    assert len(gateway.requests) == 2, "the reply's one request, then the tool lap"
    first, lap = gateway.requests
    assert first.continue_final_message is False and first.max_tokens == engine.max_tokens
    assert lap.continue_final_message is False
    messages = list(lap.messages)
    assert messages[-2]["role"] == "assistant" and messages[-2]["tool_calls"]
    assert messages[-1]["role"] == "tool"
    (loop_row,) = tool_loop_rows(store)
    assert loop_row["iterations"] == 1 and loop_row["calls"] == 1
    said = "".join(f["text"] for f in sink.of("assistant_delta"))
    assert said.startswith(opening + "one moment.") and said.endswith("light is on.")


def fold_after_the_cut(store):
    """645's fold, landing AFTER clause 0's cut: the one stream is watched, the
    result lands mid-reply, the stream ends at the next sentence end and the
    rest is written again with the result."""
    go = asyncio.Event()
    calls: list = []
    holder: dict = {}

    async def first():
        engine = holder["engine"]
        yield TextDelta(text="The trail is steep near the top, and the view is wide. ")
        go.set()
        (lookup,) = engine.late_context.holding.every()
        await asyncio.gather(lookup.task, return_exceptions=True)
        yield TextDelta(text="It goes on and on for miles. ")
        yield TextDelta(text="Nobody hears this sentence. ")

    second = [TextDelta(text="Rain is forecast from noon, so start early.")]
    gateway = t645.Gateway([first, second], judge=t645.judged(web="ridge weather tomorrow"))
    engine, sink = t645.engine_for(store, gateway, [t645.web_search_tool(calls, gate=go)])
    progress = SpeechProgress()
    engine.pacing = live()
    engine.speech_progress = lambda sid: progress
    holder["engine"] = engine
    engine.history_gate = lambda sid: t645.judgement_done(engine)
    return engine, sink, gateway, calls


@asyncio_test
async def test_the_fold_still_stops_and_rewrites(tmp_path):
    with Store.open(tmp_path / "fold.db") as store:
        engine, sink, gateway, calls = fold_after_the_cut(store)
        await asyncio.wait_for(
            t645.his_turn(engine, "How is the ridge trail for tomorrow's hike?"), WAIT_S)
        assert calls == ["ridge weather tomorrow"]
        assert len(gateway.requests) == 2, "the reply's request, then the fold's lap"
        assert gateway.requests[0].continue_final_message is False
        said = t645.spoken(sink)
        assert "It goes on and on for miles." in said, "the sentence in progress finished"
        assert "Nobody hears" not in said, "the stream stopped at the boundary"
        fold = gateway.requests[1]
        assert fold.continue_final_message is False
        (result,) = t645.tool_messages(fold)
        assert t645.FORECAST in result["content"]
        assert [c["function"]["name"] for c in t645.early_calls(fold)] == [t645.EARLY]
        assert said.endswith("Rain is forecast from noon, so start early.")
        (row,) = [r["text"] for r in store.query("turns", where={"role": "assistant"})]
        assert row == said


# --------------------------------------------------------------------------
# the greeting's bound, in the one stream
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_greeting_bound_cuts_the_one_stream_at_a_sentence_end(store, clock):
    """`_continuation_bound` bounded request 2; there is no request 2 now, so
    the bound is sized at clause 0's cut and cuts the same stream."""
    opening = "Hi Ryan, welcome back to the workshop again this evening, my friend. "
    sentence = "This is another long sentence that keeps the greeting going for a while. "
    reply = opening + sentence * 6
    gateway = BurstGateway([(reply, 150)], prompt=1000)
    engine, sink, _voice = voiced_engine(store, gateway, clock, live())
    await engine.submit(Turn(text="Ryan just arrived.", client_msg_id="m1", trigger="presence",
                             system_context="Greet him briefly."))
    await settled(engine)
    assert gateway.opened == 1
    row = _pacing_rows(store)[-1]
    bound = row["continuation_bound_chars"]
    assert bound is not None and row["continuation_bound_hit"] is True
    said = reply_of(sink)
    assert spoken_len(said, head=True) >= bound
    assert spoken_len(said, head=True) < bound + len(sentence)
    assert cut_at_sentence_end(said + "x")[1] == "x", "cut on a sentence end"
    assert gateway.completed == [False], "the stream was hung up on"
