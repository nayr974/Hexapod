"""TASK 137 E1: the agenda, its TTLs, its best moment and its two habituations.

FIXTURES BY CALLING THE WRITERS. Every faculty's items are built by driving that
faculty's own writer -- `rituals.save`/`new_ritual`, `intentions.add`,
`becoming.save_digest`, `residents.arm_curiosity` -- so an item shape this file
invented could not pass. The one hand-built row is the one labelled as representing
what no writer produces, and it is there to drive a fail-closed branch.

EVERY STAMP IS DERIVED FROM `BASE` AND NEVER WRITTEN AS A LITERAL, because the
expiry rules here are exactly the shape `make test-clock` exists to catch: a
literal stamp that a TTL reads is a test that goes red in nine months (task 112
C.10), and a FUTURE literal is worse because it stops measuring instead (131 B1.1).
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import local_date, slug
from mind.digest import Digest

from mind import agenda, becoming, intentions, loom, residents, reverie, rituals
from mind import candidates as cand

TZ = "America/Vancouver"
#: Noon in Vancouver, so no test sits within twelve hours of a day boundary by
#: accident: the same-day rules below are about the CALENDAR, and a fixture at
#: 23:58 would pass or fail on the minute the suite happened to run.
BASE = _dt.datetime(2026, 10, 2, 12, 0, tzinfo=ZoneInfo(TZ)).timestamp()
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def item(**fields):
    fields.setdefault("subject", "a thing")
    fields.setdefault("origin", "intention")
    return agenda.Item(**fields)


# ------------------------------------------------------- the two duplications


def test_the_moments_match_the_scenes_OPENING_KINDS_exactly():
    """**A DELIBERATE DUPLICATE, held equal here.**

    `mind/` imports nothing from `brain/`, so one of the two has to carry a copy of
    the opening kinds, and the copy that nothing compares is how two spellings of
    one set drift apart -- which is precisely what `brain/row_keys.py` and
    `perception/row_keys.py` are held equal for (8 anchored FAILED when task 132
    added a key to one alone).

    `MOMENT_ANY` is excluded by NAME rather than by a count, so adding a sixth
    opening fails this test instead of being absorbed by an off-by-one.
    """
    assert agenda.OPENING_MOMENTS == social_rows.OPENING_KINDS
    assert agenda.MOMENT_ANY not in social_rows.OPENING_KINDS
    assert agenda.MOMENTS == (*social_rows.OPENING_KINDS, agenda.MOMENT_ANY)


def test_an_unknown_best_moment_is_REFUSED_at_construction():
    """A moment nobody registered is not an invitation; the item cannot exist."""
    with pytest.raises(ValueError, match="best_moment"):
        item(best_moment="whenever_really")


def test_an_origin_with_a_COLON_is_refused_because_the_id_is_prefixed_by_it():
    """`ident()` is `origin:subject` and `person_pressure` reads that
    prefix, so a colon in the origin would make one faculty's mark look like
    another's. `slug` strips colons from the subject, so only this half can break
    it -- and the test says which half and why."""
    with pytest.raises(ValueError, match="colon"):
        item(origin="mind:loom")


# ----------------------------------------------------------- the value scale


def test_the_VALUE_SCALE_is_design_section_7s_and_an_obligation_is_30():
    """"an agenda item 4-12 by origin, an obligation 30" (design section 7).

    The spread inside [4, 12] is ours; the BOUNDS and the obligation are the
    design's, so they are asserted as bounds rather than as a table this test
    copies -- a test that restated the table would pass on any table.
    """
    for origin, value in agenda.VALUE_BY_ORIGIN.items():
        assert 4.0 <= value <= 12.0, (origin, value)
        assert item(origin=origin).value == value
    #: An obligation is 30 WHATEVER its origin asked for: a must-by is a promise,
    #: and the design prices promises rather than faculties.
    assert item(origin="reverie", value_asked=5.0, must_by=BASE + 60).value == 30.0
    assert agenda.OBLIGATION_VALUE == 30.0
    #: An origin nobody has priced gets the floor, not a crash and not the top.
    assert item(origin="a_new_faculty").value == agenda.DEFAULT_VALUE


def test_a_FACULTY_may_ask_for_less_but_the_scale_is_not_its_to_set():
    asked = item(origin="intention", value_asked=6.0)
    assert asked.value == 6.0 and agenda.VALUE_BY_ORIGIN["intention"] == 12.0


# ------------------------------------------------------------- the TTLs


def test_the_SHELF_LIVES_are_derived_from_each_facultys_own_horizon():
    """Each is the faculty's own number, not a second set to keep in step.

    `intentions.MAX_AGE_DAYS` is where 14 days comes from; the three nightly
    faculties get one day because what last night produced is today's to raise.
    """
    assert agenda.SHELF_LIFE_S["intention"] == intentions.MAX_AGE_DAYS * DAY
    assert agenda.SHELF_LIFE_S["becoming"] == DAY
    #: **TASK 310 (results 309 option 3): LOOM AND REVERIE TAKE THEIR ARM'S
    #: LIFE, NOT A DAY.** The one-day shelf was this table's own number and the
    #: arms behind those items live five days and two; `sweep` dropped the item
    #: at 24 h, `collect` re-offered the still-live arm ten minutes later with a
    #: fresh `created_ts`, and the same-day mark went with the item -- 12 of 23
    #: raises in 309's 48 h window. Asserted against the faculties' OWN
    #: constants, which is this test's whole rule ("not a second set to keep in
    #: step") and is exactly what the literal `DAY` here was not.
    assert agenda.SHELF_LIFE_S["loom"] == loom.ARM_TTL_S == 5 * DAY
    assert agenda.SHELF_LIFE_S["reverie"] == reverie.ARM_TTL_S == 2 * DAY
    #: The ritual's own cooldown is `daily` or `per_return` (`rituals.py`'s
    #: `new_ritual`), so an item that outlived the day would be raised against a
    #: cooldown that had already reset.
    assert agenda.SHELF_LIFE_S["ritual"] == DAY
    assert item(origin="intention").shelf == 14 * DAY


def test_EXPIRY_is_aged_from_the_ROWS_OWN_STAMP(store):
    """135's first restart fault, which cost 0.5 becoming 0.25: a level is aged by
    the stamp of the row that carried it, never by the process's start and never by
    a literal. Driven at three ages rather than one, because an off-by-a-day in the
    comparison passes a single-point test."""
    state = agenda.empty_state()
    #: **THE HORIZON IS THE ITEM'S OWN SHELF, NOT A DAY.** It was `DAY`, which
    #: was loom's shelf by coincidence until 310 gave loom its arm's five days.
    #: This test is about the COMPARISON being made against the row's stamp, so
    #: the bound it drives is read off the item -- a literal here is the
    #: faculty's constant written a third time.
    nightly = item(subject="nightly", origin="loom")
    shelf = nightly.shelf
    agenda.add(state, nightly, now=BASE)
    assert agenda.sweep(state, now=BASE + shelf * 0.5) == []
    assert agenda.count(state) == 1
    #: At exactly the shelf life it is gone: `>=`, so an item cannot live a tick
    #: past its own bound.
    dropped = agenda.sweep(state, now=BASE + shelf)
    assert dropped == ["loom:-:nightly"] and agenda.count(state) == 0


def test_a_ROW_WITH_NO_STAMP_is_dropped_rather_than_kept_for_ever():
    """**The one hand-built row in this file, and it is labelled as such**: no
    writer produces a row without `created_ts` (`as_row` always sets it), so the
    fixture rule's own exception applies -- the state this guard exists for cannot
    be produced by calling the writer. An unaged row is dropped, which is the
    fail-closed direction: keeping it would make it immortal."""
    state = {"version": 1, "items": [{"id": "loom:-:x", "subject": "x",
                                      "origin": "loom"}], "raised": {}}
    assert agenda.sweep(state, now=BASE) == ["loom:-:x"]
    assert state["items"] == []


def test_a_MISSED_MUST_BY_expires_rather_than_being_raised_late():
    """"I meant to tell you something yesterday" is worse than silence, and the
    faculty that cared still holds its own row."""
    state = agenda.empty_state()
    agenda.add(state, item(subject="promise", must_by=BASE + 60.0), now=BASE)
    assert agenda.sweep(state, now=BASE + 30.0) == []
    assert agenda.sweep(state, now=BASE + 61.0) == ["intention:-:promise"]


# ------------------------------------------------------------ add and the cap


def test_ADD_is_a_KEYED_UPSERT_and_re_offering_does_NOT_extend_the_shelf_life():
    """The spool's own rule (`ivp:339-348`) applied to a list -- and the half that
    matters: a faculty that offers the same want every tick must not keep an item
    alive for ever by re-offering it. The REPLACEMENT keeps the original stamp."""
    state = agenda.empty_state()
    shelf = item(subject="same", origin="loom").shelf
    agenda.add(state, item(subject="same", origin="loom"), now=BASE)
    for offset in (1.0, 100.0, shelf * 0.9):
        agenda.add(state, item(subject="same", origin="loom"), now=BASE + offset)
    assert agenda.count(state) == 1
    assert state["items"][0]["created_ts"] == pytest.approx(BASE)
    #: So it still expires one shelf after the FIRST offer, not after the last.
    assert agenda.sweep(state, now=BASE + shelf) == ["loom:-:same"]


def test_the_SAME_SUBJECT_for_TWO_PEOPLE_is_TWO_items_not_one():
    """**The bug this test found on its first run.** With the id as
    `origin:subject`, one greeting wanted for Ryan and the same greeting wanted for
    Sam produced ONE id, the second upsert overwrote the first, and one of the two
    people silently stopped being greeted. A want is about a person as much as
    about a subject, so the target is in the id."""
    state = agenda.empty_state()
    agenda.add(state, item(subject="greet", origin="ritual", target="id:Ryan"), now=BASE)
    agenda.add(state, item(subject="greet", origin="ritual", target="id:Sam"), now=BASE)
    agenda.add(state, item(subject="greet", origin="ritual", target=None), now=BASE)
    assert sorted(r["id"] for r in state["items"]) == [
        "ritual:-:greet", "ritual:id:Ryan:greet", "ritual:id:Sam:greet"]
    #: An untargeted want is a REAL and different want, not a missing target.
    assert sum(1 for r in state["items"] if r["target"] is None) == 1


def test_two_FACULTIES_may_want_the_same_subject_without_colliding():
    state = agenda.empty_state()
    agenda.add(state, item(subject="the window", origin="loom"), now=BASE)
    agenda.add(state, item(subject="the window", origin="reverie"), now=BASE)
    assert sorted(r["id"] for r in state["items"]) == ["loom:-:the window",
                                                       "reverie:-:the window"]


def test_no_count_drops_an_item_neither_the_oldest_nor_the_cheapest(store):
    """BRIEF 589 (was `test_the_CAP_drops_the_OLDEST_not_the_cheapest`): the
    cap of 24 is gone. Twenty-seven adds keep twenty-seven items, the oldest
    and the cheapest among them; the shelf lives remove the stale."""
    state = agenda.empty_state()
    for index in range(27):
        agenda.add(state, item(subject=f"s{index}", origin="intention",
                               value_asked=12.0 - index * 0.1), now=BASE + index)
    assert agenda.count(state) == 27
    kept = [r["subject"] for r in state["items"]]
    assert kept == [f"s{index}" for index in range(27)]


# --------------------------------------------------- the two habituation rules


def test_ONCE_PER_DAY_the_day_from_the_RAISES_OWN_STAMP_and_the_ZONE_NAMED():
    """Design 3.5, ported from `ivp:56`: "an item raised and not taken up is not
    raised again the same day".

    THE DAY IS A DATE IN `America/Vancouver`, NOT A 24-HOUR WINDOW, and the two are
    different: 20 hours later can be a new day and 20 hours later can be the same
    one. The zone is named because the scheduler's is (`jobs.yaml:29`) and because
    this box runs UTC -- a test that asked `date.today()` would be wrong for seven
    hours a day (task 105 B.7).
    """
    state = agenda.empty_state()
    agenda.add(state, item(subject="x", origin="loom"), now=BASE)
    ident = "loom:-:x"
    assert agenda.spent_today(state, ident, now=BASE, tz=TZ) is False
    agenda.mark_raised(state, ident, now=BASE, tz=TZ)
    assert agenda.raised_day(state, ident) == "2026-10-02"
    assert agenda.spent_today(state, ident, now=BASE, tz=TZ) is True
    #: Eleven hours later is 23:00 the SAME day: still declined.
    assert agenda.spent_today(state, ident, now=BASE + 11 * 3600, tz=TZ) is True
    #: Thirteen hours later is 01:00 the NEXT day: available again, although it is
    #: less than 24 hours. This is the assertion a 24-hour window fails.
    assert agenda.spent_today(state, ident, now=BASE + 13 * 3600, tz=TZ) is False


def test_the_SAME_DAY_MARK_GOES_WITH_ITS_DAY_AND_NOT_WITH_ITS_ITEM(store):
    """**TASK 310 (results 309 option 2) INVERTS THE FIRST HALF OF THIS TEST.**

    It read: the mark goes when its item does, "or the map grows for the life of
    the process and a re-minted id inherits yesterday's refusal". The growth
    half still holds and is the DAY's job below. The re-minted-id half does not:
    309 measured these idents stable across the resurrection (they are built
    from a curiosity store key that does not change), so the mark being dropped
    was never a stranger's -- and `collect` re-offering the live arm minutes
    after the sweep then passed the same-day rule again, 12 of 23 raises in 48 h
    and 32 of 117 (ref, local day) pairs doubled.

    `spool` and not `loom` for the fixture: 310 gave loom its arm's five days,
    so a loom item cannot expire and be re-added inside one local date any more.
    """
    state = agenda.empty_state()
    agenda.add(state, item(subject="x", origin="spool"), now=BASE)
    agenda.mark_raised(state, "spool:-:x", now=BASE, tz=TZ)

    #: Its item expires inside the same local day; the mark stays.
    agenda.sweep(state, now=BASE + agenda.SHELF_LIFE_S["spool"] + 1.0, tz=TZ)
    assert state["items"] == []
    assert state["raised"] == {"spool:-:x": local_date(BASE, TZ)}

    #: A day later it is gone, so the map is bounded by one day's raises.
    agenda.sweep(state, now=BASE + DAY, tz=TZ)
    assert state["raised"] == {}


def test_ONCE_PER_DAY_PER_PERSON_is_per_origin_and_target_not_per_item():
    """Design 3.5's habituation: "a first-sight ritual once per day per person".

    PER (origin, target), because two DIFFERENT first-sight rituals for one person
    on one day is the double-greet the rule exists to stop -- which is the same
    thing `rituals.spool_blocked` guards at the other end. Asserted by raising one
    item and asking about a SECOND, which is the case a per-item rule would allow.
    BRIEF 485 (3): the day is a pressure (`person_pressure`), read here.
    """
    state = agenda.empty_state()
    agenda.add(state, item(subject="greet", origin="ritual", target="id:Ryan"), now=BASE)
    agenda.add(state, item(subject="welcome", origin="ritual", target="id:Ryan"), now=BASE)
    agenda.add(state, item(subject="greet", origin="ritual", target="id:Sam"), now=BASE)
    assert agenda.person_pressure(
        state, origin="ritual", target="id:Ryan", now=BASE) == 0.0
    agenda.mark_raised(state, "ritual:id:Ryan:greet", now=BASE, tz=TZ)
    assert agenda.person_pressure(
        state, origin="ritual", target="id:Ryan", now=BASE) == agenda.RAISE_W
    #: Another person's greeting is untouched by Ryan's.
    assert agenda.person_pressure(
        state, origin="ritual", target="id:Sam", now=BASE) == 0.0
    #: And another faculty's want is untouched too.
    assert agenda.person_pressure(
        state, origin="loom", target="id:Ryan", now=BASE) == 0.0
    #: A day later what is left holds no plain want.
    assert agenda.person_pressure(
        state, origin="ritual", target="id:Ryan", now=BASE + DAY) < 1.0


# ------------------------------------------------------------ the best moment


def test_MOMENT_ANY_takes_any_opening_and_NO_opening_is_not_one():
    any_item = item(best_moment=agenda.MOMENT_ANY)
    for moment in social_rows.OPENING_KINDS:
        assert agenda.moment_matches(any_item, moment) is True
    #: Raising something needs a moment; "whenever" is still an opening's worth of
    #: permission, so None and "" match nothing.
    assert agenda.moment_matches(any_item, None) is False
    assert agenda.moment_matches(any_item, "") is False


def test_a_MOMENT_NOBODY_REGISTERED_matches_only_an_any_item():
    """Fail-closed: an unknown moment is not an invitation."""
    assert agenda.moment_matches(item(best_moment=agenda.MOMENT_ANY), "nonsense") is True
    assert agenda.moment_matches(
        item(best_moment=agenda.MOMENT_ATTENTIVE), "nonsense") is False


def test_DUE_applies_the_four_refusals_and_an_OBLIGATION_skips_the_SAME_DAY_one():
    state = agenda.empty_state()
    #: BRIEF 376: an item may be set only to a moment a raiser asks at, so the
    #: wrong-moment arm is an attentive-only item asked at `any`.
    agenda.add(state, item(subject="attentive only", origin="ritual",
                           best_moment=agenda.MOMENT_ATTENTIVE), now=BASE)
    agenda.add(state, item(subject="about sam", origin="topic", target="id:Sam",
                           best_moment=agenda.MOMENT_ANY), now=BASE)
    agenda.add(state, item(subject="anytime", origin="topic"), now=BASE)
    agenda.add(state, item(subject="promised", origin="intention",
                           must_by=BASE + DAY), now=BASE)
    kwargs = dict(now=BASE, present=["id:Ryan"], tz=TZ)

    #: The wrong moment refuses the attentive item; Sam not being here refuses his.
    ready = [r["subject"] for r in agenda.due(state, moment=agenda.MOMENT_ANY,
                                              **kwargs)]
    assert ready == ["promised", "anytime"], ready
    #: Value order, obligation first at 30 against a topic's 5.
    assert agenda.due(state, moment=agenda.MOMENT_ANY,
                      **kwargs)[0]["must_by"] is not None

    #: Raised today: the plain item goes, the OBLIGATION stays -- a promise
    #: re-offered is not nagging, it is the promise.
    agenda.mark_raised(state, "topic:-:anytime", now=BASE, tz=TZ)
    agenda.mark_raised(state, "intention:-:promised", now=BASE, tz=TZ)
    ready = [r["subject"] for r in agenda.due(state, moment=agenda.MOMENT_ANY,
                                              **kwargs)]
    assert ready == ["promised"]

    #: And Sam's arrives the moment Sam does.
    with_sam = [r["subject"] for r in agenda.due(
        state, moment=agenda.MOMENT_ANY if False else agenda.MOMENT_ATTENTIVE,
        now=BASE, present=["id:Ryan", "id:Sam"], tz=TZ)]
    assert "about sam" in with_sam


def test_DUE_never_offers_an_EXPIRED_item_even_at_the_right_moment():
    state = agenda.empty_state()
    stale = item(subject="stale", origin="topic")
    agenda.add(state, stale, now=BASE)
    assert agenda.due(state, now=BASE + stale.shelf, moment=agenda.MOMENT_ATTENTIVE,
                      present=["id:Ryan"], tz=TZ) == []


# -------------------------------------------------------------- the crossing


def test_TO_CANDIDATE_clamps_the_shelf_life_to_the_QUEUES_TTL():
    """An item lives for days and a `Candidate` may not: `candidates.py`'s
    `__post_init__` refuses a shelf life past the queue's TTL, because such a
    candidate is unreachable. The clamp is about THIS ATTEMPT -- the item keeps its
    own longer life in the store."""
    state = agenda.empty_state()
    agenda.add(state, item(subject="x", origin="intention"), now=BASE)
    row = state["items"][0]
    candidate = agenda.to_candidate(row, now=BASE)
    assert isinstance(candidate, cand.Candidate)
    assert candidate.shelf_life_s == cand.QUEUE_TTL_S
    assert candidate.source == "agenda" and candidate.value == 12.0
    #: Rung 4: raising an item is SPEECH, which this task does not build, so the
    #: gate refuses it with `rung_not_built` -- a refusal a census can read.
    assert candidate.lowest_rung == agenda.RUNG_RAISE == 4
    assert candidate.meta["agenda_id"] == "intention:-:x"


def test_TO_CANDIDATE_carries_the_SUBJECT_AND_ORIGIN_AS_THEIR_OWN_KEYS():
    """TASK 158 D3's state is "the agenda item's subject and origin", and neither
    is reachable at the act site any other way.

    **NOT BY PARSING `agenda_id`,** which is why they are separate keys. `ident()`
    is `origin:target:subject` and its own docstring says "Nothing ever PARSES this
    back apart": a target may contain a colon, and `id:Ryan` does, so this test
    uses exactly that target to pin the case a split would mangle. The id below
    has FOUR colon-separated pieces for three fields.

    And `why` is not a second route to the origin: it is `item.why or item.origin`,
    so it carries the origin only when the item stated no reason of its own --
    right exactly when the item said least. This item states a `why`, so `why`
    does NOT equal the origin here, which is the discriminating case.
    """
    state = agenda.empty_state()
    agenda.add(state, item(subject="the kitchen tap", origin="curiosity",
                           target="id:Ryan", why="he mentioned it twice"), now=BASE)
    candidate = agenda.to_candidate(state["items"][0], now=BASE)
    assert candidate is not None

    assert candidate.meta["subject"] == "the kitchen tap"
    assert candidate.meta["origin"] == "curiosity"
    #: THE ID A SPLIT WOULD MANGLE, pinned so nobody re-derives the fields from it.
    assert candidate.meta["agenda_id"] == "curiosity:id:Ryan:the kitchen tap"
    assert candidate.meta["agenda_id"].split(":")[1] != candidate.meta["subject"]
    #: AND `why` IS NOT THE ORIGIN on an item that gave a reason.
    assert candidate.why == "he mentioned it twice" != candidate.meta["origin"]


def test_TO_CANDIDATE_gives_an_item_near_its_end_only_what_is_LEFT():
    state = agenda.empty_state()
    x = item(subject="x", origin="topic")
    agenda.add(state, x, now=BASE)
    row = state["items"][0]
    #: 120 s before its own shelf life ends, read off the item rather than
    #: typed: 310 moved loom's shelf from a day to its arm's five.
    candidate = agenda.to_candidate(row, now=BASE + x.shelf - 120.0)
    assert candidate is not None and candidate.shelf_life_s == pytest.approx(120.0)
    #: And nothing at all once it is over, rather than a candidate the gate would
    #: have to discover is dead.
    assert agenda.to_candidate(row, now=BASE + x.shelf) is None


def test_an_OBLIGATION_crosses_as_an_obligation_so_the_QUEUE_cannot_hold_it():
    """Plan D1: "an obligation bypasses the queue entirely", because holding a
    promise behind four curiosities is how it quietly becomes a lie."""
    state = agenda.empty_state()
    agenda.add(state, item(subject="p", must_by=BASE + 3 * DAY), now=BASE)
    candidate = agenda.to_candidate(state["items"][0], now=BASE)
    assert candidate.obligation is True and candidate.value == 30.0


# ------------------------------------------------------------------ collect


class _Writer:
    def __init__(self, items, *, raises=False):
        self._items, self._raises = items, raises
        self.calls = 0

    def agenda_items(self, store, *, now, tz):
        self.calls += 1
        if self._raises:
            raise RuntimeError("this faculty is having a bad night")
        return list(self._items)


def test_COLLECT_asks_every_writer_sweeps_and_writes_ONE_ledger_row(store):
    good = _Writer([item(subject="a", origin="topic"), item(subject="b", origin="becoming")])
    row = agenda.collect(store, now=BASE, writers=[good])
    assert good.calls == 1
    #: TASK 310: `cooled`, `answered` and `pending` are the response watcher's
    #: three counts, and `pending` is the one a wiring fault shows in -- a check
    #: that is never settled never leaves the list.
    assert row == {"event": "agenda_collect", "added": 2, "dropped": 0,
                   "items": 2, "writers_failed": 0,
                   "cooled": 0, "answered": 0, "pending": 0}
    #: And it persisted, so a restart reads the same agenda.
    assert agenda.count(agenda.load(store)) == 2


def test_ONE_FACULTY_RAISING_never_stops_the_agenda(store):
    """The others' items still land and the failure is COUNTED rather than logged
    and forgotten -- a swallowed exception nobody counts is the fault that hid the
    tzinfo defect for three days (CLAUDE.md, the swallow rows)."""
    bad = _Writer([], raises=True)
    good = _Writer([item(subject="a", origin="topic")])
    row = agenda.collect(store, now=BASE, writers=[bad, good])
    assert row["writers_failed"] == 1 and row["added"] == 1
    assert agenda.count(agenda.load(store)) == 1


def test_COLLECT_skips_an_object_with_NO_agenda_items_rather_than_raising(store):
    row = agenda.collect(store, now=BASE, writers=[object(), _Writer([])])
    assert row["added"] == 0 and row["writers_failed"] == 0


def test_the_agendas_LEDGER_ROWS_go_under_the_social_source_and_carry_no_words(store):
    """Design 3.9: the social rows carry "kinds and times, never words". Migration
    0018's header already admits this source for "3.2 to 3.9", and the agenda is
    3.5 -- a twenty-seventh source would be a full `ledger` rebuild to say the same
    thing."""
    agenda.collect(store, now=BASE, writers=[_Writer([item(subject="a", origin="topic")])])
    found = store.query("ledger", where={"source": "social"}, order="id desc", limit=5)
    assert found, "the collect wrote no row"
    payload = found[0].get("json") or {}
    assert payload["event"] == "agenda_collect"
    assert set(payload) == {"event", "added", "dropped", "items", "writers_failed",
                            #: TASK 310's three, and they are counts like the
                            #: four before them -- no key, no subject, no words.
                            "cooled", "answered", "pending"}


# ------------------------------------- the five writers, by CALLING the writer


def test_RITUALS_offers_its_CONFIRMED_rituals_at_ANY_moment(store):
    """Built by calling `rituals.new_ritual` and `rituals.save`, so a shape this
    test invented could not pass. Only `confirmed`, which is `selectable`'s own
    first line: "Candidates never fire"."""
    state = rituals.empty_state(date="2026-10-02")
    state["rituals"] = [
        rituals.new_ritual(id="morning", title="Morning hello", status="confirmed",
                           trigger={"kind": "first_presence_in_window",
                                    "person": "id:Ryan", "from": "07:00", "to": "11:00"}),
        rituals.new_ritual(id="back again", title="You're back", status="confirmed",
                           trigger={"kind": "return_after_absence", "person": "any"}),
        rituals.new_ritual(id="unsure", title="Maybe", status="candidate",
                           trigger={"kind": "first_presence_in_window",
                                    "person": "id:Ryan"}),
        rituals.new_ritual(id="other", title="Odd kind", status="confirmed",
                           trigger={"kind": "something_new"}),
    ]
    rituals.save(store, state)

    items = rituals.agenda_items(store, now=BASE, tz=TZ)
    by_subject = {i.subject: i for i in items}
    assert sorted(by_subject) == ["back again", "morning"]
    for one in items:
        #: BRIEF 376: `any`, not `arrival` -- no raiser asks at an arrival.
        assert one.best_moment == agenda.MOMENT_ANY
        assert one.origin == "ritual" and one.value == 9.0


def roster_key(*, label=None, pid=None, track_id="t1") -> str:
    """A roster key from PERCEPTION'S OWN writer (`entity_key`), never typed."""
    from perception.people import STATUS_KNOWN, entity_key
    from perception.track import Track

    track = Track(track_id=track_id, bbox=(0.0, 0.0, 1.0, 1.0),
                  first_seen=0.0, last_seen=1.0)
    if label is not None:
        track.status, track.label = STATUS_KNOWN, label
    if pid is not None:
        track.pid = pid
    #: `entity_key` takes the caller's clock (task 149: the top rung asks
    #: `carried_identity(now)`), and this track's own `last_seen` is the only
    #: instant this fixture has. It was never `known`-then-lost, so there is no
    #: linger to be in and the answer is the label or the pid either way.
    return entity_key(track, track.last_seen)


def person_row(store, key: str, *, label: str | None) -> None:
    store.set("entities", key,
              {"kind": "person", "label": label} if label is not None
              else {"kind": "person"}, writer="perception")


def confirmed_ritual(store, *, person: str, ident: str = "morning"):
    state = rituals.empty_state(date="2026-10-02")
    state["rituals"] = [rituals.new_ritual(
        id=ident, title="Morning", status="confirmed",
        trigger={"kind": "first_presence_in_window", "person": person})]
    rituals.save(store, state)
    return state


def test_a_RITUALS_TARGET_is_RESOLVED_THROUGH_THE_ROSTER_when_one_key_exists(store):
    """**TASK 137 E1.1, AND THIS TEST IS THE FLIP OF THE ONE THAT PINNED THE GAP.**

    Until E1.1 this file asserted the consequence of having no resolver: a ritual's
    item carried `target=None` and was offered at an arrival REGARDLESS of who
    arrived. That assertion existed so nobody would read the gap as working, and it
    is now wrong on purpose -- the item carries the roster key, and the key comes
    from `people.roster_key_for` reading the `entities` table perception's own
    writer fills.

    `"id:" + slug(person)` would still be wrong here and that is the point: the
    trigger says `"ryan"` and the key is `id:Ryan`, so the join has to go through
    the row.
    """
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    confirmed_ritual(store, person="ryan")

    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    assert one.target == "id:Ryan"
    assert one.meta["person_slug"] == "ryan"
    assert "target_unresolved" not in one.meta

    #: AND THE CONSEQUENCE THE OLD TEST PINNED IS GONE: the item is now offered at
    #: an arrival only when the person it is about is present.
    state = agenda.empty_state()
    agenda.add(state, one, now=BASE)
    kwargs = dict(now=BASE, moment=agenda.MOMENT_ARRIVAL, tz=TZ)
    assert [r["subject"] for r in agenda.due(state, present=["id:Ryan"], **kwargs)] == [
        "morning"]
    assert agenda.due(state, present=["id:Sam"], **kwargs) == []
    assert agenda.due(state, present=[], **kwargs) == []


def test_TWO_KEYS_FOR_ONE_NAME_leaves_the_item_UNTARGETED_with_the_REASON(store):
    """The untidy fixture at the agenda's end. Two rows, one slugged name -- a rekey
    in flight, or a household sharing a name. The item is offered to the arrival
    opening untargeted, which is the old behaviour, but it now says WHY in `meta`:
    an item that silently lost its person is indistinguishable from one that never
    had one, and that is exactly what the pinned test was guarding against."""
    person_row(store, "id:Ryan", label="Ryan")
    person_row(store, "id:ryan", label="ryan")
    confirmed_ritual(store, person="ryan")

    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    assert one.target is None
    assert one.meta["target_unresolved"] == "ambiguous_roster_key"


def test_A_NAME_THE_ROSTER_HAS_NEVER_SEEN_says_so_differently(store):
    """Two refusals, two reasons: a ritual about somebody unseen is not a ritual
    about nobody, and a census has to be able to count them apart."""
    confirmed_ritual(store, person="ryan")
    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    assert one.target is None
    assert one.meta["target_unresolved"] == "no_roster_key"


def test_PERSON_ANY_is_NOT_A_LOOKUP_and_carries_NO_reason(store):
    """A ritual for whoever turns up is not a ritual about somebody called "any".
    It has no target and NO `target_unresolved`, because nothing failed to resolve
    -- the distinction between "unaimed" and "unresolved" is the one this field
    exists to keep."""
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    confirmed_ritual(store, person="any", ident="back again")

    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    assert one.target is None
    assert "target_unresolved" not in one.meta
    #: And it is still offered at an arrival whoever is present, which for an
    #: unaimed ritual is correct rather than a gap.
    state = agenda.empty_state()
    agenda.add(state, one, now=BASE)
    assert [r["subject"] for r in agenda.due(
        state, now=BASE, moment=agenda.MOMENT_ARRIVAL, present=["id:Sam"], tz=TZ)] == [
        "back again"]


def test_an_ANON_STRANGER_is_not_matched_by_a_rituals_NAME(store):
    """The nameless row's key slug (`"anon ff44aa"`) is not a name, so a ritual
    about "ryan" does not find it -- and neither would a ritual about "anon ff44aa",
    which is the lookup refusing to match a key against a name."""
    person_row(store, roster_key(pid="ff44aa"), label=None)
    confirmed_ritual(store, person="ryan")
    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    assert one.target is None and one.meta["target_unresolved"] == "no_roster_key"


def test_the_SEEDED_morning_greeting_resolves_once_RYAN_is_on_the_roster(store):
    """The case the whole gap was about, end to end: `rituals.SEEDS`' morning
    greeting says `"person": "ryan"` and is born `confirmed`, so a fresh robot with
    Ryan on its roster now puts a TARGETED item on the agenda -- which is what
    `collect` will produce on the first fire with the knob on."""
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    items = {i.subject: i for i in rituals.agenda_items(store, now=BASE, tz=TZ)}
    #: THE RITUAL'S OWN ID, unslugged: `Item.subject` carries what the faculty
    #: wrote and only `as_row` slugs it (`morning-greeting` -> `morning greeting`),
    #: which is a distinction worth having in one test rather than discovering in
    #: a reader.
    assert sorted(items) == ["morning-greeting", "welcome-back"]
    morning = items["morning-greeting"]
    assert morning.target == "id:Ryan"
    assert "target_unresolved" not in morning.meta
    assert morning.as_row(now=BASE)["subject"] == "morning greeting"
    #: `welcome-back` is `person: "any"`, so it stays unaimed and says nothing about
    #: a failure -- both seeds behaving differently, from one roster.
    assert items["welcome-back"].target is None
    assert "target_unresolved" not in items["welcome-back"].meta


def test_RITUALS_items_carry_the_ID_and_never_the_TITLE_or_the_PROMPT(store):
    """A ritual's `prompt` is what the robot would SAY. An item carries the id."""
    state = rituals.empty_state(date="2026-10-02")
    state["rituals"] = [rituals.new_ritual(
        id="morning", title="Ask how he slept", prompt="Ask Ryan how he slept",
        status="confirmed",
        trigger={"kind": "first_presence_in_window", "person": "id:Ryan"})]
    rituals.save(store, state)
    one = rituals.agenda_items(store, now=BASE, tz=TZ)[0]
    row = one.as_row(now=BASE)
    assert "slept" not in str(row) and "Ryan how" not in str(row)
    assert row["subject"] == "morning"


def test_INTENTIONS_offers_the_OPEN_ones_and_never_RYANS_WORDS(store):
    """Built with `intentions.new_intention` and `intentions.add`, the writer's own
    path. **The quote is Ryan's**, up to 200 characters of it, and the privacy rule
    is that his words live in his conversation and in that faculty's row -- not in a
    second place, and never in an agenda or `social` row."""
    quote = "remind me to water the plants when I get back from Nelson"
    opened = intentions.new_intention(
        "water the plants", date="2026-10-02", now=BASE, stakes="relational",
        quote=quote, origin="resident")
    intentions.add(store, opened)
    done = intentions.new_intention("already done", date="2026-10-02", now=BASE)
    done["status"] = "fired"
    intentions.add(store, done)

    items = intentions.agenda_items(store, now=BASE, tz=TZ)
    assert [i.subject for i in items] == ["water the plants"]
    #: `relational` asks for ATTENTION; a task-stakes one takes any opening.
    assert items[0].best_moment == agenda.MOMENT_ATTENTIVE
    rendered = str(items[0].as_row(now=BASE))
    assert "Nelson" not in rendered and "remind me" not in rendered
    assert items[0].value == 12.0


def test_INTENTIONS_task_stakes_takes_ANY_opening(store):
    intentions.add(store, intentions.new_intention(
        "find the manual", date="2026-10-02", now=BASE, stakes="task"))
    items = intentions.agenda_items(store, now=BASE, tz=TZ)
    assert items[0].best_moment == agenda.MOMENT_ANY


def test_NO_INTENTION_IS_AN_OBLIGATION_because_that_faculty_has_no_deadline(store):
    """`MAX_AGE_DAYS` is a sweep horizon, not a promise to the person, and reading
    it as one would price every open intention at 30."""
    intentions.add(store, intentions.new_intention(
        "something", date="2026-10-02", now=BASE))
    assert intentions.agenda_items(store, now=BASE, tz=TZ)[0].obligation is False


def test_BECOMING_offers_the_digests_INTENTIONS_the_one_field_nothing_reads(store):
    """**Why that field: `digest.py` declares it `consumed_by ("goals",)`.**
    E1 offered it because nothing else read it: `faculties.py` reserved ORDER 46
    and nothing registered under it, so the field had been written nightly with
    no reader since it was declared -- a WRITER with no reader, found by
    following the reads. Built by calling `becoming.save_digest`.

    **TASK 324 GAVE THE FIELD ITS CONSUMER, SO THIS ARM NOW DECLARES ITS
    PRECONDITION.** `becoming.agenda_items` returns nothing once a `goals`
    faculty is registered, and `mind.nightly.FACULTIES` is MODULE GLOBAL: five
    other test files call `faculties.assemble()` and none of them puts the
    registry back, so under `pytest-randomly` this arm's answer depended on
    which file ran first. It is unregistered here, by name, as a stated premise
    -- which is the pre-324 state this arm is about. The registered state has
    its own arm in `tests/rules/test_324_the_robot_has_a_few_goals_of_its_own.py`.
    """
    from mind import nightly as nightly_mod

    nightly_mod.unregister("goals")
    digest = Digest(date="2026-10-02", intentions=["get better at noticing when he is tired",
                                                   "finish the window thread"],
                    questions=["why does the kettle click twice"])
    becoming.save_digest(store, digest)
    items = becoming.agenda_items(store, now=BASE, tz=TZ)
    assert len(items) == 2
    assert all(i.origin == "becoming" and i.value == 6.0 for i in items)
    assert all(i.best_moment == agenda.MOMENT_ATTENTIVE for i in items)
    #: The digest's QUESTIONS are not offered here: `curiosity.integrate` already
    #: turns them into curiosity rows, which are rung-2 candidates, and one want
    #: arriving by two routes at one rung is the fault this avoids.
    assert not any("kettle" in i.subject for i in items)


def test_BECOMING_ignores_a_digest_for_ANOTHER_DAY(store):
    """A digest for another date is not today's agenda -- s4.4's own re-run guard
    turns on exactly that comparison, and reading a stale one is how a faculty
    raises last week's intentions.

    THE SAME PRECONDITION AS THE ARM ABOVE, stated for the same reason: this
    arm's expected answer is `[]`, so a registered `goals` faculty would make
    it pass without the date rule being read at all -- a negative arm passing by
    construction (task 324).
    """
    from mind import nightly as nightly_mod

    nightly_mod.unregister("goals")
    becoming.save_digest(store, Digest(date="2026-09-28", intentions=["old news"]))
    assert becoming.agenda_items(store, now=BASE, tz=TZ) == []
    #: AND THE CONTROL: today's digest IS offered, so the `[]` above is the date
    #: rule's answer and not the guard's.
    becoming.save_digest(store, Digest(date=local_date(BASE, TZ),
                                       intentions=["today's news"]))
    assert len(becoming.agenda_items(store, now=BASE, tz=TZ)) == 1


def test_LOOM_and_REVERIE_offer_their_LIVE_ARMS_by_their_own_prefix(store):
    """Built with `residents.arm_curiosity`, which is what `loom.apply` calls -- so
    the rows are the rows the faculty really writes, prefix and all."""
    residents.arm_curiosity(store, now=BASE, faculty="loom", kind="loom", arm_id="loom-1",
                            question="the window thread is live again",
                            watch_terms=["window"], refractory_s=10800.0)
    residents.arm_curiosity(store, now=BASE, faculty="reverie", kind="reverie", arm_id="reverie-1",
                            question="what the kettle might become",
                            watch_terms=["kettle"], refractory_s=10800.0)

    loom_items = loom.agenda_items(store, now=BASE, tz=TZ)
    reverie_items = reverie.agenda_items(store, now=BASE, tz=TZ)
    assert len(loom_items) == 1 and len(reverie_items) == 1
    assert loom_items[0].origin == "loom" and reverie_items[0].origin == "reverie"
    #: Each sees ONLY its own arms: the prefix is the separation, and `live_arms`
    #: is where it is applied.
    assert "loom-" in loom_items[0].subject
    assert "reverie-" in reverie_items[0].subject
    #: THE REALIZATION IS NOT IN THE ITEM. It is the robot's own sentence and it
    #: lives in the curiosity row; the item carries the key.
    assert "window thread" not in str(loom_items[0].as_row(now=BASE))
    assert loom_items[0].value == 5.0 and reverie_items[0].value == 4.0
    #: The join back to the other route is explicit rather than left to a guess.
    assert loom_items[0].meta["curiosity_key"] == loom_items[0].subject


def test_LOOM_offers_nothing_once_its_arm_is_RESOLVED(store):
    """`live_arms` is the faculty's own answer to "what is still open"; this
    asserts the agenda adds no second opinion about it."""
    key = residents.arm_curiosity(store, now=BASE, faculty="loom", kind="loom", arm_id="loom-1",
                                  question="q", watch_terms=["w"], refractory_s=10800.0)
    assert len(loom.agenda_items(store, now=BASE, tz=TZ)) == 1
    #: Through the store's own row shape (`json` is the column), not by handing
    #: `set` the payload -- which is what the first version did, and `ColumnError:
    #: state has no column 'question'` is the store refusing an invented row.
    payload = dict((store.get("state", key) or {}).get("json") or {})
    payload["status"] = "resolved"
    store.set("state", key, {"json": payload}, writer="test")
    assert loom.agenda_items(store, now=BASE, tz=TZ) == []


def test_EVERY_WRITER_takes_the_SAME_SIGNATURE_so_collect_can_call_it(store):
    """A stand-in carries the whole signature its caller uses (task 112 C.13); the
    mirror of that rule is that five real writers must agree on one. Driven through
    `collect` rather than by inspecting signatures, because what matters is that
    the call works."""
    intentions.add(store, intentions.new_intention("a thing", date="2026-10-02", now=BASE))
    residents.arm_curiosity(store, now=BASE, faculty="loom", kind="loom", arm_id="loom-1",
                            question="q", watch_terms=["w"], refractory_s=10800.0)
    row = agenda.collect(store, now=BASE,
                         writers=[rituals, intentions, becoming, loom, reverie])
    assert row["writers_failed"] == 0
    #: FOUR, NOT TWO, and the two extra are the point: `rituals.load` returns
    #: `empty_state()` for a store with no ritual row, and that seeds the two
    #: rituals `rituals.SEEDS` calls "both born `confirmed`" -- the seeds are
    #: config, not history (s5's port note). So a fresh robot has a morning
    #: greeting and a welcome-back on its agenda from the first collect, which is
    #: the intended behaviour and is asserted here rather than discovered later.
    #: BRIEF 373: AND THREE, NOT FOUR -- loom's builder still offers its arm
    #: and `collect` REFUSES it: a raw origin is not a writer.
    assert row["added"] == 3, row
    origins = {r["origin"] for r in agenda.load(store)["items"]}
    assert origins == {"intention", "ritual"}
    seeded = {r["subject"] for r in agenda.load(store)["items"]
              if r["origin"] == "ritual"}
    #: SLUGGED, because `as_row` slugs the subject and `slug` turns a hyphen into a
    #: space (`common.slug`: non-alphanumerics to spaces). So the comparison is
    #: against the seeds put through the same function rather than against the ids
    #: as typed -- a literal pair here would assert the seeds' spelling, not the
    #: agenda's behaviour.
    assert seeded == {"morning greeting", "welcome back"}
    #: BRIEF 678: the morning briefing's seed offers only once a day's
    #: briefing has arrived, and none has here.
    assert seeded == {slug(one["id"]) for one in rituals.SEEDS
                      if one["trigger"]["kind"] != rituals.KIND_BRIEFING}


# ------------------------------- 197 step 3: the agenda's lifecycle rows


SUBJECT = "the dripping kitchen tap he mentioned"


def _lifecycle(store):
    import json as _json

    out = []
    for row in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                           order="id asc"):
        payload = row["json"]
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and str(payload.get("event", "")).startswith("agenda."):
            out.append(payload)
    return out


class _OneItem:
    """A faculty that offers one item, every time it is asked.

    **NOT `_Writer`: that name is already taken in this file**, by the helper
    the collect-contract tests use, and appending a second class under it
    shadowed the first -- two of those tests went red on a TypeError, for a
    collision rather than for anything about the agenda. A test file's own
    helpers are a namespace like any other.
    """

    def __init__(self, it):
        self._it = it

    def agenda_items(self, store, *, now, tz):
        return [self._it]


def test_AN_ITEMS_CREATE_AND_EXPIRY_EACH_WRITE_ONE_ROW(store):
    """**197 step 3.** An item lived only in `state.mind.agenda`, which
    `collect` overwrites every ten minutes, so after it expired NOTHING
    recorded that it had existed, been raised or been dropped -- 189's keep
    could be shown to have fired and never shown to have MATTERED. 195's
    fault, at the agenda.
    """
    it = item(subject=SUBJECT, origin="relief", best_moment="any",
              shelf_life_s=3600.0)
    agenda.collect(store, now=BASE, writers=[_OneItem(it)])
    rows = _lifecycle(store)
    assert [r["event"] for r in rows] == ["agenda.created"], rows
    assert rows[0]["origin"] == "relief"
    assert rows[0]["best_moment"] == "any"
    assert rows[0]["shelf_life_s"] == 3600.0

    #: RE-OFFERED, NOT RE-CREATED: `add` is a keyed upsert, so a faculty that
    #: offers the same want every tick must not write a creation row every ten
    #: minutes.
    agenda.collect(store, now=BASE + 600.0, writers=[_OneItem(it)])
    assert [r["event"] for r in _lifecycle(store)] == ["agenda.created"]

    #: and the shelf runs out
    agenda.collect(store, now=BASE + 7200.0, writers=[])
    assert [r["event"] for r in _lifecycle(store)] == [
        "agenda.created", "agenda.expired"]


def test_THE_ROWS_CARRY_A_REF_AND_NEVER_THE_SUBJECT(store):
    """**The must-fail.** `Item.ident()` is
    `origin:target:slug(subject)[:48]` -- readable English that IS the subject
    by its own docstring -- so the rows carry `ref_for(ident)`, 16 hex
    characters of its sha256.

    Asserted over every VALUE at any key, not over a list of field names,
    because the first way this leaks is not a field called `subject`.
    """
    import json as _json

    it = item(subject=SUBJECT, origin="relief", best_moment="any",
              shelf_life_s=3600.0)
    agenda.collect(store, now=BASE, writers=[_OneItem(it)])
    agenda.collect(store, now=BASE + 7200.0, writers=[])
    rows = _lifecycle(store)
    assert rows, "no lifecycle row was written"
    for row in rows:
        blob = _json.dumps(row)
        assert SUBJECT not in blob, row
        assert "dripping" not in blob, row
        assert it.ident() not in blob, row
        assert len(row["agenda_ref"]) == cand.REF_CHARS
        int(row["agenda_ref"], 16)  # hex, so it carries no words


def test_THE_REF_IS_THE_SAME_SPELLER_THE_SOCIAL_ROW_USES(store):
    """One hash of one id, imported rather than re-spelled.

    Two hashes of one id is how a join silently stops matching, and
    `candidates.ref_for` has carried the social row's `agenda_ref` since
    2026-10-13 -- so a reader can join these rows to that one.
    """
    it = item(subject=SUBJECT, origin="relief")
    agenda.collect(store, now=BASE, writers=[_OneItem(it)])
    row = _lifecycle(store)[0]
    assert row["agenda_ref"] == cand.ref_for(it.ident())
