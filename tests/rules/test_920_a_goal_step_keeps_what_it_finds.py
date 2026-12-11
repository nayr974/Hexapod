"""BRIEF 920: a goal step keeps what it finds (personality.md 4.2, 6.1).

12-02..08 on gx10-1: 38 of 46 goal lookups found nothing. Six wrote a sourced
DETAIL or RESOLVE that `tagged_to` threw away because the pass filed it on
another curiosity ("battery specs he considers enough": four searches, eight
fetches, a DETAIL citing docs.pollen-robotics.com filed on
"what-runtime-does-ryan-consider-enough"); twenty were web steps about him,
his room or the robot, where no search is possible; six were cut by the
plain 120 s pass deadline.

(a) the reading pass run for a goal carries the goal's id, and each sourced
line of that run is the goal's finding whatever curiosity it was tagged to
(it is still filed there); an unsourced line is still refused; another
goal's run is none of this goal's.
(b) a web step about him is written as a recall (`right_kind`), and a web step
whose pass made no search is not an attempt: the goal is asked once for a
step of another kind.
(c) a goal step's pass runs under the reading budget (600 s, 16), and a pass
its deadline cut keeps the sourced lines it had already written.

Each test is red on its own assertion against the pre-920 tree: names 920
adds are read through `getattr` with their literal behind them.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import deliver, inner_life, reflective, route_effects
from brain.store import Store

from mind import goals, residents
from tests.rules.test_465_an_inner_life_pass_thinks_it_does_not_answer import mind_with

GOAL = "battery specs he considers enough"
OTHER_Q = "What runtime does Ryan consider enough for the robot?"
WEB_STEP = "Search the web for the robot's battery specs and runtime, then tell him."
FOUND = ("The Reachy Mini wireless runs on a battery rated for about two hours of "
         "ordinary use.")
URL = "https://docs.pollen-robotics.com/reachy-mini/battery"
UNSOURCED = "It probably lasts long enough for an evening."
NEXT = "Tell him the battery runs about two hours, when he next sits at the desk."
FINDINGS = goals.FINDINGS_FIELD
NOT_WEB = getattr(reflective, "NOT_WEB", "not a web step")
NOT_WEB_FIELD = getattr(goals, "NOT_WEB_FIELD", "not_web")


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-920.db") as handle:
        yield handle


def _goal(store, at: float, title: str = GOAL, step: str = WEB_STEP) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=at, next_step=step)
    assert goal is not None and goal["next_step"] == step
    goals.save(store, state, now=at)
    return goal


def _live(store, goal: dict) -> dict:
    found = goals.find(goals.load(store), goal["id"])
    assert found is not None
    return found


class Gateway:
    """Tier B, stubbed: `complete_json` answers from a queue."""

    def __init__(self, *replies: dict) -> None:
        self.replies = list(replies)
        self.calls: list[Any] = []

    async def complete_json(self, request):
        self.calls.append(request)
        return self.replies.pop(0) if self.replies else None


def _jobs(store, wall: float, reader: Any, gateway: Gateway) -> reflective.ReflectiveJobs:
    loop = SimpleNamespace(store=store, now=lambda: wall, gateway=gateway,
                           held=lambda: False, holder=lambda: "", inner_life=reader)
    return reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(relief=True))


def _details(store, key: str) -> list[dict]:
    got = store.get("state", key)
    return list(((got or {}).get("json") or {}).get("details") or [])


def _pass_rows(store) -> list[dict]:
    rows = [r["json"] for r in store.query("ledger", order="id asc")]
    return [r for r in rows if isinstance(r, dict) and "timeout_s" in r]


# ------------------------------------------- (a) the goal keeps its own run


def test_the_battery_specs_detail_filed_on_another_curiosity_is_the_goals_finding(store):
    """The live case: the goal's own pass writes a sourced DETAIL tagged to
    another live curiosity. Through the step faculty's route and the real
    inner-life pass, it is the goal's finding and still filed where tagged."""
    wall = time.time()
    other = route_effects.note_curiosity(store, OTHER_Q, now=wall - 600.0, why="inner_life",
                                         rests_on="guess")
    assert other
    goal = _goal(store, wall - 300.0)
    loop, _gw = mind_with(store, f"DETAIL {other} | {FOUND} | {URL}\n"
                                 "THOUGHT Two hours is what it has. [rests: guess]")
    reader = inner_life.InnerLife(loop)
    gateway = Gateway({"thought": "worth telling", "done": False, "next_step": NEXT,
                       "came_to": ""})

    out = asyncio.run(_jobs(store, wall, reader, gateway).run_goal_daily_step(
        goal["id"], by="mull"))

    assert out.get("advanced") is True, out
    (finding,) = _live(store, goal)[FINDINGS]
    assert FOUND in finding["text"] and finding["sources"] == [URL], finding
    #: still filed where its tag said, as before
    assert any(FOUND in str(d.get("text")) for d in _details(store, other))


def test_an_unsourced_line_of_the_goals_own_run_is_still_refused(store):
    """The same run carries a sourced line and an unsourced one: the finding
    holds the sourced line only."""
    wall = time.time()
    goal = _goal(store, wall - 300.0)
    out = goals.record_lookup(store, goal["id"], {
        "run_id": "r-920", "goal": goal["id"], "found": [
            {"kind": "DETAIL", "key": "curiosity.what-runtime", "text": FOUND,
             "source": URL, "filed": "curiosity.what-runtime",
             "filed_question": OTHER_Q},
            {"kind": "DETAIL", "key": "curiosity.what-runtime", "text": UNSOURCED,
             "source": "", "filed": "curiosity.what-runtime",
             "filed_question": OTHER_Q}]}, now=wall)
    assert out.get("advanced") is True, out
    (finding,) = _live(store, goal)[FINDINGS]
    assert finding["sources"] == [URL] and UNSOURCED not in finding["text"], finding


def test_two_goals_passes_each_keep_only_their_own_runs_lines(store):
    """Goal A's pass wrote a line whose words carry goal B's title. A keeps it
    (its own run); B, handed A's run, keeps nothing."""
    wall = time.time()
    a = _goal(store, wall - 400.0, title="the robot's battery runtime")
    b = _goal(store, wall - 300.0, title="synth patches he likes best",
              step="Search the web for classic analog synth patches, then tell him.")
    run_a = {"run_id": "r-a", "goal": a["id"], "found": [
        {"kind": "DETAIL", "key": "synth patches he likes best", "text": FOUND,
         "source": URL, "filed": "", "filed_question": ""}]}
    out_b = goals.record_lookup(store, b["id"], run_a, now=wall)
    assert out_b.get("advanced") is False, out_b
    out_a = goals.record_lookup(store, a["id"], run_a, now=wall + 1.0)
    assert out_a.get("advanced") is True, out_a
    assert not (_live(store, b).get(FINDINGS) or [])


# ------------------------------------- (b) a step of a kind that can answer


class NoSearch:
    """The reading pass of a web step about him: it ran, and made no search."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def mull(self, why: str = "", *, topic: str = "", now: float | None = None,
                   goal: str = "", **_k: Any) -> dict:
        self.calls.append({"topic": topic, "goal": goal})
        return {"run_id": "r-920-none", "found": [], "goal": goal, "web_reads": 0,
                "searched_empty": [], "unread": []}


def test_a_web_step_that_searched_nothing_is_not_counted_and_the_goal_is_asked_for_another_kind(
        store):
    wall = time.time()
    goal = _goal(store, wall - 300.0)
    jobs = _jobs(store, wall, NoSearch(), Gateway())

    out = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="mull"))

    #: not an attempt: no attempt stamped, the goal not rested as fruitless
    assert out.get("outcome") == NOT_WEB, out
    state = residents.load_reflective(store)
    assert residents.last_attempt(state, goals.STEP_NAME) is None
    live = _live(store, goal)
    assert not live.get(goals.FRUITLESS_AT_FIELD)
    #: asked once for a step of another kind: stepless, the ask due, and told why
    assert live["next_step"] == "" and live.get(NOT_WEB_FIELD)
    assert goals.step_askable(live, wall)
    asked = goals._write_step_pass(store, live, by="mull").user
    assert "recall" in asked and "question for him" in asked and WEB_STEP in asked
    #: a web answer again is not kept; a recall is
    again = goals.record_first_step(store, goal["id"], WEB_STEP, now=wall + 1.0)
    assert again["step_written"] is False, again
    _goal_state = goals.load(store)
    held = goals.find(_goal_state, goal["id"])
    held[NOT_WEB_FIELD] = {"step": WEB_STEP}
    goals.save(store, _goal_state, now=wall + 2.0)
    recall = "Recall what he said about the battery, when he next sits at the desk."
    kept = goals.record_first_step(store, goal["id"], recall, now=wall + 3.0)
    assert kept["step_written"] is True and goals.own_kind(kept["step"]) == goals.OWN_RECALL


def test_a_web_step_about_what_he_considers_is_written_as_a_recall():
    """The step faculty's choice is held in code: a web step about him is
    rewritten to a recall before it is stored."""
    step = "Search the web for the battery specs he considers enough for a day."
    assert goals.own_kind(step) == goals.OWN_WEB
    _again, kind, was = goals.right_kind(step)
    assert (kind, was) == (goals.OWN_RECALL, goals.OWN_WEB)
    #: the world's own questions stay web steps
    world = "Search the web for the Reachy Mini battery capacity in mAh."
    assert goals.right_kind(world)[1] == goals.OWN_WEB


# ------------------------------------------------- (c) the reading budget


def test_a_goal_steps_pass_has_the_reading_budget(store):
    """The goal's own pass runs under 600 s and the engine's 16, whatever the
    room's readings say (the test store has no scene row: not quiet)."""
    wall = time.time()
    goal = _goal(store, wall - 300.0)
    loop, _gw = mind_with(store, f"DETAIL {goal['id']} | {FOUND} | {URL}")
    reader = inner_life.InnerLife(loop)
    asyncio.run(_jobs(store, wall, reader, Gateway()).run_goal_daily_step(
        goal["id"], by="mull"))
    (row,) = _pass_rows(store)
    assert row["timeout_s"] == inner_life.PASS_TIMEOUT_RESEARCH_S == 600.0, row
    assert row["max_tool_calls"] == 16, row


def test_a_pass_cut_at_its_budget_keeps_the_lines_written_before_the_cut(store,
                                                                       monkeypatch):
    """The deadline falls mid-run: no terminal, no assistant turn. What the
    model had written is the engine's; its whole sourced lines are kept, the
    line it was inside and the unfinished rest are not."""
    wall = time.time()
    other = route_effects.note_curiosity(store, OTHER_Q, now=wall - 600.0, why="inner_life",
                                         rests_on="guess")
    loop, _gw = mind_with(store, "THOUGHT nothing yet")
    written = (f"DETAIL {other} | {FOUND} | {URL}\n"
               "WONDER whether he charges it overnight? [rests: guess]\n"
               f"DETAIL {other} | and the charger takes")
    monkeypatch.setattr(loop.engine, "written_so_far", lambda run_id: written,
                        raising=False)
    real = deliver.await_terminal

    async def cut(store_, run_id, *, timeout_s, **k):
        done = await real(store_, run_id, timeout_s=timeout_s, **k)
        return deliver.RunOutcome(run_id=run_id, state="PENDING", text="", ms=done.ms)

    monkeypatch.setattr(deliver, "await_terminal", cut)
    trigger = inner_life.topic_trigger(GOAL, "goal step")
    got = asyncio.run(inner_life.InnerLife(loop)._pass(trigger, now=wall, research=True))

    assert [f["text"] for f in got["found"]] == [FOUND], got["found"]
    assert any(FOUND in str(d.get("text")) for d in _details(store, other))
    assert not got.get("wondered"), got.get("wondered")
