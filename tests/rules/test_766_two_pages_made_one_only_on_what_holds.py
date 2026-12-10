"""BRIEF 766 (1)-(6): the second review of the page library, the page part.

personality.md 7.2. Each test was red on d49fc9185 before its fix:

(1) NO CHAIN reads every ruling of the pair, not only its last record: a
    "cannot tell" after a "different" does not lift the different.
(2) An undo gives the keeper back the charge and the evidence it had, never a
    charge below zero, and the evidence the cap pushed off.
(3) A second row the card writer moves between two pages already held apart
    (560) is not new evidence: the pair is not due on it, and it is never a
    tie newer than the ruling.
(4) A page merged tonight is not judged again tonight, after a yield too.
(5) No merge without its `page.merged` row: the row that undoes it.
(6) A person cue names a person only when what follows it looks like a name
    and ends the phrase; a title, a product and an office are not people.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import interests, page_cards, page_same, pages
from tests.rules import pages_harness as H
from tests.rules.test_735_two_pages_that_are_one import (
    Judge,
    _hold_apart_by_560,
    any_tie,
    entry_of,
    ident,
    john_and_jon,
    night,
    verdict,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-766.db") as handle:
        yield handle


# ------------------------------------------------------------- (1) no chain


def test_a_cannot_tell_after_a_different_does_not_lift_the_chain() -> None:
    """C was merged into A; C and B were judged different, then cannot tell:
    A and B may still not be made one."""
    state = interests.empty_state()
    for name in ("Ann", "Bea", "Cal"):
        interests.touch(state, name, source=interests.SOURCE_FILED, ref=f"r-{name}",
                        now=1000.0, ident=name.lower(), kind=interests.KIND_PERSON)
    interests.by_id(state, "cal")[interests.MERGED_INTO_FIELD] = "Ann"
    recs = {page_same.pair_key("bea", "cal"): {
        "event": page_same.EV_JUDGED, "verdict": page_same.CANNOT_TELL,
        "_id": 20, "_ruled_at": 900.0, "_ruled_id": 10}}
    assert page_same.chain_refusal(state, recs, "ann", "bea")
    #: A pair whose last record is a merge is no chain (it is one already).
    merged = {page_same.pair_key("bea", "cal"): {
        "event": page_same.EV_MERGED, "_id": 30, "_ruled_at": 900.0, "_ruled_id": 10}}
    assert page_same.chain_refusal(state, merged, "ann", "bea") == ""


# ------------------------------------------------------------ (2) the undo


def test_an_undo_restores_the_keepers_charge_and_evidence(store) -> None:
    """The keeper's charge decays after the merge below what it took: the undo
    gives back the charge it had, never a dislike; and the evidence the cap
    pushed off the keeper comes back."""
    john_and_jon(store, tie=True)
    at = H.wall(store)
    H.run_pages(store, at)
    state = interests.load(store)
    john = interests.by_id(state, "john")
    #: John's entry full to the cap, so Jon Funk's evidence pushes some off.
    john["evidence"] = [f"old-{n}" for n in range(interests.EVIDENCE_KEEP)]
    john["charge"] = 0.6
    interests.by_id(state, "jon-funk")["charge"] = 0.3
    interests.save(store, state, now=at)
    state = interests.load(store)
    had = {pid: (list(interests.by_id(state, pid).get("evidence") or []),
                 float(interests.by_id(state, pid).get("charge") or 0.0))
           for pid in ("john", "jon-funk")}
    night(store, Judge({("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t")}))
    merged = H.events(store, page_same.EV_MERGED)[-1]
    keep = merged["keep"]
    state = interests.load(store)
    assert interests.by_id(state, keep)["evidence"] != had[keep][0]
    #: The keeper's charge has since decayed to almost nothing.
    interests.by_id(state, keep)["charge"] = 0.1
    interests.save(store, state, now=at)
    row_id = store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                          "event": [page_same.EV_MERGED]})[-1]["id"]
    done = page_same.unmerge(store, row_id, now=H.night_now(at))
    assert done.get("unmerged") is not None, done
    entry = interests.by_id(interests.load(store), keep)
    assert float(entry["charge"]) >= 0.0, entry["charge"]
    assert float(entry["charge"]) == pytest.approx(had[keep][1], abs=1e-3)
    assert entry["evidence"] == had[keep][0]


# ------------------------------------------------- (3) a 560 move is not new


def test_a_second_row_moved_between_a_held_pair_is_not_new_evidence(store) -> None:
    john_and_jon(store, tie=True)
    #: A second turn of his on John's page, for the card writer to move too.
    H.told_fact(store, "John", "tests his game with Ryan", run_id="run-john-b")
    H.run_pages(store, H.wall(store))
    _hold_apart_by_560(store)
    at = H.wall(store)
    state = interests.load(store)
    john = pages.load_page(store, "john")
    on_jon = H.refs(pages.load_page(store, "jon-funk"))
    turns = [m for m in pages.members(john)
             if m["kind"] == pages.K_TURN and m["ref"] not in on_jon]
    assert turns, pages.members(john)
    second = turns[0]
    ops: list = []
    _to, moved, _changed = page_cards.refile_ruled(
        store, state, john, second, {"reason": "About identifying Jon Funk."}, now=at,
        forgotten=set(), ops=ops)
    #: BRIEF 932: the existing page is judged by meaning (the harness's stub).
    assert moved is None
    pages.unfile(store, john, str(second["ref"]), why="About identifying Jon Funk.",
                 now=at, to="jon-funk")
    pages.save_page(store, john, now=at)
    interests.save_reapplied(store, state, ops, now=at)
    assert H.nominees_judge(store, H.day_of(at), now=at) >= 1
    assert pages.member(pages.load_page(store, "jon-funk"), str(second["ref"])) is not None
    #: Not a row filed after the ruling: no newer tie, no due pair.
    recs = page_same.records(store)
    later = page_same.filed_since(store, recs)
    assert str(second["ref"]) not in (later.get("jon-funk") or {}), later
    quiet = Judge({("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t")})
    night(store, quiet)
    assert quiet.judged == [], "a moved row made a held pair due"


# ------------------------------------------- (4) merged tonight, after a yield


def test_a_page_merged_tonight_is_not_judged_again_after_a_yield(store, monkeypatch) -> None:
    H.told_fact(store, "John", "built a boat-and-islands game", run_id="run-john")
    H.told_fact(store, "John", "tests his game with Ryan", run_id="run-john-b")
    H.told_fact(store, "John", "lives near the harbour", run_id="run-john-c")
    H.told_fact(store, "Jon Funk", "is someone Ryan asked whether I remembered",
                run_id="run-jon")
    H.told_fact(store, "John Smith", "is Ryan's dentist", run_id="run-smith")
    H.question(store, "Who is the Jon/John Funk Ryan asked if I remembered?",
               about="Jon Funk", at=H.wall(store))
    at = H.wall(store)
    H.run_pages(store, at)
    day = H.day_of(at)
    ticks = iter(range(10_000))
    monkeypatch.setattr(page_cards, "turn_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(page_cards, "turn_s", lambda: 0.5)
    #: Every tied pair is judged same: the first merges into John (the most
    #: told rows keeps its key) and the turn ends; John's other pair waits.
    judge = Judge({("*", "*"): any_tie("same")})

    def one_pass() -> dict:
        return page_same.judge(store, H.ctx(day, judge), now=H.night_now(at),
                               day=day.isoformat(), started=lambda: 0.0,
                               closed=lambda: False, waited=lambda tries, key: None)

    first = one_pass()
    assert first["turned"] and len(first["merged"]) == 1, first
    keep = first["merged"][0]["keep"]
    monkeypatch.setattr(page_cards, "turn_s", lambda: 1e9)
    second = one_pass()
    assert not [k for k in second["judged"] if keep in k.split("|")], second
    assert any(keep in k.split("|") for k in second["unreached"]), second


# --------------------------------------------- (5) no merge without its row


def test_no_merge_without_its_undo_row(store, monkeypatch) -> None:
    john_and_jon(store, tie=True)
    H.run_pages(store, H.wall(store))
    real = page_same.append_ledger

    def lost(store_, source, payload, *, writer):
        if payload.get("event") == page_same.EV_MERGED:
            return None
        return real(store_, source, payload, writer=writer)

    monkeypatch.setattr(page_same, "append_ledger", lost)
    out = page_same.merge(store, "john", "jon-funk", cites=(), judged=None,
                          now=H.night_now(H.wall(store)))
    assert out.get("refused"), out
    state = interests.load(store)
    for pid in ("john", "jon-funk"):
        assert not interests.by_id(state, pid).get(interests.MERGED_INTO_FIELD), pid
        assert ident(entry_of(store, pid=pid)) == pid
        assert not pages.load_page(store, pid)["merged_into"]


# ------------------------------------------------ (6) a person is a name


@pytest.mark.parametrize("text", [
    "Identify the Star Trek MTG starter set contents",
    "Who is the Prime Minister of Canada?",
    "Who is the Prime Minister",
    "identify the Nintendo Switch games he plays",
])
def test_a_title_a_product_or_an_office_is_no_person(text) -> None:
    _said, person = pages.named_subject(text)
    assert not person, pages.named_subject(text)
    assert pages.goal_named({"title": text}) == ("", False)


@pytest.mark.parametrize(("text", "name"), [
    ("About identifying Jon Funk.", "Jon Funk"),
    ("About identifying Jon Funk, not Ryan's work tasks.", "Jon Funk"),
    ("Who is the Jon/John Funk Ryan asked about", "Jon Funk"),
    ("identify Ada Lovelace", "Ada Lovelace"),
    ("Who is Jon Funk and how does he know him?", "Jon Funk"),
    ("identify Allison", "Allison"),
])
def test_a_named_person_after_a_cue_is_still_a_person(text, name) -> None:
    assert pages.named_subject(text) == (name, True)
