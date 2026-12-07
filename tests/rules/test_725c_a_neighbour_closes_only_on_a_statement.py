"""Brief 725c: a row not asked aloud closes only on a statement that answers it.

725's NEAREST rows (open rows near his words in meaning, `NEAR_BAR`, at most
`NEAR_FEW`) made false closes in the backlog's dry run: his question, his
command and words that only touched a topic closed rows the line before had
not asked. Each case below is one of them (turn | row | his words, verbatim),
through the production entry point (`AnswerJudge.judge`, what the reply
terminal's hook runs), the model scripted to pick the row as the live model
did. The embedder is faked as in 725's file: a text's SUBJECT comes from a
small table, and texts on no subject in it are all one subject, so every row
here is near his words unless a test gives it a subject.

RED FIRST: on the tree before 725c every must-not-close case closes its row
(and the pure tests fail on import); the must-close cases are green on both.
"""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

import pytest
from brain.store import Store

from mind import curiosity

from .test_725_a_question_he_has_answered_is_closed import _question, _row, _turn

SESSION = "reachy"

#: subject -> the words that put a text on it; every other text is one subject.
SUBJECTS = {
    "ingredients": ("ingredient", "curry"),
    "restaurant": ("restaurant", "place"),
}


def _vector(text: str) -> list[float]:
    low = str(text).lower()
    hits = [i for i, words in enumerate(SUBJECTS.values()) if any(w in low for w in words)]
    vec = [0.0] * 384
    for i in hits:
        vec[i] = 1.0
    if not hits:
        vec[383] = 1.0
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec]


class Gateway:
    """Tier B and the embedder, faked; `answer(req)` is the judgement."""

    def __init__(self, answer) -> None:
        self.answer = answer
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return self.answer(req)

    async def embed(self, texts, **_kw) -> list[list[float]]:
        return [_vector(t) for t in texts]


def _numbered(req: Any) -> list[tuple[int, str, bool]]:
    out, questions = [], True
    for line in str(req.messages[-1]["content"]).splitlines():
        if line.startswith("The robot's own conclusions"):
            questions = False
        head, _, rest = line.partition(". ")
        if head.isdigit():
            out.append((int(head), rest, questions))
    return out


def picks(said: dict[str, str | None]):
    """The live model, scripted: it picks every row shown whose text holds a
    key of `said` (a question as answered, a conclusion as settled) and gives
    that key's statement (None: no statement, as the live model's reply had
    none)."""
    def answer(req):
        out = {"answered": [], "settled": [], "statements": []}
        for n, text, question in _numbered(req):
            for needle, statement in said.items():
                if needle in text:
                    out["answered" if question else "settled"].append(n)
                    if statement is not None:
                        out["statements"].append({"number": n, "statement": statement})
                    break
        return out
    return answer


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _judge(store, gw):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    return AnswerJudge(store, gw, hold=lambda: None, now=time.time, session_id=SESSION)


def _his(store, gw, heard: str, said: str = "Mm.", run_id: str = "r-his") -> dict:
    from brain.mind_loop.curiosity_answers import Exchange

    turn_id = _turn(store, "user", heard, run_id=run_id, source="voice")
    _turn(store, "assistant", said, run_id=run_id)
    return asyncio.run(_judge(store, gw).judge(
        Exchange(heard=heard, said=said, who="Ryan", run_id=run_id, session_id=SESSION,
                 turn_id=turn_id), pass_name="exchange"))


def _refused(row: dict) -> dict[str, str]:
    return {r["key"]: r["why"] for r in row.get("refused") or ()}


# ---- (i) his question, request or command answers no neighbour ---------------

ASKS_BACK = (
    # turn 32717
    ("What are you making?", "Doing what?", "Doing what?"),
    # turn 36284
    ("he asks if I am a delicious dish", "Hungry?", "He is hungry."),
    # turn 45893
    ("About the standing up: Did 'Two on Sunday?' answer whether the standing up "
     "signalled the end of the session?", "Two on Sunday?", "Two on Sunday."),
)


@pytest.mark.parametrize(("question", "heard", "statement"), ASKS_BACK,
                         ids=["32717", "36284", "45893"])
def test_i_his_question_closes_no_neighbour(store, question, heard, statement):
    """RED before 725c: the model picked the row and it closed."""
    key = _question(store, question)
    row = _his(store, Gateway(picks({question[:20]: statement})), heard)
    assert curiosity.is_open(_row(store, key)), _row(store, key)
    assert row["shown"] == [key] and row["voiced"] == []
    assert _refused(row) == {key: "his words are a question"}


#: turn 37144: the reverie row "Eat yourself robot." settled.
REVERIE = ("The phrase 'Come here, robot' transforms the silence of the late night from a "
           "void into an invitation, suggesting that the room's emptiness is not an absence "
           "of connection but a space waiting to be filled by his presence.")


def test_i_his_command_settles_no_reverie(store):
    """RED before 725c: "Eat yourself robot." settled the reverie."""
    key = _question(store, REVERIE, kind="reverie", key="curiosity.reverie-37144")
    row = _his(store, Gateway(picks({"Come here, robot": "Robot, eat yourself."})),
               "Eat yourself robot.")
    assert curiosity.is_open(_row(store, key)), _row(store, key)
    assert row["settled"] == [] and _refused(row) == {key: "his words are a command"}


def test_i_the_reading_of_his_turn():
    from brain.mind_loop.curiosity_answers import turn_asks

    assert turn_asks("Doing what?") == "question"
    assert turn_asks("Hungry?") == "question"
    assert turn_asks("Two on Sunday?") == "question"
    assert turn_asks("Eat yourself robot.") == "command"
    assert turn_asks("Can you turn the music down?") == "request"
    assert turn_asks("Tell me all the things you're curious about.") == "request"
    # a turn that states something is not (i)'s, whatever else it asks
    assert turn_asks(BUG_WORDS) == ""
    assert turn_asks("It's a mouse charger. Why?") == ""
    assert turn_asks("What I made was a curry.") == ""
    assert turn_asks(HEADPHONE_WORDS) == "" and turn_asks(THAI_WORDS) == ""


# ---- (ii) one statement, drawn from his words, that answers what it asks -----

#: turn 43104
BUG_Q = "About technical issues: Which specific bug causes Reachy to speak when no one is present?"
BUG_WORDS = ("Reachy is broken. Reachy's not supposed to be talking when no one's in front "
             "of Reachy. But Reachy has a bug right now.")


def test_ii_a_pick_with_no_statement_is_refused(store):
    """43104 as the live model answered it: the number alone. RED before 725c."""
    key = _question(store, BUG_Q)
    row = _his(store, Gateway(picks({"Which specific bug": None})), BUG_WORDS)
    assert curiosity.is_open(_row(store, key))
    assert _refused(row) == {key: "no statement"}


@pytest.mark.parametrize("statement", ["", "   ", "Reachy has a bug right now."],
                         ids=["empty", "blank", "topic-only"])
def test_ii_an_empty_or_topic_only_statement_is_refused(store, statement):
    """A "which" names one: "Reachy has a bug right now" says only that there
    is one. RED before 725c."""
    key = _question(store, BUG_Q)
    row = _his(store, Gateway(picks({"Which specific bug": statement})), BUG_WORDS)
    assert curiosity.is_open(_row(store, key))
    assert _refused(row)[key] in {"no statement", "only touches its topic"}


#: turn 40881
HEADPHONES_Q = ("About Headphones (wired vs wireless): He stated the headphones live under the "
                "desk on a hook, but I later corrected this as a fact error, and the hook…")
HEADPHONE_WORDS = ("Um I've got two pairs. One is always there and one is wireless and "
                   "sometimes it wanders.")
#: turn 45005
THAI_Q = "About Thai Food: What were the ingredients of the 'Tie food' meal?"
THAI_WORDS = ("mashed into a curry with spices and then there's like an Asian style one "
              "that's usually like deep fried with lots of fish")

MUST_CLOSE = (
    (HEADPHONES_Q, HEADPHONE_WORDS,
     "He has two pairs: one is always there, and one is wireless and wanders."),
    (THAI_Q, THAI_WORDS,
     #: 725d (a): the statement names its subject in the question's words
     "The Thai food was mashed into a curry with spices, and an Asian style one deep "
     "fried with fish."),
)


@pytest.mark.parametrize(("question", "heard", "statement"), MUST_CLOSE,
                         ids=["40881", "45005"])
def test_ii_an_answer_in_passing_still_closes_with_his_words(store, question, heard,
                                                             statement):
    """Green before and after 725c: a statement that answers it closes it, and
    the answer kept is his words, not the statement."""
    key = _question(store, question)
    row = _his(store, Gateway(picks({question[:30]: statement})), heard)
    got = _row(store, key)
    assert got["status"] == "resolved" and got["answer"] == heard
    assert row["answered"] == [key]
    assert row.get("statements", {key: statement}) == {key: statement}


def test_ii_a_statement_not_drawn_from_his_words_is_refused(store):
    """The statement may use his words and the question's, no third word:
    "chicken" is the model's, not his. RED before 725c."""
    key = _question(store, THAI_Q)
    row = _his(store, Gateway(picks({THAI_Q[:30]: "It was a green curry with chicken."})),
               THAI_WORDS)
    assert curiosity.is_open(_row(store, key))
    assert _refused(row)[key].startswith("not drawn from his words alone")


def test_ii_the_shape_check_by_question_word():
    from brain.mind_loop.curiosity_answers import answers_it, question_word, schema

    assert question_word(BUG_Q) == "which" and question_word(THAI_Q) == "what"
    assert question_word("Did he finish the session?") == "yes/no"
    assert question_word("Whether he's about to record something?") == "yes/no"
    # a "did" says yes or no, from his words
    #: 725d (a, d): on its question, and with a word of his it lacks
    assert answers_it("Did he finish the session?", "No, the session is not finished yet.",
                      "Nope, the session's not finished yet.") == ""
    assert answers_it("Did he finish the session?", "No.", "The session.") != ""
    # a "which" names one
    assert answers_it(BUG_Q, "The bug is a stuck mic gate.", "It's a stuck mic gate.") == ""
    assert answers_it(BUG_Q, "Reachy has a bug.", BUG_WORDS) == "only touches its topic"
    # a conclusion is decided by his words said of its subject; BRIEF 738 (2):
    # his words must share a word with it, and the statement quote that word
    assert answers_it("The green light is the mouse charger he works beside.",
                      "The green light is a mouse charger.", "It's a mouse charger.",
                      conclusion=True) == ""
    assert answers_it("The green light is the same lamp he works under.",
                      "The green light is a mouse charger.", "It's a mouse charger.",
                      conclusion=True) == "his words share no word with it"
    # the schema asks for the statements
    shape = schema(3, 2)
    assert "statements" in shape["required"]
    item = shape["properties"]["statements"]["items"]
    assert item["required"] == ["number", "statement"]


# ---- (iii) read against the voiced row first ---------------------------------

VOICED_Q = THAI_Q
NEIGHBOUR_Q = "About Thai Food: Which restaurant does the Thai food come from?"
LINE = "What were the ingredients of the Thai food?"
WORDS = "Curry with spices, from the place on Main."


def _voiced_and_neighbour(store) -> tuple[str, str]:
    voiced = _question(store, VOICED_Q)
    neighbour = _question(store, NEIGHBOUR_Q)
    _turn(store, "assistant", LINE, run_id="r-line")
    return voiced, neighbour


#: BRIEF 879: the statement names that question ("the Thai food's ingredients"),
#: as the live judgement gives it.
@pytest.mark.parametrize("voiced_statement",
                         ["the Thai food's ingredients: curry with spices.", None],
                         ids=["stated", "unstated"])
def test_iii_what_the_voiced_row_spent_is_not_a_neighbours_answer(store, voiced_statement):
    """The line asked the ingredients; his words answer them, and the model
    gave the neighbour (which restaurant) the same answer. The voiced row
    closes as before, with or without a statement; the neighbour does not.
    RED before 725c."""
    voiced, neighbour = _voiced_and_neighbour(store)
    said = {LINE: voiced_statement, "Which restaurant": "The Thai food is curry with spices."}
    row = _his(store, Gateway(picks(said)), WORDS)
    assert row["voiced"] == [voiced] and neighbour in row["shown"]
    assert _row(store, voiced)["status"] == "resolved"
    assert curiosity.is_open(_row(store, neighbour))
    assert _refused(row) == {neighbour: "spent on the question asked aloud"}


def test_iii_a_neighbour_his_words_answer_on_their_own_still_closes(store):
    """Green before and after: what is left after the voiced row's answer
    names the restaurant."""
    voiced, neighbour = _voiced_and_neighbour(store)
    said = {LINE: "the Thai food's ingredients: curry with spices.",
            "Which restaurant": "The Thai food comes from the place on Main."}
    row = _his(store, Gateway(picks(said)), WORDS)
    assert _row(store, voiced)["status"] == "resolved"
    assert _row(store, neighbour)["status"] == "resolved"
    assert _row(store, neighbour)["answer"] == WORDS
    assert not row.get("refused")
