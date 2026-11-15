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
    terms = {"weight": il.IMMEDIATE_W, "half_life": il.IMMEDIATE_HL_S}
    soon = say_task.immediate_pressure(store, now=now + 10.0, **terms)
    late = say_task.immediate_pressure(store, now=now + 90.0, **terms)
    assert il.IMMEDIATE_W > soon > late > 0.0, (soon, late)
    #: a plain want at the band waits about the old minute, not a fixed one
    assert il.IMMEDIATE_HL_S == 60.0
    text = _source("brain/src/brain/mind_loop/say.py")
    assert "IMMEDIATE_REFUSED_GAP" not in text and "min_gap_s" not in text
    assert "IMMEDIATE_MIN_GAP_S" not in _source("brain/src/brain/mind_loop/inner_life.py")


# -------------------------------------------- (2) ARRIVAL_ONCE_S 3600 s -> pressure


def _arrivals(store):
    """A bench whose faculty has had its first sight, and the writers' rows."""
    from tests.rules.test_342_the_inner_life_has_eyes import Bench

    return Bench(store)


@pytest.mark.asyncio
async def test_2_INSIDE_THE_OLD_HOUR_HIS_RETURN_IS_THOUGHT_ABOUT_AND_A_STRANGERS_IS_HELD(store):
    from mind.common import read_state

    from tests.rules.test_352_an_arrival_arms_a_look import arrive, arrive_later
    from tests.rules.test_413_an_arrival_the_frame_does_not_bear import stranger_beside_him

    bench = _arrivals(store)
    await bench.faculty.run()
    first = arrive(store, name="Ryan")
    t = epoch(first["ts"])
    bench.now = t
    assert (await bench.faculty.mull())["trigger"] == il.TRIGGER_ARRIVAL
    #: 40 minutes on, inside the old hour: his return (an identity) is armed.
    again = arrive_later(store, first, name="Ryan")
    bench.now = t + 2400.0
    await bench.faculty.run()
    armed = dict((read_state(store, il.STATE) or {}).get("armed") or {})
    assert armed.get(il.TRIGGER_ARRIVAL) == "arrival:Ryan", armed
    assert (await bench.faculty.mull())["trigger"] == il.TRIGGER_ARRIVAL
    #: a stranger's key that had its turn is held at the same age, the
    #: pressure named on the verdict.
    anon = arrive_later(store, again, name=None, pid="9")
    bench.now = t + 2500.0
    stranger_beside_him(store, bench.now)
    assert (await bench.faculty.mull())["trigger"] == il.TRIGGER_ARRIVAL
    later = arrive_later(store, anon, name=None, pid="9")
    bench.now = t + 2500.0 + 2400.0
    stranger_beside_him(store, bench.now)
    await bench.faculty.run()
    seen = dict((read_state(store, il.STATE) or {}).get("seen") or {})
    entry = seen[il.ARRIVAL_VERDICT_KEY]
    assert entry["ts"] == later["ts"] and entry["verdict"] == il.ARRIVAL_SUPPRESSED, entry
    assert entry["held_by"] == il.ARRIVAL_HELD_BY == "arrival_pressure", entry
    assert entry["pressure"] > entry["want"] == il.ARRIVAL_WANT, entry


def test_2_THE_ARRIVAL_PRESSURE_DECAYS_AND_NO_WINDOW_REFUSES(store):
    t = seeded_now(store)
    seen = {il.ARRIVAL_TURNS_KEY: {"anon:9": t}}
    soon = il.arrival_pressure(seen, "anon:9", now=t + 600.0)
    late = il.arrival_pressure(seen, "anon:9", now=t + 3000.0)
    assert il.ARRIVAL_W > soon > late > 0.0, (soon, late)
    assert il.arrival_pressure(seen, "anon:other", now=t + 600.0) == 0.0
    assert il.ARRIVAL_HL_S == 3600.0 and il.ARRIVAL_ID_WANT > il.ARRIVAL_WANT
    assert "ARRIVAL_ONCE_S =" not in _source("brain/src/brain/mind_loop/inner_life.py")


# ------------------------------- (3) the agenda's once-a-day family -> pressure


def _late_evening(store) -> float:
    """23:30 local on the day of a row this file seeds: an hour later is the
    next calendar day, where the old same-day rule let everything through."""
    return seeded_now(store) + 11.5 * HOUR


def _row(state, ident: str) -> dict[str, Any]:
    return next(dict(r) for r in state["items"] if r["id"] == ident)


def test_3_AN_HOUR_AFTER_A_RAISE_A_STRONG_ITEM_IS_DUE_AND_A_PLAIN_ONE_IS_HELD(store):
    raised_at = _late_evening(store)
    state = agenda.empty_state()
    plain = agenda.Item(subject="the bread he was baking", origin="becoming")
    strong = agenda.Item(subject="the bread he was baking, again", origin="becoming",
                         value_asked=3.0 * agenda.VALUE_BY_ORIGIN["becoming"])
    for item in (plain, strong):
        agenda.add(state, item, now=raised_at - 600.0)
        agenda.mark_raised(state, item.ident(), now=raised_at)
    at = raised_at + HOUR
    #: past midnight: the old rule had reset, and the plain one is still held
    held = agenda.due_refusal(state, _row(state, plain.ident()), now=at, moment=agenda.MOMENT_ANY)
    assert held == agenda.DUE_RAISE_PRESSURE == "raise pressure", held
    assert agenda.raise_pressure(state, _row(state, plain.ident()), now=at) > \
        agenda.item_want(state, _row(state, plain.ident()), now=at) == 1.0
    assert agenda.due_refusal(state, _row(state, strong.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == ""
    #: the pressure decays: half a day later the plain one is due again
    assert agenda.due_refusal(state, _row(state, plain.ident()), now=raised_at + 13 * HOUR,
                              moment=agenda.MOMENT_ANY) == ""


def test_3_A_FAMILYS_RAISE_IS_PRESSURE_ON_ITS_OTHER_WORDINGS(store):
    raised_at = _late_evening(store)
    state = agenda.empty_state()
    said = agenda.Item(subject="the tide tables", origin="becoming", family="curiosity.tide")
    other = agenda.Item(subject="when the tide turns", origin="intention",
                        family="curiosity.tide")
    loud = agenda.Item(subject="the tide is the highest of the year", origin="intention",
                       family="curiosity.tide",
                       value_asked=3.0 * agenda.VALUE_BY_ORIGIN["intention"])
    for item in (said, other, loud):
        agenda.add(state, item, now=raised_at - 600.0)
    agenda.stamp_families(store, state)
    agenda.mark_raised(state, said.ident(), now=raised_at)
    at = raised_at + HOUR
    assert agenda.family_blocked(state, _row(state, other.ident()), now=at) == ""
    assert agenda.due_refusal(state, _row(state, other.ident()), now=at, moment=agenda.MOMENT_ANY) \
        == agenda.DUE_RAISE_PRESSURE
    assert agenda.due_refusal(state, _row(state, loud.ident()), now=at,
                              moment=agenda.MOMENT_ANY) == ""
    near = agenda.raise_pressure(state, _row(state, other.ident()), now=at)
    far = agenda.raise_pressure(state, _row(state, other.ident()), now=at + 6 * HOUR)
    assert agenda.RAISE_W > near > far > 0.0, (near, far)


def test_3_THE_ORIGINS_ONE_RAISE_FOR_HIM_IS_PRESSURE_IN_PURSUIT(store):
    from mind import curiosity, pursuit

    raised_at = _late_evening(store)
    loud = curiosity.add(store, "what time does the ferry to the island leave",
                         resolve_via="ask him", salience=0.95, now=raised_at - 60.0)
    (item,) = pursuit.agenda_items(store, now=raised_at)
    state = agenda.load(store, now=raised_at)
    agenda.add(state, item, now=raised_at)
    agenda.mark_raised(state, item.ident(), now=raised_at)
    agenda.save(store, state)
    at = raised_at + HOUR
    pressed = agenda.person_pressure(agenda.load(store, now=at), origin=pursuit.ORIGIN,
                                     target=item.target, now=at)
    assert 1.0 < pressed < agenda.RAISE_W, pressed
    #: a loud question clears an hour-old raise ...
    assert [i.store_key for i in pursuit.agenda_items(store, now=at)] == [loud["key"]]
    #: ... and a quiet one does not
    row = dict(store.get("state", loud["key"])["json"])
    row["salience"] = 0.1
    store.set("state", loud["key"], {"json": row}, writer="test")
    assert pursuit.agenda_items(store, now=at) == []
    assert pursuit.agenda_items(store, now=raised_at + 14 * HOUR) != []
    assert "once_per_day_per_person" not in _source("mind/src/mind/pursuit.py")
    assert not hasattr(agenda, "once_per_day_per_person")
