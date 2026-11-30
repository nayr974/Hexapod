"""BRIEF 695: the quiet after an unmute fades.

Ryan's ruling: "Make it fade." The post-unmute damper was a FLAT
`POST_UNMUTE_DAMPER` (10.0) for 1,800 s and then nothing; over 14 days 27
rung-4 `no_drive` refusals came after an unmute (median 181 s after it). It is
now a pressure that HALVES: `POST_UNMUTE_DAMPER` at the unmute, halving every
`POST_UNMUTE_HL_S`, from the time since it -- no cut-off instant, and the same
whichever way the mute ended (his leaving, or a console or voice unmute: all
of them are `state.mute`'s one row, whose `updated_at` is the unmute).

The while-muted damper is not this and does not move.

Every instant is derived from a row this file seeds (the mute row's own store
stamp); every store is a real `Store` under tmp_path.
"""

from __future__ import annotations

import pytest
from brain.body.mute import SOURCE_CONSOLE, SOURCE_LEAVE, MuteSwitch
from brain.social import moment as moment_mod
from brain.store import Store
from mind.candidates import Candidate
from mind.common import epoch

from .test_453_the_gates_two_dead_parts import _Clocks, _Seen, build

WHO = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-695.db") as handle:
        yield handle


def _gate(store):
    _m, gate, _task = build(store, _Clocks(0.0))
    return gate


def _post(gate, age: float) -> tuple[float, str]:
    return gate._dampers(now=10_000.0, muted=False, unmuted_at=10_000.0 - age,
                         speaking=False, his_turn=False)


def test_the_two_numbers_are_named_beside_the_gates_weights():
    assert moment_mod.POST_UNMUTE_DAMPER == 10.0
    assert moment_mod.POST_UNMUTE_HL_S == 120.0
    assert not hasattr(moment_mod, "POST_UNMUTE_DAMPER_S"), "the cut-off instant is gone"


def test_the_damper_halves_from_the_unmute(store):
    gate = _gate(store)
    at0, why0 = _post(gate, 0.0)
    assert at0 == pytest.approx(10.0) and why0 == "post_unmute"
    assert _post(gate, 120.0)[0] == pytest.approx(5.0, abs=0.01)
    assert _post(gate, 600.0)[0] < 0.4
    assert _post(gate, 1799.0)[0] < 0.01, "nothing like 10 at 1,799 s"


def test_there_is_no_cut_off_instant(store):
    """Continuous through the old 1,800 s edge: no step anywhere."""
    gate = _gate(store)
    before, after = _post(gate, 1799.9)[0], _post(gate, 1800.1)[0]
    assert before > 0.0 and after > 0.0
    assert before - after < 1e-5
    ages = [float(s) for s in range(0, 2400, 5)]
    values = [_post(gate, a)[0] for a in ages]
    assert all(a > b for a, b in zip(values, values[1:], strict=False)), "not a steady fade"


def test_the_while_muted_damper_is_unchanged(store):
    gate = _gate(store)
    for unmuted_at in (None, 10_000.0 - 5.0, 10_000.0 - 5_000.0):
        assert gate._dampers(now=10_000.0, muted=True, unmuted_at=unmuted_at,
                             speaking=False, his_turn=False) == (10.0, "muted")


def _unmute(store, source: str) -> float:
    switch = MuteSwitch(store, broadcast=lambda frame, session=None: 0,
                        writer="brain.console")
    switch.set(True, source=SOURCE_CONSOLE)
    switch.set(False, source=source)
    row = store.get("state", "mute")
    at = epoch((row or {}).get("updated_at"))
    assert at is not None and row["json"] is False
    return float(at)


@pytest.mark.parametrize("source", [SOURCE_CONSOLE, SOURCE_LEAVE])
def test_a_want_worth_9_at_300_s_is_afforded(store, source):
    """At 300 s the flat damper took a 9 to `no_drive`; the fade leaves
    10 x 2^-2.5 = 1.77 of it, and a lone want with nothing else against it
    clears rung 4's 8.0 -- whichever way the mute ended."""
    clocks = _Clocks(_unmute(store, source) + 300.0)
    _m, gate, task = build(store, clocks)
    seen = _Seen(gate)
    want = Candidate(source="curiosity", target=WHO, value=9.0, lowest_rung=4,
                     why="q695")
    task._decide(want, episode="e1", present=[WHO], opening=None, speaking=False)
    (decision,) = seen.decisions
    assert decision["rung"] == 4
    assert decision["damper_why"] == "post_unmute"
    assert decision["dampers"] == pytest.approx(10.0 * 2 ** -2.5, abs=1e-3)
    assert decision["why"] != "no_drive"
    assert decision["act"] is True, decision


def test_the_console_shows_the_damper_with_its_two_numbers(store):
    """`/api/social/speaking_up`'s `unmute_damper`: the gate's own constants
    and arithmetic, aged from the mute row's own stamp."""
    from brain.console import social_views

    empty = social_views.speaking_up(store)["unmute_damper"]
    assert empty == {"weight": 10.0, "half_life_s": 120.0, "muted": None,
                     "since_unmute_s": None, "now": 0.0,
                     "cleared_by_his_turn": False}
    at = _unmute(store, SOURCE_LEAVE)
    got = social_views.speaking_up(store, now=at + 120.0)["unmute_damper"]
    assert (got["weight"], got["half_life_s"]) == (moment_mod.POST_UNMUTE_DAMPER,
                                                    moment_mod.POST_UNMUTE_HL_S)
    assert got["muted"] is False and got["since_unmute_s"] == pytest.approx(120.0, abs=0.2)
    assert got["now"] == pytest.approx(5.0, abs=0.01)
    MuteSwitch(store, broadcast=lambda frame, session=None: 0,
               writer="brain.console").set(True, source=SOURCE_CONSOLE)
    muted = social_views.speaking_up(store, now=at + 120.0)["unmute_damper"]
    assert muted["muted"] is True and muted["now"] == 10.0
