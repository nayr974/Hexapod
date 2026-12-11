"""BRIEF 504: one matcher says whether two things are on the same subject.

`personality.md` sections 4 (interests, goals) and 8 (the gate's subject
pressure). 502's DONE found its grouping loose (one shared word), and four
briefs each matched subjects by content words in their own place: 479's cites,
498/499's interest merge, 500's subject pressure and `asked_by`, 502's
grouping. Now ONE function (`mind.subject.match`, over word sets
`match_words`) decides, and all four call it:

  - two shared content words join; ONE joins only when it is distinctive for
    this store (`Lexicon.distinctive`: an interest or recent subject carries
    it, and no more than `DISTINCT_MAX` of the live goals, interests and
    recent subjects do), never by a hand-written list;
  - an alias joins only when the store holds it (an interest's merged names);
  - plural and case do not matter;
  - it answers with the words it matched on, and each caller's row carries
    them.

THE WIRING UNDER TEST: `interests.same_subject` -> `merge_duplicates`
(`merged_on`, the ledger's `on`) and `subject_entry`; `subject.pressure_on`
(the gate's `subject_words`); `goals.ask_mates_matched` -> `mark_asked`
(`asked_on`) and `goals.raised`; `blocks._Sieve` (`grouped`, the prelude's
counts); `goals.cited_match` -> `_take_new` (`cited_on`); BRIEF 559: `interests.find`
(so `touch`) and `subject_entry`; BRIEF 560: the same three with a pair held
apart.

DOUBLES ONLY: plain dicts for the store's rows, a real `Store` under tmp_path
where a store is read. No model call. Every test here was SEEN TO FAIL on the
pre-504 tree.
"""

from __future__ import annotations

import pytest
from brain.context import blocks
from brain.store import Store
from mind.common import write_state

from mind import goals, interests, subject

#: The store the brief's pairs are judged in: the live goals and interests of
#: gx10-1 on 2026-11-16 (titles and topics as they stood), plus two subjects
#: that carry the common words, so "brand", "card" and "robot" are carried
#: by more subjects than `DISTINCT_MAX` and "sleeve" by two.
GOALS_ROW = {"goals": [
    {"id": "g-roon", "title": "Explore Ryan's audiophile music library in Roon",
     "status": "active"},
    {"id": "g-matte", "title": "Identify the specific matte sleeve brand Ryan prefers",
     "subject": "Ryan's preferred matte card sleeves brand and properties",
     "status": "paused"},
    {"id": "g-fumes", "title": "understand what makes the robot look like it is running on fumes",
     "subject": "robot's low energy appearance or behavior", "status": "active"},
    {"id": "g-tribble", "title": "identify the tribble card in magic gathering",
     "status": "active"},
    {"id": "g-brand", "title": "Which coffee brand he buys", "status": "active"},
    {"id": "g-robot", "title": "The robot's dance for the robot fair", "status": "active"},
    {"id": "g-old", "title": "A sleeve goal long archived", "status": "archived"},
]}
INTERESTS_ROW = {"interests": [
    {"topic": "Magic: The Gathering", "status": "active", "charge": 0.23},
    {"topic": "Dragon Shield Sleeves", "status": "active", "charge": 0.13},
    {"topic": "Tribble Card", "status": "active", "charge": 0.27},
    {"topic": "Common Land card", "status": "active", "charge": 0.15},
    {"topic": "Robot brand stickers", "status": "active", "charge": 0.1},
], "themes": {"thai food": {"topic": "Thai Food", "days": ["d"]}}}
#: The same store holding one alias: "MTG" was merged into the MTG interest.
ALIASED_ROW = {**INTERESTS_ROW, "interests": [
    *INTERESTS_ROW["interests"],
    {"topic": "MTG", "status": "faded", "merged_into": "Magic: The Gathering"}]}

MATTE = "matte sleeve brand"
DRAGON = "Dragon Shield sleeves"
PRESSING = "Ryan's favourite pressing"
SLEEVE_BRAND = "Ryan's sleeve brand"
MAGIC = "Magic: The Gathering"
MTG_SET = "MTG starter set"


def _lex(row=INTERESTS_ROW):
    return subject.lexicon_from(GOALS_ROW, row)


# ------------------------------------------------------------ the one rule


def test_a_distinctive_word_joins_two_texts_by_itself():
    found = subject.match(MATTE, DRAGON, _lex())
    assert found and found.words == ("sleev",) and found.via == subject.VIA_DISTINCT, found


def test_a_shared_common_word_is_not_one_subject():
    lex = _lex()
    assert not subject.match(PRESSING, SLEEVE_BRAND, lex)
    for a, b in (("Tribble card", "Common Land card"),
                 ("the robot's fumes", "a robot dance"),
                 ("coffee brand", "sticker brand"),
                 ("Ryan's houseplant", "Ryan's manga")):
        assert not subject.match(a, b, lex), (a, b)
    for word in ("brand", "card", "robot", "ryan"):
        assert not lex.distinctive(word), word


def test_two_shared_content_words_join_and_plural_and_case_do_not_matter():
    found = subject.match("DRAGON shield sleeve", "dragon Shields", subject.EMPTY)
    assert found and found.words == ("dragon", "shield") and found.via == subject.VIA_SHARED
    assert subject.match("Sleeves", "sleeve").via == subject.VIA_SAME


def test_the_distinctive_judgement_is_the_stores_not_a_list():
    """The same pair, in a store where the sleeves are carried by many
    subjects, or named by no interest, needs two words."""
    crowded = {"interests": [{"topic": f"sleeve {kind}", "status": "active"}
                             for kind in ("dust", "prices", "colours", "storage",
                                          "binders")[:subject.DISTINCT_MAX + 1]]}
    assert subject.lexicon_from(None, crowded).carried["sleev"] > subject.DISTINCT_MAX
    assert not subject.match(MATTE, DRAGON, subject.lexicon_from(None, crowded))
    unnamed = {"goals": [{"title": "matte sleeves", "status": "active"}]}
    assert not subject.match(MATTE, DRAGON, subject.lexicon_from(unnamed, None))
    assert not subject.match(MATTE, DRAGON, subject.EMPTY)


def test_an_alias_joins_only_when_the_store_holds_it():
    #: BRIEF 519: without the alias the pair now joins by its initials.
    assert subject.match(MAGIC, MTG_SET, _lex()).via == subject.VIA_INITIALS
    assert not subject.match("Magic: The Gathering", "VG starter set", _lex())
    found = subject.match(MAGIC, MTG_SET, _lex(ALIASED_ROW))
    assert found and found.via == subject.VIA_ALIAS and found.alias == MAGIC, found
    assert set(found.words) == {"mtg", "magic", "gather"}, found


def test_the_lexicon_is_read_from_the_store(tmp_path):
    with Store.open(tmp_path / "bench-504.db") as store:
        #: BRIEF 943 (d): the lexicon reads the goals' standing row.
        write_state(store, subject.GOALS_STANDING_STATE, GOALS_ROW, writer="test.504")
        write_state(store, subject.INTERESTS_STATE, ALIASED_ROW, writer="test.504")
        lex = subject.lexicon(store)
    assert lex == _lex(ALIASED_ROW)
    assert lex.distinctive("sleev") and not lex.distinctive("card")


# ------------------------------------------------- the four callers agree

PAIRS = [(MATTE, DRAGON, True), (PRESSING, SLEEVE_BRAND, False),
         (MAGIC, MTG_SET, True), ("Tribble card", "Common Land card", False)]


def _merge(a: str, b: str, lex):
    state = {"interests": [
        {"topic": a, "status": "active", "charge": 0.3, "evidence": ["e:a"]},
        {"topic": b, "status": "active", "charge": 0.1, "evidence": ["e:b"]}]}
    return state, interests.merge_duplicates(state, 2_000_000.0, lex)


def _pressure(a: str, b: str, lex):
    lines = subject.lines_of([{"at": 1000.0, "role": "assistant", "text": a}])
    return subject.pressure_on(lines, subject.words(b), now=1060.0, lexicon=lex)


def _mates(a: str, b: str, lex):
    state = {"goals": [
        {"id": "g1", "title": "one", "status": "active", "next_step": f"Ask Ryan about {a}."},
        {"id": "g2", "title": "two", "status": "active", "next_step": f"Ask Ryan about {b}."}]}
    return goals.ask_mates_matched(state, state["goals"][0], lexicon=lex)


def _sieve(a: str, b: str, lex):
    sieve = blocks._Sieve({blocks.SUBJECT_LEXICON_KEY: lex}, 2_000_000.0)
    assert sieve.admit("k-a", a)
    return sieve.admit("k-b", b), sieve.grouped


def _cite(a: str, b: str, lex):
    return goals.cited_match({"title": a}, {"t7": {"kind": goals.CITE_TURN, "text": b}}, lex)


@pytest.mark.parametrize(("a", "b", "same"), PAIRS)
def test_the_four_callers_give_the_same_answer_for_the_same_pair(a, b, same):
    lex = _lex(ALIASED_ROW)
    want = subject.match(a, b, lex)
    assert bool(want) is same, want

    # 499: the interest merge, its words on the weaker entry and the record.
    assert bool(interests.same_subject(a, b, lex)) is same
    state, merged = _merge(a, b, lex)
    assert bool(merged) is same, merged
    if same:
        assert merged[0]["on"] == list(want.words), merged
        assert state["interests"][1][interests.MERGED_ON_FIELD] == list(want.words)

    # 500: subject pressure, named by the words matched.
    pressure, named = _pressure(a, b, lex)
    assert (pressure > 0.0) is same and named == (sorted(want.words) if same else []), named

    # 500 (2): asked_by's mates.
    mates = _mates(a, b, lex)
    assert bool(mates) is same, mates
    if same:
        assert mates[0][1].words == want.words

    # 502: the grouping.
    admitted, grouped = _sieve(a, b, lex)
    assert admitted is not same, grouped
    if same:
        assert grouped == [{"key": "k-b", "with": "k-a", **want.record()}], grouped

    # 479: the cite.
    cite = _cite(a, b, lex)
    assert (cite is not None) is same, cite
    if same:
        assert cite[0] == "t7" and cite[1].words == want.words

    # 559: the interest lookup (`find`, so `touch`) and `subject_entry`.
    state = {"interests": [{"topic": a, "status": "active", "charge": 0.3}]}
    assert (interests.find(state, b, lex) is not None) is same
    assert (interests.subject_entry(state, b, lex) is not None) is same


@pytest.mark.parametrize(("a", "b", "same"), [p for p in PAIRS if p[2]])
def test_a_pair_held_apart_is_two_to_the_lookups_and_the_merge(a, b, same):
    """BRIEF 560: the pairs the matcher joins, held apart (`interests.
    APART_MEMBER`), are two to `find` (so `touch`), `subject_entry` and
    `merge_duplicates` alike: one list, read by all three."""
    lex = _lex(ALIASED_ROW)
    state = {"interests": [
        {"topic": a, "status": "active", "charge": 0.3, "id": "p-a", "kind": "subject"},
        {"topic": b, "status": "active", "charge": 0.1, "id": "p-b", "kind": "subject"}],
        interests.APART_MEMBER: [["p-a", "p-b"]]}
    assert interests.find(state, b, lex) is state["interests"][1]
    assert interests.subject_entry(state, b, lex) is state["interests"][1]
    assert interests.find(state, a, lex) is state["interests"][0]
    assert interests.merge_duplicates(state, 2_000_000.0, lex) == []


# ------------------------------------------------- each row carries the words


def test_a_raise_marks_its_mate_with_the_words_matched(tmp_path):
    with Store.open(tmp_path / "bench-504.db") as store:
        write_state(store, subject.INTERESTS_STATE, INTERESTS_ROW, writer="test.504")
        state = goals.load(store)
        state["goals"] = [
            {"id": "g1", "title": "one", "status": "active",
             "next_step": f"Ask Ryan about the {MATTE}."},
            {"id": "g2", "title": "two", "status": "active",
             "next_step": f"Ask Ryan about the {DRAGON}."}]
        goals.save(store, state, now=2_000_000.0)
        goals.raised(store, "g1", now=2_000_100.0, said="Which matte sleeve brand is it?")
        mate = goals.find(goals.load(store), "g2")
    assert mate[goals.ASKED_BY_FIELD] == "g1", mate
    assert mate[goals.ASKED_ON_FIELD] == ["sleev"], mate


def test_two_questions_that_only_wait_for_the_same_moment_are_two():
    """Live 2026-11-16: the Roon goal's and the manga goal's questions shared
    only "conversation" and "favorite", both in their timing clauses."""
    roon = ("Ask Ryan what his favorite pressing is from his new Audiophile collection, "
            "when the conversation turns to music or downtime.")
    manga = ("Ask Ryan if he knows what Alison's specific favorites are, when the "
             "conversation naturally turns to leisure")
    assert not subject.same_question(roon, manga, _lex())


def test_the_prelude_counts_name_each_grouping(tmp_path):
    payload = {blocks.SUBJECT_LEXICON_KEY: _lex(),
               "curiosities": {
                   "curiosity.a": {"question": f"Which {MATTE} does he trust?", "status": "open"},
                   "curiosity.b": {"question": f"Are the {DRAGON} worth it?", "status": "open"}}}
    grouped = blocks.on_my_mind_grouped(payload, 2_000_000.0)
    assert grouped == [{"key": "curiosity.b", "with": "curiosity.a",
                        "words": ["sleev"], "via": subject.VIA_DISTINCT}], grouped
