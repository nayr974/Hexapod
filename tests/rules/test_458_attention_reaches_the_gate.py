"""458: attention reaches the gate -- the mind's half (`mind.attention`).

`docs/architecture/subconscious-design.md` section 7: "three small thoughts
about the same mug add up to a look; one strong thought can be worth a
sentence." Decisions 173 and 175 (choice 1: a thought may make the robot speak
outside a conversation, through the gate; choice 2: overheard speech is
thought about only).

    s1  three notices make a candidate, one makes none
    s2  it halves in 300 s, tops out at 20, and an act spends it
    s3  a let-pass halves the next addition, by the agenda cooling's own clock
    s4  overheard and unidentified add nothing
    s5  a connect spikes, appends, arms -- and offers ONE item citing two rows
    s6  the `connect` origin and the `noticed` moment are declared
    s7  the top three, for health

WHAT THIS FILE DOES NOT DRIVE: the fifth `_drain` source, the `noticed`
opening row and the words frame are `brain/social/`'s and are wired by the
machine that finishes 458 (`mind.attention`'s WIRING note); their arms belong
beside that wiring.

EVERY INSTANT IS READ FROM A SEEDED ROW (`seed`), never typed: the event and
the thing it met are two real ledger rows, and `now` is the event row's own
`ts`.

PRIVACY. Fixture text only, this file's own invention.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from mind.common import epoch, local_date, read_state

from mind import agenda, attention, cooling, curiosity, goals, intentions, route

MUG = "mug"
ME = "id:Ryan"
THOUGHT = "the mug on the desk is new since this morning"
QUESTION = "Why does the kettle click twice before it boils?"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def seed(store, event: str) -> tuple[int, float]:
    """One real ledger row and ITS OWN instant: the id a thought cites and the
    clock every arm below runs on."""
    row_id = store.append("ledger", {"source": "social", "json": {"event": event}},
                          writer="test")
    row = store.query("ledger", where={"id": row_id}, limit=1)[0]
    at = epoch(row["ts"])
    assert at, "the seeded row carries a readable ts"
    return int(row_id), float(at)


def connect_rows(store) -> list[dict]:
    return [r for r in agenda.load(store, now=0.0).get("items") or ()
            if r.get("origin") == attention.CONNECT_ORIGIN]


# ------------------------------------- s1: three notices, and one


def test_three_notices_of_strength_3_on_one_label_make_ONE_look_candidate(store):
    row, at = seed(store, "fixture.mug")
    for i in range(3):
        got = attention.add(store, MUG, 3.0, now=at + 20.0 * i, thought=THOUGHT,
                            cite=[row])
        assert got["ok"]
    now = at + 40.0
    assert attention.level(store, MUG, now=now) >= attention.CANDIDATE_FLOOR

    out = attention.candidates(store, now, {"people": [{"who": ME}]})

    assert len(out) == 1
    cand = out[0]
    assert cand.source == "attention"
    assert cand.lowest_rung == attention.RUNG_LOOK
    assert cand.value == pytest.approx(attention.level(store, MUG, now=now))
    #: a label is not a person: the look is at the object, the target rides meta.
    assert cand.target is None
    assert cand.meta["target"] == MUG and cand.meta["look"] == "object"
    assert cand.meta["why_text"] == THOUGHT
    assert cand.meta["cite"] == [row]
    #: `why` is a slug on every producer; the words ride `why_text` (367).
    assert cand.why == "attention"


def test_ONE_notice_of_strength_3_makes_no_candidate(store):
    _row, at = seed(store, "fixture.mug")
    assert attention.add(store, MUG, 3.0, now=at, thought=THOUGHT)["ok"]
    assert attention.candidates(store, at, None) == []


def test_only_the_STRONGEST_target_is_offered_and_a_person_is_the_target(store):
    _row, at = seed(store, "fixture.two")
    attention.add(store, MUG, 7.0, now=at, thought="a mug")
    attention.add(store, ME, 9.0, now=at, thought="he looks tired today")

    out = attention.candidates(store, at, {"people": [{"who": ME}]})

    assert [c.meta["target"] for c in out] == [ME]
    assert out[0].target == ME and out[0].meta["look"] == "person"
    assert out[0].meta["why_text"] == "he looks tired today"


def test_the_why_is_the_thought_that_FED_IT_MOST_not_the_latest(store):
    _row, at = seed(store, "fixture.fed")
    attention.add(store, MUG, 6.0, now=at, thought="a strong thought")
    attention.add(store, MUG, 2.0, now=at + 5.0, thought="a small one after")

    (cand,) = attention.candidates(store, at + 5.0, None)

    assert cand.meta["why_text"] == "a strong thought"


# ------------------------------- s2: the half-life, the cap, the spend


def test_attention_HALVES_in_300_seconds_and_the_numbers_are_routes(store):
    _row, at = seed(store, "fixture.decay")
    attention.add(store, MUG, 8.0, now=at)

    assert attention.level(store, MUG, now=at) == pytest.approx(8.0)
    assert attention.level(store, MUG, now=at + 300.0) == pytest.approx(4.0)
    #: one mechanism: the constants are route's objects, not equal copies.
    assert attention.HALFLIFE_S is route.PRESSURE_HALFLIFE_S
    assert attention.CAP is route.PRESSURE_CAP


def test_it_tops_out_at_20(store):
    _row, at = seed(store, "fixture.cap")
    for _ in range(4):
        attention.add(store, MUG, 10.0, now=at)
    assert attention.level(store, MUG, now=at) == pytest.approx(route.PRESSURE_CAP)


def test_the_affect_gain_scales_the_addition(store):
    _row, at = seed(store, "fixture.gain")
    attention.add(store, MUG, 4.0, now=at, gain=1.5)
    assert attention.level(store, MUG, now=at) == pytest.approx(6.0)


def test_an_act_SPENDS_the_target_to_zero(store):
    _row, at = seed(store, "fixture.spend")
    attention.add(store, MUG, 9.0, now=at, thought=THOUGHT)
    assert attention.candidates(store, at, None)

    assert attention.spend(store, MUG, now=at + 1.0)

    assert attention.level(store, MUG, now=at + 1.0) == 0.0
    assert attention.candidates(store, at + 1.0, None) == []


# ------------------------------------------ s3: the let-pass cooling


def test_an_unanswered_performance_HALVES_the_next_addition(store):
    _row, at = seed(store, "fixture.pass")
    attention.add(store, MUG, 8.0, now=at)
    attention.spend(store, MUG, now=at)

    factor = attention.let_pass(store, MUG, now=at)
    got = attention.add(store, MUG, 8.0, now=at)

    assert factor == pytest.approx(cooling.STEP)
    assert got["added"] == pytest.approx(8.0 * cooling.STEP)
    assert attention.level(store, MUG, now=at) == pytest.approx(4.0)


def test_the_halving_RECOVERS_over_the_agenda_coolings_own_half_life(store):
    _row, at = seed(store, "fixture.recover")
    attention.let_pass(store, MUG, now=at)

    later = at + cooling.HALFLIFE_S
    got = attention.add(store, MUG, 8.0, now=later)

    assert got["added"] == pytest.approx(8.0)
    #: and the table is cooling's own, in this row: one mechanism.
    row = read_state(store, attention.STATE)
    assert MUG in row["targets"]


def test_a_turn_of_his_inside_the_window_clears_the_cooling_at_once(store):
    _row, at = seed(store, "fixture.answered")
    attention.let_pass(store, MUG, now=at)

    attention.answered(store, MUG, now=at + 10.0)

    assert attention.add(store, MUG, 8.0, now=at + 10.0)["added"] == pytest.approx(8.0)


def test_another_target_is_not_cooled(store):
    _row, at = seed(store, "fixture.other")
    attention.let_pass(store, MUG, now=at)
    assert attention.add(store, "lamp", 8.0, now=at)["added"] == pytest.approx(8.0)


# ------------------------------- s4: overheard and unidentified


@pytest.mark.parametrize("flags,why", [
    ({"overheard": True}, attention.REFUSED_OVERHEARD),
    ({"identified": False}, attention.REFUSED_UNIDENTIFIED),
])
def test_an_overheard_pass_and_an_unidentified_target_ADD_NOTHING(store, flags, why):
    _row, at = seed(store, "fixture.refused")

    got = attention.add(store, MUG, 9.0, now=at, thought=THOUGHT, **flags)

    assert got == {"ok": False, "level": 0.0, "added": 0.0, "why": why}
    assert read_state(store, attention.STATE) is None, "no row is written at all"
    assert attention.candidates(store, at, None) == []


@pytest.mark.parametrize("flags,why", [
    ({"overheard": True}, attention.REFUSED_OVERHEARD),
    ({"identified": False}, attention.REFUSED_UNIDENTIFIED),
])
def test_an_overheard_or_unidentified_CONNECT_writes_nothing(store, flags, why):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    before = dict(curiosity.open_rows(store))[key]

    got = attention.connect(store, touches=key, thought=THOUGHT, strength=8.0,
                            event_row=event, met_row=met, now=at, **flags)

    assert not got["ok"] and got["why"] == why and not got["opening"]
    assert connect_rows(store) == []
    assert dict(curiosity.open_rows(store))[key] == before, "no spike"


# ------------------------------------------------------ s5: connect


def test_a_connect_touching_a_curiosity_SPIKES_it_and_offers_ONE_item_citing_two_rows(
        store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    spikes_before = int(dict(curiosity.open_rows(store))[key].get("spikes") or 0)

    got = attention.connect(store, touches=key, thought=THOUGHT, strength=6.0,
                            event_row=event, met_row=met, now=at, target=ME)

    assert got["ok"] and got["kind"] == attention.TOUCH_CURIOSITY and got["created"]
    assert got["opening"], "any connect asks the gate at once"
    row = dict(curiosity.open_rows(store))[key]
    assert row["spikes"] == spikes_before + 1
    assert row["salience"] == curiosity.SPIKE_SALIENCE

    (item,) = connect_rows(store)
    assert item["origin"] == "connect" and item["target"] == ME
    assert item["value"] == pytest.approx(8.0 + 0.5 * 6.0)
    assert item["shelf_life_s"] == pytest.approx(300.0)
    assert f"event {event} " in item["why"] and f"met {met}:" in item["why"]
    assert event != met
    #: the thought is carried verbatim for the words frame (decision 141).
    assert item["event_id"] == str(event) and item["event_text"] == THOUGHT


def test_the_same_connect_twice_is_still_ONE_item(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    kwargs = {"touches": key, "thought": THOUGHT, "strength": 6.0,
              "event_row": event, "met_row": met, "now": at}

    attention.connect(store, **kwargs)
    second = attention.connect(store, **kwargs)

    assert second["ok"] and not second["created"]
    assert len(connect_rows(store)) == 1


def test_the_connect_item_is_due_at_a_noticed_opening_and_gone_after_its_shelf(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    attention.connect(store, touches=key, thought=THOUGHT, strength=6.0,
                      event_row=event, met_row=met, now=at)

    def due(now: float) -> list[str]:
        state = agenda.load(store, now=now)
        return [r["origin"] for r in agenda.due(state, now=now,
                                                moment=agenda.MOMENT_NOTICED)]

    assert "connect" in due(at + 1.0)
    assert "connect" not in due(at + attention.CONNECT_SHELF_S + 1.0)


def test_a_connect_touching_a_goal_appends_the_event_to_its_heard_list(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    state = goals.load(store)
    goal = goals.mint(state, title="learn how the kettle works", now=at)
    assert goal is not None
    goals.save(store, state, now=at)

    got = attention.connect(store, touches=goal["id"], thought=THOUGHT, strength=5.0,
                            event_row=event, met_row=met, now=at)

    assert got["ok"] and got["kind"] == attention.TOUCH_GOAL
    heard = goals.find(goals.load(store), goal["id"])["heard"]
    assert [e["row"] for e in heard] == [event]
    assert heard[0]["note"] == attention.NOTICED_PREFIX + THOUGHT
    #: noticed, not said: the goal's spoken entries do not count it.
    assert not goals._is_spoken(heard[0])
    assert len(connect_rows(store)) == 1


def test_a_connect_touching_an_intention_ARMS_it(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    row = intentions.new_intention(
        "show him the new mug", date=local_date(at), now=at,
        trigger={"on": intentions.WHEN_NEW_OBJECT})
    intentions.add(store, row)
    assert intentions.agenda_items(store, now=at) == [], "unarmed, it waits"

    got = attention.connect(store, touches=row["id"], thought=THOUGHT, strength=5.0,
                            event_row=event, met_row=met, now=at)

    assert got["ok"] and got["kind"] == attention.TOUCH_INTENTION
    (stored,) = intentions.load(store)["intentions"]
    assert stored["armed"] == {"on": attention.ARMED_ON_CONNECT, "ledger_id": event,
                               "at": at}
    assert [i.subject for i in intentions.agenda_items(store, now=at)] == [row["id"]]
    assert len(connect_rows(store)) == 1


def test_a_connect_that_touches_nothing_open_offers_nothing(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")

    got = attention.connect(store, touches="curiosity.no-such-row", thought=THOUGHT,
                            strength=9.0, event_row=event, met_row=met, now=at)

    assert not got["ok"] and got["why"] == attention.REFUSED_NOT_FOUND
    assert connect_rows(store) == []


# ---------------------------- s6: the origin and the moment are declared


def test_the_connect_origin_is_in_BOTH_agenda_tables_with_the_briefs_numbers():
    assert agenda.SHELF_LIFE_S[attention.CONNECT_ORIGIN] == 300.0
    assert agenda.VALUE_BY_ORIGIN[attention.CONNECT_ORIGIN] == 8.0
    assert attention.CONNECT_ORIGIN in agenda.ORIGINS
    item = attention.connect_item(THOUGHT, strength=10.0, event_row=1, met_row=2)
    assert item.value == pytest.approx(13.0) and item.shelf == pytest.approx(300.0)


def test_RAISE_MOMENTS_admits_noticed_and_only_a_strong_thought_or_a_connect_opens():
    assert agenda.MOMENT_NOTICED == "noticed"
    assert agenda.MOMENT_NOTICED in agenda.RAISE_MOMENTS
    assert attention.opens_now(attention.KIND_NOTICE, 7.0)
    assert not attention.opens_now(attention.KIND_NOTICE, 6.0)
    assert attention.opens_now(attention.KIND_CONNECT, 1.0)


# ------------------------------------------------------- s7: health


def test_top_is_the_three_strongest_targets_and_their_levels(store):
    _row, at = seed(store, "fixture.top")
    for name, strength in (("mug", 3.0), ("lamp", 9.0), (ME, 6.0), ("door", 1.0)):
        attention.add(store, name, strength, now=at)

    got = attention.top(store, now=at)

    assert [r["target"] for r in got] == ["lamp", ME, "mug"]
    assert [r["level"] for r in got] == [pytest.approx(9.0), pytest.approx(6.0),
                                         pytest.approx(3.0)]


def test_rung_for_picks_the_dearest_rung_the_value_clears():
    costs = {0: 0.5, 2: 3.0, 4: 8.0}
    assert attention.rung_for(2.0, costs) == 0
    assert attention.rung_for(5.0, costs) == 2
    assert attention.rung_for(9.0, costs) == 4
