"""BRIEF 964 step 2: the tie in code, the silent un-merge ended, a recorded undo.

personality.md 7.2. 123 live merges since 12-04, a third or more not one
subject, and the same fold repeating (aeonglass-boss into slay-the-spire four
times): the keeper's card writer named the folded subject in a `not_about`
ruling, which revived the folded page (no `page.unmerged` row, the moved rows
left on both pages), and the next found row made the pair due and merged
again (`tools/replay_964_ties.py`'s answer, 6d28c05e6).

(a) a pair is offered only on THE TIE: both cards' current vectors at least
`PAGE_TIE_COSINE` near, or the names near; shared rows never offer a pair.
(b) a subject merged into the keeper IS the keeper: the row stays, nothing
is revived, no `page.apart`. (c) an undo is `tools/undo_page_merge.py`'s
recorded act, and the pair it makes two is never offered again.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso

from mind import interests, page_same, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]
KEEP, GONE = "slay-the-spire", "aeonglass-boss"
KEEP_ROWS = ("Slay the Spire has four acts and a final heart",
             "the Silent is my favourite character to climb with")
SHARED = "I climbed the spire again last night"
GONE_ROW = "the Aeonglass boss withered my whole deck again"


@pytest.fixture()
def db(tmp_path) -> Path:
    return tmp_path / "pages-964b.db"


def _tool():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import undo_page_merge as U
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return U


def _entries(store, at: float, *named: tuple[str, str]) -> None:
    state = interests.load(store)
    for ident, topic in named:
        interests.touch(state, topic, source=interests.SOURCE_FILED, ref="t0", now=at,
                        ident=ident)
    interests.save(store, state, now=at)


def _vector(store, page: dict, vec: list[float]) -> None:
    """A CURRENT card vector: written for the card the page has."""
    store.set("state", pages.vector_key(page["id"]), {"json": {
        "page": page["id"], "card_at": page["card_at"], "vector": vec}}, writer=H.WRITER)


def _carded(store, at: float, pid: str, name: str, refs: list[str]) -> dict:
    page = pages.empty_page(pid, name=name)
    for ref in refs:
        pages.file(store, page, ref, kind=pages.K_TURN, via=pages.VIA_KEY,
                   standing=pages.TOLD, now=at, text=f"row {ref}")
    page["card_at"] = iso(at)
    page["summary"] = page["gist"] = f"{name}."
    page["known"] = [{"text": f"{name} line", "refs": refs[:3]}]
    pages.save_page(store, page, now=at)
    return pages.load_page(store, pid) or page


def _offered(store) -> set[tuple[str, str]]:
    state = interests.load(store)
    held = {p["id"]: p for p in pages.all_pages(store)}
    return {(c["a"], c["b"]) for c in page_same.candidates(store, state, held)}


def _pair_at(store, cos: float, *, shared: int) -> None:
    """Two subject pages whose names are far apart, both carded, holding
    `shared` rows in common (their cards citing them), and current vectors
    `cos` apart."""
    at = H.wall(store)
    _entries(store, at, ("schedule", "Schedule"), ("coffee-mug", "Coffee mug"))
    both = [f"t{9000 + n}" for n in range(shared)]
    a = _carded(store, at, "schedule", "Schedule", [*both, "t1"])
    b = _carded(store, at, "coffee-mug", "Coffee mug", [*both, "t2"])
    _vector(store, a, [1.0, 0.0])
    _vector(store, b, [cos, math.sqrt(1.0 - cos * cos)])


def test_a_pair_at_cosine_080_with_twenty_shared_rows_is_never_offered(db) -> None:
    with Store.open(db) as store:
        _pair_at(store, 0.80, shared=20)
        assert _offered(store) == set()


def test_a_pair_at_cosine_084_is_offered_on_the_cards_alone(db) -> None:
    with Store.open(db) as store:
        _pair_at(store, 0.84, shared=0)
        assert _offered(store) == {("coffee-mug", "schedule")}


def test_a_vector_of_an_older_card_is_no_tie(db) -> None:
    with Store.open(db) as store:
        _pair_at(store, 0.95, shared=0)
        page = pages.load_page(store, "schedule")
        store.set("state", pages.vector_key("schedule"), {"json": {
            "page": "schedule", "card_at": "2000-01-01T00:00:00Z", "vector": [1.0, 0.0]}},
            writer=H.WRITER)
        assert page is not None and page_same.card_vector(store, page) is None
        assert _offered(store) == set()


def test_the_tie_rides_on_the_verdict_row() -> None:
    tie = page_same.tie_of(["Jon Funk"], ["John"], None, None)
    assert tie["tied"] and tie["cosine"] is None and tie["name_how"] == "contained"
    far = page_same.tie_of(["Schedule"], ["Coffee mug"], [1.0, 0.0], [0.8, 0.6])
    assert not far["tied"] and far["cosine"] == 0.8


def test_the_judged_row_carries_the_two_numbers(tmp_path) -> None:
    from tests.rules.test_735_two_pages_that_are_one import Judge, john_and_jon, night, verdict

    with Store.open(tmp_path / "pages-964b-judge.db") as store:
        john_and_jon(store, tie=True)
        night(store, Judge({("John", "Jon Funk"): verdict("cannot_tell")}))
        row = H.events(store, page_same.EV_JUDGED)[-1]
        assert "cosine" in row and row["cosine"] is None
        assert row["name_how"] == "contained" and isinstance(row["name_alike"], float)


# ------------------------------------------------------------ the aeonglass


def _seed_merged(store) -> dict[str, Any]:
    """Slay the Spire (three told rows) and Aeonglass boss (one row of its
    own, one shared), judged same and merged: the keeper keeps its key."""
    at = H.wall(store)
    _entries(store, at, (KEEP, "Slay the Spire"), (GONE, "Aeonglass boss"))
    ref = {text: f"t{H.his_turn(store, text)}" for text in (*KEEP_ROWS, SHARED, GONE_ROW)}
    keep = pages.empty_page(KEEP, name="Slay the Spire")
    gone = pages.empty_page(GONE, name="Aeonglass boss")
    for page, texts in ((keep, (*KEEP_ROWS, SHARED)), (gone, (SHARED, GONE_ROW))):
        for text in texts:
            pages.file(store, page, ref[text], kind=pages.K_TURN, via=pages.VIA_KEY,
                       standing=pages.TOLD, now=at, text=text)
        pages.save_page(store, page, now=at)
    done = page_same.apply_verdict(store, GONE, KEEP, {
        "verdict": "same", "said": "same", "reason": "the boss is in the game",
        "cites": [ref[SHARED]], "ties": [ref[SHARED]]}, now=H.night_now(at))
    assert done.get("merged") is not None, done
    assert done["keep"] == KEEP
    return {"at": at, "ref": ref}


class CardsNamingTheGone:
    """A gateway: the keeper's card rules the folded page's own row
    `not_about`, belonging to "Aeonglass boss"; every other card is bare;
    every judgement says same on the first tie row it was shown."""

    def __init__(self) -> None:
        self.judged = 0

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        body = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "user")
        if schema_name == "page_same":
            self.judged += 1
            return {"verdict": "same", "reason": "one", "cites": ["t1"]}
        bare = {"gist": "A page.", "summary": "A page.", "gist_from": [], "summary_from": [],
                "known": [], "missing": [], "unsure": [], "not_about": []}
        if "Slay the Spire" in body and "withered my whole deck" in body:
            bare["not_about"] = [{"ref": H.token(messages, "withered my whole deck"),
                                  "reason": "About the Aeonglass boss, not the game.",
                                  "belongs_to": "Aeonglass boss"}]
        return bare


def test_the_keepers_card_naming_the_folded_subject_leaves_one_page(db) -> None:
    with Store.open(db) as store:
        seeded = _seed_merged(store)
        gone_row = seeded["ref"][GONE_ROW]
        gw = CardsNamingTheGone()
        H.run_cards(store, H.wall(store), gw)
        #: (b) the row stays on the keeper; nothing revived; no hold.
        assert gone_row in H.refs(pages.load_page(store, KEEP))
        assert (pages.load_page(store, GONE) or {}).get("merged_into") == KEEP
        assert H.events(store, pages.EV_APART) == []
        entry = interests.by_id(interests.load(store), GONE)
        assert entry is not None and entry.get(interests.MERGED_INTO_FIELD)
        #: Found rows arrive under its name; two more nights: no second merge.
        goal = H.goal(store, "identify the Aeonglass boss", subject="Aeonglass boss",
                      at=H.wall(store))
        H.finding(store, goal["id"], "The Aeonglass boss is the act 3 boss of Slay the "
                  "Spire 2.", at=H.wall(store))
        for _ in range(2):
            H.night(store, H.wall(store), gw)
        assert len(H.events(store, page_same.EV_MERGED)) == 1
        assert gw.judged == 0


# ------------------------------------------------------------ the undo


def test_the_undo_round_trips_with_the_count_asserted(db, capsys) -> None:
    U = _tool()
    with Store.open(db) as store:
        seeded = _seed_merged(store)
        at = H.wall(store)
        later = f"t{H.his_turn(store, 'the Aeonglass boss has a second phase now')}"
        keep = pages.load_page(store, KEEP)
        pages.file(store, keep, later, kind=pages.K_TURN, via=pages.VIA_KEY,
                   standing=pages.TOLD, now=at,
                   text="the Aeonglass boss has a second phase now")
        pages.save_page(store, keep, now=at)
        before = store.query("ledger", order="id desc", limit=1)[0]["id"]
    ref = seeded["ref"]
    back = sorted([ref[GONE_ROW], later])

    assert U.main(["--all-standing", "--db", str(db)]) == 0
    listed = capsys.readouterr().out
    assert "Aeonglass boss (aeonglass-boss) -> Slay the Spire (slay-the-spire): back 2" in listed

    assert U.main([GONE, KEEP, "--db", str(db)]) == 0
    dry = json.loads(capsys.readouterr().out.splitlines()[0])
    assert sorted(dry["back_refs"]) == back and dry["back"] == 2
    with Store.open_read_only(db) as store:
        assert store.query("ledger", order="id desc", limit=1)[0]["id"] == before

    assert U.main([GONE, KEEP, "--apply", "--expect", "3", "--db", str(db)]) == 1
    capsys.readouterr()
    with Store.open_read_only(db) as store:
        assert store.query("ledger", order="id desc", limit=1)[0]["id"] == before

    assert U.main([GONE, KEEP, "--apply", "--expect", "2", "--db", str(db)]) == 0
    with Store.open(db) as store:
        kept, gone = pages.load_page(store, KEEP), pages.load_page(store, GONE)
        assert H.refs(kept) == {ref[t] for t in (*KEEP_ROWS, SHARED)}
        assert H.refs(gone) == {ref[SHARED], ref[GONE_ROW], later}
        assert not (gone or {}).get("merged_into")
        #: No ref on both by its act: only the row they shared before.
        assert H.refs(kept) & H.refs(gone) == {ref[SHARED]}
        undone = H.events(store, page_same.EV_UNMERGED)
        assert len(undone) == 1 and sorted(undone[0]["back"]) == back
        assert kept.get("dirty") and gone.get("dirty")
        assert page_same.undo_plan(store, GONE, KEEP).get("refused")


def test_an_undone_pair_is_never_offered_again_and_refused_in_code(db) -> None:
    with Store.open(db) as store:
        _seed_merged(store)
        plan = page_same.undo_plan(store, GONE, KEEP)
        done = page_same.unmerge(store, plan["row_id"], now=H.night_now(H.wall(store)),
                                 back=plan["back"], expect=len(plan["back"]))
        assert done.get("unmerged") is not None, done
        #: Tied on the cards from now on, and each page gains found rows.
        for pid in (KEEP, GONE):
            page = pages.load_page(store, pid)
            page["card_at"] = iso(H.wall(store))
            pages.save_page(store, page, now=H.wall(store))
            _vector(store, pages.load_page(store, pid), [1.0, 0.0])
        assert (GONE, KEEP) not in _offered(store) and (KEEP, GONE) not in _offered(store)
        again = page_same.apply_verdict(store, GONE, KEEP, {
            "verdict": "same", "said": "same", "reason": "one", "cites": [], "ties": []},
            now=H.night_now(H.wall(store)))
        assert again.get("refused") == page_same.REFUSED_UNDONE
        assert len(H.events(store, page_same.EV_MERGED)) == 1
