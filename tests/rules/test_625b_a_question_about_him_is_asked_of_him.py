"""BRIEF 625b: a question about him is asked of him.

Planning's ruling after 625's chain (11-23/24): 112 questions about him had no
route and were searched, never put to him. (a) A question whose subject is him
is routed "asked"; the gate, the one-loudest rule and 310's cooling are
unchanged. (b) The hold counts the robot's own rest as not askable, as absence
and the mute. (c) With no known person present, a held question's kept
strength drives no wordless act (`Gate._gain` only zeroes the gain for nobody).

Every instant derives from a row this file seeds; no date literal.
"""

from __future__ import annotations

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from mind.common import iso

from mind import agenda, curiosity, pursuit, residents
from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now
from tests.rules.test_585_an_armed_question_reaches_him import _quiet_settled, _task
from tests.rules.test_625_it_asks_him_more_of_what_it_wonders import (
    ARMED_AT,
    _passes,
    _room,
    _row,
    _spoken_on,
)

#: The live shape: the inner life's question about him, no route named.
ABOUT_HIM = "Does he keep a mental list of names for me, or does each one just come and go?"
ABOUT_HER = "What does Allison's spreadsheet actually track week to week?"
#: A note about him asks nothing (482's rule): never routed to him.
NOTE_ON_HIM = "He's been losing to a commander he's heard about, and said it with a grin"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-625b.db") as handle:
        #: BRIEF 740 (3): a cold ask is now 5.0 x consequence, asked rarely
        #: and by pressure (planning's ruling 3). What this file tests is the
        #: question's route and its hold, not that price, so the console's
        #: setting puts the ask back at the table's 9.0 it was written against.
        handle.set("knobs", "price.cold_ask", {"value": 9.0}, writer="test")
        yield handle


def _note(store, question: str, at: float, **kw) -> str:
    got = curiosity.add(store, question, now=at, salience=ARMED_AT, ephemeral=True,
                        origin="live", **kw)
    assert got["action"] == "added", got
    return got["key"]


# ------------------------------------------ (a) about him: asked of him


def test_a_question_about_him_with_no_route_is_asked_of_him(store):
    """No route named, its subject him: routed `asked`, and at his quiet the
    decider puts it to him. One about somebody else, and a note about him that
    asks nothing, stay lookups. RED on dc479251: `route_of` called it
    `search`, so the agenda never held it. MUTATION: drop the
    `subject_is_him` branch from `pursuit.route_of`; or drop `is_question`
    from `question_for_him` (the note goes to him)."""
    from tests.rules.pages_harness import his_turn

    turn = his_turn(store, "right, that's the deck sorted")
    at = seeded_now(store)
    _room(store, at, "present")
    #: BRIEF 740 (3): on a turn of his, so its consequence is a told line's
    #: (1.0); with nothing of his it is a thought's 0.6 and asked by pressure.
    him = _note(store, ABOUT_HIM, at, cites=[{"table": "turns", "id": turn}])
    her = _note(store, ABOUT_HER, at, about="person:allison")
    note = _note(store, NOTE_ON_HIM, at)
    assert pursuit.route_of(him, _row(store, him)) == pursuit.ROUTE_ASKED
    assert pursuit.route_of(her, _row(store, her)) == pursuit.ROUTE_SEARCH
    assert pursuit.route_of(note, _row(store, note)) == pursuit.ROUTE_SEARCH

    wall = at + moment_mod.HIS_TURN_FADE_S + 1.0
    _room(store, wall, "present")
    agenda.collect(store, now=wall, writers=(pursuit,))
    spoken = _spoken_on(_quiet_settled(_task(store, wall), 21), him)
    assert spoken, "the question about him was never put to him"
    assert spoken[0]["origin"] == pursuit.ORIGIN


# ---------------------------------------- (b) its own rest holds the want


def test_the_robots_own_rest_holds_the_want_as_his_absence_does(store):
    """He is here, the robot rests for longer than the abandon: the want is
    held through it. RED on dc479251: rest was askable, so the question aged
    and was archived. MUTATION: drop `resting` from `curiosity.askable`."""
    at = seeded_now(store)
    key = _note(store, ABOUT_HIM, at)
    end = at + residents.EPHEMERAL_ABANDON_S + 3600.0
    t = at
    while t + residents.DECAY_EVERY_S <= end:
        t += residents.DECAY_EVERY_S
        _room(store, t, "present")
        store.set("state", "rest", {"json": {"ts": iso(t), "resting": True,
                                             "depth": 1.0}}, writer="brain.gates")
        residents.decay_curiosities(store, t)
    row = _row(store, key)
    assert curiosity.is_open(row), row.get("archived_why")
    assert curiosity.effective_salience(row, t) == pytest.approx(ARMED_AT)


# ------------------- (c) nobody here: a held want drives no wordless act


def test_with_nobody_here_a_held_question_offers_the_gate_nothing(store):
    """Held while the room is empty: the gate is offered no curiosity
    candidate for it; when he is back it is offered at its kept strength.
    RED on dc479251: the held row was a candidate (value 7.6, an untargeted
    rung-2 act clears 3.0 at gain 0) with nobody there. MUTATION: drop the
    held-and-nobody `continue` from `curiosity.candidates`."""
    at = seeded_now(store)
    key = _note(store, ABOUT_HIM, at)
    last = _passes(store, at, at + 2 * residents.DECAY_EVERY_S, state="absent")
    assert _row(store, key).get(curiosity.HELD_FIELD) is True

    nobody = curiosity.candidates(store, last, {"people": []})
    assert [c for c in nobody if c.why == key] == []

    back = curiosity.candidates(store, last, {"people": [{"who": "id:Ryan"}]})
    (mine,) = [c for c in back if c.why == key]
    assert mine.value == pytest.approx(ARMED_AT * curiosity.VALUE_PER_SALIENCE)
