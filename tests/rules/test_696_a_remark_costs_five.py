"""BRIEF 696: a remark costs five.

Ryan's ruling: "Let's go with 5." Rung 4's cost (`moment.RUNG_COST`) goes from
8.0 to 5.0; nothing else in the gate moves. 632's lull bar is a factor on the
floor the gate builds from that cost (`mind.engagement.bar_factor`), so it
follows by its own formula.

The replay is 14 days of the robot's own `social.initiate` rows (gx10-1, read
only: `bench/696/dump_696.py.txt`), reduced to `tests/fixtures/
696_rung4_offers.json`: every occasion whose chosen act or best refusal was a
rung-4 offer, with the want, the floor, the welcome and the rung-cost term the
gate itself wrote. Every store here is a real `Store` under tmp_path.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate
from mind.engagement import bar_factor

from .test_social_gate import _gate_at, _his_turn, build, candidate

FIXTURE = (pathlib.Path(__file__).resolve().parents[1] / "fixtures"
           / "696_rung4_offers.json")
#: The rung-cost the fixture's rows were priced at (the live gate, 8.0).
COST_THEN = 8.0


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-696.db") as handle:
        yield handle


def test_a_remark_costs_five_and_the_rest_of_the_ladder_stands():
    assert moment_mod.RUNG_COST[rows.RUNG_WORDS] == 5.0
    assert moment_mod.RUNG_COST == {0: 0.0, 1: 1.0, 2: 3.0, 3: 5.0, 4: 5.0, 5: 14.0,
                                    rows.RUNG_MULL: 11.0}


def test_a_want_worth_7_against_only_the_rung_floor_is_afforded(store):
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    #: Untargeted, so no gain: the want IS the value.
    d = g.decide(candidate(value=7.0, rung=rows.RUNG_WORDS, who=None),
                 episode="e696", present=["id:Ryan"])
    assert d["want"] == pytest.approx(7.0)
    assert d["floor"] == pytest.approx(moment_mod.RUNG_COST[rows.RUNG_WORDS])
    others = {k: v for k, v in d["pressures"].items() if k != "rung_cost"}
    assert all(v == 0.0 for v in others.values()), others
    assert d["act"] is True and d["why"] == "act", d


def test_632s_lull_bar_follows_the_cost_by_its_own_formula(store):
    """At full engagement a remark the robot starts pays `bar_factor` of the
    rung's floor: 2.5 now, from the cost and not from a literal."""
    now = [1000.0]
    m, g = build(store, clock=lambda: now[0], seed=None)
    m.engagement_level = lambda: 1.0
    d = g.decide(candidate(value=3.0, rung=rows.RUNG_WORDS, who=None),
                 episode="lull", present=["id:Ryan"])
    assert d["bar_factor"] == pytest.approx(bar_factor(1.0))
    assert d["floor"] == pytest.approx(moment_mod.RUNG_COST[rows.RUNG_WORDS]
                                       * bar_factor(1.0))
    assert d["act"] is True, d


def _population() -> list[list[dict]]:
    """The stated population, as occasions: a known person present (the
    occasion's `who` an `id:` or `anon:` key; a raw `tr:` track or none is
    not), not muted, not told quiet (`damper_why`), not resting (`rest_factor`
    1 and not refused `resting`), 632's change off (no engagement term), and a
    best refusal only when it is the gate's own economics (`cost`,
    `posterior`, `no_drive`), which the replay reproduces exactly."""
    data = json.loads(FIXTURE.read_text())
    occasions: dict[int, list[dict]] = {}
    for r in data["records"]:
        who = str(r["who"] or "")
        if not who.startswith(("id:", "anon:")):
            continue
        if r["damper_why"] in ("muted", "told_silent"):
            continue
        if r["rest_factor"] != 1.0 or r["why"] == "resting":
            continue
        if abs(float(r["engagement"])) > 1e-9:
            continue
        if r["slot"] == "passed_over" and r["why"] not in ("cost", "posterior", "no_drive"):
            continue
        occasions.setdefault(r["id"], []).append(r)
    return list(occasions.values())


def _passes(r: dict, cost: float) -> bool:
    """The gate's comparison at a rung-4 cost of `cost`: floor' = floor -
    rung_cost + cost x (rung_cost / 8), the availability penalty kept."""
    floor = r["floor"] - r["rung_cost"] + cost * (r["rung_cost"] / COST_THEN)
    want, welcome = r["want"], r["welcome"]
    return want > 0.0 and want > floor and want * welcome > floor * (1.0 - welcome)


def _afforded(cost: float) -> int:
    return sum(any(_passes(r, cost) for r in occ) for occ in _population())


def test_the_replay_at_8_reproduces_what_the_gate_actually_did():
    """The check on the replay itself: at the cost the rows were priced at it
    affords exactly the occasions the gate acted at."""
    occ = _population()
    acted = sum(any(r["slot"] == "chosen" for r in o) for o in occ)
    assert len(occ) == 96 and acted == 33
    assert _afforded(COST_THEN) == acted


def test_the_14_day_replay_at_the_cost_in_the_gate():
    assert _afforded(moment_mod.RUNG_COST[rows.RUNG_WORDS]) == 54


def test_the_same_population_at_6_and_at_4():
    """Planning's ruling: the figures either side of the chosen cost."""
    assert (_afforded(6.0), _afforded(4.0)) == (48, 58)


def _obligation(**kw) -> Candidate:
    return Candidate(source="agenda", target=None, value=30.0, lowest_rung=4,
                     why="obligation", obligation=True, **kw)


def test_an_obligations_remark_keeps_its_own_floor_of_8(store):
    """Obligations stand (planning's ruling): an obligation's rung-4 offer pays
    `OBLIGATION_REMARK_COST`, 8.0, not `RUNG_COST[4]`."""
    assert moment_mod.OBLIGATION_REMARK_COST == 8.0
    now = [1000.0]
    _m, g = build(store, clock=lambda: now[0], seed=None)
    d = g.decide(_obligation(), episode="o", present=["id:Ryan"])
    assert d["floor"] == pytest.approx(8.0) and d["pressures"]["rung_cost"] == 8.0
    assert d["act"] is True


def test_an_obligations_timing_after_his_turn_is_unchanged(store):
    """Untargeted (gain 0), 30.0 under his turn's damper: at 0 s the drive is
    `30 - 22 = 8`, held by 8.0 as before 696 (a 5.0 floor would speak it at
    once); at 30 s the damper is 16.5 and it speaks, as before."""
    stamp = _his_turn(store)
    at0 = _gate_at(store, since=0.0, stamp=stamp).decide(
        _obligation(), episode="o0", present=["id:Ryan"])
    assert at0["dampers"] == pytest.approx(moment_mod.W_HIS_TURN)
    assert at0["act"] is False and at0["why"] == "cost", at0
    at30 = _gate_at(store, since=30.0, stamp=stamp).decide(
        _obligation(), episode="o30", present=["id:Ryan"])
    assert at30["act"] is True, at30
    #: The same want with no obligation pays the remark's 5.0 and speaks at 0 s.
    plain = _gate_at(store, since=0.0, stamp=stamp).decide(
        Candidate(source="agenda", target=None, value=30.0, lowest_rung=4, why="w"),
        episode="p0", present=["id:Ryan"])
    assert plain["floor"] == pytest.approx(5.0) and plain["act"] is True, plain
