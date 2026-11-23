"""BRIEF 596: the voice is not slowed by the robot's own thinking.

The read (gx10-1, store `mode=ro`, 2026-11-22T23:34Z, every `tts_trace` on
`reachy` since 11-17): clause 0's TTS first byte was a median 582.3 ms over
the 336 replies no Tier B call overlapped and 1596.8 ms over the 38 one did;
every one of the 21 first bytes over 1.5 s was an overlap case. The inner
life's daytime calls on gx10-2's Tier B (the mull's goal step and goal
proposal, its eyes, the pass's own camera looks) share that GPU with the TTS.

The rule built: such a call does not START while a reply is being spoken or a
voice turn is in flight. It waits on the one hold (`SpeechHold`, by
`scheduler.hold.until_released`), with no timer, counter or cap of its own,
and a held call's want is not spent by the wait. A call already out is left
to finish (nothing here cancels paid work).

Each test was seen RED on the pre-596 tree: the mull ran into the hold at
once (its step came back `held`, a `ran: false` row was written) and the
inner-life pass's camera look went to Tier B in the middle of his turn.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from brain.mind_loop import inner_life
from brain.scheduler.hold import SpeechHold
from brain.tools import ToolRegistry
from brain.turn import Turn
from brain.turn.states import INNER_LIFE_TRIGGER
from mind.common import epoch

from mind import goals

from .test_481_awake_and_idle_the_robot_mulls import (
    FIRST_STEP,
    _mull_rows,
    _RefusingEngine,
    _stepless_focus,
)
from .test_tool_loop import ScriptedGateway, call, make_engine, text, tool

SPIN = 50


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-596.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": "social", "json": {"event": "bench.596.seed"}},
                 writer="test.596")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


class _HeldStepJobs:
    """The step faculty as `ReflectiveJobs` behaves: a call asked while the
    hold is shut does not reach Tier B and comes back `held`, naming its
    holder (`reflective._reading_step`); asked with it open, it runs and
    writes the step through `goals`' own recorder."""

    def __init__(self, store, hold: SpeechHold, now: float) -> None:
        self.store = store
        self.hold = hold
        self.now = now
        #: Steps that reached Tier B, by goal.
        self.asked: list[str] = []
        #: Every ask, with whether the hold was shut when it came.
        self.tried: list[bool] = []

    def goal_step_due(self, now):
        return True, "", 0.0

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "") -> dict:
        shut = self.hold.held()
        self.tried.append(shut)
        if shut:
            return {"outcome": "held", "advanced": False, "goal": goal_id,
                    "held_by": self.hold.holder()}
        self.asked.append(goal_id)
        got = goals.record_first_step(self.store, goal_id, FIRST_STEP,
                                      now=self.now, by=by, thought="the decks")
        return {"outcome": "ran", **got}


def _faculty(store, wall: float, jobs, hold: SpeechHold):
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=_RefusingEngine(),
                           reflective=jobs, config=SimpleNamespace(session_id="bench-596"),
                           asleep=lambda: False, _hold=hold)
    return inner_life.InnerLife(mind)


def _speaking(wall: float) -> SpeechHold:
    """A reply of his being spoken: the hold its first token took."""
    hold = SpeechHold(clock=lambda: wall)
    assert hold.hold("speaking", run_id="r-his-reply")
    return hold


async def _spin() -> None:
    for _ in range(SPIN):
        await asyncio.sleep(0)


# ----------------------------------- (1) the mull starts after the last audio


def test_a_mull_due_during_a_spoken_reply_starts_after_the_replys_last_audio(store):
    """The mull is due while the reply is spoken. It does not start then: its
    goal step reaches Tier B only once the reply's last audio has gone out
    (`release`), and it is asked exactly once, with the valve open. RED on the
    pre-596 tree: the step was asked at once, came back `held`, and the mull
    ended there, so nothing ran after the reply."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    hold = _speaking(wall)
    jobs = _HeldStepJobs(store, hold, wall)
    faculty = _faculty(store, wall, jobs, hold)

    async def scenario() -> dict:
        mull = asyncio.ensure_future(faculty.mull("act", now=wall, wants=[want]))
        await _spin()
        assert jobs.tried == [], "the mull did not wait for the reply's last audio"
        assert not mull.done(), "the mull gave up during the reply instead of waiting"
        hold.release("audio_end")
        return await asyncio.wait_for(mull, 5.0)

    got = asyncio.run(scenario())
    assert jobs.tried == [False], jobs.tried
    assert jobs.asked == [goal["id"]]
    assert got.get("goal_step", {}).get("outcome") == "ran", got


def test_with_nothing_spoken_the_mull_does_not_wait(store):
    """The control: the valve open, the same mull starts at once."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    hold = SpeechHold(clock=lambda: wall)
    jobs = _HeldStepJobs(store, hold, wall)
    faculty = _faculty(store, wall, jobs, hold)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    asyncio.run(asyncio.wait_for(faculty.mull("act", now=wall, wants=[want]), 5.0))
    assert jobs.tried == [False] and jobs.asked == [goal["id"]]


# ---------------------------------------------------- (2) its want is intact


def test_the_held_mulls_want_is_intact_until_the_mull_that_runs_spends_it(store):
    """While it waits the want is where it was and no row is written; the
    mull that runs after the reply carries that want, writes the goal's step
    and only then spends it. RED on the pre-596 tree: the held mull wrote a
    `ran: false` row at once and its goal got no step."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    held_before = inner_life.held_wants(store, wall)
    assert held_before == [(want, inner_life.VALUE_PER_HELD)]
    hold = _speaking(wall)
    jobs = _HeldStepJobs(store, hold, wall)
    faculty = _faculty(store, wall, jobs, hold)

    async def scenario() -> None:
        mull = asyncio.ensure_future(faculty.mull("act", now=wall, wants=[want]))
        await _spin()
        assert inner_life.held_wants(store, wall) == held_before, "the wait spent the want"
        assert _mull_rows(store) == [], "a held mull wrote its row before it ran"
        hold.release("audio_end")
        await asyncio.wait_for(mull, 5.0)

    asyncio.run(scenario())
    (row,) = _mull_rows(store)
    assert row["ran"] is True and row["held_by"] == "", row
    assert row["wants"] == [want], row
    assert goals.find(goals.load(store), goal["id"])["next_step"] == FIRST_STEP
    assert sum(v for _k, v in inner_life.held_wants(store, wall)) == 0.0


# ---------- (3) his TTS request is never queued behind a look that had not started


def _look_registry(order: list[str], label: str) -> ToolRegistry:
    async def camera(_args, _ctx):
        order.append(label)
        return {"ok": True, "description": "a desk"}

    return ToolRegistry([tool("camera", camera, read_only=True)])


@pytest.mark.asyncio
async def test_his_voice_turns_tts_request_is_not_queued_behind_an_inner_life_look(tmp_path):
    """An inner-life pass asks for a look (the camera's Tier B describe) while
    a voice turn of his is in flight. The look does not start: his reply's TTS
    request goes first, and the look starts after that reply's last audio.
    RED on the pre-596 tree: the look went out in the middle of his turn,
    ahead of his reply's TTS request (the tool runs at priority 0, which no
    hold covered)."""
    from brain.store import Store
    from brain.turn import ManualClock

    order: list[str] = []
    hold = SpeechHold(clock=lambda: 1000.0)
    voice = {"in_flight": True}
    hold.admission = lambda: voice["in_flight"]
    gateway = ScriptedGateway([[call("camera"), *text("looking")], text("a desk")])
    gateway.ambient_hold = hold
    with Store.open(tmp_path / "bench-596-engine.db") as store:
        engine, _sink = make_engine(store, gateway, ManualClock(1_000.0),
                                    _look_registry(order, "inner-life look"))
        await engine.submit(Turn(text="(a private thought)", session_id="reachy-iv",
                                 trigger=INNER_LIFE_TRIGGER, via=None, read_only=True))
        await _spin()
        assert order == [], "the inner-life look started while his turn was in flight"
        #: His reply: its first token takes the hold, its TTS request goes.
        assert hold.hold("speaking", run_id="r-his")
        order.append("his TTS request")
        voice["in_flight"] = False
        await _spin()
        assert order == ["his TTS request"], "the look started while his reply was spoken"
        hold.release("audio_end")
        await asyncio.wait_for(engine.settle(), 5.0)
    assert order == ["his TTS request", "inner-life look"], order


@pytest.mark.asyncio
async def test_his_own_turns_look_is_never_held(tmp_path):
    """The control, and the deadlock it guards against: his turn's camera call
    is on the turn's own path and runs while his own turn holds the valve."""
    from brain.store import Store
    from brain.turn import ManualClock

    order: list[str] = []
    hold = SpeechHold(clock=lambda: 1000.0)
    hold.admission = lambda: True
    gateway = ScriptedGateway([[call("camera"), *text("looking")], text("a desk")])
    gateway.ambient_hold = hold
    with Store.open(tmp_path / "bench-596-his.db") as store:
        engine, _sink = make_engine(store, gateway, ManualClock(1_000.0),
                                    _look_registry(order, "his look"))
        await engine.submit(Turn(text="what do you see?"))
        await asyncio.wait_for(engine.settle(), 5.0)
    assert order == ["his look"]
