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
    item = attention.connect_item(THOUGHT, strength=4.0, event_row=1, met_row=2)
    assert item.value == pytest.approx(10.0) and item.shelf == pytest.approx(300.0)


def test_a_connects_value_is_CAPPED_at_11_5_under_an_intentions_12():
    """THE RULING (2026-11-12): a connect never outranks an intention, which is
    a promise. WHAT REDS THIS (the draft): 8 + 0.5 x 10 = 13.0, over 12."""
    item = attention.connect_item(THOUGHT, strength=10.0, event_row=1, met_row=2)
    assert item.value == pytest.approx(11.5) == attention.CONNECT_VALUE_CAP
    assert attention.CONNECT_VALUE_CAP < agenda.VALUE_BY_ORIGIN["intention"]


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


# =================================================== THE BRAIN SIDE (wiring)
#
# s8   the fifth source is drained, and a person's rung is the gate's arithmetic
# s9   a strength-7 thought writes ONE `noticed` opening, a strength-6 none
# s10  a connect through the subconscious names both rows (`meets`)
# s11  an act spends; an unanswered act halves the next addition (one watcher)
# s12  overheard and asleep/quiet: nothing
# s13  the words frame quotes the thought; a look at a thing is a bearing glance
# s14  health

import asyncio  # noqa: E402
from typing import Any  # noqa: E402

from brain.social import moment as moment_mod  # noqa: E402
from brain.social import rows as social_rows  # noqa: E402
from mind.common import append_ledger, iso  # noqa: E402

SESSION = "bench-458"


def _sc():
    import importlib

    return importlib.import_module("brain.mind_loop.subconscious")


def _seed_ryan(store, now: float) -> None:
    """Ryan present (`room_now`) and on the roster (`entities`), so his name
    resolves to the scene's own key."""
    store.set("entities", ME, {"kind": "person", "label": "Ryan"}, writer="test")
    store.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": 1, "names": ["Ryan"],
        "unknowns": 0}}, writer="test")


class _Mind:
    def __init__(self, store, now: float) -> None:
        from brain.mind_loop.loop import MindConfig

        self.store = store
        self.gateway = None
        self.config = MindConfig(subconscious=True, session_id=SESSION)
        self._now = now
        self.camera_config = None

    def now(self) -> float:
        return self._now


def _faculty(store, now: float):
    _seed_ryan(store, now)
    return _sc().Subconscious(_Mind(store, now), onset=lambda: (False, 1),
                              speaking=lambda: False,
                              room_text=lambda _now: "ROOM: Ryan at the desk")


def _event(store, text: str = "a green mug appears on the desk") -> Any:
    sc = _sc()
    row = append_ledger(store, "perception", {"event": "sev_event", "emitted": True,
                                              "text": text, "salience": 0.7}, writer="test")
    return sc.Event(sc.EV_SEV, "ledger", int(row), text, 0.7, 0.0, labels=("mug",))


def _openings(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                           order="id asc", limit=200)
            if (r.get("json") or {}).get("event") == social_rows.OPENING]


def _thought(kind: str, strength: int, *, touches: str = "", meets: str = "",
             text: str = THOUGHT):
    return _sc().Thought(text, kind, strength, touches, "", meets=meets)


# ------------------------------------------------ s8: the fifth source


def test_the_drain_asks_attention_as_its_FIFTH_source_and_offers_its_look(store):
    """WHAT REDS THIS (the draft): `_drain` had four sources; nothing reached
    the gate however much attention a target held."""
    _row, at = seed(store, "fixture.drain")
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: at)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    attention.add(store, MUG, 9.0, now=at, thought=THOUGHT)

    got = [c for c in task._drain({"people": [{"who": ME}]}) if c.source == "attention"]

    assert len(got) == 1 and task.drained["attention"] == 1
    assert got[0].lowest_rung == social_rows.RUNG_GLANCE
    assert got[0].meta["look"] == "object" and got[0].target is None


def test_a_PERSONS_rung_is_the_gates_arithmetic_under_the_dampers_standing(store):
    """Words need the level to clear rung 4's cost with the dampers taken off;
    a thing is only ever looked at."""
    _row, at = seed(store, "fixture.rung")
    attention.add(store, ME, 10.0, now=at, thought="he is looking right at me")
    scene = {"people": [{"who": ME}]}
    costs = moment_mod.RUNG_COST

    (words,) = attention.candidates(store, at, scene, costs=costs, damper=0.0)
    (sound,) = attention.candidates(store, at, scene, costs=costs, damper=5.0)
    (look,) = attention.candidates(store, at, scene, costs=costs, damper=9.0)

    assert words.target == ME and words.lowest_rung == social_rows.RUNG_WORDS
    assert sound.lowest_rung == social_rows.RUNG_COMPOSED
    assert look.lowest_rung == social_rows.RUNG_GLANCE
    #: the same value on a THING is a look at every damper
    attention.spend(store, ME, now=at)
    attention.add(store, MUG, 10.0, now=at, thought=THOUGHT)
    (thing,) = attention.candidates(store, at, scene, costs=costs, damper=0.0)
    assert thing.lowest_rung == social_rows.RUNG_GLANCE


def test_the_attention_candidate_is_a_WANT_and_its_decision_quotes_the_thought(store):
    """BRIEF 458 (6), decision 141: never a want-less bid. WHAT REDS THIS (the
    draft): the thought rode `why_text` only, so `empty_bid.has_want` read the
    candidate as want-less and the words frame had nothing to quote."""
    from brain.social import empty_bid
    from brain.social.l4 import words_frame

    _row, at = seed(store, "fixture.want")
    attention.add(store, ME, 10.0, now=at, thought="he is looking right at me")
    (cand,) = attention.candidates(store, at, {"people": [{"who": ME}]},
                                   costs=moment_mod.RUNG_COST)
    assert empty_bid.has_want(cand)
    assert moment_mod._want_subject(cand) == "he is looking right at me"
    frame = words_frame(subject=moment_mod._want_subject(cand), origin="attention")
    assert "he is looking right at me" in frame


def test_a_connect_items_decision_quotes_its_THOUGHT_not_the_slug(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    thought = "There: the Mug, new since this morning!"
    attention.connect(store, touches=key, thought=thought, strength=6.0,
                      event_row=event, met_row=met, now=at)
    state = agenda.load(store, now=at)
    (row,) = [r for r in agenda.due(state, now=at, moment=agenda.MOMENT_NOTICED)
              if r["origin"] == "connect"]
    cand = agenda.to_candidate(row, now=at)
    assert cand.meta["subject"] != thought, "the agenda's own row is slugged"
    assert moment_mod._want_subject(cand) == thought


# --------------------------------------------- s9: the `noticed` opening


def test_noticed_is_a_closed_opening_kind_and_the_agendas_moment():
    assert social_rows.OPENING_NOTICED == agenda.MOMENT_NOTICED
    assert social_rows.OPENING_NOTICED in social_rows.OPENING_KINDS
    assert agenda.MOMENT_NOTICED in agenda.OPENING_MOMENTS
    assert social_rows.OPENING_NOTICED not in social_rows.WORDLESS_OPENINGS
    assert moment_mod._opening_kind({"people": [{"who": ME}]},
                                    {agenda.MOMENT_NOTICED}) == agenda.MOMENT_NOTICED


@pytest.mark.parametrize("strength,opens", [(7, 1), (6, 0)])
def test_a_strength_7_notice_writes_ONE_noticed_opening_and_a_6_none(store, strength,
                                                                       opens):
    """WHAT REDS THIS (the draft): a notice was recorded in the stream and
    nothing else -- no attention, no opening."""
    _row, at = seed(store, "fixture.notice")
    fac = _faculty(store, at)
    ev = _event(store)

    fac.apply({}, _thought("notice", strength, touches="mug"), [ev], now=at, frame=False)

    assert attention.level(store, MUG, now=at) == pytest.approx(float(strength))
    got = _openings(store)
    assert len(got) == opens
    if opens:
        assert got[0]["kind"] == social_rows.OPENING_NOTICED
        assert got[0]["strength"] == pytest.approx(0.7) and got[0]["who"] is None


def test_a_notice_about_HIM_targets_his_roster_key_and_the_opening_names_him(store):
    _row, at = seed(store, "fixture.him")
    fac = _faculty(store, at)

    fac.apply({}, _thought("notice", 8, touches="Ryan", text="he looks up at me"),
              [_event(store)], now=at, frame=False)

    assert attention.level(store, ME, now=at) == pytest.approx(8.0)
    (opening,) = _openings(store)
    assert opening["who"] == ME


# ------------------------------------- s10: a connect through `meets`


def test_a_connect_meeting_a_WANT_spikes_its_curiosity_and_cites_both_rows(store):
    """The ruling: the second row is 457's `meets`. WHAT REDS THIS (the draft):
    a connect was only recorded; no curiosity moved, no item, no opening."""
    _row, at = seed(store, "fixture.connect")
    fac = _faculty(store, at)
    key = curiosity.add(store, QUESTION, now=at)["key"]
    before = int(dict(curiosity.open_rows(store))[key].get("spikes") or 0)
    state = {"wants": [{"id": "q1", "line": "question: kettle", "ref": key}]}
    ev = _event(store, "the kettle clicks twice")

    out = fac.apply(state, _thought("connect", 5, touches="kettle", meets="q1"), [ev],
                    now=at, frame=False)

    assert out["effect"]["attention"]["ok"]
    assert int(dict(curiosity.open_rows(store))[key]["spikes"]) == before + 1
    (item,) = connect_rows(store)
    assert f"event {ev.row_id} met {key}:" in item["why"]
    assert item["value"] == pytest.approx(8.0 + 0.5 * 5)
    (opening,) = _openings(store)
    assert opening["kind"] == social_rows.OPENING_NOTICED


def test_a_connect_meeting_HIS_WORDS_is_aimed_at_him_and_cites_the_turn(store):
    _row, at = seed(store, "fixture.words")
    fac = _faculty(store, at)

    fac.apply({}, _thought("connect", 4, touches="mug", meets="t41",
                           text="the coffee he nearly forgot, in his hand"),
              [_event(store)], now=at, frame=False)

    (item,) = connect_rows(store)
    assert item["target"] == ME and " met t41:" in item["why"]


# ------------------------- s11: an act spends; unanswered halves the next


def _act(task, cand) -> str:
    decision = {"source": cand.source, "origin": "",
                "attention_target": cand.meta["target"], "agenda_id": ""}
    return task._note_attention(decision, {"performed": True})


def test_a_PERFORMED_attention_act_spends_its_target_and_a_refused_one_does_not(store):
    _row, at = seed(store, "fixture.act")
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: at)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    attention.add(store, MUG, 9.0, now=at, thought=THOUGHT)
    (cand,) = attention.candidates(store, at, None)

    assert task._note_attention({"source": "attention", "attention_target": MUG},
                                {"performed": False}) == ""
    assert attention.level(store, MUG, now=at) == pytest.approx(9.0)
    assert _act(task, cand) == MUG
    assert attention.level(store, MUG, now=at) == 0.0


def test_an_UNANSWERED_act_halves_the_next_addition_by_the_agendas_own_watcher(store):
    """WHAT REDS THIS (the draft): nothing called `let_pass`, so a look he let
    pass cost the next look nothing."""
    _row, at = seed(store, "fixture.unanswered")
    attention.add(store, MUG, 9.0, now=at, thought=THOUGHT)
    attention.note_act(store, target=MUG, now=at, session_id=SESSION)

    inside = attention.settle(store, now=at + cooling.WINDOW_S - 1.0,
                              his_sources=("voice", "web"))
    settled = attention.settle(store, now=at + cooling.WINDOW_S + 1.0,
                               his_sources=("voice", "web"))
    got = attention.add(store, MUG, 8.0, now=at + cooling.WINDOW_S + 1.0)

    assert inside == [] and [s["event"] for s in settled] == [cooling.EVENT_COOLED]
    assert got["added"] == pytest.approx(8.0 * cooling.STEP, rel=1e-3)


def test_a_turn_of_his_inside_the_window_leaves_the_next_addition_whole(store):
    _row, at = seed(store, "fixture.reply")
    attention.add(store, MUG, 9.0, now=at, thought=THOUGHT)
    attention.note_act(store, target=MUG, now=at, session_id=SESSION)
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "oh, that mug"}, writer="test")
    (turn,) = store.query("turns", order="id desc", limit=1)
    then = float(epoch(turn["ts"]))

    settled = attention.settle(store, now=max(then, at) + cooling.WINDOW_S + 1.0,
                               his_sources=("voice", "web"))

    assert [s["event"] for s in settled] == [cooling.EVENT_ANSWERED]
    assert attention.add(store, MUG, 8.0, now=then + 1.0)["added"] == pytest.approx(8.0)


def test_an_act_on_a_CONNECT_item_spends_and_cools_the_thing_it_was_about(store):
    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at)["key"]
    attention.add(store, MUG, 5.0, now=at)
    attention.connect(store, touches=key, thought=THOUGHT, strength=6.0,
                      event_row=event, met_row=met, now=at, about=MUG)
    (item,) = connect_rows(store)
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: at)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)

    got = task._note_attention({"source": "agenda", "origin": "connect",
                                "agenda_id": item["id"]}, {"performed": True})

    assert got == MUG and attention.level(store, MUG, now=at) == 0.0


# ------------------------------------------- s12: overheard and quiet


def test_an_OVERHEARD_only_pass_writes_no_attention_no_opening_no_item(store):
    _row, at = seed(store, "fixture.overheard")
    fac = _faculty(store, at)
    sc = _sc()
    heard = sc.Event(sc.EV_OVERHEARD, "turns", 9, 'overheard: "a mug"', 0.5, at)

    fac.attend({}, _thought("notice", 9, touches="mug"), [heard], now=at)
    fac.attend({}, _thought("connect", 9, touches="mug", meets="t9"), [heard], now=at)

    assert attention.top(store, now=at) == []
    assert _openings(store) == [] and connect_rows(store) == []


def test_quiet_NOTHING_attention_reaches_the_gate_or_the_head(store):
    """459's quiet, at both doors 458 acts through: `_initiate`'s drain (no
    attention candidate is asked) and `bid.initiate` (no look at a thing)."""
    from brain.social import bid as bid_mod

    from tests.conftest import rest_scalar_at

    from .test_452_the_room_gets_a_wordless_answer import QUIET_DEPTH, _Hub, _Relay

    _row, at = seed(store, "fixture.quiet")
    scalar = rest_scalar_at(QUIET_DEPTH)
    assert scalar.quiet is True
    attention.add(store, MUG, 15.0, now=at, thought=THOUGHT)
    moment = moment_mod.Moment(store, rest=scalar, clock=lambda: 1000.0, wall=lambda: at)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: at, rng=None)
    task = moment_mod.MomentTask(store, moment, gate=gate, clock=lambda: 1000.0)
    asked: list[Any] = []
    gate.decide = lambda c, **kw: asked.append(c)

    got = task._initiate(scene={"people": [{"who": ME}]}, present=[ME], speaking=False,
                         answered=set(),
                         openings=[(7, {"event": social_rows.OPENING,
                                        "kind": social_rows.OPENING_NOTICED, "who": None})])

    assert got == [] and asked == []
    relay, hub = _Relay(), _Hub()
    ans = bid_mod.Answerer(store, moment, hub=hub, relay=relay, session_id=SESSION,
                           clock=lambda: at, wall=lambda: at)
    assert ans.initiate(rung=0, who=None, why="attention", look_at="shelf") is None
    assert relay.policies == []


# ------------------------------- s13: a look at a thing is a bearing glance


def test_a_look_AT_A_THING_is_452s_bearing_glance_by_449s_one_path(tmp_path):
    """ONE way to look at a thing: 449's `initiate(look_at=)`. A label with no
    bearing is 449's own fallback, the face glance -- never a bearing glance
    toward an absence."""
    import time as _time

    from brain.body.gaze_policy import is_bearing_glance
    from brain.console import perception_views as pv
    from brain.social import bid as bid_mod

    from .test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

    with Store.open(tmp_path / "bench-458-look.db") as handle:
        now = _time.time()
        handle.set("entities", "obj:shelf:1", {
            "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
            "last_seen": pv._iso(now), "confidence": 0.99, "source": "head"},
            writer="perception.objects")
        moment = moment_mod.Moment(handle, clock=lambda: now, wall=lambda: now)
        relay, hub = _Relay(), _Hub()
        ans = bid_mod.Answerer(handle, moment, hub=hub, relay=relay, session_id=SESSION,
                               clock=lambda: now, wall=lambda: now)

        row = ans.initiate(rung=0, who=None, why="attention", look_at="shelf")
        assert row is not None and row["delivered"] is True
        assert is_bearing_glance(relay.policies[-1]) and relay.policies[-1].label == "shelf"
        assert ans.initiate(rung=0, who=None, why="attention", look_at="no-such")
        assert not is_bearing_glance(relay.policies[-1]), "never toward an absence"


def test_an_attention_decisions_label_reaches_the_act_as_449s_look_at(store):
    """WHAT REDS THIS (before the reconcile): the attention label rode its own
    `look=` keyword beside 449's `look_at=`, two ways to look at one thing."""
    from brain.social import perform as perform_mod

    seen: list[dict] = []

    class _Ans:
        def initiate(self, **kw):
            seen.append(kw)
            return {"event": social_rows.ACT, "delivered": True}

    _row, at = seed(store, "fixture.lookat")
    decision = {"act": True, "rung": social_rows.RUNG_GLANCE, "who": None,
                "source": "attention", "look_label": "shelf", "why": "act"}
    asyncio.run(perform_mod.perform(decision, store=store, answerer=_Ans(), now=at))
    assert seen and seen[0].get("look_at") == "shelf" and "look" not in seen[0]


def test_a_connect_touching_a_curiosity_is_HANDED_TO_449s_PURSUIT(store):
    """BRIEF 458 (4): the model's match stands beside 449's word match. WHAT
    REDS THIS (the 458 build before 449 landed): the connect spiked the row
    and wrote no opportunity, so the question's route never ran."""
    from mind import pursuit

    event, at = seed(store, "fixture.event")
    met, _ = seed(store, "fixture.met")
    key = curiosity.add(store, QUESTION, now=at, resolve_via="look")["key"]

    got = attention.connect(store, touches=key, thought=THOUGHT, strength=6.0,
                            event_row=event, met_row=met, now=at, about=MUG)

    assert got["ok"] and got["pursuit"]["opportunity"]
    opps = [r["json"] for r in store.query("ledger", where={"source": pursuit.LEDGER_SOURCE},
                                           order="id asc", limit=50)
            if r["json"].get("event") == pursuit.OPPORTUNITY_EVENT]
    assert len(opps) == 1 and opps[0]["via"] == pursuit.VIA_CONNECT
    assert opps[0]["key"] == key and opps[0]["label"] == MUG
    opp = pursuit.live_opportunity(dict(curiosity.open_rows(store))[key], now=at)
    assert opp is not None and opp["arm"] == pursuit.ARM_OBJECT and opp["label"] == MUG
    #: inside the row's refractory a second connect lands (a spike) and writes
    #: no second opportunity
    again = attention.connect(store, touches=key, thought=THOUGHT, strength=6.0,
                              event_row=event, met_row=met, now=at + 1.0, about=MUG)
    assert again["ok"] and not again["pursuit"]["opportunity"]


# ------------------------------------------------------------ s14: health


def test_health_carries_the_three_strongest_targets(store):
    _row, at = seed(store, "fixture.health")
    fac = _faculty(store, at)
    for name, strength in (("mug", 3.0), ("lamp", 9.0), (ME, 6.0), ("door", 1.0)):
        attention.add(store, name, strength, now=at)

    got = fac.health()

    assert "attention" in _sc().HEALTH_KEYS and set(got) == _sc().HEALTH_KEYS
    assert [r["target"] for r in got["attention"]] == ["lamp", ME, "mug"]


def test_the_let_pass_rows_go_to_the_subconscious_own_source():
    assert attention.LEDGER_SOURCE == _sc().LEDGER_SOURCE


def test_affect_is_a_GAIN_it_scales_and_never_starts():
    assert attention.affect_gain(0.0) == pytest.approx(1.0)
    assert attention.affect_gain(1.0) > 1.0 > attention.affect_gain(-1.0) >= 0.0
