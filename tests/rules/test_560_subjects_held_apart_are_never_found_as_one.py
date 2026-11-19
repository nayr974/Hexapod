"""BRIEF 560: two subjects held apart are never found as one.

`personality.md` section 7 (memory); the design's part 3.5. Topic pages keep
a list of entry-id pairs held apart (`interests.APART_MEMBER`: 543, the
nightly writer said a row is not about a page; 548, a link refused), and the
night's `merge_duplicates` honours it. But `interests.find`, which since 559
decides sameness by `subject.match`, never read that list: a touch without an
ident of a name the matcher joins to a held-apart entry reinforced that entry,
and the ruling was undone until someone parted it again.

Now every lookup that answers "is this the same subject as an existing entry"
for filing or minting reads the pairs from the same member the merge reads
(`interests.held_apart`, through `interests.parted`): a text that is one
side's (its name, or every word of it and more of the text than the other
side's) is never found as the other side. With no pair every lookup answers
as 559 left it.

THE WIRING UNDER TEST: `interests.parted` -> `find` (so `touch`, `feed`'s
re-read and `subject_entry`'s first test) and `subject_entry`'s turn-mode
pass (so `feed` and `pages.resolve_entry`: route 1, route 2 and
`page_cards._belongs`); `pages.collect_matched` (route 3's candidates);
`goals._carried` (via `risen_interest`); `theme_evidence`'s theme memory.

THE PAIRS. The brief names "tea pot" / "tea pot lid"; the one matcher reads no
word in either (`subject.words` keeps four letters or more), so they are two
subjects with or without a pair and could not reproduce the defect (the last
test pins that). The pairs below are ones the matcher JOINS: "teapot" /
"teapot lid" on the same words (`VIA_SAME`, "lid" is too short to count) and
"Star Trek deck" / "Star Trek starter deck" on three shared words.

DOUBLES ONLY: plain dicts for the rows, a real `Store` under tmp_path where a
store is read. Every test here was SEEN TO FAIL on the pre-560 tree, except
the precondition, the ones pinning 559's behaviour without a pair and the
own-name guard (each says so).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from brain.store import Store
from mind.common import write_state

from mind import goals, interests, pages, subject

NOW = 2_000_000.0
TEAPOT, LID = "teapot", "teapot lid"
DECK, STARTER = "Star Trek deck", "Star Trek starter deck"
PAIRS = [(TEAPOT, LID), (DECK, STARTER)]


def _entry(topic: str, *, charge: float = 0.3) -> dict[str, Any]:
    return {"topic": topic, "status": "active", "charge": charge,
            "evidence": [f"e:{interests.id_slug(topic)}"], "id": interests.id_slug(topic),
            "kind": "subject", "last": interests.iso(NOW - 60.0)}


def _state(a: str, b: str, *, apart: bool = True, flip: bool = False) -> dict[str, Any]:
    rows = [_entry(a), _entry(b, charge=0.2)]
    state: dict[str, Any] = {"interests": rows[::-1] if flip else rows}
    if apart:
        state[interests.APART_MEMBER] = [sorted((interests.id_slug(a), interests.id_slug(b)))]
    return state


def _of(state: dict[str, Any], topic: str) -> dict[str, Any]:
    return next(e for e in state["interests"] if e["topic"] == topic)


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_the_pairs_are_one_subject_to_the_matcher(a, b):
    """The precondition: without the list these ARE found as one."""
    assert subject.match(a, b)


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_find_returns_each_sides_own_entry(a, b, flip):
    """MUTATION: drop the `parted` skip in `find`."""
    state = _state(a, b, flip=flip)
    assert interests.find(state, a) is _of(state, a)
    assert interests.find(state, b) is _of(state, b)


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_a_touch_of_each_reinforces_its_own_entry(a, b, flip):
    state = _state(a, b, flip=flip)
    for topic in (a, b):
        got = interests.touch(state, topic, source=interests.SOURCE_FILED,
                              ref=f"e:new:{topic}", now=NOW)
        assert got == interests.REINFORCED, (topic, got)
    assert len(state["interests"]) == 2
    for topic in (a, b):
        assert _of(state, topic)["evidence"][-1] == f"e:new:{topic}", state
    #: and the night's merge still leaves them two.
    assert interests.merge_duplicates(state, NOW + 60.0) == []
    assert [e["status"] for e in state["interests"]] == ["active", "active"]


def test_a_name_held_apart_whose_entry_is_gone_mints_as_a_stranger():
    """The pair names "teapot-lid", which no entry holds: "teapot lid" is not
    found as "teapot" (the other side of its pair) and is minted under the
    pair's own id. MUTATION: drop the id arm of `parted`."""
    state = {"interests": [_entry(TEAPOT)], interests.APART_MEMBER: [["teapot", "teapot-lid"]]}
    got = interests.touch(state, LID, source=interests.SOURCE_FILED, ref="e:2", now=NOW)
    assert got == interests.ADDED, state
    assert _of(state, TEAPOT)["evidence"] == ["e:teapot"]
    assert _of(state, LID)["id"] == "teapot-lid"
    assert interests.merge_duplicates(state, NOW + 60.0) == []


def test_an_entrys_own_topic_beats_the_other_sides_name():
    """A text that is one entry's topic stays that entry's even when the other
    side goes by it as a name. MUTATION: drop `parted`'s own-name guard.
    (Guards the new code; it passes before 560, which read no names.)"""
    state = _state(TEAPOT, LID)
    _of(state, LID)[interests.NAMES_FIELD] = ["teapot"]
    assert interests.find(state, TEAPOT) is _of(state, TEAPOT)


@pytest.mark.parametrize("flip", [False, True])
def test_subject_entry_files_a_longer_text_on_the_side_it_names(flip):
    """A text carrying every word of one side, and more of its words than of
    the other's, is that side's: found by `find`'s pass and by the turn-mode
    pass alike. MUTATION: drop the words arm of `parted`."""
    state = _state(DECK, STARTER, flip=flip)
    long = "the Star Trek starter deck he sleeved"
    assert interests.subject_entry(state, long) is _of(state, STARTER)
    #: the turn-mode pass alone (no matcher join): MUTATION drop its skip.
    within = "unboxing his new Star Trek starter deck"
    assert interests.subject_entry(state, within) is _of(state, STARTER)
    assert interests.subject_entry(state, DECK) is _of(state, DECK)


def test_the_turn_mode_pass_skips_the_other_side():
    """`find` finds nothing (the other side's entry is gone) and the turn mode
    would put the text on the side it was parted from. MUTATION: drop the
    `parted` skip in `subject_entry`'s second pass."""
    state = {"interests": [_entry(DECK)],
             interests.APART_MEMBER: [["star-trek-deck", "star-trek-starter-deck"]]}
    text = "Star Trek starter deck"
    assert interests.find(state, text) is None
    assert interests.subject_entry(state, text) is None


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_pages_resolve_each_side_to_its_own_page(a, b):
    """Routes 1 and 2 and `page_cards._belongs` resolve through here."""
    state = _state(a, b)
    assert pages.resolve_entry(state, subject=a) is _of(state, a)
    assert pages.resolve_entry(state, subject=b) is _of(state, b)


def test_a_finding_feeds_its_own_side(tmp_path):
    """`feed`: `subject_entry`, then `touch`, then the re-read (`find`)."""
    with Store.open(tmp_path / "feed-560.db") as store:
        write_state(store, interests.STATE, _state(TEAPOT, LID), writer="test.560")
        out = interests.feed(store, LID, ref="f:1", now=NOW, goal="g1")
        assert out["result"] == interests.REINFORCED and out["topic"] == LID, out
        state = interests.load(store)
        assert _of(state, LID)["evidence"][-1] == "f:1"
        assert "f:1" not in _of(state, TEAPOT)["evidence"]
        assert len(interests.entries(state)) == 2


def _turn(text: str) -> dict[str, Any]:
    return {"ref": "t9", "kind": pages.K_TURN, "standing": pages.TOLD, "of": "x",
            "text": text, "own": ""}


@pytest.mark.parametrize(("apart", "want"), [(True, ["star-trek-starter-deck"]),
                                             (False, ["star-trek-deck",
                                                      "star-trek-starter-deck"])])
def test_a_days_turn_is_a_candidate_only_on_the_side_it_names(monkeypatch, apart, want):
    """Route 3. Without the pair a turn on both is listed on both (559).
    MUTATION: drop the `parted` skip in `collect_matched`."""
    text = "I sleeved the Star Trek starter deck tonight"
    monkeypatch.setattr(pages, "day_texts", lambda *a, **k: [_turn(text)])
    monkeypatch.setattr(pages, "forgotten_told", lambda store: {})
    monkeypatch.setattr(subject, "lexicon", lambda store, **k: subject.EMPTY)
    state = _state(DECK, STARTER, apart=apart)
    got = pages.collect_matched(object(), state, None,
                                datetime.fromtimestamp(NOW, UTC).date())
    assert sorted(f["pid"] for f in got) == want, got


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_an_open_goal_on_one_side_does_not_carry_the_other(a, b):
    """MUTATION: drop the `parted` arm in `goals._carried`."""
    istate = _state(a, b)
    gstate = {"goals": [{"id": "g1", "title": "zzz", "subject": b, "status": "active"}]}
    assert goals._carried(b, gstate, istate) is True
    assert goals._carried(a, gstate, istate) is False
    #: without the pair, as 559 left it.
    assert goals._carried(a, gstate, _state(a, b, apart=False)) is True


def test_a_goal_titled_for_one_side_does_not_carry_the_other():
    """The title arm: no `subject`, a title on the starter deck. MUTATION:
    drop the `parted` arm on the title in `goals._carried`."""
    istate = _state(DECK, STARTER)
    gstate = {"goals": [{"id": "g1", "title": "Sleeve the Star Trek starter deck",
                         "status": "active"}]}
    assert goals._carried(STARTER, gstate, istate) is True
    assert goals._carried(DECK, gstate, istate) is False
    assert goals._carried(DECK, gstate, _state(DECK, STARTER, apart=False)) is True


def test_a_risen_interest_is_not_held_back_by_a_goal_on_the_other_side(tmp_path):
    """The wiring: `risen_interest` hands `_carried` the interests row."""
    istate = _state(TEAPOT, LID)
    for e in istate["interests"]:
        e[interests.RISEN_AT_FIELD] = interests.iso(NOW)
    gstate = {"goals": [{"id": "g1", "title": "zzz", "subject": LID, "status": "active"}]}
    with Store.open(tmp_path / "risen-560.db") as store:
        write_state(store, interests.STATE, istate, writer="test.560")
        got = goals.risen_interest(store, tried={}, state=gstate)
    assert got is not None and got["topic"] == TEAPOT, got


def test_a_theme_on_one_side_is_not_remembered_as_the_other():
    """`theme_evidence`'s memory: a theme slot of one side does not take a
    theme of the other. MUTATION: drop the `parted` arm there."""
    state = _state(TEAPOT, LID)
    day = datetime.fromtimestamp(NOW, UTC).date().isoformat()
    state["themes"] = {"teapot": {"topic": TEAPOT, "days": [day]}}
    got = interests.theme_evidence(state, [LID], day,
                                   [{"id": 5, "text": "the teapot lid cracked"}])
    assert got == [(LID, "turn:5")], got
    #: without the pair, as 559 left it: the slot takes it.
    state = _state(TEAPOT, LID, apart=False)
    state["themes"] = {"teapot": {"topic": TEAPOT, "days": [day]}}
    got = interests.theme_evidence(state, [LID], day,
                                   [{"id": 5, "text": "the teapot lid cracked"}])
    assert got == [(TEAPOT, "turn:5")], got


# ------------------------------------------- without the pair: as 559 left it


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_without_the_pair_the_first_entry_answers_and_the_merge_joins(a, b):
    """559's behaviour, pinned (passes before and after 560)."""
    state = _state(a, b, apart=False)
    assert interests.find(state, b) is _of(state, a)
    got = interests.touch(state, b, source=interests.SOURCE_FILED, ref="e:x", now=NOW)
    assert got == interests.REINFORCED and _of(state, a)["evidence"][-1] == "e:x"
    merged = interests.merge_duplicates(state, NOW + 60.0)
    assert [m["merged"] for m in merged] == [b], merged


def test_the_briefs_own_pair_is_two_with_or_without_the_list():
    """"tea pot" / "tea pot lid": no word the matcher reads, so two subjects
    either way (pinned; passes before and after 560)."""
    for apart in (True, False):
        state = _state("tea pot", "tea pot lid", apart=apart)
        assert interests.find(state, "tea pot lid") is _of(state, "tea pot lid")
        assert interests.find(state, "tea pot") is _of(state, "tea pot")
        assert interests.merge_duplicates(state, NOW + 60.0) == []
