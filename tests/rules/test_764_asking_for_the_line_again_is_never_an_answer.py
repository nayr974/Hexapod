"""764 (3): a turn of his that asks for the line again, or says he did not
hear it, is never an answer in 725's judgement.

12-02 ~18:02Z: "Had your volume down. I didn't hear you if you asked it what
orange is. What did you say?" closed the oranges question
(curiosity.preoccupation-po-1a2332b7b8a). The judgement here is careless on
purpose (it answers every question shown): the rule is in code. Seen RED on
the w750 tree before the fix (the question closed).
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import curiosity
from tests.rules.test_725_a_question_he_has_answered_is_closed import (
    Gateway,
    _his,
    _judge,
    _question,
    _row,
    _turn,
    answers_all,
)

ORANGE = "What is an orange to you?"
HIS = ("Had your volume down. I didn't hear you if you asked it what orange is. "
       "What did you say?")


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.mark.parametrize("heard", [
    HIS,
    "Sorry, I didn't catch that.",
    "Say that again?",
])
def test_asking_for_the_line_again_closes_nothing(store, heard):
    key = _question(store, ORANGE, key="curiosity.preoccupation-po-1a2332b7b8a")
    _turn(store, "assistant", f"Quick one: {ORANGE}", run_id="r0")
    gw = Gateway(answers_all)
    row = _his(store, _judge(store, gw), heard, "I asked what an orange is to you.", "r1")
    assert curiosity.is_open(_row(store, key)), row
    assert row["answered"] == [] and row.get("reading") == "asks_again", row


def test_an_answer_after_it_still_closes(store):
    key = _question(store, ORANGE, key="curiosity.preoccupation-po-1a2332b7b8a")
    _turn(store, "assistant", f"Quick one: {ORANGE}", run_id="r0")
    _his(store, _judge(store, Gateway(answers_all)), "An orange is a sweet citrus fruit.",
         "Fair.", "r1")
    assert not curiosity.is_open(_row(store, key))
