"""BRIEF 598: the hold is up from the moment a reply is coming.

596 made the inner life's daytime Tier B calls wait on the speech hold, but
that hold rises at a reply's FIRST TOKEN (and drops at its terminal when the
audio has not opened yet, to rise again at `audio.start`): 14 of the 21 slow
first bytes since 11-17 were presence greetings whose Tier B call began after
the greeting's run had started and before its first token.

The rule built: the REPLY HOLD (`SpeechHold.reply_coming`, beside the audio
hold, which is unchanged for every other reader) is raised when a reply is
certain -- the drive of a voice turn, a greeting or a bid -- and is lowered in
ONE place, `RunEngine._reply_coming`'s `finally`: at once for a run that
failed, was cancelled or has nothing to speak, else at that reply's last audio
(`speech_outcome.RECORDER.when_over`). Only 596's waiters wait on it
(`scheduler.hold.wait_to_start`); a voice turn's own calls never do.

Each test was seen RED on the pre-598 tree.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from brain.mind_loop import inner_life, speech_outcome
from brain.scheduler.hold import SpeechHold
from brain.tools import ToolRegistry
from brain.turn import ManualClock, Turn
from brain.turn.pacing import SpeechProgress
from brain.turn.states import PRESENCE_TRIGGER, SOCIAL_TRIGGER

from .test_481_awake_and_idle_the_robot_mulls import _RefusingEngine, _stepless_focus
from .test_596_the_voice_is_not_slowed_by_the_robots_own_thinking import (
    _HeldStepJobs,
    seeded_wall,
)
from .test_tool_loop import ScriptedGateway, call, make_engine, text, tool

SPIN = 50


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-598.db") as handle:
        yield handle


@pytest.fixture()
def recorder(monkeypatch):
    """A fresh, store-less outcome recorder: the one the engine reads."""
    fresh = speech_outcome.SpeechOutcomeRecorder()
    monkeypatch.setattr(speech_outcome, "RECORDER", fresh)
    return fresh


class _GatedGateway(ScriptedGateway):
    """A stream that does not yield its first token until `gate` is set: the
    second between a greeting's run start and its first token."""

    def __init__(self, script, gate: asyncio.Event, error: Exception | None = None):
        super().__init__(script)
        self.gate = gate
        self.fail = error

    async def _run(self, deltas):
        await self.gate.wait()
        if self.fail is not None:
            raise self.fail
        async for delta in super()._run(deltas):
            yield delta


async def _spin() -> None:
    for _ in range(SPIN):
        await asyncio.sleep(0)


def _observer(run_id: str) -> SimpleNamespace:
    return SimpleNamespace(run_id=run_id, progress=None)


# ------------- (1) a mull due before the greeting's first token waits it out


@pytest.mark.asyncio
async def test_a_mull_due_before_a_greetings_first_token_starts_after_its_last_audio(
        store, recorder):
    """The greeting's run has started; no token yet, so the audio hold is down.
    A mull falls due. It does not start then, nor in the gap between the
    greeting's terminal and its `audio.start` (the audio hold down again), nor
    while its audio plays: its goal step reaches Tier B only after the
    greeting's last audio. RED on the pre-598 tree: the step was asked at
    once, the hold being open until the first token."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    hold = SpeechHold(clock=lambda: wall)
    jobs = _HeldStepJobs(store, hold, wall)
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=_RefusingEngine(),
                           reflective=jobs, config=SimpleNamespace(session_id="bench-598"),
                           asleep=lambda: False, _hold=hold)
    faculty = inner_life.InnerLife(mind)
    gate = asyncio.Event()
    gateway = _GatedGateway([text("Hey Ryan, good to see you.")], gate)
    gateway.ambient_hold = hold
    progress = SpeechProgress()
    engine, _sink = make_engine(store, gateway, ManualClock(1_000.0),
                                speech_progress=lambda sid: progress if sid == "reachy" else None)

    run_id, _ = await engine.submit(Turn(text="Ryan is at the desk.", trigger=PRESENCE_TRIGGER))
    assert run_id
    await _spin()
    assert not hold.held(), "the audio hold is down before the first token (596's gap)"
    mull = asyncio.ensure_future(faculty.mull("act", now=wall, wants=[want]))
    await _spin()
    assert jobs.tried == [], "the mull started between the greeting's run start and its first token"

    # The first token takes the audio hold; the reply is emitted to the speaker.
    hold.hold(f"first token of {run_id}", run_id=run_id)
    progress.note_emitted("Hey Ryan, good to see you.")
    gate.set()
    await asyncio.wait_for(engine.settle(), 5.0)
    # The observer's terminal with no audio open yet: the audio hold drops.
    recorder.note_terminal(_observer(run_id), "final", run_id=run_id)
    hold.release("terminal final")
    await _spin()
    assert jobs.tried == [], "the mull started between the greeting's terminal and its audio"
    recorder.note_audio(_observer(run_id), True, "audio.start", run_id=run_id)
    hold.hold("audio.start", run_id=run_id)
    await _spin()
    assert jobs.tried == [], "the mull started while the greeting was spoken"
    # The last audio.
    hold.release("audio.end")
    recorder.note_audio(_observer(run_id), False, "audio.end", run_id=run_id)
    got = await asyncio.wait_for(mull, 5.0)
    assert jobs.tried == [False], jobs.tried
    assert got.get("goal_step", {}).get("outcome") == "ran", got
    assert not hold.deferring()


# ---------------------------------------- (2) a failed run leaves no hold


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["error", "abort"])
async def test_a_run_that_raises_the_hold_and_then_fails_leaves_no_hold(
        store, recorder, how):
    """A bid's run raises the reply hold at its start and then fails (the
    stream raises) or is cancelled (aborted before its first token). Either
    way the run's one exit lowers it: nothing is left up to starve the mull.
    RED on the pre-598 tree: there was no reply hold to raise."""
    gate = asyncio.Event()
    hold = SpeechHold(clock=lambda: 1_000.0)
    gateway = _GatedGateway([text("I was thinking about the decks.")], gate,
                            error=RuntimeError("tier a went away"))
    gateway.ambient_hold = hold
    progress = SpeechProgress()
    engine, _sink = make_engine(store, gateway, ManualClock(1_000.0),
                                speech_progress=lambda _sid: progress)
    run_id, _ = await engine.submit(Turn(text="(a bid)", trigger=SOCIAL_TRIGGER))
    assert run_id
    await _spin()
    assert hold.deferring() and run_id in hold.health()["reply_coming"], \
        "the bid's run start did not raise the reply hold"
    if how == "abort":
        assert await engine.abort("reachy", run_id, reason="preempt")
    else:
        gate.set()
    await asyncio.wait_for(engine.settle(), 5.0)
    assert hold.health()["reply_coming"] == [], "a failed run left its reply hold up"
    assert not hold.deferring()


# ------------- (3) a voice turn is not delayed by a bid's reply hold


@pytest.mark.asyncio
async def test_a_voice_turn_admitted_while_a_bids_hold_is_up_is_not_delayed(
        store, recorder):
    """A bid has spoken its text and its audio is still going out, so its
    reply hold is up. His voice turn is admitted then: its own camera call and
    its reply go through at once, under that hold, without waiting for the
    bid's last audio. RED on the pre-598 tree: there was no reply hold."""
    order: list[str] = []

    async def camera(_args, _ctx):
        order.append("his look")
        return {"ok": True, "description": "a desk"}

    hold = SpeechHold(clock=lambda: 1_000.0)
    gateway = ScriptedGateway([text("Fancy a look at the decks?"),
                               [call("camera"), *text("looking")], text("A desk.")])
    gateway.ambient_hold = hold
    progress = SpeechProgress()
    engine, sink = make_engine(store, gateway, ManualClock(1_000.0),
                               ToolRegistry([tool("camera", camera, read_only=True)]),
                               speech_progress=lambda _sid: progress)
    bid, _ = await engine.submit(Turn(text="(a bid)", trigger=SOCIAL_TRIGGER))
    progress.note_emitted("Fancy a look at the decks?")
    await asyncio.wait_for(engine.settle(), 5.0)
    assert bid in hold.health()["reply_coming"], "the bid's hold is not up to its last audio"
    his, _ = await engine.submit(Turn(text="what do you see?", via="voice", trigger="voice"))
    await asyncio.wait_for(engine.settle(), 5.0)
    assert order == ["his look"], "his turn's own call waited on the bid's hold"
    states = [f["state"] for f in sink.of("run_state") if f["run_id"] == his]
    assert states == ["final"], states
    assert bid in hold.health()["reply_coming"], "the bid's hold was not up throughout"
    # The bid's last audio lowers its hold; his reply's hold waits on his own.
    recorder.note_terminal(_observer(bid), "final", run_id=bid)
    recorder.note_audio(_observer(bid), False, "audio.end", run_id=bid)
    assert bid not in hold.health()["reply_coming"]


# --- (4) decision 215: a mull in flight is aborted, due again, and runs after


class _TierBCall:
    """A Tier B request out on the wire, as the gateway tracks it on its
    deferrable scope (`ModelGateway._register_ambient`): `abort` cancels the
    pending future, which is what closes the connection."""

    consumer = "mind.goal_step"

    def __init__(self) -> None:
        self.future: asyncio.Future = asyncio.get_running_loop().create_future()

    def abort(self, _reason: str) -> bool:
        if self.future.done():
            return False
        self.future.cancel()
        return True


class _InFlightStepJobs(_HeldStepJobs):
    """The step faculty whose first ask is a Tier B call left in flight until
    the test lets it answer; an aborted call comes back failed, as the
    reflective faculty's guard returns it."""

    def __init__(self, store, hold, now) -> None:
        super().__init__(store, hold, now)
        self.calls: list[_TierBCall] = []

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "") -> dict:
        from brain.gateway import deferrable

        call = _TierBCall()
        self.calls.append(call)
        scope = deferrable.current()
        if scope is not None:
            scope.track(call)
        try:
            if len(self.calls) == 1:
                await call.future
        except asyncio.CancelledError:
            return {"outcome": "failed", "advanced": False, "goal": goal_id,
                    "error": "AmbientAborted"}
        finally:
            if scope is not None:
                scope.untrack(call)
        return await super().run_goal_daily_step(goal_id, by=by)


@pytest.mark.asyncio
async def test_a_mull_in_flight_when_a_greeting_starts_is_aborted_due_again_and_reruns(
        store, recorder):
    """A mull's goal step is out on Tier B when a greeting's run starts. The
    reply becoming certain aborts that call; the mull writes no row and spends
    nothing (its want is still held), waits out the greeting, and after the
    greeting's last audio asks its step again, which runs, and only then
    spends the want. RED on the tree before decision 215: the call was left to
    finish and the mull ran on beside the greeting's first clause."""
    from .test_481_awake_and_idle_the_robot_mulls import _mull_rows

    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    held_before = inner_life.held_wants(store, wall)
    hold = SpeechHold(clock=lambda: wall)
    jobs = _InFlightStepJobs(store, hold, wall)
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=_RefusingEngine(),
                           reflective=jobs, config=SimpleNamespace(session_id="bench-598"),
                           asleep=lambda: False, _hold=hold)
    faculty = inner_life.InnerLife(mind)
    gate = asyncio.Event()
    gateway = _GatedGateway([text("Hey Ryan.")], gate)
    gateway.ambient_hold = hold
    from brain.gateway import deferrable

    gateway.abort_deferrable = lambda *, reason="": deferrable.abort(reason)
    progress = SpeechProgress()
    engine, _sink = make_engine(store, gateway, ManualClock(1_000.0),
                                speech_progress=lambda _sid: progress)

    mull = asyncio.ensure_future(faculty.mull("act", now=wall, wants=[want]))
    await _spin()
    #: BRIEF 917: the mull's two opening reads are awaited on a worker now;
    #: the step goes out once they land, which no count of loop turns can
    #: promise. Wait for the call itself (bounded: 2 s of 10 ms turns).
    for _ in range(200):
        if jobs.calls:
            break
        await asyncio.sleep(0.01)
    assert len(jobs.calls) == 1 and not jobs.calls[0].future.done(), "the step is not out"
    run_id, _ = await engine.submit(Turn(text="Ryan is at the desk.", trigger=PRESENCE_TRIGGER))
    await _spin()
    assert jobs.calls[0].future.cancelled(), "the call in flight was left to finish"
    assert not mull.done(), "the aborted mull ended instead of waiting to run again"
    assert _mull_rows(store) == [], "the aborted mull wrote its row"
    assert inner_life.held_wants(store, wall) == held_before, "the aborted mull spent its want"
    assert len(jobs.calls) == 1, "the mull ran again while the greeting was coming"

    progress.note_emitted("Hey Ryan.")
    gate.set()
    await asyncio.wait_for(engine.settle(), 5.0)
    assert len(jobs.calls) == 1, "the mull ran again before the greeting's last audio"
    recorder.note_terminal(_observer(run_id), "final", run_id=run_id)
    recorder.note_audio(_observer(run_id), True, "audio.start", run_id=run_id)
    recorder.note_audio(_observer(run_id), False, "audio.end", run_id=run_id)
    got = await asyncio.wait_for(mull, 5.0)
    assert len(jobs.calls) == 2 and jobs.asked == [goal["id"]], (jobs.calls, jobs.asked)
    assert got.get("goal_step", {}).get("outcome") == "ran", got
    (row,) = _mull_rows(store)
    assert row["ran"] is True, row
    assert sum(v for _k, v in inner_life.held_wants(store, wall)) == 0.0
