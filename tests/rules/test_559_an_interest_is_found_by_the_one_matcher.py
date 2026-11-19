"""BRIEF 559: an interest is found by the one matcher.

`personality.md` section 7 (memory). Topic pages hang on interest entries,
and an entry was looked up first by `interests.find` -> `interests._same` ->
`topics.score` (words over two letters, no stem, containment 0.6), not by
`mind.subject.match`. 558 (claim 6) ran the pairs: "card sleeves" / "card
sleeving" are one subject to the matcher and two to `find`, so `touch`
minted a second entry the night's `merge_duplicates` folded later; "tea pot" /
"tea pot lid" are one entry to `find` and two subjects to the matcher, so
facts about two things filed on one page; "MTG" / "Magic: The Gathering"
(519) is one subject to the matcher and nothing to `find`.

Now `find` (so `subject_entry`'s first test, `touch` and `feed`'s re-read)
and `_same` (so the theme memory and `goals._carried`) decide sameness by the
slug, else `subject.match` alone.

THE WIRING UNDER TEST: `interests._same` -> `find` -> `touch`,
`subject_entry`, `feed`; `_same` -> `goals._carried`. Both directions of
each pair; 504's census test carries `find` and `subject_entry` over its
pairs. DOUBLES ONLY: plain dicts for the rows; no store, no service.
Every test here was SEEN TO FAIL on the pre-559 tree.
"""

from __future__ import annotations

import pytest

from mind import goals, interests, subject

NOW = 2_000_000.0

#: (a, b, one subject?) -- 558's live pairs, each in both directions.
LIVE = [("card sleeves", "card sleeving", True),
        ("card sleeving", "card sleeves", True),
        ("tea pot", "tea pot lid", False),
        ("tea pot lid", "tea pot", False),
        ("MTG", "Magic: The Gathering", True),
        ("Magic: The Gathering", "MTG", True)]


def _state(topic: str) -> dict:
    return {"interests": [{"topic": topic, "status": "active", "charge": 0.3,
                           "evidence": ["e:held"], "id": "i-held", "kind": "subject"}]}


@pytest.mark.parametrize(("held", "text", "same"), LIVE)
def test_the_live_pairs_are_the_matchers_answer(held, text, same):
    assert bool(subject.match(held, text)) is same


@pytest.mark.parametrize(("held", "text", "same"), LIVE)
def test_find_answers_as_the_matcher(held, text, same):
    state = _state(held)
    got = interests.find(state, text)
    assert (got is state["interests"][0]) if same else (got is None), got
    assert interests._same(held, text) is same


@pytest.mark.parametrize(("held", "text", "same"), LIVE)
def test_subject_entry_answers_as_the_matcher(held, text, same):
    state = _state(held)
    got = interests.subject_entry(state, text)
    assert (got is state["interests"][0]) if same else (got is None), got


@pytest.mark.parametrize(("held", "text", "same"), LIVE)
def test_a_touch_mints_only_a_second_subject(held, text, same):
    state = _state(held)
    got = interests.touch(state, text, source=interests.SOURCE_FILED, ref="e:new", now=NOW)
    assert got == (interests.REINFORCED if same else interests.ADDED), got
    assert len(state["interests"]) == (1 if same else 2), state["interests"]
    if same:
        assert state["interests"][0]["topic"] == held
        assert state["interests"][0]["evidence"] == ["e:held", "e:new"]


def test_card_sleeving_beside_card_sleeves_mints_nothing():
    state = _state("card sleeves")
    interests.touch(state, "card sleeving", source=interests.SOURCE_FILED, ref="e:2", now=NOW)
    assert [e["topic"] for e in state["interests"]] == ["card sleeves"]
    #: and the night's merge has nothing left to fold.
    assert interests.merge_duplicates(state, NOW + 60.0) == []


@pytest.mark.parametrize(("held", "text", "same"), LIVE)
def test_an_open_goal_carries_the_interest_by_the_matcher(held, text, same):
    state = {"goals": [{"id": "g1", "title": "zzz", "subject": text, "status": "active"}]}
    assert goals._carried(held, state) is same


def test_the_same_topic_is_found_even_with_no_content_word():
    """The slug still joins a text the matcher reads no word in."""
    state = _state("tea pot")
    assert interests.find(state, "Tea  Pot") is state["interests"][0]


def test_a_long_subject_carrying_the_whole_topic_is_still_its_entry():
    """495's purpose kept: a goal's subject that holds every word of an
    entry's topic is on it (the matcher's turn mode, `VIA_WITHIN`), though
    one shared common word does not join two subjects. MUTATION: put
    `same_subject` back for `subject.turn_on` in `subject_entry`."""
    state = _state("Roon")
    text = "Explore Ryan's audiophile music library in Roon"
    assert not subject.match("Roon", text)
    assert interests.subject_entry(state, text) is state["interests"][0]
