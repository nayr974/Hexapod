"""BRIEF 713: a belief is weakened only when it was tested.

A belief is WHEN a situation the robot can recognise THEN an outcome it can
recognise. It is held from its first confirmation, loosely; it strengthens
each time the situation arises and the outcome follows; it weakens ONLY when
the situation arose and the outcome did not; time without the situation
neither strengthens nor weakens it; one untested for a long while drifts
toward the middle by a stated half-life and is never dropped by a clock. It is
shown in the Self block only while its situation is present, marked as what
it thinks; a broken confident belief is one event, which the subconscious
reads. A thought with no situation and outcome is not a belief.

The pure core (`belief.observe`) is driven with explicit windows, so no test
here reads a clock or names a date: the epoch below is an arbitrary origin and
every band is either stated on the window or derived from the time chosen.
"""

from __future__ import annotations

import pytest
from brain.context import self_block
from brain.mind_loop import subconscious
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import belief

T = 1_700_000_000.0
HOUR = 3600.0
DAY = 24 * HOUR


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def window(state, at, *, band="evening", room=None, outcomes=()):
    return belief.observe(state, {"band": band, "room": room, "outcomes": set(outcomes)}, at)


def evening(state, at, *, talk, room=None):
    """One evening as the pass sees it: the evening's window (talk or not),
    then the night's window, which closes the evening's episodes."""
    events = window(state, at, room=room, outcomes={belief.TALK} if talk else ())
    events += window(state, at + 6 * HOUR, band="night", room=room)
    return events


KEY = belief.belief_key({"band": "evening"}, belief.TALK)
HERE_KEY = belief.belief_key({"band": "evening", "room": belief.HERE}, belief.TALK)


def held(state, key=KEY):
    return state["beliefs"][key]


# ------------------------------------------------------------- held, loosely


def test_a_belief_seen_once_is_held_loosely():
    state: dict = {}
    events = window(state, T, outcomes={belief.TALK})
    b = held(state)
    assert b["situation"] == {"band": "evening"} and b["outcome"] == belief.TALK
    assert (b["confirmations"], b["misses"]) == (1.0, 0.0)
    c = belief.confidence(b, T)
    assert 0.5 < c < belief.CONFIDENT_AT, "held from its first confirmation, loosely"
    assert b["evidence"] and b["evidence"][-1]["seen"] == "confirmed"
    assert [e["event"] for e in events].count(belief.HELD_EVENT) == 1


def test_a_confirmation_strengthens_it():
    state: dict = {}
    evening(state, T, talk=True)
    first = belief.confidence(held(state), T + DAY - 1)
    evening(state, T + DAY, talk=True)
    assert held(state)["confirmations"] == 2.0
    assert belief.confidence(held(state), T + DAY) > first


def test_a_situation_confirms_once_however_often_the_outcome_follows():
    """Each arising of the situation is one test, not each window inside it."""
    state: dict = {}
    window(state, T, outcomes={belief.TALK})
    window(state, T + 900, outcomes={belief.TALK})
    window(state, T + 1800, outcomes={belief.TALK})
    assert held(state)["confirmations"] == 1.0


# ---------------------------------------------- weakened only when it was tested


def test_a_miss_with_the_situation_present_weakens_it():
    state: dict = {}
    evening(state, T, talk=True)
    before = belief.confidence(held(state), T + DAY - 1)
    evening(state, T + DAY, talk=False)
    b = held(state)
    assert (b["confirmations"], b["misses"]) == (1.0, 1.0)
    assert belief.confidence(b, T + DAY + 6 * HOUR) < before
    assert b["evidence"][-1]["seen"] == "missed"


def test_a_day_with_the_situation_absent_does_not_weaken_it():
    """The belief is about the evening WITH someone here. A whole day whose
    evening has the room empty never raises that situation, so the belief is
    untouched: not missed, not loosened, the same number."""
    state: dict = {}
    evening(state, T, talk=True, room=belief.HERE)
    before = dict(held(state, HERE_KEY))
    c0 = belief.confidence(before, T + 6 * HOUR)
    for hour in range(0, 25):
        band = belief.bucket_of(T + DAY + hour * HOUR)
        window(state, T + DAY + hour * HOUR, band=band, room=belief.EMPTY)
    after = held(state, HERE_KEY)
    assert after["misses"] == 0.0 and after["confirmations"] == before["confirmations"]
    assert belief.confidence(after, T + 2 * DAY) == c0


def test_a_window_whose_room_cannot_be_read_tests_nothing():
    state: dict = {}
    evening(state, T, talk=True, room=belief.HERE)
    window(state, T + DAY, room=belief.HERE)
    #: the camera goes blind: the episode is neither confirmed nor closed
    window(state, T + DAY + 6 * HOUR, room=None)
    assert held(state, HERE_KEY)["misses"] == 0.0


# ------------------------------------------------ loosened, never dropped


def test_an_untested_belief_loosens_toward_the_middle_and_is_not_dropped():
    state: dict = {}
    for d in range(4):
        evening(state, T + d * DAY, talk=True)
    b = held(state)
    last = b["last_test"]
    c0 = belief.confidence(b, last)
    assert c0 >= belief.CONFIDENT_AT
    assert belief.confidence(b, last + belief.UNTESTED_S) == c0, "a week is not long"
    far = belief.confidence(b, last + belief.UNTESTED_S + 3 * belief.HALF_LIFE_S)
    assert 0.5 < far < c0
    farther = belief.confidence(b, last + belief.UNTESTED_S + 12 * belief.HALF_LIFE_S)
    assert 0.5 < farther < far
    #: a belief that leaned the other way drifts UP toward the middle
    doubt = dict(b, confirmations=0.0, misses=4.0)
    assert belief.confidence(doubt, last) < belief.confidence(
        doubt, last + belief.UNTESTED_S + 3 * belief.HALF_LIFE_S) < 0.5
    #: and a pass a year on, its situation absent, still holds it
    window(state, last + 365 * DAY, band="morning")
    assert KEY in state["beliefs"]


# -------------------------------------------------------------- what it does


def test_a_broken_confident_belief_raises_its_event_once(store):
    """Through the real pass (`tick`) over a real store: a confident belief
    whose situation arises without its outcome is one `belief.broken` row,
    and the next miss before a confirmation raises none."""
    start = T
    band = belief.bucket_of(start - belief.WINDOW_S)
    beliefs: dict = {}
    #: eight confirmations, so it is still confident after its first miss:
    #: the second miss must raise nothing because it is already broken.
    for d in range(8):
        window(beliefs, start - 10 * DAY + d * DAY, band=band, outcomes={belief.TALK})
        window(beliefs, start - 10 * DAY + d * DAY + 8 * HOUR,
               band=belief.bucket_of(start + 8 * HOUR - belief.WINDOW_S))
    key = belief.belief_key({"band": band}, belief.TALK)
    assert belief.confidence(beliefs["beliefs"][key], start) >= belief.CONFIDENT_AT
    write_state(store, belief.STATE, {"beliefs": beliefs["beliefs"]}, writer="test")

    def broken():
        rows = store.query("ledger", where={"source": belief.LEDGER_SOURCE}, limit=500)
        return [r["json"] for r in rows if r["json"].get("event") == belief.BROKEN_EVENT]

    for d in range(2):
        belief.tick(store, start + d * DAY)
        belief.tick(store, start + d * DAY + 8 * HOUR)
    got = broken()
    assert len(got) == 1, got
    assert got[0]["belief"] == key and got[0]["confidence"] >= belief.CONFIDENT_AT
    assert got[0]["words"] == belief.sentence(beliefs["beliefs"][key])
    b = read_state(store, belief.STATE)["beliefs"][key]
    assert b["misses"] == 2.0 and b["broken"] is True


def test_a_loose_belief_missed_raises_nothing():
    state: dict = {}
    events = evening(state, T, talk=True) + evening(state, T + DAY, talk=False)
    assert belief.BROKEN_EVENT not in [e["event"] for e in events]


def test_the_subconscious_reads_a_broken_belief_as_a_departure():
    row = {"id": 7, "source": belief.LEDGER_SOURCE, "ts": iso(T),
           "json": {"event": belief.BROKEN_EVENT, "words": "in the evening, we talk"}}
    ev = subconscious.classify_ledger(row, now=T)
    assert ev is not None and ev.kind == subconscious.EV_DEVIATION
    assert "in the evening, we talk" in ev.text
    assert subconscious.classify_ledger(
        dict(row, json={"event": belief.HELD_EVENT, "words": "x"}), now=T) is None


def test_a_thought_with_no_situation_and_outcome_is_not_a_belief():
    assert belief.as_belief({"text": "He likes quiet mornings"}) is None
    assert belief.as_belief({"situation": {"band": "evening"}, "outcome": "he likes jazz"}) is None
    assert belief.as_belief({"situation": {"band": "teatime"}, "outcome": belief.TALK}) is None
    assert belief.as_belief({"situation": {}, "outcome": belief.TALK}) is None
    assert belief.as_belief({"situation": {"band": "evening", "room": "maybe"},
                             "outcome": belief.TALK}) is None
    state: dict = {}
    window(state, T, outcomes={"he seems tired"})
    assert not state.get("beliefs")
    assert belief.as_belief({"situation": {"band": "evening"}, "outcome": belief.TALK})


# -------------------------------------------------------- shown, as a thought


def _at_band(band: str) -> float:
    """The first hour from T whose band is `band` (derived, not named)."""
    for h in range(48):
        if belief.bucket_of(T + h * HOUR) == band:
            return T + h * HOUR + 600
    raise AssertionError(band)


def _rows(now: float, people: int) -> dict:
    state: dict = {}
    for d in range(4):
        evening(state, now - (d + 1) * DAY, talk=True, room=belief.HERE)
    return {belief.STATE: state,
            "room_now": {"ts": iso(now - 5), "camera_ok": True, "people": people}}


def test_it_is_shown_only_while_its_situation_is_present():
    now = _at_band("evening")
    lines = self_block.compose(_rows(now, 1), now=now)
    mine = [x for x in lines if belief.sentence(
        {"situation": {"band": "evening", "room": belief.HERE}, "outcome": belief.TALK}) in x]
    assert len(mine) == 1
    assert "not something I know" in mine[0]
    assert "never" in mine[0] and "fact" in mine[0]
    #: the room empty, or another band: its situation is not here, no line
    assert not [x for x in self_block.compose(_rows(now, 0), now=now) if "someone's here" in x]
    morning = _at_band("morning")
    rows = _rows(now, 1)
    rows["room_now"]["ts"] = iso(morning - 5)
    assert not [x for x in self_block.compose(rows, now=morning) if "evening" in x]


def test_the_console_line_carries_situation_outcome_counts_and_last_test():
    state: dict = {}
    for d, talk in enumerate((True, True, False)):
        evening(state, T + d * DAY, talk=talk)
    b = held(state)
    line = belief.console_line(b, KEY)
    assert "WHEN " + belief.situation_clause(b["situation"]) + " THEN" in line
    assert belief.PHRASE[belief.TALK] in line
    assert "confirmed 2" in line and "missed 1" in line
    assert "last tested " + iso(b["last_test"])[:16].replace("T", " ") in line
