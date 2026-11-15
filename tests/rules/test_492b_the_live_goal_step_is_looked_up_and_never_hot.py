"""BRIEF 492 (2): the live look-it-up step that never ran, and the hot mull.

`personality.md` section 4 (the inner life: goals, research), audit row 4.2.
gx10-1 since its 17:47:03Z boot on 2026-11-15: 6,899 `mind.inner_life.mull`
rows from 18:37:39Z to 23:36Z, about one a second, 6,896 of them identical:
about "goal investigate anti static solutions for mtg matte ", the live wants
list below, `ran` false, left `nothing`, detail `nothing to work on`; and no
`goals.*` row at all. Two faults:

(a) THE GOAL'S ID ENDS IN A SPACE: `goals.goal_id` slugs the title and cuts it
at `ID_CHARS`, and the cut landed after "matte". `held_wants` finds the goal by
walking the list (`daily_step_goal`), but every lookup BY ID strips the id it
is asked for (`goals.find`), so `lookup_step` and `prepare_daily_step` found
no goal and the step faculty said NOTHING_TO_DO.

(b) A HELD WANT THAT POINTS AT NOTHING WAS NEVER WEAKENED: only a mull that
RAN spends what raised it (481 (1)), a NOTHING_TO_DO step is not a run, and
`_held_goal_step` returned it instead of the ordinary pass -- so the same want
priced the same mull every second. Latent since 481 (any held goal whose
step faculty finds nothing).

DOUBLES ONLY (the 492 file's web, gateway and jobs rigs; a real `Store` under
tmp_path). Every instant derives from a ledger row this file seeds.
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

from mind import goals
from tests.rules.test_492_a_goal_step_is_carried_out import (
    SOURCE,
    Gateway,
    Web,
    _jobs,
    _ledger,
    _mull_rows,
    page,
    seeded_wall,
)

TITLE = "Investigate anti-static solutions for MTG matte sleeves"
#: The live goal's id, as gx10-1's store holds it: the trailing space is the cut.
LIVE_ID = "investigate anti static solutions for mtg matte "
#: The live step, verbatim.
STEP = ("Search the web for 'best anti-static sleeves for MTG foils' or 'Dragon "
        "Shield matte dust solution' and share a concise finding with Ryan when he "
        "next mentions the dust or sleeves.")
NEXT = "Tell him the cling is static from the sleeve and dust from the playmat"
SESSION = "bench-492b"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-492b.db") as handle:
        yield handle


def live_wants(ident: str = LIVE_ID) -> list[str]:
    """The live rows' `wants`, verbatim."""
    return ["armed:conversation_ended", "armed:arrival", "armed:scene_change",
            "armed:briefing", f"{inner_life.HELD_GOAL_STEP}:{ident}",
            "interest:curiosity.preoccupation-po-1a1dc71b804"]


def _live_goal(store, at: float, ident: str = LIVE_ID) -> dict:
    """The live goal's shape: minted from its title, its id as stored live."""
    state = goals.load(store)
    goal = goals.mint(state, title=TITLE, now=at, next_step=STEP)
    assert goal is not None and goal["next_step"] == STEP
    goal["id"] = ident
    state["focus_id"] = ident
    goals.save(store, state, now=at)
    return goal


def _by_id(store, ident: str) -> dict:
    for g in goals.load(store).get("goals") or ():
        if g.get("id") == ident:
            return g
    raise AssertionError(f"no goal {ident!r}")


def _faculty(store, wall: float, jobs: Any, *, engine: Any = None) -> inner_life.InnerLife:
    mind = SimpleNamespace(store=store, now=lambda: wall, engine=engine,
                           reflective=jobs, config=SimpleNamespace(session_id=SESSION),
                           asleep=lambda: False)
    return inner_life.InnerLife(mind)


# ------------------------------------- (a) the live step is looked up


def test_the_live_anti_static_step_is_looked_up_in_a_mull(store):
    """The live goal (id ending in the cut's space, the live step, the live
    wants): one mull runs the lookup through the web double and leaves a
    finding with its source, the step done and the next step. RED on 3ddf37ef:
    `find` stripped the id, `lookup_step` found no goal, and the mull's row
    said `nothing to work on` with no lookup made."""
    wall = seeded_wall(store)
    assert goals.looks_up(STEP)
    _live_goal(store, wall)
    web = Web(page())
    gateway = Gateway({"thought": "", "done": False, "next_step": NEXT, "came_to": ""})
    jobs = _jobs(store, wall, web, gateway)
    faculty = _faculty(store, wall, jobs, engine=object())

    got = asyncio.run(faculty.mull("act", now=wall, wants=live_wants()))

    assert len(web.calls) == 1 and STEP in web.calls[0]["topic"], got
    live = _by_id(store, LIVE_ID)
    (finding,) = live[goals.FINDINGS_FIELD]
    assert finding["sources"] == [SOURCE], finding
    assert [d["step"] for d in live[goals.STEPS_DONE_FIELD]] == [STEP]
    assert live["next_step"] == NEXT
    (row,) = _ledger(store, goals.EVENT_LOOKUP)
    assert row["found"] == 1 and row["goal"] == LIVE_ID
    (mull,) = _mull_rows(store)
    assert mull["ran"] is True and mull["left"] == inner_life.MULL_LEFT_STEP, mull
    assert mull["goal"] == LIVE_ID


def test_a_new_goal_id_is_never_cut_on_a_space():
    """The id a title mints is its slug cut at `ID_CHARS` with no trailing
    space. RED on 3ddf37ef: `goal_id(TITLE)` was `LIVE_ID`."""
    ident = goals.goal_id(TITLE)
    assert ident == ident.strip() and ident == LIVE_ID.strip()


# ------------------------------------- (b) a no-op mull does not re-fire hot


class _NothingJobs:
    """The step faculty, always due, whose every step finds nothing to work on
    (`run_asked`'s NOTHING_TO_DO shape) -- whatever the reason."""

    def __init__(self) -> None:
        self.asked = 0

    def goal_step_due(self, now: float):
        return True, "", 0.0

    async def run_goal_daily_step(self, goal_id: str, *, by: str = "", read: Any = None):
        self.asked += 1
        return {"outcome": reflective.NOTHING_TO_DO, "skipped": reflective.NOTHING_TO_DO,
                "why_not": reflective.NOTHING_TO_DO}

    async def run_goal_step(self, goal_id: str, *, by: str = "", read: Any = None):
        return await self.run_goal_daily_step(goal_id, by=by, read=read)


def test_a_mull_that_found_nothing_is_not_taken_again_every_second(store):
    """A simulated hour of one-second ticks, the gate's own price for the mull
    (`RUNG_COST[RUNG_MULL]`) against the held wants' drive: after a mull whose
    goal step found nothing to work on, the want carries that no-op's pressure
    (weight x 0.5^(age/half-life)), so the hour writes a bounded handful of
    mull rows, not one a second. RED on 3ddf37ef: the want stayed at
    `VALUE_PER_HELD`, cleared the price every tick, and the hour wrote 3,600
    rows all `nothing to work on`."""
    wall = seeded_wall(store)
    ident = goals.goal_id(TITLE)
    _live_goal(store, wall, ident)
    held = inner_life.held_wants(store, wall)
    assert held == [(f"{inner_life.HELD_GOAL_STEP}:{ident}", inner_life.VALUE_PER_HELD)]
    price = moment_mod.RUNG_COST[rows.RUNG_MULL]
    jobs = _NothingJobs()
    faculty = _faculty(store, wall, jobs)

    asyncio.run(faculty.mull("act", now=wall, wants=live_wants(ident)))
    for tick in range(1, 3600):
        at = wall + tick
        held = inner_life.held_wants(store, at)
        if sum(v for _k, v in held) >= price:
            asyncio.run(faculty.mull("act", now=at,
                                     wants=[k for k, v in held if v > 0.0]))

    mulls = _mull_rows(store)
    assert 1 <= len(mulls) <= 5, (len(mulls), mulls[:2])
    assert inner_life.held_wants(store, wall + 1.0)[0][1] < price
    #: The goal itself is untouched: the want weakens, the goal stays.
    assert _by_id(store, ident)["next_step"] == STEP
