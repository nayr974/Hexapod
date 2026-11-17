"""BRIEF 519: a subject and its initials are one subject.

`personality.md` sections 4 (goals, interests) and 8 (subject pressure).
"MTG" and "Magic: The Gathering" were two subjects to 504's matcher unless the
store held the alias, so the pressure against returning to a subject he let
drop (500, decision 189) did not carry from one spelling to the other.

Now `subject.match` (and every mode over it) treats a token of three letters or
more that is the initials of the other text's CONSECUTIVE words -- a run that
begins and ends on a content word, every word inside it counted, "the"
included, since initialisms keep it -- as that phrase, by rule and with no
table of names. The match answers `via` "initials" with the token and the
phrase's content words.

DOUBLES ONLY: plain dicts for the rows. No model call. Every test here was
SEEN TO FAIL on the pre-519 tree.
"""

from __future__ import annotations

import pickle

import pytest
from brain.social import own_line

from mind import goals, subject
from tests.rules.test_504_one_subject_matcher import (
    ALIASED_ROW,
    MAGIC,
    MTG_SET,
    PAIRS,
    _lex,
    _pressure,
)

WANT = ("gather", "magic", "mtg")


@pytest.mark.parametrize("lex", [subject.EMPTY, _lex()], ids=["empty", "store"])
def test_mtg_is_magic_the_gathering(lex):
    for a, b in (("MTG", MAGIC), (MAGIC, "MTG"), ("mtg", "magic the gathering"),
                 ("my MTGs", MAGIC), (MTG_SET, MAGIC)):
        found = subject.match(a, b, lex)
        assert found and found.via == subject.VIA_INITIALS, (a, b, found)
        assert found.words == WANT, (a, b, found)
        assert found.record() == {"words": list(WANT), "via": "initials"}


def test_a_goal_titled_with_either_spelling_is_the_subject():
    lex = _lex()
    # The live goal (2026-11-17) spells it in lowercase; the interest in full.
    for title, other in (("find out if ryan is currently playing mtg and what format", MAGIC),
                         ("Which Magic: The Gathering format Ryan plays", "MTG"),
                         ("Which Magic: The Gathering format Ryan plays", MAGIC)):
        assert subject.match(title, other, lex), (title, other)
        assert subject.match(other, title, lex), (other, title)
    # 495: a newcomer that is the live goal again under the other spelling.
    dup = goals.duplicates("Learn which MTG decks Ryan builds",
                           ["Learn which Magic: The Gathering decks Ryan builds"],
                           lexicon=subject.EMPTY)
    assert dup, dup
    # 500 (3) / 502: his turn reaches the goal by the turn mode.
    on = subject.turn_on("I played some MTG last night with friends",
                         "Which Magic: The Gathering format Ryan plays",
                         lexicon=subject.EMPTY)
    assert on and on.via == subject.VIA_INITIALS and "mtg" in on.words, on
    # 500 (2): two questions, one per spelling.
    ask = subject.same_question("Ask Ryan which MTG format he plays.",
                                "Ask Ryan what he likes about Magic: The Gathering.",
                                subject.EMPTY)
    assert ask and ask.via == subject.VIA_INITIALS, ask


def test_the_pressure_carries_from_one_spelling_to_the_other():
    pressure, named = _pressure("Do you still play MTG these evenings?", MAGIC, subject.EMPTY)
    assert pressure > 0.0 and named == list(WANT), (pressure, named)
    # His later turn in the other spelling clears it: he raised it himself.
    lines = subject.lines_of([
        {"at": 1000.0, "role": "assistant", "text": "Do you still play MTG?"},
        {"at": 1010.0, "role": "user", "source": "voice", "text": "Not much."},
        {"at": 1020.0, "role": "user", "source": "voice",
         "text": "Actually I opened a Magic: The Gathering pack today."}])
    assert subject.pressure_on(lines, subject.words(MAGIC), now=1060.0,
                               lexicon=subject.EMPTY) == (0.0, [])


def test_the_word_sets_carry_the_initials_through_a_union():
    """The gate's offer words and own_line's subject are unions of texts."""
    offer = subject.union(subject.words("an offer"), subject.words(MAGIC))
    assert subject.match_words(subject.words("MTG"), offer, subject.EMPTY)
    row = {"said": "Any new MTG cards?", "want": "x"}
    about = own_line.subject_words(row)
    assert subject.match_words(about, subject.words(MAGIC), subject.EMPTY)
    assert pickle.loads(pickle.dumps(subject.words(MAGIC))).phrases == \
        subject.words(MAGIC).phrases


def test_two_letters_are_never_initials():
    """Each near miss beside the three-letter match it is not."""
    assert subject.match("VGM", "Video Game Music", subject.EMPTY)
    for a, b in (("VG", "Video Games"), ("TG", "The Gathering"), ("vg", "video game"),
                 ("MG", "Magic Gathering"), ("VG", "Video Game Music")):
        assert not subject.match(a, b, subject.EMPTY), (a, b)
        assert not subject.turn_on(a, b, lexicon=subject.EMPTY), (a, b)


def test_initials_of_words_that_are_not_consecutive_do_not_match():
    """Each near miss beside the consecutive run that does match."""
    assert subject.match("MTG", "a Magic: The Gathering night", subject.EMPTY)
    assert subject.match("POSA", "Photos of Sunny Afternoons", subject.EMPTY)
    for a, b in (
            ("MTG", "Magic tricks at the Gathering"),     # m, t, g with words between
            ("MTG", "the Gathering of Magic Tricks"),     # every letter, wrong order
            ("PSA", "Photos of Sunny Afternoons"),        # "of" is counted, so POSA
            ("CAT", "Cards And dice Tonight"),            # c, a, t skipping "dice"
            ("THE", "Tribble Handling Etiquette"),        # a small word is no initialism
            ("MTG", "Magic: The"),                        # a run ends on a content word
    ):
        assert not subject.match(a, b, subject.EMPTY), (a, b)
        assert not subject.match(b, a, subject.EMPTY), (b, a)


@pytest.mark.parametrize(("a", "b", "same"), PAIRS)
def test_504s_and_508s_pairs_are_unchanged(a, b, same):
    lex = _lex(ALIASED_ROW)
    found = subject.match(a, b, lex)
    assert bool(found) is same
    if (a, b) == (MAGIC, MTG_SET):
        assert found.via == subject.VIA_ALIAS, "the held alias still answers first"
    on = subject.turn_on(a, b, lexicon=lex)
    assert bool(on) is same and on.via == found.via


def test_a_lowercase_word_is_never_initials():
    """Live 2026-11-17: a step's "matte sleeves" against a curiosity's "the
    material and the tactile experience" -- m, a, t, t, e. A lowercase token
    is initials only with no vowel ("mtg"), or spelled in capitals."""
    material = "the superiority of the source material and the tactile experience"
    assert subject.match("MATTE", material, subject.EMPTY).via == subject.VIA_INITIALS
    assert not subject.match("the new matte sleeves", material, subject.EMPTY)
    assert subject.match("playing mtg tonight", MAGIC, subject.EMPTY)
