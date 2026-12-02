"""BRIEF 711 PART 2: is it worth asking him -- as planning ruled it.

Ryan, 2026-11-30: "Could there be a judgement system as to if something is
actually worth pursuing as a curiosity?" Decision 256 stands: it decides what
is worth ASKING him, never what it may wonder.

Real `Store` under tmp_path; the agenda's load, `due`, `collect` and the
one crossing (`MomentTask._agenda_candidates`), the gate's price and the
raise's words (`social.perform`) are the production ones. The one Tier B
question is a scripted gateway standing in for the engine.
"""

from __future__ import annotations

import asyncio
import random
import time
from typing import Any

import pytest
from brain.mind_loop import ask_worth
from brain.social import moment as moment_mod
from brain.social import perform
from brain.social import rows as social_rows
from brain.store import Store
from mind.candidates import Candidate

from mind import agenda, cooling, curiosity, receptivity, worth
from tests.rules.test_social_perform import _SubmitEngine

SESSION = "reachy-711"
HOUR = 3600.0
#: Part 1's verbatim questions, one per kind.
PASSING_Q = ("Last night you turned toward the window with your headphones on — was "
             "that Allison talking, or something out there?")
WORK_Q = "That Common Land card you pulled out the other day — what actually is it?"
THING_Q = "What's the boom arm for, now?"
#: BRIEF 723: a moment of his body (PASSING_Q's glance) has its own shelf in
#: minutes; 711's twelve hours are shown on a passing moment of the room.
SOUND_Q = "What was that sound behind you just now?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-711.db") as s:
        yield s


def _record(store, question: str, *, at: float, origin: str = "live") -> str:
    out = curiosity.add(store, question, now=at, origin=origin)
    assert out["action"] == "added", out
    return out["key"]


def _item(key: str, question: str) -> agenda.Item:
    return agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, family=key,
                       topic_key=cooling.topic_key(question))


def _put(store, item: agenda.Item, now: float) -> None:
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    assert agenda.save(store, state)


def _values(store, now: float) -> dict[str, float]:
    """The values the gate bids on, through the real crossing."""
    clock = [0.0]
    moment = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: now)
    task = moment_mod.MomentTask(store, moment, clock=lambda: clock[0])
    return {c.meta["store_key"]: c.value for c in task._agenda_candidates({"people": []}, 0.0)}


# ------------------------------------------------------------------ the kind


@pytest.mark.parametrize("text,kind", [
    (PASSING_Q, worth.PASSING),
    ("Ryan, I wanted to ask — there are red marks on your arm, do you know where those "
     "came from?", worth.PASSING),
    ("Actually, I keep calling him Alec and you've said Alex twice now. Which one is it?",
     worth.PERSON),
    (WORK_Q, worth.WORK),
    (THING_Q, worth.THING),
    ("Ryan, when I say my head's overheating, do you actually see it wobble?", worth.OWN),
    ("Hey Ryan — did the update land, or is this the launch you were waiting on?",
     worth.EVENT),
])
def test_the_kind_is_part_ones_rule(text, kind):
    assert worth.kind_of(text) == kind


def test_a_curiosity_carries_its_kind_from_its_first_touch(store):
    now = time.time()
    key = _record(store, PASSING_Q, at=now - 60.0)
    _put(store, _item(key, PASSING_Q), now)
    row = next(r for r in agenda.load(store, now=now)["items"] if r["store_key"] == key)
    assert row[worth.KIND_FIELD] == worth.PASSING
    #: the record is never written at the tick's load (557c), only at the collect
    assert worth.KIND_FIELD not in (store.get("state", key) or {})["json"]
    agenda.collect(store, now=now)
    assert (store.get("state", key) or {})["json"][worth.KIND_FIELD] == worth.PASSING


def test_a_band_named_sound_is_not_a_passing_moment():
    band = "Atlas Sound put out Octoberland, Bradford Cox's first single"
    assert worth.kind_of(band) == worth.WORK
    assert worth.kind_of("What was that sound behind you just now?") == worth.PASSING


# ------------------------------------------------------------- the shelf life


def test_a_passing_moment_a_day_old_is_worth_less_than_a_fresh_one_and_a_lasting_one(store):
    now = time.time()
    fresh = _record(store, SOUND_Q, at=now - 60.0)
    old = _record(store, "That noise from the hallway a while ago, was it the door?",
                  at=now - 20 * HOUR)
    lasting = _record(store, WORK_Q, at=now - 20 * HOUR)
    for key in (fresh, old, lasting):
        _put(store, _item(key, key), now)
    got = _values(store, now)
    assert got[old] < got[fresh], got
    assert got[old] < got[lasting], got
    #: the discount is part 1's: passing moments answered 6 of 13, the rest 21 of 28
    assert worth.shelf_factor(worth.PASSING, 0.0) == pytest.approx((6 / 13) / (21 / 28), abs=0.02)
    plain_fresh = agenda.to_candidate(next(r for r in agenda.load(store, now=now)["items"]
                                           if r["store_key"] == fresh), now=now)
    assert got[fresh] == pytest.approx(plain_fresh.value * worth.shelf_factor(worth.PASSING, 60.0),
                                       rel=1e-2)
    #: a lasting kind keeps today's value (nothing scored, no evidence yet)
    plain = agenda.to_candidate(next(r for r in agenda.load(store, now=now)["items"]
                                     if r["store_key"] == lasting), now=now)
    assert got[lasting] == pytest.approx(plain.value)


def test_a_passing_moment_past_a_day_is_let_go_and_nothing_is_deleted(store):
    now = time.time()
    key = _record(store, SOUND_Q, at=now - 25 * HOUR)
    _put(store, _item(key, SOUND_Q), now)
    state = agenda.load(store, now=now)
    row = next(r for r in state["items"] if r["store_key"] == key)
    assert agenda.due_refusal(state, row, now=now, moment=agenda.MOMENT_ANY) == worth.DUE_FADED
    assert key not in _values(store, now)
    #: still a row on the agenda, and still a thought in the store
    assert any(r["store_key"] == key for r in agenda.load(store, now=now)["items"])
    assert curiosity.is_open((store.get("state", key) or {})["json"])


# ---------------------------------------------------------------- the joins


class Gateway:
    def __init__(self, reply: dict) -> None:
        self.reply = reply
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.reply


def test_joins_is_asked_once_when_it_first_stands_on_the_agenda_and_scales_within_range(store):
    now = time.time()
    key = _record(store, WORK_Q, at=now - HOUR)
    before = _values(store, now)
    assert key not in before
    _put(store, _item(key, WORK_Q), now)
    unscored = _values(store, now)[key]
    gw = Gateway({"joins": 0, "why": "it stands alone"})
    out = asyncio.run(ask_worth.score_new(store, gw, now=now))
    assert out["scored"] == 1 and len(gw.requests) == 1
    (req,) = gw.requests
    assert req.tier == "b" and WORK_Q[:30] in str(req.messages)
    #: asked once: the next tick asks nothing
    asyncio.run(ask_worth.score_new(store, gw, now=now + 60.0))
    assert len(gw.requests) == 1
    low = _values(store, now)[key]
    assert low == pytest.approx(unscored * worth.JOINS_RANGE[0])
    #: a low score is never a veto: the value stays above zero and the row stays
    assert low > 0.0 and curiosity.is_open((store.get("state", key) or {})["json"])
    assert (store.get("state", key) or {})["json"][worth.JOINS_FIELD]["score"] == 0
    worth.note_joins(store, key, 2, "it builds on his card collecting", now=now)
    assert _values(store, now)[key] == pytest.approx(unscored * worth.JOINS_RANGE[1])


def test_joins_is_never_asked_at_the_mint(store):
    now = time.time()
    _record(store, WORK_Q, at=now - HOUR)
    gw = Gateway({"joins": 2, "why": "x"})
    out = asyncio.run(ask_worth.score_new(store, gw, now=now))
    assert out["scored"] == 0 and gw.requests == []


# -------------------------------------------------------------- the standing


def _raise(store, item: agenda.Item, key: str, *, at: float) -> None:
    state = agenda.load(store, now=at)
    cooling.note_raise(store, state, key=agenda.key_for(item), ident=item.ident(),
                       origin=item.origin, session_id=SESSION, now=at,
                       family=key, curiosity=key)
    assert agenda.save(store, state)


def _his(store, text: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": text}, writer="test")


@pytest.mark.parametrize("reply,moves", [
    ("It's a pretty vague question, robot.", "down"),
    ("Holds the microphone for meetings.", "up"),
])
def test_his_response_moves_the_kinds_standing(store, reply, moves):
    now = time.time() - 5.0
    key = _record(store, THING_Q, at=now - HOUR)
    item = _item(key, THING_Q)
    _put(store, item, now)
    prior = worth.standing(worth.read(store), worth.THING)["factor"]
    _raise(store, item, key, at=now)
    _his(store, reply)
    agenda.collect(store, now=now + cooling.WINDOW_S + 2.0)
    after = worth.standing(worth.read(store), worth.THING)
    assert (after["factor"] < prior) if moves == "down" else (after["factor"] > prior), after
    #: slowly: one response moves it by the welcome prior's weight, not to an extreme
    assert abs(after["factor"] - prior) < 0.1
    #: and the other kinds stand where they were
    assert worth.standing(worth.read(store), worth.WORK)["factor"] == prior


def test_silence_moves_no_standing():
    counts = receptivity.update({}, verdict=worth.verdict_of(
        {"event": cooling.EVENT_COOLED, "declined": False}))
    assert counts == {}


# ----------------------------------------------------------- the misperception


def _words(store, key: str, now: float) -> str:
    clock = [1000.0]
    wall = lambda: now + clock[0] - 1000.0  # noqa: E731
    m = moment_mod.Moment(store, rest=None, clock=lambda: clock[0], wall=wall)
    gate = moment_mod.Gate(store, m, clock=lambda: clock[0], wall=wall, rng=random.Random(7))
    decision = gate.decide(Candidate(source="agenda", target="id:Ryan", value=40.0,
                                     lowest_rung=social_rows.RUNG_WORDS, why="agenda"),
                           episode="e1", present=["id:Ryan"], muted=False)
    assert decision["act"] is True
    decision = {**decision, "store_key": key, "subject": key, "origin": "topic",
                "agenda_id": _item(key, key).ident()}
    engine = _SubmitEngine(store, "Did you take the red box with you?")
    asyncio.run(perform.perform(decision, store=store, engine=engine, speech_enabled=True,
                                tts_ok=lambda: True, session_id=SESSION, opening="op1",
                                now=now + 1.0))
    (turn,) = engine.turns
    return str(turn.system_context)


def test_a_question_only_its_eyes_reported_is_asked_as_a_check_of_what_it_saw(store):
    now = time.time()
    key = _record(store, "Did he take the red box with him when he stood up, or is it "
                         "just out of frame now?", at=now - HOUR)
    _put(store, _item(key, key), now)
    context = _words(store, key, now)
    #: BRIEF 728: in the first person.
    assert "a check of what I saw" in context, context


def test_a_question_grounded_in_his_words_is_not_reworded(store):
    now = time.time()
    key = _record(store, "He mentioned a goose and sandwich story before; what happened?",
                  at=now - HOUR)
    _put(store, _item(key, key), now)
    assert "a check of what I saw" not in _words(store, key, now)


# ------------------------------------------------------ the composition, the row


def test_the_worth_rides_the_candidate_and_the_price_beside_the_affect(store):
    now = time.time()
    key = _record(store, SOUND_Q, at=now - HOUR)
    _put(store, _item(key, SOUND_Q), now)
    clock = [0.0]
    moment = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: now)
    task = moment_mod.MomentTask(store, moment, clock=lambda: clock[0])
    (cand,) = task._agenda_candidates({"people": []}, 0.0)
    got = cand.meta["worth"]
    assert got["kind"] == worth.PASSING and 0.0 < got["product"] < 1.0
    gate = moment_mod.Gate(store, moment, clock=lambda: clock[0], wall=lambda: now,
                           rng=random.Random(7))
    priced = gate.price(cand, episode="e1", present=["id:Ryan"])
    #: 711's worth is already inside the value; 698b's affect multiplies it after
    assert priced["worth"]["product"] == got["product"]
    assert priced["affect"]["value"] == pytest.approx(cand.value * priced["affect"]["factor"],
                                                      rel=1e-3)


def test_the_wonder_that_minted_it_is_unchanged(store):
    now = time.time()
    key = _record(store, PASSING_Q, at=now - 25 * HOUR)
    before = dict((store.get("state", key) or {})["json"])
    _put(store, _item(key, PASSING_Q), now)
    _values(store, now)
    after = (store.get("state", key) or {})["json"]
    assert after["question"] == before["question"] and after["status"] == before["status"]


def test_the_inner_lifes_minute_asks_the_joins_after_the_taste():
    """The wiring: `InnerLife.run` awaits `ask_worth.score_new` with the
    mind's gateway, after 707's taste (never the voice path)."""
    import inspect

    from brain.mind_loop import inner_life

    src = inspect.getsource(inner_life.InnerLife.run)
    taste = src.index("want_taste.taste_new(")
    joins = src.index("ask_worth.score_new(")
    assert taste < joins
    assert 'await ask_worth.score_new(store, getattr(self.mind, "gateway", None)' in src


def test_the_wanting_page_shows_kind_shelf_joins_and_the_kinds_standing(store):
    from brain.console import social_views

    now = time.time()
    key = _record(store, SOUND_Q, at=now - HOUR)
    _put(store, _item(key, SOUND_Q), now)
    worth.note_joins(store, key, 1, "it ties to Allison, whom it knows", now=now)
    agenda.load(store, now=now)  # the next tick's first touch stamps the kind
    got = social_views.agenda(store, now=now)
    (it,) = [i for i in got["items"] if i["store_key"] == key]
    w = it["worth"]
    assert w["kind"] == worth.PASSING and w["joins_score"] == 1
    assert w["joins_why"] == "it ties to Allison, whom it knows"
    assert w["half_life_s"] == worth.PASSING_HALF_LIFE_S and w["let_go_in_s"] > 0
    assert {k["kind"] for k in got["kinds"]} == set(worth.KINDS)
    #: no four-question scale anywhere on the row
    assert not {"answer_now", "worth_keeping", "only_he_knows"} & set(w)


def test_the_wanting_page_states_what_two_brush_offs_do_from_the_prior(store, monkeypatch):
    """The damping line is computed from the welcome prior, never typed: two
    brush-offs on Beta(4, 4) give a mean of 4/10, a standing of x0.9; and a
    different prior gives a different figure."""
    from brain.console import social_views

    now = time.time()
    got = social_views.agenda(store, now=now)["kinds_damping"]
    a, b = receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA
    assert got["brush_offs"] == 2
    assert got["factor"] == pytest.approx(0.5 + a / (a + b + 2))
    assert got["factor"] == pytest.approx(0.9)
    monkeypatch.setattr(receptivity, "PRIOR_ALPHA", 2.0)
    monkeypatch.setattr(receptivity, "PRIOR_BETA", 2.0)
    moved = social_views.agenda(store, now=now)["kinds_damping"]
    assert moved["factor"] == pytest.approx(0.5 + 2.0 / 6.0, abs=1e-4)
