"""BRIEF 712: interest follows what is new, and tapers as it learns.

Ryan, 2026-11-30, asked whether it "would push the robot into fixating on
certain things?", was told the guards (yield counted against what it already
holds; the offer's pressure; 708's variety reading), and said "Yes".

Real `Store` under tmp_path. Each pass is the production writer
(`topics.note_work`, the inner life's mull, a goal's lookup), and every value
is read through the agenda's one crossing (`MomentTask._agenda_candidates`)
and the gate's taste (`spent.record_reading`).
"""

from __future__ import annotations

import asyncio
import dataclasses
import struct
import time

import pytest
from brain.context import findings
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import moment as moment_mod
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.candidates import ref_for

from mind import agenda, curiosity, goals, recent_yield, residents, spent, topics
from tests.rules.test_369_a_topic_is_worked_on_before_it_is_brought_up import (
    ScriptedGateway,
    seed,
)

HOUR = 3600.0
#: Nonsense words, so a piece's newness is exactly what the test says it is.
WORDS = [f"nonce{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(26 * 8)]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-712.db") as s:
        yield s


def _piece(i: int, n: int = 5) -> str:
    """Five words no other piece holds."""
    return " ".join(WORDS[(i * n + j) % len(WORDS)] for j in range(n))


def _topic(store, question: str, *, at: float) -> str:
    out = curiosity.add(store, question, now=at, origin="live")
    assert out["action"] == "added", out
    return out["key"]


def _work(store, key: str, text: str, *, at: float, pass_id: str | None) -> str | None:
    return topics.note_work(store, key, text, kind=topics.KIND_DETAIL, now=at,
                            pass_id=pass_id, writer="test")


def _on_agenda(store, now: float) -> None:
    state = agenda.load(store, now=now)
    for item in topics.agenda_items(store, now=now):
        #: any moment: the test's opening is not an attentive episode
        agenda.add(state, dataclasses.replace(item, best_moment=agenda.MOMENT_ANY), now=now)
    assert agenda.save(store, state)


def _candidates(store, now: float) -> dict[str, object]:
    clock = [0.0]
    moment = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: now)
    task = moment_mod.MomentTask(store, moment, clock=lambda: clock[0])
    return {c.meta["store_key"]: c for c in task._agenda_candidates({"people": []}, 0.0)}


def _values(store, now: float) -> dict[str, float]:
    return {k: c.value for k, c in _candidates(store, now).items()}


#: Two questions of the same kind (711's "a thing"), so 711's worth is equal.
Q_OLD = "What is the boom arm on the desk for?"
Q_NEW = "What is the dark column screen beside the desk for?"


def _worked(store, question: str, pieces: int, *, at: float, first: int = 0) -> str:
    key = _topic(store, question, at=at - HOUR)
    for p in range(pieces):
        assert _work(store, key, _piece(first + p), at=at - HOUR + p,
                     pass_id=f"{key}-{p}") == topics.STATE_WORK
    return key


def _rederive(store, key: str, n: int, *, at: float, question: str) -> None:
    for p in range(n):
        assert _work(store, key, question, at=at + p, pass_id=f"{key}-again-{p}") \
            == topics.STATE_REDERIVED


# ------------------------------------------------------- (1)+(2) the yield


def test_five_passes_with_nothing_new_lower_a_records_value_below_a_fresh_ones(store):
    now = time.time()
    old = _worked(store, Q_OLD, 4, at=now)
    fresh = _worked(store, Q_NEW, 2, at=now, first=10)
    _on_agenda(store, now)
    before = _values(store, now)
    #: four pieces price it at 7.0 and two at 5.0: the worked one leads
    assert before[old] > before[fresh], before
    _rederive(store, old, 5, at=now, question=Q_OLD)
    after = _values(store, now + 10)
    assert after[old] < after[fresh], after
    #: the ring is on the record's own row, one entry per pass
    ring = recent_yield.ring(residents._raw(store, old))
    assert len(ring) == 9 and [e["new"] for e in ring] == [True] * 4 + [False] * 5
    got = recent_yield.read_of_row(residents._raw(store, old))
    assert got["since_new"] == 5 and got["factor"] < 1.0


def test_a_new_finding_restores_it(store):
    now = time.time()
    old = _worked(store, Q_OLD, 4, at=now)
    fresh = _worked(store, Q_NEW, 2, at=now, first=10)
    _rederive(store, old, 5, at=now, question=Q_OLD)
    _on_agenda(store, now)
    faded = _values(store, now + 10)[old]
    assert _work(store, old, _piece(20), at=now + 20, pass_id="restored") == topics.STATE_WORK
    got = _values(store, now + 30)
    assert got[old] > faded and got[old] >= got[fresh], (faded, got)
    assert recent_yield.read_of_row(residents._raw(store, old))["factor"] == 1.0


def test_a_sixth_new_finding_on_a_well_worked_record_is_worth_less_than_the_first(store):
    now = time.time()
    key = _topic(store, Q_OLD, at=now - HOUR)
    assert _work(store, key, _piece(0), at=now, pass_id="p0") == topics.STATE_WORK
    first = recent_yield.read_of_row(residents._raw(store, key))
    for p in range(1, 5):
        _work(store, key, _piece(p), at=now + p, pass_id=f"p{p}")
    #: the sixth: new by 369's line (under 0.6 of its words held), but it
    #: shares half its words with what the record already holds
    held = " ".join(_piece(p) for p in range(5)).split()
    sixth = " ".join(held[::4][:5] + _piece(9).split()[:5])
    assert _work(store, key, sixth, at=now + 10, pass_id="p5") == topics.STATE_WORK
    after = recent_yield.read_of_row(residents._raw(store, key))
    ring = recent_yield.ring(residents._raw(store, key))
    assert ring[-1]["new"] and ring[-1]["novelty"] < ring[0]["novelty"]
    assert recent_yield.weight(ring[-1]) < recent_yield.weight(ring[0])
    assert after["factor"] < first["factor"] == 1.0


def test_no_value_rises_without_bound_with_passes(store):
    """However many passes, the value at the crossing stays at or under the
    topic's cap, and the taste under 1: new work raises the count to the cap
    and each pass that finds nothing lowers it."""
    now = time.time()
    key = _worked(store, Q_OLD, 2, at=now)
    _on_agenda(store, now)
    seen = []
    for p in range(40):
        text = _piece(2 + p) if p % 4 == 0 else Q_OLD
        _work(store, key, text, at=now + p, pass_id=f"many-{p}")
        _on_agenda(store, now + p)
        seen.append(_values(store, now + p + 0.5)[key])
    assert max(seen) <= topics.VALUE_CAP
    assert seen[-1] < topics.VALUE_CAP
    reading = spent.record_reading(spent.KIND_CURIOSITY, key,
                                   read_row=lambda k: residents._raw(store, k),
                                   goals_state=None, agenda_state=None, now=now + 100)
    assert reading["taste"] < 1.0 and reading["yield"]["factor"] < 1.0


# ------------------------------------------------- 707's taste carries it


def test_the_taste_of_a_record_that_found_nothing_falls(store):
    now = time.time()
    a = _worked(store, Q_OLD, 4, at=now)
    b = _worked(store, Q_NEW, 4, at=now, first=10)
    _rederive(store, a, 5, at=now, question=Q_OLD)
    _rederive(store, b, 5, at=now, question=Q_NEW)
    _work(store, b, _piece(25), at=now + 20, pass_id="b-new")

    def taste(key: str) -> dict:
        return spent.record_reading(spent.KIND_CURIOSITY, key,
                                    read_row=lambda k: residents._raw(store, k),
                                    goals_state=None, agenda_state=None, now=now + 60)

    #: the same history, one more pass on b; only b's last pass found anything
    assert taste(a)["taste"] < taste(b)["taste"]
    assert taste(a)["yield"]["factor"] < 1.0 == taste(b)["yield"]["factor"]
    #: the spend is scaled, never the left-unanswered drop: still >= neutral
    assert taste(a)["taste"] >= 0.0


# ------------------------------------------------------------ (4) the cost


def _mind(store, now: float) -> MindLoop:
    engine = RunEngine(store=store, gateway=ScriptedGateway("THOUGHT nothing yet"),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=lambda: now)


def _under_bar(store, question: str, salience: float, *, at: float) -> str:
    key = _topic(store, question, at=at)
    seed(store, key, {**residents._raw(store, key), "salience": salience, "last_decay_ts": at})
    return key


def test_the_next_pass_on_the_record_just_worked_costs_more(store):
    now = time.time()
    a = _under_bar(store, "why the hall light flickers at dusk", 0.80, at=now - HOUR)
    b = _under_bar(store, "what the vinyl wall says about his taste", 0.60, at=now - HOUR)
    life = il.InnerLife(_mind(store, now))
    assert life._topic_to_work(now)["key"] == a
    #: a DETAIL on a from some other pass (not an offer): one piece of work
    assert _work(store, a, _piece(0), at=now, pass_id="elsewhere") == topics.STATE_WORK
    #: the next pass goes to b: a's last pass holds it by the offer's arithmetic
    assert life._topic_to_work(now + 60)["key"] == b
    #: and the hold decays as the offer's does (half-life an hour)
    assert life._topic_to_work(now + 3 * il.OFFER_HL_S)["key"] == a


def test_a_pass_that_worked_a_topic_and_wrote_nothing_on_it_is_an_empty_pass(store):
    now = time.time()
    key = _under_bar(store, "what the vinyl wall says about his taste", 0.80, at=now - HOUR)
    asyncio.run(il.InnerLife(_mind(store, now)).mull("act"))
    ring = recent_yield.ring(residents._raw(store, key))
    assert len(ring) == 1 and ring[0]["new"] is False and ring[0]["by"] == recent_yield.BY_EMPTY


# ------------------------------------------------------- the embedder's word


def _vector(store, row_id: int, axis: tuple[float, float]) -> None:
    v = [0.0] * 384
    v[0], v[1] = axis
    store.append(findings.VECTORS, {"embedding": v, "source_table": "ledger",
                                    "source_id": int(row_id), "text": "x"}, writer="test")


def test_a_finding_near_one_the_record_holds_is_not_new_whatever_its_words(store):
    from brain.mind_loop import yield_near

    now = time.time()
    key = _topic(store, Q_OLD, at=now - HOUR)
    one = findings.record_curiosity_finding(store, key, question=Q_OLD, text=_piece(0),
                                            source="look", at=now, writer="test")
    _work(store, key, _piece(0), at=now, pass_id=None)
    _vector(store, one, (1.0, 0.0))
    two = findings.record_curiosity_finding(store, key, question=Q_OLD, text=_piece(3),
                                            source="look", at=now + 5, writer="test")
    assert _work(store, key, _piece(3), at=now + 5, pass_id=None) == topics.STATE_WORK
    #: cosine 0.95: the same finding said in other words
    _vector(store, two, (0.95, (1 - 0.95 ** 2) ** 0.5))
    assert yield_near.refine_rows(store, [two]) == 1
    ring = recent_yield.ring(residents._raw(store, key))
    assert ring[-1]["near"] == pytest.approx(0.95, abs=1e-3) and ring[-1]["new"] is False
    #: one far from it stays new
    three = findings.record_curiosity_finding(store, key, question=Q_OLD, text=_piece(6),
                                              source="look", at=now + 9, writer="test")
    _work(store, key, _piece(6), at=now + 9, pass_id=None)
    _vector(store, three, (0.0, 1.0))
    yield_near.refine_rows(store, [three])
    assert recent_yield.ring(residents._raw(store, key))[-1]["new"] is True


def test_the_vector_is_read_as_the_store_keeps_it():
    from brain.mind_loop import yield_near

    raw = struct.pack("3f", 0.5, -1.0, 2.0)
    assert yield_near.floats(raw) == pytest.approx([0.5, -1.0, 2.0])


# -------------------------------------------------------------- a goal's pass


def test_a_goal_lookup_that_found_nothing_is_an_empty_pass_and_scales_its_item(store):
    now = time.time()
    state = goals.load(store)
    goal = goals.mint(state, title="identify the boat game", now=now - HOUR,
                      next_step="look up the boat game on the web")
    assert goal is not None
    goals.save(store, state, now=now - HOUR)
    gid = str(goal["id"])
    for p in range(5):
        goals.record_lookup(store, gid, {"state": "FINAL", "run_id": f"r{p}",
                                         "searched_empty": ["boat game"]},
                            now=now + p * 60, by="mull")
    live = goals.find(goals.load(store), gid)
    ring = recent_yield.ring(live)
    assert len(ring) == 5 and not any(e["new"] for e in ring)
    item = {"subject": gid, "origin": "goal"}
    got = recent_yield.of_item(item, recent_yield.read(store))
    assert got is not None and got["product"] < 1.0


# ------------------------------------------------------- (5) it is seen, kept


def test_a_faded_record_is_still_a_row_and_still_raisable_and_shows_why(store):
    now = time.time()
    key = _worked(store, Q_OLD, 2, at=now)
    _rederive(store, key, 30, at=now, question=Q_OLD)
    _on_agenda(store, now)
    cands = _candidates(store, now + 60)
    assert key in cands
    cand = cands[key]
    assert cand.value >= recent_yield.FLOOR * 5.0 * 0.5 > 0.0
    assert curiosity.is_open(residents._raw(store, key))
    #: the candidate carries its yield, and its value is the composed product
    shown = cand.meta["yield"]
    assert shown["factor"] == pytest.approx(recent_yield.FLOOR + (1 - recent_yield.FLOOR)
                                            * shown["yield"], abs=1e-3)
    worth = cand.meta.get("worth") or {"product": 1.0}
    row = next(r for r in agenda.load(store, now=now)["items"] if r.get("store_key") == key)
    plain = agenda.to_candidate(row, now=now + 60)
    assert cand.value == pytest.approx(plain.value * float(worth["product"])
                                       * shown["product"], rel=1e-3)
    #: and the Wanting page (the console's agenda) shows it
    from brain.console import social_views

    page = social_views.agenda(store, now=now + 60)
    mine = next(i for i in page["items"] if i.get("ref") == ref_for(row["id"]))
    assert mine["yield"]["factor"] == pytest.approx(shown["factor"])


def test_strength_zero_turns_the_scaling_off():
    assert recent_yield.factor_of(0.0, strength=0.0) == 1.0
    assert recent_yield.factor_of(0.0) == recent_yield.FLOOR > 0.0
    assert recent_yield.factor_of(None) == 1.0
