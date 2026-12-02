"""BRIEF 382: above a threshold, a reaction is spoken at once.

Ryan, decision 149: "there should be a treshhold where something causes the
robot to immediately speak. Something novel or related to conversation?" and
decision 150: "If I pick up the coffee a few minutes later that would be a good
time for it to speak up on its own, even if the conversation is no longer
open."

380 made a striking scene event a `reaction` agenda item (value 9.0, a 120 s
shelf) spent at the decider's ordinary pace. A reaction is IMMEDIATE when

  (a) its event is above the strong band on BOTH novelty and salience
      (`inner_life.IMMEDIATE_BAND`, the detector's own constants, one tuple), or
  (b) the event's content words match a turn of his or the robot's from the
      last HOUR, flag open or not, by the bind's own lexical score above the
      bind's threshold (`inner_life.BIND_SCORE_FLOOR`).

An immediate reaction carries a `must_by` -- the one social decider's existing
immediacy, an obligation -- so it is spoken at rung 4 on the next tick with no
opening, never over his speech (deferred while his turn is live, dropped
unsaid when its shelf passes first), under the last one's pressure (485:
the old minute is its half-life).

Every instant is derived from a row this file seeds; no date literal. The
store is a tmp_path file that is not named `hexapod.db`.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop import say as say_task
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import bid as bid_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.social.scene import conversation_block, scene_row
from brain.store import Store
from brain.store import store as store_mod
from mind.common import DEFAULT_TZ, append_ledger, epoch, iso

from mind import agenda, worth

from .test_367_a_bid_knows_what_caused_it import rig
from .test_social_l4 import SESSION, _SubmitEngine

#: The event SEV wrote, and a turn of his that shares two content words with it.
MUG_EVENT = "picks up the blue mug from the desk"
MUG_TURN = "remind me to wash the blue mug before the meeting"
OTHER_TURN = "the dentist moved the appointment to thursday"
REACTION = "that is the blue mug you meant to wash"


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-382.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """Noon of the local day of a row this file seeds, so a run of offers
    minutes apart never crosses midnight."""
    append_ledger(store, il.LEDGER_SOURCE, {"event": "bench.382.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    local = _dt.datetime.fromtimestamp(float(ts), ZoneInfo(DEFAULT_TZ))
    return local.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def arming(*, text: str = MUG_EVENT, novelty: float, salience: float, at: float,
           ledger_id: int = 41) -> dict[str, Any]:
    """The `armed[scene_change]` value a scene pass is handed, through the
    faculty's own `SceneEvent.arming`."""
    ev = il.SceneEvent(ledger_id=ledger_id, text=text, novelty=novelty,
                       salience=salience, ts=at - 2.0, id=f"sev_{ledger_id}",
                       actor="Ryan")
    return ev.arming(at=at)


def react(store, event: dict[str, Any], *, now: float,
          want: str = REACTION) -> dict[str, int]:
    """One scene pass's REACT line, applied by the mind as `_pass` applies it,
    on the robot's own session (`MindConfig.session_id`, "reachy")."""
    _r, effects, _p, _t = deliver.parse_output(f"REACT {want}",
                                               effect_re=deliver.INNER_LIFE_RE)
    return il.apply_effects(store, effects, now=now, event=event)


def turn(store, monkeypatch, text: str, *, at: float, role: str = "user",
         source: str | None = "voice", session: str = SESSION) -> None:
    """One turn, stamped at `at` by the store's own clock."""
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))
    row: dict[str, Any] = {"session_id": session, "role": role, "text": text,
                           "run_id": f"run-{int(at)}-{role}"}
    if source is not None:
        row["source"] = source
    store.append("turns", row, writer="brain.turn.engine")


def reactions(store) -> list[dict[str, Any]]:
    return [r for r in agenda.load(store)["items"]
            if r.get("origin") == agenda.REACTION_ORIGIN]


def say_rows(store) -> list[dict[str, Any]]:
    """`mind_say`'s reaction rows, in order."""
    return [r["json"] for r in store.query("ledger", where={"source": say_task.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == "mind.say"
            and r["json"].get("trigger") == say_task.TRIGGER_REACTION]


def scene(store, at: float, *, his_turn: bool = False) -> None:
    """`state.social.scene` as the scene writer writes it, the conversation
    flag CLOSED (idle, ended) unless his turn is live (speech onset busy)."""
    conv = conversation_block(runs_in_flight=0, speaking=False, onset_busy=his_turn,
                              since_last_turn_end_s=None if his_turn else 600.0,
                              muted=False)
    store.set("state", rows.SCENE_STATE,
              {"json": scene_row(people=[], conversation=conv, ts=iso(at))},
              writer="brain.social.scene")


def tick(r, *, his_turn: bool = False) -> list[dict[str, Any]]:
    """One decider tick on the rig's wall clock; the decisions it returned."""
    scene(r.store, r.wall[0], his_turn=his_turn)
    out = r.task.tick()
    return list((out or {}).get("decisions") or [])


def spoken(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [d for d in decisions if d.get("act")
            and (d.get("origin") == agenda.REACTION_ORIGIN)]


def scene_counts(store, now: float) -> dict[str, Any]:
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: now)
    loop.inner_life = il.InnerLife(loop)
    return loop.health()["inner_life"]["scene"]


# ------------------------------------------------------------- (a) the band


def test_the_band_is_the_detectors_own_strong_band_one_tuple():
    from brain.context import blocks

    assert il.IMMEDIATE_BAND == (il.SCENE_NOVELTY_FLOOR, blocks.SEV_STRONG)
    assert il.IMMEDIATE_BAND == (pytest.approx(0.6), pytest.approx(0.6))


def test_a_strong_and_salient_events_reaction_is_spent_at_the_spoken_rung_on_the_next_tick(
        store, monkeypatch):
    """WHAT REDS THIS (pre-382): a reaction waited for an opening like any
    want; with no opening the next tick decided nothing."""
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.7, at=now), now=now)
    [item] = reactions(store)
    assert item.get("immediate") == il.IMMEDIATE_STRONG
    r = rig(store, at=now + 1.0)
    got = spoken(tick(r))
    assert len(got) == 1, r.task.dropped
    assert got[0]["rung"] == rows.RUNG_WORDS == 4
    assert got[0]["opening"] is None, "no opening was waited for"
    assert got[0]["wantless"] is False and got[0]["empty_bid_hold"] == 0.0


def test_a_strong_but_unsalient_event_is_not_immediate(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.4, at=now), now=now)
    [item] = reactions(store)
    assert not item.get("immediate") and item.get("must_by") is None
    #: the writer's row records the judgment: not immediate
    [row] = say_rows(store)
    assert "immediate" in row and row["immediate"] is None, row
    #: stays as 380 built it: 9.0, at an opening's pace
    assert item["value"] == agenda.VALUE_BY_ORIGIN[agenda.REACTION_ORIGIN] == 9.0
    r = rig(store, at=now + 1.0)
    assert spoken(tick(r)) == []


# ------------------------------------------------- (b) related to conversation


def test_an_event_matching_a_turn_of_20_minutes_ago_with_the_flag_closed_is_immediate(
        store, monkeypatch):
    """Decision 150: the flag is closed, the turn is 20 minutes old, the event
    is FAINT (under the band on both) -- and it is immediate, the match named."""
    now = seeded_now(store)
    turn(store, monkeypatch, MUG_TURN, at=now - 1200.0)
    turn(store, monkeypatch, "sure, I will remind you", at=now - 1195.0,
         role="assistant", source=None)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.4, salience=0.35, at=now), now=now)
    [item] = reactions(store)
    assert item.get("immediate") == il.IMMEDIATE_CONVERSATION
    match = item.get("immediate_match") or ""
    assert "blue" in match and "mug" in match, match
    r = rig(store, at=now + 1.0)
    assert len(spoken(tick(r))) == 1, r.task.dropped


def test_the_robots_own_turn_matches_too(store, monkeypatch):
    now = seeded_now(store)
    turn(store, monkeypatch, "your blue mug is still on the desk", at=now - 600.0,
         role="assistant", source=None)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.4, salience=0.35, at=now), now=now)
    [item] = reactions(store)
    assert item.get("immediate") == il.IMMEDIATE_CONVERSATION


def test_one_matching_nothing_or_only_a_turn_of_two_hours_ago_is_not(store, monkeypatch):
    now = seeded_now(store)
    turn(store, monkeypatch, MUG_TURN, at=now - 7200.0)
    turn(store, monkeypatch, OTHER_TURN, at=now - 300.0)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.4, salience=0.35, at=now), now=now)
    [item] = reactions(store)
    assert not item.get("immediate"), item
    [row] = say_rows(store)
    assert "immediate" in row and row["immediate"] is None, row
    r = rig(store, at=now + 1.0)
    assert spoken(tick(r)) == []


# ------------------------------------------- never over his speech; the shelf


def test_his_live_turn_defers_it_and_a_121_s_shelf_drops_it(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.7, at=now), now=now)
    r = rig(store, at=now + 1.0)
    #: he is speaking: deferred, every tick he speaks
    assert spoken(tick(r, his_turn=True)) == []
    r.advance(30.0)
    assert spoken(tick(r, his_turn=True)) == []
    #: his turn outlives the shelf: at 121 s it is dropped unsaid
    r.advance(agenda.REACTION_SHELF_S + 1.0 - 31.0)
    assert spoken(tick(r)) == []
    counts = scene_counts(store, r.wall[0])
    assert counts["immediate"] == 1
    assert counts["spoken"] == 0
    assert counts["dropped_speech"] == 1 and counts["dropped_shelf"] == 0


def test_his_turn_ending_inside_the_shelf_lets_it_be_spoken(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.7, at=now), now=now)
    r = rig(store, at=now + 1.0)
    assert spoken(tick(r, his_turn=True)) == []
    r.advance(10.0)
    assert len(spoken(tick(r))) == 1, r.task.dropped


def test_a_shelf_passing_with_no_speech_is_dropped_shelf(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.7, at=now), now=now)
    r = rig(store, at=now + agenda.REACTION_SHELF_S + 1.0)
    assert spoken(tick(r)) == []
    counts = scene_counts(store, r.wall[0])
    assert counts["dropped_shelf"] == 1 and counts["dropped_speech"] == 0


# ------------------------------------------------- the cause and the counts


def test_the_cause_fields_and_the_health_counts(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    react(store, arming(novelty=0.8, salience=0.7, at=now, ledger_id=77), now=now)
    r = rig(store, at=now + 1.0)
    [decision] = spoken(tick(r))
    #: the real words job, against the engine's own submit contract
    engine = _SubmitEngine(store, REACTION, run_id="run-382")
    out = asyncio.run(perform_mod.perform(decision, store=store, engine=engine,
                                          answerer=r.answerer, speech_enabled=True,
                                          tts_ok=lambda: True, session_id=SESSION,
                                          opening=None, now=r.wall[0]))
    assert out["performed"] is True, out
    cause = out["act"]["cause"]
    assert tuple(cause) == bid_mod.CAUSE_FIELDS
    assert cause["kind"] == bid_mod.CAUSE_EVENT == "event"
    assert cause["source"] == "77" and cause["why"] == MUG_EVENT
    assert cause["immediate"] is True
    assert cause["immediate_by"] == il.IMMEDIATE_STRONG
    #: said once is said: the next tick does not say it again
    r.advance(61.0)
    assert spoken(tick(r)) == []
    counts = scene_counts(store, r.wall[0])
    assert set(counts) == set(il.SCENE_HEALTH_FIELDS)
    assert (counts["immediate"], counts["spoken"], counts["dropped_shelf"],
            counts["dropped_speech"]) == (1, 1, 0, 0)


def test_an_ordinary_acts_cause_says_not_immediate(store, monkeypatch):
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    #: BRIEF 726b: an ordinary reaction rests on the camera alone and reaches
    #: words by a door: here its one Tier B answer names a held line of his
    #: sharing a subject word ("kettle"; the mug and the desk name none).
    react(store, arming(text="lifts the kettle off the shelf", novelty=0.8, salience=0.4,
                        at=now), now=now)
    (row,) = reactions(store)
    worth.note_joins(store, worth.joins_key(row), 2, "the kettle", now=now,
                     held="He said the kettle has been leaking",
                     question=row.get("event_text", ""))
    r = rig(store, at=now + 1.0)
    cands = [c for c in r.task._agenda_candidates({"people": []}, now + 1.0)
             if (c.meta or {}).get("origin") == agenda.REACTION_ORIGIN]
    d = r.decide(cands[0])
    assert d is not None
    cause = bid_mod.cause_of(d)
    assert cause["immediate"] is False and cause["immediate_by"] is None


# ------------------------------------------------------------- the bounds


def test_at_most_one_immediate_reaction_a_minute_and_no_days_cap(store, monkeypatch):
    """BRIEF 484 (8): the eight a day is gone (the arming each reacts to has
    already cleared the scene pressure). BRIEF 485 (1): the minute is the
    half-life of a pressure; an event just over the band waits about it."""
    now = seeded_now(store)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))

    #: one thing per offer, so no want is the agenda's duplicate of another
    things = ("kettle", "lamp", "parcel", "book", "plant", "guitar", "camera",
              "scarf", "teapot", "radio", "kite", "drum")

    def offer(at: float, n: int) -> dict[str, Any]:
        thing = things[n]
        react(store, arming(text=f"lifts the {thing} off the shelf",
                            novelty=0.8, salience=0.7, at=at, ledger_id=100 + n),
              now=at, want=f"is that {thing} heavier than it looks")
        return next(r for r in reactions(store) if r["event_id"] == str(100 + n))

    assert offer(now, 0).get("immediate") == il.IMMEDIATE_STRONG
    second = offer(now + 30.0, 1)
    assert not second.get("immediate"), "inside the minute: as 380 built it"
    assert second.get("must_by") is None
    at = now + il.IMMEDIATE_HL_S + 1.0
    assert offer(at, 2).get("immediate")
    for n in range(3, len(things)):
        at += il.IMMEDIATE_HL_S + 1.0
        assert offer(at, n).get("immediate"), n
    said = say_rows(store)
    assert [s.get("immediate_refused") for s in said if s.get("immediate_refused")] \
        == [say_task.IMMEDIATE_REFUSED_PRESSURE]


