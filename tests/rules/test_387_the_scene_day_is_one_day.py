"""BRIEF 387 (3): the scene day is one day.

The evening read of 2026-11-07 06:48Z: `/health` armed_today read 0 while the
arming rows said 1 to 4, a day-boundary disagreement. Built: the scene cap's
day, `/health.mind.inner_life.scene`'s counts and the arming row's `today` and
`armed_today` all read ONE day function, `inner_life.scene_day`, in the mind's
configured zone (`MindConfig.tz`) -- the zone and the function rhythm keys its
day by -- and both the row and `/health` now NAME that day (`day`), so a reader
can see that the counts beside it are of the same day.

Pinned across a UTC midnight twice: in the default zone (Vancouver, where a
UTC midnight is mid-afternoon and the day must NOT roll), and in a zone where
it IS the robot's own midnight (`UTC`), where the cap and both counts roll
together. Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

import math
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.store import store as store_mod
from brain.turn import ManualClock, RunEngine
from mind.common import DEFAULT_TZ, iso, local_date, read_state

from .test_380_a_scene_event_reaches_the_mind import ScriptedPass, seeded_now, strong

PASS = "THOUGHT he is busy with the mug."
DAY_S = 86400.0


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-387.db") as handle:
        yield handle


def _bench(store, box: list[float], *, tz: str):
    engine = RunEngine(store=store, gateway=ScriptedPass(PASS),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True, tz=tz),
                    clock=lambda: box[0])
    faculty = il.InnerLife(loop)
    loop.inner_life = faculty
    return loop, faculty


def _armings(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": il.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == il.ARMED_EVENT
            and r["json"].get("trigger") == il.TRIGGER_SCENE]


def _scene(loop) -> dict[str, Any]:
    return loop.health()["inner_life"]["scene"]


def _utc_midnight_after(store) -> float:
    """The first UTC midnight after the seeded row's own stamp."""
    return (math.floor(seeded_now(store) / DAY_S) + 1.0) * DAY_S


async def _arm_at(store, faculty, box: list[float], monkeypatch, at: float) -> None:
    box[0] = at
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(box[0]))
    strong(store, at - 3.0)
    await faculty.run()


@pytest.mark.asyncio
async def test_health_and_rows_agree_across_a_utc_midnight(store, monkeypatch):
    """WHAT REDS THIS (pre-387): neither the row nor `/health` names its day, so
    a reader comparing them across a UTC midnight cannot tell one day from two."""
    midnight = _utc_midnight_after(store)
    box = [midnight - 60.0]
    loop, faculty = _bench(store, box, tz=DEFAULT_TZ)
    await _arm_at(store, faculty, box, monkeypatch, midnight - 60.0)
    await _arm_at(store, faculty, box, monkeypatch, midnight + 60.0)
    rows = _armings(store)
    assert len(rows) == 2, rows
    scene = _scene(loop)
    #: A UTC midnight is mid-afternoon in the robot's zone: ONE local day,
    #: on both rows and in `/health`, and the counts agree.
    day = local_date(midnight, DEFAULT_TZ)
    assert [r["day"] for r in rows] == [day, day]
    assert scene["day"] == day
    assert rows[-1]["armed_today"] == scene["armed_today"] == 2
    assert scene["spent_today"] == il.scene_today(
        dict((read_state(store, il.STATE) or {}).get("seen") or {}),
        now=box[0], tz=loop.config.tz)


@pytest.mark.asyncio
async def test_the_scene_day_is_the_robots_own_local_day_as_rhythms(store, monkeypatch):
    """In a zone whose midnight IS the UTC one, the cap's day, `/health`'s and
    the rows' all roll there, together, and equal rhythm's day key.

    WHAT REDS THIS (pre-387): the scene read `DEFAULT_TZ` whatever the mind's
    zone was, so its day disagreed with rhythm's and did not roll."""
    midnight = _utc_midnight_after(store)
    box = [midnight - 60.0]
    loop, faculty = _bench(store, box, tz="UTC")
    await _arm_at(store, faculty, box, monkeypatch, midnight - 60.0)
    before = _scene(loop)
    assert before["day"] == local_date(midnight - 60.0, "UTC")
    assert (before["armed_today"], before["spent_today"]) == (1, 1)

    box[0] = midnight + 60.0
    rolled = _scene(loop)
    #: rhythm's own key for the day (`rhythm.tick`: `local_date(now, tz)`).
    assert rolled["day"] == local_date(box[0], loop.config.tz) == il.scene_day(
        box[0], loop.config.tz)
    assert rolled["day"] != before["day"]
    assert (rolled["armed_today"], rolled["spent_today"]) == (0, 0)

    await _arm_at(store, faculty, box, monkeypatch, midnight + 60.0)
    rows = _armings(store)
    after = _scene(loop)
    assert [r["day"] for r in rows] == [before["day"], rolled["day"]]
    assert rows[-1]["armed_today"] == after["armed_today"] == 1
    #: and the cap's own count is the new day's
    seen = dict((read_state(store, il.STATE) or {}).get("seen") or {})
    assert seen[il.SCENE_DAY_KEY] == rolled["day"]
    assert after["spent_today"] == 1
