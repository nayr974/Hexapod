"""310: a topic he does not answer cools off, and two arms of one topic are one topic.

Ryan, 2026-10-29 23:41Z (decision 119): *"can we reduce pressure when a topic is
raised but not responded to? it's fine to bubble back up later if it decides
it's still interested in it, but if I don't respond to it I probably don't care
about that topic very much."*

**WHAT THE MEASUREMENT CHANGED, AND WHY THIS FILE IS NOT BRIEF 310's STEPS 2
AND 4.** Brief 310 keyed the cooling and the same-day rule on `slug(subject)`,
supposing the repetition Ryan hears is one topic in two PHRASINGS. Results 309
(gx10-1, 7e2cef0f) read 48 h of the live store and found something sharper: all
23 unprompted lines were agenda raises, 12 of them one ident re-raised past the
same-day rule, and 10 of the 11 distinct idents were TWO topics -- because
`loom.agenda_items` sets `subject=<curiosity store key>`, so the subject of
every repeating item is an opaque minted id and a subject key could not have
collided even in principle. The brief's amendment of 2026-10-30 00:04Z replaces
steps 2 and 4 with 309's options 1, 2, 3 and 5, and each section below is one
of them.

    (a) s1  the dedup at the arm            309 option 1
    (b) s2  the raised mark outlives its item, for the day   309 option 2
    (c) s3  the item's shelf is the arm's shelf              309 option 3
    (d) s4  the cooling, keyed by referent-token hash        309 option 5
        s5  what the frame carries                           brief step 5
        s6  the half-life, 10 days to 5                      brief step 8, decision 120

EVERY ARM DRIVES A PRODUCER where one exists: the dedup runs through the real
`loom.apply`, the pressure drop through the real `MomentTask._agenda_candidates`
over a real `Moment`, and the watcher through the real `agenda.collect` over a
real `Store`. Nothing here calls a private helper the production path does not.

PRIVACY. Fixture text only. The two realizations below are this file's own
invention, shaped like a loom arm so the dedup has something to catch. Nothing
of Ryan's.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.social import l4
from brain.social import moment as moment_mod
from brain.store import Store
from mind.candidates import pressure_key

from mind import agenda, cooling, curiosity, loom, residents, reverie
from tests.rules.test_mind_loom import residents_line

DAY = 86400.0

#: A fixed instant with a KNOWN robot-zone day: 2026-10-17T05:00:00Z is 22:00 on
#: the SIXTEENTH in America/Vancouver, so a reader who assumes UTC gets a
#: different date and the same-day arms fail loudly rather than pass by
#: agreeing. The same constant `test_agenda_raised_on_speech.py` picked, for the
#: same reason.
AT = 1_792_213_200.0

SESSION = "reachy"
BENCH = "bench-310"

#: One realization and a sibling that says the same thing in different words --
#: 309 section 3's shape, where two arms 15 and 30 minutes apart became two
#: idents. And a third that is about something else entirely.
ONE = ("The robot's recurring cycle of dozing and waking mirrors the fragmented "
       "nature of the consent failures it is analyzing.")
SIBLING = ("The fragmented consent failures it is analyzing mirror the robot's own "
           "recurring cycle of waking and dozing.")
OTHER = "The kitchen tap drips louder when the dishwasher has just finished."


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def beat(store, text: str, *, at: float = AT - 60.0) -> str:
    """One real moment beat, through `admit_moment`, so `residents.grounded`
    really resolves it -- the anti-confabulation gate is not stubbed here."""
    return f"m{residents.admit_moment(store, text, now=at, source='felt_unnamed')}"


def arm(store, question: str, *, arm_id: str, at: float = AT) -> str:
    """A loom arm through the production writer, never a hand-built row."""
    return residents.arm_curiosity(
        store, now=at, faculty="loom", kind="loom", arm_id=arm_id,
        question=question, watch_terms=["consent"], refractory_s=10800.0,
        expires_in_s=loom.ARM_TTL_S)


def loom_item(question: str, *, key: str = "curiosity.loom-1") -> agenda.Item:
    """The item `loom.agenda_items` would build for an arm holding `question`.

    BRIEF 373: ORIGIN `topic`, the keyed curiosity item's shape since 369 --
    an item of origin loom is never due and never a candidate."""
    return agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="loom", store_key=key,
                       topic_key=cooling.topic_key(question))


# ------------------------------------------- s1: the dedup at the arm (option 1)


def test_a_near_duplicate_realization_is_refused_before_it_is_armed(store):
    """309 option 1: four runs an hour over one evening's material armed four
    near-duplicates, because nothing compared a new realization to the live ones.

    THE REFUSAL IS RECORDED, not silent: the pass row names the arm it duplicates
    and the containment score, so the threshold can be re-read without re-running
    the model.
    """
    cited = beat(store, "he said the consent story again")
    pass_ = loom.Pass(spec=loom.LOOM, system="s", user="u")
    reply = {"realization": ONE,
             residents.TO_HIM_FIELD: residents_line(ONE), "beat_ids": [cited],
             "watch_terms": ["consent"]}

    first = loom.apply(store, AT, reply, pass_)
    assert first["armed"], "the first realization arms"

    second = loom.apply(store, AT + 900.0,
                        {**reply, "realization": SIBLING,
                         residents.TO_HIM_FIELD: residents_line(SIBLING)}, pass_)
    assert second["armed"] is None
    assert second["why"] == cooling.WHY_NEAR_DUPLICATE
    assert second["duplicate_of"] == first["armed"]
    assert second["containment"] >= cooling.NEAR_DUPLICATE
    assert len(residents.live_arms(store, "loom-", AT + 900.0)) == 1


def test_a_different_realization_still_arms(store):
    """The dedup must not be a cap by another name: a thought about something
    else gets its arm, which is the control for the test above."""
    cited = beat(store, "he said the consent story again in the kitchen")
    pass_ = loom.Pass(spec=loom.LOOM, system="s", user="u")
    #: Both watch terms are four characters or more, which is
    #: `residents.terms_of`'s rule and not this file's choice.
    base: dict[str, Any] = {"beat_ids": [cited]}

    loom.apply(store, AT, {**base, "realization": ONE,
                           residents.TO_HIM_FIELD: residents_line(ONE), "watch_terms": ["consent"]},
               pass_)
    other = loom.apply(store, AT + 900.0,
                       {**base, "realization": OTHER,
                        residents.TO_HIM_FIELD: residents_line(OTHER), "watch_terms": ["kitchen"]},
                       pass_)

    assert other["armed"], other
    assert len(residents.live_arms(store, "loom-", AT + 900.0)) == 2


def test_the_dedup_population_is_this_facultys_own_arms(store):
    """Loom and reverie are different kinds of thought by design (s10.1), so a
    realization that echoes a WISH is not a duplicate of it."""
    residents.arm_curiosity(store, now=AT, faculty="reverie", kind="reverie",
                            arm_id="reverie-1", question=ONE, watch_terms=[],
                            refractory_s=10800.0, expires_in_s=reverie.ARM_TTL_S)
    cited = beat(store, "he said the consent story again")
    pass_ = loom.Pass(spec=loom.LOOM, system="s", user="u")

    got = loom.apply(store, AT + 10.0,
                     {"realization": SIBLING,
                      residents.TO_HIM_FIELD: residents_line(SIBLING), "beat_ids": [cited],
                      "watch_terms": ["consent"]}, pass_)

    #: 310's claim stands: the NEAR-DUPLICATE refusal reads this faculty's own
    #: arms only, so a wish is never refused as a duplicate of a realization.
    assert got["why"] != cooling.WHY_NEAR_DUPLICATE, got
    #: BRIEF 369 CHANGED THE REST, AND ON PURPOSE (decision 142: one topic, one
    #: row). The realization matches the live reverie topic, so it JOINS it as
    #: a piece of work rather than arming a second row on the same subject.
    assert got["armed"] is None and got["joined"] == "curiosity.reverie-1", got


def test_the_tokeniser_has_one_owner():
    """`deliver.tokens` and `deliver.STOP` moved to `mind/cooling.py` so the arm
    (which is `mind/`) and the spool (which is `brain/`) share one signal. Two
    tokenisers over one corpus is how a dedup silently stops matching."""
    from brain.mind_loop import deliver

    assert deliver.tokens is cooling.tokens
    assert deliver.STOP is cooling.STOP


def test_containment_agrees_with_curiositys(store):
    """`cooling.containment` is `curiosity.containment`'s rule re-spelled to keep
    `mind/loom.py` out of `mind/curiosity.py`'s import graph; the two must agree."""
    del store
    a, b = cooling.tokens(ONE), cooling.tokens(SIBLING)
    assert cooling.containment(a, b) == curiosity.containment(a, b)
    assert cooling.containment(set(), b) == 0.0


# ------------------------- s2: the raised mark outlives its item, for the day (option 2)


def spool_item(subject: str = "the carried-over proposal") -> agenda.Item:
    """An item whose shelf is SHORTER THAN A DAY (`spool`, 1800 s), so the sweep
    that drops it and the raise that marked it fall on one local date.

    Loom's own item cannot serve here any more and that is section s3's doing:
    its shelf is now the arm's five days, so an expiry is always a different
    day from the raise. The rule under test is "the mark outlives its ITEM",
    not "the mark outlives five days", and `spool` is the origin that can
    still state it in one day.
    """
    return agenda.Item(subject=subject, origin="spool", why="spool")


def test_a_swept_and_re_added_item_is_still_spent_today():
    """309's 12-of-23: `sweep` dropped `raised[ident]` with the item, `collect`
    re-offered the still-live arm minutes later with a fresh `created_ts`, and
    the same-day rule passed it again -- 32 of 117 (ref, day) pairs doubled.

    The ident is STABLE across the resurrection (it is built from the curiosity
    store key), which is why the comment's old reason -- "a re-minted id inherits
    yesterday's refusal" -- does not apply and the day's reason does.
    """
    item = spool_item()
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    agenda.mark_raised(state, item.ident(), now=AT)

    #: Past the item's shelf, inside the same local day.
    later = AT + agenda.SHELF_LIFE_S["spool"] + 1.0
    agenda.sweep(state, now=later)
    assert state["items"] == [], "the item itself still expires"

    agenda.add(state, item, now=later)
    assert agenda.spent_today(state, item.ident(), now=AT + 3600.0), \
        "the mark survives its item for the day"
    assert agenda.due(state, now=AT + 3600.0, moment=agenda.MOMENT_ANY) == []


def test_a_mark_from_an_earlier_day_still_goes():
    """The growth half of the old comment still holds, and the DAY is the bound:
    the map is one day's raises, not the life of the process."""
    item = spool_item()
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    agenda.mark_raised(state, item.ident(), now=AT)

    agenda.sweep(state, now=AT + 2 * DAY)

    assert state["items"] == []
    assert state["raised"] == {}


# ------------------------------- s3: the item's shelf is the arm's shelf (option 3)


def test_the_item_lives_as_long_as_the_arm_behind_it():
    """309 option 3: a one-day shelf against a five-day arm is what created the
    daily expire/re-add churn. One number, and the expiry stops resetting the
    rule. Asserted against the arms' OWN constants, not against 5 and 2, so the
    two cannot drift apart silently."""
    assert agenda.SHELF_LIFE_S["loom"] == loom.ARM_TTL_S
    assert agenda.SHELF_LIFE_S["reverie"] == reverie.ARM_TTL_S

    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    agenda.sweep(state, now=AT + DAY + 1.0)
    assert len(state["items"]) == 1, "a day no longer expires a loom item"


# --------------------------------------- s4: the cooling, by referent hash (option 5)


def _raise_and_settle(store, state, item, *, at: float) -> dict[str, Any]:
    """One raise in words, then the window closing, through the real watcher."""
    cooling.note_raise(store, state, key=agenda.key_for(item),
                       ident=item.ident(), origin=item.origin,
                       session_id=SESSION, now=at)
    cooling.settle(store, state, now=at + cooling.WINDOW_S + 1.0)
    return state


def a_turn(store, *, source: str = "voice", session: str = SESSION) -> None:
    """One row where a person's turn goes, through the real `append`.

    **`turns.ts` IS WRITTEN BY THE STORE, NOT THE CALLER** (`store.py:600`
    refuses it), so a test cannot plant a stamp and the window tests below are
    anchored on the clock instead: the raise is placed just BEFORE `time.time()`
    and the window closes after it, so the row the store stamps falls inside
    `[raise, raise + 180 s]` by construction. That is the better test anyway --
    the watcher is asked about the column as production fills it.
    """
    store.append("turns", {"session_id": session, "role": "user",
                           "source": source, "text": "mm, go on"}, writer="test")


def test_an_unanswered_raise_halves_the_next_value(store):
    """Ryan's clause, as arithmetic: value halved per unanswered raise."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    row = state["items"][0]
    warm = agenda.to_candidate(row, now=AT).value

    _raise_and_settle(store, state, item, at=AT)

    at = AT + cooling.WINDOW_S + 1.0
    mult = agenda.cooling_factor(state, row, now=at)
    #: `rel` AND NOT AN EXACT EQUALITY: 181 s of recovery at a one-day half-life
    #: is 1.5 parts in 10,000, and a test that demanded exactness here would be
    #: asserting that the decay does not run.
    assert mult == pytest.approx(cooling.STEP, rel=1e-3)
    assert agenda.to_candidate(row, now=at, cooling_mult=mult).value == \
        pytest.approx(warm * cooling.STEP, rel=1e-3)


def test_a_second_raise_quarters_it_and_the_floor_holds_on_a_third(store):
    """Halved, quartered, and then no further: a want cooled to zero could never
    bubble back up through the one path -- its value -- that could bring it."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    key = agenda.key_for(item)

    seen = []
    for n in range(3):
        #: A day apart, so each raise is a fresh day's and the recovery between
        #: them is credited before the next cooling -- the production sequence.
        at = AT + n * DAY
        _raise_and_settle(store, state, item, at=at)
        seen.append(cooling.factor(state, key, now=at + cooling.WINDOW_S + 1.0))

    assert seen[0] == pytest.approx(0.5, rel=1e-3)
    assert seen[1] == pytest.approx(0.25, rel=1e-3)
    assert seen[2] == pytest.approx(cooling.FLOOR, rel=1e-3)
    assert cooling.unanswered(state, key) == 3


def _raise_over_a_turn(store, state, item, *, source: str = "voice",
                       session: str = SESSION) -> float:
    """A raise, then a row where a person's turn goes, then the window closing.

    Returns the instant the window closed. Anchored on the clock, for the
    reason `a_turn` gives: the store stamps the row and the test cannot.
    """
    at = time.time() - 1.0
    cooling.note_raise(store, state, key=agenda.key_for(item), ident=item.ident(),
                       origin=item.origin, session_id=SESSION, now=at)
    a_turn(store, source=source, session=session)
    closed = at + cooling.WINDOW_S + 1.0
    cooling.settle(store, state, now=closed)
    return closed


def test_a_turn_of_his_inside_the_window_clears_it(store):
    """"A reply from him within the response window clears the cooling for that
    subject at once" -- not decayed back and not halved the other way."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    key = agenda.key_for(item)
    agenda.add(state, item, now=AT)

    _raise_and_settle(store, state, item, at=time.time() - 1.0)
    assert cooling.factor(state, key, now=time.time()) == pytest.approx(0.5, rel=1e-3)

    closed = _raise_over_a_turn(store, state, item)

    assert cooling.factor(state, key, now=closed) == 1.0
    assert cooling.unanswered(state, key) == 0


def test_a_bench_session_turn_does_not_count_as_an_answer(store):
    """CLAUDE.md, EVIDENCE: "a population about Ryan's turns is `source IN
    ('voice','web')` on the live session, bench sessions excluded first". A bench
    turn in the window must leave the topic cooling."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)

    closed = _raise_over_a_turn(store, state, item, session=BENCH)

    assert cooling.factor(state, agenda.key_for(item),
                          now=closed) == pytest.approx(0.5, rel=1e-3)


def test_the_robots_own_directive_row_is_not_an_answer(store):
    """`role='user'` is NOT "Ryan said this": migration 0020 gives the social
    layer `role='user'` rows with `source='social'`, the robot's own impulses.
    Two readers have already reset his quiet timer on the robot talking to
    itself; this is the third seam and it must not."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)

    closed = _raise_over_a_turn(store, state, item, source="social")

    assert cooling.factor(state, agenda.key_for(item),
                          now=closed) == pytest.approx(0.5, rel=1e-3)


def test_a_turn_of_his_outside_the_window_is_not_an_answer(store):
    """The window is the whole claim: a reply two hours later is him getting
    round to something, not him taking it up when it was said."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    #: The raise is a full window in the PAST, so the row the store stamps lands
    #: after `due_ts` -- the one edge a cursor-only read would miss.
    at = time.time() - (cooling.WINDOW_S + 10.0)
    cooling.note_raise(store, state, key=agenda.key_for(item), ident=item.ident(),
                       origin="loom", session_id=SESSION, now=at)
    a_turn(store)

    cooling.settle(store, state, now=time.time())

    assert cooling.factor(state, agenda.key_for(item),
                          now=time.time()) == pytest.approx(0.5, rel=1e-3)


def test_the_window_is_the_voiced_curiosity_horizon():
    """A starting value, and the one already in the tree rather than a new one."""
    assert cooling.WINDOW_S == residents.OUTCOME_HORIZON_S


def test_the_factor_decays_back_to_full(store):
    """"Decaying back over a day, so the want may bubble up again later if the
    robot still holds it."

    **LITERAL-FREE AND CLOCK-SHIFT SAFE**: the base is read from the clock in
    this call and every instant below is an offset from it, so `make test-clock`
    at +30, +180 and +400 days drives the same arithmetic. A date literal here
    would be a fuse.
    """
    base = time.time()
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=base)
    key = agenda.key_for(item)

    #: Two unanswered raises, a day apart, so the factor is at the floor.
    _raise_and_settle(store, state, item, at=base)
    _raise_and_settle(store, state, item, at=base + DAY)
    assert cooling.factor(state, key, now=base + DAY + 1.0) == \
        pytest.approx(0.25, rel=1e-3)

    assert cooling.factor(state, key, now=base + DAY + 1.0 + DAY) == \
        pytest.approx(0.5, rel=0.01)
    assert cooling.factor(state, key, now=base + DAY + 1.0 + 2 * DAY) >= 0.95
    assert cooling.factor(state, key, now=base + DAY + 1.0 + 2 * DAY) <= 1.0


def test_two_arms_of_one_topic_share_one_cooling_key():
    """309 option 5: the key is the referent-token HASH of the curiosity's own
    question, so a re-worded sibling and a re-minted ident fall under one key.
    Keyed on the ident or the subject -- brief 310's step 2 as written -- these
    would be two, because the subject of a loom item is a store key."""
    one = loom_item(ONE, key="curiosity.loom-1a181bd2ecf")
    again = loom_item(ONE, key="curiosity.loom-9cc0deadbeef")

    assert one.ident() != again.ident(), "the fixture is the two-ident case"
    assert agenda.key_for(one) == agenda.key_for(again)
    assert agenda.key_for(loom_item(OTHER)) != agenda.key_for(one)
    assert cooling.topic_key("   ...   ") == "", "no tokens is no topic"


def test_an_obligation_is_never_cooled(store):
    """Brief 310 step 6 asks for the ruling either way, and this is it: a
    must-by is a promise, `due` already exempts it from the same-day rule, and
    "he did not answer, so he does not care" is not a safe reading of one."""
    promise = agenda.Item(subject="tell him the dishwasher finished",
                          origin="intention", must_by=AT + 3600.0, why="promise")
    state = agenda.empty_state()
    agenda.add(state, promise, now=AT)
    row = state["items"][0]
    #: The topic itself is cool, so the exemption and not an empty table is what
    #: is being measured.
    cooling.cool(state, agenda.key_for(promise), now=AT)

    assert agenda.cooling_factor(state, row, now=AT + 60.0) == 1.0
    assert agenda.to_candidate(row, now=AT + 60.0).value == agenda.OBLIGATION_VALUE


def test_a_raised_obligation_arms_no_check(store):
    """And it never enters the table at all: a pending check nothing can act on
    is a row that reads as a watch and is not one."""
    promise = agenda.Item(subject="tell him the dishwasher finished",
                          origin="intention", must_by=AT + 3600.0)
    from brain.social import perform as perform_mod

    state = agenda.empty_state()
    agenda.add(state, promise, now=AT)
    agenda.save(store, state)
    perform_mod._mark_raised(store, {"agenda_id": promise.ident(), "origin": "intention"},
                             at=AT, session_id=SESSION)

    assert agenda.load(store).get(cooling.PENDING_KEY) == []


def test_the_cooling_drops_the_wants_accumulated_pressure(store):
    """Design 3.5's "its pressure for that key dropped to zero".

    Without this the value halves while the pressure keeps climbing at 0.02/s
    and wins the drive back: the cooling would read as working and change
    nothing. Driven through the real `_agenda_candidates` over a real `Moment`,
    because the pressure lives on the moment and nowhere else.
    """
    clock = [0.0]
    moment = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: AT + clock[0])
    task = moment_mod.MomentTask(store, moment, clock=lambda: clock[0])
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    agenda.save(store, state)
    scene: dict[str, Any] = {"people": []}

    got = task._agenda_candidates(scene, 0.0)
    assert len(got) == 1
    key = pressure_key(got[0])
    #: Two refusals, so the want has really banked something to lose.
    moment.press(key, now=0.0)
    clock[0] = 60.0
    moment.press(key, now=60.0)
    assert moment.pressure_of(key, now=60.0) > 0.0

    _raise_and_settle(store, state, item, at=AT)
    agenda.save(store, state)
    clock[0] = cooling.WINDOW_S + 2.0

    cooled = task._agenda_candidates(scene, clock[0])

    assert cooled[0].value == pytest.approx(got[0].value * cooling.STEP, rel=1e-3)
    assert moment.pressure_of(key, now=clock[0]) == 0.0


def test_the_watcher_runs_inside_the_collect_and_the_row_says_so(store):
    """Step 3's check is not a second scheduler entry: `agenda.collect` already
    runs every ten minutes, and its row carries the two counts plus the one a
    wiring fault shows in."""

    class _OneItem:
        def agenda_items(self, _store, *, now, tz):
            del now, tz
            return [loom_item(ONE)]

    agenda.collect(store, now=AT, writers=[_OneItem()])
    state = agenda.load(store)
    item = loom_item(ONE)
    cooling.note_raise(store, state, key=agenda.key_for(item), ident=item.ident(),
                       origin="loom", session_id=SESSION, now=AT)
    agenda.save(store, state)

    inside = agenda.collect(store, now=AT + 10.0, writers=[_OneItem()])
    assert (inside["cooled"], inside["answered"], inside["pending"]) == (0, 0, 1)

    after = agenda.collect(store, now=AT + cooling.WINDOW_S + 10.0,
                           writers=[_OneItem()])
    assert (after["cooled"], after["answered"], after["pending"]) == (1, 0, 0)

    rows = [r["json"] for r in store.query("ledger", where={"source": "social"})
            if r["json"].get("event") == cooling.EVENT_COOLED]
    assert len(rows) == 1
    assert rows[0]["factor"] == pytest.approx(0.5)
    assert rows[0]["unanswered"] == 1
    assert rows[0]["window_s"] == pytest.approx(cooling.WINDOW_S)
    assert "question" not in rows[0] and "subject" not in rows[0]


def test_the_population_is_the_coolings_own_and_a_closed_window_settles(store):
    """BRIEF 571: whose turn answers is `cooling.reply`'s, never handed in, so
    the pre-571 wiring fault (no vocabulary handed down, nothing settled) has
    no shape left: a closed window with no reply in it cools."""
    item = loom_item(ONE)
    state = agenda.empty_state()
    agenda.add(state, item, now=AT)
    cooling.note_raise(store, state, key=agenda.key_for(item), ident=item.ident(),
                       now=AT)
    agenda.save(store, state)

    row = agenda.collect(store, now=AT + 2 * cooling.WINDOW_S, writers=[])

    assert row["pending"] == 0
    assert (row["cooled"], row["answered"]) == (1, 0)


# ------------------------------------------- s5: what the frame carries (step 5)


def test_the_frame_says_what_it_already_raised_today():
    """309 section 4: the frame carried the one note and nothing about the day's
    other raises, so the model could not avoid repeating itself even when it
    would -- 3 of 23 spoken lines were byte-identical pairs. COUNTS AND NO
    WORDS."""
    first = l4.words_frame(subject="s", origin="loom", note=ONE,
                           store_key="curiosity.loom-1")
    assert "already brought this up" not in first

    again = l4.words_frame(subject="s", origin="loom", note=ONE,
                           store_key="curiosity.loom-1",
                           raised_today=2, unanswered=1)
    assert "already brought this up twice today" in again
    assert "He did not take it up" in again
    assert ONE in again, "the note is still quoted"


def test_the_frame_does_not_claim_silence_from_a_raise_count_alone():
    """"He did not take it up" is a claim with a measurement behind it
    (`cooling.settle` over his sources in the window) and must not be asserted
    from a raise count."""
    frame = l4.words_frame(subject="s", origin="loom", note=ONE,
                           store_key="curiosity.loom-1", raised_today=1)

    assert "already brought this up once today" in frame
    assert "He did not take it up" not in frame


def test_perform_reads_the_days_raises_off_the_cooling_table(store):
    """The counts come from the site that already holds the agenda, keyed by the
    topic hash -- counting by ident would say "once" about a topic raised four
    times under four idents, which is the fault this step exists to close."""
    one = loom_item(ONE, key="curiosity.loom-1a181bd2ecf")
    again = loom_item(ONE, key="curiosity.loom-9cc0deadbeef")
    state = agenda.empty_state()
    for it in (one, again):
        agenda.add(state, it, now=AT)
    agenda.save(store, state)

    from brain.social import perform as perform_mod

    for it in (one, again):
        perform_mod._mark_raised(store, {"agenda_id": it.ident(), "origin": "loom"},
                                 at=AT, session_id=SESSION)

    assert cooling.raised_today(agenda.load(store), agenda.key_for(one), now=AT) == 2


# --------------------------------- s6: the curiosity half-life (step 8, decision 120)


def test_the_curiosity_half_life_is_five_days(store):
    """Ryan, 2026-10-29 (decision 120): "10 days for curiosities is too long,
    let's half that to 5 days". Asserted as the constant AND as the decay it
    buys, through the production reader, so a comment that moved without its
    arithmetic would fail here."""
    assert residents.SALIENCE_HALFLIFE_D == 5.0

    key = arm(store, OTHER, arm_id="loom-half")
    row = dict(store.get("state", key)["json"])

    fresh = curiosity.effective_salience(row, AT)
    assert fresh == pytest.approx(residents.ARM_SALIENCE)
    assert curiosity.effective_salience(row, AT + 5 * DAY) == pytest.approx(fresh / 2.0)
    #: The 30-day abandon is UNCHANGED: he did not rule on it, and the two
    #: numbers answer different questions.
    assert residents.DURABLE_ABANDON_S == 30 * DAY
