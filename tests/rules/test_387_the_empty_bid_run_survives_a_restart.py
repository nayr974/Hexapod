"""BRIEF 387 (2): the empty-bid run survives a restart, and no want-less bid in
the first 60 s after boot.

The evening read of 2026-11-06: 374's run lived in memory, so each of the nine
restarts began at step 0 and was followed by a bid burst (3 acts inside 0.2 s
at 17:21:01Z). Built: the run (step, last gap, resets) is written to
`state.social.empty_bid_run` on every change and read when the `Moment` is
built; and the gate refuses a want-less bid as `booting` for
`empty_bid.BOOT_HOLD_S` after the process's boot instant, a rule refusal that
banks no pressure and that epsilon cannot override.

Every arm drives 374's rig: the real gate through `MomentTask._decide`, the real
`perform`, the real `Answerer`, on a real `Store` under tmp_path. Every instant
is derived from a row this file seeds.
"""

from __future__ import annotations

import ast
import dataclasses
import pathlib

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import store as store_mod
from mind.candidates import pressure_key

from mind import agenda

from .test_367_a_bid_knows_what_caused_it import (
    WHO,
    Rig,
    _glance_curiosity,
    _Hub,
    _Relay,
    rig,
)
from .test_374_an_empty_bid_not_taken_up_makes_the_next_dearer import (
    _iso,
    _offer,
    _rig,
    _two_unanswered,
    _wantless,
)
from .test_social_l4 import SESSION


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return store_mod.Store.open(tmp_path / "bench-387.db")


def _empty_bid():
    from brain.social import empty_bid

    return empty_bid


def _restarted(store, monkeypatch, *, at: float) -> Rig:
    """A NEW process on the same store: a fresh moment, gate and task."""
    r = rig(store, at=at)
    monkeypatch.setattr(store_mod, "utcnow", lambda: _iso(r.wall[0]))
    return r


def _booted(store, monkeypatch, *, at: float) -> Rig:
    """374's rig, its gate given the process's boot instant as `app.py` does."""
    wall = [float(at)]
    relay = _Relay()
    m = moment_mod.Moment(store, relay=relay, clock=lambda: wall[0], wall=lambda: wall[0])
    ans = bid_mod.Answerer(store, m, hub=_Hub(), relay=relay, session_id=SESSION,
                           clock=lambda: wall[0], wall=lambda: wall[0])
    gate = moment_mod.Gate(store, m, clock=lambda: wall[0], wall=lambda: wall[0],
                           rng=None, booted_at=wall[0])
    task = moment_mod.MomentTask(store, m, clock=lambda: wall[0], gate=gate)
    monkeypatch.setattr(store_mod, "utcnow", lambda: _iso(wall[0]))
    return Rig(store, wall, m, ans, gate, task)


# ------------------------------------------------------- the run round-trips


def test_the_run_round_trips_a_restart(store, monkeypatch):
    """WHAT REDS THIS (pre-387): the new process's run is a fresh `Run()` at
    step 0, so the first want-less bid after the restart goes at once."""
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    before = r.moment.describe()["empty_bid_run"]
    assert before["step"] >= 2

    again = _restarted(store, monkeypatch, at=r.wall[0] + 30.0)
    after = again.moment.describe()["empty_bid_run"]
    for field in ("step", "last_at", "last_gap_s", "resets"):
        assert after[field] == before[field], (field, before, after)
    assert again.moment.describe()["empty_bid_run_loaded"] is True
    #: And it still prices: the next want-less bid is refused on the run's hold.
    assert _offer(again) is None and again.last_refusal() == "cost"
    d = again.gate.decide(_wantless(), episode="after-restart", present=[WHO])
    assert d["why"] == "cost" and d["empty_bid_step"] == before["step"]
    assert d["empty_bid_hold"] == _empty_bid().RUN_HOLD_COST


def test_a_reset_is_kept_across_a_restart(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    eb = _empty_bid()
    assert r.moment.reset_empty_bid_run(eb.RESET_ARRIVAL) is True
    again = _restarted(store, monkeypatch, at=r.wall[0] + 30.0)
    run = again.moment.describe()["empty_bid_run"]
    assert run["step"] == 0 and run["reset_by"] == eb.RESET_ARRIVAL
    assert run["resets"][eb.RESET_ARRIVAL] == 1


def test_the_row_is_written_on_each_change(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    eb = _empty_bid()
    got = store.get("state", eb.RUN_STATE_KEY)
    assert got is not None
    row = got["json"]
    assert tuple(row) == eb.RUN_STATE_FIELDS
    assert row["step"] == r.moment.describe()["empty_bid_run"]["step"]
    assert r.moment.describe()["empty_bid_run_writes"] == row["step"]
    #: An unreadable row is a fresh run, never a raise.
    assert eb.run_from_row({"step": "two"}) is None
    assert eb.run_from_row({"step": 3, "last_at": None}).step == 0


# ------------------------------------------------- the minute after boot


def test_no_wantless_bid_in_the_first_60_s_after_boot(store, monkeypatch):
    """WHAT REDS THIS (pre-387): the gate has no boot instant; the first
    want-less candidate after a restart is delivered at once."""
    _key, t0 = _glance_curiosity(store)
    r = _booted(store, monkeypatch, at=t0)
    eb = _empty_bid()
    offered = 0
    while r.wall[0] < t0 + eb.BOOT_HOLD_S:
        assert _offer(r) is None, r.task.dropped
        offered += 1
        r.advance(10.0)
    assert offered == 6 and r.task.dropped == {eb.BOOT_REFUSAL: offered}
    r.wall[0] = t0 + eb.BOOT_HOLD_S - 1.0
    d = r.gate.decide(_wantless(), episode="inside", present=[WHO])
    assert d["why"] == eb.BOOT_REFUSAL and d["booting"] is True
    r.wall[0] = t0 + eb.BOOT_HOLD_S
    #: A rule, not a price: nothing banked for the want it held back.
    assert r.moment.pressure_of(pressure_key(_wantless()), now=r.wall[0]) == 0.0
    assert r.gate.describe()["boot_hold_left_s"] == 0.0
    #: And once the minute is out the bid goes.
    assert _offer(r) is not None, r.task.dropped


def test_a_want_is_delivered_inside_the_boot_minute(store, monkeypatch):
    _key, t0 = _glance_curiosity(store)
    r = _booted(store, monkeypatch, at=t0)
    r.advance(5.0)
    t = r.wall[0]
    state = agenda.load(store)
    item = agenda.Item(subject="whether the kettle ever got descaled",
                       origin="topic", target=WHO)
    agenda.add(state, item, now=t)
    agenda.save(store, state)
    row = next(x for x in agenda.load(store)["items"] if x["id"] == item.ident())
    wanted = dataclasses.replace(agenda.to_candidate(row, now=t),
                                 lowest_rung=rows.RUNG_COMPOSED)
    d = r.decide(wanted)
    assert d is not None, r.task.dropped
    assert d["wantless"] is False and d["booting"] is False


def test_the_brain_hands_the_gate_its_boot_instant():
    """The wiring: `app.py` builds the one social gate with `booted_at`."""
    import brain.app

    #: The module as imported, so the pin reads the tree under test.
    tree = ast.parse(pathlib.Path(brain.app.__file__).read_text())
    calls = [n for n in ast.walk(tree)
             if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "Gate"]
    assert len(calls) == 1, len(calls)
    kw = {k.arg: ast.unparse(k.value) for k in calls[0].keywords}
    assert kw.get("booted_at") == "self._started_mono", kw
