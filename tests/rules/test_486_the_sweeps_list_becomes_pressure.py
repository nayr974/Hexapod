"""Brief 486: the list 485's sweep found becomes pressure, or competes, or is
kept for what it protects.

Decisions 83 ("no hard counters or timers, only triggers and pressure") and 187
("no hard limits just pressure gates"), as 484 and 485 did it
(`mind.common.pressure`): having just done the thing raises the bar for doing
it again, the raise decays continuously, a strong enough want clears it at any
time, nothing resets at a day boundary and no count refuses. A capacity (how
many may be held) is where competition begins: a stronger newcomer is taken
and the weakest by its own charge is let go.

Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, append_ledger, epoch

from mind import agenda

HOUR = 3600.0


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-486.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """Noon of the local day of a row this file seeds."""
    append_ledger(store, agenda.LEDGER_SOURCE, {"event": "bench.486.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    local = _dt.datetime.fromtimestamp(float(ts), ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def _row(state, ident: str) -> dict[str, Any]:
    return next(dict(r) for r in state["items"] if r["id"] == ident)


# ------------------------------------------- seconds: CONDITION_RECHECK_S 3600


def test_S1_A_CONDITION_SUPERSEDE_IS_PRESSURE_NOT_AN_HOUR(store):
    now = seeded_now(store)
    plain = agenda.Item(subject="welcome-back", origin="ritual", ritual_id="welcome-back")
    strong = agenda.Item(subject="welcome-back-loud", origin="ritual",
                         ritual_id="welcome-back-loud",
                         value_asked=3.0 * agenda.VALUE_BY_ORIGIN["ritual"])
    state = agenda.load(store, now=now)
    for item in (plain, strong):
        agenda.add(state, item, now=now - 600.0)
    agenda.save(store, state)
    for item in (plain, strong):
        assert agenda.supersede_condition(store, item.ident(), now=now,
                                          detail={"absence_h": 7.0})
    at = now + 0.25 * HOUR
    state = agenda.load(store, now=at)
    #: inside the old hour a strong want is due again (and re-checked at its raise)
    assert agenda.due_refusal(state, _row(state, strong.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == ""
    #: and a plain one is held, the pressure named
    assert agenda.due_refusal(state, _row(state, plain.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == agenda.DUE_CONDITION_PRESSURE
    assert agenda.condition_pressure(_row(state, plain.ident()), now=at) > \
        agenda.item_want(state, _row(state, plain.ident()), now=at)
    #: it decays: past one half-life the plain one is due
    later = now + agenda.CONDITION_HL_S + 60.0
    state = agenda.load(store, now=later)
    assert agenda.due_refusal(state, _row(state, plain.ident()), now=later,
                              moment=agenda.MOMENT_ANY) == ""


# ------------------------------------------- seconds: SOCIAL_BEAT_SPACING_S 1800


def _morning(store) -> float:
    """08:30 local on the seeded day: inside the morning greeting's window."""
    return seeded_now(store) - 3.5 * HOUR


def test_S2_INSIDE_THE_OLD_SPACING_A_STRONG_BEAT_IS_CLAIMED_AND_A_PLAIN_ONE_HELD(store):
    from mind import rituals
    now = _morning(store)
    state = rituals.load(store)
    rituals.find(state, "welcome-back")["last_fired"] = now - 600.0
    rituals.save(store, state)
    #: ten minutes after another beat, a plain beat is held and the pressure named
    assert rituals.claim(store, now=now, present=["ryan"]) is None
    held = rituals.load(store).get(rituals.SPACING_HELD_KEY) or {}
    assert held.get("id") == "morning-greeting", held
    assert held.get("held_by") == rituals.SPACING_HELD_BY, held
    assert held["pressure"] > held["want"] == 1.0, held
    #: a beat its faculty wants three times as much is claimed inside the old 1800 s
    state = rituals.load(store)
    rituals.find(state, "morning-greeting")["priority"] = 3 * rituals.DEFAULT_PRIORITY
    rituals.save(store, state)
    got = rituals.claim(store, now=now + 60.0, present=["ryan"])
    assert got is not None and got["id"] == "morning-greeting", got
