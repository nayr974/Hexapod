"""Brief 584: a person's record is found by its key wherever it is looked up.

`docs/architecture/personality.md` 7.4 and 9 (a record needs no face). 567
keyed a person's record by `slug(name)` with the names he uses for them
(`aliases`) and joined a face to it by key or alias, but the roster's two
directions (`record_key_for`, `roster_keys_for`) and recall still went by the
ENROLLED LABEL, so a face enrolled under a name his record of them goes by was
a second person, or nobody. Every lookup of a person now goes through the one
resolution (`people.resolve_key`, by a record's key or a name it goes by);
a name two records go by resolves to neither, and one WARNING names both.

And 569's rule that a relation or fact stands only on his quoted words is held
at `people.named_sources`, the one call's sources: the turns it returns are
the only words a relation or fact on a record may be quoted from.

EVERY FIXTURE IS BUILT BY CALLING THE WRITER (a turn is a `turns` append, a
record is the people nightly's, an identity is perception's `entities` row)
and every day is the day of the row seeded (`pages_harness.day_of`).
"""

from __future__ import annotations

import logging

import pytest
from brain.store import Store
from mind.common import iso

from mind import people
from tests.rules import pages_harness as H
from tests.rules.test_567_a_person_he_names_gets_a_record import (
    INTRO,
    Gateway,
    allison,
    night,
    records,
)

ALSO = "everyone calls her Ally"
NEIGHBOUR = "Alexandra from next door came by with her kids"
TOO = "Alexandra's kids call her Ally too"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "584.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh_warnings():
    """The once-per-name WARNING is the process's; each test starts clean."""
    warned = getattr(people, "_WARNED_AMBIGUOUS", set())
    warned.clear()
    yield
    warned.clear()


def enrol(store, label, at):
    """Perception's identity row, as the enrolment writes it."""
    store.set("entities", f"id:{label}", {"kind": "person", "label": label,
                                          "last_seen": iso(at)}, writer="test.perception")


def faceless_allison_and_her_face_as_ally(store):
    at = H.wall(store)
    H.his_turn(store, INTRO)
    H.his_turn(store, ALSO)
    night(store, at, Gateway([allison(aliases=["Ally"])]))
    assert people.is_faceless(records(store)["allison"]), "the control: faceless"
    assert records(store)["allison"]["aliases"] == ["Ally"], "the control: her alias"
    enrol(store, "Ally", at)
    return at


# ------------------------------------------------- one person, by key or alias


def test_a_face_enrolled_under_her_alias_is_her_record_in_the_roster(store) -> None:
    """Both directions of the roster are the one resolution: the face's key
    is her record, and her record's roster keys are the face's."""
    from brain.context.prelude import prelude_for_store

    at = faceless_allison_and_her_face_as_ally(store)

    #: before any nightly has joined the face, the lookups already agree
    assert people.record_key_for(store, "id:Ally") == "allison"
    assert people.roster_keys_for(store, "Allison") == ["id:Ally"]
    assert people.roster_key_for(store, "allison") == ("id:Ally", "")
    assert people.roster_keys_for(store, "Ally") == ["id:Ally"]

    night(store, at, Gateway([]))

    assert list(records(store)) == ["allison"]
    assert not people.is_faceless(records(store)["allison"])
    assert people.record_key_for(store, "id:Ally") == "allison"
    text = prelude_for_store(store).text
    block = text[text.index("## People I know"):].split("\n\n")[0]
    names = block.splitlines()[1]
    assert "Allison" in names and "Ally" not in names, block


def test_a_face_enrolled_under_her_alias_is_her_record_in_recall(store) -> None:
    at = faceless_allison_and_her_face_as_ally(store)
    night(store, at, Gateway([]))
    H.run_pages(store, at)

    by_name = H.call(store, "recall_memory", {"about": "Allison", "depth": "rows"})
    by_face = H.call(store, "recall_memory", {"about": "Ally", "depth": "rows"})

    assert by_name["ok"], by_name
    assert by_face["ok"], by_face
    assert by_face["page"] == by_name["page"] == "Allison"
    assert by_face["memories"] == by_name["memories"]


# ----------------------------------------------------- a name of two records


def test_a_label_two_records_go_by_resolves_to_neither_and_warns_once(
        store, caplog) -> None:
    at = H.wall(store)
    H.his_turn(store, INTRO)
    H.his_turn(store, ALSO)
    H.his_turn(store, NEIGHBOUR)
    night(store, at, Gateway([allison(aliases=["Ally"]),
                              allison(name="Alexandra", relation="")]))
    H.his_turn(store, TOO)
    night(store, at, Gateway([allison(name="Alexandra", aliases=["Ally"], relation="")]))
    held = records(store)
    assert sorted(held) == ["alexandra", "allison"], held
    assert held["alexandra"]["aliases"] == ["Ally"], "the control: both go by Ally"
    enrol(store, "Ally", at)

    with caplog.at_level(logging.WARNING, logger="mind.people"):
        for _ in range(3):  # a live label is looked up every tick
            assert people.record_key_for(store, "id:Ally") is None
            assert people.roster_keys_for(store, "Ally") == []
            assert people.note_seen(store, "Ally", at=at) is None
        night(store, at, Gateway([]))

    held = records(store)
    assert sorted(held) == ["alexandra", "allison"], "never merged, never a third"
    assert people.is_faceless(held["allison"]) and people.is_faceless(held["alexandra"])
    assert not held["allison"].get("last_seen_ts")
    assert not held["alexandra"].get("last_seen_ts")
    #: each name by itself still resolves
    assert people.roster_keys_for(store, "Allison") == []
    assert people.resolve_key(held, "Alexandra") == "alexandra"
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
              and "resolves to neither" in r.getMessage()]
    assert len(warned) == 1, warned
    assert "alexandra" in warned[0] and "allison" in warned[0], warned


# --------------------------------------- 569's rule, at the call's sources


def test_named_sources_carry_the_quote_and_turn_and_a_fact_with_none_is_refused(
        store) -> None:
    """The turns `named_sources` returns are the only words a relation or a
    fact may stand on: the relation and each cited fact get his quote and the
    turn; a fact with no source turn, or one citing a turn it never returned,
    is refused."""
    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    later = H.his_turn(store, "Allison got promoted to charge nurse today")
    H.told_fact(store, "Allison", "Allison likes tea", kind="pref", run_id="run-tea")
    day = H.day_of(at)

    sources = people.named_sources(store, people.load(store), H.ctx(day), day)

    shown = {t["ref"]: t["text"] for t in sources["turns"]}
    assert shown[f"t{tid}"] == INTRO and f"t{later}" in shown, shown
    turns = people.named_turns(sources)
    assert turns[str(tid)] == INTRO
    payload = {"people": [allison(
        ("Allison works as a nurse", "life",
         "she works at the children's hospital as a nurse", tid),
        ("Allison was promoted to charge nurse", "event",
         "Allison got promoted to charge nurse", later),
        ("Allison likes tea", "pref"),  # no quote, no turn
        ("Allison likes tea", "pref", "Allison likes tea", 0),  # a quote, no turn
        #: his own words, but cited to no turn: refused all the same
        ("Allison is a nurse", "life", "she works at the children's hospital", 0),
        ("Allison has two cats", "life", "Allison has two cats", later + 99),
        quote="My partner Allison", turn=tid)]}
    words = {w for t in shown.values() for w in people.slug(t).split()}
    held: dict = {}

    people.apply_named(held, payload, day=day.isoformat(), words=words, turns=turns)

    record = held["allison"]
    assert record["relation"] == "my partner"
    assert record["relation_source"]["quote"] == "My partner Allison"
    assert record["relation_source"]["turn"] == f"turn:{tid}"
    facts = {f["text"]: (f.get("quote"), f.get("turn")) for f in record["facts"]}
    assert facts == {
        "Allison works as a nurse": ("she works at the children's hospital as a nurse",
                                     f"turn:{tid}"),
        "Allison was promoted to charge nurse": ("Allison got promoted to charge nurse",
                                                 f"turn:{later}"),
    }, facts
