"""BRIEF 374: a bid with nothing to say, not taken up, makes the next one dearer.

Ryan, decision 141: "I'd like less bids with nothing to tell me". The evening
read of 2026-11-06 04:40Z: 41 of 44 delivered acts since 17:39:17Z were
want-less, 9.1 an hour with him present, almost none taken up -- 367's term
(`brain.social.empty_bid`) made a RUN dearer, but each refusal it caused banked
pressure on the want (design 3.4) and the pressure bought the next one back
about seven minutes later, every time.

374 extends 367's term, not a second mechanism: each want-less bid DELIVERED and
NOT TAKEN UP is a step of a run, and while the run's spacing has not elapsed the
next want-less bid's empty-bid term carries `empty_bid.RUN_HOLD_COST`; the
spacing at least doubles (7.5 min, then 15, 30, 60, held at 60). His taking a
bid up, his addressing the robot or a new arrival resets the run; a night's
absence decays it; a bid with something to say pays nothing here.

Every arm drives the REAL producers, the REAL gate through `MomentTask._decide`,
the REAL `perform` and the REAL `Answerer` on a real `Store` under tmp_path,
through 367's own rig. Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import types
from typing import Any

import pytest
from brain.social import last_bid, rows
from brain.store import store as store_mod

from mind import agenda

from .test_367_a_bid_knows_what_caused_it import (
    WHO,
    _acts,
    _felt,
    _glance_curiosity,
    rig,
)
from .test_social_l4 import SESSION

#: The rhythm drive's own words, so every act below has a cause and no want.
FELT = ("music_absent", "quiet, where there's usually music")


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return store_mod.Store.open(tmp_path / "hexapod.db")


def _empty_bid():
    """Imported in the arm, so each arm reds on its own on a tree without it."""
    from brain.social import empty_bid

    return empty_bid


def _iso(wall: float) -> str:
    return (_dt.datetime.fromtimestamp(float(wall), _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _rig(store, monkeypatch):
    """367's rig, with the store's own row stamp on the rig's wall clock, so a
    turn or a wake this file appends is stamped at the simulated instant."""
    _key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    monkeypatch.setattr(store_mod, "utcnow", lambda: _iso(r.wall[0]))
    return r


def _wantless():
    return _felt(FELT[0], text=FELT[1])


def _offer(r, *, decisions: list | None = None) -> dict[str, Any] | None:
    """One want-less candidate through the real gate; performed if admitted."""
    d = r.decide(_wantless())
    if d is None:
        return None
    if decisions is not None:
        decisions.append(d)
    out = r.perform(d)
    assert out["performed"] is True, out
    return out["act"]


def _run(r, *, seconds: float, every_s: float = 30.0,
         decisions: list | None = None) -> list[float]:
    """Offer a want-less candidate every `every_s` for `seconds`; return the
    instants of the want-less acts delivered."""
    at: list[float] = []
    end = r.wall[0] + float(seconds)
    while r.wall[0] < end:
        if _offer(r, decisions=decisions) is not None:
            at.append(r.wall[0])
        r.advance(every_s)
    return at


def _his_turn(store, *, run_id: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "what is it?", "speaker": "speaker_1",
                           "source": "voice", "run_id": run_id},
                 writer="brain.turn.engine")


def _arrival(store) -> None:
    store.append("ledger", {"source": "perception",
                            "json": {"event": "wake", "kind": "arrival:Ryan",
                                     "delivered": False}},
                 writer="perception.room")


def _two_unanswered(r) -> list[float]:
    """Two want-less bids, neither taken up: the run is at step 2."""
    at = _run(r, seconds=600.0)
    assert len(at) >= 2, (at, r.task.dropped)
    run = r.moment.describe()["empty_bid_run"]
    assert run["step"] >= 2
    return at


# ------------------------------------------- spacing at least doubles


def test_four_wantless_bids_none_taken_up_are_spaced_at_least_doubling(store, monkeypatch):
    """WHAT REDS THIS (pre-374): 367's term alone, with pressure banked on every
    refusal it caused, let the same drive back every few minutes, so the gaps
    stayed flat rather than doubling."""
    r = _rig(store, monkeypatch)
    at = _run(r, seconds=3.0 * 3600.0)
    assert len(at) >= 5, at
    gaps = [b - a for a, b in zip(at, at[1:], strict=False)]
    eb = _empty_bid()
    #: Each gap at least the step's spacing, and at least double the one before,
    #: until the spacing is held at its cap.
    assert gaps[0] >= eb.RUN_FIRST_SPACING_S
    for before, after in zip(gaps[:3], gaps[1:4], strict=True):
        assert after >= min(eb.RUN_SPACING_CAP_S, 2.0 * before), gaps
    assert all(g >= eb.RUN_SPACING_CAP_S for g in gaps[3:]), gaps
    #: The brief's own ladder: about 7 minutes, then 15, 30, 60.
    assert eb.RUN_FIRST_SPACING_S == 450.0 and eb.RUN_SPACING_CAP_S == 3600.0
    #: And the refusals in between are the PRICE, not a door: `cost`.
    assert r.task.dropped.get("cost", 0) > 0


# ------------------------------------------- what resets the run


def test_a_take_up_resets_the_run(store, monkeypatch):
    """WHAT REDS THIS (pre-374): nothing reads a take-up; the run has no step."""
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    r.advance(30.0)
    _his_turn(store, run_id="r-374-up")
    assert last_bid.take_up_run(store, "r-374-up", session_id=SESSION) is True
    #: Past his turn's own damper (202), well inside the step-2 spacing (900 s).
    r.advance(150.0)
    decisions: list[dict[str, Any]] = []
    act = _offer(r, decisions=decisions)
    assert act is not None, r.task.dropped
    (d,) = decisions
    assert d["empty_bid_step"] == 0 and d["empty_bid_hold"] == 0.0
    run = r.moment.describe()["empty_bid_run"]
    assert run["reset_by"] == _empty_bid().RESET_TAKE_UP
    assert run["resets"][_empty_bid().RESET_TAKE_UP] == 1
    assert run["step"] == 1


def test_an_arrival_resets_the_run(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    #: Refused while the run holds...
    r.advance(30.0)
    assert _offer(r) is None and r.last_refusal() == "cost"
    #: ...and a new arrival, nothing said, resets it.
    r.advance(30.0)
    _arrival(store)
    r.advance(30.0)
    decisions: list[dict[str, Any]] = []
    assert _offer(r, decisions=decisions) is not None, r.task.dropped
    assert decisions[0]["empty_bid_step"] == 0
    assert r.moment.describe()["empty_bid_run"]["reset_by"] == _empty_bid().RESET_ARRIVAL


def test_his_addressing_the_robot_resets_the_run(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    #: Outside the last bid's take-up window (600 s), so this is not a take-up.
    r.advance(last_bid.window_s() + 60.0)
    _his_turn(store, run_id="r-374-addr")
    assert last_bid.take_up_run(store, "r-374-addr", session_id=SESSION) is False
    r.advance(150.0)
    decisions: list[dict[str, Any]] = []
    assert _offer(r, decisions=decisions) is not None, r.task.dropped
    assert decisions[0]["empty_bid_step"] == 0
    assert r.moment.describe()["empty_bid_run"]["reset_by"] == _empty_bid().RESET_ADDRESSED


def test_a_nights_absence_decays_the_run(store, monkeypatch):
    eb = _empty_bid()
    run = eb.Run()
    for i in range(4):
        eb.note_run(run, now=1000.0 + i * 3600.0)
    last = run.last_at
    assert eb.run_state(run, now=last)["step"] == 4
    assert eb.run_state(run, now=last + eb.RUN_STEP_DECAY_S)["step"] == 3
    #: A night (eight hours) and the run is gone: the next bid starts a new one.
    assert eb.run_state(run, now=last + 8.0 * 3600.0)["step"] == 0
    assert eb.hold(run, now=last + 8.0 * 3600.0) == 0.0


# ------------------------------------------- a want is untouched


def test_a_topic_item_goes_at_the_moment_a_wantless_bid_is_refused(store, monkeypatch):
    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    r.advance(30.0)
    #: The want-less bid, refused on the run's price...
    refused = r.gate.decide(_wantless(), episode="refused", present=[WHO])
    assert refused["act"] is False and refused["why"] == "cost"
    assert refused["empty_bid_hold"] == _empty_bid().RUN_HOLD_COST
    assert refused["empty_bid"] >= _empty_bid().RUN_HOLD_COST
    #: ...and at the same instant a topic item at the same value goes.
    t = r.wall[0]
    state = agenda.load(store)
    item = agenda.Item(subject="whether the kettle ever got descaled",
                       origin="topic", target=WHO)
    agenda.add(state, item, now=t)
    agenda.save(store, state)
    row = next(x for x in agenda.load(store)["items"] if x["id"] == item.ident())
    wanted = dataclasses.replace(agenda.to_candidate(row, now=t),
                                 value=refused["value"], lowest_rung=rows.RUNG_COMPOSED)
    d = r.decide(wanted)
    assert d is not None, r.task.dropped
    assert d["wantless"] is False and d["empty_bid"] == 0.0
    assert d["empty_bid_hold"] == 0.0
    out = r.perform(d)
    assert out["performed"] is True and out["act"]["want"]
    #: And the want did not advance the run.
    assert r.moment.describe()["empty_bid_run"]["step"] >= 2


# ------------------------------------------- the step travels


def test_the_step_is_on_the_act_row_and_in_health(store, monkeypatch):
    from brain.app import Brain

    r = _rig(store, monkeypatch)
    _two_unanswered(r)
    wantless = [a for a in _acts(store) if not a["want"]]
    assert [a["cause"]["empty_bid_step"] for a in wantless[:2]] == [0, 1]
    assert "empty_bid_step" in last_bid.CAUSE_HEALTH_FIELDS

    fake = types.SimpleNamespace(store=store, social_moment_task=r.task)
    fake._addressing_health = dict
    fake._decision_health = dict
    fake._addressed_shadow_health = dict
    fake._last_bid_health = lambda: Brain._last_bid_health(fake)
    fake.read_social_store_health = lambda: Brain.read_social_store_health(fake)
    got = Brain.social_health(fake)
    assert got["last_bid_cause"]["empty_bid_step"] == wantless[-1]["cause"]["empty_bid_step"]
    run = got["moment"]["empty_bid_run"]
    eb = _empty_bid()
    assert tuple(run) == eb.RUN_HEALTH_FIELDS
    assert run["step"] == len(wantless)
    assert run["spacing_s"] >= 2.0 * eb.RUN_FIRST_SPACING_S
    assert run["hold_left_s"] > 0.0
    assert run["hold_cost"] == eb.RUN_HOLD_COST


# ------------------------------------------- the evening, replayed


def test_a_replay_of_the_evening_yields_under_three_wantless_bids_an_hour(store, monkeypatch):
    """The read's shape: him present all evening, a want-less candidate on
    offer every 30 s, none taken up, and his voice twice -- at the two- and
    four-hour marks -- which resets the run each time. WHAT REDS THIS
    (pre-374): 367 alone delivered well over 3 an hour on this shape."""
    r = _rig(store, monkeypatch)
    hours = 6.0
    at: list[float] = []
    for part in range(3):
        if part:
            _his_turn(store, run_id=f"r-374-evening-{part}")
        at += _run(r, seconds=2.0 * 3600.0)
    per_hour = len(at) / hours
    assert per_hour < 3.0, (len(at), per_hour)
    #: And not silenced: the run gives way, it does not shut the door.
    assert per_hour > 1.0, (len(at), per_hour)
