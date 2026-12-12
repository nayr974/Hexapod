"""BRIEF 964 step 1: the dry replay's code-only tie (`tools/replay_964_ties.py`).

No model call, nothing written: for each `page.merged` row the two pages as
they stood AT THE MERGE (members folded from the member rows before it), and
for each marked pair as it stands now, three numbers: name nearness (aliases
included), shared rows (count and share of the smaller page), and the stored
card vectors' cosine; a merge carries its judge's verdict and reason.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from brain.store import Store
from mind.common import append_ledger, iso

from mind import interests, page_same, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def db(tmp_path) -> Path:
    return tmp_path / "pages-964.db"


def _tool():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import replay_964_ties as R
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return R


def test_shared_rows_are_a_share_of_the_smaller_page() -> None:
    R = _tool()
    got = R.shared_rows(["t1", "t2", "t3", "t4"], ["t2", "t3"])
    assert got["shared"] == 2 and got["shared_share"] == 1.0
    assert R.shared_rows(["t1"], [])["shared_share"] == 0.0
    assert R.shared_rows(["t1", "t2", "t3", "t4"], ["t4", "t9", "t8", "t7"])["shared_share"] == 0.25


def test_cosine_and_its_missing_cases() -> None:
    R = _tool()
    assert R.cosine([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert R.cosine([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert R.cosine([1.0, 1.0], [1.0, 0.0]) == pytest.approx(0.7071, abs=1e-4)
    assert R.cosine(None, [1.0]) is None
    assert R.cosine([1.0, 2.0], [1.0]) is None
    assert R.cosine([0.0, 0.0], [1.0, 1.0]) is None


def test_name_nearness_reads_every_alias() -> None:
    R = _tool()
    assert R.name_nearness(["GTA VI"], ["GTA6"])["name_how"] == "contained"
    assert R.name_nearness(["Jon Funk"], ["John"])["name_how"] == "contained"
    far = R.name_nearness(["schedule"], ["coffee mug"])
    assert far["name_how"] == "" and far["name_alike"] < page_same.NEAR_NAME
    #: An alias of either page counts as its name.
    assert R.name_nearness(["schedule", "the mug"], ["coffee mug"])["name_how"] == "contained"


def test_members_at_folds_only_the_rows_before_the_merge() -> None:
    R = _tool()
    rows = [{"_id": 1, "event": pages.EV_FILED, "page": "a", "ref": "t1"},
            {"_id": 2, "event": pages.EV_FILED, "page": "a", "ref": "t2"},
            {"_id": 3, "event": pages.EV_UNFILED, "page": "a", "ref": "t1", "why": "not it"},
            {"_id": 4, "event": pages.EV_FILED, "page": "b", "ref": "t2"},
            {"_id": 9, "event": pages.EV_FILED, "page": "a", "ref": "t5"}]
    assert R.members_at(rows, "a", 9) == {"t2"}
    assert R.members_at(rows, "a", 3) == {"t1", "t2"}
    assert R.members_at(rows, "b", 9) == {"t2"}


def test_merge_names_take_the_keepers_aliases_and_the_gone_name() -> None:
    R = _tool()
    row = {"keep": "slay-the-spire", "gone": "aeonglass-boss", "name": "Aeonglass boss",
           "names": ["Aeonglass boss", "Aonglass"],
           "before": {"keep": {"names": ["Slay the Spyre"]}, "keep_page": {}}}
    keep, gone = R.merge_names(row, {"name": "Slay the Spire"}, {"topic": "Slay the Spire"})
    assert keep == ["Slay the Spire", "Slay the Spyre"]
    assert gone == ["Aeonglass boss", "Aonglass"]


def _seed(store) -> dict:
    """Two pages, one shared row, a judged same and its merge, then a row
    filed on the keeper after the merge (not counted at the merge)."""
    at = H.wall(store)
    state = interests.load(store)
    for ident, topic in (("slay-the-spire", "Slay the Spire"),
                         ("aeonglass-boss", "Aeonglass boss")):
        interests.touch(state, topic, source=interests.SOURCE_FILED, ref="t0", now=at,
                        ident=ident)
    interests.save(store, state, now=at)
    keep = pages.empty_page("slay-the-spire", name="Slay the Spire")
    gone = pages.empty_page("aeonglass-boss", name="Aeonglass boss")
    for page, refs in ((keep, ("t1", "t2", "t3")), (gone, ("t3", "t4"))):
        for ref in refs:
            pages.file(store, page, ref, kind=pages.K_TURN, via=pages.VIA_KEY,
                       standing=pages.TOLD, now=at)
        pages.save_page(store, page, now=at)
    judged = append_ledger(store, pages.LEDGER_SOURCE, {
        "event": page_same.EV_JUDGED, "pair": ["aeonglass-boss", "slay-the-spire"],
        "verdict": "same", "said": "same", "reason": "x" * 300, "ties": ["t3"],
        "at": at, "ts": iso(at)}, writer=pages.WRITER)
    merged = append_ledger(store, pages.LEDGER_SOURCE, {
        "event": page_same.EV_MERGED, "pair": ["aeonglass-boss", "slay-the-spire"],
        "keep": "slay-the-spire", "gone": "aeonglass-boss", "name": "Aeonglass boss",
        "names": ["Aeonglass boss"], "judged": judged,
        "before": {"keep": {"names": []}, "keep_page": {}}, "at": at, "ts": iso(at)},
        writer=pages.WRITER)
    pages.file(store, keep, "t4", kind=pages.K_TURN, via=pages.VIA_KEY, standing=pages.TOLD,
               now=at, moved_from="aeonglass-boss")
    pages.save_page(store, keep, now=at)
    for pid, vec in (("slay-the-spire", [1.0, 0.0]), ("aeonglass-boss", [0.0, 1.0])):
        store.set("state", pages.vector_key(pid), {"json": {
            "page": pid, "card_at": iso(at), "vector": vec}}, writer=H.WRITER)
    return {"judged": judged, "merged": merged}


def test_the_replay_reads_each_merge_as_it_stood_and_writes_nothing(db, tmp_path) -> None:
    R = _tool()
    with Store.open(db) as store:
        ids = _seed(store)
        before = store.query("ledger", order="id desc", limit=1)[0]["id"]
    key = tmp_path / "key.json"
    key.write_text(json.dumps({"7": {"a_id": "slay-the-spire", "b_id": "aeonglass-boss"},
                               "8": {"a_id": "nowhere", "b_id": "aeonglass-boss"}}))
    out = tmp_path / "out.json"
    assert R.main(["--out", str(out), "--key", str(key), "--db", str(db)]) == 0
    rows = json.loads(out.read_text())
    merge, marked, missing = rows
    assert merge["kind"] == "merge" and merge["id"] == ids["merged"]
    assert (merge["a"], merge["b"]) == ("slay-the-spire", "aeonglass-boss")
    #: At the merge: t3 alone is on both; t4 reached the keeper after it.
    assert (merge["shared"], merge["members_a"], merge["members_b"]) == (1, 3, 2)
    assert merge["shared_share"] == 0.5
    assert merge["cosine"] == 0.0 and merge["name_how"] == ""
    assert merge["verdict"] == "same" and merge["reason"] == "x" * 200
    assert merge["judged"] == ids["judged"] and merge["repeat"] == 0
    #: Now: t3 and t4 are on both.
    assert marked["kind"] == "marked" and marked["id"] == "7" and marked["shared"] == 2
    assert missing["a_missing"] is True and missing["cosine"] is None
    with Store.open_read_only(db) as store:
        assert store.query("ledger", order="id desc", limit=1)[0]["id"] == before


def test_a_repeated_merge_of_one_pair_is_counted(db, tmp_path) -> None:
    R = _tool()
    with Store.open(db) as store:
        ids = _seed(store)
        row = store.query("ledger", where={"id": ids["merged"]}, limit=1)[0]["json"]
        append_ledger(store, pages.LEDGER_SOURCE, dict(row), writer=pages.WRITER)
    with Store.open_read_only(db) as store:
        rows = R.replay(store)
    assert [r["repeat"] for r in rows] == [0, 1]
    #: The second merge reads t4 on the keeper too (filed between the two).
    assert rows[1]["shared"] == 2
