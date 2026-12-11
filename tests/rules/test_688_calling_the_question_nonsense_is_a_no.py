"""BRIEF 688: calling the question nonsense is a no.

654 made a reply that does not recognise the subject or will not take it its
own outcome (`cooling.declined`: lexical, on the reply's own words). Two
exchanges after it were still read as answers (664's audit, gx10-1's rows,
read read-only 2026-11-28):

* run r830fe9661878, 2026-11-27T21:59:29Z, raised `Is the small object always
  the same thing, coming and going from the same spot on the desk?` as "Ryan,
  I keep watching that little green thing come and go from the same spot on
  your desk. Celery and ranch, wasn't it?"; turn 44755, "Now you're talking
  nonsense, Regina.", resolved it and wrote a told fact as his words;
* run r50107df9538a, 22:18:52Z, raised `What is over to his right that made
  him turn...` as "What's over there on your right I keep trying to look
  at?"; turns 44771 (overheard) "That's a pretty vague question, Rijit.",
  44772 "It's a pretty vague question, robot.", 44774 "Bunch of things. What
  are you talking about?", 44776 "You can look yourself." The first resolved
  it with a told fact; the last "settled" two loom conclusions.

Real `Store` under tmp_path; no model is called.
"""

from __future__ import annotations

import importlib.util
import pathlib
import time

import pytest
from brain.mind_loop import curiosity_answers as ca
from brain.mind_loop import route_effects
from brain.social import perform
from brain.store import Store
from mind.common import epoch

from mind import agenda, cooling, curiosity, people

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"

SMALL_Q = ("Is the small object always the same thing, coming and going from the same "
           "spot on the desk?")
SMALL_RAISE = ("[EMOTION:curious] Ryan, I keep watching that little green thing come and "
               "go from the same spot on your desk. Celery and ranch, wasn't it?")
NONSENSE = "Now you're talking nonsense, Regina."

RIGHT_Q = ("What is over to his right that made him turn, given the bookshelf and speaker "
           "are on that side and the blinds are on his left?")
RIGHT_RAISE = ("[EMOTION:curious] [LOOK:right] What's over there on your right I keep "
               "trying to look at?")
VAGUE_HEARD = "That's a pretty vague question, Rijit."
VAGUE = "It's a pretty vague question, robot."
TALKING = "Bunch of things. What are you talking about?"
LOOK = "You can look yourself."

ANSWER = "It's celery, yes"

#: PLANNING'S AMENDMENT: two more shapes, each from a raise of 664's.
#: A WAVE-OFF, run r2963469fbb00, 2026-11-22T19:55:33Z, his turn 38562.
MARKS_Q = ("About the red marks on Ryan's upper arm and shoulder: new tonight, or were "
           "they there in earlier frames?")
MARKS_RAISE = ("[EMOTION:thinking] Ryan, I wanted to ask \u2014 there are red marks on your "
               "arm, do you know where those came from?")
WAVE_OFF = "Don't worry about that robot."
WAVE_GUARD = "Don't worry, it's the charger."
#: A DOUBT THAT IT WAS EVER SAID, run rc634f6875fe3, 2026-11-26T22:03:33Z,
#: his turn 43587.
SHERLOCK_Q = "Where is the Sherlock line about the three slips from?"
SHERLOCK_RAISE = ("[EMOTION:thinking] Ryan, I finally tracked down that Sherlock line about "
                  "the three slips. It's from \"The Adventure of the Three Students.\"")
DOUBT = "I'm not sure we ever talked about that."
DOUBT_GUARD = "We talked about that yesterday, it's the lamp."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-688.db") as s:
        yield s


def _row(store, key: str):
    got = store.get("state", key)
    return got["json"] if got else None


def _ledger(store, event: str) -> list[dict]:
    rows = [r["json"] for r in store.query("ledger", order="id asc")]
    return [r for r in rows if isinstance(r, dict) and r.get("event") == event]


def _facts(store) -> list[tuple[str, dict]]:
    return [(r["key"], r["json"]) for r in store.query("state")
            if str(r.get("key") or "").startswith("fact.")]


def _raise(store, question: str, line: str) -> tuple[str, agenda.Item, float]:
    raised = time.time() - 30.0
    key = route_effects.note_curiosity(store, question, now=raised - 600.0, why="inner_life",
                                       rests_on="guess")
    item = agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, family=key,
                       topic_key=cooling.topic_key(question))
    state = agenda.load(store, now=raised)
    agenda.add(state, item, now=raised)
    assert agenda.save(store, state)
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": line,
                           "speech_outcome": "spoken"},  # BRIEF 715 (6): heard
                 writer="test")
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "topic"},
                                at=raised, session_id=SESSION)
    return key, item, raised


def _his(store, text: str, source: str = "voice") -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": source, "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _assert_not_his(store, key: str, item: agenda.Item, turn: dict) -> None:
    row = _row(store, key)
    assert not curiosity.answered_by_him(row), row
    assert curiosity.declined_by_him(row)
    assert row["answer"] == "" and row["status"] == "resolved"
    assert row[curiosity.NOT_HIS_FIELD] == f"turn:{turn['id']}"
    #: decision 214: nothing he did not say as a fact is kept as his
    assert _facts(store) == []
    fam = agenda.family_row(agenda.load(store), key)
    assert fam["state"] == agenda.FAMILY_COOLING, fam
    assert _ledger(store, cooling.EVENT_NOT_HIS)
    assert not [r for r in agenda.load(store)["items"] if r.get("store_key") == key]


# ------------------------------------------------------------ the rule


@pytest.mark.parametrize("said", [NONSENSE, VAGUE_HEARD, VAGUE, TALKING, LOOK, WAVE_OFF, DOUBT,
                                  "Never mind that.", "Forget it.", "I never said that.",
                                  "I don't think we ever talked about that.",
                                  "There's no green lamp on my desk. What are you "
                                  "actually talking about?"])
def test_each_reply_of_those_exchanges_is_a_decline(said):
    assert cooling.declined(said)


@pytest.mark.parametrize("said", [ANSWER, "It's the mouse charger.", WAVE_GUARD, DOUBT_GUARD,
                                  "I always forget it's there, it's the lamp.",
                                  "The bookshelf and the speaker, I was looking at the records.",
                                  "Yeah, the same one, it's my phone."])
def test_a_genuine_answer_is_still_not_a_decline(said):
    assert not cooling.declined(said)


# ------------------------------------------------------------ (a) "nonsense"


def test_calling_the_question_nonsense_closes_it_as_not_his(store):
    key, item, raised = _raise(store, SMALL_Q, SMALL_RAISE)
    turn = _his(store, NONSENSE)
    #: the take-up `last_bid` would write for a spoken raise does not stand
    agenda.take_up(store, item.ident(), at=epoch(turn["ts"]))

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    _assert_not_his(store, key, item, turn)


# ------------------------------------------------------------ (b) "vague"


def test_calling_the_question_vague_and_asking_what_it_means_closes_it_as_not_his(store):
    key, item, raised = _raise(store, RIGHT_Q, RIGHT_RAISE)
    first = _his(store, VAGUE_HEARD, source="overheard")
    for said in (VAGUE, TALKING, LOOK):
        _his(store, said)
    agenda.take_up(store, item.ident(), at=epoch(first["ts"]))

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    _assert_not_his(store, key, item, first)


def test_look_yourself_settles_no_conclusion_and_answers_nothing(store):
    """44776 "You can look yourself." closed two loom conclusions as settled."""
    key = route_effects.note_curiosity(store, RIGHT_Q, now=time.time() - 600.0,
                                       why="inner_life", rests_on="guess")
    turn = _his(store, LOOK)
    judge = ca.AnswerJudge(store, gateway=None)
    pool = [(key, _row(store, key), 1.0)]
    ex = ca.Exchange(heard=LOOK, said="", who="", run_id="r", session_id=SESSION,
                     turn_id=int(turn["id"]))
    out = judge.apply(ex, int(turn["id"]), LOOK, pool, {"answered": [1], "settled": []})
    assert out["closed"] == [] and out.get("declined") is True
    assert curiosity.is_open(_row(store, key))
    assert _facts(store) == []


# ------------------------------------------------------------ the amendment


@pytest.mark.parametrize("question,line,said", [
    (MARKS_Q, MARKS_RAISE, WAVE_OFF), (SHERLOCK_Q, SHERLOCK_RAISE, DOUBT)],
    ids=["wave-off", "doubt-it-was-said"])
def test_a_wave_off_or_a_doubt_it_was_ever_said_closes_it_as_not_his(store, question,
                                                                      line, said):
    key, item, raised = _raise(store, question, line)
    turn = _his(store, said)
    agenda.take_up(store, item.ident(), at=epoch(turn["ts"]))

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    _assert_not_his(store, key, item, turn)


@pytest.mark.parametrize("question,line,said", [
    (MARKS_Q, MARKS_RAISE, WAVE_GUARD), (SHERLOCK_Q, SHERLOCK_RAISE, DOUBT_GUARD)],
    ids=["dont-worry-then-answers", "we-talked-about-it-then-answers"])
def test_a_real_answer_in_like_words_is_still_his_answer(store, question, line, said):
    key, _item, raised = _raise(store, question, line)
    _his(store, said)
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)
    row = _row(store, key)
    assert curiosity.answered_by_him(row) and not curiosity.declined_by_him(row)
    assert row["answer"] == said
    assert len(_facts(store)) == 1


# ------------------------------------------------------------ the guard


def test_a_genuine_answer_is_still_his_answer(store):
    key, _item, raised = _raise(store, SMALL_Q, SMALL_RAISE)
    _his(store, ANSWER)
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)
    row = _row(store, key)
    assert curiosity.answered_by_him(row) and not curiosity.declined_by_him(row)
    assert len(_facts(store)) == 1


# ------------------------------------------------------------ the re-close tool


def _tool():
    spec = importlib.util.spec_from_file_location("denial_reclose",
                                                  REPO / "tools/denial_reclose.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stored_as_answer(store, question: str, line: str, said: str, source: str = "voice"):
    """What 21:59Z and 22:19Z wrote: resolved as his answer, a told fact."""
    key, _item, _raised = _raise(store, question, line)
    turn = _his(store, said, source=source)
    curiosity.resolve(store, key, said, now=time.time(), via="asked",
                      source=f"turn:{turn['id']}")
    return key


def test_the_reclose_tool_dry_runs_then_recloses_once_and_deletes_nothing(store, tmp_path,
                                                                          monkeypatch):
    #: the rows 11-27 held, written by the route before 715 (6)
    from mind import recount

    monkeypatch.setattr(recount, "asked_in_heard_turn", lambda *_a, **_k: 1)
    tool = _tool()
    small = _stored_as_answer(store, SMALL_Q, SMALL_RAISE, NONSENSE)
    right = _stored_as_answer(store, RIGHT_Q, RIGHT_RAISE, VAGUE_HEARD, source="overheard")
    facts = dict(_facts(store))
    assert len(facts) == 2
    rows_before = len(store.query("state"))

    planned = tool.plan(store)
    assert {p["key"] for p in planned} == {small, right}
    assert all(p["fact"] in facts for p in planned)
    #: the dry run wrote nothing
    assert curiosity.answered_by_him(_row(store, small))
    assert not _ledger(store, tool.EVENT)

    done = tool.apply(store)

    assert {d["key"] for d in done} == {small, right}
    for key, said in ((small, NONSENSE), (right, VAGUE_HEARD)):
        row = _row(store, key)
        assert curiosity.declined_by_him(row) and not curiosity.answered_by_him(row)
        assert row["answer_was"] == said
    for fact in facts:
        assert _row(store, fact)["status"] == people.FACT_RETRACTED
    #: nothing deleted
    assert len(store.query("state")) >= rows_before
    (logged,) = _ledger(store, tool.EVENT)
    assert logged["denials"] == 2 and logged["facts_withdrawn"] == 2

    #: idempotent: a second run finds nothing and changes nothing
    assert tool.plan(store) == []
    assert tool.apply(store) == []
