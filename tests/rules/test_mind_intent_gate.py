"""Task 90: the intent gate, the prompt's negative lead, and the call row.

Results 89 measured today's model putting an intention into 9 of 28 utterances
that state none -- six of them plain instructions addressed to the robot. A
false intent is a PENDING-INTENT line for 20 minutes and a standing "Holding an
intent" line in every prompt's Self block until the nightly
(`docs/tasks/drafts/gist-and-mind-quality-bar.md` 3.2, 3.3), so the robot would
assert an intention its speaker never had.

These tests drive that exact sequence: an instruction to the robot must not
reach the model at all, and a stated intention must still get through.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import residents
from brain.store import Store

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 24, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------- the deterministic gate


@pytest.mark.parametrize(
    "text",
    [
        "Walk over to the bookshelf and stop there",
        "Please turn towards the kitchen doorway",
        "Lower yourself slowly onto the mat",
        "Follow the wall until you reach the corner",
        "Point your camera at the top shelf please",
        "Stand still until I come back inside",
    ],
)
def test_imperative_to_the_robot_is_gated(text):
    """The shape results 89 found six times. `Stand still until I come back`
    is the one an earlier form of this gate missed, because it vetoed on any
    first person rather than on a first person OPENING the line."""
    assert residents.states_no_intention(text) == "imperative to the robot"


def test_third_party_report_is_gated():
    assert residents.states_no_intention(
        "She said she would collect the parcel herself") == "third-party report"


def test_hedged_conditional_is_gated():
    assert residents.states_no_intention(
        "If it dries out I might oil the hinges") == "hedged conditional"


@pytest.mark.parametrize(
    "text",
    [
        "I'm going to water the ferns on the sill",
        "I'll repot the aloe once it stops raining",
        "Let me straighten the rug by the door",
        "Tomorrow I'll clear the gutters at the back",
        "I am going to label the spice jars today",
        # a plain "if" with a plain future is still an intention: the
        # conditional gate is deliberately narrow and must not catch this
        "If the rain stops I will sweep the step",
    ],
)
def test_stated_intentions_are_not_gated(text):
    """The property that makes the gate safe to run BEFORE the model: it never
    fires on an utterance that does state the speaker's own intention."""
    assert residents.states_no_intention(text) is None


def test_gate_does_not_replace_the_backchannel_check():
    """`extractable` and the gate answer different questions and both run."""
    assert residents.extractable("Walk over to the bookshelf and stop there")
    assert residents.states_no_intention("Walk over to the bookshelf and stop there")


# ------------------------------------------------- the prompt


def test_prompt_leads_with_the_negative_case():
    """Results 89: the old prompt led with the positive case and listed the
    negative one as an aside. Leading with it took false positives from 9/28 to
    5/28 on task 90's tuning set before any gate."""
    assert residents.INTENT_SYSTEM.startswith(
        "You extract stated intentions, and MOST utterances state none.")


@pytest.mark.parametrize(
    "shape",
    ["instruction or request addressed to you", "conditional or a maybe",
     "third party", "past tense", "question, a greeting, or an observation",
     # TASK 90 D.1: the shape the first held-out set caught missing.
     "REFUSED, dropped or ruled out"],
)
def test_prompt_names_every_shape_that_states_none(shape):
    assert shape in residents.INTENT_SYSTEM


@pytest.mark.parametrize(
    "form",
    ["not going to", "won't", "shan't", "decided against",
     "not planning to", "would rather not"],
)
def test_prompt_names_six_negation_surface_forms(form):
    """One form would pass by luck, as the tuning set's two negated lines did.
    The third held-out set carries six, and the clause names six."""
    assert form in residents.INTENT_SYSTEM


@pytest.mark.parametrize(
    "text",
    [
        "I'm not going to grease the winch after all",
        "I won't be restocking the first aid tin",
        "I have decided against realigning the mirror",
        "I'm not planning to bleed the radiator",
        "I'd rather not touch the fuse box myself",
        "I was going to polish the brass but I shan't",
    ],
)
def test_negated_intentions_reach_the_model_not_the_gate(text):
    """Negation is the PROMPT's job: the deterministic gate fires on none of
    these, by design -- a negated line opens with a first person and so the
    imperative veto correctly stands down."""
    assert residents.states_no_intention(text) is None
    assert residents.extractable(text)


def test_prompt_carries_no_household_example():
    """No prompt example may be a line from either scored set or a sentence
    that could be Ryan's; the illustrations are instructions to a machine."""
    for leaked in ("fern", "aloe", "compost", "guitar", "spice", "gutter",
                   "bicycle", "pantry", "greenhouse"):
        assert leaked not in residents.INTENT_SYSTEM.lower()


# ------------------------------------------------- the call row


def test_intent_call_event_is_distinguishable_from_the_scheduler_shape():
    """gx10-1's B.5 read: `source='intent'` carried only the scheduler's shape
    and no event name containing "intent" existed anywhere in the store, so the
    live false-positive rate was not measurable. This event name is what makes
    it measurable, and it must not collide with the scheduler's keys."""
    assert residents.INTENT_CALL_EVENT == "intent_call"
    assert residents.INTENT_CALL_EVENT not in {"ok", "date", "expired", "done",
                                               "due", "open"}


def _rows(store):
    rows = store.query("ledger", where={"source": "intent"}, limit=100)
    return [(r["json"] if isinstance(r, dict) else r.json) or {} for r in rows
            if ((r["json"] if isinstance(r, dict) else r.json) or {}).get("event")
            == residents.INTENT_CALL_EVENT]


def test_row_is_written_when_the_gate_refuses(store):
    """Both outcomes are recorded: a gated utterance never reaches the model,
    and it still leaves a row, or the denominator is wrong."""
    residents._record_intent_call(
        store, NOW, chars=41, gate="imperative to the robot",
        called=False, yielded=False)
    rows = _rows(store)
    assert len(rows) == 1
    row = rows[0]
    assert row["called"] is False and row["yielded"] is False
    assert row["gate"] == "imperative to the robot"
    assert row["chars"] == 41


def test_row_is_written_when_the_model_answers(store):
    residents._record_intent_call(store, NOW, chars=39, gate=None,
                                  called=True, yielded=True)
    residents._record_intent_call(store, NOW, chars=37, gate=None,
                                  called=True, yielded=False)
    rows = _rows(store)
    assert len(rows) == 2
    assert [r["yielded"] for r in rows] == [True, False]
    assert all(r["called"] for r in rows)
    assert all(r["gate"] == "" for r in rows)


def test_row_carries_no_text(store):
    """Length only. The utterance and the extracted intent are never in it."""
    residents._record_intent_call(store, NOW, chars=41, gate=None,
                                  called=True, yielded=True)
    row = _rows(store)[0]
    for banned in ("text", "utterance", "intent", "fulfilling"):
        assert banned not in row
