"""BRIEF 625: it asks him more of what it wonders.

His words (decision 227), asked whether the robot asks him too many questions
or too few: "Too few." The chain of the questions armed on 11-23 and 11-24
(gx10-1, read-only): of 211 questions, 104 were archived `ephemeral untouched
3 h` before anything put them to him, and 78 % of the time they aged he was
away, the mute was on, or the robot rested. The build is by pressure only
(decisions 83, 187): a question's want and its staleness age only while he
could be asked (`curiosity.askable`: a known person present in perception's
room row, the mute off); while he cannot, the decay pass holds them.

Not changed: rest and the mute (211) -- the mute's damper is the gate's, and
a held want does not get past it; a voice turn still cancels what would delay
it (216), which nothing here touches.

Every instant derives from a row this file seeds (`seeded_now`); no date
literal. The absences are walked one decay pass (`residents.DECAY_EVERY_S`)
at a time, on the caller's clock.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.store import Store
from mind.common import iso

from mind import agenda, curiosity, pursuit, residents
from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now
from tests.rules.test_585_an_armed_question_reaches_him import _quiet_settled, _task

WHO = "id:Ryan"
NAME = "Ryan"
#: The live shape (11-23/24): the inner life's question for him, routed to him.
QUESTION = "Ask him whether he actually plays the guitar or just likes where it hangs"
#: An inner-life note is armed at the spike (`route_effects._write_curiosity`).
ARMED_AT = 0.95
#: Longer than the ephemeral abandon (3 h), so the pre-625 decay archives it.
AWAY_S = residents.EPHEMERAL_ABANDON_S + 3600.0


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-625.db") as handle:
        #: BRIEF 740 (3): a cold ask is now 5.0 x consequence, asked rarely
        #: and by pressure (planning's ruling 3). What this file tests is the
        #: question's route and its hold, not that price, so the console's
        #: setting puts the ask back at the table's 9.0 it was written against.
        handle.set("knobs", "price.cold_ask", {"value": 9.0}, writer="test")
        yield handle


def _room(store, at: float, state: str) -> None:
    """Perception's room row (`state.room_now`) at `at`: him `present` or not."""
    store.set("state", "room_now", {"json": {
        "ts": iso(at), "identity_states": {NAME: state}, "names": [NAME] if
        state == "present" else [], "n_present": 1 if state == "present" else 0}},
        writer="perception.room")


def _mute(store, on: bool) -> None:
    """`brain.body.mute`'s row: a bare boolean."""
    store.set("state", "mute", {"json": bool(on)}, writer="brain.body")


def _arm(store, at: float) -> str:
    _room(store, at, "present")
    got = curiosity.add(store, QUESTION, now=at, resolve_via="ask him",
                        salience=ARMED_AT, ephemeral=True, origin="live")
    assert got["action"] == "added", got
    row = store.get("state", got["key"])["json"]
    assert pursuit.route_of(got["key"], row) == pursuit.ROUTE_ASKED
    return got["key"]


def _passes(store, start: float, end: float, *, state: str | None) -> float:
    """The 300 s decay job from `start` to `end`; the room row refreshed at
    each pass (`state` None leaves it as it is). Returns the last instant."""
    at = start
    while at + residents.DECAY_EVERY_S <= end:
        at += residents.DECAY_EVERY_S
        if state is not None:
            _room(store, at, state)
        residents.decay_curiosities(store, at)
    return at


def _row(store, key: str) -> dict[str, Any]:
    return store.get("state", key)["json"]


def _spoken_on(decisions: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    return [d for d in decisions if d.get("act") and d.get("store_key") == key
            and d.get("rung") in rows.WINDOW_SPOKEN_RUNGS]


def _away_then_back(store) -> tuple[str, float]:
    """Armed while he is here; he leaves for longer than the abandon; he is back."""
    t0 = seeded_now(store)
    key = _arm(store, t0)
    last = _passes(store, t0, t0 + AWAY_S, state="absent")
    back = last + 60.0
    _room(store, back, "present")
    return key, back


# --------------------------------------------- 1. away, the want holds


def test_a_question_armed_while_he_is_away_has_its_full_want_when_he_enters(store):
    """RED on pre-625 code: the ephemeral half-life (2,700 s) ran on the wall
    clock and the 3 h abandon archived it while he was away. MUTATION: age
    the row whatever `askable` says (`could_ask` forced True), or let
    `decayed_salience` extrapolate a held row."""
    t0 = seeded_now(store)
    _room(store, t0, "absent")
    got = curiosity.add(store, QUESTION, now=t0, resolve_via="ask him",
                        salience=ARMED_AT, ephemeral=True, origin="live")
    key = got["key"]
    last = _passes(store, t0, t0 + AWAY_S, state="absent")
    enters = last + 60.0
    _room(store, enters, "present")

    row = _row(store, key)
    assert curiosity.is_open(row), row.get("archived_why")
    assert curiosity.effective_salience(row, enters) == pytest.approx(ARMED_AT), row
    #: and once he is here it ages again, from where it stood
    later = _passes(store, enters, enters + 2 * residents.DECAY_EVERY_S, state="present")
    assert curiosity.effective_salience(_row(store, key), later) < ARMED_AT


# --------------------- 2. he is back and quiet: the held question is put


def test_with_him_present_and_quiet_after_the_talk_a_held_question_is_offered(store):
    """He is back, the talk is over (his last turn long past the decider's own
    quiet) and he is quiet: the decider's spoken act is the held question.
    RED on pre-625 code: it was archived while he was away, so the agenda had
    no question to offer. MUTATION: as test 1."""
    from tests.rules.pages_harness import his_turn

    his_turn(store, "right, that's the deck sorted")
    key, back = _away_then_back(store)
    wall = back + moment_mod.HIS_TURN_FADE_S + 1.0
    _room(store, wall, "present")

    agenda.collect(store, now=wall, writers=(pursuit,))
    spoken = _spoken_on(_quiet_settled(_task(store, wall), 7), key)
    assert spoken, "the held question was never put to him"
    assert spoken[0]["source"] == "agenda" and spoken[0]["origin"] == pursuit.ORIGIN


# ------------------ 3. not taken up: it rests, it is not asked again


def test_a_question_not_taken_up_rests_and_is_not_offered_again_that_sitting(store):
    """Put to him and not taken up; he stays. At the next quiet occasion of the
    same sitting it is not put to him again -- and it is not dropped: the row
    is open and keeps its want while it rests. RED on pre-625 code: it never
    survived his absence to be asked. MUTATION: drop the raise pressure AND
    the family's cooling from `agenda.due_refusal` (either one alone still
    rests it: two pressures, by design), or as test 1."""
    from tests.rules.pages_harness import his_turn

    his_turn(store, "right, that's the deck sorted")
    key, back = _away_then_back(store)
    wall = back + moment_mod.HIS_TURN_FADE_S + 1.0
    _room(store, wall, "present")
    agenda.collect(store, now=wall, writers=(pursuit,))
    (said,) = _spoken_on(_quiet_settled(_task(store, wall), 7), key)
    #: the robot said it (the words job's own mark, `perform._mark_raised`),
    #: and his next line never came: not taken up
    assert said.get("agenda_id"), said
    assert perform_mod._mark_raised(store, said, at=wall)

    #: the same sitting: he is still here, an hour on, and quiet again
    later = _passes(store, wall, wall + 3600.0, state="present")
    agenda.collect(store, now=later, writers=(pursuit,))
    again = _spoken_on(_quiet_settled(_task(store, later), 8), key)
    assert again == [], "a question he did not take up was put to him again"
    row = _row(store, key)
    assert curiosity.is_open(row), row.get("archived_why")


# ------------------------------------- 4. under the mute nothing is asked


def test_under_the_mute_nothing_is_asked_and_the_question_waits(store):
    """He is here with the mute on for longer than the abandon: no occasion
    under the mute puts the question to him (the gate's mute damper, unchanged:
    211), and the question waits -- when the mute is off it is put to him.
    The first half is GREEN on pre-625 code too (the damper is unchanged); the
    second is RED there: the question aged under the mute and was archived.
    MUTATION: drop the muted damper from `Gate._dampers` (first half), or
    read `askable` without the mute (second half)."""
    from tests.rules.pages_harness import his_turn

    his_turn(store, "right, that's the deck sorted")
    t0 = seeded_now(store)
    key = _arm(store, t0)
    _mute(store, True)
    last = _passes(store, t0, t0 + AWAY_S, state="present")
    wall = last + moment_mod.HIS_TURN_FADE_S + 1.0
    _room(store, wall, "present")

    agenda.collect(store, now=wall, writers=(pursuit,))
    muted = _quiet_settled(_task(store, wall), 9)
    assert not [d for d in muted if d.get("act") and d.get("rung") in rows.WINDOW_SPOKEN_RUNGS], \
        "something was said under the mute"
    assert curiosity.effective_salience(_row(store, key), wall) == pytest.approx(ARMED_AT)

    _mute(store, False)
    after = wall + 20 * moment_mod.POST_UNMUTE_HL_S
    _room(store, after, "present")
    agenda.collect(store, now=after, writers=(pursuit,))
    assert _spoken_on(_quiet_settled(_task(store, after), 10), key), \
        "the question did not wait out the mute"


# -------------------------------------------------- the seam's constants


def test_the_room_freshness_is_the_brains_own():
    """`mind` cannot import `brain`; the window is held equal here."""
    from brain.room_sight import ROOM_FRESH_S

    assert curiosity.ASKABLE_ROOM_FRESH_S == ROOM_FRESH_S
