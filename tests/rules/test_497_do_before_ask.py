"""BRIEF 497: a goal's step is something the robot does itself before it is a
question for him.

`personality.md` section 4 (the inner life: goals, interests, research). The
live hour 02:27-03:27Z 2026-11-16: three live goals and every step a question
for him (the MTG set: ask his sleeve brand; the Roon library: ask his favourite
pressing; the day goal "Identify the specific matte sleeve brand Ryan prefers":
the same sleeve question again), no lookup ran, no interest was fed, and two
goal-less mull findings fed nothing. Every arm here was SEEN TO FAIL on the
pre-497 tree (origin/main a5406a9d's `brain/src` and `mind/src`).

THE WIRING UNDER TEST: (1) the step faculty's answer (`goals.record_first_step`,
`record_next_from_finding`, `_take_new` for the nightly and day doors) through
`goals.do_before_ask`: a question is the step only when the goal turns on what
only he knows, and then the goal also holds an own-hand step (`own_step`); a
question goal with none is due for one (`goals.needs_own_step` ->
`daily_step_goal` -> `inner_life.held_wants`), and the own step is carried out
by the reading pass (`goals.lookup_step` -> `ReflectiveJobs._reading_step` ->
`goals.record_lookup`). (2) `_take_new` refuses a goal whose title is a live
goal's step, or whose question is already waiting (`goals.same_ask`). (3) a
goal-less mull finding feeds its subject's interest (`inner_life.feed_finding`
-> `interests.feed`).

DOUBLES ONLY: a real `Store` under tmp_path, 492's reading-pass and Tier B
doubles (fixed JSON). Nothing reaches the web, Tier B or the robot. Every
instant derives from a ledger row this file seeds (no date literal).
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.mind_loop import inner_life
from brain.store import Store
from mind.common import iso

from mind import goals, interests
from tests.rules.test_492_a_goal_step_is_carried_out import (
    MTG,
    Gateway,
    Web,
    _jobs,
    _ledger,
    _mull_rows,
    seeded_wall,
)
from tests.rules.test_495_a_goal_can_begin_the_day_it_is_wanted import (
    SESSION,
    _faculty,
    _held,
    _his_turn,
    _hour,
)

OWN_STEP = getattr(goals, "OWN_STEP_FIELD", "own_step")
#: The live steps of 03:27Z, verbatim where the brief carries them.
SLEEVE_Q = ("Ask Ryan if he has settled on a specific sleeve brand he prefers "
            "when he pauses sleeving.")
PRESSING_Q = "Ask Ryan what his favorite pressing is when he next plays a record."
DAY_GOAL = "Identify the specific matte sleeve brand Ryan prefers"
DUST = "Find a matte sleeve that keeps dust off his Star Trek MTG cards"
LOOK = "Look up which matte sleeves resist dust best online, before he next sits down."
RECALL = ("Recall what he said about Roon and his records from my memory, "
          "before he next sits at the desk.")
NOT_OWN = "Think quietly about pressings for a while"
RECORDS = "Explore Ryan's audiophile music library in Roon"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-497.db") as handle:
        yield handle


def _goal(store, at: float, title: str, step: str = "", **extra: Any) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=at, next_step=step)
    goal["cites"] = ["t1"]
    goal.update(extra)
    state["focus_id"] = state.get("focus_id") or goal["id"]
    goals.save(store, state, now=at)
    return goal


def _live(store, ident: str) -> dict:
    goal = goals.find(goals.load(store), ident)
    assert goal is not None
    return goal


def _mull(store, wall: float, wants: list[str], web: Web, *replies: dict) -> dict:
    jobs = _jobs(store, wall, web, Gateway(*replies))
    return asyncio.run(_faculty(store, wall, jobs, engine=object()).mull(
        "act", now=wall, wants=wants))


# --------------------------------------------------- (1) do before ask


def test_a_goal_a_lookup_would_move_gets_a_lookup_step_not_a_question(store):
    """A stepless goal; the step faculty answers a question for him AND a
    lookup it could do itself, not saying the goal turns on what only he
    knows. The lookup is the step, and the question is not written. RED on
    pre-497 code: the question was the step."""
    wall = seeded_wall(store)
    goal = _goal(store, wall, DUST)
    assert goals.needs_step(goal)

    _mull(store, wall, [f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"], Web(),
          {"thought": "I could find this out myself", "next_step": SLEEVE_Q,
           "own_step": LOOK, "only_he_knows": False})

    live = _live(store, goal["id"])
    assert live["next_step"] == LOOK, live
    assert goals.looks_up(live["next_step"]) and not goals.asks_him(live["next_step"])
    (row,) = _ledger(store, goals.EVENT_STEP_WRITTEN)
    assert row["step"] == LOOK and row.get("deferred") == SLEEVE_Q, row


def test_a_goal_with_a_question_step_also_holds_an_own_hand_step(store):
    """The live Roon goal: its step a question only he can answer, and no own
    step. It is held as a want, and the mull it buys gives it an own-hand step
    beside the question, which stays. RED on pre-497 code: a question goal held
    no want at all, and nothing could hold a second step."""
    wall = seeded_wall(store)
    goal = _goal(store, wall, RECORDS, PRESSING_Q)
    wants = [k for k, v in _held(store, wall) if v > 0.0 and goal["id"] in k]
    assert wants, _held(store, wall)

    _mull(store, wall, wants, Web(), {"thought": "meanwhile I can do this",
                                      "own_step": RECALL})

    live = _live(store, goal["id"])
    assert live["next_step"] == PRESSING_Q
    assert live.get(OWN_STEP) == RECALL and goals.own_kind(RECALL) == goals.OWN_RECALL
    assert not goals.needs_own_step(live)


def test_the_own_hand_step_is_carried_out_while_the_question_waits(store):
    """A question goal holding a recall step: the mull carries the recall out
    through the reading pass (its memory tool), the finding is kept as the own
    step's, the question stays the step, and the next own step is written from
    the finding. RED on pre-497 code: the own step was never carried out."""
    wall = seeded_wall(store)
    goal = _goal(store, wall, RECORDS, PRESSING_Q, **{OWN_STEP: RECALL})
    web = Web([{"kind": "DETAIL", "key": "curiosity.roon",
                "text": "He said he keeps a first pressing of Kind of Blue.",
                "source": "turn 12"}])

    _mull(store, wall, [f"{inner_life.HELD_GOAL_STEP}:{goal['id']}"], web,
          {"thought": "", "done": False, "next_step": LOOK, "came_to": "",
           "further": ""})

    assert web.calls and "recall_memory" in web.calls[0]["topic"], web.calls
    live = _live(store, goal["id"])
    assert live["next_step"] == PRESSING_Q
    (finding,) = live["findings"]
    assert finding.get("slot") == "own" and finding["step"] == RECALL, finding
    assert live.get(OWN_STEP) == LOOK, live


# ------------------------------------------------------- (2) one ask


def _propose(store, wall: float, title: str, step: str) -> dict:
    turn = _his_turn(store, "I am sleeving the Star Trek magic cards with the matte ones.")
    pass_ = goals.prepare_propose(store, wall, want=f"t:{turn}", session=SESSION)
    assert pass_ is not None
    return goals.apply_propose(store, wall, {"thought": "", "new": [
        {"title": title, "cites": [f"t{turn}"], "next_step": step,
         "subject": "card sleeves", "about": "him"}]}, pass_)


def test_a_second_goal_with_the_same_question_as_a_live_goals_step_is_refused(store):
    """The MTG goal's step asks his sleeve brand. A newcomer asking the same
    question is refused; so is one whose whole purpose is that step (the live
    day goal, verbatim). RED on pre-497 code: both were minted (only titles
    were compared)."""
    wall = seeded_wall(store)
    _goal(store, wall, MTG, SLEEVE_Q)

    #: BRIEF 508: not "his Star Trek decks" -- the one matcher puts that on
    #: the MTG goal's subject (star, trek), a `duplicate` before it is asked.
    first = _propose(store, wall, "Help Ryan finish his decks",
                     "Ask Ryan whether he has settled on one specific sleeve brand yet.")
    second = _propose(store, wall + 1.0, DAY_GOAL, LOOK)

    open_ = [g["title"] for g in goals.load(store)["goals"]
             if g.get("status") in goals.OPEN_STATUSES]
    assert open_ == [MTG], open_
    assert first.get("refused") == goals.REFUSED_ASKED, first
    assert second.get("refused") == goals.REFUSED_STEP_OF_GOAL, second


def test_a_question_already_waiting_on_the_agenda_is_not_written_as_a_step(store):
    """A question for him already on the asked route (the agenda's): the step
    faculty writes the same question for a goal, with an own step beside it.
    The own step is the step; the question is not asked twice. RED on pre-497
    code: the question was written."""
    from mind import curiosity

    wall = seeded_wall(store)
    curiosity.add(store, "Which matte sleeve brand does Ryan like best for his MTG cards?",
                  now=wall, resolve_via="ask him", origin="live")
    goal = _goal(store, wall, DUST)

    _mull(store, wall, [f"{inner_life.HELD_GOAL_STEPLESS}:{goal['id']}"], Web(),
          {"thought": "", "next_step": "Ask Ryan which matte sleeve brand he likes best.",
           "own_step": LOOK, "only_he_knows": True})

    assert _live(store, goal["id"])["next_step"] == LOOK


# -------------------------------------------------- (3) every finding feeds


def test_a_goalless_finding_raises_an_interests_charge(store):
    """A mull with no goal behind it lands a sourced finding about Dragon
    Shield sleeves; the interest it belongs to is raised by the finding's
    increment, as 495 feeds a goal's. RED on pre-497 code: it fed nothing."""
    wall = seeded_wall(store)
    state = interests.load(store)
    state["interests"] = [{"topic": "Dragon Shield Sleeves", "charge": 0.15,
                           "last": iso(wall), "evidence": [], "status": "active",
                           "meta": False}]
    interests.save(store, state, now=wall)
    faculty = _faculty(store, wall, None, engine=object())

    async def a_pass(why: str = "", *, now: float | None = None, topic: str = "") -> dict:
        return {"trigger": "quiet", "run_id": "r-497", "effects": {"DETAIL": 1},
                "gist": "So that is why.", "found": [
                    {"kind": "DETAIL", "key": "curiosity.sleeve-dust",
                     "text": "Dragon Shield matte sleeves shed dust better than glossy ones.",
                     "source": "https://sleeves.example/dust"}]}

    faculty._mull = a_pass  # type: ignore[method-assign]
    asyncio.run(faculty.mull("act", now=wall, wants=[]))

    (mull,) = _mull_rows(store)
    assert mull["left"] == "finding" and mull["goal"] == "", mull
    entry = interests.find(interests.load(store), "Dragon Shield Sleeves")
    assert entry is not None and entry["charge"] == pytest.approx(0.30, abs=1e-3), entry
    (fed,) = _ledger(store, interests.FED_EVENT)
    assert fed["topic"] == "Dragon Shield Sleeves" and fed["goal"] == "", fed


# ------------------------------------------------ the hot-loop bound


@pytest.mark.parametrize("arm", ["own_step_refused", "own_step_finds_nothing"])
def test_an_hour_of_one_second_ticks_writes_a_bounded_handful_of_mull_rows(store, arm):
    """A question goal whose own-step want can never be met: every own step
    the faculty writes is one it cannot carry out, or the own step's lookup
    finds nothing. A simulated hour of one-second ticks at the gate's price
    for the mull writes a bounded handful of mull rows, not one a second. RED
    on pre-497 code: a question goal held no want, so no row at all (the
    arm's `>= 1`)."""
    wall = seeded_wall(store)
    if arm == "own_step_refused":
        goal = _goal(store, wall, RECORDS, PRESSING_Q)
        web, replies = Web(), [{"thought": "", "own_step": NOT_OWN}] * 3600
    else:
        goal = _goal(store, wall, RECORDS, PRESSING_Q, **{OWN_STEP: LOOK})
        web, replies = Web(), []
    jobs = _jobs(store, wall, web, Gateway(*replies))
    faculty = _faculty(store, wall, jobs)

    mulls = _hour(store, wall, faculty)

    mine = [m for m in mulls if any(goal["id"] in w for w in m["wants"])]
    assert 1 <= len(mine) <= 5, (len(mine), mulls[:3])
    assert len(mulls) <= 5, len(mulls)
    assert _live(store, goal["id"])["next_step"] == PRESSING_Q
