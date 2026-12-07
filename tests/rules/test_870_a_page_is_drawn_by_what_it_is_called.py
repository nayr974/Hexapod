"""BRIEF 870: a turn draws a page only by what the page is called.

868 showed turn-against-card cosine cannot tell a subject from a word: a turn
calling the robot drew a page with "robot" in its title, and a turn naming one
instance of a subject in other words drew nothing. The card call now also
returns `said_as` (the few short phrases he would say when he means THIS
subject), stored on the card, and `blocks.match_page_on_turn` draws a page on
a whole `said_as` phrase or its whole name, the longest phrase winning, the
lower id on a tie. A one-word hit on a longer name draws nothing. A card
written before 870 draws by its whole name only, and is due a card call
(the night leg) until its `said_as` is written.

The pages' title words are made distinctive in the lexicon here, as a live
store makes them, so main's matcher draws on the one shared word: each test
was seen RED on 6ebad87ef.
"""

from __future__ import annotations

import pytest
from brain.context import blocks
from brain.store import Store

from mind import page_cards, pages, subject
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-870.db") as handle:
        yield handle


def lexicon(*distinct: str) -> subject.Lexicon:
    """A store's lexicon in which each of `distinct` is a distinctive word
    (carried by one subject and named by an interest)."""
    stems = [subject.stem(w) for w in distinct]
    return subject.Lexicon(carried={s: 1 for s in stems}, named=frozenset(stems),
                           subjects=10)


def page_row(pid: str, name: str, *, said_as: list[str] | None = None) -> dict:
    """A carded page dict for the pure matcher (`pages.empty_page`'s shape)."""
    row = pages.empty_page(pid, name=name)
    row.update({"gist": f"{name}: something he cares about", "status": "active",
                "charge": 0.2, "card_at": "set", "rev": 1,
                "known": [{"id": "k1", "text": "a line", "refs": ["t1"],
                           "standing": pages.TOLD, "confirmed": True}],
                "short": {"summary": f"About {name}.", "known": ["a line (told)"],
                          "missing": ""}})
    if said_as is not None:
        row["said_as"] = list(said_as)
    return row


def drawn(rows: list[dict], turn: str, lex: subject.Lexicon, line: str = "") -> str | None:
    entries = blocks.pages_on_turn(rows)
    got = blocks.match_page_on_turn(entries, turn, lexicon=lex, line=line)
    return None if got is None else str(got["id"])


def test_hey_robot_draws_no_page() -> None:
    rows = [page_row("robot-vacuum", "Robot vacuum repairs",
                     said_as=["the robot vacuum", "vacuum repairs"]),
            page_row("robots", "Robots")]
    lex = lexicon("robot", "vacuum")

    assert drawn(rows, "Hey robot", lex) is None
    assert drawn(rows, "Hey robot, how are you today?", lex) is None
    assert drawn(rows, "the vacuum repairs are done", lex) == "robot-vacuum"


def test_the_dragon_turn_draws_nothing_and_the_sleeves_own_phrase_draws_them() -> None:
    rows = [page_row("dragon-card-sleeves", "Dragon card sleeves",
                     said_as=["card sleeves", "the dragon sleeves"])]
    lex = lexicon("dragon", "sleeve")

    assert drawn(rows, "There was a dragon in that film last night.", lex) is None
    assert drawn(rows, "I ordered more card sleeves this morning.", lex) == "dragon-card-sleeves"


def test_an_instance_listed_in_said_as_draws_its_page() -> None:
    rows = [page_row("coastal-animals", "Coastal animals",
                     said_as=["octopus", "sea otters", "coastal animals"])]

    assert drawn(rows, "I feel like the octopus today.", lexicon()) == "coastal-animals"
    assert drawn(rows, "Did you see the sea otter?", lexicon()) == "coastal-animals"


def test_a_title_word_not_in_said_as_draws_nothing() -> None:
    rows = [page_row("coastal-animals", "Coastal animals", said_as=["octopus"])]
    lex = lexicon("coastal", "animal")

    assert drawn(rows, "The coastal road was closed again.", lex) is None
    assert drawn(rows, "That animal was loud.", lex) is None


def test_two_pages_sharing_a_word_each_draw_only_on_their_own_phrase() -> None:
    rows = [page_row("bird-flu", "Bird flu news", said_as=["bird flu"]),
            page_row("garden-birds", "Garden birds", said_as=["the bird feeder"])]
    lex = lexicon("bird")

    assert drawn(rows, "The bird feeder is empty again.", lex) == "garden-birds"
    assert drawn(rows, "Is the bird flu still spreading?", lex) == "bird-flu"
    assert drawn(rows, "A bird sang outside all morning.", lex) is None


def test_a_card_without_said_as_draws_by_whole_name_only() -> None:
    rows = [page_row("magic-the-gathering", "Magic: The Gathering")]
    lex = lexicon("magic", "gathering")

    assert drawn(rows, "I played magic last night.", lex) is None
    assert drawn(rows, "Was that a big gathering?", lex) is None
    assert drawn(rows, "I played Magic the Gathering last night.", lex) \
        == "magic-the-gathering"


def test_said_as_holding_a_form_of_address_is_refused_at_write(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    build = H.card_reply(known=[("She is his partner", ["is his partner"])],
                         gist="Allison: his partner", summary="His partner.",
                         summary_from=(1,))
    gateway = H.Gateway(lambda m: {**build(m), "said_as": [
        "Allison", "hey robot", "Reachy", "my partner Allison", "robot"]})

    out = H.night(store, at, gateway)

    assert out["written"], out
    page = pages.load_page(store, pages.person_id("Allison"))
    assert page["said_as"] == ["Allison", "my partner Allison"]
    call = gateway.calls[-1]
    assert "said_as" in call["schema"]["required"]
    assert len([c for c in gateway.calls if c["consumer"] == page_cards.CONSUMER]) == 1


def test_a_card_written_before_870_is_due_its_said_as_and_then_is_not() -> None:
    old = page_row("allison", "Allison")
    old.update({"summary": "About Allison.", "dirty": False,
                "members": [{"ref": "r1", "kind": pages.K_FACT, "standing": pages.TOLD}]})
    assert page_cards.wants_card(old)
    old["said_as"] = []
    assert not page_cards.wants_card(old)
