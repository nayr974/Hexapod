"""BRIEF 495: a goal can begin the day it is wanted, and an interest grows
from what it finds.

`personality.md` section 4 (the inner life: interests, goals, mulling). Until
495 goals and interests were minted only by the nightly pass. Every arm here
was SEEN TO FAIL on the pre-495 tree (origin/main 0caaef00's `brain/src` and
`mind/src`).

THE WIRING UNDER TEST: a held day want (`inner_life.held_wants` ->
`goals.day_want`: a subject he raised in a turn today, a risen interest, a
closed goal's further question) -> `InnerLife.mull` -> `_held_goal_propose`
-> `ReflectiveJobs.run_goal_propose` -> `goals.prepare_propose` /
`goals.apply_propose` (the nightly pass's `_take_new`: cited, a first step,
no duplicate, 486's competition); a finding (`goals.record_lookup`) ->
`goals.feed_interest` -> `interests.feed`; a close with a further question
(`goals.record_next_from_finding`) -> a follow-on want citing the finding.

DOUBLES ONLY: a real `Store` under tmp_path, 492's web and gateway doubles.
Nothing reaches the web, Tier B or the robot. Every instant derives from a
ledger row this file seeds (no date literal).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import inner_life, reflective
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import iso

from mind import agenda, goals, interests
from tests.rules.test_492_a_goal_step_is_carried_out import (
    CAME_TO,
    LOOKUP,
    MTG,
    NEXT,
    Gateway,
    Web,
    _jobs,
    _ledger,
    _mull_rows,
    page,
    seeded_wall,
)

SESSION = "bench-495"
DAY = 86400.0
SAID = "So on the Star Trek magic the gathering cards, I opened the starter set tonight."
SAID_AGAIN = "Those Star Trek magic the gathering starter cards are really something."
TITLE = "Learn how the Star Trek MTG starter decks play"
STEP = "Look up the Star Trek MTG starter rules online and tell him when he next sits down"
SUBJECT = "Star Trek MTG"
FURTHER = "Which of the two starter decks suits a new player better?"
FOLLOW = "Find out which Star Trek starter deck suits a new player"
FOLLOW_STEP = "Look up reviews of each Star Trek starter deck online and bring him the answer"

#: 495's names, read with the literal behind each so the pre-495 tree FAILS an
#: arm rather than failing to collect (370's `getattr` idiom).
HELD_GOAL_NEW = getattr(inner_life, "HELD_GOAL_NEW", "goal_new")
EVENT_PROPOSED = getattr(goals, "EVENT_PROPOSED", "goals.proposed")
FED_EVENT = getattr(interests, "FED_EVENT", "interests.fed")


@pytest.fixture(autouse=True)
def _robot_day_holds_the_test(monkeypatch):
    """The arms work from the real clock and read up to five hours on; the
    robot-day turns at 04:00 local, so a run between 00:00 and 04:00 Pacific
    put his turn on yesterday. Turn the day twelve hours from now instead."""
    import time

    from mind.common import DEFAULT_TZ, local_dt

    from mind import daynotes, reach_out

    hour = (local_dt(time.time(), DEFAULT_TZ).hour + 12) % 24
    monkeypatch.setattr(daynotes, "NOTE_DAY_START_HOUR", hour)
    monkeypatch.setattr(reach_out, "NOTE_DAY_START_HOUR", hour)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-495.db") as handle:
        yield handle


def _his_turn(store, text: str) -> int:
    return int(store.append("turns", {"session_id": SESSION, "role": "user",
                                      "source": "voice", "text": text}, writer="test.495"))


def _held(store, at: float) -> list[tuple[str, float]]:
    try:
        return inner_life.held_wants(store, at, session=SESSION)
    except TypeError:  # the pre-495 signature: no session, no day want
        return inner_life.held_wants(store, at)


def _day_keys(store, at: float) -> list[str]:
    return [k for k, v in _held(store, at) if k.startswith(f"{HELD_GOAL_NEW}:")]


def _faculty(store, wall: float, jobs: Any, *, engine: Any = None) -> inner_life.InnerLife:
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=engine, reflective=jobs,
                           config=SimpleNamespace(session_id=SESSION, tz=""),
                           asleep=lambda: False)
    return inner_life.InnerLife(mind)


def _propose(store, wall: float, wants: list[str], *replies: dict) -> dict:
    jobs = _jobs(store, wall, Web(), Gateway(*replies))
    return asyncio.run(_faculty(store, wall, jobs).mull("act", now=wall, wants=wants))


def _new(title: str, cites: list[str], step: str = STEP, subject: str = SUBJECT) -> dict:
    return {"thought": "I want to know this", "new": [
        {"title": title, "cites": cites, "next_step": step, "subject": subject,
         "about": "him", "motivation": "he opened the set tonight"}]}


def _open(store) -> list[dict]:
    return [g for g in goals.load(store)["goals"]
            if g.get("status") in goals.OPEN_STATUSES]


def _interest(store, topic: str) -> dict | None:
    return interests.find(interests.load(store), topic)


# ------------------------------------- (1) a goal by day, from today's turn


def test_a_daytime_mull_on_a_subject_from_todays_turn_mints_a_cited_goal_with_a_step(store):
    """His turn of today raises a day want; the mull it buys proposes one goal
    that cites the turn by id and carries a first step, and nothing speaks.
    RED on pre-495 code: no day want existed and no goal was minted by day."""
    wall = seeded_wall(store)
    turn = _his_turn(store, SAID)
    keys = _day_keys(store, wall)
    assert keys == [f"{HELD_GOAL_NEW}:t:{turn}"], _held(store, wall)

    _propose(store, wall, keys, _new(TITLE, [f"t{turn}"]))

    (goal,) = _open(store)
    assert goal["title"] == TITLE and goal["cites"] == [f"t{turn}"]
    assert goal["next_step"] == STEP and goal["from"] == [{"kind": "turn", "ref": turn}]
    assert goal.get("door") == "day" and goal.get("subject") == SUBJECT
    (row,) = _ledger(store, EVENT_PROPOSED)
    assert row["minted"] == goal["id"] and row["why"] == "", row
    (mull,) = _mull_rows(store)
    assert mull["ran"] is True and mull["left"] == "goal" and TITLE in mull["detail"], mull
    #: Nothing spoke: his one turn is the only turn, and no agenda item.
    assert len(store.query("turns", limit=10)) == 1
    assert agenda.load(store, now=wall)["items"] == []
    #: The want is spent with its subject.
    assert _day_keys(store, wall + 3600.0) == []


def test_the_same_subject_twice_mints_one(store):
    """Two turns of his on one subject; the second mull proposes the same goal
    again and the nightly pass's rule refuses it by content. RED on pre-495
    code: no day door, and no duplicate rule in `_take_new`."""
    wall = seeded_wall(store)
    first = _his_turn(store, SAID)
    _propose(store, wall, _day_keys(store, wall), _new(TITLE, [f"t{first}"]))
    second = _his_turn(store, SAID_AGAIN)
    later = wall + 4 * 3600.0
    keys = _day_keys(store, later)
    assert keys == [f"{HELD_GOAL_NEW}:t:{second}"], _held(store, later)

    _propose(store, later, keys,
             _new("Learn how the Star Trek MTG starter decks are played", [f"t{second}"]))

    assert [g["title"] for g in _open(store)] == [TITLE]
    rows_ = _ledger(store, EVENT_PROPOSED)
    assert [r["why"] for r in rows_] == ["", "duplicate"], rows_
    assert rows_[1]["goals"][0]["why"] == "duplicate"
    #: The refusal drained the want too: that turn is not held again.
    assert _day_keys(store, later + 3600.0) == []


def test_a_full_set_takes_a_stronger_newcomer_and_pauses_its_weakest(store):
    """Five live goals (the cap), each touched days ago; the day's newcomer
    competes (486): it is minted and the weakest, touched longest ago, is
    paused with `displaced_by`. No count refuses it. RED on pre-495 code:
    there was no day door to enter by."""
    wall = seeded_wall(store)
    state = goals.load(store)
    olds = []
    for n, title in enumerate(["Find a good record for his evening",
                               "Learn the hockey standings this week",
                               "Make him a short poem about rain",
                               "Try a new greeting for the morning",
                               "Bring him a fact about migrating birds"], 1):
        #: BRIEF 497 (2): each its own step; the newcomer whose whole purpose
        #: is a live goal's step (the MTG lookup) would now be refused.
        g = goals.mint(state, title=title, now=wall - n * DAY,
                       next_step=f"Look up {title.lower()} online when he next sits down")
        g["cites"] = ["t1"]
        olds.append(g)
    goals.save(store, state, now=wall)
    assert len(goals.active_goals(goals.load(store))) == goals.ACTIVE_CAP
    turn = _his_turn(store, SAID)

    _propose(store, wall, _day_keys(store, wall), _new(TITLE, [f"t{turn}"]))

    after = goals.load(store)
    by_title = {g["title"]: g for g in after["goals"]}
    assert by_title[TITLE]["status"] == goals.ACTIVE
    weakest = by_title[olds[-1]["title"]]
    assert weakest["status"] == goals.PAUSED and weakest["displaced_by"]["title"] == TITLE
    assert all(by_title[g["title"]]["status"] == goals.ACTIVE for g in olds[:-1])
    (row,) = _ledger(store, EVENT_PROPOSED)
    assert row["displaced"] == 1, row


# --------------------------------------------- (2) an interest grows


def _lookup_goal(store, at: float, **extra: Any) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=at, next_step=LOOKUP)
    goal.update(extra)
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def _step(store, wall: float, goal: dict, reply: dict) -> dict:
    jobs = _jobs(store, wall, Web(page()), Gateway(reply))
    return asyncio.run(_faculty(store, wall, jobs, engine=object()).mull(
        "act", now=wall, wants=[f"{inner_life.HELD_GOAL_STEP}:{goal['id']}"]))


def _seed_interest(store, at: float, topic: str, charge: float) -> None:
    state = interests.load(store)
    state["interests"] = [{"topic": topic, "charge": charge, "last": iso(at),
                           "evidence": [], "status": "active", "meta": False}]
    interests.save(store, state, now=at)


def test_a_finding_raises_its_interests_charge(store):
    """A finding stored against the MTG goal raises the interest its subject
    belongs to by the finding's increment, with the finding's key as the
    evidence; with no interest to belong to, a weak one is minted. RED on
    pre-495 code: a finding touched no interest."""
    wall = seeded_wall(store)
    _seed_interest(store, wall, SUBJECT, 0.3)
    goal = _lookup_goal(store, wall)

    _step(store, wall, goal, {"thought": "", "done": False, "next_step": NEXT,
                              "came_to": ""})

    entry = _interest(store, SUBJECT)
    assert entry is not None and entry["charge"] == pytest.approx(0.3 + 0.15, abs=1e-3)
    key = goals.finding_key(goal["id"], 1)
    assert key in entry["evidence"] and entry.get("risen_at")
    (fed,) = _ledger(store, FED_EVENT)
    assert fed["topic"] == SUBJECT and fed["ref"] == key, fed
    #: ...and a subject no interest holds is minted weak.
    other = _lookup_goal(store, wall + 1.0, subject="matte card sleeves")
    other_state = goals.load(store)
    goals.find(other_state, goal["id"])["status"] = goals.PAUSED
    goals.save(store, other_state, now=wall + 1.0)
    _step(store, wall + 2.0, other, {"thought": "", "done": False, "next_step": NEXT,
                                     "came_to": ""})
    weak = _interest(store, "matte card sleeves")
    assert weak is not None and weak["charge"] == pytest.approx(0.15, abs=1e-3), weak


def test_a_closed_goals_interest_remains(store):
    """The goal closes with what it came to; the interest its finding fed
    stays active (and decays only as any unfed interest does), and the close
    row names it. RED on pre-495 code: the finding fed nothing, so no interest
    stood after the close."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall, subject=SUBJECT)

    _step(store, wall, goal, {"thought": "", "done": True, "next_step": "",
                              "came_to": CAME_TO, "further": ""})

    state = goals.load(store)
    assert goals.find(state, goal["id"]) is None
    entry = _interest(store, SUBJECT)
    assert entry is not None and entry["status"] == interests.ACTIVE, entry
    assert entry["charge"] == pytest.approx(0.15, abs=1e-3)
    (closed,) = _ledger(store, goals.EVENT_CLOSED)
    assert closed.get("interest") == SUBJECT, closed
    #: Unfed, it decays as now: half in a weak interest's half-life.
    assert interests.decayed_charge(entry, wall + interests.HALF_LIFE_D * DAY) == \
        pytest.approx(0.075, abs=1e-3)


# ----------------------------------------- (3) what a closed goal leaves


def test_a_follow_on_goal_cites_the_finding(store):
    """The closing pass names a further question; the mull's day want is the
    follow-on, and the goal it mints cites the finding (`f1` -> the finding's
    key) under its own id, the closed goal left archived and done. Proposing
    the closed goal again is refused. RED on pre-495 code: nothing kept the
    further question and nothing could cite a finding."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall, subject=SUBJECT)
    _step(store, wall, goal, {"thought": "", "done": True, "next_step": "",
                              "came_to": CAME_TO, "further": FURTHER})
    later = wall + 600.0
    keys = [k for k in _day_keys(store, later) if ":f:" in k]
    assert keys == [f"{HELD_GOAL_NEW}:f:{goal['id']}"], _held(store, later)

    #: The closed goal itself, proposed again, is no follow-on.
    _propose(store, later, keys, _new(MTG, ["f1"], step=FOLLOW_STEP))
    assert _open(store) == []
    assert _ledger(store, EVENT_PROPOSED)[-1]["why"] == "duplicate"
    #: The refusal spent it; a new further question would be a new want. Here
    #: the want is offered again by hand to see the follow-on minted.
    _propose(store, later + 1.0, keys, _new(FOLLOW, ["f1"], step=FOLLOW_STEP))

    (follow,) = _open(store)
    assert follow["title"] == FOLLOW and follow["cites"] == ["f1"]
    assert follow["from"] == [{"kind": "finding", "ref": goals.finding_key(goal["id"], 1)}]
    assert follow.get("follows") == goal["id"] and follow["id"] != goal["id"]
    archived = [g for g in goals.load(store)["archived"] if g["id"] == goal["id"]]
    assert len(archived) == 1 and archived[0]["status"] == goals.DONE
    assert archived[0].get("followed_by") == follow["id"]
    assert [k for k in _day_keys(store, later + 3600.0) if ":f:" in k] == []


# ------------------------------------------------ the hot-loop bound


class _UnreachableJobs:
    """The step faculty, always due, whose every proposal reaches no tier."""

    def __init__(self) -> None:
        self.asked = 0

    def goal_step_due(self, now: float):
        return True, "", 0.0

    async def run_goal_propose(self, want: str, **_k: Any):
        self.asked += 1
        return {"outcome": reflective.UNREACHABLE, "skipped": reflective.UNREACHABLE}


def _hour(store, wall: float, faculty: inner_life.InnerLife) -> list[dict]:
    price = moment_mod.RUNG_COST[rows.RUNG_MULL]
    for tick in range(0, 3600):
        at = wall + tick
        held = _held(store, at)
        if sum(v for _k, v in held) >= price:
            asyncio.run(faculty.mull("act", now=at, wants=[k for k, v in held if v > 0.0]))
    return _mull_rows(store)


@pytest.mark.parametrize("arm", ["refused", "unreachable"])
def test_an_hour_of_one_second_ticks_writes_a_bounded_handful_of_mull_rows(store, arm):
    """A day want whose every proposal is refused (the model proposes the live
    goal again) or reaches no tier: a simulated hour of one-second ticks at
    the gate's own price for the mull writes a bounded handful of mull rows,
    not one a second. The refusal spends the subject; the unreachable tier
    leaves the attempt's pressure. RED on pre-495 code: no day want, so no
    row at all (the arm's `>= 1`)."""
    wall = seeded_wall(store)
    state = goals.load(store)
    #: A step that tells him (the agenda's, 441), so the live goal holds no
    #: step want of its own and the hour measures the day want alone.
    live = goals.mint(state, title=TITLE, now=wall, next_step=NEXT)
    live["cites"] = ["t1"]
    goals.save(store, state, now=wall)
    assert _held(store, wall) == []
    turn = _his_turn(store, SAID)
    if arm == "refused":
        jobs: Any = _jobs(store, wall, Web(), Gateway(
            *[_new(TITLE, [f"t{turn}"]) for _ in range(3600)]))
    else:
        jobs = _UnreachableJobs()
    faculty = _faculty(store, wall, jobs)

    mulls = _hour(store, wall, faculty)

    day = [m for m in mulls if any(w.startswith(f"{HELD_GOAL_NEW}:") for w in m["wants"])]
    assert 1 <= len(day) <= 5, (len(day), mulls[:2])
    assert len(mulls) <= 5, len(mulls)
    assert len(_open(store)) == 1
