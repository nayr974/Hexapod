"""Brief 485: the last three refusals 484's findings named become pressure.

Decisions 83 ("no hard counters or timers, only triggers and pressure") and 187
("no hard limits just pressure gates"), exactly as 484 did it
(`mind.common.pressure`): having just done the thing raises the bar for doing
it again, the raise decays continuously, a strong enough want clears it at any
time, nothing resets at a day boundary and no count refuses.

(1) the immediate reaction's one-a-minute hold, (2) `ARRIVAL_ONCE_S` (3600 s),
(3) the agenda's once-a-day family (an item, its family, an origin's one raise
for a person). Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import say as say_task
from brain.store import Store
from brain.store import store as store_mod
from mind.common import DEFAULT_TZ, append_ledger, epoch, iso

from mind import agenda

ROOT = Path(__file__).resolve().parents[2]
HOUR = 3600.0


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-485.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """Noon of the local day of a row this file seeds."""
    append_ledger(store, il.LEDGER_SOURCE, {"event": "bench.485.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    local = _dt.datetime.fromtimestamp(float(ts), ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def _source(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------- (1) the immediate reaction's 60 s -> pressure


def _offer(store, *, at: float, n: int, novelty: float, salience: float) -> dict[str, Any]:
    """One scene event's reaction through the real writer; its `mind.say` row."""
    thing = ("kettle", "lamp", "parcel", "book", "plant", "guitar")[n]
    ev = il.SceneEvent(ledger_id=500 + n, text=f"lifts the {thing} off the shelf",
                       novelty=novelty, salience=salience, ts=at - 2.0,
                       id=f"sev_{500 + n}", actor="Ryan")
    event = ev.arming(at=at)
    judged = il.reaction_immediacy(store, event, now=at)
    return say_task.offer_reaction(store, f"is that {thing} heavier than it looks",
                                   event=event, now=at, immediate=judged)


def test_1_INSIDE_THE_OLD_MINUTE_A_STRONG_EVENT_IS_STILL_SAID_AT_ONCE(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    first = _offer(store, at=now, n=0, novelty=0.8, salience=0.7)
    assert first.get("immediate") == agenda.IMMEDIATE_STRONG, first
    #: 30 s later, inside the old 60 s: an event far above the band clears it.
    strong = _offer(store, at=now + 30.0, n=1, novelty=1.6, salience=1.5)
    assert strong.get("immediate") == agenda.IMMEDIATE_STRONG, strong
    assert not strong.get("immediate_refused"), strong
    #: and one just over the band is held, the pressure named on its row.
    weak = _offer(store, at=now + 40.0, n=2, novelty=0.8, salience=0.7)
    assert not weak.get("immediate"), weak
    assert weak["immediate_refused"] == say_task.IMMEDIATE_REFUSED_PRESSURE == "pressure"
    assert weak["immediate_pressure"] > weak["immediate_want"] >= 1.0, weak


def test_1_THE_IMMEDIATE_PRESSURE_DECAYS_AND_NO_COUNT_REFUSES(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    _offer(store, at=now, n=0, novelty=0.8, salience=0.7)
    soon = say_task.immediate_pressure(store, now=now + 10.0)
    late = say_task.immediate_pressure(store, now=now + 90.0)
    assert il.IMMEDIATE_W > soon > late > 0.0, (soon, late)
    #: a plain want at the band waits about the old minute, not a fixed one
    assert il.IMMEDIATE_HL_S == 60.0
    text = _source("brain/src/brain/mind_loop/say.py")
    assert "IMMEDIATE_REFUSED_GAP" not in text and "min_gap_s" not in text
    assert "IMMEDIATE_MIN_GAP_S" not in _source("brain/src/brain/mind_loop/inner_life.py")
