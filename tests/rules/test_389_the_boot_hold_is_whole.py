"""BRIEF 389 (1): the boot hold covers every want-less act.

387's DONE named two holes in its own hold. (a) The 60 s boot hold refused the
gate's want-less bids and not the Answerer's rung-0 answers to a look, so the
minute after a restart could still glance. (b) 367's term -- the recent
want-less acts that price the next one -- was process memory, so a restart
priced the next want-less act as the first, a burst the room would notice.

Built: the Answerer is handed the same boot instant and refuses an answer in
the first `empty_bid.BOOT_HOLD_S` with the gate's own reason (`booting`, no
row, no cooldown, nothing banked); and the 367 ledger is written beside the run
in `state.social.empty_bid_run` (`recent`) and taken up when the `Moment` is
built.

Every arm drives the real `Moment`, `Answerer` and `Gate` on a real `Store`
under tmp_path, through 367's and 374's rigs.
"""

from __future__ import annotations

import ast
import pathlib

import pytest
from brain.social import bid as bid_mod
from brain.social import empty_bid, rows
from brain.social import moment as moment_mod
from brain.store import store as store_mod

from .test_367_a_bid_knows_what_caused_it import (
    OPENING,
    WHO,
    Rig,
    _glance_curiosity,
    _Hub,
    _Relay,
    rig,
)
from .test_374_an_empty_bid_not_taken_up_makes_the_next_dearer import (
    _iso,
    _rig,
    _two_unanswered,
)
from .test_social_l4 import SESSION


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return store_mod.Store.open(tmp_path / "bench-389.db")


def _booted(store, monkeypatch, *, at: float) -> Rig:
    """367's rig with the boot instant handed to the gate AND the answerer,
    as `app.py` hands them both."""
    wall = [float(at)]
    relay = _Relay()
    m = moment_mod.Moment(store, relay=relay, clock=lambda: wall[0], wall=lambda: wall[0])
    ans = bid_mod.Answerer(store, m, hub=_Hub(), relay=relay, session_id=SESSION,
                           clock=lambda: wall[0], wall=lambda: wall[0],
                           booted_at=wall[0])
    gate = moment_mod.Gate(store, m, clock=lambda: wall[0], wall=lambda: wall[0],
                           rng=None, booted_at=wall[0])
    task = moment_mod.MomentTask(store, m, clock=lambda: wall[0], gate=gate)
    monkeypatch.setattr(store_mod, "utcnow", lambda: _iso(wall[0]))
    return Rig(store, wall, m, ans, gate, task)


def _acts(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE})
            if (r.get("json") or {}).get("event") == rows.ACT]


# ------------------------------------------- (a) the Answerer's door is shut too


def test_a_rung_0_answer_in_the_first_60_s_is_refused_as_booting(store, monkeypatch):
    """WHAT REDS THIS (pre-389): the Answerer takes no boot instant and answers
    his look at once, in the minute the gate holds every want-less bid."""
    _key, t0 = _glance_curiosity(store)
    r = _booted(store, monkeypatch, at=t0)
    r.advance(10.0)
    assert r.answerer.answer(OPENING | {"who": WHO}) is None
    described = r.answerer.describe()
    assert described["declined_by"] == {empty_bid.BOOT_REFUSAL: 1}
    assert described["boot_hold_left_s"] == pytest.approx(empty_bid.BOOT_HOLD_S - 10.0)
    assert described["acts"] == 0 and _acts(store) == [], "a rule refusal writes no act"
    #: No cooldown set: the first look after the minute is answered.
    assert WHO not in r.moment._cooldowns

    r.wall[0] = t0 + empty_bid.BOOT_HOLD_S - 0.5
    assert r.answerer.answer(OPENING | {"who": WHO}) is None
    r.wall[0] = t0 + empty_bid.BOOT_HOLD_S
    row = r.answerer.answer(OPENING | {"who": WHO})
    assert row is not None and row["delivered"] is True
    assert row["rung"] in (rows.RUNG_GLANCE, rows.RUNG_EMOTION)
    assert r.answerer.describe()["declined_by"] == {empty_bid.BOOT_REFUSAL: 2}
    assert r.answerer.describe()["boot_hold_left_s"] == 0.0


def test_the_hold_is_one_rule_for_the_gate_and_the_answerer(store, monkeypatch):
    _key, t0 = _glance_curiosity(store)
    r = _booted(store, monkeypatch, at=t0)
    for dt in (0.0, 30.0, 59.0, 60.0, 90.0):
        r.wall[0] = t0 + dt
        assert r.answerer.boot_hold_left() == r.gate.boot_hold_left()
        assert r.gate.boot_hold_left() == empty_bid.boot_hold_left(t0, t0 + dt)
    assert empty_bid.boot_hold_left(None, t0) == 0.0


def test_the_brain_hands_the_answerer_its_boot_instant():
    """The wiring: `app.py` builds the one Answerer with `booted_at`, the same
    instant the gate is handed."""
    import brain.app

    tree = ast.parse(pathlib.Path(brain.app.__file__).read_text())
    for name in ("Answerer", "Gate"):
        calls = [n for n in ast.walk(tree)
                 if isinstance(n, ast.Call) and getattr(n.func, "id", None) == name]
        assert len(calls) == 1, (name, len(calls))
        kw = {k.arg: ast.unparse(k.value) for k in calls[0].keywords}
        assert kw.get("booted_at") == "self._started_mono", (name, kw)


# --------------------------------------------- (b) the 367 term survives a restart


def test_the_recent_acts_term_round_trips_a_restart(store, monkeypatch):
    """WHAT REDS THIS (pre-389): the run is kept (387) but the 367 ledger is
    not, so the new process's room term is 0 and the next want-less act is
    priced as if none had been made."""
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    before = r.moment.empty_bid_term(empty_bid.ROOM)
    named = r.moment.empty_bid_term(WHO)
    assert before > 0.0

    #: A new process on the same store, at the same instant.
    again = rig(store, at=r.wall[0])
    assert again.moment.empty_bid_term(empty_bid.ROOM) == pytest.approx(before)
    assert again.moment.empty_bid_term(WHO) == pytest.approx(named)
    assert again.moment.describe()["empty_bids_loaded"] == len(r.moment._empty_bids)
    assert again.moment.describe()["empty_bids_loaded"] >= 2

    #: And a minute later it has decayed exactly as the old process's would.
    r.advance(60.0)
    later = rig(store, at=r.wall[0])
    assert later.moment.empty_bid_term(empty_bid.ROOM) == pytest.approx(
        r.moment.empty_bid_term(empty_bid.ROOM))


def test_the_recent_acts_ride_the_run_s_own_row(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    row = store.get("state", empty_bid.RUN_STATE_KEY)["json"]
    assert tuple(row) == empty_bid.RUN_STATE_FIELDS and "recent" in row
    assert [tuple(e) for e in row["recent"]] == [
        (k, round(at, 3)) for k, at in r.moment._empty_bids]
    #: A pre-389 row (no `recent`) and a malformed one read as none; a future
    #: stamp is skipped; nothing raises.
    now = r.wall[0]
    assert empty_bid.recent_from_row({"step": 1}, now=now) == []
    assert empty_bid.recent_from_row({"recent": "x"}, now=now) == []
    assert empty_bid.recent_from_row(
        {"recent": [["room", "t"], [3, now], ["room", now + 60.0], ["room", now]]},
        now=now) == [("room", now)]


def test_a_reset_writes_the_recent_acts_too(store, monkeypatch):
    """A reset is a change and is kept (387); the ledger rides with it."""
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    assert r.moment.reset_empty_bid_run(empty_bid.RESET_ARRIVAL) is True
    row = store.get("state", empty_bid.RUN_STATE_KEY)["json"]
    assert row["step"] == 0 and len(row["recent"]) == len(r.moment._empty_bids)
