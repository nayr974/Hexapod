"""BRIEF 482: a mull says what held it, writes nothing twice, and steps it can take.

`personality.md` section 4 (the inner life: mulling, goals). 481's first
awake hour (2026-11-14 23:13:48-00:13:48Z) wrote 12 `mind.inner_life.mull`
rows and each defect here is one of them: three mulls the gate had passed
(`act_p` 18.4 against floor 11) said only "held"; two thoughts were each
written twice; six rows said `question` and held notes; one step row had an
empty detail; and the MTG goal's step was "I will read the included tutorial
scenario in the rulebook...", a step a robot with no hands cannot take. Each
arm reproduces one of those on the pre-482 code.

EVERY INSTANT IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS): the wall clock
is the store stamp of a ledger row this file writes. Every store is a real
`Store` under tmp_path; every store double's `append` carries `*, writer`.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import deliver, inner_life, reflective
from brain.scheduler.hold import SpeechHold
from brain.social import rows
from brain.store import Store
from brain.turn.states import Admission
from mind.common import epoch

from mind import goals, pursuit, reach_out

MTG = "Engage with the unboxed Star Trek MTG starter set"
RULEBOOK_STEP = ("I will read the included tutorial scenario in the rulebook so I can "
                 "explain the basic gameplay mechanics to him when he next sits at the "
                 "desk.")
CAN_STEP = "Ask him which of the two decks he liked better, when he next sits at the desk"
NOTE = ("He's been losing to a commander he's heard give a hundred speeches, and he "
        "said it with a grin rather than a complaint.")
SLEEVE = ("Three boxes and a sleeve argument later, the answer to his dust problem is "
          "a better inner sleeve and not a new box.")
QUESTION = "Which commander does he lose to most often at the Thursday table?"
#: BRIEF 697c (2): the WONDER's line to him, which its curiosity is asked by.
TO_HIM = "Which commander do you lose to most often at the Thursday table?"
SESSION = "bench-482"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-482.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.482.seed"}},
                 writer="test.482")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


def _mull_rows(store) -> list[dict]:
    return [r["json"] for r in store.query(
        "ledger", where={"source": inner_life.LEDGER_SOURCE}, order="id")
        if (r.get("json") or {}).get("event") == inner_life.MULL_EVENT]


def _focus(store, at: float, step: str = "") -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=at, next_step="")
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    if step:
        #: Stored as 481's step faculty stored it, before the step check.
        state = goals.load(store)
        goals.find(state, goal["id"])["next_step"] = step
        goals.save(store, state, now=at)
    return goals.find(goals.load(store), goal["id"])


class _Outcome:
    def __init__(self, text: str) -> None:
        self.text = text
        self.state = "FINAL"


class _AdmittingEngine:
    """An engine that admits every pass; the pass's words come from the
    patched `deliver.await_terminal`."""

    def __init__(self) -> None:
        self.turns: list[Any] = []

    async def submit(self, turn):
        self.turns.append(turn)
        return f"run-{len(self.turns)}", Admission.RUN_NOW


def _passes(monkeypatch, *texts: str) -> None:
    queue = list(texts)

    async def terminal(*_a, **_k):
        return _Outcome(queue.pop(0))

    monkeypatch.setattr(deliver, "await_terminal", terminal)


def _faculty(store, wall: float, *, engine: Any = None, jobs: Any = None):
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=engine or _AdmittingEngine(),
                           reflective=jobs, config=SimpleNamespace(session_id=SESSION),
                           asleep=lambda: False)
    return inner_life.InnerLife(mind)


# ------------------------------------------------ (1) the held three


def test_a_mull_the_gate_passed_and_the_speech_hold_stopped_names_its_holder(store):
    """The gate said act; the mull worked its held goal through the step
    faculty, whose Tier call yields to the speech hold -- his voice turn in
    flight. The row is not "held": it names the holder. RED on pre-482 code:
    `detail` was "held" and the row had no `held_by` (23:14:09-15Z's three)."""
    wall = seeded_wall(store)
    goal = _focus(store, wall)
    hold = SpeechHold(clock=lambda: wall)
    hold.admission = lambda: True
    loop = SimpleNamespace(store=store, now=lambda: wall, gateway=object(),
                           held=hold.held, _hold=hold,
                           holder=lambda: hold.holder())
    jobs = reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(relief=True))
    faculty = _faculty(store, wall, jobs=jobs)
    want = f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"

    got = asyncio.run(faculty.mull("act", now=wall, wants=[want]))

    assert got["goal_step"]["outcome"] == reflective.HELD, got
    (row,) = _mull_rows(store)
    assert row["ran"] is False
    assert row["held_by"] == "his voice turn", row
    assert row["detail"] == "held by his voice turn"
    assert inner_life.HELD_BY == reflective.HELD_BY
    #: Nothing ran, so the want is not spent.
    assert inner_life.held_wants(store, wall) == [(want, inner_life.VALUE_PER_HELD)]


def test_the_hold_says_which_of_its_two_holders_shut_it(store):
    """His voice turn (the admission predicate) and the robot's own reply
    (the audio hold, with its run) are told apart; an open valve names
    nothing. RED on pre-482 code: `SpeechHold` had no `holder`."""
    wall = seeded_wall(store)
    hold = SpeechHold(clock=lambda: wall)
    assert hold.holder() == ""
    hold.hold("speaking", run_id="r-77")
    assert hold.holder() == "the robot speaking (speaking, run r-77)"
    hold.admission = lambda: True
    assert hold.holder() == "his voice turn"


# ------------------------------------------------------ (2) twice


def test_a_second_mull_with_the_same_content_writes_nothing(store, monkeypatch):
    """The first mull leaves a note; the second is shown it in its frame and
    writes the same line again, which is not applied and leaves nothing. RED
    on pre-482 code: the second row left the same detail (23:23 and 23:26Z's
    "Three boxes and a sleeve argument later...") and the note was kept twice."""
    wall = seeded_wall(store)
    engine = _AdmittingEngine()
    _passes(monkeypatch, f"NOTE {SLEEVE}\nTHOUGHT {SLEEVE}",
            f"NOTE {SLEEVE}\nTHOUGHT {SLEEVE}")
    faculty = _faculty(store, wall, engine=engine)

    asyncio.run(faculty.mull("act", now=wall))
    first = _mull_rows(store)[-1]
    assert first["ran"] is True and first["detail"] == SLEEVE

    def kept() -> int:
        return sum(1 for r in store.query("ledger", order="id")
                   if SLEEVE in json.dumps(r.get("json") or {})
                   and (r.get("json") or {}).get("event") != inner_life.MULL_EVENT)

    before = kept()
    asyncio.run(faculty.mull("act", now=wall + 60.0))
    second = _mull_rows(store)[-1]
    assert SLEEVE in engine.turns[1].system_context, "the mull was not shown what it left"
    assert SLEEVE not in engine.turns[0].system_context
    assert second["ran"] is True
    assert second["left"] == inner_life.MULL_LEFT_NOTHING and second["detail"] == "", second
    assert kept() == before, "the same note was written a second time"


# ------------------------------------------------------ (3) the label


def test_a_note_is_labelled_note_and_not_offered_as_a_question(store, monkeypatch):
    """A pass that wondered in a sentence that asks nothing and closed on a
    note leaves a `note`, and no question goes to the agenda. A real question
    for him is labelled `question`, carries its words, and is offered on the
    asked route. RED on pre-482 code: any WONDER made the row `question` with
    the closing THOUGHT as its detail (six rows in 481's hour)."""
    wall = seeded_wall(store)
    _passes(monkeypatch, f"WONDER {NOTE}\nTHOUGHT {NOTE}",
            f"WONDER {QUESTION} | {TO_HIM}\nTHOUGHT He keeps coming back to that table.")
    faculty = _faculty(store, wall)

    asyncio.run(faculty.mull("act", now=wall))
    note = _mull_rows(store)[-1]
    assert note["left"] == "note", note
    assert note["detail"] == NOTE
    assert pursuit.asked_rows(store, now=wall) == []

    asyncio.run(faculty.mull("act", now=wall + 60.0))
    asked = _mull_rows(store)[-1]
    assert asked["left"] == inner_life.MULL_LEFT_QUESTION and asked["detail"] == QUESTION
    (key, row), = pursuit.asked_rows(store, now=wall + 60.0)
    assert row["question"] == TO_HIM and row["thought"] == QUESTION


# ------------------------------------------------------ (4) empty


class _DailyJobs:
    """The step faculty taking the day's step through `goals`' own recorder."""

    def __init__(self, store, now: float, words: str) -> None:
        self.store, self.now, self.words = store, now, words

    def goal_step_due(self, now):
        return (True, "", 0.0)

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "") -> dict:
        got = goals.record_daily_step(self.store, goal_id, self.words, now=self.now, by=by)
        return {"outcome": "ran", **got}


def test_no_step_row_has_an_empty_detail(store):
    """The day's step on a goal is taken; its row carries the step. A result
    that advanced with no words is recorded as leaving nothing. RED on pre-482
    code: `record_daily_step` returned no words and the row said `step` with
    detail "" (23:25:41Z)."""
    wall = seeded_wall(store)
    goal = _focus(store, wall, step=CAN_STEP)
    words = "I worked out which deck suits a first game: the red one, for its speed."
    faculty = _faculty(store, wall, jobs=_DailyJobs(store, wall, words))
    asyncio.run(faculty.mull("act", now=wall,
                             wants=[f"{inner_life.HELD_GOAL_STEP}:{goal['id']}"]))
    (row,) = _mull_rows(store)
    assert row["left"] == inner_life.MULL_LEFT_STEP and row["detail"] == words, row
    ran, left, detail = inner_life.mull_left(
        {"goal_step": {"advanced": True, "outcome": "ran"}})
    assert (ran, left, detail) == (True, inner_life.MULL_LEFT_NOTHING, "")


# ---------------------------------------------- (5) a step it can take


def test_a_step_that_needs_hands_is_refused_by_the_step_check(store):
    """481's rulebook step is refused by the step check; a goal holding it is
    stepless and is asked again on the same robot-day, its prompt naming what
    the robot can and cannot do; the answer replaces it, and an answer that
    needs hands again clears it. RED on pre-482 code: the step was kept and
    the goal was never asked again."""
    wall = seeded_wall(store)
    assert goals.needs_hands(RULEBOOK_STEP)
    assert not goals.needs_hands(CAN_STEP)
    assert not goals.needs_hands("Watch him sort the decks through the camera when he sits down")
    assert not goals.needs_hands("Look up the starter set's rulebook online when he next sits down")
    goal = _focus(store, wall, step=RULEBOOK_STEP)
    state = goals.load(store)
    goals.find(state, goal["id"])[goals.STEP_ASKED_DAY_FIELD] = reach_out.robot_day(wall)
    goals.save(store, state, now=wall)

    goal = goals.find(goals.load(store), goal["id"])
    assert goals.needs_step(goal), "a step that needs hands is still a step"
    assert inner_life.held_wants(store, wall) == [
        (f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}", inner_life.VALUE_PER_HELD)]
    pass_ = goals.prepare_daily_step(store, wall, goal_id=goal["id"], by="mull")
    assert pass_ is not None and pass_.writes_step
    assert RULEBOOK_STEP in pass_.user and "look something up on the web" in pass_.system
    assert "cannot handle anything or read anything in the room" in pass_.system

    got = goals.apply_daily_step(store, wall, {"thought": "", "next_step": CAN_STEP}, pass_)
    assert got["step_written"] is True
    assert goals.find(goals.load(store), goal["id"])["next_step"] == CAN_STEP

    #: Once a day: a second rulebook step is refused and cleared.
    state = goals.load(store)
    goals.find(state, goal["id"])["next_step"] = RULEBOOK_STEP
    goals.save(store, state, now=wall)
    assert goals.prepare_daily_step(store, wall, goal_id=goal["id"]) is None
    refused = goals.record_first_step(store, goal["id"], RULEBOOK_STEP, now=wall)
    assert refused["step_written"] is False and refused["refused"] == "the step needs hands"
    assert goals.find(goals.load(store), goal["id"])["next_step"] == ""
