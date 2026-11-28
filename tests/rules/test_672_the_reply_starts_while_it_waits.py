"""Brief 672: the reply starts being written while it waits to be sure he has
finished.

At his pause the turn is assembled and sent to Tier A on the words so far,
marked speculative; at the commit the running request becomes the turn's
request when the final is the same text, and is aborted otherwise.

1. a pause then a commit on the same text adopts the running request, and its
   first delta precedes the commit's own submit;
2. a changed final aborts it, and the reply is byte-identical to the path with
   no speculation at all;
3. more speech aborts it (the gateway's pause watch, then the engine);
4. a refused turn leaves no row, no history and no frame from the speculation;
5. a tool call inside a speculative request is not run until adoption;
plus the live mode's request 1 (`first_clause_hold`) is the one adopted, and
the switch's name and default.

Real `Store` on tmp_path; the gateway is a double that stamps each request.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.gateway_voice import speculate as speculate_mod
from brain.gateway_voice.config import VoiceConfig
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import RunEngine, Turn
from brain.turn import speculation as spec_mod
from brain.turn.clock import LoopClock
from brain.turn.gate import DropEveryTurn
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress

from tests.rules.test_tool_loop import Sink

pytestmark = pytest.mark.asyncio

SESSION = "bench-672-test"
WORDS = "What is the tallest mountain in Canada?"
MORE = "What is the tallest mountain in Canada and how high is it?"
REPLY = "Mount Logan, at about 5,959 metres."
#: Time to first token of the double, so a head start is measurable.
TTFT_S = 0.05


class Gateway:
    """`stream_turn` stamps when each request left and when its first delta
    came; a request whose stream is closed early is counted."""

    def __init__(self, passes: list[list[Any]] | None = None, *, ttft_s: float = TTFT_S,
                 tail_s: float = 0.0):
        self.passes = passes or [[TextDelta(text=REPLY)]]
        self.ttft_s = ttft_s
        #: The decode after the last delta: a request still running when the
        #: commit comes, so an abort can be seen.
        self.tail_s = tail_s
        self.requests: list[Any] = []
        self.sent_at: list[float] = []
        self.first_at: list[float | None] = []
        self.closed_early = 0

    def stream_turn(self, req):
        self.requests.append(req)
        index = len(self.requests) - 1
        self.sent_at.append(time.monotonic())
        self.first_at.append(None)
        deltas = self.passes[min(index, len(self.passes) - 1)]
        return self._run(index, deltas)

    async def _run(self, index, deltas):
        finished = False
        try:
            await asyncio.sleep(self.ttft_s)
            for delta in deltas:
                if self.first_at[index] is None:
                    self.first_at[index] = time.monotonic()
                yield delta
            if self.tail_s and index == 0:
                await asyncio.sleep(self.tail_s)
            yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)
            finished = True
        finally:
            if not finished:
                self.closed_early += 1

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-672.db") as handle:
        yield handle


def engine_for(store, gateway, **kwargs):
    sink = Sink()
    kwargs.setdefault("tools", ToolRegistry([]))
    engine = RunEngine(store=store, gateway=gateway, broadcast=sink, clock=LoopClock(),
                       merge_window_s=0.0, **kwargs)
    return engine, sink


def his(words: str) -> Turn:
    return Turn(text=words, session_id=SESSION, trigger="voice", via="voice")


async def sent(engine, session: str = SESSION, timeout_s: float = 2.0):
    """Wait until the session's speculation has its request out and its first
    delta in (the buffer is not empty)."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        spec = engine._speculations.get(session)
        if spec is not None and spec.items:
            return spec
        await asyncio.sleep(0.005)
    raise AssertionError("the speculation never got its first delta")


def ledger(store, event: str) -> list[dict]:
    out = []
    for row in store.query("ledger", where={"source": "gateway"}, order="id asc"):
        body = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
        if body.get("event") == event:
            out.append(body)
    return out


def deltas_of(sink) -> str:
    return "".join(f["text"] for f in sink.of("assistant_delta"))


# ----------------------------------------------- 1. the same text is adopted


async def test_a_pause_then_a_commit_on_the_same_text_adopts_the_running_request(store):
    gateway = Gateway()
    engine, sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    #: The commit comes a while after the pause, as the half-second does.
    await asyncio.sleep(0.15)
    commit_at = time.monotonic()
    await engine.submit(his(WORDS))
    await engine.settle()
    #: One request in all: the speculative one became the turn's.
    assert len(gateway.requests) == 1, len(gateway.requests)
    assert deltas_of(sink) == REPLY
    assert [f["state"] for f in sink.of("run_state")] == ["final"]
    #: Its first delta came before the commit even submitted.
    assert gateway.first_at[0] is not None and gateway.first_at[0] < commit_at
    assert spec.adopted_by is not None and spec.first_delta_at < spec.adopted_at
    (row,) = ledger(store, "commit_to_submit")
    assert row["speculation"]["outcome"] == "adopted", row
    assert row["speculation"]["saved_ms"] >= int(TTFT_S * 1000) - 5, row
    health = engine.speculation_health()
    assert health["started"] == 1 and health["adopted"] == 1, health
    assert sum(health["aborted"].values()) == 0, health
    #: The gateway's row for the call is his run's, not the speculation's.
    assert gateway.requests[0].tags["consumer"] == "turn"
    assert gateway.requests[0].tags["run_id"] == row["run_id"]
    #: Nothing of it was written before the commit: one user row, one reply.
    roles = [r["role"] for r in store.query("turns", where={"session_id": SESSION})]
    assert roles == ["user", "assistant"]


async def test_the_live_modes_request_1_is_the_one_adopted(store):
    """`first_clause_hold` (the live `BRAIN_DECODE_PACING`), and BRIEF 680's
    one request: the speculation IS the reply, read to its end -- its
    `max_tokens` is the run's own (`_request1_tokens`), so the wire bodies
    still match and it is adopted."""
    opening = "Mount Logan is the tallest, at about 5,959 metres, and it is in the Yukon. "
    gateway = Gateway([[TextDelta(text=opening + "Quite a climb.")]])
    progress = SpeechProgress()
    engine, sink = engine_for(
        store, gateway, pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0),
        speech_progress=lambda sid: progress)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert len(gateway.requests) == 1, len(gateway.requests)
    assert gateway.requests[0].max_tokens == engine.max_tokens
    assert engine.speculation_stats.adopted == 1
    assert deltas_of(sink) == opening + "Quite a climb."


async def test_with_one_request_off_request_1_is_adopted_and_request_2_continues_it(store):
    """`BRAIN_FIRST_CLAUSE_ONE_REQUEST=0`: request 1 is the speculation, cut
    at its first clause; request 2 continues it."""
    opening = "Mount Logan is the tallest, at about 5,959 metres, and it is in the Yukon. "
    gateway = Gateway([[TextDelta(text=opening)], [TextDelta(text="Quite a climb.")]])
    progress = SpeechProgress()
    engine, sink = engine_for(
        store, gateway, pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0,
                                            one_request=False),
        speech_progress=lambda sid: progress)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert len(gateway.requests) == 2, len(gateway.requests)
    assert gateway.requests[1].continue_final_message is True
    #: Request 2 carries request 1's prefix: the adopted base.
    assert list(gateway.requests[1].messages)[:-1] == list(gateway.requests[0].messages)
    assert engine.speculation_stats.adopted == 1


# ------------------------------------------- 2. a changed final is aborted


async def test_a_changed_final_aborts_it_and_the_reply_is_the_unspeculated_one(store, tmp_path):
    gateway = Gateway([[TextDelta(text="Only the pause's reply.")],
                       [TextDelta(text=REPLY)]], tail_s=1.0)
    engine, sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    await engine.submit(his(MORE))
    await engine.settle()
    assert spec.ended == spec_mod.CAUSE_CHANGED
    assert engine.speculation_stats.aborted[spec_mod.CAUSE_CHANGED] == 1
    assert gateway.closed_early == 1, "the speculative request was not aborted"

    #: The control: the same final with no speculation, on its own store.
    with Store.open(tmp_path / "control.db") as control_store:
        control = Gateway([[TextDelta(text=REPLY)]])
        engine2, sink2 = engine_for(control_store, control)
        await engine2.submit(his(MORE))
        await engine2.settle()
    assert deltas_of(sink) == deltas_of(sink2) == REPLY
    assert list(gateway.requests[1].messages) == list(control.requests[0].messages)
    assert [f["type"] for _, f in sink.frames] == [f["type"] for _, f in sink2.frames]


async def test_the_gateways_final_aborts_a_speculation_on_other_words(store):
    """Before the Pi's round trip: `speculation_final` with the name fix-up."""
    gateway = Gateway()
    engine, _sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    engine.speculation_final(SESSION, WORDS)
    assert engine.speculating(SESSION) is not None, "the same words are kept"
    engine.speculation_final(SESSION, MORE)
    assert engine.speculating(SESSION) is None
    assert engine.speculation_stats.aborted[spec_mod.CAUSE_CHANGED] == 1


# ------------------------------------------------------ 3. more speech


class FakeEngine:
    def __init__(self) -> None:
        self.started: list[Turn] = []
        self.abandoned: list[tuple[str, str]] = []

    async def speculate(self, turn):
        self.started.append(turn)
        return True

    def abandon_speculation(self, session_id, cause):
        self.abandoned.append((session_id, cause))
        return True

    def speculation_final(self, session_id, text):
        pass


def voice_session(engine, **config):
    from brain.gateway_voice.session import VoiceSession

    async def _json(frame):
        pass

    async def _bytes(data):
        pass

    return VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(**config),
                        stt_engine=None, tts_engine=None,
                        engine=engine, session_id=SESSION)


async def test_more_speech_after_the_pause_aborts_it():
    fake = FakeEngine()
    session = voice_session(fake)
    ep = session.endpointer
    ep._speech_start_at = 0.0
    ep.latest_text = WORDS
    windows = round(speculate_mod.PAUSE_S / speculate_mod.WINDOW_S)
    for _ in range(5):
        session._note_vad_frame(0.0, 0.9, 0.1)
    for _ in range(windows):
        session._note_vad_frame(0.0, 0.01, 0.0)
    for _ in range(10):
        await asyncio.sleep(0)
    assert [t.text for t in fake.started] == [WORDS]
    assert fake.started[0].session_id == SESSION
    #: He goes on: 0.1 s voiced is the VAD's own onset run.
    for _ in range(4):
        session._note_vad_frame(0.0, 0.9, 0.1)
    assert fake.abandoned == [(SESSION, spec_mod.CAUSE_MORE_SPEECH)]


async def test_the_engine_aborts_on_more_speech(store):
    gateway = Gateway()
    engine, sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    assert engine.abandon_speculation(SESSION, spec_mod.CAUSE_MORE_SPEECH)
    await engine.settle()
    assert spec.ended == spec_mod.CAUSE_MORE_SPEECH and spec.task.done()
    assert engine.speculation_stats.aborted[spec_mod.CAUSE_MORE_SPEECH] == 1
    assert sink.frames == []


async def test_with_the_switch_off_no_pause_is_acted_on():
    fake = FakeEngine()
    session = voice_session(fake, speculate=False)
    ep = session.endpointer
    ep._speech_start_at = 0.0
    ep.latest_text = WORDS
    for _ in range(12):
        session._note_vad_frame(0.0, 0.01, 0.0)
    await asyncio.sleep(0)
    assert fake.started == []


async def test_the_switch_is_named_and_lands_on():
    assert VoiceConfig().speculate is True
    assert VoiceConfig.from_env({}).speculate is True
    assert VoiceConfig.from_env({"BRAIN_VOICE_SPECULATE": "0"}).speculate is False
    assert VoiceConfig.from_env({}).speculate_pause_s == speculate_mod.PAUSE_S
    #: The pause comes before the commit's silence, always.
    assert speculate_mod.PAUSE_S < VoiceConfig().min_silence_s


# ---------------------------------------------- 4. a refused turn leaves nothing


async def test_a_refused_turn_leaves_no_row_no_history_and_no_frame(store):
    gateway = Gateway()
    engine, sink = engine_for(store, gateway, gate=DropEveryTurn())
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert spec.ended == spec_mod.CAUSE_REFUSED and spec.task.done()
    assert engine.speculation_stats.aborted[spec_mod.CAUSE_REFUSED] == 1
    #: The drop's own null-run ack, and nothing from the speculation.
    assert [f["type"] for _, f in sink.frames] == ["user_message_ack"]
    assert sink.frames[0][1]["run_id"] is None
    assert store.query("turns") == []
    assert store.query("runs") == []
    assert ledger(store, "turn_request") == []
    assert ledger(store, "commit_to_submit") == []


# ------------------------------------- 5. no tool runs before the adoption


async def test_a_tool_call_inside_a_speculative_request_runs_only_on_adoption(store):
    ran: list[str] = []

    async def look(args, ctx):
        ran.append("look")
        return "the light is on"

    registry = ToolRegistry([Tool(
        name="look", description="look", executor=look, timeout_s=5.0, family="demo",
        parameters={"type": "object", "properties": {}, "additionalProperties": False})])
    gateway = Gateway([[ToolCallDelta(id="c1", name="look", arguments_json="{}")],
                       [TextDelta(text="It is on.")]])
    engine, sink = engine_for(store, gateway, tools=registry)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    #: The speculative stream has ended, its call in the buffer, and nothing
    #: has run it.
    for _ in range(50):
        if spec.done:
            break
        await asyncio.sleep(0.01)
    assert spec.done and any(isinstance(d, ToolCallDelta) for d in spec.items)
    assert ran == [] and sink.of("tool_call") == []
    await engine.submit(his(WORDS))
    await engine.settle()
    assert ran == ["look"]
    assert engine.speculation_stats.adopted == 1
    assert deltas_of(sink).endswith("It is on.")


async def test_another_sessions_voice_turn_makes_it_yield(store):
    gateway = Gateway()
    engine, _sink = engine_for(store, gateway)
    assert await engine.speculate(his(WORDS))
    spec = await sent(engine)
    await engine.submit(Turn(text="Hello there.", session_id="bench-672-other",
                             trigger="voice", via="voice"))
    await engine.settle()
    assert spec.ended == spec_mod.CAUSE_YIELDED


# ------------------- his own admission spares his own speculation (bench 672)


async def test_his_admission_spares_his_own_speculation_at_an_ambient_priority():
    """The live bench ran at priority 2 (ambient), and his own turn's admission
    (`_abort_ambient_for`) aborted the very request it then adopted: the
    adopted stream raised, 534 retried, and the reply came ~1 s LATER than
    with no speculation. The voice abort now spares `(speculative, session)`;
    every other ambient call is still stopped."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig, TurnRequest

    offline = "http://127.0.0.1:1/v1"
    gw = ModelGateway(GatewayConfig(
        a=TierConfig(base_url=offline, served_model_name="tier-a"),
        b=TierConfig(base_url=offline, served_model_name="tier-b")))
    try:
        def req(consumer, session):
            return TurnRequest(tier="a", priority=2, deadline_s=None,
                               messages=[{"role": "user", "content": "x"}],
                               tags={"consumer": consumer, "session": session})

        mine = gw._register_ambient("stream_turn", req(spec_mod.CONSUMER, SESSION))
        other = gw._register_ambient("stream_turn", req(spec_mod.CONSUMER, "bench-672-other"))
        summary = gw._register_ambient("stream_turn", req("history_summary", SESSION))
        stopped = gw.abort_ambient(tier="a", reason="voice", spare=(spec_mod.CONSUMER, SESSION))
        assert mine[1].aborted_by is None
        assert other[1].aborted_by and summary[1].aborted_by
        assert sorted(stopped) == sorted([spec_mod.CONSUMER, "history_summary"])
    finally:
        await gw.aclose()

