"""TASK 136 D2: the gate's arithmetic, tested where it now lives.

**EVERY TEST IN THIS FILE WAS MOVED FROM `tests/rules/test_mind_route.py` AND NOT
ONE ASSERTION CHANGED.** The only edit was the module reference -- `route.dampers`
became `gate.dampers` -- which is what makes this a MOVE rather than a rewrite
(planning's ruling, brief 136: one edited assertion would be declared a rewrite).
The five dampers, the gains, the hard gates, the lane map and the resting-depth
reader all left `route.py` for `mind/gate.py` so that the brain's moment gate and
the mind's router share exactly one of them.

The rules each test defends are unchanged and are cited in the tests themselves.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest

from mind import gate, route

#: THE SAME CLOCK HELPERS `test_mind_route.py` USES, copied rather than imported:
#: a test file importing another test file's fixtures couples two suites that are
#: now about different modules, and the next edit to one would move the other's
#: ground. The VALUES are identical, which is what keeps the moved assertions
#: meaningful -- `NOON` and `NIGHT` are the same instants they were.
TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)
NIGHT = at(3)


def _iso(epoch: float) -> str:
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def test_recency_damper_fully_suppresses_a_just_fired_act():
    """[rule 130] ">= ACT_BID+PRESSURE_CAP, so a just-fired act is fully suppressed"."""
    assert gate.W_RECENCY >= gate.ACT_BID + route.PRESSURE_CAP


# -------------------------------------------------------------- pressure
@pytest.mark.parametrize(
    ("dt", "expected"),
    [(0, 40.0), (300, 20.0), (600, 0.0), (1200, 0.0)],
)
def test_recency_damper_ramps_off(dt, expected):
    """[rule 130] the refractory decays linearly over ten minutes."""
    damp = gate.dampers(
        NOON, last_act_at=NOON - dt, quiet=False, addressed=False, addressed_strong=False,
        told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0)
    assert damp.recency == pytest.approx(expected)
def test_quiet_damper_lifts_on_a_plain_address():
    """[rule 131] "strong: only a near-maxed sustained pull overcomes it;
    addressed lifts it"."""
    kwargs = dict(last_act_at=None, told_silent_at=None, last_turn_at=None, lane=None,
                  resting_depth=0.0, addressed_strong=False)
    assert gate.dampers(NIGHT, quiet=True, addressed=False, **kwargs).quiet == 22
    assert gate.dampers(NIGHT, quiet=True, addressed=True, **kwargs).quiet == 0
def test_conversing_damper_is_lane_bound_and_never_lifted():
    """[rule 133] "a lift fired the IV once per turn (the 'butting in' Ryan saw)"."""
    kwargs = dict(last_act_at=None, quiet=False, told_silent_at=None, resting_depth=0.0)
    assert gate.dampers(NOON, addressed=True, addressed_strong=True, last_turn_at=NOON - 5,
                         lane="connection", **kwargs).conversing == 20
    assert gate.dampers(NOON, addressed=False, addressed_strong=False, last_turn_at=NOON - 5,
                         lane="stimulation", **kwargs).conversing == 0
    assert gate.dampers(NOON, addressed=False, addressed_strong=False, last_turn_at=NOON - 11,
                         lane="connection", **kwargs).conversing == 0
def test_resting_damper_scales_with_depth():
    """[rule 134] "matches quiet (22) at full depth, deliberately ... never a veto"."""
    for depth, expected in ((0.0, 0.0), (0.5, 11.0), (1.0, 22.0)):
        damp = gate.dampers(
            NOON, last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
            told_silent_at=None, last_turn_at=None, lane=None, resting_depth=depth)
        assert damp.resting == pytest.approx(expected)
def test_resting_depth_reader():
    """[rule 134] `state.rest` when enabled and fresher than 90 s, else zero."""
    fresh = {"enabled": True, "depth": 0.7,
             "ts": _iso(NOON - 10)}
    assert gate.resting_depth(fresh, NOON) == pytest.approx(0.7)
    assert gate.resting_depth({**fresh, "ts": _iso(NOON - 200)}, NOON) == 0.0
    assert gate.resting_depth({**fresh, "enabled": False}, NOON) == 0.0
    assert gate.resting_depth(None, NOON) == 0.0
@pytest.mark.parametrize(
    ("kwargs", "why"),
    [
        (dict(last_act_at=NOON, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0), "refractory"),
        (dict(last_act_at=None, quiet=True, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0),
         "quiet_hours"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=NOON, last_turn_at=None, lane=None, resting_depth=0.0),
         "told_silent"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=NOON, lane="connection", resting_depth=0.0),
         "in_conversation"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=1.0), "resting"),
        (dict(last_act_at=None, quiet=False, addressed=False, addressed_strong=False,
              told_silent_at=None, last_turn_at=None, lane=None, resting_depth=0.0), None),
    ],
)
def test_dampers_why(kwargs, why):
    """[rule 135] the largest damper gets the blame, and none is None."""
    assert gate.dampers(NOON, **kwargs).why == why
def test_five_dampers_not_four():
    """[discrepancy 4] the design doc lists four; `resting` arrived 2026-07-07."""
    assert set(gate.Dampers().as_dict()) == {
        "recency", "quiet", "told_silent", "conversing", "resting", "total", "why",
    }


# ----------------------------------------------------------------- gains
@pytest.mark.parametrize(
    ("drive", "lane"),
    [("social", "connection"), ("care", "connection"), ("restless", "stimulation"),
     ("play", "stimulation"), ("curiosity", "stimulation"), ("calm", None)],
)
def test_lane_of_drive(drive, lane):
    """[rule 137] `LANE_OF_DRIVE`, and `growth` has no drive that reaches it."""
    assert gate.LANE_OF_DRIVE[drive] == lane
    assert "growth" not in gate.LANE_OF_DRIVE.values()
@pytest.mark.parametrize(
    ("level", "expected"),
    [(0.0, 0.0), (0.30, 0.0), (0.80, 0.45 * 0.5), (1.0, 0.45 * 0.7)],
)
def test_need_gain_above_the_floor(level, expected):
    """[rule 137] only the part of the level above 0.30 is a drive."""
    gain, lane = gate.need_gain("social", {"connection": level}, now=NOON)
    assert gain == pytest.approx(expected)
    assert lane == "connection"
@pytest.mark.parametrize(
    ("dt", "factor"),
    [(0, 0.0), (300, 0.5), (600, 1.0), (5000, 1.0)],
)
def test_need_gain_ramps_after_an_act(dt, factor):
    """[rule 137] the lane's gain recovers over `ACT_RECOVER_S` after it acted."""
    gain, _ = gate.need_gain(
        "social", {"connection": 1.0}, now=NOON, need_acted_at={"connection": NOON - dt})
    assert gain == pytest.approx(0.45 * 0.7 * factor)
def test_mood_gain_is_readiness():
    """[rule 138] `g_mood = mult * 0.50 * readiness`, and it can be negative."""
    assert gate.mood_gain(1.0) == pytest.approx(0.5)
    assert gate.mood_gain(-1.0) == pytest.approx(-0.5)
    assert gate.mood_gain(0.5, pressure_mult_mood=2.0) == pytest.approx(0.5)
@pytest.mark.parametrize(
    ("offered", "cls", "corroborated", "conf", "expected"),
    [
        (True, "situation", True, 0.5, 0.4 * 0.8 * 0.5),
        (True, "situation", False, 0.5, 0.0),        # D2: uncorroborated and under 0.8
        (True, "situation", False, 0.8, 0.4 * 0.8 * 0.8),
        (False, "situation", True, 0.9, 0.0),        # not offered this tick
        (True, "theme", True, 0.9, 0.0),             # only `situation` drives the gate
    ],
)
def test_taste_gain(offered, cls, corroborated, conf, expected):
    """[rule 139] "D2: uncorroborated recognition never drives the gate"."""
    out = gate.taste_gain(stored_charge=0.8, recognition_conf=conf, offered_this_tick=offered,
                           concept_class=cls, corroborated=corroborated)
    assert out == pytest.approx(expected)
def test_two_address_flags_gate_the_same_night():
    """[discrepancy 4] the damper lifts on `addressed`, the clamp on `addressed_strong`.

    Carried as found: a plain address lifts the quiet *damper* (rule 131) while
    the quiet *gain clamp* (rule 140) needs a strong one.
    """
    kwargs = dict(last_act_at=None, told_silent_at=None, last_turn_at=None, lane=None,
                  resting_depth=0.0, addressed_strong=False)
    assert gate.dampers(NIGHT, quiet=True, addressed=True, **kwargs).quiet == 0
    gains = gate.Gains(need=0.5)
    assert gate.clamp_gains(gains, quiet=True, addressed_strong=False).total == 0.0


# ----------------------------------------------------------------- gates
def test_hard_gates():
    """[rule 136] deep night, a live call, a private moment, and the feel refractory.

    "the daily act cap was REMOVED per Ryan (2026-06-13: 'I don't want a cap on
    acting')" -- there is no fifth gate.
    """
    assert gate.gates(NIGHT, addressed_strong=False).deep_night is True
    assert gate.gates(NIGHT, addressed_strong=True).deep_night is False
    assert gate.gates(NOON, addressed_strong=False).deep_night is False
    assert gate.gates(NOON, addressed_strong=False, live_call=True).blocked == "live_call"
    assert gate.gates(NOON, addressed_strong=False, private_moment=True).blocked == (
        "private_moment"
    )
    assert gate.gates(NOON, addressed_strong=True, private_moment=True).blocked is None
    assert gate.gates(NOON, addressed_strong=False, last_feel_at=NOON - 44).feel_refractory
    assert not gate.gates(NOON, addressed_strong=False, last_feel_at=NOON - 46).feel_refractory
    assert "acts_today" not in gate.Gates().__dict__


# --------------------------------------------------------------- resolve
