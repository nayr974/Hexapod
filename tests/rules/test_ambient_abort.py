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
import types

import pytest
from brain.gateway import AmbientAborted, TextDelta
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


class _AlwaysAborts:
    """Every summary call is aborted by a voice turn."""

    def __init__(self) -> None:
        self.completions: list = []

    async def complete(self, req):
        self.completions.append(req)
        raise AmbientAborted(
            f"tier a: history_summary was {AmbientAborted.REASON} (voice:reachy)",
            tier="a", priority=1, consumer="history_summary")


class _AbortThenAnswer:
    """The summariser's gateway: aborted once, then a summary."""

    def __init__(self) -> None:
        self.completions: list = []

    async def complete(self, req):
        from brain.gateway import Completion, Usage

        self.completions.append(req)
        if len(self.completions) == 1:
            raise AmbientAborted(
                f"tier a: history_summary was {AmbientAborted.REASON} (voice:reachy)",
                tier="a", priority=1, consumer="history_summary")
        return Completion(text="I asked them about gaits and they told me.",
                          usage=Usage(prompt_tokens=900, cached_tokens=0,
                                      completion_tokens=42),
                          finish_reason="stop")

    async def stream_turn(self, req):  # pragma: no cover - never used here
        raise AssertionError("the summariser does not stream")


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
