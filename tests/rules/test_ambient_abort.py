"""The yield rule's second half: a voice turn aborts the call already in flight.

Task 14 Part F.6. `tests/rules/test_yield.py` is the first half -- the hold
that stops an ambient call being *made* while the robot speaks -- and Part
F.3.7 measured what the missing half costs on the robot:

    | turn calls                                          | n  | TTFT p50 |
    |-----------------------------------------------------|----|----------|
    | with a priority-1 Tier A call in flight before token | 16 | 3,017 ms |
    | without                                              | 25 |   571 ms |

    "the valve is asked at the fire and before the call, never mid-call, so an
    ambient call that started while the room was quiet is still running when
    the next person speaks, and the turn waits behind it."

The planning session's ruling, 2026-09-07, verbatim: "a voice turn arriving
while a priority-1 Tier A call is in flight aborts that call (stream close,
vLLM stops on disconnect) instead of waiting behind it, and the job retries
after the reply".

The gateway's own half of this -- the registry, the cancellation, the ledger
row, tier B, priority 0 -- is in `tests/contract/test_model_gateway.py` against
a real HTTP stub. This file is the three consumers of it: the run engine that
calls the abort, the appraiser that is aborted and re-armed, and the history
summariser that is aborted and retried. Nothing here reaches a model.
"""

from __future__ import annotations

import asyncio
import json
import types

import httpx
import pytest
from brain.gateway import (
    AMBIENT_EXEMPT_TAG,
    EXEMPT_PAST_PREFILL,
    AmbientAborted,
    GatewayConfig,
    ModelGateway,
    TextDelta,
    TierConfig,
)
from brain.mind_loop.loop import APPRAISE_JOB, MindConfig, MindLoop
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.engine import USER_PRIORITY
from mind.common import iso

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0
SESSION = "reachy"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


class AbortingGateway:
    """A gateway that records `abort_ambient` and streams a scripted reply."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies) or ["the sky is blue"]
        self.requests: list[object] = []
        self.aborts: list[dict] = []
        self.in_flight = ["appraiser"]

    def abort_ambient(self, *, tier: str = "a", reason: str = "voice") -> list[str]:
        self.aborts.append({"tier": tier, "reason": reason})
        stopped, self.in_flight = self.in_flight, []
        return stopped

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


# ==========================================================================
# 1. the run engine: who aborts, and when
# ==========================================================================


async def test_a_voice_turn_aborts_the_in_flight_ambient_call(store):
    """`chat.send` is `USER_PRIORITY` (100). The abort happens at admission --
    before the run is started, and long before the first streamed token takes
    the speech hold -- because the point is that the turn does not queue."""
    gateway = AbortingGateway()
    engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
    try:
        run_id, admission = await engine.submit(
            Turn(text="hey reachy", trigger="voice"))
        assert admission is Admission.RUN_NOW and run_id
        assert gateway.aborts == [{"tier": "a", "reason": f"voice:{SESSION}"}]
        await engine.drain()
    finally:
        await engine.aclose()


async def test_the_abort_asks_only_for_the_turns_own_tier(store):
    """Tier B is exempt from the hold structurally; it is exempt here the same
    way -- the engine asks for the tier it is about to use."""
    gateway = AbortingGateway()
    engine = RunEngine(store=store, gateway=gateway, tier="a",
                       clock=ManualClock(1000.0))
    try:
        await engine.submit(Turn(text="hello", trigger="voice"))
        await engine.drain()
    finally:
        await engine.aclose()
    assert [a["tier"] for a in gateway.aborts] == ["a"]


async def test_a_priority_zero_turn_aborts_nothing(store):
    """6.1's admission priorities: proposal delivery is 15, presence 30,
    inner-voice proposal 40. None of them is a person speaking, and none of
    them gets to cancel the mind's own work."""
    gateway = AbortingGateway()
    engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
    try:
        # Every trigger 6.1 gives a priority below a person's: proposal
        # delivery 15, proactive and ritual 20, presence 30, the inner voice
        # and its proposal 40.
        for trigger in ("iv_proposal_deliver", "proactive", "ritual", "presence",
                        "inner_voice", "iv_proposal"):
            turn = Turn(text="from the mind", trigger=trigger)
            assert turn.priority < USER_PRIORITY
            await engine.submit(turn)
            await engine.drain()
        assert gateway.aborts == []
        await engine.submit(Turn(text="hey", trigger="voice"))
        await engine.drain()
        assert len(gateway.aborts) == 1, "and the voice turn still does"
    finally:
        await engine.aclose()


async def test_a_dropped_turn_aborts_nothing(store):
    """The gate runs first. A turn that is not admitted is not a turn."""
    class DropEverything:
        async def decide(self, turn):
            from brain.turn.gate import GateDecision

            return GateDecision.dropped("rest", "asleep")

    gateway = AbortingGateway()
    engine = RunEngine(store=store, gateway=gateway, gate=DropEverything(),
                       clock=ManualClock(1000.0))
    try:
        _run, admission = await engine.submit(
            Turn(text="hey reachy", trigger="voice"))
        assert admission is Admission.DROPPED
        assert gateway.aborts == []
    finally:
        await engine.aclose()


async def test_a_gateway_with_no_registry_costs_the_turn_nothing(store):
    """Every gateway built outside this brain, and every stub in a test: no
    `abort_ambient`, and the turn goes on exactly as it always has."""
    class Plain(AbortingGateway):
        abort_ambient = None

    gateway = Plain()
    engine = RunEngine(store=store, gateway=gateway, clock=ManualClock(1000.0))
    try:
        _run, admission = await engine.submit(
            Turn(text="hey reachy", trigger="voice"))
        assert admission is Admission.RUN_NOW
        await engine.drain()
    finally:
        await engine.aclose()


async def test_an_abort_that_raises_never_costs_the_turn(store):
    class Angry(AbortingGateway):
        def abort_ambient(self, *, tier="a", reason="voice"):
            raise RuntimeError("the registry is on fire")

    engine = RunEngine(store=store, gateway=Angry(), clock=ManualClock(1000.0))
    try:
        _run, admission = await engine.submit(
            Turn(text="hey reachy", trigger="voice"))
        assert admission is Admission.RUN_NOW
        await engine.drain()
    finally:
        await engine.aclose()


# ==========================================================================
# 2. the appraiser: aborted, counted, and re-armed at its cadence
# ==========================================================================


def room(store, *, people: int = 1, ts: float = NOW) -> None:
    """Somebody in the room, so the loop takes the present branch.
    `tests/rules/test_yield.py`'s own fixture, verbatim."""
    store.set("state", "room_now", {"json": {
        "ts": iso(ts), "camera_ok": True, "people": people, "unknowns": 0,
        "names": ["Ryan"],
    }}, writer="test")


class AbortedAppraiser:
    """`complete_json` that is aborted the first time and answers after."""

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(self, req):
        self.calls += 1
        if self.calls == 1:
            raise AmbientAborted(
                "tier a: appraiser is ambient (priority 1) and was "
                f"{AmbientAborted.REASON} (voice:reachy) after 0.412s",
                tier="a", priority=1, consumer="appraiser")
        return {"salience": 5, "drive": "curiosity", "impulse": "the light changed",
                "suggest": "note", "addressed": False}


def make_loop(store, gateway) -> MindLoop:
    loop = MindLoop(store=store, gateway=gateway,
                    config=MindConfig(enabled=True, prompts_root="prompts"),
                    clock=lambda: NOW)
    loop._prompt = "the appraiser prompt"
    return loop


async def test_an_aborted_appraisal_is_not_an_unreachable_appraiser(store):
    """`unreachable` writes a synthetic `hold` verdict and a `route` row --
    "DON'T go dark". An abort is not that: nothing failed, the tick simply did
    not happen, so no row is written and no failure counter moves."""
    room(store)
    gateway = AbortedAppraiser()
    loop = make_loop(store, gateway)

    result = await loop.tick_appraise()

    assert result == {"skipped": "aborted", "why": "aborted for a voice turn"}
    assert loop.counters.aborted_for_voice == 1
    assert loop.counters.unreachable == 0 and loop.counters.contract_failures == 0
    assert loop.counters.appraised == 0
    assert loop._hold.aborted == 1
    assert loop._hold.aborted_by == {APPRAISE_JOB + ":in-flight": 1}
    # Nothing about the aborted call reached the store.
    assert store.get("state", "mind.appraisal") is None
    health = loop.health()
    assert health["counters"]["aborted_for_voice"] == 1
    assert health["hold"]["aborted"] == 1


async def test_the_appraiser_re_arms_at_its_cadence_after_the_abort(store):
    """"the job retries after the reply". For a job that fires every ten
    seconds the retry IS the next fire: nothing is re-scheduled, nothing backs
    off, and the next tick appraises normally."""
    room(store)
    gateway = AbortedAppraiser()
    loop = make_loop(store, gateway)
    await loop.tick_appraise()

    # The next fire, with a brief that has moved on (the dedupe is by brief
    # key, and an aborted tick never wrote one).
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "what is on the sill", "run_id": "r1"},
                 writer="test")
    result = await loop.tick_appraise()

    assert gateway.calls == 2, "the same job, its next fire, its own call"
    assert result.get("skipped") is None and result.get("tier") != "hold"
    assert loop.counters.appraised == 1
    assert loop.counters.aborted_for_voice == 1, "and the abort is still counted once"


# ==========================================================================
# 3. the history summariser: aborted, deferred, retried after the reply
# ==========================================================================


class _SummaryStub:
    """The summariser's gateway. Task 18 Part E: the summary STREAMS.

    A non-streaming call has no observable moment at which its prefill is
    done -- the first byte of the response is the response -- so the backstop
    fold's "exempt once past its prefill" needs `stream_turn`, and the
    summariser moved to it. The warm turn arrives here too; the `consumer` tag
    is what tells the two apart.
    """

    def __init__(self, *, aborts: int = 1) -> None:
        self.completions: list = []
        self.aborts = aborts

    def stream_turn(self, req):
        if (req.tags or {}).get("consumer") != "history_summary":
            return self._warm()
        self.completions.append(req)
        return self._summary()

    async def _warm(self):
        from brain.gateway import UsageDelta

        yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)

    async def _summary(self):
        from brain.gateway import TextDelta, UsageDelta

        if self.aborts < 0 or len(self.completions) <= self.aborts:
            raise AmbientAborted(
                f"tier a: history_summary was {AmbientAborted.REASON} (voice:reachy)",
                tier="a", priority=1, consumer="history_summary")
        yield TextDelta(text="I asked them about gaits and they told me.")
        yield UsageDelta(prompt_tokens=900, cached_tokens=0, completion_tokens=42)


def _AlwaysAborts():  # noqa: N802 - kept as a name the tests below read as one
    """Every summary call is aborted by a voice turn."""
    return _SummaryStub(aborts=-1)


def _AbortThenAnswer():  # noqa: N802
    """Aborted once, then a summary."""
    return _SummaryStub(aborts=1)


async def test_an_aborted_summary_defers_and_retries_after_the_reply(store, monkeypatch):
    """It is a deferral, not a failure: the region is untouched, the backoff is
    untouched, and the retry is armed for a few seconds' time -- by which point
    the hold has normally released on the last audio chunk."""
    from tests.rules.test_history import _per_turn_brain, say

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    brain.gateway = _AbortThenAnswer()
    brain._history_loop = asyncio.get_running_loop()
    hold = SpeechHold()
    brain.scheduler = types.SimpleNamespace(speech_hold=hold)

    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)

    region = brain.assembler.histories[SESSION]
    assert len(brain.gateway.completions) == 1, "one call, and it was aborted"
    assert region.summary == "" and region.summaries == 0
    assert region.summary_deferred >= 1, "a deferral, like the hold's own"
    assert region.summary_failures == 0 and region.summary_backoff_s == 0.0
    assert brain.history_summary is None or brain.history_summary.get("ok") is not False
    # The region is served whole in the meantime: an abort costs a summary,
    # never a memory.
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert "question 1" in system and "question 3" in system
    assert brain._summary_retry is not None, "and it is coming back"

    # The reply ends. The retry sends, and this time it lands.
    hold.release("audio.end")
    region.summary_retry_at = 0.0
    brain._summary_retry.cancel()
    brain._summary_retry = None
    brain._arm_summary_retry(SESSION, 1.0)
    await asyncio.wait_for(brain._summary_retry, timeout=10)

    assert len(brain.gateway.completions) == 2
    assert region.summaries == 1 and region.summary
    assert region.summary_failures == 0, "an abort never counted as a failure"


async def test_the_aborted_summary_is_recorded_where_a_reader_looks(store, monkeypatch):
    """`aborted_for_voice` is one word across the ledger row (the gateway's,
    naming `AmbientAborted`), the result the caller gets, and the log line."""
    from tests.rules.test_history import _per_turn_brain, say

    brain = _per_turn_brain(store, monkeypatch, history_max_blocks=2)
    brain.gateway = _AlwaysAborts()
    for n in range(1, 4):
        say(store, SESSION, f"r{n}", f"question {n}", f"answer {n}")
        await brain.per_turn_seal(SESSION)
    region = brain.assembler.histories[SESSION]
    assert region.at_ceiling and brain.gateway.completions

    region.summary_retry_at = 0.0  # the deferral's five seconds, waited out
    result = await brain.summarise_history(SESSION)

    assert result["ran"] is True and result["ok"] is False
    assert result["deferred"] is True and result["aborted"] is True
    assert AmbientAborted.REASON in result["reason"]
    assert "error" not in result, "an abort is not an error"
    assert brain._summary_session is None, "and the in-flight latch is clear"


# ==========================================================================
# 4. the past-prefill exemption (task 18 Part E)
# ==========================================================================
#
# The task 14 ruling, recorded at `docs/rules/brain-core.md` section 8: the
# history fold waits for silence, "and at ceiling plus four blocks it runs
# exempt from the voice abort once past its prefill". The exemption is opt-in
# per call (`AMBIENT_EXEMPT_TAG`), and it is earned rather than granted: a
# call is out of the abort's reach only once the engine has actually produced
# a token, which is a thing only a STREAMING call can show. These run the real
# `ModelGateway` over an `httpx.MockTransport` whose stream is opened one
# chunk at a time, so "before its first token" and "after its first token" are
# two states the test can stand in.


def _sse(text: str) -> bytes:
    body = {"choices": [{"index": 0, "delta": {"content": text}}]}
    return ("data: " + json.dumps(body) + "\n\n").encode()


class _GatedStream(httpx.AsyncByteStream):
    """An SSE body that emits its first chunk, then its last, on request."""

    def __init__(self, first: asyncio.Event, done: asyncio.Event) -> None:
        self.first = first
        self.done = done

    async def __aiter__(self):
        await self.first.wait()
        yield _sse("I asked them about gaits")
        await self.done.wait()
        yield b"data: [DONE]\n\n"


def _mock_gateway(handler) -> ModelGateway:
    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="b"),
    )
    return ModelGateway(config, transport=httpx.MockTransport(handler))


def _summary_request(*, exempt: bool):
    from brain.gateway import TurnRequest

    tags = {"consumer": "history_summary", "session": SESSION}
    if exempt:
        tags[AMBIENT_EXEMPT_TAG] = EXEMPT_PAST_PREFILL
    return TurnRequest(tier="a", priority=1, deadline_s=30.0, thinking=False,
                       messages=[{"role": "user", "content": "recap this"}],
                       max_tokens=256, temperature=0.0, tags=tags)


async def _until(predicate, timeout: float = 5.0) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


async def test_an_exempt_call_is_still_abortable_before_its_first_token():
    """The exemption is for work already paid for. Nothing has been prefilled
    yet, so a voice turn takes the slot back exactly as it always did, and the
    summariser retries -- which is the branch the ruling leaves alone."""
    first, done = asyncio.Event(), asyncio.Event()

    def handler(_request):
        return httpx.Response(200, stream=_GatedStream(first, done),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    try:
        out: list = []

        async def drain() -> None:
            async for delta in gw.stream_turn(_summary_request(exempt=True)):
                out.append(delta)

        task = asyncio.create_task(drain())
        assert await _until(lambda: bool(gw.ambient_in_flight()))
        entry = gw.ambient_in_flight()[0]
        assert entry["exempt_requested"] is True
        assert entry["past_prefill"] is False and entry["exempt"] is False

        assert gw.abort_ambient(reason="voice:reachy") == ["history_summary"]
        with pytest.raises(AmbientAborted):
            await asyncio.wait_for(task, timeout=5)
        assert gw.ambient_aborts == {"history_summary": 1}
        assert gw.ambient_exempted == {}, "nothing was exempted; nothing was owed"
    finally:
        first.set()
        done.set()
        await gw.aclose()


async def test_an_exempt_call_past_its_first_token_survives_a_voice_turn():
    """The ruling's own sentence. The engine has produced a token, so the
    prefill is done and paid for; the turn's own prefill is served beside this
    call's decode, and the summary that could never land now lands."""
    first, done = asyncio.Event(), asyncio.Event()

    def handler(_request):
        return httpx.Response(200, stream=_GatedStream(first, done),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    try:
        out: list = []

        async def drain() -> None:
            async for delta in gw.stream_turn(_summary_request(exempt=True)):
                out.append(delta)

        task = asyncio.create_task(drain())
        assert await _until(lambda: bool(gw.ambient_in_flight()))
        first.set()
        assert await _until(lambda: any(getattr(d, "kind", "") == "text" for d in out))

        entry = gw.ambient_in_flight()[0]
        assert entry["past_prefill"] is True and entry["exempt"] is True
        # A person speaks. The gateway looks and leaves it alone.
        assert gw.abort_ambient(reason="voice:reachy") == []
        assert gw.ambient_exempted == {"history_summary": 1}
        assert gw.ambient_aborts == {}, "an exemption is not an abort"

        done.set()
        await asyncio.wait_for(task, timeout=5)
        assert [d.text for d in out if getattr(d, "kind", "") == "text"] == [
            "I asked them about gaits"], "and the call returned its summary"
    finally:
        first.set()
        done.set()
        await gw.aclose()


async def test_a_call_that_did_not_ask_is_aborted_past_its_first_token():
    """The control, and the reason the tag is per CALL and not per consumer:
    the same summariser below its backstop is aborted like anything else."""
    first, done = asyncio.Event(), asyncio.Event()

    def handler(_request):
        return httpx.Response(200, stream=_GatedStream(first, done),
                              headers={"content-type": "text/event-stream"})

    gw = _mock_gateway(handler)
    try:
        out: list = []

        async def drain() -> None:
            async for delta in gw.stream_turn(_summary_request(exempt=False)):
                out.append(delta)

        task = asyncio.create_task(drain())
        assert await _until(lambda: bool(gw.ambient_in_flight()))
        first.set()
        assert await _until(lambda: any(getattr(d, "kind", "") == "text" for d in out))
        entry = gw.ambient_in_flight()[0]
        assert entry["past_prefill"] is True, "past its prefill all the same"
        assert entry["exempt"] is False, "but it never asked to be exempt"

        assert gw.abort_ambient(reason="voice:reachy") == ["history_summary"]
        with pytest.raises(AmbientAborted):
            await asyncio.wait_for(task, timeout=5)
        assert gw.ambient_exempted == {}
    finally:
        first.set()
        done.set()
        await gw.aclose()


async def test_a_non_streaming_call_can_never_earn_the_exemption():
    """Why the summariser moved to `stream_turn`. On a `complete` the first
    byte of the response IS the response, so there is no moment at which the
    gateway can honestly say the prefill is done -- and a call that cannot
    show its prefill is done is aborted, tag or no tag."""
    from brain.gateway import CompletionRequest

    started = asyncio.Event()

    async def handler(_request):
        started.set()
        await asyncio.sleep(30)  # a call that never comes back on its own
        return httpx.Response(200, json={})

    gw = _mock_gateway(handler)
    try:
        req = CompletionRequest(
            tier="a", priority=1, deadline_s=30.0, thinking=False,
            messages=[{"role": "user", "content": "recap this"}], max_tokens=256,
            temperature=0.0,
            tags={"consumer": "history_summary", AMBIENT_EXEMPT_TAG: EXEMPT_PAST_PREFILL})
        task = asyncio.create_task(gw.complete(req))
        assert await _until(started.is_set)
        entry = gw.ambient_in_flight()[0]
        assert entry["exempt_requested"] is True
        assert entry["past_prefill"] is False, "and it never will be"

        assert gw.abort_ambient(reason="voice:reachy") == ["history_summary"]
        with pytest.raises(AmbientAborted):
            await asyncio.wait_for(task, timeout=5)
    finally:
        await gw.aclose()


# ==========================================================================
# 5. deferred ambient work, and what a voice turn does to it
#    (task 18, the planning session's ruling of 2026-09-07)
# ==========================================================================
#
# The abort stops a call that is already out. The ruling added a third state
# between "held" and "in flight": work the hold DEFERRED, which has spent
# nothing and has nothing to cancel. A voice turn drops it, through the same
# `abort_ambient` the admission path already calls, because the turn's own
# prefill does what the deferred warm was going to do.


def _deferring_gateway():
    return _mock_gateway(lambda _r: httpx.Response(200, json={}))


async def test_a_voice_turn_drops_deferred_work_with_the_calls_it_aborts():
    gw = _deferring_gateway()
    dropped: list[str] = []
    gw.defer_ambient("warm:reachy", lambda reason: dropped.append(reason),
                     tier="a", consumer="warm")
    assert gw.deferred_ambient() == ["warm:reachy"]

    # `RunEngine._abort_ambient_for`, verbatim: no in-flight call to stop.
    assert gw.abort_ambient(tier="a", reason="voice:reachy") == []
    assert dropped == ["voice:reachy"]
    assert gw.deferred_ambient() == []
    assert gw.ambient_dropped == {"warm": 1}
    await gw.aclose()


async def test_a_turn_on_the_other_tier_leaves_the_deferral_alone():
    """`abort_ambient` is asked for the turn's own tier, and a deferral is
    keyed by the tier it is waiting to call."""
    gw = _deferring_gateway()
    gw.defer_ambient("warm:reachy", lambda reason: None, tier="a", consumer="warm")
    assert gw.abort_ambient(tier="b", reason="voice") == []
    assert gw.deferred_ambient() == ["warm:reachy"]
    assert gw.ambient_dropped == {}
    await gw.aclose()


async def test_one_deferral_per_key_however_often_it_is_deferred():
    """"One pending warm per session, latest wins": ten seals under one reply
    owe one warm, so ten deferrals are one entry and one drop."""
    gw = _deferring_gateway()
    drops: list[str] = []
    for _ in range(10):
        gw.defer_ambient("warm:reachy", lambda reason: drops.append(reason),
                         tier="a", consumer="warm")
    assert gw.deferred_ambient() == ["warm:reachy"]
    gw.abort_ambient(tier="a", reason="voice")
    assert drops == ["voice"]
    await gw.aclose()


async def test_a_drop_that_raises_never_costs_the_admission():
    """The drop runs on the turn's admission path, where nothing may throw."""
    gw = _deferring_gateway()

    def angry(reason):
        raise RuntimeError("no")

    gw.defer_ambient("warm:reachy", angry, tier="a", consumer="warm")
    assert gw.abort_ambient(tier="a", reason="voice") == []
    assert gw.deferred_ambient() == [], "and it is still gone"
    await gw.aclose()


async def test_work_that_ran_undefers_itself():
    gw = _deferring_gateway()
    gw.defer_ambient("warm:reachy", lambda reason: None, tier="a", consumer="warm")
    gw.undefer_ambient("warm:reachy")
    gw.undefer_ambient("warm:reachy")  # idempotent
    assert gw.deferred_ambient() == []
    assert gw.abort_ambient(tier="a", reason="voice") == []
    assert gw.ambient_dropped == {}
    await gw.aclose()
