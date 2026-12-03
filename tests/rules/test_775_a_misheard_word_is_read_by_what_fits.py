"""BRIEF 775 (personality.md 2.5, 7.1): any misheard word is read by what fits.

Ryan, decision 342: "the transcriber freqently gets a word wrong which the
large model typically fixates on. Is there a way we can instruct it that some
words will be picked up incorrectly and make a best assumption that "dusk" is
"desk" given the context of the conversation is "desk" ?"

Before 775 the only such instruction sat inside `blocks._known_people_text`
(281), was about names, and reached the prompt only when a person was known.
Now ONE owner sentence (`mind.common.MISHEARD_WORD_LINE`) sits in the sealed
prefix whatever the people store holds, and the same bytes ride the prompts
that WRITE from his words, so "dusk" is not stored as a fact.

Each test here was seen RED on the pre-775 tree.
"""

from __future__ import annotations

import re

from brain.context.blocks import render_known_people
from brain.context.prelude import prelude_for_store
from brain.mind_loop import exchange_appraisal
from brain.store import Store
from mind.common import write_state

from mind import common, followups
from mind import people as people_engine


def _line() -> str:
    return common.MISHEARD_WORD_LINE


def _store(tmp_path, names=None):
    store = Store.open(tmp_path / "t.db")
    if names is not None:
        recs = {}
        for i, name in enumerate(names):
            rec = people_engine.new_record(name, date="2026-10-01")
            rec["_seq"] = i
            recs[rec["name"]] = rec
        write_state(store, "mind.people", {"people": recs}, writer="mind.people")
    return store


def test_the_sentence_says_what_his_ruling_asks_in_the_first_person_with_no_count():
    line = _line()
    assert "machine-heard" in line
    assert '"dusk" for "desk"' in line
    assert " I " in f" {line} " and "me" in line.split()
    assert "without remarking" in line
    assert "nothing fits" in line
    #: 613: no count in it, neither a digit nor a number word.
    assert not re.search(r"\d", line)
    words = set(re.findall(r"[a-z]+", line.lower()))
    assert not words & {"two", "three", "four", "five", "once", "twice"}


def test_the_prefix_carries_it_with_an_EMPTY_people_store(tmp_path):
    text = prelude_for_store(_store(tmp_path)).text
    assert "People I know" not in text
    assert _line() in text


def test_it_appears_ONCE_with_people_known_and_the_names_line_stays(tmp_path):
    text = prelude_for_store(_store(tmp_path, ["Ryan", "Don"])).text
    assert text.count(_line()) == 1
    assert text.count("machine-heard") == 1, "the general sentence is not said twice"
    names = render_known_people(
        {"don": people_engine.new_record("Don", date="2026-10-01")})
    assert "Don" in names and "who's Don" in names
    assert "machine-heard" not in names


def test_each_writer_prompt_carries_the_SAME_bytes():
    #: The after-exchange judgement.
    assert _line() in exchange_appraisal.SYSTEM
    #: The follow-up writer, which reads his turns of the day.
    fu = followups.messages([{"id": 1, "ts": 0, "text": "my dusk is a mess"}],
                            day="2026-12-03")
    assert _line() in fu[0]["content"]
    #: The people writer: the relations and facts it keeps rest on his words.
    named = people_engine.named_messages({"turns": [{"ref": "t1", "text": "x"}]})
    assert _line() in named[0]["content"]
