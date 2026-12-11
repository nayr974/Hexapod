"""BRIEF 734: what it found out about a named subject gets that subject's page.

personality.md 7.2 (560: "A row the writer rules is not about the page is
unfiled and re-filed under the subject it names") and 6.2. Ryan, 12-02: "For
the Jon Funk thing, there's no topic page for this. Will the robot create one
during its nightly job?"

The store's shape (read 12-02): the goal "identify Jon Funk" sat under Work;
its three findings fed Work and were filed under Work; the page review unfiled
them "About identifying Jon Funk." and re-filed them nowhere, because no entry
existed and nothing could mint one.
"""

from __future__ import annotations

import pytest
from brain.context import findings as brain_findings
from brain.store import Store

from mind import goals, interests, page_links, pages
from tests.rules import pages_harness as H

FUNK_SUBJECT = "Jon Funk's identity and role in Ryan's life/work context"
FUNK_FINDINGS = (
    "Four searches found no Jon Funk in BC conservation enforcement at all.",
    "The spelling correction rests only on my own note of a single turn.",
    "The only other public Jon Funk in BC is a banquet photo on Facebook.",
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-734.db") as handle:
        yield handle


def _work(store, at: float) -> tuple[dict, int]:
    """The broad interest "Work" and its page, holding one told turn."""
    seed = H.his_turn(store, "my work has been busy this week")
    state = interests.load(store)
    interests.touch(state, "Work", source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), "Work")
    page = pages.empty_page(entry[interests.ID_FIELD], name="Work")
    pages.file(store, page, f"t{seed}", kind=pages.K_TURN, via=pages.VIA_KEY,
               standing=pages.TOLD, now=at, text="my work has been busy this week")
    pages.save_page(store, page, now=at)
    return page, seed


def _file_on(store, page: dict, ref: str, *, kind: str, standing: str, at: float,
             text: str = "") -> None:
    """A row as the store holds it: filed under the page by the one filer."""
    assert pages.file(store, page, ref, kind=kind, via=pages.VIA_KEY, standing=standing,
                      now=at, text=text)
    pages.save_page(store, page, now=at)


def _review(*not_about):
    return H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                        gist="Work: busy lately", summary="Busy.", not_about=list(not_about))


def _entry(store, name: str) -> dict | None:
    return pages.resolve_entry(interests.load(store), subject=name)


# ------------------------------------------------------------ the Funk shape


def test_the_funk_shape_ends_on_a_person_page_and_off_work(store) -> None:
    """A goal under Work, three found findings filed under Work, the review's
    "About identifying Jon Funk": a `person:` page holds the three findings
    and the goal, Work holds none of them, and the two are linked."""
    at = H.wall(store)
    work, _ = _work(store, at)
    goal = H.goal(store, "identify Jon Funk", subject=FUNK_SUBJECT, at=at)
    keys = [H.finding(store, goal["id"], text, at=at) for text in FUNK_FINDINGS]
    #: As the store has it: the findings fed Work, the goal sits under Work.
    state = interests.load(store)
    for key in keys:
        interests.touch(state, "Work", source=interests.SOURCE_FINDING, ref=key, now=at)
    interests.save(store, state, now=at)
    gstate = goals.load(store)
    goals.find(gstate, goal["id"])[goals.INTEREST_FIELD] = "Work"
    goals.save(store, gstate, now=at)
    for key, text in zip(keys, FUNK_FINDINGS, strict=True):
        _file_on(store, work, key, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
                 text=text)
    _file_on(store, work, goal["id"], kind=pages.K_GOAL, standing=pages.THOUGHT, at=at,
             text="identify Jon Funk")

    H.run_cards(store, at, H.Gateway(_review(
        ("identify Jon Funk", "Goal about Jon Funk.", ""),
        *((f"context: {text[:24]}", "About identifying Jon Funk.", "")
          for text in FUNK_FINDINGS))))
    H.run_pages(store, at)

    entry = _entry(store, "Jon Funk")
    assert entry is not None, "no page was started for Jon Funk"
    assert interests.kind_of(entry) == interests.KIND_PERSON
    assert entry[interests.ID_FIELD] == pages.person_id("Jon Funk")
    funk = pages.load_page(store, entry[interests.ID_FIELD])
    assert {*keys, goal["id"]} <= H.refs(funk)
    held = H.refs(pages.load_page(store, work["id"]))
    assert not ({*keys, goal["id"]} & held), "Work still holds the Funk rows"
    #: BRIEF 935: the goal link is PROPOSED; the writer judges it.
    assert page_links.pair_state(pages.load_page(store, work["id"]), funk["id"]) == "proposed"


def test_a_goal_that_names_a_person_files_and_feeds_that_person(store) -> None:
    """(2): a fresh goal naming its subject files itself and its findings
    under that subject's page, feeds that subject's interest, and reaches
    its broad interest by a link only."""
    at = H.wall(store)
    work, _ = _work(store, at)
    goal = H.goal(store, "identify Jon Funk", subject=FUNK_SUBJECT, at=at)
    gstate = goals.load(store)
    goals.find(gstate, goal["id"])[goals.INTEREST_FIELD] = "Work"
    goals.save(store, gstate, now=at)
    keys = [H.finding(store, goal["id"], text, at=at) for text in FUNK_FINDINGS]

    H.run_pages(store, at)

    pid = pages.person_id("Jon Funk")
    entry = interests.by_id(interests.load(store), pid)
    assert entry is not None and interests.kind_of(entry) == interests.KIND_PERSON
    assert set(keys) <= set(entry.get("evidence") or ()), "the person's interest was not fed"
    assert {*keys, goal["id"]} <= H.refs(pages.load_page(store, pid))
    work_page = pages.load_page(store, work["id"])
    assert not ({*keys, goal["id"]} & H.refs(work_page))
    #: BRIEF 935: the goal link is PROPOSED; the writer judges it.
    assert page_links.pair_state(work_page, pid) == "proposed"


# ----------------------------------------------------- what may start a page


def _compiler_goal(store, at: float, text: str) -> tuple[dict, str]:
    goal = H.goal(store, "learn the history of compilers", subject="compilers", at=at)
    return goal, H.finding(store, goal["id"], text, at=at)


def test_a_row_of_thought_starts_no_page_where_a_found_one_does(store) -> None:
    """A thought row unfiled as about "Grace Hopper" starts no page; the found
    row beside it, unfiled as about "Ada Lovelace", starts hers."""
    at = H.wall(store)
    work, _ = _work(store, at)
    goal, key = _compiler_goal(store, at, "The first published algorithm ran on the engine.")
    _file_on(store, work, key, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
             text="The first published algorithm ran on the engine.")
    _file_on(store, work, goal["id"], kind=pages.K_GOAL, standing=pages.THOUGHT, at=at,
             text="learn the history of compilers")

    H.run_cards(store, at, H.Gateway(_review(
        ("first published algorithm", "About Ada Lovelace's notes.", ""),
        ("learn the history of compilers", "About Grace Hopper's compiler.", ""))))

    ada = _entry(store, "Ada Lovelace")
    assert ada is not None, "the found row started no page"
    assert key in H.refs(pages.load_page(store, ada[interests.ID_FIELD]))
    assert _entry(store, "Grace Hopper") is None, "a thought row started a page"
    assert goal["id"] in pages.load_page(store, work["id"])["unfiled"]


def test_two_named_subjects_unfiled_from_one_page_become_two_pages(store) -> None:
    at = H.wall(store)
    work, _ = _work(store, at)
    first = H.goal(store, "read about the analytical engine", subject="engines", at=at)
    a = H.finding(store, first["id"], "The analytical engine notes ran to sixty pages.", at=at)
    second = H.goal(store, "read about early compilers", subject="compilers", at=at)
    b = H.finding(store, second["id"], "The A-0 system was written in nineteen fifty two.",
                  at=at)
    _file_on(store, work, a, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
             text="The analytical engine notes ran to sixty pages.")
    _file_on(store, work, b, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
             text="The A-0 system was written in nineteen fifty two.")

    H.run_cards(store, at, H.Gateway(_review(
        ("sixty pages", "About Ada Lovelace.", ""),
        ("nineteen fifty two", "About Grace Hopper.", ""))))

    ada, grace = _entry(store, "Ada Lovelace"), _entry(store, "Grace Hopper")
    assert ada is not None and grace is not None
    assert ada[interests.ID_FIELD] != grace[interests.ID_FIELD], "two subjects, one page"
    assert H.refs(pages.load_page(store, ada[interests.ID_FIELD])) >= {a}
    assert b not in H.refs(pages.load_page(store, ada[interests.ID_FIELD]))
    assert H.refs(pages.load_page(store, grace[interests.ID_FIELD])) >= {b}
    #: 560: each is held apart from the page it was ruled out of.
    apart = interests.load(store)[interests.APART_MEMBER]
    assert sorted((work["id"], ada[interests.ID_FIELD])) in apart
    assert sorted((work["id"], grace[interests.ID_FIELD])) in apart


def test_an_overheard_row_starts_nothing(store) -> None:
    at = H.wall(store)
    work, _ = _work(store, at)
    heard = H.his_turn(store, "someone said grace's compiler shipped late", source="overheard")
    _file_on(store, work, f"t{heard}", kind=pages.K_TURN, standing=pages.HEARD, at=at,
             text="someone said grace's compiler shipped late")
    _, key = _compiler_goal(store, at, "The first published algorithm ran on the engine.")
    _file_on(store, work, key, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
             text="The first published algorithm ran on the engine.")

    shown: dict[str, str] = {}
    review = _review(("first published algorithm", "About Ada Lovelace.", ""))

    def reply(messages):
        shown.update(H.shown_rows(messages))
        return review(messages)

    H.run_cards(store, at, H.Gateway(reply))

    assert _entry(store, "Ada Lovelace") is not None, "the found row started no page"
    #: BRIEF 961: the overheard row is not even shown to the writer, so it
    #: cannot be ruled onto a page of its own.
    assert not any("shipped late" in line for line in shown.values()), shown
    assert _entry(store, "Grace Hopper") is None, "an overheard row started a page"


# ------------------------------------------------- a question with a source


def _question(store, text: str, topic: str, at: float) -> str:
    key = H.question(store, text, at=at)
    row = store.get("state", key)["json"]
    row["topic"] = topic
    store.set("state", key, {"json": row}, writer=H.WRITER)
    return key


def test_a_question_researched_from_a_source_starts_its_page(store) -> None:
    """(3), (4): a question with a `curiosity.finding` naming its source files
    as found and starts its subject's page (a "who is" a person's); one with
    no such finding starts nothing."""
    at = H.wall(store)
    funk = _question(store, "Who is the Jon/John Funk he asked if I remembered?",
                     "Jon Funk", at)
    engine = _question(store, "What did the analytical engine notes cover in full?",
                       "Analytical Engine", at)
    bare = _question(store, "What did the Harvard Mark One machine compute first?",
                     "Harvard Mark One", at)
    for key in (funk, engine):
        assert brain_findings.record_curiosity_finding(
            store, key, question="q", text="what the page said", source=H.SOURCE_URL,
            at=at, writer=H.WRITER)

    H.run_pages(store, at)

    pid = pages.person_id("Jon Funk")
    person = interests.by_id(interests.load(store), pid)
    assert person is not None and interests.kind_of(person) == interests.KIND_PERSON
    got = pages.member(pages.load_page(store, pid), funk)
    assert got is not None and got["standing"] == pages.FOUND
    subject = _entry(store, "Analytical Engine")
    assert subject is not None
    assert engine in H.refs(pages.load_page(store, subject[interests.ID_FIELD]))
    assert _entry(store, "Harvard Mark One") is None, "a question of thought started a page"
    assert bare not in {m["ref"] for p in pages.all_pages(store) for m in pages.members(p)
                        if m.get("standing") == pages.FOUND}


def test_the_question_finding_event_is_brains_own() -> None:
    assert pages.CURIOSITY_FINDING_EVENT == brain_findings.CURIOSITY_EVENT
    assert pages.CURIOSITY_FINDING_SOURCE == brain_findings.CURIOSITY_SOURCE


def test_a_review_reason_names_its_subject() -> None:
    assert pages.named_subject("About identifying Jon Funk.") == ("Jon Funk", True)
    assert pages.named_subject("Goal to identify a person.") == ("", False)
    assert pages.named_subject("About identifying Jon Funk, not Ryan's work tasks.") == (
        "Jon Funk", True)
    assert pages.named_subject("Who is the Jon/John Funk Ryan asked about") == (
        "Jon Funk", True)
    assert pages.named_subject("solving something, not his job") == ("", False)
    assert pages.named_subject("About Ada Lovelace's notes.") == ("Ada Lovelace", False)


# ------------------------------------------------------------ the repair (5)


def _repair():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "repair_734.py"
    spec = importlib.util.spec_from_file_location("repair_734", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_repair_refiles_what_the_review_left_nowhere(store, tmp_path) -> None:
    """The store's shape before 734: the findings unfiled from Work "About
    identifying Jon Funk." with no `to`. The dry run (read-only) counts them
    and names the page it would start; the apply, with the counts asserted,
    writes one repair row, starts `person:Jon Funk`, and deletes nothing. A
    thought row and an overheard row are not offered."""
    at = H.wall(store)
    work, _ = _work(store, at)
    goal = H.goal(store, "identify Jon Funk", subject=FUNK_SUBJECT, at=at)
    keys = [H.finding(store, goal["id"], text, at=at) for text in FUNK_FINDINGS]
    #: As the store has it: the findings fed Work, and no entry names Funk
    #: (the feed before 734 fed only the goal's broad interest).
    state = interests.load(store)
    state["interests"] = [e for e in state["interests"]
                          if e.get(interests.ID_FIELD) != pages.person_id("Jon Funk")]
    interests.save(store, state, now=at)
    heard = H.his_turn(store, "someone said grace's compiler shipped late", source="overheard")
    for key, text in zip(keys, FUNK_FINDINGS, strict=True):
        _file_on(store, work, key, kind=pages.K_FINDING, standing=pages.FOUND, at=at,
                 text=text)
    _file_on(store, work, goal["id"], kind=pages.K_GOAL, standing=pages.THOUGHT, at=at)
    _file_on(store, work, f"t{heard}", kind=pages.K_TURN, standing=pages.HEARD, at=at)
    for key in keys:
        assert pages.unfile(store, work, key, why="About identifying Jon Funk.", now=at)
    assert pages.unfile(store, work, goal["id"], why="Goal about Jon Funk.", now=at)
    assert pages.unfile(store, work, f"t{heard}", why="About Grace Hopper.", now=at)
    pages.save_page(store, work, now=at)
    since = pages.iso(at - 60)
    tool = _repair()
    before = H.raw_rows(store)
    ledger_before = len(store.query("ledger", order="id"))

    dry = tool.plan(store, since)
    assert len(store.query("ledger", order="id")) == ledger_before, "the dry run wrote"
    assert dry["counts"] == [3, 1]
    assert [p["kind"] for p in dry["pages_to_start"]] == ["person:Jon Funk"]
    assert dry["not_offered"]["not_minting"] == 2

    with pytest.raises(SystemExit):
        tool.apply(store, since=since, expect=(3, 2), now=at + 1)
    out = tool.apply(store, since=since, expect=(3, 1), dry=dry, now=at + 1)

    assert out["written"]
    (row,) = [r for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE})
              if (r.get("json") or {}).get("event") == tool.EVENT]
    assert row["json"]["counts"] == [3, 1]
    pid = pages.person_id("Jon Funk")
    entry = interests.by_id(interests.load(store), pid)
    assert entry is not None and interests.kind_of(entry) == interests.KIND_PERSON
    assert set(keys) <= H.refs(pages.load_page(store, pid))
    assert _entry(store, "Grace Hopper") is None
    H.unchanged(before, H.raw_rows(store))
    #: A second run offers nothing.
    assert tool.plan(store, since)["counts"] == [0, 0]
