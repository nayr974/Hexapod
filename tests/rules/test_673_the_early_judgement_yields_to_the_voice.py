"""Brief 673: the early judgement yields to the voice.

When clause 0's voice request is about to leave and the turn's 645 judgement
has not answered, the judgement is aborted and re-issued ONCE when the voice's
first byte has arrived; one that answered before the cut is untouched; a
re-issued judgement's lookups follow 645's rules (its web result folds as
before); his onset cancels it. Any other Tier B call in flight at that instant
yields the same way (`ModelGateway.yield_to_voice`), except the turn's path.

No sleep, no date literal, no model: the gateway, the judgement and the voice
engine are doubles ordered by events; the hub is a fresh `TierBYield`.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from brain.gateway import AmbientHeld, JsonRequest, ModelGateway, TextDelta, UsageDelta
from brain.gateway.types import GatewayConfig, TierConfig
from brain.gateway_voice import tier_b_yield
from brain.gateway_voice.tier_b_yield import TierBYield

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    FORECAST,
    Gateway,
    engine_for,
    his_turn,
    judgement_done,
    store,  # noqa: F401 - the fixture
    tool_messages,
    web_search_tool,
)

pytestmark = pytest.mark.asyncio

PCM = b"\x01\x00" * 8
WEB_QUERY = "ridge weather tomorrow"


class Judge:
    """The judgement's `complete_json`: call 1 is held until released (or
    cancelled); later calls answer at once."""

    def __init__(self, web: str = "", *, hold_first: bool = True) -> None:
        self.web = web
        self.hold_first = hold_first
        self.calls = 0
        self.asked = asyncio.Event()
        self.aborted = asyncio.Event()
        self.reissued = asyncio.Event()
        self.release = asyncio.Event()
        self.second_hold: asyncio.Event | None = None

    async def __call__(self, req):
        self.calls += 1
        n = self.calls
        if n == 1:
            self.asked.set()
            if self.hold_first:
                try:
                    await self.release.wait()
                except asyncio.CancelledError:
                    self.aborted.set()
                    raise
        else:
            self.reissued.set()
            if self.second_hold is not None:
                await self.second_hold.wait()
        return {"web_query": self.web, "memory_query": ""}


class Voice:
    """Clause 0's engine stream: records what the judgement had seen at the
    instant it was asked, then waits for `byte` before its first PCM."""

    def __init__(self, judge: Judge) -> None:
        self.judge = judge
        self.byte = asyncio.Event()
        self.asked = asyncio.Event()
        self.aborted_before_request: bool | None = None
        self.calls_at_request: int | None = None

    async def stream(self):
        self.aborted_before_request = self.judge.aborted.is_set()
        self.calls_at_request = self.judge.calls
        self.asked.set()
        await self.byte.wait()
        yield PCM
        yield PCM


async def drain(stream) -> None:
    async for _ in stream:
        pass


async def judgements_out(engine) -> None:
    """Every judgement still out, the ones whose run has written its row
    included (645's `judgement_done` reads only the runs still recorded)."""
    await asyncio.gather(*list(engine.late_context._judging), return_exceptions=True)


def wired(engine) -> TierBYield:
    hub = TierBYield()
    hub.listen(engine.late_context.yield_to_voice)
    return hub


# ======================================================================
# 1. a running judgement is aborted before the request, re-issued at first byte
# ======================================================================


async def test_a_running_judgement_is_aborted_before_the_voice_request_and_reissued_at_first_byte(
        store):  # noqa: F811
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)

    voice = Voice(judge)
    speaking = asyncio.ensure_future(drain(hub.around(voice.stream(), run_id="r")))
    await asyncio.wait_for(voice.asked.wait(), 5)
    #: Aborted BEFORE the voice's request left, and not yet asked again.
    assert voice.aborted_before_request is True
    assert voice.calls_at_request == 1
    for _ in range(20):
        await asyncio.sleep(0)
    assert judge.calls == 1, "re-issued before the voice's first byte"

    voice.byte.set()
    await asyncio.wait_for(judge.reissued.wait(), 5)
    await speaking
    await judgements_out(engine)
    assert judge.calls == 2, "re-issued exactly once"
    counts = hub.counts
    assert (counts["yielded"], counts["reissued"]) == (1, 1)
    #: The reply ("Hm.") ended before the re-issued answer: too late for it.
    assert (counts["in_time"], counts["too_late"]) == (0, 1)
    assert counts["by_consumer"]["late_context"] == {"yielded": 1, "reissued": 1,
                                                                "held": 0}
    late = engine.late_context
    assert (late.counters["yielded"], late.counters["reissued"],
            late.counters["too_late"]) == (1, 1, 1)


async def test_a_reissued_judgement_is_never_yielded_twice(store):  # noqa: F811
    """ONCE: a second clause 0 (a presynthesis its socket cut differently)
    does not abort the judgement that was already re-issued."""
    judge = Judge()
    judge.second_hold = asyncio.Event()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    first = Voice(judge)
    first.byte.set()
    await drain(hub.around(first.stream()))
    await asyncio.wait_for(judge.reissued.wait(), 5)
    second = Voice(judge)
    second.byte.set()
    await drain(hub.around(second.stream()))
    judge.second_hold.set()
    await judgements_out(engine)
    assert judge.calls == 2
    assert hub.counts["yielded"] == 1


# ======================================================================
# 2. an answered one is not re-issued
# ======================================================================


async def test_an_answered_judgement_is_not_reissued(store):  # noqa: F811
    """BRIEF 958 (4): THE LOAD CASE, HELD ON PURPOSE. The judgement reads its
    lines on a worker thread (`asyncio.to_thread`), so under a loaded shard it
    answers AFTER the reply's run has written its row and left `_runs`.
    645's `judgement_done` waits only on the runs still recorded, so it
    returned at once and the voice yielded a judgement still out (red under
    the full suite, green alone). Here the judgement is held until the turn
    has settled, then released, and the wait is on every judgement out."""
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    judge.release.set()
    await judgements_out(engine)
    voice = Voice(judge)
    voice.byte.set()
    await drain(hub.around(voice.stream()))
    assert voice.aborted_before_request is False
    assert judge.calls == 1
    assert (hub.counts["yielded"], hub.counts["reissued"]) == (0, 0)
    assert hub.counts["windows"] == 1


# ======================================================================
# 3. a re-issued judgement's web result folds as before
# ======================================================================


async def test_a_reissued_judgements_web_result_folds_as_before(store):  # noqa: F811
    judge = Judge(web=WEB_QUERY)
    calls: list = []
    holder: dict = {}

    async def first():
        engine = holder["engine"]
        yield TextDelta(text="The trail is steep near the top")
        #: Clause 0 leaves while the judgement is still out.
        await asyncio.wait_for(judge.asked.wait(), 5)
        voice = Voice(judge)
        speaking = asyncio.ensure_future(drain(holder["hub"].around(voice.stream())))
        await asyncio.wait_for(voice.asked.wait(), 5)
        assert voice.aborted_before_request is True
        voice.byte.set()
        await speaking
        await judgement_done(engine)
        (lookup,) = engine.late_context.holding.every()
        await asyncio.gather(lookup.task, return_exceptions=True)
        yield TextDelta(text=" and the view is wide. It goes on and on. ")
        yield TextDelta(text="Nobody hears this sentence. ")
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    second = [TextDelta(text="The trail is steep near the top and the view is wide. "),
              TextDelta(text="Rain is forecast from noon, so start early.")]
    gateway = Gateway([first, second], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool(calls)])
    holder["engine"] = engine
    holder["hub"] = wired(engine)
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    assert judge.calls == 2
    assert calls == [WEB_QUERY]
    assert len(gateway.requests) == 2, "the fold is one more request, a tool lap's"
    (result,) = tool_messages(gateway.requests[1])
    assert FORECAST in result["content"]
    (lookup,) = engine.late_context.holding.every()
    assert lookup.state == "folded"
    hub = holder["hub"]
    assert (hub.counts["reissued"], hub.counts["in_time"], hub.counts["too_late"]) == (1, 1, 0)
    row = engine.late_context.counters
    assert row["in_time"] == 1


# ======================================================================
# 4. his onset cancels it
# ======================================================================


async def test_his_onset_cancels_a_yielded_judgement_and_it_is_never_reissued(
        store):  # noqa: F811
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    voice = Voice(judge)
    speaking = asyncio.ensure_future(drain(hub.around(voice.stream())))
    await asyncio.wait_for(voice.asked.wait(), 5)
    (task,) = engine.late_context._judging
    #: Waiting for the voice's first byte: his onset reaches it there.
    assert engine.late_context.on_onset() == 1
    await asyncio.gather(task, return_exceptions=True)
    assert task.cancelled()
    voice.byte.set()
    await speaking
    for _ in range(20):
        await asyncio.sleep(0)
    assert judge.calls == 1
    assert hub.counts["reissued"] == 0


async def test_his_onset_cancels_a_reissued_judgement(store):  # noqa: F811
    judge = Judge()
    judge.second_hold = asyncio.Event()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    voice = Voice(judge)
    voice.byte.set()
    await drain(hub.around(voice.stream()))
    await asyncio.wait_for(judge.reissued.wait(), 5)
    (task,) = engine.late_context._judging
    assert engine.late_context.on_onset() == 1
    await asyncio.gather(task, return_exceptions=True)
    assert task.cancelled()
    assert engine.late_context.holding.every() == []


# ======================================================================
# the switch, and the gateway's half: every other Tier B call
# ======================================================================


async def test_the_switch_off_leaves_the_judgement_running(store, monkeypatch):  # noqa: F811
    monkeypatch.setenv(tier_b_yield.YIELD_ENV, "0")
    judge = Judge()
    gateway = Gateway([[TextDelta(text="Hm.")]], judge=judge)
    engine, _sink = engine_for(store, gateway, [web_search_tool([])])
    hub = wired(engine)
    await his_turn(engine, "What do you make of the news today, anything?")
    await asyncio.wait_for(judge.asked.wait(), 5)
    voice = Voice(judge)
    voice.byte.set()
    await drain(hub.around(voice.stream()))
    assert voice.aborted_before_request is False
    judge.release.set()
    await judgement_done(engine)
    assert judge.calls == 1


class _Engine:
    """Tier B over `httpx.MockTransport`: each request is held on its own
    event; a cancelled one is recorded."""

    def __init__(self) -> None:
        self.seen: list[str] = []
        self.cancelled: list[str] = []
        self.gates: list[asyncio.Event] = []
        self.arrived = asyncio.Event()

    async def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        name = body["messages"][0]["content"]
        self.seen.append(name)
        gate = asyncio.Event()
        self.gates.append(gate)
        self.arrived.set()
        try:
            await gate.wait()
        except asyncio.CancelledError:
            self.cancelled.append(name)
            raise
        content = json.dumps({"ok": True})
        return httpx.Response(200, json={
            "id": "chatcmpl-673", "choices": [{"message": {"content": content},
                                               "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 3}})


def _gateway(engine: _Engine) -> ModelGateway:
    tier = TierConfig(base_url="http://tier.test/v1", served_model_name="m")
    return ModelGateway(GatewayConfig(a=tier, b=tier),
                        transport=httpx.MockTransport(engine.handler))


def _req(name: str, *, priority: int = 1, tags: dict | None = None) -> JsonRequest:
    return JsonRequest(tier="b", priority=priority, deadline_s=30.0,
                       messages=[{"role": "user", "content": name}],
                       schema={"type": "object"}, schema_name="t", max_tokens=8,
                       tags={"consumer": name, **(tags or {})})


async def _until(predicate) -> None:
    for _ in range(2000):
        if predicate():
            return
        await asyncio.sleep(0)
    raise AssertionError("not reached")


async def test_another_tier_b_call_in_flight_yields_and_goes_again_at_first_byte():
    engine = _Engine()
    async with _gateway(engine) as gw:
        hub = TierBYield()
        hub.listen(gw.yield_to_voice)
        call = asyncio.ensure_future(gw.complete_json(_req("exchange_appraisal")))
        await _until(lambda: engine.seen)
        byte = asyncio.Event()

        async def stream():
            yield b""
            await byte.wait()
            yield PCM

        speaking = asyncio.ensure_future(drain(hub.around(stream())))
        await _until(lambda: engine.cancelled)
        assert engine.cancelled == ["exchange_appraisal"]
        for _ in range(50):
            await asyncio.sleep(0)
        assert engine.seen == ["exchange_appraisal"], "re-sent before the first byte"
        byte.set()
        await speaking
        await _until(lambda: len(engine.seen) == 2)
        engine.gates[-1].set()
        assert await call == {"ok": True}
    assert hub.counts["by_consumer"]["exchange_appraisal"] == {"yielded": 1, "reissued": 1,
                                                                "held": 0}


async def test_the_turn_path_and_priority_zero_tier_b_calls_do_not_yield():
    engine = _Engine()
    async with _gateway(engine) as gw:
        hub = TierBYield()
        hub.listen(gw.yield_to_voice)
        floor = asyncio.ensure_future(gw.complete_json(
            _req("floor", tags={"kind": "floor-classify"})))
        camera = asyncio.ensure_future(gw.complete_json(_req("camera", priority=0)))
        await _until(lambda: len(engine.seen) == 2)

        async def stream():
            yield PCM

        await drain(hub.around(stream()))
        for _ in range(50):
            await asyncio.sleep(0)
        assert engine.cancelled == []
        for gate in engine.gates:
            gate.set()
        await asyncio.gather(floor, camera)
    assert hub.counts["yielded"] == 0


class _Hold:
    """6.1's audio hold, up once the robot speaks."""

    reason = "the robot is speaking"

    def __init__(self) -> None:
        self.up = False

    def held(self) -> bool:
        return self.up

    def note_held(self, name: str) -> None:
        pass


async def test_a_yielded_ambient_call_due_while_the_robot_speaks_meets_the_audio_hold():
    """Past the first byte the robot may be speaking; 6.1 still governs, the
    call is not made, and its owner asks again after the reply."""
    engine = _Engine()
    async with _gateway(engine) as gw:
        hold = _Hold()
        gw.ambient_hold = hold
        hub = TierBYield()
        hub.listen(gw.yield_to_voice)
        call = asyncio.ensure_future(gw.complete_json(_req("curiosity_answer")))
        await _until(lambda: engine.seen)

        async def stream():
            hold.up = True
            yield PCM

        await drain(hub.around(stream()))
        with pytest.raises(AmbientHeld):
            await call
    assert engine.seen == ["curiosity_answer"]
    assert hub.counts["by_consumer"]["curiosity_answer"] == {"yielded": 1, "reissued": 0,
                                                             "held": 1}


# ======================================================================
# 675b part 4: the exchange's consumers start at the reply's last chunk
# ======================================================================


class _Consumers:
    """The exchange_done chain's hooks, recorded in order."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def afterthought(self, **ex) -> None:
        self.calls.append(("afterthought", ex["run_id"]))

    def appraisal(self, **ex) -> None:
        self.calls.append(("appraisal", ex["run_id"]))


def _exchange(run_id: str) -> dict:
    return {"heard": "How is the ridge?", "said": "Steep. Wide.", "who": "Ryan",
            "run_id": run_id, "session_id": "reachy", "final": True}


async def test_with_no_speaking_socket_the_consumers_start_at_text_final():
    hub = TierBYield()
    seen = _Consumers()
    done = tier_b_yield.exchange_chain(
        [seen.afterthought, seen.appraisal], afterthought=seen.afterthought,
        speaking=lambda sid: False, hub=hub)
    done(**_exchange("rN"))
    assert seen.calls == [("afterthought", "rN"), ("appraisal", "rN")]
    assert hub.counts["after_voice"]["text_final"] == 1


async def test_his_onset_before_the_last_chunk_drops_the_afterthought_only():
    hub = TierBYield()
    seen = _Consumers()
    done = tier_b_yield.exchange_chain(
        [seen.afterthought, seen.appraisal], afterthought=seen.afterthought,
        speaking=lambda sid: True, hub=hub)
    done(**_exchange("rO"))
    assert seen.calls == []
    hub.on_onset()
    assert seen.calls == [("appraisal", "rO")]
    hub.voice_done("rO")
    assert seen.calls == [("appraisal", "rO")], "started twice"


class _GatedTts:
    """A voice engine whose every clause waits on its own event; records
    which clauses are synthesising."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.gates: list[asyncio.Event] = []
        self.in_flight = 0
        self.arrived = asyncio.Event()

    sample_rate = 24000

    async def health(self):
        return {"status": "ok"}

    async def aclose(self) -> None:
        pass

    async def stream(self, text, instruct=None):
        self.requests.append(text)
        gate = asyncio.Event()
        self.gates.append(gate)
        self.in_flight += 1
        self.arrived.set()
        try:
            await gate.wait()
            yield PCM * 40
            yield PCM * 40
        finally:
            self.in_flight -= 1


async def test_the_afterthought_is_not_requested_while_any_clause_synthesises_and_is_at_the_last_chunk(  # noqa: E501
        tmp_path, monkeypatch):
    from brain.gateway_voice import StubSttEngine, VoiceConfig
    from brain.gateway_voice.driven import RunObserver
    from brain.gateway_voice.floor import FLOOR
    from brain.gateway_voice.session import VoiceSession
    from brain.turn import SpeechProgress

    FLOOR.clear()
    hub = TierBYield()
    monkeypatch.setattr("brain.gateway_voice.session.TIER_B_YIELD", hub)
    tts = _GatedTts()
    seen = _Consumers()
    started_while: list[int] = []
    sent: list[str] = []
    ended_before: list[bool] = []

    def afterthought(**ex) -> None:
        started_while.append(tts.in_flight)
        ended_before.append("audio.end" in sent)
        seen.afterthought(**ex)

    done = tier_b_yield.exchange_chain([afterthought], afterthought=afterthought,
                                       speaking=lambda sid: True, hub=hub)
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()

    async def sends(frame) -> None:
        sent.append(str(frame.get("type")))

    async def pcm(_data) -> None:
        pass

    session = VoiceSession(send_json=sends, send_bytes=pcm, config=VoiceConfig(),
                           stt_engine=StubSttEngine(), tts_engine=tts, observers=None)
    session._observer = observer
    try:
        reply = ("The trail is steep near the top, and the view is wide from there. "
                 "It goes on for miles past the ridge. Bring water for the climb.")
        await observer.on_frame({"type": "user_message_ack", "run_id": "rV"})
        await observer.on_frame({"type": "assistant_delta", "run_id": "rV", "text": reply})
        await session.attach_driven()
        #: The text is final: the engine hands the exchange on now.
        done(**_exchange("rV"))
        await observer.on_frame({"type": "run_state", "run_id": "rV", "state": "final"})
        released = 0
        for _ in range(20):
            await _until(lambda n=released: len(tts.gates) > n or not session._speech_pending())
            if len(tts.gates) == released:
                break
            assert seen.calls == [], "requested while a clause was still to synthesise"
            tts.gates[released].set()
            released += 1
        await _until(lambda: seen.calls)
        assert released >= 2, "the reply was one clause; the test needs several"
        assert seen.calls == [("afterthought", "rV")]
        assert started_while == [0]
        #: At the last chunk received, not at the reply's `audio.end` after it.
        assert ended_before == [False]
        assert hub.counts["after_voice"]["last_chunk"] == 1
    finally:
        await session.aclose()
        FLOOR.clear()


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
