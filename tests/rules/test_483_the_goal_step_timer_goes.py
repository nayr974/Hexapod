"""BRIEF 483: the goal step's 600 s timer goes, and the views stop before the store.

`personality.md` section 4 (the inner life: goals) and section 8 (the gate),
decisions 83 and 187 (Ryan: "no hard limits just pressure gates"). Three arms,
each seen to fail on the pre-483 tree (origin/main 819b1dcb):

1. Two goal steps for DIFFERENT goals inside 600 s both run. RED pre-483: the
   second mull met `goal_step_due`'s 600 s refractory and stepped nothing.
2. A goal stepped a moment ago is not stepped again by the next mull, and it
   is not a timer that stops it: the step faculty is DUE. RED pre-483: the
   faculty was not due (the refractory), which is the timer this brief removes.
3. A shutdown renders no view after the store has closed. RED pre-483: on
   gx10-1's restart of 2026-11-15 00:51:09Z the old brain logged "views:
   STORY.md could not be rendered" (`sqlite3.ProgrammingError: Cannot operate
   on a closed database`): `stop.store` closed the db under a render a store
   write's hook had started.

EVERY INSTANT IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS). Every store is a
real `Store` under tmp_path, never the live one. The model is reached through
the real client over `httpx.MockTransport` (`relief_bench`).
"""

from __future__ import annotations

import asyncio
import logging
import threading

import pytest
from brain.app import Brain, Config
from brain.context import views as views_mod
from brain.mind_loop import inner_life
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import epoch

from mind import goals
from tests.rules import relief_bench
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_inner_life_research import ScriptedGateway

BIRDS = "Learn the birds that come to his feeder"
BIRDS_STEP = "Read about the five most common feeder birds in his region"
DECKS = "Engage with the unboxed Star Trek MTG starter set"
DECKS_STEP = "Read about how a first game of the starter set is played"
OLD_REFRACTORY_S = 600.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-483.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": "mood", "json": {"event": "bench.483.seed"}},
                 writer="test.483")
    at = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert at is not None
    return float(at)


def _loop(store, clock: dict, *replies: dict, passes: int = 4):
    engine = RunEngine(store=store, gateway=ScriptedGateway(*["DETAIL x | y | z"] * passes),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    transport, sent = relief_bench.engine(*replies)
    jobs = relief_bench.wire(loop, transport)
    return inner_life.InnerLife(loop), jobs, sent


# ------------------------------------------------- (1) two goals, one minute


def test_two_goal_steps_for_different_goals_inside_600_s_both_run(store):
    """Two goals of the nightly pass, each with a doable step. The first mull
    steps one; a later mull steps the OTHER. RED pre-483: the second mull was
    inside the 600 s refractory and stepped nothing. BRIEF 590 (planning's
    ruling): stepping is one pressure over the set, so a mull sixty seconds
    later steps nothing, and the mull after the shared pressure clears
    (`goals.SET_STEP_HL_S`, pressure and not a refractory) steps the other."""
    wall = seeded_wall(store)
    for title, step in ((BIRDS, BIRDS_STEP), (DECKS, DECKS_STEP)):
        state = goals.load(store)
        assert goals.mint(state, title=title, now=wall, next_step=step) is not None
        goals.save(store, state, now=wall)
    clock = {"t": wall}
    faculty, _jobs, sent = _loop(
        store, clock, {"thought": "Birds.", "text": "Read about chickadees."},
        {"thought": "Decks.", "text": "Worked out the red deck is the faster one."})

    first = asyncio.run(faculty.mull("act", now=clock["t"]))
    clock["t"] += 60.0
    assert clock["t"] - wall < OLD_REFRACTORY_S
    held = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert not held.get("goal_step"), held
    clock["t"] = wall + goals.SET_STEP_HL_S + 60.0
    second = asyncio.run(faculty.mull("act", now=clock["t"]))

    assert first.get("goal_step", {}).get("advanced") is True, first
    assert second.get("goal_step", {}).get("advanced") is True, second
    stepped = {first["goal_step"]["goal"], second["goal_step"]["goal"]}
    assert len(stepped) == 2, "two different goals were stepped"
    assert len(sent) == 2


# ------------------------------------------- (2) not twice, and not by a timer


def test_a_goal_stepped_a_moment_ago_is_not_stepped_again_by_the_next_mull(store):
    """An open enrichment goal with four steps and nothing else to work. The
    first mull steps it; the next mull, a moment later, does NOT, though the
    step faculty is due: the mull's own record (its last mull that ran stepped
    this goal) moves it to its next want. The mull after that, its last mull
    having been about something else, steps it again. RED pre-483: the step
    faculty was not due a moment later (the 600 s refractory)."""
    wall = seeded_wall(store)
    made = goals.create_enrichment(store, choice="make", title="a poem", why="",
                                   plan=["the feeling", "a draft", "another draft",
                                         "a revision"], now=wall)
    clock = {"t": wall}
    faculty, jobs, sent = _loop(store, clock,
                                *[{"thought": "On.", "text": f"part {n}"} for n in range(4)])

    first = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert first.get("goal_step", {}).get("advanced") is True, first
    clock["t"] += 30.0
    due, why_not, _left = jobs.goal_step_due(clock["t"])
    assert due is True, f"a timer still holds the step: {why_not}"
    second = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert not second.get("goal_step"), second
    assert len(sent) == 1, "the goal was stepped twice running"
    assert len(goals.find(goals.load(store), made["id"])["steps"]) == 1

    clock["t"] += 30.0
    third = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert third.get("goal_step", {}).get("advanced") is True, third
    assert len(sent) == 2


# --------------------------------------------- (3) the views stop first


def test_a_shutdown_renders_no_view_after_the_store_has_closed(tmp_path, monkeypatch,
                                                                caplog):
    """A store write in a worker thread fires the views' hook, and its render
    is inside the mind views when the brain stops. RED pre-483: `stop()`
    closed the store under it and the next view's read raised "Cannot operate
    on a closed database" ("views: STORY.md could not be rendered", gx10-1
    2026-11-15 00:51:09Z). Now the views stop first: the render in flight
    finishes on an open store, and a write after that renders nothing."""
    store = Store.open(tmp_path / "bench-483-views.db")
    views = views_mod.RenderedViews.for_store(store, tmp_path / "views", debounce_s=0.0)
    views.register()
    brain = Brain(Config())
    brain.store, brain.views = store, views

    entered, release = threading.Event(), threading.Event()
    first_name = views_mod.MIND_VIEWS[0][2]
    real = views_mod._MIND_RENDERERS[first_name]

    def held(row, **kw):
        entered.set()
        release.wait(5.0)
        return real(row, **kw)

    monkeypatch.setitem(views_mod._MIND_RENDERERS, first_name, held)
    writer = threading.Thread(target=lambda: store.set(
        "state", "mind.bench483", {"json": {"n": 1}}, writer="test.483"))

    async def run() -> None:
        writer.start()
        assert await asyncio.to_thread(entered.wait, 5.0), "the render never started"
        threading.Timer(0.3, release.set).start()
        await brain.stop()

    with caplog.at_level(logging.INFO, logger="brain.context.views"):
        asyncio.run(run())
        writer.join(5.0)
    assert not writer.is_alive()
    assert "could not be rendered" not in caplog.text, caplog.text
    assert views.failures == 0
    rendered = views.renders
    views.on_write("state", "mind.bench483")
    assert views.renders == rendered, "a view rendered after the store closed"
    assert views.failures == 0
