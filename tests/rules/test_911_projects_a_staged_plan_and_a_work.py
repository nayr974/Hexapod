"""BRIEF 911 (projects, P1): a goal of kind `project` carries a staged plan and
a work on its subject's page, and a step works the current stage.

Decision 385 ("Self-fulfillment. Creative pieces, learning, researching
something it's personally interested in"), amended by decision 386 ("there
should be a increasing friction the more projects it has so effectively it only
ever carries 1-5"). Design `docs/research/projects-design-2026-12-09.md`
sections 2, 3 and 9.

The model is scripted at the TRANSPORT (`relief_bench`): the real client, the
real reflective harness, every rule the code's.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from brain.context import blocks
from brain.store import Store

from mind import goals, interests, page_cards, pages, projects
from tests.rules import pages_harness as H
from tests.rules import relief_bench

SUBJECT = "Tide pools"
OTHER = "Sea glass"
DAY_S = 86400.0

FOUR = [
    {"what": "Write down what I already know about tide pool animals",
     "done_when": "a list of at least five animals with one line each"},
    {"what": "Compare how three of them survive the low tide",
     "done_when": "three animals compared on water, heat and hiding"},
    {"what": "Draft a short field guide page from the comparison",
     "done_when": "a draft page of about two hundred words exists"},
    {"what": "Revise the field guide page into its finished form",
     "done_when": "the finished page reads cleanly start to end"},
]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "projects-911.db") as handle:
        yield handle


class _Mind:
    """The loop's stand-in the reflective faculties are wired onto."""

    def __init__(self, store: Any, at: float) -> None:
        self.store = store
        self.clock = {"t": at}
        self._hold = None

    def now(self) -> float:
        return self.clock["t"]

    def held(self) -> bool:
        return False

    def holder(self) -> str:
        return ""


def _page(store: Any, subject: str, at: float) -> dict:
    seed = H.his_turn(store, f"tell me about {subject.lower()}")
    state = interests.load(store)
    interests.touch(state, subject, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), subject)
    page = pages.empty_page(entry[interests.ID_FIELD], name=subject)
    pages.save_page(store, page, now=at)
    return page


def _project_goal(store: Any, subject: str, at: float, *, title: str = "",
                  stages: list[dict] | None = None, kind: str = "project",
                  origin: str = "self") -> dict:
    state = goals.load(store)
    made = goals.mint(state, title=title or f"Make a field guide to {subject.lower()}",
                      now=at, kind=kind, origin=origin,
                      motivation="I keep wondering how they live",
                      next_step="Write down what I already know")
    assert made is not None
    made[goals.SUBJECT_FIELD] = subject
    if stages is not None:
        made[projects.STAGES_FIELD] = [{**s, "state": projects.OPEN} for s in stages]
    goals.save(store, state, now=at)
    return made


def _jobs(store: Any, at: float, *replies: dict) -> tuple[Any, list[dict], _Mind]:
    transport, sent = relief_bench.engine(*replies)
    mind = _Mind(store, at)
    jobs = relief_bench.wire(mind, transport)
    return jobs, sent, mind


def _goal(store: Any, ident: str) -> dict:
    got = goals.find(goals.load(store), ident)
    assert got is not None
    return got


def _rows(store: Any, source: str, event: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": source}, order="id")
            if (r.get("json") or {}).get("event") == event]


def _user(body: dict) -> str:
    return next(m["content"] for m in body["messages"] if m["role"] == "user")


def _plan_pass(goal_id: str, *, kept: list | None = None, replan: bool = False
               ) -> projects.PlanPass:
    return projects.PlanPass(system="s", user="u", goal_id=goal_id, by="test",
                             replan=replan, kept=list(kept or []))


# --------------------------------------------------------------- (a) the plan


def test_A_PROJECT_STARTED_HAS_A_PLAN_OF_3_TO_7_STAGES_each_with_a_done_when(store):
    """The goal step on an unstarted project of its own is ONE Tier A JSON
    call, shown its own interests first, whose 3-7 stages become the plan.
    MUTATION: drop `_project_route` from `run_goal_daily_step` (an ordinary
    Tier B step is taken, no stages)."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at)
    jobs, sent, _ = _jobs(store, at, {"thought": "Yes, this.", "stages": FOUR})
    out = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert out.get("planned") is True, out
    assert len(sent) == 1 and sent[0]["model"] == "tier-a"
    assert sent[0]["max_tokens"] == projects.PLAN_MAX_TOKENS
    user = _user(sent[0])
    assert user.index("What you are interested in") < user.index("The project:")
    got = _goal(store, goal["id"])
    stages = got[projects.STAGES_FIELD]
    assert projects.PLAN_MIN <= len(stages) <= projects.PLAN_MAX == 7
    assert all(s["done_when"] and s["state"] == projects.OPEN for s in stages)
    assert projects.is_project(got) and got["next_step"] == FOUR[0]["what"]
    assert _rows(store, goals.LEDGER_SOURCE, projects.EVENT_PLANNED)[0]["stages"] == stages


def test_A_HANDS_ON_STAGE_IS_REFUSED(store):
    """482's check on each stage: one that needs hands is dropped with its
    reason, the rest kept. MUTATION: drop `needs_hands` from `stage_refusal`."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at)
    hands = {"what": "Pick up the field guide book on the shelf and read its tide chapter",
             "done_when": "the tide chapter's main points are written down"}
    out = projects.apply_plan(store, at, {"thought": "", "stages": [*FOUR[:3], hands]},
                              _plan_pass(goal["id"]))
    assert out["planned"] is True and out["stages"] == 3
    assert all("shelf" not in s["what"] for s in _goal(store, goal["id"])["stages"])
    row = _rows(store, goals.LEDGER_SOURCE, projects.EVENT_PLANNED)[0]
    assert row["refused_stages"][0]["why"] == "needs hands"


def test_A_TWO_STAGE_PLAN_LEAVES_AN_ORDINARY_GOAL(store):
    """Fewer than three real stages is not a project: no stages, the reason on
    the goal and a row, and it is not asked again. MUTATION: PLAN_MIN = 2."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at)
    out = projects.apply_plan(store, at, {"thought": "", "stages": FOUR[:2]},
                              _plan_pass(goal["id"]))
    assert out["planned"] is False
    got = _goal(store, goal["id"])
    assert not projects.is_project(got) and not got.get(projects.STAGES_FIELD)
    assert got[projects.PLAN_TRIED_FIELD]["why"].startswith("2 real stage")
    assert not projects.needs_plan(got)
    assert projects.route(store, goal["id"], at + 60.0) == ""


def test_A_PROJECT_ABOUT_HIS_ERRAND_IS_NOT_SELF_STARTED(store):
    """A `project` citing only his turns stays an ordinary goal (385, 3)."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, origin="pass")
    state = goals.load(store)
    goals.find(state, goal["id"])[goals.FROM_FIELD] = [{"kind": goals.CITE_TURN, "ref": "1"}]
    goals.save(store, state, now=at)
    assert projects.route(store, goal["id"], at) == ""
    state = goals.load(store)
    goals.find(state, goal["id"])[goals.FROM_FIELD] = [{"kind": goals.CITE_INTEREST,
                                                        "ref": SUBJECT}]
    goals.save(store, state, now=at)
    assert projects.route(store, goal["id"], at) == projects.PLAN_NAME


# --------------------------------------------------------------- (c) the step


def test_A_STEP_WRITES_A_PAGE_WORK_ROW_and_ticks_the_stage_only_when_judged_done(store):
    """One act (Tier B), its words on the page's work, then ONE judgement on
    what it wrote: `not yet` leaves the stage, `done` ticks it and the next
    stage is current. MUTATION: tick on any verdict in `_judged`."""
    at = H.wall(store)
    page = _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, stages=FOUR)
    jobs, sent, mind = _jobs(
        store, at,
        {"thought": "start", "added": "Anemones, hermit crabs.", "sources": [],
         "revises": False},
        {"verdict": "not yet", "why": "two animals, not five"},
        {"thought": "more", "added": "Anemone: holds water. Hermit crab: hides. "
         "Limpet: clamps. Sea star: grips. Barnacle: shuts.", "sources": [],
         "revises": True},
        {"verdict": "done", "why": "five animals, a line each"})
    first = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert first["advanced"] and first["judged"]["verdict"] == "not yet", first
    held = pages.load_page(store, page["id"])
    assert [w["n"] for w in projects.work_of(held)] == [1]
    assert _goal(store, goal["id"])["stages"][0]["state"] == projects.OPEN
    assert [b["model"] for b in sent] == ["tier-b", "tier-b"]
    assert "Anemones, hermit crabs." in _user(sent[1])
    mind.clock["t"] += 60.0
    second = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert second["judged"]["verdict"] == "done", second
    got = _goal(store, goal["id"])
    assert got["stages"][0]["state"] == projects.DONE
    assert projects.current(got)[0] == 1 and got["next_step"] == FOUR[1]["what"]
    work = projects.work_of(pages.load_page(store, page["id"]))
    assert [w["n"] for w in work] == [1, 2]
    assert work[0]["superseded_by"] == 2 and work[1]["supersedes"] == 1
    rows = H.events(store, projects.EV_WORK)
    assert [r["n"] for r in rows] == [1, 2] and rows[0]["stage"] == 0


def test_A_REPLAN_KEEPS_THE_OLD_PLAN_and_the_done_stages(store):
    """`replan` with its reason: the next step is the plan call, the old plan
    is kept whole in the goal's plan log, the done stage stays ahead of the
    new ones. MUTATION: drop the `PLAN_LOG_FIELD` append in `_write_plan`."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, stages=FOUR)
    new = [{"what": "Write how the tide clock sets their day",
            "done_when": "one paragraph on the tide's timing exists"},
           {"what": "Draft the guide page around the tide clock",
            "done_when": "a draft page of about two hundred words exists"}]
    jobs, sent, mind = _jobs(
        store, at,
        {"thought": "", "added": "Five animals listed.", "sources": [], "revises": False},
        {"verdict": "done", "why": "five listed"},
        {"thought": "", "added": "Comparing them, the tide is the real story.",
         "sources": [], "revises": False},
        {"verdict": "replan", "why": "the tide's timing matters more than the animals"},
        {"thought": "", "stages": new})
    asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    mind.clock["t"] += 60.0
    out = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert out["judged"]["verdict"] == "replan"
    assert _goal(store, goal["id"])[projects.REPLAN_FIELD]["why"].startswith("the tide")
    mind.clock["t"] += 60.0
    planned = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert planned["planned"] is True and planned["replan"] is True, planned
    assert sent[-1]["model"] == "tier-a" and "replan" in _user(sent[-1])
    got = _goal(store, goal["id"])
    assert [s["what"] for s in got["stages"]] == [FOUR[0]["what"], *(s["what"] for s in new)]
    assert got["stages"][0]["state"] == projects.DONE
    old = got[projects.PLAN_LOG_FIELD]
    assert len(old) == 1 and [s["what"] for s in old[0]["stages"]] == [s["what"] for s in FOUR]
    assert old[0]["why"].startswith("the tide") and not got.get(projects.REPLAN_FIELD)


def test_PROGRESS_EQUALS_STAGES_DONE_and_the_model_cannot_set_it(store):
    """MUTATION: drop the project guard in `goals.apply_update`."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, stages=FOUR)
    state = goals.load(store)
    g = goals.find(state, goal["id"])
    g["stages"][0]["state"] = projects.DONE
    goals.save(store, state, now=at)
    state = goals.load(store)
    g = goals.find(state, goal["id"])
    goals.apply_update(state, g, {"progress_delta": 0.3, "progress_note": "went well"},
                       now=at)
    assert projects.progress(g) == 1
    assert g["progress"] == 0.0  # the model's delta is not applied to a project


def test_AN_ORDINARY_GOALS_STEP_IS_UNCHANGED(store):
    """A practice goal's day step: one Tier B pass, its words on the log, no
    work row, no judgement."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, kind="practice")
    jobs, sent, _ = _jobs(store, at, {"thought": "ok", "text": "Wrote three animals down."})
    out = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert out["advanced"] is True and "judged" not in out
    assert len(sent) == 1 and sent[0]["model"] == "tier-b"
    assert goals.STEPPED_PREFIX + "Wrote three animals down." in [
        e["note"] for e in _goal(store, goal["id"])["log"]]
    assert H.events(store, projects.EV_WORK) == []


def test_TWO_PROJECTS_EACH_WRITE_ONLY_THEIR_OWN_PAGES_WORK(store):
    at = H.wall(store)
    a = _page(store, SUBJECT, at)
    b = _page(store, OTHER, at)
    ga = _project_goal(store, SUBJECT, at, stages=FOUR)
    gb = _project_goal(store, OTHER, at, stages=FOUR)
    jobs, _sent, mind = _jobs(
        store, at,
        {"thought": "", "added": "Tide pool notes.", "sources": [], "revises": False},
        {"verdict": "not yet", "why": "more"},
        {"thought": "", "added": "Sea glass notes.", "sources": [], "revises": False},
        {"verdict": "not yet", "why": "more"})
    asyncio.run(jobs.run_goal_daily_step(ga["id"], by="test"))
    mind.clock["t"] += 60.0
    asyncio.run(jobs.run_goal_daily_step(gb["id"], by="test"))
    wa = projects.work_of(pages.load_page(store, a["id"]))
    wb = projects.work_of(pages.load_page(store, b["id"]))
    assert [(w["goal"], w["added"]) for w in wa] == [(ga["id"], "Tide pool notes.")]
    assert [(w["goal"], w["added"]) for w in wb] == [(gb["id"], "Sea glass notes.")]


def test_THE_CARD_AND_THE_TURNS_PAGE_SECTION_ARE_BYTE_EQUAL_with_and_without_work(store):
    """MUTATION: have `write_work` add a `doing` line to the card."""
    at = H.wall(store)
    page = _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at, stages=FOUR)
    raw = pages.load_page(store, page["id"])
    raw.update(gist="Small worlds the tide leaves.", summary="Pools on rock shelves.",
               card_at=at, rev=1, short={"summary": "Pools on rock shelves.",
                                          "known": ["anemones live there"]})
    pages.save_page(store, raw, now=at)
    before = pages.load_page(store, page["id"])
    card, section = page_cards.render_card(before), blocks.render_page_on_turn(before, room=400)
    assert card and section
    assert projects.write_work(store, page["id"], goal_id=goal["id"], stage=0,
                               what=FOUR[0]["what"], added="Anemones, crabs.", now=at + 1)
    after = pages.load_page(store, page["id"])
    assert projects.work_of(after)
    assert page_cards.render_card(after) == card
    assert blocks.render_page_on_turn(after, room=400) == section
    for k in ("gist", "summary", "short", "known", "dirty", "rev", "card_at"):
        assert json.dumps(after.get(k)) == json.dumps(before.get(k)), k


# ------------------------------------------------------- 386: the friction


def _active(store: Any, at: float, n: int) -> list[dict]:
    return [_project_goal(store, f"{SUBJECT} {i}", at, title=f"Project number {i}",
                          stages=FOUR) for i in range(n)]


def test_WITH_NO_PROJECT_A_START_CLEARS_AT_THE_ORDINARY_WANT(store):
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at)
    check = projects.start_check(goals.load(store), goal, at)
    assert check["held"] == 0 and check["want"] == projects.START_WANT and check["go"]
    assert projects.route(store, goal["id"], at) == projects.PLAN_NAME


def test_WITH_FOUR_ACTIVE_THE_SAME_WANT_DOES_NOT_START_A_FIFTH_and_a_much_higher_one_does(
        store):
    at = H.wall(store)
    _page(store, SUBJECT, at)
    _active(store, at, 4)
    fresh = _project_goal(store, SUBJECT, at, title="A fresh one")
    assert projects.route(store, fresh["id"], at) == ""
    old = _project_goal(store, SUBJECT, at - 30 * DAY_S, title="One it has wanted a month")
    check = projects.start_check(goals.load(store), old, at)
    assert check["held"] == 4 and check["want"] > 10 * projects.START_WANT
    assert projects.route(store, old["id"], at) == projects.PLAN_NAME


def test_FINISHING_ONE_LOWERS_THE_BAR(store):
    at = H.wall(store)
    _page(store, SUBJECT, at)
    held = _active(store, at, 4)
    waiting = _project_goal(store, SUBJECT, at - 4 * DAY_S, title="Waited four days")
    assert projects.route(store, waiting["id"], at) == ""
    state = goals.load(store)
    goals.find(state, held[0]["id"])["status"] = goals.DONE
    goals.save(store, state, now=at)
    assert projects.start_check(goals.load(store), waiting, at)["held"] == 3
    assert projects.route(store, waiting["id"], at) == projects.PLAN_NAME


def test_THE_REFUSAL_ROW_NAMES_THE_FRICTION_AND_THE_NUMBER_HELD(store):
    at = H.wall(store)
    _page(store, SUBJECT, at)
    _active(store, at, 4)
    fresh = _project_goal(store, SUBJECT, at, title="A fresh one")
    assert projects.route(store, fresh["id"], at) == ""
    assert projects.route(store, fresh["id"], at + 60.0) == ""
    rows = _rows(store, goals.LEDGER_SOURCE, projects.EVENT_START_HELD)
    assert len(rows) == 1, rows  # once per number held, not every mull
    assert rows[0]["held"] == 4 and rows[0]["friction"] == projects.friction(4) == 9.0
    assert "friction 9" in rows[0]["why"] and "4 project(s) held" in rows[0]["why"]
