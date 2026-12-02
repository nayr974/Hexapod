"""BRIEF 740 (the redesign's landing C, with 737's proposal 4).

`personality.md` sections 4 (the reflective faculties) and 8 (how it reaches
speech: the value). Design `docs/research/what-it-brings-up-design-2026-12-01.md`
3.3 ("first person (landing C)"), 3.4, 3.5 and section 7 row C.

(1) The constants as console settings, read each tick (`mind.prices`).
(2) First-person inner lines: `residents.to_him_line`'s first-person refusal is
    lifted for an inner-life origin; a recount (715) and a question about an
    error of its own (`recount.own_error`) stay refused.
(3) Consequence on a cold ask: 1.0 told, 0.6 found or thought, 0.3 the camera.
(4) Voice on a reaction: incidental 0.15 cannot reach the remark's floor inside
    its shelf; one that follows `person.enter` can.
(5) 737's proposal 4: loom, reverie and preoccupation realise in "I" and say
    what the realisation is about in the same call; one about its machinery is
    kept as the pass's row and never armed; a line naming him as "the user" is
    refused. Planning's added case: the orange item (curiosity.preoccupation-
    po-1a2332b7b8a, "Did you say 'Orion' or just static?") is its own hearing.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm was seen to fail on w741
af95874a6 except those marked PIN.
"""

from __future__ import annotations

import time

import pytest
from brain.console import knobs
from brain.mind_loop import notice
from brain.mind_loop import say as say_loop
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import cas_row

from mind import (
    agenda,
    candidates,
    curiosity,
    gate,
    loom,
    preoccupation,
    recount,
    residents,
    reverie,
    worth,
)
from tests.rules import test_697b_the_agenda_names_things_it_could_say as b697


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-740.db") as handle:
        yield handle


def _prices(store):
    from mind import prices

    return prices.read(store)


# ------------------------------------------------- (1) the console's settings


def test_a_setting_changed_moves_the_next_ticks_price(store):
    """A reflection's price (a worked topic: base + per piece of work) and a
    new producer's BASE are each a knob row; the tick's read (`prices.read`,
    handed to `agenda.to_candidate` by the gate) prices by the row written
    since. RED on af95874a6: no `mind.prices`, and `to_candidate` takes no
    settings."""
    now = time.time()
    loom_row = agenda.Item(subject="curiosity.thermos", origin="topic", value_asked=5.0,
                           store_key="curiosity.thermos", work=2).as_row(now=now)
    found_row = agenda.Item(subject="found the sleeves", origin="found",
                            value_asked=6.0).as_row(now=now)

    def values():
        prices = _prices(store)
        return [round(agenda.to_candidate(r, now=now + 1, prices=prices).value, 4)
                for r in (loom_row, found_row)]

    assert values() == [5.0, 6.0]
    store.set("knobs", "price.topic.base", {"value": 4.0}, writer="test")
    store.set("knobs", "price.base.found", {"value": 4.0}, writer="test")
    assert values() == [6.0, 3.0]


def test_the_notice_and_the_in_view_salience_are_read_where_they_are_spent(store):
    """The notice's want and a spike's salience read their setting now. RED on
    af95874a6: `want_of` has one scale (12) and a spike is 0.95 always."""
    assert notice.want_of(0.5) == 6.0
    store.set("knobs", "price.notice", {"value": 20.0}, writer="test")
    from mind import prices

    assert notice.want_of(0.5, prices.one(store, prices.NOTICE)) == 10.0
    key = curiosity.add(store, "Is the silver thermos his lunch flask?", now=time.time())["key"]
    store.set("knobs", "price.in_view_salience", {"value": 0.8}, writer="test")
    curiosity.spike(store, key, now=time.time())
    assert store.get("state", key)["json"]["salience"] == pytest.approx(0.8)


def test_the_settings_page_shows_each_with_its_default_and_what_it_prices(store):
    """Every price is declared, seeded with its default, shown with it, and
    live (read by the mind, no restart). RED on af95874a6: none declared."""
    from mind import prices

    knobs.seed(store)
    for spec in prices.SETTINGS:
        row = store.get("knobs", spec.name)
        assert row is not None, spec.name
        shown = knobs.public(dict(row))
        assert shown["default"] == spec.default
        assert shown["value"] == spec.default
        assert shown["description"] == spec.prices and spec.prices
        assert shown["live"] is True and shown["restart_required"] is False


# ------------------------------------------ (2) and (5) its own first person


def _loom_reply(ids, realization, line, about):
    return {"realization": realization, residents.ABOUT_FIELD: about,
            "beat_ids": [ids["turn"], ids["marked"]], "watch_terms": ["thermos"],
            residents.TO_HIM_FIELD: line}


def test_a_first_person_reflection_from_an_inner_origin_passes(store):
    """A realisation about a thing he said, its line in its own "I" to him as
    "you", is armed. RED on af95874a6: refused as "about me, not his world"."""
    pass_, _system, ids, at = b697._prepared(store, "loom")
    line = "I keep wondering: do you fill the thermos every morning?"
    out = loom.apply(store, at, _loom_reply(
        ids, "I think he fills the silver thermos before he leaves each morning.",
        line, residents.ABOUT_HIM), pass_)
    assert out["armed"], out
    assert out[residents.TO_HIM_FIELD] == line


@pytest.mark.parametrize(("line", "why"), [
    #: a recount of an exchange (715), not on any turn it was shown
    ("I asked you about the thermos and you told me it was coffee.", None),
    #: a question about an error of its own (`recount.own_error`)
    ("Did I make up the name of your thermos?", residents.WHY_TO_HIM_OWN_ERROR),
])
def test_a_recount_and_its_own_error_stay_refused(store, line, why):
    """PIN (refused before 740 as first person; refused now for what it is)."""
    pass_, _system, ids, at = b697._prepared(store, "loom")
    out = loom.apply(store, at, _loom_reply(
        ids, "I think he fills the silver thermos before he leaves each morning.",
        line, residents.ABOUT_HIM), pass_)
    assert out["armed"] is None, out
    if why:
        assert out["why"] == why


@pytest.mark.parametrize("origin", ["", "loom", "preoccupation"])
def test_the_user_is_refused_as_a_line(origin):
    """737's 7454555, preoccupation's line verbatim to its clip. RED on
    af95874a6: kept (no "he", no "I" in it)."""
    kwargs = {"origin": origin} if origin else {}
    got, why = residents.to_him_line("The user's abrupt command to mute themselves", **kwargs)
    assert got == "" and why == residents.WHY_TO_HIM_ABOUT_HIM


def test_a_realisation_about_the_tracker_is_stored_and_not_armed(store):
    """737's 7448388 in its own voice: about its machinery, decided in the same
    call. Kept on the pass's row, no arm, no line. RED on af95874a6: armed."""
    pass_, _system, ids, at = b697._prepared(store, "loom")
    thought = "I realise my tracker read his stillness at the desk as movement."
    out = loom.apply(store, at, _loom_reply(
        ids, thought, "Did the tracker read you as moving at the thermos?",
        residents.ABOUT_MACHINERY), pass_)
    assert out["armed"] is None and out["why"] == residents.WHY_MACHINERY, out
    assert out["thought"] == thought and out[residents.ABOUT_FIELD] == residents.ABOUT_MACHINERY
    assert not residents.live_arms(store, "loom-", at + 1)
    passes = [r["json"] for r in store.query("ledger", where={"source": "loom"})]
    assert any(p.get("thought") == thought for p in passes)


ORANGE = "Did you say 'Orion' or just static?"


@pytest.mark.parametrize("about", [residents.ABOUT_MACHINERY, residents.ABOUT_HIM])
def test_the_orange_item_is_its_own_hearing_kept_not_armed_not_asked(store, about):
    """Planning's added case: a preoccupation over a word it misheard is its
    machinery and its own error: kept as the pass's row, not a concern, not
    armed, whatever `about` said (the line asks about its hearing). RED on
    af95874a6: a concern, armed by the line."""
    pass_, _system, ids, at = b697._prepared(store, "preoccupation")
    concern = "I may have misheard a word of his as 'Orion' last week, near the thermos."
    out = preoccupation.apply(store, at, {
        "concern": concern, residents.ABOUT_FIELD: about,
        "beat_ids": [ids["turn"], ids["marked"]], "watch_terms": ["thermos"],
        residents.TO_HIM_FIELD: ORANGE}, pass_)
    assert out["concern"] is None and out["why"] == residents.WHY_MACHINERY, out
    assert out["thought"] == concern
    assert not preoccupation.load(store)["concerns"]
    assert not residents.live_arms(store, "preoccupation-", at + 1)


def test_own_error_as_built_does_not_read_the_orange_item():
    """The finding (its first assert a PIN): `recount.own_error` reads a first-person admission
    ("did I mishear", "I misheard"); the orange line asks him in the second
    person and passes it. The hearing check (`residents._HEARING_RE`) is what
    refuses it now."""
    assert recount.own_error(ORANGE) is False
    assert residents.to_him_line(ORANGE, origin="preoccupation") == ("", residents.WHY_MACHINERY)


@pytest.mark.parametrize("system", [loom.SYSTEM, reverie.SYSTEM, preoccupation.SYSTEM],
                         ids=["loom", "reverie", "preoccupation"])
def test_the_three_ask_in_i_and_say_what_it_is_about(system):
    """RED on af95874a6: no `about`, and the line was told to ask him whether
    he said a word it cannot place."""
    assert residents.REALISE_LINE in system
    for word in ('"the user"', '"the man"', '"the robot"'):
        assert word in system
    assert "asks him whether he said them" not in system
    for schema in (loom.SCHEMA, preoccupation.SCHEMA):
        assert residents.ABOUT_FIELD in schema["required"]
        assert schema["properties"][residents.ABOUT_FIELD]["enum"] == list(residents.ABOUTS)


# ----------------------------------------------------- (3) the cold ask


def _his_turn(store, text):
    return store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                                  "text": text}, writer="test")


def test_a_cold_ask_on_the_camera_alone_prices_under_one_on_his_told_line(store):
    """Two questions of one kind (a thing), one on a turn of his, one on the
    camera's account alone; both through the JOINS door at the same score.
    RED on af95874a6: both 9.0 x the same worth."""
    now = time.time()
    turn = _his_turn(store, "the silver thermos lives on the shelf now")
    told = curiosity.add(store, "Is the silver thermos still on the shelf?", now=now,
                         cites=[{"table": "turns", "id": turn}])["key"]
    seen = curiosity.add(store, "Is that a new pen on the desk?", now=now)["key"]
    cas_row(store, seen, lambda r: {**r, "seen_line": "a blue pen on the desk"}, writer="test")
    state = {"items": [agenda.Item(subject=k, origin="curiosity", store_key=k).as_row(now=now)
                       for k in (told, seen)]}
    worth.stamp(store, state)
    rows = {r["store_key"]: r for r in state["items"]}
    assert rows[seen][worth.CAMERA_FIELD] is True and rows[told][worth.CAMERA_FIELD] is False
    joined = {"score": 1, "shares": ["desk"], "why": "joins"}
    wstate = {worth.JOINS_KEY: {worth.joins_key(rows[seen]): joined, told: joined}}
    price = {k: agenda.to_candidate(r, now=now + 1, worth_of=worth.factor(r, wstate, now=now + 1),
                                    prices=_prices(store)).value for k, r in rows.items()}
    assert price[seen] < price[told], price
    assert price[told] == pytest.approx(5.0 * worth.factor(rows[told], wstate, now=now + 1)
                                        ["product"])
    assert price[seen] == pytest.approx(0.3 * 5.0 * worth.factor(rows[seen], wstate,
                                                                 now=now + 1)["product"])


# --------------------------------------------------------- (4) the reaction


def _act_p_at_shelf_end(candidate) -> float:
    """The most it can bid inside its shelf: its value at an affect of 1.0, all
    the pressure its 120 s can bank, a present person's gain, no damper."""
    bank = candidates.PRESSURE_RATE_PER_S * agenda.REACTION_SHELF_S
    drive = gate.drive_net(bid_value=candidate.value, pressure=bank, damper_total=0.0)
    return gate.act_probability(drive=drive, gains_total=moment_mod.GAIN_PRESENT, act_mult=1.0)


def _reaction(store, text, now):
    event = store.append("ledger", {"source": "perception",
                                    "json": {"event": "sev_event", "text": text}}, writer="test")
    got = say_loop.offer_reaction(store, f"say something about: {text}",
                                  event={"ledger_id": event, "text": text}, now=now)
    assert got["outcome"] == say_loop.ITEM, got
    row = next(r for r in agenda.load(store, now=now)["items"]
               if str(r.get("event_id")) == str(event))
    return row, agenda.to_candidate(row, now=now + 1, prices=_prices(store))


def test_an_incidental_reaction_cannot_reach_the_remarks_floor_one_after_an_arrival_can(store):
    """Design 3.5: at 0.15 a reaction of base 9 reaches about 4.7 against the
    remark's 5.0 inside its shelf; one that follows `person.enter` speaks.
    RED on af95874a6: both at 9, both over the floor."""
    floor = moment_mod.RUNG_COST[social_rows.RUNG_WORDS]
    now = time.time()
    row, alone = _reaction(store, "he leans back in his chair and stretches", now)
    assert _act_p_at_shelf_end(alone) < floor, alone.value
    assert row["voice"] == agenda.VOICE_INCIDENTAL
    store.append("ledger", {"source": "perception",
                            "json": {"event": "person.enter", "key": "id:Ryan"}}, writer="test")
    later = time.time()
    row, after = _reaction(store, "he sits down and rubs his eyes", later)
    assert _act_p_at_shelf_end(after) >= floor
    assert row["voice"] == agenda.VOICE_CONSEQUENTIAL


# ------------------------------------- planning's 740 ruling 4: the enum, tighter

#: The bench's #11 (loom 8021928, `about` him) and #15 (reverie 7509138, `about`
#: itself): lines that would have armed and are its machinery by planning's
#: ruling (asking him to repeat names for its sake; its "visual AI").
BENCH_11 = "Should I just ask you to repeat any unclear names instead of guessing?"
BENCH_15 = "Do you think your visual AI struggles with shiny paint too?"


@pytest.mark.parametrize(("line", "about"), [(BENCH_11, residents.ABOUT_HIM),
                                             (BENCH_15, residents.ABOUT_SELF)],
                         ids=["bench-11", "bench-15"])
def test_a_line_about_its_seeing_or_remembering_is_machinery_whatever_about_said(line, about):
    """RED on 03aed2cbd: both armed (`about_machinery` False, the line kept)."""
    assert residents.about_machinery({residents.ABOUT_FIELD: about,
                                      residents.TO_HIM_FIELD: line})
    assert residents.to_him_line(line, origin="loom")[0] == ""


def test_a_line_about_his_feelings_toward_it_is_left_as_it_is():
    """PIN (#9, planning: leave it): not machinery by the code check."""
    line = "Do you prefer the quiet of the blue mug over my noise?"
    assert not residents.about_machinery({residents.ABOUT_FIELD: residents.ABOUT_HIM,
                                          residents.TO_HIM_FIELD: line})


def test_the_enum_says_machinery_is_its_hearing_seeing_and_remembering():
    """RED on 03aed2cbd: the enum named trackers, frames, logs and sensors only,
    and "itself" was "what I am, want or care for"."""
    text = residents.REALISE_LINE
    for words in ("hearing, seeing and remembering", '"visual AI"', "cannot recall",
                  "to repeat names for my sake",
                  "needs my machinery to be stated is about my machinery",
                  "what I like, want and feel, and what I think about the world and him"):
        assert words in text, words
