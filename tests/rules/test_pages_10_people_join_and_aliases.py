"""Topic pages, landing 10: people join, and aliases from `names`.

`docs/architecture/topics-design-draft.md` 3.4 (a person page and its people
record), 3.5 (aliases, forgetting a person) and section 5 landing 10. Aliases
arrive last because they are where a one-word subject over-matches: every
name is admitted by code, grounded in a row.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.tools import memory as memory_tool

from mind import interests, page_cards, pages, people, subject
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
ALLY = "Allison goes by Ally with her friends"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-10.db") as handle:
        yield handle


def card(names=None, **extra):
    build = H.card_reply(known=[("She is his partner", [PARTNER])],
                         gist="Allison: his partner", summary="His partner.", **extra)

    def reply(messages):
        out = build(messages)
        if names is not None:
            out["names"] = list(names)
        return out

    return reply


def named(store, names) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", ALLY, kind="trait", run_id="run-b")
    assert H.night(store, at, H.Gateway(card(names)))["written"] == ["allison"]
    return at


# ------------------------------------------------------------------ aliases


def test_a_name_the_rows_use_becomes_an_alias_of_the_page(store) -> None:
    named(store, ["Ally"])

    entry = interests.by_id(interests.load(store), "allison")
    assert entry[interests.NAMES_FIELD] == ["Ally"]
    assert pages.page_names(entry) == ["Allison", "Ally"]
    assert pages.load_page(store, "allison")["names"] == ["Ally"]
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 0


def test_the_alias_feeds_the_one_matchers_own_alias_rule(store) -> None:
    """One speller: the lexicon carries the page's names beside its merged
    names, and `subject.match` joins the two by `VIA_ALIAS`."""
    named(store, ["Ally"])

    lex = subject.lexicon(store)
    found = subject.match("Ally", "Allison", lex)

    assert found and found.via == subject.VIA_ALIAS and found.alias == "Allison"
    assert not subject.match("Ally", "Allison", subject.EMPTY), "the control: no lexicon"


def test_a_turn_using_the_alias_is_filed_to_her_page(store) -> None:
    at = named(store, ["Ally"])
    turn = H.his_turn(store, "Ally said the ferry was late again")

    H.run_pages(store, at)

    got = pages.member(pages.load_page(store, "allison"), f"t{turn}")
    assert got is not None and got["held"] == pages.HELD_CANDIDATE
    assert "ally" in got["words"]
    assert pages.lookup(store, "Ally")["id"] == "allison"


def test_a_name_no_row_uses_is_refused_and_counted(store) -> None:
    """Every admitted name rests on a row, like every other line."""
    named(store, ["Ally", "Sunshine", "Ryan", "find out who she is", "Allison"])

    entry = interests.by_id(interests.load(store), "allison")
    assert entry[interests.NAMES_FIELD] == ["Ally"]
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 4


def test_a_name_another_page_goes_by_is_refused(store) -> None:
    """An alias must never join two pages."""
    at = H.wall(store)
    H.told_fact(store, "Priya", "Priya is a friend from work", run_id="run-p")
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", "Allison and Priya share an office", kind="life",
                run_id="run-b")

    def reply(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return card(["Priya"])(messages)
        return H.card_reply(known=[("She is a friend from work", ["friend from work"])],
                            gist="Priya: a friend", summary="A friend.")(messages)

    H.night(store, at, H.Gateway(reply, reply))

    entry = interests.by_id(interests.load(store), "allison")
    assert not entry.get(interests.NAMES_FIELD)
    assert pages.load_page(store, "allison")["run"]["names_refused"] == 1
    assert pages.lookup(store, "Priya")["id"] == "priya"


def test_a_page_keeps_a_few_names_and_no_more(store) -> None:
    page = pages.empty_page("allison", name="Allison")
    shown = [{"text": "she is called Ally, Allie, Al Pal, Sunny Girl, Lissa and Lis",
              "standing": pages.TOLD}]

    names, refused = page_cards.accept_names(
        None, interests.empty_state(), page,
        ["Ally", "Allie", "Sunny Girl", "Lissa", "Lis Lissa", "ally"], shown)

    assert names == ["Ally", "Allie", "Sunny Girl", "Lissa"]
    assert len(names) == page_cards.NAMES_MAX and refused == 0


def test_an_overheard_row_grounds_no_alias(store) -> None:
    page = pages.empty_page("allison", name="Allison")
    shown = [{"text": "someone called her Ally", "standing": pages.HEARD}]

    assert page_cards.accept_names(None, interests.empty_state(), page, ["Ally"], shown) \
        == ([], 1)


# -------------------------------------------- the person record joins


def test_a_face_enrolment_joins_the_page_that_is_already_there(store) -> None:
    """Allison was only heard about and has a page. When she is first
    identified, the record the existing gate makes joins THAT page: one page,
    joined by the slug, and the record is read, not copied."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    assert "allison" not in (people.load(store).get("people") or {})
    day = H.day_of(at).isoformat()

    people.note(store, "Allison", "came by with the dog", date=day)
    state = people.load(store)
    record = dict(state["people"]["allison"])
    record["summary"] = "His partner; warm, quick to laugh."
    people.add_fact(record, "Allison brought the dog", kind="event", provenance="observed",
                    date=day, source="curator")
    state["people"]["allison"] = record
    people.save(store, state)
    H.run_pages(store, at)

    entries = [e for e in interests.entries(interests.load(store), status=None)
               if str(e.get(interests.ID_FIELD, "")).startswith("allison")]
    assert len(entries) == 1 and interests.kind_of(entries[0]) == interests.KIND_PERSON
    page = pages.load_page(store, "allison")
    joined = pages.member(page, f"{pages.PEOPLE_REF_PREFIX}allison")
    assert joined["kind"] == pages.K_PERSON and joined["standing"] == pages.SEEN
    assert key in H.refs(page), "what was already there stays"
    when, text = pages.member_text(store, joined)
    assert "warm, quick to laugh" in text and "Allison brought the dog" in text
    assert "came by with the dog" not in str(joined), "the record is read, not copied"


def test_a_record_with_a_two_word_name_joins_by_the_same_slug(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Mary Ann", "Mary Ann is his sister", run_id="run-m")
    people.note(store, "Mary Ann", "visited", date=H.day_of(at).isoformat())

    H.run_pages(store, at)

    assert pages.person_id("mary ann") == pages.person_id("Mary Ann") == "mary-ann"
    page = pages.load_page(store, "mary-ann")
    assert f"{pages.PEOPLE_REF_PREFIX}mary ann" in H.refs(page)
    assert pages.load_page(store, "mary ann") is None


# ----------------------------------------------------- forgetting a person


def test_forget_covers_a_page_with_no_record_and_at_once(store) -> None:
    """She was only ever heard about: no record to remove, and a page that
    must still go. No night has to pass."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.night(store, at, H.Gateway(card()))
    assert "allison" not in (people.load(store).get("people") or {})

    existed = people.forget(store, "Allison")

    assert existed is False, "there was no record; that is the point"
    assert "allison" in people.load(store)["forgotten"]
    page = pages.load_page(store, "allison")
    assert page["forgotten"] is True and pages.members(page) == []
    assert page["known"] == [] and page["gist"] == "" and page["short"] == {}
    gone = [r for r in H.events(store, pages.EV_UNFILED) if r["page"] == "allison"]
    assert key in [r["ref"] for r in gone]
    assert {r["why"] for r in gone} == {pages.REFUSED_FORGOTTEN}
    got = H.call(store, "recall_memory", {"about": "Allison"})
    assert got["memories"] == [] and got["note"] == memory_tool.PAGE_FORGOTTEN_NOTE
    assert page_cards.card_for(store, "Allison") == ""


def test_a_forgotten_persons_entry_goes_quiet_and_is_not_revived(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)

    people.forget(store, "Allison")

    state = interests.load(store)
    entry = interests.by_id(state, "allison")
    assert entry["status"] == interests.FADED and entry[interests.FORGOTTEN_FIELD] is True
    assert "Allison" not in interests.render_line(state)
    turn = H.his_turn(store, "Allison might come by")
    assert interests.touch(state, "Allison", source=interests.SOURCE_THEME,
                           ref=f"turn:{turn}", now=at + 5.0) == interests.REFUSED
    H.told_fact(store, "Allison", "Allison likes hiking", run_id="run-after")
    H.run_pages(store, at)
    assert pages.members(pages.load_page(store, "allison")) == []
    from brain.context import blocks

    assert blocks.render_pages_index(pages.all_pages(store)) == ""
    assert blocks.pages_on_turn(pages.all_pages(store)) == ()


def test_lifting_the_tombstone_starts_her_page_empty(store) -> None:
    """An explicit note lifts it (`people.note`, s7). The page comes back
    empty: what was forgotten stays ruled out, appended and never deleted."""
    at = H.wall(store)
    old = H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.run_pages(store, at)
    people.forget(store, "Allison")

    people.note(store, "Allison", "she is back in the picture",
                date=H.day_of(at).isoformat())
    new = H.told_fact(store, "Allison", "Allison likes hiking", run_id="run-new")
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert page["forgotten"] is False
    assert new in H.refs(page) and old not in H.refs(page)
    assert page["unfiled"][old] == pages.REFUSED_FORGOTTEN
    entry = interests.by_id(interests.load(store), "allison")
    assert not entry.get(interests.FORGOTTEN_FIELD)
