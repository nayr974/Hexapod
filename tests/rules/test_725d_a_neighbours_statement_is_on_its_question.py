"""Brief 725d: the 725c backlog re-run's rows, ruled by planning.

Each case is one row of the re-run (turn | row | his words | the
judgement's statement), through the production entry point
(`AnswerJudge.judge`), the model scripted to pick the row with that
statement, as 725c's file does (its doubles are reused):

* (a) RELEVANCE: a statement closes a neighbour only when it shares a
  content word (stemmed) with that row's own question (43307).
* (b) the stemmer reads his own inflections, quoted or not (36212).
* (c) a command is a bare verb opening the sentence with nothing before it
  but a word calling the robot (38205).
* (d) a statement whose content words are all in the question's own text
  (its "About X:" head aside) only touches it (44924).

And the backlog's dry run keeps each failed call as {turn, error}.
RED FIRST: each case below fails on the tree before 725d; 725c's must-close
and must-not-close cases are held by 725c's own file.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from mind import curiosity

from .test_725_a_question_he_has_answered_is_closed import _question, _row, _turn
from .test_725c_a_neighbour_closes_only_on_a_statement import (
    Gateway,
    _his,
    _judge,
    _refused,
    picks,
)


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    return Store.open(tmp_path / "hexapod.db")


# ---- (a) relevance: the statement is on THAT row's question -------------------

#: turn 43307
MODELS_WORDS = ("There's actually two models, and one is even further right. They're both "
                "from the original series, but one is from the m…")
MODELS_STATEMENT = "There's actually two models, and one is even further right."
AUDI_Q = "About Audi TT: Which specific model or year of the Audi TT is in the video?"
GOOD_ROBOT_Q = ("When he says \"good robot\" three times in a row, does he mean it as the "
                "opposite of energy robot, or as the same compliment in a softer voice…")
NAMES_Q = ("Ryan admitted that some names on the robot's rewrite list were 'my own "
           "inventions' rather than transcription errors. Which specific names on…")


def test_a_a_statement_closes_only_the_neighbour_whose_question_it_is_on(store):
    """RED before 725d: one statement closed all three rows."""
    audi = _question(store, AUDI_Q)
    good = _question(store, GOOD_ROBOT_Q)
    names = _question(store, NAMES_Q)
    said = {"Audi TT": MODELS_STATEMENT, "good robot": MODELS_STATEMENT,
            "rewrite list": MODELS_STATEMENT}
    row = _his(store, Gateway(picks(said)), MODELS_WORDS)
    assert _row(store, audi)["status"] == "resolved"
    assert curiosity.is_open(_row(store, good)) and curiosity.is_open(_row(store, names))
    assert _refused(row) == {good: "shares no word with its question",
                             names: "shares no word with its question"}


def test_a_a_yes_or_no_needs_the_shared_word_too():
    from brain.mind_loop.curiosity_answers import answers_it

    # his "no" with nothing of the question's in the statement is on no question
    assert answers_it("Did he finish the session?", "No, not yet.", "Nope, not yet.") \
        == "shares no word with its question"
    assert answers_it("Did he finish the session?", "The session is not finished yet.",
                      "Nope, the session's not finished yet.") == ""


# ---- (b) his own inflections ---------------------------------------------------

#: turn 36212
JOB_Q = "About job role: Does 'programming' refer to computer coding or planning?"
JOB_WORDS = "actual work like programming my job. A job."
JOB_STATEMENT = "he said 'programming my job'"


def test_b_his_quoted_words_are_his_words(store):
    """RED before 725d: refused, "not drawn from his words alone: 'programm,
    job'" -- the quote marks were read as letters of the words."""
    key = _question(store, JOB_Q)
    row = _his(store, Gateway(picks({"job role": JOB_STATEMENT})), JOB_WORDS)
    assert not row.get("refused"), row.get("refused")
    assert _row(store, key)["status"] == "resolved" and _row(store, key)["answer"] == JOB_WORDS


# ---- (c) a command is a bare verb opening the sentence ------------------------

#: turn 38205
ALLISON_Q = "About Allison/Ellison: Which game or activity did Ryan prefer with Allison?"
ALLISON_WORDS = "And play some play the spire with Allison."
ALLISON_STATEMENT = "play some play the spire with Allison"


def test_c_a_verb_after_and_is_not_a_command(store):
    """RED before 725d: refused as a command (the "And" was dropped as
    filler and "play" read as the bare verb opening it)."""
    key = _question(store, ALLISON_Q)
    row = _his(store, Gateway(picks({"Allison/Ellison": ALLISON_STATEMENT})), ALLISON_WORDS)
    assert not row.get("refused"), row.get("refused")
    assert _row(store, key)["status"] == "resolved"


def test_c_the_reading_of_a_command():
    """Decided: a word before the verb -- a conjunction ("and", "but",
    "so") or a filler ("um", "like", "okay") -- makes it no command, as
    speech carried on; only a word calling the robot may come first."""
    from brain.mind_loop.curiosity_answers import turn_asks

    assert turn_asks("Eat yourself robot.") == "command"
    assert turn_asks("Robot, eat yourself.") == "command"
    assert turn_asks("Hey Reachy, stop.") == "command"
    assert turn_asks(ALLISON_WORDS) == ""
    assert turn_asks("But play the spire with her.") == ""
    assert turn_asks("Um, play the spire.") == ""
    assert turn_asks("So go figure.") == ""


# ---- (d) a statement all in the question's own words only touches it ------------

#: turn 44924
GRUMPY_Q = ("Is \"Grumpy Allison is not worth knowing\" about a person or about a garbled name "
            "he heard me say — the same way \"Regina\" and \"Rijit\" are his…")
GRUMPY_WORDS = "Grumpy Allison is not worth knowing."
GRUMPY_STATEMENT = "he says Grumpy Allison is not worth knowing"


def test_d_his_words_that_repeat_the_question_leave_it_open(store):
    """RED before 725d: the "not" in his words (and the question's) passed
    as his yes or no, and the row closed."""
    key = _question(store, GRUMPY_Q)
    row = _his(store, Gateway(picks({"Grumpy Allison": GRUMPY_STATEMENT})), GRUMPY_WORDS)
    assert curiosity.is_open(_row(store, key))
    assert _refused(row) == {key: "only touches its topic"}


# ---- the backlog keeps each error -------------------------------------------------

class Failing(Gateway):
    async def complete_json(self, req: Any) -> dict[str, Any]:
        raise RuntimeError("upstream said 503 for api_key=sk-test-0000 Bearer abc.def")


def test_the_backlog_dry_run_keeps_each_error_without_secrets(store):
    """RED before 725d: the dry run counted its errors and kept no cause."""
    _question(store, "What are you making?")
    turn = _turn(store, "user", "I'm making soup.", run_id="r-1", source="voice")
    _turn(store, "assistant", "Nice.", run_id="r-1")
    report = asyncio.run(_judge(store, Failing(lambda _r: {})).backlog())
    assert report["errors"] == 1
    assert report["error_rows"] == [{"turn": turn, "error": (
        "RuntimeError: upstream said 503 for api_key=[redacted] Bearer [redacted]")}]


@pytest.mark.parametrize("text", ["token: abc123", "authorization=xyz"])
def test_the_error_scrub(text):
    from brain.mind_loop.curiosity_answers import scrub

    assert scrub(text).endswith("[redacted]") and "abc123" not in scrub(text)
