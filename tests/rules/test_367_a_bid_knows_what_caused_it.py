"""BRIEF 367: a bid knows what caused it, and an empty bid is rarer.

Ryan, decision 141: "I'd like less bids with nothing to tell me then, and when
a bid comes the robot should know that it had nothing to tell me but maybe the
pressure that caused the bid".

Every arm drives the REAL producers (`curiosity.candidates`, `rhythm.
candidate_for`, `agenda.to_candidate`), the REAL gate through
`MomentTask._decide`, the REAL `perform` and the REAL `Answerer`, on a real
`Store` under tmp_path. Every instant is derived from a row this file seeds
(the curiosity row's own `last_touched_ts`, the act row's `ts`, the kept row's
`at`): there is no date literal here.

WHO A WANT-LESS ACT IS AIMED AT (trap 1, `brain.social.empty_bid`): the act's
`who` when it is a NAMED key, else the opening's named `who`, else the ROOM;
a named key pays its own counter plus the room's, the ROOM pays every counter.
So `id:Ryan`, `null` and `anon:450ed9` -- one man, three spellings, on
consecutive live bids of 2026-11-01 -- cannot escape one another.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
import types
from typing import Any

import pytest
from brain.context import blocks
from brain.context.self_block import compose
from brain.social import bid as bid_mod
from brain.social import last_bid, rows
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.store import Store

from mind import agenda, curiosity, loom, residents, rhythm

from .test_social_l4 import SESSION, _SubmitEngine

WHO = "id:Ryan"
ANON = "anon:450ed9"
OPENING = {"event": rows.OPENING, "kind": rows.OPENING_ATTENTIVE}


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return Store.open(tmp_path / "hexapod.db")


#: The brief's three knob names, spelled as the brief spells them (and pinned
#: equal to the modules' own constants in the knobs arm).
HABITUATION_ENV = "BRAIN_SOCIAL_CURIOSITY_HABITUATION"
EMPTY_BID_COST_ENV = "BRAIN_SOCIAL_EMPTY_BID_COST"
EMPTY_BID_HALF_LIFE_ENV = "BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S"


@pytest.fixture(autouse=True)
def _knobs_at_default(monkeypatch):
    for name in (HABITUATION_ENV, EMPTY_BID_COST_ENV, EMPTY_BID_HALF_LIFE_ENV,
                 last_bid.WINDOW_ENV):
        monkeypatch.delenv(name, raising=False)


def _empty_bid():
    """Imported in the arm, so each arm reds on its own on a tree without it."""
    from brain.social import empty_bid

    return empty_bid


def _no_run_hold(monkeypatch) -> None:
    """BRIEF 374 holds a want-less bid while its run's spacing is owed; the arms
    that drive several want-less acts minutes apart price 367's term ALONE, so
    they set the hold's price to 0. 374's own file drives the hold."""
    monkeypatch.setattr(_empty_bid(), "RUN_HOLD_COST", 0.0)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


class _Relay:
    def set_policy(self, policy, *, now=None) -> bool:
        return True


class _Hub:
    def broadcast_robot(self, session_id, frame):
        return (1, 0)

    def robot_clients(self, session_id):
        return ["c"]


@dataclasses.dataclass
class Rig:
    """One moment shared by the gate and the answerer, as `app.py` wires them,
    on one driven wall clock."""

    store: Any
    wall: list[float]
    moment: Any
    answerer: Any
    gate: Any
    task: Any
    episodes: int = 0

    def advance(self, seconds: float) -> None:
        self.wall[0] += float(seconds)

    def decide(self, candidate: Any, *, present=(WHO,),
               opening: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """`MomentTask._decide`, one fresh episode per call (the once-per-episode
        rule is not what these arms are about)."""
        self.episodes += 1
        return self.task._decide(candidate, episode=f"e{self.episodes}",
                                 present=list(present), opening=opening,
                                 speaking=False)

    def last_refusal(self) -> str:
        return max(self.task.dropped, key=self.task.dropped.get) if self.task.dropped else ""

    def perform(self, decision: dict[str, Any]) -> dict[str, Any]:
        return run(perform_mod.perform(decision, store=self.store,
                                       answerer=self.answerer, session_id=SESSION,
                                       now=self.wall[0]))


def rig(store, *, at: float) -> Rig:
    wall = [float(at)]
    relay = _Relay()
    m = moment_mod.Moment(store, relay=relay, clock=lambda: wall[0], wall=lambda: wall[0])
    ans = bid_mod.Answerer(store, m, hub=_Hub(), relay=relay, session_id=SESSION,
                           clock=lambda: wall[0], wall=lambda: wall[0])
    gate = moment_mod.Gate(store, m, clock=lambda: wall[0], wall=lambda: wall[0], rng=None)
    task = moment_mod.MomentTask(store, m, clock=lambda: wall[0], gate=gate)
    return Rig(store, wall, m, ans, gate, task)


def _glance_curiosity(store, *, label: str = "lamp base") -> tuple[str, float]:
    """A glance curiosity through its real writer, as `_note_view` arms one.
    Returns its key and the row's own stamp (the arm's instant)."""
    question = f"A {label} has appeared where there was none"
    t = time.time()
    key = residents.arm_curiosity(store, now=t, faculty="brain.social.moment",
                                  kind=residents.KIND_VIEW_OBJECT,
                                  arm_id=f"view.object.{label.replace(' ', '-')}",
                                  question=question, watch_terms=[label],
                                  refractory_s=600.0, about=label)
    row = residents._raw(store, key)
    assert row is not None and row.get("question") == question, (key, row)
    return key, float(row["last_touched_ts"])


def _candidate(store, key: str, *, now: float, people=(WHO,)):
    scene = {"people": [{"who": p} for p in people]}
    got = [c for c in curiosity.candidates(store, now, scene) if c.why == key]
    return got[0] if got else None


def _felt(kind: str, *, text: str = ""):
    """A rhythm candidate from its real builder, asked at rung 2: rung 3's
    composition needs a valence the moment task never passes (`_perform`
    threads none), and these arms are about the cause, not the face."""
    return dataclasses.replace(rhythm.candidate_for(kind, text=text),
                               lowest_rung=rows.RUNG_COMPOSED)


def _acts(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == rows.ACT]


def _self_state(store) -> dict[str, Any]:
    out = {}
    for key, _ in blocks.SELF_LINES:
        got = store.get("state", key)
        out[key] = None if got is None else got.get("json")
    return out


def _just_now(store, *, now: float) -> list[str]:
    """The kept act's line as the turn carries it: BRIEF 556 MOVED a wordless
    act of its own to its own tail slot (`last_bid.line`); an answer to his
    look stays in the Self block. Both are read."""
    state = _self_state(store)
    lines = [line for line in compose(state, now=now) if line.startswith("Just now")]
    slot = last_bid.line(state.get(last_bid.STATE_KEY), now=now,
                         agenda=state.get(agenda.STATE))
    return lines + ([slot] if slot else [])


def _kept_at(store) -> float:
    kept = last_bid.read(store)
    assert kept is not None
    return float(kept["at"])


# ------------------------------------------- (1) every act carries its cause


def test_a_curiosity_acts_row_and_last_bid_carry_its_cause(store):
    """WHAT REDS THIS (pre-367): the act row's `why` was the gate's literal
    "act", it had no `cause`, its `opening` was hardcoded None, and `last_bid`
    dropped the act because its want was empty."""
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    decision = r.decide(_candidate(store, key, now=t0),
                        opening=OPENING | {"who": WHO})
    assert decision is not None and decision["act"] is True, r.task.dropped
    out = r.perform(decision)
    assert out["performed"] is True, out

    (act,) = _acts(store)
    assert act["why"] == key != "act"
    assert act["opening"] == rows.OPENING_ATTENTIVE
    assert act["want"] == ""
    assert set(act) == rows.ACT_KEYS
    cause = act["cause"]
    assert tuple(cause) == bid_mod.CAUSE_FIELDS
    assert cause == {"kind": "curiosity", "source": key, "why": "lamp base",
                     "value": pytest.approx(4.0, abs=1e-3),
                     "cost": 3.0, "pressure": 0.0,
                     #: BRIEF 707: the gain carries this curiosity's own
                     #: taste (its record's history), so act_p is derived.
                     "act_p": pytest.approx(4.0 * (1.0 + decision["gain"]), abs=1e-3),
                     "empty_bid": 0.0,
                     "opening": rows.OPENING_ATTENTIVE,
                     #: BRIEF 374: the first want-less bid of a run is step 0.
                     "empty_bid_step": 0,
                     #: BRIEF 382: no reaction, so not immediate.
                     "immediate": False, "immediate_by": None,
                     "immediate_match": None}

    kept = last_bid.read(store)
    assert kept is not None and kept["state"] == last_bid.STATE_CAUSE
    assert kept["cause"] == cause and kept["want"] == ""


def test_a_bid_answer_glance_records_that_it_answered_his_look(store):
    _key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    row = r.answerer.answer(OPENING | {"who": WHO})
    assert row is not None and row["delivered"] is True
    assert row["cause"]["kind"] == bid_mod.CAUSE_ANSWER
    assert row["cause"]["opening"] == rows.OPENING_ATTENTIVE
    kept = last_bid.read(store)
    assert kept is not None and kept["state"] == last_bid.STATE_ANSWER


# ------------------------------------- (2) the next turn is told the truth


def _four_states(store) -> tuple[Rig, dict[str, float]]:
    """One act in each state, each read back by its own kept row's `at`."""
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    ats: dict[str, float] = {}

    out = r.perform(r.decide(_candidate(store, key, now=t0)))
    assert out["performed"] is True, out
    ats["cause"] = _kept_at(store)

    r.advance(120.0)
    felt = _felt("music_absent", text="quiet, where there's usually music")
    out = r.perform(r.decide(felt))
    assert out["performed"] is True, (out, r.task.dropped)
    ats["drive"] = _kept_at(store)

    r.advance(120.0)
    #: A producer that gave no words for its cause: rhythm with no text.
    out = r.perform(r.decide(_felt("music_unusual")))
    assert out["performed"] is True, (out, r.task.dropped)
    ats["none"] = _kept_at(store)

    #: BRIEF 556: past the last own act's window, or it would be kept.
    r.advance(last_bid.window_s() + 1.0)
    assert r.answerer.answer(OPENING | {"who": WHO}) is not None
    ats["answer"] = _kept_at(store)
    return r, ats


def test_each_state_renders_its_own_line_and_none_invents_a_cause(store, monkeypatch):
    """WHAT REDS THIS (pre-367): no line at all for any of them -- `record`
    kept only a non-empty want, so every one of these acts left nothing."""
    _no_run_hold(monkeypatch)
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)

    r.perform(r.decide(_candidate(store, key, now=t0)))
    at = _kept_at(store)
    (line,) = _just_now(store, now=at + 12.0)
    #: BRIEF 556 MOVED THESE THREE PINS: the act as he saw it, a curiosity in
    #: its own question (not its label), and the true answer to "what's up?"
    #: in place of "you may say exactly that [nothing]".
    true = " " + last_bid.TRUE_ANSWER
    nothing = " " + last_bid.NOTHING_MORE
    assert line == ("You looked over at Ryan, flashed your eyes and made a little "
                    "sound a moment ago because this was on your mind: “A lamp "
                    "base has appeared where there was none”." + nothing + true)

    r.advance(300.0)
    felt = _felt("music_absent", text="quiet, where there's usually music")
    r.perform(r.decide(felt))
    at = _kept_at(store)
    (line,) = _just_now(store, now=at + 5.0)
    #: THE DRIVE BY ITS NAME, in its producer's own words; untargeted, so nobody named.
    assert line == ("You looked over, flashed your eyes and made a little sound a "
                    "moment ago because the room felt out of its usual rhythm: "
                    "quiet, where there's usually music." + nothing + true)

    r.advance(300.0)
    r.perform(r.decide(_felt("music_unusual")))
    at = _kept_at(store)
    (line,) = _just_now(store, now=at + 5.0)
    #: BRIEF 556: a producer with no words is said by its true kind, plainly
    #: -- still never its slug.
    assert line == ("You looked over, flashed your eyes and made a little sound a "
                    "moment ago because the room felt out of its usual rhythm." +
                    nothing + true)
    assert "music_unusual" not in line

    #: BRIEF 556: an answer never replaces an own act he has not heard, so
    #: this one comes after the last act's window.
    r.advance(last_bid.window_s() + 1.0)
    r.answerer.answer(OPENING | {"who": WHO})
    at = _kept_at(store)
    (line,) = _just_now(store, now=at + 3.0)
    assert line == ("Just now: you glanced back at Ryan 3 s ago because they looked "
                    "at you; you were answering their look and you had nothing in "
                    "mind to tell Ryan, and if asked you may say exactly that")


def test_the_four_states_are_counted_apart_and_wantless_beside_the_total(store, monkeypatch):
    _no_run_hold(monkeypatch)
    r, _ats = _four_states(store)
    #: And one act WITH a want, through the agenda's crossing.
    t = r.wall[0]
    state = agenda.load(store)
    item = agenda.Item(subject="whether the kettle ever got descaled",
                       origin="becoming", target=WHO)
    agenda.add(state, item, now=t)
    agenda.save(store, state)
    row = next(x for x in agenda.load(store)["items"] if x["id"] == item.ident())
    wanted = dataclasses.replace(agenda.to_candidate(row, now=t),
                                 value=40.0, lowest_rung=rows.RUNG_GLANCE)
    r.advance(120.0)
    assert r.perform(r.decide(wanted))["performed"] is True

    got = r.answerer.describe()
    #: Two causes (the curiosity's thing and the drive's feeling), one with no
    #: words, one answer and one want: the three initiated want-less are counted.
    assert got["by_cause"] == {"answer": 1, "cause": 2, "none": 1, "want": 1}
    assert got["wantless"] == 3
    assert got["delivered"] == 5 and got["acts"] == 5


def test_a_turn_outside_the_window_carries_no_line(store):
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    r.perform(r.decide(_candidate(store, key, now=t0)))
    at = _kept_at(store)
    window = last_bid.window_s()
    assert _just_now(store, now=at + window) != []
    assert _just_now(store, now=at + window + 1.0) == []


def test_his_turn_takes_a_wantless_line_up_once(store):
    """355's take-up window and hook, unchanged, now hear a want-less line too."""
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    r.perform(r.decide(_candidate(store, key, now=t0)))
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "what do you want?", "speaker": "speaker_1",
                           "source": "voice", "run_id": "r-367"},
                 writer="brain.turn.engine")
    assert last_bid.take_up_run(store, "r-367", session_id=SESSION) is True
    assert last_bid.read(store)["taken_up"] is True
    assert _just_now(store, now=_kept_at(store) + 5.0) == []


# ---------------------------------------- (3a) acting on a curiosity spends it


def test_a_curiosity_acted_on_is_below_rung_2_ten_minutes_later_and_back_after_24h(store):
    """WHAT REDS THIS (pre-367): being acted on never lowered a curiosity, so
    the second decision was the first one again."""
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    first = r.decide(_candidate(store, key, now=t0))
    assert first is not None and r.perform(first)["performed"] is True
    row = residents._raw(store, key)
    assert row[curiosity.HABITUATION_FIELD] == curiosity.DEFAULT_HABITUATION

    r.advance(600.0)
    again = _candidate(store, key, now=r.wall[0])
    #: Halved, and recovering linearly: 600 s into 24 h is 0.5 + 0.5 x 600/86400.
    factor = curiosity.habituation_factor(row, r.wall[0])
    assert factor == pytest.approx(0.5 + 0.5 * 600.0 / curiosity.HABITUATION_RECOVERY_S)
    assert again.value == pytest.approx(
        curiosity.decayed_salience(row, r.wall[0]) * curiosity.VALUE_PER_SALIENCE
        * factor, rel=1e-6)
    assert (1.25 * again.value) <= moment_mod.RUNG_COST[rows.RUNG_COMPOSED]
    assert r.decide(again) is None and r.last_refusal() == "cost"

    #: THE SAME READING EVERYWHERE: the ranking and the render agree.
    assert curiosity.render(store, r.wall[0])["top_salience"] == pytest.approx(
        curiosity.effective_salience(residents._raw(store, key), r.wall[0]), abs=1e-6)

    r.advance(curiosity.HABITUATION_RECOVERY_S)
    back = _candidate(store, key, now=r.wall[0])
    assert curiosity.habituation_factor(residents._raw(store, key), r.wall[0]) == 1.0
    assert (1.25 * back.value) > moment_mod.RUNG_COST[rows.RUNG_COMPOSED]
    later = r.decide(back)
    assert later is not None and later["act"] is True


def test_the_decay_commit_never_bakes_habituation_into_the_stored_salience(store):
    key, t0 = _glance_curiosity(store)
    curiosity.habituate(store, key, now=t0)
    curiosity.decay_curiosities(store, t0 + 1.0)
    row = residents._raw(store, key)
    assert row["salience"] == pytest.approx(curiosity.decayed_salience(row, t0 + 1.0),
                                            abs=1e-5)
    assert row["salience"] > curiosity.ARM_SALIENCE * 0.9


def test_raising_an_agenda_item_drawn_from_a_curiosity_spends_that_curiosity(store):
    """The link is `agenda.Item.store_key`, the producing faculty's row."""
    t0 = time.time()
    residents.arm_curiosity(
        store, now=t0, faculty="loom", kind="loom", arm_id="loom-abc123def45",
        question="Whether the tap he keeps forgetting is the one he mentioned.",
        watch_terms=["tap"], refractory_s=600.0, expires_in_s=86400.0, person=WHO)
    (item,) = loom.agenda_items(store, now=t0)
    #: BRIEF 373: as a `topic` item -- one of origin loom is never a candidate.
    item = dataclasses.replace(item, origin="topic")
    state = agenda.load(store)
    agenda.add(state, item, now=t0)
    agenda.save(store, state)
    row = next(x for x in agenda.load(store)["items"] if x["id"] == item.ident())
    candidate = dataclasses.replace(agenda.to_candidate(row, now=t0), value=40.0,
                                    lowest_rung=rows.RUNG_WORDS)
    key = candidate.meta["store_key"]
    assert key.startswith(residents.CURIOSITY_PREFIX)
    r = rig(store, at=t0)
    decision = r.decide(candidate)
    out = run(perform_mod.perform(
        decision, store=store, engine=_SubmitEngine(store, "Is that the tap?"),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True,
        session_id=SESSION, now=t0))
    assert out["performed"] is True, out
    assert residents._raw(store, key)[curiosity.HABITUATION_FIELD] == \
        curiosity.DEFAULT_HABITUATION


# ------------------------------- (3b) a run of empty bids gets expensive


def test_the_reads_arithmetic_the_first_glance_is_still_delivered(store):
    """The read: salience 0.5 x 8 = 4.0, at a lone person's gain 5.0, against
    rung 2's 3.0. A first glance is exactly as cheap as before 367."""
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    decision = r.decide(_candidate(store, key, now=t0))
    assert decision is not None and decision["act"] is True
    assert decision["value"] == pytest.approx(4.0, abs=1e-3)
    assert decision["floor"] == 3.0 and decision["empty_bid"] == 0.0
    assert decision["wantless"] is True
    assert r.perform(decision)["performed"] is True


def test_four_wantless_acts_in_ten_minutes_refuse_the_fifth_and_a_want_still_goes(
        store, monkeypatch):
    """WHAT REDS THIS (pre-367): rung 2's cost was 3.0 however many empty
    glances had just gone out, so the fifth went too."""
    _no_run_hold(monkeypatch)
    loud = []
    for label in ("kettle", "plant", "radio", "chair"):
        k, _t = _glance_curiosity(store, label=label)
        loud.append(k)
    quiet, t0 = _glance_curiosity(store, label="lamp base")
    r = rig(store, at=t0)
    #: The four go out at full salience (value 8), 150 s apart.
    for k in loud:
        residents._write(store, k, residents._raw(store, k) | {"salience": 1.0})
    for i, k in enumerate(loud):
        if i:
            r.advance(150.0)
        d = r.decide(_candidate(store, k, now=r.wall[0]))
        assert d is not None, (k, r.task.dropped)
        assert r.perform(d)["performed"] is True
    r.advance(150.0)
    #: THE FIFTH, a fresh glance at the read's own salience: refused on cost.
    fifth = _candidate(store, quiet, now=r.wall[0])
    term = r.moment.empty_bid_term(WHO)
    assert term > 3.0
    assert 1.25 * fifth.value > moment_mod.RUNG_COST[rows.RUNG_COMPOSED]
    assert 1.25 * fifth.value <= moment_mod.RUNG_COST[rows.RUNG_COMPOSED] + term
    assert r.decide(fifth) is None and r.last_refusal() == "cost"

    #: AT THE SAME MOMENT, an act WITH a want and the same value pays no term.
    state = agenda.load(store)
    item = agenda.Item(subject="whether the kettle ever got descaled",
                       origin="becoming", target=WHO)
    agenda.add(state, item, now=r.wall[0])
    agenda.save(store, state)
    row = next(x for x in agenda.load(store)["items"] if x["id"] == item.ident())
    wanted = dataclasses.replace(agenda.to_candidate(row, now=r.wall[0]),
                                 value=fifth.value, lowest_rung=rows.RUNG_COMPOSED)
    d = r.decide(wanted)
    assert d is not None and d["empty_bid"] == 0.0 and d["wantless"] is False
    out = r.perform(d)
    assert out["performed"] is True and out["act"]["want"]


def test_id_null_and_anon_are_one_counter_and_each_pays_the_term(store, monkeypatch):
    """TRAP 1's replay: three want-less acts whose `who` is `id:Ryan`, `null`
    and `anon:450ed9` -- the live shapes of 2026-11-01, the null one with its
    opening's `who` the anon key -- each paying for the ones before it."""
    _no_run_hold(monkeypatch)
    keys = [_glance_curiosity(store, label=label)[0]
            for label in ("kettle", "plant", "radio")]
    t0 = float(residents._raw(store, keys[-1])["last_touched_ts"])
    r = rig(store, at=t0)
    for k in keys:
        residents._write(store, k, residents._raw(store, k) | {"salience": 1.0})

    shapes = [
        ((WHO,), None),
        ((WHO, ANON), OPENING | {"who": ANON}),   # two in the scene: target None
        ((ANON,), None),
    ]
    paid = []
    for k, (people, opening) in zip(keys, shapes, strict=True):
        cand = _candidate(store, k, now=r.wall[0], people=people)
        d = r.decide(cand, present=people, opening=opening)
        assert d is not None, r.task.dropped
        paid.append(d["empty_bid"])
        out = r.perform(d)
        assert out["performed"] is True
        r.advance(60.0)
    whos = [a["who"] for a in _acts(store)]
    assert whos == [WHO, None, ANON]
    assert paid[0] == 0.0
    assert paid[1] > 0.9 and paid[2] > paid[1] + 0.9
    #: AND EACH SPELLING, asked now, pays for all three.
    key_for = _empty_bid().key_for
    for who, opening_who in ((WHO, None), (None, ANON), (ANON, None), (None, None)):
        assert r.moment.empty_bid_term(key_for(who, opening_who)) > 2.5


def test_the_knobs_are_env_readable_and_on_health_social(store, monkeypatch):
    from brain.app import Brain

    empty_bid = _empty_bid()
    assert (curiosity.HABITUATION_ENV, empty_bid.COST_ENV, empty_bid.HALF_LIFE_ENV) == (
        HABITUATION_ENV, EMPTY_BID_COST_ENV, EMPTY_BID_HALF_LIFE_ENV)
    monkeypatch.setenv(HABITUATION_ENV, "0.25")
    monkeypatch.setenv(EMPTY_BID_COST_ENV, "2.0")
    monkeypatch.setenv(EMPTY_BID_HALF_LIFE_ENV, "600")
    key, t0 = _glance_curiosity(store)
    r = rig(store, at=t0)
    r.perform(r.decide(_candidate(store, key, now=t0)))
    assert residents._raw(store, key)[curiosity.HABITUATION_FIELD] == 0.25
    assert r.moment.empty_bid_term(WHO) == pytest.approx(2.0)
    r.advance(600.0)
    assert r.moment.empty_bid_term(WHO) == pytest.approx(1.0)

    fake = types.SimpleNamespace(store=store, social_moment_task=None)
    fake._addressing_health = dict
    fake._decision_health = dict
    fake._addressed_shadow_health = dict
    fake._last_bid_health = lambda: Brain._last_bid_health(fake)
    fake.read_social_store_health = lambda: Brain.read_social_store_health(fake)
    got = Brain.social_health(fake)
    assert got["bid_economy"] == {"curiosity_habituation": 0.25,
                                  "curiosity_recovery_s": 86400.0,
                                  "empty_bid_cost": 2.0,
                                  "empty_bid_half_life_s": 600.0}
    cause = got["last_bid_cause"]
    assert tuple(cause) == last_bid.CAUSE_HEALTH_FIELDS
    assert cause["state"] == "cause" and cause["kind"] == "curiosity"
    assert cause["source"] == key and cause["why"] == "lamp base"
