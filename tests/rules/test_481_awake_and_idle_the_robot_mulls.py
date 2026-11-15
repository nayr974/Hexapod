"""BRIEF 481: awake and idle, the robot actually mulls, and a goal it holds is a reason to.

`personality.md` section 4 (the inner life: mulling, goals and their pursuit)
and section 8 (the gate). On 2026-11-14 15:30-19:25Z the robot was awake with
him in the room, 53 `social.initiate` occasions came and went, the mull's
candidate was drained 4,648 times and no mull ever ran: the mull was decided
only at a person's opening (36 times), its drive was the stimulation need
(which his presence keeps at zero) plus 8.0 an armed event against the rung's
11.0, and the MTG goal minted that morning with no step had no door to a step
but an afforded mull. Each arm here reproduces one of those on the pre-481
code.

EVERY INSTANT IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS): the wall clock
starts at the store stamp of a ledger row this file writes, and the nightly
arm's target day is the robot-day of the turn it seeds. Every store is a real
`Store` under tmp_path; every store double's `append` carries `*, writer`.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import inner_life
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.candidates import Candidate
from mind.common import DEFAULT_TZ, epoch, iso, read_state, write_state
from mind.nightly import Digest as Context

from mind import goals, reach_out

from .test_social_initiate import _Answerer, _Rest

MTG = "Engage with the unboxed Star Trek MTG starter set"
HIS_MTG = "I just unboxed the Star Trek MTG starter set, the Magic decks are great."
#: BRIEF 482 (5): a step the robot can take (481 had "Sort the two decks...",
#: which needs hands and is now refused by the step check).
FIRST_STEP = "Ask him which deck he liked better when he next opens the box at the desk"
SESSION = "reachy"
BENCH_SESSION = "bench-481"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-481.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.481.seed"}},
                 writer="test.481")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


class _Clocks:
    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.wall0 = wall

    def clock(self) -> float:
        return self.mono

    def wall(self) -> float:
        return self.wall0 + self.mono - 1000.0


def _empty_room(store, wall: float) -> None:
    """Awake and idle: nobody in the scene, nothing in flight, no opening."""
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None, muted=False)
    row = scene_mod.scene_row(people=[], conversation=conversation, ts=iso(wall),
                              activity=None, interruptible=None)
    store.set("state", rows.SCENE_STATE, {"json": row}, writer="brain.social.scene")


def _task(store, clocks: _Clocks):
    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=clocks.clock,
                               wall=clocks.wall)
    gate = moment_mod.Gate(store, moment, clock=clocks.clock, wall=clocks.wall)
    task = moment_mod.MomentTask(store, moment, answerer=_Answerer(answers=False),
                                 gate=gate, clock=clocks.clock)
    return task


def _stepless_focus(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=at, next_step="")
    assert goal is not None and goals.needs_step(goal)
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def _mulls(decided: dict | None) -> list[dict]:
    return [d for d in (decided or {}).get("decisions") or ()
            if d.get("rung") == rows.RUNG_MULL]


def _initiates(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == rows.INITIATE]


def _mull_rows(store) -> list[dict]:
    return [r["json"] for r in store.query(
        "ledger", where={"source": inner_life.LEDGER_SOURCE}, order="id")
        if (r.get("json") or {}).get("event") == inner_life.MULL_EVENT]


class _Admission:
    value = "engine refused: tier unavailable"


class _RefusingEngine:
    """An engine that refuses every pass (`submit` -> no run id)."""

    def __init__(self) -> None:
        self.submitted = 0

    async def submit(self, turn):
        self.submitted += 1
        return None, _Admission()


class _StepJobs:
    """The step faculty's two calls, writing the step through `goals`' own
    recorder, as `apply_daily_step` does for a stepless goal."""

    def __init__(self, store, step: str = FIRST_STEP, *, due: bool = True) -> None:
        self.store = store
        self.step = step
        self.due = due
        self.asked: list[str] = []

    def goal_step_due(self, now):
        return (self.due, "" if self.due else "refractory", 0.0)

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "") -> dict:
        self.asked.append(goal_id)
        got = goals.record_first_step(self.store, goal_id, self.step,
                                      now=self.now, by=by, thought="the decks")
        return {"outcome": "ran", **got}


def _faculty(store, wall: float, *, jobs: Any = None, engine: Any = None):
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=engine or _RefusingEngine(),
                           reflective=jobs, config=SimpleNamespace(session_id=BENCH_SESSION),
                           asleep=lambda: False)
    if jobs is not None:
        jobs.now = wall
    return inner_life.InnerLife(mind)


# ------------------------------------------- (1) drive spent is drive used


def test_a_refused_occasion_leaves_the_drive_where_it_was(store):
    """An afforded mull whose pass the engine refused thought about nothing,
    so the arming it was raised by is still armed and the held want it named
    is not spent. RED on pre-481 code: the arming was disarmed before the pass
    and lost with it (the want's 8.0 gone with no mull run), and `mull` took no
    `wants`."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    write_state(store, inner_life.STATE,
                {"armed": {inner_life.TRIGGER_BRIEFING: True}}, writer=inner_life.WRITER)
    before = inner_life.live_armed((read_state(store, inner_life.STATE) or {})
                                   .get("armed"), now=wall)
    held_before = inner_life.held_wants(store, wall)
    assert before == [inner_life.TRIGGER_BRIEFING]
    assert held_before == [(f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}",
                            inner_life.VALUE_PER_HELD)]

    engine = _RefusingEngine()
    faculty = _faculty(store, wall, jobs=_StepJobs(store, due=False), engine=engine)
    got = asyncio.run(faculty.mull("act", now=wall,
                                   wants=[f"armed:{inner_life.TRIGGER_BRIEFING}",
                                          held_before[0][0]]))
    assert engine.submitted == 1 and got.get("run_id") is None, got

    after = inner_life.live_armed((read_state(store, inner_life.STATE) or {})
                                  .get("armed"), now=wall)
    assert after == before, "a refused pass took the arming with it"
    assert inner_life.held_wants(store, wall) == held_before
    (row,) = _mull_rows(store)
    assert row["ran"] is False and row["left"] == inner_life.MULL_LEFT_NOTHING


# ------------------------------- (2) a held want is drive, through the gate


def test_idle_with_a_stepless_focus_goal_clears_the_gate_and_the_mull_writes_its_step(store):
    """Nobody in the room, no opening, the need at zero, nothing armed: the
    stepless focus goal alone is the mull's drive, the mull's own occasion
    affords it through the ordinary gate, and the mull writes that goal's
    step. RED on pre-481 code: with no opening the gate is never asked (the
    candidate was not even drained: its value was 0), so nothing mulls."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    _empty_room(store, wall)
    clocks = _Clocks(wall)
    task = _task(store, clocks)
    jobs = _StepJobs(store)
    task.bind_mull(_faculty(store, wall, jobs=jobs))

    decided = task.tick()
    (mull,) = _mulls(decided)
    assert mull["act"] is True and mull["floor"] == pytest.approx(
        moment_mod.RUNG_COST[rows.RUNG_MULL])
    assert mull["value"] == pytest.approx(inner_life.VALUE_PER_HELD)
    (occasion,) = _initiates(store)
    assert occasion["occasion"].startswith(moment_mod.MULL_OCCASION_PREFIX)
    assert occasion["mull"]["why"] == "act"
    assert occasion["mull"]["wants"] == [f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"]

    result = asyncio.run(task._perform(mull))
    assert result.get("performed") is True, result
    assert jobs.asked == [goal["id"]]
    assert goals.find(goals.load(store), goal["id"])["next_step"] == FIRST_STEP
    #: The want is spent by the mull that ran: the next tick holds no drive.
    assert sum(v for _k, v in inner_life.held_wants(store, clocks.wall())) == 0.0
    assert _mulls(task.tick()) == []


def test_the_same_stretch_with_nothing_held_does_not_mull(store):
    """The control: the same empty, awake room with nothing on its mind has
    no mull candidate, so no occasion and no mull. RED on pre-481 code: there
    was no reader of what is held (`inner_life.held_wants`)."""
    wall = seeded_wall(store)
    _empty_room(store, wall)
    task = _task(store, _Clocks(wall))
    task.bind_mull(_faculty(store, wall, jobs=_StepJobs(store)))
    assert inner_life.held_wants(store, wall) == []
    assert task._mull_candidates({}, wall) == []
    assert _mulls(task.tick()) == []
    assert _initiates(store) == []


# ------------------------------------------ (3) the step's second door


class _Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.consumers: list[str] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.consumers.append(consumer)
        return self.replies.pop(0) if self.replies else {"new": [], "update": []}


def test_the_nightly_pass_leaves_no_minted_goal_without_a_step(store):
    """The model mints the MTG goal with no step (479's answer); the same
    pass asks the step faculty for its first step. RED on pre-481 code: the
    goal is stored stepless and waits for an afforded mull."""
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": HIS_MTG},
                           writer="test.481")
    turn = store.query("turns", where={"id": turn_id}, limit=1)[0]
    day = _dt.date.fromisoformat(reach_out.robot_day(epoch(turn["ts"]), DEFAULT_TZ))
    gateway = _Gateway(
        {"new": [{"title": MTG, "kind": "practice", "horizon": "near",
                  "motivation": "he unboxed it and was pleased", "next_step": "",
                  "cites": [f"t{turn['id']}"], "about": "him"}], "update": []},
        {"thought": "The decks first.", "next_step": FIRST_STEP})
    out = goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                       gateway=gateway, session_id=SESSION), day)
    assert out["minted"] == 1, out
    minted = [g for g in goals.active_goals(goals.load(store))]
    assert minted and all(not goals.needs_step(g) for g in minted), minted
    assert minted[0]["next_step"] == FIRST_STEP
    assert out[goals.FIRST_STEPS] == 1 and "goals.first_step" in gateway.consumers
    assert goals.load(store)["last_pass"][goals.FIRST_STEPS] == 1


# --------------------------------------------- (4) the mull's own row


def test_a_mull_run_writes_its_row_and_a_refused_one_names_its_term(store):
    """A mull that runs writes `mind.inner_life.mull`: what it was about, the
    wants that raised it, what it left (here a step). A refused mull's
    occasion row names the term that held it and the numbers it compared. RED
    on pre-481 code: no such row, and `social.initiate` carried counts only."""
    wall = seeded_wall(store)
    goal = _stepless_focus(store, wall)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"
    faculty = _faculty(store, wall, jobs=_StepJobs(store))
    asyncio.run(faculty.mull("act", now=wall, wants=[want]))
    (row,) = _mull_rows(store)
    assert set(row) == inner_life.MULL_ROW_KEYS
    assert row["ran"] is True and row["left"] == inner_life.MULL_LEFT_STEP
    assert row["detail"] == FIRST_STEP and row["wants"] == [want]
    assert row["goal"] == goal["id"] and row["about"] == f"goal {goal['id']}"

    #: Refused: the same want at a mull too weak for the rung, by the gate.
    clocks = _Clocks(wall)
    task = _task(store, clocks)
    weak = Candidate(source="mull", target=None, value=4.0, lowest_rung=rows.RUNG_MULL,
                     why="the stimulation need", meta={"wants": [want]})
    task._drain = lambda scene: [weak]  # type: ignore[method-assign]
    _empty_room(store, wall)
    task.tick()
    (occasion,) = _initiates(store)
    held = occasion["mull"]
    assert held["why"] == "cost" and held["wants"] == [want]
    assert held["act_p"] == pytest.approx(4.0) and held["floor"] == pytest.approx(11.0)
    assert set(held) == {*moment_mod.MULL_VERDICT_FIELDS, "wants"}
    #: Asked again and held by the same term: no second row (one per change).
    clocks.mono += 3.0
    task.tick()
    assert len(_initiates(store)) == 1


# ---------------------------------------------- the refractory goes (83)


def test_the_refractory_is_a_price_and_not_a_timer(store):
    """A fresh act at the same (who, rung) raises that rung's bar by
    `RECENT_ACT_COST`, fading to nothing; it never refuses as a timer. RED on
    pre-481 code: the gate refused `refractory` for 60 s whatever the want."""
    from brain.social import bid as bid_mod

    wall = seeded_wall(store)
    clocks = _Clocks(wall)
    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=clocks.clock,
                               wall=clocks.wall)
    gate = moment_mod.Gate(store, moment, clock=clocks.clock, wall=clocks.wall)
    store.append("ledger", {"source": rows.SOURCE, "json": bid_mod.act_row(
        ts=iso(clocks.wall()), kind=rows.ACT_COMPOSED, rung=rows.RUNG_COMPOSED,
        who=None, why="q", opening=None, delivered=1, clients=1,
        openness=rows.OPENNESS_AVAILABLE, f=None, parts=[], render=None)},
        writer="test.481")
    strong = Candidate(source="curiosity", target=None, value=20.0,
                       lowest_rung=rows.RUNG_COMPOSED, why="q")
    d = gate.decide(strong, episode="e1", present=[])
    assert d["act"] is True, d
    assert d["recent_added"] == pytest.approx(moment_mod.RECENT_ACT_COST, abs=0.2)
    weak = Candidate(source="curiosity", target=None, value=5.0,
                     lowest_rung=rows.RUNG_COMPOSED, why="q2")
    assert gate.decide(weak, episode="e2", present=[])["why"] == "cost"
    assert "refractory" not in rows.GATE_REFUSALS
    clocks.mono += moment_mod.RECENT_ACT_FADE_S[rows.RUNG_COMPOSED] + 1.0
    assert gate.decide(weak, episode="e3", present=[])["recent_added"] == 0.0
