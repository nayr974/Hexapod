"""BRIEF 723 (planning's two additions): a lull topic turns without
announcing it, and writes its decision.

Live 2026-12-01: "On another subject." opened three of the lull topic turns
Ryan heard (turns 47104, 47769, 47892) and "Changing the subject" three more
(45932, 46237, 47102): `l4.TOPIC_TURN_FRAME` offered both as examples and the
model copied them word for word, as 697 B found of every example. And the
lull topic turn of 47892 (act ledger 8031611) left no row with the gate's
decision on it: the occasion row names only its FIRST act (`chosen`), and
that occasion's first act was the mull.

Each test was seen RED on 158f70740.
"""

from __future__ import annotations

import pytest
from brain.social import l4, rows
from brain.social import moment as moment_mod
from brain.store import Store

from mind import engagement
from tests.rules import test_social_initiate as si

WHO = "speaker_1"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-723b.db") as handle:
        yield handle


# ------------------------------------------------------------- (1) the frame


def test_the_topic_turn_frame_offers_no_opener_to_copy():
    frame = l4.TOPIC_TURN_FRAME.lower()
    for phrase in ("on another subject", "changing the subject"):
        assert phrase not in frame, phrase
    assert "“" not in l4.TOPIC_TURN_FRAME and '"' not in l4.TOPIC_TURN_FRAME
    #: it says how: as a person turns to a new thing, without announcing it
    assert "without announcing" in frame
    said = l4.words_frame(subject="water the plants", origin="intention", topic_turn=True)
    assert "on another subject" not in said.lower()


# ------------------------------------------------------- (2) the decision row


def _lull(store):
    now = [1000.0]
    moment, _gate, task = si.build(store, now=now, answerer=si._Answerer())
    si.an_agenda_intention(store)
    si.scene_row(store, speaking=False)
    si.an_opening(store, kind=rows.OPENING_PAUSE_AFTER_SPEECH)
    st = engagement.fresh()
    st["current"] = WHO
    st["people"] = {WHO: {"level": 0.9, "at": moment._wall(), "trace": 0.0,
                          "momentum": 0.0, "last_kind": "rise"}}
    moment.engagement = st
    return task.tick() or {}


def _rows(store, event):
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE})
            if (r.get("json") or {}).get("event") == event]


def test_a_lull_topic_turn_writes_the_gates_decision_row(store):
    """MUTATION: drop the append at the topic turn -> no row."""
    out = _lull(store)
    turned = [d for d in out.get("decisions") or () if d.get(moment_mod.TOPIC_TURN_KEY)]
    assert turned, out
    got = _rows(store, rows.TOPIC_TURN_DECISION)
    assert len(got) == len(turned)
    row = got[0]
    assert row["agenda_id"] == turned[0]["agenda_id"] and row["act"] is True
    #: the whole price: value, want, floor and its terms, the affect, the worth
    for key in ("value", "want", "floor", "pressures", "affect", "welcome", "worth",
                "rung", "occasion", "origin"):
        assert key in row, key
    assert row["margin"] == pytest.approx(row["want"] - row["floor"], abs=1e-3)


def test_a_pause_that_turns_no_topic_writes_none(store):
    now = [1000.0]
    _moment, _gate, task = si.build(store, now=now, answerer=si._Answerer())
    si.an_agenda_intention(store)
    si.scene_row(store, speaking=False)
    si.an_opening(store, kind=rows.OPENING_PAUSE_AFTER_SPEECH)
    task.tick()
    assert _rows(store, rows.TOPIC_TURN_DECISION) == []
