"""TASK 131 B1: the scene and opening rows, round-tripped against the WRITER.

Every key set is asserted against the real builder, never a hand-written dict —
the fault that cost task 112 eleven invented spellings, where a reader's fixture
and its mutant shared the reader's own invention and every test was green.

And the row-keys test is what keeps a TEXT FIELD out of `social` (design 3.9):
these rows carry kinds, times and keys, never words.
"""

from __future__ import annotations

import pytest
from brain.context import recall
from brain.social import rows, scene

TS = "2026-10-02T06:00:00.000Z"


def _person(**kw):
    base = {"who": "id:Ryan", "identity": rows.IDENTITY_NAMED, "since_s": 12.5,
            "bearing_deg": -5.88, "attentive": True, "attentive_since_s": 6.0,
            "absence_before_s": 40.0}
    return scene.scene_person(**{**base, **kw})


def _conversation(**kw):
    base = {"runs_in_flight": 0, "speaking": False, "onset_busy": False,
            "since_last_turn_end_s": 30.0, "muted": False}
    return scene.conversation_block(**{**base, **kw})


# --------------------------------------------------------- the round trips


def test_every_key_set_is_the_writers_own_output():
    assert set(_person()) == rows.SCENE_PERSON_KEYS
    assert set(_conversation()) == rows.SCENE_CONVERSATION_KEYS
    assert set(scene.scene_row(people=[], conversation=_conversation(), ts=TS)) \
        == rows.SCENE_KEYS
    assert set(scene.opening_row(kind=rows.OPENING_ARRIVAL, strength=0.5,
                                 detector="wake_plus_absence", window_s=1.0,
                                 who=None, ts=TS)) == rows.OPENING_KEYS


def test_no_social_row_carries_a_text_field():
    """**DESIGN 3.9, asserted on the writers.** `social` rows carry kinds,
    strengths, times and roster keys. The only string that is anyone's own
    content would be a transcript or a name, and the only name-shaped value is
    `who`, which is the roster key `room_now` already publishes.
    """
    forbidden = {"text", "transcript", "words", "utterance", "said", "reply",
                 "partial", "input", "prompt", "name", "label"}
    for row in (_person(), _conversation(),
                scene.scene_row(people=[_person()], conversation=_conversation(), ts=TS),
                scene.opening_row(kind=rows.OPENING_ATTENTIVE, strength=1.0,
                                  detector="attentive_hold", window_s=5.0,
                                  who="id:Ryan", ts=TS)):
        assert not (set(row) & forbidden), set(row) & forbidden


def test_social_is_absent_from_recalls_ledger_sources():
    """The brief's own check: `social` rows are the robot's inner accounting and
    must not become recallable by arriving in a source the recall block reads.
    Asserted so adding `social` there is a deliberate act with a red test."""
    assert rows.SOURCE not in recall.LEDGER_SOURCES
    assert recall.LEDGER_SOURCES == ("perception", "integration", "scheduler", "memory")


# ------------------------------------------------- the closed vocabularies


def test_an_identity_class_outside_the_closed_tuple_is_refused():
    """A slug exists as a constant or not at all: a literal at a call site is
    how two spellings of one class reach a census."""
    with pytest.raises(ValueError, match="identity"):
        _person(identity="friend")


def test_an_opening_kind_outside_the_closed_tuple_is_refused():
    with pytest.raises(ValueError, match="kind"):
        scene.opening_row(kind="departure", strength=0.5, detector="d",
                          window_s=1.0, who=None, ts=TS)
    #: and departure is named, because the brief excludes it from B1 on purpose
    assert "departure" not in rows.OPENING_KINDS


# ------------------------------------------------------ absence is not zero


def test_an_unknown_absence_reads_null_and_never_zero():
    """The brief's rule for the wake row's `away_s`, applied to the scene: an
    anonymous person away longer than the ledger remembers reads `unknown`,
    never 0. A 0 is a reading and an absence is not."""
    assert _person(absence_before_s=None)["absence_before_s"] is None
    assert _person(absence_before_s=0.0)["absence_before_s"] == 0.0


def test_an_unreadable_mute_reads_null_and_never_false():
    """`muted_from_row` can answer `None` — the mute row's json is a bare scalar
    and an unreadable row is not "unmuted" (task 112 B.5, where `.get("muted")`
    read a muted mic as open for eight hours)."""
    assert _conversation(muted=None)["muted"] is None
    assert _conversation(muted=True)["muted"] is True


# ------------------------------------------------- the readings stay on the row


def test_the_conversation_carries_the_READINGS_beside_the_verdict():
    """`ended` is a conjunction of four. A row with only the verdict makes a
    reader re-derive it from four sources, one of them another process — so the
    quantities stay on the row. The "a row that reports a mode is not evidence
    the mode took effect" rule, used forwards."""
    c = _conversation(runs_in_flight=2, speaking=True, onset_busy=True,
                      since_last_turn_end_s=3.0)
    assert c["ended"] is False
    assert (c["runs_in_flight"], c["speaking"], c["onset_busy"],
            c["since_last_turn_end_s"]) == (2, True, True, 3.0)


@pytest.mark.parametrize("kw,state", [
    ({"speaking": True}, rows.CONVERSATION_SPEAKING),
    ({"runs_in_flight": 1}, rows.CONVERSATION_TO_ROBOT),
    ({"onset_busy": True}, rows.CONVERSATION_TO_ROBOT),
    ({}, rows.CONVERSATION_IDLE),
])
def test_the_conversation_state_is_one_of_the_closed_set(kw, state):
    c = _conversation(**kw)
    assert c["state"] == state
    assert c["state"] in rows.CONVERSATION_STATES


# ------------------------------------------------------- 132's empty slots


def test_activity_and_interruptible_are_PRESENT_and_unknown_until_132():
    """Absent would be worse than unknown: a field that appears later is a
    parser surprise, and a reader cannot tell "not computed" from "not
    carried" — the `kind` lesson from task 35 Part H."""
    r = scene.scene_row(people=[], conversation=_conversation(), ts=TS)
    assert r["activity"] == "unknown" and r["interruptible"] == "unknown"


def test_the_empty_store_renders_an_empty_scene_not_an_absent_one():
    """The brief's rule. An empty room is a scene with no people, which is a
    different fact from no scene at all, and the renderer must say which."""
    r = scene.scene_row(people=[], conversation=_conversation(), ts=TS)
    assert r["people"] == []
    assert set(r) == rows.SCENE_KEYS
